"""v1.9.7 — leitor de layouts (receita aplicada localmente, provada pelo saldo) e Pergunte à Vera.
PDFs sintéticos (reportlab); a IA é um transporte falso."""
import io
import json

import pytest

import ia_nucleo as IA
import layouts_v197 as L
import pergunte_v197 as P
from test_v109_motor import client as _client, Q  # noqa: F401


@pytest.fixture
def client(_client, tmp_path, monkeypatch):
    monkeypatch.setattr(IA, 'PASTA', tmp_path / 'ia')
    monkeypatch.delenv('DMF_IA_CHAVE', raising=False)
    monkeypatch.setattr(IA, '_transporte', None)
    return _client


def _pdf(linhas):
    pytest.importorskip('reportlab')
    from reportlab.pdfgen import canvas
    buf = io.BytesIO(); c = canvas.Canvas(buf, pagesize=(595, 842)); c.setFont('Helvetica', 9)
    y = 800
    for t in linhas:
        c.drawString(40, y, t); y -= 14
    c.showPage(); c.save()
    return buf.getvalue()


BANCO_X = ['BANCO EXEMPLO S.A. - EXTRATO DE CONTA', 'Agencia 0001 Conta 12345-6', 'Periodo: 01/08/2026 a 31/08/2026',
           'DATA HISTORICO VALOR SALDO', '31/07/2026 SALDO ANTERIOR 1.000,00',
           '03/08/2026 PIX RECEBIDO ALFA 500,00 1.500,00', '05/08/2026 TARIFA PACOTE 10,00- 1.490,00',
           '05/08/2026 PAGAMENTO BOLETO BETO 290,00- 1.200,00', 'SALDO FINAL 1.200,00']
RECEITA = {'id': 'banco-exemplo', 'nome': 'Banco Exemplo (PDF)', 'tipo': 'bank', 'banco': 'BANCO EXEMPLO', 'compe': '999',
           'assinatura': ['BANCO EXEMPLO S.A. - EXTRATO DE CONTA', 'DATA HISTORICO VALOR SALDO'],
           'linha': r'^(?P<data>\d{2}/\d{2}/\d{4})\s+(?P<descricao>.+?)\s+(?P<valor>[\d.]+,\d{2}-?)\s+(?P<saldo>-?[\d.]+,\d{2})$',
           'formato_data': 'dd/mm/aaaa', 'valor': 'sufixo', 'ordem': 'crescente', 'ignorar': [r'SALDO ANTERIOR', r'^SALDO FINAL'],
           'descricao_extra': 'nenhuma', 'saldo_inicial': r'SALDO ANTERIOR (?P<valor>[\d.]+,\d{2})', 'saldo_final': r'SALDO FINAL (?P<valor>[\d.]+,\d{2})',
           'periodo': r'Periodo: (?P<ini>\d{2}/\d{2}/\d{4}) a (?P<fim>\d{2}/\d{2}/\d{4})', 'conta': r'Agencia (?P<agencia>\d+) Conta (?P<conta>[\d-]+)'}


def test_receita_le_e_prova_pelo_saldo():
    r = L.aplicar(RECEITA, _pdf(BANCO_X))
    assert [x['valor'] for x in r['rows']] == ['500,00', '-10,00', '-290,00']
    m = r['metadata']
    assert m['prova'] == 'saldo_por_linha' and m['account'] == '12345-6' and m['branch'] == '0001' and m['saldo_final']['valor'] == '1200,00'


def test_receita_que_nao_fecha_e_bloqueada():
    errado = [l.replace('1.490,00', '1.491,00') for l in BANCO_X]
    with pytest.raises(ValueError, match='não fecha'):
        L.aplicar(RECEITA, _pdf(errado))


