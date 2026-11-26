"""v3.0.201 — Conciliador de estoque dentro do Conciliador de Razão.

Para uma conta de estoque com o Razão importado, cruza o relatório de estoque que o cliente manda (quantidades por
produto) com o que está contabilizado:

  * de um lado o relatório (X), do outro o Razão (Y): as entradas do relatório (compras) são casadas com os débitos
    do Razão pelo número da nota e pelo valor; o que está só em um lado aparece para revisar;
  * o estoque final do relatório é avaliado a custo (custo médio móvel com o estoque avaliado no mês anterior, custo
    médio das entradas do mês, último custo aprovado ou custo informado pelo contador) e comparado com o saldo do Razão;
  * a diferença vira um ajuste PROPOSTO entre a conta de estoque e a conta de CMV, que só existe depois da aprovação
    humana e sai no arquivo de lote do sistema contábil (mesmo leiaute das provisões). Nada é lançado sozinho.

Inventário periódico: CMV apurado = estoque inicial (Razão) + entradas (débitos do Razão) − estoque final avaliado.
O que já foi baixado no Razão (créditos) é comparado com esse CMV; a diferença é o ajuste.
"""
from __future__ import annotations

import hashlib
import io
import json
import re
import uuid
import zipfile
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import Response

import estoque_relatorio_v3201 as L
from hub_api import _db, _local
from hub_setup import only, company_record

router = APIRouter(prefix='/api/v3201')
Z = Decimal(0)
C2 = Decimal('0.01')
MAX_BYTES = 80 * 1024 * 1024
SAFE_CONTA = re.compile(r'^\d{1,10}$')
TOL_ENTRADA = Decimal('0.01')        # 1% de folga entre quantidade × preço do relatório e o valor da nota no Razão
_ESTOQUE = re.compile(r'\b(ESTOQUES?|MERCADORIAS?|PRODUTOS? ACABADOS?|PRODUTOS? EM ELABORACAO|MATERIAS?[ -]PRIMAS?|INSUMOS?|ALMOXARIFADO|MATERIAL DE CONSUMO)\b')
_PALAVRA_VAZIA = {'ESTOQUE', 'ESTOQUES', 'DE', 'DO', 'DA', 'DOS', 'DAS', 'EM', 'E', 'PARA', 'A', 'O', 'GRAOS', 'GRANEL', 'MERCADORIA', 'MERCADORIAS', 'PRODUTO', 'PRODUTOS', 'REVENDA'}


def agora():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


def _schema(db):
    db.execute('''CREATE TABLE IF NOT EXISTS estoque_rel_v3201 (
        id TEXT PRIMARY KEY, company_id TEXT NOT NULL, chave TEXT NOT NULL, inicio TEXT NOT NULL, fim TEXT NOT NULL,
        produto TEXT NOT NULL, ref TEXT NOT NULL, local TEXT NOT NULL, cnpj TEXT NOT NULL, formato TEXT NOT NULL,
        filename TEXT NOT NULL, sha256 TEXT NOT NULL, dados_json TEXT NOT NULL, importado_em TEXT NOT NULL,
        UNIQUE(company_id, chave, inicio, fim))''')
    db.execute('''CREATE TABLE IF NOT EXISTS estoque_mapa_v3201 (
        company_id TEXT NOT NULL, chave TEXT NOT NULL, conta TEXT NOT NULL, em TEXT NOT NULL, PRIMARY KEY(company_id, chave))''')
    db.execute('''CREATE TABLE IF NOT EXISTS estoque_custo_v3201 (
        company_id TEXT NOT NULL, chave TEXT NOT NULL, fim TEXT NOT NULL, custo TEXT NOT NULL, nota TEXT NOT NULL, em TEXT NOT NULL,
        PRIMARY KEY(company_id, chave, fim))''')
    db.execute('''CREATE TABLE IF NOT EXISTS estoque_conta_v3201 (
        company_id TEXT NOT NULL, conta TEXT NOT NULL, conta_cmv TEXT NOT NULL, cc TEXT NOT NULL, em TEXT NOT NULL,
        PRIMARY KEY(company_id, conta))''')
    # avaliação aprovada de cada produto no fim do mês: é o estoque inicial avaliado do mês seguinte
    db.execute('''CREATE TABLE IF NOT EXISTS estoque_aval_v3201 (
        company_id TEXT NOT NULL, chave TEXT NOT NULL, fim TEXT NOT NULL, qtd TEXT NOT NULL, custo TEXT NOT NULL, valor TEXT NOT NULL,
        ajuste_id TEXT NOT NULL, PRIMARY KEY(company_id, chave, fim))''')
    db.execute('''CREATE TABLE IF NOT EXISTS estoque_ajuste_v3201 (
        id TEXT PRIMARY KEY, company_id TEXT NOT NULL, conta TEXT NOT NULL, fim TEXT NOT NULL, conta_cmv TEXT NOT NULL, cc TEXT NOT NULL,
        debito TEXT NOT NULL, credito TEXT NOT NULL, valor TEXT NOT NULL, historico TEXT NOT NULL, detalhe_json TEXT NOT NULL,
        aprovado_por TEXT NOT NULL, aprovado_em TEXT NOT NULL, desfeito_em TEXT)''')


