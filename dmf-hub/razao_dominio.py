"""Leitura do relatório "Razão" do sistema contábil (PDF) — uma ou mais contas, cada lançamento com
data, número, histórico completo, contrapartida, filial, débito/crédito e os dois saldos.

O PDF do sistema contábil traz uma segunda camada de texto em cinza claro (cor 0,91) que duplica os
caracteres; ela é descartada antes da leitura. Débito e crédito não têm sinal no texto: a coluna
é decidida pela borda direita do número (os valores são alinhados à direita), e a leitura é
conferida lançamento a lançamento pela equação de saldo:

    saldo anterior + débitos − créditos = Saldo-Exercício          (D positivo, C negativo)

Qualquer divergência vira aviso; o arquivo não é aceito como conferido se houver divergência.
Decimal sempre; nada é arredondado.
"""
from __future__ import annotations

import io
import re
from collections import defaultdict
from decimal import Decimal

Z = Decimal(0)
DATA = re.compile(r'^\d{2}/\d{2}/\d{4}$')
# milhar com espaço ("2 763 087,23") ou ponto ("2.763.087,23"), conforme a configuração da Domínio
VALOR = re.compile(r'^\d{1,3}(?:([ .])\d{3}(?:\1\d{3})*)?,\d{2}([DC])?$')
CONTA = re.compile(r'^Conta:\s*(\d+)\s*-\s*([\d.]+)\s+(.+)$')
CENTRO = re.compile(r'^Centro de Custos?:\s*(.+)$')
SEM_CENTRO = re.compile(r'^sem centro de custos?$', re.I)
CINZA = ((0.91,), [0.91], (0.91, 0.91, 0.91), [0.91, 0.91, 0.91])


def valor(txt: str) -> Decimal:
    """'2 763 087,23D' → Decimal('2763087.23'); 'C' devolve negativo."""
    t = txt.strip()
    lado = t[-1] if t[-1] in 'DC' else ''
    n = Decimal(t.rstrip('DC').replace(' ', '').replace('.', '').replace(',', '.'))
    return -n if lado == 'C' else n


def _sem_fantasma(page):
    return [c for c in page.chars if c.get('non_stroking_color') not in CINZA]


def _linhas(chars):
    """Agrupa caracteres em linhas (tolerância de 3 pt: o sistema contábil desloca 1 pt partes da mesma
    linha) e cada linha em blocos separados por espaço maior que 3,2 pt."""
    chars = sorted((c for c in chars if c['text'].strip() or c['text'] == ' '), key=lambda c: (c['top'], c['x0']))
    grupos, atual, topo = [], [], None
    for c in chars:
        if topo is None or c['top'] - topo <= 3:
            atual.append(c); topo = c['top'] if topo is None else topo
        else:
            grupos.append(atual); atual = [c]; topo = c['top']
    if atual: grupos.append(atual)
    out = []
    for g in grupos:
        g = sorted(g, key=lambda c: c['x0'])
        blocos, cur = [], [g[0]]
        for a, b in zip(g, g[1:]):
            if b['x0'] - a['x1'] > 3.2:
                blocos.append(cur); cur = [b]
            else:
                cur.append(b)
        blocos.append(cur)
        out.append({'top': min(c['top'] for c in g), 'runs': [(b[0]['x0'], b[-1]['x1'], ''.join(c['text'] for c in b).strip()) for b in blocos if ''.join(c['text'] for c in b).strip()]})
    return out


def _colunas(runs):
    """Bordas direitas das colunas numéricas a partir do cabeçalho."""
    pos = {t: x1 for x0, x1, t in runs}
    if 'Débito' not in pos or 'Crédito' not in pos: return None
    col = {'debito': pos['Débito'], 'credito': pos['Crédito'], 'saldo': pos.get('Saldo', pos['Crédito'] + 80)}
    # v3.0.1: emitido com "Omitir coluna Saldo": o único saldo da linha é o Saldo-Exercício, onde quer que fique
    if 'Saldo' not in pos and any(t.startswith('Saldo-Exerc') for t in pos):
        col['saldo'] = -1
    # Razão consolidado: colunas "Cta.C.Part." e "Filial" (números alinhados à direita do rótulo)
    for rot, chave in (('Cta.C.Part.', 'cpart'), ('C.Part.', 'cpart'), ('Filial', 'filial')):
        if rot in pos and chave not in col: col[chave] = pos[rot]
    return col


# v3.0.137: Razão grande (rede inteira, centenas de páginas). Quase todo o tempo é a extração de texto do
# pdfminer (~0,2 s por página). As páginas agora são lidas em blocos, cada página é fechada logo depois
# (o pdfplumber guardava todas na memória) e, com 8 páginas ou mais, os blocos rodam em paralelo em
# processos separados. A interpretação continua sequencial e idêntica; qualquer falha no paralelo volta
# para a leitura sequencial.
BLOCO = 16


