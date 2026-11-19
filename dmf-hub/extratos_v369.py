"""v3.0.69: extratos em PDF de Banco do Brasil (Consultas › Extrato de conta corrente), Banco do Nordeste (Extrato de
Conta Corrente no período) e Santander (Internet Banking Empresarial, com colunas Documento e Saldo).

Cada leitor só aceita o arquivo se o saldo fechar: saldo anterior + cada lançamento = cada saldo impresso pelo banco.
Linha com data e valor fora do layout bloqueia a leitura. Extrato que acaba antes do fim do período (o internet
banking do Santander corta a impressão em 500 lançamentos) é bloqueado como incompleto — a não ser que seja juntado
com o pedaço que falta (zip com as partes; ver `juntar`).
"""
from __future__ import annotations

import calendar
import re
from datetime import date, datetime
from decimal import Decimal

from bancos_v3031 import LeituraBloqueada, texto_paginas

Z = Decimal('0')
DT = r'\d{2}/\d{2}/\d{4}'
VAL = r'[\d.]+,\d{2}'


def _d(s) -> Decimal:
    s = str(s).replace(' ', '')
    neg = s.startswith('-')
    v = Decimal(s.lstrip('-').replace('.', '').replace(',', '.'))
    return -v if neg else v


def _br(v: Decimal) -> str:
    s = f'{abs(v):,.2f}'.replace(',', 'X').replace('.', ',').replace('X', '.')
    return ('-' if v < 0 else '') + s


def _iso(s: str) -> str:
    return datetime.strptime(s, '%d/%m/%Y').date().isoformat()


def _ultimo(ano: int, mes: int) -> str:
    return date(ano, mes, calendar.monthrange(ano, mes)[1]).isoformat()


def _plur(n, a, b):
    return f'{n} {a if n == 1 else b}'


def _resultado(banco, compe, agencia, conta, nome, ini, fim, rows, saldo_ini, saldo_fim, conferidas, avisos, adapter, diarios):
    datas = [r['data'] for r in rows]
    meta = {'bank': banco, 'compe': compe, 'branch': agencia, 'account': conta, 'company_detected': nome, 'cnpj': '',
            'start': ini, 'end': fim, 'competences': sorted({d[:7] for d in datas}), 'count': len(rows),
            'daily_balances': diarios, 'saldo_anterior': {'data': ini, 'valor': _br(saldo_ini)},
            'saldo_inicial': {'data': ini, 'valor': _br(saldo_ini)},
            'saldo_final': {'data': max(datas) if datas else fim, 'valor': _br(saldo_fim)},
            'netMovement': _br(sum((_d(r['valor']) for r in rows), Z)), 'reversals': sum(r['estorno'] == 'SIM' for r in rows),
            'adapter': adapter,
            'warnings': [f'Saldo conferido: saldo anterior {_br(saldo_ini)} + {_plur(len(rows), "lançamento", "lançamentos")} = '
                         f'{_plur(conferidas, "saldo impresso", "saldos impressos")} pelo banco (o último, {_br(saldo_fim)}).'] + avisos}
    return {'kind': 'bank', 'rows': rows, 'metadata': meta}


def _linha(data, desc, valor, banco, conta, pagina, doc='', extra=None):
    r = {'data': data, 'descricao': re.sub(r'\s+', ' ', desc).strip(), 'valor': _br(valor), 'natureza': 'C' if valor > 0 else 'D',
         'documento': doc, 'banco': banco, 'conta_bancaria': conta, 'pagina': pagina,
         'estorno': 'SIM' if re.search(r'\bESTORNO\b|\bEST\b', desc.upper()) else 'NAO'}
    r['referencia'] = f'{banco}|{data}|{doc}|{valor}'
    if extra:
        r.update(extra)
    return r


# ====================================================================== Banco do Brasil

def is_bb_consulta(t: str) -> bool:
    # v3.0.94: há versão da tela que quebra "Dt. balancete" e "Período do extrato" em duas linhas
    return 'Extrato de conta corrente' in t and bool(re.search(r'Dt\.\s*balancete', t)) and bool(re.search(r'Período do\s*extrato', t))


