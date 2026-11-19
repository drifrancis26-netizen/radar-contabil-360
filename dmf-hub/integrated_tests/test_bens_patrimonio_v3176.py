"""v3.0.176 — bens do imobilizado no leiaute PMBEM (81 campos) do Patrimônio da Domínio."""
from decimal import Decimal

import bens_patrimonio_v3176 as B
import provisao_xml_v356 as PX
from test_sieg_v3164 import cli, CID  # noqa: F401

D = Decimal
REF = ('1845;271;8236-1-1;TAPETE 0,80 X 1,20 M;20/08/2026;;1;13;;B;I;;N;;412,00;;;;;;;;;;;412,00;0,00;0,00;412,00;N;N;S;N;20/08/2026;N;;;;;;;;;'
       '8236;;20/08/2026;;;;T;;;N;N;;N;;N;N;N;;;;;;;;;;;;;;;;;;;18/11/2026;;2')


def _n(numero, itens, forn='111', **k):
    n = {'chave': 'K' + numero, 'numero': numero, 'emissao': '2026-08-20', 'fornecedor': 'FORNECEDOR X', 'fornecedor_cod': forn,
         'total': sum((i['parte'] for i in itens), D(0)), 'itens': itens, 'rateio': [{'setor': '13'}], 'descricao': ''}
    n.update(k)
    return n


def _estado(notas, regras=None):
    return lambda db, cid: (None, notas, regras or {}, {}, {}, set())


def test_linha_identica_ao_arquivo_importado_na_dominio():
    b = {'ident': '8236-1-1', 'descricao': 'TAPETE 0,80 X 1,20 M', 'data': '2026-08-20', 'nf': '8236', 'patrimonial': '1', 'setor': '13', 'valor': D('412.00')}
    assert B.linha_pmbem('1845', 271, b, '18/11/2026') == REF and REF.count(';') == 80


def test_um_bem_por_unidade_sobra_na_ultima_e_so_contas_configuradas(cli):
    c, h, mp = cli
    notas = [_n('8006', [{'n': '1', 'produto': 'Access Point Wi-Fi; ção', 'quantidade': D('3'), 'parte': D('2684.65'), 'conta': '79'},
                         {'n': '2', 'produto': 'CABO', 'quantidade': D('10'), 'parte': D('50.00'), 'conta': '66'}]),
             _n('900', [{'n': '1', 'produto': 'DEVOLVIDO', 'quantidade': D('1'), 'parte': D('10.00'), 'conta': '79'}], devolucao=True),
             _n('901', [{'n': '1', 'produto': 'FORA DO PERIODO', 'quantidade': D('1'), 'parte': D('10.00'), 'conta': '79'}], emissao='2026-09-01')]
    mp.setattr(PX, '_estado', _estado(notas))
    assert c.post(f'/api/v3176/company/{CID}/bens/config', json={'empresa': '1845', 'proximo': 303, 'contas': {'79': '3'}}).status_code == 403   # exige o token
    assert c.post(f'/api/v3176/company/{CID}/bens/config', json={'empresa': '1845', 'proximo': 303, 'contas': {'79': '3'}}, headers=h).status_code == 200
    q = 'inicio=2026-08-01&fim=2026-08-31'
    j = c.get(f'/api/v3176/company/{CID}/bens?{q}').json()
    assert j['total'] == 3 and j['novos'] == 3 and j['valor'] == '2684,65'
    assert [b['valor'] for b in j['bens']] == ['894,88', '894,88', '894,89'] and j['bens'][0]['descricao'] == 'ACCESS POINT WI-FI CAO'
    assert c.get(f'/api/v3176/company/{CID}/bens/pmbem.txt?{q}').status_code == 403
    r = c.get(f'/api/v3176/company/{CID}/bens/pmbem.txt?{q}', headers=h)
    ls = r.content.decode('cp1252').split('\r\n')
    assert r.status_code == 200 and r.headers['x-dmf-bens'] == '3' and len(ls) == 4 and ls[3] == ''
    assert all(len(l.split(';')) == 81 for l in ls[:3])
    a = ls[2].split(';')
    assert a[:5] == ['1845', '305', '8006-1-3', 'ACCESS POINT WI-FI CAO', '20/08/2026'] and (a[6], a[7], a[14], a[43]) == ('3', '13', '894,89', '8006')
    # não repete: tudo já gerado; o próximo código andou
    assert c.get(f'/api/v3176/company/{CID}/bens/pmbem.txt?{q}', headers=h).status_code == 422
    assert c.get(f'/api/v3176/company/{CID}/bens/config').json()['proximo'] == 306
    r2 = c.get(f'/api/v3176/company/{CID}/bens/pmbem.txt?{q}&repetir=1', headers=h)
    assert r2.content == r.content                                   # gerar de novo mantém os mesmos códigos
    x = c.get(f'/api/v3176/company/{CID}/bens/conferencia.xlsx?{q}')
    assert x.status_code == 200 and x.content[:2] == b'PK'


