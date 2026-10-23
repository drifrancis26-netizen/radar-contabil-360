"""Bateria do Leitor de layouts: documentos SINTÉTICOS difíceis (dados inventados) e o "gabarito" de cada um.

Cada caso devolve (nome, bytes, gabarito, receita). O gabarito é a lista de (data ISO, valor em centavos) que um
leitor correto tem que produzir. A receita é a que um agente escreveria olhando o texto das primeiras páginas.
"""
from __future__ import annotations

import io
from datetime import date, timedelta
from decimal import Decimal

W, H = 595.0, 842.0


def sb(v):
    return ('-' if v < 0 else '') + br(v)


def br(v, milhar=True):
    s = f'{abs(v):,.2f}' if milhar else f'{abs(v):.2f}'
    s = s.replace(',', 'X').replace('.', ',').replace('X', '.')
    return s


class Pdf:
    """Desenha linhas com células posicionadas (x, texto, alinhamento), várias páginas, cabeçalho/rodapé repetidos."""

    def __init__(self, cabecalho=(), rodape=(), por_pagina=40, fonte=8):
        self.paginas, self.cab, self.rod, self.n, self.fonte = [[]], list(cabecalho), list(rodape), por_pagina, fonte

    def linha(self, *celulas):
        if len(self.paginas[-1]) >= self.n:
            self.paginas.append([])
        self.paginas[-1].append(celulas)

    def quebra(self):
        self.paginas.append([])

    def bytes(self):
        from reportlab.pdfgen import canvas
        buf = io.BytesIO(); c = canvas.Canvas(buf, pagesize=(W, H))
        for i, pg in enumerate(self.paginas, 1):
            c.setFont('Helvetica', self.fonte); y = H - 40
            for cel in self.cab:
                for x, t, al in cel:
                    (c.drawRightString if al == 'r' else c.drawString)(x, y, t.replace('{p}', str(i)).replace('{n}', str(len(self.paginas))))
                y -= 14
            for cel in pg:
                for x, t, al in cel:
                    (c.drawRightString if al == 'r' else c.drawString)(x, y, t)
                y -= 13
            y = 40
            for cel in self.rod:
                for x, t, al in cel:
                    (c.drawRightString if al == 'r' else c.drawString)(x, y, t.replace('{p}', str(i)).replace('{n}', str(len(self.paginas))))
                y -= 12
            c.showPage()
        c.save()
        return buf.getvalue()


def movimentos(n=30, saldo0=Decimal('10000.00'), seed=7, inicio=date(2026, 8, 3)):
    """Movimentos inventados, com repetidos no mesmo dia e valores de tamanhos variados."""
    import random
    rnd = random.Random(seed)
    nomes = ['PIX RECEBIDO ALFA ALIMENTOS', 'PAGTO BOLETO BETA TRANSPORTES', 'TARIFA PACOTE SERVICOS', 'TED ENVIADA GAMA AGRO LTDA',
             'RENDIMENTO APLIC AUTOMATICA', 'PIX ENVIADO DELTA COMBUSTIVEIS', 'RECEBIMENTO COBRANCA EPSILON', 'IOF', 'DEB AUTOMATICO ENERGIA',
             'FOLHA PAGAMENTO 08/2026', 'COMPRA NF 1.234,00 PARC 2/3 ZETA', 'TRANSF ENTRE CONTAS PROPRIAS']
    out, d, saldo = [], inicio, saldo0
    for i in range(n):
        if i and rnd.random() < .45:
            d += timedelta(days=rnd.choice([1, 1, 2, 3]))
        nome = rnd.choice(nomes)
        v = Decimal(rnd.choice([rnd.randint(1, 99), rnd.randint(100, 9999), rnd.randint(10000, 2500000)])) + Decimal(rnd.randint(0, 99)) / 100
        if nome.startswith(('PIX RECEBIDO', 'RENDIMENTO', 'RECEBIMENTO')):
            v = v
        else:
            v = -v
        if i == 7:                       # dois lançamentos idênticos no mesmo dia (ambos reais)
            out.append((d, out[-1][1], out[-1][2])); saldo += out[-1][2]; continue
        saldo += v
        out.append((d, nome, v))
    return out, saldo0


def gab(movs):
    return [(d.isoformat(), int(v * 100)) for d, _, v in movs]


# ----------------------------------------------------------------------------------- casos

