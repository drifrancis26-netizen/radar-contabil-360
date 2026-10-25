"""v2.0.0 — Apuração estimada do IRPJ e da CSLL no Lucro Real (LALUR Parte A e B simplificadas).

O que faz: parte do lucro contábil antes do IR/CSLL do período e monta a memória de cálculo do LALUR:
    lucro antes do IR/CSLL (+) adições (−) exclusões = lucro ajustado
    (−) compensação de prejuízo fiscal / base negativa (até 30% do lucro ajustado)
    = lucro real / base da CSLL
    IRPJ 15% + adicional 10% sobre o que passar de R$ 20 mil por mês do período; CSLL pela alíquota da empresa
    (−) deduções (retenções, estimativas já pagas, incentivos) = valor estimado a pagar

Formas de apuração (Lei 9.430/1996, arts. 1º e 2º; RIR/2018; IN RFB 1.700/2017):
    - trimestral: cada trimestre é definitivo (adicional sobre R$ 60 mil);
    - anual com estimativas mensais: a estimativa do mês pela receita bruta × presunção, e o acumulado do ano
      (balancete de suspensão/redução), que mostra se o recolhimento do mês pode ser suspenso ou reduzido.

De onde vêm os números (regra do projeto): o resultado de um período é movimento, então vem do Comparativo de
Movimento; o Balancete só é usado quando o seu período coincide com o período apurado.

Limites assumidos e mostrados na tela: é uma ESTIMATIVA para revisão do contador, nunca guia nem lançamento.
Adições e exclusões sugeridas pelo nome das contas só contam depois de confirmadas. Os percentuais de presunção
da estimativa mensal são os básicos do art. 15 da Lei 9.249/1995 e podem ser trocados (a LC 224/2025 alterou os
percentuais para a receita acima de R$ 5 milhões/ano e está em discussão judicial). Incentivos, JCP, IR diferido
e regras setoriais (bancos, seguradoras) não são calculados: entram como ajuste ou dedução informada.
"""
from __future__ import annotations

import re
import secrets
import unicodedata
from datetime import datetime, timezone
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

from fastapi import APIRouter, HTTPException, Request

from hub_api import _db, _local
from hub_setup import company_record, only

router = APIRouter(prefix='/api/v20')
Z = Decimal('0')
C = Decimal('0.01')
FORMAS = {'trimestral': 'Trimestral', 'anual': 'Anual com estimativas mensais'}
# presunção para a estimativa mensal (art. 15 e 20 da Lei 9.249/1995): IRPJ, CSLL
ATIVIDADES = {
    'comercio_industria': ('Comércio e indústria', '8', '12'),
    'servicos': ('Prestação de serviços em geral', '32', '32'),
    'transporte_carga': ('Transporte de cargas', '8', '12'),
    'transporte_passageiros': ('Transporte de passageiros', '16', '12'),
    'servicos_hospitalares': ('Serviços hospitalares (com requisitos da lei)', '8', '12'),
    'revenda_combustiveis': ('Revenda de combustíveis', '1.6', '12'),
}
ALIQ_CSLL = ('9', '15', '20')
TIPOS = {'adicao': 'Adição', 'exclusao': 'Exclusão', 'deducao': 'Dedução do imposto'}
TRIBUTOS = {'ambos': 'IRPJ e CSLL', 'irpj': 'Só IRPJ', 'csll': 'Só CSLL'}

