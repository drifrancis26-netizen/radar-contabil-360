"""v3.0.176 — Bens do imobilizado para o Patrimônio do sistema contábil (Cadastro de Bens - Tabela PMBEM 1.1, leiaute 111).

Lista os itens das notas (XML) do período que foram classificados em conta do imobilizado e gera:
  - o TXT de bens no leiaute PMBEM (81 campos, ponto e vírgula, decimal com vírgula, datas dd/mm/aaaa, Windows-1252, CRLF),
    um bem por unidade física, igual ao arquivo já importado no sistema contábil;
  - a planilha de conferência (bem a bem e total por conta, para bater com o Razão).

Nada é lançado. O que é imobilizado vem da classificação feita nas Provisões; quais contas contam, e para qual conta
patrimonial do sistema contábil cada uma vai, é configuração da empresa (não há conta fixa no código).
"""
import io
import json
import re
import unicodedata
from datetime import date, datetime, timezone
from decimal import Decimal, ROUND_HALF_UP

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import Response

router = APIRouter(prefix='/api/v3176', tags=['bens do imobilizado'])
Z = Decimal('0')
CAMPOS = 81
MAX_UNIDADES = 1000        # item com mais unidades que isso vira um bem só (lote), com aviso
# posições (base 0) conferidas no arquivo importado na Domínio em 18/11/2026
_FIXOS = {9: 'B', 10: 'I', 12: 'N', 26: '0,00', 27: '0,00', 29: 'N', 30: 'N', 31: 'S', 32: 'N', 34: 'N', 49: 'T',
          52: 'N', 53: 'N', 55: 'N', 57: 'N', 58: 'N', 59: 'N', 80: '2'}


def _tabelas(db):
    db.execute('CREATE TABLE IF NOT EXISTS bens_cfg_v3176 (company_id TEXT PRIMARY KEY, dados TEXT NOT NULL)')
    db.execute('''CREATE TABLE IF NOT EXISTS bens_gerados_v3176 (company_id TEXT NOT NULL, ident TEXT NOT NULL, codigo INTEGER,
        gerado_em TEXT, PRIMARY KEY(company_id, ident))''')


def config(db, cid):
    _tabelas(db)
    r = db.execute('SELECT dados FROM bens_cfg_v3176 WHERE company_id=?', (cid,)).fetchone()
    c = json.loads(r[0]) if r else {}
    return {'empresa': str(c.get('empresa') or ''), 'proximo': int(c.get('proximo') or 1),
            'contas': {str(k): str(v) for k, v in (c.get('contas') or {}).items() if str(k).strip() and str(v).strip()}}


def salvar_config(db, cid, o):
    _tabelas(db)
    emp = re.sub(r'\D', '', str(o.get('empresa') or ''))
    try:
        prox = int(o.get('proximo') or 1)
    except (TypeError, ValueError):
        raise HTTPException(422, 'O próximo código do bem precisa ser um número.')
    if prox < 1:
        raise HTTPException(422, 'O próximo código do bem começa em 1.')
    contas = {}
    for k, v in (o.get('contas') or {}).items():
        k, v = re.sub(r'\D', '', str(k)), re.sub(r'\D', '', str(v))
        if k and v:
            contas[k] = v
    c = {'empresa': emp, 'proximo': prox, 'contas': contas}
    db.execute('INSERT INTO bens_cfg_v3176 VALUES (?,?) ON CONFLICT(company_id) DO UPDATE SET dados=excluded.dados',
               (cid, json.dumps(c, ensure_ascii=False)))
    return config(db, cid)


def _ascii(t, lim=60):
    t = ''.join(ch for ch in unicodedata.normalize('NFD', str(t or '')) if not unicodedata.combining(ch))
    t = re.sub(r'[;\r\n\t]+', ' ', t.upper())
    return re.sub(r'\s+', ' ', t.encode('ascii', 'ignore').decode()).strip()[:lim]


