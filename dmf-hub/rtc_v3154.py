"""v3.0.154 — Reforma Tributária do Consumo (IBS/CBS) com as tabelas oficiais publicadas pela Receita Federal.

O que faz (para qualquer empresa):
  * lê o grupo IBS/CBS das NF-e, CT-e e NFS-e Nacional recebidas (CST, cClassTrib, base, alíquotas, redução, valores);
  * confere cada item contra as tabelas oficiais na data de emissão (dados_publicos/rtc_rfb.json.gz, extraídas por
    ferramentas/rtc_extrair.py da calculadora da Receita): CST e cClassTrib existentes e vigentes, cClassTrib compatível com o
    CST e com o tipo de documento, NCM dentro do anexo da LC 214/2025 quando o cClassTrib exige, redução e alíquota de
    referência do ano, e a conta base × alíquota efetiva = valor;
  * consulta: cClassTrib por código ou texto, e quais cClassTrib/anexos alcançam um NCM ou NBS.

Tudo aqui é ponto para revisão, não prova de erro: quem define o enquadramento é o contador (em dúvida, Francis).
Nada é lançado. As alíquotas não ficam no código: vêm da tabela oficial e trazem a vigência.
"""
import gzip, json, re, unicodedata
from decimal import Decimal, InvalidOperation
from functools import lru_cache
from pathlib import Path

from fastapi import APIRouter, HTTPException, Query

ARQ = Path(__file__).resolve().parent / 'dados_publicos' / 'rtc_rfb.json.gz'
router = APIRouter(prefix='/api/v3154/rtc')
Z, CEM = Decimal('0'), Decimal('100')
TOL = Decimal('0.02')
DFE = {'NF-e': 55, 'NFC-e': 65, 'CT-e': 57, 'NFS-e': 91}
INICIO = '2026-01-01'          # LC 214/2025: destaque informativo a partir de 2026


@lru_cache(maxsize=1)
def tabelas() -> dict:
    with gzip.open(ARQ, 'rt', encoding='utf-8') as f:
        t = json.load(f)
    t['_cl_id'] = {c['id']: (cd, c) for cd, lst in t['cclass'].items() for c in lst}
    return t


def _vale(vig, data):
    i, f = (vig or ['', ''])
    return (not data) or ((not i or i <= data) and (not f or data <= f))


def _d(v):
    try:
        return Decimal(str(v).strip().replace(',', '.')) if v not in (None, '') else None
    except InvalidOperation:
        return None


def _sem_acento(s):
    return ''.join(c for c in unicodedata.normalize('NFD', s or '') if unicodedata.category(c) != 'Mn').lower()


# ------------------------------------------------------------------ leitura do XML
def _l(tag):
    return tag.rsplit('}', 1)[-1]


def _filho(no, *caminho):
    for nome in caminho:
        if no is None:
            return None
        no = next((c for c in no if _l(c.tag) == nome), None)
    return no


def _txt(no, *caminho):
    n = _filho(no, *caminho)
    return (n.text or '').strip() if n is not None and n.text else ''


def _desc(no, nome):
    """primeiro descendente com esse nome."""
    if no is None:
        return None
    return next((c for c in no.iter() if _l(c.tag) == nome), None)


def _dtxt(no, nome):
    n = _desc(no, nome)
    return (n.text or '').strip() if n is not None and n.text else ''


def _grupo_item(g):
    """IBSCBS de item de NF-e/NFC-e/CT-e (layout NT 2025.002)."""
    gi = _filho(g, 'gIBSCBS')
    uf, mun, cbs = _filho(gi, 'gIBSUF'), _filho(gi, 'gIBSMun'), _filho(gi, 'gCBS')
    red = lambda n: _d(_txt(n, 'gRed', 'pRedAliq'))
    efe = lambda n: _d(_txt(n, 'gRed', 'pAliqEfet'))
    return {'cst': _txt(g, 'CST'), 'cc': _txt(g, 'cClassTrib'), 'vbc': _d(_txt(gi, 'vBC')),
            'p_cbs': _d(_txt(cbs, 'pCBS')), 'p_uf': _d(_txt(uf, 'pIBSUF')), 'p_mun': _d(_txt(mun, 'pIBSMun')),
            'r_cbs': red(cbs), 'r_uf': red(uf), 'r_mun': red(mun), 'e_cbs': efe(cbs), 'e_uf': efe(uf), 'e_mun': efe(mun),
            'v_cbs': _d(_txt(cbs, 'vCBS')), 'v_uf': _d(_txt(uf, 'vIBSUF')), 'v_mun': _d(_txt(mun, 'vIBSMun')),
            'tem_valores': gi is not None}


