"""v3.0.180 — Busca automática diária no SIEG, por empresa habilitada.

Ao ligar, a empresa recebe uma data "desde". O Saldovera busca, em segundo plano e um mês por vez, tudo o que falta até
hoje; depois de alcançar o dia de hoje, busca uma vez por dia, repetindo os 3 últimos dias para pegar nota que chegou ao
SIEG com atraso (nota repetida não duplica).

Regras:
  - Só administrador liga ou desliga (a busca usa a chave do escritório sem ninguém olhando).
  - Usa a mesma chave e o mesmo limite de 2 pedidos/minuto da busca manual (uma chamada ao SIEG por vez no servidor).
  - Nada é lançado: as notas entram nas Provisões para alguém classificar, como na busca manual.
  - Só roda com o Saldovera aberto (o vigia mantém o servidor no ar).
"""
import json
import re
import threading
import time
from datetime import date, datetime, timedelta

from fastapi import APIRouter, HTTPException, Request

import hub_api
import sieg_v3164 as SG

router = APIRouter(prefix='/api/v3180/sieg-auto', tags=['SIEG automático'])
JANELA = 31          # dias por busca no histórico (o mês é o tamanho da busca manual)
REPETE = 3           # dias repetidos na busca diária (nota que chega ao SIEG com atraso)
ESPERA_ERRO = 3600   # segundos até tentar de novo depois de um erro que não é de chave
_RODANDO = threading.Event()
_PARAR = threading.Event()


def _schema(db):
    db.execute('''CREATE TABLE IF NOT EXISTS sieg_auto_v3180 (company_id TEXT PRIMARY KEY, ativo INTEGER NOT NULL DEFAULT 0,
        desde TEXT NOT NULL, coberto_ate TEXT NOT NULL DEFAULT '', emitidas INTEGER NOT NULL DEFAULT 0,
        ultima_em TEXT NOT NULL DEFAULT '', situacao TEXT NOT NULL DEFAULT '', mensagem TEXT NOT NULL DEFAULT '',
        resumo TEXT NOT NULL DEFAULT '', proxima_em TEXT NOT NULL DEFAULT '', ligado_por TEXT NOT NULL DEFAULT '',
        ligado_em TEXT NOT NULL DEFAULT '')''')


def _agora():
    return datetime.now().isoformat(timespec='seconds')


def _hoje():
    return date.today()


def estado(db, cid):
    _schema(db)
    r = db.execute('SELECT ativo,desde,coberto_ate,emitidas,ultima_em,situacao,mensagem,resumo,proxima_em,ligado_por,ligado_em '
                   'FROM sieg_auto_v3180 WHERE company_id=?', (cid,)).fetchone()
    if not r:
        return {'ativo': False, 'desde': '', 'coberto_ate': '', 'emitidas': False, 'ultima_em': '', 'situacao': '', 'mensagem': '',
                'resumo': {}, 'proxima_em': '', 'ligado_por': '', 'ligado_em': '', 'falta_dias': None}
    o = dict(zip(('ativo', 'desde', 'coberto_ate', 'emitidas', 'ultima_em', 'situacao', 'mensagem', 'resumo', 'proxima_em',
                  'ligado_por', 'ligado_em'), r))
    o['ativo'], o['emitidas'] = bool(o['ativo']), bool(o['emitidas'])
    try:
        o['resumo'] = json.loads(o['resumo'] or '{}')
    except ValueError:
        o['resumo'] = {}
    base = o['coberto_ate'] or o['desde']
    try:
        o['falta_dias'] = max(0, (_hoje() - date.fromisoformat(base)).days) if base else None
    except ValueError:
        o['falta_dias'] = None
    return o


def proxima_janela(o, hoje=None):
    """(inicio, fim) da próxima busca, ou None se não há nada a buscar agora."""
    hoje = hoje or _hoje()
    if not o.get('ativo') or not o.get('desde'):
        return None
    desde = date.fromisoformat(o['desde'])
    if o.get('coberto_ate'):
        ate = date.fromisoformat(o['coberto_ate'])
        if ate >= hoje:
            return None                          # já buscou hoje
        ini = max(desde, ate - timedelta(days=REPETE - 1)) if (hoje - ate).days <= REPETE else ate + timedelta(days=1)
    else:
        ini = desde
    fim = min(ini + timedelta(days=JANELA - 1), hoje)
    return ini.isoformat(), fim.isoformat()


