"""v3.0.185 — Guarda do Saldovera online: roda pela tarefa agendada (no logon e a cada 5 minutos), sem janela.

Se o Saldovera responde, só anota que conferiu. Se não responde e o vigia não está rodando (trava livre e pulso velho),
abre o ABRIR_SALDOVERA_ONLINE.bat minimizado. Se o vigia foi parado de propósito (Ctrl+C), espera o computador
reiniciar. Com atualizacao/sem_inicio_automatico.txt não faz nada. Registro em atualizacao/guarda.log.
Nada aqui mexe no banco de dados nem em lançamentos.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import urllib.request
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
sys.path.insert(0, str(RAIZ))
import continuidade_v3185 as C  # noqa: E402

PASTA = RAIZ / 'atualizacao'
SAUDE = 'http://127.0.0.1:8501/api/health'
BAT = 'ABRIR_SALDOVERA_ONLINE.bat'


def log(msg):
    try:
        arq = PASTA / 'guarda.log'
        if arq.exists() and arq.stat().st_size > 512 * 1024:
            arq.replace(arq.with_suffix('.log.1'))
        with arq.open('a', encoding='utf-8') as f:
            f.write(f'{C.agora():%Y-%m-%d %H:%M:%S} {msg}\n')
    except OSError:
        pass


def no_ar(timeout=5) -> bool:
    try:
        with urllib.request.urlopen(SAUDE, timeout=timeout) as r:
            return r.status == 200
    except Exception:
        return False


def _status() -> dict:
    try:
        return json.loads((PASTA / 'status.json').read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}


def _anotar(**kw):
    arq = PASTA / 'guarda.json'
    try:
        d = json.loads(arq.read_text(encoding='utf-8')) if arq.exists() else {}
    except (OSError, ValueError):
        d = {}
    d.update(kw, ultima=C.agora().strftime(C._FMT))
    try:
        tmp = arq.with_suffix('.tmp'); tmp.write_text(json.dumps(d, ensure_ascii=False), encoding='utf-8'); tmp.replace(arq)
    except OSError:
        pass


def decidir(saude_ok: bool, vigia_vivo: bool, st: dict, inicio_pc, agora=None) -> str:
    """'ok' | 'esperar' | 'parado' | 'abrir'. Separado para os testes."""
    if saude_ok:
        return 'ok'
    if vigia_vivo:
        return 'esperar'                       # vigia vivo (abrindo, atualizando ou reabrindo o servidor)
    agora = agora or C.agora()
    pulso = C._dt(st.get('pulso')) or C._dt(st.get('atualizado_em'))
    if pulso and (agora - pulso).total_seconds() < C.PULSO_VELHO_S:
        return 'esperar'                       # o vigia acabou de sair (reinício do próprio vigia em uma atualização)
    if st.get('situacao') == 'parado_pelo_usuario' and pulso and not (inicio_pc and inicio_pc > pulso):
        return 'parado'
    return 'abrir'


def abrir():
    """Abre o .bat do vigia numa janela minimizada (a mesma que alguém abriria com dois cliques)."""
    if os.name == 'nt':
        subprocess.Popen(f'cmd /c start "Saldovera online (equipe)" /min cmd /c {BAT}', cwd=str(RAIZ),
                         creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    else:
        subprocess.Popen(['sh', '-c', f'cd "{RAIZ}" && nohup "{sys.executable}" -u vigia_saldovera.py >/dev/null 2>&1 &'])


def main():
    PASTA.mkdir(exist_ok=True)
    if (PASTA / C.SEM_AUTO).exists() or not (RAIZ / BAT).exists() and os.name == 'nt':
        return 0
    ok = no_ar()
    d = decidir(ok, False if ok else C.vigia_vivo(PASTA), _status(), C.inicio_do_computador())
    if d == 'abrir':
        log('O Saldovera não respondia e o vigia não estava rodando: abrindo o Saldovera online.')
        abrir()
        _anotar(reabriu=C.agora().strftime(C._FMT))
    elif d == 'parado':
        log('Saldovera parado de propósito (Ctrl+C): não abro até o computador reiniciar.')
        _anotar()
    else:
        _anotar()
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main())
    except Exception as e:          # a guarda nunca mostra erro na tela: só registra
        log(f'Erro na guarda: {e!r}')
        sys.exit(0)
