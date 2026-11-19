"""v3.0.168 — SIEG: chave do escritório sem cair na geral, mover a geral para um escritório, período por dia,
NFS-e recebida pelo tomador, notas emitidas guardadas e usadas pela Conciliação para reconhecer o cliente."""
import base64
import json

import pytest

import sieg_v3164 as SG
import notas_emitidas_v3168 as NE
from test_sieg_v3164 import cli, CID, CNPJ, JWT, _nota  # noqa: F401


def _nfe_emitida(n, cliente='HOSPITAL CLIENTE SA', doc='33444555000172', valor='1500.00', dia='05'):
    return f'''<nfeProc xmlns="http://www.portalfiscal.inf.br/nfe"><NFe><infNFe Id="NFe29261122233300018155001{n:019d}"><ide><mod>55</mod><nNF>{n}</nNF>
      <dhEmi>2026-11-{dia}T10:00:00-03:00</dhEmi><finNFe>1</finNFe></ide><emit><CNPJ>{CNPJ}</CNPJ><xNome>EMPRESA SIEG</xNome></emit>
      <dest><CNPJ>{doc}</CNPJ><xNome>{cliente}</xNome></dest><total><ICMSTot><vNF>{valor}</vNF></ICMSTot></total></infNFe></NFe></nfeProc>'''.encode()


def _nfse_emitida(n, valor='800.00'):
    return f'''<NFSe xmlns="http://www.sped.fazenda.gov.br/nfse"><infNFSe Id="NFS{n:050d}"><nNFSe>{n}</nNFSe><emit><CNPJ>{CNPJ}</CNPJ></emit>
      <valores><vLiq>{valor}</vLiq></valores><DPS><infDPS><dhEmi>2026-11-10T09:00:00-03:00</dhEmi><toma><CPF>12345678909</CPF><xNome>PACIENTE PARTICULAR</xNome></toma>
      <valores><vServPrest><vServ>{valor}</vServ></vServPrest></valores></infDPS></DPS></infNFSe></NFSe>'''.encode()


def _cancel(n):
    return f'''<procEventoNFe xmlns="http://www.portalfiscal.inf.br/nfe"><evento><infEvento><tpEvento>110111</tpEvento>
      <chNFe>29261122233300018155001{n:019d}</chNFe></infEvento></evento></procEventoNFe>'''.encode()


class Falso:
    def __init__(self, rec, emi):
        self.rec, self.emi, self.chamadas = rec, emi, []

    def __call__(self, url, headers, corpo=None):
        if url.endswith('/create-jwt'):
            return 200, json.dumps({'token': JWT}).encode(), 'application/json'
        self.chamadas.append(corpo)
        if 'CnpjEmit' in corpo:
            pag = self.emi.get(corpo['TipoXml'], [])
        elif corpo['TipoXml'] == 1 and corpo.get('CnpjDest'):
            pag = self.rec
        else:
            pag = []
        pag = pag[corpo['Skip']:corpo['Skip'] + 50]
        return 200, json.dumps([base64.b64encode(x).decode() for x in pag]).encode(), 'application/json'


def test_periodo_por_dia_e_validacoes():
    assert SG._periodo({'inicio': '2026-11-01', 'fim': '2026-11-19'}) == ('2026-11-01', '2026-11-19')
    assert SG._periodo({'mes': '2026-10'}) == ('2026-10-01', '2026-10-31')
    for o in ({'inicio': '2026-11-20', 'fim': '2026-11-01'}, {'inicio': '2025-01-01', 'fim': '2026-11-01'}, {'inicio': 'x', 'fim': 'y'}):
        with pytest.raises(Exception):
            SG._periodo(o)


