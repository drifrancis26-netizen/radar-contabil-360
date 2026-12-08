"""v2.1.0 — Saldovera na internet: modo servidor, login e usuários do escritório.

Modo local (padrão, Windows): nada muda — só localhost, sem login, como sempre foi.
Modo servidor (SALDOVERA_MODO=servidor, atrás do Caddy com HTTPS):
- só os domínios de SALDOVERA_HOSTS são aceitos; origem precisa ser https://<domínio>;
- toda página e toda API exigem login (exceto /entrar, /api/auth/entrar, /api/health e /assets);
- senha guardada com scrypt (sal individual); 5 erros seguidos bloqueiam o e-mail e o IP por 15 minutos;
- não há cadastro aberto: o primeiro administrador é criado no servidor (python usuarios_v210.py criar-admin) e ele
  cria os demais na tela Usuários. Todos os usuários veem todas as empresas do escritório (decisão do escritório).
- desativar um usuário ou trocar a senha derruba as sessões abertas dele.
"""
from __future__ import annotations

import hashlib
import hmac
import os
import re
import secrets
import sqlite3
import time
from datetime import datetime, timezone
from threading import RLock

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse

router = APIRouter()
EMAIL = re.compile(r'^[^@\s]{1,64}@[^@\s]{1,190}\.[^@\s]{2,24}$')
MIN_SENHA = 10
TENTATIVAS, BLOQUEIO = 5, 15 * 60
_FALHAS: dict[str, list] = {}
_LOCK = RLock()
LIVRES = ('/entrar', '/api/auth/entrar', '/api/health', '/favicon.ico',
          # v3.0.20: convite, nova senha e segunda etapa do login (conta_v320) acontecem antes de haver sessão
          '/ativar', '/redefinir', '/api/auth/token', '/api/auth/ativar', '/api/auth/esqueci', '/api/auth/redefinir', '/api/auth/codigo')
# com senha provisória, só dá para criar a própria senha (ou sair) antes de ver qualquer dado
SO_COM_SENHA_PROVISORIA = ('/api/bootstrap', '/api/auth/senha', '/api/auth/sair', '/api/auth/eu')


# ------------------------------------------------------------------ configuração

def servidor() -> bool:
    return os.environ.get('SALDOVERA_MODO', '').strip().lower() == 'servidor'


def hosts() -> set[str]:
    return {h.strip().lower() for h in os.environ.get('SALDOVERA_HOSTS', '').split(',') if h.strip()}


def livre(path: str) -> bool:
    return path in LIVRES or path.startswith('/assets/')


# ------------------------------------------------------------------ senha

def hash_senha(senha: str) -> str:
    sal = secrets.token_bytes(16)
    h = hashlib.scrypt(senha.encode(), salt=sal, n=2 ** 14, r=8, p=1, dklen=32)
    return f'scrypt$16384$8$1${sal.hex()}${h.hex()}'


