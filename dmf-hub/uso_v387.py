"""v3.0.87 — uso das telas e erros de JavaScript, sem dado de empresa.

Cada tela avisa quando abre (com o tempo de carregamento), quando alguém clica em "Próximo passo" e quando dá erro de
JavaScript. O servidor guarda só contadores por dia e tela: nada de empresa, usuário, valor ou texto digitado.
A mensagem de erro é cortada em 160 caracteres e números longos (CNPJ, contas, valores) viram '#'.
O administrador vê o resumo em Usuários. Serve para saber o que a equipe usa, o que está lento e o que quebrou.
"""
from __future__ import annotations

import re
from datetime import date, timedelta

from fastapi import APIRouter, HTTPException, Request

router = APIRouter()
EVENTOS = {'abrir', 'passo', 'erro'}
TELA = re.compile(r'^[a-z][a-z0-9-]{0,30}$')
MAX_ERROS_DIA = 200


def schema(db):
    db.execute('CREATE TABLE IF NOT EXISTS uso_v387(dia TEXT, tela TEXT, evento TEXT, n INTEGER NOT NULL DEFAULT 0,'
               ' ms INTEGER NOT NULL DEFAULT 0, PRIMARY KEY(dia, tela, evento))')
    db.execute('CREATE TABLE IF NOT EXISTS erros_js_v387(dia TEXT, tela TEXT, msg TEXT, n INTEGER NOT NULL DEFAULT 0,'
               ' PRIMARY KEY(dia, tela, msg))')


def limpar_msg(msg: str) -> str:
    """Tira o que poderia ser dado (CNPJ, conta, valor, e-mail) e corta."""
    m = re.sub(r'\S+@\S+', '@', str(msg or ''))
    m = re.sub(r'\d[\d.,/-]{3,}', '#', m)
    return re.sub(r'\s+', ' ', m).strip()[:160] or '(sem mensagem)'


def registrar(db, tela: str, evento: str, ms: int = 0, msg: str = '', hoje: date | None = None):
    if evento not in EVENTOS or not TELA.match(tela or ''):
        raise ValueError('evento ou tela inválida')
    dia = (hoje or date.today()).isoformat()
    ms = max(0, min(int(ms or 0), 120000)) if evento == 'abrir' else 0
    schema(db)
    db.execute('INSERT INTO uso_v387(dia,tela,evento,n,ms) VALUES (?,?,?,1,?) '
               'ON CONFLICT(dia,tela,evento) DO UPDATE SET n=n+1, ms=ms+excluded.ms', (dia, tela, evento, ms))
    if evento == 'erro':
        m = limpar_msg(msg)
        existe = db.execute('SELECT 1 FROM erros_js_v387 WHERE dia=? AND tela=? AND msg=?', (dia, tela, m)).fetchone()
        if existe or db.execute('SELECT COUNT(*) FROM erros_js_v387 WHERE dia=?', (dia,)).fetchone()[0] < MAX_ERROS_DIA:
            db.execute('INSERT INTO erros_js_v387(dia,tela,msg,n) VALUES (?,?,?,1) '
                       'ON CONFLICT(dia,tela,msg) DO UPDATE SET n=n+1', (dia, tela, m))
    # guarda 180 dias
    corte = ((hoje or date.today()) - timedelta(days=180)).isoformat()
    db.execute('DELETE FROM uso_v387 WHERE dia < ?', (corte,))
    db.execute('DELETE FROM erros_js_v387 WHERE dia < ?', (corte,))


def resumo(db, dias: int = 30, hoje: date | None = None) -> dict:
    schema(db)
    desde = ((hoje or date.today()) - timedelta(days=dias - 1)).isoformat()
    telas = {}
    for tela, ev, n, ms in db.execute('SELECT tela, evento, SUM(n), SUM(ms) FROM uso_v387 WHERE dia>=? GROUP BY tela, evento', (desde,)):
        t = telas.setdefault(tela, {'tela': tela, 'aberturas': 0, 'ms_medio': 0, 'passos': 0, 'erros': 0})
        if ev == 'abrir':
            t['aberturas'] = n; t['ms_medio'] = round(ms / n) if n else 0
        elif ev == 'passo':
            t['passos'] = n
        else:
            t['erros'] = n
    dias_uso = db.execute('SELECT COUNT(DISTINCT dia) FROM uso_v387 WHERE dia>=? AND evento=?', (desde, 'abrir')).fetchone()[0]
    erros = [dict(zip(('tela', 'msg', 'n', 'ultimo'), r)) for r in db.execute(
        'SELECT tela, msg, SUM(n), MAX(dia) FROM erros_js_v387 WHERE dia>=? GROUP BY tela, msg ORDER BY SUM(n) DESC LIMIT 15', (desde,))]
    return {'dias': dias, 'dias_com_uso': dias_uso, 'telas': sorted(telas.values(), key=lambda t: -t['aberturas']), 'erros': erros}


@router.post('/api/v387/uso')
async def receber(req: Request):
    import server
    server._session(req, False)            # sessão válida; sem CSRF (o cookie é SameSite=Strict e só soma contadores)
    try:
        obj = await req.json()
        with _abre() as db:
            registrar(db, str(obj.get('tela', '')), str(obj.get('evento', '')), obj.get('ms') or 0, str(obj.get('msg', '')))
    except (ValueError, TypeError, AttributeError):
        raise HTTPException(400, 'evento inválido')
    return {'ok': True}


@router.get('/api/v387/uso')
def ver(req: Request, dias: int = 30):
    import usuarios_v210
    usuarios_v210.exige(req, admin=True)
    with _abre() as db:
        return resumo(db, max(1, min(dias, 180)))


def _abre():
    from hub_api import _db          # já grava (commit) e fecha
    return _db()
