"""v3.0.108 — "Vero voando" (brincadeira do administrador) + quem está online.
O administrador liga/desliga, em Usuários e acessos, o Vero voando na tela de um usuário: enquanto estiver ligado, o Vero
voa para cima, para baixo e para os lados chamando a pessoa pelo nome; desligado, ele vai embora. Desliga sozinho em
5 minutos se ninguém desligar. Tudo fica só em memória (nada vai para o banco) e não mexe em dados, sessões ou permissões.
A mesma consulta leve que a tela faz a cada poucos segundos diz ao administrador quem está com o Saldovera aberto."""
from __future__ import annotations

import threading
import time

from fastapi import APIRouter, HTTPException, Request

router = APIRouter(prefix='/api/v31/vero')
_VOO: dict = {}         # uid -> {'de': admin, 'desde': epoch}
_VISTO: dict = {}       # uid -> {'em': epoch, 'pagina': str, 'aba': visível?}
_LOCK = threading.Lock()
LIMITE_VOO = 300        # segundos: desliga sozinho
ONLINE = 25             # segundos sem notícia = fora


def _limpa():
    agora = time.time()
    for k, v in list(_VOO.items()):
        if agora - v['desde'] > LIMITE_VOO:
            _VOO.pop(k, None)


def _adm(req):
    import usuarios_v210 as U
    return U, U.exige(req, admin=True)


@router.post('/voar')
async def voar(req: Request):
    """{uid, ligar: bool, frase?} — só administrador (sessão + CSRF). A frase é o que o Vero grita no balão."""
    U, adm = _adm(req)
    o = await req.json()
    uid = str(o.get('uid') or '')
    with U._db() as db:
        alvo = db.execute('SELECT nome,ativo FROM usuarios_v210 WHERE id=?', (uid,)).fetchone()
    if not alvo or not alvo[1]:
        raise HTTPException(404, 'Usuário não encontrado ou inativo')
    with _LOCK:
        if o.get('ligar', True):
            frase = ' '.join(str(o.get('frase') or '').split())[:60]
            if not frase:
                n = (str(alvo[0] or '').split() or ['OI'])[0].upper()
                frase = f'{n}! {n}!'
            _VOO[uid] = {'de': (adm or {}).get('nome') or 'Administrador', 'desde': time.time(), 'frase': frase}
        else:
            _VOO.pop(uid, None)
    return {'ok': True, 'para': alvo[0], 'voando': uid in _VOO}


@router.get('/meu')
def meu(req: Request, p: str = '', v: int = 1):
    """A tela de cada pessoa pergunta a cada poucos segundos: avisa que está online e recebe se o Vero deve voar."""
    import usuarios_v210 as U
    u = U.usuario_da_sessao(req) if U.servidor() else None
    if not u:
        return {'voar': False}
    with _LOCK:
        _limpa()
        _VISTO[u['id']] = {'em': time.time(), 'pagina': str(p or '')[:80], 'aba': bool(v)}
        x = _VOO.get(u['id'])
    nome = (str(u.get('nome') or '').split() or ['VOCÊ'])[0].upper()
    return {'voar': bool(x), 'de': x['de'] if x else '', 'nome': nome, 'frase': x.get('frase', '') if x else ''}


@router.get('/online')
def online(req: Request):
    """Administrador: quem está com o Saldovera aberto agora, há quanto tempo foi visto e se o Vero está voando lá."""
    _adm(req)
    agora = time.time()
    with _LOCK:
        _limpa()
        out = {uid: {'online': agora - v['em'] <= ONLINE, 'ha': int(agora - v['em']), 'pagina': v['pagina'], 'aba': v['aba']} for uid, v in _VISTO.items()}
        for uid, v in _VOO.items():
            o = out.setdefault(uid, {'online': False, 'ha': None, 'pagina': '', 'aba': False})
            o['voando'] = int(LIMITE_VOO - (agora - v['desde'])); o['frase'] = v.get('frase', '')
    return {'usuarios': out, 'limite': LIMITE_VOO}
