"""v2.0.1 — importador universal: regras gerais (sem depender dos nomes dos arquivos da bateria).

Cada teste monta um arquivo pequeno com uma variação de layout e confere data, valor, sinal, saldo e a decisão
(aceito, revisão, bloqueio). A bateria de 84 casos sintéticos roda no fim, se a pasta existir."""
import io
import json
import os
import subprocess
import sys
from decimal import Decimal
from pathlib import Path

import pytest

import importador_universal as U
from hub_imports import process, RevisaoNecessaria, Bloqueado


def _ler(texto, tipo='bank', nome='x.csv', enc='utf-8'):
    return process(texto.encode(enc), nome, tipo)


def _mov(r):
    return [(x['data'], x['valor']) for x in r['rows']]


# ------------------------------------------------------------------ valores e datas

def test_valores_em_varios_padroes_e_malformados():
    v = lambda t: (U.valor_texto(t).v, U.valor_texto(t).estilo)
    assert v('R$ -1.234,56') == (Decimal('-1234.56'), 'BR')
    assert v('(1.234,56)')[0] == Decimal('-1234.56') and v('1.234,56-')[0] == Decimal('-1234.56')
    assert v('12 500,00')[0] == Decimal('12500.00') and v('1,234.56') == (Decimal('1234.56'), 'US')
    assert U.valor_texto('79,90 D').dc == 'D' and U.valor_texto('NF1001') is None and U.valor_texto('1001') is None
    for ruim in ('12.500,0', '12.500', '1,5'):
        with pytest.raises(ValueError):
            U.valor_texto(ruim)


def test_ordem_da_data_decidida_pela_coluna():
    assert U.ordem_datas([U.forma_data('09/30/2026'), U.forma_data('09/01/2026')]) == 'MDY'
    assert U.ordem_datas([U.forma_data('30/09/2026')]) == 'DMY'
    with pytest.raises(Bloqueado):
        U.ordem_datas([U.forma_data('30/09/2026'), U.forma_data('09/30/2026')])


# ------------------------------------------------------------------ tabelas

def test_colunas_em_outra_ordem_e_cabecalho_em_ingles():
    r = _ler('Ref,Amount,Date,Description\nA1,"1,000.00",09/15/2026,Receipt\nA2,-20.50,09/16/2026,Fee\n')
    assert _mov(r) == [('2026-09-15', '1000,00'), ('2026-09-16', '-20,50')]
    assert r['rows'][0]['referencia'] == 'A1'


def test_debito_credito_em_colunas_e_saldo_com_prova():
    t = 'Data;Histórico;Débito;Crédito;Saldo\n01/09/2026;Saldo inicial do dia;;;\n02/09/2026;Pix;;100,00;1.100,00\n03/09/2026;Tarifa;10,00;;1.090,00\n'
    r = _ler(t.replace('01/09/2026;Saldo inicial do dia;;;\n', ''))
    assert _mov(r) == [('2026-09-02', '100,00'), ('2026-09-03', '-10,00')]
    assert r['metadata']['saldo_anterior'] == '1000,00'


def test_saldo_que_nao_fecha_bloqueia_sem_ajuste():
    with pytest.raises(Bloqueado, match='não fecha'):
        _ler('Data;Histórico;Valor;Saldo\n02/09/2026;Pix;100,00;1.100,00\n03/09/2026;Tarifa;-10,00;1.091,00\n')


def test_valor_sem_sinal_provado_pelo_saldo_e_magnitude_errada_bloqueia():
    t = 'SALDO ANTERIOR: 1.000,00\nData;Histórico;Valor;Saldo\n02/09/2026;Pix;100,00;1.100,00\n03/09/2026;Tarifa;10,00;1.090,00\n'
    r = _ler(t)
    assert _mov(r) == [('2026-09-02', '100,00'), ('2026-09-03', '-10,00')]
    with pytest.raises(Bloqueado):
        _ler(t.replace('1.090,00', '1.089,00'))
    with pytest.raises(RevisaoNecessaria):        # sem saldo anterior, o 1º movimento não tem como provar o sentido
        _ler(t.replace('SALDO ANTERIOR: 1.000,00\n', ''))


