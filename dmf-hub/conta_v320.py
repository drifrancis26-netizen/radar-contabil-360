"""v3.0.20: segurança do login no modo servidor (o modo online do escritório), no padrão das aplicações profissionais.

1. Convite com verificação de e-mail: o administrador informa nome, e-mail e papel; a pessoa recebe um link de uso
   único (72 h) e cria a própria senha. Isso prova que o e-mail é dela e ninguém mais conhece a senha. Sem ativar,
   não entra.
2. Esqueci minha senha: link por e-mail de uso único (1 h). A resposta é sempre a mesma (não revela se o e-mail
   existe). Redefinir derruba todas as sessões abertas.
3. Verificação em duas etapas (TOTP: Google/Microsoft Authenticator), obrigatória para administradores por padrão
   (SALDOVERA_2FA = admin | todos | opcional), com 10 códigos de recuperação de uso único.
4. Sem SMTP configurado, nada finge ter sido enviado: a tela mostra o link para o administrador mandar por outro
   meio (WhatsApp, pessoalmente).

Tokens e códigos de recuperação ficam só como hash no banco. Modo local (Windows, sem login): nada muda.
"""
from __future__ import annotations

import hashlib
import hmac
import io
import json
import os
import secrets
import smtplib
import ssl
import time
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from threading import RLock

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse

import usuarios_v210 as SV

router = APIRouter()
VALIDADE = {'convite': timedelta(hours=72), 'redefinir': timedelta(hours=1), 'redefinir_admin': timedelta(hours=24)}
DESAFIO_TTL, DESAFIO_TENTATIVAS = 5 * 60, 5
_DESAFIOS: dict[str, dict] = {}
_ESQUECI: dict[str, list] = {}
_LOCK = RLock()
PUBLICAS = ('/ativar', '/redefinir', '/api/auth/token', '/api/auth/ativar', '/api/auth/esqueci', '/api/auth/redefinir', '/api/auth/codigo')
SO_COM_2FA_PENDENTE = ('/api/bootstrap', '/api/auth/sair', '/api/auth/eu', '/api/auth/conta', '/api/auth/2fa/novo', '/api/auth/2fa/ativar', '/entrar')


def politica() -> str:
    p = os.environ.get('SALDOVERA_2FA', 'admin').strip().lower()
    return p if p in ('admin', 'todos', 'opcional') else 'admin'


def exige_2fa(u: dict) -> bool:
    return politica() == 'todos' or (politica() == 'admin' and u.get('papel') == 'admin')


def _agora():
    return datetime.now(timezone.utc)


def _h(t: str) -> str:
    return hashlib.sha256((t or '').encode()).hexdigest()


def schema(db):
    SV._schema(db)
    cols = {r[1] for r in db.execute('PRAGMA table_info(usuarios_v210)')}
    for nome, tipo in (('email_verificado_em', 'TEXT'), ('totp_segredo', 'TEXT'), ('totp_ativo', 'INTEGER NOT NULL DEFAULT 0'),
                       ('totp_ultimo', 'INTEGER'), ('codigos_json', 'TEXT')):
        if nome not in cols:
            db.execute(f'ALTER TABLE usuarios_v210 ADD COLUMN {nome} {tipo}')
    db.execute('''CREATE TABLE IF NOT EXISTS tokens_v320 (hash TEXT PRIMARY KEY, usuario_id TEXT NOT NULL, tipo TEXT NOT NULL,
        expira TEXT NOT NULL, usado_em TEXT, criado_em TEXT NOT NULL, criado_por TEXT NOT NULL)''')


# ------------------------------------------------------------------ e-mail e endereço

def _arq_email():
    """v3.0.88: conta de e-mail informada pelo administrador na tela Usuários. Fica em <dados>/online/, a pasta das
    credenciais deste computador, que nenhum backup copia. A senha nunca volta para o navegador."""
    from pathlib import Path
    from hub_api import STORE
    return Path(STORE) / 'online' / 'email.json'


