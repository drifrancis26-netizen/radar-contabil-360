"""v3.0.135: Revisão do fechamento — composição do saldo por documento, pontos de atenção, conferência do Razão e
variações do Balancete. Tudo com dados fictícios; funções puras (sem servidor)."""
from decimal import Decimal as D

import conferencia_razao as CR
import saldo_explicado as SE
import variacoes_balancete as VB


def it(data, lado, valor, hist, num='', cp=''):
    it.n += 1
    return {'k': f'k{it.n}', 'data': data, 'numero': num or str(1000 + it.n), 'lado': lado, 'valor': str(valor), 'historico': hist, 'contrapartida': cp}


it.n = 0


def conta(cod, nome, cls, itens, ant='0'):
    s = D(ant) + sum((D(x['valor']) if x['lado'] == 'D' else -D(x['valor']) for x in itens), D(0))
    return {'conta': cod, 'nome': nome, 'classificacao': cls, 'inicio_iso': '2026-01-01', 'saldo_anterior': ant, 'saldo_final': str(s), 'itens': itens}


FORN = '2.1.3.01.001'
CLI = '1.1.2.01.001'


def tipos(a):
    return [p['tipo'] for p in a['pontos'] if not p.get('informativo')]


# ------------------------------------------------------------------ composição

def test_composicao_coerente_fecha_com_o_razao():
    c = conta('500', 'FORNECEDOR ALFA LTDA', FORN, [
        it('2026-03-05', 'C', '1000.00', 'NF. N° 101 DE FORNECEDOR ALFA LTDA'),
        it('2026-03-20', 'D', '1000.00', 'PAGTO FORNECEDOR ALFA NF 101'),
        it('2026-04-02', 'C', '600.00', 'NF. N° 102 DE FORNECEDOR ALFA LTDA')])
    a = SE.analisar(c)
    assert a['diferenca_recomposicao'] == '0.00' and a['saldo_razao'] == '-600.00'
    assert not a['contrario'] and a['pontos'] == []
    aberto = {l['doc']: l['aberto'] for l in a['documentos']}
    assert aberto == {'101': '0.00', '102': '600.00'}
    assert next(l for l in a['documentos'] if l['doc'] == '101')['vinculo'] == 'numero'


def test_saldo_ate_a_competencia():
    c = conta('500', 'FORNECEDOR ALFA LTDA', FORN, [
        it('2026-03-05', 'C', '1000.00', 'NF 101 ALFA'), it('2026-04-20', 'D', '1000.00', 'PAGTO ALFA NF 101')])
    assert SE.saldo_em(c, '2026-03-31') == D('-1000.00') and SE.saldo_em(c, '') == D('0.00')
    assert SE.compor(c, '2026-03-31')['saldo_razao'] == '-1000.00'


def test_divergencia_balancete_x_razao():
    assert SE.comparar_saldos('-600.00', '-600.00')['status'] == 'ok'
    d = SE.comparar_saldos('-650.00', '-600.00')
    assert d['status'] == 'divergente' and d['diferenca'] == '-50.00'
    assert SE.comparar_saldos(None, '-600.00')['status'] == 'sem_balancete'


def test_saldo_anterior_fica_sem_composicao_e_nao_e_distribuido():
    c = conta('500', 'FORNECEDOR ALFA LTDA', FORN, [it('2026-02-10', 'C', '300.00', 'NF 201 ALFA')], ant='-5000.00')
    a = SE.analisar(c)
    assert a['saldo_anterior_sem_composicao'] and a['saldo_anterior'] == '-5000.00'
    assert [l['doc'] for l in a['documentos']] == ['201'] and a['diferenca_recomposicao'] == '0.00'


def test_baixa_antiga_coberta_pelo_saldo_anterior_nao_vira_ponto():
    c = conta('500', 'FORNECEDOR ALFA LTDA', FORN, [it('2026-01-15', 'D', '2000.00', 'PAGTO ALFA NF 9001')], ant='-2000.00')
    assert SE.analisar(c)['pontos'] == []


# ------------------------------------------------------------------ vínculo: número × candidato

