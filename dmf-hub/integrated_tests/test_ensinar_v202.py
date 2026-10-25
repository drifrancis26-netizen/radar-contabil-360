"""v2.0.2 — "Ensinar a ler este arquivo": fluxo completo pela API.

Importação normal funcionando → falha habilitando a opção → mapeamento → prévia (com provas e origem) → salvar modelo
→ importação normal reutiliza o modelo → confirmação sem duplicidade → mudança de layout vai para revisão.
Também: senha × corrompido × layout, isolamento entre empresas e os PDFs da bateria de 84 casos."""
import io
import json
from pathlib import Path

import pytest
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

import ensinar_v202 as E
from hub_imports import process, RevisaoNecessaria
from test_radar_v2 import client  # noqa: F401

CNPJ = '11222333000181'


# ------------------------------------------------------------------ documentos sintéticos (layout que o Saldovera não conhece)

IDENT = ['COOPERATIVA DE CRÉDITO FICTÍCIA', 'Titular: EMPRESA TESTE LTDA    CNPJ: 11.222.333/0001-81', 'Agência: 0101    Conta: 77881-0']


def _pdf(paginas, colunas=('Dt. Movto', 'Lançamento', 'Doc.', 'Valor', 'Saldo'), rodape=True, senha=None, ident=IDENT):
    """Extrato de uma cooperativa fictícia: datas com ponto (02.09.2026), D/C separado, histórico em duas linhas,
    cabeçalho repetido em cada página e rodapé com número da página."""
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    if senha:
        from reportlab.lib import pdfencrypt
        c = canvas.Canvas(buf, pagesize=A4, encrypt=pdfencrypt.StandardEncryption(senha, canPrint=1))
    x = {'Dt. Movto': 40, 'Lançamento': 110, 'Doc.': 320, 'Valor': 430, 'Débito': 400, 'Crédito': 470, 'Saldo': 555}
    direita = {'Valor', 'Débito', 'Crédito', 'Saldo'}
    for n, (topo, linhas) in enumerate(paginas, 1):
        y = 800
        for t in list(ident) + topo:
            c.drawString(40, y, t)
            y -= 16
        y -= 8
        for col in colunas:
            (c.drawRightString if col in direita else c.drawString)(x[col], y, col)
        y -= 18
        for ln in linhas:
            if isinstance(ln, str):
                c.drawString(40, y, ln)
            else:
                for col, val in zip(colunas, ln):
                    if val:
                        if col == 'Lançamento' and '\n' in val:
                            a, b = val.split('\n')
                            c.drawString(x[col], y, a)
                            c.drawString(x[col], y - 11, b)
                        else:
                            (c.drawRightString if col in direita else c.drawString)(x[col], y, val)
                if '\n' in (ln[1] or ''):
                    y -= 11
            y -= 15
        if rodape:
            c.drawString(40, 40, f'Página {n} de {len(paginas)}')
            c.drawString(300, 40, 'Ouvidoria 0800 123 4567')
        c.showPage()
    c.save()
    return buf.getvalue()


SETEMBRO = [
    (['SALDO ANTERIOR 1.000,00'], [
        ('02.09.2026', 'PIX RECEBIDO CLIENTE ALFA', '1001', '100,00 C', '1.100,00'),
        ('03.09.2026', 'TED ENVIADA\nFORNECEDOR SUL LTDA', '2002', '250,50 D', '849,50'),
        ('05.09.2026', 'TARIFA PACOTE', '', '9,90 D', '839,60'),
    ]),
    ([], [
        ('10.09.2026', 'PIX RECEBIDO CLIENTE BETA', '1003', '500,00 C', '1.339,60'),
        ('15.09.2026', 'BOLETO ENERGIA', '3004', '39,60 D', '1.300,00'),
        'SALDO FINAL 1.300,00',
    ]),
]
OUTUBRO = [
    (['SALDO ANTERIOR 1.300,00'], [
        ('01.10.2026', 'PIX RECEBIDO CLIENTE GAMA', '1010', '700,00 C', '2.000,00'),
        ('02.10.2026', 'PAGAMENTO FOLHA\nSETEMBRO 2026', '1011', '1.200,00 D', '800,00'),
    ]),
    ([], [('20.10.2026', 'TARIFA PACOTE', '', '9,90 D', '790,10')]),
    ([], [('28.10.2026', 'PIX RECEBIDO CLIENTE ALFA', '1012', '209,90 C', '1.000,00'), 'SALDO FINAL 1.000,00']),
]
MAPA_PDF = {'cabecalho': ['Dt. Movto', 'Lançamento', 'Doc.', 'Valor', 'Saldo'], 'campos': ['data', 'descricao', 'documento', 'valor', 'saldo'],
            'multilinha': True, 'ignorar_textos': ['Página 1 de 2', 'Ouvidoria 0800 123 4567']}


