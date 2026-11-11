"""v3.0.63: filtro da visão do Relatório do MV — só mercadoria e/ou um mês, sem reimportar. Banco em memória, notas sintéticas."""
import json
import sqlite3
from decimal import Decimal

import pytest
from fastapi import HTTPException

import notas_mv_v353 as MV

CID, SHA = 'emp1', 'sha1'


def nota(numero, tipo, emissao, forn='111', nome='DISTRIBUIDORA ALFA', total='100.00'):
    return {'numero': numero, 'tipo': tipo, 'emissao': emissao, 'competencia': '', 'fornecedor_cod': forn, 'fornecedor': nome,
            'chave': f'mv-{numero}', 'lancamento': numero, 'original': total, 'acrescimo': '0', 'desconto': '0', 'total': total,
            'liquido': total, 'impostos': [], 'parcelas': [], 'rateio': [{'perc': '100', 'valor': total, 'setor': '36', 'setor_nome': 'ADM'}],
            'devolucao': False, 'pagina': 1, 'natureza_mv': '109 FORNECEDORES', 'descricao': '', 'observacoes': '', 'problemas': [], 'avisos': []}


@pytest.fixture
def db(monkeypatch, tmp_path):
    # como o hub_api._db real: cada uso abre uma conexão e a FECHA ao sair do with (usar db depois disso = erro 500)
    arq = tmp_path / 'hub.sqlite'
    from contextlib import contextmanager

    @contextmanager
    def _db():
        cx = sqlite3.connect(arq)
        try:
            yield cx
            cx.commit()
        finally:
            cx.close()
    c = sqlite3.connect(arq, isolation_level=None)
    MV._tabelas(c)
    notas = [nota('1', 'NOTA FISCAL', '2026-08-05'), nota('2', 'NOTA FISCAL', '2026-08-20', total='250.00'),
             nota('3', 'NOTA FISCAL DE SERVICO', '2026-08-10', forn='222', nome='CONSULTORIA BETA'),
             nota('4', 'NOTA FISCAL', '2026-09-02'), nota('5', 'NOTA FISCAL DE SERVICO', '2026-09-15', forn='222', nome='CONSULTORIA BETA')]
    lido = {'empresa': 'HOSPITAL TESTE', 'cnpj': '', 'inicio': '2026-08-01', 'fim': '2026-09-30', 'notas': notas}
    c.execute('INSERT INTO notas_mv_arquivos_v353 VALUES (?,?,?,?,?,?,?,?)', (CID, SHA, 'R_NOTA_ENTRADA.pdf', '2026-08-01', '2026-09-30', 5, json.dumps(lido), ''))
    monkeypatch.setattr(MV, '_ctx', lambda req, company_id, gravar=False: (CID, _db))
    monkeypatch.setattr(MV, '_plano', lambda db, cid: {})
    yield c
    c.close()


def test_sem_filtro_mostra_tudo(db):
    r = MV.rota_resumo(CID, SHA, None)
    assert r['notas'] == 5 and len(r['fornecedores']) == 2 and r['ocultas'] == 0 and r['meses_todos'] == ['2026-08', '2026-09']


def test_so_mercadoria_de_agosto(db):
    r = MV.rota_resumo(CID, SHA, None, so_nfe=1, mes='2026-08')
    assert r['notas'] == 2 and [f['nome'] for f in r['fornecedores']] == ['DISTRIBUIDORA ALFA']
    assert (r['inicio'], r['fim']) == ('2026-08-05', '2026-08-20') and r['total'] == '350,00'
    assert r['servico_ocultas'] == 1 and r['ocultas'] == 3 and r['filtro'] == {'so_nfe': True, 'mes': '2026-08'}
    assert r['meses_todos'] == ['2026-08', '2026-09']


def test_fornecedor_segue_o_filtro(db):
    f = MV.rota_fornecedor(CID, SHA, '111', None, so_nfe=1, mes='2026-08')
    assert [n['numero'] for n in f['notas']] == ['1', '2']
    with pytest.raises(HTTPException) as e:                      # só tem serviço: fora da visão "só mercadoria"
        MV.rota_fornecedor(CID, SHA, '222', None, so_nfe=1)
    assert e.value.status_code == 404


def test_txt_so_mercadoria_nao_trava_por_nota_de_servico_sem_conta(db):
    db.execute("INSERT INTO notas_mv_regras_v353 VALUES (?, '111', '339', '109', '')", (CID,))
    with pytest.raises(HTTPException) as e:                      # sem o filtro, a nota de serviço sem conta impede o arquivo
        MV.rota_csv(CID, SHA, None, '2026-08-01', '2026-08-31')
    assert e.value.status_code == 409 and 'CONSULTORIA BETA' in e.value.detail
    r = MV.rota_csv(CID, SHA, None, '2026-08-01', '2026-08-31', so_nfe=1)
    assert r.headers['X-DMF-Notas'] == '2'
    assert {k for (k,) in db.execute('SELECT chave FROM notas_mv_exportados_v353')} == {'mv-1', 'mv-2'}


def test_mes_invalido(db):
    with pytest.raises(HTTPException) as e:
        MV.rota_resumo(CID, SHA, None, mes='agosto')
    assert e.value.status_code == 422
