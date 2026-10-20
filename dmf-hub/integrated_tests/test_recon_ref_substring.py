"""Regressão: a referência do título não pode casar por substring dentro de
outro número (ex.: '123' dentro de '9912345' numa descrição de Pix).

Antes da correção, enrich() usava `ref in b['description']`, o que gerava
candidato de pagamento parcial falso. A correspondência deve ser por token
inteiro (ou igualdade de document_ref), nunca substring arbitrário.
"""
from reconciliation_v08 import suggest
from reconciliation_v1 import enrich


def _cenario_substring():
    # Título financeiro de -1000,00 com referência "123".
    # Movimento bancário de -400,00 cuja descrição contém "9912345" (NÃO é o título 123).
    bank = [{'company_id': 'c', 'id': 'b1', 'account_id': 'a', 'date': '2026-10-15',
             'amount': '-400.00', 'description': 'PIX ENVIADO AUT 9912345 FULANO', 'document_ref': ''}]
    finance = [{'company_id': 'c', 'id': 'f1', 'payment_date': '2026-10-15',
                'amount': '-1000.00', 'document_ref': '123', 'description': ''}]
    suggestions = suggest(bank, finance)
    enrich(suggestions, bank, finance)
    return suggestions


def test_referencia_nao_casa_por_substring():
    suggestions = _cenario_substring()
    # "123" está contido em "9912345", mas não é o título: não pode virar candidato parcial.
    assert suggestions[0]['partial_candidates'] == [], (
        'Referência casou por substring dentro de outro número (falso positivo)')


def test_referencia_token_inteiro_ainda_casa():
    # Garante que a correção não quebra o caso legítimo: o número do título
    # aparece como token separado na descrição bancária.
    bank = [{'company_id': 'c', 'id': 'b1', 'account_id': 'a', 'date': '2026-10-15',
             'amount': '-400.00', 'description': 'PAGAMENTO TITULO 123 FORNECEDOR', 'document_ref': ''}]
    finance = [{'company_id': 'c', 'id': 'f1', 'payment_date': '2026-10-15',
                'amount': '-1000.00', 'document_ref': '123', 'description': ''}]
    suggestions = suggest(bank, finance)
    enrich(suggestions, bank, finance)
    assert len(suggestions[0]['partial_candidates']) == 1, (
        'Referência legítima como token inteiro deixou de ser reconhecida')


def test_igualdade_document_ref_ainda_casa():
    # Caso em que o banco traz document_ref explícito igual ao do título.
    bank = [{'company_id': 'c', 'id': 'b1', 'account_id': 'a', 'date': '2026-10-15',
             'amount': '-400.00', 'description': 'PAGAMENTO', 'document_ref': '123'}]
    finance = [{'company_id': 'c', 'id': 'f1', 'payment_date': '2026-10-15',
                'amount': '-1000.00', 'document_ref': '123', 'description': ''}]
    suggestions = suggest(bank, finance)
    enrich(suggestions, bank, finance)
    assert len(suggestions[0]['partial_candidates']) == 1
