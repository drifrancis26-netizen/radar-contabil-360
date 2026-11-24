"""Demonstrativos contábeis — DRE montada a partir de um Balancete escolhido pelo contador.

Estrutura (Lei 6.404/76, art. 187, com a redação da Lei 11.941/09; CPC 26 (R1) item 82,
despesas por função conforme itens 99 e 103):

  Receita operacional bruta
  (−) Deduções: devoluções/abatimentos e tributos sobre vendas      → Receita líquida
  (−) Custo das mercadorias/produtos/serviços vendidos                → Lucro bruto
  (−) Despesas com vendas, gerais e administrativas, tributárias,
  (±) outras receitas e despesas operacionais, equivalência patrimonial
                                                                      → Resultado antes do resultado financeiro
  (±) Receitas e despesas financeiras                                 → Resultado antes dos tributos sobre o lucro
  (−) IRPJ e CSLL (corrente e diferido)                               → Resultado das operações continuadas
  (±) Operações descontinuadas
  (−) Participações (art. 187, VI)                                    → Lucro (prejuízo) líquido do período

Valores do período = débitos − créditos das contas analíticas de resultado no intervalo do
Balancete (serve para mês, trimestre, semestre, ano ou qualquer intervalo). Cada conta cai numa
linha por regra (descrições da hierarquia) e o contador pode trocar a linha de qualquer conta;
a escolha fica gravada para a empresa. Somente leitura sobre os relatórios; Decimal sempre.
"""
from __future__ import annotations
import io
import json
import re
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import Response

import hub_api
import dre_cpc51_v319 as CPC51
from hub_api import _db, _local
from hub_setup import only, company_record
from hub_v08 import ensure_plan
from hub_setup import make_tables, company_record

router = APIRouter(prefix='/api/v13')
Z = Decimal(0)

# chave, rótulo, efeito no resultado (+1 aumenta, −1 diminui), grupo de apresentação
LINHAS = [
    ('receita_bruta', 'Receita operacional bruta', 1, 'receita'),
    ('devolucoes', 'Devoluções, abatimentos e descontos incondicionais', -1, 'deducoes'),
    ('impostos_vendas', 'Tributos sobre vendas e serviços', -1, 'deducoes'),
    ('custos', 'Custo das mercadorias, produtos e serviços vendidos', -1, 'custos'),
    ('desp_vendas', 'Despesas com vendas', -1, 'operacionais'),
    ('desp_admin', 'Despesas gerais e administrativas', -1, 'operacionais'),
    ('desp_tributarias', 'Despesas tributárias', -1, 'operacionais'),
    ('outras_receitas', 'Outras receitas operacionais', 1, 'operacionais'),
    ('outras_despesas', 'Outras despesas operacionais', -1, 'operacionais'),
    ('equivalencia', 'Resultado de equivalência patrimonial', 1, 'operacionais'),
    ('rec_fin', 'Receitas financeiras', 1, 'financeiro'),
    ('desp_fin', 'Despesas financeiras', -1, 'financeiro'),
    ('ir_csll', 'Imposto de renda e contribuição social', -1, 'tributos'),
    ('descontinuadas', 'Resultado de operações descontinuadas', 1, 'descontinuadas'),
    ('participacoes', 'Participações no resultado', -1, 'participacoes'),
]
EFEITO = {k: e for k, _, e, _ in LINHAS}
ROTULO = {k: r for k, r, _, _ in LINHAS}
RECEITA_TIPO = {k for k, _, e, _ in LINHAS if e > 0}

# demonstração: (tipo, chave/rotulo, linhas que soma)
ESTRUTURA = [
    ('linha', 'receita_bruta'),
    ('titulo', 'Deduções da receita bruta'), ('linha', 'devolucoes'), ('linha', 'impostos_vendas'),
    ('total', 'Receita operacional líquida', ['receita_bruta', 'devolucoes', 'impostos_vendas']),
    ('linha', 'custos'),
    ('total', 'Lucro bruto', ['receita_bruta', 'devolucoes', 'impostos_vendas', 'custos']),
    ('titulo', 'Receitas (despesas) operacionais'), ('linha', 'desp_vendas'), ('linha', 'desp_admin'), ('linha', 'desp_tributarias'),
    ('linha', 'outras_receitas'), ('linha', 'outras_despesas'), ('linha', 'equivalencia'),
    ('total', 'Resultado antes do resultado financeiro', 'ate_operacional'),
    ('titulo', 'Resultado financeiro'), ('linha', 'rec_fin'), ('linha', 'desp_fin'),
    ('total', 'Resultado antes dos tributos sobre o lucro', 'ate_financeiro'),
    ('linha', 'ir_csll'),
    ('total', 'Resultado líquido das operações continuadas', 'ate_tributos'),
    ('linha', 'descontinuadas'), ('linha', 'participacoes'),
    ('total', 'Lucro (prejuízo) líquido do período', 'tudo'),
]
ACUM = {
    'ate_operacional': ['receita_bruta', 'devolucoes', 'impostos_vendas', 'custos', 'desp_vendas', 'desp_admin', 'desp_tributarias', 'outras_receitas', 'outras_despesas', 'equivalencia'],
}
ACUM['ate_financeiro'] = ACUM['ate_operacional'] + ['rec_fin', 'desp_fin']
ACUM['ate_tributos'] = ACUM['ate_financeiro'] + ['ir_csll']
ACUM['tudo'] = ACUM['ate_tributos'] + ['descontinuadas', 'participacoes']


def D(v):
    try:
        return Decimal(str(v).replace(',', '.'))
    except (InvalidOperation, TypeError, ValueError):
        return None


def _s(v):
    return None if v is None else str(Decimal(v).quantize(Decimal('0.01')))


