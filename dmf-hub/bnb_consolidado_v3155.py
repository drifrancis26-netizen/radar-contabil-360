"""v3.0.155 — Banco do Nordeste, "Extrato Consolidado" mensal do Internet Banking (nel.bnb.gov.br).

Um PDF traz TODAS as contas correntes do titular no mês. Cada conta aparece em "> CONTA CORRENTE / AGENCIA: n CONTA n-d"
e, quando teve movimento, é seguida de "> DEMONSTRATIVO DA MOVIMENTACAO DE CONTA CORRENTE":

    DIA HISTORICO DOCUMENTO VALOR SALDO
    SALDO ANTERIOR 0,00 0,00
    1 TRANSF RECURSOS VIA TED 5618 2.000.000,00+ 2.000.000,00
    APLICACAO FUNDO BN 52639 2.565.382,44- 0,00            (sem o dia: é do mesmo dia da linha de cima)

Prova: saldo anterior + cada lançamento = o saldo impresso na linha, em todas as linhas; o último saldo é o "SALDO CONTA
CORRENTE" do resumo da conta. O que não fecha bloqueia a leitura. As movimentações dos fundos (cotas) não são conta
corrente e não entram: a aplicação e o resgate já aparecem no demonstrativo da conta.

O extrato de UMA conta é o que a importação conhece. Quando o PDF tem mais de uma conta com movimento, `dividir` devolve
uma cópia do arquivo por conta, com um comentário no fim (depois do %%EOF) dizendo qual conta ler; `ler` obedece a ele.
"""
from __future__ import annotations

import calendar
import re
from decimal import Decimal

import extratos_v369 as E
from bancos_v3031 import LeituraBloqueada

Z = Decimal('0')
BANCO, COMPE = 'BANCO DO NORDESTE', '004'
MESES = {'janeiro': 1, 'fevereiro': 2, 'marco': 3, 'março': 3, 'abril': 4, 'maio': 5, 'junho': 6, 'julho': 7, 'agosto': 8,
         'setembro': 9, 'outubro': 10, 'novembro': 11, 'dezembro': 12}
MARCA = re.compile(rb'%SALDOVERA-CONTA:(\d{3,20})\s*$')
_CONTA = re.compile(r'^AGENCIA:\s*(\d+)\s+CONTA\s+([\d.]+-[\dXx])(?:\s*-\s*(.*))?$')
_MOV = re.compile(rf'^(?:(\d{{1,2}}) )?(.+?) (\d+) ({E.VAL})([+-]) ({E.VAL})(-?)$')
_ANT = re.compile(rf'^SALDO ANTERIOR\s+{E.VAL}\s+({E.VAL})(-?)$')
_SALDO_CC = re.compile(rf'^SALDO CONTA CORRENTE\.+\s*({E.VAL})(-?)$')
_LIXO = re.compile(r'^(\d{2}/\d{2}/\d{4}, \d{2}:\d{2} Internet Banking BNB|https?://\S+ \d+/\d+|_{10,}|DIA HISTORICO DOCUMENTO VALOR SALDO)$')


def eh(t: str) -> bool:
    return 'Internet Banking BNB' in t and 'Extrato Consolidado' in t and 'RESUMO DAS MOVIMENTACOES NO PERIODO' in t


def _dig(s) -> str:
    return re.sub(r'\D', '', str(s or '')).lstrip('0')


def _paginas(raw: bytes) -> list[str]:
    from hub_imports import _pdf_text
    return _pdf_text(raw)