def _q(v) -> Decimal:
    return Decimal(v).quantize(C2, ROUND_HALF_UP)


def chave_produto(p) -> str:
    raiz = re.sub(r'\D', '', p.get('cnpj') or '')
    ident = p.get('ref') or L.sem_acento(p.get('produto'))
    return f"{raiz}|{(p.get('local') or '').upper()}|{ident}"


def _iso_br(d):       # '01/10/2026' → '2026-10-01'
    if not d or '/' not in d: return d or ''
    dd, mm, aa = d.split('/'); return f'{aa}-{mm}-{dd}'


def _br(d):
    return f'{d[8:10]}/{d[5:7]}/{d[:4]}' if d and len(d) >= 10 else d


def parece_estoque(classificacao: str, nome: str) -> bool:
    return str(classificacao or '').startswith('1') and bool(_ESTOQUE.search(L.sem_acento(nome)))


def _tokens(t):
    return {w for w in re.findall(r'[A-Z]{3,}', L.sem_acento(t)) if w not in _PALAVRA_VAZIA}


def _json_dec(o):
    if isinstance(o, Decimal): return str(o)
    raise TypeError


# ---------------------------------------------------------------- importação do relatório

def importar_bytes(db, cid, raw: bytes, filename: str):
    """Lê um arquivo (PDF, XLSX, CSV ou ZIP com vários). Devolve [{arquivo, ok, produtos|erro}]. Só grava o que tem prova."""
    if raw[:2] == b'PK' and filename.lower().endswith('.zip'):
        out = []
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            for n in z.namelist():
                if n.endswith('/') or not n.lower().endswith(('.pdf', '.xlsx', '.csv')): continue
                out.extend(importar_bytes(db, cid, z.read(n), n))
        if not out: raise HTTPException(422, 'O ZIP não tem relatórios de estoque (PDF, XLSX ou CSV)')
        return out
    try:
        produtos = L.ler_arquivo(raw, filename)
    except L.ErroLeitura as e:
        return [{'arquivo': filename, 'ok': False, 'erro': str(e)}]
    raiz_emp = re.sub(r'\D', '', company_record(db, cid)[0] or '')[:8]
    sha = hashlib.sha256(raw).hexdigest()
    gravados = []
    for p in produtos:
        raiz = re.sub(r'\D', '', p['cnpj'])[:8]
        if raiz and raiz_emp and raiz != raiz_emp:
            return [{'arquivo': filename, 'ok': False, 'erro': f"O relatório é do CNPJ {p['cnpj']}, de outra empresa. Nada foi gravado."}]
        if not p['inicio'] or not p['fim']:
            return [{'arquivo': filename, 'ok': False, 'erro': 'Planilha sem período: informe o mês na tela antes de importar.'}]
    for p in produtos:
        ch = chave_produto(p)
        dados = {k: p[k] for k in ('qtd_anterior', 'qtd_entradas', 'qtd_saidas', 'qtd_final', 'valor_final', 'custo_unit', 'valor_entradas',
                                   'valor_saidas_venda', 'negativo_no_mes', 'unidade', 'arredondamento', 'qtd_compras', 'valor_compras') if k in p}
        dados['linhas'] = p['linhas']
        db.execute('DELETE FROM estoque_rel_v3201 WHERE company_id=? AND chave=? AND inicio=? AND fim=?', (cid, ch, p['inicio'], p['fim']))
        db.execute('INSERT INTO estoque_rel_v3201 VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)', (
            uuid.uuid4().hex[:16], cid, ch, p['inicio'], p['fim'], p['produto'], p['ref'] or '', p['local'] or '', p['cnpj'] or '', p['formato'],
            filename[:200], sha, json.dumps(dados, default=_json_dec, ensure_ascii=False), agora()))
        gravados.append({'produto': p['produto'], 'local': p['local'], 'qtd_final': str(p['qtd_final']), 'periodo': [p['inicio'], p['fim']],
                         'linhas': len(p['linhas']), 'negativo': bool(p.get('negativo_no_mes'))})
    return [{'arquivo': filename, 'ok': True, 'produtos': gravados}]


def _relatorios(db, cid, fim=None):
    sql = 'SELECT id,chave,inicio,fim,produto,ref,local,cnpj,formato,filename,dados_json,importado_em FROM estoque_rel_v3201 WHERE company_id=?'
    args = [cid]
    if fim: sql += ' AND fim=?'; args.append(fim)
    out = []
    for r in db.execute(sql + ' ORDER BY produto, local', args):
        d = dict(zip(('id', 'chave', 'inicio', 'fim', 'produto', 'ref', 'local', 'cnpj', 'formato', 'arquivo', 'dados', 'importado_em'), r))
        d['dados'] = json.loads(d['dados']); out.append(d)
    return out


# ---------------------------------------------------------------- avaliação a custo

