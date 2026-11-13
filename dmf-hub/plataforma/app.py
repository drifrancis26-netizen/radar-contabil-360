"""Portal da plataforma Saldovera.

- saldovera.com.br        → página comercial e formulário de demonstração (públicos)
- app.saldovera.com.br    → /_sv/... (login, convites, equipe, painel da plataforma) e, para todo o resto, o Saldovera
                            do escritório da sessão, encaminhado ao processo dele (escritorios.py)
Qualquer outro endereço é recusado. O escritório nunca vem do navegador: vem da sessão no banco central."""
from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import re
import secrets
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse, Response, StreamingResponse

from . import backups, central, config, emails, escritorios as ESC
from . import pagina, seguranca as S

AQUI = Path(__file__).resolve().parent
COOKIE = '__Host-sv'
IDLE, IDLE_SUPER, ABSOLUTO = 10 * 3600, 2 * 3600, 12 * 3600
EMAIL = re.compile(r'^[^@\s]{1,64}@[^@\s]{1,190}\.[^@\s]{2,24}$')
SITE = {'/', '/privacidade', '/api/demonstracao', '/api/demonstracao/inicio', '/robots.txt', '/sitemap.xml', '/favicon.ico'}
HOP = {'connection', 'keep-alive', 'proxy-authenticate', 'proxy-authorization', 'te', 'trailers', 'transfer-encoding', 'upgrade',
       'content-length', 'content-encoding'}
SEGURANCA = {'X-Content-Type-Options': 'nosniff', 'X-Frame-Options': 'DENY', 'Referrer-Policy': 'same-origin',
             'Strict-Transport-Security': 'max-age=31536000', 'Cross-Origin-Opener-Policy': 'same-origin'}
SO_ADMIN = ('/api/v5/backup',)                     # dentro do escritório, só o administrador baixa o backup completo
BARRA = b'<link rel="stylesheet" href="/_sv/static/barra.css"><script src="/_sv/static/barra.js" defer></script>'

app = FastAPI(title='Saldovera plataforma', docs_url=None, redoc_url=None, openapi_url=None)


# ------------------------------------------------------------------ utilitários

def _ip(req: Request) -> str:
    return (req.client.host if req.client else '') or '-'


def _host(req: Request) -> str:
    return req.headers.get('host', '').split(':', 1)[0].lower()


def _json(dados, status=200, **h):
    r = JSONResponse(dados, status_code=status, headers={'Cache-Control': 'no-store', **h})
    return r


def _erro(status, msg):
    raise HTTPException(status, msg)


async def _corpo(req: Request) -> dict:
    try:
        o = await req.json()
    except ValueError:
        _erro(400, 'Pedido inválido')
    if not isinstance(o, dict):
        _erro(400, 'Pedido inválido')
    return o


def _novo_id(prefixo=''):
    return prefixo + secrets.token_urlsafe(9).replace('-', 'x').replace('_', 'y').lower()


def _slug(nome: str) -> str:
    import unicodedata
    s = unicodedata.normalize('NFKD', nome).encode('ascii', 'ignore').decode().lower()
    s = re.sub(r'[^a-z0-9]+', '-', s).strip('-')[:24] or 'escritorio'
    return f'{s}-{secrets.token_hex(2)}'


# ------------------------------------------------------------------ sessões

def _cookie(resp: Response, valor: str | None):
    if valor is None:
        resp.delete_cookie(COOKIE, path='/', secure=True, httponly=True, samesite='strict')
    else:
        resp.set_cookie(COOKIE, valor, max_age=ABSOLUTO, path='/', secure=True, httponly=True, samesite='strict')


def _criar_sessao(con, uid: str, req: Request, mfa_ok: bool, escritorio_id: str | None) -> str:
    sid = secrets.token_urlsafe(32)
    agora = time.time()
    con.execute('INSERT INTO sessoes VALUES (?,?,?,?,?,?,?,?,0,0,?,?)',
                (central.h(sid), uid, secrets.token_urlsafe(24), central.agora(), agora, agora + ABSOLUTO, int(mfa_ok), escritorio_id,
                 _ip(req), req.headers.get('user-agent', '')[:200]))
    return sid


def sessao(req: Request, exige_mfa=True) -> dict | None:
    """Sessão válida com usuário, vínculo e escritório — tudo relido do banco central a cada requisição
    (suspender um escritório ou usuário vale na hora, inclusive para sessões abertas)."""
    sid = req.cookies.get(COOKIE)
    if not sid:
        return None
    with central.db() as con:
        r = con.execute('''SELECT s.id_hash, s.usuario_id, s.csrf, s.ultimo, s.expira, s.mfa_ok, s.escritorio_id, s.suporte, s.escrita,
                                  u.email, u.nome, u.superadmin, u.ativo, v.escritorio_id, v.papel, v.ativo, e.status, e.nome
                           FROM sessoes s JOIN usuarios u ON u.id = s.usuario_id
                           LEFT JOIN vinculos v ON v.usuario_id = u.id LEFT JOIN escritorios e ON e.id = v.escritorio_id
                           WHERE s.id_hash = ?''', (central.h(sid),)).fetchone()
        if not r:
            return None
        (idh, uid, csrf, ultimo, expira, mfa, amb, suporte, escrita, email, nome, sup, ativo, v_eid, papel, v_ativo, e_status, e_nome) = r
        agora = time.time()
        limite_idle = IDLE_SUPER if sup else IDLE
        if not ativo or agora > expira or agora - ultimo > limite_idle:
            con.execute('DELETE FROM sessoes WHERE id_hash=?', (idh,))
            return None
        if agora - ultimo > 60:
            con.execute('UPDATE sessoes SET ultimo=? WHERE id_hash=?', (agora, idh))
        s = {'id_hash': idh, 'usuario_id': uid, 'csrf': csrf, 'mfa_ok': bool(mfa), 'email': email, 'nome': nome, 'superadmin': bool(sup),
             'papel': papel if v_ativo else None, 'meu_escritorio': v_eid if v_ativo else None, 'meu_status': e_status, 'meu_nome': e_nome,
             'suporte': bool(suporte), 'escrita': bool(escrita), 'ambiente': None}
        if sup and not mfa and exige_mfa:
            return None
        if sup and amb:
            e = con.execute('SELECT id, nome, status FROM escritorios WHERE id=?', (amb,)).fetchone()
            if e:
                s['ambiente'] = {'id': e[0], 'nome': e[1], 'status': e[2]}
        elif v_eid and v_ativo and e_status == 'ativo':
            s['ambiente'] = {'id': v_eid, 'nome': e_nome, 'status': e_status}
        return s


def _exige(req: Request, csrf=True, admin_escritorio=False, superadmin=False) -> dict:
    s = sessao(req)
    if not s:
        _erro(401, 'Entre novamente.')
    if csrf and req.method not in ('GET', 'HEAD') and not hmac.compare_digest(req.headers.get('x-sv-csrf', ''), s['csrf']):
        _erro(403, 'Validação da sessão recusada. Recarregue a página.')
    if superadmin and not s['superadmin']:
        _erro(403, 'Acesso restrito ao superadministrador.')
    if admin_escritorio and not (s['papel'] == 'admin' and s['meu_status'] == 'ativo'):
        _erro(403, 'Só o administrador do escritório pode fazer isso.')
    return s


def _derrubar(con, usuario_id=None, escritorio_id=None):
    if usuario_id:
        con.execute('DELETE FROM sessoes WHERE usuario_id=?', (usuario_id,))
    if escritorio_id:
        con.execute('DELETE FROM sessoes WHERE usuario_id IN (SELECT usuario_id FROM vinculos WHERE escritorio_id=?)', (escritorio_id,))
        con.execute('UPDATE sessoes SET escritorio_id=NULL, suporte=0, escrita=0 WHERE escritorio_id=?', (escritorio_id,))