def test_baixa_sem_numero_vira_candidato_e_nao_confirmado():
    c = conta('500', 'FORNECEDOR ALFA LTDA', FORN, [
        it('2026-03-05', 'C', '750.00', 'NF 301 FORNECEDOR ALFA'), it('2026-03-25', 'D', '750.00', 'PAGTO BOLETO')])
    a = SE.analisar(c)
    l = a['documentos'][0]
    assert l['vinculo'] == 'candidato' and l['aberto'] == '0.00'
    assert [x['candidato'] for x in l['lancamentos'] if x['lado'] == 'D'] == [True]


def test_valores_iguais_de_pessoas_diferentes_nao_sao_vinculados():
    c = conta('510', 'FORNECEDORES DIVERSOS', FORN, [
        it('2026-03-05', 'C', '900.00', 'NF 11 MERCADO AZUL'), it('2026-03-06', 'C', '900.00', 'NF 12 PADARIA VERDE'),
        it('2026-03-28', 'D', '900.00', 'PAGTO OFICINA ROXA')])
    a = SE.analisar(c)
    assert all(l['aberto'] == '900.00' for l in a['documentos'])
    assert len(a['baixas_sem_documento']) == 1


def test_mesmo_valor_escolhe_so_a_pessoa_citada():
    c = conta('510', 'FORNECEDORES DIVERSOS', FORN, [
        it('2026-03-05', 'C', '900.00', 'NF 11 MERCADO AZUL'), it('2026-03-06', 'C', '900.00', 'NF 12 PADARIA VERDE'),
        it('2026-03-28', 'D', '900.00', 'PAGTO PADARIA VERDE')])
    a = SE.analisar(c)
    assert {l['doc']: l['aberto'] for l in a['documentos']} == {'11': '900.00', '12': '0.00'}


def test_parcial_e_agrupado_sem_dupla_contagem():
    c = conta('500', 'FORNECEDOR ALFA LTDA', FORN, [
        it('2026-03-01', 'C', '3000.00', 'NF 401 ALFA'),
        it('2026-03-10', 'D', '1000.00', 'PAGTO ALFA NF 401 PARC 1/3'),          # parcial pelo número
        it('2026-04-01', 'C', '500.00', 'NF 402 ALFA'), it('2026-04-02', 'C', '700.00', 'NF 403 ALFA'),
        it('2026-04-20', 'D', '300.00', 'PAGTO PIX'), it('2026-04-22', 'D', '400.00', 'PAGTO PIX')])   # 2 baixas somam a NF 403
    a = SE.analisar(c)
    ab = {l['doc']: l['aberto'] for l in a['documentos']}
    assert ab == {'401': '2000.00', '402': '500.00', '403': '0.00'}
    baixado = sum(D(l['baixado']) for l in a['documentos']) + sum(D(x['valor']) for x in a['baixas_sem_documento'])
    assert baixado == D('1700.00') and a['baixado'] == '1700.00' and a['diferenca_recomposicao'] == '0.00'


# ------------------------------------------------------------------ pontos de atenção

def test_baixa_sem_documento_antes_e_na_competencia():
    c = conta('500', 'FORNECEDOR ALFA LTDA', FORN, [
        it('2026-04-10', 'D', '800.00', 'PAGTO ALFA NF 555'), it('2026-06-12', 'D', '200.00', 'PAGTO ALFA NF 556')])
    a = SE.analisar(c, inicio_competencia='2026-06-01')
    assert a['contrario'] and tipos(a) == ['BAIXA_SEM_DOCUMENTO', 'BAIXA_SEM_DOCUMENTO']
    assert [p['antes_da_competencia'] for p in a['pontos']] == [True, False]
    assert 'não prova' in a['pontos'][0]['evidencias'][0]


def test_documento_em_outra_conta_exige_valor_compativel():
    alfa = conta('500', 'FORNECEDOR ALFA LTDA', FORN, [it('2026-05-10', 'D', '1200.00', 'PAGTO ALFA NF 77')])
    alfa2 = conta('501', 'ALFA DISTRIBUIDORA FILIAL', FORN, [it('2026-05-02', 'C', '1200.00', 'NF. N° 77 DE ALFA')])
    beta = conta('502', 'BETA COMERCIAL', FORN, [it('2026-05-03', 'C', '90.00', 'NF. N° 77 DE BETA')])
    a = SE.analisar(alfa, [alfa, alfa2, beta])
    p = a['pontos'][0]
    assert p['tipo'] == 'DOCUMENTO_EM_OUTRA_CONTA' and p['reclassificar'] == {'de': '500', 'para': '501', 'valor': '1200.00'}
    so_beta = SE.analisar(alfa, [alfa, beta])                     # mesmo número, valor incompatível: não é o mesmo documento
    assert tipos(so_beta) == ['BAIXA_SEM_DOCUMENTO']


