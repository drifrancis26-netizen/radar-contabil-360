"""v3.0.119: extratos em PDF do SICOOB (SISBR, "EXTRATO DE CONTA CORRENTE") e do SICREDI (Extrato do internet banking).

SICOOB: vem do fim para o começo, data dd/mm (o ano vem do "Periodo"), valor "R$ 1.234,56D/C", histórico continuado nas
linhas de baixo (pagador/recebedor do PIX), "SALDO DO DIA" a cada dia e "SALDO ANTERIOR" no fim. Conferência: saldo
anterior + movimentos de cada dia = cada SALDO DO DIA impresso, e o último = "Saldo em conta" do RESUMO.

SICREDI: em ordem, data dd/mm/aaaa, valor e saldo por linha. Conferência: saldo anterior + cada movimento = cada saldo
impresso. A seção "Lançamentos Futuros" (agendados) NÃO é movimento e fica de fora.

Qualquer linha com data e valor fora do layout, ou saldo que não fecha, bloqueia a leitura (nada é presumido).
"""
from __future__ import annotations

import re
from decimal import Decimal

from bancos_v3031 import LeituraBloqueada, texto_paginas
from extratos_v369 import _br, _d, _iso, _linha, _resultado

Z = Decimal('0')
VAL = r'\d{1,3}(?:\.\d{3})*,\d{2}'


def _cnpj_do_texto(t):
    m = re.search(r'(\d{2}\.?\d{3}\.?\d{3})[ /]?(\d{4})-?(\d{2})', t)
    return re.sub(r'\D', '', ''.join(m.groups())) if m else ''


# ====================================================================== SICOOB (SISBR)

def is_sicoob(t: str) -> bool:
    return 'SICOOB' in t.upper() and 'EXTRATO DE CONTA CORRENTE' in t.upper() and 'HISTÓRICO DE MOVIMENTAÇÃO' in t.upper()


_SC_MOV = re.compile(rf'^(\d{{2}}/\d{{2}})\s+(?:(\d+|Pix|PIX)\s+)?(.*?)\s*R\$\s*({VAL})([DC])$')
_SC_SALDO = re.compile(rf'^(\d{{2}}/\d{{2}})\s+(SALDO DO DIA|SALDO ANTERIOR|SALDO BLOQUEADO ANTERIOR)\s+R\$\s*({VAL})([DC*])$')


def sicoob(pages: list[str]) -> dict:
    txt = '\n'.join(pages)
    per = re.search(r'Periodo:\s*(\d{2}/\d{2}/\d{4})\s*-\s*(\d{2}/\d{2}/\d{4})', txt)
    conta = re.search(r'Conta:\s*([\d.\-]+)\s*/\s*(.+)', txt)
    coop = re.search(r'Cooperativa:\s*([\d-]+)', txt)
    fim_res = re.search(rf'Saldo em conta:\s*(-?)\s*({VAL})([DC])', txt)
    if not (per and conta):
        raise LeituraBloqueada('SICOOB: cabeçalho sem período ou conta; leitura bloqueada')
    ini, fim = _iso(per.group(1)), _iso(per.group(2))
    a_ini, a_fim = int(ini[:4]), int(fim[:4])

    def data(ddmm):
        d, m = int(ddmm[:2]), int(ddmm[3:5])
        ano = a_fim if a_ini == a_fim or m <= int(fim[5:7]) else a_ini
        return f'{ano:04d}-{m:02d}-{d:02d}'

    movs, saldos_dia, saldo_ant = [], {}, None
    dentro, acabou = False, False
    for pi, pg in enumerate(pages, 1):
        for ln in pg.splitlines():
            ln = ln.strip()
            if not ln or acabou:
                continue
            if ln.startswith('Data Documento Histórico Valor'):
                dentro = True
                continue
            if ln == 'RESUMO' or ln.startswith('RESUMO'):
                acabou = True
                continue
            if not dentro:
                continue
            s = _SC_SALDO.match(ln)
            if s:
                v = _d(s.group(3)) * (-1 if s.group(4) == 'D' else 1)
                if s.group(2) == 'SALDO DO DIA':
                    saldos_dia[data(s.group(1))] = v
                elif s.group(2) == 'SALDO ANTERIOR':
                    saldo_ant = v
                continue
            m = _SC_MOV.match(ln)
            if m:
                movs.append({'data': data(m.group(1)), 'doc': m.group(2) or '', 'hist': [m.group(3)],
                             'valor': _d(m.group(4)) * (-1 if m.group(5) == 'D' else 1), 'pg': pi})
                continue
            if re.match(r'^\d{2}/\d{2}\s', ln) and re.search(VAL, ln):
                raise LeituraBloqueada(f'SICOOB: linha com data e valor fora do layout (página {pi}: "{ln[:80]}"); leitura bloqueada')
            if movs and not ln.startswith('Data Documento'):
                movs[-1]['hist'].append(ln)          # pagador/recebedor do PIX, estabelecimento do cartão
    if saldo_ant is None or not acabou:
        raise LeituraBloqueada('SICOOB: o extrato não chega ao SALDO ANTERIOR e ao RESUMO: arquivo incompleto')
    movs.reverse()                                   # o banco imprime do fim para o começo
    movs.sort(key=lambda x: x['data'])
    saldo, falhas, conferidas = saldo_ant, [], 0
    por_dia = {}
    for x in movs:
        por_dia.setdefault(x['data'], Z)
        por_dia[x['data']] += x['valor']
    for dia in sorted(set(por_dia) | set(saldos_dia)):
        saldo += por_dia.get(dia, Z)
        if dia in saldos_dia:
            conferidas += 1
            if saldos_dia[dia] != saldo:
                falhas.append(f'{dia[8:10]}/{dia[5:7]}: impresso {_br(saldos_dia[dia])} x calculado {_br(saldo)}')
    if fim_res:
        sf = _d(fim_res.group(2)) * (-1 if fim_res.group(3) == 'D' else 1)
        if sf != saldo:
            falhas.append(f'Saldo em conta do RESUMO {_br(sf)} x calculado {_br(saldo)}')
    if falhas:
        raise LeituraBloqueada('SICOOB: o saldo não fecha; leitura bloqueada. ' + '; '.join(falhas[:3]))
    rows = []
    for x in movs:
        h = ' '.join(x['hist'])
        r = _linha(x['data'], h, x['valor'], 'SICOOB', conta.group(1), x['pg'], x['doc'] if x['doc'].upper() != 'PIX' else '')
        doc = _cnpj_do_texto(' '.join(x['hist'][1:]))
        if doc:
            r['cnpj_cpf'] = doc
        rows.append(r)
    diarios = [{'data': d, 'valor': _br(v)} for d, v in sorted(saldos_dia.items())]
    out = _resultado('SICOOB', '756', (coop.group(1) if coop else ''), conta.group(1), conta.group(2).strip(), ini, fim, rows,
                     saldo_ant, saldo, conferidas, [], 'SICOOB_SISBR_PDF_V3119', diarios)
    return out