@pytest.fixture
def ambiente(client):
    t, h = client
    assert t.post('/api/v3/company/a/banks', json={'name': 'Cooperativa Fictícia', 'compe': '', 'branch': '0101', 'account_number': '77881-0',
                                                   'dominio_code': '10'}, headers=h).status_code == 200
    bid = t.get('/api/v3/company/a').json()['banks'][0]['id']
    return t, h, bid


def _upload(t, h, bid, raw, nome='extrato.pdf', acao='preview', sha=None, cid='a'):
    data = {'kind': 'bank', 'bank_id': bid}
    if acao == 'preview':
        data['action'] = 'preview'
    if sha:
        data['confirmed_hash'] = sha
    return t.post(f'/api/v3/company/{cid}/upload', files={'file': (nome, raw)}, data=data, headers=h)


def _ensinar(t, h, raw, nome='extrato.pdf', tipo='bank', cid='a'):
    return t.post(f'/api/v21/company/{cid}/ensinar', files={'file': (nome, raw)}, data={'tipo': tipo}, headers=h)


# ------------------------------------------------------------------ fluxo completo do PDF

def test_fluxo_completo_pdf(ambiente):
    t, h, bid = ambiente
    # 1) importação normal continua funcionando (CSV com cabeçalho e conta)
    csv = 'CNPJ: 11.222.333/0001-81\nConta: 77881-0\nData;Histórico;Valor;Saldo\n02/09/2026;Pix;100,00;1.100,00\n03/09/2026;Tarifa;-10,00;1.090,00\n'
    ok = _upload(t, h, bid, csv.encode(), 'normal.csv')
    assert ok.status_code == 200 and len(ok.json()['rows']) == 2

    # 2) layout desconhecido: falha com código e habilita "Ensinar"
    raw = _pdf(SETEMBRO)
    r = _upload(t, h, bid, raw)
    assert r.status_code == 422
    d = r.json()['detail']
    assert d['codigo'] == 'layout' and d['pode_ensinar'] is True and d['mensagem']

    # 3) abre a sessão com o próprio arquivo: páginas, linhas com posição e sugestão de colunas
    s = _ensinar(t, h, raw).json()
    sid = s['sessao']
    assert s['formato'] == 'pdf' and len(s['paginas']) == 2
    sug = s['sugestao']
    linha = next(l for p in s['paginas'] for l in p['linhas'] if l['i'] == sug['cabecalho_linha'])
    assert [p['t'] for p in linha['pecas']] == MAPA_PDF['cabecalho']
    assert sug['campos'] == MAPA_PDF['campos']
    img = t.get(f'/api/v21/company/a/ensinar/{sid}/pagina/1')
    assert img.status_code == 200 and img.content[:4] == b'\x89PNG'

    # 4) prévia: valores, sinais (D/C), histórico em duas linhas, origem (página/posição) e provas
    p = t.post(f'/api/v21/company/a/ensinar/{sid}/previa', json={'mapa': MAPA_PDF}, headers=h).json()
    assert p['ok'], p
    L = p['leitura']
    assert [(x['data'], x['valor']) for x in L['linhas']] == [('2026-09-02', '100,00'), ('2026-09-03', '-250,50'), ('2026-09-05', '-9,90'),
                                                              ('2026-09-10', '500,00'), ('2026-09-15', '-39,60')]
    assert L['linhas'][1]['descricao'] == 'TED ENVIADA FORNECEDOR SUL LTDA'
    assert L['linhas'][0]['referencia'] == '1001' and L['linhas'][3]['origem']['pagina'] == 2
    assert L['saldo_inicial'] == '1000,00' and L['saldo_final'] == '1300,00' and L['conta'] == '77881-0' and L['prova'] == 'com_prova'
    assert not any('Página' in x['descricao'] or 'Ouvidoria' in x['descricao'] for x in L['linhas'])

    # 4b) mapeamento errado (valor e saldo trocados) não fecha: a prévia mostra o erro e não salva
    errado = dict(MAPA_PDF, campos=['data', 'descricao', 'documento', 'saldo', 'valor'])
    pe = t.post(f'/api/v21/company/a/ensinar/{sid}/previa', json={'mapa': errado}, headers=h).json()
    assert not pe['ok'] and pe['codigo'].startswith('bloqueado')
    assert t.post(f'/api/v21/company/a/ensinar/{sid}/salvar', json={'mapa': errado, 'nome': 'Errado'}, headers=h).status_code == 422
    assert t.post(f'/api/v21/company/a/ensinar/{sid}/previa', json={'mapa': dict(MAPA_PDF, campos=['data', 'data', 'documento', 'valor', 'saldo'])},
                  headers=h).status_code == 422

    # 5) salva o modelo; a importação normal passa a ler o arquivo
    sv = t.post(f'/api/v21/company/a/ensinar/{sid}/salvar', json={'mapa': MAPA_PDF, 'nome': 'Cooperativa Fictícia — conta corrente'}, headers=h)
    assert sv.status_code == 200 and sv.json()['salvo']
    import hub_api
    modelo = json.loads(next((Path(hub_api.STORE) / 'layouts').glob('ensinado-*.json')).read_text(encoding='utf-8'))
    assert modelo['modo'] == 'mapa' and 'EMPRESA TESTE' not in json.dumps(modelo) and '77881' not in json.dumps(modelo)
    pv = _upload(t, h, bid, raw)
    assert pv.status_code == 200, pv.text
    assert len(pv.json()['rows']) == 5 and pv.json()['metadata']['layout']['origem'] == 'ensinada'

    # 6) confirmação: grava uma vez; repetir não duplica; original preservado
    sha = pv.json()['sha256']
    c1 = _upload(t, h, bid, raw, acao='salvar', sha=sha).json()
    c2 = _upload(t, h, bid, raw, acao='salvar', sha=sha).json()
    assert c1['saved'] and not c1['duplicate'] and c2['duplicate'] and c2['upload_id'] == c1['upload_id']
    from hub_api import STORE, _db
    assert (Path(STORE) / 'uploads' / 'a' / f'{sha}.bin').read_bytes() == raw
    with _db() as db:
        assert db.execute("SELECT COUNT(*) FROM uploads WHERE company_id='a' AND kind='bank'").fetchone()[0] == 1

    # 7) reutilização: outro mês, 3 páginas, rodapé "Página 2 de 3" — aplicado sozinho
    out = _pdf(OUTUBRO)
    r2 = _upload(t, h, bid, out)
    assert r2.status_code == 200, r2.text
    assert [(x['data'], x['valor']) for x in r2.json()['rows']] == [('2026-10-01', '700,00'), ('2026-10-02', '-1200,00'), ('2026-10-20', '-9,90'),
                                                                    ('2026-10-28', '209,90')]
    assert r2.json()['rows'][1]['descricao'] == 'PAGAMENTO FOLHA SETEMBRO 2026'

    # 8) mudança de layout: o banco trocou "Valor" por "Débito"/"Crédito" → revisão, nunca leitura aproximada
    novo = [(top, [ln if isinstance(ln, str) else (ln[0], ln[1], ln[2], ln[3][:-2] if ln[3].endswith('D') else '', ln[3][:-2] if ln[3].endswith('C') else '', ln[4])
                   for ln in linhas]) for top, linhas in SETEMBRO]
    mudou = _pdf(novo, colunas=('Dt. Movto', 'Lançamento', 'Doc.', 'Débito', 'Crédito', 'Saldo'))
    r3 = _upload(t, h, bid, mudou)
    assert r3.status_code == 422 and r3.json()['detail']['codigo'] == 'layout_mudou' and r3.json()['detail']['pode_ensinar']
    assert 'Cooperativa Fictícia' in r3.json()['detail']['mensagem']