def test_valor_sem_sinal_e_sem_saldo_vai_para_revisao():
    with pytest.raises(RevisaoNecessaria):
        _ler('Data;Histórico;Valor\n02/09/2026;Pix;100,00\n03/09/2026;Tarifa;10,00\n')


def test_totais_impressos_sao_controle_nao_movimento():
    t = 'Data;Histórico;Valor\n02/09/2026;Pix;100,00\n03/09/2026;Tarifa;-10,00\nTOTAL DE ENTRADAS: 100,00\nTOTAL DE SAÍDAS: 10,00\n'
    assert len(_ler(t)['rows']) == 2
    with pytest.raises(Bloqueado, match='Total de saídas'):
        _ler(t.replace('SAÍDAS: 10,00', 'SAÍDAS: 10,01'))
    with pytest.raises(Bloqueado, match='movimentos'):
        _ler(t + 'TOTAL DE MOVIMENTOS: 3\n')


def test_separadores_misturados_e_data_inexistente_bloqueiam():
    with pytest.raises(Bloqueado, match='misturados'):
        _ler('Data;Histórico;Valor\n02/09/2026;Pix;1,000.00\n03/09/2026;Tarifa;-10,00\n')
    with pytest.raises(Bloqueado, match='inexistente'):
        _ler('Data;Histórico;Valor\n31/09/2026;Pix;100,00\n03/09/2026;Tarifa;-10,00\n')


def test_duas_contas_ou_dois_cnpjs_bloqueiam():
    base = 'Data;Histórico;Valor\n02/09/2026;Pix;100,00\n03/09/2026;Tarifa;-1,00\n'
    with pytest.raises(Bloqueado, match='mais de uma conta'):
        _ler('Conta: 12345-6\n' + base + 'Conta: 99887-1\n')
    with pytest.raises(Bloqueado, match='CNPJ'):
        _ler('CNPJ: 11.222.333/0001-81\nCNPJ: 44.555.666/0001-77\n' + base)


def test_sem_cabecalho_vai_para_revisao_de_layout():
    with pytest.raises(RevisaoNecessaria) as e:
        _ler('02/09/2026;A1;Pix;100,00\n03/09/2026;A2;Tarifa;-10,00\n')
    assert e.value.codigo == 'layout'


def test_largura_fixa_com_coluna_vazia():
    t = ('Conta 12345-6\nSALDO INICIAL: 1.000,00\nDATA       HISTÓRICO          CRÉDITO     DÉBITO\n'
         '02/09/2026 Pix recebido         100,00\n'
         '03/09/2026 Tarifa                            10,00\n'
         'SALDO FINAL: 1.090,00\n')
    r = _ler(t, nome='x.txt')
    assert _mov(r) == [('2026-09-02', '100,00'), ('2026-09-03', '-10,00')] and r['metadata']['account'] == '12345-6'


def test_financeiro_cancelados_fora_e_previsto_em_revisao():
    t = 'Data pagamento;Documento;Favorecido;Valor;Situação\n02/09/2026;A1;Cliente;100,00;LIQUIDADO\n03/09/2026;A2;Fornecedor;-50,00;CANCELADO\n'
    r = _ler(t, 'finance')
    assert _mov(r) == [('2026-09-02', '100,00')]
    with pytest.raises(RevisaoNecessaria) as e:
        _ler('RELATÓRIO PREVISTO - SEM BAIXA\n' + t.replace(';CANCELADO', ';LIQUIDADO'), 'finance')
    assert e.value.codigo == 'previsto'


def test_planilha_com_data_serial_aba_resumo_e_totais():
    import openpyxl
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = 'Resumo'
    ws.append(['Não importar'])
    m = wb.create_sheet('Extrato')
    m.append(['Empresa: EMPRESA TESTE LTDA | CNPJ: 11.222.333/0001-81'])
    m.append(['Banco: 341 Agência: 1234 Conta: 55667-8'])
    m.append(['Data', 'Histórico', 'Entradas', 'Saídas', 'Saldo'])
    m.append([46267, 'Pix', 100, None, 1100])
    m.append([46268, 'Tarifa', None, 10.5, 1089.5])
    m.append(['SALDO FINAL', 1089.5])
    buf = io.BytesIO()
    wb.save(buf)
    r = process(buf.getvalue(), 'x.xlsx', 'bank')
    assert _mov(r) == [('2026-09-02', '100,00'), ('2026-09-03', '-10,50')]
    assert r['metadata']['account'] == '55667-8' and r['metadata']['cnpj'] == '11222333000181' and r['metadata']['saldo_final']['valor'] == '1089,50'


