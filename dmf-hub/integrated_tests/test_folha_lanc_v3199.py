"""v3.0.199 — Provisões › Folha de pagamento (Movimentos, Resumo por centro de custo e provisões viram lotes com centro de custo)
e leitores que passam a aceitar o milhar com ponto (Windows em pt-BR). Dados fictícios."""
from decimal import Decimal as D

import pytest
from fastapi.testclient import TestClient

import folha_cc_v370 as FC
import folha_lanc_v3199 as F
from test_controladoria_v370 import _pdf, folha

CID = 'company_11222333000181'


def folha_ponto(tot2='3.657,59'):
    """O mesmo Movimentos do teste da Controladoria, impresso com milhar com ponto e o total do valor informado sem as rubricas
    acima de mil (como o sistema de folha imprime em pt-BR)."""
    return _pdf(['Empresa: 77 - HOSPITAL TESTE LTDA Página: 1/1', 'CNPJ: 11.222.333/0001-81 Emissão: 28/10/2026', 'Competência: 08/2026 Horas: 14:41:16',
                 'MOVIMENTOS', 'Código Nome Referência Valor calculado Valor informado Tipo Unidade Local de trabalho',
                 'Centro de Custo: 1 - DIRETORIA', 'Empregados', '25 - MARIA DA SILVA',
                 '8781 DIAS NORMAIS 08/2026 5.000,00 30,00 P Dias', '992 TROCO DO MES 08/2026 0,50 0,00 P Valor',
                 '996 F.G.T.S DO MES 08/2026 400,00 0,00 I Valor', '981 DESC.ADIANT.SALARIAL 08/2026 1.000,00 1.000,00 D Valor',
                 '998 I.N.S.S. 08/2026 417,50 9,00 D Valor', 'Total do Empregado: 6.818,00 39,00', 'Total do Centro de Custo: 6.818,00 39,00',
                 'Centro de Custo: 2 - FARMACIA GERAL', 'Empregados', '31 - JOAO SOUZA',
                 '8781 DIAS NORMAIS 08/2026 2.100,00 30,00 P Dias', '203 ADICIONAL NOTURNO 40% 08/2026 458,00 120:00 P Horas',
                 '226 INF VALE VALE TRANSPORTE 08/2026 200,00 200,00 I Valor', '996 F.G.T.S DO MES 08/2026 204,00 0,00 I Valor',
                 '9176 DEPENDENTE IRRF MENSAL 08/2026 189,59 189,59 D Valor',
                 '998 I.N.S.S. 08/2026 506,00 750,00 D Valor', f'Total do Empregado: {tot2} 1.289,59', 'Total do Centro de Custo: 3.657,59 1.289,59',
                 'Total da empresa: 10.475,59 1.328,59', 'Sistema licenciado para ESCRITORIO TESTE'])


RESUMO = ['Empresa: 77 - HOSPITAL TESTE LTDA Página: 1/1', 'CNPJ: 11.222.333/0001-44 Emissão: 25/11/2026', 'Cálculo: Folha Mensal Hora: 19:49:11',
          'Competência: 08/2026', 'RESUMO DA FOLHA', 'Rubrica Nome da Rubrica Nº Empregados/Contribuintes Valor informado Valor Calculado',
          'C.Custo: 1 - DIRETORIA', 'PROVENTOS', '8781 DIAS NORMAIS 1 30,00 5.000,00', 'Liquido C.Custo: 3.583,00',
          'Resumo das bases do Centro de Custo', 'Segurados: 417,50 Base do FGTS: 5.000,00', 'Empresa: 1.000,00 Valor FGTS Rescisório: 0,00',
          'RAT: 100,00 Base FGTS Resc. mês ant.: 0,00', 'Terceiros: 290,00 Base PIS: 0,00', 'Total INSS: 1.807,50 Valor PIS: 0,00',
          'C.Custo: 2 - FARMACIA GERAL', 'PROVENTOS', '8781 DIAS NORMAIS 1 30,00 2.100,00', 'Liquido C.Custo: 2.052,00',
          'Resumo das bases do Centro de Custo', 'Segurados: 506,00 Base do FGTS: 2.558,00', 'Empresa: 511,60 Valor FGTS Rescisório: 0,00',
          'RAT: 51,16 Base FGTS Resc. mês ant.: 0,00', 'Terceiros: 148,36 Base PIS: 0,00', 'Total INSS: 1.217,12 Valor PIS: 0,00',
          'Líquido Geral: 5.635,00', 'Total: Resumo Geral', 'Segurados: 923,50 Base do FGTS: 7.558,00', 'Empresa: 1.511,60 Valor do FGTS: 604,00',
          'RAT: 151,16 Base FGTS Resc. mês ant.: 0,00', 'Terceiros: 438,36 Base PIS: 0,00', 'Total INSS: 3.024,64']

