"""v1.9.8 — Controle de documentos da carteira: importação da planilha, documentos esperados, situação do mês,
sinal automático das importações, atraso, painel, cobrança e trilha. Planilha e empresas SINTÉTICAS."""
import io
import json
from datetime import date

import pytest

import controle_v198 as C
from test_v109_motor import client as _client  # noqa: F401


@pytest.fixture
def client(_client):
    return _client


def _planilha(sit_alfa='Recebido'):
    import openpyxl
    wb = openpyxl.Workbook()
    p = wb.active; p.title = 'Painel gerencial'
    p.append(['ESCRITÓRIO · PAINEL GERENCIAL DE DOCUMENTAÇÃO']); p.append(['Período: Ago/2026']); p.append([])
    p.append(['Evolução no ano das empresas filtradas (12 meses)']); p.append(['Mês', 'Completa', 'Parcial', 'Não recebido', 'Sem registro'])
    p.append(['Jan', 2, 1, 0, 0]); p.append(['Fev', 1, 1, 1, 0])
    e = wb.create_sheet('Empresas')
    e.append(['Empresa', 'CNPJ / CPF', 'Código Domínio', 'Equipe', 'Responsável', 'Grupo', 'Regime', 'Contabilizado até', 'Situação', 'Observação'])
    e.append(['EMPRESA TESTE LTDA (temos acesso ao sistema e bancos)', '11222333000181', '10', 'ALFA', 'ANA', 'G1', 'Lucro Real', '2026-06-01', sit_alfa, 'Recebemos'])
    e.append(['BETA COMERCIO LTDA', '11444777000161', 'Não entra - sistema próprio', 'BETA', 'BRUNO', '', 'Simples Nacional', '', 'Sem registro', ''])
    e.append(['FULANO PRODUTOR RURAL', '52998224725', '30', 'ALFA', 'ANA', '', 'Produtor Rural', '', 'Parcial', 'falta Sicoob'])
    e.append(['SEM DOCUMENTO', '', '', '', '', '', '', '', '', ''])
    buf = io.BytesIO(); wb.save(buf)
    return buf.getvalue()


def _importar(t, h, raw, aplicar=True):
    r = t.post('/api/v20/controle/importar', headers=h, files={'file': ('c.xlsx', raw)}, data={'aplicar': '1' if aplicar else '0', 'por': 'teste'})
    assert r.status_code == 200, r.text
    return r.json()


def test_importacao_mostra_antes_e_grava_so_ao_confirmar(client):
    t, h = client
    prev = _importar(t, h, _planilha(), aplicar=False)
    assert not prev['aplicado'] and prev['resumo']['novas'] == 3 and prev['resumo']['periodo'] == '2026-08'
    assert any('SEM DOCUMENTO' in a for a in prev['resumo']['avisos'])
    assert t.get('/api/v20/controle', params={'comp': '2026-08'}).json()['total_carteira'] == 0
    r = _importar(t, h, _planilha())
    assert r['aplicado'] and r['resumo']['situacoes'] == 2 and r['resumo']['meses_historico'] == 2
    lista = {e['documento']: e for e in t.get('/api/v20/controle', params={'comp': '2026-08'}).json()['empresas']}
    alfa = lista['11222333000181']
    assert alfa['nome'] == 'EMPRESA TESTE LTDA' and 'temos acesso' in alfa['observacao']          # anotação do nome vira observação
    assert alfa['meses']['2026-08']['situacao'] == 'conferida'                                    # "Recebido" da planilha = conferido
    assert lista['52998224725']['meses']['2026-08']['situacao'] == 'parcial'                      # CPF aceito
    assert lista['11444777000161']['codigo_dominio'] == '' and 'sistema próprio' in lista['11444777000161']['observacao']
    assert alfa['company_id'] == 'a'                                                              # vínculo com a empresa do Saldovera pelo CNPJ