def test_modelo_tambem_confere_saldo_ao_reutilizar(ambiente):
    t, h, bid = ambiente
    raw = _pdf(SETEMBRO)
    sid = _ensinar(t, h, raw).json()['sessao']
    assert t.post(f'/api/v21/company/a/ensinar/{sid}/salvar', json={'mapa': MAPA_PDF, 'nome': 'Coop'}, headers=h).status_code == 200
    ruim = [(SETEMBRO[0][0], SETEMBRO[0][1]), ([], [SETEMBRO[1][1][0], ('15.09.2026', 'BOLETO ENERGIA', '3004', '39,60 D', '1.299,00'),
                                                     'SALDO FINAL 1.299,00'])]
    r = _upload(t, h, bid, _pdf(ruim))
    assert r.status_code == 422 and 'não fecha' in r.json()['detail']['mensagem']


# ------------------------------------------------------------------ erros que ensinar NÃO resolve

def test_senha_corrompido_e_imagem_tem_mensagens_proprias(ambiente):
    t, h, bid = ambiente
    r = _upload(t, h, bid, _pdf(SETEMBRO, senha='1234'))
    assert r.status_code == 422 and r.json()['detail']['codigo'] == 'senha' and not r.json()['detail']['pode_ensinar']
    r = _upload(t, h, bid, b'%PDF-1.4\n%%%% isto nao e um pdf de verdade')
    assert r.json()['detail']['codigo'] == 'corrompido' and not r.json()['detail']['pode_ensinar']
    r = _upload(t, h, bid, b'PK\x03\x04quebrado', 'x.xlsx')
    assert r.json()['detail']['codigo'] == 'corrompido'
    r = _upload(t, h, bid, b'\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1' + b'\0' * 600, 'x.xlsx')
    assert r.json()['detail']['codigo'] == 'senha'
    assert _ensinar(t, h, _pdf(SETEMBRO, senha='1234')).json()['detail']['codigo'] == 'senha'


