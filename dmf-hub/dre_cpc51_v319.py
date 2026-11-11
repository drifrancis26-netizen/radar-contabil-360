"""Apresentação baseada no CPC 51 (itens 47, 69–75), sem alterar a escrituração.

Classificações são confirmadas pelo responsável e isoladas por empresa, plano e
perfil. Uma conta financeira não identifica por si só sua categoria no CPC 51.
Esta apresentação não substitui notas, MDDA ou a conciliação da transição.
"""
from decimal import Decimal

Z = Decimal('0')
CATEGORIAS = {
    'operacional': 'Operacional', 'investimento': 'Investimento',
    'financiamento': 'Financiamento', 'tributos': 'Tributos sobre o lucro',
    'descontinuadas': 'Operações descontinuadas', 'pendente': 'Classificação pendente',
}
LINHAS = [
    ('receita_bruta', 'Receita operacional bruta', 1, 'operacional'),
    ('devolucoes', 'Devoluções, abatimentos e descontos incondicionais', -1, 'operacional'),
    ('impostos_vendas', 'Tributos sobre vendas e serviços', -1, 'operacional'),
    ('custos', 'Custo das mercadorias, produtos e serviços vendidos', -1, 'operacional'),
    ('desp_vendas', 'Despesas com vendas', -1, 'operacional'),
    ('desp_admin', 'Despesas gerais e administrativas', -1, 'operacional'),
    ('desp_tributarias', 'Despesas tributárias operacionais', -1, 'operacional'),
    ('outras_receitas', 'Outras receitas operacionais', 1, 'operacional'),
    ('outras_despesas', 'Outras despesas operacionais', -1, 'operacional'),
    ('rec_fin_oper', 'Receitas financeiras classificadas como operacionais', 1, 'operacional'),
    ('desp_fin_oper', 'Despesas financeiras classificadas como operacionais', -1, 'operacional'),
    ('participacoes', 'Participações no resultado classificadas como despesas', -1, 'operacional'),
    ('equivalencia', 'Resultado de equivalência patrimonial', 1, 'investimento'),
    ('rec_invest', 'Receitas de investimentos', 1, 'investimento'),
    ('desp_invest', 'Despesas e perdas de investimentos', -1, 'investimento'),
    ('rec_financiamento', 'Receitas e ganhos de financiamento', 1, 'financiamento'),
    ('desp_financiamento', 'Despesas e perdas de financiamento', -1, 'financiamento'),
    ('ir_csll', 'Tributos sobre o lucro — corrente e diferido', -1, 'tributos'),
    ('descontinuadas', 'Resultado líquido de operações descontinuadas', 1, 'descontinuadas'),
    ('pendente', 'Contas ainda sem categoria confirmada', 1, 'pendente'),
]
CHAVES = {k for k, _, _, _ in LINHAS if k != 'pendente'}
ROTULO = {k: r for k, r, _, _ in LINHAS}
CATEGORIA = {k: cat for k, _, _, cat in LINHAS}
# Sugestões são apenas o ponto de partida para revisão. Nunca aprovadas sozinhas.
SUGERIVEIS = {'receita_bruta', 'devolucoes', 'impostos_vendas', 'custos', 'desp_vendas',
             'desp_admin', 'desp_tributarias', 'equivalencia', 'ir_csll', 'descontinuadas'}
AVISO = ('Apresentação baseada no CPC 51. A classificação considera a natureza de cada conta e as '
         'atividades principais da entidade. Este documento não comprova, por si só, conformidade integral: '
         'notas explicativas, divulgações por natureza, MDDA e conciliação da transição devem ser avaliadas separadamente.')


def schema(db):
    db.execute('''CREATE TABLE IF NOT EXISTS dre_map_cpc51_v319 (
        company_id TEXT NOT NULL, source_key TEXT NOT NULL, code TEXT NOT NULL,
        line TEXT NOT NULL, updated_at TEXT NOT NULL,
        PRIMARY KEY(company_id,source_key,code))''')


def source_key(registro, version, perfil='geral'):
    meta = registro.get('metadata') or {}
    source = ('SOULMV:' + str(meta.get('source_plan') or 'SEM_PLANO')
              if meta.get('source_system') == 'SOULMV' else 'DOMINIO:' + str(version))
    return source + ':' + perfil


