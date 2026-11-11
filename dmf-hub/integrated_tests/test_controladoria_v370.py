"""v3.0.70: Controladoria — folha por centro de custo, base gerencial (fatos), balancete gerencial e visões salvas.
Dados sintéticos."""
import asyncio
import io
import json
import sqlite3
from decimal import Decimal as D

import pytest
from reportlab.pdfgen import canvas

import controladoria_v370 as C
import folha_cc_v370 as FC
import notas_mv_v353 as MV
from test_notas_mv_filtro_v363 import nota


def _pdf(linhas):
    b = io.BytesIO(); c = canvas.Canvas(b); y = 800
    for l in linhas:
        c.setFont('Helvetica', 6); c.drawString(10, y, l); y -= 9
    c.showPage(); c.save()
    return b.getvalue()


def folha(total_emp2='3 468,00', total_empresa='10 286,00 2 139,00'):
    return _pdf(['Empresa: 77 - HOSPITAL TESTE LTDA Página: 1/1', 'CNPJ: 11.222.333/0001-44 Emissão: 28/10/2026', 'Competência: 08/2026 Horas: 14:41:16',
                 'MOVIMENTOS', 'Código Nome Referência Valor calculado Valor informado Tipo Unidade Local de trabalho',
                 'Centro de Custo: 1 - DIRETORIA', 'Empregados', '25 - MARIA DA SILVA',
                 '8781 DIAS NORMAIS 08/2026 5 000,00 30,00 P Dias', '992 TROCO DO MES 08/2026 0,50 0,00 P Valor',
                 '996 F.G.T.S DO MES 08/2026 400,00 0,00 I Valor', '981 DESC.ADIANT.SALARIAL 08/2026 1 000,00 1 000,00 D Valor',
                 '998 I.N.S.S. 08/2026 417,50 9,00 D Valor', 'Total do Empregado: 6 818,00 1 039,00', 'Total do Centro de Custo: 6 818,00 1 039,00',
                 'Centro de Custo: 2 - FARMACIA GERAL', 'Empregados', '31 - JOAO SOUZA',
                 '8781 DIAS NORMAIS 08/2026 2 100,00 30,00 P Dias', '203 ADICIONAL NOTURNO 40% 08/2026 458,00 120:00 P Horas',
                 '226 INF VALE VALE TRANSPORTE 08/2026 200,00 200,00 I Valor', '996 F.G.T.S DO MES 08/2026 204,00 0,00 I Valor',
                 '998 I.N.S.S. 08/2026 506,00 750,00 D Valor', f'Total do Empregado: {total_emp2} 1 100,00', f'Total do Centro de Custo: {total_emp2} 1 100,00',
                 f'Total da empresa: {total_empresa}', 'Sistema licenciado para ESCRITORIO TESTE'])


def test_folha_por_centro_de_custo_fecha_os_tres_totais_e_classifica():
    r = FC.ler(folha())
    assert (r['competencia'], r['cnpj'], r['centros'], r['empregados'], len(r['linhas'])) == ('2026-08', '11222333000144', 2, 2, 10)
    assert r['total_impresso'] == D('10286.00') and r['proventos'] == D('7558.50') and r['fgts'] == D('604.00')
    assert r['custo'] == D('8162.00')                                   # proventos sem o troco + FGTS
    nat = {l['rubrica']: (l['natureza'], l['custo']) for l in r['linhas']}
    assert nat['203 ADICIONAL NOTURNO 40%'] == ('Adicionais e gratificações', True) and nat['992 TROCO DO MES'] == ('Ajustes (troco, estouro)', False)
    assert nat['998 I.N.S.S.'] == ('Desconto INSS', False) and nat['226 INF VALE VALE TRANSPORTE'][1] is False
    assert next(l for l in r['linhas'] if l['rubrica'].startswith('203'))['informado'] == D('120.00')   # horas "120:00"