_BB = re.compile(rf'^({DT})(?: ({DT}))? (\d{{4}}) (\d{{5}}) ?(\d{{3}}) (.+?)(?: ([\d.]+))? ({VAL}) ([DC])(?: ({VAL}) ([DC]))?$')   # v3.0.94: lote e histórico podem vir separados


def bb_consulta(pages: list[str]) -> dict:
    txt = '\n'.join(pages)
    ag = re.search(r'Agência\s+([\d-]+)', txt)
    ct = re.search(r'Conta corrente\s+(\d+-[\dXx])\s*(.*)', txt)
    per = re.search(r'Período do\s*extrato\s+(\d{2})\s*/\s*(\d{4})', txt)
    # v3.0.94: "Período do extrato de 01 / 10 / 2026 até 31 / 10 / 2026" (datas completas)
    per2 = re.search(r'Período do\s*extrato\s*de\s*(\d{2})\s*/\s*(\d{2})\s*/\s*(\d{4})\s*até\s*(\d{2})\s*/\s*(\d{2})\s*/\s*(\d{4})', txt)
    if not (ag and ct and (per or per2)):
        raise LeituraBloqueada('Banco do Brasil: cabeçalho sem agência, conta ou período; leitura bloqueada')
    if per2:
        ini, fim = f'{per2.group(3)}-{per2.group(2)}-{per2.group(1)}', f'{per2.group(6)}-{per2.group(5)}-{per2.group(4)}'
    else:
        mes, ano = int(per.group(1)), int(per.group(2))
        ini, fim = f'{ano:04d}-{mes:02d}-01', _ultimo(ano, mes)
    conta = ct.group(1)
    rows, recusadas, falhas, diarios = [], [], [], []
    saldo_ini = saldo = None
    conferidas, fim_lido, atual = 0, False, None
    for pi, pg in enumerate(pages, 1):
        for ln in pg.splitlines():
            ln = ln.strip()
            if fim_lido or not ln:
                continue
            if not re.match(rf'^{DT} ', ln):
                if atual is not None and not re.match(r'^(Lançamentos|Dt\.|balancete$|movimento Ag|extrato$|\d{2}/\d{2}/\d{4},? \d{2}:\d{2}|https?://|Visualizar Pix|Consultas - |Cliente - |Agência |Conta corrente |Período do|G\d{10,}|-{10,}|Transação efetuada)', ln):
                    atual['complemento'] = (atual.get('complemento', '') + ' ' + ln).strip()
                continue
            m = _BB.match(ln)
            if not m:
                if re.search(rf'{VAL} [DC]', ln):
                    recusadas.append((pi, ln))
                continue
            dt, dtmov, _ag, lote, cod, hist, doc, val, dc, sal, sdc = m.groups()
            v = _d(val) * (1 if dc == 'C' else -1)
            if re.match(r'(?i)saldo anterior', hist):
                saldo_ini = saldo = v
                continue
            if cod == '999' or re.match(r'S A L D O', hist):
                if saldo is None or v != saldo:
                    falhas.append(f'saldo final impresso {_br(v)} x calculado {_br(saldo or Z)}')
                conferidas += 1
                fim_lido = True
                continue
            if saldo is None:
                raise LeituraBloqueada('Banco do Brasil: o extrato não traz o "Saldo Anterior"; leitura bloqueada')
            saldo += v
            atual = _linha(_iso(dt), hist, v, 'BANCO DO BRASIL', conta, pi, doc or '',
                           {'codigo_historico': cod, 'lote': lote, **({'data_movimento': _iso(dtmov)} if dtmov else {})})
            rows.append(atual)
            if sal:
                s = _d(sal) * (1 if sdc == 'C' else -1)
                if s != saldo:
                    falhas.append(f'{dt}: impresso {_br(s)} x calculado {_br(saldo)}')
                conferidas += 1
                diarios.append({'data': atual['data'], 'valor': _br(s)})
    for r in rows:                                      # o nome de quem pagou/recebeu vem na linha de baixo
        if r.get('complemento'):
            r['favorecido'] = re.sub(r'^(\d{2}/\d{2} \d{2}:\d{2} )?[\d./-]{11,18} ', '', r['complemento']).strip()
            r['descricao'] = f'{r["descricao"]} {r["complemento"]}'
    # v3.0.180: só a prova de saldo bloqueia; o resto vira ATENÇÃO na prévia (quem decide é o usuário)
    atencao = []
    if recusadas:
        if not conferidas:
            raise LeituraBloqueada(f'Banco do Brasil: {_plur(len(recusadas), "linha", "linhas")} com valor fora do layout '
                                   f'(página {recusadas[0][0]}: "{recusadas[0][1][:80]}") e sem saldo impresso para conferir; leitura bloqueada')
        atencao.append(f'{_plur(len(recusadas), "linha não entendida ficou", "linhas não entendidas ficaram")} fora (página {recusadas[0][0]}: "{recusadas[0][1][:60]}")')
    if not fim_lido:
        raise LeituraBloqueada('Banco do Brasil: o extrato não chega à linha final de saldo ("S A L D O"): arquivo incompleto')
    if falhas:
        raise LeituraBloqueada(f'Banco do Brasil: o saldo não fecha ({falhas[0]}); leitura bloqueada')
    if not rows:
        raise LeituraBloqueada('Banco do Brasil: nenhum lançamento no período')
    fora = [r for r in rows if not ini <= r['data'] <= fim]
    if fora:
        atencao.append(f'{_plur(len(fora), "lançamento tem data fora", "lançamentos têm data fora")} do período do extrato')
    avisos = ['Aplicações e resgates automáticos (BB Rende Fácil) são lançamentos do extrato: entram como estão.'] \
        if any('Rende F' in r['descricao'] for r in rows) else []
    if atencao:
        avisos.insert(0, 'ATENÇÃO: ' + '; '.join(atencao) + '. O saldo fecha linha a linha, então nenhum lançamento ficou de fora: confira a prévia e siga se estiver certo.')
    avisos.append('O BB abrevia o nome do titular ("COM DE T L"): a agência e a conta com dígito identificam a empresa.')
    res = _resultado('BANCO DO BRASIL', '001', ag.group(1), conta, '', ini, fim, rows, saldo_ini, saldo,
                     conferidas, avisos, 'bb_consulta_conta_corrente_v1', diarios)
    res['metadata']['titular_impresso'] = ct.group(2).strip()
    return res


