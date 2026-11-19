"""v3.0.180 — busca automática diária no SIEG: histórico um mês por vez, depois todo dia com 3 dias repetidos."""
from datetime import date, timedelta

import sieg_auto_v3180 as SA
import sieg_v3164 as SG
from test_sieg_v3164 import cli, CID, CNPJ  # noqa: F401


def test_janelas_historico_e_diaria():
    h = date(2026, 11, 19)
    o = {'ativo': True, 'desde': '2026-09-01', 'coberto_ate': ''}
    assert SA.proxima_janela(o, h) == ('2026-09-01', '2026-10-01')
    o['coberto_ate'] = '2026-10-01'
    assert SA.proxima_janela(o, h) == ('2026-10-02', '2026-11-01')
    o['coberto_ate'] = '2026-11-17'                       # dentro dos 3 dias: repete para pegar nota atrasada
    assert SA.proxima_janela(o, h) == ('2026-11-15', '2026-11-19')
    o['coberto_ate'] = '2026-11-19'
    assert SA.proxima_janela(o, h) is None                # já buscou hoje
    assert SA.proxima_janela({'ativo': False, 'desde': '2026-09-01', 'coberto_ate': ''}, h) is None


def test_ligar_exige_admin_e_roda_avancando(cli, monkeypatch):
    c, h, mp = cli
    url = f'/api/v3180/sieg-auto/company/{CID}'
    assert c.post(url, json={'desde': '2026-11-01'}).status_code == 403
    hoje = date.today()
    desde = (hoje - timedelta(days=40)).isoformat()
    assert c.post(url, json={'desde': (hoje + timedelta(days=1)).isoformat()}, headers=h).status_code == 422
    o = c.post(url, json={'desde': desde, 'emitidas': False}, headers=h).json()
    assert o['ativo'] and o['coberto_ate'] == '' and o['falta_dias'] == 40
    c.post('/api/v3164/sieg/config', json={'chave': 'CHAVE-DE-TESTE-1234567890'}, headers=h)
    chamadas = []

    def falso(cid, cnpj, jan, job, eid, emitidas):
        chamadas.append(jan)
        return {'novas': 2, 'repetidas': 0, 'lidas': 2}
    monkeypatch.setattr(SG, 'buscar_mes', falso)
    import hub_api
    with hub_api._db() as db:
        db.execute('UPDATE companies SET cnpj=? WHERE company_id=?', (CNPJ, CID))
    assert SA.uma_volta() == 1 and SA.uma_volta() == 1 and SA.uma_volta() == 0
    assert chamadas[0][0] == desde and chamadas[1][1] == hoje.isoformat() and len(chamadas) == 2
    e = c.get(url).json()
    assert e['coberto_ate'] == hoje.isoformat() and e['situacao'] == 'ok' and e['resumo']['total_novas'] == 4
    # erro do SIEG: não avança e espera para tentar de novo
    with hub_api._db() as db:
        db.execute("UPDATE sieg_auto_v3180 SET coberto_ate=? WHERE company_id=?", ((hoje - timedelta(days=1)).isoformat(), CID))

    def quebra(*a):
        raise SG.SiegErro('SIEG fora do ar')
    monkeypatch.setattr(SG, 'buscar_mes', quebra)
    SA.uma_volta()
    e = c.get(url).json()
    assert e['situacao'] == 'erro' and 'fora do ar' in e['mensagem'] and e['proxima_em'] and e['coberto_ate'] == (hoje - timedelta(days=1)).isoformat()
    assert SA.uma_volta() == 0                            # dentro da espera, não tenta
    d = c.post(url, json={'ativo': False}, headers=h).json()
    assert not d['ativo']


def test_sem_chave_do_escritorio_nao_busca(cli, monkeypatch):
    c, h, mp = cli
    c.post(f'/api/v3180/sieg-auto/company/{CID}', json={'desde': date.today().isoformat()}, headers=h)
    monkeypatch.setattr(SG, 'buscar_mes', lambda *a: (_ for _ in ()).throw(AssertionError('não devia buscar')))
    SA.uma_volta()
    e = c.get(f'/api/v3180/sieg-auto/company/{CID}').json()
    assert e['situacao'] == 'erro' and 'Chave API' in e['mensagem'] or 'CNPJ' in e['mensagem']