def _linhas_intervalo(args):
    import pdfplumber
    raw, inicio, fim = args
    out = []
    with pdfplumber.open(io.BytesIO(raw)) as pdf:
        for i in range(inicio, fim):
            p = pdf.pages[i]
            out.append(_linhas(_sem_fantasma(p)))
            p.close()
    return out


def contar_paginas(raw: bytes) -> int:
    import pdfplumber
    with pdfplumber.open(io.BytesIO(raw)) as pdf:
        return len(pdf.pages)


def paginas(raw: bytes, progresso=None) -> list:
    """Linhas de cada página (na ordem). `progresso(lidas, total)` é chamado a cada bloco."""
    import os
    n = contar_paginas(raw)
    blocos = [(raw, i, min(i + BLOCO, n)) for i in range(0, n, BLOCO)]
    avisar = progresso or (lambda a, b: None)
    avisar(0, n)
    trabalhadores = min(4, os.cpu_count() or 1)
    out = []
    if n >= 8 and trabalhadores >= 2 and not os.environ.get('DMF_PDF_SEQUENCIAL'):
        try:
            from concurrent.futures import ProcessPoolExecutor
            with ProcessPoolExecutor(max_workers=trabalhadores) as ex:
                for (_, _, fim), linhas in zip(blocos, ex.map(_linhas_intervalo, blocos)):
                    out.extend(linhas); avisar(fim, n)
            return out
        except Exception:
            out = []
    for b in blocos:
        out.extend(_linhas_intervalo(b)); avisar(b[2], n)
    return out


def ler(raw: bytes, progresso=None) -> dict:
    return interpretar(paginas(raw, progresso))


