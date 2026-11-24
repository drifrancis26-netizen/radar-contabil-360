"""v3.0.135: Revisão do fechamento — monta a visão de uma empresa e competência a partir do que já está importado
(Razão, Balancete, extratos, notas). Só leitura: nenhuma tabela nova, nada é gravado, lançado ou aprovado aqui.

Reaproveita o que já existe: a revisão da conta e as anotações por lançamento são as do Conciliador de Razão
(razao_v18_revisao / razao_v18_notas); a conferência do banco é a do Fechamento (extrato × Balancete).

Este módulo não importa o FastAPI (as rotas ficam em revisao_v3135.py), para poder ser testado sozinho.
"""
from __future__ import annotations

import calendar
import json
import re
import sqlite3
import unicodedata
from decimal import Decimal

import conferencia_razao as CR
import saldo_explicado as SE
import variacoes_balancete as VB

Z = Decimal('0')
MESES = ['janeiro', 'fevereiro', 'março', 'abril', 'maio', 'junho', 'julho', 'agosto', 'setembro', 'outubro', 'novembro', 'dezembro']
COMP = re.compile(r'\d{4}-(?:0[1-9]|1[0-2])')
GRUPOS = {'bancos': 'Bancos', 'clientes': 'Clientes', 'fornecedores': 'Fornecedores', 'adiantamentos': 'Adiantamentos', 'outras': 'Outras contas'}
MAX_DOCUMENTOS = 400            # linhas de documento devolvidas na composição (as de maior saldo em aberto)


def _q(db, sql, args=()):
    try:
        return db.execute(sql, args).fetchall()
    except sqlite3.OperationalError:          # tabela ainda não criada nesta base (módulo nunca usado)
        return []


def _iso(d):
    d = str(d or '')
    m = re.fullmatch(r'(\d{2})/(\d{2})/(\d{4})', d)
    return f'{m.group(3)}-{m.group(2)}-{m.group(1)}' if m else d[:10]


def _br(iso):
    return f'{iso[8:10]}/{iso[5:7]}/{iso[:4]}' if len(iso or '') >= 10 else (iso or '')


def _n(s):
    return unicodedata.normalize('NFKD', str(s or '')).encode('ascii', 'ignore').decode().upper()


def limites(comp):
    a, m = int(comp[:4]), int(comp[5:7])
    return f'{comp}-01', f'{comp}-{calendar.monthrange(a, m)[1]:02d}'


def nome_mes(comp):
    return f'{MESES[int(comp[5:7]) - 1]} de {comp[:4]}'


def mes_anterior(comp):
    a, m = int(comp[:4]), int(comp[5:7])
    return f'{a - 1}-12' if m == 1 else f'{a}-{m - 1:02d}'


def _meses(ini, fim):
    out, (a, m) = [], (int(ini[:4]), int(ini[5:7]))
    while f'{a:04d}-{m:02d}' <= fim[:7] and len(out) < 60:
        out.append(f'{a:04d}-{m:02d}')
        a, m = (a + 1, 1) if m == 12 else (a, m + 1)
    return out


# ------------------------------------------------------------------ fontes

def razao_contas(db, cid):
    out = []
    for conta, cls, nome, ini, fim, sha, fn, ant, fin, lj, em in _q(
            db, 'SELECT conta,classificacao,nome,inicio,fim,sha256,filename,saldo_anterior,saldo_final,lancamentos_json,imported_at '
                'FROM razao_v14_contas WHERE company_id=?', (cid,)):
        out.append({'conta': conta, 'classificacao': cls, 'nome': nome, 'inicio_iso': _iso(ini), 'fim_iso': _iso(fim),
                    'saldo_anterior': ant, 'saldo_final': fin, 'itens': json.loads(lj or '[]'),
                    'arquivo': fn, 'sha256': sha, 'importado_em': em})
    return out