def test_recebidas_e_emitidas_com_conferencia(cli):
    c, h, mp = cli
    falso = Falso([_nota(k) for k in range(1, 4)], {1: [_nfe_emitida(1), _nfe_emitida(2), _cancel(2)], 3: [_nfse_emitida(9)]})
    mp.setattr(SG, '_http', falso)
    c.post('/api/v3164/sieg/config', json={'chave': 'CHAVE-DE-TESTE-1234567890'}, headers=h)
    r = SG.buscar_mes(CID, CNPJ, ('2026-10-01', '2026-11-19'), {}, '', True)
    assert r['novas'] == 3 and r['emitidas']['novas'] == 3 and r['emitidas']['canceladas'] == 1
    assert r['contagem']['Recebidas NF-e'] == 3 and r['contagem']['Emitidas NF-e'] == 3 and r['contagem']['Emitidas NFS-e'] == 1
    nfse = [x for x in falso.chamadas if x['TipoXml'] == 3 and 'CnpjEmit' not in x]
    assert nfse[0].get('CnpjTom') == CNPJ and nfse[1].get('CnpjDest') == CNPJ      # tomador primeiro, depois a alternativa
    assert all(x['DataEmissaoInicio'] == '2026-10-01' and x['DataEmissaoFim'] == '2026-11-19' for x in falso.chamadas)
    import hub_api
    with hub_api._db() as db:
        partes = NE.partes_motor(db, CID, '2026-11-01', '2026-11-30')
        assert sorted(p['parte_nome'] for p in partes) == ['HOSPITAL CLIENTE SA', 'PACIENTE PARTICULAR']   # cancelada fora
        assert {p['valor'] for p in partes} == {'1500.00', '800.00'}
        assert NE.partes_motor(db, CID, '2027-08-01', '2027-08-31') == []         # fora da janela de 6 meses
    r2 = SG.buscar_mes(CID, CNPJ, ('2026-10-01', '2026-11-19'), {}, '', True)
    assert r2['emitidas']['novas'] == 0 and r2['emitidas']['repetidas'] == 3


def test_emitida_de_outra_empresa_e_devolucao_ficam_fora(cli):
    c, h, mp = cli
    import hub_api
    outra = _nfe_emitida(5).replace(CNPJ.encode(), b'99888777000166')
    dev = _nfe_emitida(6).replace(b'<finNFe>1</finNFe>', b'<finNFe>4</finNFe>')
    with hub_api._db() as db:
        g = NE.gravar(db, CID, CNPJ, [outra, dev, b'<lixo', _nfe_emitida(7)])
    assert g == {'novas': 1, 'repetidas': 0, 'canceladas': 0, 'ignoradas': 3}


def test_chave_geral_nao_serve_a_escritorio_e_pode_ser_movida(cli):
    c, h, mp = cli
    dmf = c.post('/api/v3165/escritorios', json={'nome': 'DMF'}, headers=h).json()['id']
    c.post(f'/api/v3165/company/{CID}/escritorio', json={'escritorio_id': dmf}, headers=h)
    c.post('/api/v3164/sieg/config', json={'chave': 'CHAVE-GERAL-000000009999'}, headers=h)
    assert SG._chave(dmf) == ''
    r = c.post(f'/api/v3164/sieg/company/{CID}/buscar', json={'inicio': '2026-11-01', 'fim': '2026-11-19'}, headers=h)
    assert r.status_code in (409, 412, 422) and 'chave' in r.text.lower()
    assert c.post('/api/v3164/sieg/mover-geral', json={'escritorio': dmf}).status_code == 403     # exige csrf
    m = c.post('/api/v3164/sieg/mover-geral', json={'escritorio': dmf}, headers=h).json()
    assert m['configurada'] and m['propria_do_escritorio'] and m['final'] == '…9999'
    assert SG._chave('') == '' and SG._chave(dmf).endswith('9999')
    assert 'CHAVE-GERAL' not in c.get(f'/api/v3164/sieg/company/{CID}/config').text


