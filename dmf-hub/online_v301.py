"""v3.0.1: Saldovera do escritório acessível pela equipe em https://app.saldovera.com.br, a partir deste computador.

Como funciona: o Saldovera roda aqui no modo com login (usuarios_v210) e um túnel gratuito da Cloudflare
(cloudflared) leva app.saldovera.com.br até ele. Nenhuma porta do roteador é aberta; o HTTPS é da Cloudflare.
Enquanto esta janela estiver aberta (e o computador ligado e na internet), a equipe entra; fechou, o acesso para.

Na primeira vez:
1. baixa o cloudflared (programa oficial da Cloudflare, do GitHub) para a pasta de dados do Saldovera;
2. abre o navegador para você autorizar a conta da Cloudflare no domínio saldovera.com.br (uma vez só);
3. cria o túnel e o endereço app.saldovera.com.br;
4. pede o seu e-mail e uma senha: você vira o administrador. Os colegas são cadastrados por você na tela Usuários.

Os dados continuam os mesmos do Saldovera deste computador. Todos os usuários veem todas as empresas.
"""
from __future__ import annotations

import atexit
import getpass
import json
import os
import re
import socket
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
from pathlib import Path

DOMINIO = 'app.saldovera.com.br'
PORTA = 8501
URL_CLOUDFLARED = 'https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-windows-amd64.exe'

# v3.0.220 (M-10): hash SHA-256 do cloudflared esperado. Se vazio, vale o hash registrado em cloudflared.sha256
# na pasta de dados (trust-on-first-use, escrito no primeiro download) - ou SALDOVERA_CLOUDFLARED_SHA256.
CLOUDFLARED_SHA256 = os.environ.get('SALDOVERA_CLOUDFLARED_SHA256', '').strip().lower()


def _sha256_arquivo(p: Path) -> str:
    import hashlib
    h = hashlib.sha256()
    with p.open('rb') as f:
        for bloco in iter(lambda: f.read(1 << 20), b''):
            h.update(bloco)
    return h.hexdigest()


def pasta() -> Path:
    base = Path(os.environ.get('DMF_DATA_DIR') or Path(os.environ.get('LOCALAPPDATA', Path.home())) / 'Saldovera')
    p = base / 'online'
    p.mkdir(parents=True, exist_ok=True)
    return p


def titulo(t):
    print('\n' + '=' * 60 + f'\n {t}\n' + '=' * 60, flush=True)


def cloudflared() -> Path:
    exe = pasta() / ('cloudflared.exe' if os.name == 'nt' else 'cloudflared')
    sha_arq = pasta() / 'cloudflared.sha256'
    esperado = CLOUDFLARED_SHA256 or (sha_arq.read_text(encoding='utf-8').strip().split()[0].lower() if sha_arq.exists() else '')
    if exe.exists() and exe.stat().st_size > 1_000_000:
        # v3.0.220 (M-10): confere o hash do executável já baixado; hash divergente = não usa, baixa de novo.
        if esperado:
            atual = _sha256_arquivo(exe)
            if atual != esperado:
                print(f'ATENÇÃO: o hash do cloudflared não confere (esperado {esperado[:16]}…, atual {atual[:16]}…). Baixando de novo.')
            else:
                return exe
        else:
            sha_arq.write_text(_sha256_arquivo(exe) + '\n', encoding='utf-8')
            print('Hash do cloudflared registrado em cloudflared.sha256 (primeira verificação).')
            return exe
    titulo('1/4 Baixando o programa do túnel (cloudflared, da Cloudflare)')
    tmp = exe.with_suffix('.baixando')
    with urllib.request.urlopen(URL_CLOUDFLARED, timeout=120) as r, open(tmp, 'wb') as f:
        while True:
            bloco = r.read(1 << 20)
            if not bloco:
                break
            f.write(bloco)
    if esperado and _sha256_arquivo(tmp) != esperado:
        tmp.unlink(missing_ok=True)
        raise SystemExit('O cloudflared baixado não confere com o hash esperado. Download recusado — confira a origem e tente de novo.')
    tmp.replace(exe)
    sha_arq.write_text(_sha256_arquivo(exe) + '\n', encoding='utf-8')
    print(f'Baixado em {exe} (SHA-256 registrado em cloudflared.sha256)')
    return exe


def roda(exe, *args, mostrar=True):
    r = subprocess.run([str(exe), *args], capture_output=True, text=True, encoding='utf-8', errors='replace')
    saida = (r.stdout or '') + (r.stderr or '')
    if mostrar and r.returncode:
        print(saida.strip()[-1500:])
    return r.returncode, saida


def autorizar(exe):
    cert = Path.home() / '.cloudflared' / 'cert.pem'
    if cert.exists():
        return
    titulo('2/4 Autorize a Cloudflare (uma vez só)')
    print('O navegador vai abrir na Cloudflare. Entre na sua conta, clique em saldovera.com.br e depois em "Authorize".')
    print('Volte para esta janela quando aparecer "Success".')
    code, _ = roda(exe, 'tunnel', 'login')
    if code or not cert.exists():
        raise SystemExit('A autorização não foi concluída. Rode este arquivo de novo e autorize saldovera.com.br.')