def avaliar(db, cid, rel) -> dict:
    """Custo unitário e valor do estoque final de um produto. A escolha do método fica visível na tela."""
    d, ch = rel['dados'], rel['chave']
    D = lambda k: Decimal(str(d[k])) if d.get(k) not in (None, '') else None
    qf, qa, qe = D('qtd_final') or Z, D('qtd_anterior'), D('qtd_entradas')
    ve, qe = (D('valor_compras'), D('qtd_compras')) if d.get('qtd_compras') not in (None, '') else (D('valor_entradas'), qe)
    inf = db.execute('SELECT custo,nota FROM estoque_custo_v3201 WHERE company_id=? AND chave=? AND fim=?', (cid, ch, rel['fim'])).fetchone()
    ant = db.execute('SELECT fim,qtd,custo,valor FROM estoque_aval_v3201 WHERE company_id=? AND chave=? AND fim<? ORDER BY fim DESC LIMIT 1',
                     (cid, ch, rel['inicio'])).fetchone()
    custo, metodo, memoria = None, 'sem_custo', ''
    if inf:
        custo, metodo, memoria = Decimal(inf[0]), 'informado', f'Custo informado pelo contador{": " + inf[1] if inf[1] else ""}'
    elif D('valor_final') is not None:
        vf = D('valor_final')
        custo = (vf / qf) if qf else (D('custo_unit') or Z)
        metodo, memoria = 'relatorio', 'Valor do estoque trazido pelo próprio relatório'
    elif ant and qa is not None and qe and ve is not None and (qa + qe) > 0 and qa >= 0:
        v_ant = qa * Decimal(ant[2])
        custo = (v_ant + ve) / (qa + qe)
        metodo = 'medio_movel'
        memoria = (f'Custo médio móvel: (estoque inicial {qa} × custo aprovado em {_br(ant[0])} {Decimal(ant[2]):.6f} + compras R$ {_q(ve)}) '
                   f'÷ ({qa} + {qe})')
    elif qe and ve:
        custo, metodo = ve / qe, 'medio_entradas'
        memoria = f'Custo médio das compras do mês: R$ {_q(ve)} ÷ {qe}'
    elif ant:
        custo, metodo, memoria = Decimal(ant[2]), 'ultimo_custo', f'Último custo aprovado ({_br(ant[0])})'
    # quantidade negativa não existe fisicamente: não entra no valor do estoque (fica o alerta para corrigir no cliente)
    valor = _q(qf * custo) if custo is not None and qf > 0 else Z
    alertas = []
    if qf < 0: alertas.append('Estoque final negativo no relatório: fica fora do valor; corrigir no sistema do cliente')
    elif d.get('negativo_no_mes'): alertas.append('O saldo ficou negativo durante o mês (saída antes da entrada)')
    if custo is None and qf: alertas.append('Sem custo: informe o custo unitário')
    if ant and qa is not None and Decimal(ant[1]) != qa:
        alertas.append(f'Estoque inicial do relatório ({qa}) difere do final aprovado em {_br(ant[0])} ({Decimal(ant[1])})')
    return {'custo': None if custo is None else str(custo.quantize(Decimal('0.000001'))), 'valor': str(valor), 'metodo': metodo,
            'memoria': memoria, 'alertas': alertas}


# ---------------------------------------------------------------- entradas: relatório × Razão

def _num(t):
    return (t or '').lstrip('0') or (t or '')


