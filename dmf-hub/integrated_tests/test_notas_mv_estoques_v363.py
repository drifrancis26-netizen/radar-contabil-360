"""v3.0.63: rateio do MV por estoque (conta contábil + conta de custo) → conta da Domínio, um débito por parte do rateio."""
import asyncio
import json
import sqlite3
from contextlib import contextmanager
from decimal import Decimal

import pytest
from fastapi import HTTPException

import notas_mv_v353 as MV
from test_notas_mv_v353 import _n

CID, SHA = 'emp1', 'sha1'
RAT = ('56% 702,70 40-ESTOQUE DE MED1-MEDICAMENTOS14-CAF - CENTRAL DE ABASTECIMENTO F\n'
       '44% 554,40 40-ESTOQUE DE MED3-MEDICAMENTOS C14-CAF - CENTRAL DE ABASTECIMENTO F\n')


def nota_mv():
    return _n(tipo='NOTA FISCAL', imp='', liq='1.257,10', tot='1.257,10', rat=RAT)


def test_le_estoque_e_custo_de_cada_linha_do_rateio():
    n = nota_mv()
    assert not n['problemas']
    assert [(r['perc'], r['valor'], r['conta_mv'], r['conta_mv_nome'], r['custo'], r['custo_nome'], r['setor']) for r in n['rateio']] == [
        ('56', Decimal('702.70'), '40', 'ESTOQUE DE MED', '1', 'MEDICAMENTOS', '14'),
        ('44', Decimal('554.40'), '40', 'ESTOQUE DE MED', '3', 'MEDICAMENTOS C', '14')]       # mesmo setor, custos diferentes: não junta


def test_conta_por_estoque_divide_o_debito_com_o_setor_de_cada_parte():
    n = nota_mv()
    MV._aplicar_contas_mv(n, {'C:40': '1301', 'K:40-3': '1302'})                   # o custo 3 tem conta própria
    ls, motivo = MV.lancamentos(n, {'credito': '2101'}, {})
    assert not motivo
    assert [(l['lado'], l['conta'], l['valor'], l['cc']) for l in ls] == [('D', '1301', Decimal('702.70'), '14'), ('D', '1302', Decimal('554.40'), '14'),
                                                                          ('C', '2101', Decimal('1257.10'), '')]


def test_parte_sem_regra_usa_o_fornecedor_ou_pede_a_conta():
    n = nota_mv()
    MV._aplicar_contas_mv(n, {'K:40-1': '1301'})
    assert 'Falta a conta de débito das linhas do rateio sem conta do MV definida (R$ 554,40)' == MV.lancamentos(n, {'credito': '2101'}, {})[1]
    ls, _ = MV.lancamentos(n, {'debito': '4103', 'credito': '2101'}, {})
    assert [(l['conta'], l['valor']) for l in ls if l['lado'] == 'D'] == [('1301', Decimal('702.70')), ('4103', Decimal('554.40'))]


def test_debito_so_desta_nota_e_setor_escolhido_continuam_valendo():
    n = nota_mv()
    MV._aplicar_contas_mv(n, {'C:40': '1301'})
    ls, _ = MV.lancamentos(n, {'debito': '9999', 'credito': '2101', '_excecao': True}, {})
    assert {l['conta'] for l in ls if l['lado'] == 'D'} == {'9999'}
    ls, _ = MV.lancamentos(n, {'credito': '2101', 'setor': '36'}, {})
    assert {l['cc'] for l in ls if l['lado'] == 'D'} == {'36'}


def test_sem_regra_nada_muda():
    n = nota_mv()
    MV._aplicar_contas_mv(n, {})
    assert 'debitos_mv' not in n
    ls, _ = MV.lancamentos(n, {'debito': '4103', 'credito': '2101'}, {})
    assert [(l['conta'], l['valor'], l['cc']) for l in ls if l['lado'] == 'D'] == [('4103', Decimal('702.70'), '14'), ('4103', Decimal('554.40'), '14')]


@pytest.fixture
def db(monkeypatch, tmp_path):
    arq = tmp_path / 'hub.sqlite'

    @contextmanager
    def _db():
        cx = sqlite3.connect(arq)
        try:
            yield cx
            cx.commit()
        finally:
            cx.close()
    with _db() as c:
        MV._tabelas(c)
        n = MV._ser(nota_mv())
        lido = {'empresa': 'HOSPITAL TESTE', 'inicio': '2026-09-01', 'fim': '2026-09-30', 'notas': [n]}
        c.execute('INSERT INTO notas_mv_arquivos_v353 VALUES (?,?,?,?,?,?,?,?)', (CID, SHA, 'mv.pdf', '2026-09-01', '2026-09-30', 1, json.dumps(lido), ''))
    monkeypatch.setattr(MV, '_ctx', lambda req, company_id, gravar=False: (CID, _db))
    monkeypatch.setattr(MV, '_plano', lambda db, cid: {'40': {'description': 'ESTOQUE DE MEDICAMENTOS', 'analytical': True},
                                                        '1302': {'description': 'ESTOQUE DE CONTROLADOS', 'analytical': True}})
    return _db


class _Req:
    def __init__(self, corpo): self.c = corpo
    async def json(self): return self.c


