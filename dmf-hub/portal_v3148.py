"""v3.0.148 — Portal do cliente: acesso só de consulta, por empresa e por mês, com e-mail e senha.

Regras de segurança (deny-by-default):
  * o papel 'cliente' só alcança /portal, /api/portal/* e as rotas de login/sessão (ver `barra_cliente`, chamada pelo
    middleware do server.py ANTES de qualquer outra checagem). Qualquer outra rota responde 403 (API) ou volta ao /portal;
  * o cliente só recebe empresas ligadas a ele pelo administrador (tabela portal_acesso_v3148) e SÓ os meses que o
    administrador publicou (portal_meses_v3148). Nada aparece sozinho;
  * os dados vão reduzidos (`dados_do_cliente`): sem Razão, lançamentos, conferência, avisos, arquivos ou histórico.
    Só valores por conta (balancete/movimento), gastos por centro de custo e as mensagens do escritório;
  * não há rota de escrita para o cliente. Revogar = remover o acesso da empresa ou bloquear o usuário (derruba a sessão)."""
from __future__ import annotations

import base64
import hashlib
import json
import re
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException, Request

router = APIRouter()
SECOES = [('geral', 'Visão geral'), ('resultado', 'Resultado'), ('centros', 'Centros de custo'), ('evolucao', 'Evolução'), ('posicao', 'Posição patrimonial'), ('book', 'Book de Resultados (PDF)'),
          ('lancamentos', 'Lançamentos ao clicar numa conta (histórico do Razão)'),
          ('notas', 'Produtos e serviços das notas vinculadas aos lançamentos publicados')]
SECOES_VALIDAS = [k for k, _ in SECOES]
# v3.0.160: 'lancamentos' mostra histórico do Razão (fornecedor, nota, às vezes nome de funcionário): só entra se o escritório marcar
SECOES_PADRAO = [k for k in SECOES_VALIDAS if k not in ('lancamentos', 'notas')]
LIMITE_LANC = 3000
MES = re.compile(r'^\d{4}-(0[1-9]|1[0-2])$')
SEM_NOME = 'Não alocado'


def _agora():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


def schema(db):
    db.execute('CREATE TABLE IF NOT EXISTS portal_acesso_v3148 (user_id TEXT NOT NULL, company_id TEXT NOT NULL, criado_em TEXT NOT NULL, por TEXT, '
               'PRIMARY KEY (user_id, company_id))')
    db.execute('CREATE TABLE IF NOT EXISTS portal_meses_v3148 (company_id TEXT NOT NULL, mes TEXT NOT NULL, publicado_em TEXT NOT NULL, por TEXT, '
               'mensagem TEXT NOT NULL DEFAULT \'\', PRIMARY KEY (company_id, mes))')
    db.execute('CREATE TABLE IF NOT EXISTS portal_config_v3148 (company_id TEXT PRIMARY KEY, secoes_json TEXT NOT NULL)')


# ------------------------------------------------------------------ portão (middleware)

def _liberado_ao_cliente(path: str) -> bool:
    return (path == '/portal' or path.startswith('/portal/') or path.startswith('/api/portal/') or path.startswith('/api/auth/')
            or path in ('/api/health', '/favicon.ico', '/entrar') or path.startswith('/assets/'))


def barra_cliente(request: Request, u: dict | None):
    """Devolve a resposta de recusa para o papel 'cliente' fora do portal; None para os demais ou quando liberado."""
    if not u or u.get('papel') != 'cliente':
        return None
    p = request.url.path
    if _liberado_ao_cliente(p):
        return None
    from fastapi.responses import JSONResponse, RedirectResponse
    if p.startswith('/api/'):
        return JSONResponse({'detail': 'Esta área é do escritório.'}, status_code=403, headers={'Cache-Control': 'no-store'})
    return RedirectResponse('/portal', status_code=303, headers={'Cache-Control': 'no-store'})


# ------------------------------------------------------------------ dados reduzidos para o cliente