# contas que costumam virar ajuste no LALUR; cada uma é só uma sugestão para o contador confirmar
SUGESTOES = [
    ('adicao', r'\bMULTA', 'Multas: as punitivas não são dedutíveis; as moratórias (por atraso) são. Confirme a natureza.'),
    ('adicao', r'\bBRINDE', 'Brindes não são dedutíveis (RIR/2018, art. 260).'),
    ('adicao', r'\bDOAC|\bDONATIV', 'Doações só são dedutíveis dentro dos limites legais.'),
    ('adicao', r'\bPROVIS(?!.*(FERIAS|13|DECIMO|IMPOST|IRPJ|CSLL|CONTRIBUICAO SOCIAL))', 'Provisões não são dedutíveis (exceto férias e 13º); a reversão futura vira exclusão.'),
    ('adicao', r'GRATIFICAC.*(ADMINISTR|DIRETOR|DIRIGENT)|PARTICIPAC.*(ADMINISTR|DIRETOR)', 'Gratificações e participações de administradores não são dedutíveis.'),
    ('adicao', r'ALIMENTAC.*(SOCIO|DIRETOR|DIRIGENT|ADMINISTR)', 'Alimentação de sócios e dirigentes não é dedutível.'),
    ('adicao', r'INDEDUT|NAO DEDUT', 'Conta marcada como indedutível no plano.'),
    ('adicao', r'(CONTRIBUICAO SOCIAL|\bCSLL\b|\bIRPJ\b|IMPOSTO DE RENDA)(?!.*(RETID|FONTE|RECUPER|COMPENS))', 'IRPJ/CSLL lançados como despesa fora da linha de IR/CSLL não são dedutíveis.'),
    ('equivalencia', r'EQUIVALENCIA PATRIMONIAL', 'Equivalência patrimonial: o ganho é excluído e a perda é adicionada.'),
    ('exclusao', r'\bDIVIDENDO', 'Dividendos recebidos de outra empresa são excluídos.'),
    ('exclusao', r'REVERS.*PROVIS', 'Reversão de provisão que foi adicionada antes é excluída.'),
]


def _agora():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


def _norm(s):
    s = unicodedata.normalize('NFKD', str(s or '')).encode('ascii', 'ignore').decode().upper()
    return re.sub(r'\s+', ' ', s).strip()


def D(v):
    if v is None or v == '':
        return None
    try:
        s = str(v).strip()
        if ',' in s:
            s = s.replace('.', '').replace(',', '.')
        return Decimal(s)
    except (InvalidOperation, ValueError):
        return None


def q(v):
    return (v or Z).quantize(C, ROUND_HALF_UP)


def s(v):
    return None if v is None else str(q(v))


# ------------------------------------------------------------------ cálculo (puro, testado)

def calcular(lucro_antes, meses, ajustes=(), prejuizo=Z, base_negativa=Z, aliq_csll=Decimal('9')):
    """Memória de cálculo do IRPJ e da CSLL de um período de apuração (trimestre, ano ou acumulado).
    ajustes: [{'tipo': adicao|exclusao|deducao, 'tributo': ambos|irpj|csll, 'valor': Decimal}] (só os confirmados).
    meses: quantos meses tem o período (limite do adicional = R$ 20 mil × meses)."""
    soma = lambda tipo, trib: sum((a['valor'] for a in ajustes if a['tipo'] == tipo and a['tributo'] in ('ambos', trib)), Z)
    out = {}
    for trib in ('irpj', 'csll'):
        ad, ex, ded = soma('adicao', trib), soma('exclusao', trib), soma('deducao', trib)
        ajustado = lucro_antes + ad - ex
        saldo = prejuizo if trib == 'irpj' else base_negativa
        comp = min(max(saldo, Z), ajustado * Decimal('0.30')) if ajustado > 0 else Z
        base = ajustado - comp
        L = [('Lucro contábil antes do IRPJ e da CSLL', lucro_antes), ('(+) Adições', ad), ('(−) Exclusões', ex),
             ('= Lucro ajustado' if trib == 'irpj' else '= Base ajustada', ajustado)]
        if comp:
            L.append(('(−) Compensação de ' + ('prejuízo fiscal' if trib == 'irpj' else 'base negativa') + ' (até 30%)', comp))
        L.append(('= Lucro real' if trib == 'irpj' else '= Base de cálculo da CSLL', base))
        if base <= 0:
            imposto, adic = Z, Z
            L.append(('Sem imposto no período: ' + ('prejuízo fiscal' if trib == 'irpj' else 'base negativa') + ' a controlar na Parte B', -base if base < 0 else Z))
        elif trib == 'irpj':
            imposto = q(base * Decimal('0.15'))
            limite = Decimal('20000') * meses
            adic = q(max(base - limite, Z) * Decimal('0.10'))
            L.append(('IRPJ 15%', imposto))
            L.append((f'Adicional 10% sobre o que passa de R$ {q(limite):,.2f}'.replace(',', 'X').replace('.', ',').replace('X', '.'), adic))
        else:
            imposto, adic = q(base * aliq_csll / 100), Z
            L.append((f'CSLL {str(aliq_csll).replace(".", ",")}%', imposto))
        devido = imposto + adic
        a_pagar = max(devido - ded, Z)
        if ded:
            L.append(('(−) Deduções (retenções, estimativas pagas, incentivos)', ded))
        L.append(('= Estimativa a pagar', a_pagar))
        out[trib] = {'memoria': [{'rotulo': r, 'valor': s(v)} for r, v in L], 'base': s(base), 'devido': s(devido),
                     'a_pagar': s(a_pagar), 'compensacao': s(comp), 'saldo_negativo': s(-base) if base < 0 else None}
    out['total'] = s(D(out['irpj']['a_pagar']) + D(out['csll']['a_pagar']))
    return out


