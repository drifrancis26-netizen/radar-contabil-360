"""v3.0.94: Banco do Brasil 'Consultas - Extrato de conta corrente' com o cabeçalho quebrado em linhas, período com datas
completas e lote/histórico separados (caso Grãos da Terra Transportes). Antes caía no leitor antigo: conta '457-' sem o
dígito X e titular vazio → 'Titular não identificado'. Dados fictícios."""
import pytest

import extratos_v369 as E

PAG = '''Visualizar Pix agrupados
Consultas - Extrato de conta corrente
G337061137966477006
06/11/2026 11:42:19
Cliente - Conta atual
Agência 7616-3
Conta corrente 457-X EMPRESA T FICTICIA LTDA
Período do
extrato de 01 / 10 / 2026 até 31 / 10 / 2026
Lançamentos
Dt.
balancete
Dt.
movimento Ag. origem Lote Histórico Documento Valor R$ Saldo
30/09/2026 0000 00000 000 Saldo Anterior 0,00 C
01/10/2026 0000 14397 821 Pix - Recebido 11.743.490.177.521 1.000,00 C
01/10 17:43 12345678000195 CLIENTE FIC
01/10/2026 0000 13105 144 Pix - Enviado 100.101 300,00 D
01/10 08:13 POSTO FICTICIO
01/10/2026 0000 00000 798 BB Rende Fácil 9.903 700,00 D 0,00 C
Rende Facil
31/10/2026 0000 00000 999 S A L D O 0,00 C
------------------------------------------------
Transação efetuada com sucesso por: XX000000 FULANO.'''


def test_variante_reconhecida_com_conta_e_titular():
    assert E.is_bb_consulta(PAG)
    r = E.bb_consulta([PAG])
    m = r['metadata']
    assert (m['branch'], m['account'], m['titular_impresso']) == ('7616-3', '457-X', 'EMPRESA T FICTICIA LTDA')
    assert (m['start'], m['end'], m['count']) == ('2026-10-01', '2026-10-31', 3)
    assert r['rows'][0]['descricao'] == 'Pix - Recebido 01/10 17:43 12345678000195 CLIENTE FIC'
    assert not any('Transação efetuada' in x['descricao'] or 'Dt.' in x['descricao'] for x in r['rows'])


def test_saldo_que_nao_fecha_continua_bloqueando():
    with pytest.raises(ValueError, match='saldo'):
        E.bb_consulta([PAG.replace('700,00 D 0,00 C', '700,00 D 5,00 C')])
