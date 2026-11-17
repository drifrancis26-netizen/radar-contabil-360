"""Monta o Saldovera_ATUAL.zip a partir do repositório (o mesmo conteúdo que vai para os computadores).

Uso:  python ferramentas/montar_pacote.py 3.0.75 "Leitor do relatório X (Gerente MAX ...)" [saída.zip]
- Inclui os arquivos versionados do dmf-hub, sem testes, ferramentas, documentação e a plataforma web.
- Gera ATUALIZACAO_v<versão>_LEIA_PRIMEIRO.txt a partir de ATUALIZACAO_LEIA_PRIMEIRO_modelo.txt, com a novidade no topo,
  e atualiza o modelo (assim a próxima versão herda a lista).
Nada de dados de empresas entra: só arquivos versionados no Git.
"""
import datetime
import py_compile
import re
import shutil
import subprocess
import tempfile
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
    if p.parts[0] in ('assets', 'exemplos', 'dados_publicos'):   # v3.0.154: dados_publicos = tabelas oficiais (sem dado de cliente)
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


def conferir(nomes: list[str]) -> list[str]:
    """v3.0.87: confere o pacote antes de montar. Um arquivo quebrado aqui derrubaria a tela (ou o servidor) no escritório
    depois que o vigia atualizar; é mais barato recusar aqui. Devolve a lista de problemas (vazia = pode montar)."""
    erros = []
    # 1. nada alterado fora do Git (o pacote leva o arquivo do disco, mas o PR/rollback seguem o Git)
    sujo = subprocess.run(['git', 'status', '--porcelain', '--', *nomes], cwd=RAIZ, capture_output=True, text=True).stdout.strip()
    if sujo:
        erros.append('arquivos alterados e não gravados no Git:\n  ' + sujo.replace('\n', '\n  '))
    # 2. todo Python compila
    with tempfile.TemporaryDirectory() as d:
        for n in nomes:
            if n.endswith('.py'):
                try:
                    py_compile.compile(str(RAIZ / n), cfile=str(Path(d) / 'x.pyc'), doraise=True)
                except py_compile.PyCompileError as e:
                    erros.append(f'{n}: não compila: {e.msg.strip()[:300]}')
    # 3. todo JavaScript é válido (precisa do Node; sem ele, avisa e segue)
    node = shutil.which('node')
    if node:
        for n in nomes:
            if n.endswith('.js'):
                r = subprocess.run([node, '--check', str(RAIZ / n)], capture_output=True, text=True)
                if r.returncode:
                    erros.append(f'{n}: JavaScript inválido: {r.stderr.strip()[:300]}')
    else:
        print('[aviso] Node não encontrado: JavaScript não conferido', file=sys.stderr)
    # 4. todo /assets/... citado nas telas existe no pacote
    no_pacote = set(nomes)
    # telas antigas fora de uso (index.html não é servido; /fiscal-antigo não tem link): React nunca veio no pacote
    legado = {'index.html', 'index_fiscal_legacy.html'}
    for n in nomes:
        if n.endswith('.html') and n not in legado:
            for ref in re.findall(r'(?:src|href)="/(assets/[^"?#]+)', (RAIZ / n).read_text(encoding='utf-8', errors='replace')):
                if ref not in no_pacote:
                    erros.append(f'{n}: cita /{ref}, que não vai no pacote')
    return erros


def versoes_fora_daqui(versao: str) -> list[str]:
    """v3.0.158: duas conversas trabalhando em paralelo publicaram a mesma numeração (3.0.154 e 3.0.155) e o pacote de uma
    instalou por cima do da outra. Antes de montar, busca o GitHub e recusa se algum ramo tem versão igual ou maior que
    não está neste ramo: junte (git merge) primeiro."""
    num = lambda v: tuple(int(x) for x in v.split('.'))
    try:
        subprocess.run(['git', 'fetch', '-q', '--all'], cwd=RAIZ, capture_output=True, timeout=60)
        out = subprocess.run(['git', 'log', '--all', '--not', 'HEAD', '--format=%h %s'], cwd=RAIZ, capture_output=True, text=True, timeout=60).stdout
    except Exception:
        return []
    achados = []
    for linha in out.splitlines():
        m = re.match(r'(\w+) v(\d+\.\d+\.\d+)\b', linha)
        if m and num(m.group(2)) >= num(versao):
            achados.append(linha[:100])
    return achados


def main():
    args = [a for a in sys.argv[1:] if a != '--sem-conferir']
    versao, nota = args[0], args[1]
    outras = versoes_fora_daqui(versao)
    if outras:
        print(f'PACOTE RECUSADO — há versão igual ou maior que a v{versao} em outro ramo, fora deste. Junte antes (git merge):',
              *outras[:10], sep='\n- ', file=sys.stderr)
        sys.exit(1)
    if '--sem-conferir' not in sys.argv:
        erros = conferir(list(arquivos()))
        if erros:
            print('PACOTE RECUSADO — corrija antes de enviar ao escritório:', *erros, sep='\n- ', file=sys.stderr)
            sys.exit(1)
    saida = Path(args[2]) if len(args) > 2 else RAIZ.parent / 'Saldovera_ATUAL.zip'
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