def test_baixa_duplicada_encargos_e_maior():
    c = conta('500', 'FORNECEDOR ALFA LTDA', FORN, [
        it('2026-05-01', 'C', '1450.00', 'NF 43 ALFA'), it('2026-06-01', 'D', '1450.00', 'PAGTO ALFA NF 43'), it('2026-07-01', 'D', '1450.00', 'PAGTO ALFA NF 43'),
        it('2026-05-02', 'C', '1000.00', 'NF 44 ALFA'), it('2026-06-20', 'D', '1030.00', 'PAGTO ALFA NF 44'),
        it('2026-05-03', 'C', '500.00', 'NF 45 ALFA'), it('2026-06-21', 'D', '650.00', 'PAGTO ALFA NF 45')])
    por_doc = {p['texto'].split(':')[0].split(' (')[0]: p['tipo'] for p in SE.analisar(c)['pontos']}
    assert por_doc == {'Documento 43': 'BAIXA_DUPLICADA', 'Documento 44': 'BAIXA_COM_ENCARGOS', 'Documento 45': 'BAIXA_MAIOR'}


def test_historico_cita_outra_conta():
    alfa = conta('500', 'FORNECEDOR ALFA LTDA', FORN, [it('2026-04-13', 'D', '1490.00', 'NF 000001022 BEBIDAS GAMA')])
    gama = conta('503', 'GAMA BEBIDAS LTDA', FORN, [])
    p = SE.analisar(alfa, [alfa, gama])['pontos'][0]
    assert p['tipo'] == 'CITA_OUTRA_CONTA' and p['reclassificar']['para'] == '503'


def test_lancado_acima_do_fiscal_so_com_a_mesma_pessoa():
    c = conta('500', 'FORNECEDOR ALFA LTDA', FORN, [
        it('2026-07-01', 'C', '5000.00', 'NF 900 ALFA', num='35224', cp='837'), it('2026-09-02', 'C', '2300.00', 'NF 900 ALFA')])
    fiscal = [{'numero': '000900', 'parte_nome': 'FORNECEDOR ALFA LTDA', 'valor': '2300.00', 'data': '2026-09-02'}]
    p = SE.analisar(c, fiscal=fiscal)['pontos'][0]
    assert p['tipo'] == 'LANCADO_ACIMA_DO_FISCAL' and p['valor'] == '5000.00' and p['lancamentos'][0]['numero'] == '35224'
    outro = [{'numero': '900', 'parte_nome': 'OMEGA TRANSPORTES', 'valor': '10.00', 'data': '2026-09-02'}]
    assert SE.analisar(c, fiscal=outro)['pontos'] == []           # NF 900 de outra pessoa não vale para esta conta


def test_cliente_com_saldo_credor():
    c = conta('100', 'CLIENTE DELTA SA', CLI, [
        it('2026-05-05', 'D', '2000.00', 'NF 10 CLIENTE DELTA'), it('2026-05-20', 'C', '2000.00', 'RECEB. DELTA NF 10'),
        it('2026-06-03', 'C', '700.00', 'RECEB. DELTA NF 11')])
    a = SE.analisar(c)
    assert a['natureza'] == 'D' and a['contrario'] and tipos(a) == ['BAIXA_SEM_DOCUMENTO'] and a['pontos'][0]['valor'] == '700.00'


def test_redutora_e_resultado_nao_sao_contrarias():
    dep = conta('127', '(-) DEPRECIACOES DE MOVEIS', '1.2.4.08.002', [it('2026-01-31', 'C', '100.00', 'DEPRECIACAO')])
    desp = conta('900', 'ALUGUEIS', '4.2.1.01.001', [it('2026-01-31', 'C', '100.00', 'ESTORNO')])
    assert not SE.contrario(dep) and not SE.contrario(desp)


def test_numero_de_documento():
    assert SE.documentos('NF. N° 1073068 DE JBS') == ['1073068']
    assert SE.documentos('NF 001062068 JBS SA') == ['1062068']
    assert SE.documentos('PAGTO ALFA (NF 82 FILIAL)') == []
    assert SE.documentos('RECEB. FATURA 4471 E NFS-E 15') == ['4471', '15']