def test_reimportar_nao_sobrescreve_o_que_a_equipe_marcou(client):
    t, h = client
    _importar(t, h, _planilha())
    cid = 'ct_11222333000181'
    assert t.post('/api/v20/controle/status', headers=h, json={'por': 'ana', 'marcas': [{'carteira_id': cid, 'competencia': '2026-08', 'item_id': '', 'status': 'parcial', 'obs': 'falta aplicação'}]}).status_code == 200
    r = _importar(t, h, _planilha(sit_alfa='Recebido'))
    assert r['resumo']['preservadas'] >= 1
    e = t.get(f'/api/v20/controle/empresa/{cid}', params={'comp': '2026-08'}).json()
    assert e['meses']['2026-08']['situacao'] == 'parcial' and e['meses']['2026-08']['mes']['obs'] == 'falta aplicação'


def test_documentos_esperados_situacao_e_sinal_das_importacoes(client):
    t, h = client
    _importar(t, h, _planilha())
    cid = 'ct_11222333000181'
    sug = t.post('/api/v20/controle/itens/sugerir', headers=h, json={'carteira_id': cid}).json()['itens']
    assert [(i['tipo'], i['bank_account_id']) for i in sug] == [('extrato', 'bk'), ('financeiro', 'bk')]
    itens = sug + [{'tipo': 'aplicacao', 'descricao': 'CDB Banco X'}]
    assert t.post('/api/v20/controle/itens', headers=h, json={'carteira_id': cid, 'itens': itens}).status_code == 200
    m = t.get(f'/api/v20/controle/empresa/{cid}', params={'comp': '2026-07'}).json()['meses']['2026-07']
    # julho: extrato e financeiro da conta "bk" já estão importados no Saldovera -> recebidos sozinhos; aplicação falta
    assert [(i['tipo'], i['status'], i['origem']) for i in m['itens']] == [('extrato', 'recebido', 'importacao'), ('financeiro', 'recebido', 'importacao'), ('aplicacao', 'pendente', 'padrao')]
    assert m['situacao'] == 'parcial' and m['falta'] == ['CDB Banco X']
    ids = {i['tipo']: i['id'] for i in m['itens']}
    marcar = lambda st, tipo, obs='': t.post('/api/v20/controle/status', headers=h, json={'por': 'ana', 'marcas': [{'carteira_id': cid, 'competencia': '2026-07', 'item_id': ids[tipo], 'status': st, 'obs': obs}]})
    assert marcar('na', 'aplicacao', 'resgatada em junho').status_code == 200
    assert t.get(f'/api/v20/controle/empresa/{cid}', params={'comp': '2026-07'}).json()['meses']['2026-07']['situacao'] == 'completa'
    marcar('conferido', 'extrato'); marcar('conferido', 'financeiro')
    e = t.get(f'/api/v20/controle/empresa/{cid}', params={'comp': '2026-07'}).json()
    assert e['meses']['2026-07']['situacao'] == 'conferida' and e['meses']['2026-07']['a_conferir'] == 0
    assert any(x['acao'].startswith('item:') and x['por'] == 'ana' for x in e['trilha'])
    # item de outra empresa ou situação inválida: recusado
    assert t.post('/api/v20/controle/status', headers=h, json={'marcas': [{'carteira_id': 'ct_11444777000161', 'competencia': '2026-07', 'item_id': ids['extrato'], 'status': 'recebido'}]}).status_code == 422
    assert t.post('/api/v20/controle/status', headers=h, json={'marcas': [{'carteira_id': cid, 'competencia': '2026-07', 'item_id': '', 'status': 'talvez'}]}).status_code == 422
    # sem o token da página: recusado
    assert t.post('/api/v20/controle/status', json={'marcas': [{'carteira_id': cid, 'competencia': '2026-07', 'status': 'recebido'}]}).status_code == 403


def test_vigencia_do_documento(client):
    t, h = client
    _importar(t, h, _planilha())
    cid = 'ct_11444777000161'
    t.post('/api/v20/controle/itens', headers=h, json={'carteira_id': cid, 'itens': [{'tipo': 'extrato', 'descricao': 'Conta antiga', 'ate': '2026-05'},
                                                                                      {'tipo': 'extrato', 'descricao': 'Conta nova', 'desde': '2026-06'}]})
    assert [i['descricao'] for i in t.get(f'/api/v20/controle/empresa/{cid}', params={'comp': '2026-04'}).json()['meses']['2026-04']['itens']] == ['Conta antiga']
    assert [i['descricao'] for i in t.get(f'/api/v20/controle/empresa/{cid}', params={'comp': '2026-08'}).json()['meses']['2026-08']['itens']] == ['Conta nova']


