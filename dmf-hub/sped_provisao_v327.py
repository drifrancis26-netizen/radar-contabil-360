"""v3.0.27 — Provisões do SPED Fiscal (EFD ICMS/IPI) para a contabilidade.

Caso: o fiscal é feito em outra unidade e a Domínio da contabilidade não enxerga o módulo fiscal. Esta
ferramenta lê as notas de ENTRADA do SPED e gera a provisão: débito na conta do CFOP (estoque, despesa,
imobilizado...) e crédito no fornecedor. Saída no TXT de importação da Domínio (export_dominio_txt).

Regras de segurança:
- O arquivo é conferido inteiro: 0000 e 9999, contagem do 9900 por registro e, em cada nota, a soma dos
  CFOPs (C190/D190/C590 VL_OPR) igual ao valor do documento. Qualquer divergência bloqueia.
- O CNPJ do SPED tem de ser o da empresa aberta.
- CFOP sem regra definida pelo usuário bloqueia o TXT (nada vai para conta genérica).
- Nota cancelada, denegada ou inutilizada fica de fora; saída não é provisionada.
- Sugestões por CFOP são só texto de ajuda: a conta é sempre escolhida pelo usuário.
"""
from __future__ import annotations

import hashlib
import io
import json
import re
import secrets
from collections import OrderedDict
from datetime import datetime, timezone
from decimal import Decimal

from fastapi import APIRouter, HTTPException, Request, UploadFile
from fastapi.responses import Response

Z = Decimal('0')
SIT_FORA = {'02': 'cancelada', '03': 'cancelada (extemporâneo)', '04': 'denegada', '05': 'numeração inutilizada'}


def _v(s) -> Decimal:
    s = (s or '').strip()
    return Decimal(s.replace(',', '.')) if s else Z


def _iso(d: str) -> str:
    d = (d or '').strip()
    return f'{d[4:8]}-{d[2:4]}-{d[0:2]}' if re.fullmatch(r'\d{8}', d) else ''


def _br(v: Decimal) -> str:
    s = f'{abs(v):,.2f}'.replace(',', 'X').replace('.', ',').replace('X', '.')
    return ('-' if v < 0 else '') + s


# ====================================================================== leitura e provas

