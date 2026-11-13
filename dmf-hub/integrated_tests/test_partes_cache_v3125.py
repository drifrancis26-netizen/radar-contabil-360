"""v3.0.125: o índice de participantes (Partes) é reaproveitado enquanto as notas não mudam."""
import hub_motor_v109 as M


def _nota(nome, numero, valor='100.00', doc='11222333000181'):
    return {'parte_nome': nome, 'numero': numero, 'valor': valor, 'data': '2026-07-01', 'parte_documento': doc}


def test_mesma_assinatura_reaproveita_e_mudanca_refaz():
    M._PARTES_CACHE.clear()
    cli = [_nota('CLIENTE A LTDA', '1')]
    forn = [_nota('FORNECEDOR B LTDA', '7', doc='44555666000199')]
    sig = (('c1', 'r1', '2026-07-02T10:00'),)
    a = M._indices_partes(sig, cli, forn, 1, 1)
    b = M._indices_partes(sig, list(cli), list(forn), 1, 1)
    assert a[0] is b[0] and a[1] is b[1]
    assert a[1].doc('44555666000199') == ('FORNECEDOR B LTDA', 'exato')
    # relatório da Domínio novo (outra importação): índice novo
    c = M._indices_partes((('c1', 'r2', '2026-07-03T10:00'),), cli, forn, 1, 1)
    assert c[1] is not a[1]
    # nota nova vinda do SPED/provisões (fora dos relatórios da Domínio): índice novo e com a nota
    forn2 = forn + [_nota('FORNECEDOR SPED SA', '9', doc='77888999000155')]
    d = M._indices_partes(sig, cli, forn2, 1, 1)
    assert d[1] is not a[1] and d[1].doc('77888999000155') == ('FORNECEDOR SPED SA', 'exato')


def test_cache_tem_limite():
    M._PARTES_CACHE.clear()
    for i in range(20):
        M._indices_partes((('c', str(i), ''),), [], [], 0, 0)
    assert len(M._PARTES_CACHE) <= 6