def dados_do_cliente(base: dict, publicados: list[str], mensagens: dict, secoes: list[str], empresa: str) -> dict:
    """Reduz a base da Controladoria (controladoria_dominio_v3105.base) ao que o gestor vê. Função pura (testável)."""
    pub = sorted(m for m in publicados if MES.match(m or '') and m in (base.get('meses') or []))
    if not base.get('contas') or not pub:
        return {'vazio': True, 'empresa': empresa, 'meses': [], 'secoes': secoes}
    contas = {c: {'c': v['c'], 'n': v['n'], 'a': v['a']} for c, v in base['contas'].items()}
    bals = base.get('balancetes') or {}
    mov = {}
    razao = None
    for m in pub:
        if m in bals:
            mov[m] = {l[0]: [l[1], l[2], l[3], l[4]] for l in bals[m]['linhas']}
        else:
            if razao is None:
                razao = base.get('razao', {}).get('lanc') or []
            o = mov[m] = {}
            for l in razao:
                if l[0][:7] == m:
                    a = o.setdefault(l[1], [None, 0, 0, None]); a[1 + l[2]] += l[3]
    out = {'empresa': empresa, 'meses': pub, 'contas': contas, 'mov': mov, 'secoes': secoes,
           'mensagens': {m: mensagens.get(m, '') for m in pub if mensagens.get(m)}}
    cc = base.get('cc')
    if cc and cc.get('lanc'):
        cobertos = [m for m in pub if m in (cc.get('meses') or [])]
        res = {}
        for l in cc['lanc']:
            m = l[0][:7]
            if m not in cobertos:
                continue
            k = l[5] if l[5] and l[5] != 'sem' else 'sem'
            res.setdefault(m, {}).setdefault(k, {}); d = res[m][k]
            d[l[1]] = d.get(l[1], 0) + (l[3] if l[2] == 0 else -l[3])
        # o que o balancete tem e o arquivo de centros não tem aparece como "Não alocado", para o total fechar com o resultado
        for m in cobertos:
            por = res.setdefault(m, {})
            for conta, r in mov.get(m, {}).items():
                c = contas.get(conta)
                if not c or not c['a'] or c['c'][:1] != '4' or r[1] is None:
                    continue
                dentro = sum(v.get(conta, 0) for v in por.values())
                falta = (r[1] - r[2]) - dentro
                if falta:
                    d = por.setdefault('sem', {}); d[conta] = d.get(conta, 0) + falta
        nomes = {x['cc']: x['nome'] for x in cc.get('centros', [])}
        out['cc'] = {'meses': cobertos, 'dados': res,
                     'nomes': {k: (SEM_NOME if k == 'sem' else (nomes.get(k) or 'Centro ' + k)) for m in res for k in res[m]}}
    return out