def balancetes(db, cid):
    out = []
    for rid, fn, js, at in _q(db, "SELECT id,filename,result_json,created_at FROM analysis_v1 WHERE company_id=? AND kind='balancete' ORDER BY created_at DESC", (cid,)):
        try:
            d = json.loads(js)
        except Exception:
            continue
        m = d.get('metadata') or {}
        out.append({'id': rid, 'arquivo': fn, 'inicio': _iso(m.get('start')), 'fim': _iso(m.get('end')), 'rows': d.get('rows') or [], 'importado_em': at})
    return out


def balancete_do_mes(bals, comp):
    return next((b for b in bals if b['fim'][:7] == comp), None)


def plano(db, cid):
    v = _q(db, 'SELECT id FROM plan_versions WHERE company_id=? ORDER BY created_at DESC LIMIT 1', (cid,))
    if not v:
        return {}, {}
    por_codigo, por_cls = {}, {}
    for code, cls, desc in _q(db, 'SELECT code,class_code,description FROM plan_accounts WHERE company_id=? AND version_id=?', (cid, v[0][0])):
        por_codigo[str(code)] = {'cls': cls or '', 'nome': desc or ''}
        if cls:
            por_cls[cls] = desc or ''
    return por_codigo, por_cls


def codigos_banco(db, cid):
    return {str(r[0]) for r in _q(db, 'SELECT dominio_code FROM bank_accounts WHERE company_id=?', (cid,)) if r[0]}


def notas_fiscais(db, cid):
    """{'entradas': [...], 'saidas': [...]} com as notas e os títulos importados, e a lista de arquivos (evidência)."""
    out, arquivos = {'entradas': [], 'saidas': []}, []
    for tipo, fn, nj, em in _q(db, 'SELECT tipo,filename,notes_json,imported_at FROM motor_fiscal_v109 WHERE company_id=?', (cid,)):
        try:
            notas = json.loads(nj or '[]')
        except Exception:
            continue
        if tipo in out:
            out[tipo].extend(notas)
            arquivos.append({'tipo': tipo, 'arquivo': fn, 'importado_em': em, 'notas': len(notas)})
    return out, arquivos


def grupo_da_conta(conta, por_cls, bancos):
    """bancos / clientes / fornecedores / adiantamentos / outras, pelo cadastro de bancos e pelos nomes do plano
    (a própria conta e as sintéticas acima dela). Só contas patrimoniais entram na revisão."""
    cls = str(conta.get('classificacao') or '')
    if cls[:1] not in ('1', '2'):
        return ''
    if conta['conta'] in bancos:
        return 'bancos'
    partes = cls.split('.')
    nomes = [_n(conta.get('nome'))] + [_n(por_cls.get('.'.join(partes[:i]), '')) for i in range(len(partes) - 1, 0, -1)]
    for n in nomes:
        if re.search(r'ADIANTAMENTO', n):
            return 'adiantamentos'
        if re.search(r'FORNECEDOR', n):
            return 'fornecedores'
        if re.search(r'CLIENTE|DUPLICATAS? A RECEBER|CONTAS A RECEBER', n):
            return 'clientes'
        if re.search(r'BANCOS? CONTA MOVIMENTO|BANCOS? C/ ?MOVIMENTO|BANCOS? C/C|CONTA CORRENTE BANC', n):
            return 'bancos'
    return 'outras'


def competencias(contas, bals):
    comps = {b['fim'][:7] for b in bals if COMP.fullmatch(b['fim'][:7] or '')}
    if contas:
        ini = min(c['inicio_iso'] for c in contas if c['inicio_iso']) if any(c['inicio_iso'] for c in contas) else ''
        fim = max(c['fim_iso'] for c in contas)
        if ini and fim:
            comps.update(_meses(ini, fim))
    return sorted(comps, reverse=True)


def revisoes(db, cid):
    return {r[0]: {'revisor': r[1], 'em': r[2], 'saldo_aberto': r[3], 'itens_abertos': r[4], 'nota': r[5]}
            for r in _q(db, 'SELECT conta,revisor,em,saldo_aberto,itens_abertos,nota FROM razao_v18_revisao WHERE company_id=?', (cid,))}