def test_atraso_prazo_proprio_e_no_prazo(client):
    t, h = client
    _importar(t, h, _planilha())
    t.post('/api/v20/controle/empresa', headers=h, json={'id': 'ct_11444777000161', 'prazo_dia': 20})
    from hub_api import _db
    with _db() as db:
        v = {e['documento']: e['meses']['2026-08'] for e in C.carregar(db, ['2026-08'], hoje=date(2026, 9, 15))}
    assert v['11444777000161']['atraso_dias'] == 0 and v['11444777000161']['prazo'] == '2026-09-20'      # prazo próprio (dia 20)
    assert v['52998224725']['atraso_dias'] == 5                                                           # padrão dia 10, parcial
    assert v['11222333000181']['atraso_dias'] == 0                                                        # conferida não atrasa


def test_painel_cobranca_e_mensagem(client):
    t, h = client
    _importar(t, h, _planilha())
    p = t.get('/api/v20/controle/painel', params={'comp': '2026-08'}).json()
    a = p['atual']
    assert (a['empresas'], a['conferida'], a['parcial'], a['sem_registro']) == (3, 1, 1, 1)
    jan = next(x for x in p['evolucao'] if x['competencia'] == '2026-01')
    assert jan['fonte'] == 'planilha' and jan['completa'] == 2                                            # histórico só de totais
    assert {c['documento'] for c in p['cobrar']} <= {'52998224725', '11444777000161'}
    assert t.post('/api/v20/controle/cobranca', headers=h, json={'carteira_ids': ['ct_52998224725'], 'competencia': '2026-08', 'canal': 'WhatsApp', 'obs': 'prometeu sexta'}).json()['registradas'] == 1
    e = t.get('/api/v20/controle/empresa/ct_52998224725', params={'comp': '2026-08'}).json()
    assert e['meses']['2026-08']['cobrancas'] == 1 and e['cobrancas_lista'][0]['canal'] == 'WhatsApp'
    msg = t.get('/api/v20/controle/mensagem/ct_11444777000161', params={'comp': '2026-08'}).json()['texto']
    assert 'agosto/2026' in msg and 'extratos' in msg
    p = t.get('/api/v20/controle/painel', params={'comp': '2026-08', 'equipe': 'BETA'}).json()
    assert p['atual']['empresas'] == 1


def test_lote_e_cadastro(client):
    t, h = client
    _importar(t, h, _planilha())
    r = t.post('/api/v20/controle/status', headers=h, json={'por': 'x', 'marcas': [{'carteira_id': c, 'competencia': '2026-09', 'item_id': '', 'status': 'recebido'} for c in ('ct_11444777000161', 'ct_52998224725')]})
    assert r.json()['marcados'] == 2
    v = t.get('/api/v20/controle', params={'comp': '2026-09', 'situacao': 'completa'}).json()
    assert {e['documento'] for e in v['empresas']} == {'11444777000161', '52998224725'}
    assert t.post('/api/v20/controle/empresa', headers=h, json={'documento': '123', 'nome': 'X'}).status_code == 422
    assert t.post('/api/v20/controle/empresa', headers=h, json={'documento': '11.444.777/0001-61', 'nome': 'Duplicada'}).status_code == 409
    assert t.post('/api/v20/controle/empresa', headers=h, json={'id': 'ct_52998224725', 'ativo': False}).status_code == 200
    assert t.get('/api/v20/controle', params={'comp': '2026-09'}).json()['total_carteira'] == 2                  # inativa sai da lista, histórico fica


def test_modelo_e_planilha_simples_com_cnpj_numerico(client):
    t, h = client
    import openpyxl
    r = t.get('/api/v20/controle/modelo')
    assert r.status_code == 200 and r.content.startswith(b'PK')
    wb = openpyxl.load_workbook(io.BytesIO(r.content))
    ws = wb['Empresas']
    assert [c.value for c in ws[1]][:2] == ['Empresa', 'CNPJ / CPF'] and not any(c.value for c in ws[2])          # modelo sem linhas de exemplo
    # aba com outro nome, colunas em outra ordem e CNPJ salvo como número (zeros à esquerda perdidos)
    wb = openpyxl.Workbook(); ws = wb.active; ws.title = 'Clientes 2026'
    ws.append(['CNPJ', 'Razão Social', 'Equipe']); ws.append([1234567000182, 'ZERO A ESQUERDA LTDA', 'X']); ws.append([52998224725, 'PESSOA FISICA', 'Y'])
    buf = io.BytesIO(); wb.save(buf)
    res = _importar(t, h, buf.getvalue())['resumo']
    assert res['novas'] == 2, res
    docs = {e['documento'] for e in t.get('/api/v20/controle', params={'comp': '2026-08'}).json()['empresas']}
    assert docs == {'01234567000182', '52998224725'}


