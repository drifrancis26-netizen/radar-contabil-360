"""v3.0.220 — Vigia do Saldovera online: mantém o servidor no ar e aplica atualizações sozinho.

Uso: ABRIR_SALDOVERA_ONLINE.bat (roda este arquivo com o Python do .venv).

- Abre o Saldovera online (online_v301.py: túnel + servidor) e o reabre se ele cair.
- Atualização: coloque um Saldovera_ATUAL.zip na pasta `atualizacao` desta instalação. O vigia confere o zip, espera o
  sistema ficar sem uso (ninguém fazendo nada por 2 minutos; no máximo 20 minutos de espera), fecha o servidor, guarda
  a versão atual em `_anterior` (e a anterior em `_anterior2`), copia a nova por cima (o .venv e os DADOS não são tocados: os dados ficam no AppData),
  confere as bibliotecas, reabre e testa. Se a versão nova não responder, volta sozinho para a anterior.
- v3.0.220: a versão no ar tem UMA fonte só — `versao.txt` na raiz, escrito pelo vigia depois de confirmar /api/health.
  O vigia só aplica pacote com versão maior que a atual (salvo `permitir_downgrade.txt` na pasta atualizacao) e registra
  o SHA-256 do pacote aplicado em status.json e no vigia.log. Arquivos órfãos da versão anterior são removidos.
- `atualizacao/reiniciar.txt`: reinicia o servidor (sem atualizar). `atualizacao/status.json`: situação atual.
- Tudo fica registrado em `atualizacao/vigia.log` (rotacionado aos 512 KB).
Nada aqui mexe no banco de dados nem em lançamentos.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
import zipfile
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import continuidade_v3185 as C  # noqa: E402  (v3.0.185)

RAIZ = Path(__file__).resolve().parent
PASTA = RAIZ / 'atualizacao'
APLICADOS = PASTA / 'aplicados'
LOG = PASTA / 'vigia.log'
LOG_MAX_BYTES = 512 * 1024          # v3.0.220: rotaciona como guarda.log
STATUS = PASTA / 'status.json'
VERSAO_ARQ = RAIZ / 'versao.txt'    # v3.0.220: fonte única da versão no ar
SAUDE = 'http://127.0.0.1:8501/api/health'
FORA = {'.venv', '_anterior', '_anterior2', 'atualizacao', '__pycache__'}
OCIOSO_S = 120          # sem uso há 2 minutos
ESPERA_MAX_S = 20 * 60  # ou depois de 20 minutos esperando
PY = sys.executable
REINICIAR = 99
_STATUS_LOCK = threading.Lock()
try:
    _MEU_CODIGO = Path(__file__).read_bytes()      # para saber se uma atualização trouxe um vigia novo
except OSError:
    _MEU_CODIGO = b''


def log(msg):
    linha = f'{datetime.now():%Y-%m-%d %H:%M:%S} {msg}'
    print(linha, flush=True)
    try:
        if LOG.exists() and LOG.stat().st_size > LOG_MAX_BYTES:   # v3.0.220: rotação aos 512 KB
            shutil.move(str(LOG), str(LOG.with_suffix('.log.1')))
    except OSError:
        pass
    try:
        with LOG.open('a', encoding='utf-8') as f:
            f.write(linha + '\n')
    except OSError:
        pass


def _chave_versao(v):
    try:
        return tuple(int(x) for x in str(v).split('.'))
    except ValueError:
        return ()


def ler_versao_registrada():
    """v3.0.220: a versão no ar, pela fonte única (versao.txt). '' se ainda não registrada."""
    try:
        v = VERSAO_ARQ.read_text(encoding='utf-8').strip()
        return v if _chave_versao(v) else ''
    except OSError:
        return ''


def registrar_versao(versao, hash_zip=None):
    """v3.0.220: escreve versao.txt de forma atômica (tmp + replace), só depois de confirmar /api/health."""
    tmp = VERSAO_ARQ.with_suffix('.tmp')
    tmp.write_text(str(versao).strip() + '\n', encoding='utf-8')
    tmp.replace(VERSAO_ARQ)
    if hash_zip:
        status(hash_zip=hash_zip)


def versao_atual():
    """v3.0.220: versao.txt primeiro; sem ele, o maior marcador ATUALIZACAO_* (legado, pré-220)."""
    v = ler_versao_registrada()
    if v:
        return v
    vs = [p.stem.replace('ATUALIZACAO_v', '').replace('_LEIA_PRIMEIRO', '').replace('_', '.')
          for p in RAIZ.glob('ATUALIZACAO_v*_LEIA_PRIMEIRO.txt')]
    try:
        return max(vs, key=_chave_versao) if vs else ''
    except Exception:
        return ''


def reconciliar_versao():
    """v3.0.221 (M-1, correção): autocura do versao.txt. Na aplicação da v3.0.220 o vigia em execução era o
    da v3.0.219 — sem registrar_versao() — e o vigia novo só escreve versao.txt durante uma atualização
    futura; por isso versao.txt nunca foi criado na instalação viva. Se ele falta, deriva a versão do maior
    marcador ATUALIZACAO_* presente (o que o servidor já usava como fallback) e registra. Não sobrescreve
    um versao.txt existente."""
    if ler_versao_registrada():
        return
    v = versao_atual()
    if not v:
        return
    try:
        registrar_versao(v)
        log(f'versao.txt não existia: registrado {v} a partir do marcador ATUALIZACAO_* (autocura v3.0.221).')
    except OSError as e:
        log(f'Não consegui criar versao.txt ({e}); a versão continua sendo lida pelos marcadores antigos.')


def status(**kw):
    # v3.0.220: atualizado_em só muda quando há fato novo (versão, situação, erro...); o pulso de 30 s vai em
    # ultimo_pulso, para não virar "última atualização". Leitura-escrita sob trava (um vigia só, mas o servidor
    # também pode ler o arquivo ao mesmo tempo).
    with _STATUS_LOCK:
        try:
            atual = json.loads(STATUS.read_text(encoding='utf-8')) if STATUS.exists() else {}
        except Exception:
            atual = {}
        agora = datetime.now().isoformat(timespec='seconds')
        if kw:
            atual.update(kw, atualizado_em=agora)
        atual['ultimo_pulso'] = agora
        atual['pulso'] = agora          # v3.0.185: a guarda e o registro de quedas usam o pulso
        try:
            tmp = STATUS.with_suffix('.tmp')
            tmp.write_text(json.dumps(atual, ensure_ascii=False, indent=1), encoding='utf-8')
            tmp.replace(STATUS)
        except OSError:
            pass


def saude(timeout=4):
    try:
        with urllib.request.urlopen(SAUDE, timeout=timeout) as r:
            return json.loads(r.read().decode('utf-8'))
    except Exception:
        return None


def matar(proc):
    """Fecha o servidor E o túnel (processos filhos) — no Windows, terminate() deixaria o cloudflared órfão."""
    if not proc or proc.poll() is not None:
        return
    if os.name == 'nt':
        subprocess.run(['taskkill', '/PID', str(proc.pid), '/T', '/F'], capture_output=True)
    else:
        proc.terminate()
    try:
        proc.wait(timeout=20)
    except subprocess.TimeoutExpired:
        proc.kill()
    for _ in range(30):                      # espera a porta 8501 liberar
        if saude(1) is None:
            return
        time.sleep(1)


def abrir():
    log('Abrindo o Saldovera online...')
    env = dict(os.environ, SALDOVERA_VIGIA='1')
    if abrir.vezes:
        env['SALDOVERA_SEM_NAVEGADOR'] = '1'
    abrir.vezes += 1
    proc = subprocess.Popen([PY, '-u', str(RAIZ / 'online_v301.py')], cwd=RAIZ, env=env)
    for _ in range(90):
        if proc.poll() is not None:
            break
        h = saude(2)
        if h:
            log(f'Saldovera no ar (versão {h.get("versao") or "?"}).')
            status(situacao='no_ar', versao=h.get('versao'), pid=proc.pid)
            return proc
        time.sleep(2)
    log('O Saldovera não respondeu depois de abrir.')
    return proc


abrir.vezes = 0


def versao_do_zip(nomes):
    for n in nomes:
        b = n.rsplit('/', 1)[-1]
        if b.startswith('ATUALIZACAO_v') and b.endswith('_LEIA_PRIMEIRO.txt'):
            return b[len('ATUALIZACAO_v'):-len('_LEIA_PRIMEIRO.txt')].replace('_', '.')
    return '?'


def _sha256_arquivo(z: Path):
    h = hashlib.sha256()
    with z.open('rb') as f:
        for bloco in iter(lambda: f.read(1 << 20), b''):
            h.update(bloco)
    return h.hexdigest()


def conferir_zip(z: Path, versao_atual_str=''):
    """v3.0.220: só aceita um pacote do Saldovera inteiro (server.py dentro, sem caminhos perigosos), com versão
    MAIOR que a atual e, quando houver arquivo .sha256 ao lado do zip, com o hash conferido. Devolve (versao, sha256).
    Pacote sem .sha256 ainda é aceito em modo de transição (com aviso no log); pacote com hash divergente é
    recusado. Downgrade (versão <= atual) só com atualizacao/permitir_downgrade.txt na pasta."""
    sha = _sha256_arquivo(z)
    with zipfile.ZipFile(z) as f:
        nomes = f.namelist()
        if any(n.startswith('/') or '..' in Path(n).parts or ':' in n for n in nomes):
            raise ValueError('zip com caminho inseguro')
        if not any(n.endswith('server.py') for n in nomes):
            raise ValueError('o zip não tem o Saldovera (server.py)')
        if sum(i.file_size for i in f.infolist()) > 500 * 1024 * 1024:
            raise ValueError('zip acima de 500 MB')
        versao = versao_do_zip(nomes)
        # v3.0.220: o hash é publicado AO LADO do zip (<nome>.sha256) — um SHA256.txt dentro do zip não pode
        # conter o hash do próprio zip. Sem sidecar, aceita em modo de transição (com aviso no log).
        esperado = None
        lado = z.with_suffix('.zip.sha256')
        if lado.exists():
            try:
                esperado = lado.read_text(encoding='utf-8').strip().split()[0].lower()
            except OSError:
                esperado = None
        if esperado:
            if esperado != sha:
                raise ValueError('SHA-256 do pacote não confere com o publicado no arquivo .sha256 ao lado do zip')
        else:
            log(f'Pacote {z.name} sem arquivo .sha256 ao lado (modo de transição v3.0.220): hash calculado {sha[:16]}…')
        if versao_atual_str and versao != '?' and _chave_versao(versao) and _chave_versao(versao_atual_str):
            if _chave_versao(versao) <= _chave_versao(versao_atual_str) and not (PASTA / 'permitir_downgrade.txt').exists():
                raise ValueError(f'versão {versao} não é maior que a atual {versao_atual_str}: downgrade recusado '
                                 f'(para permitir, crie atualizacao/permitir_downgrade.txt)')
        return versao, sha


def copiar(src: Path, dst: Path):
    for p in src.rglob('*'):
        rel = p.relative_to(src)
        if rel.parts and rel.parts[0] in FORA or '__pycache__' in rel.parts:
            continue
        alvo = dst / rel
        if p.is_dir():
            alvo.mkdir(parents=True, exist_ok=True)
        else:
            alvo.parent.mkdir(parents=True, exist_ok=True)
            try:                    # igual não é copiado: o .bat em execução não pode mudar debaixo do cmd
                if alvo.exists() and alvo.stat().st_size == p.stat().st_size and alvo.read_bytes() == p.read_bytes():
                    continue
            except OSError:
                pass
            shutil.copy2(p, alvo)


def remover_orfaos(nova: Path, raiz: Path):
    """v3.0.220: apaga da instalação os arquivos que a versão nova não traz mais (ex.: marcador ATUALIZACAO_v3_0_218
    esquecido, que contaminava a leitura da versão). Nunca toca em .venv, _anterior(_2), atualizacao, versao.txt
    nem em __pycache__."""
    manter = {p.relative_to(nova) for p in nova.rglob('*') if p.relative_to(nova).parts[0] not in FORA}
    removidos = []
    for p in sorted(raiz.rglob('*'), reverse=True):
        rel = p.relative_to(raiz)
        if not rel.parts or rel.parts[0] in FORA or '__pycache__' in rel.parts or rel == Path('versao.txt'):
            continue
        if rel not in manter:
            try:
                if p.is_dir():
                    p.rmdir()
                else:
                    p.unlink(); removidos.append(str(rel))
            except OSError:
                pass
    if removidos:
        log(f'Arquivos órfãos da versão anterior removidos ({len(removidos)}): {", ".join(removidos[:10])}'
            f'{"…" if len(removidos) > 10 else ""}')


AGORA = PASTA / 'atualizar_agora.txt'   # v3.0.96: o administrador pediu "Atualizar agora" na tela Usuários


def _pedido_agora():
    if not AGORA.exists():
        return ''
    try:
        quem = AGORA.read_text(encoding='utf-8').strip()[:120]
    except OSError:
        quem = ''
    AGORA.unlink(missing_ok=True)
    return 'pedido do administrador' + (f' ({quem})' if quem else '')


def esperar_sem_uso():
    inicio = time.time()
    while time.time() - inicio < ESPERA_MAX_S:
        pedido = _pedido_agora()
        if pedido:
            return pedido
        h = saude()
        if h is None or int(h.get('ocioso_s') or 0) >= OCIOSO_S:
            return 'sem uso' if h else 'servidor parado'
        status(situacao='aguardando_sem_uso', ocioso_s=h.get('ocioso_s'))
        for _ in range(5):                 # confere o pedido do administrador a cada 3 s
            if AGORA.exists():
                break
            time.sleep(3)
    return 'tempo máximo de espera'


def atualizar(z: Path, proc, urgente=False, pid=None):
    try:
        versao, sha = conferir_zip(z, versao_atual())
    except Exception as e:
        log(f'Zip recusado ({z.name}): {e}')
        destino = APLICADOS / f'RECUSADO_{datetime.now():%Y%m%d_%H%M%S}_{z.name}'
        shutil.move(str(z), destino)
        status(situacao='zip_recusado', erro=str(e))
        if pid:
            fila(pid, status='falhou', nota=f'Pacote recusado pelo vigia: {e}')
        return proc
    log(f'Atualização encontrada: versão {versao} (SHA-256 {sha[:16]}…).' + ('' if urgente else ' Esperando o sistema ficar sem uso...'))
    status(situacao='aguardando_sem_uso', para=versao, aguardando_desde=datetime.now().isoformat(timespec='seconds'), hash_zip=sha)
    motivo = 'aprovado' if urgente else esperar_sem_uso()
    log(f'Atualizando agora ({motivo}).')
    status(situacao='atualizando', para=versao, hash_zip=sha)
    with tempfile.TemporaryDirectory() as tmp:
        with zipfile.ZipFile(z) as f:
            f.extractall(tmp)
        srv = sorted(Path(tmp).rglob('server.py'), key=lambda p: len(str(p)))[0]
        nova = srv.parent
        matar(proc)
        ant = RAIZ / '_anterior'
        ant2 = RAIZ / '_anterior2'      # v3.0.220: duas gerações de rollback
        if ant2.exists():
            shutil.rmtree(ant2, ignore_errors=True)
        if ant.exists():
            shutil.move(str(ant), str(ant2))
        ant.mkdir()
        copiar(RAIZ, ant)
        try:
            copiar(nova, RAIZ)
            remover_orfaos(nova, RAIZ)
        except Exception as e:
            log(f'Falha ao copiar a versão nova ({e}); voltando a anterior.')
            copiar(ant, RAIZ)
            return abrir()
    r = subprocess.run([PY, '-u', str(RAIZ / 'verificar_dependencias.py')], cwd=RAIZ)
    if r.returncode:
        log('As bibliotecas da versão nova não ficaram prontas; voltando a anterior.')
        copiar(RAIZ / '_anterior', RAIZ)
        status(situacao='no_ar', erro='atualização desfeita: bibliotecas', versao_recusada=versao)
        if pid:
            fila(pid, status='falhou', nota='As bibliotecas da versão nova não ficaram prontas; voltou a anterior.')
        shutil.move(str(z), APLICADOS / f'DESFEITO_{datetime.now():%Y%m%d_%H%M%S}_{z.name}')
        return abrir()
    proc = abrir()
    if saude() is None:
        log('A versão nova não respondeu; voltando a anterior.')
        matar(proc)
        copiar(RAIZ / '_anterior', RAIZ)
        shutil.move(str(z), APLICADOS / f'DESFEITO_{datetime.now():%Y%m%d_%H%M%S}_{z.name}')
        status(situacao='no_ar', erro='atualização desfeita: não respondeu', versao_recusada=versao)
        if pid:
            fila(pid, status='falhou', nota='A versão nova não respondeu; voltou a anterior.')
        return abrir()
    h = saude() or {}
    # v3.0.221: a versão no ar é a DO PACOTE (nome do zip), não a que o servidor responde. Na v3.0.220 o vigia
    # confiava em /api/health, mas o servidor lia versao.txt uma só vez, na importação — antes de o vigia
    # escrever o arquivo novo. Resultado: o vigia registrava a versão velha (3.0.219) e o log dizia
    # "Atualizado para 3.0.219" com os arquivos da 3.0.220 no ar. O pacote também traz versao.txt na raiz,
    # então o servidor já sobe respondendo a versão certa; aqui só se confere e se registra.
    versao_no_ar = versao
    versao_respondida = (h.get('versao') or '').strip()
    if versao_respondida and versao_respondida != versao:
        log(f'ATENÇÃO: o pacote era {versao}, mas o servidor responde como {versao_respondida}; '
            f'versao.txt registra {versao} (a do pacote) e o servidor será reiniciado na próxima abertura.')
    try:
        registrar_versao(versao_no_ar, sha)
    except OSError as e:
        log(f'Não consegui registrar versao.txt ({e}); a versão continua sendo lida pelos marcadores antigos.')
    shutil.move(str(z), APLICADOS / f'{datetime.now():%Y%m%d_%H%M%S}_{z.name}')
    log(f'Atualizado para {versao_no_ar} (SHA-256 {sha[:16]}…).')
    if pid:
        fila(pid, status='aplicado', aplicado_em=datetime.now().isoformat(timespec='seconds'), versao=versao_no_ar)
    status(situacao='no_ar', versao=versao_no_ar, ultima_atualizacao=datetime.now().isoformat(timespec='seconds'), erro=None, hash_zip=sha)
    if _MEU_CODIGO and (RAIZ / 'vigia_saldovera.py').read_bytes() != _MEU_CODIGO:
        # v3.0.74.1: a atualização trouxe um vigia novo — fecha o Saldovera e recomeça com ele (cerca de 10 s fora do ar)
        log('O próprio vigia mudou nesta versão: reiniciando o vigia.')
        matar(proc)
        sys.exit(REINICIAR)          # o ABRIR_SALDOVERA_ONLINE.bat abre o vigia de novo (código 99)
    return proc


PENDENTES = PASTA / 'pendentes'
AUTO_MIN = 30          # v3.0.74: sem resposta do administrador em 30 minutos, o vigia aplica sozinho


def fila(pid, **kw):
    """Atualiza o pedido de layout na pasta de dados (o servidor mostra o aviso a quem importou)."""
    dados = os.environ.get('DMF_DATA_DIR')
    if not dados:
        return
    p = Path(dados) / 'diagnostico' / 'fila_layouts' / f'{pid}.json'
    try:
        d = json.loads(p.read_text(encoding='utf-8')) if p.exists() else {'id': pid}
        d.update(kw)
        tmp = p.with_suffix('.tmp'); tmp.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding='utf-8'); tmp.replace(p)
    except Exception as e:
        log(f'Não consegui atualizar o pedido {pid}: {e!r}')


def pendentes(proc):
    """Pacote de layout novo esperando o administrador: aprovado → instala já; recusado → arquiva; 30 min sem resposta →
    instala sozinho. Devolve o processo (novo, se instalou) ou None se não havia nada a fazer."""
    PENDENTES.mkdir(exist_ok=True)
    for z in sorted(PENDENTES.glob('*.zip'), key=lambda p: p.stat().st_mtime):
        pid = z.stem
        aprov, recus = PENDENTES / f'{pid}.aprovado', PENDENTES / f'{pid}.recusado'
        if recus.exists():
            log(f'Pedido {pid} recusado pelo administrador ({recus.read_text(encoding="utf-8")[:120]}).')
            shutil.move(str(z), APLICADOS / f'RECUSADO_{datetime.now():%Y%m%d_%H%M%S}_{pid}.zip')
            for x in (recus, PENDENTES / f'{pid}.json'):
                x.unlink(missing_ok=True)
            continue
        idade = (time.time() - z.stat().st_mtime) / 60
        if not aprov.exists() and idade < AUTO_MIN:
            continue
        if aprov.exists():
            log(f'Pedido {pid} aprovado por {aprov.read_text(encoding="utf-8")[:80]}: instalando agora.')
        else:
            log(f'Pedido {pid} sem resposta em {AUTO_MIN} minutos: instalando sozinho.')
            fila(pid, status='aprovado', aprovado_em=datetime.now().isoformat(timespec='seconds'), nota='Aprovado automaticamente (30 min sem resposta).')
        for x in (aprov, PENDENTES / f'{pid}.json'):
            x.unlink(missing_ok=True)
        return atualizar(z, proc, urgente=True, pid=pid)
    return None


def so_a_mais_nova(zips):
    """v3.0.180: com vários pacotes na pasta, instala só o de versão mais alta (cada pacote traz o sistema inteiro).
    Os outros vão para aplicados/ como SUBSTITUIDO_, sem reiniciar o Saldovera uma vez por pacote. Um zip ainda sendo
    copiado ou ilegível fica na pasta para a próxima volta."""
    lidos = []
    for z in zips:
        try:
            with zipfile.ZipFile(z) as f:
                v = versao_do_zip(f.namelist())
        except Exception:
            v = None
        if v and v != '?' and _chave_versao(v):
            lidos.append((_chave_versao(v), z.stat().st_mtime, z, v))
    if len(lidos) < 2:
        return zips
    lidos.sort()
    _, _, alvo, va = lidos[-1]
    for _, _, z, v in lidos[:-1]:
        try:
            shutil.move(str(z), APLICADOS / f'SUBSTITUIDO_{datetime.now():%Y%m%d_%H%M%S}_{z.name}')
            log(f'Pacote {z.name} (versão {v}) não será instalado: a versão {va} já está na fila e traz tudo dele.')
        except Exception as e:
            log(f'Não consegui arquivar {z.name}: {e!r}')
    return [alvo]


def main():
    PASTA.mkdir(exist_ok=True)
    APLICADOS.mkdir(exist_ok=True)
    if 'onedrive' in str(RAIZ).lower():
        log('[ATENÇÃO] O Saldovera está dentro do OneDrive: a sincronização deixa o sistema lento para a equipe. '
            'Instale em C:\\Saldovera.')
    trava = C.Trava(PASTA / 'vigia.trava')            # v3.0.185: um vigia só por instalação
    if not trava.pegar() or saude(2):  # v3.0.72.7: já tem um Saldovera aberto (outra janela): não abre outro
        print('O Saldovera online já está aberto em outra janela. Esta pode ser fechada.', flush=True)
        return
    log(f'Vigia iniciado em {RAIZ}. Para atualizar, coloque o Saldovera_ATUAL.zip em {PASTA}.')
    try:                               # v3.0.185: queda desde o último pulso + início automático pela tarefa agendada
        anterior = json.loads(STATUS.read_text(encoding='utf-8')) if STATUS.exists() else {}
    except Exception:
        anterior = {}
    try:
        q = C.queda_ao_abrir(PASTA, anterior, C.inicio_do_computador())
        if q:
            log(f'O Saldovera esteve fora do ar de {q["de"]} até agora ({q["minutos"]} min): {q["motivo"]}.')
    except Exception as e:
        log(f'Não consegui registrar a queda: {e!r}')
    status(situacao='iniciando', dados=os.environ.get('DMF_DATA_DIR', ''))
    C.ligar_se_preciso(RAIZ, log)
    reconciliar_versao()          # v3.0.221: cria versao.txt se a aplicação da v3.0.220 não o deixou
    proc = abrir()
    falhas = 0
    pulso = time.time()
    while True:
        try:
            time.sleep(10)
            if time.time() - pulso >= C.PULSO_S:
                status(); pulso = time.time()
            novo = pendentes(proc)                        # v3.0.74: layout novo aprovado (ou 30 min sem resposta)
            if novo is not None:
                proc = novo
                continue
            zips = sorted(PASTA.glob('*.zip'), key=lambda p: p.stat().st_mtime)
            if len(zips) > 1:
                zips = so_a_mais_nova(zips)          # v3.0.180: vários pacotes na fila: instala só o de versão mais alta
            if not zips and AGORA.exists():
                AGORA.unlink(missing_ok=True)      # pedido de "atualizar agora" sem atualização na fila: não fica guardado
            if zips:
                tam = zips[0].stat().st_size                 # espera a cópia do zip terminar
                time.sleep(5)
                if zips[0].stat().st_size == tam:
                    proc = atualizar(zips[0], proc)
                    continue
            if (PASTA / 'reiniciar.txt').exists():
                (PASTA / 'reiniciar.txt').unlink()
                log('Reinício pedido.')
                matar(proc)
                proc = abrir()
                continue
            if proc.poll() is not None:
                falhas += 1
                log(f'O Saldovera fechou (código {proc.returncode}). Reabrindo ({falhas}ª vez).')
                time.sleep(min(60, 5 * falhas))
                proc = abrir()
            elif falhas and saude():
                falhas = 0
        except KeyboardInterrupt:
            log('Vigia encerrado pelo usuário (Ctrl+C).')
            status(situacao='parado_pelo_usuario')     # v3.0.185: a guarda não reabre até o computador reiniciar
            matar(proc)
            return
        except Exception as e:                                # o vigia nunca cai por um erro só
            log(f'Erro no vigia: {e!r}')
            time.sleep(10)


if __name__ == '__main__':
    main()
