"""Verificação não destrutiva da instalação GitHub; roda em SQLite TEMPORÁRIO."""
from __future__ import annotations
import hashlib, json, os, shutil, sqlite3, subprocess, tempfile
from pathlib import Path

ROOT=Path(__file__).resolve().parent
SHAS={
 'reconciliation_v08.py':'7fb50789d9ac49551a3d39a9b6ffd21345c74d35',
 'reconciliation_v1.py':'ff8f1ad9a5cea7f4921fb1b5b74278a6af76b534',
 'hub_v1.py':'a82d6dab40e39cd664b925088c8b8606342204b3',
 'finance_gerente_max.py':'c3cf1669664455826815821b6021ca70c00597e6',
 'assets/radar_elite.js':'5ee64a9c4891af8a42343d047d1f5b9d4df259c6',
 'assets/radar_elite.css':'e190e73b72aadf65b6e4d375ab6c845fb67a6eff',
 'integrated_tests/test_recon_ref_substring.py':'b974005dbcb7145869e97816c53a929104a1e5dd',
 'integrated_tests/test_recon_performance_equivalence.py':'925cd5ec614b74fe1377edfa4abe33c01bf961e7',
 'integrated_tests/test_sqlite_indexes.py':'5f521a69f59a9ee374b36381be90d7d234109b6b',
 'integrated_tests/test_radar_linegraph_visual.py':'c9faef95ebc709cc3d356ebbe177ccf80db11927',
 'integrated_tests/radar_linegraph_probe.cjs':'69a3e74067017af1f9deb5c2885e41ea594cbd7b',
 'integrated_tests/test_gerente_max_tolerancia.py':'c8c9fa0da28982f2546226ac6ef1d3b65969a432',
}

def git_blob(path):
    b=path.read_bytes();return hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()

def main():
    print('[1] Integridade do codigo publicado na main do GitHub...')
    for f,expected in SHAS.items():
        actual=git_blob(ROOT/f)
        assert actual==expected, f'Arquivo diferente do GitHub: {f}'
    print('    OK: 12 arquivos conferidos por Git SHA.')
    print('[2] Banco de dados de TESTE TEMPORARIO...')
    with tempfile.TemporaryDirectory(prefix='dmf_validar_') as d:
        # Importar apos apontar a pasta temporaria; nao tocar na base persistida.
        os.environ['DMF_DATA_DIR']=d
        import hub_v1
        from reconciliation_v08 import suggest
        from reconciliation_v1 import enrich
        db=sqlite3.connect(':memory:')
        try:
            hub_v1.tables(db);hub_v1.tables(db)
            expected={'idx_matches_v1_company','idx_analysis_v1_latest'}
            actual={v[0] for v in db.execute("SELECT name FROM sqlite_master WHERE type='index'")}
            assert expected.issubset(actual)
            versions=[x[0] for x in db.execute('SELECT version FROM schema_migrations ORDER BY version')]
            assert versions==[1,2],versions
            assert any('USING INDEX' in str(v) for v in db.execute("EXPLAIN QUERY PLAN SELECT id FROM matches_v1 WHERE company_id='c'"))
        finally:db.close()
        print('    OK: indices criados e migration idempotente.')
        print('[3] Confronto de referencia: substring nao pode sugerir parcial...')
        bank=[{'company_id':'c','id':'b','account_id':'a','date':'2026-10-15','amount':'-400.00','description':'PIX 9912345','document_ref':''}]
        fin=[{'company_id':'c','id':'f','payment_date':'2026-10-15','amount':'-1000.00','description':'Fornecedor','document_ref':'123'}]
        s=suggest(bank,fin);enrich(s,bank,fin)
        assert not s[0]['partial_candidates'] and s[0]['approved'] is False
        bank[0]['description']='TITULO 123';s=suggest(bank,fin);enrich(s,bank,fin)
        assert len(s[0]['partial_candidates'])==1 and s[0]['approved'] is False
        print('    OK: sem aprovacao automatica ou falso positivo.')
        print('[4] Interface e API em memoria...')
        from fastapi.testclient import TestClient
        from server import app
        with TestClient(app,base_url='http://127.0.0.1:8501') as c:
            assert c.get('/api/health').status_code==200
            assert c.get('/workspace').status_code==200
            assert c.get('/assets/radar_elite.js').status_code==200
            assert c.get('/api/bootstrap').status_code==200
        from hub_api import _db
        with _db() as con:
            assert con.execute('SELECT count(*) FROM companies').fetchone()[0]==0
        print('    OK: paginas/API disponiveis e empresa nao pre-cadastrada.')
    print('[5] Grafico acessivel (Node opcional)...')
    node=shutil.which('node')
    if node:
        out=subprocess.run([node,str(ROOT/'integrated_tests/radar_linegraph_probe.cjs'),str(ROOT/'assets/radar_elite.js')],check=True,text=True,capture_output=True,timeout=15)
        r=json.loads(out.stdout)
        assert all(r[x] for x in ('vazio_sem_svg','role','aria','gradiente','uids_distintos'))
        assert r['pts_nav']==4 and r['titles']==4 and r['menor_y']>=22
        print('    OK: contrato visual verificado pelo Node.')
    else:
        print('    AVISO: Node ausente. Os graficos funcionam no navegador, mas a sonda opcional foi ignorada.')
    print('\n[SUCESSO] Verificacoes basicas aprovadas; nenhum dado empresarial foi alterado.')

if __name__=='__main__':
    main()
