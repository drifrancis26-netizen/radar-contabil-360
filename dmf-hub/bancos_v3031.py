"""v3.0.31 — Extratos em PDF da CAIXA (Internet Banking "Extrato por período") e do SAFRA ("Extrato de Movimentação").

Por que um leitor próprio:
- CAIXA: o cabeçalho traz "Conta: AGÊNCIA | OPERAÇÃO | CONTA" (o leitor universal pegava a agência como conta),
  o nome do titular vem abreviado pelo banco ("R DO CUPIM") e há linhas "SALDO DIA" de valor zero que não são
  lançamentos; o extrato do mês pode trazer lançamentos do 1º dia útil do mês seguinte.
- SAFRA: data sem ano (dd/mm), ordem do mais novo para o mais antigo, histórico que quebra em 2–3 linhas e PDF longo
  (120 páginas): a leitura com pdfplumber levava ~15 s só para o texto e ainda caía no leitor universal.

Texto: pypdfium2 (já instalado com a Saldovera), ~50x mais rápido que pdfplumber; se falhar, usa pdfplumber.

Prova de leitura (nada é importado sem ela):
- CAIXA: saldo anterior + cada lançamento = saldo impresso NA MESMA LINHA, linha a linha; "SALDO DIA" = saldo corrente.
- SAFRA: em cada dia, SALDO TOTAL = SALDO CONTA CORRENTE + SALDO APLIC AUTOMATICA e
  saldo conta corrente do dia = saldo do dia anterior + lançamentos do dia. Qualquer diferença bloqueia.
- Linha com data e valor que não encaixa no layout bloqueia (nunca é descartada em silêncio).
"""
from __future__ import annotations

import hashlib
import io
import re
from collections import Counter, defaultdict
from decimal import Decimal

from texto_pt import plur

MESES = {m: i for i, m in enumerate(['janeiro', 'fevereiro', 'marco', 'abril', 'maio', 'junho', 'julho', 'agosto',
                                     'setembro', 'outubro', 'novembro', 'dezembro'], 1)}
_MONEY = r'\d{1,3}(?:\.\d{3})*,\d{2}'


class LeituraBloqueada(ValueError):
    """Layout reconhecido, mas a prova de leitura falhou: não adianta tentar outro leitor ou modelo ensinado."""


def _d(s) -> Decimal:
    return Decimal(str(s).replace('.', '').replace(',', '.'))


def _br(v: Decimal) -> str:
    return f'{v:.2f}'.replace('.', ',')


def _fmt(v: Decimal) -> str:
    s = f'{abs(v):,.2f}'.replace(',', 'X').replace('.', ',').replace('X', '.')
    return ('-' if v < 0 else '') + s


def texto_paginas(raw: bytes, primeiras: int | None = None) -> list[str]:
    """Texto de cada página. pypdfium2 primeiro (rápido); pdfplumber se ele não estiver disponível ou falhar."""
    try:
        import pypdfium2 as pdfium
        pdf = pdfium.PdfDocument(raw)
        try:
            n = len(pdf) if primeiras is None else min(primeiras, len(pdf))
            out = []
            for i in range(n):
                pg = pdf[i]
                tp = pg.get_textpage()
                out.append(tp.get_text_bounded().replace('\r\n', '\n').replace('\r', '\n'))
                tp.close(); pg.close()
            return out
        finally:
            pdf.close()
    except Exception:
        import pdfplumber
        with pdfplumber.open(io.BytesIO(raw)) as pdf:
            pages = pdf.pages if primeiras is None else pdf.pages[:primeiras]
            return [p.extract_text(layout=False) or '' for p in pages]


def _ref(conta, data, desc, valor, seen):
    fp = hashlib.sha256(f'{re.sub(r"[^0-9]", "", conta)}|{data}|{desc}|{valor}'.encode()).hexdigest()
    seen[fp] += 1
    return f'{fp}:{seen[fp]}'