def confere_senha(senha: str, guardado: str) -> bool:
    try:
        alg, n, r, p, sal, h = guardado.split('$')
        calc = hashlib.scrypt(senha.encode(), salt=bytes.fromhex(sal), n=int(n), r=int(r), p=int(p), dklen=len(h) // 2)
        return alg == 'scrypt' and hmac.compare_digest(calc.hex(), h)
    except (ValueError, TypeError):
        return False


_SENHA_FALSA = hash_senha(secrets.token_hex(8))      # para o tempo de resposta não revelar se o e-mail existe


def senha_valida(senha: str, email: str = '', nome: str = '') -> str:
    if len(senha) < MIN_SENHA:
        return f'A senha precisa ter pelo menos {MIN_SENHA} caracteres.'
    if len(senha) > 200:
        return 'Senha longa demais.'
    baixa = senha.lower()
    local = email.split('@')[0].lower() if email else ''
    if (len(local) >= 4 and local in baixa) or len(set(senha)) < 5:
        return 'Escolha uma senha menos previsível (não use o e-mail nem repita caracteres).'
    if baixa in ('saldovera123', 'contabilidade', '1234567890', 'senha12345', 'dmfcontabil'):
        return 'Essa senha é muito comum.'
    return ''


# ------------------------------------------------------------------ banco

def _schema(db):
    db.execute('''CREATE TABLE IF NOT EXISTS usuarios_v210 (
        id TEXT PRIMARY KEY, email TEXT UNIQUE NOT NULL, nome TEXT NOT NULL, senha TEXT NOT NULL,
        papel TEXT NOT NULL DEFAULT 'membro', ativo INTEGER NOT NULL DEFAULT 1, criado_em TEXT NOT NULL,
        ultimo_acesso TEXT, trocar_senha INTEGER NOT NULL DEFAULT 0)''')
    db.execute('''CREATE TABLE IF NOT EXISTS acessos_v210 (
        em TEXT NOT NULL, email TEXT, ip TEXT, evento TEXT NOT NULL)''')


def _db():
    from hub_api import _db as abre
    return abre()


def _agora():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


def _registrar(db, email, ip, evento):
    db.execute('INSERT INTO acessos_v210 VALUES (?,?,?,?)', (_agora(), email, ip, evento))


def criar_usuario(db, email, nome, senha, papel='membro', trocar_senha=False, pendente=False):
    """pendente=True (v3.0.20): convite — sem senha ('!' nunca confere); a pessoa cria a senha pelo link do e-mail."""
    _schema(db)
    email = (email or '').strip().lower()
    nome = re.sub(r'\s+', ' ', nome or '').strip()[:120]
    if not EMAIL.match(email):
        raise ValueError('E-mail inválido.')
    if len(nome) < 2:
        raise ValueError('Informe o nome.')
    erro = '' if pendente else senha_valida(senha, email, nome)
    if erro:
        raise ValueError(erro)
    if papel not in ('admin', 'membro', 'cliente'):
        raise ValueError('Papel inválido.')
    uid = secrets.token_urlsafe(12)
    try:
        db.execute('INSERT INTO usuarios_v210(id,email,nome,senha,papel,ativo,criado_em,ultimo_acesso,trocar_senha) VALUES (?,?,?,?,?,1,?,NULL,?)',
                   (uid, email, nome, '!' if pendente else hash_senha(senha), papel, _agora(), 0 if pendente else int(trocar_senha)))
    except sqlite3.IntegrityError as e:
        raise ValueError('Já existe um usuário com esse e-mail.') from e
    return uid


def _usuario(db, uid):
    _schema(db)
    r = db.execute('SELECT id,email,nome,papel,ativo,trocar_senha FROM usuarios_v210 WHERE id=?', (uid,)).fetchone()
    return dict(zip(('id', 'email', 'nome', 'papel', 'ativo', 'trocar_senha'), r)) if r else None


# ------------------------------------------------------------------ sessões (ficam no dicionário de sessões do server.py)

def _sessoes():
    import server
    return server._SESSIONS, server._LOCK


def usuario_da_sessao(req: Request):
    """Usuário logado (dict) ou None. Só olha o cookie; não renova nada."""
    sess, lock = _sessoes()
    import server
    server._clean()
    with lock:
        s = sess.get(req.cookies.get('dmf_session', ''))
        return dict(s['usuario']) if s and s.get('usuario') else None


def derrubar_sessoes(uid, exceto=None):
    sess, lock = _sessoes()
    with lock:
        for sid, s in list(sess.items()):
            if s.get('usuario', {}).get('id') == uid and sid != exceto:
                sess.pop(sid, None)


def cookie(resp, sid):
    import server
    resp.set_cookie('dmf_session', sid, max_age=server.SESSION_TTL, httponly=True, samesite='strict', path='/', secure=servidor())


def exige(req: Request, admin=False):
    """Usado pelas rotas de usuários: sessão válida (com CSRF nas mudanças) e, se pedido, papel admin."""
    import server
    server._session(req, req.method not in ('GET', 'HEAD'))
    u = usuario_da_sessao(req)
    if servidor() and not u:
        raise HTTPException(401, 'Entre com seu usuário.')
    if admin and (not u or u['papel'] != 'admin'):
        raise HTTPException(403, 'Só um administrador pode fazer isso.')
    return u


# ------------------------------------------------------------------ tentativas

def _ip(req):
    ip = (req.client.host if req.client else '') or '-'
    # v3.0.1: atrás do túnel da Cloudflare todo mundo chega como este computador (127.0.0.1); o endereço real vem em
    # CF-Connecting-IP (posto pela Cloudflare). Sem isso, 5 senhas erradas de uma pessoa bloqueariam a equipe inteira.
    if servidor() and ip in ('127.0.0.1', '::1') and req.headers.get('cf-connecting-ip'):
        return req.headers['cf-connecting-ip'].strip()[:64]
    return ip


def _bloqueado(chaves):
    agora = time.monotonic()
    with _LOCK:
        for k in chaves:
            f = [t for t in _FALHAS.get(k, []) if agora - t < BLOQUEIO]
            _FALHAS[k] = f
            if len(f) >= TENTATIVAS:
                return int(BLOQUEIO - (agora - f[0])) // 60 + 1
    return 0


def _falhou(chaves):
    with _LOCK:
        for k in chaves:
            _FALHAS.setdefault(k, []).append(time.monotonic())


def _acertou(chaves):
    with _LOCK:
        for k in chaves:
            _FALHAS.pop(k, None)


# ------------------------------------------------------------------ rotas

@router.post('/api/auth/entrar')
async def entrar(req: Request):
    import server
    if not servidor():
        raise HTTPException(404, 'Login só existe no modo servidor.')
    try:
        obj = await req.json()
    except ValueError:
        raise HTTPException(400, 'Pedido inválido')
    email = str(obj.get('email') or '').strip().lower()[:254]
    senha = str(obj.get('senha') or '')[:200]
    ip = _ip(req)
    chaves = ('e:' + email, 'i:' + ip)
    minutos = _bloqueado(chaves)
    if minutos:
        with _db() as db:
            _schema(db); _registrar(db, email, ip, 'bloqueado')
        raise HTTPException(429, f'Muitas tentativas. Tente de novo em {minutos} minuto(s).')
    with _db() as db:
        _schema(db)
        r = db.execute('SELECT id,senha,ativo FROM usuarios_v210 WHERE email=?', (email,)).fetchone()
        ok = confere_senha(senha, r[1] if r else _SENHA_FALSA) and r is not None and r[2] == 1
        if not ok:
            _falhou(chaves)
            _registrar(db, email, ip, 'senha_errada' if r else 'email_desconhecido')
            raise HTTPException(401, 'E-mail ou senha incorretos.')
        _acertou(chaves)
        # v3.0.20: com duas etapas, a senha certa só abre o pedido do código; sessão nova nunca reaproveita cookie
        import conta_v320
        return conta_v320.depois_da_senha(db, req, r[0])


@router.post('/api/auth/sair')
async def sair(req: Request):
    import server
    sess, lock = _sessoes()
    u = usuario_da_sessao(req)
    try:
        server._session(req, True)
    except HTTPException:
        pass
    with lock:
        sess.pop(req.cookies.get('dmf_session', ''), None)
    if u:
        with _db() as db:
            _schema(db); _registrar(db, u['email'], _ip(req), 'saiu')
    resp = JSONResponse({'ok': True})
    resp.delete_cookie('dmf_session', path='/')
    return resp


@router.get('/api/auth/eu')
def eu(req: Request):
    if not servidor():
        return {'modo': 'local'}
    u = usuario_da_sessao(req)
    if not u:
        raise HTTPException(401, 'Entre com seu usuário.')
    return {'modo': 'servidor', 'nome': u['nome'], 'email': u['email'], 'papel': u['papel'], 'trocar_senha': bool(u['trocar_senha']),
            'configurar_2fa': bool(u.get('configurar_2fa'))}


@router.post('/api/auth/senha')
async def trocar_senha(req: Request):
    u = exige(req)
    if not u:
        raise HTTPException(404, 'Só no modo servidor.')
    obj = await req.json()
    atual, nova = str(obj.get('atual') or ''), str(obj.get('nova') or '')
    with _db() as db:
        _schema(db)
        guardado = db.execute('SELECT senha FROM usuarios_v210 WHERE id=?', (u['id'],)).fetchone()[0]
        if not confere_senha(atual, guardado):
            raise HTTPException(403, 'Senha atual incorreta.')
        if atual == nova:
            raise HTTPException(422, 'A nova senha precisa ser diferente da atual.')
        erro = senha_valida(nova, u['email'], u['nome'])
        if erro:
            raise HTTPException(422, erro)
        db.execute('UPDATE usuarios_v210 SET senha=?, trocar_senha=0 WHERE id=?', (hash_senha(nova), u['id']))
        _registrar(db, u['email'], _ip(req), 'trocou_senha')
    derrubar_sessoes(u['id'], exceto=req.cookies.get('dmf_session'))
    sess, lock = _sessoes()
    with lock:
        s = sess.get(req.cookies.get('dmf_session', ''))
        if s:
            s['usuario']['trocar_senha'] = 0
    return {'ok': True}


@router.get('/api/v21/usuarios')
def listar(req: Request):
    exige(req, admin=True)
    import conta_v320
    with _db() as db:
        conta_v320.schema(db)
        rows = db.execute("SELECT id,email,nome,papel,ativo,criado_em,ultimo_acesso,senha='!' AND email_verificado_em IS NULL,"
                          "totp_ativo,email_verificado_em IS NOT NULL FROM usuarios_v210 ORDER BY ativo DESC, nome").fetchall()
        acessos = db.execute('SELECT em,email,ip,evento FROM acessos_v210 ORDER BY em DESC LIMIT 60').fetchall()
    return {'usuarios': [dict(zip(('id', 'email', 'nome', 'papel', 'ativo', 'criado_em', 'ultimo_acesso', 'pendente', 'dois_fatores',
                                   'email_verificado'), (*r[:7], bool(r[7]), bool(r[8]), bool(r[9])))) for r in rows],
            'acessos': [dict(zip(('em', 'email', 'ip', 'evento'), r)) for r in acessos],
            'politica_2fa': conta_v320.politica(), 'email_configurado': bool(conta_v320.smtp() or conta_v320._transporte)}


@router.post('/api/v21/usuarios')
async def criar(req: Request):
    adm = exige(req, admin=True)
    obj = await req.json()
    import conta_v320
    convite = not obj.get('senha')            # v3.0.20: padrão é convite por e-mail (a pessoa cria a própria senha)
    with _db() as db:
        conta_v320.schema(db)
        try:
            uid = criar_usuario(db, obj.get('email'), obj.get('nome'), str(obj.get('senha') or ''), obj.get('papel') or 'membro',
                                trocar_senha=True, pendente=convite)
        except ValueError as e:
            raise HTTPException(422, str(e))
        _registrar(db, str(obj.get('email') or '').lower(), _ip(req), f'criado por {adm["email"]}' + (' (convite)' if convite else ''))
        extra = conta_v320.convidar(db, req, uid, adm['email']) if convite else {}
    return {'ok': True, 'id': uid, **extra}


@router.post('/api/v21/usuarios/{uid}')
async def alterar(uid: str, req: Request):
    adm = exige(req, admin=True)
    obj = await req.json()
    with _db() as db:
        alvo = _usuario(db, uid)
        if not alvo:
            raise HTTPException(404, 'Usuário não encontrado.')
        if uid == adm['id'] and (obj.get('ativo') is False or obj.get('papel') == 'membro'):
            raise HTTPException(409, 'Você não pode desativar nem rebaixar a si mesmo.')
        if 'ativo' in obj:
            if not obj['ativo'] and alvo['papel'] == 'admin' and \
                    db.execute("SELECT COUNT(*) FROM usuarios_v210 WHERE papel='admin' AND ativo=1").fetchone()[0] <= 1:
                raise HTTPException(409, 'Precisa sobrar pelo menos um administrador ativo.')
            db.execute('UPDATE usuarios_v210 SET ativo=? WHERE id=?', (1 if obj['ativo'] else 0, uid))
        if obj.get('papel') in ('admin', 'membro'):
            db.execute('UPDATE usuarios_v210 SET papel=? WHERE id=?', (obj['papel'], uid))
        if obj.get('senha'):
            erro = senha_valida(str(obj['senha']), alvo['email'], alvo['nome'])
            if erro:
                raise HTTPException(422, erro)
            db.execute('UPDATE usuarios_v210 SET senha=?, trocar_senha=1 WHERE id=?', (hash_senha(str(obj['senha'])), uid))
        _registrar(db, alvo['email'], _ip(req), f'alterado por {adm["email"]}: ' + ','.join(k for k in ('ativo', 'papel', 'senha') if k in obj))
    derrubar_sessoes(uid)
    return {'ok': True}


# ------------------------------------------------------------------ comando para o primeiro administrador

def _cli(argv=None):
    import argparse
    import getpass
    ap = argparse.ArgumentParser(description='Usuários do Saldovera (modo servidor)')
    sub = ap.add_subparsers(dest='cmd', required=True)
    c = sub.add_parser('criar-admin', help='cria um administrador (pede a senha sem mostrar)')
    c.add_argument('email'); c.add_argument('nome')
    sub.add_parser('listar', help='lista os usuários')
    a = ap.parse_args(argv)
    with _db() as db:
        _schema(db)
        if a.cmd == 'criar-admin':
            s1 = os.environ.get('SALDOVERA_SENHA_INICIAL') or getpass.getpass('Senha (mín. 10 caracteres): ')
            if not os.environ.get('SALDOVERA_SENHA_INICIAL') and s1 != getpass.getpass('Repita a senha: '):
                raise SystemExit('As senhas não conferem.')
            try:
                criar_usuario(db, a.email, a.nome, s1, 'admin')
            except ValueError as e:
                raise SystemExit(str(e))
            print(f'Administrador {a.email} criado.')
        else:
            for r in db.execute('SELECT email,nome,papel,ativo,ultimo_acesso FROM usuarios_v210 ORDER BY nome'):
                print(' | '.join(str(x) for x in r))


if __name__ == '__main__':
    _cli()


# ------------------------------------------------------------------ v3.0.87: cópias de segurança (só administrador)

@router.get('/api/v21/backup')
def backup_situacao(req: Request):
    """Último backup completo, cópias guardadas e segunda cópia (DESTINOS.txt). Só leitura."""
    exige(req, admin=True)
    import json as _json
    import server
    import backup_completo as B
    dados, destino = B.pasta_dados(), B.pasta_backups(server.ROOT)
    try:
        ult = _json.loads((dados / 'diagnostico' / 'backup.json').read_text(encoding='utf-8'))
    except (OSError, ValueError):
        ult = None
    zips = sorted(destino.glob('saldovera_*.zip'), key=lambda p: p.stat().st_mtime, reverse=True) if destino.exists() else []
    extras = []
    try:
        extras = [str(p) for p in B.destinos_extras(destino)]
    except Exception:
        pass
    pedido = (server.ROOT / 'atualizacao' / 'backup_agora.txt').exists()
    return {'ligado': servidor(), 'pasta': str(destino), 'ultimo': ult, 'pedido_pendente': pedido, 'segunda_copia': extras,
            'copias': [{'nome': p.name, 'mb': round(p.stat().st_size / 1048576, 1),
                        'em': time.strftime('%Y-%m-%dT%H:%M:%S', time.localtime(p.stat().st_mtime))} for p in zips[:30]]}


@router.post('/api/v21/backup/agora')
def backup_agora(req: Request):
    """Pede um backup completo agora. A linha de backup do servidor o faz em até 10 minutos (não interrompe ninguém)."""
    exige(req, admin=True)
    import server
    p = server.ROOT / 'atualizacao' / 'backup_agora.txt'
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(time.strftime('%Y-%m-%d %H:%M:%S'), encoding='utf-8')
    return {'ok': True}


# ------------------------------------------------------------------ v3.0.88: conta de e-mail para convites (só administrador)

@router.get('/api/v21/email')
def email_ver(req: Request):
    exige(req, admin=True)
    import conta_v320
    return conta_v320.email_situacao()


@router.post('/api/v21/email')
async def email_gravar(req: Request):
    exige(req, admin=True)
    import conta_v320
    try:
        return conta_v320.email_salvar(await req.json())
    except ValueError as e:
        raise HTTPException(400, str(e))


@router.post('/api/v21/email/teste')
def email_teste(req: Request):
    """Manda um e-mail de teste para o próprio administrador (não aceita outro destino)."""
    u = exige(req, admin=True)
    import conta_v320
    para = (u or {}).get('email') or ''
    if not para:
        raise HTTPException(400, 'Entre com seu usuário para testar.')
    ok, erro = conta_v320.enviar(para, 'Saldovera: teste de e-mail',
                                 'Este é um teste do e-mail de convites do Saldovera. Se chegou, os convites e links de senha '
                                 'passam a ir direto para a caixa de cada pessoa.\n')
    if not ok:
        raise HTTPException(502, erro)
    return {'ok': True, 'para': para}


# ------------------------------------------------------------------ v3.0.96: atualizações do Saldovera (só administrador)

def _pasta_atualizacao():
    import server
    return server.ROOT / 'atualizacao'


@router.get('/api/v21/atualizacao')
def atualizacao_situacao(req: Request):
    """Versão no ar e atualização esperando o vigia (status.json do vigia + pacotes na pasta atualizacao)."""
    exige(req, admin=True)
    import json as _json
    import server
    pasta = _pasta_atualizacao()
    try:
        st = _json.loads((pasta / 'status.json').read_text(encoding='utf-8'))
    except (OSError, ValueError):
        st = {}
    fila = sorted(p.name for p in pasta.glob('*.zip')) if pasta.exists() else []
    esperando = st.get('situacao') == 'aguardando_sem_uso' and bool(fila)
    # v3.0.221: versão lida na hora (versao.txt), não o valor da importação — ver server._versao().
    try:
        versao_viva = server._versao() or getattr(server, '_VERSAO', '')
    except Exception:
        versao_viva = getattr(server, '_VERSAO', '')
    return {'ligado': servidor(), 'versao': versao_viva, 'esperando': esperando,
            'para': st.get('para') if esperando else '', 'desde': st.get('aguardando_desde') if esperando else '',
            'pacotes_na_fila': len(fila), 'pedido_pendente': (pasta / 'atualizar_agora.txt').exists(),
            'ultima_atualizacao': st.get('ultima_atualizacao') or '', 'continuidade': _continuidade(pasta)}


def _continuidade(pasta):
    """v3.0.185: guarda agendada ligada? últimas quedas. Só leitura."""
    try:
        import continuidade_v3185 as CT
        return CT.situacao(pasta)
    except Exception:
        return {}


def avisar_quedas_depois(espera_s: int = 90):
    """v3.0.185: chamado ao subir o servidor: e-mail aos administradores ativos sobre quedas de 10 min ou mais."""
    import threading

    def _rodar():
        time.sleep(espera_s)
        try:
            import continuidade_v3185 as CT
            import conta_v320
            if not conta_v320.smtp() and not conta_v320._transporte:
                return                     # sem e-mail configurado: a tela Usuários mostra as quedas
            with _db() as db:
                _schema(db)
                adm = [r[0] for r in db.execute("SELECT email FROM usuarios_v210 WHERE papel='admin' AND ativo=1 AND email LIKE '%@%'")]
            CT.avisar_quedas(_pasta_atualizacao(), adm, conta_v320.enviar)
        except Exception as e:
            print('[AVISO] aviso de queda não enviado:', repr(e), flush=True)
    threading.Thread(target=_rodar, daemon=True).start()


@router.post('/api/v21/atualizacao/agora')
def atualizacao_agora(req: Request):
    """Pede ao vigia que instale já a atualização que está esperando o sistema ficar sem uso (a página cai ~30 s)."""
    u = exige(req, admin=True)
    pasta = _pasta_atualizacao()
    if not any(pasta.glob('*.zip')):
        raise HTTPException(409, 'Não há atualização esperando para instalar.')
    (pasta / 'atualizar_agora.txt').write_text(f'{(u or {}).get("email") or "administrador"} {time.strftime("%H:%M")}', encoding='utf-8')
    return {'ok': True}
