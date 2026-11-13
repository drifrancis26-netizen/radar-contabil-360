"""Radar 360 v2 — base de dados única para o painel de apresentação dos números.

Junta, para a empresa ativa:
- Comparativo de Movimento (movimento mensal) com TODA a hierarquia (sintéticas e analíticas),
  relido do PDF original salvo — a versão anterior guardava só as analíticas e perdia as linhas
  da DRE (receita bruta, deduções…);
- DRE mês a mês (Comparativo) e acumulada no período (Balancete), montada a partir das contas
  analíticas para não somar níveis duas vezes;
- Estrutura patrimonial no início e no fim do período do Balancete e indicadores calculados
  a partir dela, cada um com a fórmula e a leitura em linguagem simples;
- conferência cruzada: total de receitas/custos do Comparativo × movimento do Balancete.

Somente leitura. Decimal em todos os cálculos; valores ausentes ficam ausentes (nunca zero);
nenhum mês é estimado. Sinal "natural": receitas, custos e despesas positivos.
"""
from __future__ import annotations
import json
import re
from collections import defaultdict
from decimal import Decimal, InvalidOperation
from functools import lru_cache
from pathlib import Path

from fastapi import APIRouter, Request

import hub_api
from hub_api import _db, _local
from hub_setup import only, company_record
from hub_v08 import ensure_plan

router = APIRouter(prefix='/api/v12')
Z = Decimal(0)


def D(v):
    try:
        return Decimal(str(v).replace(',', '.'))
    except (InvalidOperation, TypeError, ValueError):
        return None


def _s(v):
    return None if v is None else str(v.quantize(Decimal('0.01')))


# ------------------------------------------------------------------ classificação da DRE

def _txt(*partes):
    return ' '.join(p.upper() for p in partes if p)


# Uma regra só para o Radar e para a DRE dos Demonstrativos: a linha de cada conta vem de
# demonstrativos_v1.linha_padrao, e a reclassificação feita pelo contador vale nos dois painéis.
LINHA_PARA_RADAR = {
    'receita_bruta': 'receita_bruta', 'devolucoes': 'deducoes', 'impostos_vendas': 'deducoes', 'custos': 'custos',
    'desp_vendas': 'despesas', 'desp_admin': 'despesas', 'desp_tributarias': 'despesas', 'outras_despesas': 'despesas',
    'outras_receitas': 'outras_rec', 'equivalencia': 'outras_rec', 'rec_fin': 'rec_fin', 'desp_fin': 'desp_fin',
    'ir_csll': 'ir_csll', 'descontinuadas': 'descontinuadas', 'participacoes': 'participacoes',
}
GRUPOS_RESULTADO = ('3', '4')


def bucket(cls, desc, ancestrais, code=None, mapa=None):
    """Linha (agrupada) do Radar para uma conta ANALÍTICA de resultado."""
    if cls.split('.')[0] not in GRUPOS_RESULTADO:
        return None
    from demonstrativos_v1 import linha_padrao, EFEITO
    escolhida = (mapa or {}).get(code)
    linha = escolhida if escolhida in EFEITO else linha_padrao(cls, desc, ancestrais)
    return LINHA_PARA_RADAR[linha]


RECEITAS = {'receita_bruta', 'rec_fin', 'outras_rec', 'descontinuadas'}
DEPENDE_DE_CUSTOS = {'lucro_bruto', 'resultado_operacional', 'resultado_antes', 'resultado'}
LINHAS = [  # chave, rótulo, tipo (base: soma das contas; calc: fórmula), sinal na ponte
    ('receita_bruta', 'Receita bruta', 'base', 1),
    ('deducoes', 'Deduções da receita', 'base', -1),
    ('receita_liquida', 'Receita líquida', 'calc', 0),
    ('custos', 'Custos', 'base', -1),
    ('lucro_bruto', 'Lucro bruto', 'calc', 0),
    ('despesas', 'Despesas operacionais', 'base', -1),
    ('outras_rec', 'Outras receitas', 'base', 1),
    ('resultado_operacional', 'Resultado operacional', 'calc', 0),
    ('rec_fin', 'Receitas financeiras', 'base', 1),
    ('desp_fin', 'Despesas financeiras', 'base', -1),
    ('resultado_antes', 'Resultado antes de IR/CSLL', 'calc', 0),
    ('ir_csll', 'IR e CSLL', 'base', -1),
    ('descontinuadas', 'Operações descontinuadas', 'base', 1),
    ('participacoes', 'Participações no resultado', 'base', -1),
    ('resultado', 'Resultado líquido', 'calc', 0),
]