def contas(pages: list[str]) -> dict:
    """{'titular', 'mes' (AAAA-MM), 'contas': [{'agencia','conta','saldo_cc','saldo_ini','linhas':[(dia, hist, doc, valor, saldo, página)]}]}"""
    txt = '\n'.join(pages)
    m = re.search(r'M[êe]s:\s*([A-Za-zçÇ]+)\s*/\s*(\d{4})', txt)
    if not m or m.group(1).lower() not in MESES:
        raise LeituraBloqueada('Banco do Nordeste (Extrato Consolidado): mês do extrato não encontrado; leitura bloqueada')
    ano, mes = int(m.group(2)), MESES[m.group(1).lower()]
    tit = re.search(r'Titular:\s*(.+)', txt)
    lista, atual, dentro = [], None, False
    for pi, pg in enumerate(pages, 1):
        for ln in pg.splitlines():
            ln = re.sub(r'\s+', ' ', ln).strip()
            if not ln or _LIXO.match(ln):
                continue
            c = _CONTA.match(ln)
            if c:
                atual = {'agencia': c.group(1), 'conta': c.group(2), 'saldo_cc': None, 'saldo_ini': None, 'linhas': []}
                lista.append(atual); dentro = False
                continue
            if ln.startswith('> DEMONSTRATIVO DA MOVIMENTACAO DE CONTA CORRENTE'):
                if atual is None or atual['saldo_ini'] is not None:
                    raise LeituraBloqueada('Banco do Nordeste (Extrato Consolidado): demonstrativo de conta corrente sem a conta antes dele '
                                           f'(página {pi}); leitura bloqueada')
                dentro = True
                continue
            if ln.startswith('>') or ln.startswith('***') or ln.startswith('<'):
                dentro = False
                continue
            if atual is None:
                continue
            s = _SALDO_CC.match(ln)
            if s and atual['saldo_cc'] is None:
                atual['saldo_cc'] = E._d(s.group(1)) * (-1 if s.group(2) else 1)
                continue
            if not dentro:
                continue
            a = _ANT.match(ln)
            if a:
                atual['saldo_ini'] = E._d(a.group(1)) * (-1 if a.group(2) else 1)
                continue
            mv = _MOV.match(ln)
            if not mv or atual['saldo_ini'] is None:
                raise LeituraBloqueada(f'Banco do Nordeste (Extrato Consolidado): linha fora do layout na conta {atual["conta"]} '
                                       f'(página {pi}: "{ln[:80]}"); leitura bloqueada')
            dia, hist, doc, val, sinal, sal, sneg = mv.groups()
            atual['linhas'].append((int(dia) if dia else None, hist, doc, E._d(val) * (1 if sinal == '+' else -1),
                                    E._d(sal) * (-1 if sneg else 1), pi))
    if not lista:
        raise LeituraBloqueada('Banco do Nordeste (Extrato Consolidado): nenhuma conta corrente encontrada; leitura bloqueada')
    return {'titular': tit.group(1).strip() if tit else '', 'ano': ano, 'mes': mes, 'contas': lista}


def _resultado(d: dict, c: dict) -> dict:
    ano, mes = d['ano'], d['mes']
    ultimo = calendar.monthrange(ano, mes)[1]
    ini, fim = f'{ano:04d}-{mes:02d}-01', f'{ano:04d}-{mes:02d}-{ultimo:02d}'
    saldo, dia, rows, diarios = c['saldo_ini'], None, [], {}
    for n, (dd, hist, doc, v, sal, pi) in enumerate(c['linhas'], 1):
        dia = dd or dia
        if not dia or dia > ultimo or (dd and rows and f'{ano:04d}-{mes:02d}-{dd:02d}' < rows[-1]['data']):
            raise LeituraBloqueada(f'Banco do Nordeste (Extrato Consolidado), conta {c["conta"]}: dia fora de ordem ou ausente na linha {n}; leitura bloqueada')
        saldo += v
        if saldo != sal:
            raise LeituraBloqueada(f'Banco do Nordeste (Extrato Consolidado), conta {c["conta"]}: o saldo não fecha no dia {dia:02d} '
                                   f'("{hist[:40]}": impresso {E._br(sal)} x calculado {E._br(saldo)}); leitura bloqueada')
        data = f'{ano:04d}-{mes:02d}-{dia:02d}'
        rows.append(E._linha(data, hist, v, BANCO, c['conta'], pi, doc))
        diarios[data] = E._br(saldo)
    if c['saldo_cc'] is not None and saldo != c['saldo_cc']:
        raise LeituraBloqueada(f'Banco do Nordeste (Extrato Consolidado), conta {c["conta"]}: o saldo final lido ({E._br(saldo)}) difere do '
                               f'"SALDO CONTA CORRENTE" do resumo ({E._br(c["saldo_cc"])}); leitura bloqueada')
    avisos = ['Extrato Consolidado do mês: as movimentações de cotas dos fundos não são conta corrente e não entram; '
              'a aplicação e o resgate aparecem no demonstrativo da conta.']
    r = E._resultado(BANCO, COMPE, c['agencia'], c['conta'], d['titular'], ini, fim, rows, c['saldo_ini'], saldo, len(rows), avisos,
                     'bnb_extrato_consolidado_v1', [{'data': k, 'valor': v} for k, v in diarios.items()])
    r['metadata']['saldo_final'] = {'data': fim, 'valor': E._br(saldo)}
    return r


