"""v3.0.218 — encontro de notas MV × XML: "provisionar pelo XML só as notas que também estão no MV".

Regras testadas (dados fictícios):
  - a mesma nota é encontrada por número + 1ª palavra do fornecedor, ou por número + valor quando o nome difere;
  - com a opção ligada, nota do XML sem par no MV fica fora da provisão; com par, entra com o setor do MV;
  - nota do XML cujo par no MV já foi exportado pelo MV fica fora (não duplica);
  - "incluir" na nota vence a regra;
  - do lado do MV, a nota que tem XML não vai para o TXT do MV nem conta como pendência;
  - com a opção desligada, nada muda.
"""
import json
import os
import sqlite3
import sys
import types
from decimal import Decimal

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(AQUI))

if 'fastapi' not in sys.modules:          # ambiente de teste sem FastAPI: só as funções puras são exercitadas
    try:
        import fastapi  # noqa: F401
    except ImportError:
        fa = types.ModuleType('fastapi'); fr = types.ModuleType('fastapi.responses')

        class _Router:
            def __init__(self, *a, **k): pass
            def _d(self, *a, **k): return lambda f: f
            get = post = delete = put = _d

        class HTTPException(Exception):
            def __init__(self, status_code=500, detail=''): super().__init__(detail); self.status_code, self.detail = status_code, detail
        fa.APIRouter, fa.HTTPException, fa.Request, fa.UploadFile = _Router, HTTPException, object, object
        fa.Query = fa.Form = fa.File = fa.Body = fa.Depends = (lambda *a, **k: None)
        fr.Response = fr.JSONResponse = fr.FileResponse = fr.StreamingResponse = fr.HTMLResponse = fr.PlainTextResponse = object
        sys.modules['fastapi'] = fa; sys.modules['fastapi.responses'] = fr

import notas_mv_v353 as MV  # noqa: E402
import provisao_xml_v356 as X  # noqa: E402

CID = 'company_teste'


def _db():
    db = sqlite3.connect(':memory:')
    X._tabelas(db)
    return db


def _nota_mv(num, forn, total, setor='14', lanc='100', fcod='9', tipo='NOTA FISCAL'):
    return {'lancamento': lanc, 'fornecedor_cod': fcod, 'fornecedor': forn, 'tipo': tipo, 'numero': num, 'emissao': '2026-11-10',
            'liquido': str(total), 'original': str(total), 'acrescimo': '0', 'desconto': '0', 'total': str(total), 'descricao': '',
            'observacoes': '', 'pagina': 1, 'impostos': [], 'parcelas': [], 'problemas': [], 'devolucao': False,
            'rateio': [{'perc': '100', 'valor': str(total), 'setor': setor, 'setor_nome': 'CAF', 'conta_mv': '40', 'conta_mv_nome': 'ESTOQUE',
                        'custo': '1', 'custo_nome': 'MED'}],
            'chave': f'{fcod}|{num}|NOTA FISCAL|2026-11-10|{total}'}


def _nota_xml(num, forn, total, cnpj='11111111000111', chave=None):
    return {'chave': chave or f'NFS{num}{cnpj}', 'modelo': 'NFS-e', 'numero': num, 'fornecedor': forn, 'fornecedor_cod': cnpj,
            'emissao': '2026-11-10', 'total': str(total), 'liquido': str(total), 'original': str(total), 'acrescimo': '0', 'desconto': '0',
            'descricao': 'SERVICO', 'impostos': [], 'parcelas': [], 'problemas': [], 'avisos': [], 'devolucao': False,
            'rateio': [{'perc': '100', 'valor': str(total), 'setor': '', 'setor_nome': ''}]}


def _gravar(db, mv_notas, xml_notas, so_mv=None, exportadas=()):
    db.execute('INSERT INTO notas_mv_arquivos_v353 VALUES (?,?,?,?,?,?,?,?)',
               (CID, 'sha1', 'R_NOTA_ENTRADA.pdf', '2026-11-01', '2026-11-30', len(mv_notas), json.dumps({'empresa': 'T', 'inicio': '2026-11-01', 'fim': '2026-11-30', 'notas': mv_notas}), '2026-12-08'))
    for n in xml_notas:
        db.execute('INSERT INTO notas_xml_v356 VALUES (?,?,?,?,?,?,?,?)', (CID, n['chave'], n['modelo'], n['emissao'], n['fornecedor_cod'],
                                                                         json.dumps(n), 'x.zip', '2026-12-08'))
    if so_mv is not None:
        db.execute('INSERT OR REPLACE INTO notas_mv_cfg_v353 VALUES (?,?)', (CID, json.dumps({'_so_mv': '1'} if so_mv else {})))
    for ch in exportadas:
        db.execute('INSERT INTO notas_mv_exportados_v353 VALUES (?,?,?)', (CID, ch, '2026-12-01'))