def montar_dre(base):
    """base: {bucket: Decimal|None} (natural). Devolve {chave: Decimal|None}."""
    g = lambda k: base.get(k) or Z
    out = dict(base)
    out['receita_liquida'] = g('receita_bruta') - g('deducoes')
    out['lucro_bruto'] = out['receita_liquida'] - g('custos')
    out['resultado_operacional'] = out['lucro_bruto'] - g('despesas') + g('outras_rec')
    out['resultado_antes'] = out['resultado_operacional'] + g('rec_fin') - g('desp_fin')
    out['resultado'] = out['resultado_antes'] - g('ir_csll') + g('descontinuadas') - g('participacoes')
    return out


def _natural(b, mov):
    """mov: movimento com sinal contábil (D +, C −)."""
    return -mov if b in RECEITAS else mov


# ------------------------------------------------------------------ Comparativo

def _plano(db, cid, version):
    return {c: {'class_code': cl, 'description': d, 'analytical': bool(a)} for c, cl, d, a in db.execute(
        'SELECT code,class_code,description,analytical FROM plan_accounts WHERE company_id=? AND version_id=?', (cid, version))}


class _Lido:
    def __init__(self, entries):
        self.entries = entries


def _cache_path(path):
    return Path(str(path)[:-4] + '.leitura-v1.json')


def guardar_leitura(path, parsed):
    """v3.0.1: guarda a leitura do Comparativo ao lado do PDF. Reler um PDF de 63 páginas leva 10–20 s; o arquivo
    pronto abre em menos de meio segundo. Se o PDF mudar (data mais nova), a leitura é refeita."""
    import json, os
    alvo = _cache_path(path)
    tmp = alvo.with_suffix('.tmp')
    dados = [{**e, 'valor': str(e['valor'])} for e in parsed.entries]
    tmp.write_text(json.dumps({'versao': 1, 'entries': dados}, ensure_ascii=False), encoding='utf-8')
    os.replace(tmp, alvo)


@lru_cache(maxsize=16)
def _parse_cmp(path, mtime):
    import json
    cache = _cache_path(path)
    try:
        if cache.exists() and cache.stat().st_mtime >= mtime:
            d = json.loads(cache.read_text(encoding='utf-8'))
            if d.get('versao') == 1:
                return _Lido([{**e, 'valor': Decimal(e['valor'])} for e in d['entries']])
    except (OSError, ValueError, KeyError):
        pass                                    # leitura guardada corrompida: relê o PDF
    from dominio_pdf import parse_dominio_pdf
    with open(path, 'rb') as h:
        lido = parse_dominio_pdf(h.read(), 'comparativo.pdf', 'contabil')
    try:
        guardar_leitura(path, lido)
    except OSError:
        pass
    return lido


def aquecer():
    """v3.0.1: lê, em segundo plano, os Comparativos salvos que ainda não têm a leitura guardada."""
    pasta = hub_api.STORE / 'movement_files'
    try:
        pdfs = [p for p in pasta.glob('*/*.pdf') if not _cache_path(p).exists()]
    except OSError:
        return
    for p in pdfs:
        try:
            _parse_cmp(str(p), p.stat().st_mtime)
        except Exception:
            pass


