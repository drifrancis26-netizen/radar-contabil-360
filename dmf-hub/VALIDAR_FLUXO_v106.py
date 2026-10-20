"""Read-only installation smoke checks. No real company database touched."""
from pathlib import Path
import json,os,sqlite3,tempfile,subprocess,shutil,sys
ROOT=Path(__file__).resolve().parent

def main():
    with tempfile.TemporaryDirectory(prefix='dmf_v106_validation_') as folder:
        os.environ['DMF_DATA_DIR']=folder
        from hub_v1 import tables
        from hub_crosscheck_v104 import _suggest_groups
        from sieg_nf_parser import parse_nf_xml,sentido_para_empresa
        from sieg_nf_match import sugerir_vinculos
        db=sqlite3.connect(':memory:')
        tables(db);tables(db)
        names={n[0] for n in db.execute("SELECT name FROM sqlite_master WHERE type='index'")}
        assert {'idx_matches_v1_company','idx_analysis_v1_latest'} <= names
        db.close()
        print('1/6 OK: migration de indices idempotente em memoria')
        bank=[{'row':0,'date':'2026-07-10','amount':'-300,00'}]
        titles=[{'row':1,'date':'2026-07-10','amount':'-100,00'}, {'row':2,'date':'2026-07-10','amount':'-200,00'}]
        found=_suggest_groups(bank,titles)
        assert len(found)==1 and found[0]['status']=='AGRUPAMENTO_SUGERIDO'
        assert all('approved' not in x for x in found)
        print('2/6 OK: N:1 é sugestao, sem baixa automatica')
        xml='''<NFe><infNFe><ide><nNF>123</nNF><dhEmi>2026-07-01</dhEmi></ide><emit><CNPJ>12345678000190</CNPJ></emit><dest><CNPJ>99888777000166</CNPJ></dest><total><ICMSTot><vNF>100.00</vNF></ICMSTot></total></infNFe></NFe>'''
        note=parse_nf_xml(xml)
        assert sentido_para_empresa(note,'12345678000190')=='emitida'
        assert sentido_para_empresa(note,'11345678000190')=='nao_pertence'
        note['sentido']='emitida'
        assert sugerir_vinculos([note],[{'id':'L','data':'2026-07-15','valor':'100,00','documento':'NF123'}])[0]['status']=='VINCULO_SUGERIDO'
        print('3/6 OK: nota XML isolada por CNPJ e confronto nao mutavel')
        from sieg_client import credentials_status,SiegNotConfigured,baixar_xmls
        assert isinstance(credentials_status()['ready'],bool)
        try:baixar_xmls('12345678000190','2026-07-01','2026-07-31')
        except SiegNotConfigured:pass
        else:raise AssertionError('SIEG download nao pode estar liberado')
        print('4/6 OK: rede SIEG desligada, nenhuma credencial exibida')
        html=(ROOT/'workspace.html').read_text(encoding='utf-8')
        assert all(x in html for x in ('import_flow_v106.js','import_flow_v106.css','workspace_v103.js'))
        assert (ROOT/'hub_import_flow_v106.py').is_file()
        print('5/6 OK: interface e API de historico de arquivos presentes')
        node=shutil.which('node')
        if node:
            for name in ('import_flow_v106.js','workspace_v103.js','workspace.js','v1.js'):
                subprocess.run([node,'--check',str(ROOT/'assets'/name)],check=True,timeout=10,stdout=subprocess.DEVNULL)
            print('6/6 OK: JS sintaticamente valido no Node')
        else:
            print('6/6 AVISO: Node ausente; JS sera testado pelo navegador')
    print('\nVALIDACAO DE INSTALACAO OK: dados empresariais nao acessados.')
if __name__=='__main__':main()