def linha_padrao(cls, desc, ancestrais):
    """Linha da DRE para uma conta analítica de resultado (regras pela hierarquia, da mais
    específica para a mais geral; o nome do grupo de 1º nível não classifica)."""
    cadeia = [desc] + list(reversed(ancestrais[1:]))
    t = ' | '.join(x.upper() for x in cadeia if x)
    grupo = cls.split('.')[0]
    def tem(*pp):
        return any(re.search(p, t) for p in pp)
    if tem(r'DESCONTINUAD'):
        return 'descontinuadas'
    if tem(r'EQUIVAL[EÊ]NCIA PATRIM'):
        return 'equivalencia'
    if tem(r'PARTICIPA[ÇC](?:[AÃ]O|[OÕ]ES) (?:DE|NO|NOS|DOS) (?:EMPREGADOS|ADMINISTRADORES|DEB[EÊ]NTURES|PARTES BENEFICI)', r'PARTICIPA[ÇC][OÕ]ES ESTATUT'):
        return 'participacoes'
    if tem(r'IMPOSTO DE RENDA', r'\bIRPJ\b', r'CONTRIBUI[ÇC][AÃ]O SOCIAL S(?:OBRE|/) ?(?:O )?LUCRO', r'\bCSLL\b', r'PROVIS[AÃ]O PARA (?:IR|O IMPOSTO)') and not tem(r'RETID', r'A RECUPERAR', r'S/ ?VENDAS|SOBRE VENDAS|SOBRE FATURAMENTO'):
        return 'ir_csll'
    if grupo == '3' or tem(r'RECEITA'):
        if tem(r'DEVOLU', r'ABATIMENTO', r'CANCELAMENTO', r'DESCONTOS? INCONDICION', r'VENDAS CANCELADAS'):
            return 'devolucoes'
        if tem(r'\(-\)', r'DEDU[ÇC]', r'\bICMS\b', r'\bISS\b', r'\bISSQN\b', r'\bPIS\b', r'\bCOFINS\b', r'\bIPI\b', r'SIMPLES NACIONAL', r'\bDAS\b', r'IMPOSTOS? (?:SOBRE|S/) ?(?:AS )?VENDAS', r'IMPOSTOS INCIDENTES'):
            return 'impostos_vendas'
        if tem(r'FINANCEIR', r'RENDIMENTO', r'JUROS', r'DESCONTOS? OBTIDO', r'VARIA[ÇC][AÃ]O CAMBIAL ATIVA', r'VARIA[ÇC][OÕ]ES MONET[AÁ]RIAS ATIVAS'):
            return 'rec_fin'
        # v3.0.174: grupo de nome composto ("RECEITAS DE SERVIÇOS E OUTRAS RECEITAS") não torna "outras" as receitas de
        #   serviço que estão dentro dele; só vale "OUTRAS RECEITAS" que não venha depois de " E "
        if tem(r'(?<! E )OUTRAS RECEITAS', r'N[AÃ]O OPERACION', r'IMOBILIZADO', r'ALIENA[ÇC]', r'RECUPERA[ÇC][AÃ]O DE DESPESA', r'REVERS[AÃ]O'):
            return 'outras_receitas'
        return 'receita_bruta'
    # grupo de custos e despesas
    if tem(r'\bCUSTOS?\b', r'\bCMV\b', r'\bCPV\b', r'\bCSP\b'):
        return 'custos'
    if tem(r'FINANCEIR', r'JUROS', r'TARIFA', r'DESPESAS BANC', r'IOF', r'DESCONTOS? CONCEDID', r'VARIA[ÇC][AÃ]O CAMBIAL PASSIVA', r'VARIA[ÇC][OÕ]ES MONET[AÁ]RIAS PASSIVAS', r'MULTAS? DE MORA'):
        return 'desp_fin'
    if tem(r'TRIBUT[AÁ]RI', r'IMPOSTOS E TAXAS', r'IMPOSTOS, TAXAS', r'TAXAS E CONTRIBUI', r'\bIPTU\b', r'\bIPVA\b'):
        return 'desp_tributarias'
    if tem(r'COM VENDAS', r'COMERCIA', r'COMISS[OÕ]ES S', r'PROPAGANDA', r'PUBLICIDADE', r'FRETES? (?:S/|SOBRE) VENDAS', r'MARKETING'):
        return 'desp_vendas'
    if tem(r'OUTRAS DESPESAS', r'N[AÃ]O OPERACION', r'PERDA', r'BAIXA DE (?:BENS|IMOBILIZ)'):
        return 'outras_despesas'
    return 'desp_admin'


def tipo_periodo(ini, fim):
    """'Mensal', '2º trimestre de 2026', 'Anual 2026', ... a partir de datas DD/MM/AAAA."""
    try:
        a = datetime.strptime(ini, '%d/%m/%Y').date(); b = datetime.strptime(fim, '%d/%m/%Y').date()
    except (TypeError, ValueError):
        return 'Período'
    meses = (b.year - a.year) * 12 + b.month - a.month + 1
    inteiro = a.day == 1 and (b.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1) == b
    MES = ['janeiro', 'fevereiro', 'março', 'abril', 'maio', 'junho', 'julho', 'agosto', 'setembro', 'outubro', 'novembro', 'dezembro']
    if inteiro and meses == 1:
        return f'Mensal · {MES[a.month - 1]} de {a.year}'
    if inteiro and meses == 3 and a.month in (1, 4, 7, 10):
        return f'{(a.month - 1) // 3 + 1}º trimestre de {a.year}'
    if inteiro and meses == 6 and a.month in (1, 7):
        return f'{1 if a.month == 1 else 2}º semestre de {a.year}'
    if inteiro and meses == 12 and a.month == 1:
        return f'Exercício de {a.year}'
    if inteiro and a.month == 1 and a.year == b.year:
        return f'Acumulado de janeiro a {MES[b.month - 1]} de {b.year}'
    return f'{meses} meses' if inteiro else 'Período'


# ------------------------------------------------------------------ armazenamento

def _schema(db):
    from hub_v1 import tables
    from hub_v08 import _movement_table
    tables(db); _movement_table(db); CPC51.schema(db)
    db.execute('''CREATE TABLE IF NOT EXISTS dre_map_v1 (company_id TEXT NOT NULL, code TEXT NOT NULL, line TEXT NOT NULL,
        updated_at TEXT NOT NULL, PRIMARY KEY(company_id,code))''')
    db.execute('''CREATE TABLE IF NOT EXISTS dre_settings_v1 (company_id TEXT PRIMARY KEY, settings_json TEXT NOT NULL, updated_at TEXT NOT NULL)''')
    db.execute('''CREATE TABLE IF NOT EXISTS reports_audit_v1 (company_id TEXT NOT NULL, action TEXT NOT NULL, detail_json TEXT NOT NULL, at TEXT NOT NULL)''')


def _now():
    return datetime.now(timezone.utc).isoformat()


def _plan_active_or_empty(cid):
    # Um Balancete SOULMV auto-descritivo pode gerar DRE sem Plano Domínio.
    with _db() as db:
        make_tables(db); company_record(db,cid)
        v=db.execute('SELECT id FROM plan_versions WHERE company_id=? ORDER BY created_at DESC LIMIT 1',(cid,)).fetchone()
    return v[0] if v else '__SEM_PLANO_DOMINIO__'

def _balancetes(db, cid, version):
    out = []
    for rid, fn, js, at in db.execute("SELECT id,filename,result_json,created_at FROM analysis_v1 WHERE company_id=? AND (plan_version=? OR plan_version LIKE 'SOULMV:%') AND kind='balancete' ORDER BY created_at DESC", (cid, version)):
        d = json.loads(js); m = d.get('metadata') or {}
        out.append({'id': rid, 'filename': fn, 'start': m.get('start'), 'end': m.get('end'), 'count': m.get('count') or len(d.get('rows') or []),
                    'saved_at': at, 'label': tipo_periodo(m.get('start'), m.get('end')), '_data': d})
    return out


# ------------------------------------------------------------------ DRE

