"""v3.0.53: Relatório de Nota de Entrada do SoulMV → planilha de importação da Domínio."""
import io
from decimal import Decimal
import openpyxl
import notas_mv_v353 as N

BASE = """HOSPITAL RETIRO SÃO FRANCISCO Página: 1 /2
SOULMV - Sistema de Contas a Pagar e a Receber Emitido por: X
Relatório de Nota de Entrada Em: 06/11/2026 10:06
Nota de Entrada
Nº Lançamento: {lan}
Natureza Contábil: 109 FORNECEDORES DE SERVIÇOS ADMINIS
Fornecedor: 170 DMF SERVICOS LTDA
Tp Doc.: {tipo} Vl. Total Líquido:{liq}
Dt. Emissão: 01/09/2026 Nº Doc.: 8534
Vl. Original: {tot} Vl. Acrescimo: Vl. Desconto: Vl. Total:{tot}
Histórico Padrão:
Observações: No especificado
Descrição: REF. A COMPRA/SERV. DE DMF SERVICOS LTDA 8534
Total de Parcelas: 01
Impostos Concedidos:
{imp}Total: 891,55
Parcelas:
Parc. Vl. Duplic. Dt. Venc. Dt.Prev.Pgto Vl. Pago Vl. a Pagar
1 {liq} 03/09/2026 03/09/2026 {liq} {liq}
Rateio:
Perc. Vl Rateio Conta Contábil Conta de Custo Setor
{rat}FINANCEIRO DIRETORIA ADMINISTRATIVA"""


def _n(tipo='NOTA FISCAL DE SERVICO', imp='ISS - TERCEIROS 5% 891,55\n', liq='16.939,45', tot='17.831,00',
       rat='100% 17.831,00 466-SERVIÇOS DE CO52-SERVIÇOS DE CO36-CONTABILIDADE\n100% 17.831,00 466-SERVIÇOS DE CO52-SERVIÇOS DE CO36-CONTABILIDADE\n'):
    return N._nota(BASE.format(lan='225', tipo=tipo, imp=imp, liq=liq, tot=tot, rat=rat), 1)


def test_le_nota_com_retencao_e_rateio_repetido():
    n = _n()
    assert not n['problemas'] and n['total'] == Decimal('17831.00') and n['liquido'] == Decimal('16939.45')
    assert [(r['setor'], r['valor']) for r in n['rateio']] == [('36', Decimal('17831.00'))]
    assert n['impostos'][0]['tipo'] == 'ISS' and n['fornecedor_cod'] == '170'


def test_setor_sem_espaco_e_com_espaco():
    assert N._setor('51-ESTOQUE MATERI18-MATERIAIS DE HIG13-ALMOXARIFADO') == '13-ALMOXARIFADO'
    assert N._setor('40-ESTOQUE DE MED 1-MEDICAMENTOS 14-CAF - CENTRAL DE ABASTECIMENTO F') == '14-CAF - CENTRAL DE ABASTECIMENTO F'


def test_lancamento_fecha_e_planilha_no_modelo():
    n = _n()
    ls, m = N.lancamentos(n, {'debito': '339', 'credito': '109'}, {'ISS': '700'})
    assert not m
    assert sum(l['valor'] for l in ls if l['lado'] == 'D') == sum(l['valor'] for l in ls if l['lado'] == 'C') == Decimal('17831.00')
    ws = openpyxl.load_workbook(io.BytesIO(N.planilha([(n, ls)]))).active
    rows = list(ws.iter_rows(values_only=True))
    assert rows[0][:4] == ('Data', 'Cód. Conta Debito', 'Cód. Conta Credito', 'Valor') and rows[0][8] == 'Centro de Custo Débito'
    assert rows[1][2] == 109 and rows[1][3] == 16939.45 and rows[1][6] == 1            # abre o lote ("1" fixo, leiaute da Domínio)
    assert rows[2][2] == 700 and rows[2][3] == 891.55                                  # ISS a recolher
    assert rows[3][1] == 339 and rows[3][3] == 17831.0 and rows[3][8] == 36            # débito com centro de custo