def cruzar_entradas(entradas_rel, debitos_razao):
    """Entradas do relatório (doc, data, valor = qtd × preço) × débitos do Razão. Casa primeiro pelo número da nota no
    histórico com valor dentro de 1%, depois pelo mesmo valor (até R$ 1,00) em até 5 dias. Devolve casados e sobras."""
    from razao_v14 import numero_nota
    por_nota = defaultdict(list)
    for i, x in enumerate(debitos_razao):
        n = numero_nota(x.get('historico'))
        if n: por_nota[n].append(i)
    usados_r, casados, so_rel = set(), [], []
    # agrupa linhas do mesmo documento (uma nota com dois itens vira um valor só)
    grupos = defaultdict(list)
    for e in entradas_rel: grupos[(e['chave'], e['doc'], e['data'])].append(e)
    docs = []
    for (_, doc, dt), es in grupos.items():
        docs.append({'doc': doc, 'data': dt, 'valor': _q(sum((Decimal(x['valor']) for x in es), Z)), 'qtd': sum((Decimal(x['qtd']) for x in es), Z),
                     'historico': es[0]['historico'], 'produto': es[0]['produto'], 'local': es[0]['local']})
    # mesma nota em produtos/locais diferentes soma no mesmo débito do Razão
    por_doc = defaultdict(list)
    # mesma nota = mesmo número e mesmo fornecedor (fornecedores diferentes podem ter notas de mesmo número)
    for x in docs: por_doc[(_num(x['doc']), L.sem_acento(x['historico'])[:40])].append(x)
    pendentes = []
    for (n, _), xs in por_doc.items():
        tot = sum((x['valor'] for x in xs), Z)
        cands = [i for i in por_nota.get(n, []) if i not in usados_r]
        alvo = next((i for i in cands if abs(Decimal(debitos_razao[i]['valor']) - tot) <= max(Decimal('1'), tot * TOL_ENTRADA)), None)
        if alvo is None and len(cands) > 1:
            soma = sum((Decimal(debitos_razao[i]['valor']) for i in cands), Z)
            if abs(soma - tot) <= max(Decimal('1'), tot * TOL_ENTRADA):
                for i in cands: usados_r.add(i)
                casados.append({'relatorio': xs, 'razao': [debitos_razao[i] for i in cands], 'como': 'nota', 'diferenca': str(_q(soma - tot))}); continue
        if alvo is not None:
            usados_r.add(alvo)
            casados.append({'relatorio': xs, 'razao': [debitos_razao[alvo]], 'como': 'nota', 'diferenca': str(_q(Decimal(debitos_razao[alvo]['valor']) - tot))})
        else:
            pendentes.extend(xs)
    por_valor = defaultdict(list)
    for i, x in enumerate(debitos_razao):
        if i not in usados_r: por_valor[_q(Decimal(x['valor']))].append(i)
    for x in pendentes:
        achou = None
        for v in (x['valor'], x['valor'] - C2, x['valor'] + C2):
            for i in por_valor.get(v, []):
                if i not in usados_r and abs((date.fromisoformat(debitos_razao[i]['data']) - date.fromisoformat(x['data'])).days) <= 5:
                    achou = i; break
            if achou is not None: break
        if achou is not None:
            usados_r.add(achou)
            casados.append({'relatorio': [x], 'razao': [debitos_razao[achou]], 'como': 'valor', 'diferenca': str(_q(Decimal(debitos_razao[achou]['valor']) - x['valor']))})
        else:
            so_rel.append(x)
    so_razao = [x for i, x in enumerate(debitos_razao) if i not in usados_r]
    return casados, so_rel, so_razao


# ---------------------------------------------------------------- conferência da conta

def _conta_razao(db, cid, conta):
    r = db.execute('SELECT classificacao,nome,inicio,fim,saldo_anterior,total_debito,total_credito,saldo_final,lancamentos_json FROM razao_v14_contas '
                   'WHERE company_id=? AND conta=?', (cid, conta)).fetchone()
    if not r: raise HTTPException(404, 'Razão desta conta ainda não importado')
    k = ('classificacao', 'nome', 'inicio', 'fim', 'saldo_anterior', 'total_debito', 'total_credito', 'saldo_final', 'itens')
    c = dict(zip(k, r)); c['itens'] = json.loads(c['itens']); c['conta'] = conta
    return c


def _mapa(db, cid):
    return {ch: ct for ch, ct in db.execute('SELECT chave,conta FROM estoque_mapa_v3201 WHERE company_id=?', (cid,))}


def periodos(db, cid):
    return [{'inicio': a, 'fim': b, 'produtos': n} for a, b, n in db.execute(
        'SELECT inicio,fim,COUNT(*) FROM estoque_rel_v3201 WHERE company_id=? GROUP BY inicio,fim ORDER BY fim DESC', (cid,))]