def estimativa_receita(receita_bruta, demais_receitas, pres_irpj, pres_csll, aliq_csll=Decimal('9')):
    """Estimativa mensal pela receita bruta (Lei 9.430/1996, art. 2º): base = receita × presunção + demais receitas."""
    b_ir = q(receita_bruta * pres_irpj / 100 + demais_receitas)
    b_cs = q(receita_bruta * pres_csll / 100 + demais_receitas)
    ir = q(b_ir * Decimal('0.15'))
    ad = q(max(b_ir - Decimal('20000'), Z) * Decimal('0.10'))
    cs = q(b_cs * aliq_csll / 100)
    return {'memoria': [
        {'rotulo': 'Receita bruta do mês', 'valor': s(receita_bruta)},
        {'rotulo': f'Base do IRPJ: {str(pres_irpj).replace(".", ",")}% da receita + demais receitas', 'valor': s(b_ir)},
        {'rotulo': 'IRPJ 15% + adicional 10% acima de R$ 20.000,00', 'valor': s(ir + ad)},
        {'rotulo': f'Base da CSLL: {str(pres_csll).replace(".", ",")}% da receita + demais receitas', 'valor': s(b_cs)},
        {'rotulo': f'CSLL {str(aliq_csll).replace(".", ",")}%', 'valor': s(cs)}],
        'irpj': s(ir + ad), 'csll': s(cs), 'total': s(ir + ad + cs)}


# ------------------------------------------------------------------ períodos e base contábil

def _tri(m):
    return (int(m[5:7]) - 1) // 3 + 1


def periodos(dados, forma):
    """Períodos que dá para apurar com os relatórios importados. Comparativo (movimento) primeiro."""
    cmp, bal = dados.get('comparativo'), dados.get('balancete')
    meses = list((cmp or {}).get('periods') or [])
    out = []
    if forma == 'trimestral':
        tris = {}
        for m in meses:
            tris.setdefault(f'{m[:4]}-T{_tri(m)}', []).append(m)
        for k, ms in tris.items():
            out.append({'key': k, 'label': f'{k[-1]}º trimestre de {k[:4]}', 'meses': ms, 'fonte': 'comparativo', 'completo': len(ms) == 3})
        if bal and bal.get('start') and bal.get('end'):
            ini, fim = _iso(bal['start']), _iso(bal['end'])
            if ini and fim and ini[5:] in ('01-01', '04-01', '07-01', '10-01') and ini[:7] <= fim[:7] and _tri(ini[:7]) == _tri(fim[:7]) and ini[:4] == fim[:4]:
                k = f'{ini[:4]}-T{_tri(ini[:7])}'
                if not any(p['key'] == k for p in out):
                    out.append({'key': k, 'label': f'{k[-1]}º trimestre de {k[:4]}', 'meses': [], 'fonte': 'balancete', 'completo': fim[5:7] == f'{_tri(ini[:7]) * 3:02d}'})
    else:
        anos = {}
        for m in meses:
            anos.setdefault(m[:4], []).append(m)
        for ano, ms in anos.items():
            ms = sorted(ms)
            if ms[0][5:] != '01':
                continue      # acumulado do ano precisa começar em janeiro
            for i, m in enumerate(ms):
                out.append({'key': f'{ano}-A{m[5:]}', 'label': f'Acumulado de janeiro a {_mes_nome(m)} de {ano}', 'meses': ms[:i + 1], 'fonte': 'comparativo', 'completo': True, 'mes': m})
        if bal and bal.get('start') and bal.get('end'):
            ini, fim = _iso(bal['start']), _iso(bal['end'])
            if ini and fim and ini[5:] == '01-01' and ini[:4] == fim[:4]:
                k = f'{fim[:4]}-A{fim[5:7]}'
                if not any(p['key'] == k for p in out):
                    out.append({'key': k, 'label': f'Acumulado de janeiro a {_mes_nome(fim[:7])} de {fim[:4]}', 'meses': [], 'fonte': 'balancete', 'completo': True, 'mes': fim[:7]})
    out.sort(key=lambda p: p['key'], reverse=True)
    return out