@pytest.mark.parametrize('kw,erro', [({'total_emp2': '3 469,00'}, 'JOAO SOUZA: total impresso'), ({'total_empresa': '10 000,00 2 139,00'}, 'total da empresa')])
def test_folha_que_nao_fecha_bloqueia(kw, erro):
    with pytest.raises(ValueError, match=erro):
        FC.ler(folha(**kw))


def test_folha_incompleta_ou_outro_relatorio():
    with pytest.raises(ValueError, match='Não é o relatório'):
        FC.ler(_pdf(['Balancete de verificação da empresa HOSPITAL TESTE LTDA no período'] + [f'{i} CONTA CONTABIL DE TESTE NUMERO {i} 1.000,00 500,00 1.500,00' for i in range(30)]))


@pytest.fixture
def db(monkeypatch):
    d = sqlite3.connect(':memory:')
    C._tabelas(d); MV._tabelas(d)
    d.execute('CREATE TABLE bank_accounts (id TEXT, company_id TEXT, name TEXT, account_number TEXT)')
    d.execute('CREATE TABLE uploads (id TEXT, company_id TEXT, kind TEXT, metadata_json TEXT, imported_at TEXT)')
    d.execute('CREATE TABLE extractions (upload_id TEXT, company_id TEXT, rows_json TEXT)')
    d.execute('CREATE TABLE v08_sources (id TEXT, company_id TEXT, kind TEXT, metadata_json TEXT, rows_json TEXT)')
    d.execute('CREATE TABLE motor_decisions_v109 (company_id TEXT, bank_upload_id TEXT, bank_row INTEGER, status TEXT, lines_json TEXT, rationale TEXT, reviewed_at TEXT)')
    d.execute("INSERT INTO bank_accounts VALUES ('b1','c1','BANCO UM','123')")
    plano = {'1': ('ATIVO', '1'), '2': ('PASSIVO', '2'), '3': ('DESPESAS', '3'), '40': ('ESTOQUE', '1.1.4'), '2101': ('FORNECEDORES', '2.1.1'),
             '504': ('BANCO UM', '1.1.1'), '360': ('TARIFAS', '3.2.1')}
    monkeypatch.setattr(MV, '_plano', lambda db, cid: {c: {'description': n, 'analytical': True, 'class_code': k} for c, (n, k) in plano.items()})
    # folha (ago), notas do MV (jul e ago, com rateio), financeiro, extrato e conciliação aprovada
    r = FC.ler(folha())
    d.execute('INSERT INTO ctrl_folha_v370 VALUES (?,?,?,?,?,?)', ('c1', '2026-08', r['hash'], 'f.pdf', '', json.dumps(
        {'linhas': [{**l, 'valor': str(l['valor']), 'informado': str(l['informado'])} for l in r['linhas']], 'resumo': {'custo': str(r['custo'])}})))
    n1 = nota('2001', 'NOTA FISCAL', '2026-08-11', '333', 'FARMA TESTE', '1000.00')
    n1['rateio'] = [{'perc': '60', 'valor': D('600.00'), 'setor': '14 CAF', 'conta_mv': '40', 'conta_mv_nome': 'ESTOQUE DE MED', 'custo': '1', 'custo_nome': 'MEDICAMENTOS'},
                    {'perc': '40', 'valor': D('400.00'), 'setor': '2 FARMACIA', 'conta_mv': '40', 'conta_mv_nome': 'ESTOQUE DE MED', 'custo': '1', 'custo_nome': 'MEDICAMENTOS'}]
    n2 = nota('1900', 'NOTA FISCAL', '2026-07-20', '333', 'FARMA TESTE', '500.00')
    n3 = nota('3000', 'NOTA FISCAL', '2026-08-25', '999', 'SEM REGRA LTDA', '70.00')
    d.execute('INSERT INTO notas_mv_arquivos_v353 VALUES (?,?,?,?,?,?,?,?)', ('c1', 's1', 'r.pdf', '2026-07-01', '2026-08-31', 3,
              json.dumps({'empresa': 'H', 'cnpj': '', 'inicio': '2026-07-01', 'fim': '2026-08-31', 'notas': [MV._ser(n) for n in (n1, n2, n3)]}), ''))
    d.execute("INSERT INTO notas_mv_regras_v353 VALUES ('c1','333','40','2101','')")
    fin = [{'data': '2026-08-18', 'descricao': 'REF. A COMPRA/SERV. DE FARMA TESTE 9', 'valor': '-1.000,00', 'documento': '1'},
           {'data': '2026-08-20', 'descricao': 'GUIA DAE', 'valor': '-50,00', 'documento': '2'}]
    d.execute('INSERT INTO v08_sources VALUES (?,?,?,?,?)', ('f1', 'c1', 'finance', json.dumps({'bank_id': 'b1'}), json.dumps(fin)))
    d.execute('INSERT INTO v08_sources VALUES (?,?,?,?,?)', ('f2', 'c1', 'finance', json.dumps({'bank_id': 'b1'}), json.dumps(fin[:1])))   # o mesmo título de novo
    ext = [{'data': '2026-08-18', 'descricao': 'SISPAG DIVERSOS 123', 'valor': '-1.000,00'}, {'data': '2026-08-19', 'descricao': 'TAR C/C', 'valor': '-9,90'},
           {'data': '2026-08-19', 'descricao': 'PIX RECEBIDO 555', 'valor': '300,00'}]
    d.execute('INSERT INTO uploads VALUES (?,?,?,?,?)', ('u1', 'c1', 'bank', json.dumps({'bank_id': 'b1'}), ''))
    d.execute('INSERT INTO extractions VALUES (?,?,?)', ('u1', 'c1', json.dumps(ext)))
    d.execute("INSERT INTO motor_decisions_v109 VALUES ('c1','u1',0,'APROVADO',?,'','')", (json.dumps([{'debit': '2101', 'credit': '504', 'value': '1000.00', 'history': 'PAGTO FARMA'}]),))
    d.execute("INSERT INTO motor_decisions_v109 VALUES ('c1','u1',1,'APROVADO',?,'','')", (json.dumps([{'debit': '360', 'credit': '504', 'value': '9.90', 'history': 'TARIFA'}]),))
    d.execute("INSERT INTO motor_decisions_v109 VALUES ('c1','u1',2,'PENDENTE','[]','','')")
    return d


