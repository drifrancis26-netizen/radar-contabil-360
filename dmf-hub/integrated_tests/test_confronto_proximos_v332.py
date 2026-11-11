"""v3.0.32: sugestões do confronto extrato × financeiro para os erros comuns (data próxima, nome no histórico,
tarifa, sinal invertido, digitação) e os casos em que NADA deve ser sugerido (empate, sem prova)."""
import pytest

from hub_review_v107 import _build

B = lambda d, v, desc='', doc='': {'data': d, 'valor': v, 'descricao': desc, 'documento': doc}
F = lambda d, v, desc='', pessoa='', doc='': {'data': d, 'valor': v, 'descricao': desc, 'pessoa': pessoa, 'documento': doc}


def tipos(b, f):
    r = _build(b, f)
    return [x['tipo'] for x in r['residual']], r


@pytest.mark.parametrize('b,f,esperado', [
    ([B('2026-01-06', '-1500.00', 'PAG BOLETO')], [F('2026-01-05', '-1500.00', 'NF 10', 'FORNEC X')], 'DATA_PROXIMA'),
    ([B('2026-01-12', '-820.40', 'PAG BOLETO')], [F('2026-01-09', '-820.40', 'ENERGIA')], 'DATA_PROXIMA'),
    ([B('2026-01-14', '-450.00', 'PAG', '123456')], [F('2026-01-05', '-450.00', 'NF 5', 'F', '123456')], 'DATA_PROXIMA'),
    ([B('2026-01-05', '-300.00', 'PIX')], [F('2026-01-05', '300.00', 'REC', 'JOAO')], 'SINAL_INVERTIDO'),
    ([B('2026-01-05', '-1520.00', 'PIX')], [F('2026-01-05', '-1250.00', 'NF 22')], 'DIGITACAO'),
    ([B('2026-01-05', '-1580.00', 'PIX FORNECEDORA YARA')], [F('2026-01-05', '-1530.00', 'NF', 'FORNECEDORA YARA')], 'DIGITACAO'),
    ([B('2026-01-05', '996.50', 'TED RECEBIDA CLIENTE KAPPA')], [F('2026-01-05', '1000.00', 'RECEB', 'CLIENTE KAPPA')], 'DIFERENCA_TARIFA'),
])
def test_erro_comum_vira_sugestao(b, f, esperado):
    t, r = tipos(b, f)
    assert t == [esperado] and r['residual'][0]['status'] == 'SUGESTAO_REVISAR' and not r['strong']


@pytest.mark.parametrize('b,f', [
    ([B('2026-01-06', '-100.00')], [F('2026-01-05', '-100.00', 'X', 'A'), F('2026-01-07', '-100.00', 'Y', 'B')]),      # empate de datas
    ([B('2026-01-06', '-200.00'), B('2026-01-07', '-200.00')], [F('2026-01-05', '-200.00'), F('2026-01-08', '-200.00')]),
    ([B('2026-01-11', '-640.00', 'BOLETO')], [F('2026-01-05', '-640.00', 'NF 8', 'FORN')]),                            # 6 dias sem documento
    ([B('2026-01-05', '-485.00', 'DEBITO DIVERSO')], [F('2026-01-05', '-500.00', 'NF 3', 'FORNEC R')]),                 # diferença sem prova
    ([B('2026-01-05', '-1580.00', 'PIX DIVERSO')], [F('2026-01-05', '-1530.00', 'NF 9', 'FORNECEDORA YARA')]),          # 1 dígito sem nome
])
def test_sem_prova_ou_com_empate_nao_sugere(b, f):
    assert tipos(b, f)[0] == []


def test_nome_no_historico_desfaz_ambiguidade_e_sai_do_lote():
    b = [B('2026-01-05', '-250.00', 'PIX ENVIADO MARIA SILVA'), B('2026-01-05', '-250.00', 'PIX ENVIADO JOSE SOUZA')]
    f = [F('2026-01-05', '-250.00', 'ADIANT', 'JOSE SOUZA'), F('2026-01-05', '-250.00', 'ADIANT', 'MARIA SILVA')]
    t, r = tipos(b, f)
    assert t == ['NOME_NO_HISTORICO', 'NOME_NO_HISTORICO']
    assert {(x['bank_rows'][0], x['finance_rows'][0]) for x in r['residual']} == {(0, 1), (1, 0)}


def test_exato_vem_antes_e_sinal_invertido_nao_vincula():
    t, r = tipos([B('2026-01-05', '-300.00', 'PIX JOAO')], [F('2026-01-05', '-300.00', 'NF', 'JOAO'), F('2026-01-05', '300.00', 'REC', 'JOAO')])
    assert len(r['strong']) == 1 and t == []
    t, r = tipos([B('2026-01-05', '-300.00')], [F('2026-01-05', '300.00', 'REC', 'JOAO')])
    assert r['residual'][0]['vincula'] is False


def test_volume_rapido():
    import random, time
    random.seed(7)
    bb, ff = [], []
    for i in range(3000):
        v = f'{-random.randint(100, 900000) / 100:.2f}'; d = random.randint(1, 26)
        bb.append(B(f'2026-01-{d:02d}', v, 'PIX')); ff.append(F(f'2026-01-{d + random.choice([0, 0, 1, 2]):02d}', v, 'NF', f'F{i}'))
    t = time.time(); r = _build(bb, ff)
    assert time.time() - t < 5 and sum(1 for x in r['residual'] if x['tipo'] == 'DATA_PROXIMA') > 600