# ====================================================================== SICREDI

def is_sicredi(t: str) -> bool:
    return 'Associado:' in t and 'Cooperativa:' in t and bool(re.search(r'Extrato \(Período de', t))


_SR_MOV = re.compile(rf'^(\d{{2}}/\d{{2}}/\d{{4}})\s+(.*?)\s+(-?{VAL})\s+(-?{VAL})$')


def sicredi(pages: list[str]) -> dict:
    txt = '\n'.join(pages)
    per = re.search(r'Extrato \(Período de (\d{2}/\d{2}/\d{4}) a (\d{2}/\d{2}/\d{4})\)', txt)
    conta = re.search(r'Conta:\s*([\d.\-]+)', txt)
    coop = re.search(r'Cooperativa:\s*([\d-]+)', txt)
    nome = re.search(r'Associado:\s*(.+)', txt)
    ant = re.search(rf'SALDO ANTERIOR\s+(-?{VAL})', txt)
    if not (per and conta and ant):
        raise LeituraBloqueada('SICREDI: cabeçalho sem período, conta ou saldo anterior; leitura bloqueada')
    ini, fim = _iso(per.group(1)), _iso(per.group(2))
    saldo_ini = saldo = _d(ant.group(1))
    rows, falhas, diarios = [], [], {}
    dentro, acabou = False, False
    for pi, pg in enumerate(pages, 1):
        for ln in pg.splitlines():
            ln = ln.strip()
            if not ln or acabou:
                continue
            if ln.startswith('SALDO ANTERIOR'):
                dentro = True
                continue
            if ln.startswith('Lançamentos Futuros') or ln.startswith('Saldo da conta') or ln.startswith('SALDO ATUAL'):
                acabou = True                                  # agendados não são movimento
                continue
            if not dentro:
                continue
            m = _SR_MOV.match(ln)
            if m:
                dt, desc, val, sal = m.groups()
                v = _d(val)
                saldo += v
                s = _d(sal)
                if s != saldo:
                    falhas.append(f'{dt}: impresso {_br(s)} x calculado {_br(saldo)}')
                r = _linha(_iso(dt), desc, v, 'SICREDI', conta.group(1), pi)
                doc = re.search(r'\b(\d{14}|\d{11})\b', desc)
                if doc:
                    r['cnpj_cpf'] = doc.group(1)
                rows.append(r)
                diarios[_iso(dt)] = s
            elif re.match(r'^\d{2}/\d{2}/\d{4}\s', ln) and re.search(VAL, ln):
                raise LeituraBloqueada(f'SICREDI: linha com data e valor fora do layout (página {pi}: "{ln[:80]}"); leitura bloqueada')
    if not rows:
        raise LeituraBloqueada('SICREDI: nenhum movimento reconhecido; leitura bloqueada')
    if falhas:
        raise LeituraBloqueada('SICREDI: o saldo não fecha; leitura bloqueada. ' + '; '.join(falhas[:3]))
    return _resultado('SICREDI', '748', (coop.group(1) if coop else ''), conta.group(1), (nome.group(1).strip() if nome else ''),
                      ini, fim, rows, saldo_ini, saldo, len(rows), [], 'SICREDI_PDF_V3119',
                      [{'data': d, 'valor': _br(v)} for d, v in sorted(diarios.items())])


def ler(raw: bytes):
    """Resultado se for SICOOB (SISBR) ou SICREDI; None se não for (o fluxo normal continua)."""
    ini = '\n'.join(texto_paginas(raw, 2))
    if not (is_sicoob(ini) or is_sicredi(ini)):
        return None
    from hub_imports import _pdf_text
    pages = _pdf_text(raw)
    t = '\n'.join(pages[:2])
    if is_sicoob(t):
        return sicoob(pages)
    if is_sicredi(t):
        return sicredi(pages)
    return None


def identificar(raw: bytes):
    ini = '\n'.join(texto_paginas(raw, 2))
    if is_sicoob(ini):
        return {'kind': 'bank', 'name': 'Extrato SICOOB PDF (SISBR › Extrato de conta corrente)', 'confidence': 'CABEÇALHO'}
    if is_sicredi(ini):
        return {'kind': 'bank', 'name': 'Extrato SICREDI PDF', 'confidence': 'CABEÇALHO'}
    return None
