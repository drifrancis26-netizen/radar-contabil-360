"""Gera o ZIP para outra pessoa avaliar o Hub no Windows: só o que roda, um único arquivo para
abrir (ABRIR_SALDOVERA.bat) e as instruções (COMO_USAR.txt). Usa apenas arquivos versionados no Git,
então nenhum dado de cliente, banco SQLite ou credencial entra no pacote.

Uso:  python empacotar_avaliacao.py [destino.zip]
"""
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
FORA = ('test_', 'testar_', 'VALIDAR_', 'empacotar_', 'demo_')


def entra(nome: str) -> bool:
    p = Path(nome)
    if p.parts[0] in ('assets', 'exemplos'): return True
    if len(p.parts) > 1: return False
    if nome in ('ABRIR_SALDOVERA.bat', 'ABRIR_SALDOVERA_ONLINE.bat', 'COMO_USAR.txt', 'requirements.txt',
                'ATUALIZAR_SALDOVERA.bat', 'atualizar_saldovera.ps1'): return True   # v3.0.42: o atualizador vai junto
    if p.suffix == '.html': return True
    return p.suffix == '.py' and not nome.startswith(FORA)


def main():
    destino = Path(sys.argv[1] if len(sys.argv) > 1 else ROOT / 'Saldovera_avaliacao.zip')
    nomes = subprocess.run(['git', 'ls-files', '-z'], cwd=ROOT, capture_output=True, check=True).stdout.decode().split('\0')
    nomes = sorted(n for n in nomes if n and entra(n))
    with zipfile.ZipFile(destino, 'w', zipfile.ZIP_DEFLATED) as z:
        for n in nomes: z.write(ROOT / n, 'Saldovera/' + n)
    print(f'{destino} · {len(nomes)} arquivos')


if __name__ == '__main__':
    main()
