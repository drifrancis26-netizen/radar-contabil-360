"""v3.0.109 (dados fictícios): Gerente MAX com saldo final NEGATIVO no resumo (-0,08) e conta "BANCO DO BRASIL C.C. 457-X"."""
import re

import pytest

pytest.importorskip('fastapi')
import finance_gerente_max as G  # noqa: E402


def test_conta_cc_com_digito_x():
    c = G.conta_da_capa('BANCO DO BRASIL C.C. 457-X', 'BANCO DO BRASIL C.C. 457-X')
    assert c['bank_printed'] == 'BANCO DO BRASIL' and c['account_printed'] == '457-X' and c['account_full'] == '457'
    assert not c.get('conta_nao_identificada')


def test_totais_impressos_negativos_sao_lidos():
    fonte = open(G.__file__, encoding='utf-8').read()
    for rot in ('Total Cr[eé]ditos', 'Total D[eé]bitos', 'Saldo Atual'):
        rx = re.search(rot.replace('[', r'\[').replace(']', r'\]') + r":\\s\*\((-\?)?", fonte)
        assert rx and rx.group(1) == '-?', rot
    m = re.search(r'Saldo Atual:\s*(-?[\d.]+,\d{2})', 'Saldo Anterior: -0,01 Total Créditos: 1.181.769,74 Total Débitos: 1.181.769,81 Saldo Atual: -0,08')
    assert G.money(m.group(1)) == G.money('-0,08')


def test_conta_sem_numero_vira_confirmacao_e_preenche_cadastro_depois_de_salvar():
    """v3.0.111: conta cadastrada sem número + relatório com conta completa → confirmação (não recusa); o número só é
    gravado no cadastro depois de todas as conferências, junto com o relatório."""
    from pathlib import Path
    f = (Path(G.__file__).parent / 'hub_v08.py').read_text(encoding='utf-8')
    assert 'está cadastrada sem número e o relatório é da conta' in f
    assert f.index("UPDATE bank_accounts SET account_number=?") > f.index("outra=_TIT.outra_empresa(")
    assert "COALESCE(account_number,'')=''" in f       # nunca sobrescreve número já cadastrado


def test_conta_com_digito_x_do_banco_do_brasil():
    """v3.0.112: o extrato do BB da conta 457-X era recusado ("Conta deve conter somente número")."""
    import bank_adapters as B
    assert B.account_key('457-X') == B.account_key('457x') == '457' and B.account_key('12.345-6') == '123456'
    for ruim in ('ABC', '45X7', 'X'):
        with pytest.raises(ValueError):
            B.account_key(ruim)


def test_identificacao_da_conta_vira_atencao_e_nao_trava():
    """v3.0.113: com o arquivo lido e os saldos fechando, conta/agência/banco/cadastro sem número viram aviso de atenção
    com confirmação do operador (nunca recusa); o número só vai para o cadastro se estiver vazio."""
    from pathlib import Path
    raiz = Path(G.__file__).parent
    t = (raiz / 'titular_v3095.py').read_text(encoding='utf-8')
    assert "conta_aviso, v = str(ex), 'CONFIRMAR_CONTA'" in t and "raise HTTPException(409, str(ex))" not in t
    h = (raiz / 'hub_setup.py').read_text(encoding='utf-8')
    assert "'Número do extrato inválido ou ausente'" not in h and "COALESCE(account_number,'')=''" in h
    v = (raiz / 'hub_v08.py').read_text(encoding='utf-8')
    assert "'Cadastre o número completo da conta bancária antes de vincular este relatório'" not in v
