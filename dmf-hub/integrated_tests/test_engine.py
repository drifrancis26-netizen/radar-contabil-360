import csv
import io
import json
import unittest
import zipfile
from decimal import Decimal

from engine import (
    ValidationError, br_decimal, csv_bytes, export_zip, list_sheets,
    parse_money, parse_period, read_table, reconcile, validate_rules,
)

RULES=[
    {"grupo":"VENDAS","codigos_fiscais":"5000","contas_contabeis":"408","sinal_fiscal":1,"sinal_contabil":1,"operacional":True},
    {"grupo":"DEVOLUÇÕES","codigos_fiscais":"1402","contas_contabeis":"417","sinal_fiscal":1,"sinal_contabil":1,"operacional":True},
]
COLUMNS={k:k for k in ("empresa","estabelecimento","competencia","codigo","valor","documento")}
SCOPE={"empresa":"DEMO001","estabelecimento":"MATRIZ","inicio":"2026-01","fim":"2026-02"}

def csv_table(lines, filename="x.csv"):
    return read_table(("empresa;estabelecimento;competencia;codigo;valor;documento\n"+"\n".join(lines)+"\n").encode(),filename)

def minimal_xlsx(rows, formulas=False):
    ns='http://schemas.openxmlformats.org/spreadsheetml/2006/main'
    sheet=[]
    for i,row in enumerate(rows,1):
        cells=[]
        for j,value in enumerate(row):
            col=chr(65+j)
            if formulas and i==2 and j==4:
                cells.append(f'<c r="{col}{i}"><f>1+1</f><v>2</v></c>')
            else:
                cells.append(f'<c r="{col}{i}" t="inlineStr"><is><t>{value}</t></is></c>')
        sheet.append(f'<row r="{i}">{"".join(cells)}</row>')
    payload=(f'<worksheet xmlns="{ns}"><sheetData>{"".join(sheet)}</sheetData></worksheet>').encode()
    b=io.BytesIO()
    with zipfile.ZipFile(b,'w') as z:
        z.writestr('xl/workbook.xml',f'<workbook xmlns="{ns}" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets><sheet name="Dados" sheetId="1" r:id="rId1"/></sheets></workbook>')
        z.writestr('xl/_rels/workbook.xml.rels','<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Target="worksheets/sheet1.xml" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet"/></Relationships>')
        z.writestr('xl/worksheets/sheet1.xml',payload)
    return b.getvalue()

