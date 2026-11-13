"""Testa os leitores de extrato PDF numa pasta, no computador do escritório.

Uso:  python ferramentas/testar_extratos.py PASTA [--saida relatorio.txt]

Para cada PDF da pasta mostra só o resultado: lido, bloqueado ou não reconhecido, com banco, tipo de leitor,
quantidade de lançamentos, páginas e o motivo do bloqueio. NÃO mostra nomes, contas, CPF/CNPJ, históricos nem
valores: as mensagens de erro têm trechos entre aspas e números longos, que são removidos antes de sair.
Os arquivos não são copiados, alterados nem gravados em lugar nenhum; nada vai para a internet.
O relatório (--saida) pode ser enviado para o suporte; os PDFs, não.
"""
from __future__ import annotations

import argparse
import hashlib
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from hub_imports import parse_bank_pdf  # noqa: E402


def sanear(msg: str) -> str:
    """Remove trechos de histórico (entre aspas) e sequências longas de dígitos da mensagem de erro."""
    msg = re.sub(r'"[^"]*"', '"…"', msg)
    msg = re.sub(r'-?\d{1,3}(?:\.\d{3})*,\d{2}', 'R$ #', msg)     # valores (saldos do extrato) não saem no relatório
    msg = re.sub(r'\d{6,}', '#', msg)
    return msg.strip()


def testar_arquivo(caminho: Path) -> dict:
    raw = caminho.read_bytes()
    # identificador só com letras: um código com dígitos podia coincidir com números do extrato
    base = {'id': hashlib.sha256(raw).hexdigest()[:10].translate(str.maketrans('0123456789', 'ghijklmnop')), 'bytes': len(raw)}
    try:
        import pdfplumber, io
        with pdfplumber.open(io.BytesIO(raw)) as pdf:
            base['paginas'] = len(pdf.pages)
    except Exception as e:  # noqa: BLE001
        return {**base, 'status': 'NAO_E_PDF_LEGIVEL', 'motivo': sanear(type(e).__name__)}
    try:
        r = parse_bank_pdf(raw)
    except ValueError as e:
        msg = sanear(str(e))
        status = 'NAO_RECONHECIDO' if 'não reconhecido' in msg else 'BLOQUEADO'
        return {**base, 'status': status, 'motivo': msg}
    except Exception as e:  # noqa: BLE001
        return {**base, 'status': 'ERRO_INTERNO', 'motivo': sanear(f'{type(e).__name__}: {e}')}
    m = r.get('metadata', {})
    rows = r.get('rows', [])
    avisos = m.get('warnings', [])
    return {**base, 'status': 'LIDO', 'banco': m.get('bank', ''), 'leitor': m.get('adapter', ''),
            'lancamentos': len(rows), 'periodo': f"{m.get('start', '')} a {m.get('end', '')}",
            'saldo_fecha': 'SIM' if any('conferido' in a.lower() or 'confere' in a.lower() for a in avisos) else 'NAO_INFORMADO',
            'conta_com_digito': 'SIM' if re.search(r'-[\dXx]$', str(m.get('account', ''))) else 'NAO'}


def formatar(i: int, d: dict) -> str:
    linha = f"{i:03d}  {d['id']}  {d.get('paginas', '?'):>3} pág  {d['status']:<20}"
    if d['status'] == 'LIDO':
        linha += f" {d['banco']:<10} {d['leitor']:<26} {d['lancamentos']:>5} lanc.  {d['periodo']}  saldo_confere={d['saldo_fecha']}"
    else:
        linha += f" {d.get('motivo', '')}"
    return linha


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('pasta')
    ap.add_argument('--saida', help='arquivo de texto com o relatório (sem dados do cliente)')
    a = ap.parse_args()
    pasta = Path(a.pasta)
    pdfs = sorted(p for p in pasta.rglob('*') if p.is_file() and p.suffix.lower() == '.pdf')
    if not pdfs:
        print('Nenhum PDF encontrado nesta pasta.')
        return 1
    linhas = [f'Relatório de leitura de extratos: {len(pdfs)} arquivo(s). Identificador = hash do arquivo, sem nome.', '']
    contagem: dict[str, int] = {}
    for i, p in enumerate(pdfs, 1):
        d = testar_arquivo(p)
        contagem[d['status']] = contagem.get(d['status'], 0) + 1
        linhas.append(formatar(i, d))
    linhas += ['', 'Resumo: ' + ', '.join(f'{k}={v}' for k, v in sorted(contagem.items()))]
    texto = '\n'.join(linhas)
    print(texto)
    if a.saida:
        Path(a.saida).write_text(texto + '\n', encoding='utf-8')
        print(f'\nRelatório gravado em: {a.saida}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