def _br(v):
    return f'{Decimal(str(v)).quantize(Decimal("0.01"), ROUND_HALF_UP):.2f}'.replace('.', ',')


def _dmy(iso):
    return f'{iso[8:10]}/{iso[5:7]}/{iso[:4]}' if iso and len(iso) >= 10 else ''


def _unidades(valor, qtd):
    """Divide o valor do item pelas unidades; a sobra de centavos fica na última (como no arquivo já importado)."""
    q = Decimal(str(qtd or 0))
    n = int(q) if q == q.to_integral_value() and 1 <= q <= MAX_UNIDADES else 1
    cada = (valor / n).quantize(Decimal('0.01'), ROUND_HALF_UP)
    vals = [cada] * n
    vals[-1] = valor - cada * (n - 1)
    return vals


def coletar(db, cid, inicio, fim):
    """Bens do período: {'bens': [...], 'avisos': [...], 'config': {...}}. Só leitura."""
    import provisao_xml_v356 as PX
    import notas_mv_v353 as MV
    cfg = config(db, cid)
    contas = cfg['contas']
    lido, notas, regras, exc, imp, exp = PX._estado(db, cid)
    plano = MV._plano(db, cid)
    ja = dict(db.execute('SELECT ident,codigo FROM bens_gerados_v3176 WHERE company_id=?', (cid,)))
    bens, avisos = [], []
    for n in sorted((n for n in notas if inicio <= (n.get('emissao') or '') <= fim), key=lambda n: (n['emissao'], str(n['numero']))):
        if n.get('devolucao') or n.get('cancelada') or n.get('ignorada'):
            continue
        regra = MV._regra_da_nota(n, regras, exc)
        setor = regra.get('setor') or ((n.get('rateio') or [{}])[0].get('setor') or '')
        nf = re.sub(r'\D', '', str(n.get('numero') or '')).lstrip('0') or '0'
        itens = n.get('itens') or []
        usa_itens = bool(itens) and all('parte' in i for i in itens)
        linhas = []
        if usa_itens:
            for i in itens:
                conta = regra.get('debito') if regra.get('_excecao') else (i.get('conta') or regra.get('debito'))
                linhas.append((str(i.get('n') or len(linhas) + 1), i.get('produto') or '', Decimal(str(i['parte'])), i.get('quantidade'), conta))
        else:
            linhas.append(('1', (itens[0].get('produto') if len(itens) == 1 else '') or n.get('descricao') or n.get('fornecedor') or '',
                           Decimal(str(n['total'])), 1, regra.get('debito')))
            if len(itens) > 1 and str(regra.get('debito') or '') in contas:
                avisos.append(f'NF {nf} ({n.get("fornecedor", "")}): a nota inteira está numa conta do imobilizado, sem divisão por item; '
                              'saiu como um bem só. Confira a descrição.')
        for num, prod, valor, qtd, conta in linhas:
            conta = str(conta or '')
            if conta not in contas or valor <= 0:
                continue
            vals = _unidades(valor, qtd)
            if len(vals) == 1 and Decimal(str(qtd or 1)) > 1:
                avisos.append(f'NF {nf}, item {num}: quantidade {qtd} não é um número inteiro de unidades (ou passa de {MAX_UNIDADES}); saiu como um bem só.')
            for k, v in enumerate(vals, 1):
                ident = f'{nf}-{num}-{k}'
                gid = f'X:{n["chave"]}:{num}:{k}'        # v3.0.180: chave interna (NF igual de fornecedores diferentes não colide)
                cod = ja.get(gid) or ja.get(ident)
                bens.append({'ident': ident, 'gid': gid, 'descricao': _ascii(prod) or 'BEM SEM DESCRICAO', 'data': n['emissao'], 'nf': nf,
                             'fornecedor': n.get('fornecedor') or '', 'conta': conta, 'conta_nome': (plano.get(conta) or {}).get('description', ''),
                             'patrimonial': contas[conta], 'setor': str(setor or ''), 'valor': v, 'chave': n['chave'], 'origem': 'XML',
                             'codigo': cod, 'gerado': cod is not None})
    bens += _bens_mv(db, cid, inicio, fim, contas, ja, plano, notas, avisos)
    sem_cc = sum(1 for b in bens if not b['setor'])
    if sem_cc:
        avisos.append(f'{sem_cc} {"bem está" if sem_cc == 1 else "bens estão"} sem centro de custo: defina o setor da nota nas Provisões antes de gerar.')
    return {'bens': bens, 'avisos': avisos, 'config': cfg}