def ler(raw: bytes) -> dict:
    try:
        texto = raw.decode('utf-8')
    except UnicodeDecodeError:
        texto = raw.decode('latin-1')
    regs = []
    for n, l in enumerate(texto.splitlines(), 1):
        l = l.strip()
        if not l:
            continue
        if not (l.startswith('|') and l.endswith('|')):
            if regs and regs[-1][1][0] == '9999':
                break                                   # assinatura digital depois do 9999
            raise ValueError(f'Linha {n} fora do formato do SPED; nada foi importado.')
        r = l.split('|')[1:-1]
        regs.append((n, r))
        if r[0] == '9999':
            break
    if not regs or regs[0][1][0] != '0000' or regs[-1][1][0] != '9999':
        raise ValueError('Arquivo não é um SPED Fiscal completo (falta 0000 ou 9999); nada foi importado.')
    r0 = regs[0][1]
    if len(r0) < 9 or not re.fullmatch(r'\d{14}', r0[6] or ''):
        raise ValueError('Registro 0000 sem CNPJ: este leitor é do SPED Fiscal (EFD ICMS/IPI) de pessoa jurídica.')
    # contagem do bloco 9 (prova de arquivo inteiro)
    cont = {}
    for _, r in regs:
        cont[r[0]] = cont.get(r[0], 0) + 1
    decl = {r[1]: int(r[2]) for _, r in regs if r[0] == '9900' and len(r) > 2 and r[2].isdigit()}
    erradas = [k for k in set(cont) | set(decl) if cont.get(k, 0) != decl.get(k, 0)]
    if erradas:
        raise ValueError('Contagem do registro 9900 não bate (' + ', '.join(sorted(erradas)[:6]) + '): arquivo incompleto ou alterado.')
    if int(regs[-1][1][1]) != len(regs):
        raise ValueError(f'9999 informa {regs[-1][1][1]} linhas e o arquivo tem {len(regs)}: arquivo incompleto.')
    part = {}
    for _, r in regs:
        if r[0] == '0150':
            part[r[1]] = {'nome': r[2], 'cnpj': r[4] if len(r) > 4 else '', 'cpf': r[5] if len(r) > 5 else ''}
    notas, fora, saidas, div = [], [], 0, []
    atual = None

    def fecha():
        if atual is None:
            return
        soma = sum((c['valor'] for c in atual['cfops']), Z)
        if not atual['cfops'] or soma != atual['valor']:
            div.append(f'{atual["registro"]} nº {atual["numero"]} (linha {atual["linha"]}): CFOPs somam {_br(soma)}, '
                       f'documento {_br(atual["valor"])}')
        notas.append(atual)

    PAI = {'C100': ('C190', 4, 7, 9, 10, 11, {6: 'icms', 8: 'icms_st', 10: 'ipi'}),
           'C500': ('C590', 4, 9, 10, 11, 12, {6: 'icms', 8: 'icms_st'}),
           'D100': ('D190', 4, 8, 10, 11, 14, {6: 'icms'})}
    filho = None
    for n, r in regs:
        reg = r[0]
        if reg in PAI:
            fecha(); atual = None
            f_reg, i_mod, i_num, i_emi, i_ent, i_val, imp = PAI[reg]
            filho = (f_reg, imp)
            if r[1] != '0':
                saidas += 1
                continue
            p = part.get(r[3], {})
            doc = {'registro': reg, 'linha': n, 'modelo': r[i_mod], 'situacao': r[5], 'serie': r[6], 'numero': r[i_num],
                   'chave': r[8] if reg == 'C100' else (r[9] if reg == 'D100' else ''), 'emissao': _iso(r[i_emi]),
                   'entrada': _iso(r[i_ent]) or _iso(r[i_emi]), 'valor': _v(r[i_val]), 'emissao_propria': r[2] == '0',
                   'cod_part': r[3], 'fornecedor': p.get('nome', ''), 'cnpj': p.get('cnpj') or p.get('cpf') or '', 'cfops': []}
            if r[5] in SIT_FORA:
                fora.append({**doc, 'motivo': SIT_FORA[r[5]]})
                continue
            if not doc['fornecedor'] and r[3]:
                div.append(f'{reg} nº {doc["numero"]}: participante {r[3]} sem cadastro 0150')
            atual = doc
        elif filho and reg == filho[0] and atual is not None:
            c = {'cst': r[1], 'cfop': r[2], 'valor': _v(r[4])}
            for i, k in filho[1].items():
                c[k] = _v(r[i]) if len(r) > i else Z
            atual['cfops'].append(c)
        elif reg.endswith('990') and reg[0] in 'CD':
            fecha(); atual = None; filho = None
    fecha()
    if div:
        raise ValueError('SPED não conferiu; nada foi importado. ' + ' | '.join(div[:4]) + (f' | e mais {len(div) - 4}' if len(div) > 4 else ''))
    return {'cnpj': r0[6], 'nome': r0[5], 'uf': r0[8], 'inicio': _iso(r0[3]), 'fim': _iso(r0[4]), 'notas': notas,
            'fora': fora, 'saidas': saidas, 'linhas': len(regs), 'hash': hashlib.sha256(raw).hexdigest()}


# ====================================================================== sugestões por CFOP (só texto de ajuda)

_SUG = [
    (('101', '102', '111', '113', '116', '117', '118', '120', '121', '122', '401', '403', '651', '652'),
     'provisionar', 'Compra de mercadoria/insumo: estoque (ou custo) × fornecedor'),
    (('653',), 'provisionar', 'Combustível/lubrificante para consumo: despesa × fornecedor'),
    (('551', '406'), 'provisionar', 'Ativo imobilizado × fornecedor'),
    (('556', '407'), 'provisionar', 'Uso e consumo: despesa × fornecedor'),
    (('933', '124', '125', '126'), 'provisionar', 'Serviço/industrialização por encomenda: despesa ou custo × fornecedor'),
    (('251', '252', '253', '254', '255', '256', '257'), 'provisionar', 'Energia elétrica: despesa × fornecedor'),
    (('301', '302', '303', '304', '305', '306'), 'provisionar', 'Comunicação: despesa × fornecedor'),
    (('351', '352', '353', '354', '355', '356', '360'), 'provisionar', 'Frete/transporte: custo ou despesa × fornecedor'),
    (('201', '202', '203', '204', '410', '411', '553', '660', '661', '662'), 'provisionar',
     'Devolução de venda: devoluções (redutora da receita) × cliente ou fornecedor'),
    (('908', '909'), 'ignorar', 'Comodato: não há valor a pagar'),
    (('910', '911'), 'ignorar', 'Bonificação/brinde/amostra: sem valor a pagar (ou receita de bonificação, se a política mandar)'),
    (('912', '913', '914', '915', '916', '920', '921', '923', '924', '925'),
     'ignorar', 'Remessa/retorno (demonstração, conserto, vasilhame, consignação): sem valor a pagar'),
    (('151', '152', '153', '154', '408', '409', '552', '557', '659'), 'ignorar', 'Transferência entre estabelecimentos: sem fornecedor'),
    (('949',), 'decidir', 'Outras entradas: decida caso a caso'),
]