# ====================================================================== Banco do Nordeste

def is_bnb(t: str) -> bool:
    return 'Extrato de Conta Corrente - no período' in t and 'Detalhamento do Extrato' in t and 'Agência/Conta Corrente' in t


_BNB = re.compile(rf'^({DT})(?: (.*?))? (\d+) (- )?({VAL}) (-\s?)?({VAL})$')


def bnb(pages: list[str]) -> dict:
    recusadas_bnb = []
    txt = '\n'.join(pages)
    cab = re.search(r'Agência/Conta Corrente:\s*\n?\s*(\d+)\s*-\s*(.*?)/(\d[\d-]*)', txt)
    per = re.search(rf'Saldo Anterior:.*?\n\s*R\$\s*(-?\s?{VAL})\s+({DT})\s+({DT})', txt)
    tit = re.search(r'Titular:\s*\n?\s*(.+)', txt)
    if not (cab and per):
        raise LeituraBloqueada('Banco do Nordeste: cabeçalho sem agência/conta ou sem saldo anterior e período; leitura bloqueada')
    ini, fim = _iso(per.group(2)), _iso(per.group(3))
    conta = cab.group(3)
    saldo_ini = saldo = _d(per.group(1))
    linhas = []                                         # ('mov', match, página) | ('txt', texto)
    dentro, acabou = False, False
    for pi, pg in enumerate(pages, 1):
        for ln in pg.splitlines():
            ln = ln.strip()
            if acabou or not ln:
                continue
            if ln.startswith('Data Histórico Documento'):
                dentro = True
                continue
            if ln.startswith('Detalhamento do Saldo'):
                acabou = True
                continue
            if not dentro:
                continue
            m = _BNB.match(ln)
            if m:
                linhas.append(('mov', m, pi))
            elif re.match(rf'^{DT}\b', ln) and re.search(VAL, ln):
                recusadas_bnb.append((pi, ln[:80]))          # v3.0.180: decide depois da prova de saldo
            else:
                linhas.append(('txt', ln, pi))
    if not acabou:
        raise LeituraBloqueada('Banco do Nordeste: o extrato não chega ao "Detalhamento do Saldo": arquivo incompleto')
    # o histórico de várias linhas fica centrado na linha dos valores: metade em cima, metade embaixo
    movs = [i for i, x in enumerate(linhas) if x[0] == 'mov']
    antes = {}
    prev, ant = -1, 0
    for k, i in enumerate(movs):
        txts = [linhas[j][1] for j in range(prev + 1, i)]
        depois_do_anterior = txts[:ant] if k else []
        antes[i] = txts[len(depois_do_anterior):]
        if k:
            antes[movs[k - 1]] = (antes[movs[k - 1]], depois_do_anterior)
        ant = len(antes[i])
        prev = i
    if movs:
        antes[movs[-1]] = (antes[movs[-1]], [linhas[j][1] for j in range(movs[-1] + 1, len(linhas))])
    rows, falhas, conferidas = [], [], 0
    for i in movs:
        _, m, pi = linhas[i]
        dt, meio, doc, neg, val, sneg, sal = m.groups()
        cima, baixo = antes[i] if isinstance(antes[i], tuple) else (antes[i], [])
        hist = ' '.join(cima + ([meio] if meio else []) + baixo)
        v = _d(val) * (-1 if neg else 1)
        saldo += v
        s = _d(sal) * (-1 if sneg else 1)
        if s != saldo:
            falhas.append(f'{dt}: impresso {_br(s)} x calculado {_br(saldo)}')
        conferidas += 1
        rows.append(_linha(_iso(dt), hist, v, 'BANCO DO NORDESTE', conta, pi, doc))
    if falhas:
        raise LeituraBloqueada(f'Banco do Nordeste: o saldo não fecha ({falhas[0]}); leitura bloqueada')
    if not rows:
        raise LeituraBloqueada('Banco do Nordeste: nenhum lançamento no período')
    atencao = []
    if recusadas_bnb:
        atencao.append(f'{_plur(len(recusadas_bnb), "linha não entendida ficou", "linhas não entendidas ficaram")} fora (página {recusadas_bnb[0][0]}: "{recusadas_bnb[0][1][:60]}")')
    fora = [r for r in rows if not ini <= r['data'] <= fim]
    if fora:
        atencao.append(f'{_plur(len(fora), "lançamento tem data fora", "lançamentos têm data fora")} do período do extrato')
    avisos = ['O "Detalhamento do Saldo" no fim do PDF é o saldo do dia da emissão, não do período: não entra.']
    if atencao:
        avisos.insert(0, 'ATENÇÃO: ' + '; '.join(atencao) + '. O saldo fecha linha a linha, então nenhum lançamento ficou de fora: confira a prévia e siga se estiver certo.')
    if any('FUNDO BN' in r['descricao'] or 'RESGATE FUNDOS' in r['descricao'] for r in rows):
        avisos.append('Aplicações e resgates automáticos (Fundo BN) são lançamentos do extrato: entram como estão.')
    return _resultado('BANCO DO NORDESTE', '004', cab.group(1), conta, tit.group(1).strip() if tit else '', ini, fim, rows,
                      saldo_ini, saldo, conferidas, avisos, 'bnb_extrato_periodo_v1', [])


