"""Testes PDF via unittest padrão do Windows, sem PDFs reais."""
import io
import sys
from pathlib import Path
import unittest
from decimal import Decimal
from dataclasses import replace
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from dominio_pdf import ParsedPDF,parse_dominio_pdf
from dominio_compare import reconcile_total_period,GRAOS_CNPJ
from engine import ValidationError


def sample(kind):
    if kind=='fiscal':
        row=lambda code,group,value: dict(codigo=code,secao=group,valor=Decimal(value),pagina=1,linha_pdf_y=100.)
        return ParsedPDF('fiscal','synthetic.pdf','F0',GRAOS_CNPJ,'DEMONSTRAÇÃO','2026-01','2026-08','NÃO IDENTIFICADO',
           (row('5000','SAÍDAS','10.00'),row('5651','SAÍDAS','20.00'),row('1402','ENTRADAS','1.00'),row('6902','SAÍDAS','3.00')),
           {'ENTRADAS':Decimal(1),'SAÍDAS':Decimal(33)},1)
    row=lambda code,nature,value:dict(codigo=code,natureza=nature,valor=Decimal(value),competencia='2026-01',pagina=1,linha_pdf_y=100.)
    return ParsedPDF('contabil','synthetic.pdf','C0',GRAOS_CNPJ,'DEMONSTRAÇÃO','2025-09','2026-08','CONSOLIDADO',
         (row('408','C','10.00'),row('411','C','20.00'),row('417','D','1.00'),row('2334','C','3.00')),
         {},1)

class PdfSafetyTests(unittest.TestCase):
    def run_compare(self, f=None,c=None,scope=True,rules=True,start='2026-01'):
        return reconcile_total_period(f or sample('fiscal'),c or sample('contabil'),confirmed_scope=scope,confirmed_rules=rules,scope_start=start,scope_end='2026-08')
    def test_refuses_unacknowledged_scope(self):
        with self.assertRaises(ValidationError):self.run_compare(scope=False)
    def test_refuses_unapproved_rules(self):
        with self.assertRaises(ValidationError):self.run_compare(rules=False)
    def test_refuses_wrong_date(self):
        with self.assertRaises(ValidationError):self.run_compare(start='2026-02')
    def test_refuses_wrong_company(self):
        with self.assertRaises(ValidationError):self.run_compare(c=replace(sample('contabil'),cnpj='11.111.111/0001-11'))
    def test_refuses_pseudo_pdf(self):
        with self.assertRaises(ValidationError):parse_dominio_pdf(b'not pdf','x.pdf','fiscal')
    def test_aggregated_result_and_zip(self):
        result,zip_bytes=self.run_compare()
        self.assertEqual(4,len(result['rows']))
        self.assertTrue(all(row['difference']=='0.00' for row in result['rows']))
        self.assertEqual('2026-01 a 2026-08',result['rows'][0]['period'])
        self.assertTrue(zip_bytes.startswith(b'PK'))
        self.assertEqual(0,result['ignored_count'])
if __name__=='__main__':unittest.main()