def c01_colunas_credito_debito():
    movs, s0 = movimentos(34, seed=1)
    p = Pdf(cabecalho=[[(40, 'BANCO UM S.A.  EXTRATO DE CONTA CORRENTE', 'l'), (555, 'Pag {p}/{n}', 'r')],
                       [(40, 'Agencia 0123  Conta 45678-9   Periodo 01/08/2026 a 31/08/2026', 'l')],
                       [(40, 'Data', 'l'), (100, 'Historico', 'l'), (390, 'Credito', 'r'), (460, 'Debito', 'r'), (555, 'Saldo', 'r')]])
    p.linha((40, '31/07/2026', 'l'), (100, 'SALDO ANTERIOR', 'l'), (555, br(s0), 'r'))
    s = s0
    for d, n, v in movs:
        s += v
        p.linha((40, d.strftime('%d/%m/%Y'), 'l'), (100, n, 'l'), (390 if v > 0 else 460, br(v), 'r'), (555, sb(s), 'r'))
    rec = {'id': 'banco-um', 'nome': 'Banco Um', 'tipo': 'bank', 'banco': 'BANCO UM', 'assinatura': ['BANCO UM S.A.', 'EXTRATO DE CONTA CORRENTE'],
           'modo': 'colunas', 'colunas': {'data': 'Data', 'descricao': 'Historico', 'credito': 'Credito', 'debito': 'Debito', 'saldo': 'Saldo'},
           'formato_data': 'dd/mm/aaaa', 'ignorar': [r'SALDO ANTERIOR'], 'saldo_inicial': r'SALDO ANTERIOR\s+(?P<valor>[\d.]+,\d{2})',
           'periodo': r'Periodo (?P<ini>\d{2}/\d{2}/\d{4}) a (?P<fim>\d{2}/\d{2}/\d{4})', 'conta': r'Agencia (?P<agencia>\d+)\s+Conta (?P<conta>[\d-]+)'}
    return 'C01 colunas Crédito/Débito separadas (uma sempre vazia)', p.bytes(), gab(movs), rec


def c02_dc_indicador():
    movs, s0 = movimentos(30, seed=2)
    p = Pdf(cabecalho=[[(40, 'COOPERATIVA DOIS - EXTRATO', 'l')], [(40, 'DATA   HISTORICO                VALOR          SALDO', 'l')]])
    p.linha((40, 'SALDO ANTERIOR', 'l'), (470, br(s0) + ' C', 'r'))
    s = s0
    for d, n, v in movs:
        s += v
        p.linha((40, d.strftime('%d/%m/%Y'), 'l'), (100, n, 'l'), (380, br(v) + (' C' if v > 0 else ' D'), 'r'), (470, br(s) + (' C' if s >= 0 else ' D'), 'r'))
    rec = {'id': 'coop-dois', 'nome': 'Cooperativa Dois', 'tipo': 'bank', 'assinatura': ['COOPERATIVA DOIS - EXTRATO'],
           'linha': r'^(?P<data>\d{2}/\d{2}/\d{4})\s+(?P<descricao>.+?)\s+(?P<valor>[\d.]+,\d{2})\s+(?P<dc>[CD])\s+(?P<saldo>[\d.]+,\d{2}\s+[CD])$',
           'formato_data': 'dd/mm/aaaa', 'valor': 'dc', 'saldo_inicial': r'SALDO ANTERIOR\s+(?P<valor>[\d.]+,\d{2}\s+[CD])'}
    return 'C02 indicador D/C depois do valor e no saldo', p.bytes(), gab(movs), rec


def c03_data_so_no_primeiro_do_dia():
    movs, s0 = movimentos(36, seed=3)
    p = Pdf(cabecalho=[[(40, 'BANCO TRES - Lancamentos', 'l')], [(40, 'Data', 'l'), (100, 'Lancamento', 'l'), (460, 'Valor (R$)', 'r'), (555, 'Saldo (R$)', 'r')]])
    p.linha((40, '31/07/2026', 'l'), (100, 'SALDO ANTERIOR', 'l'), (555, br(s0), 'r'))
    s, ult = s0, None
    for d, n, v in movs:
        s += v
        partes = n.split(' ', 2)
        cab, resto = ' '.join(partes[:2]), (partes[2] if len(partes) > 2 else '')
        p.linha((40, d.strftime('%d/%m/%Y') if d != ult else '', 'l'), (100, cab, 'l'), (460, ('-' if v < 0 else '') + br(v), 'r'), (555, sb(s), 'r'))
        if resto:
            p.linha((100, resto, 'l'))
        ult = d
    rec = {'id': 'banco-tres', 'nome': 'Banco Três', 'tipo': 'bank', 'assinatura': ['BANCO TRES - Lancamentos'],
           'linha': r'^(?P<data>\d{2}/\d{2}/\d{4})\s+(?P<descricao>.+?)\s+(?P<valor>-?[\d.]+,\d{2})\s+(?P<saldo>-?[\d.]+,\d{2})$',
           'linha_sem_data': r'^(?P<descricao>.+?)\s+(?P<valor>-?[\d.]+,\d{2})\s+(?P<saldo>-?[\d.]+,\d{2})$',
           'formato_data': 'dd/mm/aaaa', 'valor': 'sinal', 'descricao_extra': 'abaixo', 'ignorar': [r'SALDO ANTERIOR', r'^Data Lancamento'],
           'saldo_inicial': r'SALDO ANTERIOR\s+(?P<valor>[\d.]+,\d{2})'}
    return 'C03 data só na 1ª linha do dia + histórico na linha de baixo', p.bytes(), gab(movs), rec


