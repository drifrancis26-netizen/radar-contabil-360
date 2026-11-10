"""v3.0.71: varredura da leitura — arquivo de outro tipo, contas a pagar rápido, PDF imagem, OFX, zips."""
import io
import re
import time
import zipfile

import pytest
from reportlab.pdfgen import canvas

import hub_imports as H
import lote_zip_v369 as LZ
from ensinar_v202 import classificar
from test_contas_pagar_zip_v365 import contas_pagar, por_vencimento_fev
from test_extratos_v369 import bb, bnb


def _z(itens):
    b = io.BytesIO()
    with zipfile.ZipFile(b, 'w') as z:
        for n, d in itens:
            z.writestr(n, d)
    return b.getvalue()


@pytest.mark.parametrize('arq,pedido,detectado,onde', [
    (bb, 'finance', 'bank', 'quadro "Extrato"'), (bnb, 'finance', 'bank', 'quadro "Extrato"'),
    (contas_pagar, 'bank', 'finance', 'quadro "Financeiro"')])
def test_arquivo_de_outro_tipo_diz_o_que_e_e_onde_vai(arq, pedido, detectado, onde):
    with pytest.raises(H.TipoErrado) as e:
        H._process_sem_cache(arq(), 'x.pdf', pedido)
    i = classificar(e.value)
    assert (i['codigo'], i['detectado'], i['pedido'], i['pode_ensinar']) == ('tipo_errado', detectado, pedido, False)
    assert onde in i['mensagem'] and not re.search(r'\b(bank|finance)\b', i['mensagem'])


def test_ofx_no_quadro_do_financeiro_e_valor_com_milhar():
    ofx = (b'OFXHEADER:100\n<OFX><BANKACCTFROM><BANKID>341<ACCTID>12345</BANKACCTFROM><BANKTRANLIST>'
           b'<STMTTRN><TRNTYPE>DEBIT<DTPOSTED>20260805<TRNAMT>-1.234,56<FITID>1<MEMO>PIX</STMTTRN></BANKTRANLIST></OFX>')
    assert H._process_sem_cache(ofx, 'x.ofx', 'bank')['rows'][0]['valor'] == '-1234,56'
    with pytest.raises(H.TipoErrado):
        H._process_sem_cache(ofx, 'x.ofx', 'finance')
    with pytest.raises(ValueError, match='valor fora do padrão'):
        H._process_sem_cache(ofx.replace(b'-1.234,56', b'12,3,4'), 'x.ofx', 'bank')


def test_contas_a_pagar_reconhecido_pela_primeira_pagina_rapida(monkeypatch):
    lento = []
    orig = H._pdf_text
    monkeypatch.setattr(H, '_pdf_text', lambda raw, primeiras=None: lento.append(primeiras) or orig(raw, primeiras))
    r = H.parse_finance_pdf(por_vencimento_fev(), 'fev.pdf')
    assert r['metadata']['source'] == 'CONTAS_A_PAGAR_PLANO_ANALITICO' and len(r['rows']) == 2
    assert lento == []                         # nem o cabeçalho passou pelo pdfplumber (só volta a ele se a prova não fechar)


def test_pdf_imagem_nao_oferece_ensinar():
    b = io.BytesIO(); c = canvas.Canvas(b); c.rect(50, 500, 300, 100, fill=1); c.showPage(); c.save()
    with pytest.raises(Exception) as e:
        H._process_sem_cache(b.getvalue(), 'foto.pdf', 'bank')
    i = classificar(e.value)
    assert i['codigo'] == 'ocr' and not i['pode_ensinar'] and 'OFX' in i['mensagem']


def test_zips_dentro_de_zip_vazio_e_de_extratos_no_financeiro():
    d = LZ.desempacotar(_z([('fora.pdf', bb()), ('mes.zip', _z([('dentro.pdf', bnb())]))]))
    assert sorted(a['nome'] for a in d['arquivos']) == ['dentro.pdf', 'fora.pdf']
    for kind in ('bank', 'finance'):
        with pytest.raises(ValueError, match='Importar arquivos do mês'):
            H._process_sem_cache(_z([('leia.txt', b'oi')]), 'x.zip', kind)
    with pytest.raises(ValueError, match='não é de contas a pagar'):
        H._process_sem_cache(_z([('a.pdf', bb()), ('b.pdf', bnb())]), 'x.zip', 'finance')


def test_folha_por_centro_de_custo_aponta_para_a_controladoria():
    from test_controladoria_v370 import folha
    i = H.identify_document(folha(), 'folha.pdf')
    assert i['kind'] == 'folha_cc'
    with pytest.raises(H.TipoErrado, match='Controladoria › Fontes'):
        H._process_sem_cache(folha(), 'folha.pdf', 'bank')