# ====================================================================== Santander (Internet Banking Empresarial)

def is_santander_doc(t: str) -> bool:
    return 'Internet Banking Empresarial' in t and re.search(r'Data\s+Histórico\s+Documento\s+Valor \(R\$\)\s+Saldo \(R\$\)', t) is not None


_SAN = re.compile(rf'^({DT}) (.+?) (\d{{6}}) (-?{VAL})(?: (-?{VAL}))?$')
_SAN_ANT = re.compile(rf'^({DT}) SALDO ANTERIOR (-?{VAL})$')
_MESES = {m: i for i, m in enumerate(('Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'), 1)}
LIMITE_SANTANDER = 500


def _periodo_santander(txt):
    m = re.search(r'Períodos:\s*\w{3} (\w{3}) (\d{2}) .*?(\d{4})\s*a\s*\w{3} (\w{3}) (\d{2}) .*?(\d{4})', txt, re.S)
    if not m or m.group(1) not in _MESES or m.group(4) not in _MESES:
        return None, None
    return (date(int(m.group(3)), _MESES[m.group(1)], int(m.group(2))).isoformat(),
            date(int(m.group(6)), _MESES[m.group(4)], int(m.group(5))).isoformat())


def santander_doc(pages: list[str], permitir_incompleto: bool = False) -> dict:
    txt = '\n'.join(pages)
    cab = re.search(r'(?m)^(.+?)\s+Agência:\s*(\d+)\s+Conta:\s*(\d+)', txt)
    if not cab:
        raise LeituraBloqueada('Santander: cabeçalho sem agência e conta; leitura bloqueada')
    pini, pfim = _periodo_santander(txt)
    rows, falhas, recusadas, pix_sinal = [], [], [], []
    saldo_ini = saldo = None
    conferidas, diarios = 0, []
    for pi, pg in enumerate(pages, 1):
        for ln in pg.splitlines():
            ln = ln.strip()
            a = _SAN_ANT.match(ln)
            if a:
                if saldo is not None:
                    raise LeituraBloqueada('Santander: mais de um "SALDO ANTERIOR" no arquivo; leitura bloqueada')
                saldo_ini = saldo = _d(a.group(2))
                continue
            m = _SAN.match(ln)
            if not m:
                if re.match(rf'^{DT} ', ln) and re.search(VAL, ln):
                    recusadas.append((pi, ln))
                continue
            if saldo is None:
                raise LeituraBloqueada('Santander: lançamento antes do "SALDO ANTERIOR"; leitura bloqueada')
            dt, hist, doc, val, sal = m.groups()
            v = _d(val)
            saldo += v
            if sal:
                if _d(sal) != saldo:
                    falhas.append(f'{dt}: impresso {sal} x calculado {_br(saldo)}')
                conferidas += 1
                diarios.append({'data': _iso(dt), 'valor': sal})
            if (hist.upper().startswith('PIX ENVIADO') and v > 0) or (hist.upper().startswith('PIX RECEBIDO') and v < 0):
                pix_sinal.append(f'{dt}: sinal do Pix diferente do esperado em "{hist[:40]}"')
            rows.append(_linha(_iso(dt), hist, v, 'SANTANDER', cab.group(3), pi, doc))
    if falhas:
        raise LeituraBloqueada(f'Santander: o saldo não fecha ({falhas[0]}); leitura bloqueada')
    atencao_st = []
    if recusadas:
        if not conferidas:
            raise LeituraBloqueada(f'Santander: {_plur(len(recusadas), "linha", "linhas")} com valor fora do layout '
                                   f'(página {recusadas[0][0]}: "{recusadas[0][1][:80]}") e sem saldo para conferir; leitura bloqueada')
        atencao_st.append(f'{_plur(len(recusadas), "linha não entendida ficou", "linhas não entendidas ficaram")} fora (página {recusadas[0][0]}: "{recusadas[0][1][:60]}")')
    atencao_st += pix_sinal[:3]
    if not rows:
        raise LeituraBloqueada('Santander: nenhum lançamento no período')
    ultimo = max(r['data'] for r in rows)
    ini, fim = pini or min(r['data'] for r in rows), pfim or ultimo
    incompleto = None
    if len(rows) == LIMITE_SANTANDER and ultimo < fim:          # o internet banking imprime no máximo 500
        incompleto = (f'O Santander imprimiu só os primeiros {len(rows)} lançamentos (o internet banking corta em '
                      f'{LIMITE_SANTANDER}): o arquivo vai até {ultimo[8:]}/{ultimo[5:7]}, mas o período pedido acaba em '
                      f'{fim[8:]}/{fim[5:7]}.')
        if not permitir_incompleto:
            raise LeituraBloqueada(incompleto + ' Nada foi importado. Emita de novo em duas partes (ex.: 01 a 15 e 16 ao fim do '
                                   'mês) e importe as duas juntas num zip, ou use o OFX do Santander.')
    avisos = []
    if diarios and diarios[-1]['valor'] != _br(saldo):
        avisos.append('O último lançamento não traz saldo impresso: o fim do arquivo foi conferido pela soma.')
    avisos.append('O quadro "Saldo / Posição em" no fim do PDF é o saldo do dia da emissão, não do período: não entra.')
    if atencao_st:
        avisos.insert(0, 'ATENÇÃO: ' + '; '.join(atencao_st) + '. O saldo fecha linha a linha, então nenhum lançamento ficou de fora: confira a prévia e siga se estiver certo.')
    res = _resultado('SANTANDER', '033', cab.group(2), cab.group(3), cab.group(1).strip(), ini, fim if not incompleto else ultimo,
                     rows, saldo_ini, saldo, conferidas, avisos, 'santander_ibpj_documento_v1', diarios)
    if incompleto:
        res['metadata']['incompleto'] = {'ate': ultimo, 'periodo_fim': fim, 'motivo': incompleto}
    return res