def conferencia(db, cid, conta, fim=''):
    _schema(db)
    c = _conta_razao(db, cid, conta)
    pers = periodos(db, cid)
    rz_fim = _iso_br(c['fim'])
    if not fim:
        fim = next((p['fim'] for p in pers if p['fim'] == rz_fim), pers[0]['fim'] if pers else '')
    rels = _relatorios(db, cid, fim) if fim else []
    mapa = _mapa(db, cid)
    contas_nomes = {k: (cl, n) for k, cl, n in db.execute('SELECT conta,classificacao,nome FROM razao_v14_contas WHERE company_id=?', (cid,))}
    tok_conta = _tokens(c['nome'])
    produtos, desta = [], []
    for r in rels:
        dd = r['dados']
        av = avaliar(db, cid, r)
        ligado = mapa.get(r['chave'], '')
        sug = (not ligado) and bool(tok_conta & _tokens(r['produto']))
        item = {'chave': r['chave'], 'id': r['id'], 'produto': r['produto'], 'ref': r['ref'], 'local': r['local'], 'cnpj': r['cnpj'], 'arquivo': r['arquivo'],
                'formato': r['formato'], 'qtd_anterior': dd.get('qtd_anterior'), 'qtd_entradas': dd.get('qtd_entradas'), 'qtd_saidas': dd.get('qtd_saidas'),
                'qtd_final': dd.get('qtd_final'), 'valor_entradas': dd.get('valor_entradas'), 'linhas': len(dd.get('linhas') or []),
                'conta': ligado, 'conta_nome': (contas_nomes.get(ligado) or ('', ''))[1], 'sugerida': sug, **av}
        produtos.append(item)
        if ligado == conta: desta.append((item, r))
    estoque_final = sum((Decimal(i['valor']) for i, _ in desta), Z)
    sa, td, tc, sf = (Decimal(c[k]) for k in ('saldo_anterior', 'total_debito', 'total_credito', 'saldo_final'))
    dif = sf - estoque_final
    cmv_apurado = sa + td - estoque_final
    # entradas X × Y (só das linhas de entrada com preço)
    entradas = []
    for i, r in desta:
        for ln in r['dados'].get('linhas') or []:
            q = Decimal(str(ln['entrada']))
            if q > 0:
                entradas.append({'chave': i['chave'], 'produto': i['produto'], 'local': i['local'], 'doc': ln['doc'], 'data': ln['data'],
                                 'historico': ln['historico'], 'tipo': ln['tipo'], 'qtd': str(q), 'valor': str(_q(q * Decimal(str(ln['vl_unit']))))})
    debitos = [x for x in c['itens'] if x['lado'] == 'D']
    casados, so_rel, so_rz = cruzar_entradas(entradas, debitos) if entradas or debitos else ([], [], [])
    cfg = db.execute('SELECT conta_cmv,cc FROM estoque_conta_v3201 WHERE company_id=? AND conta=?', (cid, conta)).fetchone()
    ajustes = [dict(zip(('id', 'fim', 'conta_cmv', 'debito', 'credito', 'valor', 'historico', 'aprovado_por', 'aprovado_em'), a)) for a in db.execute(
        'SELECT id,fim,conta_cmv,debito,credito,valor,historico,aprovado_por,aprovado_em FROM estoque_ajuste_v3201 WHERE company_id=? AND conta=? '
        'AND desfeito_em IS NULL ORDER BY aprovado_em DESC', (cid, conta))]
    avisos = []
    if fim and rz_fim and fim != rz_fim:
        avisos.append(f'O Razão vai até {c["fim"]} e o relatório de estoque até {_br(fim)}: compare o mesmo mês.')
    if not desta and rels:
        avisos.append('Nenhum produto do relatório está ligado a esta conta: marque os produtos e use "Ligar a esta conta".')
    sem_custo = [i['produto'] for i, _ in desta if i['metodo'] == 'sem_custo' and Decimal(str(i['qtd_final'] or 0)) > 0]
    negativos = [f"{i['produto']} {i['local']}".strip() for i, _ in desta if Decimal(str(i['qtd_final'] or 0)) < 0]
    ja = next((a for a in ajustes if a['fim'] == fim), None)
    proposta = None
    if desta and dif != Z and not ja:
        cmv = cfg[0] if cfg else ''
        if dif > 0: deb, cre, txt = cmv, conta, 'Estoque contábil maior que o relatório: baixa da diferença para o CMV'
        else: deb, cre, txt = conta, cmv, 'Estoque contábil menor que o relatório: estorno de CMV para o estoque'
        proposta = {'debito': deb, 'credito': cre, 'valor': str(_q(abs(dif))), 'data': fim, 'explicacao': txt, 'conta_cmv': cmv,
                    'historico': f"AJUSTE DE ESTOQUE CONF. RELATORIO {_br(fim)[3:]} - {c['nome']}"[:200], 'bloqueios': []}
        if not cmv: proposta['bloqueios'].append('Informe a conta de CMV (custo da mercadoria vendida)')
        if sem_custo: proposta['bloqueios'].append(f"Produto sem custo: {', '.join(sem_custo[:5])}")
        if avisos and fim != rz_fim: proposta['bloqueios'].append('O Razão e o relatório são de meses diferentes')
    return {
        'conta': {'conta': conta, 'classificacao': c['classificacao'], 'nome': c['nome'], 'inicio': c['inicio'], 'fim': c['fim'],
                  'parece_estoque': parece_estoque(c['classificacao'], c['nome'])},
        'periodos': pers, 'fim': fim,
        'razao': {'saldo_anterior': str(sa), 'debitos': str(td), 'creditos': str(tc), 'saldo_final': str(sf)},
        'relatorio': {'estoque_final': str(_q(estoque_final)), 'produtos': len(desta), 'valor_entradas': str(_q(sum((Decimal(e['valor']) for e in entradas), Z)))},
        'diferenca': str(_q(dif)), 'cmv_apurado': str(_q(cmv_apurado)), 'cmv_lancado': str(tc),
        'produtos': produtos, 'negativos': negativos,
        'entradas': {'casados': len(casados), 'valor_casado': str(_q(sum((Decimal(r['valor']) for m in casados for r in m['razao']), Z))),
                     'so_relatorio': so_rel[:500], 'so_razao': so_rz[:500], 'n_so_relatorio': len(so_rel), 'n_so_razao': len(so_rz),
                     'diferencas_valor': [m for m in casados if Decimal(m['diferenca']) != Z][:200],
                     'valor_so_relatorio': str(_q(sum((x['valor'] for x in so_rel), Z))),
                     'valor_so_razao': str(_q(sum((Decimal(x['valor']) for x in so_rz), Z)))},
        'config': {'conta_cmv': cfg[0] if cfg else '', 'cc': cfg[1] if cfg else '',
                   'conta_cmv_nome': (contas_nomes.get(cfg[0]) or ('', ''))[1] if cfg else ''},
        'proposta': proposta, 'ajuste_do_mes': ja, 'ajustes': ajustes, 'avisos': avisos,
    }