def ligar(db, cid, desde, emitidas, quem):
    _schema(db)
    try:
        d = date.fromisoformat(str(desde or ''))
    except ValueError:
        raise HTTPException(422, 'Informe a data a partir da qual buscar (AAAA-MM-DD).')
    if d > _hoje():
        raise HTTPException(422, 'A data inicial não pode ser depois de hoje.')
    if (_hoje() - d).days > 400:
        raise HTTPException(422, 'O SIEG guarda os XML por cerca de 1 ano: escolha uma data dos últimos 12 meses.')
    ant = estado(db, cid)
    # mudar a data para trás recomeça o histórico; para frente, mantém o que já foi coberto
    coberto = ant['coberto_ate'] if ant['desde'] and ant['coberto_ate'] and d.isoformat() >= ant['desde'] else ''
    db.execute("""INSERT INTO sieg_auto_v3180 (company_id,ativo,desde,coberto_ate,emitidas,ligado_por,ligado_em,situacao,mensagem,proxima_em)
        VALUES (?,1,?,?,?,?,?,'aguardando','','') ON CONFLICT(company_id) DO UPDATE SET ativo=1,desde=excluded.desde,
        coberto_ate=excluded.coberto_ate,emitidas=excluded.emitidas,ligado_por=excluded.ligado_por,ligado_em=excluded.ligado_em,
        situacao='aguardando',mensagem='',proxima_em=''""", (cid, d.isoformat(), coberto, int(bool(emitidas)), quem[:80], _agora()))
    acordar()
    return estado(db, cid)


def desligar(db, cid):
    _schema(db)
    db.execute("UPDATE sieg_auto_v3180 SET ativo=0,situacao='desligado',proxima_em='' WHERE company_id=?", (cid,))
    return estado(db, cid)


def _salvar(cid, **kw):
    with hub_api._db() as db:
        _schema(db)
        cols = ','.join(f'{k}=?' for k in kw)
        db.execute(f'UPDATE sieg_auto_v3180 SET {cols} WHERE company_id=?', (*kw.values(), cid))


def _candidatas():
    """Empresas ativas com algo a buscar agora, a mais atrasada primeiro."""
    import escritorios_v3165 as ES
    from hub_setup import company_record
    out = []
    with hub_api._db() as db:
        _schema(db)
        ids = [r[0] for r in db.execute('SELECT company_id FROM sieg_auto_v3180 WHERE ativo=1')]
        for cid in ids:
            o = estado(db, cid)
            if o['proxima_em'] and o['proxima_em'] > _agora():
                continue
            jan = proxima_janela(o)
            if not jan:
                continue
            try:
                cnpj = re.sub(r'\D', '', company_record(db, cid)[0] or '')
            except Exception:
                cnpj = ''
            out.append((jan[0], cid, cnpj, ES.escritorio_da_empresa(db, cid), o, jan))
    out.sort()
    return [x[1:] for x in out]


def rodar_uma(cid, cnpj, eid, o, jan):
    """Uma janela de uma empresa. Devolve o resultado (dict) ou levanta o erro do SIEG."""
    if len(cnpj) != 14:
        _salvar(cid, situacao='erro', mensagem='A empresa não tem CNPJ cadastrado.', ultima_em=_agora(),
                proxima_em=(datetime.now() + timedelta(seconds=ESPERA_ERRO)).isoformat(timespec='seconds'))
        return None
    if not SG._chave(eid):
        _salvar(cid, situacao='erro', mensagem='O escritório desta empresa ainda não tem a Chave API do SIEG.', ultima_em=_agora(),
                proxima_em=(datetime.now() + timedelta(seconds=ESPERA_ERRO)).isoformat(timespec='seconds'))
        return None
    if (SG._JOBS.get(cid) or {}).get('situacao') == 'rodando':
        return None                                   # busca manual em andamento: tenta na próxima volta
    job = {'situacao': 'rodando', 'automatica': True, 'mes': jan[0][:7], 'inicio_per': jan[0], 'fim_per': jan[1],
           'emitidas': o['emitidas'], 'etapa': 'Começando (busca automática)', 'baixados': 0, 'inicio': _agora()}
    SG._JOBS[cid] = job
    _salvar(cid, situacao='buscando', mensagem=f'Buscando {jan[0]} a {jan[1]}')
    try:
        r = SG.buscar_mes(cid, cnpj, jan, job, eid, o['emitidas'])
        job.update(situacao='pronto', etapa='', resultado=r)
        resumo = {'periodo': list(jan), 'novas': r.get('novas', 0), 'repetidas': r.get('repetidas', 0), 'lidas': r.get('lidas', 0),
                  'emitidas_novas': (r.get('emitidas') or {}).get('novas', 0), 'aviso': r.get('aviso', '')}
        ant = o.get('resumo') or {}
        resumo['total_novas'] = int(ant.get('total_novas') or 0) + resumo['novas']
        # aviso de limite (muitas notas na janela): não avança, para não pular nota; a próxima busca refaz a janela
        if r.get('aviso'):
            _salvar(cid, situacao='erro', mensagem=r['aviso'], ultima_em=_agora(), resumo=json.dumps(resumo),
                    proxima_em=(datetime.now() + timedelta(seconds=ESPERA_ERRO)).isoformat(timespec='seconds'))
        else:
            _salvar(cid, coberto_ate=jan[1], situacao='ok', mensagem='', ultima_em=_agora(), resumo=json.dumps(resumo), proxima_em='')
        return r
    except SG.SiegAcesso as e:
        job.update(situacao='erro', erro=str(e), etapa='')
        _salvar(cid, situacao='erro', mensagem=str(e)[:300], ultima_em=_agora(),
                proxima_em=(datetime.now() + timedelta(hours=12)).isoformat(timespec='seconds'))
    except Exception as e:
        msg = str(getattr(e, 'detail', '') or e)[:300]
        job.update(situacao='erro', erro=msg, etapa='')
        _salvar(cid, situacao='erro', mensagem=msg, ultima_em=_agora(),
                proxima_em=(datetime.now() + timedelta(seconds=ESPERA_ERRO)).isoformat(timespec='seconds'))
    finally:
        job['fim'] = _agora()
    return None