def test_btg_ordem_decrescente_e_historico_nas_linhas_vizinhas():
    linhas = ['Conta corrente - PJ PDF gerado em: 03/09/2026', 'Período do extrato: 01/08/2026 - 31/08/2026', 'Data lançamento Descrição do lançamento Entradas / Saídas (R$) Saldo (R$)',
              '31/08/2026 Saldo de fechamento 150,00', 'Pix recebido de EMPRESA ALFA', '20/08/2026 100,00 150,00', 'Banco 341 | CNPJ 11.222.333/0001-81',
              '10/08/2026 Tarifa liquidação boleto -1,90 50,00', '01/08/2026 Saldo de abertura 51,90']
    rec = next(r for r in L.EMBUTIDAS if r['id'] == 'btg-conta-corrente-pj')
    r = L.aplicar(rec, _pdf(linhas))
    assert [(x['data'], x['valor']) for x in r['rows']] == [('2026-08-10', '-1,90'), ('2026-08-20', '100,00')]
    assert r['rows'][1]['descricao'].startswith('Pix recebido de EMPRESA ALFA') and r['rows'][1]['favorecido'] == 'EMPRESA ALFA Banco 341 | CNPJ 11.222.333/0001-81'.split(' Banco')[0]


def test_ia_propoe_corrige_uma_vez_e_layout_aprovado_vira_leitor(client, monkeypatch):
    t, h = client
    assert t.post('/api/v19/ia/config', headers=h, json={'provedor': 'anthropic', 'chave': 'sk-ant-teste-0123456789abcdef'}).status_code == 200
    assert t.post('/api/v19/company/a/ia', headers=h, json={'ativo': True}).status_code == 200
    respostas = [json.dumps({**RECEITA, 'linha': r'^(?P<data>\d{2}/\d{2}/\d{4})\s+(?P<descricao>.+?)\s+(?P<valor>[\d.]+,\d{2})\s+(?P<saldo>[\d.]+,\d{2})$', 'valor': 'sinal'}),
                 json.dumps(RECEITA)]
    pedidos = []
    monkeypatch.setattr(IA, '_transporte', lambda s, u, c: (pedidos.append(u) or respostas[len(pedidos) - 1], {}))
    raw = _pdf(BANCO_X)
    r = t.post('/api/v19/company/a/agentes/layout/propor', headers=h, files={'file': ('x.pdf', raw)}, data={'tipo': 'bank'}).json()
    assert r['ok'] and r['leitura']['movimentos'] == 3 and r['leitura']['prova'] == 'saldo_por_linha'
    assert len(pedidos) == 2 and 'falhou' in pedidos[1]               # a 1ª receita (sinal errado) não fechou
    assert t.post('/api/v19/agentes/layout/salvar', headers=h, json={'receita': r['receita']}).json()['salvo']
    from hub_imports import identify_document, process
    assert identify_document(raw, 'x.pdf')['kind'] == 'bank'
    assert process(raw, 'x.pdf', 'bank')['metadata']['adapter'] == 'layout:banco-exemplo'
    assert any(l['id'] == 'banco-exemplo' for l in t.get('/api/v19/layouts').json()['layouts'])


def test_interpretador_sem_ia():
    meses = ['2026-08', '2026-07']
    a = P.interpretar('Quanto pagamos de frete em agosto?', meses)[0]
    assert a['ferramenta'] == 'lancamentos' and a['args']['tema'] == 'frete e transporte' and a['args']['mes'] == '2026-08' and a['args']['sentido'] == 'saida'
    assert P.interpretar('quais contas não fecham com o banco?', meses)[0]['ferramenta'] == 'contas'
    a = P.interpretar('maiores fornecedores de julho', meses)[0]['args']
    assert (a['mes'], a['sentido'], a['agrupar']) == ('2026-07', 'saida', 'pessoa')
    assert P.interpretar('notas do fornecedor Baruminas', meses)[0]['args']['pessoa'] == 'baruminas'
    assert P.interpretar('como está a liquidez?', meses)[0]['ferramenta'] == 'indicadores'
    assert P.interpretar('4.725,00', meses)[0] == {'ferramenta': 'buscar', 'args': {'q': '4.725,00'}}


def test_pergunte_responde_com_os_dados_da_empresa(client):
    t, h = client
    from hub_api import _db
    with _db() as db:
        for tab, i in (('uploads', 'up'), ('v08_sources', 'fn')):
            db.execute(f'UPDATE {tab} SET metadata_json=? WHERE id=?', (json.dumps({'bank_id': 'bk', 'start': '2026-07-01', 'end': '2026-07-31'}), i))
    j = t.get('/api/v19/company/a/agentes/perguntar', params={'q': 'quanto pagamos de tarifa?'}).json()
    assert j['ia'] is False and j['resultados'][0]['quantidade'] == 1 and '2,96' in j['resposta']
