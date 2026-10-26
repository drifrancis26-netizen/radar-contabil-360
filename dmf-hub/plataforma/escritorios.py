"""Um processo do Saldovera por escritório, cada um com a própria pasta de dados e o próprio banco SQLite.

O processo ouve só um socket Unix (sem porta de rede) e roda no modo local de sempre: o portal já autenticou a pessoa
e escolheu o escritório pela sessão. Processos sem uso por SV_OCIOSO_MIN minutos são desligados e religados no
próximo acesso — escritório parado não consome memória."""
from __future__ import annotations

import asyncio
import os
import re
import shutil
import sqlite3
from contextlib import closing
import subprocess
import sys
import time
from datetime import date, datetime
from pathlib import Path

import httpx

from . import config

ID = re.compile(r'^[a-z0-9][a-z0-9-]{2,40}$')
_PROCS: dict[str, dict] = {}
_LOCKS: dict[tuple, asyncio.Lock] = {}
# o que NÃO vai para o processo do escritório (credenciais da plataforma)
_SEGREDOS = ('SMTP_', 'SV_SEGREDO', 'SV_SUPER')


def _trava(eid: str) -> asyncio.Lock:
    """Uma trava por escritório e por laço de eventos (o servidor tem um só; os testes, vários)."""
    chave = (eid, id(asyncio.get_running_loop()))
    if chave not in _LOCKS:
        _LOCKS[chave] = asyncio.Lock()
    return _LOCKS[chave]


def valida_id(eid: str) -> str:
    if not ID.match(eid or ''):
        raise ValueError('Identificador de escritório inválido')
    return eid


def pasta_dados(eid: str) -> Path:
    return config.pasta_escritorio(valida_id(eid)) / 'dados'


def socket_de(eid: str) -> Path:
    return config.sockets() / f'{valida_id(eid)}.sock'


def criar_pasta(eid: str):
    p = pasta_dados(eid)
    p.mkdir(parents=True, exist_ok=True)
    os.chmod(p.parent, 0o700)
    return p


def _env(eid: str) -> dict:
    # o processo do escritório não recebe nada da plataforma (caminho do banco central, SMTP, segredos)
    env = {k: v for k, v in os.environ.items() if not k.startswith(_SEGREDOS + ('SV_',)) and k not in ('SALDOVERA_MODO', 'SALDOVERA_HOSTS')}
    env['DMF_DATA_DIR'] = str(pasta_dados(eid))
    env['SV_ESCRITORIO'] = eid
    return env


def _transporte(eid):
    return httpx.AsyncHTTPTransport(uds=str(socket_de(eid)))


async def garantir(eid: str) -> Path:
    """Liga o processo do escritório se preciso e devolve o socket."""
    valida_id(eid)
    async with _trava(eid):
        p = _PROCS.get(eid)
        if p and p['proc'].poll() is None and socket_de(eid).exists():
            p['ultimo'] = time.monotonic()
            return socket_de(eid)
        sock = socket_de(eid)
        if sock.exists():
            sock.unlink()
        criar_pasta(eid)
        log = open(config.pasta_escritorio(eid) / 'processo.log', 'ab')
        # Popen (e não o subprocess do asyncio): o processo não fica preso a um laço de eventos específico
        proc = subprocess.Popen([sys.executable, '-m', 'uvicorn', 'server:app', '--uds', str(sock), '--log-level', 'warning', '--no-access-log'],
                                cwd=str(config.APP_DIR), env=_env(eid), stdout=log, stderr=log, stdin=subprocess.DEVNULL, start_new_session=True)
        _PROCS[eid] = {'proc': proc, 'ultimo': time.monotonic(), 'inicio': time.time(), 'log': log}
        async with httpx.AsyncClient(transport=_transporte(eid), base_url='http://localhost', timeout=2) as c:
            for _ in range(150):
                if proc.poll() is not None:
                    break
                try:
                    if (await c.get('/api/health')).status_code == 200:
                        os.chmod(sock, 0o600)
                        return sock
                except (httpx.TransportError, OSError):
                    pass
                await asyncio.sleep(0.2)
        await _encerrar(eid)
        raise RuntimeError(f'O ambiente do escritório {eid} não iniciou. Veja processo.log.')