def test_fornecedor_mostra_os_estoques_com_a_sugestao_do_mv_e_a_regra_vale_em_todas(db):
    f = MV.rota_fornecedor(CID, SHA, f'{_n()["fornecedor_cod"]}', None)
    es = f['estoques']
    assert [(e['conta_mv'], e['custo'], e['valor'], e['sugestao']) for e in es] == [('40', '1', '702,70', '40'), ('40', '3', '554,40', '40')]
    assert es[0]['sugestao_nome'] == 'ESTOQUE DE MEDICAMENTOS'                      # código do MV = código reduzido da Domínio
    asyncio.run(MV.rota_conta_mv(CID, _Req({'conta_mv': '40', 'debito': '40'})))
    asyncio.run(MV.rota_conta_mv(CID, _Req({'conta_mv': '40', 'custo': '3', 'debito': '1302'})))
    f = MV.rota_fornecedor(CID, SHA, f['cod'], None)
    assert [(e['conta_dominio'], e['regra'], e['sugestao']) for e in f['estoques']] == [('40', 'C:40', ''), ('1302', 'K:40-3', '')]
    assert [r['conta_dominio'] for r in f['notas'][0]['rateio']] == ['40', '1302']
    assert MV.rota_contas_mv(CID, None)['regras'] == [{'chave': 'C:40', 'conta_mv': '40', 'custo': '', 'debito': '40'},
                                                     {'chave': 'K:40-3', 'conta_mv': '40', 'custo': '3', 'debito': '1302'}]
    assert MV.rota_resumo(CID, SHA, None)['contas_mv'] == 2
    asyncio.run(MV.rota_conta_mv(CID, _Req({'conta_mv': '40', 'custo': '3', 'debito': ''})))      # vazio apaga
    assert len(MV.rota_contas_mv(CID, None)['regras']) == 1
    with pytest.raises(HTTPException):
        asyncio.run(MV.rota_conta_mv(CID, _Req({'conta_mv': '', 'debito': '40'})))


def test_centro_de_custo_so_em_conta_de_resultado(db, monkeypatch):
    """A Domínio recusa: "A conta 38 não permite rateio de centro de custo" (estoque é conta de ativo)."""
    monkeypatch.setattr(MV, '_plano', lambda db, cid: {'40': {'description': 'ESTOQUE DE MEDICAMENTOS', 'analytical': True, 'class_code': '1.1.4.01.001'},
                                                        '4103': {'description': 'MATERIAL DE CONSUMO', 'analytical': True, 'class_code': '3.2.1.01.010'},
                                                        '2101': {'description': 'FORNECEDORES', 'analytical': True, 'class_code': '2.1.1.01.001'}})
    cod = _n()['fornecedor_cod']
    with db() as c:
        c.execute("INSERT INTO notas_mv_regras_v353 VALUES (?, ?, '4103', '2101', '')", (CID, cod))
        c.execute("INSERT INTO notas_mv_contas_v363 VALUES (?, 'K:40-1', '40', '')", (CID,))
    linhas = MV.rota_csv(CID, SHA, None, '2026-09-01', '2026-09-30').body.decode('cp1252').strip().split('\r\n')
    campos = [l.split(';') for l in linhas]
    assert [(x[1], x[2], x[8], x[9]) for x in campos] == [('', '2101', '', ''), ('40', '', '', ''), ('4103', '', '14', '')]
    assert MV.aceita_cc({}, '999') and not MV.aceita_cc({'38': {'class_code': '1.1.4'}}, '38')


def test_empresa_sem_centro_de_custo_na_dominio(db, monkeypatch):
    """Na Domínio, também a despesa recusou: "A conta 1099 não permite rateio de centro de custo". Opção 'nao', guardada."""
    monkeypatch.setattr(MV, '_plano', lambda db, cid: {'4103': {'description': 'MATERIAL DE CONSUMO', 'analytical': True, 'class_code': '3.2.1.01.010'},
                                                        '2101': {'description': 'FORNECEDORES', 'analytical': True, 'class_code': '2.1.1.01.001'}})
    cod = _n()['fornecedor_cod']
    with db() as c:
        c.execute("INSERT INTO notas_mv_regras_v353 VALUES (?, ?, '4103', '2101', '')", (CID, cod))
    assert MV.rota_lista(CID, None)['cc'] == 'resultado'                                   # padrão
    corpo = MV.rota_csv(CID, SHA, None, '2026-09-01', '2026-09-30', cc='nao').body.decode('cp1252')
    assert all(l.split(';')[8] == '' and l.split(';')[9] == '' for l in corpo.strip().split('\r\n'))
    assert MV.rota_lista(CID, None)['cc'] == 'nao'                                         # guardado para a empresa
    corpo = MV.rota_csv(CID, SHA, None, '2026-09-01', '2026-09-30', repetir=1).body.decode('cp1252')   # sem pedir: usa o guardado
    assert all(l.split(';')[8] == '' for l in corpo.strip().split('\r\n'))
    corpo = MV.rota_csv(CID, SHA, None, '2026-09-01', '2026-09-30', repetir=1, cc='todas').body.decode('cp1252')
    assert [l.split(';')[8] for l in corpo.strip().split('\r\n')] == ['', '14', '14']
    with pytest.raises(HTTPException):
        MV.rota_csv(CID, SHA, None, '2026-09-01', '2026-09-30', cc='talvez')