def _revisao_mudou(db, cid, conta, rev, importado_em=''):
    """Devolve (mudou, motivo). Mudou depois da revisão quando:
    - o Razão da conta foi importado de novo depois da revisão (arquivo substituído ou novo período); ou
    - pelo critério do Conciliador de Razão, o saldo em aberto ou a quantidade de itens em aberto mudou.
    Se não der para calcular, pede conferência (mudou = None) em vez de afirmar que está revisada."""
    if importado_em and str(importado_em) > str(rev.get('em') or ''):
        return True, 'O Razão desta conta foi importado de novo depois da revisão.'
    try:
        import razao_v14
        _, _, _, _, _, resumo = razao_v14._visao(db, cid, conta)
        if rev['saldo_aberto'] != resumo['diferenca_aberta'] or rev['itens_abertos'] != resumo['itens_abertos']:
            return True, 'O saldo ou os itens em aberto mudaram depois da revisão.'
        return False, ''
    except Exception:
        return None, 'Não foi possível confirmar se a conta mudou depois da revisão.'


def _com_revisao(db, cid, conta, rev, importado_em):
    mudou, motivo = _revisao_mudou(db, cid, conta, rev, importado_em)
    return dict(rev, mudou=mudou, motivo=motivo)


SITUACOES = {'cliente': 'Aguardando o cliente', 'analise': 'Em análise', 'ajuste': 'Ajustar no sistema contábil', 'justificado': 'Justificado, permanece'}
# quem age em cada situação (a anotação do Razão não guarda nome de responsável; a situação diz de quem é a vez)
COM_QUEM = {'cliente': 'Cliente', 'analise': 'Escritório', 'ajuste': 'Escritório (sistema contábil)', 'justificado': '—'}


def pendencias_anotadas(db, cid, contas=None, hoje=''):
    """Fila das anotações do Conciliador de Razão (lançamento + situação + nota), com idade e o lançamento achado no
    Razão importado. Anotação cujo lançamento sumiu numa reimportação aparece como 'fora do Razão atual'."""
    from datetime import date
    contas = contas if contas is not None else razao_contas(db, cid)
    por = {c['conta']: c for c in contas}
    hoje_d = date.fromisoformat(hoje) if hoje else date.today()

    def dias(iso):
        try:
            return (hoje_d - date.fromisoformat(str(iso)[:10])).days
        except Exception:
            return None
    out = []
    for conta, k, st, nt, em in _q(db, 'SELECT conta,k,status,nota,em FROM razao_v18_notas WHERE company_id=?', (cid,)):
        c = por.get(conta)
        it = next((x for x in (c['itens'] if c else []) if x.get('k') == k), None)
        out.append({'conta': conta, 'nome': c['nome'] if c else '', 'k': k, 'situacao': st, 'situacao_rotulo': SITUACOES.get(st, st),
                    'com_quem': COM_QUEM.get(st, ''), 'nota': nt, 'anotado_em': em, 'dias_anotado': dias(em),
                    'data': it['data'] if it else '', 'historico': it.get('historico', '') if it else '', 'valor': str(it['valor']) if it else '',
                    'lado': it['lado'] if it else '', 'dias_lancamento': dias(it['data']) if it else None, 'no_razao': bool(it)})
    ordem = {'cliente': 0, 'ajuste': 1, 'analise': 2, 'justificado': 3}
    out.sort(key=lambda p: (ordem.get(p['situacao'], 9), -(p['dias_anotado'] or 0)))
    abertas = [p for p in out if p['situacao'] != 'justificado']
    return {'itens': out, 'resumo': {'abertas': len(abertas), 'justificadas': len(out) - len(abertas),
                                     'com_cliente': sum(1 for p in abertas if p['situacao'] == 'cliente'),
                                     'fora_do_razao': sum(1 for p in out if not p['no_razao']),
                                     'mais_antiga_dias': max((p['dias_anotado'] or 0 for p in abertas), default=0)}}


def anotacoes(db, cid, conta=None):
    sql = 'SELECT conta,k,status,nota,em FROM razao_v18_notas WHERE company_id=?' + (' AND conta=?' if conta else '')
    out = {}
    for c, k, st, nt, em in _q(db, sql, (cid, conta) if conta else (cid,)):
        out.setdefault(c, {})[k] = {'status': st, 'nota': nt, 'em': em}
    return out