def _soma(fs, **f):
    return sum((x['valor'] for x in fs if all(x[k] == v for k, v in f.items())), D(0))


def test_fatos_juntam_tudo_que_ja_esta_importado(db):
    f = C.fatos(db, 'c1')
    assert _soma(f['folha'], detalhe=C.CUSTO) == D('8162.00') and _soma(f['folha'], centro='2 - FARMACIA GERAL', tipo='Provento') == D('2558.00')
    assert _soma(f['compras'], mes='2026-08', centro='14 CAF') == D('600.00') and _soma(f['compras'], mes='2026-07') == D('500.00')
    assert {x['categoria'] for x in f['compras'] if x['doc'] == '2001'} == {'40 ESTOQUE DE MED'}
    fin = f['financeiro']
    assert len(fin) == 2 and _soma(fin, pessoa='FARMA TESTE') == D('-1000.00')              # título repetido em dois relatórios: uma vez
    assert [x['pessoa'] for x in fin if x['valor'] == D('-50.00')] == ['(Imposto/guia)']
    assert _soma(f['extratos'], tipo='Saída') == D('-1009.90') and {x['categoria'] for x in f['extratos']} == {'SISPAG DIVERSOS', 'TAR C C', 'PIX RECEBIDO'}
    cont = f['contabil']
    assert sum(x['valor'] for x in cont) == 0                                                # débitos = créditos
    assert _soma(cont, conta='40', mes='2026-08') == D('1000.00') and _soma(cont, conta='2101', mes='2026-08') == D('0.00')   # provisão − pagamento
    assert _soma(cont, conta='504') == D('-1009.90') and {x['natureza'] for x in cont if x['conta'] == '360'} == {'3 DESPESAS'}
    assert C.fatos_contabil.pendentes == {'notas': 1, 'valor': '70.00'}                      # nota sem regra fica de fora, à vista
    assert set(C.fatos(db, 'c1', ['folha'], '2026-09', '2026-12')['folha']) == set()         # período


