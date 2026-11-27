"""v3.0.202 — Provisões › Folha de pagamento: o mesmo conteúdo no leiaute de importação do MV (216 posições). Dados fictícios."""
from decimal import Decimal as D

import pytest

import folha_lanc_v3199 as F
from test_folha_lanc_v3199 import CFG, CID, PLANO, _docs, amb, folha_ponto  # noqa: F401


def _regs(b):
    t = b.decode('latin-1')
    assert t.endswith('\r\n')
    return t.split('\r\n')[:-1]


def test_mv_registro_de_216_um_movimento_por_lote_e_fechado():
    p = F.gerar('2026-08', _docs(), CFG, PLANO)
    regs = _regs(F.arquivo_mv(p['lotes']))
    assert regs and all(len(r) == 216 for r in regs)
    assert len(regs) == sum(len(l['linhas']) for l in p['lotes'])
    assert {r[:8] for r in regs} == {f'{i:08d}' for i in range(1, len(p['lotes']) + 1)}
    for mov in {r[:8] for r in regs}:                                              # cada movimento fecha em zero
        do = [r for r in regs if r[:8] == mov]
        deb = sum(int(r[36:48]) for r in do if int(r[26:36]))
        cred = sum(int(r[36:48]) for r in do if int(r[16:26]))
        assert deb == cred > 0
    assert all(r[8:16] == '31082026' and r[48:52] == '0000' and r[132:136] == '0000' and r[136:] == ' ' * 80 for r in regs)
    assert all((int(r[16:26]) == 0) != (int(r[26:36]) == 0) and r[36:48] == r[60:72] for r in regs)   # um lado por registro
    assert sum(int(r[36:48]) for r in regs if int(r[26:36])) == int(sum((l['total'] for l in p['lotes']), D(0)) * 100)


def test_mv_setor_em_todas_as_partidas_depara_e_historico_sem_acento():
    p = F.gerar('2026-08', _docs(), CFG, PLANO)
    regs = _regs(F.arquivo_mv(p['lotes'], {'11': '12'}))
    setores = {int(r[52:56]) or int(r[56:60]) for r in regs}
    assert setores == {31, 12}                                                     # 11 trocado; passivo herda o setor do lote
    liq = next(r for r in regs if int(r[16:26]) == 119 and r[:8] == '00000001')
    assert int(liq[52:56]) == 31 and int(liq[56:60]) == 0 and int(liq[36:48]) == 358300
    assert all(r[72:132].isascii() for r in regs)
    sem = _regs(F.arquivo_mv(p['lotes']))
    assert {int(r[52:56]) or int(r[56:60]) for r in sem} == {31, 11}
    assert F.arquivo(p['lotes']).decode('cp1252').splitlines()[0].startswith('31/08/2026;')   # o da Domínio não muda


def test_mv_recusa_conta_ou_setor_fora_do_leiaute():
    lote = {'nome': 'X', 'data': '31/08/2026', 'cc_contabil': '31', 'linhas': [{'conta': '1.1.2', 'lado': 'D', 'valor': D('1'), 'hist': 'A', 'cc': ''}]}
    with pytest.raises(ValueError):
        F.arquivo_mv([lote])
    lote['linhas'][0].update(conta='510', cc='12345')
    with pytest.raises(ValueError):
        F.arquivo_mv([lote])


def test_mv_rota_destino_e_depara(amb):
    c, h = amb
    B = f'/api/v22/company/{CID}/folha-lanc'
    assert c.post(B + '/ler', files={'file': ('m.pdf', folha_ponto(), 'application/pdf')}, headers=h).status_code == 200
    assert c.post(B + '/cfg', json={'rubricas': CFG['rubricas'], 'cc': CFG['cc'], 'contas': CFG['contas']}, headers=h).status_code == 200
    assert c.post(B + '/cfg', json={'mv_cc': {'11': 'doze'}}, headers=h).status_code == 422
    r = c.post(B + '/cfg', json={'mv_cc': {'11': '12'}}, headers=h)
    assert r.status_code == 200 and r.json()['cfg']['mv_cc'] == {'11': '12'}
    assert c.get(B + '/txt?comp=2026-08&destino=outro', headers=h).status_code == 422
    t = c.get(B + '/txt?comp=2026-08&destino=mv', headers=h)
    assert t.status_code == 200 and t.headers['content-disposition'].endswith('_MV.txt"') and t.headers['x-dmf-destino'] == 'mv'
    regs = _regs(t.content)
    assert all(len(x) == 216 for x in regs) and {int(x[52:56]) or int(x[56:60]) for x in regs} == {31, 12}
    d = c.get(B + '/txt?comp=2026-08', headers=h)                                  # padrão segue Domínio
    assert d.status_code == 200 and 'LOTE_CC' in d.headers['content-disposition'] and b';' in d.content
    assert c.post(B + '/cfg', json={'mv_cc': {'11': ''}}, headers=h).json()['cfg']['mv_cc'] == {}