def extrair(raiz, modelo: str) -> dict | None:
    """Grupo IBS/CBS da nota (ElementTree já lido). None quando o documento não é de um tipo conhecido."""
    if modelo in ('NF-e', 'NFC-e'):
        inf = _desc(raiz, 'infNFe')
        itens = []
        for det in (c for c in (inf if inf is not None else []) if _l(c.tag) == 'det'):
            g = _filho(det, 'imposto', 'IBSCBS')
            it = {'n': det.get('nItem') or str(len(itens) + 1), 'ncm': _txt(det, 'prod', 'NCM'), 'cfop': _txt(det, 'prod', 'CFOP')}
            if g is not None:
                it.update(_grupo_item(g))
            itens.append(it)
            if len(itens) >= 400:
                break
        tot = _desc(inf, 'IBSCBSTot')
        return {'doc': modelo, 'itens': itens, 'tem': any(i.get('cst') for i in itens),
                'tot': {'vbc': _d(_txt(tot, 'vBCIBSCBS')), 'v_cbs': _d(_txt(tot, 'gCBS', 'vCBS')), 'v_ibs': _d(_txt(tot, 'gIBS', 'vIBS'))}}
    if modelo == 'CT-e':
        inf = _desc(raiz, 'infCte')
        g = _desc(_filho(inf, 'imp'), 'IBSCBS') if inf is not None else None
        it = {'n': '1', 'ncm': '', 'cfop': _dtxt(inf, 'CFOP')}
        if g is not None:
            it.update(_grupo_item(g))
        return {'doc': 'CT-e', 'itens': [it], 'tem': bool(it.get('cst')), 'tot': {}}
    if modelo == 'NFS-e':
        inf = _desc(raiz, 'infNFSe')
        if inf is None:               # NFS-e municipal (ABRASF): o leiaute não tem o grupo
            return None
        dps = _desc(inf, 'infDPS')
        gd = _desc(_filho(dps, 'IBSCBS'), 'gIBSCBS') if dps is not None else None   # o que o prestador declarou
        gn = _filho(inf, 'IBSCBS')                                                # o que a NFS-e calculou
        val = _filho(gn, 'valores')
        tot = _filho(gn, 'totCIBS')
        it = {'n': '1', 'ncm': '', 'nbs': _dtxt(_filho(dps, 'serv'), 'cNBS') if dps is not None else '',
              'cind': _txt(_filho(dps, 'IBSCBS'), 'cIndOp') if dps is not None else ''}
        if gd is not None or gn is not None:
            it.update({'cst': _txt(gd, 'CST'), 'cc': _txt(gd, 'cClassTrib'), 'vbc': _d(_txt(val, 'vBC')),
                       'p_cbs': _d(_txt(val, 'fed', 'pCBS')), 'p_uf': _d(_txt(val, 'uf', 'pIBSUF')), 'p_mun': _d(_txt(val, 'mun', 'pIBSMun')),
                       'e_cbs': _d(_txt(val, 'fed', 'pAliqEfetCBS')), 'e_uf': _d(_txt(val, 'uf', 'pAliqEfetUF')),
                       'e_mun': _d(_txt(val, 'mun', 'pAliqEfetMun')), 'r_cbs': None, 'r_uf': None, 'r_mun': None,
                       'v_cbs': _d(_txt(tot, 'gCBS', 'vCBS')), 'v_uf': _d(_txt(tot, 'gIBS', 'gIBSUFTot', 'vIBSUF')),
                       'v_mun': _d(_txt(tot, 'gIBS', 'gIBSMunTot', 'vIBSMun')), 'tem_valores': val is not None})
        return {'doc': 'NFS-e', 'itens': [it], 'tem': bool(it.get('cst') or it.get('vbc') is not None),
                'tot': {'vbc': it.get('vbc'), 'v_cbs': it.get('v_cbs'),
                        'v_ibs': _d(_txt(tot, 'gIBS', 'vIBSTot'))}}
    return None