FERIAS = ['Empresa: 77 - HOSPITAL TESTE LTDA Pagina: 1/1', 'CNPJ: 11.222.333/0001-44 Emissao: 25/11/2026', 'PROVISÃO DE FÉRIAS MÊS: 08/2026',
          'Código Nome do empregado Vencto. Fér Fér Faltas Salário Média e 1/3 férias Valor Valor Encargos',
          'Centro de Custo : 1- DIRETORIA',
          '25 MARIA DA SILVA 05/07/2027 0 2,50 0 1.250,00 0,00 416,67 1.666,67 555,56 154,45 44,44 0,00',
          'Total : 1.250,00 0,00 416,67 1.666,67 555,56 154,45 44,44 0,00',
          'Centro de Custo : 2- FARMACIA GERAL',
          '31 JOAO SOUZA 05/07/2027 0 2,50 0 525,00 0,00 175,00 700,00 -100,00 -27,80 -8,00 0,00',
          'Total : 525,00 0,00 175,00 700,00 -100,00 -27,80 -8,00 0,00',
          'Total Geral : 1.775,00 0,00 591,67 2.366,67 455,56 126,65 36,44 0,00']

CFG = {'rubricas': {'8781': {'acao': 'debito', 'debito': '510'}, '992': {'acao': 'debito', 'debito': '510'}, '203': {'acao': 'debito', 'debito': '513'},
                    '981': {'acao': 'credito', 'credito': '17'}, '998': {'acao': 'credito', 'credito': '129'},
                    '996': {'acao': 'par', 'debito': '439', 'credito': '130'}, '226': {'acao': 'ignorar'}, '9176': {'acao': 'ignorar'}},
       'cc': {'1': '31', '2': '11'},
       'contas': {'liquido': {'credito': '119'}, 'inss_empresa': {'debito': '438', 'credito': '129'}, 'inss_rat': {'debito': '438', 'credito': '129'},
                  'inss_terceiros': {'debito': '438', 'credito': '129'}, 'ferias': {'debito': '335', 'credito': '143'},
                  'ferias_inss': {'debito': '438', 'credito': '625'}, 'ferias_fgts': {'debito': '439', 'credito': '624'}}}
PLANO = {c: {'class_code': cls, 'analytical': True} for c, cls in
         (('510', '4.1.1.01'), ('513', '4.1.1.02'), ('17', '1.1.2.03.06'), ('129', '2.1.1.05.01'), ('439', '4.1.1.03'), ('130', '2.1.1.05.02'),
          ('119', '2.1.1.04.01'), ('438', '4.1.1.04'), ('335', '4.1.1.05'), ('143', '2.1.1.06.01'), ('625', '2.1.1.06.02'), ('624', '2.1.1.06.03'))}


def _docs():
    mov = F.ler(folha_ponto())
    return {'movimentos': mov, 'resumo': F.ler(b'', [ '\n'.join(RESUMO)]), 'ferias': F.ler(b'', ['\n'.join(FERIAS)])}


