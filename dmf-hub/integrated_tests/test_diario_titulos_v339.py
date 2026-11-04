"""v3.0.39: Diário de Títulos (Raffinato) — leitura provada e complemento do histórico pelo Nº do título."""
import io
import pytest
from reportlab.pdfgen import canvas
import classifier_v109 as C
import diario_titulos_v339 as DT

X = {'numero': 30, 'pessoa': 78, 'emissao': 192, 'status': 240, 'observacao': 275, 'prev': 404, 'venc': 457, 'baixa': 510,
     'comp': 565, 'valor': 625, 'multa': 694, 'desconto': 742, 'pago': 781}
HDR = [(30, 'Nº'), (78, 'Pessoa'), (192, 'Emissão'), (240, 'Status'), (275, 'Observação'), (405, 'Prev.'), (429, 'Pgto'),
       (458, 'Venc.'), (508, 'Data'), (530, 'Baixa'), (564, 'Comp.'), (618, 'Valor'), (643, '(R$)'), (666, 'Multa/Juro'),
       (718, 'Desconto'), (770, 'Pago'), (794, '(R$)')]


def _pdf(dias, total_geral, cnpj='11.222.333/0001-81'):
    buf = io.BytesIO(); c = canvas.Canvas(buf, pagesize=(842, 595)); c.setFont('Helvetica', 6)
    y = [570]
    def ln(cols):
        for x, t in cols:
            c.drawString(x, y[0], t)
        y[0] -= 11
    for t in ('Empresa: Rancho', 'RESTAURANTE TESTE LTDA', f'CNPJ: {cnpj}', 'Relatório Diário de Títulos',
              'Pagos a partir de 01/01/2026 até 31/01/2026', 'Pagar'):
        ln([(20, t)])
    for titulos, baixas in dias:
        ln(HDR)
        for t in titulos:
            ln([(X[k], v) for k, v in t.items() if v])
        ln([(20, f'Total do Dia: Títulos: {baixas} Em Aberto: 0,00 Multa/Juro: 0,00 Descontos: 0,00 Baixas: {baixas}')])
    ln([(20, f'Total Geral: Títulos: {total_geral} Em Aberto: 0,00 Multa/Juro: 0,00 Descontos: 0,00 Baixas: {total_geral}')])
    c.save(); return buf.getvalue()


def _t(num, pessoa, obs, valor, pago=None):
    return {'numero': num, 'pessoa': pessoa, 'emissao': '05/01/2026', 'status': 'Pago', 'observacao': obs, 'prev': '06/01/2026',
            'venc': '06/01/2026', 'baixa': '06/01/2026', 'comp': '12/2025', 'valor': valor, 'multa': '0,00', 'desconto': '0,00',
            'pago': valor if pago is None else pago}


DIAS = [([_t('306561-1', 'RANCHO DO CUPIM LAURO DE FREITAS', 'FOLHA SALARIAL', '75.449,04'),
          _t('398737-1', 'RANCHO DO CUPIM LAURO DE FREITAS', 'RESCISÃO-JOSÉ', '1.633,17', pago='')], '77.082,21')]


def test_le_com_colunas_sobrepostas_e_prova_totais():
    lido = DT.ler(_pdf(DIAS, '77.082,21'))
    a, b = lido['titulos']
    assert (a['numero'], a['pessoa'], a['emissao'], a['observacao']) == ('306561-1', 'RANCHO DO CUPIM LAURO DE FREITAS', '2026-01-05', 'FOLHA SALARIAL')
    assert str(b['pago']) == '1633.17' and lido['avisos']      # Pago em branco: valor + multa - desconto, com aviso
    assert lido['cnpj'] == '11.222.333/0001-81' and lido['inicio'] == '2026-01-01'


def test_total_do_dia_divergente_bloqueia():
    with pytest.raises(ValueError, match='não fecha'):
        DT.ler(_pdf([(DIAS[0][0], '77.082,20')], '77.082,20'))


def test_total_geral_divergente_bloqueia():
    with pytest.raises(ValueError, match='Total Geral'):
        DT.ler(_pdf(DIAS, '77.082,22'))


def test_complemento_no_historico_e_no_agrupamento():
    idx = {t['numero']: t for t in DT.ler(_pdf(DIAS, '77.082,21'))['titulos']}
    fin = [{'data': '2026-01-09', 'valor': '-1633,17', 'descricao': 'RANCHO DO CUPIM LAURO DE FREITAS',
            'favorecido': 'RANCHO DO CUPIM LAURO DE FREITAS', 'documento': '398737-1'}]
    assert DT.complementar(fin, idx) == 1 and fin[0]['complemento'] == 'RESCISÃO-JOSÉ'
    movs = [{'data': '2026-01-09', 'valor': '-1633,17', 'descricao': 'Pix Qr Code Dinamico Des: Cef Matriz 09/01'}]
    s = C.classificar(movs, '550', {0: [0]}, fin, {}, (), None, None,
                      empresa={'name': 'RESTAURANTE RANCHO DO CUPIM LAURO LTDA', 'cnpj': '36442779000142'})[0]
    assert s['history'].startswith('RESCISÃO-JOSÉ COMP 12/2025') and s['fin_description'] == 'RESCISÃO-JOSÉ'


def test_identifica_como_complemento():
    import hub_imports as HI
    assert HI.identify_document(_pdf(DIAS, '77.082,21'), 'diario.pdf')['kind'] == 'diario_titulos'


from test_v109_motor import client  # noqa: E402,F401


def test_rota_guarda_e_recusa_outro_cnpj(client):
    t, h = client
    raw = _pdf(DIAS, '77.082,21')
    r = t.post('/api/v339/company/a/diario-titulos', files={'file': ('d.pdf', raw)}, headers=h)
    assert r.status_code == 200 and r.json()['titulos'] == 2 and r.json()['com_observacao'] == 2
    assert t.get('/api/v339/company/a/diario-titulos').json()['arquivos'][0]['titulos'] == 2
    outro = _pdf(DIAS, '77.082,21', cnpj='99.888.777/0001-66')
    assert t.post('/api/v339/company/a/diario-titulos', files={'file': ('d.pdf', outro)}, headers=h).status_code in (409, 422)
