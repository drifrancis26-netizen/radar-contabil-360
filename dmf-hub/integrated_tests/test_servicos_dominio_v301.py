"""v3.0.1: Acompanhamento de Serviços da Domínio — prestados (clientes) e tomados (fornecedores), milhar com espaço
ou com ponto. PDFs fictícios gerados no próprio teste, nas posições de coluna do relatório real."""
import io
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

import fiscal_dominio as F

W, H = A4


def _v(valor: str, sep: str) -> str:
    return valor.replace('.', sep)


# (lançamento, data, nota, cód.parte, nome, AC, UF, valor, base, alíq, imposto, retenções[(tipo, base, aliq, valor)])
NOTAS = [
    [('4', '30/09/2026', '20261', '503', 'ALFA LOCACAO LTDA', '9000', 'BA', '15.024,45', '0,00', '0,00', '0,00', [('IRRF', '0,00', '0,00', '0,00'), ('ISS Ret', '15.024,45', '3,00', '450,73')]),
     ('15', '25/09/2026', '13', '503', 'ALFA LOCACAO LTDA', '9000', 'BA', '16.329,98', '16.329,98', '3,00', '489,90', [])],
    [('7', '01/09/2026', '1', '1', 'Clientes Diversos', '9000', 'BA', '1.236.155,00', '0,00', '0,00', '0,00', [])],
    [('14', '21/09/2026', '10', '354', 'BETA EQUIPAMENTOS LTDA', '9000', 'BA', '0,00', '0,00', '0,00', '0,00', []),   # zerada, nome colado no AC
     ('20', '25/09/2026', '18', '354', 'BETA EQUIPAMENTOS LTDA', '9000', 'BA', '951,40', '951,40', '3,00', '28,54', [])],
]


def servicos(sep=' ', parte='Cliente', notas=NOTAS, total_geral=None, total_bloco=None, brancos=()):
    buf = io.BytesIO(); c = canvas.Canvas(buf, pagesize=A4)
    y = lambda top: H - top - 6
    c.setFont('Helvetica', 5)
    c.drawString(0, y(2), 'EMPRESA EXEMPLO LTDA'); c.drawString(501.7, y(2), 'Página: 0001')
    c.drawString(0, y(10), 'CNPJ: 96.701.123/0001-29'); c.drawString(501.7, y(10), 'Emissão: 26/10/2026')
    c.drawString(0, y(27), 'Período: 01/09/2026 até 30/09/2026')
    c.drawString(232.9, y(46), 'ACOMPANHAMENTO DE SERVIÇOS')
    for x, t in ((4, 'Código'), (43.4, 'Data'), (108.5, 'Nota'), (125.3, 'Série'), (158.2, 'Espécie'), (184.2, 'Código' + parte),
                 (282.7, 'AC.UF'), (307.2, 'Valor'), (324.1, 'ContábilTipo'), (386.2, 'Base'), (401.9, 'Cálculo'), (427.3, 'Alíq.'),
                 (467.2, 'Valor'), (502.9, 'Isentas'), (547.4, 'Outras')):
        c.drawString(x, y(63.5), t)
    top = 72.5
    geral = Decimal('0')

    def valores(top, vals, rotulo):
        for x, v in zip((348.4, 423.1, 440.2, 482.5, 524.8, 567.1), vals):
            if v is not None:
                c.drawRightString(x, y(top), v)
        c.drawString(350.5, y(top), rotulo)

    for bloco in notas:
        soma = Decimal('0')
        for (lan, data, nota, cod, nome, ac, uf, valor, base, aliq, imp, extras) in bloco:
            c.drawString(0, y(top), '1')                       # ruído de margem do relatório
            c.drawRightString(24.2, y(top), lan); c.drawRightString(57.2, y(top), data)
            c.drawRightString(122.5, y(top), nota); c.drawRightString(180.2, y(top), '39')
            c.drawString(196.1, y(top), cod + nome)            # código colado no nome, como a Domínio imprime
            if nome.startswith('BETA'):
                c.drawString(196.1 + c.stringWidth(cod + nome, 'Helvetica', 5), y(top), ac + uf)   # "LTDA9000BA"
            else:
                c.drawString(282.7, y(top), ac + uf)
            isentas = valor if base == '0,00' and valor != '0,00' else '0,00'
            if lan in brancos:     # nota sem imposto: Tipo, Base, Alíq. e Valor do imposto em branco
                valores(top, [_v(valor, sep), None, None, None, _v(isentas, sep), '0,00'], '')
            else:
                valores(top, [_v(valor, sep), _v(base, sep), aliq, _v(imp, sep), _v(isentas, sep), '0,00'], 'ISS')
            top += 8.8
            for t, b, a, v in extras:
                valores(top, [None, _v(b, sep), a, _v(v, sep), '0,00', '0,00'], t); top += 8.8
            soma += Decimal(valor.replace('.', '').replace(',', '.'))
        c.drawString(0, y(top), 'Total ' + parte); top += 8.8
        impresso = total_bloco or f'{soma:,.2f}'.replace(',', 'X').replace('.', ',').replace('X', '.')
        valores(top, [_v(impresso, sep), '0,00', None, '0,00', '0,00', '0,00'], 'ISS'); top += 12
        geral += soma
    c.drawString(0, y(top), '1Total Geral'); top += 8.8
    tg = total_geral or f'{geral:,.2f}'.replace(',', 'X').replace('.', ',').replace('X', '.')
    valores(top, [_v(tg, sep), '0,00', None, '0,00', '0,00', '0,00'], 'ISS'); top += 8.8
    valores(top, [None, '0,00', None, '0,00', '0,00', '0,00'], 'IRRF')
    c.drawString(0, 20, 'Sistema licenciado para ESCRITORIO EXEMPLO')
    c.save()
    return buf.getvalue()