def c05_rs_e_parenteses():
    movs, s0 = movimentos(28, seed=5)
    p = Pdf(cabecalho=[[(40, 'FINTECH QUATRO  |  Extrato detalhado', 'l')]])
    p.linha((40, 'Saldo inicial: R$ ' + br(s0), 'l'))
    s = s0
    for d, n, v in movs:
        s += v
        val = ('R$ ' + br(v)) if v > 0 else ('(R$ ' + br(v) + ')')
        p.linha((40, d.strftime('%d/%m/%Y'), 'l'), (100, n, 'l'), (430, val, 'r'), (555, 'R$ ' + sb(s), 'r'))
    p.linha((40, 'Saldo final: R$ ' + sb(s), 'l'))
    rec = {'id': 'fintech-quatro', 'nome': 'Fintech Quatro', 'tipo': 'bank', 'assinatura': ['FINTECH QUATRO', 'Extrato detalhado'],
           'linha': r'^(?P<data>\d{2}/\d{2}/\d{4})\s+(?P<descricao>.+?)\s+(?P<valor>\(?R\$ [\d.]+,\d{2}\)?)\s+R\$ (?P<saldo>-?[\d.]+,\d{2})$',
           'formato_data': 'dd/mm/aaaa', 'valor': 'sinal', 'saldo_inicial': r'Saldo inicial: R\$ (?P<valor>[\d.]+,\d{2})',
           'saldo_final': r'Saldo final: R\$ (?P<valor>-?[\d.]+,\d{2})', 'ignorar': [r'^Saldo (inicial|final)']}
    return 'C05 "R$" no valor e negativo entre parênteses', p.bytes(), gab(movs), rec


def c06_saldo_so_no_fim_do_dia():
    movs, s0 = movimentos(40, seed=6)
    p = Pdf(cabecalho=[[(40, 'BANCO CINCO', 'l'), (300, 'EXTRATO POR PERIODO', 'l')]])
    p.linha((40, 'SALDO ANTERIOR EM 31/07/2026', 'l'), (555, br(s0), 'r'))
    s = s0
    for i, (d, n, v) in enumerate(movs):
        s += v
        p.linha((40, d.strftime('%d/%m'), 'l'), (90, n, 'l'), (470, br(v) + ('-' if v < 0 else ''), 'r'))
        if i + 1 == len(movs) or movs[i + 1][0] != d:
            p.linha((90, f'SALDO EM {d.strftime("%d/%m")}', 'l'), (555, br(s) + ('-' if s < 0 else ''), 'r'))
    rec = {'id': 'banco-cinco', 'nome': 'Banco Cinco', 'tipo': 'bank', 'assinatura': ['BANCO CINCO', 'EXTRATO POR PERIODO'],
           'linha': r'^(?P<data>\d{2}/\d{2})\s+(?P<descricao>.+?)\s+(?P<valor>[\d.]+,\d{2}-?)$', 'formato_data': 'dd/mm', 'valor': 'sufixo',
           'ano': '2026', 'ignorar': [r'^SALDO ANTERIOR', r'^SALDO EM'],
           'saldo_inicial': r'SALDO ANTERIOR EM \d{2}/\d{2}/\d{4}\s+(?P<valor>[\d.]+,\d{2}-?)',
           'saldo_dia': r'SALDO EM (?P<data>\d{2}/\d{2})\s+(?P<valor>[\d.]+,\d{2}-?)'}
    return 'C06 sem saldo por linha, só "SALDO EM dd/mm" no fim do dia; ano fora da data', p.bytes(), gab(movs), rec


def c07_so_totais():
    movs, _ = movimentos(25, seed=7)
    p = Pdf(cabecalho=[[(40, 'RELATORIO DE MOVIMENTACAO - BANCO SEIS', 'l')]])
    for d, n, v in movs:
        p.linha((40, d.strftime('%d/%m/%Y'), 'l'), (100, n, 'l'), (470, ('-' if v < 0 else '') + br(v), 'r'))
    cr = sum(v for _, _, v in movs if v > 0); db = -sum(v for _, _, v in movs if v < 0)
    p.linha((100, 'TOTAL DE CREDITOS', 'l'), (470, br(cr), 'r')); p.linha((100, 'TOTAL DE DEBITOS', 'l'), (470, br(db), 'r'))
    rec = {'id': 'banco-seis', 'nome': 'Banco Seis', 'tipo': 'bank', 'assinatura': ['RELATORIO DE MOVIMENTACAO - BANCO SEIS'],
           'linha': r'^(?P<data>\d{2}/\d{2}/\d{4})\s+(?P<descricao>.+?)\s+(?P<valor>-?[\d.]+,\d{2})$', 'formato_data': 'dd/mm/aaaa', 'valor': 'sinal',
           'ignorar': [r'^TOTAL DE'], 'total_creditos': r'TOTAL DE CREDITOS\s+(?P<valor>[\d.]+,\d{2})', 'total_debitos': r'TOTAL DE DEBITOS\s+(?P<valor>[\d.]+,\d{2})'}
    return 'C07 sem saldo nenhum, só totais de créditos e débitos no fim', p.bytes(), gab(movs), rec