def test_erro_interno_nao_vaza_e_nao_grava(ambiente, monkeypatch):
    t, h, bid = ambiente
    import hub_imports
    monkeypatch.setattr(hub_imports, '_process_sem_cache', lambda *a: 1 / 0)
    t.raise_server_exceptions = False
    r = _upload(t, h, bid, b'Data;Valor\n01/09/2026;1,00\n', 'novo.csv')
    assert r.status_code == 500 and r.json()['detail']['codigo'] == 'interno' and 'ZeroDivision' not in r.text
    from hub_api import _db
    with _db() as db:
        db.execute('CREATE TABLE IF NOT EXISTS uploads (id TEXT)')
        assert db.execute("SELECT COUNT(*) FROM uploads WHERE company_id='a'").fetchone()[0] == 0


def test_classificacao_dos_erros():
    from importador_universal import Bloqueado, ArquivoIlegivel
    assert E.classificar(RevisaoNecessaria('x', 'layout'))['pode_ensinar']
    assert E.classificar(RevisaoNecessaria('x', 'layout_mudou'))['pode_ensinar']
    assert not E.classificar(RevisaoNecessaria('x', 'ocr'))['pode_ensinar']
    assert not E.classificar(RevisaoNecessaria('x', 'previsto'))['pode_ensinar']
    assert E.classificar(Bloqueado('x', 'prova'))['pode_ensinar']
    assert not E.classificar(Bloqueado('x', 'identidade'))['pode_ensinar']
    assert not E.classificar(ArquivoIlegivel('x', 'senha'))['pode_ensinar']
    assert E.classificar(ValueError('Extrato PDF não reconhecido.'))['pode_ensinar']
    assert not E.classificar(ValueError('Conta diferente'))['pode_ensinar']
    assert E.classificar(KeyError('x'))['codigo'] == 'interno'


