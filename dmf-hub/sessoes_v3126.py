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
import sqlite3
import threading
import time

_TEMPOS = ('updated', 'criada')
_FORA = ('totp_pendente',)
_ESQUEMA = ('CREATE TABLE IF NOT EXISTS sessoes_v3126 (h TEXT PRIMARY KEY, dados TEXT NOT NULL, '
            'criada REAL, atualizada REAL NOT NULL)')


def _h(sid: str) -> str:
    return hashlib.sha256(str(sid).encode()).hexdigest()


def _con():
    import hub_api
    hub_api.STORE.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(str(hub_api.DB), timeout=30)
    db.execute(_ESQUEMA)
    return db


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
    try:
        db = _con()
        try:
            with db:
                db.execute('INSERT OR REPLACE INTO sessoes_v3126 VALUES (?,?,?,?)', _linha(sid, s))
        finally:
            db.close()
    except Exception:            # gravar a sessão nunca impede o login; no pior caso ela só não sobrevive ao reinício
        pass


def apagar(sid):
    try:
        db = _con()
        try:
            with db:
                db.execute('DELETE FROM sessoes_v3126 WHERE h=?', (_h(sid),))
        finally:
            db.close()
    except Exception:
        pass


def recuperar(sid):
    """Sessão gravada para este cookie, se ainda vale; None se não há, expirou ou o usuário não está mais ativo."""
    if not sid:
        return None
    try:
        db = _con()
        try:
            r = db.execute('SELECT dados,criada,atualizada FROM sessoes_v3126 WHERE h=?', (_h(sid),)).fetchone()
            if not r:
                return None
            if time.time() - float(r[2]) > _ttl():
                with db:
                    db.execute('DELETE FROM sessoes_v3126 WHERE h=?', (_h(sid),))
                return None
            s = json.loads(r[0])
            if s.get('usuario'):
                import usuarios_v210 as SV
                u = SV._usuario(db, s['usuario'].get('id'))
                if not u or not u.get('ativo'):
                    with db:
                        db.execute('DELETE FROM sessoes_v3126 WHERE h=?', (_h(sid),))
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
    if not itens:
        return
    try:
        db = _con()
        try:
            with db:
                db.executemany('INSERT OR REPLACE INTO sessoes_v3126 VALUES (?,?,?,?)', [_linha(sid, s) for sid, s in itens])
                db.execute('DELETE FROM sessoes_v3126 WHERE atualizada < ?', (time.time() - _ttl(),))
        finally:
            db.close()
    except Exception:
        pass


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