def sugestao(cfop: str) -> dict:
    fim = cfop[1:]
    for finais, acao, texto in _SUG:
        if fim in finais:
            return {'acao': acao, 'texto': texto}
    return {'acao': 'decidir', 'texto': 'CFOP sem sugestão: defina a conta'}


# ====================================================================== provisões

def provisoes(lido: dict, regras: dict, cfg: dict, plano: dict | None = None) -> dict:
    """Lançamentos (uma partida por nota e CFOP; impostos recuperáveis em partida separada) e pendências."""
    pend, lancs, ignorados = OrderedDict(), [], []
    plano = plano or {}
    analitica = lambda c: bool(c) and (not plano or (c in plano and plano[c].get('analytical')))
    separar = bool(cfg.get('separar_impostos'))
    forn_unica = (cfg.get('conta_fornecedor') or '').strip()
    por_cnpj = cfg.get('fornecedores') or {}
    usa_emissao = cfg.get('data') == 'emissao'

    def p(chave, msg):
        pend.setdefault(chave, msg)

    for n in lido['notas']:
        data = n['emissao'] if usa_emissao else n['entrada']
        forn = (por_cnpj.get(n['cnpj']) or forn_unica).strip()
        juntos = OrderedDict()                          # mesmo CFOP em mais de um C190 (CST diferente) = um lançamento
        for c in n['cfops']:
            j = juntos.setdefault(c['cfop'], {'cfop': c['cfop'], 'valor': Z, 'icms': Z, 'icms_st': Z, 'ipi': Z})
            for k in ('valor', 'icms', 'icms_st', 'ipi'):
                j[k] += c.get(k, Z)
        for c in juntos.values():
            rg = regras.get(c['cfop']) or {}
            acao = rg.get('acao')
            if acao == 'ignorar':
                ignorados.append({'nota': n, 'cfop': c})
                continue
            if acao != 'provisionar':
                p('cfop:' + c['cfop'], f'CFOP {c["cfop"]}: defina a regra (provisionar ou não lançar).')
                continue
            deb = (rg.get('debito') or '').strip()
            cred = (rg.get('credito') or '').strip() or forn
            if not analitica(deb):
                p('deb:' + c['cfop'], f'CFOP {c["cfop"]}: conta de débito {deb or "(vazia)"} não é analítica no plano da empresa.')
                continue
            if not analitica(cred):
                p('cred:' + (rg.get('credito') or n['cnpj'] or 'forn'),
                  f'Conta de crédito {cred or "(vazia)"} para {n["fornecedor"] or "o fornecedor"} não é analítica no plano.'
                  if cred else 'Informe a conta de fornecedores (única ou por CNPJ).')
                continue
            hist = f'NF {n["numero"]}' + (f' SERIE {n["serie"]}' if n['serie'] else '') + f' {n["fornecedor"]} CFOP {c["cfop"]}'
            imp = []
            if separar and rg.get('recupera_icms') and c.get('icms'):
                imp.append(('conta_icms', c['icms'], 'ICMS'))
            if separar and rg.get('recupera_ipi') and c.get('ipi'):
                imp.append(('conta_ipi', c['ipi'], 'IPI'))
            liquido = c['valor'] - sum((x[1] for x in imp), Z)
            base = {'date': data, 'credit': cred, 'nota': n['numero'], 'serie': n['serie'], 'fornecedor': n['fornecedor'],
                    'cnpj': n['cnpj'], 'cfop': c['cfop'], 'chave': n['chave'], 'linha_sped': n['linha']}
            if liquido:
                lancs.append({**base, 'debit': deb, 'value': liquido, 'history': hist, 'tipo': 'valor'})
            for k, v, nome in imp:
                conta = (cfg.get(k) or '').strip()
                if not analitica(conta):
                    p(k, f'Informe a conta de {nome} a recuperar (analítica).')
                    continue
                lancs.append({**base, 'debit': conta, 'value': v, 'history': f'{nome} S/ ' + hist, 'tipo': nome})
    total_notas = sum((c['valor'] for n in lido['notas'] for c in n['cfops']), Z)
    total_ign = sum((x['cfop']['valor'] for x in ignorados), Z)
    total_lanc = sum((l['value'] for l in lancs), Z)
    return {'lancamentos': lancs, 'pendencias': list(pend.values()), 'ignorados': ignorados,
            'totais': {'notas': total_notas, 'ignorado': total_ign, 'provisionado': total_lanc,
                       'confere': not pend and total_lanc + total_ign == total_notas}}