def para_json(r):
    """Decimal → texto, para guardar junto com a nota."""
    if isinstance(r, dict):
        return {k: para_json(v) for k, v in r.items()}
    if isinstance(r, list):
        return [para_json(v) for v in r]
    return str(r) if isinstance(r, Decimal) else r


# ------------------------------------------------------------------ consulta às tabelas
@lru_cache(maxsize=8192)
def cclass(cd: str, data: str = '', cst: str = ''):
    lst = [c for c in tabelas()['cclass'].get(cd or '', []) if _vale(c['vig'], data)]
    if cst:
        lst = [c for c in lst if c['cst'] == cst] or lst
    return lst[0] if lst else None


def reducao(c, trib, data=''):
    v = next((r['p'] for r in c.get('red', []) if r['t'] == trib and _vale(r['vig'], data)), None)
    return Decimal(str(v)) if v is not None else None


@lru_cache(maxsize=512)
def _aliq_ref(data: str):
    return tuple((a['t'], Decimal(str(a['p']))) for a in tabelas()['aliq_ref'] if _vale(a['vig'], data))


def aliquota_ref(data: str) -> dict:
    return dict(_aliq_ref(data))



def _casa_prefixo(cod, pref, excecoes):
    return cod.startswith(pref) and not any(cod.startswith(e) for e in excecoes)


def por_codigo(cod: str, data: str = '', tipo: str = 'NCM') -> list:
    """cClassTrib/anexos da LC 214/2025 que alcançam um NCM (ou NBS)."""
    cod = re.sub(r'\D', '', cod or '')
    t = tabelas()
    lista = t['ncm_ap'] if tipo == 'NCM' else t['nbs_ap']
    out, vistos = [], set()
    for pref, cl_id, anexo, exc, i, f in lista:
        if cod and _casa_prefixo(cod, pref, exc) and _vale([i, f], data):
            cd, c = t['_cl_id'].get(cl_id, (None, None))
            if cd and (cd, anexo) not in vistos:
                vistos.add((cd, anexo))
                out.append({'cclass': cd, 'descricao': c['d'], 'cst': c['cst'], 'anexo': anexo, 'prefixo': pref,
                            'reducao_cbs': reducao(c, 'CBS', data), 'fund': c['fund']})
    return out


@lru_cache(maxsize=4096)
def _exige_lista(cd, data):
    """cClassTrib cuja tabela oficial amarra NCMs (anexo): devolve os prefixos; vazio quando não amarra.
    v3.0.155: em cache por (cClassTrib, data) — a conferência do mês chama isto para cada item."""
    t = tabelas()
    ids = {c['id'] for c in t['cclass'].get(cd, [])}
    return tuple((p, tuple(exc)) for p, cl, _a, exc, i, f in t['ncm_ap'] if cl in ids and _vale([i, f], data))