# ------------------------------------------------------------------ leitores com milhar com ponto
def test_movimentos_com_milhar_com_ponto_le_igual_ao_de_espaco():
    a, b = FC.ler(folha()), FC.ler(folha_ponto())
    assert a['proventos'] == b['proventos'] == D('7558.50') and a['fgts'] == b['fgts']
    assert any('valor informado' in x for x in b['avisos'])            # informado vira aviso; o calculado foi provado
    with pytest.raises(ValueError, match='total impresso'):           # valor calculado errado continua bloqueando
        FC.ler(folha_ponto(tot2='3.657,60'))


def test_movimentos_com_espaco_continua_exigindo_o_informado():
    pdf = _pdf(['Empresa: 77 - HOSPITAL TESTE LTDA Página: 1/1', 'CNPJ: 11.222.333/0001-44', 'Competência: 08/2026', 'MOVIMENTOS',
                'Código Nome Referência Valor calculado Valor informado Tipo Unidade', 'Centro de Custo: 1 - DIRETORIA', '25 - MARIA DA SILVA',
                '8781 DIAS NORMAIS 08/2026 5 000,00 30,00 P Dias', 'Total do Empregado: 5 000,00 31,00', 'Total do Centro de Custo: 5 000,00 31,00',
                'Total da empresa: 5 000,00 31,00'])
    with pytest.raises(ValueError, match='valor informado'):
        FC.ler(pdf)


def test_balancete_pdf_com_milhar_com_ponto(monkeypatch):
    import balancete_dominio_pdf_v3099 as B
    cab = 'Empresa: TESTE LTDA\nPeríodo: 01/08/2026 - 31/08/2026\nBALANCETE\nCódigo Classificação Descrição da conta Saldo Anterior Débito Crédito Saldo Atual'
    corpo = '\n'.join([cab, '1 4 DESPESAS 0,00 1.500,00 0,00 1.500,00D', '2 4.1 OPERACIONAIS 0,00 1.500,00 0,00 1.500,00D',
                       '10 4.1.01 ENERGIA 0,00 1.000,00 0,00 1.000,00D', '11 4.1.02 AGUA 0,00 500,00 0,00 500,00D',
                       '12 4.1.03 TELEFONE 0,00 0,00 0,00 0,00'])
    monkeypatch.setattr(B, '_paginas', lambda raw: (cab, [corpo]))
    rows = {x['codigo']: x for x in B.parse(b'x')['rows']}
    assert rows['10']['debito'] == '1000,00' and rows['1']['saldo_atual'] == '1500,00'


# ------------------------------------------------------------------ Resumo e provisões
def test_resumo_por_centro_de_custo_confere_com_o_geral():
    r = F.ler(b'', ['\n'.join(RESUMO)])
    assert r['tipo'] == 'resumo' and r['competencias'] == ['2026-08']
    assert r['centros']['1']['empresa'] == '1000.00' and r['centros']['2']['liquido'] == '2052.00'


def test_resumo_arredondamento_pequeno_ajusta_e_grande_bloqueia():
    r = F.ler(b'', ['\n'.join(x.replace('Empresa: 1.511,60', 'Empresa: 1.511,62') for x in RESUMO)])
    assert r['centros']['1']['empresa'] == '1000.02' and any('Arredondamento' in a for a in r['avisos'])
    with pytest.raises(ValueError, match='não confere'):
        F.ler(b'', ['\n'.join(x.replace('Empresa: 1.511,60', 'Empresa: 1.611,60') for x in RESUMO)])


def test_resumo_sem_bases_explica_como_emitir():
    with pytest.raises(ValueError, match='Emitir resumo das bases'):
        F.ler(b'', ['\n'.join(x for x in RESUMO if 'bases' not in x)])