def _bens_mv(db, cid, inicio, fim, contas, ja, plano, notas_xml, avisos):
    """v3.0.180: notas que só existem no relatório de notas do MV (sem XML) também viram bens. A conta vem da classificação
    das Provisões › Relatório do MV; os produtos vêm do relatório "Entradas de Produtos" do MV, quando importado. Nota que
    também tem XML fica só pelo XML."""
    import notas_mv_v353 as MV
    import provisao_xml_v356 as PX
    try:
        shas = [r[0] for r in db.execute('SELECT sha FROM notas_mv_arquivos_v353 WHERE company_id=?', (cid,))]
    except Exception:
        return []
    if not shas:
        return []
    try:
        import mv_entradas_v3161 as ME
        from controladoria_natureza_v3099 import _palavras
    except Exception:
        ME = None
    do_xml = {(re.sub(r'\D', '', str(n.get('numero') or '')).lstrip('0'), PX._palavra(n.get('fornecedor'))) for n in notas_xml}
    out, vistas = [], set()
    for sha in shas:
        try:
            lido, notas, regras, exc, imp, exp, _nome = MV._estado(db, cid, sha)
        except Exception:
            continue
        for n in notas:
            if not (inicio <= (n.get('emissao') or '') <= fim) or n.get('devolucao'):
                continue
            nf = re.sub(r'\D', '', str(n.get('numero') or '')).lstrip('0') or '0'
            if (nf, PX._palavra(n.get('fornecedor'))) in do_xml or (nf, n.get('fornecedor_cod')) in vistas:
                continue
            vistas.add((nf, n.get('fornecedor_cod')))
            regra = MV._regra_da_nota(n, regras, exc)
            if n.get('debitos_mv') and not regra.get('_excecao'):
                linhas = [(str(l['conta'] or regra.get('debito') or ''), Decimal(str(l['valor'])), l.get('cc') or '') for l in n['debitos_mv']]
            else:
                linhas = [(str(regra.get('debito') or ''), Decimal(str(r['valor'])), r.get('setor') or '') for r in (n.get('rateio') or [])] \
                    or [(str(regra.get('debito') or ''), Decimal(str(n['total'])), '')]
            imob = [(c, v, cc) for c, v, cc in linhas if c in contas and v > 0]
            if not imob:
                continue
            itens = []
            if ME:
                try:
                    d = ME.buscar(db, cid, nf, _palavras(n.get('fornecedor')), _palavras, str(n['total']), n['emissao'])
                    itens = (d or {}).get('itens') or []
                except Exception:
                    itens = []
            setor_nota = regra.get('setor') or ''
            total_imob = sum((v for _, v, _ in imob), Z)
            soma_itens = sum((Decimal(str(i.get('total') or 0)) for i in itens), Z)
            # um só destino no imobilizado e itens do MV que fecham com ele: um bem por unidade de cada produto
            if len({c for c, _, _ in imob}) == 1 and itens and abs(soma_itens - total_imob) <= Decimal('0.05'):
                conta, cc = imob[0][0], setor_nota or imob[0][2]
                fonte = [(str(k), i.get('descricao') or '', Decimal(str(i.get('total') or 0)), i.get('quantidade'), conta, cc)
                         for k, i in enumerate(itens, 1)]
            else:
                desc = (itens[0].get('descricao') if len(itens) == 1 else '') or n.get('fornecedor') or ''
                fonte = [(str(k), desc, v, 1, c, setor_nota or cc) for k, (c, v, cc) in enumerate(imob, 1)]
                if len(itens) > 1:
                    avisos.append(f'NF {nf} ({n.get("fornecedor", "")}, só no MV): os produtos do MV não fecham com a parte do imobilizado; '
                                  'saiu um bem por linha de classificação. Confira a descrição.')
                elif not itens:
                    avisos.append(f'NF {nf} ({n.get("fornecedor", "")}, só no MV): sem o relatório "Entradas de Produtos", a descrição do bem '
                                  'é o nome do fornecedor. Importe o relatório para ter o produto.')
            for num, prod, valor, qtd, conta, cc in fonte:
                if valor <= 0:
                    continue
                for k, v in enumerate(_unidades(valor, qtd), 1):
                    ident, gid = f'{nf}-{num}-{k}', f'M:{n["chave"]}:{num}:{k}'
                    cod = ja.get(gid)
                    out.append({'ident': ident, 'gid': gid, 'descricao': _ascii(prod) or 'BEM SEM DESCRICAO', 'data': n['emissao'], 'nf': nf,
                                'fornecedor': n.get('fornecedor') or '', 'conta': conta, 'conta_nome': (plano.get(conta) or {}).get('description', ''),
                                'patrimonial': contas[conta], 'setor': str(cc or ''), 'valor': v, 'chave': n['chave'], 'origem': 'MV',
                                'codigo': cod, 'gerado': cod is not None})
    return out


