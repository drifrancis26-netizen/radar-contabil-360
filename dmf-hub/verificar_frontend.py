"""DMF Hub: verifica e instala localmente React 18.3.1 com hash exato.

Apenas bibliotecas publicas. Nunca envia dados, relatorios ou mapeamentos.
Depois da primeira instalacao, funciona offline.
"""
from __future__ import annotations
import hashlib
import os
from pathlib import Path
import sys
import tempfile
import urllib.error
import urllib.request

ROOT = Path(__file__).resolve().parent
ASSETS = ROOT / "assets"
VERSION = "18.3.1"
# Git blob SHA-1 dos arquivos UMD do repositorio publico cdnjs/cdnjs,
# versao imutavel 18.3.1, recuperados e auditados separadamente.
VENDORS = (
    ("react.production.min.js", "react", "9f467cace439d574903ae9d7aa6ef1068552c2f6"),
    ("react-dom.production.min.js", "react-dom", "fb4e099c05623afac0779278631c0712676e2b65"),
)

def git_blob_sha(payload: bytes) -> str:
    return hashlib.sha1(b"blob " + str(len(payload)).encode("ascii") + b"\0" + payload).hexdigest()

def _urls(package: str, filename: str) -> tuple[str, ...]:
    path = f"{package}/{VERSION}/umd/{filename}"
    return (
        f"https://cdnjs.cloudflare.com/ajax/libs/{path}",
        f"https://raw.githubusercontent.com/cdnjs/cdnjs/master/ajax/libs/{path}",
        f"https://cdn.jsdelivr.net/npm/{package}@{VERSION}/umd/{filename}",
    )

def ensure_assets(*, download: bool = True, printer=print, fetcher=None, asset_dir: Path | None = None) -> bool:
    dest=asset_dir or ASSETS
    dest.mkdir(parents=True,exist_ok=True)
    fetcher=fetcher or urllib.request.urlopen
    for filename, package, checksum in VENDORS:
        path=dest/filename
        if path.is_file() and git_blob_sha(path.read_bytes())==checksum:
            printer(f"[OK] {package} {VERSION} local e integro.",flush=True)
            continue
        if not download:
            printer(f"[ERRO] {filename} ausente ou versao incorreta.",flush=True)
            return False
        if path.exists():
            printer(f"[AVISO] Substituindo {filename}: versao incorreta ou hash invalido.",flush=True)
        printer(f"[INFO] Instalando {package} {VERSION} para uso local (sem dados contabeis)...",flush=True)
        success=False
        for url in _urls(package,filename):
            host=url.split('/')[2]
            try:
                request=urllib.request.Request(url,headers={'User-Agent':'DMF-Hub/0.4.3 (React-library-installer)'})
                with fetcher(request,timeout=18) as response:
                    blob=response.read(750000)
                if git_blob_sha(blob)!=checksum:
                    printer(f"[AVISO] Integridade nao confirmada em {host}; tentando outra fonte.",flush=True)
                    continue
                fd, tmp=tempfile.mkstemp(prefix="dmf_react_",dir=dest)
                try:
                    with os.fdopen(fd,'wb') as out:out.write(blob)
                    os.replace(tmp,path)
                finally:
                    if os.path.exists(tmp):os.unlink(tmp)
                printer(f"[OK] {filename}: versao {VERSION}, integridade verificada.",flush=True)
                success=True
                break
            except (OSError,TimeoutError,urllib.error.URLError,ValueError) as ex:
                printer(f"[AVISO] {host}: {type(ex).__name__}: {str(ex)[:160]}",flush=True)
        if not success:
            printer("[ERRO] Nao foi possivel obter biblioteca React autenticada.",flush=True)
            printer("[SOLUCAO] Verifique internet/proxy/firewall e execute iniciar_windows.bat novamente.",flush=True)
            printer("[INFO] Dados do usuario nao foram alterados ou enviados.",flush=True)
            return False
    return True

if __name__=='__main__':
    raise SystemExit(0 if ensure_assets() else 1)