def classificar(montado, mapa):
    contas = []
    sums = {k: Z for k, _, _, _ in LINHAS}
    for a in montado['accounts']:
        suggestion = a['line'] if a['line'] in SUGERIVEIS else 'pendente'
        chosen = mapa.get(a['code'])
        confirmed = chosen in CHAVES
        line = chosen if confirmed else suggestion
        account = {**a, 'legacy_line': a['line'], 'line': line, 'default': suggestion,
                   'suggested': suggestion, 'confirmed': confirmed, 'custom': confirmed,
                   'category': CATEGORIA[line]}
        contas.append(account)
        sums[line] += a['effect']
    total = sum(sums.values(), Z)
    if total != montado['check']['by_accounts']:
        raise ValueError('A classificação CPC 51 alterou o resultado das contas.')
    return {**montado, 'accounts': contas, 'sums': sums,
            'present': {a['line'] for a in contas},
            'unconfirmed': sum(not a['confirmed'] for a in contas)}


def demonstracao(base, comp=None, perfil='geral'):
    """Mantém subtotais requeridos mesmo iguais/zerados. Só analíticas são somadas."""
    out = []
    def val(m, keys):
        return sum((m['sums'][k] for k in keys), Z) if m else None
    def total(key, label, keys, final=False):
        out.append({'kind': 'total', 'key': key, 'label': label, 'value': val(base, keys),
                    'compare': val(comp, keys), 'final': final})
    def line(k):
        if k in base['present'] or (comp and k in comp['present']):
            out.append({'kind': 'line', 'key': k, 'label': ROTULO[k],
                        'value': base['sums'][k], 'compare': comp['sums'][k] if comp else None})
    op = [k for k in CHAVES if CATEGORIA[k] == 'operacional']
    invest = [k for k in CHAVES if CATEGORIA[k] == 'investimento']
    financ = [k for k in CHAVES if CATEGORIA[k] == 'financiamento']
    rl = ['receita_bruta', 'devolucoes', 'impostos_vendas']
    out.append({'kind': 'title', 'label': 'Operacional'})
    for k in rl: line(k)
    total('receita_liquida', 'Receita operacional líquida', rl)
    line('custos')
    total('lucro_bruto', 'Lucro (prejuízo) bruto', rl + ['custos'])
    for k, _, _, cat in LINHAS:
        if cat == 'operacional' and k not in rl + ['custos']: line(k)
    total('resultado_operacional', 'Lucro (prejuízo) operacional', op)
    out.append({'kind': 'title', 'label': 'Investimento'})
    for k, _, _, cat in LINHAS:
        if cat == 'investimento': line(k)
    if perfil != 'item73':
        total('antes_financiamento_tributos', 'Lucro (prejuízo) antes de financiamento e tributos sobre o lucro', op + invest)
    out.append({'kind': 'title', 'label': 'Financiamento'})
    for k, _, _, cat in LINHAS:
        if cat == 'financiamento': line(k)
    total('antes_tributos', 'Resultado antes dos tributos sobre o lucro', op + invest + financ)
    out.append({'kind': 'title', 'label': 'Tributos sobre o lucro'})
    line('ir_csll')
    total('continuadas', 'Resultado líquido das operações continuadas', op + invest + financ + ['ir_csll'])
    out.append({'kind': 'title', 'label': 'Operações descontinuadas'})
    line('descontinuadas')
    if 'pendente' in base['present'] or (comp and 'pendente' in comp['present']):
        out.append({'kind': 'title', 'label': 'Pendências de classificação — fora dos subtotais acima'})
        line('pendente')
    total('resultado_liquido', 'Lucro (prejuízo) líquido do período', list(base['sums']), True)
    denominador, anterior = val(base, rl), val(comp, rl)
    def fmt(v): return str(v.quantize(Decimal('0.01'))) if v is not None else None
    for row in out:
        if row['kind'] == 'title': continue
        v, c = row['value'], row['compare']
        row.update(av=fmt(v / denominador * 100) if denominador else None,
                   av_compare=fmt(c / anterior * 100) if anterior else None,
                   ah=fmt((v-c) / abs(c) * 100) if c else None,
                   value=fmt(v), compare=fmt(c))
    return out


def contas_comparadas(base, comp=None):
    """Inclui também contas presentes somente no comparativo, com zero no atual."""
    current = {a['code']: a for a in base['accounts']}
    previous = {a['code']: a for a in comp['accounts']} if comp else {}
    out = []
    for code in dict.fromkeys([*current, *previous]):
        a = current.get(code) or previous[code]
        out.append({**a, 'effect': str(current[code]['effect'] if code in current else Z),
                    'compare': str(previous[code]['effect'] if code in previous else Z) if comp else None,
                    'only_compare': code not in current})
    return out