def resumo(lido: dict, regras: dict) -> dict:
    por = OrderedDict()
    for n in lido['notas']:
        for c in n['cfops']:
            x = por.setdefault(c['cfop'], {'cfop': c['cfop'], 'notas': 0, 'valor': Z, 'icms': Z, 'ipi': Z})
            x['notas'] += 1; x['valor'] += c['valor']; x['icms'] += c.get('icms', Z); x['ipi'] += c.get('ipi', Z)
    cfops = [{**x, 'valor': _br(x['valor']), 'icms': _br(x['icms']), 'ipi': _br(x['ipi']), 'sugestao': sugestao(k),
              'regra': regras.get(k)} for k, x in sorted(por.items())]
    forn = OrderedDict()
    for n in lido['notas']:
        f = forn.setdefault(n['cnpj'] or n['cod_part'], {'cnpj': n['cnpj'], 'nome': n['fornecedor'], 'notas': 0, 'valor': Z})
        f['notas'] += 1; f['valor'] += n['valor']
    return {'empresa': lido['nome'], 'cnpj': lido['cnpj'], 'inicio': lido['inicio'], 'fim': lido['fim'],
            'notas': len(lido['notas']), 'total': _br(sum((n['valor'] for n in lido['notas']), Z)), 'saidas': lido['saidas'],
            'fora': [{'numero': n['numero'], 'fornecedor': n['fornecedor'], 'motivo': n['motivo']} for n in lido['fora']],
            'cfops': cfops, 'fornecedores': [{**f, 'valor': _br(f['valor'])} for f in sorted(forn.values(), key=lambda f: -f['valor'])],
            'hash': lido['hash']}


# ====================================================================== Excel de conferência

def excel(lido: dict, prov: dict, plano: dict) -> bytes:
    import openpyxl
    from openpyxl.styles import Font
    wb = openpyxl.Workbook()
    ws = wb.active; ws.title = 'Lançamentos'
    ws.append(['Data', 'Débito', 'Conta débito', 'Crédito', 'Conta crédito', 'Valor', 'Histórico', 'NF', 'Série', 'Fornecedor',
               'CNPJ', 'CFOP', 'Chave', 'Linha do SPED'])
    for l in prov['lancamentos']:
        ws.append([l['date'], l['debit'], plano.get(l['debit'], {}).get('description', ''), l['credit'],
                   plano.get(l['credit'], {}).get('description', ''), float(l['value']), l['history'], l['nota'], l['serie'],
                   l['fornecedor'], l['cnpj'], l['cfop'], l['chave'], l['linha_sped']])
    ws2 = wb.create_sheet('Notas do SPED')
    ws2.append(['Linha', 'Registro', 'Modelo', 'Número', 'Série', 'Emissão', 'Entrada', 'Fornecedor', 'CNPJ', 'CFOP', 'Valor CFOP',
                'ICMS', 'IPI', 'Valor do documento', 'Chave'])
    for n in lido['notas']:
        for c in n['cfops']:
            ws2.append([n['linha'], n['registro'], n['modelo'], n['numero'], n['serie'], n['emissao'], n['entrada'], n['fornecedor'],
                        n['cnpj'], c['cfop'], float(c['valor']), float(c.get('icms', Z)), float(c.get('ipi', Z)), float(n['valor']), n['chave']])
    ws3 = wb.create_sheet('Conferência')
    t = prov['totais']
    for a, b in (('Notas de entrada (soma dos CFOPs)', t['notas']), ('Não lançado (CFOP marcado para não lançar)', t['ignorado']),
                 ('Provisionado', t['provisionado'])):
        ws3.append([a, float(b)])
    ws3.append(['Confere (provisionado + não lançado = notas)', 'SIM' if t['confere'] else 'NÃO'])
    for p in prov['pendencias']:
        ws3.append(['Pendência', p])
    for w in (ws, ws2, ws3):
        for c in w[1]:
            c.font = Font(bold=True)
    b = io.BytesIO(); wb.save(b)
    return b.getvalue()