def c08_ano_dois_digitos():
    movs, s0 = movimentos(22, seed=8)
    p = Pdf(cabecalho=[[(40, 'BANCO SETE - EXTRATO SIMPLIFICADO', 'l')]])
    p.linha((40, 'SALDO ANTERIOR', 'l'), (555, br(s0), 'r'))
    s = s0
    for d, n, v in movs:
        s += v
        p.linha((40, d.strftime('%d/%m/%y'), 'l'), (90, n, 'l'), (470, ('-' if v < 0 else '') + br(v), 'r'), (555, sb(s), 'r'))
    rec = {'id': 'banco-sete', 'nome': 'Banco Sete', 'tipo': 'bank', 'assinatura': ['BANCO SETE - EXTRATO SIMPLIFICADO'],
           'linha': r'^(?P<data>\d{2}/\d{2}/\d{2})\s+(?P<descricao>.+?)\s+(?P<valor>-?[\d.]+,\d{2})\s+(?P<saldo>-?[\d.]+,\d{2})$',
           'formato_data': 'dd/mm/aa', 'valor': 'sinal', 'ignorar': [r'^SALDO ANTERIOR'], 'saldo_inicial': r'SALDO ANTERIOR\s+(?P<valor>[\d.]+,\d{2})'}
    return 'C08 ano com dois dígitos (03/08/26)', p.bytes(), gab(movs), rec


def c09_mes_abreviado():
    movs, s0 = movimentos(24, seed=9)
    mes = ['JAN', 'FEV', 'MAR', 'ABR', 'MAI', 'JUN', 'JUL', 'AGO', 'SET', 'OUT', 'NOV', 'DEZ']
    p = Pdf(cabecalho=[[(40, 'BANCO OITO  extrato de agosto de 2026', 'l')]])
    p.linha((40, 'saldo anterior', 'l'), (555, br(s0), 'r'))
    s = s0
    for d, n, v in movs:
        s += v
        p.linha((40, f'{d.day:02d} {mes[d.month - 1]}', 'l'), (90, n.title(), 'l'), (470, ('-' if v < 0 else '') + br(v), 'r'), (555, sb(s), 'r'))
    rec = {'id': 'banco-oito', 'nome': 'Banco Oito', 'tipo': 'bank', 'assinatura': ['BANCO OITO', 'extrato de'],
           'linha': r'^(?P<data>\d{2} [A-Z]{3})\s+(?P<descricao>.+?)\s+(?P<valor>-?[\d.]+,\d{2})\s+(?P<saldo>-?[\d.]+,\d{2})$',
           'formato_data': 'dd mmm', 'ano_regex': r'extrato de \w+ de (?P<ano>\d{4})', 'valor': 'sinal', 'ignorar': [r'^saldo anterior'],
           'saldo_inicial': r'saldo anterior\s+(?P<valor>[\d.]+,\d{2})'}
    return 'C09 mês abreviado ("03 AGO") e ano só no título', p.bytes(), gab(movs), rec


def c10_paginas_e_quebra_no_historico():
    movs, s0 = movimentos(70, seed=10)
    p = Pdf(cabecalho=[[(40, 'BANCO NOVE S/A', 'l'), (555, 'Folha {p} de {n}', 'r')], [(40, 'DATA DESCRICAO DOCUMENTO VALOR SALDO', 'l')]],
            rodape=[[(40, 'Ouvidoria 0800 000 0000 - documento emitido em 01/09/2026 10:31', 'l')]], por_pagina=22)
    p.linha((40, 'SALDO ANTERIOR', 'l'), (555, br(s0), 'r'))
    s = s0
    for i, (d, n, v) in enumerate(movs):
        s += v
        p.linha((40, d.strftime('%d/%m/%Y'), 'l'), (100, n[:18], 'l'), (330, f'{100000 + i}', 'l'), (470, ('-' if v < 0 else '') + br(v), 'r'), (555, sb(s), 'r'))
        if len(n) > 18:
            p.linha((100, n[18:], 'l'))
    rec = {'id': 'banco-nove', 'nome': 'Banco Nove', 'tipo': 'bank', 'assinatura': ['BANCO NOVE S/A', 'DATA DESCRICAO DOCUMENTO VALOR SALDO'],
           'linha': r'^(?P<data>\d{2}/\d{2}/\d{4})\s+(?P<descricao>.+?)\s+(?P<doc>\d{6})\s+(?P<valor>-?[\d.]+,\d{2})\s+(?P<saldo>-?[\d.]+,\d{2})$',
           'formato_data': 'dd/mm/aaaa', 'valor': 'sinal', 'descricao_extra': 'abaixo',
           'ignorar': [r'^BANCO NOVE', r'^DATA DESCRICAO', r'^Ouvidoria', r'^SALDO ANTERIOR'], 'saldo_inicial': r'SALDO ANTERIOR\s+(?P<valor>[\d.]+,\d{2})'}
    return 'C10 várias páginas, cabeçalho/rodapé repetidos, histórico quebrado (inclusive na virada de página)', p.bytes(), gab(movs), rec