MESES = ['janeiro', 'fevereiro', 'março', 'abril', 'maio', 'junho', 'julho', 'agosto', 'setembro', 'outubro', 'novembro', 'dezembro']


def _mes_nome(m):
    return MESES[int(m[5:7]) - 1]


def _iso(br):
    m = re.fullmatch(r'(\d{2})/(\d{2})/(\d{4})', str(br or '').strip())
    if m:
        return f'{m[3]}-{m[2]}-{m[1]}'
    return str(br)[:10] if re.fullmatch(r'\d{4}-\d{2}-\d{2}.*', str(br or '')) else None


def base_contabil(dados, per):
    """Lucro antes do IR/CSLL, receitas e movimento por conta no período."""
    if per['fonte'] == 'comparativo':
        cmp = dados['comparativo']
        dre = {l['key']: l for l in cmp.get('dre') or []}
        if 'resultado_antes' not in dre:
            return None, 'O Comparativo não traz custos e despesas: sem eles não há lucro para apurar.'
        soma = lambda k: sum((D(dre[k]['values'].get(m)) or Z for m in per['meses']), Z) if k in dre else Z
        contas = []
        for l in cmp.get('lines') or []:
            if not l.get('leaf') or l['cls'].split('.')[0] not in ('3', '4'):
                continue
            mov = sum((D(l['values'].get(m)) or Z for m in per['meses']), Z)      # D +, C −
            if mov:
                contas.append({'code': l['code'], 'cls': l['cls'], 'desc': l['desc'], 'bucket': l.get('bucket'), 'mov': mov})
        return {'lucro_antes': soma('resultado_antes'), 'receita_bruta': soma('receita_bruta'),
                'demais_receitas': soma('rec_fin') + soma('outras_rec'), 'contas': contas,
                'fonte': f'Comparativo de Movimento ({len(per["meses"])} {"mês" if len(per["meses"]) == 1 else "meses"})'}, None
    bal = dados['balancete']
    y = bal.get('dre_ytd') or {}
    if y.get('resultado_antes') is None:
        return None, 'O Balancete não traz custos e despesas: sem eles não há lucro para apurar.'
    from radar_v2 import bucket
    descs = {r['cls']: r['desc'] for r in bal.get('rows') or []}
    contas = []
    for r in bal.get('rows') or []:
        if not r.get('leaf') or r['cls'].split('.')[0] not in ('3', '4'):
            continue
        d, c = D(r.get('debit')), D(r.get('credit'))
        if d is None or c is None or d == c:
            continue
        partes = r['cls'].split('.')
        contas.append({'code': r['code'], 'cls': r['cls'], 'desc': r['desc'], 'mov': d - c,
                       'bucket': bucket(r['cls'], r['desc'], [descs.get('.'.join(partes[:i]), '') for i in range(1, len(partes))], r['code'])})
    return {'lucro_antes': D(y.get('resultado_antes')) or Z, 'receita_bruta': D(y.get('receita_bruta')) or Z,
            'demais_receitas': (D(y.get('rec_fin')) or Z) + (D(y.get('outras_rec')) or Z), 'contas': contas,
            'fonte': f'Balancete de {bal.get("start")} a {bal.get("end")}'}, None