# ---------------------------------------------------------------- rotas

def _quem(req):
    try:
        import usuarios_v210 as SV
        u = SV.usuario_da_sessao(req) if SV.servidor() else None
        return (u or {}).get('nome') or (u or {}).get('login') or 'este computador'
    except Exception:
        return 'este computador'


async def _corpo(req):
    try: return await req.json()
    except Exception: raise HTTPException(422, 'Corpo inválido')


@router.post('/company/{company_id}/estoque/relatorios')
async def importar(company_id: str, req: Request):
    """Um arquivo por chamada (a tela manda um por vez e mostra o andamento). Campo 'caminho' leva a pasta de origem."""
    _local(req); cid = only(company_id)
    form = await req.form(max_files=1, max_fields=4)
    try:
        up = form.get('file')
        if not up: raise HTTPException(422, 'Envie o relatório de estoque (PDF, XLSX, CSV ou ZIP)')
        raw = await up.read(MAX_BYTES + 1)
        if len(raw) > MAX_BYTES: raise HTTPException(413, f'Arquivo acima de {MAX_BYTES // (1024 * 1024)} MB')
        nome = str(form.get('caminho') or up.filename or 'relatorio')[:240]
    finally:
        await form.close()
    if nome.lower().endswith('.rar'):
        raise HTTPException(422, 'Arquivo .rar: extraia a pasta e escolha "Escolher pasta", ou compacte em .zip')
    from starlette.concurrency import run_in_threadpool

    def rodar():
        with _db() as db:
            _schema(db)
            return importar_bytes(db, cid, raw, nome)
    return {'arquivos': await run_in_threadpool(rodar)}


@router.get('/company/{company_id}/estoque/relatorios')
def listar(company_id: str, req: Request, fim: str = ''):
    _local(req, False); cid = only(company_id)
    with _db() as db:
        _schema(db)
        mapa = _mapa(db, cid)
        rels = [{k: r[k] for k in ('id', 'chave', 'inicio', 'fim', 'produto', 'ref', 'local', 'cnpj', 'arquivo', 'importado_em')} | {'conta': mapa.get(r['chave'], ''), 'qtd_final': r['dados'].get('qtd_final')}
                for r in _relatorios(db, cid, fim or None)]
        return {'periodos': periodos(db, cid), 'relatorios': rels}


@router.delete('/company/{company_id}/estoque/relatorios')
def excluir_periodo(company_id: str, req: Request, fim: str):
    _local(req); cid = only(company_id)
    with _db() as db:
        _schema(db)
        n = db.execute('DELETE FROM estoque_rel_v3201 WHERE company_id=? AND fim=?', (cid, fim)).rowcount
    return {'excluidos': n}


@router.get('/company/{company_id}/estoque/conferencia/{conta}')
def ver(company_id: str, conta: str, req: Request, fim: str = ''):
    _local(req, False); cid = only(company_id)
    if not SAFE_CONTA.fullmatch(conta): raise HTTPException(422, 'Conta inválida')
    with _db() as db:
        return conferencia(db, cid, conta, fim)


@router.post('/company/{company_id}/estoque/mapa')
async def ligar(company_id: str, req: Request):
    """{chaves: [...], conta: '1234' | ''} — liga (ou desliga, com conta vazia) produtos a uma conta de estoque."""
    _local(req); cid = only(company_id)
    b = await _corpo(req)
    chaves = [str(x)[:200] for x in (b.get('chaves') or [])][:2000]
    conta = str(b.get('conta') or '')
    if conta and not SAFE_CONTA.fullmatch(conta): raise HTTPException(422, 'Conta inválida')
    if not chaves: raise HTTPException(422, 'Escolha ao menos um produto')
    with _db() as db:
        _schema(db)
        for ch in chaves:
            if conta: db.execute('INSERT OR REPLACE INTO estoque_mapa_v3201 VALUES (?,?,?,?)', (cid, ch, conta, agora()))
            else: db.execute('DELETE FROM estoque_mapa_v3201 WHERE company_id=? AND chave=?', (cid, ch))
    return {'ok': True, 'produtos': len(chaves)}


@router.post('/company/{company_id}/estoque/custo')
async def informar_custo(company_id: str, req: Request):
    """{chave, fim, custo: '2,41' | ''} — custo unitário informado para o mês (vazio volta ao cálculo)."""
    _local(req); cid = only(company_id)
    b = await _corpo(req)
    ch, fim = str(b.get('chave') or '')[:200], str(b.get('fim') or '')[:10]
    if not ch or not re.fullmatch(r'\d{4}-\d{2}-\d{2}', fim): raise HTTPException(422, 'Produto ou mês inválido')
    with _db() as db:
        _schema(db)
        if str(b.get('custo') or '').strip() == '':
            db.execute('DELETE FROM estoque_custo_v3201 WHERE company_id=? AND chave=? AND fim=?', (cid, ch, fim)); return {'ok': True}
        try: v = L.dec(b.get('custo'))
        except L.ErroLeitura: raise HTTPException(422, 'Custo inválido')
        if v < 0: raise HTTPException(422, 'Custo não pode ser negativo')
        db.execute('INSERT OR REPLACE INTO estoque_custo_v3201 VALUES (?,?,?,?,?,?)', (cid, ch, fim, str(v), str(b.get('nota') or '')[:200], agora()))
    return {'ok': True}


