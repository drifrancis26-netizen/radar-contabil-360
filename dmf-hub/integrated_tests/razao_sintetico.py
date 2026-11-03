"""Razão sintético no layout do Excel exportado pela Domínio (sem dados de clientes).

Contas: 557 ADIANTAMENTO DE FORNECEDOR (ativo) e duas contas de fornecedor (passivo). Casos:
- NF 1001 da ALFA provisionada no fornecedor e paga com débito no Adiantamento (cruzamento esperado);
- NF 2002 da BETA paga em duas parcelas no Adiantamento (cruzamento 2:1);
- adiantamento de verdade à ALFA (pedido 77) abatido pela NF 3003: as duas pernas do abatimento aparecem nos dois
  Razões com o mesmo número de lançamento (espelho, não é cruzamento);
- NF 4004 de mesmo número para ALFA e BETA, paga só para a BETA (o nome decide).
"""
import io
from datetime import date
from decimal import Decimal

from openpyxl import Workbook

COLS = {'data': 0, 'numero': 1, 'historico': 2, 'cpart': 7, 'debito': 8, 'credito': 9, 'saldo': 12}

CONTAS = [
    (557, '1.1.3.05.001', 'ADIANTAMENTO DE FORNECEDOR', Decimal('0'), [
        (date(2026, 1, 5), 900, 'Pagamento de adiantamento a ALFA FERRAGENS LTDA referente a PEDIDO 77', 550, '300.00', None),
        (date(2026, 1, 20), 901, 'Pagamento do título 10/1 de ALFA FERRAGENS LTDA referente a NFPE 1001.', 550, '1500.00', None),
        (date(2026, 1, 25), 902, 'Pagamento do título 11/1 de BETA TINTAS LTDA referente a NFPE 2002.', 550, '400.00', None),
        (date(2026, 2, 25), 903, 'Pagamento do título 11/2 de BETA TINTAS LTDA referente a NFPE 2002.', 550, '400.00', None),
        (date(2026, 2, 10), 950, 'Abatimento de adiantamento de ALFA FERRAGENS LTDA através de NFPE 3003 título 12/1.', 1630, None, '300.00'),
        (date(2026, 3, 3), 904, 'PG. REF. <NFPE.4004> PAGAMENTO BETA TINTAS LTDA', 550, '250.00', None),
    ]),
    (1630, '2.1.3.01.101', 'ALFA FERRAGENS LTDA', Decimal('0'), [
        (date(2026, 1, 2), 800, 'VLR REF NF 1001 ALFA FERRAGENS LTDA', 839, None, '1500.00'),
        (date(2026, 2, 9), 801, 'VLR REF NF 3003 ALFA FERRAGENS LTDA', 839, None, '300.00'),
        (date(2026, 2, 10), 950, 'Abatimento de adiantamento de ALFA FERRAGENS LTDA através de NFPE 3003 título 12/1.', 557, '300.00', None),
        (date(2026, 3, 1), 802, 'VLR REF NF 4004 ALFA FERRAGENS LTDA', 839, None, '250.00'),
    ]),
    (1631, '2.1.3.01.102', 'BETA TINTAS LTDA', Decimal('-100.00'), [
        (date(2026, 1, 10), 810, 'VLR REF NF 2002 BETA TINTAS LTDA', 839, None, '800.00'),
        (date(2026, 3, 1), 811, 'VLR REF NF 4004 BETA TINTAS LTDA', 839, None, '250.00'),
        (date(2026, 3, 15), 812, 'PAGTO ELETRON COBRANCA <5005> BETA TINTAS LTDA', 550, '100.00', None),
    ]),
]


def planilha(contas=CONTAS, saldo_errado=False, cnpj='11.222.333/0001-81') -> bytes:
    wb = Workbook(); ws = wb.active; ws.title = 'Razão'

    def linha(vals):
        r = [None] * 14
        for k, v in vals.items():
            r[k] = v
        ws.append(r)

    linha({0: 'Empresa:', 2: 'EMPRESA SINTETICA LTDA', 10: 'Folha:', 12: 1})
    linha({0: 'C.N.P.J.:', 2: cnpj})
    linha({0: 'Período:', 2: '01/01/2026 - 31/03/2026'})
    linha({0: 'CONSOLIDADO'}); linha({}); linha({2: 'RAZÃO'}); linha({})
    linha({0: 'Data', 1: 'Número', 2: 'Histórico', 7: 'Cta.C.Part.', 8: 'Débito', 9: 'Crédito', 12: 'Saldo-Exercício'})
    for cod, cls, nome, ant, lancs in contas:
        linha({0: 'Conta:', 1: cod, 2: cls, 5: nome})
        linha({2: 'SALDO ANTERIOR', 12: float(ant)})
        s = ant; td = tc = Decimal(0)
        for i, (d, num, hist, cp, deb, cred) in enumerate(lancs):
            dv, cv = Decimal(deb or 0), Decimal(cred or 0)
            s += dv - cv; td += dv; tc += cv
            impresso = s + (Decimal('1.00') if saldo_errado and i == 1 else 0)
            v = {0: d, 1: num, 2: hist, 12: float(impresso)}
            if cp: v[7] = cp
            if deb: v[8] = float(dv)
            if cred: v[9] = float(cv)
            linha(v)
        linha({}); linha({4: 'Total da conta:', 8: float(td), 9: float(tc)}); linha({})
    linha({0: 'Sistema licenciado para ESCRITORIO SINTETICO'})
    for row in ws.iter_rows(min_row=9, max_col=1):
        if isinstance(row[0].value, date):
            row[0].number_format = 'DD/MM/YYYY'
    buf = io.BytesIO(); wb.save(buf)
    return buf.getvalue()
