import io, json, os, re, tempfile, unittest
from pathlib import Path
from fastapi.testclient import TestClient
from hub_imports import process,dec
from server import app
import hub_api

SAMPLES=Path('/mnt/data')
BAL=SAMPLES/'Balancete.xlsx'
BB=SAMPLES/'Banco do Brasil_Agosto.pdf'
SANT=SAMPLES/'Extrato Corrente Santander_Agosto.pdf'

class V060Tests(unittest.TestCase):
 def _need(self,*files):
  if not all(p.exists() for p in files):self.skipTest('Arquivos de validação externos não fazem parte do ZIP.')
 def test_balance_original_excel(self):
  self._need(BAL)
  out=process(BAL.read_bytes(),BAL.name,'balancete')
  self.assertEqual(len(out['rows']),252)
  self.assertEqual(out['metadata']['analytic'],165)
  self.assertIn('706',out['metadata']['scope'])
  self.assertEqual(out['metadata']['cnpj'],'96.701.123/0001-29')
  self.assertEqual(out['rows'][0]['debito'],'201270540,58')
  self.assertEqual(out['rows'][0]['saldo_anterior'],'')
  self.assertEqual(next(x for x in out['rows'] if x['codigo']=='9')['saldo_atual'],'42,06')
  self.assertEqual(next(x for x in out['rows'] if x['codigo']=='172')['saldo_atual'],'-1903469,56')
  self.assertEqual(sum(x['analitica']=='SIM' for x in out['rows']),165)
 def test_bank_bb_reversals_preserved(self):
  self._need(BB)
  out=process(BB.read_bytes(),BB.name,'bank')
  self.assertEqual(len(out['rows']),30)
  self.assertEqual(out['metadata']['reversals'],15)
  self.assertEqual(out['metadata']['netMovement'],'0,00')
  self.assertEqual(out['metadata']['company_detected'],'GRAOS DA TERRA LTDA')
 def test_santander_sign_and_balance(self):
  self._need(SANT)
  out=process(SANT.read_bytes(),SANT.name,'bank')
  self.assertEqual(len(out['rows']),240)
  self.assertEqual(out['metadata']['netMovement'],'42,06')
  self.assertEqual(out['rows'][0]['valor'],'-7000,00')
 def test_generic_pdf_cannot_claim_financial(self):
  self._need(BB)
  with self.assertRaisesRegex(ValueError,'Arquivo identificado como bank'):
   process(BB.read_bytes(),BB.name,'finance')
 def test_financial_csv(self):
  raw=b'data;documento;valor;descricao\n12/08/2026;123;984,85;Consorcio\n'
  out=process(raw,'finance.csv','finance')
  self.assertEqual(out['rows'][0]['documento'],'123')
  self.assertEqual(out['rows'][0]['valor'],'984,85')
 def test_no_ocr_claim(self):
  with self.assertRaises(ValueError):process(b'%PDF-1.7 not real','bad.pdf','bank')
 def test_integrated_api_storage_and_scope(self):
  self._need(BAL,BB,SANT)
  with tempfile.TemporaryDirectory() as d:
   hub_api.STORE=Path(d);hub_api.DB=Path(d)/'files.db'
   with TestClient(app,base_url='http://127.0.0.1:8501') as c:
    csrf=c.get('/api/bootstrap').json()['csrf']
    head={'x-dmf-csrf':csrf}
    for kind,path,count in [('balancete',BAL,252),('bank',BB,30),('bank',SANT,240)]:
     res=c.post('/api/v2/parse',headers=head,data={'kind':kind},files={'file':(path.name,path.read_bytes())})
     self.assertEqual(res.status_code,200,res.text[:900])
     self.assertEqual(len(res.json()['rows']),count)
    r=c.post('/api/v2/archive',headers=head,data={'kind':'balancete','company_id':'empresa_743',
     'company_cnpj':'96.701.123/0001-29','company_name':'GRAOS DA TERRA LTDA','confirm_scope':'false'},
     files={'file':(BAL.name,BAL.read_bytes())})
    self.assertEqual(r.status_code,409,r.text)
    r=c.post('/api/v2/archive',headers=head,data={'kind':'balancete','company_id':'empresa_743',
     'company_cnpj':'96.701.123/0001-29','company_name':'GRAOS DA TERRA LTDA','confirm_scope':'true'},
     files={'file':(BAL.name,BAL.read_bytes())})
    self.assertEqual(r.status_code,200,r.text)
    r2=c.post('/api/v2/archive',headers=head,data={'kind':'balancete','company_id':'empresa_743',
     'company_cnpj':'96.701.123/0001-29','company_name':'GRAOS DA TERRA LTDA','confirm_scope':'true'},
     files={'file':(BAL.name,BAL.read_bytes())})
    self.assertEqual(r2.json()['duplicate'],True)
    block=c.post('/api/v2/archive',headers=head,data={'kind':'bank','company_id':'scagro',
     'company_cnpj':'11.111.111/0001-11','company_name':'SCAGRO LTDA','confirm_scope':'true'},
     files={'file':(BB.name,BB.read_bytes())})
    self.assertEqual(block.status_code,409,block.text)
    saved=c.get('/api/v2/library/empresa_743')
    self.assertEqual(saved.status_code,200)
    self.assertEqual(len(saved.json()['documents']),1)
    state=c.get('/api/v2/sieg/status').json();self.assertFalse(state['api_key_exposed'])
 def test_front_and_legacy(self):
  with TestClient(app,base_url='http://127.0.0.1:8501') as c:
   a=c.get('/');f=c.get('/fiscal-antigo')
   self.assertEqual(a.status_code,200)
   self.assertIn('/assets/empresas.js',a.text) # v1.2: raiz é a lista de empresas
   self.assertIn('/assets/inicio.js',c.get('/empresa').text)
   self.assertIn('/assets/v1.js',c.get('/workspace').text) # workspace autoritativo segue em /workspace
   self.assertIn('app.js',f.text)
   self.assertIn('Financeiro',c.get('/assets/app360.js').text)
   self.assertNotIn('DMF_SIEG_API_KEY=',c.get('/assets/app360.js').text)
