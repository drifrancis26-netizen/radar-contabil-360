"""v3.0.220 — testes das melhorias aprovadas (dados fictícios, SQLite em memória).

M-5: falha de leitura do MV é restritiva (nota fica fora, com aviso).
M-7: pareamento MV×XML por CNPJ; 1ª palavra curta não colide com ''.
M-4: conta de pendências por empresa (909 Rancho / 1180 Longevus).
M-6: avisos de plano de contas da Longevus (não bloqueiam).
M-11: exportação XLSX do MV usa Decimal, não float.
M-1/M-2: vigia — versao.txt, recusa de downgrade, SHA-256.
"""
import hashlib
import json
import os
import sqlite3
import sys
import tempfile
import types
import zipfile
from decimal import Decimal
from pathlib import Path

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(AQUI))

if 'fastapi' not in sys.modules:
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
CNPJ_LONGEVUS = '56228293000113'


def _db():
    db = sqlite3.connect(':memory:')
    X._tabelas(db)
    db.execute('CREATE TABLE IF NOT EXISTS companies (company_id TEXT PRIMARY KEY, cnpj TEXT NOT NULL, name TEXT NOT NULL, created_at TEXT NOT NULL)')
    return db


def _nota_mv(num, forn, total, fcod='9', tipo='NOTA FISCAL'):
    return {'lancamento': '100', 'fornecedor_cod': fcod, 'fornecedor': forn, 'tipo': tipo, 'numero': num, 'emissao': '2026-11-10',
            'liquido': str(total), 'original': str(total), 'acrescimo': '0', 'desconto': '0', 'total': str(total), 'descricao': '',
            'observacoes': '', 'pagina': 1, 'impostos': [], 'parcelas': [], 'problemas': [], 'devolucao': False,
            'rateio': [{'perc': '100', 'valor': str(total), 'setor': '14', 'setor_nome': 'CAF', 'conta_mv': '40', 'conta_mv_nome': 'ESTOQUE',
                        'custo': '1', 'custo_nome': 'MED'}],
            'chave': f'{fcod}|{num}|NOTA FISCAL|2026-11-10|{total}'}


def _nota_xml(num, forn, total, cnpj='11111111000111', chave=None):
    return {'chave': chave or f'NFS{num}{cnpj}', 'modelo': 'NFS-e', 'numero': num, 'fornecedor': forn, 'fornecedor_cod': cnpj,
            'emissao': '2026-11-10', 'total': str(total), 'liquido': str(total), 'original': str(total), 'acrescimo': '0', 'desconto': '0',
            'descricao': 'SERVICO', 'impostos': [], 'parcelas': [], 'problemas': [], 'avisos': [], 'devolucao': False,
            'rateio': [{'perc': '100', 'valor': str(total), 'setor': '', 'setor_nome': ''}]}


def _gravar(db, mv_notas, xml_notas, so_mv=True):
    db.execute('INSERT INTO notas_mv_arquivos_v353 VALUES (?,?,?,?,?,?,?,?)',
               (CID, 'sha1', 'R_NOTA_ENTRADA.pdf', '2026-11-01', '2026-11-30', len(mv_notas), json.dumps({'empresa': 'T', 'inicio': '2026-11-01', 'fim': '2026-11-30', 'notas': mv_notas}), '2026-12-08'))
    for n in xml_notas:
        db.execute('INSERT INTO notas_xml_v356 VALUES (?,?,?,?,?,?,?,?)', (CID, n['chave'], n['modelo'], n['emissao'], n['fornecedor_cod'],
                                                                         json.dumps(n), 'x.zip', '2026-12-08'))
    db.execute('INSERT OR REPLACE INTO notas_mv_cfg_v353 VALUES (?,?)', (CID, json.dumps({'_so_mv': '1'} if so_mv else {})))


def test_palavra_curta_nao_colide_com_vazio():
    assert X._palavra('4 BIO MEDICAMENTOS') == '4'
    assert X._palavra('AB LTDA') == 'AB'
    assert X._palavra('') == ''
    assert X._palavra('SÓLIDES') == 'SOLIDES'