# ====================================================================== API

router = APIRouter(prefix='/api/v22')


def _agora():
    return datetime.now(timezone.utc).isoformat()


def _tabelas(db):
    db.execute('CREATE TABLE IF NOT EXISTS sped_prov_regras_v327 (company_id TEXT NOT NULL, cfop TEXT NOT NULL, regra_json TEXT NOT NULL, '
               'em TEXT NOT NULL, PRIMARY KEY(company_id,cfop))')
    db.execute('CREATE TABLE IF NOT EXISTS sped_prov_cfg_v327 (company_id TEXT PRIMARY KEY, cfg_json TEXT NOT NULL, em TEXT NOT NULL)')
    db.execute('CREATE TABLE IF NOT EXISTS sped_prov_arquivos_v327 (company_id TEXT NOT NULL, sha TEXT NOT NULL, nome TEXT NOT NULL, '
               'inicio TEXT, fim TEXT, notas INTEGER, total TEXT, em TEXT NOT NULL, PRIMARY KEY(company_id,sha))')
    db.execute('CREATE TABLE IF NOT EXISTS sped_prov_audit_v327 (id TEXT PRIMARY KEY, company_id TEXT NOT NULL, sha TEXT NOT NULL, '
               'acao TEXT NOT NULL, detalhe_json TEXT NOT NULL, em TEXT NOT NULL)')


def _regras(db, cid):
    return {c: json.loads(j) for c, j in db.execute('SELECT cfop,regra_json FROM sped_prov_regras_v327 WHERE company_id=?', (cid,))}


def _cfg(db, cid):
    r = db.execute('SELECT cfg_json FROM sped_prov_cfg_v327 WHERE company_id=?', (cid,)).fetchone()
    return {'conta_fornecedor': '', 'fornecedores': {}, 'separar_impostos': False, 'conta_icms': '', 'conta_ipi': '', 'data': 'entrada',
            **(json.loads(r[0]) if r else {})}


def _pasta(cid):
    from hub_api import STORE
    p = STORE / 'sped_provisao' / cid
    p.mkdir(parents=True, exist_ok=True)
    return p


def _carregar(cid, sha):
    if not re.fullmatch(r'[0-9a-f]{64}', sha):
        raise HTTPException(422, 'Arquivo inválido')
    f = _pasta(cid) / (sha + '.txt')
    if not f.exists():
        raise HTTPException(404, 'SPED não encontrado nesta empresa')
    return ler(f.read_bytes())


def _contexto(req, company_id, gravar=False):
    from hub_api import _db, _local
    from hub_setup import only, company_record
    _local(req, gravar)
    cid = only(company_id)
    return cid, _db, company_record


@router.post('/company/{company_id}/sped-provisao/ler')
async def rota_ler(company_id: str, req: Request, file: UploadFile):
    cid, _db, company_record = _contexto(req, company_id, True)
    raw = await file.read()
    if len(raw) > 80 * 1024 * 1024:
        raise HTTPException(413, 'SPED acima de 80 MB')
    from starlette.concurrency import run_in_threadpool
    try:
        lido = await run_in_threadpool(ler, raw)
    except ValueError as e:
        raise HTTPException(422, str(e))
    with _db() as db:
        _tabelas(db)
        cnpj_emp = re.sub(r'\D', '', company_record(db, cid)[0])
        if lido['cnpj'] != cnpj_emp:
            raise HTTPException(409, f'O SPED é do CNPJ {lido["cnpj"]} ({lido["nome"]}) e a empresa aberta é {cnpj_emp}: nada foi importado.')
        (_pasta(cid) / (lido['hash'] + '.txt')).write_bytes(raw)
        tot = _br(sum((n['valor'] for n in lido['notas']), Z))
        db.execute('INSERT OR REPLACE INTO sped_prov_arquivos_v327 VALUES (?,?,?,?,?,?,?,?)',
                   (cid, lido['hash'], (file.filename or 'sped.txt')[:200], lido['inicio'], lido['fim'], len(lido['notas']), tot, _agora()))
        regras = _regras(db, cid)
    return resumo(lido, regras)