def montar(registro, mapa):
    """registro: resultado salvo do Balancete. mapa: {código: linha} escolhido pelo contador."""
    rows = registro.get('rows') or []
    linhas = []
    for r in rows:
        cls = str(r.get('classificacao') or '')
        linhas.append({'code': str(r.get('codigo')), 'cls': cls, 'desc': r.get('descricao', ''), 'debit': D(r.get('debito')), 'credit': D(r.get('credito')),
                       'analitica': r.get('analitica')})
    clss = [l['cls'] for l in linhas]
    descs = {l['cls']: l['desc'] for l in linhas}
    tops = {l['cls']: l for l in linhas if '.' not in l['cls']}
    # grupos de resultado: 3 e 4 por padrão; outros grupos de 1º nível só se o nome indicar resultado
    grupos = {g for g, l in tops.items() if g in ('3', '4') or (re.search(r'RESULTADO|RECEITA|CUSTO|DESPESA', l['desc'].upper()) and not re.search(r'ATIVO|PASSIVO|PATRIM', l['desc'].upper()))}
    contas, avisos = [], []
    cls_set = set(clss)
    from hierarquia import com_filhas
    pais_clss = com_filhas(clss)
    orfas = []
    for l in linhas:
        g = l['cls'].split('.')[0]
        if g not in grupos:
            continue
        # analítica = o que o plano aprovado diz; sem plano, pela classificação (sem filhas no Balancete).
        # Isso importa quando o plano da Domínio tem analítica fora da hierarquia (ex.: 3.1.7.01.002 sem 3.1.7 e
        # 3.1.7.01, impressa sob 3.1.6): pela classificação o grupo 3.1.6 pareceria analítico e contaria em dobro.
        if l['analitica'] == 'NAO':
            continue
        if l['analitica'] != 'SIM' and l['cls'] in pais_clss:
            continue
        if l['analitica'] == 'SIM' and '.' in l['cls'] and l['cls'].rsplit('.', 1)[0] not in cls_set and l['debit'] is not None and (l['debit'] or l['credit']):
            orfas.append(l)
        if l['debit'] is None or l['credit'] is None:
            continue
        mov = l['debit'] - l['credit']
        if mov == 0:
            continue
        partes = l['cls'].split('.')
        anc = [descs.get('.'.join(partes[:i]), '') for i in range(1, len(partes))]
        padrao = linha_padrao(l['cls'], l['desc'], anc)
        escolhida = mapa.get(l['code']) if mapa.get(l['code']) in EFEITO else None
        linha = escolhida or padrao
        efeito = -mov   # crédito aumenta o resultado
        contas.append({'code': l['code'], 'cls': l['cls'], 'desc': l['desc'], 'line': linha, 'default': padrao, 'custom': bool(escolhida),
                       'effect': efeito, 'parent': ' › '.join(a for a in anc[1:] if a)})
    soma = {k: Z for k in EFEITO}
    presentes = set()
    for c in contas:
        soma[c['line']] += c['effect']; presentes.add(c['line'])
    # conferência: resultado pelos grupos (sintéticas do Balancete) × soma das analíticas
    pelo_grupo = sum((-(tops[g]['debit'] - tops[g]['credit']) for g in grupos if tops[g]['debit'] is not None and tops[g]['credit'] is not None), Z)
    total = sum(soma.values(), Z)
    fonte = (registro.get('metadata') or {}).get('source_system')
    for l in orfas[:5]:
        avisos.append(f'A conta analítica {l["cls"]} {l["desc"]} (código {l["code"]}) está fora da hierarquia do plano: o grupo '
                      f'{l["cls"].rsplit(".", 1)[0]} não existe. O Saldovera conta só a analítica. '
                      + ('Revise o plano SOULMV.' if fonte == 'SOULMV' else 'Corrija a classificação no plano de contas do sistema contábil.'))
    # encerramento do exercício (zeramento) dentro do período: receitas e despesas se anulam
    for g in grupos:
        t = tops[g]
        if t['debit'] and t['credit'] and abs(t['debit'] - t['credit']) <= Decimal('0.001') * max(t['debit'], t['credit']):
            avisos.append(f'O grupo {g} ({t["desc"]}) tem débitos e créditos iguais no período: o Balancete parece incluir o encerramento do exercício. Gere o Balancete sem o zeramento das contas de resultado para a DRE.')
    # cobertura: sem receitas OU sem custos/despesas, "lucro" seria só um dos lados
    cobertura = {'receitas': any(EFEITO[k] > 0 for k in presentes if k not in ('equivalencia', 'descontinuadas')),
                 'custos_despesas': any(EFEITO[k] < 0 and k not in ('devolucoes', 'impostos_vendas') for k in presentes)}
    if not cobertura['custos_despesas']:
        avisos.insert(0, 'O Balancete não traz contas de custos e despesas com movimento no período: a DRE para na receita líquida e não pode ser emitida. Gere o Balancete com todos os grupos de resultado.')
    if not cobertura['receitas']:
        avisos.insert(0, 'O Balancete não traz contas de receita com movimento no período: confira se todos os grupos de resultado foram exportados.')
    completa = cobertura['receitas'] and cobertura['custos_despesas']
    return {'sums': soma, 'present': presentes, 'accounts': contas, 'coverage': cobertura, 'complete': completa,
            'check': {'by_groups': pelo_grupo, 'by_accounts': total, 'ok': pelo_grupo == total},
            'groups': sorted(grupos), 'warnings': avisos}


def demonstracao(base, comp=None):
    """Linhas da DRE para apresentar. Linhas sem valor em nenhum período ficam de fora."""
    def val(s, chave):
        return s['sums'][chave]
    rl = lambda s: sum((s['sums'][k] for k in ('receita_bruta', 'devolucoes', 'impostos_vendas')), Z)
    out = []
    pend_titulo = None
    so_receita = not base['coverage']['custos_despesas'] and not (comp and comp['coverage']['custos_despesas'])
    for item in ESTRUTURA:
        if so_receita and out and out[-1].get('label') == 'Receita operacional líquida':
            break      # sem custos e despesas, nada abaixo da receita líquida é verdadeiro
        kind = item[0]
        if kind == 'titulo':
            pend_titulo = item[1]; continue
        if kind == 'linha':
            k = item[1]
            presente = k in base['present'] or (comp and k in comp['present'])
            if not presente:
                continue
            if pend_titulo:
                out.append({'kind': 'title', 'label': pend_titulo}); pend_titulo = None
            out.append({'kind': 'line', 'key': k, 'label': ROTULO[k], 'value': val(base, k), 'compare': val(comp, k) if comp else None})
        else:
            pend_titulo = None
            rotulo, alvo = item[1], item[2]
            ks = alvo if isinstance(alvo, list) else ACUM[alvo]
            out.append({'kind': 'total', 'key': rotulo, 'label': rotulo, 'value': sum((val(base, k) for k in ks), Z),
                        'compare': sum((val(comp, k) for k in ks), Z) if comp else None, 'final': alvo == 'tudo'})
    # remove subtotais que repetem o anterior sem nenhuma linha no meio (ex.: sem financeiro)
    limpo = []
    for x in out:
        if x['kind'] == 'total' and limpo and limpo[-1]['kind'] == 'total' and not x.get('final') and x['value'] == limpo[-1]['value'] and x.get('compare') == limpo[-1].get('compare'):
            continue
        limpo.append(x)
    base_rl, comp_rl = rl(base), (rl(comp) if comp else None)
    for x in limpo:
        if x['kind'] == 'title':
            continue
        x['av'] = _s(x['value'] / base_rl * 100) if base_rl else None
        x['av_compare'] = _s(x['compare'] / comp_rl * 100) if comp and comp_rl else None
        x['ah'] = _s((x['value'] - x['compare']) / abs(x['compare']) * 100) if comp and x['compare'] else None
        x['value'] = _s(x['value']); x['compare'] = _s(x['compare']) if comp else None
    return limpo


def _ctx(db, cid, version, bal_id, cmp_id):
    bals = _balancetes(db, cid, version)
    if not bals:
        return None, None, None, bals
    base = next((b for b in bals if b['id'] == bal_id), bals[0]) if bal_id else bals[0]
    comp = next((b for b in bals if b['id'] == cmp_id), None) if cmp_id else None
    if comp and comp['id'] == base['id']:
        comp = None
    todas = dict(db.execute('SELECT code,line FROM dre_map_v1 WHERE company_id=?', (cid,)).fetchall())
    origem = (base['_data'].get('metadata') or {}).get('source_system')
    prefixo = 'SOULMV:'+str((base['_data'].get('metadata') or {}).get('source_plan') or 'SEM_PLANO')+':'
    mapa = {k[len(prefixo):]:v for k,v in todas.items() if k.startswith(prefixo)} if origem=='SOULMV' else {k:v for k,v in todas.items() if not k.startswith('SOULMV:')}
    if comp and (comp['_data'].get('metadata') or {}).get('source_system') != origem:comp=None
    return base, comp, mapa, bals


