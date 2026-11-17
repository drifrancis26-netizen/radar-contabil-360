"""v3.0.1: guia de impostos unificada — desmembrar o movimento do banco em várias contas (à mão ou pelo DARF /
Comprovante de Arrecadação). A contrapartida é sempre o banco e a soma tem de fechar com o banco ao centavo."""
from decimal import Decimal

import pytest

import darf_v301 as D
from darf_fixture import pdf, GUIA, COMPROVANTE
from test_v109_motor import client, Q  # noqa: F401

guardado = pytest.mark.skipif(not D.ATIVO, reason='importação de DARF guardada (desligada) por enquanto')

DEC = lambda t, h, item: t.post('/api/v11/company/a/motor/decision', headers=h,
                               json={'bank_upload_id': 'up', 'finance_source_id': 'fn', 'action': 'APROVAR', 'items': [item]})
ROW = 2   # "Pix Enviado DESCONHECIDO" -77,00 em 12/07/2026


def _mov(t):
    return next(x for x in t.get('/api/v11/company/a/motor/lancamentos?' + Q).json()['items'] if x['bank_row'] == ROW)


def _guia(**kw):
    base = dict(GUIA, cnpj='11.222.333/0001-81', venc='20/07/2026',
                itens=[('1082', 'CP SEGURADOS - CONTRIBUIÇÃO DOS SEGURADOS', 50.00, 0, 0), ('0561', 'IRRF - TRABALHO ASSALARIADO', 27.00, 0, 0)])
    base.update(kw)
    return pdf(base)


# ------------------------------------------------------------------ leitura

def test_le_guia_e_comprovante_com_prova_dos_totais():
    g, c = D.ler_pdf(pdf(GUIA, COMPROVANTE))
    assert (g['origem'], g['vencimento'], g['arrecadacao'], g['total']) == ('darf', '2026-04-20', '', '10000.00')
    assert [(i['codigo'], i['principal']) for i in g['itens']] == [('1082', '8000.00'), ('0561', '2000.00')]
    assert g['itens'][0]['denominacao'].endswith('SEGURADOS EMPREGADOS')        # denominação em 2 linhas
    assert (c['origem'], c['arrecadacao'], c['total']) == ('comprovante', '2026-03-23', '3534.30')
    assert (c['itens'][0]['multa'], c['itens'][0]['juros'], c['itens'][0]['total']) == ('60.00', '9.30', '3069.30')


def test_total_que_nao_fecha_bloqueia():
    with pytest.raises(ValueError, match='não fechou'):
        D.ler_pdf(pdf(dict(GUIA, total=10000.10)))
    import io
    from reportlab.pdfgen import canvas
    buf = io.BytesIO(); c = canvas.Canvas(buf); c.drawString(40, 700, 'Boleto qualquer 77,00'); c.save()
    with pytest.raises(ValueError, match='Composição'):
        D.ler_pdf(buf.getvalue())


def test_janela_de_datas():
    doc = {'id': 'x', 'total': '77.00', 'arrecadacao': '', 'vencimento': '2026-07-20'}
    assert D.candidatos([doc], '2026-07-12', 7700) and D.candidatos([doc], '2026-07-24', 7700)
    assert not D.candidatos([doc], '2026-07-26', 7700) and not D.candidatos([doc], '2026-07-12', 7701)
    comp = dict(doc, arrecadacao='2026-07-10')
    assert D.candidatos([comp], '2026-07-12', 7700) and not D.candidatos([comp], '2026-07-15', 7700)


# ------------------------------------------------------------------ desmembrar à mão

def test_desmembrar_a_mao_soma_tem_de_fechar(client):
    t, h = client
    r = DEC(t, h, {'bank_row': ROW, 'partes': [{'conta': '506', 'valor': '50.00'}, {'conta': '880', 'valor': '26.99'}]})
    assert r.status_code == 422 and 'somam 76.99' in r.json()['detail']
    assert DEC(t, h, {'bank_row': ROW, 'partes': [{'conta': '506', 'valor': '77.00'}]}).status_code == 422
    assert DEC(t, h, {'bank_row': ROW, 'partes': [{'conta': '12', 'valor': '50.00'}, {'conta': '880', 'valor': '27.00'}]}).status_code == 422   # sintética
    assert DEC(t, h, {'bank_row': ROW, 'partes': [{'conta': '506', 'valor': '-1.00'}, {'conta': '880', 'valor': '78.00'}]}).status_code == 422
    r = DEC(t, h, {'bank_row': ROW, 'partes': [{'conta': '506', 'valor': '50.00', 'historico': 'INSS 07/2026'},
                                             {'conta': '880', 'valor': '27.00', 'historico': 'IRRF 07/2026'}]})
    assert r.status_code == 200, r.text
    s = _mov(t)
    assert s['decision']['status'] == 'APROVADO' and 'alerta' not in s
    assert [(l['debit'], l['credit'], l['value'], l['history']) for l in s['lines']] == [
        ('506', '9', '50.00', 'INSS 07/2026'), ('880', '9', '27.00', 'IRRF 07/2026')]
    csv = t.get('/api/v11/company/a/motor/export?formato=csv&' + Q, headers=h).content.decode('utf-8-sig')
    assert csv.count('12/07/2026') == 2 and '50,00' in csv and '27,00' in csv
    txt = t.get('/api/v11/company/a/motor/export?' + Q, headers=h)
    assert txt.status_code in (200, 422)        # TXT da Domínio exige o código da empresa; o CSV já prova as 2 linhas


