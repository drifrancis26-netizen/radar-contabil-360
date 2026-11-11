"""Monta o Saldovera_ATUAL.zip a partir do repositório (o mesmo conteúdo que vai para os computadores).

Uso:  python ferramentas/montar_pacote.py 3.0.75 "Leitor do relatório X (Gerente MAX ...)" [saída.zip]
- Inclui os arquivos versionados do dmf-hub, sem testes, ferramentas, documentação e a plataforma web.
- Gera ATUALIZACAO_v<versão>_LEIA_PRIMEIRO.txt a partir de ATUALIZACAO_LEIA_PRIMEIRO_modelo.txt, com a novidade no topo,
  e atualiza o modelo (assim a próxima versão herda a lista).
Nada de dados de empresas entra: só arquivos versionados no Git.
"""
import datetime
import subprocess
import sys
import zipfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
FORA_DIR = {'integrated_tests', 'plataforma', 'docs', 'ferramentas', 'deploy', 'tests_ui', 'tests', 'atualizacao'}
BATS = {'ABRIR_SALDOVERA.bat', 'ABRIR_SALDOVERA_ONLINE.bat', 'ATUALIZAR_SALDOVERA.bat', 'INICIAR_COM_WINDOWS.bat',
        'REMOVER_INICIO_AUTOMATICO.bat', 'atualizar_saldovera.ps1', 'COMO_USAR.txt', 'requirements.txt'}


def _entra(n: str) -> bool:
    """O que vai para o computador do usuário (o mesmo critério dos pacotes feitos à mão até a v3.0.73)."""
    p = Path(n)
    if p.parts[0] in FORA_DIR:
        return False
    if p.parts[0] in ('assets', 'exemplos'):
        return True
    if len(p.parts) > 1:
        return False
    if n in BATS or n.endswith('.html'):
        return True
    if n.startswith('CHANGELOG_v3_0_') and n.endswith('.md'):
        return True
    return n.endswith('.py') and not n.startswith(('test_', 'testar_', 'demo_v', 'VALIDAR_', 'empacotar_'))


def arquivos():
    nomes = subprocess.run(['git', 'ls-files'], cwd=RAIZ, capture_output=True, text=True, check=True).stdout.splitlines()
    for n in nomes:
        if _entra(n) and (RAIZ / n).is_file():
            yield n


def main():
    versao, nota = sys.argv[1], sys.argv[2]
    saida = Path(sys.argv[3]) if len(sys.argv) > 3 else RAIZ.parent / 'Saldovera_ATUAL.zip'
    modelo = (RAIZ / 'ATUALIZACAO_LEIA_PRIMEIRO_modelo.txt').read_text(encoding='utf-8')
    linhas = modelo.splitlines(keepends=True)
    linhas[0] = f'SALDOVERA v{versao} — ATUALIZAÇÃO\n'
    if len(linhas) > 1:
        linhas[1] = f'{datetime.date.today():%d/%m/%Y} · inclui tudo da v3.0.20 até a v{versao} · branch melhoria/v3019-integracao do GitHub\n'
    texto = ''.join(linhas)
    k = 'O QUE MUDOU DESDE A v3.0.20\n'
    texto = texto.replace(k, k + f'0. (v{versao}) {nota}\n', 1)
    (RAIZ / 'ATUALIZACAO_LEIA_PRIMEIRO_modelo.txt').write_text(texto, encoding='utf-8')
    pasta = f'Saldovera_v{versao}'
    with zipfile.ZipFile(saida, 'w', zipfile.ZIP_DEFLATED) as z:
        for n in arquivos():
            z.write(RAIZ / n, f'{pasta}/{n}')
        z.writestr(f'{pasta}/ATUALIZACAO_v{versao.replace(".", "_")}_LEIA_PRIMEIRO.txt', texto)
    print(saida)


if __name__ == '__main__':
    main()
