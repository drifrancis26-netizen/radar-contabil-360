"""v3.0.126: sessões que sobrevivem à atualização (reinício do servidor).

Antes as sessões ficavam só na memória: cada atualização instalada pelo vigia derrubava todo mundo ("Entre com seu
usuário" / "Sessão expirada"). Agora o dicionário de sessões do server.py grava cada sessão no SQLite da pasta de dados:

- no disco fica só o SHA-256 do cookie (quem lê o banco não consegue entrar com ele) e os dados da sessão; o segredo
  pendente da verificação em duas etapas (totp_pendente) não é gravado;
- criar sessão grava na hora; encerrar (sair, troca de senha, usuário desligado) apaga na hora;
- a última atividade é atualizada a cada 30 s por uma linha de trabalho em segundo plano;
- depois do reinício a sessão volta quando o navegador faz o próximo pedido: só se não passou do tempo de inatividade
  (SESSION_TTL do server.py) e, se tem usuário, só se ele continua ativo — os dados do usuário são relidos do cadastro.

Tempos da sessão usam time.monotonic() (que recomeça a cada processo); no disco viram data/hora do relógio e são
convertidos de volta ao restaurar.
"""
from __future__ import annotations

import hashlib
import json
import queue
import sqlite3
import threading
import time

_TEMPOS = ('updated', 'criada')
_FORA = ('totp_pendente',)
_ESQUEMA = ('CREATE TABLE IF NOT EXISTS sessoes_v3126 (h TEXT PRIMARY KEY, dados TEXT NOT NULL, '
            'criada REAL, atualizada REAL NOT NULL)')


def _h(sid: str) -> str:
    return hashlib.sha256(str(sid).encode()).hexdigest()


def _caminho():
    import hub_api
    return str(hub_api.DB)


def _con(caminho=None):
    import hub_api
    hub_api.STORE.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(caminho or _caminho(), timeout=30)
    db.execute(_ESQUEMA)
    return db


# Gravação em segundo plano: o pedido do navegador nunca espera o banco. Uma conexão separada gravando dentro do pedido
# esperava a transação do próprio pedido (login grava o acesso) e travava até o timeout.
_FILA = queue.Queue()
_APAGAR = set()                  # hashes com exclusão ainda na fila: não podem voltar enquanto isso
_TRAVA = threading.Lock()
_GRAVADOR = []


def _gravador():
    while True:
        caminho, op, arg = _FILA.get()
        try:
            db = _con(caminho)
            try:
                with db:
                    if op == 'gravar':
                        db.executemany('INSERT OR REPLACE INTO sessoes_v3126 VALUES (?,?,?,?)', arg)
                    elif op == 'apagar':
                        db.execute('DELETE FROM sessoes_v3126 WHERE h=?', (arg,))
                    elif op == 'expirar':
                        db.execute('DELETE FROM sessoes_v3126 WHERE atualizada < ?', (arg,))
            finally:
                db.close()
        except Exception:        # gravar a sessão nunca impede o uso; no pior caso ela só não sobrevive ao reinício
            pass
        finally:
            if op == 'apagar':
                with _TRAVA:
                    _APAGAR.discard(arg)
            _FILA.task_done()


def _enfileirar(op, arg):
    with _TRAVA:
        if not _GRAVADOR:
            t = threading.Thread(target=_gravador, name='sessoes-v3126-gravador', daemon=True)
            t.start()
            _GRAVADOR.append(t)
        if op == 'apagar':
            _APAGAR.add(arg)
    _FILA.put((_caminho(), op, arg))


def esperar():
    """Espera a fila de gravação esvaziar (testes e encerramento)."""
    if _GRAVADOR:
        _FILA.join()


def _ttl() -> float:
    import server
    return float(server.SESSION_TTL)


def _parede(mono):
    """monotonic deste processo -> horário do relógio"""
    return time.time() - (time.monotonic() - float(mono))


def _mono(parede):
    return time.monotonic() - (time.time() - float(parede))


def _linha(sid, s):
    dados = {k: v for k, v in s.items() if k not in _TEMPOS and k not in _FORA}
    return (_h(sid), json.dumps(dados, ensure_ascii=False, default=str),
            _parede(s['criada']) if isinstance(s.get('criada'), (int, float)) else None,
            _parede(s.get('updated') or time.monotonic()))


def gravar(sid, s):
    _enfileirar('gravar', [_linha(sid, s)])


def apagar(sid):
    _enfileirar('apagar', _h(sid))


def recuperar(sid):
    """Sessão gravada para este cookie, se ainda vale; None se não há, expirou ou o usuário não está mais ativo."""
    if not sid:
        return None
    with _TRAVA:
        if _h(sid) in _APAGAR:
            return None
    try:
        # só leitura (sem CREATE TABLE): ler não pode esperar a transação do próprio pedido
        db = sqlite3.connect(_caminho(), timeout=2)
        try:
            try:
                r = db.execute('SELECT dados,criada,atualizada FROM sessoes_v3126 WHERE h=?', (_h(sid),)).fetchone()
            except sqlite3.OperationalError:        # tabela ainda não existe (nenhuma sessão gravada) ou banco ocupado
                return None
            if not r:
                return None
            if time.time() - float(r[2]) > _ttl():
                apagar(sid)
                return None
            s = json.loads(r[0])
            if s.get('usuario'):
                r2 = db.execute('SELECT email,nome,papel,ativo,trocar_senha FROM usuarios_v210 WHERE id=?',
                                (s['usuario'].get('id'),)).fetchone()
                u = dict(zip(('email', 'nome', 'papel', 'ativo', 'trocar_senha'), r2)) if r2 else None
                if not u or not u.get('ativo'):
                    apagar(sid)
                    return None
                novo = dict(s['usuario'])
                novo.update({k: u[k] for k in ('email', 'nome', 'papel', 'ativo', 'trocar_senha') if k in u})
                s['usuario'] = novo
            s['updated'] = _mono(r[2])
            if r[1] is not None:
                s['criada'] = _mono(r[1])
            return s
        finally:
            db.close()
    except Exception:
        return None


def atualizar_todas(sessoes: dict):
    """Última atividade de todas as sessões em memória (chamado a cada 30 s)."""
    itens = list(dict.items(sessoes))
    if itens:
        _enfileirar('gravar', [_linha(sid, s) for sid, s in itens])
    _enfileirar('expirar', time.time() - _ttl())


class Sessoes(dict):
    """dict de sessões do server.py: mesmo uso de antes; grava ao criar, apaga ao encerrar, restaura ao procurar."""

    def __setitem__(self, sid, s):
        super().__setitem__(sid, s)
        gravar(sid, s)

    def get(self, sid, default=None):
        s = super().get(sid)
        if s is None and sid:
            s = recuperar(sid)
            if s is not None:
                super().__setitem__(sid, s)
        return default if s is None else s

    def pop(self, sid, *default):
        r = super().pop(sid, *default)
        apagar(sid)
        return r

    def __delitem__(self, sid):
        super().__delitem__(sid)
        apagar(sid)


def iniciar_atualizacao(sessoes: dict, lock, intervalo=30):
    def laco():
        while True:
            time.sleep(intervalo)
            try:
                with lock:
                    copia = {k: dict(v) for k, v in dict.items(sessoes)}
                atualizar_todas(copia)
            except Exception:
                pass
    t = threading.Thread(target=laco, name='sessoes-v3126', daemon=True)
    t.start()
    return t