class Tests(unittest.TestCase):
    def setUp(self):
        self.f=csv_table([
            'DEMO001;MATRIZ;2026-01;5000;1.250,00;F1',
            'DEMO001;MATRIZ;2026-01;1402;100,00;F2',
            'DEMO001;MATRIZ;2026-02;5000;2000,00;F3',
            'DEMO001;MATRIZ;2026-02;1402;50,00;F4',
        ],'fiscal.csv')
        self.c=csv_table([
            'DEMO001;MATRIZ;2026-01;408;1250,00;F1',
            'DEMO001;MATRIZ;2026-01;417;100,00;F2',
            'DEMO001;MATRIZ;2026-02;408;2000,00;F3',
            'DEMO001;MATRIZ;2026-02;417;45,00;F4',
        ],'contabil.csv')

    def test_monetary_decimal_precise(self):
        self.assertEqual(parse_money('1.234,567','BR'),Decimal('1234.567'))
        self.assertEqual(parse_money('(1.234,50)','BR'),Decimal('-1234.50'))
        self.assertEqual(parse_money('1,234.50','EN'),Decimal('1234.50'))
        self.assertEqual(br_decimal(Decimal('-1234567.891')),'-1.234.567,891')
        with self.assertRaises(ValidationError):parse_money('1.234','BR')
        with self.assertRaises(ValidationError):parse_money('1,234','EN')
        with self.assertRaises(ValidationError):parse_money('1e9','EN')

    def test_difference_and_reconciliation(self):
        res=reconcile(self.f,self.c,COLUMNS,COLUMNS,SCOPE,RULES)
        self.assertEqual(len(res['resumo']),4)
        self.assertEqual([r['status'] for r in res['resumo']],['CONCILIADO','CONCILIADO','CONCILIADO','DIFERENÇA'])
        self.assertEqual(res['resumo'][3]['diferenca'],Decimal('5.00'))
        self.assertFalse(res['evidencia']['total_conciliado'])
        self.assertEqual(len(res['rastreabilidade']),8)
        self.assertEqual(len(res['documentos']),4)

    def test_all_equal(self):
        c=csv_table(['DEMO001;MATRIZ;2026-01;408;1250,00;F1','DEMO001;MATRIZ;2026-01;417;100,00;F2',
        'DEMO001;MATRIZ;2026-02;408;2000,00;F3','DEMO001;MATRIZ;2026-02;417;50,00;F4'])
        res=reconcile(self.f,c,COLUMNS,COLUMNS,SCOPE,RULES)
        self.assertTrue(res['evidencia']['total_conciliado'])

    def test_no_rows_not_zero(self):
        f=csv_table(['DEMO001;MATRIZ;2026-01;5000;100;F1'])
        c=csv_table(['DEMO001;MATRIZ;2026-01;408;100;F1'])
        res=reconcile(f,c,COLUMNS,COLUMNS,SCOPE,RULES)
        self.assertEqual([r['status'] for r in res['resumo']],['CONCILIADO','SEM EVIDÊNCIA','SEM EVIDÊNCIA','SEM EVIDÊNCIA'])

    def test_missing_source(self):
        c=csv_table(['DEMO001;MATRIZ;2026-01;417;100,00;F2'])
        res=reconcile(self.f,c,COLUMNS,COLUMNS,SCOPE,RULES)
        self.assertEqual(res['resumo'][0]['status'],'FALTA FONTE')

    def test_cross_company_blocked(self):
        f=csv_table(['DEMO002;MATRIZ;2026-01;5000;100,00;F1'])
        with self.assertRaisesRegex(ValidationError,'BLOQUEADA'):
            reconcile(f,self.c,COLUMNS,COLUMNS,SCOPE,RULES)

    def test_cross_branch_blocked(self):
        f=csv_table(['DEMO001;FILIAL;2026-01;5000;100,00;F1'])
        with self.assertRaisesRegex(ValidationError,'BLOQUEADA'):
            reconcile(f,self.c,COLUMNS,COLUMNS,SCOPE,RULES)

    def test_unknown_code_tracked(self):
        f=csv_table(['DEMO001;MATRIZ;2026-01;9999;8,00;F9','DEMO001;MATRIZ;2026-01;5000;10,00;F1'])
        c=csv_table(['DEMO001;MATRIZ;2026-01;408;10,00;F1'])
        res=reconcile(f,c,COLUMNS,COLUMNS,SCOPE,RULES)
        self.assertEqual(len(res['excluidos']),1)
        self.assertEqual(res['excluidos'][0]['codigo'],'9999')
        self.assertEqual(res['resumo'][0]['status'],'CONCILIADO')

    def test_duplicate_not_discarded(self):
        f=csv_table(['DEMO001;MATRIZ;2026-01;5000;10,00;F1','DEMO001;MATRIZ;2026-01;5000;10,00;F1'])
        c=csv_table(['DEMO001;MATRIZ;2026-01;408;20,00;F1'])
        res=reconcile(f,c,COLUMNS,COLUMNS,SCOPE,RULES)
        self.assertEqual(res['resumo'][0]['fiscal'],Decimal('20.00'))
        self.assertTrue(any(v['tipo']=='POSSÍVEL_REPETIÇÃO' for v in res['avisos']))

    def test_precision_no_rounding(self):
        f=csv_table(['DEMO001;MATRIZ;2026-01;5000;0,333;F1','DEMO001;MATRIZ;2026-01;5000;0,333;F2'])
        c=csv_table(['DEMO001;MATRIZ;2026-01;408;0,666;F1'])
        res=reconcile(f,c,COLUMNS,COLUMNS,SCOPE,RULES)
        self.assertEqual(res['resumo'][0]['fiscal'],Decimal('0.666'))
        self.assertEqual(res['resumo'][0]['diferenca'],Decimal('0.000'))
        self.assertTrue(any(w['tipo']=='PRECISÃO' for w in res['avisos']))

    def test_invalid_period_blocks(self):
        f=csv_table(['DEMO001;MATRIZ;2026-14;5000;10,00;F1'])
        with self.assertRaisesRegex(ValidationError,'BLOQUEADA'):
            reconcile(f,self.c,COLUMNS,COLUMNS,SCOPE,RULES)

    def test_invalid_rules_duplicates(self):
        with self.assertRaises(ValidationError):
            validate_rules(RULES+[dict(RULES[0],grupo='OUTROS')])

    def test_report_zip_evidence(self):
        res=reconcile(self.f,self.c,COLUMNS,COLUMNS,SCOPE,RULES)
        b=export_zip(res)
        with zipfile.ZipFile(io.BytesIO(b)) as z:
            self.assertEqual(len(z.namelist()),8)
            mf=json.loads(z.read('06_manifesto_auditoria.json'))
            self.assertEqual(mf['linhas_incluidas'],8)
            self.assertEqual(mf['fontes'][0]['sha256'],self.f.sha256)
            self.assertIn('5.00',z.read('01_resumo_mensal.csv').decode('utf-8-sig'))

    def test_csv_multiseparator(self):
        csv_=b'empresa,estabelecimento,competencia,codigo,valor,documento\nDEMO001,MATRIZ,2026-01,5000,1234.56,F1\n'
        t=read_table(csv_,'f.csv',delimiter=',')
        self.assertEqual(len(t.entries),1)

    def test_csv_injection_escaped_and_json_preserved(self):
        f=csv_table(['DEMO001;MATRIZ;2026-01;5000;10,00;=HYPERLINK(1)'])
        c=csv_table(['DEMO001;MATRIZ;2026-01;408;10,00;=HYPERLINK(1)'])
        result=reconcile(f,c,COLUMNS,COLUMNS,SCOPE,RULES)
        with zipfile.ZipFile(io.BytesIO(export_zip(result))) as z:
            trace=z.read('03_rastreabilidade.csv').decode('utf-8-sig')
            raw=json.loads(z.read('08_rastreabilidade_original.json'))
            self.assertIn("'=HYPERLINK(1)",trace)
            self.assertEqual(raw[0]['documento'],'=HYPERLINK(1)')

    def test_xlsx_read(self):
        rows=[['empresa','estabelecimento','competencia','codigo','valor','documento'],['DEMO001','MATRIZ','2026-01','5000','1234,56','F1']]
        raw=minimal_xlsx(rows)
        self.assertEqual(list_sheets(raw,'demo.xlsx'),['Dados'])
        tb=read_table(raw,'demo.xlsx',sheet='Dados')
        self.assertEqual(tb.entries[0][1]['valor'],'1234,56')

    def test_xlsx_formula_blocked(self):
        rows=[['empresa','estabelecimento','competencia','codigo','valor','documento'],['DEMO001','MATRIZ','2026-01','5000','2','F1']]
        raw=minimal_xlsx(rows,formulas=True)
        with self.assertRaisesRegex(ValidationError,'Fórmula'):
            read_table(raw,'demo.xlsx',sheet='Dados')

if __name__=='__main__':unittest.main()