@router.get('/company/{company_id}/sped-provisao')
def rota_lista(company_id: str, req: Request):
    cid, _db, _ = _contexto(req, company_id)
    from hub_motor_v109 import _plan
    with _db() as db:
        _tabelas(db)
        arqs = [dict(zip(('sha', 'nome', 'inicio', 'fim', 'notas', 'total', 'em'), r)) for r in db.execute(
            'SELECT sha,nome,inicio,fim,notas,total,em FROM sped_prov_arquivos_v327 WHERE company_id=? ORDER BY inicio DESC, em DESC', (cid,))]
        plano = _plan(db, cid)
        return {'arquivos': arqs, 'regras': _regras(db, cid), 'cfg': _cfg(db, cid),
                'contas': [{'code': k, 'class_code': v.get('class_code') or '', 'description': v['description']}
                           for k, v in plano.items() if v.get('analytical')]}


@router.get('/company/{company_id}/sped-provisao/{sha}')
def rota_resumo(company_id: str, sha: str, req: Request):
    cid, _db, _ = _contexto(req, company_id)
    lido = _carregar(cid, sha)
    with _db() as db:
        _tabelas(db)
        return resumo(lido, _regras(db, cid))


@router.post('/company/{company_id}/sped-provisao/regras')
async def rota_regras(company_id: str, req: Request):
    cid, _db, _ = _contexto(req, company_id, True)
    obj = await req.json()
    with _db() as db:
        _tabelas(db)
        for cfop, rg in (obj.get('regras') or {}).items():
            if not re.fullmatch(r'[1-3]\d{3}', str(cfop)):
                raise HTTPException(422, f'CFOP de entrada inválido: {cfop}')
            if rg is None:
                db.execute('DELETE FROM sped_prov_regras_v327 WHERE company_id=? AND cfop=?', (cid, cfop))
                continue
            if rg.get('acao') not in ('provisionar', 'ignorar'):
                raise HTTPException(422, f'CFOP {cfop}: ação deve ser provisionar ou não lançar')
            limpo = {'acao': rg['acao'], 'debito': str(rg.get('debito') or '').strip()[:20],
                     'credito': str(rg.get('credito') or '').strip()[:20],
                     'recupera_icms': bool(rg.get('recupera_icms')), 'recupera_ipi': bool(rg.get('recupera_ipi'))}
            db.execute('INSERT OR REPLACE INTO sped_prov_regras_v327 VALUES (?,?,?,?)', (cid, cfop, json.dumps(limpo), _agora()))
        if 'cfg' in obj:
            c = obj['cfg'] or {}
            forn = {re.sub(r'\D', '', k): str(v).strip()[:20] for k, v in (c.get('fornecedores') or {}).items() if str(v).strip()}
            cfg = {'conta_fornecedor': str(c.get('conta_fornecedor') or '').strip()[:20], 'fornecedores': forn,
                   'separar_impostos': bool(c.get('separar_impostos')), 'conta_icms': str(c.get('conta_icms') or '').strip()[:20],
                   'conta_ipi': str(c.get('conta_ipi') or '').strip()[:20], 'data': 'emissao' if c.get('data') == 'emissao' else 'entrada'}
            db.execute('INSERT OR REPLACE INTO sped_prov_cfg_v327 VALUES (?,?,?)', (cid, json.dumps(cfg), _agora()))
        return {'regras': _regras(db, cid), 'cfg': _cfg(db, cid)}