# ============================================================================================ CAIXA

def is_caixa(texto: str) -> bool:
    return bool(re.search(r'Extrato por per[ií]odo', texto) and re.search(r'Conta:\s*\d{3,5}\s*\|\s*\d{3,4}\s*\|\s*[\d.]+-?[\dXx]', texto)
                and ('CAIXA' in texto or 'SALDO ANTERIOR' in texto))


_CX_LIN = re.compile(r'^\s*(\d{2})/(\d{2})/(\d{4})\s+(\d+)\s+(.+?)\s+(' + _MONEY + r')\s*([CD])\s+(' + _MONEY + r')\s*([CD])\s*$')
_CX_ANT = re.compile(r'^\s*(?:\d+\s+)?SALDO ANTERIOR\s+' + _MONEY + r'\s*[CD]?\s+(' + _MONEY + r')\s*([CD])\s*$')


def caixa(raw: bytes) -> dict:
    pags = texto_paginas(raw)
    txt = '\n'.join(pags)
    cab = re.search(r'Conta:\s*(\d{3,5})\s*\|\s*(\d{3,4})\s*\|\s*([\d.]+-?[\dXx])', txt)
    if not cab:
        raise LeituraBloqueada('CAIXA: cabeçalho "Conta: agência | operação | conta" não encontrado')
    agencia, operacao, conta = cab.groups()
    cli = re.search(r'Cliente:\s*(.+)', txt)
    nome = cli.group(1).strip() if cli else ''
    mes = re.search(r'M[êe]s:\s*([A-Za-zçÇãâéêíóôú]+)/(\d{4})', txt)
    per = re.search(r'Per[ií]odo:\s*(\d{1,2})\s*-\s*(\d{1,2})', txt)
    ini = fim = None
    if mes:
        import unicodedata
        m = MESES.get(unicodedata.normalize('NFKD', mes.group(1).lower()).encode('ascii', 'ignore').decode())
        if m:
            a = int(mes.group(2)); d1, d2 = (int(per.group(1)), int(per.group(2))) if per else (1, 31)
            import calendar
            d2 = min(d2, calendar.monthrange(a, m)[1])
            ini, fim = f'{a:04d}-{m:02d}-{d1:02d}', f'{a:04d}-{m:02d}-{d2:02d}'
    saldo = None; rows = []; fora = []; recusadas = []; falhas = []; diarios = []; seen = Counter(); conferidas = 0
    for pi, pg in enumerate(pags, 1):
        for ln in pg.split('\n'):
            s = ln.strip()
            if not s:
                continue
            ma = _CX_ANT.match(s)
            if ma:
                saldo = _d(ma.group(1)) * (1 if ma.group(2) == 'C' else -1)
                continue
            m = _CX_LIN.match(s)
            if not m:
                if re.match(r'^\d{2}/\d{2}/\d{4}\b', s) and re.search(_MONEY, s):
                    recusadas.append((pi, s[:70]))
                continue
            dd, mm, aa, doc, hist, val, dc, sal, sdc = m.groups()
            data = f'{aa}-{mm}-{dd}'
            v = _d(val) * (1 if dc == 'C' else -1)
            impresso = _d(sal) * (1 if sdc == 'C' else -1)
            hist = re.sub(r'\s+', ' ', hist).strip()
            if hist.upper() == 'SALDO DIA':
                if v != 0:
                    recusadas.append((pi, s[:70])); continue
                if saldo is not None and impresso != saldo:
                    falhas.append(f'{dd}/{mm}: saldo do dia {_fmt(impresso)} × calculado {_fmt(saldo)}')
                diarios.append({'data': data, 'valor': _br(impresso), 'pagina': pi})
                continue
            if v == 0:
                recusadas.append((pi, s[:70] + ' (valor zero)')); continue
            if saldo is not None:
                saldo += v
                if saldo != impresso:
                    falhas.append(f'{dd}/{mm} {hist} {_fmt(v)}: saldo impresso {_fmt(impresso)} × calculado {_fmt(saldo)}')
                    saldo = impresso
                else:
                    conferidas += 1
            else:
                saldo = impresso
            r = {'data': data, 'descricao': hist, 'favorecido': '', 'cnpj_cpf': '', 'documento': doc, 'valor': _br(v),
                 'referencia': _ref(conta, data, f'{hist}|{doc}', v, seen), 'natureza': 'C' if v > 0 else 'D', 'banco': 'CAIXA',
                 'conta_bancaria': conta, 'estorno': 'SIM' if re.search(r'\bEST(ORNO)?\b', hist.upper()) else 'NAO', 'pagina': pi}
            if (ini and data < ini) or (fim and data > fim):
                fora.append(r)
            else:
                rows.append(r)
    if recusadas and (falhas or not conferidas):
        raise LeituraBloqueada(f'CAIXA: {plur(len(recusadas), "linha", "linhas")} com data e valor fora do layout; leitura bloqueada. '
                               f'Exemplo: página {recusadas[0][0]}, "{recusadas[0][1]}"')
    if falhas:
        raise LeituraBloqueada(f'CAIXA: o saldo impresso não fecha em {plur(len(falhas), "linha", "linhas")} ({falhas[0]}); '
                               'leitura bloqueada para não perder ou trocar lançamento')
    if not rows:
        raise LeituraBloqueada('CAIXA: nenhum lançamento dentro do período do extrato')
    datas = [r['data'] for r in rows]
    fech = [x for x in diarios if not fim or x['data'] <= fim]
    avisos = [f'Saldo conferido linha a linha: {conferidas} lançamentos fecham com o saldo impresso pelo banco.',
              f'{plur(len(diarios), "linha", "linhas")} "SALDO DIA" (valor zero) usadas só como conferência, não como lançamento.']
    if fora:
        avisos.append(f'{plur(len(fora), "lançamento", "lançamentos")} fora do período do extrato ({", ".join(sorted({x["data"][8:10] + "/" + x["data"][5:7] for x in fora}))}) '
                      'não foram importados: entram com o extrato do mês deles.')
    if recusadas:          # v3.0.180: o saldo fecha sem elas
        avisos.insert(0, f'ATENÇÃO: {plur(len(recusadas), "linha não entendida ficou", "linhas não entendidas ficaram")} fora (página {recusadas[0][0]}: "{recusadas[0][1]}"). O saldo fecha linha a linha, então nenhum lançamento ficou de fora: confira a prévia e siga se estiver certo.')
    if 'não estão disponíveis' in txt:
        avisos.append('O banco avisa no extrato: "Os lançamentos de extrato não estão disponíveis" (mensagem 661). Confira se o período está completo.')
    avisos.append('O banco abrevia o nome do titular; a conta (agência, operação e número com dígito) identifica a empresa.')
    return {'kind': 'bank', 'rows': rows, 'metadata': {
        'bank': 'CAIXA', 'compe': '104', 'branch': agencia, 'account': conta, 'operacao': operacao, 'company_detected': nome,
        'nome_abreviado_pelo_banco': True, 'cnpj': '', 'start': ini or min(datas), 'end': fim or max(datas),
        'competences': sorted({d[:7] for d in datas}), 'count': len(rows), 'daily_balances': fech,
        'saldo_anterior': None, 'saldo_final': {'data': fech[-1]['data'], 'valor': fech[-1]['valor']} if fech else None,
        'netMovement': _br(sum((_d(r['valor']) for r in rows), Decimal(0))), 'reversals': sum(r['estorno'] == 'SIM' for r in rows),
        'excluded_out_of_period': len(fora), 'adapter': 'caixa_extrato_periodo_v1', 'warnings': avisos}}