def sugerir(contas):
    """Contas de resultado com nome típico de ajuste do LALUR. Valor = movimento no sentido do ajuste."""
    out = []
    for c in contas:
        n = _norm(c['desc'])
        receita = c['cls'].split('.')[0] == '3'
        for tipo, pad, motivo in SUGESTOES:
            if not re.search(pad, n):
                continue
            if tipo != 'equivalencia' and c.get('bucket') == 'ir_csll':
                break      # a linha de IR/CSLL já fica fora do lucro antes do IR/CSLL
            if tipo == 'equivalencia':
                # ganho (saldo credor no resultado) é exclusão; perda (devedor) é adição
                t, v = ('exclusao', -c['mov']) if c['mov'] < 0 else ('adicao', c['mov'])
            elif tipo == 'exclusao':
                t, v = 'exclusao', (-c['mov'] if c['mov'] < 0 else Z)
            else:
                t, v = 'adicao', (c['mov'] if c['mov'] > 0 else Z) if not receita else Z
            if v > 0:
                out.append({'conta': c['code'], 'cls': c['cls'], 'descricao': c['desc'], 'tipo': t, 'tributo': 'ambos', 'valor': s(v), 'motivo': motivo})
            break
    return out


# ------------------------------------------------------------------ banco

def _schema(db):
    db.execute('''CREATE TABLE IF NOT EXISTS apuracao_cfg_v200 (company_id TEXT PRIMARY KEY, forma TEXT NOT NULL DEFAULT 'trimestral',
        aliq_csll TEXT NOT NULL DEFAULT '9', atividade TEXT NOT NULL DEFAULT 'comercio_industria', pres_irpj TEXT NOT NULL DEFAULT '',
        pres_csll TEXT NOT NULL DEFAULT '', prejuizo TEXT NOT NULL DEFAULT '0', base_negativa TEXT NOT NULL DEFAULT '0', atualizado_em TEXT NOT NULL)''')
    db.execute('''CREATE TABLE IF NOT EXISTS apuracao_ajustes_v200 (id TEXT PRIMARY KEY, company_id TEXT NOT NULL, periodo TEXT NOT NULL,
        tipo TEXT NOT NULL, tributo TEXT NOT NULL, descricao TEXT NOT NULL, conta TEXT NOT NULL DEFAULT '', valor TEXT NOT NULL,
        origem TEXT NOT NULL, status TEXT NOT NULL, em TEXT NOT NULL)''')
    db.execute('CREATE INDEX IF NOT EXISTS idx_apur_aj_v200 ON apuracao_ajustes_v200(company_id, periodo)')


def config(db, cid):
    _schema(db)
    r = db.execute('SELECT forma,aliq_csll,atividade,pres_irpj,pres_csll,prejuizo,base_negativa,atualizado_em FROM apuracao_cfg_v200 WHERE company_id=?', (cid,)).fetchone()
    c = dict(zip(('forma', 'aliq_csll', 'atividade', 'pres_irpj', 'pres_csll', 'prejuizo', 'base_negativa', 'atualizado_em'), r)) if r else {
        'forma': '', 'aliq_csll': '9', 'atividade': 'comercio_industria', 'pres_irpj': '', 'pres_csll': '', 'prejuizo': '0', 'base_negativa': '0', 'atualizado_em': None}
    at = ATIVIDADES.get(c['atividade'], ATIVIDADES['comercio_industria'])
    c['pres_irpj'] = c['pres_irpj'] or at[1]
    c['pres_csll'] = c['pres_csll'] or at[2]
    return c


def _regime(db, cid):
    try:
        r = db.execute('SELECT tax_regime FROM v08_company_meta WHERE company_id=?', (cid,)).fetchone()
        return (r[0] or '') if r else ''
    except Exception:
        return ''


def _ajustes(db, cid, periodo):
    cols = ('id', 'tipo', 'tributo', 'descricao', 'conta', 'valor', 'origem', 'status')
    return [dict(zip(cols, r)) for r in db.execute(
        f'SELECT {",".join(cols)} FROM apuracao_ajustes_v200 WHERE company_id=? AND periodo=? ORDER BY em', (cid, periodo))]


def _num(v, campo, minimo=Z):
    d = D(v)
    if d is None or d < minimo:
        raise HTTPException(422, f'{campo}: valor inválido')
    return q(d)


# ------------------------------------------------------------------ rotas