# ------------------------------------------------------------------ conferência
def conferir(rtc: dict, emissao: str) -> list:
    """Pontos de revisão da nota. Cada um: {nivel: 'atencao'|'info', item, msg}."""
    if not rtc:
        return []
    data = (emissao or '')[:10]
    if data and data < INICIO:
        return []
    out = []
    add = lambda nivel, it, msg: out.append({'nivel': nivel, 'item': it, 'msg': msg})
    if not rtc.get('tem'):
        add('info', '', 'Nota sem o grupo IBS/CBS (CST e cClassTrib). Em 2026 o destaque é informativo; vale avisar o fornecedor.')
        return out
    ref = aliquota_ref(data)
    t = tabelas()
    dfe = DFE.get(rtc.get('doc'))
    for it in rtc.get('itens', []):
        n = it.get('n', '')
        cst, cd = it.get('cst') or '', it.get('cc') or ''
        if not cst and not cd:
            if rtc.get('doc') in ('NF-e', 'NFC-e'):
                add('info', n, 'Item sem o grupo IBS/CBS.')
            continue
        if cst and not any(_vale(x['vig'], data) for x in t['cst'].get(cst, [])):
            add('atencao', n, f'CST {cst} não existe na tabela oficial vigente em {data}.')
        c = cclass(cd, data, cst)
        if not c:
            add('atencao', n, f'cClassTrib {cd or "(vazio)"} não existe ou não estava vigente em {data}.')
            continue
        if cst and c['cst'] != cst:
            add('atencao', n, f'cClassTrib {cd} pertence ao CST {c["cst"]}, mas a nota informa CST {cst}.')
        if dfe and c.get('dfe') and dfe not in c['dfe']:
            add('atencao', n, f'cClassTrib {cd} não é previsto para {rtc.get("doc")} na tabela oficial.')
        ncm = re.sub(r'\D', '', it.get('ncm') or '')
        lista = _exige_lista(cd, data) if ncm else []
        if lista and not any(_casa_prefixo(ncm, p, exc) for p, exc in lista):
            add('atencao', n, f'NCM {ncm} não consta da lista do cClassTrib {cd} ({c["d"][:70]}; {c.get("anexo") and "Anexo " + c["anexo"] or "LC 214/2025"}). '
                              'Confira se a redução cabe.')
        # redução e alíquota
        for trib, chave_r, chave_p, chave_e, chave_v in (('CBS', 'r_cbs', 'p_cbs', 'e_cbs', 'v_cbs'),
                                                        ('IBSUF', 'r_uf', 'p_uf', 'e_uf', 'v_uf'),
                                                        ('IBSMun', 'r_mun', 'p_mun', 'e_mun', 'v_mun')):
            p, r, e, v, vbc = it.get(chave_p), it.get(chave_r), it.get(chave_e), it.get(chave_v), it.get('vbc')
            esperado_r = reducao(c, trib, data)
            if r is not None and esperado_r is not None and abs(r - esperado_r) > Decimal('0.01'):
                add('atencao', n, f'{trib}: redução de {_br(r)}% na nota; a tabela oficial do cClassTrib {cd} prevê {_br(esperado_r)}%.')
            if p is not None and trib in ref and c.get('tipo', '').startswith('Padr') and abs(p - ref[trib]) > Decimal('0.0001'):
                add('atencao', n, f'{trib}: alíquota {_br(p)}% na nota; a referência oficial para {data[:4]} é {_br(ref[trib])}%.')
            if vbc is not None and v is not None:
                aliq = e if e is not None else (p * (1 - (r or Z) / CEM) if p is not None else None)
                if aliq is not None and abs(vbc * aliq / CEM - v) > TOL:
                    add('atencao', n, f'{trib}: base {_br(vbc)} × {_br(aliq)}% = {_br((vbc * aliq / CEM).quantize(Decimal("0.01")))}, '
                                      f'mas a nota traz {_br(v)}.')
    juntos = {}
    for a in out:                     # o mesmo ponto em vários itens vira um só, com a lista de itens
        k = (a['nivel'], a['msg'])
        if k in juntos:
            if a['item']:
                juntos[k]['itens'].append(a['item'])
        else:
            juntos[k] = {'nivel': a['nivel'], 'msg': a['msg'], 'itens': [a['item']] if a['item'] else []}
    return list(juntos.values())


def _br(v):
    if v is None:
        return '—'
    s = f'{v:,.4f}'.rstrip('0').rstrip('.') if v != v.quantize(Decimal('0.01')) else f'{v:,.2f}'
    return s.replace(',', 'X').replace('.', ',').replace('X', '.')


