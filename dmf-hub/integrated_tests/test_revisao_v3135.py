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