def c11_numeros_no_historico():
    movs = [(date(2026, 8, 3), 'COMPRA NF 1.234,00 PARC 2/3 ZETA', Decimal('-411.33')), (date(2026, 8, 3), 'DEVOLUCAO 10,00 REF PEDIDO 99,90', Decimal('10.00')),
            (date(2026, 8, 4), 'PIX 3.000,00 AGENDADO PARA 05/08', Decimal('-3000.00')), (date(2026, 8, 5), 'JUROS 1,5% A.M.', Decimal('-45.12'))]
    s0 = Decimal('5000.00')
    p = Pdf(cabecalho=[[(40, 'BANCO DEZ - EXTRATO', 'l')]]); p.linha((40, 'SALDO ANTERIOR', 'l'), (555, br(s0), 'r'))
    s = s0
    for d, n, v in movs:
        s += v
        p.linha((40, d.strftime('%d/%m/%Y'), 'l'), (100, n, 'l'), (470, ('-' if v < 0 else '') + br(v), 'r'), (555, sb(s), 'r'))
    rec = {'id': 'banco-dez', 'nome': 'Banco Dez', 'tipo': 'bank', 'assinatura': ['BANCO DEZ - EXTRATO'],
           'linha': r'^(?P<data>\d{2}/\d{2}/\d{4})\s+(?P<descricao>.+?)\s+(?P<valor>-?[\d.]+,\d{2})\s+(?P<saldo>-?[\d.]+,\d{2})$',
           'formato_data': 'dd/mm/aaaa', 'valor': 'sinal', 'ignorar': [r'^SALDO ANTERIOR'], 'saldo_inicial': r'SALDO ANTERIOR\s+(?P<valor>[\d.]+,\d{2})'}
    return 'C11 números e datas dentro do histórico', p.bytes(), gab(movs), rec


def c12_csv_ponto_virgula():
    movs, s0 = movimentos(30, seed=12)
    linhas = ['"Extrato Banco Onze";;;;', '"Conta";"777-1";;;', '', '"Saldo (R$)";"Valor (R$)";"Histórico";"Data Mov.";"Documento"']
    s = s0
    for i, (d, n, v) in enumerate(movs):
        s += v
        linhas.append(f'"{sb(s)}";"{"-" if v < 0 else ""}{br(v)}";"{n}; ref {i}";"{d.isoformat()}";"{5000 + i}"')
    raw = ('﻿' + '\r\n'.join(linhas)).encode('utf-8')
    rec = {'id': 'banco-onze-csv', 'nome': 'Banco Onze (CSV)', 'tipo': 'bank', 'assinatura': ['Extrato Banco Onze'], 'modo': 'csv',
           'csv_colunas': {'data': 'Data Mov.', 'descricao': 'Histórico', 'valor': 'Valor (R$)', 'saldo': 'Saldo (R$)', 'doc': 'Documento'},
           'formato_data': 'aaaa-mm-dd', 'valor': 'sinal'}
    return 'C12 CSV com ";", aspas, ";" dentro do histórico, colunas fora de ordem, data ISO', raw, gab(movs), rec


def c13_csv_virgula():
    movs, _ = movimentos(20, seed=13)
    linhas = ['data,descricao,entrada,saida']
    for d, n, v in movs:
        linhas.append(f'{d.strftime("%d/%m/%Y")},"{n}",' + (f'"{br(v)}",' if v > 0 else f',"{br(v)}"'))
    linhas.append(',TOTAL,"' + br(sum(v for _, _, v in movs if v > 0)) + '","' + br(-sum(v for _, _, v in movs if v < 0)) + '"')
    raw = '\n'.join(linhas).encode('cp1252')
    rec = {'id': 'planilha-virgula', 'nome': 'Planilha (vírgula)', 'tipo': 'bank', 'assinatura': ['data,descricao,entrada,saida'], 'modo': 'csv',
           'csv_colunas': {'data': 'data', 'descricao': 'descricao', 'credito': 'entrada', 'debito': 'saida'}, 'formato_data': 'dd/mm/aaaa',
           'total_csv': {'descricao': 'TOTAL'}}
    return 'C13 CSV separado por vírgula, valores entre aspas, colunas entrada/saída, linha de total, cp1252', raw, gab(movs), rec