def lancamentos_do_cliente(base: dict, publicados: list[str], conta: str, mes: str, acumulado: bool = False, cc: str = '', de: str = '') -> dict:
    """v3.0.160: composição de uma conta para o gestor — lançamentos do Razão (ou do Razão por centro de custo, com `cc`)
    só dos meses publicados: o mês escolhido ou, com `acumulado`, todos os publicados até ele. Saldos vêm do Balancete.
    Função pura (testável). Não devolve nome de arquivo, conferência nem lançamento de mês não publicado."""
    pub = sorted(m for m in publicados if MES.match(m or '') and m in (base.get('meses') or []))
    contas = base.get('contas') or {}
    if mes not in pub or conta not in contas or not contas[conta].get('a'):
        raise ValueError('Conta ou mês não disponível.')
    if de and (not MES.fullmatch(de) or de > mes):
        raise ValueError('Início do período inválido.')
    ms = [m for m in pub if de <= m <= mes] if acumulado else [mes]
    c = contas[conta]
    if cc:
        if (c.get('c') or '')[:1] not in ('3', '4'):
            raise ValueError('Centro de custo só vale para contas de resultado.')
        ccb = base.get('cc') or {}
        fonte = [l for l in (ccb.get('lanc') or []) if l[1] == conta and l[0][:7] in ms and (l[5] or 'sem') == cc]
        origem = 'Razão por centro de custo'
    else:
        fonte = [l for l in ((base.get('razao') or {}).get('lanc') or []) if l[1] == conta and l[0][:7] in ms]
        origem = 'Razão'
    nome = lambda k: (contas.get(str(k)) or {}).get('n', '') if k else ''
    ls = [[l[0], 'D' if l[2] == 0 else 'C', l[3], l[4] or '', '' if cc else nome(l[5])] for l in sorted(fonte, key=lambda x: x[0])]
    bals = base.get('balancetes') or {}
    linha = lambda m: next((x for x in (bals.get(m) or {}).get('linhas', []) if x[0] == conta), None)
    li, lf = linha(ms[0]), linha(ms[-1])
    out = {'conta': conta, 'nome': c.get('n', ''), 'classificacao': c.get('c', ''), 'meses': ms, 'origem': origem,
           'saldo_anterior': None if cc or not li else li[1], 'saldo_final': None if cc or not lf else lf[4],
           'debitos': sum(x[2] for x in ls if x[1] == 'D'), 'creditos': sum(x[2] for x in ls if x[1] == 'C'),
           'total': len(ls), 'truncado': len(ls) > LIMITE_LANC, 'lanc': ls[-LIMITE_LANC:]}
    return out


# ------------------------------------------------------------------ helpers de banco

def _db():
    from hub_api import _db as abre
    return abre()


def _secoes(db, cid):
    r = db.execute('SELECT secoes_json FROM portal_config_v3148 WHERE company_id=?', (cid,)).fetchone()
    try:
        s = json.loads(r[0]) if r else SECOES_PADRAO
    except ValueError:
        s = SECOES_PADRAO
    return [x for x in s if x in SECOES_VALIDAS]


def _publicados(db, cid):
    return {m: msg for m, msg in db.execute('SELECT mes,mensagem FROM portal_meses_v3148 WHERE company_id=?', (cid,))}


def _usuario(req: Request):
    import usuarios_v210 as SV
    import server
    server._session(req, req.method not in ('GET', 'HEAD'))
    u = SV.usuario_da_sessao(req)
    if not u:
        raise HTTPException(401, 'Entre com seu usuário.')
    return u


def _admin(req: Request):
    import usuarios_v210 as SV
    return SV.exige(req, admin=True)


def _empresas_do(db, u):
    if u['papel'] == 'admin':
        rows = db.execute('SELECT company_id,name FROM companies ORDER BY name').fetchall()
    else:
        rows = db.execute('SELECT c.company_id,c.name FROM companies c JOIN portal_acesso_v3148 a ON a.company_id=c.company_id '
                          'WHERE a.user_id=? ORDER BY c.name', (u['id'],)).fetchall()
    return [{'id': a, 'nome': b} for a, b in rows]


# ------------------------------------------------------------------ rotas do cliente (só leitura)

@router.get('/api/portal/sessao')
def sessao(req: Request):
    """Token CSRF da própria sessão, só para o botão Sair (o /api/bootstrap do escritório é barrado ao cliente)."""
    u = _usuario(req)
    import server
    with server._LOCK:
        s = server._SESSIONS.get(req.cookies.get('dmf_session', ''))
        return {'csrf': s['csrf'] if s else '', 'nome': u['nome'], 'papel': u['papel']}


@router.get('/api/portal/empresas')
def empresas(req: Request, c: str = ''):
    from hub_setup import only
    u = _usuario(req)
    if u['papel'] not in ('cliente', 'admin'):
        raise HTTPException(403, 'Esta área é do portal do cliente.')
    with _db() as db:
        schema(db)
        if u['papel'] == 'admin':
            row = db.execute('SELECT company_id,name FROM companies WHERE company_id=?', (only(c),)).fetchone() if c else None
            lista = [{'id': row[0], 'nome': row[1]}] if row else []
        else:
            lista = _empresas_do(db, u)
        for e in lista:
            e['meses'] = db.execute('SELECT COUNT(*) FROM portal_meses_v3148 WHERE company_id=?', (e['id'],)).fetchone()[0]
    return {'nome': u['nome'], 'papel': u['papel'], 'empresas': lista}