def test_par_por_nome_e_por_valor():
    db = _db()
    _gravar(db, [_nota_mv('17023', '4 BIO MEDICAMENTOS S.A', '3511.68'), _nota_mv('000812', 'SENSORIAL SAUDE', '100.00')], [])
    idx = X.indice_mv(db, CID)
    assert X.par_no_mv({'numero': '812', 'fornecedor': 'SENSORIAL SAUDE DISTRIBUIDORA LTDA', 'total': '999'}, idx)       # nome
    assert X.par_no_mv({'numero': '17023', 'fornecedor': '4BIO MEDICAMENTOS SA', 'total': Decimal('3511.68')}, idx)    # valor
    assert X.par_no_mv({'numero': '17023', 'fornecedor': '4BIO MEDICAMENTOS SA', 'total': '3511.69'}, idx) is None


def test_so_mv_deixa_fora_quem_nao_esta_no_mv_e_traz_o_setor():
    db = _db()
    _gravar(db, [_nota_mv('10', 'ALFA SERVICOS', '500.00', setor='34', tipo='NOTA FISCAL DE SERVICO')],
            [_nota_xml('10', 'ALFA SERVICOS LTDA', '500.00'), _nota_xml('11', 'BETA LTDA', '700.00', cnpj='22222222000122')], so_mv=True)
    ns = {n['numero']: n for n in X._notas(db, CID)}
    assert not ns['10'].get('ignorada') and ns['10']['rateio'][0]['setor'] == '34' and ns['10']['mv']['lancamento'] == '100'
    assert ns['11']['ignorada'] and 'Sem a mesma nota no relatório do MV' in ns['11']['motivo_fora']


def test_desligado_nao_muda_nada():
    db = _db()
    _gravar(db, [_nota_mv('10', 'ALFA SERVICOS', '500.00')], [_nota_xml('11', 'BETA LTDA', '700.00')], so_mv=False)
    ns = X._notas(db, CID)
    assert not ns[0].get('ignorada')


def test_par_ja_exportado_pelo_mv_fica_fora_e_incluir_vence():
    db = _db()
    mv = _nota_mv('10', 'ALFA SERVICOS', '500.00')
    _gravar(db, [mv, _nota_mv('99', 'OUTRO', '1.00', tipo='NOTA FISCAL DE SERVICO')], [_nota_xml('10', 'ALFA SERVICOS LTDA', '500.00'), _nota_xml('11', 'BETA LTDA', '700.00', cnpj='22222222000122')],
            so_mv=True, exportadas=[mv['chave']])
    db.execute('INSERT INTO notas_xml_ajuste_v356 VALUES (?,?,?,?)', (CID, 'NFS1122222222000122', 'incluir', '2026-12-08'))
    ns = {n['numero']: n for n in X._notas(db, CID)}
    assert ns['10']['ignorada'] and 'Já foi para o sistema contábil pelo relatório do MV' in ns['10']['motivo_fora']
    assert not ns['11'].get('ignorada')


def test_lado_mv_nota_com_xml_nao_vai_no_txt_nem_e_pendencia():
    db = _db()
    _gravar(db, [_nota_mv('10', 'ALFA SERVICOS', '500.00'), _nota_mv('12', 'GAMA', '80.00', fcod='7')],
            [_nota_xml('10', 'ALFA SERVICOS LTDA', '500.00')], so_mv=True)
    lido, notas, regras, exc, imp, exp, _ = MV._estado(db, CID, 'sha1')
    via = {n['numero']: n.get('via_xml') for n in notas}
    assert via == {'10': True, '12': False}
    ls, motivo = MV.lancamentos(notas[0], {'debito': '38', 'credito': '284'}, {})
    assert ls is None and motivo == MV.VIA_XML
    r = MV.resumo(lido, notas, regras, exc, imp, exp, {})
    assert r['via_xml'] == 1 and r['revisar'] == 1      # só a GAMA (sem regra) é pendência


def test_v3219_mes_sem_servico_no_mv_nfse_entra_pelo_xml():
    """v3.0.219: relatório do MV do mês só com NOTA FISCAL (mercadoria) não tira a NFS-e da provisão; a NF-e sem par continua fora."""
    db = _db()
    nfe = dict(_nota_xml('55', 'DELTA LTDA', '300.00', cnpj='33333333000133', chave='NFE55'), modelo='NF-e')
    _gravar(db, [_nota_mv('10', 'ALFA', '500.00')], [_nota_xml('42661', 'ARTEMP ENGENHARIA LTDA', '32000.00'), nfe], so_mv=True)
    ns = {n['numero']: n for n in X._notas(db, CID)}
    assert not ns['42661'].get('ignorada') and any('não traz notas de serviço' in a for a in ns['42661']['avisos'])
    assert ns['55']['ignorada']
    assert X.meses_servico_mv(db, CID) == set()
