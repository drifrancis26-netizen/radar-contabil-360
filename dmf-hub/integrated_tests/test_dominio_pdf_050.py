"""Testes sem documentos de clientes: nenhum arquivo de cliente acompanha a distribuição."""
import io
import json
import pathlib
import sys
import zipfile
from decimal import Decimal
import pytest
from fastapi.testclient import TestClient

ROOT=pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from engine import ValidationError
from dominio_pdf import ParsedPDF, parse_dominio_pdf
from dominio_compare import reconcile_total_period, GRAOS_CNPJ
from server import app


def empty_pdf():
    return (ROOT / 'exemplos' / 'teste_pdf_vazio_sem_dados.pdf').read_bytes()


def fake(kind,*,cnpj=GRAOS_CNPJ,period=('2026-01','2026-08'),scope='CONSOLIDADO'):
    fiscal_codes=[('5000','SAÍDAS','1250.00'),('1402','ENTRADAS','100.00'),('5651','SAÍDAS','60.00'),('6902','SAÍDAS','40.00')]
    accts=[('408','C','1250.00'),('417','D','100.00'),('411','C','60.00'),('2334','C','40.00')]
    if kind=='fiscal':
        entries=tuple({'codigo':code,'secao':section,'valor':Decimal(v),'pagina':1,'linha_pdf_y':100.} for code,section,v in fiscal_codes)
        return ParsedPDF(kind,'fiscal.pdf','sha-f',cnpj,'TESTE',*period,'NÃO IDENTIFICADO',entries,
          {'ENTRADAS':Decimal('100.00'),'SAÍDAS':Decimal('1350.00')},1)
    entries=tuple({'codigo':code,'competencia':'2026-01','natureza':nature,'valor':Decimal(value),
                   'pagina':1,'linha_pdf_y':100.} for code,nature,value in accts)
    return ParsedPDF(kind,'contabil.pdf','sha-c',cnpj,'TESTE','2025-09','2026-08',scope,entries,{},1)


def test_no_ocr_for_scanned():
    with pytest.raises(ValidationError,match='digitalizado'):
        parse_dominio_pdf(empty_pdf(),'test.pdf','fiscal')


def test_reject_non_pdf_signature():
    with pytest.raises(ValidationError,match='assinatura'):
        parse_dominio_pdf(b'not a PDF','test.pdf','fiscal')


def test_confirm_scope_obligatory():
    with pytest.raises(ValidationError,match='escopo|equivalência|Confirme'):
        reconcile_total_period(fake('fiscal'),fake('contabil'),confirmed_rules=True,
                                confirmed_scope=False,scope_start='2026-01',scope_end='2026-08')


def test_reject_wrong_company():
    with pytest.raises(ValidationError,match='CNPJs'):
        reconcile_total_period(fake('fiscal'),fake('contabil',cnpj='00.000.000/0001-00'),
                                confirmed_rules=True,confirmed_scope=True,
                                scope_start='2026-01',scope_end='2026-08')


def test_reject_wrong_period():
    with pytest.raises(ValidationError,match='período total'):
        reconcile_total_period(fake('fiscal'),fake('contabil'),confirmed_rules=True,
                                confirmed_scope=True,scope_start='2026-02',scope_end='2026-08')


def test_aggregate_exact_and_audit_zip():
    r,data=reconcile_total_period(fake('fiscal'),fake('contabil'),confirmed_rules=True,
                                confirmed_scope=True,scope_start='2026-01',scope_end='2026-08')
    assert len(r['rows'])==4
    assert all(x['status']=='conciliado' for x in r['rows'])
    assert all(x['difference']=='0.00' for x in r['rows'])
    assert r['manifest']['periodo_fiscal']['sem_quebra_mensal'] is True
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        assert z.testzip() is None
        manifest=json.loads(z.read('03_manifesto_pdf_dominio.json'))
        assert manifest['competencias_contabeis_incluidas']==['2026-01','2026-02','2026-03','2026-04','2026-05','2026-06','2026-07','2026-08']
        assert '08' not in z.namelist()


def test_reject_missing_nature():
    c=fake('contabil')
    e=list(c.entries);e[0]={**e[0],'natureza':''}
    from dataclasses import replace
    with pytest.raises(ValidationError,match='sem identificação D/C'):
        reconcile_total_period(fake('fiscal'),replace(c,entries=tuple(e)),confirmed_rules=True,
                                confirmed_scope=True,scope_start='2026-01',scope_end='2026-08')


def test_inspect_endpoint_csrf_and_invalid_pdf():
    with TestClient(app,base_url="http://127.0.0.1:8501") as client:
        token=client.get('/api/bootstrap').json()['csrf']
        rv=client.post('/api/dominio/inspect',files={'file':('x.pdf',empty_pdf(),'application/pdf')},data={'kind':'fiscal'},headers={'X-DMF-CSRF':token})
        assert rv.status_code==422 and 'digitalizado' in rv.text
        rv=client.post('/api/dominio/inspect',files={'file':('x.pdf',empty_pdf(),'application/pdf')},data={'kind':'fiscal'})
        assert rv.status_code==403