def test_nota_sem_itens_pela_conta_do_fornecedor_e_aviso_sem_cc(cli):
    c, h, mp = cli
    n = _n('55', [], total=D('5000.00'), descricao='Equipamento de raio X', rateio=[{'setor': ''}])
    mp.setattr(PX, '_estado', _estado([n], {'111': {'debito': '1335'}}))
    c.post(f'/api/v3176/company/{CID}/bens/config', json={'empresa': '9', 'proximo': 1, 'contas': {'1335': '4'}}, headers=h)
    j = c.get(f'/api/v3176/company/{CID}/bens?inicio=2026-08-01&fim=2026-08-31').json()
    assert j['total'] == 1 and j['bens'][0]['ident'] == '55-1-1' and j['bens'][0]['descricao'] == 'EQUIPAMENTO DE RAIO X'
    assert any('sem centro de custo' in a for a in j['avisos'])


def test_nota_so_do_mv_vira_bem_com_produtos_do_mv_v3180(cli):
    c, h, mp = cli
    import hub_api
    import notas_mv_v353 as MV
    import mv_entradas_v3161 as ME
    with hub_api._db() as db:
        MV._tabelas(db)
        db.execute("INSERT INTO notas_mv_arquivos_v353 (company_id,sha,nome,dados,em) VALUES (?,?,?,?,?)", (CID, 'abc', 'mv.pdf', '{"notas":[]}', 'x'))
    so_mv = {'chave': 'MV1', 'numero': '000777', 'emissao': '2026-08-10', 'fornecedor': 'MOVEIS SA', 'fornecedor_cod': '55',
             'total': D('900.00'), 'rateio': [{'setor': '31', 'valor': D('900.00')}], 'devolucao': False}
    tambem_xml = dict(so_mv, chave='MV2', numero='8006', fornecedor='FORNECEDOR X')
    mp.setattr(MV, '_estado', lambda db, cid, sha: (None, [so_mv, tambem_xml], {'55': {'debito': '75'}, '111': {'debito': '79'}}, {}, {}, {}, 'mv.pdf'))
    mp.setattr(ME, 'buscar', lambda *a, **k: {'itens': [{'descricao': 'CADEIRA FIXA', 'quantidade': D('3'), 'total': '900.00'}]})
    notas = [_n('8006', [{'n': '1', 'produto': 'AP', 'quantidade': D('1'), 'parte': D('100.00'), 'conta': '79'}])]
    mp.setattr(PX, '_estado', _estado(notas))
    c.post(f'/api/v3176/company/{CID}/bens/config', json={'empresa': '1845', 'proximo': 1, 'contas': {'75': '1', '79': '3'}}, headers=h)
    j = c.get(f'/api/v3176/company/{CID}/bens?inicio=2026-08-01&fim=2026-08-31').json()
    mv = [b for b in j['bens'] if b['origem'] == 'MV']
    assert len(mv) == 3 and {b['descricao'] for b in mv} == {'CADEIRA FIXA'} and all(b['valor'] == '300,00' and b['setor'] == '31' for b in mv)
    assert sum(b['origem'] == 'XML' for b in j['bens']) == 1          # a nota 8006 tem XML: não repete pelo MV
    r = c.get(f'/api/v3176/company/{CID}/bens/pmbem.txt?inicio=2026-08-01&fim=2026-08-31', headers=h)
    assert r.headers['x-dmf-bens'] == '4' and c.get(f'/api/v3176/company/{CID}/bens/pmbem.txt?inicio=2026-08-01&fim=2026-08-31', headers=h).status_code == 422
