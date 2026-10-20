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


# --- regras adicionadas para os relatórios fiscais da Domínio ---------------

def _nota(numero, valor, data='2026-07-10', sentido='emitida', parte='CLIENTE ALFA', **kw):
    return dict({'numero': numero, 'valor': valor, 'data_emissao': data, 'sentido': sentido,
                 'parte_nome': parte, 'chave': ''}, **kw)


def test_numero_curto_nao_e_substring():
    # Nota 9 não pode ser "provada" por um documento 12019 (substring).
    lanc = [{'id': 'L', 'data': '2026-07-12', 'valor': '500,00', 'documento': '12019',
             'pessoa': 'CLIENTE ALFA'}]
    sug = M.sugerir_vinculos([_nota('9', '500.00')], lanc)
    assert all(s['vinculo'] != 'DOCUMENTO_E_VALOR' for s in sug)


def test_numero_inteiro_no_texto_da_descricao():
    lanc = [{'id': 'L', 'data': '2026-07-12', 'valor': '500,00', 'documento': '',
             'descricao': 'MERCADORIA REF NF 12043/12056, CARREGAMENTO 1', 'pessoa': 'CLIENTE ALFA'}]
    sug = M.sugerir_vinculos([_nota('12056', '500.00')], lanc)
    assert sug and sug[0]['vinculo'] == 'DOCUMENTO_E_VALOR'


def test_so_valor_descartado_se_cita_outra_nota():
    lanc = [{'id': 'L', 'data': '2026-07-12', 'valor': '22000,00', 'documento': '12009',
             'pessoa': 'CLIENTE ALFA'}]
    assert M.sugerir_vinculos([_nota('12013', '22000.00')], lanc) == []


def test_so_valor_descartado_se_outra_parte():
    lanc = [{'id': 'L', 'data': '2026-07-12', 'valor': '3000,00', 'documento': '',
             'pessoa': 'FABRICIO BRITO PEREIRA'}]
    nota = _nota('7277', '3000.00', sentido='recebida', parte='AUTO POSTO BRASILIA')
    assert M.sugerir_vinculos([nota], [dict(lanc[0], valor='-3000,00')]) == []


def test_pagamento_liquido_de_retencoes():
    nota = _nota('480', '61714.13', sentido='recebida', parte='ABEL TESTE',
                 valor_liquido='60708.19')
    lanc = [{'id': 'L', 'data': '2026-07-12', 'valor': '-60708,19', 'documento': '480',
             'pessoa': 'ABEL TESTE'}]
    sug = M.sugerir_vinculos([nota], lanc)
    assert sug and sug[0]['valor_casado'] == 'LIQUIDO_DE_RETENCOES'
    assert sug[0]['vinculo'] == 'DOCUMENTO_E_VALOR'


def test_antes_dias_aceita_pagamento_pouco_anterior():
    lanc = [{'id': 'L', 'data': '2026-07-05', 'valor': '500,00', 'documento': '12345',
             'pessoa': 'CLIENTE ALFA'}]
    nota = _nota('12345', '500.00', data='2026-07-10')
    assert M.sugerir_vinculos([nota], lanc) == []
    assert len(M.sugerir_vinculos([nota], lanc, antes_dias=10)) == 1


def test_documento_citado_com_valor_diferente_vira_divergencia():
    lanc = [{'id': 'L', 'data': '2026-07-12', 'valor': '67260,00', 'documento': '12010',
             'pessoa': 'CLIENTE ALFA'}]
    r = M.cruzar([_nota('12010', '47260.00')], lanc)
    assert r['vinculos'] == []
    assert len(r['divergentes']) == 1
    d = r['divergentes'][0]
    assert d['status'] == 'DOCUMENTO_VALOR_DIVERGENTE'
    assert d['diferenca'] == '20000.00' and d['parte_confere'] is True
    assert r['resumo']['notas_sem_lancamento'] == 0   # já está na lista de divergência


def test_divergencia_de_fornecedor_exige_mesmo_nome():
    # Número de nota repete entre fornecedores: nome diferente não gera divergência.
    lanc = [{'id': 'L', 'data': '2026-07-12', 'valor': '-900,00', 'documento': '5400',
             'pessoa': 'OUTRO SUPRIMENTOS SA'}]
    nota = _nota('5400', '1000.00', sentido='recebida', parte='FORNECEDOR REAL')
    assert M.cruzar([nota], lanc)['divergentes'] == []


def test_nota_zerada_ignorada_e_transferencia_fora():
    nota = _nota('12307', '0.00', zerada=True)
    assert M.sugerir_vinculos([nota], []) == []
    rows = [{'referencia': 'A', 'data': '2026-07-01', 'valor': '-100,00',
             'categoria_operacional': 'TRANSFERENCIA'},
            {'referencia': 'B', 'data': '2026-07-01', 'valor': '-50,00',
             'categoria_operacional': 'OUTRA', 'pessoa': 'X'}]
    assert [l['id'] for l in M.lancamentos_do_financeiro(rows)] == ['B']