def credito(rtc: dict, emissao: str) -> dict:
    """CBS e IBS destacados na nota e quanto a tabela oficial indica como apropriável pelo adquirente (informativo)."""
    s = {'cbs': Z, 'ibs': Z, 'cbs_cred': Z, 'ibs_cred': Z}
    for it in (rtc or {}).get('itens', []):
        vc = it.get('v_cbs') or Z
        vi = (it.get('v_uf') or Z) + (it.get('v_mun') or Z)
        s['cbs'] += vc; s['ibs'] += vi
        c = cclass(it.get('cc'), (emissao or '')[:10], it.get('cst')) if it.get('cc') else None
        if c and c['cred'][0]:
            s['cbs_cred'] += vc
        if c and c['cred'][1]:
            s['ibs_cred'] += vi
    return s


def de_json(r):
    """Volta os valores guardados como texto para Decimal."""
    if not r:
        return r
    num = {'vbc', 'p_cbs', 'p_uf', 'p_mun', 'r_cbs', 'r_uf', 'r_mun', 'e_cbs', 'e_uf', 'e_mun', 'v_cbs', 'v_uf', 'v_mun', 'v_ibs'}
    conv = lambda d: {k: (_d(v) if k in num else v) for k, v in d.items()}
    return {**r, 'itens': [conv(i) for i in r.get('itens', [])], 'tot': conv(r.get('tot') or {})}


# ------------------------------------------------------------------ rotas de consulta (globais, sem dado de cliente)
@router.get('/versao')
def r_versao(data: str = ''):
    t = tabelas()
    d = data or __import__('datetime').date.today().isoformat()
    return {'versao': t['versao'], 'data': t['data'], 'descricao': t['descricao'], 'fonte': t['fonte'], 'origem': t['origem'],
            'cclass': len(t['cclass']), 'ncm_anexos': len(t['ncm_ap']), 'nbs_anexos': len(t['nbs_ap']),
            'aliquota_referencia': {k: str(v) for k, v in aliquota_ref(d).items()}, 'em': d}


@router.get('/cclasstrib')
def r_cclass(q: str = Query('', max_length=120), data: str = '', cst: str = ''):
    t = tabelas()
    qs = _sem_acento(q).split()
    out = []
    for cd, lst in sorted(t['cclass'].items()):
        for c in lst:
            if not _vale(c['vig'], data) or (cst and c['cst'] != cst):
                continue
            alvo = _sem_acento(f"{cd} {c['d']} {c['fund']} {c['anexo']}")
            if all(w in alvo for w in qs):
                out.append({'cclass': cd, 'cst': c['cst'], 'descricao': c['d'], 'tipo': c['tipo'], 'nomenclatura': c['nom'],
                            'anexo': c['anexo'], 'credito_adquirente': {'cbs': c['cred'][0], 'ibs': c['cred'][1]},
                            'reducao': {r['t']: r['p'] for r in c['red'] if _vale(r['vig'], data)},
                            'documentos': c['dfe'], 'fundamentacao': c['fund'], 'texto_legal': c['fund_txt'],
                            'vigencia': c['vig']})
    return {'itens': out[:200], 'total': len(out)}


@router.get('/codigo/{cod}')
def r_codigo(cod: str, tipo: str = 'NCM', data: str = ''):
    tipo = tipo.upper()
    if tipo not in ('NCM', 'NBS'):
        raise HTTPException(400, 'tipo deve ser NCM ou NBS')
    c = re.sub(r'\D', '', cod)
    if len(c) < 2:
        raise HTTPException(400, 'Informe ao menos 2 dígitos')
    t = tabelas()
    nomes = t['ncm'] if tipo == 'NCM' else t['nbs']
    desc = next((nomes[c[:k]] for k in range(len(c), 1, -1) if c[:k] in nomes), '')
    itens = [{**x, 'reducao_cbs': str(x['reducao_cbs']) if x['reducao_cbs'] is not None else None} for x in por_codigo(c, data, tipo)]
    return {'codigo': c, 'tipo': tipo, 'descricao': desc, 'enquadramentos': itens,
            'obs': ('Sem enquadramento específico nos anexos: em regra, tributação integral (CST 000, cClassTrib 000001), salvo '
                    'regra que não depende do código (ex.: medicamentos registrados na Anvisa, cClassTrib 200032/200009).') if not itens else ''}