# ------------------------------------------------------------------ middleware: endereço, origem e encaminhamento

@app.middleware('http')
async def porteiro(req: Request, call_next):
    host, path = _host(req), req.url.path
    if host not in (config.dominio(), config.dominio_app()):
        return _json({'detail': 'Endereço não autorizado.'}, 403)
    origem_ok = 'https://' + host
    if req.method not in ('GET', 'HEAD', 'OPTIONS') and req.headers.get('origin') != origem_ok:
        return _json({'detail': 'Origem não autorizada.'}, 403)
    if path.startswith('/assets/') and req.method in ('GET', 'HEAD'):
        # estilos, scripts, fontes e marcas do Saldovera: arquivos do programa, sem dado de cliente
        resp = _asset(path, host == config.dominio())
    elif host == config.dominio():
        if path not in SITE and not path.startswith('/_site/'):
            return _json({'detail': 'Não encontrado.'}, 404)
        resp = await call_next(req)
    elif path.startswith('/_sv/'):
        resp = await call_next(req)
    elif path in ('/entrar', '/login'):
        resp = RedirectResponse('/_sv/entrar', 303)
    else:
        resp = await _encaminhar(req)
    for k, v in SEGURANCA.items():
        resp.headers.setdefault(k, v)
    resp.headers.setdefault('X-Robots-Tag', 'noindex, nofollow' if host != config.dominio() else 'index, follow')
    return resp


ASSETS = (config.APP_DIR / 'assets').resolve()


def _asset(path: str, site: bool) -> Response:
    rel = path[len('/assets/'):]
    if site and not (rel.startswith(('fonts/', 'brand/')) or rel in ('dmf_ds.css', 'refino.css', 'theme.js', 'mascote.js')):
        return _json({'detail': 'Não encontrado.'}, 404)
    f = (ASSETS / rel).resolve()
    if not str(f).startswith(str(ASSETS) + '/') or not f.is_file():
        return _json({'detail': 'Não encontrado.'}, 404)
    return FileResponse(f, headers={'Cache-Control': 'public, max-age=600'})


async def _encaminhar(req: Request) -> Response:
    s = sessao(req)
    path = req.url.path
    if not s:
        if path.startswith('/api/'):
            return _json({'detail': 'Entre com seu usuário.'}, 401, **{'X-Saldovera-Login': '1'})
        from urllib.parse import quote
        volta = path + (('?' + req.url.query) if req.url.query else '')
        return RedirectResponse('/_sv/entrar?volta=' + quote(volta, safe=''), 303)
    amb = s['ambiente']
    if not amb:
        if s['superadmin']:
            return RedirectResponse('/_sv/painel', 303)
        msg = {'pendente': 'Seu escritório está aguardando liberação.', 'suspenso': 'O acesso do seu escritório está suspenso.'}.get(s['meu_status'],
                                                                                                                        'Seu acesso não está ativo.')
        if path.startswith('/api/'):
            return _json({'detail': msg}, 403)
        return RedirectResponse('/_sv/entrar?aviso=' + ('pendente' if s['meu_status'] == 'pendente' else 'suspenso'), 303)
    if amb['status'] != 'ativo' and not s['superadmin']:
        return _json({'detail': 'O acesso do escritório está suspenso.'}, 403)
    suporte = s['superadmin'] and amb['id'] != s['meu_escritorio']
    if suporte and not s['escrita'] and req.method not in ('GET', 'HEAD'):
        return _json({'detail': 'Ambiente aberto em modo somente leitura (suporte). Habilite alterações na faixa do rodapé.'}, 403)
    if path.startswith(SO_ADMIN) and not (s['papel'] == 'admin' and amb['id'] == s['meu_escritorio']) and not suporte:
        return _json({'detail': 'Só o administrador do escritório baixa o backup completo.'}, 403)
    eid = amb['id']
    try:
        await ESC.garantir(eid)
    except RuntimeError as e:
        _falha(eid, path, 503, str(e))
        return _json({'detail': 'O ambiente do escritório não pôde ser iniciado agora. Tente de novo em instantes.'}, 503)
    cab = {k: v for k, v in req.headers.items() if k.lower() not in HOP and k.lower() not in ('host', 'cookie', 'origin', 'referer')
           and not k.lower().startswith(('x-forwarded', 'x-real-ip', 'x-sv-', 'forwarded'))}
    cab['host'] = 'localhost'
    if req.headers.get('origin'):
        cab['origin'] = 'http://localhost'
    dmf = req.cookies.get('dmf_session')
    if dmf:
        cab['cookie'] = f'dmf_session={dmf}'
    cab['accept-encoding'] = 'identity'
    cliente = _cliente(eid)
    corpo = req.stream() if req.method not in ('GET', 'HEAD') else None
    try:
        up = await cliente.send(cliente.build_request(req.method, path, params=req.url.query, headers=cab, content=corpo), stream=True)
    except httpx.HTTPError as e:
        _falha(eid, path, 502, type(e).__name__)
        return _json({'detail': 'O ambiente do escritório não respondeu. Tente de novo.'}, 502)
    ESC.tocar(eid)
    _metrica(eid, up.status_code, req.method != 'GET' and '/upload' in path and up.status_code == 200)
    if suporte:
        with central.db() as con:
            central.auditar(con, s['email'], 'suporte_escrita' if req.method not in ('GET', 'HEAD') else 'suporte_leitura', eid,
                            {'metodo': req.method, 'rota': path[:200], 'situacao': up.status_code}, _ip(req))
    if up.status_code >= 500:
        _falha(eid, path, up.status_code, '')
    hdrs = [(k, v) for k, v in up.headers.multi_items() if k.lower() not in HOP]
    tipo = up.headers.get('content-type', '')
    if tipo.startswith('text/html'):
        html = await up.aread()
        await up.aclose()
        html = html.replace(b'</body>', BARRA + b'</body>', 1) if b'</body>' in html else html + BARRA
        r = Response(html, status_code=up.status_code)
    else:
        async def fluxo():
            try:
                async for parte in up.aiter_raw():
                    yield parte
            finally:
                await up.aclose()
        r = StreamingResponse(fluxo(), status_code=up.status_code)
    for k, v in hdrs:
        if k.lower() == 'set-cookie' and not v.startswith('dmf_session='):
            continue
        if k.lower() == 'set-cookie':
            v = v + '; Secure' if 'secure' not in v.lower() else v
        r.headers.append(k, v)
    return r


_CLIENTES: dict[tuple, httpx.AsyncClient] = {}


def _cliente(eid):
    chave = (eid, id(asyncio.get_running_loop()))
    c = _CLIENTES.get(chave)
    if c is None or c.is_closed:
        c = _CLIENTES[chave] = ESC.cliente(eid)
    return c


def _metrica(eid, status, envio):
    dia = datetime.now().date().isoformat()
    with central.db() as con:
        con.execute('''INSERT INTO metricas VALUES (?,?,1,?,?) ON CONFLICT(escritorio_id, dia) DO UPDATE SET
                       requisicoes=requisicoes+1, erros=erros+excluded.erros, envios=envios+excluded.envios''',
                    (eid, dia, int(status >= 500), int(envio)))


def _falha(eid, rota, situacao, detalhe):
    with central.db() as con:
        con.execute('INSERT INTO falhas (em, escritorio_id, rota, situacao, detalhe) VALUES (?,?,?,?,?)',
                    (central.agora(), eid, rota[:200], situacao, detalhe[:300]))