def c14_financeiro_pagamentos():
    import random
    rnd = random.Random(14)
    pessoas = ['TRANSPORTADORA ALFA LTDA', 'POSTO BETA COMBUSTIVEIS', 'GAMA SERVICOS CONTABEIS', 'DELTA PECAS E ACESSORIOS LTDA ME', 'JOAO DA SILVA']
    movs = []
    p = Pdf(cabecalho=[[(40, 'ERP QUALQUER - CONTAS PAGAS NO PERIODO', 'l'), (555, 'pag. {p}', 'r')],
                       [(40, 'Pagamento', 'l'), (100, 'Fornecedor', 'l'), (300, 'Documento', 'l'), (380, 'Vencto', 'l'), (470, 'Juros', 'r'), (555, 'Valor Pago', 'r')]])
    d = date(2026, 8, 1)
    for i in range(26):
        d += timedelta(days=rnd.choice([0, 1, 1, 2]))
        v = Decimal(rnd.randint(50, 90000)) + Decimal(rnd.randint(0, 99)) / 100
        j = Decimal(rnd.choice([0, 0, rnd.randint(1, 500)])) / 100
        pes = rnd.choice(pessoas)
        p.linha((40, d.strftime('%d/%m/%Y'), 'l'), (100, pes, 'l'), (300, f'NF {rnd.randint(100, 99999)}/{rnd.randint(1, 3)}', 'l'),
                (380, (d - timedelta(days=rnd.randint(0, 9))).strftime('%d/%m/%Y'), 'l'), (470, br(j) if j else '', 'r'), (555, br(v), 'r'))
        movs.append((d, pes, -v))
    tot = -sum(v for _, _, v in movs)
    p.linha((100, 'TOTAL PAGO NO PERIODO', 'l'), (555, br(tot), 'r'))
    rec = {'id': 'erp-contas-pagas', 'nome': 'ERP Qualquer — contas pagas', 'tipo': 'finance', 'assinatura': ['ERP QUALQUER - CONTAS PAGAS NO PERIODO'],
           'linha': r'^(?P<data>\d{2}/\d{2}/\d{4})\s+(?P<pessoa>.+?)\s+(?P<doc>NF \S+)\s+\d{2}/\d{2}/\d{4}\s+(?:[\d.]+,\d{2}\s+)?(?P<valor>[\d.]+,\d{2})$',
           'formato_data': 'dd/mm/aaaa', 'valor': 'sinal', 'sinal_fixo': '-', 'ignorar': [r'^TOTAL PAGO'],
           'total_debitos': r'TOTAL PAGO NO PERIODO\s+(?P<valor>[\d.]+,\d{2})'}
    return 'C14 financeiro de contas pagas: pessoa, documento, vencimento e juros às vezes vazio; total no fim', p.bytes(), gab(movs), rec


def c15_sem_milhar_e_milhoes():
    movs = [(date(2026, 8, 3), 'TED RECEBIDA', Decimal('1234567.89')), (date(2026, 8, 3), 'TARIFA', Decimal('-12.50')),
            (date(2026, 8, 4), 'PAGTO FORNECEDOR', Decimal('-987654.32')), (date(2026, 8, 5), 'PIX', Decimal('0.01'))]
    s0 = Decimal('100.00')
    p = Pdf(cabecalho=[[(40, 'BANCO DOZE EXTRATO', 'l')]]); p.linha((40, 'SALDO ANTERIOR 100,00', 'l'))
    s = s0
    for d, n, v in movs:
        s += v
        p.linha((40, d.strftime('%d/%m/%Y'), 'l'), (100, n, 'l'), (470, ('-' if v < 0 else '') + br(v, milhar=False), 'r'), (555, sb(s), 'r'))
    rec = {'id': 'banco-doze', 'nome': 'Banco Doze', 'tipo': 'bank', 'assinatura': ['BANCO DOZE EXTRATO'],
           'linha': r'^(?P<data>\d{2}/\d{2}/\d{4})\s+(?P<descricao>.+?)\s+(?P<valor>-?\d[\d.]*,\d{2})\s+(?P<saldo>-?[\d.]+,\d{2})$',
           'formato_data': 'dd/mm/aaaa', 'valor': 'sinal', 'ignorar': [r'^SALDO ANTERIOR'], 'saldo_inicial': r'SALDO ANTERIOR\s+(?P<valor>[\d.]+,\d{2})'}
    return 'C15 valor sem separador de milhar ao lado de saldo com milhar; milhões; R$ 0,01', p.bytes(), gab(movs), rec


def c17_saldo_negativo_sufixo():
    movs = [(date(2026, 8, 3), 'CHEQUE ESPECIAL JUROS', Decimal('-150.00')), (date(2026, 8, 3), 'PAGTO BOLETO', Decimal('-2000.00')),
            (date(2026, 8, 4), 'DEPOSITO', Decimal('3000.00')), (date(2026, 8, 6), 'TARIFA', Decimal('-40.00'))]
    s0 = Decimal('-500.00')
    p = Pdf(cabecalho=[[(40, 'BANCO TREZE - CONTA GARANTIDA', 'l')]]); p.linha((40, 'SALDO ANTERIOR', 'l'), (555, br(s0) + '-', 'r'))
    s = s0
    for d, n, v in movs:
        s += v
        p.linha((40, d.strftime('%d/%m/%Y'), 'l'), (100, n, 'l'), (470, br(v) + ('-' if v < 0 else ''), 'r'), (555, br(s) + ('-' if s < 0 else ''), 'r'))
    rec = {'id': 'banco-treze', 'nome': 'Banco Treze', 'tipo': 'bank', 'assinatura': ['BANCO TREZE - CONTA GARANTIDA'],
           'linha': r'^(?P<data>\d{2}/\d{2}/\d{4})\s+(?P<descricao>.+?)\s+(?P<valor>[\d.]+,\d{2}-?)\s+(?P<saldo>[\d.]+,\d{2}-?)$',
           'formato_data': 'dd/mm/aaaa', 'valor': 'sufixo', 'ignorar': [r'^SALDO ANTERIOR'], 'saldo_inicial': r'SALDO ANTERIOR\s+(?P<valor>[\d.]+,\d{2}-?)'}
    return 'C17 saldo negativo com "-" no fim (cheque especial)', p.bytes(), gab(movs), rec