def smtp() -> dict | None:
    host = os.environ.get('SMTP_HOST', '').strip()
    if host:                                   # variáveis de ambiente continuam valendo e têm prioridade
        return {'host': host, 'porta': int(os.environ.get('SMTP_PORTA') or 587), 'usuario': os.environ.get('SMTP_USUARIO', ''),
                'senha': os.environ.get('SMTP_SENHA', ''), 'remetente': os.environ.get('SMTP_REMETENTE') or os.environ.get('SMTP_USUARIO', ''),
                'origem': 'ambiente'}
    try:
        c = json.loads(_arq_email().read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None
    if not c.get('host'):
        return None
    return {'host': c['host'], 'porta': int(c.get('porta') or 587), 'usuario': c.get('usuario', ''), 'senha': c.get('senha', ''),
            'remetente': c.get('remetente') or c.get('usuario', ''), 'origem': 'tela'}


def email_situacao() -> dict:
    c = smtp()
    if not c:
        return {'configurado': False}
    return {'configurado': True, 'origem': c['origem'], 'host': c['host'], 'porta': c['porta'], 'usuario': c['usuario'],
            'remetente': c['remetente'], 'tem_senha': bool(c['senha'])}


def email_salvar(obj: dict) -> dict:
    """Grava a conta de envio. Senha em branco mantém a atual; {'apagar': true} remove a configuração."""
    import re
    arq = _arq_email()
    if obj.get('apagar'):
        arq.unlink(missing_ok=True)
        return email_situacao()
    if os.environ.get('SMTP_HOST', '').strip():
        raise ValueError('O e-mail deste Saldovera é definido pelas variáveis SMTP_ do servidor; mude por lá.')
    host = str(obj.get('host') or '').strip().lower()
    if not re.fullmatch(r'[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)+', host):
        raise ValueError('Servidor de e-mail inválido (ex.: smtp.gmail.com).')
    try:
        porta = int(obj.get('porta') or 587)
    except (TypeError, ValueError):
        raise ValueError('Porta inválida.')
    if porta not in (25, 465, 587, 2525):
        raise ValueError('Porta inválida: use 587 (mais comum), 465 ou 2525.')
    usuario = str(obj.get('usuario') or '').strip()
    remetente = str(obj.get('remetente') or usuario).strip()
    if not re.fullmatch(r'[^@\s]+@[^@\s]+\.[^@\s]+', remetente):
        raise ValueError('Informe o e-mail que aparece como remetente.')
    senha = str(obj.get('senha') or '')
    if not senha:
        atual = smtp()
        senha = atual['senha'] if atual and atual.get('origem') == 'tela' and atual['host'] == host and atual['usuario'] == usuario else ''
    if usuario and not senha:
        raise ValueError('Informe a senha (no Gmail, a senha de app de 16 letras).')
    arq.parent.mkdir(parents=True, exist_ok=True)
    tmp = arq.with_suffix('.tmp')
    tmp.write_text(json.dumps({'host': host, 'porta': porta, 'usuario': usuario, 'senha': senha.replace(' ', '') if 'gmail' in host else senha,
                               'remetente': remetente}), encoding='utf-8')
    try:
        os.chmod(tmp, 0o600)
    except OSError:
        pass
    tmp.replace(arq)
    return email_situacao()


_transporte = None          # testes trocam o envio por uma função


def enviar(destino: str, assunto: str, texto: str) -> tuple[bool, str]:
    if _transporte:
        return _transporte(destino, assunto, texto)
    cfg = smtp()
    if not cfg:
        return False, 'E-mail não configurado neste Saldovera (SMTP).'
    msg = EmailMessage()
    msg['From'] = f'Saldovera <{cfg["remetente"]}>'; msg['To'] = destino; msg['Subject'] = assunto
    msg.set_content(texto)
    try:
        ctx = ssl.create_default_context()
        if cfg['porta'] == 465:
            with smtplib.SMTP_SSL(cfg['host'], cfg['porta'], context=ctx, timeout=20) as s:
                if cfg['usuario']:
                    s.login(cfg['usuario'], cfg['senha'])
                s.send_message(msg)
        else:
            with smtplib.SMTP(cfg['host'], cfg['porta'], timeout=20) as s:
                s.starttls(context=ctx)
                if cfg['usuario']:
                    s.login(cfg['usuario'], cfg['senha'])
                s.send_message(msg)
        return True, ''
    except smtplib.SMTPAuthenticationError:
        return False, 'O servidor de e-mail recusou usuário ou senha. No Gmail, use uma senha de app (não a senha normal).'
    except (OSError, smtplib.SMTPException) as e:
        return False, f'Falha no envio do e-mail ({e.__class__.__name__}).'


def base_url(req: Request) -> str:
    fixa = os.environ.get('SALDOVERA_URL', '').strip().rstrip('/')
    if fixa:
        return fixa
    # v3.0.99: o link vai para outra pessoa, em outro computador: nunca "localhost" nem IP (o convite aberto pelo
    # administrador no próprio servidor saía como https://localhost/ativar e não abria para quem recebia)
    publicos = sorted(h for h in SV.hosts() if _publico(h))
    host = req.headers.get('host', '').split(':', 1)[0].lower()
    if host in publicos:
        return f'https://{host}'
    if publicos:
        return f'https://{publicos[0]}'
    return str(req.base_url).rstrip('/')


def _publico(h: str) -> bool:
    import ipaddress
    h = (h or '').strip().lower()
    if not h or h == 'localhost' or h.endswith('.localhost') or '.' not in h:
        return False
    try:
        ipaddress.ip_address(h)
        return False
    except ValueError:
        return True


# ------------------------------------------------------------------ tokens

def novo_token(db, uid: str, tipo: str, por: str) -> str:
    schema(db)
    t = secrets.token_urlsafe(32)
    db.execute("UPDATE tokens_v320 SET usado_em=? WHERE usuario_id=? AND tipo LIKE ? AND usado_em IS NULL",
               (_agora().isoformat(), uid, tipo.split('_')[0] + '%'))            # só o último link vale
    db.execute('INSERT INTO tokens_v320 VALUES (?,?,?,?,NULL,?,?)',
               (_h(t), uid, tipo, (_agora() + VALIDADE[tipo]).isoformat(), _agora().isoformat(), por))
    return t


def _token(db, t: str, tipos: tuple):
    schema(db)
    r = db.execute('SELECT usuario_id,tipo,expira,usado_em FROM tokens_v320 WHERE hash=?', (_h(t),)).fetchone()
    if not r or r[1] not in tipos or r[3] or datetime.fromisoformat(r[2]) < _agora():
        return None
    return r


def _link(req, tipo, t):
    return f'{base_url(req)}/{"ativar" if tipo == "convite" else "redefinir"}?t={t}'


def convidar(db, req: Request, uid: str, por: str) -> dict:
    """Gera o link de convite e tenta mandar por e-mail. Devolve o link (para o administrador, se o e-mail falhar)."""
    u = SV._usuario(db, uid)
    t = novo_token(db, uid, 'convite', por)
    link = _link(req, 'convite', t)
    ok, erro = enviar(u['email'], 'Seu acesso ao Saldovera',
                      f'Olá, {u["nome"]}.\n\nVocê foi convidado para o Saldovera do escritório. Para ativar o acesso e criar a '
                      f'sua senha, abra o link abaixo (vale por 72 horas e só pode ser usado uma vez):\n\n{link}\n\n'
                      'Se você não esperava este convite, ignore este e-mail.')
    SV._registrar(db, u['email'], SV._ip(req), 'convite enviado por e-mail' if ok else 'convite gerado (link manual)')
    return {'link': link, 'email_enviado': ok, 'motivo': '' if ok else erro}


# ------------------------------------------------------------------ duas etapas

def _totp(segredo):
    import pyotp
    return pyotp.TOTP(segredo)


def confere_totp(segredo: str, codigo: str, ultimo: int | None) -> int | None:
    codigo = ''.join(c for c in str(codigo or '') if c.isdigit())
    if not segredo or len(codigo) != 6:
        return None
    t = _totp(segredo)
    agora = int(time.time()) // 30
    for passo in (agora - 1, agora, agora + 1):
        if hmac.compare_digest(t.at(passo * 30), codigo) and (ultimo is None or passo > ultimo):
            return passo
    return None


def _codigos_novos() -> tuple[list, list]:
    cs = ['-'.join(secrets.token_hex(2).upper() for _ in range(2)) for _ in range(10)]
    return cs, [_h(c.replace('-', '')) for c in cs]


def _usa_codigo(db, uid, codigo) -> bool:
    r = db.execute('SELECT codigos_json FROM usuarios_v210 WHERE id=?', (uid,)).fetchone()
    lista = json.loads(r[0] or '[]') if r else []
    h = _h(''.join(c for c in str(codigo or '').upper() if c.isalnum()))
    if h in lista:
        lista.remove(h)
        db.execute('UPDATE usuarios_v210 SET codigos_json=? WHERE id=?', (json.dumps(lista), uid))
        return True
    return False


def dados_2fa(db, uid) -> dict:
    schema(db)
    r = db.execute('SELECT totp_ativo,email_verificado_em,codigos_json FROM usuarios_v210 WHERE id=?', (uid,)).fetchone()
    return {'dois_fatores': bool(r and r[0]), 'email_verificado': bool(r and r[1]), 'codigos_restantes': len(json.loads(r[2] or '[]')) if r else 0}


def desafio(u: dict) -> str:
    did = secrets.token_urlsafe(24)
    with _LOCK:
        for k, v in list(_DESAFIOS.items()):
            if time.monotonic() - v['em'] > DESAFIO_TTL:
                _DESAFIOS.pop(k, None)
        _DESAFIOS[did] = {'uid': u['id'], 'em': time.monotonic(), 'tentativas': 0}
    return did


def _sessao_nova(req: Request, u: dict) -> JSONResponse:
    sid, csrf = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
    sess, lock = SV._sessoes()
    with lock:
        sess.pop(req.cookies.get('dmf_session', ''), None)
        sess[sid] = {'csrf': csrf, 'updated': time.monotonic(), 'criada': time.monotonic(), 'usuario': u}
    resp = JSONResponse({'ok': True, 'nome': u['nome'], 'trocar_senha': bool(u.get('trocar_senha')),
                         'configurar_2fa': bool(u.get('configurar_2fa'))})
    SV.cookie(resp, sid)
    return resp


def depois_da_senha(db, req: Request, uid: str) -> JSONResponse:
    """Senha certa: com duas etapas ativas pede o código; se ainda não configurou e é obrigatório, a sessão só serve
    para configurar."""
    schema(db)
    u = SV._usuario(db, uid)
    ativo = db.execute('SELECT totp_ativo FROM usuarios_v210 WHERE id=?', (uid,)).fetchone()[0]
    if ativo:
        return JSONResponse({'ok': True, 'codigo': True, 'desafio': desafio(u)})
    u['configurar_2fa'] = 1 if exige_2fa(u) else 0
    db.execute('UPDATE usuarios_v210 SET ultimo_acesso=? WHERE id=?', (SV._agora(), uid))
    SV._registrar(db, u['email'], SV._ip(req), 'entrou' + (' (configurar duas etapas)' if u['configurar_2fa'] else ''))
    return _sessao_nova(req, u)


# ------------------------------------------------------------------ rotas públicas (antes do login)

async def _json(req):
    try:
        o = await req.json()
    except ValueError:
        raise HTTPException(400, 'Pedido inválido')
    if not isinstance(o, dict):
        raise HTTPException(400, 'Pedido inválido')
    return o


def _so_servidor():
    if not SV.servidor():
        raise HTTPException(404, 'Só no modo com login.')


@router.post('/api/auth/codigo')
async def codigo(req: Request):
    """Segunda etapa do login: código do aplicativo autenticador ou um código de recuperação."""
    _so_servidor()
    o = await _json(req)
    did = str(o.get('desafio') or '')
    with _LOCK:
        d = _DESAFIOS.get(did)
        if not d or time.monotonic() - d['em'] > DESAFIO_TTL:
            _DESAFIOS.pop(did, None)
            raise HTTPException(401, 'O tempo para digitar o código acabou. Entre de novo.')
        d['tentativas'] += 1
        if d['tentativas'] > DESAFIO_TENTATIVAS:
            _DESAFIOS.pop(did, None)
            raise HTTPException(429, 'Muitos códigos errados. Entre de novo.')
    with SV._db() as db:
        schema(db)
        r = db.execute('SELECT totp_segredo,totp_ultimo,ativo FROM usuarios_v210 WHERE id=?', (d['uid'],)).fetchone()
        if not r or r[2] != 1:
            raise HTTPException(401, 'Entre de novo.')
        passo = confere_totp(r[0], o.get('codigo'), r[1])
        recuperacao = False
        if passo is None and not _usa_codigo(db, d['uid'], o.get('codigo')):
            SV._registrar(db, SV._usuario(db, d['uid'])['email'], SV._ip(req), 'código de duas etapas errado')
            raise HTTPException(401, 'Código incorreto.')
        if passo is None:
            recuperacao = True
        else:
            db.execute('UPDATE usuarios_v210 SET totp_ultimo=? WHERE id=?', (passo, d['uid']))
        with _LOCK:
            _DESAFIOS.pop(did, None)
        u = SV._usuario(db, d['uid']); u['configurar_2fa'] = 0
        db.execute('UPDATE usuarios_v210 SET ultimo_acesso=? WHERE id=?', (SV._agora(), d['uid']))
        SV._registrar(db, u['email'], SV._ip(req), 'entrou (código de recuperação)' if recuperacao else 'entrou (duas etapas)')
    return _sessao_nova(req, u)


@router.get('/api/auth/token')
def ver_token(req: Request, t: str = ''):
    _so_servidor()
    with SV._db() as db:
        r = _token(db, t, ('convite', 'redefinir', 'redefinir_admin'))
        if not r:
            raise HTTPException(404, 'Link inválido, já usado ou vencido. Peça um novo ao administrador.')
        u = SV._usuario(db, r[0])
    return {'tipo': 'convite' if r[1] == 'convite' else 'redefinir', 'nome': u['nome'], 'email': u['email']}


async def _definir_senha(req: Request, tipos: tuple, evento: str):
    _so_servidor()
    o = await _json(req)
    t, senha = str(o.get('t') or ''), str(o.get('senha') or '')
    ip = SV._ip(req)
    if SV._bloqueado(('i:' + ip,)):
        raise HTTPException(429, 'Muitas tentativas. Tente de novo mais tarde.')
    with SV._db() as db:
        r = _token(db, t, tipos)
        if not r:
            SV._falhou(('i:' + ip,))
            raise HTTPException(404, 'Link inválido, já usado ou vencido. Peça um novo ao administrador.')
        u = SV._usuario(db, r[0])
        if not u or u['ativo'] != 1:
            raise HTTPException(403, 'Usuário desativado.')
        erro = SV.senha_valida(senha, u['email'], u['nome'])
        if erro:
            raise HTTPException(422, erro)
        agora = _agora().isoformat()
        db.execute('UPDATE usuarios_v210 SET senha=?, trocar_senha=0, email_verificado_em=COALESCE(email_verificado_em,?) WHERE id=?',
                   (SV.hash_senha(senha), agora, u['id']))
        db.execute('UPDATE tokens_v320 SET usado_em=? WHERE hash=?', (agora, _h(t)))
        SV._registrar(db, u['email'], ip, evento)
        SV.derrubar_sessoes(u['id'])
        resp = depois_da_senha(db, req, u['id'])
    return resp


@router.post('/api/auth/ativar')
async def ativar(req: Request):
    return await _definir_senha(req, ('convite',), 'ativou o acesso (e-mail verificado)')


@router.post('/api/auth/redefinir')
async def redefinir(req: Request):
    return await _definir_senha(req, ('redefinir', 'redefinir_admin'), 'redefiniu a senha pelo link')


@router.post('/api/auth/esqueci')
async def esqueci(req: Request):
    """Sempre a mesma resposta. Limite: 3 pedidos por hora por e-mail e por endereço."""
    _so_servidor()
    o = await _json(req)
    email = str(o.get('email') or '').strip().lower()[:254]
    ip = SV._ip(req)
    resposta = {'ok': True, 'mensagem': 'Se este e-mail tiver acesso, enviamos um link para criar uma nova senha. '
                                         'Confira a caixa de entrada e o spam. Sem e-mail, peça um link ao administrador.'}
    agora = time.monotonic()
    with _LOCK:
        for k in ('e:' + email, 'i:' + ip):
            _ESQUECI[k] = [x for x in _ESQUECI.get(k, []) if agora - x < 3600]
            if len(_ESQUECI[k]) >= 3:
                return resposta
        for k in ('e:' + email, 'i:' + ip):
            _ESQUECI[k].append(agora)
    with SV._db() as db:
        schema(db)
        r = db.execute('SELECT id,ativo,email_verificado_em,senha FROM usuarios_v210 WHERE email=?', (email,)).fetchone()
        if r and r[1] == 1 and (r[2] or r[3] != '!'):
            t = novo_token(db, r[0], 'redefinir', 'próprio usuário')
            ok, _ = enviar(email, 'Nova senha do Saldovera',
                           'Recebemos um pedido para criar uma nova senha no Saldovera.\n\nPara continuar, abra o link abaixo '
                           f'(vale por 1 hora e só pode ser usado uma vez):\n\n{_link(req, "redefinir", t)}\n\n'
                           'Se não foi você, ignore este e-mail: sua senha atual continua valendo.')
            SV._registrar(db, email, ip, 'pediu nova senha' + ('' if ok else ' (e-mail não enviado)'))
        else:
            SV._registrar(db, email, ip, 'pediu nova senha (e-mail sem acesso)')
    return resposta


# ------------------------------------------------------------------ duas etapas: configurar (usuário logado)

@router.get('/api/auth/2fa/novo')
def novo_2fa(req: Request):
    u = SV.exige(req)
    if not u:
        raise HTTPException(404, 'Só no modo com login.')
    import segno
    import pyotp
    segredo = pyotp.random_base32()
    sess, lock = SV._sessoes()
    with lock:
        s = sess.get(req.cookies.get('dmf_session', ''))
        if s:
            s['totp_pendente'] = segredo
    uri = _totp(segredo).provisioning_uri(name=u['email'], issuer_name='Saldovera')
    buf = io.BytesIO(); segno.make(uri, error='m').save(buf, kind='svg', scale=5, border=2, dark='#111111')
    return {'segredo': segredo, 'uri': uri, 'qr_svg': buf.getvalue().decode()}


@router.post('/api/auth/2fa/ativar')
async def ativar_2fa(req: Request):
    u = SV.exige(req)
    if not u:
        raise HTTPException(404, 'Só no modo com login.')
    o = await _json(req)
    sess, lock = SV._sessoes()
    with lock:
        s = sess.get(req.cookies.get('dmf_session', ''))
        segredo = (s or {}).get('totp_pendente')
    if not segredo:
        raise HTTPException(409, 'Gere o QR code de novo.')
    passo = confere_totp(segredo, o.get('codigo'), None)
    if passo is None:
        raise HTTPException(422, 'Código incorreto. Confira a hora do celular e digite o código que aparece agora.')
    codigos, hashes = _codigos_novos()
    with SV._db() as db:
        schema(db)
        db.execute('UPDATE usuarios_v210 SET totp_segredo=?, totp_ativo=1, totp_ultimo=?, codigos_json=? WHERE id=?',
                   (segredo, passo, json.dumps(hashes), u['id']))
        SV._registrar(db, u['email'], SV._ip(req), 'ativou duas etapas')
    SV.derrubar_sessoes(u['id'], exceto=req.cookies.get('dmf_session'))
    with lock:
        s = sess.get(req.cookies.get('dmf_session', ''))
        if s:
            s.pop('totp_pendente', None); s['usuario']['configurar_2fa'] = 0
    return {'ok': True, 'codigos_recuperacao': codigos}


@router.post('/api/auth/2fa/desativar')
async def desativar_2fa(req: Request):
    u = SV.exige(req)
    if not u:
        raise HTTPException(404, 'Só no modo com login.')
    if exige_2fa(u):
        raise HTTPException(409, 'Para o seu papel a verificação em duas etapas é obrigatória.')
    o = await _json(req)
    with SV._db() as db:
        schema(db)
        r = db.execute('SELECT senha FROM usuarios_v210 WHERE id=?', (u['id'],)).fetchone()
        if not SV.confere_senha(str(o.get('senha') or ''), r[0]):
            raise HTTPException(403, 'Senha incorreta.')
        db.execute('UPDATE usuarios_v210 SET totp_segredo=NULL, totp_ativo=0, totp_ultimo=NULL, codigos_json=NULL WHERE id=?', (u['id'],))
        SV._registrar(db, u['email'], SV._ip(req), 'desativou duas etapas')
    return {'ok': True}


@router.get('/api/auth/conta')
def minha_conta(req: Request):
    u = SV.exige(req)
    if not u:
        return {'modo': 'local'}
    with SV._db() as db:
        d = dados_2fa(db, u['id'])
    return {**d, 'obrigatorio': exige_2fa(u), 'politica': politica(), 'email_configurado': bool(smtp() or _transporte)}


# ------------------------------------------------------------------ administrador

@router.post('/api/v21/usuarios/{uid}/convite')
def reenviar_convite(uid: str, req: Request):
    adm = SV.exige(req, admin=True)
    with SV._db() as db:
        schema(db)
        u = SV._usuario(db, uid)
        if not u:
            raise HTTPException(404, 'Usuário não encontrado.')
        if db.execute('SELECT email_verificado_em FROM usuarios_v210 WHERE id=?', (uid,)).fetchone()[0]:
            raise HTTPException(409, 'Este usuário já ativou o acesso. Use "Link para nova senha".')
        return convidar(db, req, uid, adm['email'])


@router.post('/api/v21/usuarios/{uid}/link-senha')
def link_senha(uid: str, req: Request):
    """Link de redefinição gerado pelo administrador (24 h), para quem não recebe e-mail."""
    adm = SV.exige(req, admin=True)
    with SV._db() as db:
        schema(db)
        u = SV._usuario(db, uid)
        if not u:
            raise HTTPException(404, 'Usuário não encontrado.')
        t = novo_token(db, uid, 'redefinir_admin', adm['email'])
        link = _link(req, 'redefinir', t)
        ok, erro = enviar(u['email'], 'Nova senha do Saldovera', f'O administrador gerou um link para você criar uma nova senha '
                          f'(vale por 24 horas, uso único):\n\n{link}\n')
        SV._registrar(db, u['email'], SV._ip(req), f'link de nova senha gerado por {adm["email"]}')
    return {'link': link, 'email_enviado': ok, 'motivo': '' if ok else erro}


@router.post('/api/v21/usuarios/{uid}/zerar-2fa')
def zerar_2fa(uid: str, req: Request):
    """Celular perdido: a pessoa configura de novo no próximo acesso. Sessões dela caem."""
    adm = SV.exige(req, admin=True)
    with SV._db() as db:
        schema(db)
        u = SV._usuario(db, uid)
        if not u:
            raise HTTPException(404, 'Usuário não encontrado.')
        db.execute('UPDATE usuarios_v210 SET totp_segredo=NULL, totp_ativo=0, totp_ultimo=NULL, codigos_json=NULL WHERE id=?', (uid,))
        SV._registrar(db, u['email'], SV._ip(req), f'duas etapas zeradas por {adm["email"]}')
    SV.derrubar_sessoes(uid)
    return {'ok': True}