def test_regime_do_cadastro_da_empresa_aparece_no_controle(client):
    t, h = client
    _importar(t, h, _planilha())
    # BETA não tem regime na planilha? tem (Simples). Apaga e confere que vem do cadastro do Saldovera.
    from hub_api import _db
    with _db() as db:
        db.execute("UPDATE carteira_v20 SET regime='' WHERE documento='11222333000181'")
        db.execute("CREATE TABLE IF NOT EXISTS v08_company_meta (company_id TEXT PRIMARY KEY, tax_regime TEXT NOT NULL DEFAULT '', dominio_company_code TEXT NOT NULL DEFAULT '', updated_at TEXT NOT NULL)")
        db.execute("INSERT OR REPLACE INTO v08_company_meta VALUES ('a','Lucro Real','52','2026-01-01')")
    e = {x['documento']: x for x in t.get('/api/v20/controle', params={'comp': '2026-08'}).json()['empresas']}
    assert e['11222333000181']['regime'] == 'Lucro Real' and e['11222333000181'].get('regime_do_cadastro')
    assert len(t.get('/api/v20/controle', params={'comp': '2026-08', 'regime': 'Lucro Real'}).json()['empresas']) == 1


def test_alerta_do_que_veio_no_mes_anterior_e_nao_veio_agora(client):
    t, h = client
    _importar(t, h, _planilha())
    cid = 'ct_11222333000181'
    t.post('/api/v20/controle/itens', headers=h, json={'carteira_id': cid, 'itens': [
        {'tipo': 'extrato', 'descricao': 'Santander ag. 1 c/c 2'}, {'tipo': 'extrato', 'descricao': 'Itaú ag. 3 c/c 4'}, {'tipo': 'financeiro', 'descricao': 'Financeiro'}]})
    itens = {i['descricao']: i['id'] for i in t.get(f'/api/v20/controle/empresa/{cid}', params={'comp': '2026-08'}).json()['meses']['2026-08']['itens']}
    marcas = [{'carteira_id': cid, 'competencia': '2026-08', 'item_id': i, 'status': 'recebido'} for i in itens.values()]
    assert t.post('/api/v20/controle/status', headers=h, json={'marcas': marcas}).status_code == 200
    # setembro: só os dois extratos
    set_itens = {i['descricao']: i['id'] for i in t.get(f'/api/v20/controle/empresa/{cid}', params={'comp': '2026-09'}).json()['meses']['2026-09']['itens']}
    t.post('/api/v20/controle/status', headers=h, json={'marcas': [{'carteira_id': cid, 'competencia': '2026-09', 'item_id': set_itens['Santander ag. 1 c/c 2'], 'status': 'recebido'},
                                                                   {'carteira_id': cid, 'competencia': '2026-09', 'item_id': set_itens['Itaú ag. 3 c/c 4'], 'status': 'recebido'}]})
    m = t.get(f'/api/v20/controle/empresa/{cid}', params={'comp': '2026-09'}).json()['meses']['2026-09']
    assert m['faltou_vs_anterior'] == ['Financeiro']
    p = t.get('/api/v20/controle/painel', params={'comp': '2026-09'}).json()
    assert p['regrediram_total'] == 1 and p['regrediram'][0]['falta'] == ['Financeiro']
    assert [e['id'] for e in t.get('/api/v20/controle', params={'comp': '2026-09', 'situacao': 'regrediu'}).json()['empresas']] == [cid]