def linha_pmbem(empresa, codigo, b, hoje):
    c = [''] * CAMPOS
    for i, v in _FIXOS.items():
        c[i] = v
    d, v = _dmy(b['data']), _br(b['valor'])
    c[0], c[1], c[2], c[3], c[4] = str(empresa), str(codigo), b['ident'], b['descricao'], d
    c[6], c[7] = str(b['patrimonial']), str(b['setor'])
    c[14] = c[25] = c[28] = v
    c[33] = c[45] = d
    c[43] = b['nf']
    c[78] = hoje
    return ';'.join(c)


def gerar_txt(db, cid, inicio, fim, repetir=False):
    """(bytes do TXT, nº de bens, nº já gerados antes). Numera a partir do 'próximo código' e guarda o que gerou."""
    r = coletar(db, cid, inicio, fim)
    cfg = r['config']
    if not cfg['empresa']:
        raise HTTPException(422, 'Informe o código da empresa no sistema contábil (configuração dos bens).')
    if not cfg['contas']:
        raise HTTPException(422, 'Informe quais contas são do imobilizado e a conta patrimonial de cada uma.')
    novos = [b for b in r['bens'] if repetir or not b['gerado']]
    ja = len(r['bens']) - len(novos) if not repetir else 0
    if not novos:
        raise HTTPException(422, 'Não há bem novo no período: todos já foram gerados. Marque "gerar de novo" para repetir.' if r['bens']
                            else 'Nenhum item das notas do período está em conta do imobilizado.')
    hoje = date.today().strftime('%d/%m/%Y')
    agora = datetime.now(timezone.utc).isoformat(timespec='seconds')
    prox, linhas = cfg['proximo'], []
    for b in novos:
        cod = b['codigo'] if b['gerado'] and b['codigo'] else prox
        if cod == prox:
            prox += 1
        linhas.append(linha_pmbem(cfg['empresa'], cod, b, hoje))
        db.execute('INSERT INTO bens_gerados_v3176 VALUES (?,?,?,?) ON CONFLICT(company_id, ident) DO UPDATE SET gerado_em=excluded.gerado_em',
                   (cid, b['gid'], cod, agora))
    cfg['proximo'] = prox
    db.execute('UPDATE bens_cfg_v3176 SET dados=? WHERE company_id=?', (json.dumps(cfg, ensure_ascii=False), cid))
    return ('\r\n'.join(linhas) + '\r\n').encode('cp1252', 'replace'), len(novos), ja