@router.get('/company/{company_id}/apuracao')
def apuracao(company_id: str, req: Request, periodo: str = ''):
    _local(req, False)
    cid = only(company_id)
    with _db() as db:
        company_record(db, cid)
        cfg, regime = config(db, cid), _regime(db, cid)
    forma = cfg['forma'] or 'trimestral'
    from radar_v2 import radar as radar_dados
    dados = radar_dados(cid, req)
    pers = periodos(dados, forma)
    out = {'regime': regime, 'simulacao': regime != 'Lucro Real', 'config': cfg, 'forma': forma, 'formas': FORMAS,
           'atividades': {k: v[0] for k, v in ATIVIDADES.items()}, 'aliquotas_csll': ALIQ_CSLL, 'tipos': TIPOS, 'tributos': TRIBUTOS,
           'periodos': [{k: v for k, v in p.items() if k != 'meses'} for p in pers], 'periodo': None, 'avisos': []}
    if not pers:
        out['vazio'] = ('Importe o Comparativo de Movimento (mês a mês) para apurar por trimestre ou por mês. '
                        'Um Balancete serve quando o período dele é exatamente o trimestre ou começa em janeiro.')
        return out
    per = next((p for p in pers if p['key'] == periodo), pers[0])
    base, erro = base_contabil(dados, per)
    if erro:
        out['periodo'], out['vazio'] = per['key'], erro
        return out
    meses = len(per['meses']) or (3 if forma == 'trimestral' else int(per.get('mes', '0000-12')[5:7]))
    with _db() as db:
        aj = _ajustes(db, cid, per['key'])
    decididas = {(a['conta'], a['tipo']) for a in aj if a['origem'] == 'sugerida'}
    sug = [x for x in sugerir(base['contas']) if (x['conta'], x['tipo']) not in decididas]
    conf = [dict(a, valor=D(a['valor'])) for a in aj if a['status'] == 'confirmada']
    calc = calcular(base['lucro_antes'], meses, conf, D(cfg['prejuizo']) or Z, D(cfg['base_negativa']) or Z, D(cfg['aliq_csll']) or Decimal('9'))
    out.update(periodo=per['key'], rotulo=per['label'], fonte=base['fonte'], meses=meses, lucro_antes=s(base['lucro_antes']),
               ajustes=aj, sugestoes=sug, calculo=calc)
    if not per['completo']:
        out['avisos'].append('Período incompleto: faltam meses no relatório importado. O imposto final só vale com o trimestre inteiro.')
    if forma == 'anual' and per.get('mes'):
        cmp = dados.get('comparativo')
        dre = {l['key']: l for l in (cmp or {}).get('dre') or []}
        m = per['mes']
        if 'receita_bruta' in dre and dre['receita_bruta']['values'].get(m) is not None:
            g = lambda k: (D(dre[k]['values'].get(m)) or Z) if k in dre else Z
            out['estimativa_mes'] = dict(estimativa_receita(g('receita_bruta'), g('rec_fin') + g('outras_rec'), D(cfg['pres_irpj']), D(cfg['pres_csll']), D(cfg['aliq_csll'])),
                                         mes=f'{_mes_nome(m)} de {m[:4]}')
        out['avisos'].append('Anual: compare o acumulado (balancete de suspensão ou redução) com a soma das estimativas já pagas no ano. '
                             'Informe essas estimativas como "Dedução do imposto" para ver quanto falta ou se o recolhimento do mês pode ser suspenso.')
    ck = dados.get('check')
    if ck and ck.get('status') not in (None, 'OK'):
        out['avisos'].append('Comparativo e Balancete não conferem: confira os relatórios antes de usar esta estimativa.')
    if out['simulacao']:
        out['avisos'].insert(0, f'Simulação: a empresa está cadastrada como {regime or "sem regime"}. O cálculo mostra quanto seria no Lucro Real.')
    return out


@router.get('/company/{company_id}/apuracao/config')
def ler_config(company_id: str, req: Request):
    _local(req, False)
    cid = only(company_id)
    with _db() as db:
        company_record(db, cid)
        return {'config': config(db, cid), 'regime': _regime(db, cid), 'formas': FORMAS}