def tunel(exe) -> Path:
    cred = pasta() / 'tunel.json'
    cfg = pasta() / 'config.yml'
    if cred.exists() and cfg.exists():
        return cfg
    titulo('3/4 Criando o túnel e o endereço ' + DOMINIO)
    nome = 'saldovera-' + re.sub(r'[^a-z0-9-]', '', (os.environ.get('COMPUTERNAME') or socket.gethostname()).lower())[:30]
    code, saida = roda(exe, 'tunnel', 'create', '--credentials-file', str(cred), nome, mostrar=False)
    if code and 'already exists' in saida.lower():
        # túnel antigo com este nome (de outra instalação): sem o arquivo de credencial ele não serve; recria
        roda(exe, 'tunnel', 'cleanup', nome, mostrar=False)
        roda(exe, 'tunnel', 'delete', '-f', nome, mostrar=False)
        code, saida = roda(exe, 'tunnel', 'create', '--credentials-file', str(cred), nome, mostrar=False)
    if code or not cred.exists():
        print(saida.strip()[-1500:])
        raise SystemExit('Não foi possível criar o túnel na Cloudflare.')
    tid = json.loads(cred.read_text(encoding='utf-8'))['TunnelID']
    code, saida = roda(exe, 'tunnel', 'route', 'dns', '--overwrite-dns', tid, DOMINIO, mostrar=False)
    if code:
        print(saida.strip()[-1500:])
        raise SystemExit(f'O túnel foi criado, mas o endereço {DOMINIO} não. Confira na Cloudflare (DNS) se já existe '
                         f'um registro "app" e apague-o; depois rode este arquivo de novo.')
    cfg.write_text(
        f"tunnel: {tid}\ncredentials-file: '{cred}'\nno-autoupdate: true\n"
        f'ingress:\n  - hostname: {DOMINIO}\n    service: http://127.0.0.1:{PORTA}\n'
        f'    originRequest:\n      httpHostHeader: {DOMINIO}\n  - service: http_status:404\n', encoding='utf-8')
    print(f'Túnel {nome} criado e ligado a {DOMINIO}.')
    return cfg


def administrador():
    import hub_api
    import usuarios_v210 as SV
    with hub_api._db() as db:
        SV._schema(db)
        n = db.execute("SELECT COUNT(*) FROM usuarios_v210 WHERE papel='admin' AND ativo=1").fetchone()[0]
        if n:
            return
        titulo('4/4 Seu acesso de administrador')
        print('Você é quem cadastra os colegas depois, na tela Usuários. A senha não aparece enquanto digita.')
        while True:
            email = input('Seu e-mail: ').strip()
            nome = input('Seu nome: ').strip()
            s1 = getpass.getpass(f'Senha (mínimo {SV.MIN_SENHA} caracteres): ')
            if s1 != getpass.getpass('Repita a senha: '):
                print('As senhas não conferem. De novo.\n')
                continue
            try:
                SV.criar_usuario(db, email, nome, s1, 'admin')
                print(f'Administrador {email} criado.')
                return
            except ValueError as e:
                print(f'{e} De novo.\n')


def porta_livre():
    with socket.socket() as s:
        s.settimeout(0.6)
        if s.connect_ex(('127.0.0.1', PORTA)) == 0:
            raise SystemExit('A porta 8501 está ocupada: feche a janela do Saldovera comum (ABRIR_SALDOVERA) e rode este arquivo de novo.')


def conferir_publico():
    for _ in range(40):
        try:
            with urllib.request.urlopen(f'https://{DOMINIO}/api/health', timeout=5) as r:
                if r.status == 200:
                    print(f'\n[OK] A equipe já entra em https://{DOMINIO}', flush=True)
                    return
        except Exception:
            pass
        time.sleep(3)
    print(f'\n[AVISO] https://{DOMINIO} ainda não respondeu daqui. Na primeira vez o endereço pode levar alguns minutos para '
          f'funcionar. Veja {pasta() / "tunel.log"} se continuar.', flush=True)


def main():
    os.environ['SALDOVERA_MODO'] = 'servidor'
    os.environ['SALDOVERA_HOSTS'] = f'{DOMINIO},localhost,127.0.0.1'
    porta_livre()
    exe = cloudflared()
    autorizar(exe)
    cfg = tunel(exe)
    administrador()
    titulo('Saldovera online')
    log = open(pasta() / 'tunel.log', 'ab')
    proc = subprocess.Popen([str(exe), 'tunnel', '--config', str(cfg), 'run'], stdout=log, stderr=log,
                            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    atexit.register(lambda: proc.poll() is None and proc.terminate())
    print(f'Equipe: https://{DOMINIO}   ·   Neste computador: http://localhost:{PORTA}')
    print('Cada pessoa entra com o próprio e-mail e senha. Cadastre os colegas em Usuários (menu da sua conta).')
    print('Mantenha esta janela aberta e o computador ligado enquanto a equipe usa. Fechou, o acesso para.', flush=True)
    threading.Thread(target=conferir_publico, daemon=True).start()
    if not os.environ.get('SALDOVERA_SEM_NAVEGADOR'):        # v3.0.72.6: o vigia reabre sem abrir outra aba
        threading.Timer(3, lambda: webbrowser.open(f'http://localhost:{PORTA}/entrar')).start()
    import uvicorn
    try:
        uvicorn.run('server:app', host='127.0.0.1', port=PORTA, log_level='warning', access_log=False)
    finally:
        if proc.poll() is None:
            proc.terminate()


if __name__ == '__main__':
    try:
        main()
    except KeyboardInterrupt:
        pass