def comparativo(cid, plano, registro, mapa=None):
    """Linhas do Comparativo com hierarquia. registro: resultado salvo (v082_movement_results)."""
    sha = registro.get('sha256', '')
    path = hub_api.STORE / 'movement_files' / cid / f'{sha}.pdf'
    entradas, avisos = None, []
    if sha and path.exists():
        try:
            entradas = _parse_cmp(str(path), path.stat().st_mtime).entries
        except Exception as e:     # PDF salvo ilegível: usa o resultado gravado (só analíticas)
            avisos.append(f'PDF do Comparativo não pôde ser relido ({e}); usando só as contas analíticas gravadas.')
    linhas = {}
    if entradas is not None:
        for e in entradas:
            v = Decimal(str(e['valor'])) * (-1 if e.get('natureza') == 'C' else 1)
            linhas.setdefault(str(e['codigo']), {})[e['competencia']] = v
    else:
        for a in registro.get('accounts', []):
            linhas[str(a['code'])] = {k: D(v) for k, v in a['values'].items()}
    periodos = list(registro.get('periods') or sorted({p for m in linhas.values() for p in m}))
    fora = [c for c in linhas if c not in plano]
    if fora:
        avisos.append(f'{len(fora)} conta(s) do Comparativo não estão no plano do Hub e ficam fora da DRE.')
    out = []
    por_cls = {}
    for code, vals in linhas.items():
        p = plano.get(code)
        if not p:
            continue
        cls = p['class_code']
        por_cls[cls] = code
        out.append({'code': code, 'cls': cls, 'desc': p['description'], 'level': cls.count('.') + 1,
                    'analytic': p['analytical'], 'values': {k: _s(vals.get(k)) for k in periodos},
                    'total': _s(sum((vals.get(k) or Z for k in periodos), Z))})
    out.sort(key=lambda r: [int(x) if x.isdigit() else x for x in r['cls'].split('.')])
    # analítica de fato = sem filhos presentes (o plano pode marcar diferente do relatório)
    from hierarquia import com_filhas
    pais = com_filhas(r['cls'] for r in out)
    for r in out:
        r['leaf'] = r['cls'] not in pais
    descs = {r['cls']: r['desc'] for r in out}
    for r in out:
        partes = r['cls'].split('.')
        anc = [descs.get('.'.join(partes[:i]), '') for i in range(1, len(partes))]
        r['parent'] = next(('.'.join(partes[:i]) for i in range(len(partes) - 1, 0, -1) if '.'.join(partes[:i]) in descs), None)
        r['bucket'] = bucket(r['cls'], r['desc'], anc, r['code'], mapa) if r['leaf'] else None
    # DRE mensal
    meses = {}
    for m in periodos:
        base = defaultdict(lambda: Z)
        presentes = set()
        for r in out:
            if r['bucket'] and r['values'].get(m) is not None:
                base[r['bucket']] += _natural(r['bucket'], Decimal(r['values'][m]))
                presentes.add(r['bucket'])
        meses[m] = montar_dre({k: base[k] for k in presentes})
    grupos = {r['cls'].split('.')[0] for r in out if r['bucket']}
    dre = []
    for k, rot, tipo, sinal in LINHAS:
        vals = {m: meses[m].get(k) for m in periodos}
        if tipo == 'base' and all(v is None for v in vals.values()):
            continue
        if k in DEPENDE_DE_CUSTOS and '4' not in grupos:
            continue      # sem custos/despesas no relatório, "lucro" seria só a receita
        dre.append({'key': k, 'label': rot, 'kind': tipo, 'sign': sinal, 'values': {m: _s(v) for m, v in vals.items()},
                    'total': _s(sum((v or Z for v in vals.values()), Z))})
    return {'filename': registro.get('filename', ''), 'start': registro.get('start'), 'end': registro.get('end'),
            'scope': registro.get('scope'), 'periods': periodos, 'lines': out, 'dre': dre,
            'coverage': {'receitas': '3' in grupos, 'custos_despesas': '4' in grupos},
            'warnings': avisos}


# ------------------------------------------------------------------ Balancete

ESTRUTURA = [('ativo', '1'), ('ac', '1.1'), ('anc', '1.2'), ('passivo', '2'), ('pc', '2.1'), ('pnc', '2.2'), ('pl', '2.3'),
             ('receitas', '3'), ('custos_despesas', '4')]


def _nat_saldo(cls, v):
    """Saldo no sentido natural: ativo devedor +; passivo/PL credor +."""
    return v if cls.split('.')[0] in ('1', '4') else -v


