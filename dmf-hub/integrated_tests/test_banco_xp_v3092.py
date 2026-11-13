"""v3.0.92: extrato PDF da Conta Digital XP (antes: 'arquivo corrompido (IndexError)') e caução contratual na NFS-e.
Dados fictícios."""
import io
from decimal import Decimal

import pytest

pytest.importorskip('reportlab')
from reportlab.pdfgen import canvas

LINHAS = [
    'Conta Digital XP | Extrato', 'Conta Digital Extrato',
    'EMPRESA FICTICIA LTDA Banco XP S.A | Agência: 0001 | Conta: 12345678',
    'Documento: 111.222.333-00 De: 01/10/2026 Até: 31/10/2026',
    'Saldo disponível no final do período filtrado: R$ 1.300,00',
    'Data Descrição Valor Saldo',
    '31/10/26 às 11:07:41 Pix enviado para Posto Ficticio Ltda -R$ 200,00 R$ 1.300,00',
    'Pix enviado para Rede Ficticia Comercio de Combustiveis e',
    '20/10/26 às 06:23:46 -R$ 500,00 R$ 1.500,00',
    'Lubrificantes Ltda',
    '13/10/26 às 18:33:51 Pix recebido de Cliente Ficticio Ltda R$ 1.000,00 R$ 2.000,00',
    'Extrato simples para conferência, sujeito a atualizações.',
    'Importante: Estas informações são confidencias.', 'Banco XP S.A Atendimento ao Cliente: 11 4003-3710',
]


def _pdf(linhas):
    buf = io.BytesIO(); c = canvas.Canvas(buf, pagesize=(842, 595)); c.setFont('Helvetica', 8)
    y = 570
    for t in linhas:
        c.drawString(30, y, t); y -= 14
    c.showPage(); c.save(); return buf.getvalue()


def test_extrato_xp_nome_em_duas_linhas_e_sinal_no_rs():
    import banco_xp_v3092 as XP
    r = XP.ler(_pdf(LINHAS))
    m, rows = r['metadata'], r['rows']
    assert (m['account'], m['branch'], m['company_detected']) == ('12345678', '0001', 'EMPRESA FICTICIA LTDA')
    assert [(x['data'], x['valor']) for x in rows] == [('2026-10-13', '1000,00'), ('2026-10-20', '-500,00'), ('2026-10-31', '-200,00')]
    assert rows[1]['descricao'] == 'Pix enviado para Rede Ficticia Comercio de Combustiveis e Lubrificantes Ltda'
    assert m['saldo_anterior']['valor'] == '1000,00' and m['saldo_final']['valor'] == '1300,00'
    assert not any('Importante' in x['descricao'] or 'Extrato simples' in x['descricao'] for x in rows)


def test_saldo_que_nao_fecha_bloqueia():
    import banco_xp_v3092 as XP
    ruim = [l.replace('R$ 1.500,00', 'R$ 1.501,00') for l in LINHAS]
    with pytest.raises(ValueError, match='não fecha'):
        XP.ler(_pdf(ruim))


def test_outro_pdf_nao_e_xp():
    import banco_xp_v3092 as XP
    assert XP.ler(_pdf(['Extrato qualquer', 'Data Historico Valor'])) is None


def test_menos_rs_sozinho_nao_derruba_e_erro_de_leitor_nao_e_arquivo_corrompido():
    from importador_universal import valor_texto
    assert valor_texto('-R$') is None and valor_texto('-') is None
    assert valor_texto('-R$ 1.234,56').v == Decimal('-1234.56')


def test_caucao_contratual_fica_no_fornecedor():
    from pathlib import Path
    raiz = Path(__file__).resolve().parents[1]
    x = (raiz / 'provisao_xml_v356.py').read_text(encoding='utf-8')
    assert "aj == 'caucao' and n.get('ajustavel') == 'falta'" in x and "'caucao'" in x.split('def rota_ajuste')[1]
    assert "caucao: 'a diferença é retenção contratual" in (raiz / 'assets' / 'provisao_mv.js').read_text(encoding='utf-8')