def _saldo_bal(bal, codigo):
    if not bal:
        return None
    linha = next((r for r in bal['rows'] if str(r.get('codigo')) == str(codigo)), None)
    if not linha:
        return None
    v = VB.D(linha.get('saldo_atual'))
    return v


def _bancos_do_mes(db, cid, comp):
    """Extrato × Balancete do Fechamento (já existente). Sem o módulo, a aba mostra só Balancete × Razão."""
    try:
        import fechamento_v19 as F
        ext = [e for e in F._extratos(db, cid) if comp in e['competencias']]
        return [F.conferencia_saldo(db, cid, e) for e in ext]
    except Exception:
        return []


# ------------------------------------------------------------------ visão da empresa

def montar(db, cid, comp=''):
    contas = razao_contas(db, cid)
    bals = balancetes(db, cid)
    comps = competencias(contas, bals)
    if comp and not COMP.fullmatch(comp):
        raise ValueError('Competência inválida (use AAAA-MM)')
    comp = comp or (comps[0] if comps else '')
    out = {'competencia': comp, 'mes': nome_mes(comp) if comp else '', 'competencias': [{'id': c, 'mes': nome_mes(c)} for c in comps],
           'grupos': GRUPOS, 'avisos': [], 'contas': [], 'fontes': {}, 'resumo': {}, 'bancos': [], 'conferencia': None, 'variacoes': None,
           'pendencias': {'itens': [], 'resumo': {}}}
    if not comp:
        out['vazio'] = 'Importe o Razão (tela Razão) e o Balancete do mês para começar a revisão.'
        return out
    ini, fim = limites(comp)
    por_codigo, por_cls = plano(db, cid)
    bancos = codigos_banco(db, cid)
    bal = balancete_do_mes(bals, comp)
    bal_ant = balancete_do_mes(bals, mes_anterior(comp))
    fiscal, arq_fiscal = notas_fiscais(db, cid)
    revs = revisoes(db, cid)
    notas = anotacoes(db, cid)
    cobre = [c for c in contas if c['inicio_iso'] <= fim and c['fim_iso'] >= ini]
    out['fontes'] = {
        'balancete': {'arquivo': bal['arquivo'], 'fim': bal['fim'], 'importado_em': bal['importado_em']} if bal else None,
        'balancete_anterior': {'arquivo': bal_ant['arquivo'], 'fim': bal_ant['fim']} if bal_ant else None,
        'razao': {'contas': len(cobre), 'arquivos': sorted({c['arquivo'] for c in cobre}),
                  'ate': max((c['fim_iso'] for c in cobre), default='')},
        'fiscal': arq_fiscal}
    if not bal:
        out['avisos'].append(f'Nenhum Balancete importado termina em {nome_mes(comp)}: os saldos abaixo são os do Razão, sem a conferência com o Balancete.')
    if not cobre:
        out['avisos'].append(f'Nenhum Razão importado cobre {nome_mes(comp)}. Importe o Razão na tela Razão.')
    parciais = sorted({c['fim_iso'] for c in cobre if c['fim_iso'] < fim})
    if parciais:
        out['avisos'].append(f'Há Razão importado só até {_br(parciais[0])}: o saldo dessas contas é o daquela data.')
    ctx = SE.preparar(cobre, fim)
    linhas = []
    for c in cobre:
        grupo = grupo_da_conta(c, por_cls, bancos)
        if not grupo:
            continue
        ate = min(fim, c['fim_iso'])
        tipo_fiscal = 'entradas' if SE.natureza(c) == 'C' else 'saidas'
        # composição por documento só nas contas com terceiros; banco e "outras" entram pelo saldo (contrário / diferença)
        r = SE.resumo_conta(c, cobre, fiscal[tipo_fiscal], ate, ini, ctx) if grupo not in ('bancos', 'outras') else {
            'contrario': SE.contrario(c, ate), 'pontos': 0, 'pontos_fortes': 0, 'pontos_da_competencia': 0, 'valor_pontos': '0.00',
            'principal': '', 'saldo_razao': str(SE.saldo_em(c, ate).quantize(Decimal('0.01'))), 'saldo_anterior_sem_composicao': False,
            'documentos_abertos': 0}
        sb = _saldo_bal(bal, c['conta']) if ate == fim else None
        cmp_ = SE.comparar_saldos(sb, r['saldo_razao'])
        rev = revs.get(c['conta'])
        atencao = r['contrario'] or cmp_['status'] == 'divergente' or r['pontos_fortes'] > 0
        if grupo == 'outras' and not (r['contrario'] or cmp_['status'] == 'divergente') and not rev:
            continue                                       # fora dos grupos, só entra o que tem saldo contrário ou diferença
        if not atencao and not rev:
            continue
        if rev:
            rev = _com_revisao(db, cid, c['conta'], rev, c.get('importado_em'))
        linhas.append({'conta': c['conta'], 'nome': c['nome'], 'classificacao': c['classificacao'], 'grupo': grupo,
                       'saldo_balancete': None if sb is None else str(sb.quantize(Decimal('0.01'))), 'saldo_razao': r['saldo_razao'],
                       'diferenca': cmp_['diferenca'], 'status_saldo': cmp_['status'], 'contrario': r['contrario'],
                       'pontos': r['pontos_fortes'], 'pontos_leves': r['pontos'] - r['pontos_fortes'],
                       'pontos_da_competencia': r['pontos_da_competencia'], 'valor_pontos': r['valor_pontos'], 'principal': r['principal'],
                       'saldo_anterior_sem_composicao': r['saldo_anterior_sem_composicao'], 'atencao': atencao,
                       'revisao': rev, 'anotacoes': len(notas.get(c['conta'], {})), 'razao_ate': ate})
    # ordem explicável: saldo contrário, depois diferença com o Balancete, depois valor dos pontos
    linhas.sort(key=lambda l: (not l['contrario'], l['status_saldo'] != 'divergente', -abs(Decimal(l['valor_pontos'])), l['classificacao']))
    out['contas'] = linhas
    com_atencao = [l for l in linhas if l['atencao']]
    revisadas = [l for l in com_atencao if l['revisao'] and l['revisao']['mudou'] is False]
    out['resumo'] = {
        'contas_analisadas': len(cobre), 'com_atencao': len(com_atencao), 'revisadas': len(revisadas),
        'revisar_de_novo': sum(1 for l in linhas if l['revisao'] and l['revisao']['mudou'] is not False),
        'contrarias': sum(1 for l in linhas if l['contrario']), 'divergentes': sum(1 for l in linhas if l['status_saldo'] == 'divergente'),
        'texto': (f'{len(revisadas)} de {len(com_atencao)} contas com ponto de atenção revisadas' if com_atencao
                  else 'Nenhuma conta com ponto de atenção nas fontes importadas'),
        'criterio': 'Entra na lista a conta com saldo do lado contrário à natureza, com diferença entre o Balancete e o Razão, '
                    'ou com ponto de atenção forte (baixa sem documento, documento em outra conta, baixa em dobro, valor acima do fiscal). '
                    'É prioridade de revisão, não certeza de erro.'}
    out['bancos'] = _bancos_do_mes(db, cid, comp)
    out['pendencias'] = pendencias_anotadas(db, cid, contas)
    out['conferencia'] = CR.conferir(cobre, bancos, inicio=ini, fim=fim)
    if bal and bal_ant:
        out['variacoes'] = VB.comparar(bal['rows'], bal_ant['rows'])
        out['variacoes']['de'] = bal_ant['fim']; out['variacoes']['ate'] = bal['fim']
    elif bal:
        out['avisos'].append(f'Sem Balancete de {nome_mes(mes_anterior(comp))}: a aba "O que mudou" precisa dos dois meses.')
    return out