# ====================================================================== entrada

def ler(raw: bytes, pages=None, permitir_incompleto: bool = False):
    """Resultado se for um dos três layouts; None se não for (o fluxo normal continua)."""
    ini = '\n'.join(texto_paginas(raw, 2))
    alvo = 'bb' if is_bb_consulta(ini) else 'bnb' if is_bnb(ini) else 'san' if 'Internet Banking Empresarial' in ini else None
    if not alvo:
        return None
    if pages is None:
        from hub_imports import _pdf_text
        pages = _pdf_text(raw)
    t = '\n'.join(pages[:2])
    if alvo == 'bb' and is_bb_consulta(t):
        return bb_consulta(pages)
    if alvo == 'bb':
        # v3.0.94: nesta versão da tela o pdfplumber embaralha o cabeçalho ("Período do / de ... até ... / extrato");
        # o texto do pypdfium (o mesmo que reconheceu o layout) mantém a ordem
        return bb_consulta(texto_paginas(raw))
    if alvo == 'bnb' and is_bnb(t):
        return bnb(pages)
    if alvo == 'san' and is_santander_doc(t):
        return santander_doc(pages, permitir_incompleto)
    return None


def identificar(raw: bytes):
    ini = '\n'.join(texto_paginas(raw, 2))
    if is_bb_consulta(ini):
        return {'kind': 'bank', 'name': 'Extrato Banco do Brasil PDF (Consultas › Extrato de conta corrente)', 'confidence': 'CABEÇALHO'}
    if is_bnb(ini):
        return {'kind': 'bank', 'name': 'Extrato Banco do Nordeste PDF (Extrato no período)', 'confidence': 'CABEÇALHO'}
    if 'Internet Banking Empresarial' in ini and re.search(r'Documento\s+Valor \(R\$\)\s+Saldo \(R\$\)', ini):
        return {'kind': 'bank', 'name': 'Extrato Santander PDF (Internet Banking Empresarial)', 'confidence': 'CABEÇALHO'}
    return None