def test_diagnostico_separa_notas_de_eventos_e_grava_arquivo(cli):
    """v3.0.169: a conferência mostra notas × eventos por busca, NFS-e pelas duas pontas, e o resumo vai para diagnostico/."""
    c, h, mp = cli
    evento = b'<procEventoNFe xmlns="http://www.portalfiscal.inf.br/nfe"><evento><infEvento><tpEvento>210210</tpEvento></infEvento></evento></procEventoNFe>'
    falso = Falso([_nota(1), _nota(2), evento], {})
    mp.setattr(SG, '_http', falso)
    c.post('/api/v3164/sieg/config', json={'chave': 'CHAVE-DE-TESTE-1234567890'}, headers=h)
    r = SG.buscar_mes(CID, CNPJ, ('2026-11-01', '2026-11-19'), {}, '', False)
    nfe = r['diagnostico'][0]
    assert (nfe['arquivos'], nfe['notas'], nfe['eventos']) == (3, 2, 1) and r['lidas'] == 2 and r['eventos'] == 1
    assert [d['filtro'] for d in r['diagnostico'] if d['busca'] == 'Recebidas NFS-e'] == ['CnpjTom', 'CnpjDest']
    import hub_api
    arq = hub_api.STORE / 'diagnostico' / 'sieg_ultima_busca.json'
    assert arq.exists() and 'CHAVE-DE-TESTE' not in arq.read_text(encoding='utf-8')


def test_pagina_menor_que_50_nao_encerra_a_busca(cli):
    """v3.0.170: o SIEG devolveu 13 NFS-e numa página com mais notas no período; a busca seguia parada ali."""
    c, h, mp = cli
    notas = [_nota(k) for k in range(1, 41)]
    chamadas = []

    def falso(url, headers, corpo=None):
        if url.endswith('/create-jwt'):
            return 200, json.dumps({'token': JWT}).encode(), 'application/json'
        chamadas.append(corpo)
        if corpo['TipoXml'] != 1:
            return 404, b'{"message":"Nenhum arquivo encontrado"}', 'application/json'
        pag = notas[corpo['Skip']:corpo['Skip'] + 13]            # o SIEG corta a página em 13
        return 200, json.dumps([base64.b64encode(x).decode() for x in pag]).encode(), 'application/json'
    mp.setattr(SG, '_http', falso)
    c.post('/api/v3164/sieg/config', json={'chave': 'CHAVE-DE-TESTE-1234567890'}, headers=h)
    r = SG.buscar_mes(CID, CNPJ, ('2026-10-01', '2026-10-31'), {}, '', False)
    assert r['novas'] == 40 and [x['Skip'] for x in chamadas if x['TipoXml'] == 1 and not x['BaixarEventos']] == [0, 13, 26, 39, 40]


def test_notas_sem_evento_tambem_vem(cli):
    """v3.0.171: com BaixarEventos o SIEG só devolve nota que tem evento; a busca pede as notas sem eventos e depois os eventos."""
    c, h, mp = cli
    notas = [_nota(k) for k in range(1, 8)]
    evento = b'<procEventoNFe xmlns="http://www.portalfiscal.inf.br/nfe"><evento><infEvento><tpEvento>210210</tpEvento></infEvento></evento></procEventoNFe>'

    def falso(url, headers, corpo=None):
        if url.endswith('/create-jwt'):
            return 200, json.dumps({'token': JWT}).encode(), 'application/json'
        if corpo['TipoXml'] != 1 or 'CnpjDest' not in corpo:
            return 404, b'', ''
        pag = (notas[:2] + [evento, evento]) if corpo['BaixarEventos'] else notas       # só 2 notas têm evento
        pag = pag if corpo['Skip'] == 0 else []
        return 200, json.dumps([base64.b64encode(x).decode() for x in pag]).encode(), 'application/json'
    mp.setattr(SG, '_http', falso)
    c.post('/api/v3164/sieg/config', json={'chave': 'CHAVE-DE-TESTE-1234567890'}, headers=h)
    r = SG.buscar_mes(CID, CNPJ, ('2026-10-01', '2026-10-31'), {}, '', False)
    assert r['novas'] == 7 and r['lidas'] == 7 and r['eventos'] == 1          # evento repetido sai
    d = {x['busca']: x for x in r['diagnostico']}
    assert d['Recebidas NF-e']['notas'] == 7 and d['Recebidas NF-e (eventos)']['repetidos'] == 3