def _prov(cid, sha, _db):
    from hub_motor_v109 import _plan
    lido = _carregar(cid, sha)
    with _db() as db:
        _tabelas(db)
        plano = _plan(db, cid)
        prov = provisoes(lido, _regras(db, cid), _cfg(db, cid), plano)
    return lido, prov, plano


@router.get('/company/{company_id}/sped-provisao/{sha}/previa')
def rota_previa(company_id: str, sha: str, req: Request):
    cid, _db, _ = _contexto(req, company_id)
    lido, prov, plano = _prov(cid, sha, _db)
    if not plano:
        prov['pendencias'].insert(0, 'Importe o plano de contas da empresa antes de gerar as provisões.')
    t = prov['totais']
    return {'pendencias': prov['pendencias'], 'confere': t['confere'] and bool(plano),
            'totais': {k: (_br(v) if isinstance(v, Decimal) else v) for k, v in t.items()},
            'lancamentos': [{**{k: v for k, v in l.items()}, 'value': _br(l['value']),
                             'debit_name': plano.get(l['debit'], {}).get('description', ''),
                             'credit_name': plano.get(l['credit'], {}).get('description', '')} for l in prov['lancamentos'][:500]],
            'quantidade': len(prov['lancamentos'])}


@router.get('/company/{company_id}/sped-provisao/{sha}/conferencia.xlsx')
def rota_xlsx(company_id: str, sha: str, req: Request):
    cid, _db, _ = _contexto(req, company_id)
    lido, prov, plano = _prov(cid, sha, _db)
    nome = f'provisoes_sped_{lido["inicio"][:7]}.xlsx'
    return Response(excel(lido, prov, plano), media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
                    headers={'Content-Disposition': f'attachment; filename="{nome}"'})


@router.get('/company/{company_id}/sped-provisao/{sha}/dominio.txt')
def rota_txt(company_id: str, sha: str, req: Request, usuario: str = ''):
    cid, _db, company_record = _contexto(req, company_id)
    lido, prov, plano = _prov(cid, sha, _db)
    if not plano:
        raise HTTPException(409, 'Importe o plano de contas da empresa antes de gerar as provisões.')
    if not prov['totais']['confere']:
        raise HTTPException(409, 'Há pendências; resolva antes de gerar o arquivo: ' + ' | '.join(prov['pendencias'][:3]))
    if not prov['lancamentos']:
        raise HTTPException(409, 'Nenhuma provisão a lançar neste SPED.')
    from export_dominio_txt import gerar
    from hub_motor_v109 import _export_settings, _usuario_dominio, _chave_usuario, _schema
    with _db() as db:
        _schema(db)
        cfg = _export_settings(db, cid)
        if not cfg.get('dominio_company_code'):
            raise HTTPException(409, 'Informe o código da empresa na Domínio (Conciliação › Configuração da exportação).')
        if usuario:
            cfg['usuario'] = _usuario_dominio(usuario)
    lancs = [{'date': l['date'], 'debit': l['debit'], 'credit': l['credit'], 'value': str(l['value']), 'history': l['history']}
             for l in prov['lancamentos']]
    contas = {k for k, v in plano.items() if v.get('analytical')}
    datas = sorted(l['date'] for l in lancs)
    try:
        body, info = gerar(cfg['dominio_company_code'], lido['cnpj'], datas[0], datas[-1], lancs, contas,
                           controle_cabecalho=cfg['controle_cabecalho'], usuario=cfg['usuario'],
                           complemento_02=cfg['complemento_02'], sequencia=cfg['sequencia'], bom=cfg['bom'])
    except ValueError as e:
        raise HTTPException(422, str(e))
    with _db() as db:
        _tabelas(db)
        _, quem = _chave_usuario(req)
        db.execute('INSERT INTO sped_prov_audit_v327 VALUES (?,?,?,?,?,?)', (secrets.token_urlsafe(12), cid, sha, 'EXPORTADO_DOMINIO', json.dumps(
            {'lancamentos': info['lancamentos'], 'total': _br(prov['totais']['provisionado']), 'usuario_dominio': cfg['usuario'], 'por': quem}), _agora()))
    return Response(body, media_type='text/plain; charset=utf-8',
                    headers={'Content-Disposition': f'attachment; filename="provisoes_sped_{lido["inicio"][:7]}_dominio.txt"',
                             'X-DMF-Lancamentos': str(info['lancamentos'])})
