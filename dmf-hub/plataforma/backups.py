"""Backup e restauração de UM escritório. Mesmo formato do backup do Saldovera no Windows (arquivos.db + arquivos +
manifest.json com sha256), então o backup baixado no computador local entra direto como escritório inicial.
Restaurar mexe só na pasta daquele escritório; a pasta anterior é guardada ao lado."""
from __future__ import annotations

import hashlib
import io
import json
import shutil
import sqlite3
from contextlib import closing
import tempfile
import zipfile
from datetime import datetime
from pathlib import Path

from . import config
from .escritorios import pasta_dados

LIMITE = 2 * 1024 ** 3
FORA = ('arquivos.db', 'arquivos.db-wal', 'arquivos.db-shm')


def criar(eid: str) -> bytes:
    base = pasta_dados(eid)
    if not (base / 'arquivos.db').exists():
        raise ValueError('Este escritório ainda não tem dados para copiar.')
    with tempfile.TemporaryDirectory() as d:
        snap = Path(d) / 'arquivos.db'
        with closing(sqlite3.connect(f'file:{base / "arquivos.db"}?mode=ro', uri=True)) as src, closing(sqlite3.connect(snap)) as dst:
            src.backup(dst)
        out, manifest = io.BytesIO(), {}
        with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as z:
            arquivos = [snap] + [x for x in base.rglob('*') if x.is_file() and x.name not in FORA
                                 and 'copias_diarias' not in x.relative_to(base).parts]
            for p in arquivos:
                nome = 'arquivos.db' if p == snap else p.relative_to(base).as_posix()
                raw = p.read_bytes()
                manifest[nome] = hashlib.sha256(raw).hexdigest()
                z.writestr(nome, raw)
            z.writestr('manifest.json', json.dumps(manifest))
        return out.getvalue()


def guardar(eid: str) -> Path:
    pasta = config.pasta_escritorio(eid) / 'backups'
    pasta.mkdir(parents=True, exist_ok=True)
    alvo = pasta / f'{eid}_{datetime.now().strftime("%Y-%m-%d_%H%M%S")}.zip'
    alvo.write_bytes(criar(eid))
    for velho in sorted(pasta.glob('*.zip'))[:-10]:
        velho.unlink()
    return alvo


def validar(raw: bytes, destino: Path) -> int:
    """Extrai num diretório temporário conferindo caminhos, tamanhos, hashes e integridade do banco."""
    try:
        z = zipfile.ZipFile(io.BytesIO(raw))
    except zipfile.BadZipFile as e:
        raise ValueError('O arquivo não é um backup do Saldovera (zip inválido).') from e
    with z:
        if sum(i.file_size for i in z.infolist()) > LIMITE:
            raise ValueError('Backup acima de 2 GB descompactado.')
        try:
            manifest = json.loads(z.read('manifest.json'))
        except (KeyError, ValueError) as e:
            raise ValueError('Backup sem manifesto: não é um backup do Saldovera.') from e
        if 'arquivos.db' not in manifest:
            raise ValueError('Backup sem o banco de dados.')
        for nome, dig in manifest.items():
            p = Path(nome)
            if p.is_absolute() or '..' in p.parts or '\\' in nome or ':' in nome:
                raise ValueError('Backup com caminho inseguro: recusado.')
            dado = z.read(nome)
            if hashlib.sha256(dado).hexdigest() != dig:
                raise ValueError(f'Arquivo corrompido no backup: {nome}')
            alvo = destino / p
            alvo.parent.mkdir(parents=True, exist_ok=True)
            alvo.write_bytes(dado)
    with closing(sqlite3.connect(destino / 'arquivos.db')) as con:
        if con.execute('PRAGMA integrity_check').fetchone()[0] != 'ok':
            raise ValueError('O banco do backup está corrompido.')
        try:
            return con.execute('SELECT COUNT(*) FROM companies').fetchone()[0]
        except sqlite3.Error as e:
            raise ValueError('O backup não tem a estrutura do Saldovera.') from e


def restaurar(eid: str, raw: bytes) -> dict:
    """Chame com o processo do escritório PARADO. Só a pasta deste escritório muda."""
    alvo = pasta_dados(eid)
    alvo.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=alvo.parent) as tmp:
        novo = Path(tmp) / 'dados'
        novo.mkdir()
        empresas = validar(raw, novo)
        anterior = None
        if alvo.exists():
            anterior = alvo.with_name(f'dados_antes_{datetime.now().strftime("%Y%m%d_%H%M%S")}')
            alvo.rename(anterior)
        try:
            shutil.move(str(novo), str(alvo))
        except Exception:
            if anterior and not alvo.exists():
                anterior.rename(alvo)
            raise
    return {'empresas': empresas, 'anterior': anterior.name if anterior else None}
