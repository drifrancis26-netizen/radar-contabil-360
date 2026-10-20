import subprocess,os,time,atexit
env=dict(os.environ,DMF_DATA_DIR=str(__import__('pathlib').Path('demo_data').resolve()))
server=subprocess.Popen(['python','-m','uvicorn','server:app','--host','127.0.0.1','--port','8502'],cwd='.',env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
atexit.register(server.terminate)
time.sleep(1)
from playwright.sync_api import sync_playwright
from pathlib import Path
import json
out=Path('docs/screenshots');out.mkdir(parents=True,exist_ok=True)
with sync_playwright() as p:
 browser=p.chromium.launch(headless=True,args=['--no-sandbox'])
 page=browser.new_page(viewport={'width':1440,'height':1050});errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
 page.goto('http://127.0.0.1:8502/workspace');page.wait_for_timeout(1200)
 print('errors',errors);print('body',page.locator('#toast').inner_text())
 page.screenshot(path=str(out/'01_workspace.png'),full_page=True)
 page.locator('.side [data-tab=audit]').click();page.wait_for_timeout(700)
 print('rows',page.locator('#radarRows>tr:not(.detail-row)').count(),'errors',errors)
 page.screenshot(path=str(out/'02_radar.png'),full_page=True)
 page.locator('#ledgerSearch').fill('Banco');assert page.locator('#radarRows>tr:not(.detail-row)').count()==1
 page.locator('#radarRows button').first.click();assert page.locator('.detail-row:not(.hidden)').count()==1
 page.reload();page.wait_for_timeout(700);assert page.locator('#radarRows>tr:not(.detail-row)').count()==17
 page.locator('.side [data-tab=reconcile]').click();page.screenshot(path=str(out/'03_conciliacao.png'),full_page=True)
 page.locator('.side [data-tab=fiscal]').click();page.screenshot(path=str(out/'04_fiscal.png'),full_page=True)
 page.set_viewport_size({'width':390,'height':844});page.locator('.side [data-tab=overview]').click();page.screenshot(path=str(out/'05_mobile.png'),full_page=True)
 print('overflow',page.evaluate('[...document.querySelectorAll("body *")].filter(e=>e.getBoundingClientRect().right>innerWidth+1).map(e=>({tag:e.tagName,id:e.id,cls:e.className,right:e.getBoundingClientRect().right})).slice(0,12)'));assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth'), 'page overflows'
 assert not errors,errors
 print('PASS navigation, filters, account detail, reload, mobile overflow, JS errors')
 browser.close()