def test_compacto_em_centavos_inteiros(db):
    c = C.compacto(C.fatos(db, 'c1')['folha'])
    assert c['cols'][-1] == 'valor' and all(isinstance(r[-1], int) for r in c['rows'])
    assert sum(r[-1] for r in c['rows']) == 1028600 and c['dic'][c['rows'][0][c['cols'].index('centro')]] == '1 - DIRETORIA'


def test_balancete_gerencial_fecha_e_mostra_o_que_ficou_de_fora(db):
    b = C.balancete(db, 'c1', '2026-08')
    por = {l['conta']: l for l in b['linhas']}
    assert b['fecha'] and b['debitos'] == b['creditos'] == '2009.90'
    assert (por['40']['debito'], por['40']['mov_mes_anterior'], por['40']['grupo']) == ('1000.00', '500.00', '1 ATIVO')
    assert (por['2101']['debito'], por['2101']['credito'], por['2101']['saldo']) == ('1000.00', '1000.00', '0.00')
    assert por['2101']['origens'] == {'Provisão (notas do MV)': '-1000.00', 'Conciliação bancária': '1000.00'}
    assert b['pendentes']['notas'] == 1 and b['folha_fora'] == '8162.00' and 'GERENCIAL' in b['avisos'][0]
    # com balancete anterior importado: abertura = saldo dele + o que foi classificado entre ele e o mês
    db.execute('INSERT INTO uploads VALUES (?,?,?,?,?)', ('bal', 'c1', 'balancete', json.dumps({'end': '30/06/2026'}), ''))
    db.execute('INSERT INTO extractions VALUES (?,?,?)', ('bal', 'c1', json.dumps([{'codigo': '40', 'analitica': 'SIM', 'saldo_atual': '2.000,00'}])))
    b = C.balancete(db, 'c1', '2026-08')
    l = next(x for x in b['linhas'] if x['conta'] == '40')
    assert (l['abertura'], l['saldo'], b['saldo_anterior_de']) == ('2500.00', '3500.00', '2026-06-30')
    with pytest.raises(Exception):
        C.balancete(db, 'c1', 'agosto')


class _Req:
    def __init__(self, b): self.b = b
    async def json(self): return self.b


def test_visoes_salvas_por_empresa(db, monkeypatch):
    class _Ctx:
        def __enter__(self): return db
        def __exit__(self, *a): return False
    monkeypatch.setattr(C, '_ctx', lambda req, company_id, gravar=False: (company_id, lambda: _Ctx()))
    cfg = {'fonte': 'folha', 'linhas': ['centro'], 'coluna': 'mes', 'filtros': {'detalhe': [C.CUSTO]}}
    r = asyncio.run(C.rota_visao_salvar('c1', _Req({'nome': '  Custo  por setor ', 'config': cfg})))
    assert r['nome'] == 'Custo por setor'
    r2 = asyncio.run(C.rota_visao_salvar('c1', _Req({'nome': 'Custo por setor', 'config': {**cfg, 'coluna': ''}})))   # mesmo nome: atualiza
    assert r2['id'] == r['id'] and len(C.rota_visoes('c1', None)['visoes']) == 1 and C.rota_visoes('c2', None)['visoes'] == []
    for ruim in ({'nome': '', 'config': cfg}, {'nome': 'x', 'config': {'fonte': 'inexistente'}}, {'nome': 'x', 'config': 'texto'}):
        with pytest.raises(Exception):
            asyncio.run(C.rota_visao_salvar('c1', _Req(ruim)))
    C.rota_visao_excluir('c1', r['id'], None)
    assert C.rota_visoes('c1', None)['visoes'] == []
    f = C.rota_fontes('c1', None)
    assert f['meses'] == ['2026-07', '2026-08'] and next(x for x in f['fontes'] if x['chave'] == 'folha')['por_mes'] == {'2026-08': 10}
