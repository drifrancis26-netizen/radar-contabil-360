import subprocess,os,time,atexit,tempfile
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
root=Path(os.environ.get('DMF_TEST_DOCUMENTS',str(Path.cwd()/'reference'))); temp=tempfile.TemporaryDirectory();env=dict(os.environ,DMF_DATA_DIR=temp.name)
server=subprocess.Popen(['python','-m','uvicorn','server:app','--host','127.0.0.1','--port','8503'],cwd='.',env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
atexit.register(server.terminate);time.sleep(1)
with sync_playwright() as pw:
 b=pw.chromium.launch(headless=True,args=['--no-sandbox']);p=b.new_page(viewport={'width':1440,'height':1000});errors=[];p.on('pageerror',lambda e:errors.append(str(e)))
 p.route('**/api/v4/cnpj/**',lambda r:r.fulfill(status=503,content_type='application/json',body='{"detail":"Consulta desabilitada no teste offline"}'))
 p.goto('http://127.0.0.1:8503/workspace');p.wait_for_timeout(400)
 p.locator('.side [data-tab=company]').click();p.locator('#cnpj').fill('96701123000129');p.locator('#name').fill('GRAOS DA TERRA LTDA');p.locator('#companyForm .primary').click();expect(p.locator('#plan')).to_have_class('active')
 p.locator('#planFile').set_input_files(str(root/'Contas.pdf'));p.locator('#planInspect').click();expect(p.locator('#planCount')).to_contain_text('350',timeout=20000)
 p.locator('#planConfirm').check();p.locator('#planSave').click();expect(p.locator('#overview')).to_have_class('active')
 p.locator('.side [data-tab=reconcile]').click()
 for id,value in [('bankName','Santander'),('bankCompe','033'),('bankBranch','1788'),('bankNumber','0013002426-0'),('bankCode','9')]:p.locator('#'+id).fill(value)
 p.locator('#bankForm .primary').click();p.wait_for_timeout(300)
 p.locator('.side [data-tab=reconcile]').click();p.locator('#bankSelector').select_option(index=1)
 p.locator('#uploadFile').set_input_files(str(root/'Extrato Corrente Santander_Agosto(1).pdf'));p.wait_for_timeout(1000);p.locator('#uploadForm .primary').click()
 expect(p.locator('#saveBank')).to_be_visible(timeout=20000);expect(p.locator('#saveBank')).to_be_disabled();assert p.locator('#reconResults tbody tr').count()==240
 p.locator('#confirmBank').check();p.locator('#saveBank').click();expect(p.locator('#reconResults')).to_contain_text('arquivado',timeout=20000)
 p.locator('.side [data-tab=audit]').click();p.locator('[data-pane=imports]').click();p.locator('#auditFile').set_input_files(str(root/'Balancete_atualizado.pdf'));p.locator('#auditForm .primary').click()
 expect(p.locator('#mAccounts')).to_have_text('252',timeout=20000);expect(p.locator('#auditStatus')).to_contain_text('25 contas fora');p.locator('#ledgerSearch').fill('SANTANDER');assert p.locator('#radarRows>tr:not(.detail-row)').count()>=2
 p.locator('[data-pane=movement]').click();p.locator('#movementFile').set_input_files(str(root/'Comparativo de Movimento grãos.pdf'));p.locator('#movementForm .primary').click();expect(p.locator('#movementAccount')).to_be_visible(timeout=20000)
 p.locator('#movementAccount').select_option('408');assert p.locator('.chart-column').count()==8
 p.reload();p.wait_for_timeout(800);expect(p.locator('#mAccounts')).to_have_text('252');p.locator('[data-pane=movement]').click();expect(p.locator('#movementAccount')).to_be_visible()
 # Register second company; verify prior analysis cleared and module locked.
 p.locator('.side [data-tab=company]').click();p.locator('#cnpj').fill('11222333000181');p.locator('#name').fill('EMPRESA TESTE ISOLAMENTO');p.locator('#companyForm .primary').click();p.wait_for_timeout(400);assert p.locator('#radarRows>tr').count()==0
 assert not errors,errors
 print('PASS UI cadastro, plano 350 contas, banco, prévia 240 movimentos, confirmação, balancete 252 contas, movimento 8 meses, persistência, isolamento entre empresas.');b.close()
server.terminate();server.wait();temp.cleanup()