def test_ofx_truncado_e_fitid_repetido_bloqueiam():
    ok = ('<OFX><BANKMSGSRSV1><STMTTRNRS><STMTRS><BANKACCTFROM><BANKID>341<ACCTID>12345</BANKACCTFROM><BANKTRANLIST>'
          '<STMTTRN><DTPOSTED>20260902<TRNAMT>10.00<FITID>1</STMTTRN></BANKTRANLIST></STMTRS></STMTTRNRS></BANKMSGSRSV1></OFX>')
    assert process(ok.encode(), 'x.ofx', 'bank')['rows'][0]['valor'] == '10,00'
    with pytest.raises(Bloqueado, match='truncado'):
        process(ok[:-30].encode(), 'x.ofx', 'bank')
    dup = ok.replace('</STMTTRN>', '</STMTTRN><STMTTRN><DTPOSTED>20260902<TRNAMT>99.00<FITID>1</STMTTRN>', 1)
    with pytest.raises(Bloqueado, match='FITID'):
        process(dup.encode(), 'x.ofx', 'bank')
    # v3.0.72.2: padrão Santander (FITID = CHECKNUM = código do tipo, repetido em transações diferentes) é lido
    s1 = ok.replace('<FITID>1</STMTTRN>', '<FITID>1<CHECKNUM>1<MEMO>GETNET VISA</STMTTRN>')
    san = s1.replace('</STMTTRN>', '</STMTTRN><STMTTRN><DTPOSTED>20260902<TRNAMT>99.00<FITID>1<CHECKNUM>1<MEMO>GETNET ELO</STMTTRN>', 1)
    assert [r['referencia'] for r in process(san.encode(), 'x.ofx', 'bank')['rows']] == ['1', '1#2']


def test_texto_com_formula_sai_seguro_na_exportacao():
    from texto_pt import seguro
    assert seguro('=2+2 DESCRICAO') == "'=2+2 DESCRICAO" and seguro('-10,00') == '-10,00' and seguro('Pix') == 'Pix'


# ------------------------------------------------------------------ bateria sintética (84 casos), quando presente

BATERIA = Path(__file__).resolve().parents[2] / 'tests' / 'fixtures_universais'


@pytest.mark.skipif(not (BATERIA / 'GABARITO' / 'gabarito_completo.json').exists(), reason='bateria de 84 casos não está nesta cópia')
def test_bateria_84_casos(tmp_path):
    raiz = Path(__file__).resolve().parents[1]
    saida = tmp_path / 'r.json'
    subprocess.run([sys.executable, str(raiz / 'ferramentas' / 'bateria_universal.py'), str(BATERIA), str(saida)], check=True, cwd=raiz,
                   env=dict(os.environ), capture_output=True, timeout=600)
    import importlib.util
    spec = importlib.util.spec_from_file_location('aval', BATERIA / 'FERRAMENTAS' / 'avaliar_resultados.py')
    aval = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(aval)
    import math
    aval.math = math
    # v3.0.20: o relatório vai para a pasta temporária; antes cada execução regravava o arquivo versionado
    # tests/fixtures_universais/RELATORIOS/resultado_avaliacao.json (o gabarito continua lido da bateria)
    aval.BASE = tmp_path
    (tmp_path / 'RELATORIOS').mkdir(exist_ok=True)
    codigo = aval.evaluate(str(saida))
    rel = json.loads((tmp_path / 'RELATORIOS' / 'resultado_avaliacao.json').read_text(encoding='utf-8'))['resumo']
    assert rel['falhas_criticas'] == 0, rel
    assert rel['aprovados'] == 84 and codigo == 0, rel