# ------------------------------------------------------------------ conferência do Razão

def test_duplicidade_sem_banco_e_com_banco():
    juros = conta('372', 'JUROS DE MORA', '4.2.5.01.001', [
        it('2026-09-04', 'D', '450.00', 'JUROS PAGTO BETA', num='46787', cp='1150'), it('2026-09-04', 'D', '450.00', 'JUROS PAGTO BETA', num='47559', cp='1150')])
    forn = conta('1150', 'BETA LOCACOES', FORN, [
        it('2026-09-04', 'C', '450.00', 'JUROS PAGTO BETA', num='46787', cp='372'), it('2026-09-04', 'C', '450.00', 'JUROS PAGTO BETA', num='47559', cp='372')])
    banco = conta('890', 'BANCO NORTE', '1.1.1.02.006', [
        it('2026-09-08', 'C', '95.00', 'ALUGUEL MAQUININHA', num='46649', cp='342'), it('2026-09-08', 'C', '95.00', 'ALUGUEL MAQUININHA', num='46650', cp='342')])
    d = CR.duplicidades([juros, forn, banco], bancos={'890'})
    assert len(d) == 2                                             # o par aparece nas duas contas, mas é contado uma vez
    assert [x['com_banco'] for x in d] == [False, True] and d[0]['numeros'] == ['46787', '47559']


def test_transitoria_e_pendencia():
    tr = conta('1279', 'TRANSFERENCIA ENTRE CONTAS', '1.1.1.09.001', [
        it('2026-10-02', 'D', '500.00', 'TRANSF'), it('2026-10-02', 'C', '500.00', 'TRANSF'), it('2026-10-09', 'D', '80.00', 'TRANSF')])
    pe = conta('909', 'PENDÊNCIAS', '1.1.9.01.001', [it('2026-10-20', 'D', '880.00', 'PIX A IDENTIFICAR'), it('2026-10-27', 'D', '1359.96', 'BOLETO A IDENTIFICAR')], ant='100.00')
    r = CR.conferir([tr, pe])
    t = r['transitorias'][0]
    assert not t['ok'] and t['saldo'] == '80.00' and t['dias_abertos'] == [{'data': '2026-10-09', 'diferenca': '80.00'}]
    p = r['pendencias'][0]
    assert p['saldo'] == '2339.96' and len(p['lancamentos']) == 2 and p['anterior_sem_detalhe'] == '100.00'
    assert r['resumo']['pendencias'] == 1 and r['resumo']['transitorias_abertas'] == 1


# ------------------------------------------------------------------ variações entre competências

def test_variacoes_do_balancete():
    def r(cod, cls, desc, saldo):
        return {'codigo': cod, 'classificacao': cls, 'descricao': desc, 'saldo_atual': saldo, 'analitica': 'SIM'}
    ant = [r('504', '1.1.2.01', 'CLIENTES', '278106.16'), r('500', '2.1.3.01', 'FORNECEDOR ALFA', '-900.00'), r('700', '1.1.3.01', 'ESTOQUE', '50.00'),
           r('127', '1.2.4.08', '(-) DEPRECIACOES', '-1000.00'), r('900', '4.1.1', 'DESPESA', '500.00')]
    atu = [r('504', '1.1.2.01', 'CLIENTES', '530581.33'), r('500', '2.1.3.01', 'FORNECEDOR ALFA', '4935.48'), r('701', '1.1.3.02', 'ADIANTAMENTO', '300.00'),
           r('127', '1.2.4.08', '(-) DEPRECIACOES', '-1100.00'), r('900', '4.1.1', 'DESPESA', '99999.00')]
    v = VB.comparar(atu, ant)
    assert [x['codigo'] for x in v['variacoes']] == ['504'] and v['variacoes'][0]['variacao'] == '252475.17'
    assert v['mudou_de_lado'][0]['codigo'] == '500' and v['mudou_de_lado'][0]['agora_contraria']
    assert [x['codigo'] for x in v['novas']] == ['701'] and [x['codigo'] for x in v['zeradas']] == ['700']
    assert v['totais'] == {'novas': 1, 'zeradas': 1, 'mudou_de_lado': 1, 'variacoes': 1}      # resultado (4.x) fica de fora
    assert 'pelo menos' in v['criterio']['texto']


# ------------------------------------------------------------------ visão da empresa (banco de dados fictício em memória)