def _logo_portal(cid):
    from logo_empresa_v3203 import MAX, TIPOS, _achar, _tipo

    try:
        arquivo, extensao = _achar(cid)
        if arquivo is None:
            return ''
        with arquivo.open('rb') as logo:
            imagem = logo.read(MAX + 1)
    except OSError:
        return ''
    if len(imagem) > MAX or _tipo(imagem) != extensao:
        return ''
    return f'data:{TIPOS[extensao]};base64,' + base64.b64encode(imagem).decode('ascii')


@router.get('/api/portal/dados')
def dados(req: Request, c: str = ''):
    from hub_setup import only
    u = _usuario(req)
    if u['papel'] not in ('cliente', 'admin'):
        raise HTTPException(403, 'Esta área é do portal do cliente.')
    cid = only(c)
    import controladoria_dominio_v3105 as DOM
    with _db() as db:
        schema(db)
        if cid not in {e['id'] for e in _empresas_do(db, u)}:
            raise HTTPException(403, 'Você não tem acesso a esta empresa.')
        nome = (db.execute('SELECT name FROM companies WHERE company_id=?', (cid,)).fetchone() or [cid])[0]
        try:
            cnpj = (db.execute('SELECT cnpj FROM companies WHERE company_id=?', (cid,)).fetchone() or [''])[0] or ''
        except Exception:
            cnpj = ''
        logo = _logo_portal(cid)
        pub = _publicados(db, cid)
        if not pub:
            return {'vazio': True, 'empresa': nome, 'meses': [], 'secoes': _secoes(db, cid), 'logo': logo}
        out = dados_do_cliente(DOM.base(db, cid), list(pub), pub, _secoes(db, cid), nome)
        out['logo'] = logo
        out['cnpj'] = re.sub(r'\D', '', str(cnpj))
        return out


def _exigir_acesso_lancamentos(db, u, cid, notas=False):
    schema(db)
    if cid not in {e['id'] for e in _empresas_do(db, u)}:
        raise HTTPException(403, 'Você não tem acesso a esta empresa.')
    secoes = _secoes(db, cid)
    if 'lancamentos' not in secoes:
        raise HTTPException(403, 'O escritório não liberou os lançamentos desta empresa.')
    if notas and 'notas' not in secoes:
        raise HTTPException(403, 'O escritório não liberou o detalhe fiscal desta empresa.')
    return secoes


def _referencia_nota(linha):
    return hashlib.sha256(json.dumps(linha, ensure_ascii=False).encode()).hexdigest()


@router.get('/api/portal/lancamentos')
def lancamentos(req: Request, c: str = '', conta: str = '', mes: str = '', acumulado: int = 0, cc: str = '', de: str = ''):
    """Lançamentos da conta, limitados à empresa autorizada e ao período publicado."""
    from hub_setup import only
    import controladoria_dominio_v3105 as DOM
    u = _usuario(req)
    if u['papel'] not in ('cliente', 'admin'):
        raise HTTPException(403, 'Esta área é do portal do cliente.')
    cid = only(c)
    with _db() as db:
        secoes = _exigir_acesso_lancamentos(db, u, cid)
        try:
            dados = lancamentos_do_cliente(DOM.base(db, cid), list(_publicados(db, cid)), conta, mes, bool(acumulado), cc, de)
        except ValueError as e:
            raise HTTPException(422, str(e))
        if 'notas' in secoes:
            from controladoria_natureza_v3099 import NF
            dados['lanc'] = [l + [_referencia_nota(l) if NF.search(l[3]) else ''] for l in dados['lanc']]
        return dados


