"""Consistent SQLite backup and offline restore with validation and rollback copy."""
import io,json,zipfile,sqlite3,tempfile,hashlib,shutil,argparse
from contextlib import closing   # v3.0.1: no Windows arquivo aberto não pode ser apagado/renomeado: fechar sempre
from pathlib import Path
import hub_api

def create_backup():
    hub_api.STORE.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory() as d:
        path=Path(d)/'arquivos.db'
        with hub_api._db() as src,closing(sqlite3.connect(path)) as dst:src.backup(dst)
        output=io.BytesIO();manifest={}
        with zipfile.ZipFile(output,'w',zipfile.ZIP_DEFLATED) as z:
            # v3.0.1: fora do backup: cópias diárias, backups de exclusões anteriores (um dentro do outro) e a pasta
            # do acesso online (programa do túnel e a CREDENCIAL do túnel — não pode sair deste computador num backup)
            fora=('copias_diarias','exclusoes','online')
            for p in [path]+[x for x in hub_api.STORE.rglob('*') if x.is_file() and x.name not in ('arquivos.db','arquivos.db-wal','arquivos.db-shm') and not set(fora)&set(x.relative_to(hub_api.STORE).parts[:1]) and x.relative_to(hub_api.STORE).as_posix()!='ia/chave']:
                name='arquivos.db' if p==path else p.relative_to(hub_api.STORE).as_posix()
                raw=p.read_bytes();manifest[name]=hashlib.sha256(raw).hexdigest();z.writestr(name,raw)
            z.writestr('manifest.json',json.dumps(manifest))
        return output.getvalue()

def copia_diaria(manter=10):
    """Uma cópia do banco por dia, feita ao abrir o Saldovera, em <dados>/copias_diarias.
    Guarda as últimas `manter` (os originais importados já ficam na pasta de dados).
    Nunca impede a aplicação de abrir: qualquer falha só é registrada."""
    from datetime import date
    try:
        if not hub_api.DB.exists():return None
        pasta=hub_api.STORE/'copias_diarias';pasta.mkdir(parents=True,exist_ok=True)
        alvo=pasta/f'arquivos_{date.today().isoformat()}.db'
        if not alvo.exists():
            tmp=alvo.with_suffix('.tmp')
            with closing(sqlite3.connect(hub_api.DB)) as src,closing(sqlite3.connect(tmp)) as dst:src.backup(dst)
            tmp.replace(alvo)
        for velho in sorted(pasta.glob('arquivos_*.db'))[:-manter]:velho.unlink()
        return alvo
    except Exception as e:
        print('[AVISO] cópia diária do banco não foi feita:',e,flush=True);return None

def restore(file,target):
    target=Path(target)
    with tempfile.TemporaryDirectory(dir=target.parent) as temp:
        temp=Path(temp)
        with zipfile.ZipFile(file) as z:
            if sum(x.file_size for x in z.infolist())>1024**3:raise ValueError('Backup acima de 1 GB')
            manifest=json.loads(z.read('manifest.json'))
            if 'arquivos.db' not in manifest:raise ValueError('Banco ausente')
            for name,digest in manifest.items():
                p=Path(name)
                if p.is_absolute() or '..' in p.parts or '\\' in name or ':' in name:raise ValueError('Caminho inseguro')
                raw=z.read(name)
                if hashlib.sha256(raw).hexdigest()!=digest:raise ValueError('Hash inválido: '+name)
                dst=temp/p;dst.parent.mkdir(parents=True,exist_ok=True);dst.write_bytes(raw)
        with closing(sqlite3.connect(temp/'arquivos.db')) as db:
            if db.execute('PRAGMA integrity_check').fetchone()[0]!='ok':raise ValueError('SQLite corrompido')
            db.execute('SELECT company_id FROM companies LIMIT 1')
        previous=target.with_name(target.name+'_antes_restauracao')
        if previous.exists():raise ValueError('Backup anterior já existe; preserve/renomeie antes de restaurar')
        if target.exists():target.rename(previous)
        try:shutil.copytree(temp,target)
        except Exception:
            if target.exists():shutil.rmtree(target)
            if previous.exists():previous.rename(target)
            raise

if __name__=='__main__':
    p=argparse.ArgumentParser(description='Feche o servidor antes de restaurar. A pasta anterior é preservada.');p.add_argument('file');p.add_argument('--servidor-fechado',action='store_true');a=p.parse_args()
    if not a.servidor_fechado:p.error('Confirme --servidor-fechado após encerrar o Hub')
    restore(a.file,hub_api.STORE);print('Backup restaurado; pasta anterior preservada.')