def interpretar(paginas_linhas: list) -> dict:
    meta = {'empresa': '', 'cnpj': '', 'inicio': '', 'fim': '', 'por_centro': False}
    contas, conta, ultimo, col, centro = [], None, None, None, None
    for linhas_pagina in paginas_linhas:
        dentro = False
        for ln in linhas_pagina:
            runs = ln['runs']; texto = ' '.join(t for _, _, t in runs)
            if texto.startswith('Empresa:'):
                meta['empresa'] = re.sub(r'\s*Folha:.*$', '', texto[8:]).strip(); continue
            if texto.startswith('C.N.P.J.:'):
                # a mesma linha pode trazer "Emissão: 23/10/2026": só o número no formato de CNPJ conta
                mc = re.search(r'\d{2}\.?\d{3}\.?\d{3}/?\d{4}-?\d{2}', texto)
                meta['cnpj'] = re.sub(r'\D', '', mc.group()) if mc else ''; continue
            m = re.match(r'^Per[ií]odo:\s*(\d{2}/\d{2}/\d{4})\s*-\s*(\d{2}/\d{2}/\d{4})', texto)
            if m: meta['inicio'], meta['fim'] = m.groups(); continue
            if texto.startswith('Data ') and 'Débito' in texto:
                col = _colunas(runs) or col; dentro = True; continue
            if not dentro or texto.startswith('Sistema licenciado'): continue
            # v3.0.141: Razão emitido com quebra por centro de custo — a mesma conta aparece uma vez em cada centro
            mcc = CENTRO.match(texto)
            if mcc:
                centro = re.sub(r'\s+', ' ', mcc.group(1)).strip(); meta['por_centro'] = True; continue
            m = CONTA.match(texto)
            if m:
                codigo, classif, nome = m.groups()
                if not conta or conta['codigo'] != codigo or conta.get('centro') != centro:
                    conta = {'codigo': codigo, 'classificacao': classif, 'nome': nome.strip(), 'saldo_anterior': Z, 'lancamentos': [], 'totais': None,
                             'centro': centro}
                    contas.append(conta); ultimo = None
                continue
            if conta is None: continue
            if texto.upper().startswith('SALDO ANTERIOR'):
                conta['saldo_anterior'] = valor(runs[-1][2]); continue
            if re.match(r'^(TOTAL|Total)', texto):
                nums = [valor(t) for _, _, t in runs if VALOR.match(t)]
                conta['totais'] = nums; ultimo = None; continue
            data = next((t for x0, _, t in runs if x0 < 45 and DATA.match(t)), None)
            if data:
                e = {'data': data, 'numero': '', 'historico': [], 'contrapartida': '', 'filial': '', 'debito': Z, 'credito': Z, 'saldo': None, 'saldo_exercicio': None}
                for x0, x1, t in runs:
                    if x0 < 45 and DATA.match(t): continue
                    if VALOR.match(t) and col:
                        v = valor(t)
                        if t[-1] not in 'DC':
                            if x1 <= col['debito'] + 8: e['debito'] = v
                            elif x1 <= col['credito'] + 8: e['credito'] = v
                        elif x1 <= col['saldo'] + 8: e['saldo'] = v
                        else: e['saldo_exercicio'] = v
                    elif x0 < 80 and t.isdigit() and not e['numero']: e['numero'] = t
                    elif t.isdigit() and col and ('cpart' in col or 'filial' in col) and min(abs(x1 - col.get(k, -999)) for k in ('cpart', 'filial')) <= 12:
                        k = min(('cpart', 'filial'), key=lambda k: abs(x1 - col.get(k, -999)))
                        e['contrapartida' if k == 'cpart' else 'filial'] = t
                    elif t.isdigit() and x1 > 240 and x1 < (col['debito'] - 30 if col else 330):
                        if x1 < 280 and not e['contrapartida']: e['contrapartida'] = t
                        else: e['filial'] = t
                    else: e['historico'].append(t)
                conta['lancamentos'].append(e); ultimo = e
            elif ultimo is not None and not any(VALOR.match(t) for _, _, t in runs):
                ultimo['historico'].append(texto)
    avisos = []
    for c in contas:
        s = c['saldo_anterior']; acum = Z
        for i, e in enumerate(c['lancamentos']):
            e['historico'] = re.sub(r'\s{2,}', ' ', ' '.join(e['historico'])).strip()
            acum += e['debito'] - e['credito']; s += e['debito'] - e['credito']
            if e['saldo_exercicio'] is not None and e['saldo_exercicio'] != s:
                avisos.append(f"Conta {c['codigo']}, {e['data']} nº {e['numero']}: saldo lido {e['saldo_exercicio']} difere do calculado {s}.")
                s = e['saldo_exercicio']
            if e['saldo'] is not None and e['saldo'] != acum:
                acum = e['saldo']
        c['total_debito'] = sum((e['debito'] for e in c['lancamentos']), Z)
        c['total_credito'] = sum((e['credito'] for e in c['lancamentos']), Z)
        c['saldo_final'] = c['saldo_anterior'] + c['total_debito'] - c['total_credito']
        if not c['lancamentos']: avisos.append(f"Conta {c['codigo']} sem lançamentos no período.")
        # v3.0.1: sem o Saldo-Exercício por linha, a leitura só é aceita se os totais impressos baterem
        elif not any(e['saldo_exercicio'] is not None for e in c['lancamentos']):
            tot = [abs(v) for v in (c['totais'] or [])]
            if not (c['total_debito'] in tot and c['total_credito'] in tot):
                avisos.append(f"Conta {c['codigo']}: o relatório não trouxe a coluna Saldo-Exercício nem totais para conferir a leitura. "
                              'No sistema contábil, emita o Razão sem marcar "Omitir coluna Saldo Exercício".')
        for e in c['lancamentos']:
            if (e['debito'] == Z) == (e['credito'] == Z):
                avisos.append(f"Conta {c['codigo']}, {e['data']} nº {e['numero']}: valor sem coluna de débito/crédito definida.")
    if not contas: avisos.append('Nenhuma conta encontrada: o arquivo não parece um Razão do sistema contábil.')
    return {'metadata': meta, 'contas': contas, 'avisos': avisos, 'conferido': not avisos}


def juntar_por_conta(contas: list) -> list:
    """v3.0.141: no Razão com quebra por centro de custo a mesma conta vem em vários blocos (um por centro). Para o Razão
    da conta (conciliação, saldo), os blocos viram uma conta só: saldo anterior e totais somados, lançamentos em ordem de
    data (a ordem do relatório se mantém dentro do mesmo dia). Cada lançamento guarda o centro de onde veio."""
    out, por = [], {}
    for c in contas:
        for e in c['lancamentos']:
            e.setdefault('centro', c.get('centro'))
        j = por.get(c['codigo'])
        if j is None:
            j = por[c['codigo']] = {**c, 'lancamentos': list(c['lancamentos']), 'totais': None}
            out.append(j)
            continue
        j['saldo_anterior'] += c['saldo_anterior']
        j['lancamentos'].extend(c['lancamentos'])
    for j in out:
        j['lancamentos'].sort(key=lambda e: e['data'][6:] + e['data'][3:5] + e['data'][:2])
        j['total_debito'] = sum((e['debito'] for e in j['lancamentos']), Z)
        j['total_credito'] = sum((e['credito'] for e in j['lancamentos']), Z)
        j['saldo_final'] = j['saldo_anterior'] + j['total_debito'] - j['total_credito']
        j.pop('centro', None)
    return out