def c18_transporte_entre_paginas():
    movs, s0 = movimentos(50, seed=18)
    p = Pdf(cabecalho=[[(40, 'BANCO CATORZE', 'l')]], por_pagina=18)
    p.linha((40, 'SALDO ANTERIOR', 'l'), (555, br(s0), 'r'))
    s = s0; k = 1
    for i, (d, n, v) in enumerate(movs):
        s += v
        if k == 17:
            p.linha((100, 'A TRANSPORTAR', 'l'), (555, sb(s - v), 'r')); p.quebra(); p.linha((100, 'TRANSPORTE', 'l'), (555, sb(s - v), 'r')); k = 1
        p.linha((40, d.strftime('%d/%m/%Y'), 'l'), (100, n, 'l'), (470, ('-' if v < 0 else '') + br(v), 'r'), (555, sb(s), 'r')); k += 1
    rec = {'id': 'banco-catorze', 'nome': 'Banco Catorze', 'tipo': 'bank', 'assinatura': ['BANCO CATORZE'],
           'linha': r'^(?P<data>\d{2}/\d{2}/\d{4})\s+(?P<descricao>.+?)\s+(?P<valor>-?[\d.]+,\d{2})\s+(?P<saldo>-?[\d.]+,\d{2})$',
           'formato_data': 'dd/mm/aaaa', 'valor': 'sinal', 'ignorar': [r'^SALDO ANTERIOR', r'^A TRANSPORTAR', r'^TRANSPORTE'],
           'saldo_inicial': r'SALDO ANTERIOR\s+(?P<valor>[\d.]+,\d{2})'}
    return 'C18 "A transportar"/"Transporte" entre páginas', p.bytes(), gab(movs), rec


def c19_sem_texto():
    from reportlab.pdfgen import canvas
    buf = io.BytesIO(); c = canvas.Canvas(buf, pagesize=(W, H)); c.rect(40, 400, 500, 300, fill=1); c.showPage(); c.save()
    rec = {'id': 'escaneado', 'nome': 'Escaneado', 'tipo': 'bank', 'assinatura': ['X'], 'linha': r'^(?P<data>\d{2}/\d{2}/\d{4})\s+(?P<descricao>.+)\s+(?P<valor>[\d.,-]+)$',
           'formato_data': 'dd/mm/aaaa', 'valor': 'sinal'}
    return 'C19 PDF sem texto (digitalizado)', buf.getvalue(), None, rec


def c20_erp_colunas_de_texto_vizinhas():
    """Como o Gerente MAX real: Descrição longa encostando na coluna Pessoa, continuação na linha de baixo, rodapé que
    começa com data, e valor guardado com 3 casas (o saldo anda 1 centavo diferente do valor impresso)."""
    import random
    rnd = random.Random(20)
    pessoas = ['ASA INDUSTRIA E COM LT', 'NUTRILARA SUPLEMENT', 'G7NET SERVICOS INTERN', 'N & C TRANSPORTES']
    p = Pdf(cabecalho=[[(40, 'ERP SETE - Extrato de Movimentação Financeira', 'l')],
                       [(40, 'Data', 'l'), (100, 'Descrição', 'l'), (276, 'Pessoa', 'l'), (440, 'Crédito', 'r'), (495, 'Débito', 'r'), (560, 'Saldo', 'r')]],
            rodape=[[(40, '06/10/2026 10:05:48 ERP SETE - o seu gerente   Página {p} de {n}', 'l')]], por_pagina=24)
    s0 = Decimal('2454161.84'); p.linha((100, 'SALDO ANTERIOR', 'l'), (560, br(s0), 'r'))
    exato, movs, d = s0, [], date(2026, 8, 3)
    for i in range(40):
        d += timedelta(days=rnd.choice([0, 0, 1]))
        v3 = Decimal(rnd.randint(100, 9000000)) / 1000                     # 3 casas
        v3 = v3 if rnd.random() < .4 else -v3
        impresso = v3.quantize(Decimal('0.01'), rounding='ROUND_DOWN' if v3 > 0 else 'ROUND_UP')
        exato += v3
        desc = f'FATURA Nº {900 + i:05d} REF. DOCUMENTOS: 08834, 08834, 08822, 08822, 08912'
        p.linha((40, d.strftime('%d/%m/%Y'), 'l'), (100, desc[:34], 'l'), (276, rnd.choice(pessoas), 'l'),
                (440 if impresso > 0 else 495, br(impresso), 'r'), (560, sb(exato.quantize(Decimal('0.01'))), 'r'))
        p.linha((100, desc[34:], 'l'))
        movs.append((d, desc, impresso))
    rec = {'id': 'erp-sete', 'nome': 'ERP Sete', 'tipo': 'finance', 'assinatura': ['ERP SETE - Extrato de Movimentação Financeira'], 'modo': 'colunas',
           'colunas': {'data': 'Data', 'descricao': 'Descrição', 'pessoa': 'Pessoa', 'credito': 'Crédito', 'debito': 'Débito', 'saldo': 'Saldo'},
           'formato_data': 'dd/mm/aaaa', 'descricao_extra': 'abaixo', 'arredondamento_centavo': True,
           'ignorar': [r'SALDO ANTERIOR', r'Página \d+ de \d+'], 'saldo_inicial': r'SALDO ANTERIOR\s+(?P<valor>[\d.]+,\d{2})'}
    return 'C20 colunas de texto vizinhas, histórico em 2 linhas, rodapé com data, valor com 3 casas (centavo)', p.bytes(), gab(movs), rec


