"""v3.0.137 — excluir documentos guardados (um ou vários, com impacto antes) e Razão em segundo plano
com leitura de páginas em paralelo (resultado idêntico à leitura sequencial)."""
import json
import time
from decimal import Decimal

import razao_dominio as R
from test_radar_v2 import client  # noqa: F401
from test_razao_v14 import razao_pdf, LANC


def _plano(t, h, nome, linhas):
    plan = 'Código;Classificação;Descrição;Tipo\n' + linhas
    r = t.post('/api/v3/company/a/plan/save', files={'file': (nome, plan.encode())}, data={'confirm_all': 'true'}, headers=h)
    assert r.status_code == 200, r.text


def _docs(t):
    return t.get('/api/v5/company/a/documents').json()['documents']


def _balancete(id_, sha, fn='b.pdf', em='2026-04-01'):
    from hub_api import _db
    from hub_v1 import tables
    with _db() as db:
        tables(db)
        v = db.execute('SELECT id FROM plan_versions WHERE company_id=? ORDER BY created_at DESC LIMIT 1', ('a',)).fetchone()[0]
        db.execute('INSERT INTO analysis_v1 VALUES (?,?,?,?,?,?,?,?)', (id_, 'a', 'balancete', sha, v, fn, json.dumps({'rows': []}), em))


def test_documentos_tem_origem_para_excluir(client):
    t, h = client
    d = _docs(t)
    assert d and all(x.get('origem') for x in d)


def test_plano_em_uso_nao_sai_e_versao_antiga_sai(client):
    t, h = client
    antigo = [x for x in _docs(t) if x['origem'] == 'plano'][0]
    r = t.post('/api/v5/company/a/documents/impacto', json={'itens': [{'origem': 'plano', 'id': antigo['id']}]}, headers=h).json()
    assert 'em uso' in r['itens'][0]['bloqueado']
    r = t.post('/api/v5/company/a/documents/excluir', json={'itens': [{'origem': 'plano', 'id': antigo['id']}], 'confirmado': True}, headers=h).json()
    assert r['excluidos'] == [] and 'em uso' in r['mantidos'][0]['motivo']
    time.sleep(0.01)
    _plano(t, h, 'novo.csv', '1;1;ATIVO;Sintética\n10;1.1.1;CAIXA;Analítica\n')
    r = t.post('/api/v5/company/a/documents/excluir', json={'itens': [{'origem': 'plano', 'id': antigo['id']}], 'confirmado': True}, headers=h).json()
    assert [x['id'] for x in r['excluidos']] == [antigo['id']]
    planos = [x for x in _docs(t) if x['origem'] == 'plano']
    assert len(planos) == 1 and planos[0]['filename'] == 'novo.csv'


def test_varios_de_uma_vez_exige_confirmacao_e_guarda_original_compartilhado(client):
    import hub_api
    t, h = client
    sha = 'a' * 64
    pasta = hub_api.STORE / 'analysis_files' / 'a'; pasta.mkdir(parents=True, exist_ok=True)
    (pasta / f'{sha}.bin').write_bytes(b'x')
    _balancete('b1', sha, 'Balancete.pdf'); _balancete('b2', sha + '#2', 'Balancete_atualizado.pdf', '2026-04-02'); _balancete('b3', 'b' * 64, 'Outro.pdf', '2026-04-03')
    itens = [{'origem': 'analysis', 'id': 'b1'}, {'origem': 'analysis', 'id': 'b3'}]
    assert t.post('/api/v5/company/a/documents/excluir', json={'itens': itens}, headers=h).status_code == 422
    assert t.post('/api/v5/company/a/documents/excluir', json={'itens': itens, 'confirmado': True}).status_code == 403
    r = t.post('/api/v5/company/a/documents/excluir', json={'itens': itens, 'confirmado': True}, headers=h).json()
    assert {x['id'] for x in r['excluidos']} == {'b1', 'b3'}
    restantes = {x['id'] for x in _docs(t) if x['origem'] == 'analysis'}
    assert restantes == {'b2'}
    assert (pasta / f'{sha}.bin').exists()          # b2 (outra parte do mesmo relatório) ainda usa o original
    t.post('/api/v5/company/a/documents/excluir', json={'itens': [{'origem': 'analysis', 'id': 'b2'}], 'confirmado': True}, headers=h)
    assert not (pasta / f'{sha}.bin').exists()
    from hub_api import _db
    with _db() as db:
        assert db.execute('SELECT COUNT(*) FROM documentos_excluidos_v3137 WHERE company_id=?', ('a',)).fetchone()[0] == 3


