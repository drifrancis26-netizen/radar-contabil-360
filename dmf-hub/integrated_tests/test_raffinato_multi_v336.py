"""v3.0.36: Conta Financeira Raffinato com várias contas (uma seção por banco), cada uma provada sozinha."""
import io
import pytest
from reportlab.pdfgen import canvas
import imports_correcao_v3016 as R

E, S, SA = 380, 450, 520     # x das colunas Entrada / Saída / Saldo


def _pdf(secoes, quebra_resumo=False):
    buf = io.BytesIO(); c = canvas.Canvas(buf, pagesize=(600, 842)); c.setFont('Helvetica', 7)
    y = 800
    def ln(*cols):
        nonlocal y
        for x, t in cols:
            c.drawString(x, y, t)
        y -= 12
    ln((20, 'RAFFINATO')); ln((20, 'EXTRATO CONTA FINANCEIRA - ANALÍTICO')); ln((20, 'RESTAURANTE TESTE LTDA'))
    ln((20, 'CNPJ: 11.222.333/0001-81')); ln((20, 'A partir de 01/01/2026 até 31/01/2026'))
    for k, (banco, saldo, movs, resumo) in enumerate(secoes):
        ln((20, f'{banco} Saldo Anterior (R$) {saldo}'))
        if k == 0:
            ln((20, 'Nº'), (30, 'Lancto.'), (70, 'Dt.'), (85, 'Emissão'), (130, 'Dt.'), (145, 'Lancto'), (220, 'Observação'),
               (E, 'Entrada'), (E + 30, '(R$)'), (S, 'Saída'), (S + 25, '(R$)'), (SA, 'Saldo'), (SA + 25, 'Acumulado'))
        for n, data, obs, ent, sai, sal in movs:
            ln((20, n), (70, data), (130, data), (220, obs), *([(E, ent)] if ent else []), *([(S, sai)] if sai else []), (SA, sal))
        if not quebra_resumo or k:
            for rot, v in zip(('Total de Entrada do Período', 'Total de Saída do Período', 'Saldo do Período', 'Saldo Acumulado'), resumo):
                ln((20, f'{rot}: R$ {v}'))
    c.save(); return buf.getvalue()


SECOES = [('Bradesco', '100,00', [('1', '05/01/2026', 'Venda', '50,00', '', '150,00'),
                                  ('2', '06/01/2026', 'Transferido p Safra', '', '30,00', '120,00')],
           ('50,00', '30,00', '20,00', '120,00')),
          ('Safra', '10,00', [('3', '06/01/2026', 'Recebido por transferência', '30,00', '', '40,00')],
           ('30,00', '0,00', '30,00', '40,00'))]


def test_duas_contas_viram_partes():
    r = R.raffinato(_pdf(SECOES))
    m = r['metadata']
    assert m['multi_contas'] and [p['secao'] for p in m['partes']] == ['Bradesco', 'Safra']
    b, s = m['partes']
    assert (b['saldo_inicial'], b['saldo_final'], b['linhas'], b['transferencias']) == ('100,00', '120,00', 2, 1)
    assert (s['saldo_inicial'], s['saldo_final'], s['entradas']) == ('10,00', '40,00', '30,00')
    pb = r['partes'][b['parte']]
    assert [x['valor'] for x in pb['rows']] == ['50,00', '-30,00']
    assert pb['metadata']['saldo_anterior_impresso'] == '100,00' and pb['metadata']['chave_secao'] == 'BRADESCO'


def test_uma_conta_mantem_saida_antiga():
    r = R.raffinato(_pdf(SECOES[:1]))
    assert 'multi_contas' not in r['metadata'] and r['metadata']['account_printed'] == 'Bradesco'
    assert r['metadata']['saldo_final_impresso'] == '120,00' and len(r['rows']) == 2


def test_secao_sem_resumo_bloqueia():
    with pytest.raises(ValueError, match='sem o resumo'):
        R.raffinato(_pdf(SECOES, quebra_resumo=True))


def test_resumo_errado_de_uma_conta_bloqueia():
    ruim = [SECOES[0], ('Safra', '10,00', SECOES[1][2], ('31,00', '0,00', '31,00', '40,00'))]
    with pytest.raises(ValueError, match='conta Safra'):
        R.raffinato(_pdf(ruim))


def test_continuacao_da_observacao_com_valor_v350():
    """Conta Cofre: 'Quebra de caixa no valor de R$ -0,02' na linha de baixo da Observação não é movimento."""
    sec = [('Conta Cofre', '100,00', [('1', '05/01/2026', 'Fechamento de caixa', '50,00', '', '150,00'),
                                      ('', '', 'Quebra de caixa R$ -0,02', '', '', '')],
            ('50,00', '0,00', '50,00', '150,00'))]
    r = R.raffinato(_pdf(sec))
    assert len(r['rows']) == 1 and 'Quebra de caixa' in r['rows'][0]['observacao_grupo']


def test_valor_na_coluna_de_saldo_continua_bloqueando_v350():
    sec = [('Conta Cofre', '100,00', [('1', '05/01/2026', 'Fechamento', '50,00', '', '150,00'), ('', '', 'texto', '', '', '9,99')],
            ('50,00', '0,00', '50,00', '150,00'))]
    with pytest.raises(ValueError):
        R.raffinato(_pdf(sec))


def test_caixa_fisico_usa_data_de_emissao_v351():
    import imports_correcao_v3016 as M
    assert M._caixa_fisico('Conta Cofre') and M._caixa_fisico('CAIXA FÍSICO') and not M._caixa_fisico('CEF - CAIXA ECONOMICA FEDERAL')
    sec = [('Conta Cofre', '100,00', [('1', '28/02/2026', 'Fechamento', '50,00', '', '150,00')], ('50,00', '0,00', '50,00', '150,00'))]
    pdf = _pdf(sec)
    r = R.raffinato(pdf)
    assert r['metadata']['data_usada'] == 'emissao'
