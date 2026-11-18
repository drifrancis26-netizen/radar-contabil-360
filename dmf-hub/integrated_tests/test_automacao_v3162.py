"""v3.0.162 — automação do mês: pasta de entrada aceita XML de notas (empresa pelo tomador, zip de várias empresas dividido)
e o roteiro de fechamento confere sozinho provisões XML, contas novas, conta fora do plano e contas de passagem com saldo.
XMLs sintéticos, dados fictícios."""
import contextlib
import io
import json
import zipfile

import pytest

import entrada_v3143 as E
import fechamento_v19 as F
import hub_api
from test_rtc_v3154 import _ibscbs, _nfe

A = '11222333000181'
B = '11444777000161'


def _nfe_para(tomador, numero, valor='100.00'):
    raw = _nfe([('84713012', valor, _ibscbs('000', '000001', valor, vcbs='0.90', vuf='0.10'))], numero=numero)
    return raw.replace(f'<dest><CNPJ>11222333000181</CNPJ></dest>'.encode(), f'<dest><CNPJ>{tomador}</CNPJ></dest>'.encode())


@pytest.fixture
def ambiente(tmp_path, monkeypatch):
    import hub_setup
    d = tmp_path / 'data'
    d.mkdir()
    monkeypatch.setattr(hub_api, 'STORE', d)
    monkeypatch.setattr(hub_api, 'DB', d / 'arquivos.db')
    monkeypatch.setattr(hub_setup, 'STORE', d)
    monkeypatch.setenv('DMF_PASTA_ENTRADA', str(tmp_path / 'entrada'))
    with hub_api._db() as db:
        hub_setup.make_tables(db)
        for cid, c in (('emp_a', A), ('emp_b', B)):
            db.execute('INSERT OR REPLACE INTO companies VALUES (?,?,?,?)', (cid, c, f'EMPRESA {cid[-1].upper()} LTDA', ''))
    return tmp_path


def _contar(cid):
    with hub_api._db() as db:
        return db.execute('SELECT COUNT(*) FROM notas_xml_v356 WHERE company_id=?', (cid,)).fetchone()[0]


def test_zip_com_duas_empresas_e_uma_desconhecida(ambiente):
    b = io.BytesIO()
    with zipfile.ZipFile(b, 'w') as z:
        z.writestr('a1.xml', _nfe_para(A, 1)); z.writestr('a2.xml', _nfe_para(A, 2))
        z.writestr('b1.xml', _nfe_para(B, 3)); z.writestr('x1.xml', _nfe_para('99888777000100', 4))
    ok, msg, nomes = E.importar_xmls(b.getvalue(), 'sieg.zip')
    assert ok and sorted(nomes) == ['EMPRESA A LTDA', 'EMPRESA B LTDA']
    assert (_contar('emp_a'), _contar('emp_b')) == (2, 1)
    assert '1 nota ficou de fora: tomador sem empresa cadastrada' in msg
    ok, msg, _ = E.importar_xmls(b.getvalue(), 'sieg.zip')            # de novo: nada duplica
    assert ok and (_contar('emp_a'), _contar('emp_b')) == (2, 1) and '2 já existiam' in msg


def test_pasta_move_xml_e_recusa_o_de_ninguem(ambiente):
    pasta = E.pasta()
    pasta.mkdir(parents=True, exist_ok=True)
    (pasta / 'nota.xml').write_bytes(_nfe_para(B, 9))
    (pasta / 'alheia.xml').write_bytes(_nfe_para('99888777000100', 10))
    tam = {}
    assert E.varrer(tam) == []          # primeira passada só mede o tamanho
    ev = {e['arquivo']: e for e in E.varrer(tam)}
    assert ev['nota.xml']['ok'] and _contar('emp_b') == 1
    assert not ev['alheia.xml']['ok'] and 'nenhuma empresa' in ev['alheia.xml']['mensagem']
    assert list((pasta / 'recusados').glob('*alheia.xml'))
    assert list((pasta / 'importados').rglob('*nota.xml'))


def test_roteiro_confere_plano_transitorias_contas_novas_e_provisoes(ambiente):
    E.importar_xmls(_nfe_para(A, 1), 'n1.xml')
    with hub_api._db() as db:
        F._schema(db)
        import hub_v1
        hub_v1.tables(db)
        linhas = [{'codigo': '5', 'descricao': 'CAIXA', 'saldo_atual': '100.00', 'plan_match': True, 'analitica': 'SIM'},
                  {'codigo': '691', 'descricao': 'CONTA TRANSITÓRIA DE IMPLANTAÇÃO', 'saldo_atual': '-250.00', 'plan_match': True, 'analitica': 'SIM'},
                  {'codigo': '1180', 'descricao': 'PENDÊNCIAS', 'saldo_atual': '0.00', 'plan_match': True, 'analitica': 'SIM'},
                  {'codigo': '1604', 'descricao': 'BANCO NOVO AUTOMATICO', 'saldo_atual': '10.00', 'plan_match': False, 'analitica': 'PENDENTE'}]
        cols = [r[1] for r in db.execute('PRAGMA table_info(analysis_v1)')]
        vals = {'id': 'b1', 'company_id': 'emp_a', 'kind': 'balancete', 'filename': 'bal.pdf', 'created_at': '2026-11-01',
                'result_json': json.dumps({'metadata': {'start': '01/10/2026', 'end': '31/10/2026'}, 'rows': linhas})}
        db.execute(f'INSERT INTO analysis_v1 ({",".join(cols)}) VALUES ({",".join("?" * len(cols))})', [vals.get(c, '') for c in cols])
        import contas_novas_v358 as CN
        CN._tabelas(db)
        cn_cols = [r[1] for r in db.execute('PRAGMA table_info(contas_novas_v358)')]
        nova = {'company_id': 'emp_a', 'code': '1700', 'class_code': '2.1.1.03.02.300', 'tipo': 'A', 'descricao': 'FORNECEDOR NOVO', 'criada_em': '2026-11-01'}
        db.execute(f'INSERT INTO contas_novas_v358 ({",".join(cn_cols)}) VALUES ({",".join("?" * len(cn_cols))})', [nova.get(c) for c in cn_cols])
        c = F.checklist(db, 'emp_a', '2026-10')
    it = {i['key']: i for i in c['itens']}
    assert it['plano']['status'] == 'divergente' and '1604 BANCO NOVO' in it['plano']['detalhe']
    assert it['transitorias']['status'] == 'divergente' and '691 CONTA TRANSITÓRIA' in it['transitorias']['detalhe'] and '1180' not in it['transitorias']['detalhe']
    assert it['contas_novas']['status'] == 'pendente' and '1700 FORNECEDOR NOVO' in it['contas_novas']['detalhe']
    assert it['provisoes']['status'] == 'pendente' and it['provisoes']['detalhe'].startswith('1 nota ·')
    with hub_api._db() as db:
        c2 = F.checklist(db, 'emp_b', '2026-10')         # empresa sem XML nem conta nova: não se aplica, não trava o fechamento
    it2 = {i['key']: i for i in c2['itens']}
    assert it2['provisoes']['status'] == 'na' and it2['contas_novas']['status'] == 'na'