@router.post('/company/{company_id}/estoque/conta/{conta}')
async def configurar_conta(company_id: str, conta: str, req: Request):
    """{conta_cmv, cc} — contrapartida do ajuste desta conta de estoque."""
    _local(req); cid = only(company_id)
    b = await _corpo(req)
    cmv, cc = str(b.get('conta_cmv') or '').strip(), str(b.get('cc') or '').strip()[:20]
    if not SAFE_CONTA.fullmatch(conta) or (cmv and not SAFE_CONTA.fullmatch(cmv)): raise HTTPException(422, 'Conta inválida (use o código reduzido)')
    if cmv == conta: raise HTTPException(422, 'A conta de CMV não pode ser a própria conta de estoque')
    with _db() as db:
        _schema(db)
        db.execute('INSERT OR REPLACE INTO estoque_conta_v3201 VALUES (?,?,?,?,?)', (cid, conta, cmv, cc, agora()))
    return {'ok': True}


@router.post('/company/{company_id}/estoque/conferencia/{conta}/aprovar')
async def aprovar(company_id: str, conta: str, req: Request):
    """Aprovação humana: recalcula no servidor, confere com o valor que a pessoa viu e grava o ajuste e a avaliação."""
    _local(req); cid = only(company_id)
    if not SAFE_CONTA.fullmatch(conta): raise HTTPException(422, 'Conta inválida')
    b = await _corpo(req)
    fim, visto = str(b.get('fim') or ''), str(b.get('valor') or '')
    hist = re.sub(r'\s+', ' ', str(b.get('historico') or '')).strip()[:200]
    with _db() as db:
        cf = conferencia(db, cid, conta, fim)
        if cf['fim'] != fim: raise HTTPException(422, 'Mês do relatório não encontrado')
        if cf['ajuste_do_mes']: raise HTTPException(409, 'Já existe ajuste aprovado deste mês para esta conta: desfaça antes de aprovar outro')
        p = cf['proposta']
        valor = Decimal(p['valor']) if p else Z
        if visto and _q(L.dec(visto)) != valor:
            raise HTTPException(409, 'Os números mudaram desde que a tela foi aberta: atualize e confira de novo')
        if p and p['bloqueios']: raise HTTPException(422, '; '.join(p['bloqueios']))
        if not cf['relatorio']['produtos']: raise HTTPException(422, 'Nenhum produto ligado a esta conta')
        aid = uuid.uuid4().hex[:16]
        det = {'estoque_final': cf['relatorio']['estoque_final'], 'saldo_razao': cf['razao']['saldo_final'], 'cmv_apurado': cf['cmv_apurado'],
               'produtos': [{k: i[k] for k in ('chave', 'produto', 'local', 'qtd_final', 'custo', 'valor', 'metodo')} for i in cf['produtos'] if i['conta'] == conta]}
        db.execute('INSERT INTO estoque_ajuste_v3201 VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,NULL)', (
            aid, cid, conta, fim, cf['config']['conta_cmv'], cf['config']['cc'], p['debito'] if p else '', p['credito'] if p else '', str(valor),
            hist or (p['historico'] if p else 'AVALIACAO DE ESTOQUE CONFERIDA SEM DIFERENCA'), json.dumps(det, ensure_ascii=False), _quem(req), agora()))
        for i in det['produtos']:
            if i['custo'] is None: continue
            db.execute('INSERT OR REPLACE INTO estoque_aval_v3201 VALUES (?,?,?,?,?,?,?)', (cid, i['chave'], fim, str(i['qtd_final']), i['custo'], i['valor'], aid))
        try:
            import razao_v14 as RZ
            RZ._schema(db); RZ._trilha(db, cid, conta, 'ajuste_estoque', {'id': aid, 'fim': fim, 'valor': str(valor), 'debito': p['debito'] if p else '', 'credito': p['credito'] if p else ''})
        except Exception:
            pass
    return {'id': aid, 'valor': str(valor), 'lancamento': bool(p)}


@router.post('/company/{company_id}/estoque/ajuste/{aid}/desfazer')
def desfazer(company_id: str, aid: str, req: Request):
    _local(req); cid = only(company_id)
    with _db() as db:
        _schema(db)
        r = db.execute('SELECT conta FROM estoque_ajuste_v3201 WHERE company_id=? AND id=? AND desfeito_em IS NULL', (cid, aid)).fetchone()
        if not r: raise HTTPException(404, 'Ajuste não encontrado')
        db.execute('UPDATE estoque_ajuste_v3201 SET desfeito_em=? WHERE company_id=? AND id=?', (agora(), cid, aid))
        db.execute('DELETE FROM estoque_aval_v3201 WHERE company_id=? AND ajuste_id=?', (cid, aid))
        try:
            import razao_v14 as RZ
            RZ._trilha(db, cid, r[0], 'ajuste_estoque_desfeito', {'id': aid})
        except Exception:
            pass
    return {'ok': True}