def _menos_um_ano(d):
    """'31/03/2026' -> '31/03/2025' (29/02 vira 28/02)."""
    try:
        dt = datetime.strptime(d, '%d/%m/%Y').date()
    except (TypeError, ValueError):
        return None
    try:
        return dt.replace(year=dt.year - 1).strftime('%d/%m/%Y')
    except ValueError:
        return dt.replace(year=dt.year - 1, day=28).strftime('%d/%m/%Y')


def ano_anterior(base, bals, so_fim=False):
    """Regra de comparação: o mesmo período do ano anterior (1º trimestre de 2026 × 1º trimestre de 2025).
    Para o balanço basta a mesma data final (posição em 31/03/2026 × 31/03/2025)."""
    ini, fim = _menos_um_ano(base.get('start')), _menos_um_ano(base.get('end'))
    for b in bals:
        if b['id'] != base['id'] and b.get('end') == fim and (so_fim or b.get('start') == ini):
            return b
    return None


def _escolher_comparacao(base, bals, compare, so_fim=False):
    """compare vazio/'auto' = regra (ano anterior); 'nenhum'/'inicio' = sem outro Balancete; id = escolha manual."""
    regra = ano_anterior(base, bals, so_fim)
    if compare in ('', 'auto'):
        return regra, ('ano_anterior' if regra else 'sem_regra'), regra
    if compare in ('nenhum', 'inicio'):
        return None, 'manual', regra
    comp = next((b for b in bals if b['id'] == compare and b['id'] != base['id']), None)
    return comp, 'manual', regra


@router.get('/company/{company_id}/dre')
def dre(company_id: str, req: Request, balancete: str = '', compare: str = '', modelo: str = 'classico', perfil: str = 'geral', cc: str = ''):
    _local(req, False); cid = only(company_id); version = _plan_active_or_empty(cid)
    if modelo not in ('classico', 'cpc51') or perfil not in ('geral', 'item73'):
        raise HTTPException(422, 'Modelo ou perfil da DRE inválido')
    with _db() as db:
        _schema(db)
        cnpj, nome = company_record(db, cid)
        base, comp, mapa, bals = _ctx(db, cid, version, balancete, '')
        st = db.execute('SELECT settings_json FROM dre_settings_v1 WHERE company_id=?', (cid,)).fetchone()
        # v3.0.114: DRE de um centro de custo — o "balancete" vem dos lançamentos com CC do período (dre_cc_v3114)
        cc = str(cc or '').strip()[:20]
        cc_info = None
        if cc and base:
            import dre_cc_v3114 as DCC
            nome_cc = 'Sem centro de custo' if cc == DCC.SEM else DCC.centros_nomes(db, cid).get(cc, '')
            base = {**base, '_data': DCC.registro(db, cid, version, base, cc),
                    'label': f"{base['label']} · Centro de custo {'' if cc == DCC.SEM else cc + ' '}{nome_cc}".strip()}
            cc_info = {'code': cc, 'nome': nome_cc}
            compare = 'nenhum'
    lista = [{k: v for k, v in b.items() if k != '_data'} for b in bals]
    if not base:
        return {'company': {'name': nome, 'cnpj': cnpj}, 'balancetes': lista, 'statement': None, 'settings': json.loads(st[0]) if st else {}}
    mesma_origem = [b for b in bals if CPC51.source_key(b['_data'], version) == CPC51.source_key(base['_data'], version)]
    comp, regra, sugerido = _escolher_comparacao(base, mesma_origem, compare)
    if compare not in ('', 'auto', 'nenhum', 'inicio', base['id']) and comp is None:
        raise HTTPException(422, 'Comparativo não pertence à mesma empresa, origem e plano do período atual')
    mb = montar(base['_data'], mapa)
    mc = montar(comp['_data'], mapa) if comp else None
    if cc_info:
        # um centro de custo pode não ter receita (ex.: Manutenção): a DRE dele vale mesmo sem as duas pontas
        mb['complete'] = bool(mb['accounts'])
    if modelo == 'cpc51':
        with _db() as db:
            mapping = dict(db.execute('SELECT code,line FROM dre_map_cpc51_v319 WHERE company_id=? AND source_key=?',
                           (cid, CPC51.source_key(base['_data'], version, perfil))).fetchall())
        cb = CPC51.classificar(mb, mapping)
        cc = CPC51.classificar(mc, mapping) if mc else None
        contas51 = CPC51.contas_comparadas(cb, cc)
        pendentes = sum(not a['confirmed'] for a in contas51)
        complete = mb['complete'] and mb['check']['ok'] and (mc['complete'] and mc['check']['ok'] if mc else True)
        warnings = mb['warnings'] + (base['_data'].get('metadata') or {}).get('warnings', [])
        if mc: warnings += ['Período comparado: ' + w for w in mc['warnings']]
        if pendentes: warnings.insert(0, f'Revise e confirme a classificação CPC 51 de {pendentes} conta(s), incluindo o comparativo. Impressão e Excel aguardam essa revisão.')
        return {
            'company': {'name': nome, 'cnpj': cnpj}, 'balancetes': lista,
            'base': {k: v for k, v in base.items() if k != '_data'},
            'compare': {k: v for k, v in comp.items() if k != '_data'} if comp else None,
            'compare_rule': regra, 'compare_suggest': sugerido['id'] if sugerido else None,
            'statement': CPC51.demonstracao(cb, cc, perfil), 'accounts': contas51,
            'lines': [{'key': k, 'label': r, 'effect': e, 'category': CPC51.CATEGORIAS[cat]} for k, r, e, cat in CPC51.LINHAS],
            'complete': complete and not pendentes, 'data_complete': complete, 'coverage': mb['coverage'],
            'mapping_pending_count': pendentes, 'modelo': modelo, 'perfil': perfil, 'model_note': CPC51.AVISO,
            'cc': cc_info,
            'check': {'ok': mb['check']['ok'] and mb['complete'], 'by_groups': _s(mb['check']['by_groups']),
                      'by_accounts': _s(mb['check']['by_accounts']), 'groups': mb['groups']},
            'warnings': warnings, 'source_system': (base['_data'].get('metadata') or {}).get('source_system', 'DOMINIO'),
            'preliminary': (base['_data'].get('metadata') or {}).get('source_system') == 'SOULMV',
            'settings': json.loads(st[0]) if st else {},
        }
    linhas = demonstracao(mb, mc)
    contas = [{**c, 'effect': _s(c['effect'])} for c in mb['accounts']]
    if mc:
        porc = {c['code']: c['effect'] for c in mc['accounts']}
        for c in contas:
            c['compare'] = _s(porc.get(c['code'])) if c['code'] in porc else None
    return {
        'company': {'name': nome, 'cnpj': cnpj}, 'balancetes': lista,
        'base': {k: v for k, v in base.items() if k != '_data'}, 'compare': {k: v for k, v in comp.items() if k != '_data'} if comp else None,
        'compare_rule': regra, 'compare_suggest': sugerido['id'] if sugerido else None,
        'statement': linhas, 'accounts': contas,
        'lines': [{'key': k, 'label': r, 'effect': e} for k, r, e, _ in LINHAS],
        'complete': mb['complete'] and mb['check']['ok'] and (mc['complete'] and mc['check']['ok'] if mc else True), 'coverage': mb['coverage'],
        'check': {'ok': mb['check']['ok'] and mb['complete'], 'by_groups': _s(mb['check']['by_groups']), 'by_accounts': _s(mb['check']['by_accounts']), 'groups': mb['groups']},
        'warnings': mb['warnings'] + (base['_data'].get('metadata') or {}).get('warnings',[]) + ([f'Período comparado: {w}' for w in mc['warnings']] if mc else []),
        'cc': cc_info,
        'source_system': (base['_data'].get('metadata') or {}).get('source_system','DOMINIO'),
        'preliminary': (base['_data'].get('metadata') or {}).get('source_system')=='SOULMV',
        'settings': json.loads(st[0]) if st else {},
    }


