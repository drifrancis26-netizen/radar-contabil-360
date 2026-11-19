"""v3.0.178 — extrato de outra conta cadastrada da mesma empresa: o aviso diz qual conta é a certa."""
import titular_v3095 as T
from test_sieg_v3164 import cli, CID  # noqa: F401


def test_aviso_aponta_a_conta_cadastrada_que_bate(cli):
    c, h, mp = cli
    import hub_api
    import hub_setup
    with hub_api._db() as db:
        hub_setup.make_tables(db)
        for i, num in enumerate(('0099483-1', '0098533-0')):
            db.execute("INSERT INTO bank_accounts (id,company_id,name,compe,branch,account_number,created_at) VALUES (?,?,?,?,?,?,?)",
                       (f'b{i}', CID, f'Itaú {num}', '341', '0334', num, '2026-01-01'))
        cnpj, nome = db.execute('SELECT cnpj,name FROM companies WHERE company_id=?', (CID,)).fetchone()
        meta = {'bank': 'ITAU', 'account': '0098533-0', 'branch': '0334', 'compe': '341', 'cnpj': cnpj, 'holder': nome}
        v, aviso = T.conferir_extrato(db, None, CID, cnpj, nome, meta, ('Itaú', '341', '0334', '0099483-1'), allow_unlinked=False, confirmado=False)
    assert v == 'CONFIRMAR_CONTA' and 'já está cadastrada nesta empresa' in aviso and 'importe na conta 0098533-0' in aviso
