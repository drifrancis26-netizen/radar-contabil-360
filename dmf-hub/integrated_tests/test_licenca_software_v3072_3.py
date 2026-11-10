"""v3.0.72.3 — notebook (imobilizado) + licença Windows OEM na mesma nota; software com conta própria; conta só do item."""
from decimal import Decimal

import notas_natureza_v363 as NAT
import provisao_xml_v356 as X
from test_notas_natureza_v363 import nfe_itens, item

NOTE = item(1, ncm='84713019', prod='NOTEBOOK DELL 15 DC15250 (CORE I5, RAM 8GB, SSD 512GB) WINDOWS 11', q='5', vun='4599.00', vprod='22995.00')
OEM = item(2, ncm='48211000', prod='LICENCA WINDOWS 11 PRO OEM COA - FQC-10520', q='5', vun='300.00', vprod='1500.00')
OFFICE = item(3, ncm='48211000', prod='LICENCA MICROSOFT OFFICE 2024 ESD', q='1', vun='2000.00', vprod='2000.00')
ETIQ = item(4, ncm='48211000', prod='ETIQUETA ADESIVA 10X5 ROLO', q='10', vun='10.00', vprod='100.00')


def _nota(*its, total):
    return X.ler_xml(nfe_itens(list(its), total))


def _contas(n):
    return {i['n']: (i.get('conta'), i.get('regra_ncm')) for i in n['itens']}


def test_reconhece_software_sem_confundir_com_o_notebook():
    n = _nota(NOTE, OEM, OFFICE, ETIQ, total='26595.00')
    i = {x['n']: x for x in n['itens']}
    assert not NAT.eh_software(i['1']) and NAT.possivel_imobilizado(i['1'])
    assert NAT.eh_oem(i['2']) and NAT.eh_software(i['3']) and not NAT.eh_oem(i['3']) and not NAT.eh_software(i['4'])
    assert [X.grupo_do_item(i[k]) for k in '1234'] == [NAT.IMOBILIZADO, NAT.OEM, NAT.SOFTWARE, 'escritorio']


def test_oem_segue_o_equipamento_e_software_vai_para_o_grupo():
    n = _nota(NOTE, OEM, OFFICE, ETIQ, total='26595.00')
    regras = {'IMOB': {'debito': '1501'}, 'SOFT': {'debito': '1601'}, '4821': {'debito': '4205'}}
    X._aplicar_ncm(n, regras)
    assert _contas(n) == {'1': ('1501', 'IMOB'), '2': ('1501', 'OEM_EQUIP'), '3': ('1601', 'SOFT'), '4': ('4205', '4821')}
    assert {d['conta']: d['valor'] for d in n['debitos_ncm']} == {'1501': Decimal('24495.00'), '1601': Decimal('2000.00'), '4205': Decimal('100.00')}
    assert n['debito_resto'] == 0


def test_licenca_oem_com_conta_propria_e_conta_so_do_item():
    n = _nota(NOTE, OEM, total='24495.00')
    X._aplicar_ncm(n, {'IMOB': {'debito': '1501'}, 'OEM': {'debito': '1602'}})
    assert _contas(n) == {'1': ('1501', 'IMOB'), '2': ('1602', 'OEM')}
    n = _nota(NOTE, OEM, total='24495.00')
    X._aplicar_ncm(n, {'IMOB': {'debito': '1501'}}, {'2': '4300'})
    assert _contas(n) == {'1': ('1501', 'IMOB'), '2': ('4300', 'ITEM')}


def test_sem_regra_de_software_licenca_nao_cai_na_regra_da_etiqueta():
    n = _nota(OFFICE, ETIQ, total='2100.00')
    X._aplicar_ncm(n, {'4821': {'debito': '4205'}})
    assert _contas(n)['3'] == (None, None) and n['debito_resto'] == Decimal('2000.00')
