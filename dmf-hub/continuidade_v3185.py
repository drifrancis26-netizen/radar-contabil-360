"""v3.0.185 — Saldovera no ar sozinho: guarda agendada no Windows, registro de quedas e aviso por e-mail.

Por que existe
  Em 20/11/2026 o Saldovera online saiu do ar (o computador reiniciou ou a janela do vigia foi fechada) e só voltou
  em 23/11, quando alguém abriu o ABRIR_SALDOVERA_ONLINE.bat de novo. Ninguém foi avisado, e não houve backup nos dias
  parados. O atalho na pasta Inicializar (v3.0.72.7) só abria o vigia no logon e não cobria a janela fechada.

O que faz
  - Guarda: uma tarefa agendada do Windows, do próprio usuário (sem senha e sem administrador), roda
    guarda_saldovera.py a cada 5 minutos e no logon, sem abrir janela. Se o Saldovera não responde e o vigia não está
    rodando, abre o ABRIR_SALDOVERA_ONLINE.bat minimizado. Se alguém parou o vigia com Ctrl+C, a guarda respeita até o
    próximo reinício do computador.
  - Trava do vigia: só um vigia por instalação (arquivo atualizacao/vigia.trava). A guarda usa a mesma trava para saber
    se o vigia está vivo.
  - Pulso: o vigia grava "pulso" no status.json a cada 30 s. Ao abrir, se o último pulso ficou velho, registra a queda
    (de quando até quando) em atualizacao/quedas.jsonl.
  - Aviso: o servidor, ao subir, manda um e-mail aos administradores sobre cada queda de 10 minutos ou mais (se o e-mail
    de envio estiver configurado na tela Usuários) e a tela Usuários mostra as últimas quedas e se a guarda está ligada.
  - Para não usar: crie atualizacao/sem_inicio_automatico.txt (ou rode REMOVER_INICIO_AUTOMATICO.bat).

Nada aqui mexe no banco de dados nem em lançamentos. Só biblioteca padrão do Python.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

TAREFA = 'Saldovera online (guarda)'
PULSO_S = 30                 # o vigia grava o pulso a cada 30 s
PULSO_VELHO_S = 180          # sem pulso há 3 minutos: o vigia não está vivo
QUEDA_MIN_S = 180            # queda registrada a partir de 3 minutos
AVISO_MIN_S = 600            # e-mail a partir de 10 minutos fora do ar
SEM_AUTO = 'sem_inicio_automatico.txt'
_FMT = '%Y-%m-%dT%H:%M:%S'


def agora() -> datetime:
    return datetime.now().replace(microsecond=0)


def _dt(t):
    try:
        return datetime.strptime(str(t)[:19], _FMT)
    except (TypeError, ValueError):
        return None


# ------------------------------------------------------------------ trava: um vigia por instalação

class Trava:
    """Trava exclusiva num arquivo, mantida enquanto o processo vive (cai sozinha se o processo morrer)."""

    def __init__(self, arq: Path):
        self.arq, self.f = Path(arq), None

    def pegar(self) -> bool:
        self.arq.parent.mkdir(parents=True, exist_ok=True)
        f = open(self.arq, 'a+')
        try:
            if os.name == 'nt':
                import msvcrt
                f.seek(0)
                msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            f.close()
            return False
        self.f = f
        return True

    def soltar(self):
        if not self.f:
            return
        try:
            if os.name == 'nt':
                import msvcrt
                self.f.seek(0)
                msvcrt.locking(self.f.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl
                fcntl.flock(self.f.fileno(), fcntl.LOCK_UN)
        except OSError:
            pass
        self.f.close()
        self.f = None


def vigia_vivo(pasta: Path) -> bool:
    """True se outro processo segura a trava do vigia."""
    t = Trava(Path(pasta) / 'vigia.trava')
    if t.pegar():
        t.soltar()
        return False
    return True


# ------------------------------------------------------------------ quedas

def _arq_quedas(pasta: Path) -> Path:
    return Path(pasta) / 'quedas.jsonl'


def registrar_queda(pasta: Path, de: datetime, ate: datetime, motivo: str = '') -> dict | None:
    """Anota um período fora do ar (de = último pulso do vigia, ate = quando voltou). Menos de 3 minutos não conta."""
    if not de or not ate or (ate - de).total_seconds() < QUEDA_MIN_S:
        return None
    q = {'de': de.strftime(_FMT), 'ate': ate.strftime(_FMT), 'minutos': int((ate - de).total_seconds() // 60),
         'motivo': motivo, 'avisado': False}
    arq = _arq_quedas(pasta)
    arq.parent.mkdir(parents=True, exist_ok=True)
    with arq.open('a', encoding='utf-8') as f:
        f.write(json.dumps(q, ensure_ascii=False) + '\n')
    return q


def ler_quedas(pasta: Path) -> list[dict]:
    arq = _arq_quedas(pasta)
    if not arq.exists():
        return []
    out = []
    for linha in arq.read_text(encoding='utf-8', errors='replace').splitlines():
        try:
            out.append(json.loads(linha))
        except ValueError:
            continue
    return out


def _gravar_quedas(pasta: Path, quedas: list[dict]):
    arq = _arq_quedas(pasta)
    tmp = arq.with_suffix('.tmp')
    tmp.write_text(''.join(json.dumps(q, ensure_ascii=False) + '\n' for q in quedas[-200:]), encoding='utf-8')
    tmp.replace(arq)


def queda_ao_abrir(pasta: Path, status_anterior: dict, inicio_pc: datetime | None, momento: datetime | None = None):
    """Chamada pelo vigia ao começar: com o pulso anterior velho, registra a queda. O motivo diz o que se sabe."""
    momento = momento or agora()
    ult = _dt((status_anterior or {}).get('pulso'))
    if not ult:
        return None
    if (status_anterior or {}).get('situacao') == 'parado_pelo_usuario':
        motivo = 'vigia parado por alguém (Ctrl+C)'
    elif inicio_pc and inicio_pc > ult:
        motivo = 'o computador desligou ou reiniciou'
    else:
        motivo = 'a janela do Saldovera online foi fechada ou o vigia parou'
    return registrar_queda(pasta, ult, momento, motivo)


def inicio_do_computador() -> datetime | None:
    """Quando o Windows ligou (GetTickCount64). Fora do Windows, /proc/uptime."""
    try:
        if os.name == 'nt':
            import ctypes
            ms = ctypes.windll.kernel32.GetTickCount64
            ms.restype = ctypes.c_ulonglong
            return agora() - timedelta(milliseconds=ms())
        return agora() - timedelta(seconds=float(Path('/proc/uptime').read_text().split()[0]))
    except Exception:
        return None


def _fmt_br(t: str) -> str:
    d = _dt(t)
    return d.strftime('%d/%m/%Y %H:%M') if d else str(t)


def _duracao(minutos: int) -> str:
    h, m = divmod(int(minutos), 60)
    d, h = divmod(h, 24)
    partes = ([f'{d} dia(s)'] if d else []) + ([f'{h} h'] if h else []) + ([f'{m} min'] if m or not (d or h) else [])
    return ' '.join(partes)


def avisar_quedas(pasta: Path, destinos: list[str], enviar) -> int:
    """Manda um e-mail por queda ainda não avisada de 10 minutos ou mais. `enviar(destino, assunto, texto)` devolve
    (ok, erro). Marca como avisada quando ao menos um envio deu certo (ou quando não há a quem avisar). Devolve quantas."""
    quedas = ler_quedas(pasta)
    n, mudou = 0, False
    for q in quedas:
        if q.get('avisado'):
            continue
        if int(q.get('minutos') or 0) * 60 < AVISO_MIN_S:
            q['avisado'] = 'curta'; mudou = True
            continue
        fim = _dt(q.get('ate'))
        if not fim or (agora() - fim).days > 7:
            q['avisado'] = 'antiga'; mudou = True     # e-mail configurado depois: não manda notícia velha
            continue
        assunto = f'Saldovera ficou fora do ar por {_duracao(q["minutos"])}'
        texto = (f'O Saldovera online ficou fora do ar de {_fmt_br(q["de"])} até {_fmt_br(q["ate"])} '
                 f'({_duracao(q["minutos"])}).\nProvável causa: {q.get("motivo") or "não identificada"}.\n\n'
                 'Ele já voltou sozinho. Se o computador servidor desliga à noite ou nos fins de semana, deixe-o ligado '
                 '(o backup diário também depende disso).\n\nVeja as últimas quedas em Usuários › Atualizações.\n')
        ok = False
        for d in destinos:
            try:
                ok = bool(enviar(d, assunto, texto)[0]) or ok
            except Exception:
                pass
        if ok or not destinos:
            q['avisado'] = agora().strftime(_FMT) if ok else 'sem_destino'
            n += ok; mudou = True
    if mudou:
        _gravar_quedas(pasta, quedas)
    return n


# ------------------------------------------------------------------ situação para a tela

def situacao(pasta: Path) -> dict:
    pasta = Path(pasta)
    try:
        g = json.loads((pasta / 'guarda.json').read_text(encoding='utf-8'))
    except (OSError, ValueError):
        g = {}
    ult = _dt(g.get('ultima'))
    return {'guarda_ligada': bool(ult and (agora() - ult).total_seconds() < 20 * 60),
            'guarda_ultima': g.get('ultima') or '', 'guarda_reabriu': g.get('reabriu') or '',
            'desligada_de_proposito': (pasta / SEM_AUTO).exists(),
            'quedas': list(reversed(ler_quedas(pasta)))[:5]}


# ------------------------------------------------------------------ tarefa agendada do Windows

def xml_tarefa(python_sem_janela: str, guarda: str, pasta_programa: str, usuario: str, inicio: datetime | None = None) -> str:
    """Tarefa do próprio usuário: no logon e a cada 5 minutos, sem janela, também na bateria, uma de cada vez."""
    inicio = (inicio or agora()).strftime(_FMT)
    esc = lambda s: str(s).replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;').replace('"', '&quot;')
    return f'''<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <RegistrationInfo><Description>Mantém o Saldovera online no ar: abre o vigia se ele não estiver rodando (v3.0.185).</Description></RegistrationInfo>
  <Triggers>
    <LogonTrigger><Enabled>true</Enabled><UserId>{esc(usuario)}</UserId><Delay>PT30S</Delay></LogonTrigger>
    <TimeTrigger><Enabled>true</Enabled><StartBoundary>{inicio}</StartBoundary><Repetition><Interval>PT5M</Interval><StopAtDurationEnd>false</StopAtDurationEnd></Repetition></TimeTrigger>
  </Triggers>
  <Principals><Principal id="Author"><UserId>{esc(usuario)}</UserId><LogonType>InteractiveToken</LogonType><RunLevel>LeastPrivilege</RunLevel></Principal></Principals>
  <Settings>
    <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
    <StartWhenAvailable>true</StartWhenAvailable>
    <AllowHardTerminate>true</AllowHardTerminate>
    <ExecutionTimeLimit>PT5M</ExecutionTimeLimit>
    <Hidden>false</Hidden>
    <Enabled>true</Enabled>
  </Settings>
  <Actions Context="Author"><Exec><Command>{esc(python_sem_janela)}</Command><Arguments>"{esc(guarda)}"</Arguments><WorkingDirectory>{esc(pasta_programa)}</WorkingDirectory></Exec></Actions>
</Task>
'''


def _python_sem_janela(raiz: Path) -> Path:
    for n in ('pythonw.exe', 'python.exe'):
        p = raiz / '.venv' / 'Scripts' / n
        if p.exists():
            return p
    return Path(sys.executable)


def tarefa_existe() -> bool:
    if os.name != 'nt':
        return False
    r = subprocess.run(['schtasks', '/Query', '/TN', TAREFA], capture_output=True)
    return r.returncode == 0


def instalar_tarefa(raiz: Path, log=print) -> bool:
    """Cria (ou refaz) a tarefa agendada e tira o atalho antigo da pasta Inicializar. Só no Windows."""
    raiz = Path(raiz)
    if os.name != 'nt':
        return False
    usuario = (os.environ.get('USERDOMAIN', '') + '\\' + os.environ.get('USERNAME', '')).strip('\\')
    xml = xml_tarefa(str(_python_sem_janela(raiz)), str(raiz / 'guarda_saldovera.py'), str(raiz), usuario)
    arq = raiz / 'atualizacao' / 'tarefa_guarda.xml'
    arq.parent.mkdir(parents=True, exist_ok=True)
    arq.write_text(xml, encoding='utf-16')
    r = subprocess.run(['schtasks', '/Create', '/TN', TAREFA, '/XML', str(arq), '/F'], capture_output=True)
    if r.returncode:
        # sem o gatilho de logon (algumas políticas pedem administrador para ele): só a cada 5 minutos
        cmd = f'"{_python_sem_janela(raiz)}" "{raiz / "guarda_saldovera.py"}"'
        r = subprocess.run(['schtasks', '/Create', '/TN', TAREFA, '/SC', 'MINUTE', '/MO', '5', '/TR', cmd, '/F'], capture_output=True)
    if r.returncode:
        log(f'Não consegui criar a tarefa "{TAREFA}" ({(r.stderr or r.stdout or b"").decode("cp850", "replace").strip()[:200]}).')
        return False
    lnk = Path(os.environ.get('APPDATA', '')) / 'Microsoft' / 'Windows' / 'Start Menu' / 'Programs' / 'Startup' / 'Saldovera online.lnk'
    if os.environ.get('APPDATA') and lnk.exists():
        try:
            lnk.unlink()            # a tarefa substitui o atalho (os dois juntos abririam dois vigias no logon)
        except OSError:
            pass
    log(f'Início automático ligado: tarefa "{TAREFA}" (no logon e a cada 5 minutos confere se o Saldovera está no ar).')
    return True


def remover_tarefa(raiz: Path, log=print) -> bool:
    (Path(raiz) / 'atualizacao').mkdir(parents=True, exist_ok=True)
    (Path(raiz) / 'atualizacao' / SEM_AUTO).write_text(agora().strftime(_FMT), encoding='utf-8')
    if os.name != 'nt':
        return False
    r = subprocess.run(['schtasks', '/Delete', '/TN', TAREFA, '/F'], capture_output=True)
    log('Início automático desligado.' if r.returncode == 0 else 'A tarefa não existia.')
    return r.returncode == 0


def ligar_se_preciso(raiz: Path, log=print) -> bool:
    """Chamada pelo vigia ao começar: no Windows, fora do OneDrive e sem o pedido de não usar, garante a tarefa."""
    raiz = Path(raiz)
    if os.name != 'nt' or 'onedrive' in str(raiz).lower() or (raiz / 'atualizacao' / SEM_AUTO).exists():
        return False
    if not (raiz / 'guarda_saldovera.py').exists():
        return False
    try:
        return True if tarefa_existe() else instalar_tarefa(raiz, log)
    except Exception as e:
        log(f'Início automático não ligado: {e!r}')
        return False


if __name__ == '__main__':
    raiz = Path(__file__).resolve().parent
    cmd = sys.argv[1] if len(sys.argv) > 1 else ''
    if cmd == 'instalar':
        (raiz / 'atualizacao' / SEM_AUTO).unlink(missing_ok=True)
        sys.exit(0 if instalar_tarefa(raiz) else 1)
    if cmd == 'remover':
        remover_tarefa(raiz)
        sys.exit(0)
    print('Uso: python continuidade_v3185.py instalar | remover')