def test_par_por_cnpj_vence_nome_diferente():
    db = _db()
    _gravar(db, [_nota_mv('10', 'NOME TOTALMENTE DIFERENTE', '500.00', fcod='77777777000177')],
            [_nota_xml('10', 'OUTRO NOME LTDA', '999.99', cnpj='77777777000177')], so_mv=True)
    idx = X.indice_mv(db, CID)
    assert X.par_no_mv({'numero': '10', 'fornecedor': 'OUTRO NOME LTDA', 'fornecedor_cod': '77777777000177', 'total': '999.99'}, idx) is not None


def test_colisao_registrada_e_nao_silenciosa():
    db = _db()
    _gravar(db, [_nota_mv('10', 'ALFA', '500.00', fcod='1'), _nota_mv('10', 'ALFA', '500.00', fcod='2')],
            [], so_mv=False)
    X.indice_mv(db, CID)
    assert len(X.indice_mv.colisoes) >= 1


def test_mv_ilegivel_e_restritivo():
    """M-5: relatório do MV ilegível -> NFS-e sem par fica FORA (não entra pelo XML)."""
    db = _db()
    db.execute('INSERT INTO notas_mv_arquivos_v353 VALUES (?,?,?,?,?,?,?,?)',
               (CID, 'sha1', 'R.pdf', '2026-11-01', '2026-11-30', 1, 'isto nao e json', '2026-12-08'))
    db.execute('INSERT INTO notas_xml_v356 VALUES (?,?,?,?,?,?,?,?)', (CID, 'NFS42661', 'NFS-e', '2026-11-10', '11111111000111',
               json.dumps(_nota_xml('42661', 'ARTEMP ENGENHARIA LTDA', '32000.00', chave='NFS42661')), 'x.zip', '2026-12-08'))
    db.execute('INSERT OR REPLACE INTO notas_mv_cfg_v353 VALUES (?,?)', (CID, json.dumps({'_so_mv': '1'})))
    ns = {n['numero']: n for n in X._notas(db, CID)}
    assert ns['42661']['ignorada'] and 'Não foi possível ler o relatório do MV' in ns['42661']['motivo_fora']
    assert X._MV_ERROS


def test_conta_pendencias_longevus_1180_e_rancho_909():
    import pendencias_909_v3211 as P
    db = _db()
    db.execute("INSERT INTO companies VALUES (?,?,?,?)", ('company_longevus', CNPJ_LONGEVUS, 'REDE LONGEVUS DE SAUDE LTDA', '2026-12-08'))
    db.execute("INSERT INTO companies VALUES (?,?,?,?)", ('company_rancho', '36442779000142', 'RANCHO DO CUPIM LAURO LTDA', '2026-12-08'))
    assert P._conta_pendencias(db, 'company_longevus') == '1180'
    assert P._conta_pendencias(db, 'company_rancho') == '909'
    # configuração explícita vence o padrão
    db.execute("INSERT INTO pendencias_conta_v3220 VALUES (?,?,?)", ('company_rancho', '1180', '2026-12-08'))
    assert P._conta_pendencias(db, 'company_rancho') == '1180'


def test_avisos_longevus_nao_bloqueiam():
    import contas_novas_v358 as CN
    todas = {'100': ('2.1.1.03.02', 'A', 'ADIANTAMENTO A FORNECEDOR', False),
             '200': ('2.1.3.01.001', 'A', 'FORNECEDOR XYZ', False)}
    avisos = CN._avisos_longevus(todas, '2.1.3.01.002', 'FORNECEDOR XYZ')
    assert any('uma conta de passivo por fornecedor' in a for a in avisos)
    assert any('2.1.3.01' in a for a in avisos)
    avisos2 = CN._avisos_longevus(todas, '2.1.2.01.001', 'ADIANTAMENTO AO FORNECEDOR')
    assert any('2.1.1.03.02' in a for a in avisos2)
    assert CN._avisos_longevus(todas, '1.1.1.01.001', 'CAIXA') == []


