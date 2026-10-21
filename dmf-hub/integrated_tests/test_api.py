import hashlib
import io
import json
import zipfile
import unittest
from fastapi.testclient import TestClient

from server import app, DEMO_F, DEMO_C, DEMO_RULES, DEMO_SCOPE, _SESSIONS, _REPORTS


def _params():
    return {'confirmed':True,'scope':DEMO_SCOPE,'rules':DEMO_RULES,
            'columns':{kind:{k:k for k in ('empresa','estabelecimento','competencia','codigo','valor','documento')} for kind in ('fiscal','contabil')},
            'source_options':{kind:{'sheet':'CSV','header_line':1,'delimiter':'auto'} for kind in ('fiscal','contabil')},
            'locale':{'fiscal':'BR','contabil':'BR'}}


class APITests(unittest.TestCase):
    def setUp(self):
        self.c=TestClient(app,base_url='http://127.0.0.1:8501')
        r=self.c.get('/api/bootstrap')
        self.assertEqual(r.status_code,200)
        self.csrf=r.json()['csrf']
    def tearDown(self): self.c.close()

    def _upload(self, data_f=DEMO_F, data_c=DEMO_C, params=None):
        return self.c.post('/api/reconcile',headers={'X-DMF-CSRF':self.csrf},
             data={'params':json.dumps(params or _params())},files={'fiscal':('fiscal.csv',data_f,'text/csv'), 'contabil':('contabil.csv',data_c,'text/csv')})

    def test_frontend_assets_are_local_and_compiled(self):
        h=self.c.get('/fiscal-antigo')
        self.assertEqual(h.status_code,200)
        self.assertIn('/assets/app.js',h.text)
        self.assertIn('/assets/ui.css',h.text)
        self.assertNotIn('unpkg.com',h.text)
        self.assertNotIn('cdn.tailwindcss.com',h.text)
        js=self.c.get('/assets/app.js')
        self.assertEqual(js.status_code,200)
        self.assertIn('function formatBackend(',js.text)
        self.assertNotIn('text/babel',js.text)

    def test_initial_demo_true_engine(self):
        r=self.c.get('/api/demo');self.assertEqual(r.status_code,200)
        d=r.json();self.assertEqual([x['status'] for x in d['rows']],['conciliado','conciliado','conciliado','divergente'])
        self.assertEqual(d['rows'][3]['difference'],'5.00')
        self.assertEqual(d['manifest']['fontes'][0]['sha256'],hashlib.sha256(DEMO_F).hexdigest())
        self.assertTrue(d['manifest']['fontes'][0]['arquivo'].endswith('.csv'))
        self.assertEqual(d['mode'],'demo')

    def test_inspect_upload_real_csv(self):
        r=self.c.post('/api/inspect',headers={'X-DMF-CSRF':self.csrf},files={'file':('f.csv',DEMO_F,'text/csv')})
        self.assertEqual(r.status_code,200,r.text)
        o=r.json();self.assertEqual(o['row_count'],4);self.assertEqual(o['headers'][0],'empresa')
        self.assertEqual(o['preview'][0]['line'],2)

    def test_reconcile_real_upload_export(self):
        r=self._upload();self.assertEqual(r.status_code,200,r.text)
        d=r.json();self.assertEqual(d['rows'][3]['difference'],'5.00')
        self.assertEqual(d['rows'][3]['status'],'divergente')
        out=self.c.get('/api/export/'+d['report_id'])
        self.assertEqual(out.status_code,200)
        with zipfile.ZipFile(io.BytesIO(out.content)) as z:
            self.assertEqual(len(z.namelist()),8)
            manifest=json.loads(z.read('06_manifesto_auditoria.json'))
            self.assertEqual(manifest['fontes'][1]['sha256'],hashlib.sha256(DEMO_C).hexdigest())
            self.assertIn(b'5.00',z.read('01_resumo_mensal.csv'))

    def test_missing_confirmation_and_csrf_blocked(self):
        self.assertEqual(self.c.post('/api/reconcile', data={'params':json.dumps(_params())}).status_code,403)
        p=_params();p['confirmed']=False
        self.assertEqual(self._upload(params=p).status_code,422)

    def test_cross_establishment_blocked(self):
        f=DEMO_F.replace(b'MATRIZ',b'FILIAL',1)
        r=self._upload(data_f=f)
        self.assertEqual(r.status_code,422);self.assertIn('BLOQUEADA',r.json()['detail'])

    def test_unknown_code_never_invented(self):
        f=DEMO_F.replace(b'5000;',b'9999;',1)
        r=self._upload(data_f=f)
        self.assertEqual(r.status_code,200,r.text)
        d=r.json();self.assertEqual(d['ignored_count'],1)
        self.assertTrue(any(w['tipo']=='FORA_ESCOPO' for w in d['warnings']))

    def test_cross_session_cannot_download(self):
        d=self.c.get('/api/demo').json()
        with TestClient(app,base_url='http://127.0.0.1:8501') as stranger:
            stranger.get('/api/bootstrap')
            r=stranger.get('/api/export/'+d['report_id'])
            self.assertEqual(r.status_code,404)

    def test_origin_host_security(self):
        r=self.c.post('/api/inspect',headers={'Origin':'https://evil.example','X-DMF-CSRF':self.csrf})
        self.assertEqual(r.status_code,403)
        with TestClient(app,base_url='http://anything.test') as outside:
            self.assertEqual(outside.get('/api/health').status_code,403)

    def test_oversize_upload_and_invalid_extension(self):
        buf=b'a'*(15*1024*1024+1)
        r=self.c.post('/api/inspect',headers={'X-DMF-CSRF':self.csrf},files={'file':('big.csv',buf,'text/csv')})
        self.assertIn(r.status_code,(413,422))
        r2=self.c.post('/api/inspect',headers={'X-DMF-CSRF':self.csrf},files={'file':('input.pdf',b'%PDF','application/pdf')})
        self.assertEqual(r2.status_code,422)

    def test_inspect_xlsx_and_sheet_metadata(self):
        from test_engine import minimal_xlsx
        rows=[['empresa','estabelecimento','competencia','codigo','valor','documento'],
              ['DEMO001','MATRIZ','2026-01','5000','1250,00','X-001']]
        workbook=minimal_xlsx(rows)
        r=self.c.post('/api/inspect',headers={'X-DMF-CSRF':self.csrf},files={'file':('contabil.xlsx',workbook,'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')})
        self.assertEqual(r.status_code,200,r.text)
        data=r.json();self.assertEqual(data['sheets'],['Dados']);self.assertEqual(data['row_count'],1)
        self.assertEqual(data['preview'][0]['data']['valor'],'1250,00')

    def test_inspect_xlsx_bad_header_can_be_corrected(self):
        from test_engine import minimal_xlsx
        workbook=minimal_xlsx([['empresa','estabelecimento','competencia','codigo','valor','documento'],
                               ['DEMO001','MATRIZ','2026-01','5000','10,00','X1']])
        r=self.c.post('/api/inspect',headers={'X-DMF-CSRF':self.csrf},data={'header_line':'4'},
                      files={'file':('teste.xlsx',workbook,'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')})
        self.assertEqual(r.status_code,200,r.text)
        self.assertEqual(r.json()['headers'],[])
        self.assertEqual(r.json()['sheets'],['Dados'])
        self.assertTrue(r.json()['warning'])

    def test_no_persistence_to_customer_files(self):
        files_before=list(__import__('pathlib').Path(__file__).parent.parent.glob('*.csv'))
        self._upload();self.assertEqual(files_before,list(__import__('pathlib').Path(__file__).parent.parent.glob('*.csv')))

if __name__=='__main__':unittest.main()