# ------------------------------------------------------------------ DARF importado

@guardado
def test_darf_sugere_desmembrado_e_aprova_sem_redigitar(client):
    t, h = client
    r = t.post('/api/v20/company/a/darf', headers=h, files={'file': ('darf.pdf', _guia(), 'application/pdf')})
    assert r.status_code == 200, r.text
    assert r.json()['novos'] == 1 and r.json()['sem_conta'] == ['0561', '1082']
    assert t.post('/api/v20/company/a/darf', headers=h, files={'file': ('darf.pdf', _guia(), 'application/pdf')}).json()['repetidos'] == 1
    s = _mov(t)
    assert s['layer'] == 'DARF' and s['lines'] == [] and 'Defina a conta' in s['reason'] and s['darf']['faltam'] == ['código 1082', 'código 0561']
    assert t.post('/api/v20/company/a/darf/contas', headers=h, json={'contas': {'1082': '506', '0561': '880'}}).json()['ok']
    s = _mov(t)
    assert s['layer'] == 'DARF' and s['status'] == 'SUGERIDO' and s['decision']['status'] != 'APROVADO'
    assert [(p['conta'], p['valor']) for p in s['partes']] == [('506', '50.00'), ('880', '27.00')]
    assert DEC(t, h, {'bank_row': ROW}).status_code == 200            # aprova a sugestão como veio
    s = _mov(t)
    assert [(l['debit'], l['credit'], l['value']) for l in s['lines']] == [('506', '9', '50.00'), ('880', '9', '27.00')]
    lst = t.get('/api/v20/company/a/darf').json()
    assert lst['contas'] == {'1082': '506', '0561': '880'} and [c['codigo'] for c in lst['codigos']] == ['0561', '1082']


@guardado
def test_darf_trocar_por_uma_conta_so_e_excluir(client):
    t, h = client
    t.post('/api/v20/company/a/darf', headers=h, files={'file': ('darf.pdf', _guia(), 'application/pdf')})
    t.post('/api/v20/company/a/darf/contas', headers=h, json={'contas': {'1082': '506', '0561': '880'}})
    assert DEC(t, h, {'bank_row': ROW, 'contra': '2237'}).status_code == 200      # operador escolheu outra conta: uma linha
    assert [(l['debit'], Decimal(l['value'])) for l in _mov(t)['lines']] == [('2237', Decimal('77'))]
    did = t.get('/api/v20/company/a/darf').json()['documentos'][0]['id']
    assert t.post(f'/api/v20/company/a/darf/{did}/excluir', headers=h).json()['ok']
    assert t.get('/api/v20/company/a/darf').json()['documentos'] == []


@guardado
def test_darf_fora_da_data_de_outra_empresa_e_contas_invalidas(client):
    t, h = client
    t.post('/api/v20/company/a/darf', headers=h, files={'file': ('d.pdf', _guia(venc='30/09/2026'), 'application/pdf')})
    assert _mov(t)['layer'] != 'DARF'
    r = t.post('/api/v20/company/a/darf', headers=h, files={'file': ('d.pdf', _guia(cnpj='99.888.777/0001-66', numero='07.18.26093.1111111-1'), 'application/pdf')})
    assert r.status_code == 409 and 'outra empresa' in r.json()['detail']
    assert t.post('/api/v20/company/a/darf/contas', headers=h, json={'contas': {'1082': '12'}}).status_code == 422
    assert t.post('/api/v20/company/a/darf/contas', headers=h, json={'contas': {'ABC': '506'}}).status_code == 422
    assert t.post('/api/v20/company/a/darf', files={'file': ('d.pdf', _guia(), 'application/pdf')}).status_code in (401, 403)


def test_multa_e_juros_vao_para_as_contas_proprias():
    d = {'numero': '07182609398765432', 'composicao': [
        {'codigo': '1138', 'principal': '60.00', 'multa': '10.00', 'juros': '7.00', 'total': '77.00'}]}
    partes, faltam = D.partes_do_doc(d, {'1138': '506'})
    assert faltam == ['multa', 'juros']
    partes, faltam = D.partes_do_doc(d, {'1138': '506', D.MULTA: '880', D.JUROS: '880'})
    assert not faltam and [(p['conta'], p['valor']) for p in partes] == [('506', '60.00'), ('880', '17.00')]
    assert sum(Decimal(p['valor']) for p in partes) == Decimal('77.00')


def test_darf_guardado_nao_aparece(client):
    t, h = client
    if D.ATIVO:
        pytest.skip('ligado')
    assert t.get('/api/v20/company/a/darf').status_code == 404