def test_provisao_confere_empregados_centros_e_total_geral():
    p = F.ler(b'', ['\n'.join(FERIAS)])
    assert p['tipo'] == 'ferias' and p['competencias'] == ['2026-08']
    assert p['meses']['2026-08']['centros']['2'] == {'nome': 'FARMACIA GERAL', 'mes': '-100.00', 'inss': '-27.80', 'fgts': '-8.00', 'pis': '0.00', 'empregados': 1}
    with pytest.raises(ValueError, match='Total Geral'):
        F.ler(b'', ['\n'.join(x.replace('Total Geral : 1.775,00 0,00 591,67 2.366,67 455,56', 'Total Geral : 1.775,00 0,00 591,67 2.366,67 455,57') for x in FERIAS)])


# ------------------------------------------------------------------ geração
def test_gera_lotes_fechados_com_cc_so_em_resultado_e_liquido_do_resumo():
    p = F.gerar('2026-08', _docs(), CFG, PLANO)
    assert not p['pendencias'] and p['pode_gerar'] and p['data'] == '31/08/2026'
    assert p['debitos'] == p['creditos']
    folha1 = next(l for l in p['lotes'] if l['tipo'] == 'folha' and l['cc'] == '1')
    liq = next(x for x in folha1['linhas'] if x['conta'] == '119')
    assert liq['valor'] == D('3583.00') and liq['cc'] == ''                       # passivo sem centro de custo
    assert next(x for x in folha1['linhas'] if x['conta'] == '510' and 'DIAS NORMAIS' in x['hist'])['cc'] == '31'
    assert sum(x['valor'] for x in folha1['linhas'] if x['conta'] == '438') == D('1390.00')   # empresa + RAT + terceiros do CC
    fer2 = next(l for l in p['lotes'] if l['tipo'] == 'ferias' and l['cc'] == '2')
    estorno = next(x for x in fer2['linhas'] if x['conta'] == '143')
    assert estorno['lado'] == 'D' and estorno['valor'] == D('100.00')            # provisão negativa troca de lado
    txt = F.arquivo(p['lotes']).decode('cp1252').splitlines()
    assert txt[0].startswith('31/08/2026;') and txt[0].split(';')[6] == '1'
    assert all(len(l.split(';')) == 10 for l in txt)


def test_rubrica_nova_cc_sem_par_e_liquido_divergente_viram_pendencias():
    cfg = {**CFG, 'rubricas': {k: v for k, v in CFG['rubricas'].items() if k != '203'}, 'cc': {'1': '31'}}
    p = F.gerar('2026-08', _docs(), cfg, PLANO)
    tipos = {x['tipo'] for x in p['pendencias']}
    assert {'rubrica', 'cc'} <= tipos and not p['lotes'] and not p['pode_gerar']
    cfg2 = {**CFG, 'rubricas': {**CFG['rubricas'], '9176': {'acao': 'credito', 'credito': '129'}}}
    p2 = F.gerar('2026-08', _docs(), cfg2, PLANO)
    assert any(x['tipo'] == 'conferencia' and x['chave'] == '2' for x in p2['pendencias'])


def test_conta_fora_do_plano_bloqueia():
    cfg = {**CFG, 'rubricas': {**CFG['rubricas'], '8781': {'acao': 'debito', 'debito': '999'}}}
    p = F.gerar('2026-08', _docs(), cfg, PLANO)
    assert any('999' in x['texto'] for x in p['pendencias']) and not p['pode_gerar']