@pytest.mark.parametrize('sep', [' ', '.'], ids=['milhar-espaco', 'milhar-ponto'])
@pytest.mark.parametrize('parte,tipo,relatorio', [('Cliente', 'saidas', 'servicos_prestados'), ('Fornecedor', 'entradas', 'servicos_tomados')])
def test_le_as_duas_versoes_nos_dois_formatos(sep, parte, tipo, relatorio):
    r = F.parse_fiscal_dominio(servicos(sep, parte))
    m = r['metadata']
    assert r['tipo'] == tipo and m['relatorio'] == relatorio
    assert m['count'] == 5 and m['blocos_conferidos'] == 3 and m['zeradas'] == 1
    assert Decimal(m['total_geral']) == Decimal(m['soma_notas']) == Decimal('1268460.83')
    n = {x['lancamento_dominio']: x for x in r['notas']}
    assert n['4']['valor'] == '15024.45' and n['4']['retencoes'] == '450.73' and n['4']['valor_liquido'] == '14573.72'
    assert (n['4']['parte_codigo'], n['4']['parte_nome'], n['4']['acumulador'], n['4']['uf']) == ('503', 'ALFA LOCACAO LTDA', '9000', 'BA')
    assert n['7']['valor'] == '1236155.00' and n['7']['parte_nome'] == 'Clientes Diversos'
    assert (n['14']['parte_nome'], n['14']['acumulador'], n['14']['uf']) == ('BETA EQUIPAMENTOS LTDA', '9000', 'BA')
    assert n['15']['data'] == '2026-09-25' and n['15']['numero'] == '13' and n['15']['especie'] == '39'


@pytest.mark.parametrize('sep', [' ', '.'], ids=['milhar-espaco', 'milhar-ponto'])
def test_nota_sem_imposto_com_colunas_em_branco(sep):
    """Erro relatado: "p1 lançamento 40: faltou valores". Nota sem ISS sai com Base/Alíq./Valor em branco; cada
    valor vai para a sua coluna pela posição e a coluna vazia vale zero."""
    r = F.parse_fiscal_dominio(servicos(sep, brancos=('7', '15')))
    n = {x['lancamento_dominio']: x for x in r['notas']}
    assert r['metadata']['count'] == 5 and Decimal(r['metadata']['soma_notas']) == Decimal('1268460.83')
    assert n['7']['valor'] == '1236155.00' and n['7']['impostos'] == []
    assert n['15']['valor'] == '16329.98' and n['15']['impostos'] == []