def c21_cabecalho_repetido_no_meio_da_pagina():
    """Como o Bradesco real: histórico acima e abaixo da linha do valor, coluna Dcto. de texto, e no fim um quadro
    "Últimos Lançamentos" (mês seguinte) com o cabeçalho repetido no meio da página — não pode entrar."""
    movs, s0 = movimentos(30, seed=21)
    cab = [(40, 'Data', 'l'), (100, 'Lançamento', 'l'), (300, 'Dcto.', 'l'), (420, 'Crédito (R$)', 'r'), (480, 'Débito (R$)', 'r'), (555, 'Saldo (R$)', 'r')]
    p = Pdf(cabecalho=[[(40, 'BANCO QUINZE  Extrato Mensal / Por Período', 'l')], [(40, 'Entre 01/08/2026 e 31/08/2026', 'l')], cab], por_pagina=60)
    p.linha((40, '31/07/2026', 'l'), (100, 'SALDO ANTERIOR', 'l'), (555, br(s0), 'r'))
    s, ult = s0, None
    for i, (d, n, v) in enumerate(movs):
        s += v
        cima, baixo = n.split(' ', 1) if ' ' in n else (n, '')
        p.linha((100, cima, 'l'))
        p.linha((40, d.strftime('%d/%m/%Y') if d != ult else '', 'l'), (300, f'{6613664 + i}', 'l'), (420 if v > 0 else 480, sb(v), 'r'), (555, sb(s), 'r'))
        if baixo:
            p.linha((100, baixo, 'l'))
        ult = d
    p.linha((40, 'Total', 'l'), (555, sb(s), 'r'))
    p.linha((40, 'Últimos Lançamentos', 'l'))
    p.linha(*cab)
    p.linha((40, '01/09/2026', 'l'), (100, 'SALDO ANTERIOR', 'l'), (555, sb(s), 'r'))
    p.linha((100, 'TED RECEBIDA', 'l')); p.linha((40, '02/09/2026', 'l'), (300, '777', 'l'), (420, '476.398,53', 'r'), (555, sb(s + Decimal('476398.53')), 'r'))
    rec = {'id': 'banco-quinze', 'nome': 'Banco Quinze', 'tipo': 'bank', 'assinatura': ['BANCO QUINZE', 'Extrato Mensal / Por Período'], 'modo': 'colunas',
           'colunas': {'data': 'Data', 'descricao': 'Lançamento', 'doc': 'Dcto.', 'credito': 'Crédito (R$)', 'debito': 'Débito (R$)', 'saldo': 'Saldo (R$)'},
           'formato_data': 'dd/mm/aaaa', 'descricao_extra': 'vizinhas_quando_vazia', 'fim': r'Últimos Lançamentos',
           'ignorar': [r'SALDO ANTERIOR', r'^Total\s+-?[\d.]+,\d{2}'], 'saldo_inicial': r'SALDO ANTERIOR\s+(?P<valor>[\d.]+,\d{2})',
           'periodo': r'Entre (?P<ini>\d{2}/\d{2}/\d{4}) e (?P<fim>\d{2}/\d{2}/\d{4})'}
    return 'C21 histórico acima/abaixo do valor + "Últimos Lançamentos" com cabeçalho repetido no meio da página', p.bytes(), gab(movs), rec


CASOS = [c01_colunas_credito_debito, c02_dc_indicador, c03_data_so_no_primeiro_do_dia, c05_rs_e_parenteses, c06_saldo_so_no_fim_do_dia,
         c07_so_totais, c08_ano_dois_digitos, c09_mes_abreviado, c10_paginas_e_quebra_no_historico, c11_numeros_no_historico,
         c12_csv_ponto_virgula, c13_csv_virgula, c14_financeiro_pagamentos, c15_sem_milhar_e_milhoes, c17_saldo_negativo_sufixo,
         c18_transporte_entre_paginas, c20_erp_colunas_de_texto_vizinhas, c21_cabecalho_repetido_no_meio_da_pagina, c19_sem_texto]
