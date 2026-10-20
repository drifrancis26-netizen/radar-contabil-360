"""Inicializador local. Aguarda API pronta antes de abrir o navegador."""
import socket
import sys
import threading
import time
import urllib.request
import webbrowser

PORT = 8501
HOST = "127.0.0.1"
URL = f"http://{HOST}:{PORT}"

def open_when_ready():
    for _ in range(50):
        try:
            with urllib.request.urlopen(f"{URL}/api/health", timeout=0.8) as resp:
                if resp.status == 200:
                    print(f"[OK] API pronta. Abrindo {URL}/workspace", flush=True)
                    webbrowser.open(URL+"/workspace")
                    return
        except Exception:
            pass
        time.sleep(0.5)
    print(f"[AVISO] Nao foi possivel abrir automaticamente. Tente {URL}/workspace no navegador.", flush=True)

def main():
    # O Workspace v1.0 RC1 usa HTML/JS locais. React legado é opcional e não bloqueia a inicialização.
    with socket.socket() as check:
        check.settimeout(0.6)
        if check.connect_ex((HOST, PORT)) == 0:
            print("[ERRO] A porta 8501 ja esta ocupada: uma versao antiga do Hub pode estar aberta.", flush=True)
            print("Feche a janela do aplicativo antigo (Ctrl+C) e execute novamente.", flush=True)
            sys.exit(2)
    print("DMF CONTABIL HUB - Workspace local + Python - Inicializador v1.0 RC1", flush=True)
    print(f"Local: {URL}", flush=True)
    print("Uso exclusivo no computador local. Para encerrar, pressione Ctrl+C.", flush=True)
    threading.Thread(target=open_when_ready, daemon=True).start()
    import uvicorn
    uvicorn.run("server:app", host=HOST, port=PORT, log_level="warning", access_log=False)

if __name__ == "__main__":
    main()