# ------------------------------------------------------------------ Balanço patrimonial

def balanco(registro, nivel=3, anterior=None):
    """Balanço patrimonial do Balancete: grupos 1 (ativo) e 2 (passivo e PL) até o nível pedido, no
    início (saldo anterior do relatório) e no fim do período. O resultado do período que ainda não foi
    levado ao PL (Balancete sem encerramento) entra numa linha própria, para o balanço fechar."""
    rows = registro.get('rows') or []
    nat = lambda cls, v: None if v is None else (v if cls.split('.')[0] in ('1', '4') else -v)
    linhas, by = [], {}
    for r in rows:
        cls = str(r.get('classificacao') or '')
        if not cls: continue
        by[cls] = r
    # coluna de comparação: saldo final de OUTRO Balancete (ex.: mesma data do ano anterior) ou,
    # sem ele, o saldo do início do período deste mesmo Balancete
    by_ant = {str(r.get('classificacao') or ''): r for r in ((anterior or {}).get('rows') or []) if r.get('classificacao')}
    def par(cls):
        r = by.get(cls)
        if anterior is not None:
            ra = by_ant.get(cls)
            a = nat(cls, D(ra.get('saldo_atual'))) if ra else None
            return a, (nat(cls, D(r.get('saldo_atual'))) if r else None)
        if not r: return None, None
        return nat(cls, D(r.get('saldo_anterior_relatorio'))), nat(cls, D(r.get('saldo_atual')))
    if anterior is not None:
        for cls, r in by_ant.items():
            by.setdefault(cls, {**r, 'saldo_atual': '0', 'saldo_anterior_relatorio': '0'})   # conta que zerou: aparece com o valor do ano anterior
    clss = sorted(by, key=lambda c: [int(x) if x.isdigit() else x for x in c.split('.')])
    from hierarquia import com_filhas
    pais_nivel = com_filhas(clss, nivel)
    for cls in clss:
        g = cls.split('.')[0]
        if g not in ('1', '2'): continue
        lvl = cls.count('.') + 1
        if lvl > nivel: continue
        a, b = par(cls)
        if not (a or b): continue          # sem saldo no início nem no fim
        linhas.append({'cls': cls, 'desc': by[cls].get('descricao', ''), 'level': lvl, 'prev': a, 'curr': b,
                       'leaf': cls not in pais_nivel})
    r3, r4 = par('3'), par('4')
    resultado = tuple((x or Z) - (y or Z) for x, y in zip(r3, r4))
    ativo, passivo = par('1'), par('2')
    total_ppl = tuple((p or Z) + r for p, r in zip(passivo, resultado))
    ok = all(a is not None and abs(a - t) < Decimal('0.01') for a, t in zip(ativo, total_ppl))
    def av(v, t): return None if v is None or not t else (v / t * 100).quantize(Decimal('0.01'))
    for l in linhas:
        l['av_prev'], l['av_curr'] = av(l['prev'], ativo[0]), av(l['curr'], ativo[1])
    meta = registro.get('metadata') or {}
    ma = (anterior or {}).get('metadata') or {}
    return {'start': ma.get('end') if anterior is not None else meta.get('start'), 'end': meta.get('end'), 'nivel': nivel,
            'comparacao': 'balancete' if anterior is not None else 'inicio', 'inicio_periodo': meta.get('start'),
            'linhas': [{**l, 'prev': _s(l['prev']), 'curr': _s(l['curr']), 'av_prev': _s(l['av_prev']), 'av_curr': _s(l['av_curr'])} for l in linhas],
            'resultado': {'prev': _s(resultado[0]), 'curr': _s(resultado[1])},
            'total_ativo': {'prev': _s(ativo[0]), 'curr': _s(ativo[1])},
            'total_passivo_pl': {'prev': _s(total_ppl[0]), 'curr': _s(total_ppl[1])},
            'check': {'ok': ok, 'diferenca': _s((ativo[1] or Z) - total_ppl[1])}}


@router.get('/company/{company_id}/balanco')
def balanco_rota(company_id: str, req: Request, balancete: str = '', nivel: int = 3, compare: str = ''):
    _local(req, False); cid = only(company_id); version = _plan_active_or_empty(cid)
    nivel = max(1, min(int(nivel), 6))
    with _db() as db:
        _schema(db)
        cnpj, nome = company_record(db, cid)
        base, comp, mapa, bals = _ctx(db, cid, version, balancete, '')
        st = db.execute('SELECT settings_json FROM dre_settings_v1 WHERE company_id=?', (cid,)).fetchone()
    if not base:
        raise HTTPException(409, 'Importe um Balancete para montar o balanço')
    comp, regra, sugerido = _escolher_comparacao(base, bals, compare, so_fim=True)
    return {'company': {'name': nome, 'cnpj': cnpj}, 'base': {k: v for k, v in base.items() if k != '_data'},
            'compare': {k: v for k, v in comp.items() if k != '_data'} if comp else None,
            'compare_rule': regra, 'compare_suggest': sugerido['id'] if sugerido else None,
            'balancetes': [{k: v for k, v in b.items() if k != '_data'} for b in bals],
            'balanco': balanco(base['_data'], nivel, comp['_data'] if comp else None), 'settings': json.loads(st[0]) if st else {}}


