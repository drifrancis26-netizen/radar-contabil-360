"""v3.0.87 — Backup completo e diário do Saldovera (banco + arquivos originais), feito pelo vigia.

Por que existe: as cópias diárias antigas (copias_diarias/) guardam só o banco e ficam na mesma pasta dos dados.
Este backup guarda TUDO o que é preciso para reconstruir o escritório (o banco, os originais importados, planos,
layouts ensinados, configurações), num .zip verificado, fora da pasta de dados, com histórico:
  - 7 cópias diárias, 5 semanais (domingo) e 12 mensais (dia 1);
  - uma segunda cópia em cada pasta listada em DESTINOS.txt (pendrive, outro disco, rede, pasta sincronizada);
  - o zip é reaberto e conferido (hash de cada arquivo e PRAGMA integrity_check do banco) antes de contar como feito.

Formato igual ao de backup_v1.create_backup (arquivos.db + arquivos relativos + manifest.json com SHA-256), então
`python backup_v1.py <zip> --servidor-fechado` restaura qualquer um deles.

Ficam FORA do backup, de propósito: a credencial do túnel (online/), a chave da IA (ia/chave), as cópias e exclusões
antigas (que já são backups) e arquivos temporários. Só usa a biblioteca padrão do Python (o vigia roda sem extras).
Nada aqui altera o banco nem os lançamentos: o banco é lido pela API de backup do SQLite, com o sistema em uso.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import sqlite3
import tempfile
import zipfile
from contextlib import closing
from datetime import date, datetime
from pathlib import Path

FORA_PASTAS = {'copias_diarias', 'exclusoes', 'online', 'backups_completos'}
FORA_ARQUIVOS = {'arquivos.db', 'arquivos.db-wal', 'arquivos.db-shm', 'ia/chave'}
FORA_SUFIXOS = ('.tmp', '.lock')
MANTER = {'diario': 7, 'semanal': 5, 'mensal': 12}
MANTER_EXTRA = 7


def pasta_dados() -> Path:
    if os.environ.get('DMF_DATA_DIR'):
        return Path(os.environ['DMF_DATA_DIR'])
    base = Path(os.environ.get('LOCALAPPDATA') or (Path.home() / '.local' / 'share'))
    for nome in ('DMF_Contabil_Hub_Avaliacao', 'Saldovera', 'DMF_Contabil_Hub'):
        if (base / nome / 'arquivos.db').exists():
            return base / nome
    return base / 'Saldovera'


def pasta_backups(raiz_programa: Path) -> Path:
    """C:\\SALDOVERA\\backups quando o programa está em C:\\SALDOVERA\\Saldovera_ATUAL\\<versão>; senão, ao lado do programa."""
    base = raiz_programa.parent
    if base.name.lower() == 'saldovera_atual':
        base = base.parent
    return base / 'backups'


def _sha(p: Path) -> str:
    h = hashlib.sha256()
    with p.open('rb') as f:
        for bloco in iter(lambda: f.read(1 << 20), b''):
            h.update(bloco)
    return h.hexdigest()


def _arquivos(dados: Path):
    for p in sorted(dados.rglob('*')):
        if not p.is_file():
            continue
        rel = p.relative_to(dados).as_posix()
        if rel.split('/', 1)[0] in FORA_PASTAS or rel in FORA_ARQUIVOS or rel.endswith(FORA_SUFIXOS):
            continue
        yield rel, p


def _tipo(hoje: date) -> str:
    return 'mensal' if hoje.day == 1 else 'semanal' if hoje.weekday() == 6 else 'diario'


def conferir(zip_path: Path) -> dict:
    """Reabre o zip, confere o hash de cada arquivo e a integridade do banco. Levanta erro se algo não bater."""
    with zipfile.ZipFile(zip_path) as z:
        manifest = json.loads(z.read('manifest.json'))
        if 'arquivos.db' not in manifest:
            raise ValueError('backup sem o banco')
        for nome, digest in manifest.items():
            h = hashlib.sha256()
            with z.open(nome) as f:
                for bloco in iter(lambda: f.read(1 << 20), b''):
                    h.update(bloco)
            if h.hexdigest() != digest:
                raise ValueError(f'hash diferente em {nome}')
        with tempfile.TemporaryDirectory() as d:
            db = Path(d) / 'arquivos.db'
            with z.open('arquivos.db') as src, db.open('wb') as dst:
                shutil.copyfileobj(src, dst)
            with closing(sqlite3.connect(db)) as c:
                ok = c.execute('PRAGMA integrity_check').fetchone()[0]
                if ok != 'ok':
                    raise ValueError(f'banco com problema: {ok}')
                empresas = c.execute("SELECT count(*) FROM sqlite_master WHERE name='companies'").fetchone()[0] and \
                    c.execute('SELECT count(*) FROM companies').fetchone()[0]
    return {'arquivos': len(manifest), 'empresas': int(empresas or 0)}


def fazer(dados: Path, destino: Path, agora: datetime | None = None) -> dict:
    """Cria o backup do dia em `destino`, confere, aplica a retenção e copia para os DESTINOS.txt. Devolve um resumo."""
    agora = agora or datetime.now()
    banco = dados / 'arquivos.db'
    if not banco.exists():
        raise FileNotFoundError(f'banco não encontrado em {dados}')
    destino.mkdir(parents=True, exist_ok=True)
    tipo = _tipo(agora.date())
    nome = f'saldovera_{agora:%Y-%m-%d_%H%M}_{tipo}.zip'
    final = destino / nome
    tmp = destino / (nome + '.tmp')
    manifest = {}
    with tempfile.TemporaryDirectory() as d:
        copia = Path(d) / 'arquivos.db'
        with closing(sqlite3.connect(banco, timeout=30)) as src, closing(sqlite3.connect(copia)) as dst:
            src.backup(dst)                                   # cópia consistente com o sistema em uso
        with zipfile.ZipFile(tmp, 'w', zipfile.ZIP_DEFLATED, compresslevel=6) as z:
            z.write(copia, 'arquivos.db'); manifest['arquivos.db'] = _sha(copia)
            for rel, p in _arquivos(dados):
                try:
                    z.write(p, rel); manifest[rel] = _sha(p)
                except OSError:                               # arquivo em uso ou apagado no meio: fica para amanhã
                    continue
            z.writestr('manifest.json', json.dumps(manifest, ensure_ascii=False))
            z.writestr('LEIA_ME.txt', 'Backup do Saldovera. Para restaurar: feche o Saldovera e rode\n'
                       '  python backup_v1.py <este arquivo>.zip --servidor-fechado\n'
                       'na pasta do programa. A pasta de dados atual é preservada com o sufixo _antes_restauracao.\n')
    resumo = conferir(tmp)
    tmp.replace(final)
    resumo.update(arquivo=str(final), tipo=tipo, tamanho=final.stat().st_size, quando=agora.isoformat(timespec='seconds'))
    resumo['removidos'] = reter(destino)
    resumo['extras'] = copiar_extras(final, destino)
    limpar_temporarios(dados, destino)
    return resumo


def reter(destino: Path) -> list[str]:
    removidos = []
    for tipo, manter in MANTER.items():
        zips = sorted(destino.glob(f'saldovera_*_{tipo}.zip'))
        for velho in zips[:-manter] if len(zips) > manter else []:
            velho.unlink(missing_ok=True); removidos.append(velho.name)
    return removidos


def destinos_extras(destino: Path) -> list[Path]:
    arq = destino / 'DESTINOS.txt'
    if not arq.exists():
        arq.write_text('# Uma pasta por linha para guardar uma SEGUNDA cópia de cada backup (fora deste disco, de preferência).\n'
                       '# Exemplos: E:\\Backup_Saldovera   \\\\servidor\\backups\\saldovera   C:\\Users\\voce\\OneDrive\\Backup_Saldovera\n'
                       '# Linhas que começam com # são ignoradas. Guarda as últimas 7 cópias em cada pasta.\n', encoding='utf-8')
        return []
    out = []
    for linha in arq.read_text(encoding='utf-8', errors='replace').splitlines():
        linha = linha.strip().strip('"')
        if linha and not linha.startswith('#'):
            out.append(Path(linha))
    return out


def copiar_extras(final: Path, destino: Path) -> list[dict]:
    res = []
    for pasta in destinos_extras(destino):
        try:
            pasta.mkdir(parents=True, exist_ok=True)
            alvo = pasta / final.name
            tmp = pasta / (final.name + '.tmp')
            shutil.copyfile(final, tmp); tmp.replace(alvo)
            if _sha(alvo) != _sha(final):
                raise OSError('a cópia ficou diferente do original')
            for velho in sorted(pasta.glob('saldovera_*.zip'))[:-MANTER_EXTRA]:
                velho.unlink(missing_ok=True)
            res.append({'pasta': str(pasta), 'ok': True})
        except Exception as e:                                # pendrive fora, rede caída: o backup principal vale
            res.append({'pasta': str(pasta), 'ok': False, 'erro': str(e)[:200]})
    return res


def limpar_temporarios(dados: Path, destino: Path):
    """Restos de cópias interrompidas (ex.: copias_diarias/arquivos_2026-10-23.tmp) com mais de 1 dia."""
    import time
    for pasta in (dados / 'copias_diarias', destino):
        for p in pasta.glob('*.tmp') if pasta.exists() else []:
            try:
                if time.time() - p.stat().st_mtime > 86400:
                    p.unlink()
            except OSError:
                pass


def ultimo(destino: Path) -> datetime | None:
    zips = sorted(destino.glob('saldovera_*.zip'), key=lambda p: p.stat().st_mtime)
    return datetime.fromtimestamp(zips[-1].stat().st_mtime) if zips else None


def registrar(dados: Path, info: dict):
    """Situação do último backup para o Saldovera mostrar ao administrador (diagnostico/backup.json)."""
    try:
        p = dados / 'diagnostico' / 'backup.json'
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix('.tmp'); tmp.write_text(json.dumps(info, ensure_ascii=False, indent=1), encoding='utf-8'); tmp.replace(p)
    except OSError:
        pass


if __name__ == '__main__':
    import sys
    raiz = Path(__file__).resolve().parent
    destino = Path(sys.argv[1]) if len(sys.argv) > 1 else pasta_backups(raiz)
    r = fazer(pasta_dados(), destino)
    registrar(pasta_dados(), {'ok': True, **r})
    print(json.dumps(r, ensure_ascii=False, indent=1))


# ---------------------------------------------------------------- agendamento dentro do servidor
# O backup roda numa linha de execução do próprio servidor (e não no vigia), para que cada atualização traga a versão
# nova sem precisar reiniciar o vigia. Só lê o banco; nunca bloqueia pedidos da equipe.
BACKUP_HORA = 21
OCIOSO_S = 600


def _deve_rodar(destino: Path, ocioso_s: int, agora: datetime) -> bool:
    ult = ultimo(destino) if destino.exists() else None
    if ult and ult.date() == agora.date():
        return False
    atrasado = ult is None or (agora - ult).total_seconds() > 36 * 3600
    if not (agora.hour >= BACKUP_HORA or agora.hour < 6 or atrasado):
        return False
    return ocioso_s >= OCIOSO_S


def _travar(destino: Path) -> bool:
    """Só um backup por vez (o servidor pode estar abrindo duas vezes durante uma atualização)."""
    import time
    destino.mkdir(parents=True, exist_ok=True)
    trava = destino / '.backup.lock'
    try:
        if trava.exists() and time.time() - trava.stat().st_mtime > 2 * 3600:
            trava.unlink(missing_ok=True)                      # trava esquecida por uma queda
        fd = os.open(trava, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        os.write(fd, str(os.getpid()).encode()); os.close(fd)
        return True
    except FileExistsError:
        return False


def agendar(raiz_programa: Path, ocioso_fn, intervalo_s: int = 600):
    """Liga a verificação a cada 10 minutos. `ocioso_fn()` devolve os segundos sem pedidos da equipe.
    `atualizacao/backup_agora.txt` (na pasta do programa) pede um backup na hora."""
    import threading
    import time

    def laco():
        time.sleep(90)                                         # deixa o servidor terminar de abrir
        while True:
            try:
                destino = pasta_backups(raiz_programa)
                pedido = raiz_programa / 'atualizacao' / 'backup_agora.txt'
                agora = datetime.now()
                if (pedido.exists() or _deve_rodar(destino, int(ocioso_fn()), agora)) and _travar(destino):
                    pedido.unlink(missing_ok=True)
                    dados = pasta_dados()
                    try:
                        r = fazer(dados, destino)
                        registrar(dados, {'ok': True, **r})
                        print(f'[backup] feito: {r["arquivo"]} ({r["tamanho"] / 1048576:.1f} MB, conferido)', flush=True)
                    except Exception as e:
                        registrar(dados, {'ok': False, 'erro': str(e)[:300], 'quando': agora.isoformat(timespec='seconds')})
                        print(f'[backup] FALHOU: {e!r}', flush=True)
                    finally:
                        (destino / '.backup.lock').unlink(missing_ok=True)
            except Exception as e:                             # o laço nunca morre
                print(f'[backup] erro no agendamento: {e!r}', flush=True)
            time.sleep(intervalo_s)

    t = threading.Thread(target=laco, name='backup-diario', daemon=True)
    t.start()
    return t