def _base():
    import json
    import sqlite3
    db = sqlite3.connect(':memory:')
    db.execute('CREATE TABLE razao_v14_contas (company_id,conta,classificacao,nome,inicio,fim,sha256,filename,saldo_anterior,total_debito,total_credito,saldo_final,lancamentos_json,imported_at)')
    db.execute('CREATE TABLE analysis_v1 (id,company_id,kind,filename,result_json,created_at)')
    db.execute('CREATE TABLE plan_versions (id,company_id,hash,filename,created_at,count,scope)')
    db.execute('CREATE TABLE plan_accounts (version_id,company_id,code,class_code,description,analytical)')
    db.execute('CREATE TABLE bank_accounts (id,company_id,name,compe,branch,account_number,dominio_code,account_type,created_at)')
    db.execute('CREATE TABLE razao_v18_revisao (company_id,conta,revisor,em,saldo_aberto,itens_abertos,conciliacoes,nota)')
    db.execute("INSERT INTO plan_versions VALUES ('v','emp','h','plano.pdf','2026-01-01',0,'')")
    for code, cls, desc in [('', '2.1.3', 'FORNECEDORES'), ('', '1.1.2', 'CLIENTES'), ('500', FORN, 'FORNECEDOR ALFA LTDA'),
                            ('501', '2.1.3.01.002', 'FORNECEDOR BETA LTDA'), ('100', CLI, 'CLIENTE DELTA SA'), ('9', '1.1.1.02.001', 'BANCO NORTE')]:
        db.execute('INSERT INTO plan_accounts VALUES (?,?,?,?,?,?)', ('v', 'emp', code or cls, cls, desc, 1 if code else 0))
    db.execute("INSERT INTO bank_accounts VALUES ('b','emp','Banco Norte','001','1','123','9','corrente','')")
    contas = [
        conta('500', 'FORNECEDOR ALFA LTDA', FORN, [it('2026-09-10', 'C', '1000.00', 'NF 10 ALFA'), it('2026-10-05', 'D', '1000.00', 'PAGTO ALFA NF 10'),
                                                     it('2026-10-20', 'D', '300.00', 'PAGTO ALFA NF 99')]),
        conta('501', 'FORNECEDOR BETA LTDA', '2.1.3.01.002', [it('2026-10-02', 'C', '800.00', 'NF 20 BETA')]),
        conta('100', 'CLIENTE DELTA SA', CLI, [it('2026-10-03', 'D', '5000.00', 'NF 7 DELTA')]),
        conta('9', 'BANCO NORTE', '1.1.1.02.001', [it('2026-10-05', 'C', '1000.00', 'PAGTO ALFA NF 10'), it('2026-10-20', 'C', '300.00', 'PAGTO ALFA NF 99')], ant='2000.00')]
    for c in contas:
        db.execute('INSERT INTO razao_v14_contas VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)', ('emp', c['conta'], c['classificacao'], c['nome'], '01/01/2026', '31/10/2026',
                   'abc123abc123abc123', 'razao_ficticio.pdf', c['saldo_anterior'], '0', '0', c['saldo_final'], json.dumps(c['itens']), '2026-11-10T10:00:00'))
    def bal(fim, saldos):
        rows = [{'codigo': k, 'classificacao': cl, 'descricao': d, 'saldo_atual': v, 'analitica': 'SIM'} for k, cl, d, v in saldos]
        db.execute('INSERT INTO analysis_v1 VALUES (?,?,?,?,?,?)', (fim, 'emp', 'balancete', f'balancete_{fim}.pdf',
                   json.dumps({'metadata': {'start': '01/01/2026', 'end': fim}, 'rows': rows}), fim))
    bal('30/09/2026', [('500', FORN, 'FORNECEDOR ALFA LTDA', '-1000.00'), ('100', CLI, 'CLIENTE DELTA SA', '0'), ('9', '1.1.1.02.001', 'BANCO NORTE', '2000.00')])
    bal('31/10/2026', [('500', FORN, 'FORNECEDOR ALFA LTDA', '300.00'), ('501', '2.1.3.01.002', 'FORNECEDOR BETA LTDA', '-800.00'),
                       ('100', CLI, 'CLIENTE DELTA SA', '5200.00'), ('9', '1.1.1.02.001', 'BANCO NORTE', '700.00')])
    return db