def test_planilha_mv_usa_decimal():
    from openpyxl import load_workbook
    import io
    nota = {'emissao': '2026-11-10', 'devolucao': False}
    linhas = [(nota, [{'lado': 'D', 'conta': '515', 'valor': Decimal('3511.68'), 'hist': 'TESTE', 'cc': ''},
                       {'lado': 'C', 'conta': '506', 'valor': Decimal('3511.68'), 'hist': 'TESTE', 'cc': ''}])]
    buf = MV.planilha(linhas)
    ws = load_workbook(io.BytesIO(buf)).active
    valor = ws.cell(row=2, column=4).value
    # o openpyxl lê o número de volta como float; o que a v3.0.220 garante é que o valor gravado
    # é exato em 2 casas e que o código não usa float() (Decimal -> número do Excel).
    assert Decimal(str(valor)) == Decimal('3511.68')
    src = Path(MV.__file__).read_text(encoding='utf-8')
    trecho = src[src.index('def planilha'):src.index('# ------------------------------------------------------------------ guardar')]
    assert 'float(d[0]' not in trecho and "float(l['valor'])" not in trecho


def test_vigia_recusa_downgrade_e_confere_hash():
    import importlib.util
    spec = importlib.util.spec_from_file_location('vigia220', os.path.join(os.path.dirname(AQUI), 'vigia_saldovera.py'))
    vigia = importlib.util.module_from_spec(spec)
    # vigia importa continuidade_v3185 no topo: carrega do diretório do módulo
    spec.loader.exec_module(vigia)
    with tempfile.TemporaryDirectory() as tmp:
        raiz = Path(tmp)
        (raiz / 'atualizacao').mkdir()
        vigia.RAIZ = raiz; vigia.PASTA = raiz / 'atualizacao'; vigia.APLICADOS = raiz / 'atualizacao' / 'aplicados'
        vigia.LOG = raiz / 'atualizacao' / 'vigia.log'; vigia.STATUS = raiz / 'atualizacao' / 'status.json'
        vigia.VERSAO_ARQ = raiz / 'versao.txt'
        (raiz / 'versao.txt').write_text('3.0.219\n', encoding='utf-8')
        # pacote 218 (downgrade) deve ser recusado
        z218 = raiz / 'p218.zip'
        with zipfile.ZipFile(z218, 'w') as z:
            z.writestr('Saldovera_v3.0.218/server.py', 'x')
            z.writestr('Saldovera_v3.0.218/ATUALIZACAO_v3_0_218_LEIA_PRIMEIRO.txt', 'v3.0.218')
        try:
            vigia.conferir_zip(z218, '3.0.219')
            raise AssertionError('downgrade deveria ser recusado')
        except ValueError as e:
            assert 'downgrade recusado' in str(e)
        # pacote 220 com SHA256.txt correto deve passar; com hash errado, recusar
        z220 = raiz / 'p220.zip'
        with zipfile.ZipFile(z220, 'w') as z:
            z.writestr('Saldovera_v3.0.220/server.py', 'x')
            z.writestr('Saldovera_v3.0.220/ATUALIZACAO_v3_0_220_LEIA_PRIMEIRO.txt', 'v3.0.220')
        sha = hashlib.sha256(z220.read_bytes()).hexdigest()
        (raiz / 'p220.zip.sha256').write_text(sha + '\n', encoding='utf-8')
        versao, sha2 = vigia.conferir_zip(z220, '3.0.219')
        assert versao == '3.0.220' and sha2 == sha
        # sidecar com hash errado -> recusado
        (raiz / 'p220.zip.sha256').write_text('0' * 64 + '\n', encoding='utf-8')
        try:
            vigia.conferir_zip(z220, '3.0.219')
            raise AssertionError('hash divergente deveria ser recusado')
        except ValueError as e:
            assert 'SHA-256' in str(e)
        # versao.txt é a fonte única
        assert vigia.ler_versao_registrada() == '3.0.219'
        assert vigia.versao_atual() == '3.0.219'


def test_verificar_dependencias_confere_os_8_modulos():
    import verificar_dependencias as VD
    assert set(VD.MODULES) == {'fastapi', 'uvicorn', 'multipart', 'pdfplumber', 'openpyxl', 'pyotp', 'segno', 'httpx'}