# ============================================================================================ SAFRA

def is_safra(texto: str) -> bool:
    return 'Banco Safra' in texto and bool(re.search(r'Extrato de Movimenta[çc][ãa]o', texto)) and bool(re.search(r'AG:\s*\d+\s*\|\s*CONTA:', texto))


_SF_ABRE = re.compile(r'^(\d{2})/(\d{2})\s+(.*)$')
_SF_VAL = re.compile(r'(?:^|\s)(-?' + _MONEY + r')\s*$')
_SF_SALDO = re.compile(r'^SALDO (TOTAL|APLIC AUTOMATICA|CONTA CORRENTE)$')
_SF_FIM_TAB = re.compile(r'^(Banco Safra S/A|CENTRAL DE SUPORTE)')


def safra(raw: bytes) -> dict:
    pags = texto_paginas(raw)
    if not pags:
        raise LeituraBloqueada('SAFRA: PDF sem páginas')
    p1 = pags[0]
    cab = re.search(r'CNPJ:\s*([\d./-]+)\s*\|\s*AG:\s*(\d+)\s*\|\s*CONTA:\s*([\d.]+-?[\dXx])', p1)
    per = re.search(r'Per[ií]odo de\s*(\d{2})/(\d{2})/(\d{4})\s*a\s*(\d{2})/(\d{2})/(\d{4})', p1)
    if not cab or not per:
        raise LeituraBloqueada('SAFRA: cabeçalho (CNPJ | AG | CONTA) ou período não encontrado na 1ª página')
    raiz, agencia, conta = cab.groups()
    raiz = re.sub(r'\D', '', raiz)[-8:]
    nm = re.search(r'Extrato de Movimenta[çc][ãa]o\s+(.+)', p1)
    nome = nm.group(1).strip() if nm else ''
    d1, m1, a1, d2, m2, a2 = per.groups()
    ini, fim = f'{a1}-{m1}-{d1}', f'{a2}-{m2}-{d2}'

    def ano(mes: str) -> str:            # período que vira o ano (ex.: 15/12/2025 a 15/01/2026)
        return a1 if (a1 == a2 or int(mes) >= int(m1)) else a2

    registros = []                        # (data, texto, página)
    aberto = None; soltas = 0; quebrados = []; soltos_sf = []; zeros_sf = []
    for pi, pg in enumerate(pags, 1):
        linhas = [l.strip() for l in pg.split('\n')]
        try:
            ix = next(i for i, l in enumerate(linhas) if l.startswith('Data Lançamento') or l.startswith('Data Lancamento'))
        except StopIteration:
            if any(_SF_ABRE.match(l) for l in linhas):
                raise LeituraBloqueada(f'SAFRA: página {pi} tem lançamentos mas não tem o cabeçalho da tabela; layout mudou')
            continue
        for l in linhas[ix + 1:]:
            if _SF_FIM_TAB.match(l):
                break
            if not l:
                continue
            m = _SF_ABRE.match(l)
            if m:
                if aberto:
                    quebrados.append((aberto[2], aberto[1][:70]))
                aberto = [f'{ano(m.group(2))}-{m.group(2)}-{m.group(1)}', m.group(3).strip(), pi, '']
            elif aberto:
                aberto[1] += ' ' + l
            elif registros and not _SF_VAL.search(l) and not re.search(_MONEY, l):
                # continuação do favorecido (CPF/CNPJ) que caiu no topo da página seguinte, depois do valor
                registros[-1][3] += ' ' + l; soltas += 1
                continue
            else:
                soltos_sf.append((pi, l[:60]))          # v3.0.180: decide depois da prova dos saldos do dia
                continue
            if _SF_VAL.search(aberto[1]):
                registros.append(aberto); aberto = None
    if aberto:
        quebrados.append((aberto[2], aberto[1][:70]))
    if quebrados:
        raise LeituraBloqueada(f'SAFRA: {plur(len(quebrados), "lançamento", "lançamentos")} sem valor no fim; leitura bloqueada. '
                               f'Exemplo: página {quebrados[0][0]}, "{quebrados[0][1]}"')
    saldos = defaultdict(dict); movs = []
    for data, texto, pi, extra in registros:
        mv = _SF_VAL.search(texto)
        v = _d(mv.group(1).lstrip('-')) * (-1 if mv.group(1).startswith('-') else 1)
        desc = re.sub(r'\s+', ' ', texto[:mv.start()] + texto[mv.end():] + extra).strip()
        ms = _SF_SALDO.match(desc)
        if ms:
            saldos[data][ms.group(1)] = v; continue
        if v == 0:
            zeros_sf.append(f'{data[8:10]}/{data[5:7]} "{desc[:40]}"')     # v3.0.180: não movimenta o saldo
            continue
        movs.append((data, desc, v, pi))
    # prova: saldos de cada dia
    falhas = []; dias = sorted(saldos)
    for d in dias:
        s = saldos[d]
        if {'TOTAL', 'CONTA CORRENTE', 'APLIC AUTOMATICA'} <= s.keys() and s['TOTAL'] != s['CONTA CORRENTE'] + s['APLIC AUTOMATICA']:
            falhas.append(f'{d[8:10]}/{d[5:7]}: saldo total {_fmt(s["TOTAL"])} ≠ conta corrente + aplicação')
    por_dia = defaultdict(Decimal)
    for d, _, v, _ in movs:
        por_dia[d] += v
    conferidos = 0; anterior = None
    for d in dias:
        cc = saldos[d].get('CONTA CORRENTE')
        if cc is None:
            continue
        movs_entre = sum((v for dd, v in por_dia.items() if (anterior is None or dd > anterior[0]) and dd <= d), Decimal(0))
        if anterior is not None:
            if anterior[1] + movs_entre != cc:
                falhas.append(f'{d[8:10]}/{d[5:7]}: saldo {_fmt(cc)} × calculado {_fmt(anterior[1] + movs_entre)}')
            else:
                conferidos += 1
        anterior = (d, cc)
    sem_saldo = sorted({d for d in por_dia if d not in saldos})
    if falhas:
        raise LeituraBloqueada(f'SAFRA: o saldo do dia não fecha em {plur(len(falhas), "dia", "dias")} ({falhas[0]}); '
                               'leitura bloqueada para não perder ou trocar lançamento')
    if not movs:
        raise LeituraBloqueada('SAFRA: nenhum lançamento reconhecido')
    # ordem cronológica (o banco imprime do mais novo para o mais antigo)
    movs.reverse()
    movs.sort(key=lambda x: x[0])
    seen = Counter(); rows = []
    for d, desc, v, pi in movs:
        fav = re.sub(r'^(PIX RECEBIDO SAFRAPAY|PIX RECEBIDO|PIX ENVIADO|TED RECEBIDA|TED ENVIADA|TRANSF(?:ERENCIA)? RECEBIDA)\s*', '', desc)
        doc = re.search(r'(\d{1,3}(?:\.\d{3}){2,3}\s?\d{2}|\d{8}/\d{4}\s?\d{2})\s*$', desc)
        rows.append({'data': d, 'descricao': desc, 'favorecido': fav if fav != desc else '', 'cnpj_cpf': re.sub(r'\s', '', doc.group(1)) if doc else '',
                     'valor': _br(v), 'referencia': _ref(conta, d, desc, v, seen), 'natureza': 'C' if v > 0 else 'D', 'banco': 'SAFRA',
                     'conta_bancaria': conta, 'estorno': 'SIM' if 'ESTORNO' in desc.upper() else 'NAO', 'pagina': pi})
    fora = [r for r in rows if r['data'] < ini or r['data'] > fim]
    atencao_sf = []
    if soltos_sf or zeros_sf or fora:
        if not conferidos:
            raise LeituraBloqueada('SAFRA: há texto fora de lançamento, lançamento zerado ou data fora do período, e o extrato não traz '
                                   'saldos do dia para provar que nada faltou; leitura bloqueada')
        if soltos_sf:
            atencao_sf.append(f'{plur(len(soltos_sf), "trecho com valor ficou", "trechos com valor ficaram")} fora (página {soltos_sf[0][0]}: "{soltos_sf[0][1]}")')
        if zeros_sf:
            atencao_sf.append(f'{plur(len(zeros_sf), "lançamento de valor zero ficou", "lançamentos de valor zero ficaram")} fora ({zeros_sf[0]})')
        if fora:
            atencao_sf.append(f'{plur(len(fora), "lançamento tem data fora", "lançamentos têm data fora")} do período {d1}/{m1}/{a1}–{d2}/{m2}/{a2}')
    diarios = [{'data': d, 'valor': _br(saldos[d]['CONTA CORRENTE'])} for d in dias if 'CONTA CORRENTE' in saldos[d]]
    avisos = [f'Saldos diários conferidos: {conferidos} de {max(len(diarios) - 1, 0)} dias fecham com o saldo do dia anterior + lançamentos '
              '(o 1º dia não tem saldo anterior impresso).',
              'Saldo total = conta corrente + aplicação automática conferido em todos os dias com saldo.']
    if atencao_sf:
        avisos.insert(0, 'ATENÇÃO: ' + '; '.join(atencao_sf) + '. Os saldos do dia fecham, então nenhum lançamento ficou de fora: confira a prévia e siga se estiver certo.')
    if sem_saldo:
        avisos.append(f'{plur(len(sem_saldo), "dia", "dias")} com lançamento sem saldo impresso: conferidos junto com o dia seguinte.')
    if soltas:
        avisos.append(f'{plur(soltas, "complemento", "complementos")} (CPF/CNPJ do favorecido) que passaram para a página seguinte foram juntados ao lançamento.')
    aplic = [r for r in rows if re.search(r'APLICACAO|RESGATE', r['descricao'].upper())]
    if aplic:
        avisos.append(f'{plur(len(aplic), "movimento", "movimentos")} de aplicação/resgate automático (CDB): são transferência para a aplicação, não receita nem despesa.')
    return {'kind': 'bank', 'rows': rows, 'metadata': {
        'bank': 'SAFRA', 'compe': '422', 'branch': agencia, 'account': conta, 'cnpj': '', 'cnpj_raiz': raiz, 'company_detected': nome,
        'start': ini, 'end': fim, 'competences': sorted({r['data'][:7] for r in rows}), 'count': len(rows), 'daily_balances': diarios,
        'saldo_anterior': None, 'saldo_final': diarios[-1] if diarios else None,
        'saldo_aplicacao_final': _br(saldos[dias[-1]]['APLIC AUTOMATICA']) if dias and 'APLIC AUTOMATICA' in saldos[dias[-1]] else None,
        'netMovement': _br(sum((_d(r['valor']) for r in rows), Decimal(0))), 'reversals': sum(r['estorno'] == 'SIM' for r in rows),
        'adapter': 'safra_extrato_movimentacao_v1', 'warnings': avisos}}


# ============================================================================================ despacho

def ler(raw: bytes):
    """Devolve o resultado se o PDF for CAIXA ou SAFRA; None se não for (o fluxo normal continua)."""
    ini = '\n'.join(texto_paginas(raw, 2))
    if is_caixa(ini):
        return caixa(raw)
    if is_safra(ini):
        return safra(raw)
    return None


def identificar(raw: bytes):
    ini = '\n'.join(texto_paginas(raw, 2))
    if is_caixa(ini):
        return {'kind': 'bank', 'name': 'Extrato CAIXA PDF (Extrato por período)', 'confidence': 'CABEÇALHO'}
    if is_safra(ini):
        return {'kind': 'bank', 'name': 'Extrato Safra PDF (Extrato de Movimentação)', 'confidence': 'CABEÇALHO'}
    return None