def uma_volta():
    """Uma janela por empresa, em rodízio. Devolve quantas empresas foram atendidas."""
    n = 0
    for cid, cnpj, eid, o, jan in _candidatas():
        if _PARAR.is_set():
            break
        rodar_uma(cid, cnpj, eid, o, jan)
        n += 1
    return n


_ACORDA = threading.Event()


def acordar():
    _ACORDA.set()


def _laco():
    time.sleep(60)                                     # deixa o servidor terminar de abrir
    while not _PARAR.is_set():
        try:
            fez = uma_volta()
        except Exception:
            fez = 0
        _ACORDA.clear()
        _ACORDA.wait(30 if fez else 600)             # com trabalho, segue; sem, olha de novo em 10 minutos


def iniciar():
    if _RODANDO.is_set():
        return
    _RODANDO.set()
    threading.Thread(target=_laco, daemon=True, name='sieg-auto').start()


# ------------------------------------------------------------------ rotas
def _quem(req):
    from titular_v3095 import quem
    return quem(req)


@router.get('/company/{company_id}')
def r_estado(company_id: str, req: Request):
    from provisao_xml_v356 import _ctx
    cid, _db = _ctx(req, company_id)
    with _db() as db:
        return estado(db, cid)


@router.post('/company/{company_id}')
async def r_ligar(company_id: str, req: Request):
    SG._admin(req)
    from provisao_xml_v356 import _ctx
    cid, _db = _ctx(req, company_id, True)
    o = await req.json()
    with _db() as db:
        if o.get('ativo') is False:
            return desligar(db, cid)
        return ligar(db, cid, o.get('desde'), o.get('emitidas'), _quem(req))


@router.post('/escritorio')
async def r_ligar_escritorio(req: Request):
    """Liga (ou desliga) para todas as empresas de um escritório de uma vez."""
    SG._admin(req)
    import escritorios_v3165 as ES
    o = await req.json()
    eid = SG._eid(o.get('escritorio'))
    if not eid:
        raise HTTPException(422, 'Escolha o escritório.')
    if o.get('ativo') is not False and not SG._chave(eid):
        raise HTTPException(422, 'Este escritório ainda não tem a Chave API do SIEG.')
    with hub_api._db() as db:
        ES._schema(db)
        ids = [r[0] for r in db.execute('SELECT company_id FROM empresa_escritorio_v3165 WHERE escritorio_id=?', (eid,))]
        for cid in ids:
            if o.get('ativo') is False:
                desligar(db, cid)
            else:
                ligar(db, cid, o.get('desde'), o.get('emitidas'), _quem(req))
    return {'empresas': len(ids), 'ativo': o.get('ativo') is not False}


@router.get('')
def r_lista(req: Request):
    """Todas as empresas com busca automática (para o painel do administrador)."""
    SG._admin(req)
    from hub_setup import company_record
    out = []
    with hub_api._db() as db:
        _schema(db)
        for (cid,) in db.execute('SELECT company_id FROM sieg_auto_v3180 ORDER BY company_id').fetchall():
            o = estado(db, cid)
            try:
                o['empresa'] = company_record(db, cid)[1]
            except Exception:
                o['empresa'] = cid
            o['company_id'] = cid
            out.append(o)
    return {'empresas': out}