def planilha(r, inicio, fim, empresa_nome=''):
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    wb = Workbook()
    ws = wb.active
    ws.title = 'Bens'
    cab = ['Código do bem', 'Identificação', 'Descrição', 'Aquisição', 'NF', 'Fornecedor', 'Conta contábil', 'Nome da conta',
           'Conta patrimonial', 'Centro de custo', 'Valor', 'Situação', 'Origem']
    ws.append([f'Bens do imobilizado · {empresa_nome} · {_dmy(inicio)} a {_dmy(fim)}'])
    ws['A1'].font = Font(name='Arial', bold=True, size=12)
    ws.append(cab)
    for c in ws[2]:
        c.font = Font(name='Arial', bold=True, color='FFFFFF'); c.fill = PatternFill('solid', start_color='0A3440')
        c.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)
    amarelo = PatternFill('solid', start_color='FFF2CC')
    for b in r['bens']:
        ws.append([b['codigo'] or '', b['ident'], b['descricao'], date.fromisoformat(b['data']), int(b['nf']) if b['nf'].isdigit() else b['nf'],
                   b['fornecedor'], int(b['conta']) if b['conta'].isdigit() else b['conta'], b['conta_nome'],
                   int(b['patrimonial']) if b['patrimonial'].isdigit() else b['patrimonial'], b['setor'], float(b['valor']),
                   'Já gerado' if b['gerado'] else 'Novo', b.get('origem', 'XML')])
        lin = ws.max_row
        ws.cell(lin, 4).number_format = 'DD/MM/YYYY'; ws.cell(lin, 11).number_format = '#,##0.00'
        if not b['setor']:
            ws.cell(lin, 10).fill = amarelo
    fim_l = ws.max_row
    if r['bens']:
        ws.append(['', '', 'Total', '', '', '', '', '', '', '', f'=SUM(K3:K{fim_l})', '', ''])
        ws.cell(ws.max_row, 3).font = ws.cell(ws.max_row, 11).font = Font(name='Arial', bold=True)
        ws.cell(ws.max_row, 11).number_format = '#,##0.00'
    for col, w in zip('ABCDEFGHIJKLM', (12, 16, 48, 12, 10, 34, 12, 30, 12, 12, 14, 11, 8)):
        ws.column_dimensions[col].width = w
    ws.freeze_panes = 'A3'
    w2 = wb.create_sheet('Por conta')
    w2.append(['Conta contábil', 'Nome da conta', 'Conta patrimonial', 'Bens', 'Valor'])
    for c in w2[1]:
        c.font = Font(name='Arial', bold=True)
    for conta in sorted({b['conta'] for b in r['bens']}, key=lambda x: (len(x), x)):
        nome = next(b['conta_nome'] for b in r['bens'] if b['conta'] == conta)
        pat = next(b['patrimonial'] for b in r['bens'] if b['conta'] == conta)
        w2.append([int(conta) if conta.isdigit() else conta, nome, pat, f'=COUNTIF(Bens!G3:G{fim_l},A{w2.max_row + 1})',
                   f'=SUMIF(Bens!G3:G{fim_l},A{w2.max_row + 1},Bens!K3:K{fim_l})'])
        w2.cell(w2.max_row, 5).number_format = '#,##0.00'
    if r['bens']:
        w2.append(['Total', '', '', f'=SUM(D2:D{w2.max_row})', f'=SUM(E2:E{w2.max_row})'])
        w2.cell(w2.max_row, 5).number_format = '#,##0.00'
        for c in w2[w2.max_row]:
            c.font = Font(name='Arial', bold=True)
    for col, w in zip('ABCDE', (14, 36, 16, 8, 16)):
        w2.column_dimensions[col].width = w
    if r['avisos']:
        w3 = wb.create_sheet('Avisos')
        for a in r['avisos']:
            w3.append([a])
        w3.column_dimensions['A'].width = 120
    b = io.BytesIO()
    wb.save(b)
    return b.getvalue()