def test_regra_de_ignorar_vale_para_outras_paginas():
    import re
    rx = re.compile(E.regra_ignorar('Página 1 de 2'), re.I)
    assert rx.match('Página 12 de 30') and not rx.match('Página 1 de 2 SALDO 1.000,00 extra')
    assert re.compile(E.regra_ignorar('Emitido em 01/10/2026 10:22'), re.I).match('Emitido em 03/11/2026 09:01')


# ------------------------------------------------------------------ isolamento entre empresas

def test_sessao_de_uma_empresa_nao_abre_em_outra(ambiente):
    t, h, bid = ambiente
    assert t.post('/api/v3/company', json={'company_id': 'b', 'cnpj': '11444777000161', 'name': 'OUTRA LTDA'}, headers=h).status_code == 200
    sid = _ensinar(t, h, _pdf(SETEMBRO)).json()['sessao']
    assert t.post(f'/api/v21/company/b/ensinar/{sid}/previa', json={'mapa': MAPA_PDF}, headers=h).status_code == 404
    assert t.get(f'/api/v21/company/b/ensinar/{sid}/pagina/1').status_code == 404
    # o arquivo é da empresa A: ensinar na B mostra a prévia, mas o titular não confere e não salva
    sid_b = _ensinar(t, h, _pdf(SETEMBRO), cid='b').json()['sessao']
    pb = t.post(f'/api/v21/company/b/ensinar/{sid_b}/previa', json={'mapa': MAPA_PDF}, headers=h).json()
    assert not pb['ok'] and pb['codigo'] == 'identidade'
    assert t.post(f'/api/v21/company/b/ensinar/{sid_b}/salvar', json={'mapa': MAPA_PDF, 'nome': 'Coop'}, headers=h).status_code == 409
    assert t.post('/api/v21/company/a/ensinar/' + 'f' * 32 + '/previa', json={'mapa': MAPA_PDF}, headers=h).status_code == 404
    assert t.post('/api/v21/company/a/ensinar/../x/previa', json={'mapa': MAPA_PDF}, headers=h).status_code in (404, 422)
    assert t.post(f'/api/v21/company/a/ensinar/{sid}/previa', json={'mapa': MAPA_PDF}).status_code == 403     # sem CSRF


# ------------------------------------------------------------------ planilha / CSV

def test_fluxo_csv_com_cabecalho_desconhecido(ambiente):
    t, h, bid = ambiente
    csv = ('CNPJ: 11.222.333/0001-81\nConta: 77881-0\nQuando;O que;Quanto;Acumulado\nSALDO ANTERIOR;;;1.000,00\n02/09/2026;Pix cliente;100,00;1.100,00\n'
           '03/09/2026;Tarifa;-10,00;1.090,00\n')
    r = _upload(t, h, bid, csv.encode(), 'coop.csv')
    assert r.status_code == 422 and r.json()['detail']['pode_ensinar']
    s = _ensinar(t, h, csv.encode(), 'coop.csv').json()
    assert s['formato'] == 'tabela' and s['abas'][0]['linhas'][2] == ['Quando', 'O que', 'Quanto', 'Acumulado']
    mapa = {'cabecalho': ['Quando', 'O que', 'Quanto', 'Acumulado'], 'campos': ['data', 'descricao', 'valor', 'saldo']}
    p = t.post(f'/api/v21/company/a/ensinar/{s["sessao"]}/previa', json={'mapa': mapa}, headers=h).json()
    assert p['ok'], p
    assert [(x['data'], x['valor']) for x in p['leitura']['linhas']] == [('2026-09-02', '100,00'), ('2026-09-03', '-10,00')]
    assert p['leitura']['linhas'][0]['origem']['linha_arquivo'] == 5
    assert t.post(f'/api/v21/company/a/ensinar/{s["sessao"]}/salvar', json={'mapa': mapa, 'nome': 'Coop CSV'}, headers=h).status_code == 200
    assert _upload(t, h, bid, csv.encode(), 'coop.csv').status_code == 200
    # outro mês, mesmas colunas em outra ordem no arquivo → o modelo acha pelos rótulos
    out = 'CNPJ: 11.222.333/0001-81\nConta: 77881-0\nO que;Quando;Acumulado;Quanto\n;SALDO ANTERIOR;1.090,00;\nPix;01/10/2026;1.190,00;100,00\n'
    r2 = _upload(t, h, bid, out.encode(), 'coop10.csv')
    assert r2.status_code == 200 and r2.json()['rows'][0]['valor'] == '100,00'
    # coluna renomeada → layout mudou
    mud = csv.replace('Quanto;Acumulado', 'Quantia R;Acumulado')
    r3 = _upload(t, h, bid, mud.encode(), 'coop11.csv')
    assert r3.status_code == 422 and r3.json()['detail']['codigo'] == 'layout_mudou'