def balancete(registro, mapa=None):
    rows = registro.get('rows') or []
    by = {str(r['classificacao']): r for r in rows}
    linhas = []
    for r in rows:
        cls = str(r['classificacao'])
        linhas.append({'code': str(r['codigo']), 'cls': cls, 'desc': r['descricao'], 'level': cls.count('.') + 1,
                       'prev': r.get('saldo_anterior_relatorio'), 'debit': r.get('debito'), 'credit': r.get('credito'),
                       'curr': r.get('saldo_atual'), 'in_plan': bool(r.get('plan_match'))})
    from hierarquia import com_filhas
    pais = com_filhas(l['cls'] for l in linhas)
    for l in linhas:
        l['leaf'] = l['cls'] not in pais

    def val(cls, campo):
        r = by.get(cls)
        if not r:
            return None
        v = D(r.get(campo))
        return None if v is None else _nat_saldo(cls, v)

    def filho(pai, padrao):
        for l in linhas:
            if l['cls'].startswith(pai + '.') and l['cls'].count('.') == pai.count('.') + 1 and re.search(padrao, l['desc'], re.I):
                return l['cls']
        return None

    # v3.0.100: grupos de 2º nível pelo nome quando o plano não segue 1.1/1.2/2.1/2.2/2.3 (ex.: 1.3 ATIVO NÃO CIRCULANTE)
    nc = r'N[ÃA]O[\s-]+CIRCULANTE'
    cls_de = dict(ESTRUTURA)
    cls_de['ac'] = filho('1', r'^(ATIVO\s+)?CIRCULANTE') or '1.1'
    cls_de['anc'] = filho('1', nc) or '1.2'
    cls_de['pc'] = filho('2', r'^(PASSIVO\s+)?CIRCULANTE') or '2.1'
    cls_de['pnc'] = filho('2', nc) or '2.2'
    cls_de['pl'] = filho('2', r'PATRIM[ÔO]NIO') or '2.3'
    disp, est, rlp = filho(cls_de['ac'], r'DISPON'), filho(cls_de['ac'], r'ESTOQUE'), filho(cls_de['anc'], r'REALIZ')
    estrutura = {}
    for campo, rot in (('prev', 'saldo_anterior_relatorio'), ('curr', 'saldo_atual')):
        e = {k: val(cls_de[k], rot) for k, _ in ESTRUTURA}
        e['disponivel'] = val(disp, rot) if disp else None
        e['estoques'] = val(est, rot) if est else None
        e['rlp'] = val(rlp, rot) if rlp else None
        estrutura[campo] = e
    # resultado do período (ainda não levado ao PL): receitas − custos/despesas pelo saldo
    for campo in ('prev', 'curr'):
        e = estrutura[campo]
        e['resultado_periodo'] = (e['receitas'] - e['custos_despesas']) if e['receitas'] is not None and e['custos_despesas'] is not None else None
    # DRE acumulada no período: movimento (débito − crédito) das analíticas de resultado
    base, presentes = defaultdict(lambda: Z), set()
    descs = {l['cls']: l['desc'] for l in linhas}
    for l in linhas:
        if not l['leaf'] or l['cls'].split('.')[0] not in ('3', '4'):
            continue
        partes = l['cls'].split('.')
        b = bucket(l['cls'], l['desc'], [descs.get('.'.join(partes[:i]), '') for i in range(1, len(partes))], l['code'], mapa)
        d, c = D(l['debit']), D(l['credit'])
        if b and d is not None and c is not None:
            base[b] += _natural(b, d - c); presentes.add(b)
    dre_ytd = montar_dre({k: base[k] for k in presentes}) if presentes else {}
    if not any(l['cls'].split('.')[0] == '4' and l['leaf'] for l in linhas):
        dre_ytd = {k: v for k, v in dre_ytd.items() if k not in DEPENDE_DE_CUSTOS}
    meta = registro.get('metadata') or {}
    return {'filename': registro.get('filename', ''), 'saved_at': registro.get('saved_at'), 'start': meta.get('start'),
            'end': meta.get('end'), 'scope': meta.get('scope'), 'complete': meta.get('complete', True),
            'unmapped': meta.get('unmapped_count', 0), 'rows': linhas,
            'structure': {k: {kk: _s(vv) for kk, vv in v.items()} for k, v in estrutura.items()},
            'dre_ytd': {k: _s(v) for k, v in dre_ytd.items()},
            'indicators': indicadores(estrutura, dre_ytd), 'alerts': registro.get('alerts') or []}


