"""v3.0.161 (dados fictícios): relatório "Entradas de Produtos" do MV é lido (descrição em várias linhas, lote colado no
valor, desconto, documento que continua na página seguinte) e, sem o XML da nota, o "produtos" do Razão mostra os itens do MV.
O XML continua vencendo quando existe."""
import json
import sqlite3

import pytest

pytest.importorskip('fastapi')

import controladoria_natureza_v3099 as N  # noqa: E402
import mv_entradas_v3161 as MV  # noqa: E402

CID = 'company_teste'

TXT = """EMPRESA FICTICIA Página: 1 /2
SOULMV - Sistema Controle de Estoque Emitido por: X
Relatório Entradas de Produtos Em: 18/11/2026 15:04
Entrada: 17/08/2026
Documento: 000000777 Tipo: NOTA FISCAL Fornecedor:71 MOVEIS FICTICIOS LTDA CNPJ/CPF: 00.000.000/0001-00
Motivo d R$ Vl. Câmbio: Dt. Câmbio:
Produto Unidade Quant Unitário Conv. Vl Real Conv.% IPI Vl. IPI % Desc Vl. Desconto Vl. Total Conv.Lote Qtd
589 TAPETE 0,80 X 1,20 M UNIDADE 6,00 412,00 0,00 412,00 0,00 0,00 0.00 0,00 2.472,00 0,00
610 CADEIRA GIRATORIA DE UNIDADE 2,00 536,00 0,00 536,00 0,00 0,00 0,00 1.072,00 0,00
TECIDO GERENTE
* As Entradas de Produtos Refencia os Produtos
EMPRESA FICTICIA Página: 2 /2
Relatório Entradas de Produtos Em: 18/11/2026 15:04
Entrada: 17/08/2026
Documento: 000000777 Tipo: NOTA FISCAL Fornecedor:71 MOVEIS FICTICIOS LTDA CNPJ/CPF: 00.000.000/0001-00
Produto Unidade Quant Unitário Conv. Vl Real Conv.% IPI Vl. IPI % Desc Vl. Desconto Vl. Total Conv.Lote Qtd
82 REMEDIO DE TESTE 20 MG COMPRIMI 30,00 2,00 0,00 1,26 0,00 0,00 0,00 37,93 0,00167764 30,0000
Resumo por Espécie/Documento Espécie Total Total Produtos: 37,93
Documento: 55 Tipo: NOTA FISCAL Fornecedor:9 OUTRA EMPRESA SA CNPJ/CPF: 11.111.111/0001-11
Produto Unidade Quant Unitário Conv. Vl Real Conv.% IPI Vl. IPI % Desc Vl. Desconto Vl. Total Conv.Lote Qtd
1 CANETA AZUL CAIXA 1,00 10,00 0,00 10,00 0,00 0,00 0,00 10,00 0,00
"""


def test_leitura_do_relatorio():
    docs = MV.ler_texto(TXT)
    assert len(docs) == 2                            # o documento que continua na página 2 é um só
    d1, d3 = docs
    assert d1['documento'] == '000000777' and d1['entrada'] == '2026-08-17' and d1['fornecedor'] == 'MOVEIS FICTICIOS LTDA'
    assert [i['produto'] for i in d1['itens']] == ['TAPETE 0,80 X 1,20 M', 'CADEIRA GIRATORIA DE TECIDO GERENTE', 'REMEDIO DE TESTE 20 MG']
    assert d1['itens'][0]['unidade'] == 'UNIDADE' and d1['itens'][0]['quantidade'] == '6.00' and d1['itens'][0]['valor'] == '2472.00'
    assert d1['itens'][2]['valor'] == '37.93'        # desconto (Vl Real) e lote colado no último valor
    assert d1['total'] == '3581.93'
    assert d3['itens'][0]['unidade'] == 'CAIXA'
    with pytest.raises(ValueError):
        MV.ler_texto('Relatório qualquer\nsem nada')


def test_produtos_do_mv_sem_xml_e_xml_vence():
    db = sqlite3.connect(':memory:')
    MV.gravar(db, CID, MV.ler_texto(TXT), 'R_ENTRADA.pdf')
    MV.gravar(db, CID, MV.ler_texto(TXT), 'R_ENTRADA.pdf')     # reimportar o mesmo relatório não duplica
    assert MV.resumo(db, CID)['documentos'] == 2
    n = N.nota_do_lancamento(db, CID, 'VALOR REF. NF 777 - MOVEIS FICTICIOS LTDA', '3581.93', '2026-08-17')
    assert n['achada'] and n['origem'] == 'mv' and n['entradas_mv'] == 1 and len(n['itens']) == 3 and n['total'] == '3581.93'
    assert N.nota_do_lancamento(db, CID, 'NF 999 - NINGUEM')['achada'] is False
    # com o XML da mesma nota, o XML vence
    db.execute('CREATE TABLE notas_xml_v356 (company_id TEXT, chave TEXT, modelo TEXT, emissao TEXT, fornecedor_cod TEXT, dados TEXT, arquivo TEXT, em TEXT)')
    db.execute('INSERT INTO notas_xml_v356 VALUES (?,?,?,?,?,?,?,?)', (CID, 'k', 'NF-e', '2026-08-17', '1', json.dumps(
        {'numero': '777', 'fornecedor': 'MOVEIS FICTICIOS LTDA', 'emissao': '2026-08-17', 'total': '3581.93', 'modelo': 'NF-e',
         'itens': [{'n': '1', 'produto': 'ITEM DO XML', 'ncm': '94016100', 'quantidade': '1', 'unitario': '1', 'valor': '1'}]}), 'a', 'x'))
    n = N.nota_do_lancamento(db, CID, 'VALOR REF. NF 777 - MOVEIS FICTICIOS LTDA', '3581.93', '2026-08-17')
    assert n['origem'] == 'xml' and n['itens'][0]['produto'] == 'ITEM DO XML'
    # XML com o número mas de outro fornecedor: o MV do fornecedor certo vence
    n = N.nota_do_lancamento(db, CID, 'VALOR REF. NF 55 - OUTRA EMPRESA SA', '10.00', '2026-08-17')
    assert n['origem'] == 'mv' and n['itens'][0]['produto'] == 'CANETA AZUL'