def test_sem_conta_ou_sem_imposto_nao_gera():
    assert N.lancamentos(_n(), {'debito': '339'}, {'ISS': '700'})[1] == 'Falta a conta do fornecedor'
    assert 'ISS' in N.lancamentos(_n(), {'debito': '339', 'credito': '109'}, {})[1]


def test_nao_fecha_vira_revisar():
    n = _n(liq='16.939,40')
    assert any('Líquido' in p for p in n['problemas']) and N.lancamentos(n, {'debito': '1', 'credito': '2'}, {'ISS': '3'})[0] is None


def test_devolucao_invertida():
    n = _n(tipo='NOTA FISCAL DE DEVOLUCAO', imp='', liq='17.831,00')
    ls, _ = N.lancamentos(n, {'debito': '339', 'credito': '109'}, {})
    ws = openpyxl.load_workbook(io.BytesIO(N.planilha([(n, ls)]))).active
    r = list(ws.iter_rows(min_row=2, values_only=True))[0]
    assert (r[1], r[2], r[9]) == (109, 339, 36) and N.historico(n) == 'DEVOLUÇÃO REF. NF 8534 - DMF SERVICOS LTDA'


def test_csv_separado_por_virgula():
    import csv
    n = _n()
    ls, _ = N.lancamentos(n, {'debito': '339', 'credito': '109'}, {'ISS': '700'})
    raw = N.planilha_csv([(n, ls)])
    rows = list(csv.reader(io.StringIO(raw.decode('cp1252'))))
    assert rows[0][0] == 'Data' and len(rows[0]) == 10
    assert rows[1] == ['01/09/2026', '', '109', '16939,45', '', 'VALOR REF. NF 8534 - DMF SERVICOS LTDA', '1', '', '', '']
    assert b'"16939,45"' in raw and rows[3][1] == '339' and rows[3][8] == '36'


def test_pis_cofins_na_conta_da_csrf_v355():
    n = _n(imp='COFINS 3% 534,93\nPIS 0,65% 115,90\nISS - TERCEIROS 5% 240,72\n', liq='16.939,45')
    ls, m = N.lancamentos(n, {'debito': '339', 'credito': '109'}, {'CSRF': '138', 'ISS': '24'})
    assert not m and [l['conta'] for l in ls if l['lado'] == 'C'] == ['109', '138', '138', '24']
    assert 'CSRF' in N.lancamentos(n, {'debito': '339', 'credito': '109'}, {'ISS': '24'})[1]


def test_setor_escolhido_vira_centro_de_custo_v355():
    n = _n()
    ls, _ = N.lancamentos(n, {'debito': '339', 'credito': '109', 'setor': '9'}, {'ISS': '700'})
    d = [l for l in ls if l['lado'] == 'D']
    assert len(d) == 1 and d[0]['cc'] == '9' and d[0]['valor'] == n['total']


def test_arquivo_dominio_leiaute_11758_v356():
    """Texto com ";", decimal com vírgula, sem cabeçalho, sem delimitador, lote "1" só na 1ª linha, CRLF e ANSI."""
    n = _n()
    ls, _ = N.lancamentos(n, {'debito': '339', 'credito': '109', 'setor': '36'}, {'ISS': '700'})
    linhas = N.arquivo_dominio([(n, ls)]).decode('cp1252').split('\r\n')
    assert linhas[-1] == '' and N.arquivo_dominio.linhas == 3
    assert linhas[0] == '01/09/2026;;109;16939,45;;VALOR REF. NF 8534 - DMF SERVICOS LTDA;1;;;'
    assert linhas[1] == '01/09/2026;;700;891,55;;ISS - TERCEIROS RETIDO REF. NF 8534 - DMF SERVICOS LTDA;;;;'
    assert linhas[2] == '01/09/2026;339;;17831,00;;VALOR REF. NF 8534 - DMF SERVICOS LTDA;;;36;'