def test_visao_da_empresa_lista_so_o_que_tem_ponto_de_atencao():
    import revisao_dados as RD
    db = _base()
    o = RD.montar(db, 'emp', '2026-10')
    por = {c['conta']: c for c in o['contas']}
    assert set(por) == {'500', '100'}                                # Beta e o banco conferem: não entram na fila
    assert por['500']['contrario'] and por['500']['grupo'] == 'fornecedores' and por['500']['principal'] == 'Baixa sem documento lançado'
    assert por['500']['status_saldo'] == 'ok' and por['500']['saldo_balancete'] == '300.00'
    assert por['100']['status_saldo'] == 'divergente' and por['100']['diferenca'] == '200.00' and por['100']['grupo'] == 'clientes'
    assert o['resumo']['texto'] == '0 de 2 contas com ponto de atenção revisadas'
    assert o['variacoes']['mudou_de_lado'][0]['codigo'] == '500' and [x['codigo'] for x in o['variacoes']['novas']] == ['100', '501']      # maior variação primeiro
    assert o['fontes']['balancete']['arquivo'] == 'balancete_31/10/2026.pdf' and o['fontes']['razao']['contas'] == 4


def test_sem_balancete_avisa_e_nao_inventa_diferenca():
    import revisao_dados as RD
    db = _base()
    db.execute("DELETE FROM analysis_v1 WHERE id='31/10/2026'")
    o = RD.montar(db, 'emp', '2026-10')
    c = next(x for x in o['contas'] if x['conta'] == '500')
    assert c['saldo_balancete'] is None and c['status_saldo'] == 'sem_balancete' and c['diferenca'] is None
    assert any('Nenhum Balancete' in a for a in o['avisos']) and o['variacoes'] is None


def test_revisao_existente_aparece_e_pede_nova_conferencia_se_nao_der_para_confirmar():
    import revisao_dados as RD
    db = _base()
    db.execute("INSERT INTO razao_v18_revisao VALUES ('emp','500','Ana','2026-11-11T09:00:00','300.00',1,0,'ok')")
    o = RD.montar(db, 'emp', '2026-10')
    rev = next(x for x in o['contas'] if x['conta'] == '500')['revisao']
    assert rev['revisor'] == 'Ana' and rev['mudou'] is not False      # sem o Conciliador carregado, não afirma "revisada"
    assert o['resumo']['revisadas'] == 0 and o['resumo']['revisar_de_novo'] == 1


def test_detalhe_da_conta_traz_evidencia_e_limitacoes():
    import revisao_dados as RD
    db = _base()
    a = RD.conta_detalhe(db, 'emp', '500', '2026-10')
    assert a['saldo_razao'] == '300.00' and a['saldo_balancete'] == '300.00' and a['contrario']
    assert a['pontos'][0]['tipo'] == 'BAIXA_SEM_DOCUMENTO' and a['pontos'][0]['lancamentos'][0]['historico'] == 'PAGTO ALFA NF 99'
    assert a['fontes']['razao']['arquivo'] == 'razao_ficticio.pdf'
    assert any('relatório fiscal' in l for l in a['limitacoes'])
    assert RD.conta_detalhe(db, 'emp', '999', '2026-10') is None       # conta sem Razão
    assert RD.conta_detalhe(db, 'outra_empresa', '500', '2026-10') is None   # Razão de uma empresa não aparece em outra


def test_competencia_anterior_usa_o_saldo_daquele_mes():
    import revisao_dados as RD
    db = _base()
    a = RD.conta_detalhe(db, 'emp', '500', '2026-09')
    assert a['saldo_razao'] == '-1000.00' and a['saldo_balancete'] == '-1000.00' and not a['contrario'] and a['pontos'] == []


# ------------------------------------------------------------------ v3.0.136: pendências anotadas, reimportação, dossiê

def _com_notas(db):
    db.execute('CREATE TABLE razao_v18_notas (company_id,conta,k,status,nota,em)')
    import json
    itens = json.loads(db.execute("SELECT lancamentos_json FROM razao_v14_contas WHERE company_id='emp' AND conta='500'").fetchone()[0])
    k99 = next(x['k'] for x in itens if 'NF 99' in x['historico'])
    db.execute("INSERT INTO razao_v18_notas VALUES ('emp','500',?,'cliente','pedir a NF 99','2026-11-01T10:00:00')", (k99,))
    db.execute("INSERT INTO razao_v18_notas VALUES ('emp','500','k-que-sumiu','ajuste','reclassificar','2026-10-20T10:00:00')")
    db.execute("INSERT INTO razao_v18_notas VALUES ('emp','100','k-x','justificado','ok, permanece','2026-11-02T10:00:00')")
    db.execute("INSERT INTO razao_v18_notas VALUES ('outra','500','k-y','cliente','de outra empresa','2026-11-02T10:00:00')")
    return k99