# ------------------------------------------------------------------ telas do portal

PROTEGIDAS = {'equipe.html', 'painel.html', 'conta.html'}


def _tela(nome, req: Request):
    if nome in PROTEGIDAS:
        s = sessao(req)
        if not s:
            return RedirectResponse('/_sv/entrar?volta=' + req.url.path.replace('/', '%2F'), 303)
        if (nome == 'painel.html' and not s['superadmin']) or (nome == 'equipe.html' and s['papel'] != 'admin'):
            return RedirectResponse('/', 303)
    return FileResponse(AQUI / 'telas' / nome, media_type='text/html', headers={'Cache-Control': 'no-store'})


for _rota, _arq in (('entrar', 'entrar.html'), ('convite', 'convite.html'), ('recuperar', 'recuperar.html'), ('redefinir', 'redefinir.html'),
                    ('ativar', 'ativar.html'), ('dois-fatores', 'dois_fatores.html'), ('equipe', 'equipe.html'), ('painel', 'painel.html'),
                    ('conta', 'conta.html')):
    def _fabrica(arquivo):
        def tela(req: Request):
            return _tela(arquivo, req)
        return tela
    app.add_api_route(f'/_sv/{_rota}', _fabrica(_arq), methods=['GET'], include_in_schema=False)


@app.get('/_sv/static/{nome}')
def estatico(nome: str):
    if not re.fullmatch(r'[a-z0-9_-]+\.(css|js|svg|png|woff2?)', nome):
        _erro(404, 'Não encontrado')
    f = AQUI / 'telas' / 'static' / nome
    if not f.exists():
        f = config.APP_DIR / 'assets' / ('fonts' if nome.endswith(('woff', 'woff2')) else 'brand') / nome
    if not f.exists():
        _erro(404, 'Não encontrado')
    return FileResponse(f, headers={'Cache-Control': 'public, max-age=3600'})


@app.get('/_sv/static/ds/{nome}')
def estilo_base(nome: str):
    if nome not in ('dmf_ds.css', 'shell.css', 'theme.js'):
        _erro(404, 'Não encontrado')
    return FileResponse(config.APP_DIR / 'assets' / nome, headers={'Cache-Control': 'public, max-age=3600'})


@app.get('/_sv/fonts/{nome}')
def fontes(nome: str):
    if not re.fullmatch(r'[A-Za-z0-9-]+\.woff2?', nome):
        _erro(404, 'Não encontrado')
    return FileResponse(config.APP_DIR / 'assets' / 'fonts' / nome, headers={'Cache-Control': 'public, max-age=86400'})


# ------------------------------------------------------------------ autenticação

@app.post('/_sv/api/entrar')
async def entrar(req: Request):
    o = await _corpo(req)
    email, senha, ip = str(o.get('email') or '').strip().lower()[:254], str(o.get('senha') or '')[:200], _ip(req)
    min_ = S.LOGIN.bloqueado('e:' + email, 'i:' + ip)
    if min_:
        with central.db() as con:
            central.auditar(con, email or '-', 'login_bloqueado', None, None, ip)
        _erro(429, f'Muitas tentativas. Tente de novo em {min_} minuto(s).')
    with central.db() as con:
        u = con.execute('SELECT id, senha, ativo, superadmin, totp_segredo FROM usuarios WHERE email=?', (email,)).fetchone()
        ok = S.confere_senha(senha, u[1] if u and u[1] else S.SENHA_FALSA) and bool(u) and bool(u[1]) and u[2] == 1
        if not ok:
            S.LOGIN.conta('e:' + email, 'i:' + ip)
            central.auditar(con, email or '-', 'login_falhou', None, None, ip)
            _erro(401, 'E-mail ou senha incorretos.')
        S.LOGIN.zera('e:' + email, 'i:' + ip)
        uid, sup = u[0], bool(u[3])
        if sup and not u[4]:
            _erro(403, 'Conclua a ativação do acesso mestre (dois fatores) pelo link de ativação.')
        v = con.execute('SELECT v.escritorio_id, e.status FROM vinculos v JOIN escritorios e ON e.id=v.escritorio_id WHERE v.usuario_id=? AND v.ativo=1',
                        (uid,)).fetchone()
        if not sup:
            if not v:
                _erro(403, 'Seu usuário não está ligado a um escritório ativo.')
            if v[1] == 'suspenso':
                central.auditar(con, email, 'login_escritorio_suspenso', v[0], None, ip)
                _erro(403, 'O acesso do seu escritório está suspenso. Fale com o administrador do Saldovera.')
            if v[1] == 'pendente':
                _erro(403, 'Seu escritório ainda está aguardando liberação. Você receberá um aviso quando estiver ativo.')
        sid = _criar_sessao(con, uid, req, mfa_ok=not sup, escritorio_id=None)
        if not sup:
            con.execute('UPDATE usuarios SET ultimo_acesso=? WHERE id=?', (central.agora(), uid))
            central.auditar(con, email, 'login', v[0], None, ip)
    r = _json({'ok': True, 'proximo': '/_sv/dois-fatores' if sup else '/'})
    _cookie(r, sid)
    return r


@app.post('/_sv/api/dois-fatores')
async def dois_fatores(req: Request):
    s = sessao(req, exige_mfa=False)
    if not s or not s['superadmin']:
        _erro(401, 'Entre novamente.')
    o = await _corpo(req)
    ip = _ip(req)
    if S.TOTP.bloqueado('u:' + s['usuario_id']):
        _erro(429, 'Muitas tentativas. Aguarde 15 minutos.')
    with central.db() as con:
        seg, ultimo = con.execute('SELECT totp_segredo, totp_ultimo FROM usuarios WHERE id=?', (s['usuario_id'],)).fetchone()
        passo = S.confere_totp(seg, o.get('codigo'), ultimo)
        if passo is None:
            S.TOTP.conta('u:' + s['usuario_id'])
            central.auditar(con, s['email'], 'dois_fatores_falhou', None, None, ip)
            _erro(401, 'Código inválido ou já usado.')
        S.TOTP.zera('u:' + s['usuario_id'])
        con.execute('UPDATE usuarios SET totp_ultimo=?, ultimo_acesso=? WHERE id=?', (passo, central.agora(), s['usuario_id']))
        con.execute('DELETE FROM sessoes WHERE id_hash=?', (s['id_hash'],))          # nova sessão depois do 2º fator
        sid = _criar_sessao(con, s['usuario_id'], req, mfa_ok=True, escritorio_id=None)
        central.auditar(con, s['email'], 'login_superadmin', None, None, ip)
    r = _json({'ok': True, 'proximo': '/_sv/painel'})
    _cookie(r, sid)
    return r


@app.post('/_sv/api/sair')
async def sair(req: Request):
    s = sessao(req, exige_mfa=False)
    if s:
        if req.headers.get('x-sv-csrf') != s['csrf']:
            _erro(403, 'Validação da sessão recusada.')
        with central.db() as con:
            con.execute('DELETE FROM sessoes WHERE id_hash=?', (s['id_hash'],))
            central.auditar(con, s['email'], 'saiu', s['meu_escritorio'], None, _ip(req))
    r = _json({'ok': True})
    _cookie(r, None)
    r.delete_cookie('dmf_session', path='/')
    return r


@app.get('/_sv/api/eu')
def eu(req: Request):
    s = sessao(req)
    if not s:
        _erro(401, 'Entre novamente.')
    amb = s['ambiente']
    return {'nome': s['nome'], 'email': s['email'], 'csrf': s['csrf'], 'superadmin': s['superadmin'], 'papel': s['papel'],
            'escritorio': {'id': s['meu_escritorio'], 'nome': s['meu_nome'], 'status': s['meu_status']} if s['meu_escritorio'] else None,
            'ambiente': amb, 'suporte': bool(amb and s['superadmin'] and amb['id'] != s['meu_escritorio']), 'escrita': s['escrita']}