@router.get('/api/portal/nota-do-lancamento')
def nota_portal(req: Request, c: str = '', conta: str = '', mes: str = '', cc: str = '', ref: str = ''):
    from decimal import Decimal
    from hub_setup import only
    import controladoria_dominio_v3105 as DOM
    from controladoria_natureza_v3099 import nota_do_lancamento
    from visoes_v3196 import base_de
    u = _usuario(req)
    if u['papel'] not in ('cliente', 'admin'):
        raise HTTPException(403, 'Esta área é do portal do cliente.')
    cid = only(c)
    with _db() as db:
        _exigir_acesso_lancamentos(db, u, cid, notas=True)
        try:
            dados = lancamentos_do_cliente(DOM.base(db, cid), list(_publicados(db, cid)), conta, mes, cc=cc)
        except ValueError as e:
            raise HTTPException(422, str(e))
        linha = next((l for l in dados['lanc'] if _referencia_nota(l) == ref), None)
        if linha is None:
            raise HTTPException(404, 'Lançamento indisponível para este recorte.')
        data, _, centavos, historico, _ = linha
        valor = Decimal(centavos) / 100
        nota = nota_do_lancamento(db, cid, historico, valor, data, estrito=True)
        if nota and not nota.get('achada') and not nota.get('ambigua'):
            principal = base_de(db, cid)
            if principal != cid:
                nota = nota_do_lancamento(db, principal, historico, valor, data, estrito=True)
        if not nota or not nota.get('achada'):
            return {'achada': False}
        campos = ('numero', 'origem', 'modelo', 'fornecedor', 'emissao', 'total', 'descricao')
        return {**{k: nota.get(k, '') for k in campos}, 'achada': True,
                'itens': [{k: i.get(k, '') for k in ('produto', 'ncm', 'cfop', 'quantidade', 'unidade', 'unitario', 'valor')}
                          for i in nota.get('itens', [])]}


# ------------------------------------------------------------------ rotas do administrador

@router.get('/api/v21/portal/{company_id}')
def painel(company_id: str, req: Request):
    from hub_setup import only
    _admin(req); cid = only(company_id)
    import controladoria_dominio_v3105 as DOM
    with _db() as db:
        schema(db)
        pub = {m: (em, msg) for m, em, msg in db.execute('SELECT mes,publicado_em,mensagem FROM portal_meses_v3148 WHERE company_id=?', (cid,))}
        try:
            meses = DOM.base(db, cid).get('meses') or []
        except Exception:
            meses = []
        todos = sorted(set(meses) | set(pub))
        cl = db.execute('SELECT u.id,u.email,u.nome,u.ativo,u.ultimo_acesso,(u.senha=\'!\'), (SELECT COUNT(*) FROM portal_acesso_v3148 b WHERE b.user_id=u.id) FROM usuarios_v210 u JOIN portal_acesso_v3148 a ON a.user_id=u.id '
                        'WHERE a.company_id=? ORDER BY u.nome', (cid,)).fetchall()
        return {'meses': [{'mes': m, 'publicado': m in pub, 'em': pub[m][0] if m in pub else '', 'mensagem': pub[m][1] if m in pub else '',
                           'tem_dados': m in meses} for m in todos],
                'clientes': [dict(zip(('id', 'email', 'nome', 'ativo', 'ultimo_acesso', 'pendente', 'empresas'), r)) for r in cl],
                'secoes': _secoes(db, cid), 'todas_secoes': [{'id': k, 'nome': n} for k, n in SECOES]}


@router.post('/api/v21/portal/{company_id}/meses')
async def meses(company_id: str, req: Request):
    from hub_setup import only
    adm = _admin(req); cid = only(company_id)
    o = await req.json()
    m = str(o.get('mes') or '')
    if not MES.match(m):
        raise HTTPException(422, 'Mês inválido.')
    with _db() as db:
        schema(db)
        if o.get('publicado') is False:
            db.execute('DELETE FROM portal_meses_v3148 WHERE company_id=? AND mes=?', (cid, m))
        else:
            db.execute('INSERT INTO portal_meses_v3148(company_id,mes,publicado_em,por,mensagem) VALUES (?,?,?,?,?) '
                       'ON CONFLICT(company_id,mes) DO UPDATE SET mensagem=excluded.mensagem',
                       (cid, m, _agora(), adm['email'], str(o.get('mensagem') or '')[:1500]))
    return {'ok': True}