def test_documento_inexistente_ou_de_outra_empresa_nao_quebra_os_outros(client):
    t, h = client
    _balancete('b1', 'c' * 64)
    r = t.post('/api/v5/company/a/documents/excluir', json={'itens': [{'origem': 'analysis', 'id': 'nao-existe'}, {'origem': 'analysis', 'id': 'b1'}], 'confirmado': True}, headers=h).json()
    assert [x['id'] for x in r['excluidos']] == ['b1'] and len(r['mantidos']) == 1
    assert t.post('/api/v5/company/a/documents/impacto', json={'itens': [{'origem': 'xpto', 'id': '1'}]}, headers=h).status_code == 422


def test_leitura_em_paralelo_igual_a_sequencial(monkeypatch):
    lanc = [(f'{(i % 28) + 1:02d}/01/2026', str(5000 + i), [f'PAGAMENTO NF {i} FORNECEDOR'], '9',
             Decimal(i + 1) if i % 2 else None, None if i % 2 else Decimal(i + 1)) for i in range(60)]
    import inspect
    import test_razao_v14 as T
    ns = dict(vars(T)); exec(inspect.getsource(T.razao_pdf).replace('if n == quebra:', 'if n and n % quebra == 0:'), ns)
    raw = ns['razao_pdf'](lanc=lanc, quebra=5)          # 12 páginas: passa do mínimo para ler em paralelo
    assert R.contar_paginas(raw) >= 8
    paralelo = R.ler(raw)
    monkeypatch.setenv('DMF_PDF_SEQUENCIAL', '1')
    assert R.ler(raw) == paralelo and paralelo['conferido']


def test_progresso_por_pagina():
    vistos = []
    R.ler(razao_pdf(), lambda lidas, total: vistos.append((lidas, total)))
    assert vistos[0][0] == 0 and vistos[-1][0] == vistos[-1][1] >= 1


def test_importacao_em_segundo_plano_mesmo_resultado(client):
    t, h = client
    r = t.post('/api/v14/company/a/razao/importacoes', files={'file': ('razao.pdf', razao_pdf())}, headers=h)
    assert r.status_code == 200, r.text
    jid = r.json()['id']
    for _ in range(200):
        j = t.get(f'/api/v14/company/a/razao/importacoes/{jid}').json()
        if j['etapa'] in ('concluida', 'erro'): break
        time.sleep(0.05)
    assert j['etapa'] == 'concluida', j
    c = j['resultado']['contas'][0]
    assert c['lancamentos'] == len(LANC) and c['automaticas'] == 1
    assert t.get('/api/v14/company/a/razao').json()['contas'][0]['lancamentos'] == len(LANC)
    # erro do arquivo chega pelo andamento, com a mesma mensagem da importação direta
    r = t.post('/api/v14/company/a/razao/importacoes', files={'file': ('x.pdf', razao_pdf(cnpj='99.999.999/0001-99'))}, headers=h)
    jid = r.json()['id']
    for _ in range(200):
        j = t.get(f'/api/v14/company/a/razao/importacoes/{jid}').json()
        if j['etapa'] in ('concluida', 'erro'): break
        time.sleep(0.05)
    assert j['etapa'] == 'erro' and j['status'] == 409 and 'outro CNPJ' in j['detail']
    assert t.get('/api/v14/company/a/razao/importacoes/naoexiste').status_code == 404
    assert t.post('/api/v14/company/a/razao/importacoes', files={'file': ('razao.pdf', razao_pdf())}).status_code == 403