@router.post('/company/{company_id}/apuracao/config')
async def salvar_config(company_id: str, req: Request):
    _local(req)
    cid = only(company_id)
    o = await req.json()
    with _db() as db:          # campos não enviados mantêm o que já estava salvo (o Painel envia só a forma)
        company_record(db, cid)
        atual = config(db, cid)
    o = {k: (o[k] if k in o else (atual.get(k) if k not in ('pres_irpj', 'pres_csll') or 'atividade' not in o else '')) for k in
         ('forma', 'aliq_csll', 'atividade', 'pres_irpj', 'pres_csll', 'prejuizo', 'base_negativa')}
    forma = str(o.get('forma') or '')
    if forma not in FORMAS:
        raise HTTPException(422, 'Escolha a forma de apuração: trimestral ou anual com estimativas mensais.')
    aliq = str(o.get('aliq_csll') or '9')
    if aliq not in ALIQ_CSLL:
        raise HTTPException(422, 'Alíquota da CSLL deve ser 9%, 15% ou 20%.')
    at = str(o.get('atividade') or 'comercio_industria')
    if at not in ATIVIDADES:
        raise HTTPException(422, 'Atividade desconhecida.')
    pi = str(_num(o.get('pres_irpj') or ATIVIDADES[at][1], 'Presunção do IRPJ')).rstrip('0').rstrip('.')
    pc = str(_num(o.get('pres_csll') or ATIVIDADES[at][2], 'Presunção da CSLL')).rstrip('0').rstrip('.')
    if D(pi) > 100 or D(pc) > 100:
        raise HTTPException(422, 'Presunção acima de 100%.')
    pj, bn = _num(o.get('prejuizo') or '0', 'Saldo de prejuízo fiscal'), _num(o.get('base_negativa') or '0', 'Saldo de base negativa da CSLL')
    with _db() as db:
        company_record(db, cid)
        _schema(db)
        db.execute('INSERT OR REPLACE INTO apuracao_cfg_v200 VALUES (?,?,?,?,?,?,?,?,?)', (cid, forma, aliq, at, pi, pc, str(pj), str(bn), _agora()))
        return {'config': config(db, cid)}


@router.post('/company/{company_id}/apuracao/ajustes')
async def novo_ajuste(company_id: str, req: Request):
    """Ajuste confirmado (de uma sugestão ou digitado) ou sugestão descartada."""
    _local(req)
    cid = only(company_id)
    o = await req.json()
    per = str(o.get('periodo') or '')
    if not re.fullmatch(r'\d{4}-(T[1-4]|A(0[1-9]|1[0-2]))', per):
        raise HTTPException(422, 'Período inválido')
    tipo, trib = str(o.get('tipo') or ''), str(o.get('tributo') or 'ambos')
    if tipo not in TIPOS or trib not in TRIBUTOS:
        raise HTTPException(422, 'Tipo de ajuste inválido')
    desc = re.sub(r'\s+', ' ', str(o.get('descricao') or '')).strip()[:200]
    if len(desc) < 3:
        raise HTTPException(422, 'Descreva o ajuste (ex.: "Multa de trânsito", "IRRF retido sobre aplicação").')
    status = 'descartada' if o.get('descartar') else 'confirmada'
    valor = _num(o.get('valor'), 'Valor', Decimal('0.01') if status == 'confirmada' else Z)
    origem = 'sugerida' if o.get('sugerida') else 'manual'
    conta = re.sub(r'\D', '', str(o.get('conta') or ''))[:12]
    with _db() as db:
        company_record(db, cid)
        _schema(db)
        if origem == 'sugerida':
            db.execute("DELETE FROM apuracao_ajustes_v200 WHERE company_id=? AND periodo=? AND conta=? AND tipo=? AND origem='sugerida'", (cid, per, conta, tipo))
        i = secrets.token_urlsafe(10)
        db.execute('INSERT INTO apuracao_ajustes_v200 VALUES (?,?,?,?,?,?,?,?,?,?,?)', (i, cid, per, tipo, trib, desc, conta, str(valor), origem, status, _agora()))
        return {'id': i}


@router.post('/company/{company_id}/apuracao/ajustes/{aid}/excluir')
def excluir_ajuste(company_id: str, aid: str, req: Request):
    """Desfaz: o ajuste confirmado sai do cálculo; a sugestão descartada volta a ser sugerida."""
    _local(req)
    cid = only(company_id)
    with _db() as db:
        company_record(db, cid)
        _schema(db)
        if not db.execute('DELETE FROM apuracao_ajustes_v200 WHERE id=? AND company_id=?', (aid, cid)).rowcount:
            raise HTTPException(404, 'Ajuste não encontrado')
        return {'ok': True}
