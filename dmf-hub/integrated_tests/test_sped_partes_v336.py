"""v3.0.36: SPED das Provisões alimenta o conciliador com fornecedores/clientes; nomes do Bradesco."""
import sqlite3
import classifier_v109 as C
import sped_provisao_v327 as SP


def test_nome_do_historico_bradesco():
    assert C.nome_do_historico('Pagto Eletron Cobranca Jbs S/a') == 'JBS S A'
    assert C.nome_do_historico('Transferencia Pix Des: Gerson Cruz Dias 14/01') == 'GERSON CRUZ DIAS'
    assert C.nome_do_historico('Ted Dif.titul.cc H.bank Dest. Oseias Ruviaro') == 'OSEIAS RUVIARO'
    assert C.nome_do_historico('Tarifa Bancaria Transf Pgto Pix') == ''


def test_partes_primeira_palavra_unica():
    P = C.Partes([{'parte_nome': 'SEARA ALIMENTOS LTDA', 'numero': '1'},
                  {'parte_nome': 'TRIGAL IMP. E EXP. PROD. ALIMENTICIOS LT', 'numero': '2'},
                  {'parte_nome': 'COMERCIAL DE ALIMENTOS GILMAR', 'numero': '3'},
                  {'parte_nome': 'COMERCIAL DE ALIMENTOS RAIZES DO RECONCAVO LTDA', 'numero': '4'},
                  {'parte_nome': 'VALE ALIMENTOS LTDA', 'numero': '5'}, {'parte_nome': 'VALE DO PIRANGA SA', 'numero': '6'}])
    assert P.achar('SEARA') == 'SEARA ALIMENTOS LTDA'
    assert P.achar('TRIGAL IMPORTACAO E EXPORTACAO D') == 'TRIGAL IMP E EXP PROD ALIMENTICIOS LT'
    assert P.achar('COMERCIAL DE ALIMENTOS GILMAR LT') == 'COMERCIAL DE ALIMENTOS GILMAR'
    assert P.achar('COMERCIAL ABC') is None          # palavra genérica não basta
    assert P.achar('VALE SERVICOS') is None          # dois participantes começam igual: fica pendente


def test_partes_do_sped(monkeypatch):
    db = sqlite3.connect(':memory:')
    db.execute('CREATE TABLE sped_prov_arquivos_v327 (company_id TEXT, sha TEXT, nome TEXT, inicio TEXT, fim TEXT, notas INTEGER, total TEXT, em TEXT)')
    db.execute("INSERT INTO sped_prov_arquivos_v327 VALUES ('c','a','x','2026-01-01','2026-01-31',2,'0','')")
    db.execute("INSERT INTO sped_prov_arquivos_v327 VALUES ('c','b','x','2024-01-01','2024-01-31',2,'0','')")
    lido = {'cnpj': '11', 'notas': [
        {'op': 'E', 'participante': 'JBS S/A', 'numero': '10', 'cnpj': '22', 'cfops': [{'cfop': '1102'}], 'valor': 5},
        {'op': 'S', 'participante': 'CONSUMIDOR FINAL', 'numero': '11', 'cnpj': '', 'cfops': []},
        {'op': 'S', 'participante': 'CLIENTE X', 'numero': '12', 'cnpj': '33', 'cfops': []},
        {'op': 'E', 'participante': 'PROPRIA', 'numero': '13', 'cnpj': '11', 'cfops': []}]}
    lidos = []
    monkeypatch.setattr(SP, '_carregar', lambda cid, sha: lidos.append(sha) or lido)
    cli, forn, n = SP.partes_do_sped(db, 'c', '2026-02-01', '2026-02-28')
    assert n == 1 and lidos == ['a']                 # SPED de 2024 fora da janela
    assert [x['parte_nome'] for x in forn] == ['JBS S/A'] and forn[0]['cfop'] == '1102'
    assert [x['parte_nome'] for x in cli] == ['CLIENTE X']