def _div(a, b):
    if a is None or b is None or b == 0:
        return None
    return a / b


def indicadores(est, dre):
    """Cada indicador: valor no fim e no início do período, fórmula e leitura simples."""
    def calc(e):
        pc, pnc, ac = e.get('pc'), e.get('pnc'), e.get('ac')
        exig = (pc + pnc) if pc is not None and pnc is not None else None
        return {
            'liquidez_corrente': _div(ac, pc),
            'liquidez_seca': _div(ac - e['estoques'], pc) if ac is not None and e.get('estoques') is not None else None,
            'liquidez_imediata': _div(e.get('disponivel'), pc),
            'liquidez_geral': _div((ac + (e.get('rlp') or Z)) if ac is not None else None, exig),
            'endividamento': _div(exig, e.get('ativo')),
            'composicao_endividamento': _div(pc, exig),
        }
    fim, ini = calc(est['curr']), calc(est['prev'])
    rl = dre.get('receita_liquida') if dre else None
    fim['margem_bruta'] = _div(dre.get('lucro_bruto'), rl) if dre else None
    fim['margem_liquida'] = _div(dre.get('resultado'), rl) if dre else None
    DEF = {
        'liquidez_corrente': ('Liquidez corrente', 'Ativo circulante ÷ Passivo circulante', 'x', 'maior',
                              'Quanto a empresa tem a receber/realizar no curto prazo para cada R$ 1 de dívida de curto prazo.'),
        'liquidez_seca': ('Liquidez seca', '(Ativo circulante − Estoques) ÷ Passivo circulante', 'x', 'maior',
                          'Mesma leitura da corrente, sem contar com a venda dos estoques.'),
        'liquidez_imediata': ('Liquidez imediata', 'Disponível ÷ Passivo circulante', 'x', 'maior',
                              'Quanto do curto prazo o caixa e os bancos pagariam hoje.'),
        'liquidez_geral': ('Liquidez geral', '(Ativo circulante + Realizável a longo prazo) ÷ (Passivo circulante + não circulante)', 'x', 'maior',
                           'Capacidade de pagar todas as dívidas com o que a empresa tem a realizar.'),
        'endividamento': ('Endividamento geral', '(Passivo circulante + não circulante) ÷ Ativo total', '%', 'menor',
                          'Parte do ativo financiada por terceiros.'),
        'composicao_endividamento': ('Dívida de curto prazo', 'Passivo circulante ÷ (Passivo circulante + não circulante)', '%', 'menor',
                                     'Quanto das dívidas vence em até 12 meses.'),
        'margem_bruta': ('Margem bruta', 'Lucro bruto ÷ Receita líquida (acumulado do período)', '%', 'maior',
                         'O que sobra da receita depois dos custos.'),
        'margem_liquida': ('Margem líquida', 'Resultado líquido ÷ Receita líquida (acumulado do período)', '%', 'maior',
                           'O que sobra da receita depois de tudo.'),
    }
    out = []
    for k, (rot, formula, unidade, melhor, leitura) in DEF.items():
        a, b = fim.get(k), ini.get(k)
        if a is None:
            continue
        q = Decimal('0.0001')
        out.append({'key': k, 'label': rot, 'formula': formula, 'unit': unidade, 'better': melhor, 'reading': leitura,
                    'value': str(a.quantize(q)), 'start': str(b.quantize(q)) if b is not None else None})
    return out


# ------------------------------------------------------------------ rota

