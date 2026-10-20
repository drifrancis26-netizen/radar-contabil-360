from pathlib import Path
import pytest
from hub_v08 import parse_pdf_plan,payroll_pdf,balancete_dominio_pdf,audit_accounts
from reconciliation_v08 import suggest
SRC=Path('/mnt/data')
NEEDED=['Contas.pdf','Relatório de Líquidos.pdf','Balancete_atualizado.pdf']
pytestmark=pytest.mark.skipif(not all((SRC/f).exists() for f in NEEDED),reason='Fontes reais de laboratório não incluídas no aplicativo')
def test_plan_pdf_layout():
    r=parse_pdf_plan((SRC/'Contas.pdf').read_bytes()); assert len(r['rows'])==350
    assert r['metadata']['analytics']==244
    assert next(x for x in r['rows'] if x['code']=='9')['description']=='SANTANDER 130024260'
def test_payroll_totals():
    r=payroll_pdf((SRC/'Relatório de Líquidos.pdf').read_bytes())
    assert [t['amount'] for t in r['metadata']['totals']]==['23313.61','23313.61','24996.58']
    assert len(r['rows'])==18
def test_pdf_balance_partial_flagged():
    plan=parse_pdf_plan((SRC/'Contas.pdf').read_bytes())['rows']
    b=balancete_dominio_pdf((SRC/'Balancete_atualizado.pdf').read_bytes(),plan)
    assert len(b['rows'])>=100
    # A newer parser may validate the complete layout; otherwise it must mark incomplete.
    assert (b['metadata']['complete'] is True and b['metadata']['rejected_count']==0) or (b['metadata']['complete'] is False and b['metadata']['rejected_count']>0)
def test_balance_rule_not_auto_correct():
    a=audit_accounts([{'codigo':'505','classificacao':'1.1.2.01.001','descricao':'EXEMPLO','saldo_atual':'-100,00'}]);assert len(a)==1 and a[0]['severity']=='REVISAR'
def test_reconciliation_no_autobooking():
    b=[{'id':'b','company_id':'X','account_id':'Y','date':'2026-08-03','amount':'-100.00'}]
    f=[{'id':'f','company_id':'X','payment_date':'2026-08-03','amount':'-100.00'}]
    assert suggest(b,f)[0]['approved'] is False
    assert suggest(b,[dict(f[0],company_id='Z')])[0]['status']=='SEM_CORRESPONDENCIA'


def test_grouped_suggestion():
    from reconciliation_v08 import suggest
    bank=[{'company_id':'X','account_id':'B','date':'2026-08-10','amount':'-1000.00','id':'b1'}]
    finance=[{'company_id':'X','payment_date':'2026-08-10','amount':'-700.00','id':'f1'},
             {'company_id':'X','payment_date':'2026-08-10','amount':'-300.00','id':'f2'}]
    out=suggest(bank,finance)[0]
    assert out['status']=='AGRUPAMENTO_SUGERIDO' and out['approved'] is False

def test_ofx_exact_amount_and_account():
    from hub_imports import parse_bank_ofx
    data=b'<OFX><BANKACCTFROM><BANKID>033<ACCTID>130024260</BANKACCTFROM><BANKTRANLIST><STMTTRN><DTPOSTED>20260810000000<TRNAMT>-59.90<FITID>unique1<NAME>TESTE</STMTTRN></BANKTRANLIST></OFX>'
    parsed=parse_bank_ofx(data)
    assert parsed['metadata']['account']=='130024260'
    assert parsed['rows'][0]['valor']=='-59,90'
