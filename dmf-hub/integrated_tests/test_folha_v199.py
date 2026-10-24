"""v1.9.9 — relatório de líquidos da folha na Conciliação (opcional, excluível, só sugere)."""
from decimal import Decimal

import folha_v199 as F
from test_v109_motor import client, Q  # noqa: F401


def _csv(linhas, total=None):
    t = 'Código;Nome;CPF;Líquido\n' + ''.join(f'{i};{n};;{v}\n' for i, (n, v) in enumerate(linhas, 1))
    if total is not None:
        t += f';TOTAL;;{total}\n'
    return t.encode('utf-8')


def _up(t, h, raw, comp='2026-06', tipo='salario', nome='liquidos.csv'):
    return t.post('/api/v20/company/a/folha', headers=h, files={'file': (nome, raw, 'text/csv')}, data={'tipo': tipo, 'competencia': comp})


def test_leitura_csv_e_prova_do_total():
    linhas, total = F.ler_liquidos(_csv([('MARIA DA SILVA', '1.234,56'), ('JOSE SOUZA', '100,00')], '1.334,56'), 'x.csv')
    assert [l['valor'] for l in linhas] == [Decimal('1234.56'), Decimal('100.00')] and total == Decimal('1334.56')


def test_total_que_nao_bate_nao_grava(client):
    t, h = client
    r = _up(t, h, _csv([('MARIA DA SILVA', '10,00')], '11,00'))
    assert r.status_code == 422 and 'não bate' in r.json()['detail']['mensagem']
    assert t.get('/api/v20/company/a/folha').json()['relatorios'] == []


def test_csrf_formato_e_competencia(client):
    t, h = client
    assert t.post('/api/v20/company/a/folha', files={'file': ('l.csv', b'x', 'text/csv')}, data={'competencia': '2026-06'}).status_code in (401, 403)
    assert _up(t, h, b'x', nome='l.exe').status_code == 422
    assert _up(t, h, _csv([('A B', '1,00')]), comp='2026-13').status_code == 422
    assert t.post('/api/v20/company/a/folha/contas', headers=h, json={'contas': {'salario': '1; DROP'}}).status_code == 422


def test_lote_sugere_conta_da_folha_sem_aprovar_e_exclui(client):
    t, h = client
    # extrato de julho tem "Pix Enviado DESCONHECIDO" -77,00; folha de junho paga em julho, em lote
    r = _up(t, h, _csv([('MARIA DA SILVA', '40,00'), ('JOSE SOUZA', '37,00')], '77,00')).json()
    assert r['ok'] and r['funcionarios'] == 2 and r['prova'] == 'total'
    assert _up(t, h, _csv([('MARIA DA SILVA', '40,00'), ('JOSE SOUZA', '37,00')], '77,00')).status_code == 409
    j = t.get('/api/v11/company/a/motor/lancamentos?' + Q).json()
    s = next(x for x in j['items'] if 'DESCONHECIDO' in x['description'].upper())
    assert s['layer'] == 'FOLHA' and s['folha']['lote'] and s['lines'] == [] and 'Defina a conta' in s['reason']
    assert t.post('/api/v20/company/a/folha/contas', headers=h, json={'contas': {'salario': '880'}}).json()['ok']
    s = next(x for x in t.get('/api/v11/company/a/motor/lancamentos?' + Q).json()['items'] if 'DESCONHECIDO' in x['description'].upper())
    assert s['contra'] == '880' and s['lines'][0]['debit'] == '880' and s['decision']['status'] != 'APROVADO'
    fid = t.get('/api/v20/company/a/folha').json()['relatorios'][0]['id']
    assert t.post(f'/api/v20/company/a/folha/{fid}/excluir', headers=h).json()['ok']
    s = next(x for x in t.get('/api/v11/company/a/motor/lancamentos?' + Q).json()['items'] if 'DESCONHECIDO' in x['description'].upper())
    assert s['layer'] == 'PENDENTE'


def test_individual_por_valor_unico_e_fora_da_janela(client):
    t, h = client
    assert _up(t, h, _csv([('FULANO DESCONHECIDO DA SILVA', '77,00'), ('OUTRO NOME', '500,00')])).json()['prova'] == 'sem_total'
    s = next(x for x in t.get('/api/v11/company/a/motor/lancamentos?' + Q).json()['items'] if 'DESCONHECIDO' in x['description'].upper())
    assert s['layer'] == 'FOLHA' and not s['folha']['lote'] and s['folha']['funcionario'].startswith('FULANO')
    # folha de abril não vale para pagamento de julho
    fid = t.get('/api/v20/company/a/folha').json()['relatorios'][0]['id']
    t.post(f'/api/v20/company/a/folha/{fid}/excluir', headers=h)
    _up(t, h, _csv([('FULANO DESCONHECIDO', '77,00')]), comp='2026-04')
    s = next(x for x in t.get('/api/v11/company/a/motor/lancamentos?' + Q).json()['items'] if 'DESCONHECIDO' in x['description'].upper())
    assert s['layer'] == 'PENDENTE'


def test_leitura_pdf_no_formato_da_dominio(tmp_path):
    import pytest
    canvas = pytest.importorskip('reportlab.pdfgen.canvas')
    p = tmp_path / 'f.pdf'
    c = canvas.Canvas(str(p)); y = 800
    for t in ['EMPRESA FICTICIA LTDA   CNPJ: 11.222.333/0001-81', 'Relação de Líquidos - Competência: 06/2026',
              '12  ANA PAULA FERREIRA   123.456.789-09  001  1234  12345-6  2.345,67',
              '15  BRUNO DE SOUZA LIMA   987.654.321-00  341  0001  99887-1  1.890,00',
              'Total da Empresa:  2 empregados   4.235,67']:
        c.drawString(30, y, t); y -= 18
    c.save()
    linhas, total = F.ler_liquidos(p.read_bytes(), 'f.pdf')
    assert [l['nome'] for l in linhas] == ['ANA PAULA FERREIRA', 'BRUNO DE SOUZA LIMA'] and total == Decimal('4235.67')
    assert linhas[0]['cpf'] == '12345678909'