def _reanalisar_natureza(registro, plano):
    """v3.0.25: os alertas de natureza ficam gravados na importação do balancete. Aqui eles são refeitos com a regra
    atual e o plano atual, para que um balancete já importado também ganhe correções da regra (ex.: Lucros
    Acumulados credora). Só os alertas de natureza são trocados; os demais continuam como foram gravados."""
    try:
        from radar_v1 import analyze
        lista = [{'code': c, 'class_code': p['class_code'], 'description': p['description'], 'analytical': p['analytical']}
                 for c, p in plano.items()]
        novos = analyze(registro.get('rows') or [], lista)
        regras = ('NATUREZA_INVERTIDA', 'PREJUIZO_ACUMULADO')
        registro['alerts'] = [a for a in (registro.get('alerts') or []) if a.get('rule') not in regras] + [a for a in novos if a['rule'] in regras]
    except Exception:
        pass            # sem reanálise, vale o que foi gravado
    return registro


@router.get('/company/{company_id}/radar')
def radar(company_id: str, req: Request):
    _local(req, False)
    cid = only(company_id)
    version = ensure_plan(cid)['version_id']
    with _db() as db:
        cnpj, nome = company_record(db, cid)
        plano = _plano(db, cid, version)
        from hub_v1 import tables
        tables(db)
        bal = db.execute("SELECT result_json FROM analysis_v1 WHERE company_id=? AND plan_version=? AND kind='balancete' ORDER BY created_at DESC LIMIT 1",
                         (cid, version)).fetchone()
        try:
            cmp_row = db.execute('SELECT result_json FROM v082_movement_results WHERE company_id=? AND plan_version=? ORDER BY created_at DESC LIMIT 1',
                                 (cid, version)).fetchone()
        except Exception:
            cmp_row = None
        hist = [json.loads(x[0]) for x in db.execute("SELECT result_json FROM analysis_v1 WHERE company_id=? AND plan_version=? AND kind='balancete' ORDER BY created_at",
                                                     (cid, version))]
        from demonstrativos_v1 import _schema as _demo_schema
        _demo_schema(db)
        mapa = dict(db.execute('SELECT code,line FROM dre_map_v1 WHERE company_id=?', (cid,)).fetchall())
    reg_bal = json.loads(bal[0]) if bal else None
    if reg_bal:
        reg_bal = _reanalisar_natureza(reg_bal, plano)
    out = {'company': {'id': cid, 'cnpj': cnpj, 'name': nome}, 'plan_count': len(plano),
           'balancete': balancete(reg_bal, mapa) if reg_bal else None,
           'comparativo': comparativo(cid, plano, json.loads(cmp_row[0]), mapa) if cmp_row else None}
    from radar_history import series_from_audits
    h = series_from_audits(hist)
    out['history'] = h if h.get('status') == 'OK' and len(h.get('periods', [])) >= 2 else None
    out['check'] = conferencia(out['balancete'], out['comparativo'])
    return out


def conferencia(bal, cmp):
    """Comparativo (soma dos meses) × Balancete (movimento do período), por grupo de resultado."""
    if not bal or not cmp:
        return None
    if (bal.get('start'), bal.get('end')) and cmp.get('periods'):
        ini = cmp['periods'][0]; fim = cmp['periods'][-1]
        b_ini = '-'.join(reversed(str(bal['start']).split('/')[1:])) if bal.get('start') else None
        b_fim = '-'.join(reversed(str(bal['end']).split('/')[1:])) if bal.get('end') else None
        if (b_ini, b_fim) != (ini, fim):
            return {'status': 'PERIODOS_DIFERENTES', 'detail': f'Balancete {bal.get("start")} a {bal.get("end")} e Comparativo {ini} a {fim}: a conferência exige o mesmo período.'}
    itens = []
    tops = {l['cls']: l for l in bal['rows'] if l['level'] == 1}
    for g, rot in (('3', 'Receitas'), ('4', 'Custos e despesas')):
        linha = next((l for l in cmp['lines'] if l['cls'] == g), None)
        b = tops.get(g)
        if not linha or not b:
            continue
        sinal = -1 if g == '3' else 1          # sentido natural: receita positiva
        soma = (D(linha['total']) or Z) * sinal
        mov = ((D(b['debit']) or Z) - (D(b['credit']) or Z)) * sinal
        itens.append({'group': g, 'label': rot, 'comparativo': _s(soma), 'balancete': _s(mov), 'ok': soma == mov})
    if not itens:
        return None
    return {'status': 'OK' if all(i['ok'] for i in itens) else 'DIVERGENTE', 'items': itens}