BATERIA = Path(__file__).resolve().parents[2] / 'tests' / 'fixtures_universais'


@pytest.mark.skipif(not (BATERIA / 'EXTRATOS').exists(), reason='bateria de 84 casos não está nesta cópia')
def test_c09_sem_cabecalho_da_bateria(client):
    """C09 vai para revisão (sem cabeçalho). Ensinado, o arquivo é lido com os sinais do próprio arquivo; arquivo com
    uma coluna a mais vai para revisão. O C09 não traz a conta: a importação continua bloqueada na identidade."""
    t, h = client
    raw = (BATERIA / 'EXTRATOS' / 'CSV' / 'C09_sem_cabecalho.csv').read_bytes()
    with pytest.raises(RevisaoNecessaria):
        process(raw, 'c09.csv', 'bank')
    s = _ensinar(t, h, raw, 'c09.csv').json()
    assert s['abas'][0]['sugestao'] is None and s['abas'][0]['colunas'] == 4
    mapa = {'cabecalho': None, 'campos': ['data', 'documento', 'descricao', 'valor']}
    p = t.post(f'/api/v21/company/a/ensinar/{s["sessao"]}/previa', json={'mapa': mapa}, headers=h).json()
    assert p['ok'] and p['leitura']['linhas'][0] == {**p['leitura']['linhas'][0], 'data': '2026-09-01', 'valor': '12500,00', 'referencia': 'NF1001'}
    assert p['leitura']['prova'] == 'sem_prova' and any('não tem saldo nem totais' in a for a in p['leitura']['avisos'])
    n = len(p['leitura']['linhas'])
    assert n == len([l for l in raw.decode('utf-8-sig').splitlines() if l.strip()])
    assert t.post(f'/api/v21/company/a/ensinar/{s["sessao"]}/salvar', json={'mapa': mapa, 'nome': 'Sem cabeçalho'}, headers=h).status_code == 200
    import hub_imports
    hub_imports._CACHE.clear()
    assert len(process(raw, 'c09.csv', 'bank')['rows']) == n
    extra = '\n'.join(l + ';X' for l in raw.decode('utf-8-sig').splitlines() if l.strip()).encode()
    with pytest.raises(RevisaoNecessaria) as e:
        process(extra, 'c09b.csv', 'bank')
    assert e.value.codigo == 'layout_mudou'


@pytest.mark.skipif(not (BATERIA / 'EXTRATOS').exists(), reason='bateria de 84 casos não está nesta cópia')
def test_motor_de_modelos_nos_pdfs_da_bateria():
    """Para cada PDF da bateria: a sugestão de colunas, aplicada como modelo, dá as MESMAS datas e valores do importador
    normal; os casos de bloqueio/revisão continuam bloqueados (duas contas, saldo final errado, total incoerente, previsto)."""
    gab = {x['arquivo']: x for x in json.loads((BATERIA / 'GABARITO' / 'gabarito_completo.json').read_text(encoding='utf-8'))['testes']}
    vistos = 0
    for f in sorted((BATERIA / 'EXTRATOS' / 'PDF').glob('*.pdf')) + sorted((BATERIA / 'FINANCEIROS' / 'PDF').glob('*.pdf')):
        g = gab[str(f.relative_to(BATERIA))]
        raw = f.read_bytes()
        try:
            est = E.estrutura_pdf(raw)
        except RevisaoNecessaria as e:
            assert e.codigo == 'ocr' and g['politica'] == 'review'
            continue
        s = est['sugestao']
        linha = next(l for p in est['paginas'] for l in p['linhas'] if l['i'] == s['cabecalho_linha'])
        modelo = E.montar_modelo(E.limpar_mapa({'cabecalho': [p['t'] for p in linha['pecas']], 'campos': s['campos'], 'multilinha': True}, 'pdf'),
                                 g['tipo'], 'teste')
        if g['politica'] == 'accept':
            r = E.aplicar_modelo(modelo, raw)
            normal = process(raw, f.name, g['tipo'])
            assert [(x['data'], x['valor']) for x in r['rows']] == [(x['data'], x['valor']) for x in normal['rows']], f.name
            vistos += 1
        elif g['id'] != 'T015':           # T015: titular de outra empresa, barrado na conferência da empresa (fora do motor)
            with pytest.raises(ValueError):
                E.aplicar_modelo(modelo, raw)
    assert vistos >= 20


