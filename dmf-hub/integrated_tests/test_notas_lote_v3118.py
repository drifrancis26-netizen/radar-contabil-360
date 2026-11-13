"""v3.0.118 (dados fictícios): Acompanhamento paisagem com milhar por espaço e código de 1 dígito; zip de matriz e filiais;
o lançamento da conciliação cita a nota (NF nº) quando o valor do movimento é o de uma nota do participante."""
import io
import zipfile

import pytest

import fiscal_paisagem_v362 as P
from classifier_v109 import Partes, classificar


def b(t, x0, x1, top):
    return {'text': t, 'x0': x0, 'x1': x1, 'top': top}


class Pg:
    def __init__(self, bl):
        self.blocos = bl


# colunas como no relatório real da Domínio (código do lançamento colado à margem, nome começa antes do título)
CAB = {'Código': (1, 18), 'Data Emissão': (23, 57), 'Data Entrada': (66, 98), 'Nota': (167, 179), 'Série': (181, 194),
       'Espécie': (203, 221), 'Fornecedor': (246, 274), 'CNPJ/CPF/CEI/CAEPF': (289, 345), 'Insc. Est.': (351, 374),
       'CFOP': (415, 428), 'AC.': (434, 442), 'UF': (443, 450), 'Valor Contábil': (460, 495), 'Tipo': (497, 507),
       'Base Cálculo': (526, 557), 'Alíq.': (562, 573), 'Valor': (600, 613), 'Outras': (752, 769)}


def _linha(top, cod, x0cod, num, nome, cnpj, valor):
    return [b('1', 0, 3.6, top), b(cod, x0cod, 18.4, top), b('20/04/2026', 27, 53, top), b('04/05/2026', 69, 94, top),
            b(num, 166, 179, top), b('1', 181, 184, top), b('36', 216, 221, top), b('10', 238.7, 244, top),
            b(nome, 245.7, 349, top), b(cnpj, 289.4, 334, top), b('2-556', 415.5, 428, top), b('2752', 431, 442, top),
            b('SC', 443.3, 449, top), b(valor, 473, 495, top), b('ICMS', 496.6, 514, top), b(valor, 746.7, 768.6, top)]


def test_paisagem_milhar_com_espaco_e_codigo_de_um_digito():
    bl = [b(t, x0, x1, 50) for t, (x0, x1) in CAB.items()]
    bl += _linha(70, '6', 15.7, '13670', 'FLORES DO SUL LTDA', '05.111.222/0003-63', '3 906,52')
    bl += _linha(86, '1375', 8.0, '13671', 'FLORES DO SUL LTDA', '05.111.222/0003-63', '17 107,83')
    bl += [b('Total Fornecedor', 0, 42, 120), b('21 014,35', 473, 495, 128)]
    bl += [b('Total Geral', 0, 42, 140), b('21 014,35', 473, 495, 148)]
    r = P.parse([Pg(bl)], 'entradas', '11222333000181', ('01/01/2026', '31/08/2026'), 'EMPRESA TESTE')
    n1, n2 = r['notas']
    assert (n1['lancamento_dominio'], n1['numero'], n1['valor'], n1['parte_nome'], n1['especie']) == ('6', '13670', '3906.52', 'FLORES DO SUL LTDA', '36')
    assert (n2['lancamento_dominio'], n2['valor']) == ('1375', '17107.83')
    assert r['metadata']['total_geral'] == '21014.35' and r['metadata']['blocos_conferidos'] == 1


NOTAS = [{'parte_nome': 'ALFA UTILIDADES LTDA', 'numero': '2774', 'data': '2026-03-08', 'valor': '843.72', 'parte_documento': '20758851005255'},
         {'parte_nome': 'ALFA UTILIDADES LTDA', 'numero': '3272', 'data': '2026-05-23', 'valor': '320.85'},
         {'parte_nome': 'ALFA UTILIDADES LTDA', 'numero': '3272', 'data': '2026-05-23', 'valor': '320.85', 'origem': 'SPED'},   # mesma nota no SPED
         {'parte_nome': 'BETA SERVICOS LTDA', 'numero': '50', 'data': '2026-04-01', 'valor': '1000.00', 'valor_liquido': '985.00'},
         {'parte_nome': 'BETA SERVICOS LTDA', 'numero': '60', 'data': '2026-05-01', 'valor': '1000.00', 'valor_liquido': '985.00'}]
PARAMS = {'supplier_mode': 'sintetica', 'supplier_account': '210', 'client_mode': 'sintetica', 'client_account': '112'}


def _mov(valor, nome, data='2026-06-10', doc=''):
    return {'data': data, 'valor': valor, 'descricao': f'PIX ENVIADO {nome}', 'favorecido': nome, 'cnpj_cpf': doc}