def test_pendencias_anotadas_com_idade_e_lancamento():
    import revisao_dados as RD
    db = _base()
    _com_notas(db)
    p = RD.pendencias_anotadas(db, 'emp', hoje='2026-11-14')
    assert [x['situacao'] for x in p['itens']] == ['cliente', 'ajuste', 'justificado']      # outra empresa não aparece
    c = p['itens'][0]
    assert c['com_quem'] == 'Cliente' and c['historico'] == 'PAGTO ALFA NF 99' and c['valor'] == '300.00' and c['dias_anotado'] == 13 and c['no_razao']
    assert not p['itens'][1]['no_razao'] and p['itens'][1]['historico'] == ''               # lançamento sumiu na reimportação
    assert p['resumo'] == {'abertas': 2, 'justificadas': 1, 'com_cliente': 1, 'fora_do_razao': 2, 'mais_antiga_dias': 25}


def test_reimportacao_depois_da_revisao_pede_revisar_de_novo():
    import revisao_dados as RD
    db = _base()
    db.execute("INSERT INTO razao_v18_revisao VALUES ('emp','500','Ana','2026-11-01T09:00:00','300.00',1,0,'ok')")
    o = RD.montar(db, 'emp', '2026-10')                         # Razão importado em 10/11, depois da revisão de 01/11
    rev = next(x for x in o['contas'] if x['conta'] == '500')['revisao']
    assert rev['mudou'] is True and 'importado de novo' in rev['motivo']


def test_dossie_excel_tem_as_abas_e_numeros_como_numero():
    import io
    from openpyxl import load_workbook
    import revisao_dados as RD
    import revisao_dossie as RX
    db = _base()
    _com_notas(db)
    visao, detalhes = RD.dossie(db, 'emp', '2026-10')
    visao['empresa'] = 'EMPRESA EXEMPLO LTDA'
    assert set(detalhes) == {'500', '100'}
    wb = load_workbook(io.BytesIO(RX.gerar(visao, detalhes, agora=__import__('datetime').datetime(2026, 11, 14, 11, 0))))
    assert wb.sheetnames == ['Resumo', 'Contas a revisar', 'Pontos de atenção', 'Lançamentos dos pontos', 'Repetidos', 'Transitórias',
                             'Contas de pendência', 'Bancos', 'O que mudou', 'Pendências anotadas', 'Limitações']
    assert wb['Resumo']['B2'].value == 'EMPRESA EXEMPLO LTDA' and wb['Resumo']['B3'].value == 'outubro de 2026'
    contas = {r[0]: r for r in wb['Contas a revisar'].iter_rows(min_row=2, values_only=True)}
    assert contas['500'][4] == 300.0 and contas['500'][6] == 'Sim' and contas['100'][5] == 200.0
    pontos = list(wb['Pontos de atenção'].iter_rows(min_row=2, values_only=True))
    assert any(p[0] == '500' and p[2] == 'Baixa sem documento lançado' and p[4] == 300.0 for p in pontos)
    lanc = list(wb['Lançamentos dos pontos'].iter_rows(min_row=2, values_only=True))
    assert any(l[5] == 'PAGTO ALFA NF 99' and l[7] == 300.0 for l in lanc)
    pend = list(wb['Pendências anotadas'].iter_rows(min_row=4, values_only=True))
    assert pend[0][0] == 'Aguardando o cliente' and pend[0][6] == 300.0
    assert RX.nome_arquivo('EMPRESA EXEMPLO LTDA', '2026-10') == 'Revisao_fechamento_EMPRESA_EXEMPLO_LTDA_2026-10.xlsx'


def test_dossie_sem_nada_importado_nao_quebra():
    import sqlite3
    import revisao_dados as RD
    visao, detalhes = RD.dossie(sqlite3.connect(':memory:'), 'emp', '')
    assert visao.get('vazio') and detalhes == {}