# ------------------------------------------------------------------ uma conta

def conta_detalhe(db, cid, conta, comp='', _cache=None):
    """Composição e pontos de atenção de uma conta. `_cache` (uso interno do dossiê): fontes já lidas, para não reler
    o Razão inteiro a cada conta."""
    cache = _cache if _cache is not None else {}
    contas = cache.get('contas') if 'contas' in cache else razao_contas(db, cid)
    c = next((x for x in contas if x['conta'] == str(conta)), None)
    if not c:
        return None
    bals = cache['bals'] if 'bals' in cache else balancetes(db, cid)
    if comp and not COMP.fullmatch(comp):
        raise ValueError('Competência inválida (use AAAA-MM)')
    comp = comp or c['fim_iso'][:7]
    ini, fim = limites(comp)
    ate = min(fim, c['fim_iso'])
    cobre = [x for x in contas if x['inicio_iso'] <= fim and x['fim_iso'] >= ini]
    fiscal, arq_fiscal = cache['fiscal'] if 'fiscal' in cache else notas_fiscais(db, cid)
    tipo_fiscal = 'entradas' if SE.natureza(c) == 'C' else 'saidas'
    a = SE.analisar(c, cobre, fiscal[tipo_fiscal], ate, ini, cache.get('ctx'))
    bal = balancete_do_mes(bals, comp)
    sb = _saldo_bal(bal, c['conta']) if ate == fim else None
    cmp_ = SE.comparar_saldos(sb, a['saldo_razao'])
    rev = revisoes(db, cid).get(c['conta'])
    if rev:
        rev = _com_revisao(db, cid, c['conta'], rev, c.get('importado_em'))
    por_codigo, por_cls = plano(db, cid)
    total_docs = len(a['documentos'])
    a['documentos'] = a['documentos'][:MAX_DOCUMENTOS]
    a.update({
        'competencia': comp, 'mes': nome_mes(comp), 'grupo': grupo_da_conta(c, por_cls, codigos_banco(db, cid)),
        'documentos_total': total_docs,
        'saldo_balancete': None if sb is None else str(sb.quantize(Decimal('0.01'))), 'diferenca_balancete': cmp_['diferenca'], 'status_saldo': cmp_['status'],
        'revisao': rev, 'anotacoes': anotacoes(db, cid, c['conta']).get(c['conta'], {}),
        'fontes': {'razao': {'arquivo': c['arquivo'], 'importado_em': c['importado_em'], 'sha256': c['sha256'][:12],
                             'periodo': [c['inicio_iso'], c['fim_iso']]},
                   'balancete': {'arquivo': bal['arquivo'], 'fim': bal['fim'], 'importado_em': bal['importado_em']} if bal else None,
                   'fiscal': [f for f in arq_fiscal if f['tipo'] == tipo_fiscal]},
        'limitacoes': [t for t in (
            'Saldo anterior sem composição detalhada: importe o Razão do período anterior para compor.' if a['saldo_anterior_sem_composicao'] else '',
            'Sem Balancete do mês: o saldo mostrado é o do Razão.' if sb is None else '',
            f'Razão importado só até {_br(c["fim_iso"])}.' if c['fim_iso'] < fim else '',
            'Sem relatório fiscal importado: não foi possível conferir se os documentos baixados existem no fiscal.' if not fiscal[tipo_fiscal] else '',
            'Vínculo "candidato" = mesmo valor, sem o número do documento: não confirma a baixa.') if t]})
    return a


def dossie(db, cid, comp=''):
    """Visão do mês + detalhe de cada conta listada (para o Excel do dossiê). Lê as fontes uma vez só."""
    visao = montar(db, cid, comp)
    if not visao.get('competencia') or visao.get('vazio'):
        return visao, {}
    ini, fim = limites(visao['competencia'])
    contas = razao_contas(db, cid)
    cobre = [x for x in contas if x['inicio_iso'] <= fim and x['fim_iso'] >= ini]
    cache = {'contas': contas, 'bals': balancetes(db, cid), 'fiscal': notas_fiscais(db, cid), 'ctx': SE.preparar(cobre, fim)}
    detalhes = {}
    for linha in visao['contas']:
        if linha['grupo'] in ('bancos', 'outras'):
            continue
        d = conta_detalhe(db, cid, linha['conta'], visao['competencia'], cache)
        if d:
            detalhes[linha['conta']] = d
    return visao, detalhes
