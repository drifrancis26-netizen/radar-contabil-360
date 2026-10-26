"""v3.0.1: Contas do balancete — a equipe marca quais contas já estão conciliadas no mês; o Razão vira evidência."""
import json

from test_radar_v2 import BALANCETE, client  # noqa: F401
from test_demonstrativos_v1 import _grava

U = '/api/v14/company/a/contas-balancete'


def _bal(t):
    t.get('/api/v13/company/a/dre')                 # cria as tabelas do Demonstrativos
    from hub_api import _db
    import demonstrativos_v1
    with _db() as db:
        demonstrativos_v1._schema(db)
        version = db.execute('SELECT id FROM plan_versions WHERE company_id=?', ('a',)).fetchone()[0]
        _grava(db, version, 'q1', BALANCETE, '2026-04-10')


def test_lista_marca_e_guarda_quem_marcou(client):
    t, h = client
    assert t.get(U).json()['base'] is None
    _bal(t)
    d = t.get(U).json()
    assert d['base']['end'] == '31/03/2026'
    cod = {c['codigo']: c for c in d['contas']}
    assert '10' in cod and '1' not in cod                       # só analíticas
    assert cod['10']['situacao'] == 'pendente' and cod['10']['saldo'] == '500' and cod['10']['evidencia'] is None
    # marcar uma, depois várias, com observação
    r = t.post(U + '/marca', json={'fim': '31/03/2026', 'conta': '10', 'situacao': 'conciliada'}, headers=h).json()
    assert r['ok'] and r['por'] == 'Este computador'
    assert t.post(U + '/marca', json={'fim': '31/03/2026', 'contas': ['11', '12'], 'situacao': 'analise', 'obs': 'aguardando inventário'}, headers=h).json()['contas'] == 2
    cod = {c['codigo']: c for c in t.get(U).json()['contas']}
    assert cod['10']['situacao'] == 'conciliada' and cod['11']['situacao'] == 'analise' and cod['11']['obs'] == 'aguardando inventário'
    # trocar só a situação mantém a observação; voltar a pendente sem observação apaga a marcação
    t.post(U + '/marca', json={'fim': '31/03/2026', 'conta': '11', 'situacao': 'conciliada'}, headers=h)
    assert {c['codigo']: c for c in t.get(U).json()['contas']}['11']['obs'] == 'aguardando inventário'
    t.post(U + '/marca', json={'fim': '31/03/2026', 'conta': '10', 'situacao': 'pendente'}, headers=h)
    c10 = {c['codigo']: c for c in t.get(U).json()['contas']}['10']
    assert c10['situacao'] == 'pendente' and c10['por'] == ''
    # validações e CSRF
    assert t.post(U + '/marca', json={'fim': '31/03/2026', 'conta': '10', 'situacao': 'xx'}, headers=h).status_code == 422
    assert t.post(U + '/marca', json={'fim': '2026-03-31', 'conta': '10', 'situacao': 'conciliada'}, headers=h).status_code == 422
    assert t.post(U + '/marca', json={'fim': '31/03/2026', 'conta': '10', 'situacao': 'conciliada'}).status_code in (401, 403)


def test_evidencia_do_razao(client):
    t, h = client
    _bal(t)
    from hub_api import _db
    import razao_v14 as RZ
    itens = [{'k': 'a', 'lado': 'D', 'valor': '2900.00', 'historico': 'x', 'data': '2026-02-01'},
             {'k': 'b', 'lado': 'C', 'valor': '2500.00', 'historico': 'y', 'data': '2026-02-02'}]
    with _db() as db:
        RZ._schema(db)
        db.execute('INSERT INTO razao_v14_contas VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)', ('a', '10', '1.1.1.01', 'BANCO', '01/01/2026', '31/03/2026', 's' * 64, 'r.pdf',
                   '100', '2900', '2500', '500', json.dumps(itens), '2026-04-01'))
    c = {c['codigo']: c for c in t.get(U).json()['contas']}['10']
    assert c['evidencia']['tipo'] == 'razao' and '0 de 2 conciliados' in c['evidencia']['texto'] and not c['evidencia']['ok']
    with _db() as db:
        RZ._grava(db, 'a', '10', 'manual', ['a'], ['b'], diferenca=__import__('decimal').Decimal('400'), nota='teste')
    c = {c['codigo']: c for c in t.get(U).json()['contas']}['10']
    assert '2 de 2 conciliados' in c['evidencia']['texto']
    assert c['evidencia']['ok'] == (abs(__import__('decimal').Decimal(c['saldo'])) == 500)
    assert c['situacao'] == 'pendente'                           # evidência não marca sozinha