# ------------------------------------------------------------------ rotas
@pytest.fixture(scope='module')
def amb(tmp_path_factory):
    import hub_api, hub_setup, server
    d = tmp_path_factory.mktemp('folha_lanc') / 'data'
    d.mkdir()
    antes = (hub_api.STORE, hub_api.DB, hub_setup.STORE)
    hub_api.STORE, hub_api.DB, hub_setup.STORE = d, d / 'arquivos.db', d
    server._SESSIONS.clear()
    c = TestClient(server.app, base_url='http://127.0.0.1', raise_server_exceptions=False)
    h = {'x-dmf-csrf': c.get('/api/bootstrap').json()['csrf']}
    assert c.post('/api/v4/company/upsert', json={'company_id': CID, 'cnpj': '11.222.333/0001-81', 'name': 'HOSPITAL TESTE LTDA',
                                                  'tax_regime': 'Lucro Real', 'dominio_company_code': '77'}, headers=h).status_code == 200
    with hub_api._db() as db:
        db.execute("INSERT INTO plan_versions VALUES ('pv1',?,'h1','plano.txt','2026-01-01',2,'empresa')", (CID,))
        for c_, cls in ((k, v['class_code']) for k, v in PLANO.items()):
            db.execute("INSERT INTO plan_accounts VALUES ('pv1',?,?,?,'CONTA',1)", (CID, c_, cls))
    yield c, h
    server._SESSIONS.clear()
    hub_api.STORE, hub_api.DB, hub_setup.STORE = antes


def test_fluxo_importar_parametrizar_e_gerar(amb):
    c, h = amb
    B = f'/api/v22/company/{CID}/folha-lanc'
    assert c.post(B + '/ler', files={'file': ('m.pdf', folha_ponto(), 'application/pdf')}).status_code in (401, 403)
    r = c.post(B + '/ler', files={'file': ('m.pdf', folha_ponto(), 'application/pdf')}, headers=h)
    assert r.status_code == 200 and r.json()['tipo'] == 'movimentos'
    assert c.post(B + '/ler', files={'file': ('m.pdf', folha_ponto(), 'application/pdf')}, headers=h).status_code == 409   # repetido
    assert c.post(B + '/ler', files={'file': ('x.txt', b'texto', 'text/plain')}, headers=h).status_code == 422
    r2 = c.post(B + '/ler', files={'file': ('outra.pdf', folha(), 'application/pdf')}, headers=h)   # Movimentos de outro CNPJ
    assert r2.status_code == 409 and 'outro CNPJ' in r2.json()['detail']
    p = c.get(B + '/previa?comp=2026-08').json()
    assert not p['pode_gerar'] and any(x['tipo'] == 'rubrica' for x in p['pendencias'])
    assert c.get(B + '/txt?comp=2026-08', headers=h).status_code == 409
    assert c.post(B + '/cfg', json={'rubricas': {'8781': {'acao': 'debito', 'debito': '12345'}}}, headers=h).status_code == 409   # fora do plano
    assert c.post(B + '/cfg', json={'rubricas': {'8781': {'acao': 'outra'}}}, headers=h).status_code == 422
    assert c.post(B + '/cfg', json={'contas': {'inexistente': {}}}, headers=h).status_code == 422
    assert c.post(B + '/cfg', json={'rubricas': CFG['rubricas'], 'cc': CFG['cc'], 'contas': CFG['contas']}, headers=h).status_code == 200
    p = c.get(B + '/previa?comp=2026-08').json()
    assert p['pode_gerar'] and p['debitos'] == p['creditos'] and len(p['lotes']) == 2
    assert any('Resumo' in a for a in p['avisos'])                                # sem Resumo: avisa que o INSS patronal não entra
    t = c.get(B + '/txt?comp=2026-08', headers=h)
    assert t.status_code == 200 and t.headers['x-dmf-lotes'] == '2' and 'FOLHA_08_2026' in t.headers['content-disposition']
    est = c.get(B).json()
    assert est['competencias'][0]['docs']['movimentos'] and est['exportacoes'][0]['competencia'] == '2026-08'
    sha = est['arquivos'][0]['sha']
    assert c.delete(f'{B}/{sha}', headers=h).status_code == 200 and c.get(B).json()['competencias'] == []
    assert c.get(B + '/previa?comp=2026-13').status_code == 422