def com_movimento(d: dict) -> list:
    return [c for c in d['contas'] if c['linhas']]


def ler(raw: bytes):
    """Resultado de UMA conta, ou None se o PDF não for o Extrato Consolidado do BNB."""
    pages = _paginas(raw)
    if not eh('\n'.join(pages[:1])):
        return None
    d = contas(pages)
    mov = com_movimento(d)
    marca = MARCA.search(raw[-64:])
    if marca:
        alvo = marca.group(1).decode().lstrip('0')
        c = next((x for x in d['contas'] if _dig(x['conta']) == alvo), None)
        if c is None or not c['linhas']:
            raise LeituraBloqueada(f'Banco do Nordeste (Extrato Consolidado): a conta {alvo} não tem movimento neste arquivo')
        return _resultado(d, c)
    if not mov:
        raise LeituraBloqueada('Banco do Nordeste (Extrato Consolidado): nenhuma conta corrente teve movimento neste mês; nada a importar')
    if len(mov) > 1:
        raise LeituraBloqueada('Este Extrato Consolidado do Banco do Nordeste traz ' + str(len(mov)) + ' contas com movimento ('
                               + ', '.join(c['conta'] for c in mov) + '). Solte o arquivo em Conciliação › "Importar arquivos do mês": '
                               'ele é separado por conta e cada uma vai para o seu lugar.')
    return _resultado(d, mov[0])


def identificar(raw: bytes):
    from bancos_v3031 import texto_paginas
    try:
        ini = '\n'.join(texto_paginas(raw, 1))
    except Exception:
        return None
    if not eh(ini):
        return None
    out = {'kind': 'bank', 'name': 'Extrato Banco do Nordeste PDF (Extrato Consolidado do mês)', 'confidence': 'CABEÇALHO'}
    if not MARCA.search(raw[-64:]):
        try:
            if len(com_movimento(contas(_paginas(raw)))) > 1:
                out['dividir'] = True              # várias contas com movimento: a importação em lote separa por conta
        except Exception:
            pass
    return out


def dividir(nome: str, raw: bytes) -> list:
    """[(nome do arquivo, bytes)] — uma cópia por conta com movimento, marcada com a conta a ler. Lista vazia se não for o caso."""
    if MARCA.search(raw[-64:]):
        return []
    try:
        pages = _paginas(raw)
        if not eh('\n'.join(pages[:1])):
            return []
        mov = com_movimento(contas(pages))
    except LeituraBloqueada:
        return []
    if len(mov) < 2:
        return []
    base = re.sub(r'\.pdf$', '', nome, flags=re.I)
    return [(f'{base} - conta {c["conta"]}.pdf', raw.rstrip(b'\r\n') + b'\n%SALDOVERA-CONTA:' + _dig(c['conta']).encode() + b'\n') for c in mov]