@router.get('/company/{company_id}/balanco.xlsx')
def balanco_xlsx(company_id: str, req: Request, balancete: str = '', nivel: int = 3, compare: str = ''):
    d = balanco_rota(company_id, req, balancete, nivel, compare)
    b = d['balanco']
    from datetime import date as _date
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    F = lambda size=10, bold=False, color='121A2B', italic=False: Font(name='Arial', size=size, bold=bold, color=color, italic=italic)
    tinta, suave = '121A2B', '636C80'
    wb = Workbook(); ws = wb.active; ws.title = 'Balanço'; ws.sheet_view.showGridLines = False
    cn = d['company']['cnpj']
    for row, txt, font in ((1, d['company']['name'], F(14, True)), (2, f'CNPJ {cn[:2]}.{cn[2:5]}.{cn[5:8]}/{cn[8:12]}-{cn[12:]}', F(9, color=suave)),
                           (4, 'Balanço Patrimonial', F(13, True)), (5, f'Posição em {b["end"]}, comparada com ' + (f'o início do período ({b["start"]})' if b.get('comparacao') == 'inicio' else b['start']), F(10)),
                           (6, 'Valores expressos em reais (R$)', F(9, italic=True, color=suave))):
        ws.merge_cells(f'A{row}:E{row}'); x = ws.cell(row, 1, txt); x.font = font; x.alignment = Alignment(horizontal='center')
    H = 8
    for j, h in enumerate(['Descrição', b['end'], 'AV %', b['start'], 'AV %'], 1):
        x = ws.cell(H, j, h); x.font = F(9.5, True, 'FFFFFF'); x.fill = PatternFill('solid', fgColor=tinta)
        x.alignment = Alignment(horizontal='left' if j == 1 else 'right', vertical='center')
    ws.row_dimensions[H].height = 24
    fmt = '#,##0.00;(#,##0.00);"–"'; pct = '0.0"%";(0.0"%");"–"'
    r = H + 1
    def put(label, vals, bold=False, indent=0, italic=False, top=False, double=False):
        nonlocal r
        x = ws.cell(r, 1, label); x.font = F(10, bold, italic=italic); x.alignment = Alignment(indent=indent)
        for j, v in enumerate(vals, 2):
            c = ws.cell(r, j, float(D(v)) if v is not None else None)
            c.number_format = fmt if j in (2, 4) else pct; c.font = F(10 if j in (2, 4) else 9, bold, suave if j in (3, 5) else tinta)
        if top:
            for j in range(1, 6):
                ws.cell(r, j).border = Border(top=Side(style='thin', color=tinta), bottom=Side(style='double', color=tinta) if double else Side())
        r += 1
    pc_ = lambda v, t: None if v is None or not D(t) else float(D(v) / D(t) * 100)
    for g, titulo in (('1', 'ATIVO'), ('2', 'PASSIVO E PATRIMÔNIO LÍQUIDO')):
        x = ws.cell(r, 1, titulo); x.font = F(10, True, suave, True); r += 1
        for l in b['linhas']:
            if l['cls'].split('.')[0] != g or l['level'] < 2: continue
            put(l['desc'], [l['curr'], l['av_curr'], l['prev'], l['av_prev']], bold=l['level'] == 2, indent=0 if l['level'] == 2 else l['level'] - 2)
        if g == '1':
            put('Total do ativo', [b['total_ativo']['curr'], 100, b['total_ativo']['prev'], 100], True, top=True, double=True)
        else:
            if D(b['resultado']['curr']) or D(b['resultado']['prev']):
                put('Resultado do período (ainda não levado ao patrimônio líquido)',
                    [b['resultado']['curr'], pc_(b['resultado']['curr'], b['total_ativo']['curr']), b['resultado']['prev'], pc_(b['resultado']['prev'], b['total_ativo']['prev'])], italic=True)
            t = b['total_passivo_pl']
            put('Total do passivo e patrimônio líquido', [t['curr'], pc_(t['curr'], b['total_ativo']['curr']), t['prev'], pc_(t['prev'], b['total_ativo']['prev'])], True, top=True, double=True)
        r += 1
    ws.cell(r, 1, 'Conferência: ' + ('o balanço fecha (ativo = passivo + PL).' if b['check']['ok'] else f'NÃO FECHA — diferença de {b["check"]["diferenca"]}.')).font = F(9, italic=True, color=suave if b['check']['ok'] else 'B42318')
    r += 2
    st = d.get('settings') or {}
    MES = ['janeiro', 'fevereiro', 'março', 'abril', 'maio', 'junho', 'julho', 'agosto', 'setembro', 'outubro', 'novembro', 'dezembro']
    hoje = _date.today()
    ws.merge_cells(f'A{r}:E{r}')
    x = ws.cell(r, 1, f"{(st.get('local') + ', ') if st.get('local') else ''}{hoje.day} de {MES[hoje.month - 1]} de {hoje.year}."); x.font = F(10); x.alignment = Alignment(horizontal='right')
    r += 4
    sig = [(st.get('responsavel') or '', st.get('cargo') or 'Responsável pela empresa'),
           (st.get('contador') or '', ' · '.join(v for v in ('Contador', st.get('crc') or '') if v))]
    for rr in (r, r + 1, r + 2): ws.merge_cells(f'B{rr}:E{rr}')
    for k, (nome_s, papel) in enumerate(sig):
        col = 1 if k == 0 else 2
        t = ws.cell(r, col, '_' * (38 if k == 0 else 30)); t.font = F(10); t.alignment = Alignment(horizontal='center')
        a = ws.cell(r + 1, col, nome_s or None); a.font = F(10, True); a.alignment = Alignment(horizontal='center')
        c = ws.cell(r + 2, col, papel); c.font = F(9, color=suave); c.alignment = Alignment(horizontal='center')
    ws.column_dimensions['A'].width = 58
    for col, wd in zip('BCDE', (20, 9, 20, 9)): ws.column_dimensions[col].width = wd
    ws.page_setup.paperSize = ws.PAPERSIZE_A4; ws.page_setup.orientation = 'portrait'
    ws.page_setup.fitToWidth = 1; ws.page_setup.fitToHeight = 1; ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.print_options.horizontalCentered = True; ws.page_margins.left = ws.page_margins.right = 0.6
    buf = io.BytesIO(); wb.save(buf)
    nome = f'Balanco_{cn}_{(b["end"] or "").replace("/", "")}.xlsx'
    return Response(buf.getvalue(), media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
                    headers={'Content-Disposition': f'attachment; filename="{nome}"'})


@router.post('/company/{company_id}/dre/map')
async def dre_map(company_id: str, req: Request):
    _local(req); cid = only(company_id)
    obj = await req.json()
    if obj.get('modelo') == 'cpc51':
        return _salvar_mapa_cpc51(cid, obj)
    if obj.get('modelo', 'classico') != 'classico':
        raise HTTPException(422, 'Modelo da DRE inválido')
    itens = obj.get('items') if isinstance(obj.get('items'), list) else [obj]
    bal_id=str(obj.get('balancete') or '')
    with _db() as db:
        source=db.execute("SELECT result_json FROM analysis_v1 WHERE company_id=? AND id=? AND kind='balancete'",(cid,bal_id)).fetchone() if bal_id else None
    source_meta=(json.loads(source[0]).get('metadata') or {}) if source else {}
    soulmv=source_meta.get('source_system')=='SOULMV'
    prefixo='SOULMV:'+str(source_meta.get('source_plan') or 'SEM_PLANO')+':'
    if not 1 <= len(itens) <= 500:
        raise HTTPException(422, 'Informe de 1 a 500 contas')
    with _db() as db:
        _schema(db)
        for it in itens:
            original=str(it.get('code') or '')
            code = (prefixo+original) if soulmv and re.fullmatch(r'\d+(?:\.\d+){0,9}',original) else re.sub(r'\D','',original) if not soulmv else ''
            if '.' in original and not soulmv:raise HTTPException(409,'Selecione o Balancete SOULMV antes de mapear contas por classificação.')
            line = str(it.get('line') or '')
            if not code:
                raise HTTPException(422, 'Conta inválida')
            if line and line not in EFEITO:
                raise HTTPException(422, 'Linha da DRE inválida')
            if line:
                db.execute('INSERT OR REPLACE INTO dre_map_v1 VALUES (?,?,?,?)', (cid, code, line, _now()))
            else:
                db.execute('DELETE FROM dre_map_v1 WHERE company_id=? AND code=?', (cid, code))
    return {'saved': len(itens)}