def test_nota_longa_e_nome_por_cima_do_valor():
    """Relatado (RSM): nº de nota de 15 dígitos começava antes da coluna e saía cortado; nome longo impresso por
    cima do AC/UF e do Valor contábil ("PBAARTICIPACOES2 .L0T9D0A,00") deixava a linha sem valores. Lido campo a campo."""
    notas = [[('39', '22/05/2026', '202600000000003', '3', 'SGE SERVICOS EM SAUDE, GESTAO   PARTICIPACOES LTDA', '9000', 'BA',
               '2.090,00', '2.090,00', '3,00', '62,70', []),
              ('40', '22/05/2026', '2026000000004', '4', 'RSM SAUDE, PARTICIPACOES   SERVICOS LTDA', '9000', 'BA',
               '1.045,00', '1.045,00', '3,00', '31,35', [])]]
    r = F.parse_fiscal_dominio(servicos('.', notas=notas))
    n = {x['lancamento_dominio']: x for x in r['notas']}
    assert n['39']['numero'] == '202600000000003' and n['40']['numero'] == '2026000000004'
    assert n['39']['valor'] == '2090.00' and n['39']['parte_nome'].endswith('PARTICIPACOES LTDA')
    assert (n['39']['parte_codigo'], n['39']['acumulador'], n['39']['uf']) == ('3', '9000', 'BA')
    assert n['39']['impostos'][0] == {'tipo': 'ISS', 'base': '2090.00', 'aliquota': '3.00', 'valor': '62.70'}


def test_total_geral_diferente_bloqueia():
    with pytest.raises(ValueError, match='não fecha com o Total Geral'):
        F.parse_fiscal_dominio(servicos(' ', total_geral='1.268.461,83'))


def test_total_do_bloco_diferente_bloqueia():
    with pytest.raises(ValueError, match='bloco encerrado'):
        F.parse_fiscal_dominio(servicos('.', notas=NOTAS[:1], total_bloco='31.354,53', total_geral='31.354,43'))


def test_entradas_e_saidas_continuam_iguais():
    """O leitor de serviços só entra quando o cabeçalho é de serviços; o de Entradas/Saídas não muda."""
    with pytest.raises(ValueError, match='Entradas/Saídas/Serviços'):
        F.parse_paginas([F._Retrato([], [], 'EMPRESA X Página: 1\nCNPJ: 96.701.123/0001-29\nRELATÓRIO QUALQUER')])


def test_importa_pelo_passo_notas_da_dominio(tmp_path, monkeypatch):
    import hub_api, hub_setup
    monkeypatch.setattr(hub_api, 'STORE', tmp_path / 'd'); monkeypatch.setattr(hub_api, 'DB', tmp_path / 'd' / 'arquivos.db')
    monkeypatch.setattr(hub_setup, 'STORE', hub_api.STORE)
    from server import app
    c = TestClient(app, base_url='http://127.0.0.1:8501')
    h = {'x-dmf-csrf': c.get('/api/bootstrap').json()['csrf']}
    cid = 'company_96701123000129'
    assert c.post('/api/v3/company', json={'company_id': cid, 'cnpj': '96701123000129', 'name': 'EMPRESA EXEMPLO LTDA'}, headers=h).status_code == 200
    plano = 'Código;Classificação;Descrição;Tipo\n1;1;ATIVO;Sintética\n5;1.1.1.02.001;BANCO;Analítica\n'
    assert c.post(f'/api/v3/company/{cid}/plan/save', files={'file': ('p.csv', plano.encode())}, data={'confirm_all': 'true'}, headers=h).status_code == 200
    raw = servicos('.', 'Cliente')
    i = c.post(f'/api/v11/company/{cid}/motor/fiscal/inspect', files={'file': ('Servicos.pdf', raw)}, headers=h)
    assert i.status_code == 200, i.text
    assert i.json()['tipo'] == 'saidas' and i.json()['metadata']['relatorio'] == 'servicos_prestados'
    s = c.post(f'/api/v11/company/{cid}/motor/fiscal/save', files={'file': ('Servicos.pdf', raw)}, data={'confirmed_hash': i.json()['sha256']}, headers=h)
    assert s.status_code == 200 and s.json()['count'] == 5, s.text
    fiscal = c.get(f'/api/v11/company/{cid}/motor/config').json()['fiscal']
    assert fiscal[0]['relatorio'] == 'servicos_prestados' and fiscal[0]['count'] == 5
