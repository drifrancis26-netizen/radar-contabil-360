"""v3.0.163 — Plano de Contas (ou outro relatório) enviado em "Notas da Domínio": a mensagem diz o que é e onde entra,
e não vira pedido de adaptação de layout. PDF sintético, dados fictícios."""
import io

import pytest

import hub_motor_v109 as M
import layouts_fila_v374 as LF


def _pdf(linhas):
    pytest.importorskip('reportlab')
    from reportlab.pdfgen import canvas
    b = io.BytesIO(); c = canvas.Canvas(b)
    y = 800
    for l in linhas:
        c.drawString(40, y, l); y -= 16
    c.save()
    return b.getvalue()


def test_plano_de_contas_no_lugar_das_notas():
    raw = _pdf(['Empresa: EMPRESA EXEMPLO LTDA Folha: 0001', 'C.N.P.J.: 11.222.333/0001-81', 'PLANO DE CONTAS',
                'Código T Classificação Nome Grau', '1 S 1 ATIVO 1', '5 1.1.1.01.001 CAIXA GERAL 5'])
    with pytest.raises(ValueError):
        M._parse_fiscal_cache(raw)
    msg = M._outro_relatorio(raw, 'Contas.pdf')
    assert 'Plano de Contas' in msg and 'Base da empresa › Plano de contas' in msg and 'Nada foi gravado' in msg
    assert LF.eh_layout(422, msg) is False                   # não abre pedido de adaptação


def test_acompanhamento_desconhecido_continua_virando_pedido():
    raw = _pdf(['RELATORIO QUALQUER', 'sem titulo conhecido'])
    assert M._outro_relatorio(raw, 'x.pdf') == ''
    assert LF.eh_layout(422, 'Documento não reconhecido como Acompanhamento de Entradas/Saídas/Serviços da Domínio') is True


def test_tela_mostra_como_emitir():
    from pathlib import Path
    js = (Path(M.__file__).parent / 'assets' / 'conciliar.js').read_text(encoding='utf-8')
    assert 'Como emitir no sistema contábil' in js and 'Total Geral no fim' in js and 'Agrupado por fornecedor ou cliente' in js