def _salvar_mapa_cpc51(cid, obj):
    version = _plan_active_or_empty(cid)
    perfil = obj.get('perfil', 'geral')
    if perfil not in ('geral', 'item73'):
        raise HTTPException(422, 'Perfil CPC 51 inválido')
    with _db() as db:
        _schema(db); company_record(db, cid)
        bals = _balancetes(db, cid, version)
        base = next((b for b in bals if b['id'] == obj.get('balancete')), None)
        if not base:
            raise HTTPException(422, 'Selecione um balancete desta empresa antes de classificar')
        key = CPC51.source_key(base['_data'], version, perfil)
        comp_id = obj.get('compare')
        comp = next((b for b in bals if b['id'] == comp_id and CPC51.source_key(b['_data'], version, perfil) == key), None)
        if comp_id and comp_id not in ('nenhum', base['id']) and not comp:
            raise HTTPException(422, 'Comparativo de outra origem ou empresa')
        valid = {a['code'] for b in [base, comp] if b for a in montar(b['_data'], {})['accounts']}
        itens = obj.get('items') if isinstance(obj.get('items'), list) else [obj]
        if not 1 <= len(itens) <= 500:
            raise HTTPException(422, 'Informe de 1 a 500 contas')
        # Valida o lote inteiro antes de gravar. A classificação clássica permanece intacta.
        checked = []
        for item in itens:
            code, line = str(item.get('code') or ''), str(item.get('line') or '')
            if code not in valid or (line and line not in CPC51.CHAVES):
                raise HTTPException(422, 'Conta ou linha CPC 51 inválida para os períodos selecionados')
            checked.append((code, line))
        for code, line in checked:
            if line:
                db.execute('INSERT OR REPLACE INTO dre_map_cpc51_v319 VALUES (?,?,?,?,?)', (cid, key, code, line, _now()))
            else:
                db.execute('DELETE FROM dre_map_cpc51_v319 WHERE company_id=? AND source_key=? AND code=?', (cid, key, code))
        db.execute('INSERT INTO reports_audit_v1 VALUES (?,?,?,?)', (cid, 'dre_cpc51_classificacao',
                   json.dumps({'source_key': key, 'balancete': base['id'], 'items': checked}, ensure_ascii=False), _now()))
    return {'saved': len(checked)}


@router.post('/company/{company_id}/dre/settings')
async def dre_settings(company_id: str, req: Request):
    _local(req); cid = only(company_id)
    obj = await req.json()
    s = {k: re.sub(r'\s+', ' ', str(obj.get(k) or '')).strip()[:120] for k in ('responsavel', 'cargo', 'contador', 'crc', 'local')}
    with _db() as db:
        _schema(db); company_record(db, cid)
        db.execute('INSERT OR REPLACE INTO dre_settings_v1 VALUES (?,?,?)', (cid, json.dumps(s, ensure_ascii=False), _now()))
    return {'saved': True, 'settings': s}


@router.get('/company/{company_id}/dre.xlsx')
def dre_xlsx(company_id: str, req: Request, balancete: str = '', compare: str = '', modelo: str = 'classico', perfil: str = 'geral', cc: str = ''):
    d = dre(company_id, req, balancete, compare, modelo, perfil, cc)
    if not d.get('statement'):
        raise HTTPException(409, 'Importe um Balancete para montar a DRE')
    if not d.get('complete'):
        # v3.0.19.1: a mensagem diz o motivo real do bloqueio (dados do balancete ou revisão CPC 51 pendente)
        if not d.get('data_complete', False):
            raise HTTPException(409, 'DRE incompleta: o Balancete não traz receitas e custos/despesas do período ou os '
                                     'totais não conferem. Nada foi exportado.')
        pend = int(d.get('mapping_pending_count') or 0)
        raise HTTPException(409, f'DRE CPC 51 não liberada: {pend} {"conta aguarda" if pend == 1 else "contas aguardam"} '
                                 'confirmação em Revisar classificação. Nada foi exportado.')
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.worksheet.table import Table, TableStyleInfo
    F = lambda size=10, bold=False, color='121A2B', italic=False: Font(name='Arial', size=size, bold=bold, color=color, italic=italic)
    tinta, suave, azul = '121A2B', '636C80', '2F4BD8'
    wb = Workbook(); ws = wb.active; ws.title = 'DRE'
    ws.sheet_view.showGridLines = False
    b, c = d['base'], d['compare']
    head = ['Descrição', f'{b["start"]} a {b["end"]}', 'AV %'] + ([f'{c["start"]} a {c["end"]}', 'AV %', 'AH %'] if c else [])
    ncol = len(head); last = 'ABCDEF'[ncol - 1]
    # cabeçalho centralizado, como o documento impresso
    cn = d['company']['cnpj']
    for row, txt, font in ((1, d['company']['name'], F(14, True)), (2, f'CNPJ {cn[:2]}.{cn[2:5]}.{cn[5:8]}/{cn[8:12]}-{cn[12:]}', F(9, color=suave)),
                           (4, 'Demonstração do Resultado do Exercício', F(13, True)),
                           (5, f'{b["label"]} · {b["start"]} a {b["end"]}' + (f' · comparado com {c["start"]} a {c["end"]}' if c else ''), F(10)),
                           (6, 'Valores expressos em reais (R$)' + (' · Modelo CPC 51' + (' · Exceção do item 73' if perfil == 'item73' else '') if modelo == 'cpc51' else ''), F(9, italic=True, color=suave))):
        ws.merge_cells(f'A{row}:{last}{row}'); x = ws.cell(row, 1, txt); x.font = font; x.alignment = Alignment(horizontal='center')
    if d.get('preliminary'):
        ws.merge_cells(f'A7:{last}7')
        v=ws.cell(7,1,'DRE PRELIMINAR — SOULMV: saldo total a conferir, contas incompletas ou sem vínculo com o plano devem ser revisadas antes da emissão oficial.')
        v.font=F(9,True,'9D3C17');v.alignment=Alignment(horizontal='center',wrap_text=True)
        ws.row_dimensions[7].height=29
    H = 8
    for j, h in enumerate(head, 1):
        x = ws.cell(H, j, h); x.font = F(9.5, True, 'FFFFFF'); x.fill = PatternFill('solid', fgColor=tinta)
        x.alignment = Alignment(horizontal='left' if j == 1 else 'right', vertical='center', wrap_text=True)
    ws.row_dimensions[H].height = 28
    fmt = '#,##0.00;(#,##0.00);"–"'; pct = '0.0"%";(0.0"%");"–"'
    r = H + 1
    for l in d['statement']:
        if l['kind'] == 'title':
            x = ws.cell(r, 1, l['label']); x.font = F(10, True, suave, True); ws.row_dimensions[r].height = 20; r += 1; continue
        x = ws.cell(r, 1, l['label']); x.font = F(10); x.alignment = Alignment(indent=2 if l['kind'] == 'line' else 0)
        vals = [D(l['value']), D(l['av'])] + ([D(l['compare']), D(l['av_compare']), D(l['ah'])] if c else [])
        for j, v in enumerate(vals, 2):
            x = ws.cell(r, j, float(v) if v is not None else None)
            x.number_format = fmt if j in (2, 4) else pct
            x.font = F(10) if j in (2, 4) else F(9, color=suave)
        if l['kind'] == 'total':
            for j in range(1, ncol + 1):
                ws.cell(r, j).font = F(10, True)
                ws.cell(r, j).border = Border(top=Side(style='thin', color=tinta), bottom=Side(style='double', color=tinta) if l.get('final') else Side())
        r += 1
    ws.column_dimensions['A'].width = 56
    for col in 'BCDEF': ws.column_dimensions[col].width = 20 if col in 'BD' else 9
    if modelo == 'cpc51':
        r += 1; ws.merge_cells(f'A{r}:{last}{r}')
        note = ws.cell(r, 1, CPC51.AVISO); note.font = F(9, color=suave); note.alignment = Alignment(wrap_text=True)
        ws.row_dimensions[r].height = 60
    # data e assinaturas, como no documento impresso
    st = d.get('settings') or {}
    from datetime import date as _date
    MES = ['janeiro', 'fevereiro', 'março', 'abril', 'maio', 'junho', 'julho', 'agosto', 'setembro', 'outubro', 'novembro', 'dezembro']
    hoje = _date.today()
    r += 2; ws.merge_cells(f'A{r}:{last}{r}')
    x = ws.cell(r, 1, f"{(st.get('local') + ', ') if st.get('local') else ''}{hoje.day} de {MES[hoje.month - 1]} de {hoje.year}."); x.font = F(10); x.alignment = Alignment(horizontal='right')
    r += 4
    sig = [(st.get('responsavel') or '', st.get('cargo') or 'Responsável pela empresa'),
           (st.get('contador') or '', ' · '.join(v for v in ('Contador', st.get('crc') or '') if v))]
    # duas linhas de assinatura separadas (traço em texto: não emenda de uma coluna na outra)
    for rr in (r, r + 1, r + 2): ws.merge_cells(f'B{rr}:{last}{rr}')
    for k, (nome_s, papel) in enumerate(sig):
        col = 1 if k == 0 else 2
        t = ws.cell(r, col, '_' * (38 if k == 0 else 30)); t.font = F(10, color=tinta); t.alignment = Alignment(horizontal='center')
        a = ws.cell(r + 1, col, nome_s or None); a.font = F(10, True); a.alignment = Alignment(horizontal='center')
        bcell = ws.cell(r + 2, col, papel); bcell.font = F(9, color=suave); bcell.alignment = Alignment(horizontal='center')
    ws.page_setup.paperSize = ws.PAPERSIZE_A4; ws.page_setup.orientation = 'portrait'
    ws.page_setup.fitToWidth = 1; ws.page_setup.fitToHeight = 1; ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.print_options.horizontalCentered = True
    ws.page_margins.left = ws.page_margins.right = 0.6
    # aba com a composição por conta
    w2 = wb.create_sheet('Contas'); w2.sheet_view.showGridLines = False
    w2['A1'] = d['company']['name']; w2['A1'].font = F(12, True)
    w2['A2'] = f'Composição da DRE por conta · {b["start"]} a {b["end"]}'; w2['A2'].font = F(10, color=azul)
    cab = ['Linha da DRE', 'Classificação', 'Conta', 'Código', 'Valor no resultado'] + (['Período comparado'] if c else [])
    for j, h in enumerate(cab, 1):
        x = w2.cell(4, j, h); x.font = F(9.5, True, 'FFFFFF'); x.fill = PatternFill('solid', fgColor=tinta)
        x.alignment = Alignment(horizontal='right' if j >= 4 else 'left')
    rot = {x['key']: x['label'] for x in d['lines']}
    r2 = 5
    for a in sorted(d['accounts'], key=lambda a: (list(rot).index(a['line']), a['cls'])):
        vals = [rot[a['line']], a['cls'], a['desc'], int(a['code']) if str(a['code']).isdigit() else a['code'], float(D(a['effect']))] + ([float(D(a['compare'])) if a.get('compare') else None] if c else [])
        for j, v in enumerate(vals, 1):
            x = w2.cell(r2, j, v); x.font = F(10)
            if j >= 5: x.number_format = fmt
        r2 += 1
    if r2 > 5:
        t = Table(displayName='ContasDRE', ref=f'A4:{"ABCDEF"[len(cab) - 1]}{r2 - 1}'); t.tableStyleInfo = TableStyleInfo(name='TableStyleLight1', showRowStripes=True); w2.add_table(t)
        w2.cell(r2 + 1, 3, 'Total (linhas visíveis)').font = F(10, True)
        for j in range(5, len(cab) + 1):
            col = 'ABCDEF'[j - 1]; x = w2.cell(r2 + 1, j, f'=SUBTOTAL(109,{col}5:{col}{r2 - 1})'); x.font = F(10, True); x.number_format = fmt
            x.border = Border(top=Side(style='medium', color=tinta))
    for col, wd in zip('ABCDEF', (44, 16, 46, 9, 18, 18)): w2.column_dimensions[col].width = wd
    w2.freeze_panes = 'A5'
    w2.page_setup.orientation = 'landscape'; w2.page_setup.fitToWidth = 1; w2.page_setup.fitToHeight = 0; w2.sheet_properties.pageSetUpPr.fitToPage = True
    w2.print_title_rows = '4:4'
    buf = io.BytesIO(); wb.save(buf)
    nome = f'DRE_{"CPC51_" if modelo == "cpc51" else ""}{d["company"]["cnpj"]}_{b["start"].replace("/", "")}_{b["end"].replace("/", "")}.xlsx'
    return Response(buf.getvalue(), media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
                    headers={'Content-Disposition': f'attachment; filename="{nome}"'})


