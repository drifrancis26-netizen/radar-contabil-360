"""Cruzamento Nota Fiscal x Financeiro (Camada 3 SIEG) — sugestões.

Confirma as regras decididas: vínculo forte por valor+documento, data da nota
como referência fraca (pagamento >= emissão, janela ampla), sentido compatível
(emitida->recebimento, recebida->pagamento), cada lançamento usado no máximo
uma vez, e nada aprovado automaticamente.
"""
import sieg_nf_match as M


NOTAS = [
    {'modelo': 'NFe', 'chave': '35260712345678000190550010000010011000010011',
     'numero': '1001', 'valor': '15000.00', 'data_emissao': '2026-07-01', 'sentido': 'emitida'},
    {'modelo': 'NFe', 'chave': '', 'numero': '2002', 'valor': '8674.71',
     'data_emissao': '2026-07-05', 'sentido': 'recebida'},
    {'modelo': 'NFSe', 'chave': '', 'numero': '3003', 'valor': '3200.00',
     'data_emissao': '2026-06-20', 'sentido': 'emitida'},
]


def test_vinculo_forte_por_documento():
    lanc = [{'id': 'L1', 'data': '2026-07-31', 'valor': '15000,00', 'documento': 'NF1001'}]
    sug = M.sugerir_vinculos([NOTAS[0]], lanc)
    assert len(sug) == 1
    assert sug[0]['vinculo'] == 'DOCUMENTO_E_VALOR'
    assert sug[0]['status'] == 'VINCULO_SUGERIDO'


def test_vinculo_fraco_por_valor_e_sentido():
    # Nota recebida casa com um pagamento (negativo) sem documento em comum.
    lanc = [{'id': 'L2', 'data': '2026-07-28', 'valor': '-8674,71', 'documento': 'PGTO'}]
    sug = M.sugerir_vinculos([NOTAS[1]], lanc)
    assert len(sug) == 1
    assert sug[0]['vinculo'] == 'VALOR_E_SENTIDO'


def test_sentido_incompativel_nao_casa():
    # Nota emitida (espera recebimento +) não pode casar com um pagamento (-).
    lanc = [{'id': 'L', 'data': '2026-07-31', 'valor': '-15000,00', 'documento': 'NF1001'}]
    assert M.sugerir_vinculos([NOTAS[0]], lanc) == []


def test_pagamento_antes_da_emissao_nao_casa():
    # Um "pagamento" anterior à emissão da nota não é dela.
    lanc = [{'id': 'L4', 'data': '2026-06-15', 'valor': '3200,00', 'documento': 'X'}]
    assert M.sugerir_vinculos([NOTAS[2]], lanc) == []


def test_janela_ampla_aceita_prazo_longo():
    # NFS-e emitida em 20/06 recebida em 10/07 (~20 dias) deve casar.
    lanc = [{'id': 'L3', 'data': '2026-07-10', 'valor': '3200,00', 'documento': 'REC3003'}]
    sug = M.sugerir_vinculos([NOTAS[2]], lanc)
    assert len(sug) == 1 and sug[0]['vinculo'] == 'DOCUMENTO_E_VALOR'


def test_fora_da_janela_nao_casa():
    # 200 dias depois está fora da janela padrão (120).
    lanc = [{'id': 'L', 'data': '2027-01-20', 'valor': '3200,00', 'documento': 'REC3003'}]
    assert M.sugerir_vinculos([NOTAS[2]], lanc) == []


def test_cada_lancamento_so_uma_vez():
    # Duas notas de mesmo valor, um único lançamento: só uma sugestão.
    notas = [dict(NOTAS[0]), dict(NOTAS[0], numero='1002')]
    lanc = [{'id': 'L1', 'data': '2026-07-31', 'valor': '15000,00', 'documento': 'NF1001'}]
    sug = M.sugerir_vinculos(notas, lanc)
    ids = [s['lancamento_id'] for s in sug]
    assert len(ids) == len(set(ids))


def test_conjunto_completo():
    lanc = [
        {'id': 'L1', 'data': '2026-07-31', 'valor': '15000,00', 'documento': 'NF1001'},
        {'id': 'L2', 'data': '2026-07-28', 'valor': '-8674,71', 'documento': 'PGTO'},
        {'id': 'L3', 'data': '2026-07-10', 'valor': '3200,00', 'documento': 'REC3003'},
    ]
    sug = M.sugerir_vinculos(NOTAS, lanc)
    assert len(sug) == 3
    assert all(s['status'] == 'VINCULO_SUGERIDO' for s in sug)
