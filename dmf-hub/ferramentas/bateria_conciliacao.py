"""Bateria de testes da Conciliação contra um servidor local já iniciado.

Uso (sempre numa CÓPIA da pasta de dados, porque aprova e reabre lançamentos):
    DMF_DATA_DIR=/copia python -m uvicorn server:app --port 8611
    python ferramentas/bateria_conciliacao.py 8611 /copia/arquivos.db company_<cnpj>
Testa sessão/CSRF/origem, ids maliciosos, uploads gigantes, tempo do motor, servidor livre durante aprovações,
aprovações em paralelo, entradas inválidas e integridade de valores e sinais."""
import http.client, json, sys, time, threading, sqlite3, statistics, uuid
from concurrent.futures import ThreadPoolExecutor

H, P = 'localhost', int(sys.argv[1]) if len(sys.argv) > 1 else 8611
DB = sys.argv[2]
CID = sys.argv[3]
R = []


def req(method, path, body=None, headers=None, cookie=None, raw=None):
    c = http.client.HTTPConnection(H, P, timeout=300)
    h = {'Host': f'localhost:{P}'}
    if cookie: h['Cookie'] = cookie
    if body is not None:
        raw = json.dumps(body).encode(); h['Content-Type'] = 'application/json'
    if raw is not None: h['Content-Length'] = str(len(raw))
    h.update(headers or {})
    t = time.perf_counter(); c.request(method, path, raw, h); r = c.getresponse(); d = r.read(); dt = time.perf_counter() - t
    ck = r.getheader('set-cookie') or ''
    try: j = json.loads(d)
    except Exception: j = None
    return r.status, j, dt, r, ck, d


def check(nome, ok, info=''):
    R.append((nome, bool(ok), info)); print(('OK   ' if ok else 'FALHA'), nome, info, flush=True)


st, j, _, _, ck, _ = req('GET', '/api/bootstrap')
COOKIE = ck.split(';')[0]; CSRF = j['csrf']
AUTH = {'x-dmf-csrf': CSRF}

db = sqlite3.connect(DB)
pares = []
for bid, meta in db.execute("select id, metadata_json from uploads where kind='bank'"):
    m = json.loads(meta); fid = m.get('finance_source_id')
    if fid: pares.append((bid, fid, m.get('count'), m.get('bank')))
pares.sort(key=lambda x: -(x[2] or 0))

# ---------------- segurança
check('sem sessão → 401', req('GET', f'/api/v11/company/{CID}/motor/lancamentos?bank_upload_id={pares[0][0]}')[0] == 401)
check('POST sem CSRF → 403', req('POST', f'/api/v11/company/{CID}/motor/decision', {'action': 'APROVAR', 'items': [{'bank_row': 0}]}, cookie=COOKIE)[0] == 403)
check('Host externo → 403', req('GET', '/api/v4/companies', headers={'Host': 'evil.com'}, cookie=COOKIE)[0] == 403)
check('Origin externo → 403', req('POST', f'/api/v11/company/{CID}/motor/decision', {}, headers={**AUTH, 'Origin': 'http://evil.com'}, cookie=COOKIE)[0] == 403)
check('DNS rebinding (Host localhost.evil.com) → 403', req('GET', '/api/v4/companies', headers={'Host': 'localhost.evil.com'}, cookie=COOKIE)[0] == 403)
for bad in ['..%2F..%2Fetc', 'a%27%20OR%201%3D1--', '%3Cscript%3E', 'x' * 150]:
    s = req('GET', f'/api/v11/company/{bad}/motor/lancamentos', cookie=COOKIE)[0]
    check(f'company_id malicioso {bad[:20]} recusado', s in (404, 422), str(s))