def _cls(mov):
    return classificar([mov], '504', {}, [], PARAMS, (), Partes([]), Partes(NOTAS))[0]


def test_valor_da_nota_vai_para_o_historico_e_o_motivo():
    s = _cls(_mov('-843,72', 'ALFA UTILIDADES LTDA'))
    assert s['layer'] == 'FORNECEDOR' and s['contra'] == '210' and s['confidence'] == 'ALTA'
    assert s['history'].endswith(' - NF 2774') and s['nota_ref'] == '2774' and 'Valor igual ao da NF 2774 de 08/03/2026' in s['reason']


def test_mesma_nota_na_dominio_e_no_sped_conta_uma_vez():
    s = _cls(_mov('-320,85', 'ALFA UTILIDADES LTDA'))
    assert s['nota_ref'] == '3272' and s['confidence'] == 'ALTA' and 'confira' not in s['reason']


def test_liquido_de_retencao_e_varias_notas_com_o_mesmo_valor():
    s = _cls(_mov('-985,00', 'BETA SERVICOS LTDA'))
    assert s['nota_ref'] == '60' and s['confidence'] == 'MEDIA' and 'há 2 notas com esse valor' in s['reason']


def test_nota_posterior_ao_pagamento_ou_valor_diferente_nao_entra():
    assert 'nota_ref' not in _cls(_mov('-843,72', 'ALFA UTILIDADES LTDA', data='2026-03-01'))
    s = _cls(_mov('-500,00', 'ALFA UTILIDADES LTDA'))
    assert s['layer'] == 'FORNECEDOR' and 'nota_ref' not in s and 'NF' not in s['history']


fastapi = pytest.importorskip('fastapi')


def test_zip_com_varios_pdfs_e_nomes_codificados():
    import hub_motor_v109 as M
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w') as z:
        z.writestr('entradas_Saidas/Entradas.pdf', b'%PDF-1.4 a')
        z.writestr('entradas_Saidas/Sa#U00eddasfilial02.pdf', b'%PDF-1.4 b')
        z.writestr('__MACOSX/._Entradas.pdf', b'x')
        z.writestr('leia.txt', b'x')
    out = M._pdfs_do_lote(buf.getvalue(), 'x.zip')
    assert [n for n, _ in out] == ['Entradas.pdf', 'Saídasfilial02.pdf']
    assert M._pdfs_do_lote(b'%PDF-1.4 c', 'um.pdf') == [('um.pdf', b'%PDF-1.4 c')]
    with pytest.raises(M.HTTPException):
        M._pdfs_do_lote(b'nada', 'x.txt')


def test_lote_manda_cada_relatorio_para_o_estabelecimento(monkeypatch):
    import contextlib, sqlite3
    import hub_motor_v109 as M
    import fiscal_dominio
    con = sqlite3.connect(':memory:')
    con.execute('CREATE TABLE companies (company_id TEXT, cnpj TEXT, name TEXT)')
    con.executemany('INSERT INTO companies VALUES (?,?,?)', [('mat', '11222333000181', 'EMPRESA TESTE'), ('f2', '11222333000262', 'EMPRESA TESTE FILIAL 2')])

    @contextlib.contextmanager
    def _db():
        yield con
    monkeypatch.setattr(M, '_db', _db)
    monkeypatch.setattr(M, '_schema', lambda db: None)
    monkeypatch.setattr(M, 'company_record', lambda db, cid: ('11222333000181', 'EMPRESA TESTE'))
    cnpjs = {b'a': '11.222.333/0001-81', b'b': '11.222.333/0002-62', b'c': '11.222.333/0003-43', b'd': '99.888.777/0001-66'}
    monkeypatch.setattr(fiscal_dominio, 'parse_fiscal_dominio', lambda raw: {
        'tipo': 'entradas', 'notas': [{'parte_nome': 'X'}], 'metadata': {'cnpj': cnpjs[raw[-1:]], 'start': '2026-01-01', 'end': '2026-01-31', 'count': 1, 'total_geral': '1.00'}})
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w') as z:
        for k in 'abcd':
            z.writestr(f'{k}.pdf', b'%PDF-1.4 ' + k.encode())
    it = {i['arquivo']: i for i in M._lote_ler('mat', buf.getvalue(), 'x.zip')}
    assert it['a.pdf']['destino'] == 'mat' and it['a.pdf']['estabelecimento'] == 'Matriz' and not it['a.pdf']['destino_obs']
    assert it['b.pdf']['destino'] == 'f2' and it['b.pdf']['estabelecimento'] == 'Filial 0002'
    assert it['c.pdf']['destino'] == 'mat' and 'não cadastrada' in it['c.pdf']['destino_obs']
    assert it['d.pdf']['ok'] is False and 'outra empresa' in it['d.pdf']['erro']
