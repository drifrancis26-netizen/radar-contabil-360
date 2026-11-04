"""v3.0.38: pessoa do título em 'favorecido' (Raffinato) identifica o fornecedor; a própria empresa como pessoa não."""
import classifier_v109 as C

PARAMS = {'supplier_account': '506', 'supplier_mode': 'unica', 'client_account': '504', 'client_mode': 'unica',
          'transit_account': '2237'}
EMP = {'name': 'RESTAURANTE RANCHO DO CUPIM LAURO LTDA', 'cnpj': '36442779000142'}


def _cls(desc, fav):
    movs = [{'data': '2026-01-15', 'valor': '-1610,30', 'descricao': desc}]
    fin = [{'data': '2026-01-15', 'valor': '-1610,30', 'descricao': fav, 'favorecido': fav, 'documento': '123'}]
    forn = C.Partes([{'parte_nome': 'SOST IND E COMERCIO DE ALIMENTOS LTDA', 'numero': '123'}])
    return C.classificar(movs, '550', {0: [0]}, fin, PARAMS, (), None, forn, empresa=EMP)[0]


def test_favorecido_do_financeiro_acha_fornecedor():
    s = _cls('Pagto Eletron Cobranca Sost Industria C A Ltda', 'SOST IND COMERCIO DE ALIMENTOS EIRELI')
    assert s['layer'] == 'FORNECEDOR', s.get('rationale')


def test_propria_empresa_como_pessoa_nao_vira_nome():
    s = _cls('Transferencia Pix Des: Mactronic Servicos Ge 06/01', 'RANCHO DO CUPIM LAURO DE FREITAS')
    assert 'RANCHO' not in s['party'].upper() and s['fin_description'] == ''
    assert 'RANCHO' not in s['history'].upper()