def _per(inicio, fim):
    if not (re.fullmatch(r'\d{4}-\d{2}-\d{2}', inicio or '') and re.fullmatch(r'\d{4}-\d{2}-\d{2}', fim or '')) or fim < inicio:
        raise HTTPException(422, 'Informe o período (data inicial e final).')


def _json(r):
    por = {}
    for b in r['bens']:
        p = por.setdefault(b['conta'], {'conta': b['conta'], 'nome': b['conta_nome'], 'patrimonial': b['patrimonial'], 'bens': 0, 'novos': 0, 'valor': Z})
        p['bens'] += 1; p['novos'] += not b['gerado']; p['valor'] += b['valor']
    return {'config': r['config'], 'avisos': r['avisos'], 'total': len(r['bens']), 'novos': sum(1 for b in r['bens'] if not b['gerado']),
            'valor': _br(sum((b['valor'] for b in r['bens']), Z)),
            'por_conta': [dict(p, valor=_br(p['valor'])) for p in por.values()],
            'bens': [dict(b, valor=_br(b['valor'])) for b in r['bens'][:500]]}


@router.get('/company/{company_id}/bens')
def r_lista(company_id: str, req: Request, inicio: str = '', fim: str = ''):
    from provisao_xml_v356 import _ctx
    cid, _db = _ctx(req, company_id)
    _per(inicio, fim)
    with _db() as db:
        return _json(coletar(db, cid, inicio, fim))


@router.get('/company/{company_id}/bens/config')
def r_cfg(company_id: str, req: Request):
    from provisao_xml_v356 import _ctx
    cid, _db = _ctx(req, company_id)
    with _db() as db:
        return config(db, cid)


@router.post('/company/{company_id}/bens/config')
async def r_cfg_salvar(company_id: str, req: Request):
    from provisao_xml_v356 import _ctx
    cid, _db = _ctx(req, company_id, True)
    o = await req.json()
    with _db() as db:
        return salvar_config(db, cid, o)


@router.get('/company/{company_id}/bens/pmbem.txt')
def r_txt(company_id: str, req: Request, inicio: str = '', fim: str = '', repetir: int = 0):
    from provisao_xml_v356 import _ctx
    cid, _db = _ctx(req, company_id, True)          # marca os bens como gerados: exige o token da tela
    _per(inicio, fim)
    with _db() as db:
        raw, n, ja = gerar_txt(db, cid, inicio, fim, bool(repetir))
    nome = f'BENS_PATRIMONIO_PMBEM_{inicio}_a_{fim}.txt'
    return Response(raw, media_type='text/plain; charset=windows-1252',
                    headers={'Content-Disposition': f'attachment; filename="{nome}"', 'X-DMF-Bens': str(n), 'X-DMF-Ja-Gerados': str(ja)})


@router.get('/company/{company_id}/bens/conferencia.xlsx')
def r_xlsx(company_id: str, req: Request, inicio: str = '', fim: str = ''):
    from provisao_xml_v356 import _ctx
    cid, _db = _ctx(req, company_id)
    _per(inicio, fim)
    with _db() as db:
        r = coletar(db, cid, inicio, fim)
        try:
            nome_emp = (db.execute('SELECT name FROM companies WHERE id=?', (cid,)).fetchone() or [''])[0]
        except Exception:
            nome_emp = ''
    return Response(planilha(r, inicio, fim, nome_emp), media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
                    headers={'Content-Disposition': f'attachment; filename="BENS_IMOBILIZADO_CONFERENCIA_{inicio}_a_{fim}.xlsx"'})