# ------------------------------------------------------------------ relatórios importados

@router.get('/company/{company_id}/reports')
def reports(company_id: str, req: Request):
    _local(req, False); cid = only(company_id); version = _plan_active_or_empty(cid)
    with _db() as db:
        _schema(db)
        bals = [{k: v for k, v in b.items() if k != '_data'} for b in _balancetes(db, cid, version)]
        cmps = []
        for sha, fn, js, at in db.execute('SELECT sha256,filename,result_json,created_at FROM v082_movement_results WHERE company_id=? AND plan_version=? ORDER BY created_at DESC', (cid, version)):
            d = json.loads(js)
            cmps.append({'id': sha, 'filename': fn, 'start': d.get('start'), 'end': d.get('end'), 'periods': d.get('periods') or [], 'saved_at': at,
                         'accounts': d.get('account_count')})
    return {'balancetes': bals, 'comparativos': cmps}


@router.delete('/company/{company_id}/reports/{kind}/{report_id}')
def delete_report(company_id: str, kind: str, report_id: str, req: Request):
    """Exclui o resultado importado (o Radar e a DRE passam a usar o anterior, se houver).
    O arquivo original só é apagado quando nenhum outro registro da empresa o usa."""
    _local(req); cid = only(company_id); version = _plan_active_or_empty(cid)
    with _db() as db:
        _schema(db)
        if kind == 'balancete':
            row = db.execute("SELECT sha256,filename FROM analysis_v1 WHERE company_id=? AND id=? AND kind='balancete'", (cid, report_id)).fetchone()
            if not row:
                raise HTTPException(404, 'Balancete não encontrado nesta empresa')
            db.execute('DELETE FROM analysis_v1 WHERE company_id=? AND id=?', (cid, report_id))
            if not db.execute('SELECT 1 FROM analysis_v1 WHERE company_id=? AND sha256=?', (cid, row[0])).fetchone():
                f = hub_api.STORE / 'analysis_files' / cid / f'{row[0]}.bin'
                if f.exists():
                    f.unlink()
        elif kind == 'comparativo':
            row = db.execute('SELECT sha256,filename FROM v082_movement_results WHERE company_id=? AND sha256=? AND plan_version=?', (cid, report_id, version)).fetchone()
            if not row:
                raise HTTPException(404, 'Comparativo não encontrado nesta empresa')
            db.execute('DELETE FROM v082_movement_results WHERE company_id=? AND sha256=? AND plan_version=?', (cid, report_id, version))
            if not db.execute('SELECT 1 FROM v082_movement_results WHERE company_id=? AND sha256=?', (cid, report_id)).fetchone():
                f = hub_api.STORE / 'movement_files' / cid / f'{report_id}.pdf'
                if f.exists():
                    f.unlink()
        else:
            raise HTTPException(422, 'Tipo de relatório inválido')
        db.execute('INSERT INTO reports_audit_v1 VALUES (?,?,?,?)', (cid, 'EXCLUIR_' + kind.upper(), json.dumps({'id': report_id, 'filename': row[1]}), _now()))
    return {'deleted': True}