def _ajustes_do_mes(db, cid, fim, conta=''):
    sql = 'SELECT conta,fim,debito,credito,valor,historico,cc FROM estoque_ajuste_v3201 WHERE company_id=? AND fim=? AND desfeito_em IS NULL AND valor<>\'0\' AND debito<>\'\''
    args = [cid, fim]
    if conta: sql += ' AND conta=?'; args.append(conta)
    return db.execute(sql + ' ORDER BY conta', args).fetchall()


@router.get('/company/{company_id}/estoque/ajustes.txt')
def arquivo_ajustes(company_id: str, req: Request, fim: str, conta: str = ''):
    """Arquivo de lote para o sistema contábil (o mesmo leiaute das provisões): só ajustes aprovados e não desfeitos."""
    _local(req, False); cid = only(company_id)
    from centro_custo_conc_v3104 import arquivo_lote_cc
    with _db() as db:
        _schema(db)
        rows = _ajustes_do_mes(db, cid, fim, conta)
    if not rows: raise HTTPException(404, 'Nenhum ajuste de estoque aprovado neste mês')
    lancs = []
    for ct, f, deb, cre, v, h, cc in rows:
        lancs.append({'date': f, 'debit': deb, 'credit': cre, 'value': v, 'history': h,
                      'cc_debit': cc if deb != ct else '', 'cc_credit': cc if cre != ct else ''})
    nome = f'ajuste_estoque_{fim[:7]}.txt'
    return Response(arquivo_lote_cc(lancs), media_type='text/plain; charset=windows-1252', headers={'content-disposition': f'attachment; filename="{nome}"'})


@router.get('/company/{company_id}/estoque/conferencia-xlsx/{conta}')
def excel(company_id: str, conta: str, req: Request, fim: str = ''):
    _local(req, False); cid = only(company_id)
    if not SAFE_CONTA.fullmatch(conta): raise HTTPException(422, 'Conta inválida')
    from openpyxl import Workbook
    from openpyxl.styles import Font
    with _db() as db:
        cf = conferencia(db, cid, conta, fim)
    N = lambda v: float(v) if v not in (None, '') else None
    wb = Workbook(); ws = wb.active; ws.title = 'Conferência'
    b = Font(bold=True)
    ws.append([f"Conferência de estoque · conta {conta} {cf['conta']['nome']} · mês {_br(cf['fim'])}"]); ws['A1'].font = b
    for rot, v in (('Saldo anterior (Razão)', cf['razao']['saldo_anterior']), ('Entradas (débitos do Razão)', cf['razao']['debitos']),
                   ('Estoque final avaliado (relatório)', cf['relatorio']['estoque_final']), ('CMV apurado', cf['cmv_apurado']),
                   ('CMV já baixado (créditos do Razão)', cf['cmv_lancado']), ('Saldo final no Razão', cf['razao']['saldo_final']),
                   ('Diferença (Razão − relatório)', cf['diferenca'])):
        ws.append([rot, N(v)])
    ws.append([])
    ws.append(['Produto', 'Local', 'Ref.', 'Qtd. anterior', 'Entradas', 'Saídas', 'Qtd. final', 'Custo unit.', 'Valor', 'Método', 'Memória', 'Alertas'])
    for c in ws[ws.max_row]: c.font = b
    for i in cf['produtos']:
        if i['conta'] != conta: continue
        ws.append([i['produto'], i['local'], i['ref'], N(i['qtd_anterior']), N(i['qtd_entradas']), N(i['qtd_saidas']), N(i['qtd_final']),
                   N(i['custo']), N(i['valor']), i['metodo'], i['memoria'], '; '.join(i['alertas'])])
    e = cf['entradas']
    w2 = wb.create_sheet('Só no relatório')
    w2.append(['Data', 'Documento', 'Produto', 'Local', 'Histórico', 'Quantidade', 'Valor (qtd × preço)'])
    for x in e['so_relatorio']: w2.append([_br(x['data']), x['doc'], x['produto'], x['local'], x['historico'], N(x['qtd']), N(x['valor'])])
    w3 = wb.create_sheet('Só no Razão')
    w3.append(['Data', 'Número', 'Histórico', 'Valor'])
    for x in e['so_razao']: w3.append([_br(x['data']), x['numero'], x['historico'], N(x['valor'])])
    for w in (ws, w2, w3):
        for col, lg in zip('ABCDEFGHIJKL', (34, 10, 10, 14, 14, 14, 14, 12, 16, 14, 60, 50)): w.column_dimensions[col].width = lg
    out = io.BytesIO(); wb.save(out)
    return Response(out.getvalue(), media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
                    headers={'content-disposition': f'attachment; filename="conferencia_estoque_{conta}_{cf["fim"][:7]}.xlsx"'})