s = req('GET', f'/api/v11/company/{CID}/motor/lancamentos?bank_upload_id=..%2F..%2Fx', cookie=COOKIE)[0]
check('bank_upload_id com traversal recusado', s in (404, 409, 422), str(s))
s = req('GET', f"/api/v11/company/{CID}/motor/lancamentos?bank_upload_id=x'%20OR%20'1'='1", cookie=COOKIE)[0]
check('bank_upload_id com SQL recusado', s in (404, 409, 422), str(s))
# arquivo de outra empresa: id de upload que não é desta empresa
s = req('GET', f'/api/v11/company/company_00000000000000/motor/lancamentos?bank_upload_id={pares[0][0]}', cookie=COOKIE)[0]
check('extrato acessado por outra empresa recusado', s in (404, 422), str(s))
# corpo gigante declarado
s = req('POST', f'/api/v3/company/{CID}/upload', headers={**AUTH, 'Content-Type': 'multipart/form-data; boundary=x', 'Content-Length': str(900 * 1024 * 1024)}, cookie=COOKIE, raw=b'')[0] if False else None
c = http.client.HTTPConnection(H, P, timeout=30)
c.putrequest('POST', f'/api/v3/company/{CID}/upload', skip_host=True); c.putheader('Host', f'localhost:{P}'); c.putheader('Cookie', COOKIE); c.putheader('x-dmf-csrf', CSRF)
c.putheader('Content-Type', 'multipart/form-data; boundary=x'); c.putheader('Content-Length', str(900 * 1024 * 1024)); c.endheaders()
t = time.perf_counter(); r = c.getresponse(); check('upload declarado de 900 MB recusado antes de ler', r.status == 413 and time.perf_counter() - t < 2, f'{r.status} {time.perf_counter() - t:.2f}s')
# upload chunked (sem Content-Length) de 120 MB
c = http.client.HTTPConnection(H, P, timeout=120)
c.putrequest('POST', f'/api/v3/company/{CID}/upload', skip_host=True); c.putheader('Host', f'localhost:{P}'); c.putheader('Cookie', COOKIE); c.putheader('x-dmf-csrf', CSRF)
c.putheader('Content-Type', 'multipart/form-data; boundary=xx'); c.putheader('Transfer-Encoding', 'chunked'); c.endheaders()
t = time.perf_counter()
try:
    c.send(b'%x\r\n%s\r\n' % (len(b'--xx\r\nContent-Disposition: form-data; name="file"; filename="a.csv"\r\n\r\n'), b'--xx\r\nContent-Disposition: form-data; name="file"; filename="a.csv"\r\n\r\n'))
    blk = b'A' * (1 << 20)
    for _ in range(120): c.send(b'%x\r\n%s\r\n' % (len(blk), blk))
    c.send(b'0\r\n\r\n'); r = c.getresponse(); stc = r.status; r.read()
except Exception as e:
    stc = 'conexão cortada: ' + type(e).__name__
check('upload chunked de 120 MB sem Content-Length recusado', stc in (413, 400, 422) or str(stc).startswith('conexão'), f'{stc} {time.perf_counter() - t:.1f}s')

# ---------------- desempenho
for bid, fid, n, banco in pares[:4]:
    tempos = []
    for _ in range(3):
        s, j, dt, *_ = req('GET', f'/api/v11/company/{CID}/motor/lancamentos?bank_upload_id={bid}&finance_source_id={fid}', cookie=COOKIE)
        tempos.append(dt)
    check(f'motor {banco} {n} mov. < 5s', s == 200 and max(tempos) < 5, f'{statistics.median(tempos):.2f}s mediana, {len(j["items"]) if j else "-"} itens')

bid, fid, n, banco = pares[0]
s, base, *_ = req('GET', f'/api/v11/company/{CID}/motor/lancamentos?bank_upload_id={bid}&finance_source_id={fid}', cookie=COOKIE)
itens = base['items']

# servidor continua respondendo enquanto o motor calcula (bloqueio do loop?)
def lento(): req('POST', f'/api/v11/company/{CID}/motor/decision', {'action': 'REABRIR', 'items': [{'bank_row': itens[0]['bank_row']}], 'bank_upload_id': bid, 'finance_source_id': fid}, headers=AUTH, cookie=COOKIE)
th = [threading.Thread(target=lento) for _ in range(3)]
[t.start() for t in th]; time.sleep(0.05)
s, _, dt, *_ = req('GET', '/api/health')
[t.join() for t in th]
check('health responde rápido durante 3 decisões simultâneas', dt < 1.0, f'{dt:.2f}s')

# ---------------- concorrência nas decisões
pend = [x for x in itens if x['decision']['status'] == 'PENDENTE' and not x.get('fora_do_banco') and x.get('contra')][:40]
def aprova(x):
    return req('POST', f'/api/v11/company/{CID}/motor/decision', {'action': 'APROVAR', 'items': [{'bank_row': x['bank_row']}], 'bank_upload_id': bid, 'finance_source_id': fid}, headers=AUTH, cookie=COOKIE)[0]
t = time.perf_counter()
with ThreadPoolExecutor(12) as ex: sts = list(ex.map(aprova, pend))
check(f'{len(pend)} aprovações em paralelo sem erro (database locked)', all(s == 200 for s in sts), f'{sts.count(200)}/{len(sts)} em {time.perf_counter() - t:.1f}s; status {set(sts)}')
# mesma linha aprovada e reaberta ao mesmo tempo: estado final coerente com a trilha
x = pend[0] if pend else itens[0]
def alterna(i):
    a = 'APROVAR' if i % 2 else 'REABRIR'
    return req('POST', f'/api/v11/company/{CID}/motor/decision', {'action': a, 'items': [{'bank_row': x['bank_row']}], 'bank_upload_id': bid, 'finance_source_id': fid}, headers=AUTH, cookie=COOKIE)[0]