# ====================================================================== várias partes do mesmo extrato (zip)

def juntar(pdfs: list[tuple[str, bytes]]) -> dict:
    """Partes do extrato de UMA conta (ex.: Santander cortado em 500 lançamentos, emitido de novo em dois períodos).
    Cada parte é lida e conferida sozinha; ficam em ordem de início; da parte anterior entram só os dias antes do
    início da seguinte; o saldo da anterior no fim do dia anterior tem que ser o saldo anterior da seguinte. A última
    parte não pode estar cortada. Qualquer falha bloqueia tudo."""
    partes = []
    for nome, raw in pdfs:
        try:
            r = ler(raw, permitir_incompleto=True)
        except LeituraBloqueada as e:
            raise LeituraBloqueada(f'{nome}: {e}') from e
        if r is None:
            raise LeituraBloqueada(f'{nome}: não é extrato do Banco do Brasil, Banco do Nordeste ou Santander (Internet Banking) — '
                                   'partes de extrato só podem ser juntadas nesses layouts; importe os outros arquivos soltos')
        partes.append((nome, r))
    contas = {(r['metadata']['bank'], re.sub(r'\D', '', r['metadata']['account']).lstrip('0')) for _, r in partes}
    if len(contas) != 1:
        raise LeituraBloqueada('O zip mistura extratos de contas diferentes; para juntar partes, mande só as partes de uma conta '
                               '(ou importe pelo "Importar arquivos do mês", que separa por conta)')
    partes.sort(key=lambda x: (x[1]['metadata']['start'], x[1]['metadata']['end']))
    rows, avisos = [], []
    for k, (nome, r) in enumerate(partes):
        m = r['metadata']
        prox = partes[k + 1][1]['metadata'] if k + 1 < len(partes) else None
        if prox is None:
            if m.get('incompleto'):
                raise LeituraBloqueada(f'{nome}: {m["incompleto"]["motivo"]} Falta a parte seguinte; nada foi importado.')
            rows += r['rows']
            continue
        corte = prox['start']
        fim_lido = m['incompleto']['ate'] if m.get('incompleto') else m['end']
        if corte > fim_lido and (not m.get('incompleto') and corte > _dia_seguinte(m['end'])):
            raise LeituraBloqueada(f'Falta extrato entre {m["end"]} e {corte}; nada foi importado.')
        if m.get('incompleto') and corte > fim_lido:
            raise LeituraBloqueada(f'{nome} foi cortado no dia {fim_lido[8:]}/{fim_lido[5:7]}: a parte seguinte precisa começar '
                                   'nesse dia (ou antes), para não perder os lançamentos que faltaram; nada foi importado.')
        usados = [x for x in r['rows'] if x['data'] < corte]
        saldo = _d(m['saldo_inicial']['valor']) + sum((_d(x['valor']) for x in usados), Z)
        if saldo != _d(prox['saldo_inicial']['valor']):
            raise LeituraBloqueada(f'As partes não emendam: {nome} chega a {_br(saldo)} no fim do dia anterior a {corte[8:]}/{corte[5:7]}, '
                                   f'mas a parte seguinte começa com saldo anterior {prox["saldo_inicial"]["valor"]}; nada foi importado.')
        rows += usados
        avisos.append(f'{nome}: {len(usados)} lançamentos até a véspera de {corte[8:]}/{corte[5:7]} '
                      + (f'(os {len(r["rows"]) - len(usados)} seguintes vêm da próxima parte, que traz os dias completos)' if len(usados) < len(r['rows']) else ''))
    m0, mf = partes[0][1]['metadata'], partes[-1][1]['metadata']
    res = dict(partes[-1][1])
    meta = dict(mf)
    meta.update(start=m0['start'], saldo_inicial=m0['saldo_inicial'], saldo_anterior=m0['saldo_anterior'], count=len(rows),
                competences=sorted({r['data'][:7] for r in rows}),
                netMovement=_br(sum((_d(r['valor']) for r in rows), Z)),
                daily_balances=[d for _, r in partes for d in r['metadata'].get('daily_balances') or []],
                partes=[n for n, _ in partes])
    meta.pop('incompleto', None)
    meta['warnings'] = [f'Extrato montado com {len(partes)} partes da mesma conta, emendadas pelo saldo: '
                        f'{m0["saldo_inicial"]["valor"]} + {len(rows)} lançamentos = {mf["saldo_final"]["valor"]}.'] + avisos + \
                       [w for w in mf['warnings'] if not w.startswith('Saldo conferido')]
    for i, r in enumerate(rows, 1):
        r['linha_extrato'] = i
    res['rows'], res['metadata'] = rows, meta
    return res


def _dia_seguinte(iso):
    from datetime import timedelta
    return (date.fromisoformat(iso) + timedelta(days=1)).isoformat()
