"""v3.0.95: titular do extrato que não confere vira aviso + confirmação; conta/agência/banco diferentes e CNPJ de outra
empresa cadastrada continuam bloqueando. Dados fictícios."""
import sqlite3

import pytest

from bank_adapters import validate_identity, TitularNaoConfere

BANCO = ('Banco Aurora', '', '', '12345-6')


def test_titular_diferente_e_confirmavel_mas_conta_diferente_nao():
    meta = {'bank': 'OFX', 'account': '12345-6', 'company_detected': 'OUTRO NOME QUALQUER LTDA'}
    with pytest.raises(TitularNaoConfere):
        validate_identity(meta, BANCO, '12345678000195', 'HORIZONTE ALIMENTOS LTDA')
    v = validate_identity(meta, BANCO, '12345678000195', 'HORIZONTE ALIMENTOS LTDA', titular_confirmado=True)
    assert v['holder'] == 'CONFIRMADO_PELO_OPERADOR' and v['account'] == 'MATCH'
    with pytest.raises(ValueError, match='Conta diferente') as e:
        validate_identity({**meta, 'account': '99999-9'}, BANCO, '12345678000195', 'HORIZONTE ALIMENTOS LTDA', titular_confirmado=True)
    assert not isinstance(e.value, TitularNaoConfere)


def test_cnpj_diferente_e_confirmavel():
    meta = {'bank': 'OFX', 'account': '12345-6', 'cnpj': '98.765.432/0001-10'}
    with pytest.raises(TitularNaoConfere):
        validate_identity(meta, BANCO, '12345678000195', 'X')
    assert validate_identity(meta, BANCO, '12345678000195', 'X', titular_confirmado=True)['holder'] == 'CONFIRMADO_PELO_OPERADOR'


def test_outra_empresa_cadastrada_e_texto_claro():
    import titular_v3095 as T
    db = sqlite3.connect(':memory:')
    db.execute('CREATE TABLE companies(company_id TEXT, cnpj TEXT, name TEXT)')
    db.execute("INSERT INTO companies VALUES ('a','12345678000195','Horizonte'),('b','69525182000110','Vale Verde')")
    assert T.outra_empresa(db, 'a', {'cnpj': '69.525.182/0001-10'}) == 'Vale Verde'
    assert T.outra_empresa(db, 'a', {'cnpj': '12.345.678/0001-95'}) is None
    assert T.outra_empresa(db, 'a', {'cnpj': '11.111.111/0001-11'}) is None
    assert 'nome do titular' in T._texto({'company_detected': 'OUTRO'}, '12345678000195', 'Horizonte')
    assert 'CNPJ do extrato (98.765.432/0001-10' in T._texto({'cnpj': '98765432000110'}, '12345678000195', 'Horizonte')
    assert 'não traz CNPJ nem nome' in T._texto({}, '12345678000195', 'Horizonte')