with ThreadPoolExecutor(8) as ex: sts = list(ex.map(alterna, range(16)))
db2 = sqlite3.connect(DB)
fim = db2.execute('select status from motor_decisions_v109 where company_id=? and bank_upload_id=? and bank_row=?', (CID, bid, x['bank_row'])).fetchone()
ult = db2.execute('select action from motor_audit_v109 where company_id=? and bank_upload_id=? and bank_row=? order by rowid desc limit 1', (CID, bid, x['bank_row'])).fetchone()
check('decisão final coincide com a última da trilha', fim and ult and {'APROVAR': 'APROVADO', 'REABRIR': 'PENDENTE'}[ult[0]] == fim[0], f'{fim} {ult} {set(sts)}')

# ---------------- entradas inválidas na decisão
casos = {'ação inválida': {'action': 'APAGAR', 'items': [{'bank_row': 0}]},
         'items vazio': {'action': 'APROVAR', 'items': []},
         '501 itens': {'action': 'APROVAR', 'items': [{'bank_row': i} for i in range(501)]},
         'linha inexistente': {'action': 'APROVAR', 'items': [{'bank_row': 999999}], 'bank_upload_id': bid, 'finance_source_id': fid},
         'contra inexistente': {'action': 'APROVAR', 'items': [{'bank_row': itens[1]['bank_row'], 'contra': '99999999'}], 'bank_upload_id': bid, 'finance_source_id': fid},
         'contra sintética': {'action': 'APROVAR', 'items': [{'bank_row': itens[1]['bank_row'], 'contra': '1'}], 'bank_upload_id': bid, 'finance_source_id': fid},
         'bank_row texto': {'action': 'APROVAR', 'items': [{'bank_row': 'abc'}], 'bank_upload_id': bid, 'finance_source_id': fid},
         'items não-lista': {'action': 'APROVAR', 'items': 'tudo'},
         'item não-objeto': {'action': 'APROVAR', 'items': [5], 'bank_upload_id': bid, 'finance_source_id': fid}}
for nome, b in casos.items():
    s = req('POST', f'/api/v11/company/{CID}/motor/decision', b, headers=AUTH, cookie=COOKIE)[0]
    check(f'decisão com {nome} recusada sem 500', s in (404, 409, 422), str(s))
s = req('POST', f'/api/v11/company/{CID}/motor/decision', raw=b'{nao e json', headers={**AUTH, 'Content-Type': 'application/json'}, cookie=COOKIE)[0]
check('JSON quebrado recusado sem 500', s in (400, 422), str(s))
# histórico com quebra de linha/pipe e XSS: sai limpo na exportação
xx = next((y for y in itens if y['decision']['status'] == 'PENDENTE' and y.get('contra') and not y.get('fora_do_banco')), None)
if xx:
    s = req('POST', f'/api/v11/company/{CID}/motor/decision', {'action': 'APROVAR', 'items': [{'bank_row': xx['bank_row'], 'history': 'A|B\r\nC<script>alert(1)</script>'}], 'bank_upload_id': bid, 'finance_source_id': fid}, headers=AUTH, cookie=COOKIE)[0]
    l = json.loads(db2.execute('select lines_json from motor_decisions_v109 where company_id=? and bank_upload_id=? and bank_row=?', (CID, bid, xx['bank_row'])).fetchone()[0])
    check('histórico sem | e quebra de linha', s == 200 and '|' not in l[0]['history'] and '\n' not in l[0]['history'], l[0]['history'])

# ---------------- integridade dos valores
from decimal import Decimal
s, j, *_ = req('GET', f'/api/v11/company/{CID}/motor/lancamentos?bank_upload_id={bid}&finance_source_id={fid}', cookie=COOKIE)
ruins = [y for y in j['items'] if y['lines'] and sum(Decimal(l['value']) for l in y['lines']) != abs(Decimal(y['amount']))]
check('linhas somam o valor do movimento', not ruins, f'{len(ruins)} divergentes')
dup = len(j['items']) - len({y['bank_row'] for y in j['items']})
check('bank_row único', dup == 0, str(dup))
lado = [y for y in j['items'] for l in y['lines'] if (Decimal(y['amount']) > 0) != (l['debit'] == j['bank_code'])]
check('sinal: entrada debita o banco, saída credita', not lado, f'{len(lado)} invertidos')

print('\nRESUMO', sum(1 for r in R if r[1]), '/', len(R))
sys.exit(0 if all(r[1] for r in R) else 1)