def test_arquivo_que_abrange_varios_meses_marca_todos(client):
    t, h = client
    _importar(t, h, _planilha())
    cid = 'ct_11222333000181'
    t.post('/api/v20/controle/itens', headers=h, json={'carteira_id': cid, 'itens': [{'tipo': 'financeiro', 'descricao': 'Financeiro', 'bank_account_id': 'bk'}]})
    from hub_api import _db
    with _db() as db:      # um financeiro cobrindo de maio a julho
        db.execute("UPDATE v08_sources SET metadata_json=? WHERE id='fn'", (json.dumps({'bank_id': 'bk', 'start': '2026-05-01', 'end': '2026-07-31'}),))
    for comp, esperado in (('2026-05', 'recebido'), ('2026-06', 'recebido'), ('2026-07', 'recebido'), ('2026-08', 'pendente')):
        m = t.get(f'/api/v20/controle/empresa/{cid}', params={'comp': comp}).json()['meses'][comp]
        assert m['itens'][0]['status'] == esperado, (comp, m['itens'][0])


def test_arquivo_carregado_pelo_controle_marca_e_guarda(client):
    t, h = client
    import hub_api
    _importar(t, h, _planilha())
    cid = 'ct_11444777000161'
    t.post('/api/v20/controle/itens', headers=h, json={'carteira_id': cid, 'itens': [{'tipo': 'aplicacao', 'descricao': 'CDB Banco X'}, {'tipo': 'extrato', 'descricao': 'Banco Y'}]})
    itens = {i['descricao']: i['id'] for i in t.get(f'/api/v20/controle/empresa/{cid}', params={'comp': '2026-08'}).json()['meses']['2026-08']['itens']}
    d = {'carteira_id': cid, 'competencia': '2026-08', 'por': 'ana'}
    r = t.post('/api/v20/controle/anexo', headers=h, files={'file': ('aplicacao agosto.pdf', b'%PDF-1.4 conteudo')}, data={**d, 'item_id': itens['CDB Banco X']})
    assert r.status_code == 200, r.text
    aid = r.json()['id']
    e = t.get(f'/api/v20/controle/empresa/{cid}', params={'comp': '2026-08'}).json()
    m = {i['descricao']: i for i in e['meses']['2026-08']['itens']}
    assert m['CDB Banco X']['status'] == 'recebido' and 'aplicacao agosto.pdf' in m['CDB Banco X']['obs']
    assert e['anexos'][0]['nome'] == 'aplicacao agosto.pdf' and e['meses']['2026-08']['situacao'] == 'parcial'
    assert t.get(f'/api/v20/controle/anexo/{aid}').content == b'%PDF-1.4 conteudo'
    # mesmo arquivo de novo: não duplica
    assert t.post('/api/v20/controle/anexo', headers=h, files={'file': ('outra.pdf', b'%PDF-1.4 conteudo')}, data=d).json()['duplicado']
    # arquivo sem documento definido, depois apontado
    a2 = t.post('/api/v20/controle/anexo', headers=h, files={'file': ('extrato.ofx', b'OFXHEADER:100')}, data=d).json()['id']
    assert t.post(f'/api/v20/controle/anexo/{a2}/item', headers=h, json={'item_id': itens['Banco Y']}).status_code == 200
    assert t.get(f'/api/v20/controle/empresa/{cid}', params={'comp': '2026-08'}).json()['meses']['2026-08']['situacao'] == 'completa'
    # recusas
    assert t.post('/api/v20/controle/anexo', headers=h, files={'file': ('virus.exe', b'MZ')}, data=d).status_code == 422
    assert t.post('/api/v20/controle/anexo', headers=h, files={'file': ('a.pdf', b'x')}, data={**d, 'carteira_id': '../../etc'}).status_code == 404
    assert t.post('/api/v20/controle/anexo', files={'file': ('a.pdf', b'x')}, data=d).status_code == 403
    assert t.post(f'/api/v20/controle/anexo/{a2}/item', headers=h, json={'item_id': 'de-outra-empresa'}).status_code == 422
    # excluir tira o arquivo da pasta
    assert t.post(f'/api/v20/controle/anexo/{aid}/excluir', headers=h, json={}).status_code == 200
    assert t.get(f'/api/v20/controle/anexo/{aid}').status_code == 404
    import hashlib
    assert not (hub_api.STORE / 'controle_docs' / cid / '2026-08' / hashlib.sha256(b'%PDF-1.4 conteudo').hexdigest()).exists()