def test_financeiro_falha_ensina_e_reutiliza(client):
    t, h = client
    csv = ('CNPJ: 11.222.333/0001-81\nQuando pagou;Quem;Nosso nº;Quanto saiu;Quanto entrou\n'
           '02/09/2026;Fornecedor Sul;A1;250,50;\n03/09/2026;Cliente Alfa;A2;;1.000,00\nTOTAL DE SAÍDAS: 250,50\n')
    r = t.post('/api/v7/company/a/finance/inspect', files={'file': ('fin.csv', csv.encode())}, headers=h).json()
    assert r['valid'] is False and r['pode_ensinar'] and r['codigo'] in ('layout', 'ambiguo')
    s = _ensinar(t, h, csv.encode(), 'fin.csv', 'finance').json()
    mapa = {'cabecalho': ['Quando pagou', 'Quem', 'Nosso nº', 'Quanto saiu', 'Quanto entrou'],
            'campos': ['data', 'descricao', 'documento', 'debito', 'credito']}
    p = t.post(f'/api/v21/company/a/ensinar/{s["sessao"]}/previa', json={'mapa': mapa}, headers=h).json()
    assert p['ok'] and [(x['data'], x['valor'], x['documento']) for x in p['leitura']['linhas']] == [('2026-09-02', '-250,50', 'A1'), ('2026-09-03', '1000,00', 'A2')]
    # total impresso conferido: com as colunas trocadas a soma das saídas não fecha
    trocado = dict(mapa, campos=['data', 'descricao', 'documento', 'credito', 'debito'])
    assert not t.post(f'/api/v21/company/a/ensinar/{s["sessao"]}/previa', json={'mapa': trocado}, headers=h).json()['ok']
    assert t.post(f'/api/v21/company/a/ensinar/{s["sessao"]}/salvar', json={'mapa': mapa, 'nome': 'ERP X pagos'}, headers=h).status_code == 200
    r = t.post('/api/v7/company/a/finance/inspect', files={'file': ('fin.csv', csv.encode())}, headers=h).json()
    assert r['valid'] and r['rows_count'] == 2
    # um modelo de financeiro não é usado para extrato
    assert E.tentar_modelos(csv.encode(), 'fin.csv', 'bank') is None


def test_tentativa_que_falha_nao_grava_nada(ambiente):
    t, h, bid = ambiente
    raw = _pdf(SETEMBRO)
    for _ in range(3):
        assert _upload(t, h, bid, raw, acao='salvar', sha='x' * 64).status_code == 422
    sid = _ensinar(t, h, raw).json()['sessao']
    errado = dict(MAPA_PDF, campos=['data', 'descricao', 'documento', 'saldo', 'valor'])
    assert t.post(f'/api/v21/company/a/ensinar/{sid}/salvar', json={'mapa': errado, 'nome': 'Errado'}, headers=h).status_code == 422
    import hub_api
    from hub_api import _db
    assert not list((Path(hub_api.STORE) / 'layouts').glob('ensinado-*.json'))
    assert not (Path(hub_api.STORE) / 'uploads' / 'a').exists() or not list((Path(hub_api.STORE) / 'uploads' / 'a').iterdir())
    with _db() as db:
        n = db.execute("SELECT name FROM sqlite_master WHERE name='uploads'").fetchone()
        assert not n or db.execute("SELECT COUNT(*) FROM uploads WHERE company_id='a'").fetchone()[0] == 0