async def _encerrar(eid: str):
    p = _PROCS.pop(eid, None)
    if not p:
        return
    proc = p['proc']
    if proc.poll() is None:
        proc.terminate()
        try:
            await asyncio.to_thread(proc.wait, 10)
        except subprocess.TimeoutExpired:
            proc.kill()
            await asyncio.to_thread(proc.wait)
    p['log'].close()
    try:
        socket_de(eid).unlink()
    except FileNotFoundError:
        pass


async def parar(eid: str):
    async with _trava(eid):
        await _encerrar(eid)


async def parar_todos():
    for eid in list(_PROCS):
        await parar(eid)


async def vigia_ociosos():
    while True:
        await asyncio.sleep(60)
        limite = time.monotonic() - config.OCIOSO_MIN * 60
        for eid, p in list(_PROCS.items()):
            if p['ultimo'] < limite:
                await parar(eid)


def tocar(eid: str):
    p = _PROCS.get(eid)
    if p:
        p['ultimo'] = time.monotonic()


def rodando() -> dict:
    return {eid: {'desde': p['inicio']} for eid, p in _PROCS.items() if p['proc'].poll() is None}


def cliente(eid: str) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=_transporte(eid), base_url='http://localhost', timeout=httpx.Timeout(300, connect=10))


# ------------------------------------------------------------------ indicadores (só números, base aberta só para leitura)

def _tamanho(p: Path) -> int:
    total = 0
    for raiz, _, arquivos in os.walk(p):
        for a in arquivos:
            try:
                total += os.path.getsize(os.path.join(raiz, a))
            except OSError:
                pass
    return total


def indicadores(eid: str) -> dict:
    p = pasta_dados(eid)
    out = {'empresas': 0, 'importacoes': 0, 'bytes_importados': 0, 'armazenamento': _tamanho(config.pasta_escritorio(eid)),
           'ultima_copia': None, 'ultimo_backup': None}
    db = p / 'arquivos.db'
    if db.exists():
        try:
            con = sqlite3.connect(f'file:{db}?mode=ro', uri=True, timeout=5)
            try:
                nomes = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
                if 'companies' in nomes:
                    out['empresas'] = con.execute('SELECT COUNT(*) FROM companies').fetchone()[0]
                if 'uploads' in nomes:
                    n, b = con.execute('SELECT COUNT(*), COALESCE(SUM(bytes),0) FROM uploads').fetchone()
                    out['importacoes'], out['bytes_importados'] = n, b
            finally:
                con.close()
        except sqlite3.Error as e:
            out['erro'] = str(e)[:120]
    copias = sorted((p / 'copias_diarias').glob('arquivos_*.db')) if (p / 'copias_diarias').exists() else []
    if copias:
        out['ultima_copia'] = copias[-1].stem.replace('arquivos_', '')
    bk = sorted((config.pasta_escritorio(eid) / 'backups').glob('*.zip')) if (config.pasta_escritorio(eid) / 'backups').exists() else []
    if bk:
        out['ultimo_backup'] = datetime.fromtimestamp(bk[-1].stat().st_mtime).isoformat(timespec='minutes')
    return out


def copia_diaria(eid: str, manter: int = 14):
    """Cópia consistente do banco do escritório, uma por dia, sem precisar ligar o processo dele."""
    p = pasta_dados(eid)
    db = p / 'arquivos.db'
    if not db.exists():
        return None
    pasta = p / 'copias_diarias'
    pasta.mkdir(exist_ok=True)
    alvo = pasta / f'arquivos_{date.today().isoformat()}.db'
    if not alvo.exists():
        tmp = alvo.with_suffix('.tmp')
        with closing(sqlite3.connect(f'file:{db}?mode=ro', uri=True)) as src, closing(sqlite3.connect(tmp)) as dst:
            src.backup(dst)
        tmp.replace(alvo)
    for velho in sorted(pasta.glob('arquivos_*.db'))[:-manter]:
        velho.unlink()
    return alvo


def remover_pasta_antiga(p: Path):
    if p.exists():
        shutil.rmtree(p)
