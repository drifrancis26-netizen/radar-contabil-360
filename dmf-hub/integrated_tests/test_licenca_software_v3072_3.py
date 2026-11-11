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
    assert [X.grupo_do_item(i[k]) for k in '1234'] == ['IMOB:INFO', NAT.OEM, NAT.SOFTWARE, 'escritorio']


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


def test_v3072_4_cada_tipo_de_imobilizado_tem_a_sua_conta():
    cpu = item(1, ncm='84715010', prod='UDP QUIRON CORE QR-6020 INTEL I5', q='10', vun='2594.00', vprod='25940.00')
    lic = item(2, ncm='48211000', prod='LICENCA WINDOWS 11 PRO OEM COA - FQC-10520', q='10', vun='300.00', vprod='3000.00')
    tec = item(3, ncm='84716052', prod='TECLADO USB SLIM', q='13', vun='21.90', vprod='284.70')
    ecg = item(4, ncm='90181100', prod='ELETROCARDIOGRAFO BENEHEART R300', q='1', vun='5110.17', vprod='5110.17')
    esp = item(5, ncm='90189099', prod='ESPONJA SILVER MEDIA', q='1', vun='900.00', vprod='900.00')
    cama = item(6, ncm='94029020', prod='CAMA FOWLER ELETRICA', q='1', vun='7940.07', vprod='7940.07')
    sofa = item(7, ncm='94016100', prod='SOFA RAVI ESTOFADO', q='1', vun='7400.00', vprod='7400.00')
    tv = item(8, ncm='85287200', prod='SMART TV TCL 4K 50', q='1', vun='2299.00', vprod='2299.00')
    n = _nota(cpu, lic, tec, ecg, esp, cama, sofa, tv, total='52873.94')
    regras = {'IMOB:INFO': {'debito': '79'}, 'IMOB:MED': {'debito': '81'}, 'IMOB:MOV': {'debito': '82'}, 'IMOB': {'debito': '89'},
              '9018': {'debito': '51'}}
    X._aplicar_ncm(n, regras)
    c = _contas(n)
    assert c['1'] == ('79', 'IMOB:INFO') and c['2'] == ('79', 'OEM_EQUIP') and c['3'] == (None, None)
    assert c['4'] == ('81', 'IMOB:MED') and c['5'] == ('51', '9018') and c['6'] == ('81', 'IMOB:MED')
    assert c['7'] == ('82', 'IMOB:MOV') and c['8'] == ('89', 'IMOB')          # TV: tipo sem conta → conta geral
    assert n['debito_resto'] == Decimal('284.70')


def test_v3072_5_descartavel_caro_nao_e_imobilizado_e_produto_lembrado():
    esp = item(1, ncm='90189099', prod='ESPONJA SILVER MÉDIA', q='1', vun='2685.41', vprod='2685.41')
    bomba = item(2, ncm='90189099', prod='BOMBA ULTA', q='1', vun='14000.00', vprod='14000.00')
    n = _nota(esp, bomba, total='16685.41')
    i = {x['n']: x for x in n['itens']}
    assert not NAT.possivel_imobilizado(i['1']) and NAT.eh_consumo_ou_peca(i['1']) and NAT.possivel_imobilizado(i['2'])
    X._aplicar_ncm(n, {'IMOB:MED': {'debito': '81'}, '9018': {'debito': '51'}})
    assert _contas(n) == {'1': ('51', '9018'), '2': ('81', 'IMOB:MED')}
    n = _nota(esp, bomba, total='16685.41')
    X._aplicar_ncm(n, {'IMOB:MED': {'debito': '81'}}, None, {(n['fornecedor_cod'], 'ESPONJA SILVER MEDIA'): '52'})
    assert _contas(n)['1'] == ('52', 'PROD')
