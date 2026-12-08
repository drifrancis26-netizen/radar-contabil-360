"""Bootstrap com progresso e log: sem acesso a documentos contábeis."""
from __future__ import annotations
import importlib
import importlib.metadata
import os
from pathlib import Path
import subprocess
import sys
import threading
import time

ROOT = Path(__file__).resolve().parent
LOG = ROOT / "instalacao_diagnostico.log"
MODULES = ("fastapi", "uvicorn", "multipart", "pdfplumber", "openpyxl", "pyotp", "segno", "httpx")  # v3.0.220 (M-10): os 8 do requirements.txt

def emit(message: str, log) -> None:
    print(message, flush=True)
    log.write(message + "\n")
    log.flush()

def check() -> tuple[bool, str]:
    try:
        for name in MODULES:
            importlib.import_module(name)
        # Importa a API para detectar erros de carregamento antes de abrir o navegador.
        importlib.import_module("server")
        versions = []
        for distribution in ("fastapi", "uvicorn", "python-multipart", "pdfplumber", "openpyxl", "pyotp", "segno", "httpx"):
            versions.append(f"{distribution}={importlib.metadata.version(distribution)}")
        return True, ", ".join(versions)
    except Exception as error:
        return False, f"{type(error).__name__}: {error}"

def main() -> int:
    with LOG.open("w", encoding="utf-8", errors="replace") as log:
        emit(f"Python: {sys.version.split()[0]}", log)
        emit(f"Executavel do ambiente: {sys.executable}", log)
        ok, message = check()
        if ok:
            emit(f"[OK] Dependencias ja instaladas: {message}", log)
            emit("[OK] Pulando instalacao: nao e preciso acessar a internet.", log)
            return 0
        emit(f"[INFO] Bibliotecas ainda nao prontas: {message}", log)
        # v3.0.72.2: ambiente criado sem pip (pasta nova no OneDrive, venv interrompido): instala o pip antes
        if subprocess.run([sys.executable, "-m", "pip", "--version"], cwd=ROOT, capture_output=True).returncode:
            emit("[INFO] O ambiente nao tem o pip. Instalando o pip (ensurepip)...", log)
            ep = subprocess.run([sys.executable, "-m", "ensurepip", "--upgrade", "--default-pip"], cwd=ROOT, capture_output=True,
                                text=True, errors="replace")
            if ep.returncode:
                emit((ep.stdout or "") + (ep.stderr or ""), log)
                emit("[ERRO] Nao foi possivel instalar o pip neste ambiente. Apague a pasta .venv desta pasta e abra de novo.", log)
                return 1
        cmd = [sys.executable, "-m", "pip", "install", "--disable-pip-version-check", "--no-input", "--progress-bar", "off", "--prefer-binary", "--timeout", "15", "--retries", "1", "-r", str(ROOT / "requirements.txt")]
        emit("[INFO] Iniciando instalacao; o resultado sera registrado neste log.", log)
        try:
            proc = subprocess.Popen(cmd, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace", bufsize=1)
        except OSError as err:
            emit(f"[ERRO] Nao foi possivel executar pip: {err}", log)
            return 1
        def reader():
            assert proc.stdout is not None
            for line in proc.stdout:
                emit(line.rstrip("\r\n"), log)
        thread = threading.Thread(target=reader, daemon=True)
        thread.start()
        started = time.monotonic()
        reminder = 12.0
        try:
            while proc.poll() is None:
                elapsed = time.monotonic() - started
                if elapsed >= reminder:
                    emit(f"[AGUARDE] Instalacao em andamento ha {int(elapsed)} segundos. Nenhum processamento contábil foi iniciado.", log)
                    reminder += 15.0
                if elapsed > 300:
                    emit("[ERRO] Instalacao excedeu cinco minutos. Interrompendo para evitar espera indefinida.", log)
                    proc.terminate()
                    try:
                        proc.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        proc.kill()
                    thread.join(timeout=2)
                    return 1
                time.sleep(0.5)
        except KeyboardInterrupt:
            proc.terminate()
            emit("[INFO] Instalacao interrompida pelo usuario.", log)
            return 130
        thread.join(timeout=5)
        if proc.returncode:
            emit(f"[ERRO] pip encerrou com codigo {proc.returncode}.", log)
            emit("[DICA] Verifique a conexao, proxy e firewall. Envie as ultimas linhas do log.", log)
            return 1
        importlib.invalidate_caches()
        good, diagnostic = check()
        if not good:
            emit(f"[ERRO] Instalou, mas nao conseguiu carregar a aplicacao: {diagnostic}", log)
            return 1
        emit(f"[OK] Dependencias instaladas e API pronta: {diagnostic}", log)
        return 0

if __name__ == "__main__":
    raise SystemExit(main())