@router.post('/api/v21/portal/{company_id}/secoes')
async def secoes(company_id: str, req: Request):
    from hub_setup import only
    _admin(req); cid = only(company_id)
    o = await req.json()
    s = [x for x in (o.get('secoes') or []) if x in SECOES_VALIDAS]
    if not s:
        raise HTTPException(422, 'Deixe ao menos uma seção.')
    with _db() as db:
        schema(db)
        db.execute('INSERT OR REPLACE INTO portal_config_v3148 VALUES (?,?)', (cid, json.dumps(s)))
    return {'ok': True}


@router.post('/api/v21/portal/{company_id}/clientes')
async def convidar(company_id: str, req: Request):
    """Cria (ou liga) um usuário 'cliente' à empresa e gera o convite por e-mail/link."""
    from hub_setup import only
    import usuarios_v210 as SV
    import conta_v320
    adm = _admin(req); cid = only(company_id)
    o = await req.json()
    email = str(o.get('email') or '').strip().lower()
    with _db() as db:
        schema(db); SV._schema(db)
        r = db.execute('SELECT id,papel FROM usuarios_v210 WHERE email=?', (email,)).fetchone()
        if r and r[1] != 'cliente':
            raise HTTPException(409, 'Este e-mail já é de um usuário do escritório. Use outro e-mail para o cliente.')
        try:
            uid = r[0] if r else SV.criar_usuario(db, email, o.get('nome'), '', papel='cliente', pendente=True)
        except ValueError as e:
            raise HTTPException(422, str(e))
        db.execute('INSERT OR IGNORE INTO portal_acesso_v3148 VALUES (?,?,?,?)', (uid, cid, _agora(), adm['email']))
        extra = conta_v320.convidar(db, req, uid, adm['email']) if not r or db.execute(
            "SELECT senha='!' FROM usuarios_v210 WHERE id=?", (uid,)).fetchone()[0] else {'link': '', 'email_enviado': False, 'motivo': 'Já tem senha: avise que o acesso foi liberado.'}
    return {'ok': True, 'id': uid, **extra}


@router.post('/api/v21/portal/{company_id}/clientes/{uid}')
async def cliente(company_id: str, uid: str, req: Request):
    """{acesso:false} tira o acesso a esta empresa; {ativo:false} bloqueia o usuário em todas (derruba a sessão)."""
    from hub_setup import only
    import usuarios_v210 as SV
    _admin(req); cid = only(company_id)
    o = await req.json()
    with _db() as db:
        schema(db)
        alvo = db.execute('SELECT papel FROM usuarios_v210 WHERE id=?', (uid,)).fetchone()
        if not alvo or alvo[0] != 'cliente':
            raise HTTPException(404, 'Cliente não encontrado.')
        if o.get('somente_esta_empresa') is True:
            if o.get('acesso') is False:
                raise HTTPException(422, 'Escolha uma única alteração de acesso.')
            vinculo = db.execute('SELECT 1 FROM portal_acesso_v3148 WHERE user_id=? AND company_id=?', (uid, cid)).fetchone()
            if not vinculo:
                raise HTTPException(404, 'Cliente sem acesso a esta empresa.')
            db.execute('DELETE FROM portal_acesso_v3148 WHERE user_id=? AND company_id<>?', (uid, cid))
        if o.get('acesso') is False:
            db.execute('DELETE FROM portal_acesso_v3148 WHERE user_id=? AND company_id=?', (uid, cid))
        if 'ativo' in o:
            db.execute('UPDATE usuarios_v210 SET ativo=? WHERE id=?', (1 if o['ativo'] else 0, uid))
            if not o['ativo']:
                SV.derrubar_sessoes(uid)
    return {'ok': True}
