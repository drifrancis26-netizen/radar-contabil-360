"""Agrupamento N:1 SUGERIDO no confronto banco × financeiro (hub_crosscheck_v104).

Um movimento bancário pode corresponder à soma exata de vários títulos do
financeiro na mesma data (ex.: um Pix quita vários títulos). A função
_suggest_groups oferece esses agrupamentos como SUGESTÃO para revisão humana —
nunca aprova, baixa ou remove dos pendentes.

Testa a função isolada (ela não depende de FastAPI nem de banco de dados),
com dados sintéticos — os PDFs reais do cliente não são versionados.
"""
import hub_crosscheck_v104 as cc


def _mov(row, date, amount, desc=''):
    return {'row': row, 'date': date, 'amount': amount, 'description': desc}


def _tit(row, date, amount, origin=''):
    return {'row': row, 'date': date, 'amount': amount, 'description': '', 'origin': origin}


def test_detecta_agrupamento_2_titulos_soma_exata():
    # Um Pix de -300,00 = dois títulos de -100,00 e -200,00 na mesma data.
    bank = [_mov(0, '2026-07-10', '-300.00', 'PIX FORNECEDOR')]
    fin = [_tit(1, '2026-07-10', '-100.00', 'T1'), _tit(2, '2026-07-10', '-200.00', 'T2')]
    g = cc._suggest_groups(bank, fin, fin)
    assert len(g) == 1
    assert g[0]['status'] == 'AGRUPAMENTO_SUGERIDO'
    assert g[0]['group_size'] == 2
    assert sorted(g[0]['finance_rows']) == [1, 2]


def test_nao_agrupa_sinais_opostos():
    # Movimento negativo não pode ser soma de títulos positivos.
    bank = [_mov(0, '2026-07-10', '-300.00')]
    fin = [_tit(1, '2026-07-10', '100.00'), _tit(2, '2026-07-10', '200.00')]
    assert cc._suggest_groups(bank, fin, fin) == []


def test_respeita_janela_de_data():
    # Títulos fora da janela padrão (+/-1 dia) não agrupam.
    bank = [_mov(0, '2026-07-10', '-300.00')]
    fin = [_tit(1, '2026-07-05', '-100.00'), _tit(2, '2026-07-15', '-200.00')]
    assert cc._suggest_groups(bank, fin, fin) == []


def test_nao_reutiliza_titulo_entre_agrupamentos():
    # Dois movimentos; os títulos disponíveis só fecham um deles de forma única.
    bank = [_mov(0, '2026-07-10', '-300.00'), _mov(3, '2026-07-10', '-999.00')]
    fin = [_tit(1, '2026-07-10', '-100.00'), _tit(2, '2026-07-10', '-200.00')]
    g = cc._suggest_groups(bank, fin, fin)
    usados = [r for x in g for r in x['finance_rows']]
    assert len(usados) == len(set(usados)), 'um título não pode entrar em dois agrupamentos sugeridos'


def test_soma_que_nao_fecha_nao_sugere():
    bank = [_mov(0, '2026-07-10', '-350.00')]
    fin = [_tit(1, '2026-07-10', '-100.00'), _tit(2, '2026-07-10', '-200.00')]
    assert cc._suggest_groups(bank, fin, fin) == []


def test_bucket_grande_demais_e_ignorado():
    # Mais de 18 candidatos na janela: busca abortada por segurança (sem explosão).
    bank = [_mov(0, '2026-07-10', '-1900.00')]
    fin = [_tit(i, '2026-07-10', '-100.00', f'T{i}') for i in range(1, 25)]
    assert cc._suggest_groups(bank, fin, fin) == []