@app.post('/_sv/api/senha')
async def trocar_senha(req: Request):
    s = _exige(req)
    o = await _corpo(req)
    with central.db() as con:
        atual = con.execute('SELECT senha FROM usuarios WHERE id=?', (s['usuario_id'],)).fetchone()[0]
        if not S.confere_senha(str(o.get('atual') or ''), atual):
            _erro(403, 'Senha atual incorreta.')
        p = S.problema_senha(str(o.get('nova') or ''), s['email'])
        if p:
            _erro(422, p)
        con.execute('UPDATE usuarios SET senha=? WHERE id=?', (S.hash_senha(str(o['nova'])), s['usuario_id']))
        con.execute('DELETE FROM sessoes WHERE usuario_id=? AND id_hash<>?', (s['usuario_id'], s['id_hash']))
        central.auditar(con, s['email'], 'trocou_senha', s['meu_escritorio'], None, _ip(req))
    return {'ok': True}


# --- recuperação de senha (mensagem sempre igual: não revela quem tem conta)

GENERICA = 'Se houver uma conta com esse e-mail, enviamos um link para criar uma nova senha. Ele vale por 1 hora.'


def _link_redefinir(con, uid) -> str:
    t, th = S.token()
    con.execute("UPDATE tokens SET usado=1 WHERE usuario_id=? AND tipo='redefinir' AND usado=0", (uid,))
    con.execute("INSERT INTO tokens VALUES (?,?,?,?,?,0)", (th, 'redefinir', uid, central.agora(),
                                                          (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat(timespec='seconds')))
    return f'{config.url_app()}/_sv/redefinir#t={t}'


@app.post('/_sv/api/recuperar')
async def recuperar(req: Request):
    o = await _corpo(req)
    email, ip = str(o.get('email') or '').strip().lower()[:254], _ip(req)
    if S.RECUPERAR.bloqueado('e:' + email, 'i:' + ip):
        return {'ok': True, 'mensagem': GENERICA}
    S.RECUPERAR.conta('e:' + email, 'i:' + ip)
    link = None
    with central.db() as con:
        u = con.execute('SELECT id, nome, superadmin, ativo FROM usuarios WHERE email=?', (email,)).fetchone()
        if u and u[3] and not u[2]:              # acesso mestre só se redefine pelo servidor (com 2º fator)
            link = _link_redefinir(con, u[0])
        central.auditar(con, email or '-', 'recuperacao_pedida', None, {'conta': bool(link)}, ip)
    if link:
        await asyncio.to_thread(emails.enviar, email, 'Saldovera — criar nova senha',
                                f'Olá, {u[1]}.\n\nPara criar uma nova senha no Saldovera, abra o link abaixo (vale por 1 hora):\n\n{link}\n\n'
                                'Se você não pediu, ignore este e-mail: sua senha atual continua valendo.')
    return {'ok': True, 'mensagem': GENERICA}


@app.post('/_sv/api/redefinir')
async def redefinir(req: Request):
    o = await _corpo(req)
    with central.db() as con:
        t = con.execute("SELECT t.usuario_id, t.expira, t.usado, u.email FROM tokens t JOIN usuarios u ON u.id=t.usuario_id WHERE t.token_hash=? AND t.tipo='redefinir'",
                        (S.hash_token(str(o.get('token') or '')),)).fetchone()
        if not t or t[2] or t[1] < central.agora():
            _erro(400, 'Link inválido ou vencido. Peça um novo.')
        p = S.problema_senha(str(o.get('senha') or ''), t[3])
        if p:
            _erro(422, p)
        con.execute('UPDATE usuarios SET senha=? WHERE id=?', (S.hash_senha(str(o['senha'])), t[0]))
        con.execute("UPDATE tokens SET usado=1 WHERE token_hash=?", (S.hash_token(str(o['token'])),))
        _derrubar(con, usuario_id=t[0])
        central.auditar(con, t[3], 'senha_redefinida', None, None, _ip(req))
    return {'ok': True}


# --- convites

def _criar_convite(con, eid, email, papel, por) -> tuple[str, str]:
    email = (email or '').strip().lower()
    if not EMAIL.match(email):
        _erro(422, 'E-mail inválido.')
    if papel not in ('admin', 'usuario'):
        _erro(422, 'Papel inválido.')
    if con.execute('SELECT 1 FROM usuarios WHERE email=?', (email,)).fetchone():
        _erro(409, 'Esse e-mail já tem usuário no Saldovera.')
    con.execute('UPDATE convites SET revogado=1 WHERE escritorio_id=? AND email=? AND usado_em IS NULL', (eid, email))
    t, th = S.token()
    cid = _novo_id('c')
    con.execute('INSERT INTO convites VALUES (?,?,?,?,?,?,?,?,NULL,0)',
                (cid, th, eid, email, papel, por, central.agora(), (datetime.now(timezone.utc) + timedelta(days=7)).isoformat(timespec='seconds')))
    central.auditar(con, por, 'convite_criado', eid, {'email': email, 'papel': papel})
    return cid, f'{config.url_app()}/_sv/convite#t={t}'


async def _enviar_convite(email, escritorio, link) -> str:
    _, situacao = await asyncio.to_thread(
        emails.enviar, email, f'Convite para o Saldovera — {escritorio}',
        f'Olá!\n\nVocê foi convidado para acessar o Saldovera do escritório {escritorio}.\n\nCrie seu acesso pelo link (vale por 7 dias):\n{link}\n\n'
        'Se não esperava este convite, ignore este e-mail.')
    return situacao


def _convite_valido(con, token):
    return con.execute('''SELECT c.id, c.escritorio_id, c.email, c.papel, e.nome, e.status FROM convites c JOIN escritorios e ON e.id=c.escritorio_id
                          WHERE c.token_hash=? AND c.usado_em IS NULL AND c.revogado=0 AND c.expira>?''',
                       (S.hash_token(token), central.agora())).fetchone()


@app.post('/_sv/api/convite/ver')
async def ver_convite(req: Request):
    o = await _corpo(req)
    with central.db() as con:
        c = _convite_valido(con, str(o.get('token') or ''))
    if not c:
        _erro(404, 'Convite inválido, vencido ou já usado. Peça um novo ao administrador do escritório.')
    return {'email': c[2], 'escritorio': c[4], 'papel': c[3]}


@app.post('/_sv/api/convite/aceitar')
async def aceitar_convite(req: Request):
    o = await _corpo(req)
    nome = re.sub(r'\s+', ' ', str(o.get('nome') or '')).strip()[:120]
    with central.db() as con:
        c = _convite_valido(con, str(o.get('token') or ''))
        if not c:
            _erro(404, 'Convite inválido, vencido ou já usado.')
        if len(nome) < 2:
            _erro(422, 'Informe seu nome.')
        p = S.problema_senha(str(o.get('senha') or ''), c[2])
        if p:
            _erro(422, p)
        if con.execute('SELECT 1 FROM usuarios WHERE email=?', (c[2],)).fetchone():
            _erro(409, 'Esse e-mail já tem usuário no Saldovera.')
        uid = _novo_id('u')
        con.execute('INSERT INTO usuarios (id, email, nome, senha, criado_em) VALUES (?,?,?,?,?)', (uid, c[2], nome, S.hash_senha(str(o['senha'])), central.agora()))
        con.execute('INSERT INTO vinculos VALUES (?,?,?,1,?)', (uid, c[1], c[3], central.agora()))
        con.execute('UPDATE convites SET usado_em=? WHERE id=?', (central.agora(), c[0]))
        central.auditar(con, c[2], 'convite_aceito', c[1], {'papel': c[3]}, _ip(req))
        sid = _criar_sessao(con, uid, req, True, None) if c[5] == 'ativo' else None
    r = _json({'ok': True, 'ativo': c[5] == 'ativo'})
    if sid:
        _cookie(r, sid)
    return r


# --- ativação do acesso mestre (link gerado no servidor; e-mail + senha + aplicativo autenticador)

@app.post('/_sv/api/ativar/ver')
async def ativar_ver(req: Request):
    o = await _corpo(req)
    with central.db() as con:
        t = con.execute("SELECT t.usuario_id, u.email FROM tokens t JOIN usuarios u ON u.id=t.usuario_id WHERE t.token_hash=? AND t.tipo='ativar' AND t.usado=0 AND t.expira>?",
                        (S.hash_token(str(o.get('token') or '')), central.agora())).fetchone()
        if not t:
            _erro(404, 'Link de ativação inválido ou vencido. Gere outro no servidor.')
        seg = S.novo_segredo_totp()
        con.execute('UPDATE usuarios SET totp_pendente=? WHERE id=?', (seg, t[0]))
    import segno
    uri = S.uri_totp(seg, t[1])
    return {'email': t[1], 'segredo': seg, 'qr': segno.make(uri, error='m').svg_inline(scale=4, dark='#12242B', light='#ffffff')}


@app.post('/_sv/api/ativar')
async def ativar(req: Request):
    o = await _corpo(req)
    with central.db() as con:
        t = con.execute("SELECT t.usuario_id, u.email, u.totp_pendente FROM tokens t JOIN usuarios u ON u.id=t.usuario_id WHERE t.token_hash=? AND t.tipo='ativar' AND t.usado=0 AND t.expira>?",
                        (S.hash_token(str(o.get('token') or '')), central.agora())).fetchone()
        if not t or not t[2]:
            _erro(404, 'Link de ativação inválido ou vencido.')
        p = S.problema_senha(str(o.get('senha') or ''), t[1])
        if p:
            _erro(422, p)
        passo = S.confere_totp(t[2], o.get('codigo'), None)
        if passo is None:
            _erro(422, 'Código do aplicativo autenticador não confere. Confira a hora do celular e tente o código seguinte.')
        con.execute('UPDATE usuarios SET senha=?, totp_segredo=?, totp_pendente=NULL, totp_ultimo=?, ativo=1 WHERE id=?',
                    (S.hash_senha(str(o['senha'])), t[2], passo, t[0]))
        con.execute("UPDATE tokens SET usado=1 WHERE usuario_id=? AND tipo='ativar'", (t[0],))
        _derrubar(con, usuario_id=t[0])
        central.auditar(con, t[1], 'acesso_mestre_ativado', None, None, _ip(req))
    return {'ok': True}


# ------------------------------------------------------------------ equipe do escritório (administrador do escritório)

@app.get('/_sv/api/equipe')
def equipe(req: Request):
    s = _exige(req, admin_escritorio=True)
    eid = s['meu_escritorio']
    with central.db() as con:
        us = con.execute('''SELECT u.id, u.nome, u.email, v.papel, v.ativo, u.ativo, u.ultimo_acesso FROM vinculos v JOIN usuarios u ON u.id=v.usuario_id
                            WHERE v.escritorio_id=? ORDER BY v.ativo DESC, u.nome''', (eid,)).fetchall()
        cv = con.execute('''SELECT id, email, papel, criado_em, expira, usado_em, revogado FROM convites WHERE escritorio_id=? ORDER BY criado_em DESC LIMIT 50''',
                         (eid,)).fetchall()
        sup = con.execute('''SELECT em, ator, acao, detalhe FROM auditoria WHERE escritorio_id=? AND acao IN ('suporte_entrou','suporte_escrita_habilitada','suporte_saiu','suporte_escrita','backup_baixado','backup_restaurado')
                             ORDER BY seq DESC LIMIT 100''', (eid,)).fetchall()
        log = con.execute('''SELECT em, ator, acao FROM auditoria WHERE escritorio_id=? AND acao IN ('login','saiu','convite_criado','convite_aceito','usuario_alterado','trocou_senha')
                             ORDER BY seq DESC LIMIT 60''', (eid,)).fetchall()
    return {'escritorio': {'id': eid, 'nome': s['meu_nome']}, 'eu': s['usuario_id'],
            'usuarios': [dict(zip(('id', 'nome', 'email', 'papel', 'ativo', 'conta_ativa', 'ultimo_acesso'), r)) for r in us],
            'convites': [dict(zip(('id', 'email', 'papel', 'criado_em', 'expira', 'usado_em', 'revogado'), r)) for r in cv],
            'suporte': [dict(zip(('em', 'ator', 'acao', 'detalhe'), r)) for r in sup],
            'acessos': [dict(zip(('em', 'ator', 'acao'), r)) for r in log], 'smtp': bool(config.smtp())}


@app.post('/_sv/api/equipe/convites')
async def equipe_convidar(req: Request):
    s = _exige(req, admin_escritorio=True)
    o = await _corpo(req)
    with central.db() as con:
        cid, link = _criar_convite(con, s['meu_escritorio'], o.get('email'), o.get('papel') or 'usuario', s['email'])
    situacao = await _enviar_convite(str(o['email']).strip().lower(), s['meu_nome'], link)
    return {'ok': True, 'id': cid, 'email': situacao, 'link': link if situacao != 'enviado' else None}


@app.post('/_sv/api/equipe/convites/{cid}/revogar')
def equipe_revogar(cid: str, req: Request):
    s = _exige(req, admin_escritorio=True)
    with central.db() as con:
        n = con.execute('UPDATE convites SET revogado=1 WHERE id=? AND escritorio_id=? AND usado_em IS NULL', (cid, s['meu_escritorio'])).rowcount
        if not n:
            _erro(404, 'Convite não encontrado.')
        central.auditar(con, s['email'], 'convite_revogado', s['meu_escritorio'], {'convite': cid})
    return {'ok': True}


def _alterar_vinculo(con, ator, eid, uid, o, eu_id):
    alvo = con.execute('SELECT papel, ativo FROM vinculos WHERE usuario_id=? AND escritorio_id=?', (uid, eid)).fetchone()
    if not alvo:
        _erro(404, 'Usuário não encontrado neste escritório.')
    if uid == eu_id and (o.get('ativo') is False or o.get('papel') == 'usuario'):
        _erro(409, 'Você não pode desativar nem rebaixar a si mesmo.')
    novo_papel = o.get('papel') if o.get('papel') in ('admin', 'usuario') else alvo[0]
    novo_ativo = (1 if o['ativo'] else 0) if 'ativo' in o else alvo[1]
    if alvo[0] == 'admin' and alvo[1] and (novo_papel != 'admin' or not novo_ativo):
        if con.execute("SELECT COUNT(*) FROM vinculos WHERE escritorio_id=? AND papel='admin' AND ativo=1", (eid,)).fetchone()[0] <= 1:
            _erro(409, 'O escritório precisa de pelo menos um administrador ativo.')
    con.execute('UPDATE vinculos SET papel=?, ativo=? WHERE usuario_id=? AND escritorio_id=?', (novo_papel, novo_ativo, uid, eid))
    if not novo_ativo or novo_papel != alvo[0]:
        _derrubar(con, usuario_id=uid)
    central.auditar(con, ator, 'usuario_alterado', eid, {'usuario': uid, 'papel': novo_papel, 'ativo': novo_ativo})


@app.post('/_sv/api/equipe/usuarios/{uid}')
async def equipe_alterar(uid: str, req: Request):
    s = _exige(req, admin_escritorio=True)
    o = await _corpo(req)
    with central.db() as con:
        _alterar_vinculo(con, s['email'], s['meu_escritorio'], uid, o, s['usuario_id'])
    return {'ok': True}


@app.post('/_sv/api/equipe/usuarios/{uid}/redefinir')
async def equipe_redefinir(uid: str, req: Request):
    s = _exige(req, admin_escritorio=True)
    with central.db() as con:
        u = con.execute('''SELECT u.email, u.nome FROM usuarios u JOIN vinculos v ON v.usuario_id=u.id
                           WHERE u.id=? AND v.escritorio_id=? AND u.superadmin=0''', (uid, s['meu_escritorio'])).fetchone()
        if not u:
            _erro(404, 'Usuário não encontrado neste escritório.')
        link = _link_redefinir(con, uid)
        central.auditar(con, s['email'], 'link_redefinicao_gerado', s['meu_escritorio'], {'usuario': uid})
    ok, situacao = await asyncio.to_thread(emails.enviar, u[0], 'Saldovera — criar nova senha',
                                           f'Olá, {u[1]}.\n\nO administrador do seu escritório gerou um link para você criar uma nova senha (vale por 1 hora):\n\n{link}\n')
    return {'ok': True, 'email': situacao, 'link': None if ok else link}


# ------------------------------------------------------------------ superadministrador

@app.get('/_sv/api/plataforma')
def plataforma(req: Request):
    _exige(req, superadmin=True)
    with central.db() as con:
        esc = con.execute('SELECT id, nome, cnpj, status, criado_em, aprovado_em, suspenso_em, motivo FROM escritorios ORDER BY nome').fetchall()
        nus = dict(con.execute('SELECT escritorio_id, COUNT(*) FROM vinculos WHERE ativo=1 GROUP BY escritorio_id').fetchall())
        conv = con.execute('''SELECT c.id, c.escritorio_id, e.nome, c.email, c.papel, c.criado_em, c.expira, c.usado_em, c.revogado FROM convites c
                              JOIN escritorios e ON e.id=c.escritorio_id ORDER BY c.criado_em DESC LIMIT 100''').fetchall()
        usu = con.execute('''SELECT u.id, u.nome, u.email, u.superadmin, u.ativo, u.ultimo_acesso, v.escritorio_id, v.papel, v.ativo FROM usuarios u
                             LEFT JOIN vinculos v ON v.usuario_id=u.id ORDER BY u.nome''').fetchall()
        sol = con.execute('SELECT id, nome, escritorio, email, whatsapp, mensagem, criado_em, status, notificacao, observacao FROM solicitacoes ORDER BY criado_em DESC LIMIT 200').fetchall()
        mets = con.execute("SELECT escritorio_id, SUM(requisicoes), SUM(erros), SUM(envios) FROM metricas WHERE dia>=? GROUP BY escritorio_id",
                           ((datetime.now() - timedelta(days=30)).date().isoformat(),)).fetchall()
        fal = con.execute('SELECT em, escritorio_id, rota, situacao, detalhe FROM falhas ORDER BY id DESC LIMIT 50').fetchall()
        aud = con.execute('SELECT seq, em, ator, escritorio_id, acao, detalhe FROM auditoria ORDER BY seq DESC LIMIT 150').fetchall()
        ok_aud, n_aud = central.verificar_auditoria(con)
        mails = con.execute('SELECT em, destino, assunto, situacao, erro FROM emails ORDER BY id DESC LIMIT 30').fetchall()
        ativas = con.execute('SELECT COUNT(DISTINCT usuario_id) FROM sessoes WHERE ultimo>?', (time.time() - 3600,)).fetchone()[0]
    m = {r[0]: {'requisicoes': r[1], 'erros': r[2], 'envios': r[3]} for r in mets}
    rodando = ESC.rodando()
    escritorios = []
    for r in esc:
        ind = ESC.indicadores(r[0])
        escritorios.append({**dict(zip(('id', 'nome', 'cnpj', 'status', 'criado_em', 'aprovado_em', 'suspenso_em', 'motivo'), r)), **ind,
                            'usuarios': nus.get(r[0], 0), 'uso_30d': m.get(r[0], {'requisicoes': 0, 'erros': 0, 'envios': 0}),
                            'rodando': r[0] in rodando})
    return {'escritorios': escritorios,
            'convites': [dict(zip(('id', 'escritorio_id', 'escritorio', 'email', 'papel', 'criado_em', 'expira', 'usado_em', 'revogado'), r)) for r in conv],
            'usuarios': [dict(zip(('id', 'nome', 'email', 'superadmin', 'ativo', 'ultimo_acesso', 'escritorio_id', 'papel', 'vinculo_ativo'), r)) for r in usu],
            'solicitacoes': [dict(zip(('id', 'nome', 'escritorio', 'email', 'whatsapp', 'mensagem', 'criado_em', 'status', 'notificacao', 'observacao'), r)) for r in sol],
            'falhas': [dict(zip(('em', 'escritorio_id', 'rota', 'situacao', 'detalhe'), r)) for r in fal],
            'auditoria': {'integra': ok_aud, 'registros': n_aud, 'ultimos': [dict(zip(('seq', 'em', 'ator', 'escritorio_id', 'acao', 'detalhe'), r)) for r in aud]},
            'emails': [dict(zip(('em', 'destino', 'assunto', 'situacao', 'erro'), r)) for r in mails],
            'smtp': bool(config.smtp()), 'sessoes_ultima_hora': ativas}


@app.post('/_sv/api/plataforma/escritorios')
async def novo_escritorio(req: Request):
    s = _exige(req, superadmin=True)
    o = await _corpo(req)
    nome = re.sub(r'\s+', ' ', str(o.get('nome') or '')).strip()[:120]
    if len(nome) < 3:
        _erro(422, 'Informe o nome do escritório.')
    cnpj = re.sub(r'\D', '', str(o.get('cnpj') or ''))[:14] or None
    eid = _slug(nome)
    ESC.criar_pasta(eid)
    link = situacao = None
    with central.db() as con:
        con.execute('INSERT INTO escritorios (id, nome, cnpj, status, criado_em, solicitacao_id) VALUES (?,?,?,?,?,?)',
                    (eid, nome, cnpj, 'pendente', central.agora(), o.get('solicitacao_id')))
        central.auditar(con, s['email'], 'escritorio_criado', eid, {'nome': nome}, _ip(req))
        if o.get('solicitacao_id'):
            con.execute("UPDATE solicitacoes SET status='convertida' WHERE id=?", (o['solicitacao_id'],))
        if o.get('email_admin'):
            _, link = _criar_convite(con, eid, o['email_admin'], 'admin', s['email'])
    if link:
        situacao = await _enviar_convite(str(o['email_admin']).strip().lower(), nome, link)
    return {'ok': True, 'id': eid, 'email': situacao, 'link': link if situacao and situacao != 'enviado' else None}


@app.post('/_sv/api/plataforma/escritorios/{eid}/status')
async def status_escritorio(eid: str, req: Request):
    s = _exige(req, superadmin=True)
    o = await _corpo(req)
    novo = o.get('status')
    if novo not in ('ativo', 'suspenso'):
        _erro(422, 'Situação inválida.')
    with central.db() as con:
        if not con.execute('SELECT 1 FROM escritorios WHERE id=?', (eid,)).fetchone():
            _erro(404, 'Escritório não encontrado.')
        if novo == 'ativo':
            con.execute("UPDATE escritorios SET status='ativo', aprovado_em=COALESCE(aprovado_em, ?), suspenso_em=NULL, motivo=NULL WHERE id=?", (central.agora(), eid))
        else:
            con.execute("UPDATE escritorios SET status='suspenso', suspenso_em=?, motivo=? WHERE id=?", (central.agora(), str(o.get('motivo') or '')[:300], eid))
            _derrubar(con, escritorio_id=eid)
        central.auditar(con, s['email'], 'escritorio_' + ('aprovado' if novo == 'ativo' else 'suspenso'), eid, {'motivo': o.get('motivo')}, _ip(req))
    if novo == 'suspenso':
        await ESC.parar(eid)
    return {'ok': True}


@app.post('/_sv/api/plataforma/escritorios/{eid}/convites')
async def convidar_admin(eid: str, req: Request):
    s = _exige(req, superadmin=True)
    o = await _corpo(req)
    with central.db() as con:
        e = con.execute('SELECT nome FROM escritorios WHERE id=?', (eid,)).fetchone()
        if not e:
            _erro(404, 'Escritório não encontrado.')
        cid, link = _criar_convite(con, eid, o.get('email'), o.get('papel') or 'admin', s['email'])
    situacao = await _enviar_convite(str(o['email']).strip().lower(), e[0], link)
    return {'ok': True, 'id': cid, 'email': situacao, 'link': link if situacao != 'enviado' else None}


@app.post('/_sv/api/plataforma/usuarios/{uid}')
async def alterar_usuario(uid: str, req: Request):
    s = _exige(req, superadmin=True)
    o = await _corpo(req)
    with central.db() as con:
        u = con.execute('SELECT superadmin FROM usuarios WHERE id=?', (uid,)).fetchone()
        if not u:
            _erro(404, 'Usuário não encontrado.')
        if u[0]:
            _erro(409, 'O acesso mestre só é alterado pelo servidor.')
        if 'ativo' in o:
            con.execute('UPDATE usuarios SET ativo=? WHERE id=?', (1 if o['ativo'] else 0, uid))
            if not o['ativo']:
                _derrubar(con, usuario_id=uid)
        v = con.execute('SELECT escritorio_id FROM vinculos WHERE usuario_id=?', (uid,)).fetchone()
        if v and o.get('papel') in ('admin', 'usuario'):
            _alterar_vinculo(con, s['email'], v[0], uid, {'papel': o['papel']}, s['usuario_id'])
        central.auditar(con, s['email'], 'usuario_alterado_plataforma', v[0] if v else None, {'usuario': uid, **{k: o[k] for k in ('ativo', 'papel') if k in o}}, _ip(req))
    return {'ok': True}


@app.post('/_sv/api/plataforma/usuarios/{uid}/redefinir')
async def plataforma_redefinir(uid: str, req: Request):
    s = _exige(req, superadmin=True)
    with central.db() as con:
        u = con.execute('SELECT email, nome FROM usuarios WHERE id=? AND superadmin=0', (uid,)).fetchone()
        if not u:
            _erro(404, 'Usuário não encontrado.')
        link = _link_redefinir(con, uid)
        central.auditar(con, s['email'], 'link_redefinicao_gerado', None, {'usuario': uid}, _ip(req))
    ok, situacao = await asyncio.to_thread(emails.enviar, u[0], 'Saldovera — criar nova senha', f'Olá, {u[1]}.\n\nLink para criar uma nova senha (1 hora):\n\n{link}\n')
    return {'ok': True, 'email': situacao, 'link': None if ok else link}


@app.post('/_sv/api/plataforma/escritorios/{eid}/acessar')
async def acessar(eid: str, req: Request):
    s = _exige(req, superadmin=True)
    o = await _corpo(req)
    motivo = str(o.get('motivo') or '').strip()[:300]
    if len(motivo) < 5:
        _erro(422, 'Informe o motivo do acesso (fica registrado e visível ao escritório).')
    with central.db() as con:
        if not con.execute('SELECT 1 FROM escritorios WHERE id=?', (eid,)).fetchone():
            _erro(404, 'Escritório não encontrado.')
        con.execute('UPDATE sessoes SET escritorio_id=?, suporte=1, escrita=0 WHERE id_hash=?', (eid, s['id_hash']))
        central.auditar(con, s['email'], 'suporte_entrou', eid, {'motivo': motivo}, _ip(req))
    r = _json({'ok': True})
    r.delete_cookie('dmf_session', path='/')
    return r


@app.post('/_sv/api/ambiente/escrita')
async def habilitar_escrita(req: Request):
    s = _exige(req, superadmin=True)
    o = await _corpo(req)
    if not s['ambiente'] or s['ambiente']['id'] == s['meu_escritorio']:
        _erro(409, 'Nenhum ambiente de suporte aberto.')
    motivo = str(o.get('motivo') or '').strip()[:300]
    if o.get('habilitar') and len(motivo) < 5:
        _erro(422, 'Informe o que vai alterar (fica registrado).')
    with central.db() as con:
        con.execute('UPDATE sessoes SET escrita=? WHERE id_hash=?', (1 if o.get('habilitar') else 0, s['id_hash']))
        central.auditar(con, s['email'], 'suporte_escrita_habilitada' if o.get('habilitar') else 'suporte_escrita_desligada', s['ambiente']['id'],
                        {'motivo': motivo} if motivo else None, _ip(req))
    return {'ok': True}


@app.post('/_sv/api/ambiente/sair')
async def sair_ambiente(req: Request):
    s = _exige(req, superadmin=True)
    with central.db() as con:
        if s['ambiente']:
            central.auditar(con, s['email'], 'suporte_saiu', s['ambiente']['id'], None, _ip(req))
        con.execute('UPDATE sessoes SET escritorio_id=NULL, suporte=0, escrita=0 WHERE id_hash=?', (s['id_hash'],))
    r = _json({'ok': True})
    r.delete_cookie('dmf_session', path='/')
    return r


@app.post('/_sv/api/plataforma/solicitacoes/{sid}')
async def atualizar_solicitacao(sid: str, req: Request):
    s = _exige(req, superadmin=True)
    o = await _corpo(req)
    if o.get('status') not in ('nova', 'em_contato', 'convertida', 'descartada'):
        _erro(422, 'Situação inválida.')
    with central.db() as con:
        n = con.execute('UPDATE solicitacoes SET status=?, observacao=? WHERE id=?', (o['status'], str(o.get('observacao') or '')[:500], sid)).rowcount
        if not n:
            _erro(404, 'Solicitação não encontrada.')
        central.auditar(con, s['email'], 'solicitacao_atualizada', None, {'id': sid, 'status': o['status']}, _ip(req))
    return {'ok': True}


@app.get('/_sv/api/plataforma/escritorios/{eid}/backup')
async def baixar_backup(eid: str, req: Request):
    s = _exige(req, superadmin=True)
    ESC.valida_id(eid)
    try:
        raw = await asyncio.to_thread(backups.criar, eid)
    except ValueError as e:
        _erro(409, str(e))
    with central.db() as con:
        central.auditar(con, s['email'], 'backup_baixado', eid, {'bytes': len(raw)}, _ip(req))
    return Response(raw, media_type='application/zip',
                    headers={'Content-Disposition': f'attachment; filename="saldovera_{eid}_{datetime.now():%Y%m%d}.zip"', 'Cache-Control': 'no-store'})


@app.post('/_sv/api/plataforma/escritorios/{eid}/restaurar')
async def restaurar_backup(eid: str, req: Request):
    s = _exige(req, superadmin=True)
    ESC.valida_id(eid)
    form = await req.form(max_files=1, max_fields=3)
    try:
        if str(form.get('confirmacao') or '') != eid:
            _erro(422, f'Digite o identificador do escritório ({eid}) para confirmar.')
        up = form.get('file')
        if not up:
            _erro(422, 'Envie o arquivo de backup.')
        raw = await up.read(2 * 1024 ** 3 + 1)
    finally:
        await form.close()
    with central.db() as con:
        if not con.execute('SELECT 1 FROM escritorios WHERE id=?', (eid,)).fetchone():
            _erro(404, 'Escritório não encontrado.')
    if (ESC.pasta_dados(eid) / 'arquivos.db').exists():
        await asyncio.to_thread(backups.guardar, eid)          # cópia de segurança antes de trocar
    await ESC.parar(eid)
    try:
        res = await asyncio.to_thread(backups.restaurar, eid, raw)
    except ValueError as e:
        _erro(422, str(e))
    with central.db() as con:
        central.auditar(con, s['email'], 'backup_restaurado', eid, res, _ip(req))
    return {'ok': True, **res}


# ------------------------------------------------------------------ página comercial e formulário

@app.get('/')
def site():
    return HTMLResponse(pagina.html('index.html'), headers={'Cache-Control': 'public, max-age=300'})


@app.get('/privacidade')
def privacidade():
    return HTMLResponse(pagina.html('privacidade.html'), headers={'Cache-Control': 'public, max-age=300'})


@app.get('/_sv/saude')
def saude():
    with central.db() as con:
        con.execute('SELECT 1')
    return {'ok': True}


@app.get('/robots.txt')
def robots():
    # v3.0.63: a aplicação (login, áreas dos escritórios) não deve aparecer na busca; o site comercial, sim
    return Response('User-agent: *\nAllow: /\nDisallow: /_sv/\nDisallow: /api/\n\nSitemap: https://saldovera.com.br/sitemap.xml\n', media_type='text/plain')


@app.get('/sitemap.xml')
def sitemap():
    urls = ''.join(f'<url><loc>https://saldovera.com.br{u}</loc><changefreq>{f}</changefreq><priority>{p}</priority></url>'
                   for u, f, p in (('/', 'weekly', '1.0'), ('/privacidade', 'yearly', '0.3')))
    return Response('<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">' + urls + '</urlset>',
                    media_type='application/xml', headers={'Cache-Control': 'public, max-age=86400'})


@app.get('/favicon.ico')
def favicon():
    return FileResponse(config.APP_DIR / 'assets' / 'brand' / 'favicon.ico')


@app.get('/_site/{nome:path}')
def site_arquivo(nome: str):
    if not re.fullmatch(r'[a-z0-9_/-]+\.(css|js|svg|png|webp|jpg|woff2?|mp4)', nome) or '..' in nome:
        _erro(404, 'Não encontrado')
    f = AQUI / 'site' / nome
    if not f.exists() and nome.startswith('fonts/'):
        f = config.APP_DIR / 'assets' / nome
    if not f.exists() and nome.startswith('brand/'):
        f = config.APP_DIR / 'assets' / nome
    if not f.is_file():
        _erro(404, 'Não encontrado')
    return FileResponse(f, headers={'Cache-Control': 'public, max-age=86400'})


def _assinar(ts: str) -> str:
    return hmac.new(config.segredo(), ts.encode(), hashlib.sha256).hexdigest()[:32]


@app.get('/api/demonstracao/inicio')
def inicio_formulario():
    ts = str(int(time.time()))
    return _json({'t': ts, 'a': _assinar(ts)})


@app.post('/api/demonstracao')
async def demonstracao(req: Request):
    o = await _corpo(req)
    ip = _ip(req)
    # antispam: campo invisível, formulário assinado aberto há 3 s a 2 h, e limite por IP
    if str(o.get('site') or '').strip():
        return _json({'detail': 'Não foi possível enviar.'}, 400)
    ts, assin = str(o.get('t') or ''), str(o.get('a') or '')
    if not ts.isdigit() or not hmac.compare_digest(_assinar(ts), assin) or not 3 <= time.time() - int(ts) <= 7200:
        return _json({'detail': 'O formulário expirou. Recarregue a página e envie de novo.'}, 400)
    if S.FORMULARIO.bloqueado('i:' + ip):
        return _json({'detail': 'Muitas solicitações deste endereço. Tente mais tarde ou fale pelo WhatsApp.'}, 429)
    nome = re.sub(r'\s+', ' ', str(o.get('nome') or '')).strip()
    esc = re.sub(r'\s+', ' ', str(o.get('escritorio') or '')).strip()
    email = str(o.get('email') or '').strip().lower()
    zap = re.sub(r'\D', '', str(o.get('whatsapp') or ''))
    msg = str(o.get('mensagem') or '').strip()
    erros = {}
    if not 2 <= len(nome) <= 120:
        erros['nome'] = 'Informe seu nome.'
    if not 2 <= len(esc) <= 160:
        erros['escritorio'] = 'Informe a empresa ou o escritório.'
    if not EMAIL.match(email) or len(email) > 254:
        erros['email'] = 'Informe um e-mail válido.'
    if not 10 <= len(zap) <= 13:
        erros['whatsapp'] = 'Informe o WhatsApp com DDD.'
    if len(msg) > 2000:
        erros['mensagem'] = 'Mensagem longa demais (até 2.000 caracteres).'
    if o.get('aceite') is not True:
        erros['aceite'] = 'É preciso concordar com o uso dos dados para o contato.'
    if re.search(r'https?://|<a\s|\[url', msg, re.I):
        erros['mensagem'] = 'Por segurança, não envie links na mensagem.'
    if erros:
        return _json({'detail': 'Confira os campos destacados.', 'campos': erros}, 422)
    S.FORMULARIO.conta('i:' + ip)
    sid = _novo_id('d')
    with central.db() as con:
        con.execute('INSERT INTO solicitacoes (id, nome, escritorio, email, whatsapp, mensagem, criado_em, origem) VALUES (?,?,?,?,?,?,?,?)',
                    (sid, nome, esc, email, zap, msg or None, central.agora(), (req.headers.get('referer') or '')[:200]))
    destino = config.email_notificacao()
    if destino:
        _, situacao = await asyncio.to_thread(
            emails.enviar, destino, f'Saldovera: pedido de demonstração — {esc}',
            f'Nova solicitação de demonstração:\n\nNome: {nome}\nEscritório: {esc}\nE-mail: {email}\nWhatsApp: {zap}\n\nMensagem:\n{msg or "-"}\n\n'
            f'Painel: {config.url_app()}/_sv/painel')
    else:
        situacao = 'nao_configurado'
    with central.db() as con:
        con.execute('UPDATE solicitacoes SET notificacao=? WHERE id=?', (situacao, sid))
    return {'ok': True, 'protocolo': sid}


# ------------------------------------------------------------------ rotinas

@app.on_event('startup')
async def _rotinas():
    async def copias():
        while True:
            with central.db() as con:
                ids = [r[0] for r in con.execute("SELECT id FROM escritorios WHERE status<>'pendente'")]
            for eid in ids:
                try:
                    await asyncio.to_thread(ESC.copia_diaria, eid)
                except Exception as e:  # noqa: BLE001 — registra e segue para o próximo escritório
                    _falha(eid, 'copia_diaria', 0, f'{type(e).__name__}: {e}')
            await asyncio.sleep(3600)
    asyncio.get_event_loop().create_task(copias())
    asyncio.get_event_loop().create_task(ESC.vigia_ociosos())


@app.on_event('shutdown')
async def _fim():
    await ESC.parar_todos()
