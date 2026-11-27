"""v3.0.199 — Provisões › Folha de pagamento: os relatórios do sistema de folha viram os lançamentos da contabilidade.

Relatórios lidos (PDF do sistema de folha, um mês ou vários):
  - "Movimentos" (por empregado, quebra por centro de custo): rubricas de cada empregado. Leitor e provas em folha_cc_v370
    (total de cada empregado, de cada centro de custo e da empresa).
  - "Resumo Mensal" totalizado por centro de custo, com "Emitir resumo das bases": INSS da empresa, RAT e terceiros de cada
    centro de custo e o líquido de cada um. Prova: a soma dos centros de custo = o Resumo Geral do relatório.
  - "Provisão de Férias" e "Provisão de 13º salário" (modelo analítico, ordem por centro de custo): valor do mês, INSS e FGTS
    de cada centro de custo. Prova: soma dos empregados = total do centro de custo; soma dos centros = Total Geral.

Parametrização por empresa (vale para os próximos meses): cada rubrica tem uma ação — débito numa conta (proventos),
crédito numa conta (descontos), débito e crédito (informativas como o FGTS) ou ignorar —; cada centro de custo da folha tem
o centro de custo contábil; e as contas fixas (líquido a pagar, INSS patronal, provisões). Rubrica nova, centro de custo sem
correspondência ou conta fora do plano bloqueiam o arquivo e aparecem para você decidir. Nada é lançado sozinho: o Saldovera
monta a prévia e o TXT (leiaute de lote com centro de custo, o mesmo das provisões); a importação é feita por você.

Lotes: um lote da folha por centro de custo (proventos, descontos, FGTS, INSS patronal e o líquido, que fecha o lote) e um lote
por centro de custo para cada provisão. Centro de custo só nas contas que o aceitam (mesma regra das notas: modo da empresa).
"""
from __future__ import annotations

import calendar
import hashlib
import json
import re
from collections import OrderedDict, defaultdict
from datetime import datetime, timezone
from decimal import Decimal

from fastapi import APIRouter, HTTPException, Request, UploadFile
from fastapi.responses import Response

router = APIRouter(prefix='/api/v22')
Z = Decimal('0')
MAX = 40 * 1024 * 1024
TIPOS = OrderedDict([('movimentos', 'Movimentos'), ('resumo', 'Resumo com as bases por centro de custo'),
                     ('ferias', 'Provisão de férias'), ('decimo', 'Provisão de 13º salário')])
ACOES = ('debito', 'credito', 'par', 'ignorar')
# contas fixas: chave -> (rótulo, lados)
FIXAS = OrderedDict([
    ('liquido', ('Líquido a pagar (fecha o lote da folha)', ('credito',))),
    ('inss_empresa', ('INSS da empresa (patronal)', ('debito', 'credito'))),
    ('inss_rat', ('RAT', ('debito', 'credito'))),
    ('inss_terceiros', ('Terceiros (outras entidades)', ('debito', 'credito'))),
    ('ferias', ('Provisão de férias + 1/3', ('debito', 'credito'))),
    ('ferias_inss', ('INSS sobre a provisão de férias', ('debito', 'credito'))),
    ('ferias_fgts', ('FGTS sobre a provisão de férias', ('debito', 'credito'))),
    ('decimo', ('Provisão de 13º salário', ('debito', 'credito'))),
    ('decimo_inss', ('INSS sobre a provisão de 13º', ('debito', 'credito'))),
    ('decimo_fgts', ('FGTS sobre a provisão de 13º', ('debito', 'credito'))),
])
HIST_FIXO = {'inss_empresa': 'INSS EMPRESA', 'inss_rat': 'INSS RAT', 'inss_terceiros': 'INSS TERCEIROS',
             'ferias': 'PROVISAO FERIAS + 1/3', 'ferias_inss': 'PROVISAO INSS S/ FERIAS', 'ferias_fgts': 'PROVISAO FGTS S/ FERIAS',
             'decimo': 'PROVISAO 13 SALARIO', 'decimo_inss': 'PROVISAO INSS S/ 13 SALARIO', 'decimo_fgts': 'PROVISAO FGTS S/ 13 SALARIO'}
NUM = r'-?(?:\d{1,3}(?:[ .]\d{3})*)?,\d{2}'


def _agora():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


def _d(s) -> Decimal:
    t = str(s).strip().replace(' ', '').replace('.', '')
    neg = t.startswith('-')
    t = t.lstrip('-')
    if t.startswith(','):
        t = '0' + t
    v = Decimal(t.replace(',', '.'))
    return -v if neg else v


def _br(v) -> str:
    v = Decimal(v)
    s = f'{abs(v):,.2f}'.replace(',', 'X').replace('.', ',').replace('X', '.')
    return ('-' if v < 0 else '') + s


def _paginas(raw: bytes):
    from hub_imports import _pdf_text
    return _pdf_text(raw)


def _numeros(txt: str, estilo: str):
    """Valores da linha no estilo do documento (milhar com ponto ou com espaço; v. valores_br)."""
    from valores_br import padrao
    return [_d(x) for x in re.findall(r'-?' + padrao(estilo), txt)]


# ------------------------------------------------------------------ leitores
def tipo_documento(paginas) -> str:
    cab = (paginas[0] if paginas else '').upper()
    if 'MOVIMENTOS' in cab and 'CENTRO DE CUSTO:' in cab and 'VALOR CALCULADO' in cab:
        return 'movimentos'
    if 'RESUMO DA FOLHA' in cab:
        return 'resumo'
    if 'PROVISÃO DE FÉRIAS' in cab or 'PROVISAO DE FERIAS' in cab:
        return 'ferias'
    if 'PROVISÃO DE 13' in cab or 'PROVISAO DE 13' in cab:
        return 'decimo'
    return ''


def ler_movimentos(raw: bytes, paginas) -> dict:
    import folha_cc_v370 as FC
    r = FC.ler(raw, paginas)
    linhas = []
    for l in r['linhas']:
        cod, _, nome = l['rubrica'].partition(' ')
        cc_cod, _, cc_nome = l['cc'].partition(' - ')
        linhas.append({'cc': cc_cod.strip(), 'cc_nome': cc_nome.strip(), 'rubrica': cod, 'nome': nome.strip(),
                       'tipo': l['tipo'][0], 'valor': str(l['valor']), 'empregado': l['empregado']})
    return {'competencias': [r['competencia']], 'cnpj': r['cnpj'], 'linhas': linhas, 'empregados': r['empregados'],
            'centros': r['centros'], 'proventos': str(r['proventos']), 'descontos': str(r['descontos']),
            'avisos': r['avisos'][:-1]}


_CC_RES = re.compile(r'^C\.Custo:\s*(\d+)\s*-\s*(.+)$')
_LIQ_CC = re.compile(rf'^Liquido C\.Custo:\s*({NUM})\s*$')
_BASE = {'segurados': re.compile(rf'^Segurados:\s*({NUM})(?:\s|$)'), 'empresa': re.compile(rf'^Empresa:\s*({NUM})(?:\s|$)'),
         'rat': re.compile(rf'^RAT:\s*({NUM})(?:\s|$)'), 'terceiros': re.compile(rf'^Terceiros:\s*({NUM})(?:\s|$)'),
         'total_inss': re.compile(rf'^Total INSS:\s*({NUM})(?:\s|$)')}


def ler_resumo(paginas) -> dict:
    """Resumo Mensal por centro de custo com o resumo das bases: encargos patronais e líquido de cada centro de custo."""
    texto = '\n'.join(paginas)
    comp = re.search(r'Competência:\s*(\d{2})/(\d{4})', texto)
    if not comp:
        raise ValueError('Resumo da folha sem competência no cabeçalho: nada foi importado.')
    if 'Resumo das bases do Centro de Custo' not in texto:
        raise ValueError('Este Resumo não traz os encargos por centro de custo. No sistema de folha, emita o Resumo Mensal com '
                         '"Totalizar: Por Centro de Custo" e, na aba Opções, "Emitir resumo das bases".')
    if len(set(re.findall(r'Competência:\s*(\d{2}/\d{4})', texto))) > 1:
        raise ValueError('Resumo com mais de uma competência: emita um mês por vez.')
    centros, geral, cc, bloco = OrderedDict(), {}, None, None
    for ln in texto.splitlines():
        ln = ln.strip()
        m = _CC_RES.match(ln)
        if m:
            cc = m.group(1)
            centros.setdefault(cc, {'nome': m.group(2).strip(), 'liquido': None})
            bloco = None
            continue
        m = _LIQ_CC.match(ln)
        if m and cc:
            centros[cc]['liquido'] = _d(m.group(1))
            continue
        if ln.startswith('Resumo das bases do Centro de Custo'):
            bloco = cc
            continue
        if ln.startswith('Total: Resumo Geral'):
            bloco = '__geral'
            continue
        if bloco:
            for k, rx in _BASE.items():
                mm = rx.match(ln)
                if mm:
                    alvo = geral if bloco == '__geral' else centros[bloco]
                    alvo.setdefault(k, _d(mm.group(1)))
    if not centros:
        raise ValueError('Resumo sem centros de custo: emita com "Totalizar: Por Centro de Custo".')
    if not geral:
        raise ValueError('Resumo sem o "Resumo Geral" no fim: arquivo incompleto, nada foi importado.')
    erros = []
    for cc, v in centros.items():
        if v['liquido'] is None:
            erros.append(f'centro de custo {cc} sem "Liquido C.Custo"')
        if 'empresa' not in v:
            erros.append(f'centro de custo {cc} sem o resumo das bases')
    ajustes = []
    if not erros:
        # O sistema de folha avisa: totalizado por centro de custo pode haver diferença de arredondamento. O Resumo Geral é o que
        # vai para a guia; diferença de até R$ 1,00 fica no centro de custo de maior valor (com aviso). Acima disso, bloqueia.
        for k in ('empresa', 'rat', 'terceiros'):
            soma = sum((v.get(k, Z) for v in centros.values()), Z)
            dif = geral.get(k, Z) - soma
            if not dif:
                continue
            if abs(dif) > Decimal('1.00'):
                erros.append(f'{k}: soma dos centros de custo {_br(soma)} x Resumo Geral {_br(geral.get(k, Z))}')
                continue
            maior = max(centros, key=lambda c: centros[c].get(k, Z))
            centros[maior][k] = centros[maior].get(k, Z) + dif
            ajustes.append(f'{ {"empresa": "INSS da empresa", "rat": "RAT", "terceiros": "terceiros"}[k]} {_br(dif)} no centro de custo {maior}')
    if erros:
        raise ValueError(f'O Resumo não confere ({len(erros)} divergência(s)); nada foi importado. Ex.: {erros[0]}')
    ser = lambda v: {k: (str(x) if isinstance(x, Decimal) else x) for k, x in v.items()}
    cnpj = re.search(r'CNPJ:\s*([\d./-]+)', texto)
    return {'competencias': [f'{comp.group(2)}-{comp.group(1)}'], 'cnpj': re.sub(r'\D', '', cnpj.group(1)) if cnpj else '',
            'centros': {k: ser(v) for k, v in centros.items()}, 'geral': ser(geral),
            'avisos': [f'Resumo conferido: INSS da empresa, RAT e terceiros de {len(centros)} centros de custo fecham com o Resumo Geral '
                       f'(empresa {_br(geral["empresa"])}, RAT {_br(geral["rat"])}, terceiros {_br(geral["terceiros"])}).']
                      + ([f'Arredondamento por centro de custo ajustado para fechar com o Resumo Geral: {"; ".join(ajustes)}.'] if ajustes else [])}


_PROV_CAB = re.compile(r'PROVIS[ÃA]O DE (F[ÉE]RIAS|13o?\.? SAL[ÁA]RIO) M[ÊE]S:\s*(\d{2})/(\d{4})', re.I)
_PROV_CC = re.compile(r'^Centro de Custo\s*:\s*(\d+)\s*-\s*(.+)$')
_PROV_TOT = re.compile(r'^Total\s*:\s*(.+)$')
_PROV_GER = re.compile(r'^Total Geral\s*:\s*(.+)$')
# colunas numéricas no fim de cada linha: férias = salário, média, 1/3, devido, mês, INSS, FGTS, PIS; 13º = salário, média,
# devido, mês, INSS, FGTS, PIS. Usamos mês, INSS, FGTS e PIS (as quatro últimas).
_NCOL = {'ferias': 8, 'decimo': 7}


def ler_provisao(paginas) -> dict:
    """Provisão de férias ou de 13º (modelo analítico, quebra por centro de custo), um ou vários meses."""
    from valores_br import estilo_milhar
    texto = '\n'.join(paginas)
    estilo = estilo_milhar(texto)
    tipo = None
    meses = OrderedDict()
    comp = cc = None
    erros = []
    for ln in texto.splitlines():
        ln = ln.strip()
        m = _PROV_CAB.search(ln)
        if m:
            t = 'ferias' if m.group(1).upper().startswith('F') else 'decimo'
            if tipo and t != tipo:
                raise ValueError('O arquivo mistura provisão de férias e de 13º: importe um relatório de cada vez.')
            tipo = t
            comp = f'{m.group(3)}-{m.group(2)}'
            meses.setdefault(comp, {'centros': OrderedDict(), 'geral': None})
            continue
        if not comp:
            continue
        n = _NCOL[tipo]
        g = _PROV_GER.match(ln)
        if g:
            v = _numeros(g.group(1), estilo)
            if len(v) != n:
                erros.append(f'{comp}: linha "Total Geral" fora do layout')
                continue
            meses[comp]['geral'] = v[-4:]
            cc = None
            continue
        m = _PROV_CC.match(ln)
        if m:
            cc = m.group(1)
            meses[comp]['centros'].setdefault(cc, {'nome': m.group(2).strip(), 'soma': [Z] * 4, 'total': None, 'empregados': 0})
            continue
        if not cc:
            continue
        t = _PROV_TOT.match(ln)
        if t:
            v = _numeros(t.group(1), estilo)
            if len(v) != n:
                erros.append(f'{comp} centro de custo {cc}: linha de total fora do layout')
                continue
            meses[comp]['centros'][cc]['total'] = v[-4:]
            continue
        if re.match(r'^\d+ ', ln):
            v = _numeros(ln, estilo)
            if len(v) >= n:
                c = meses[comp]['centros'][cc]
                c['soma'] = [a + b for a, b in zip(c['soma'], v[-4:])]
                c['empregados'] += 1
    if not tipo or not meses:
        raise ValueError('Não é o relatório de Provisão de Férias ou de 13º salário do sistema de folha.')
    saida = OrderedDict()
    for comp, d in meses.items():
        if not d['centros']:
            erros.append(f'{comp}: sem centros de custo (emita o modelo Analítico, ordem por centro de custo)')
            continue
        if d['geral'] is None:
            erros.append(f'{comp}: sem "Total Geral": arquivo incompleto')
            continue
        for cc, c in d['centros'].items():
            if c['total'] is None:
                erros.append(f'{comp} centro de custo {cc}: sem linha de total')
            elif c['soma'] != c['total']:
                erros.append(f'{comp} centro de custo {cc}: soma dos empregados {_br(c["soma"][0])} x total {_br(c["total"][0])}')
        soma = [sum((c['total'][i] for c in d['centros'].values() if c['total']), Z) for i in range(4)]
        if soma != d['geral']:
            erros.append(f'{comp}: soma dos centros de custo {_br(soma[0])} x Total Geral {_br(d["geral"][0])}')
        saida[comp] = {'centros': {cc: {'nome': c['nome'], 'mes': str(c['total'][0]), 'inss': str(c['total'][1]),
                                        'fgts': str(c['total'][2]), 'pis': str(c['total'][3]), 'empregados': c['empregados']}
                                   for cc, c in d['centros'].items() if c['total']},
                       'geral': {'mes': str(d['geral'][0]), 'inss': str(d['geral'][1]), 'fgts': str(d['geral'][2]), 'pis': str(d['geral'][3])}}
    if erros:
        raise ValueError(f'A provisão não confere ({len(erros)} divergência(s)); nada foi importado. Ex.: {erros[0]}')
    nome = 'férias' if tipo == 'ferias' else '13º salário'
    cnpj = re.search(r'CNPJ:\s*([\d./-]+)', texto)
    return {'tipo': tipo, 'competencias': list(saida), 'meses': saida, 'cnpj': re.sub(r'\D', '', cnpj.group(1)) if cnpj else '',
            'avisos': [f'Provisão de {nome} conferida ({", ".join(_mes(c) for c in saida)}): empregados, centros de custo e '
                       'Total Geral fecham.']}


def _mes(comp):
    return f'{comp[5:7]}/{comp[:4]}'


def ler(raw: bytes, paginas=None) -> dict:
    paginas = paginas if paginas is not None else _paginas(raw)
    tipo = tipo_documento(paginas)
    if not tipo:
        raise ValueError('Arquivo não reconhecido. Use os relatórios do sistema de folha: Movimentos (por centro de custo), Resumo '
                         'Mensal (por centro de custo, com as bases), Provisão de Férias ou Provisão de 13º (modelo analítico).')
    if tipo == 'movimentos':
        d = ler_movimentos(raw, paginas)
    elif tipo == 'resumo':
        d = ler_resumo(paginas)
    else:
        d = ler_provisao(paginas)
    d['tipo'] = tipo
    return d


# ------------------------------------------------------------------ parametrização e geração
def cfg_vazia():
    return {'rubricas': {}, 'cc': {}, 'contas': {}, 'mv_cc': {}}


def _conta_resultado_ok(plano, modo, sem, conta):
    import notas_mv_v353 as MV
    if modo == 'nao' or str(conta) in sem:
        return False
    return modo == 'todas' or MV.aceita_cc(plano, conta)


def _hist_rubrica(nome):
    return re.sub(r'\s+N[º°o]\s*\S+$', '', re.sub(r'\s+', ' ', str(nome or ''))).strip()


def gerar(comp: str, docs: dict, cfg: dict, plano: dict, modo_cc='resultado', sem_cc=frozenset(), cc_nomes=None) -> dict:
    """docs: {'movimentos': dados, 'resumo': dados, 'ferias': dados, 'decimo': dados} (os que houver) do mês `comp` (aaaa-mm).
    Devolve rubricas do mês, pendências, conferências, lotes (folha e provisões) e totais. Pendência impede o arquivo."""
    cc_nomes = cc_nomes or {}
    ano, mes = int(comp[:4]), int(comp[5:7])
    data = f'{calendar.monthrange(ano, mes)[1]:02d}/{mes:02d}/{ano}'
    rub_cfg, cc_map, fixas = cfg.get('rubricas') or {}, cfg.get('cc') or {}, cfg.get('contas') or {}
    pend, conf, avisos = [], [], []
    existe = lambda c: not plano or (str(c) in plano and plano[str(c)].get('analytical', True))

    def conta_ok(c, onde):
        if not c:
            pend.append({'tipo': 'conta', 'chave': onde, 'texto': f'{onde}: informe a conta'})
            return False
        if not existe(c):
            pend.append({'tipo': 'conta', 'chave': onde, 'texto': f'{onde}: a conta {c} não é analítica no plano de contas'})
            return False
        return True

    def cc_contabil(cc):
        v = str(cc_map.get(cc) or '').strip()
        return v

    mov = docs.get('movimentos')
    rubricas = OrderedDict()
    centros_folha = OrderedDict()
    por_cc = defaultdict(lambda: defaultdict(lambda: Z))     # cc -> rubrica -> valor
    if mov:
        for l in mov['linhas']:
            v = Decimal(l['valor'])
            r = rubricas.setdefault(l['rubrica'], {'rubrica': l['rubrica'], 'nome': l['nome'], 'tipo': l['tipo'], 'valor': Z, 'centros': set()})
            r['valor'] += v
            r['centros'].add(l['cc'])
            por_cc[l['cc']][l['rubrica']] += v
            centros_folha.setdefault(l['cc'], l['cc_nome'])
    for d in (docs.get('resumo'), docs.get('ferias'), docs.get('decimo')):
        if not d:
            continue
        cs = d['centros'] if 'centros' in d else (d['meses'].get(comp) or {}).get('centros', {})
        for cc, v in cs.items():
            centros_folha.setdefault(cc, v.get('nome', ''))

    # rubricas: ação e contas
    lista_rub = []
    for cod, r in rubricas.items():
        c = rub_cfg.get(cod) or {}
        acao = c.get('acao') or ''
        item = {'rubrica': cod, 'nome': r['nome'], 'tipo': r['tipo'], 'valor': _br(r['valor']), 'centros': len(r['centros']),
                'acao': acao, 'debito': c.get('debito', ''), 'credito': c.get('credito', ''), 'historico': c.get('historico', ''),
                'sugestao': {'P': 'debito', 'D': 'credito', 'I': 'ignorar'}.get(r['tipo'], 'ignorar'), 'problema': ''}
        if acao not in ACOES:
            item['problema'] = 'rubrica nova: escolha o que fazer com ela'
        elif acao in ('debito', 'par') and not (item['debito'] and existe(item['debito'])):
            item['problema'] = 'informe a conta de débito' if not item['debito'] else f'conta {item["debito"]} não é analítica no plano'
        elif acao in ('credito', 'par') and not (item['credito'] and existe(item['credito'])):
            item['problema'] = 'informe a conta de crédito' if not item['credito'] else f'conta {item["credito"]} não é analítica no plano'
        if item['problema']:
            pend.append({'tipo': 'rubrica', 'chave': cod, 'texto': f'Rubrica {cod} {r["nome"]}: {item["problema"]}'})
        lista_rub.append(item)

    # centros de custo
    lista_cc = []
    for cc, nome in centros_folha.items():
        alvo = cc_contabil(cc)
        lista_cc.append({'cc': cc, 'nome': nome, 'contabil': alvo, 'contabil_nome': cc_nomes.get(alvo, '')})
        if not alvo:
            pend.append({'tipo': 'cc', 'chave': cc, 'texto': f'Centro de custo {cc} {nome} da folha: informe o centro de custo contábil'})

    res = docs.get('resumo')
    fx = lambda k, lado: str((fixas.get(k) or {}).get(lado) or '').strip()
    if mov and not res:
        avisos.append('Sem o Resumo por centro de custo deste mês: o INSS da empresa, o RAT e os terceiros não entram no arquivo.')
    if mov:
        conta_ok(fx('liquido', 'credito'), 'Líquido a pagar (conta de crédito)')
    if res:
        for k in ('inss_empresa', 'inss_rat', 'inss_terceiros'):
            for lado in ('debito', 'credito'):
                conta_ok(fx(k, lado), f'{FIXAS[k][0]} ({"débito" if lado == "debito" else "crédito"})')
    for tp in ('ferias', 'decimo'):
        if docs.get(tp):
            for k in (tp, tp + '_inss', tp + '_fgts'):
                for lado in ('debito', 'credito'):
                    conta_ok(fx(k, lado), f'{FIXAS[k][0]} ({"débito" if lado == "debito" else "crédito"})')

    lotes = []
    so_ok = not any(p['tipo'] in ('rubrica', 'cc', 'conta') for p in pend)

    def linha(conta, valor, hist, cc_cont, lado):
        return {'lado': lado, 'conta': str(conta), 'valor': valor, 'hist': hist[:200],
                'cc': cc_cont if cc_cont and _conta_resultado_ok(plano, modo_cc, sem_cc, conta) else ''}

    def fecha(nome, cc, cc_cont, deb, cred, tipo):
        deb = [x for x in deb if x['valor'] != 0]
        cred = [x for x in cred if x['valor'] != 0]
        # valor negativo troca de lado (ex.: estorno de provisão)
        dd = [x for x in deb if x['valor'] > 0] + [{**x, 'lado': 'D', 'valor': -x['valor']} for x in cred if x['valor'] < 0]
        cc_ = [x for x in cred if x['valor'] > 0] + [{**x, 'lado': 'C', 'valor': -x['valor']} for x in deb if x['valor'] < 0]
        for x in dd:
            x['lado'] = 'D'
        for x in cc_:
            x['lado'] = 'C'
        td, tc = sum((x['valor'] for x in dd), Z), sum((x['valor'] for x in cc_), Z)
        if td != tc:
            raise ValueError(f'Lote {nome} não fecha: débitos {_br(td)} x créditos {_br(tc)}')
        if dd:
            lotes.append({'tipo': tipo, 'nome': nome, 'cc': cc, 'cc_contabil': cc_cont, 'data': data, 'linhas': dd + cc_, 'total': td})

    tot = defaultdict(lambda: Z)
    if mov and so_ok:
        for cc in sorted(por_cc, key=lambda x: int(x) if x.isdigit() else 0):
            cc_cont = cc_contabil(cc)
            suf = f' - CC {cc_cont} {cc_nomes.get(cc_cont) or centros_folha.get(cc, "")}'.rstrip()
            h = lambda n: f'FOLHA {_mes(comp)} {n}{suf}'
            deb, cred, liq = [], [], Z
            for cod, v in por_cc[cc].items():
                c = rub_cfg[cod]
                nome = c.get('historico') or _hist_rubrica(rubricas[cod]['nome'])
                if c['acao'] == 'debito':
                    deb.append(linha(c['debito'], v, h(nome), cc_cont, 'D')); liq += v
                    tot['proventos' if rubricas[cod]['tipo'] == 'P' else 'outros_debitos'] += v
                elif c['acao'] == 'credito':
                    cred.append(linha(c['credito'], v, h(nome), cc_cont, 'C')); liq -= v
                    tot['descontos' if rubricas[cod]['tipo'] == 'D' else 'outros_creditos'] += v
                elif c['acao'] == 'par':
                    deb.append(linha(c['debito'], v, h(nome), cc_cont, 'D'))
                    cred.append(linha(c['credito'], v, h(nome), cc_cont, 'C'))
                    tot['informativas'] += v
            if res:
                e = res['centros'].get(cc) or {}
                for k in ('inss_empresa', 'inss_rat', 'inss_terceiros'):
                    v = Decimal(e.get({'inss_empresa': 'empresa', 'inss_rat': 'rat', 'inss_terceiros': 'terceiros'}[k], '0'))
                    deb.append(linha(fx(k, 'debito'), v, h(HIST_FIXO[k]), cc_cont, 'D'))
                    cred.append(linha(fx(k, 'credito'), v, h(HIST_FIXO[k]), cc_cont, 'C'))
                    tot['encargos'] += v
                impresso = e.get('liquido')
                if impresso is not None and Decimal(impresso) != liq:
                    pend.append({'tipo': 'conferencia', 'chave': cc, 'texto': f'Centro de custo {cc}: o líquido calculado ({_br(liq)}) '
                                 f'não bate com o "Liquido C.Custo" do Resumo ({_br(Decimal(impresso))}). Confira as rubricas marcadas '
                                 'para ignorar (as com * no Resumo, como dependente de IRRF, não entram no líquido).'})
            if liq:
                cred.append(linha(fx('liquido', 'credito'), liq, h('LIQUIDO A PAGAR'), cc_cont, 'C'))
                tot['liquido'] += liq
            fecha(f'Folha · CC {cc} {centros_folha.get(cc, "")}', cc, cc_cont, deb, cred, 'folha')
        if res:
            conf.append(f'Líquido de cada centro de custo confere com o Resumo: {"sim" if not any(p["tipo"] == "conferencia" for p in pend) else "não"}')
    for tp, rot in (('ferias', 'Provisão de férias'), ('decimo', 'Provisão de 13º')):
        d = docs.get(tp)
        if not d or not so_ok:
            continue
        m = d['meses'].get(comp)
        if not m:
            continue
        for cc, v in m['centros'].items():
            cc_cont = cc_contabil(cc)
            suf = f' {_mes(comp)} - CC {cc_cont} {cc_nomes.get(cc_cont) or v.get("nome", "")}'.rstrip()
            deb, cred = [], []
            for k, campo in ((tp, 'mes'), (tp + '_inss', 'inss'), (tp + '_fgts', 'fgts')):
                val = Decimal(v[campo])
                deb.append(linha(fx(k, 'debito'), val, HIST_FIXO[k] + suf, cc_cont, 'D'))
                cred.append(linha(fx(k, 'credito'), val, HIST_FIXO[k] + suf, cc_cont, 'C'))
                tot[tp] += val
            if Decimal(v.get('pis') or '0'):
                avisos.append(f'{rot}, centro de custo {cc}: PIS sobre a provisão ({_br(Decimal(v["pis"]))}) não entra no arquivo.')
            fecha(f'{rot} · CC {cc} {v.get("nome", "")}', cc, cc_cont, deb, cred, tp)
    for tp, rot in (('ferias', 'Provisão de férias'), ('decimo', 'Provisão de 13º')):
        if docs.get(tp) and not docs[tp]['meses'].get(comp):
            avisos.append(f'{rot}: o relatório importado não tem {_mes(comp)}.')
        if mov and not docs.get(tp):
            avisos.append(f'{rot}: sem relatório deste mês (o sistema de folha ainda não calculou ou não foi importado).')
    td = sum((l['valor'] for lt in lotes for l in lt['linhas'] if l['lado'] == 'D'), Z)
    tc = sum((l['valor'] for lt in lotes for l in lt['linhas'] if l['lado'] == 'C'), Z)
    if mov:
        conf.insert(0, f'Movimentos conferido: {mov["empregados"]} empregados em {mov["centros"]} centros de custo '
                       f'(proventos {_br(Decimal(mov["proventos"]))}).')
    return {'competencia': comp, 'data': data, 'rubricas': lista_rub, 'centros': lista_cc, 'pendencias': pend, 'avisos': avisos,
            'conferencias': conf, 'lotes': lotes, 'totais': {k: v for k, v in tot.items()}, 'debitos': td, 'creditos': tc,
            'pode_gerar': bool(lotes) and not pend}


def arquivo(lotes) -> bytes:
    """Leiaute de lote com centro de custo (o mesmo das provisões e da conciliação): Data;Débito;Crédito;Valor;Cód.Hist;
    Complemento;Inicia lote;Matriz/Filial;CC débito;CC crédito. A primeira linha de cada lote leva "1"."""
    limpa = lambda t: re.sub(r'\s+', ' ', re.sub(r'[;\r\n\t]+', ' ', str(t or ''))).strip()[:200]
    out = []
    for lt in lotes:
        for i, l in enumerate(lt['linhas']):
            d, c = (l['conta'], '') if l['lado'] == 'D' else ('', l['conta'])
            out.append(';'.join([lt['data'], d, c, f"{l['valor']:.2f}".replace('.', ','), '', limpa(l['hist']), '1' if i == 0 else '', '',
                                 l['cc'] if l['lado'] == 'D' else '', l['cc'] if l['lado'] == 'C' else '']))
    return ('\r\n'.join(out) + '\r\n').encode('cp1252', errors='replace')


def arquivo_mv(lotes, depara_cc=None) -> bytes:
    """v3.0.202 — o mesmo conteúdo no leiaute de importação do SoulMV (Contabilidade › Liberação de Movimentações › Geral, tipo "Geral"):
    registro de 216 posições — 1-8 nº da contrapartida (um por lote: é o que vira o código de movimento), 9-16 data DDMMAAAA,
    17-26 reduzido de crédito, 27-36 reduzido de débito, 37-48 valor, 49-52 histórico padrão, 53-56 setor de crédito, 57-60 setor de débito,
    61-72 valor do setor, 73-132 descrição, 133-136 empresa de origem, 137-216 contas auxiliares. Cada lote fecha em zero e todas as
    partidas levam o setor do lote (o MV recusa despesa sem setor). depara_cc troca o centro de custo contábil pelo setor do MV."""
    import unicodedata
    depara = {str(k): str(v) for k, v in (depara_cc or {}).items()}
    asc = lambda t: re.sub(r'\s+', ' ', unicodedata.normalize('NFKD', str(t or '')).encode('ascii', 'ignore').decode()).strip()
    out = []
    for n, lt in enumerate(lotes, start=1):
        if n > 99999999:
            raise ValueError('Lotes demais para um arquivo do MV')
        dia, mes, ano = lt['data'].split('/')
        base = str(lt.get('cc_contabil') or '')
        for l in lt['linhas']:
            conta, cc = str(l['conta']), str(l.get('cc') or base or '')
            cc = depara.get(cc, cc)
            if not conta.isdigit() or len(conta) > 10:
                raise ValueError(f'Conta {conta}: o MV aceita só o código reduzido numérico')
            if cc and (not cc.isdigit() or len(cc) > 4):
                raise ValueError(f'Centro de custo {cc}: o MV aceita setor numérico de até 4 dígitos')
            v = int((l['valor'] * 100).to_integral_value())
            if v <= 0 or v > 999999999999:
                raise ValueError(f'Valor fora do leiaute do MV no lote {lt["nome"]}')
            cred, deb = (0, int(conta)) if l['lado'] == 'D' else (int(conta), 0)
            sc, sd = (0, int(cc or 0)) if l['lado'] == 'D' else (int(cc or 0), 0)
            reg = f'{n:08d}{dia}{mes}{ano}{cred:010d}{deb:010d}{v:012d}0000{sc:04d}{sd:04d}{v:012d}{asc(l["hist"])[:60]:<60}0000' + ' ' * 80
            if len(reg) != 216:
                raise ValueError('Registro do MV fora de 216 posições')
            out.append(reg)
    return ('\r\n'.join(out) + '\r\n').encode('latin-1')


# ------------------------------------------------------------------ banco
def _tabelas(db):
    db.execute('''CREATE TABLE IF NOT EXISTS folha_lanc_docs_v3199 (company_id TEXT NOT NULL, sha TEXT NOT NULL, tipo TEXT NOT NULL,
        competencias TEXT NOT NULL, nome TEXT NOT NULL, dados TEXT NOT NULL, em TEXT NOT NULL, PRIMARY KEY(company_id, sha))''')
    db.execute('CREATE TABLE IF NOT EXISTS folha_lanc_cfg_v3199 (company_id TEXT PRIMARY KEY, cfg TEXT NOT NULL, em TEXT NOT NULL)')
    db.execute('''CREATE TABLE IF NOT EXISTS folha_lanc_exp_v3199 (company_id TEXT NOT NULL, competencia TEXT NOT NULL, em TEXT NOT NULL,
        lotes INTEGER NOT NULL, total TEXT NOT NULL, PRIMARY KEY(company_id, competencia, em))''')


def _cfg(db, cid):
    _tabelas(db)
    r = db.execute('SELECT cfg FROM folha_lanc_cfg_v3199 WHERE company_id=?', (cid,)).fetchone()
    c = cfg_vazia()
    if r:
        c.update(json.loads(r[0]))
    return c


def _docs(db, cid):
    _tabelas(db)
    return [{'sha': r[0], 'tipo': r[1], 'competencias': json.loads(r[2]), 'nome': r[3], 'dados': json.loads(r[4]), 'em': r[5]}
            for r in db.execute('SELECT sha,tipo,competencias,nome,dados,em FROM folha_lanc_docs_v3199 WHERE company_id=? ORDER BY em', (cid,))]


def _do_mes(docs, comp):
    """O documento mais recente de cada tipo que cobre o mês."""
    out = {}
    for d in docs:
        if comp in d['competencias']:
            out[d['tipo']] = d['dados']
    return out


def _cc_nomes(db, cid):
    try:
        import centro_custo_conc_v3104 as CCC
        return {c['code']: c['nome'] for c in CCC.centros(db, cid)}
    except Exception:
        return {}


def _ctx(req, company_id, gravar=False):
    from hub_api import _db, _local
    from hub_setup import only
    _local(req, gravar)
    return only(company_id), _db


def _previa(db, cid, comp):
    import notas_mv_v353 as MV
    docs = _docs(db, cid)
    dm = _do_mes(docs, comp)
    plano = MV._plano(db, cid)
    try:
        return gerar(comp, dm, _cfg(db, cid), plano, MV.modo_cc(db, cid), MV.contas_sem_cc(db, cid), _cc_nomes(db, cid))
    except ValueError as e:
        raise HTTPException(422, str(e))


def _ser_previa(p):
    return {**p, 'debitos': _br(p['debitos']), 'creditos': _br(p['creditos']), 'totais': {k: _br(v) for k, v in p['totais'].items()},
            'lotes': [{**lt, 'total': _br(lt['total']), 'linhas': [{**l, 'valor': _br(l['valor'])} for l in lt['linhas']]} for lt in p['lotes']]}


@router.get('/company/{company_id}/folha-lanc')
def rota_estado(company_id: str, req: Request):
    cid, _db = _ctx(req, company_id)
    with _db() as db:
        docs = _docs(db, cid)
        cfg = _cfg(db, cid)
        exp = [{'competencia': r[0], 'em': r[1], 'lotes': r[2], 'total': r[3]} for r in
               db.execute('SELECT competencia,em,lotes,total FROM folha_lanc_exp_v3199 WHERE company_id=? ORDER BY em DESC', (cid,))]
        cc_nomes = _cc_nomes(db, cid)
    meses = sorted({c for d in docs for c in d['competencias']}, reverse=True)
    return {'competencias': [{'competencia': c, 'docs': {t: next((d['nome'] for d in reversed(docs) if d['tipo'] == t and c in d['competencias']), '')
                                                          for t in TIPOS}} for c in meses],
            'arquivos': [{'sha': d['sha'], 'tipo': d['tipo'], 'tipo_nome': TIPOS[d['tipo']], 'nome': d['nome'], 'competencias': d['competencias'],
                          'em': d['em']} for d in reversed(docs)],
            'cfg': cfg, 'fixas': [{'chave': k, 'rotulo': v[0], 'lados': list(v[1])} for k, v in FIXAS.items()],
            'centros_contabeis': [{'code': k, 'nome': v} for k, v in cc_nomes.items()], 'exportacoes': exp, 'tipos': TIPOS}


@router.post('/company/{company_id}/folha-lanc/ler')
async def rota_ler(company_id: str, req: Request, file: UploadFile):
    cid, _db = _ctx(req, company_id, True)
    raw = await file.read(MAX + 1)
    if len(raw) > MAX:
        raise HTTPException(413, 'Arquivo acima de 40 MB')
    if not raw.startswith(b'%PDF'):
        raise HTTPException(422, 'Use o PDF do relatório do sistema de folha')
    try:
        # v3.0.200: a leitura (Resumo de 30+ páginas leva dezenas de segundos) roda fora da linha principal: o resto do sistema
        # continua respondendo durante a importação
        from starlette.concurrency import run_in_threadpool
        d = await run_in_threadpool(ler, raw)
    except ValueError as e:
        raise HTTPException(422, str(e))
    sha = hashlib.sha256(raw).hexdigest()
    import hub_api
    from hub_setup import company_record
    with _db() as db:
        rec = company_record(db, cid)
        cnpj = re.sub(r'\D', '', str(rec[0] or ''))
        if cnpj and d.get('cnpj') and d['cnpj'] != cnpj:
            raise HTTPException(409, f'O relatório é de outro CNPJ ({d["cnpj"]}); a empresa aberta é {cnpj}. Nada foi importado.')
        _tabelas(db)
        if db.execute('SELECT 1 FROM folha_lanc_docs_v3199 WHERE company_id=? AND sha=?', (cid, sha)).fetchone():
            raise HTTPException(409, 'Este relatório já foi importado')
        # o mesmo relatório emitido de novo muda só a hora de emissão: compara o conteúdo lido
        sem_aviso = lambda x: json.dumps({k: v for k, v in x.items() if k != 'avisos'}, sort_keys=True, ensure_ascii=False)
        for (dados,) in db.execute('SELECT dados FROM folha_lanc_docs_v3199 WHERE company_id=? AND tipo=?', (cid, d['tipo'])):
            if sem_aviso(json.loads(dados)) == sem_aviso(d):
                raise HTTPException(409, 'Este relatório já foi importado (mesmo conteúdo)')
        pasta = hub_api.STORE / 'folha_lanc' / cid
        pasta.mkdir(parents=True, exist_ok=True)
        (pasta / f'{sha}.pdf').write_bytes(raw)
        db.execute('INSERT INTO folha_lanc_docs_v3199 VALUES (?,?,?,?,?,?,?)',
                   (cid, sha, d['tipo'], json.dumps(d['competencias']), (file.filename or 'relatorio.pdf')[:120], json.dumps(d, ensure_ascii=False), _agora()))
    return {'ok': True, 'sha': sha, 'tipo': d['tipo'], 'tipo_nome': TIPOS[d['tipo']], 'competencias': d['competencias'], 'avisos': d.get('avisos', [])}


@router.delete('/company/{company_id}/folha-lanc/{sha}')
def rota_excluir(company_id: str, sha: str, req: Request):
    cid, _db = _ctx(req, company_id, True)
    import hub_api
    with _db() as db:
        _tabelas(db)
        if not db.execute('DELETE FROM folha_lanc_docs_v3199 WHERE company_id=? AND sha=?', (cid, sha)).rowcount:
            raise HTTPException(404, 'Relatório não encontrado')
    (hub_api.STORE / 'folha_lanc' / cid / f'{sha}.pdf').unlink(missing_ok=True)
    return {'ok': True}


def _comp_ok(comp):
    if not re.fullmatch(r'\d{4}-\d{2}', str(comp or '')) or not 1 <= int(comp[5:7]) <= 12:
        raise HTTPException(422, 'Competência no formato aaaa-mm')
    return comp


@router.get('/company/{company_id}/folha-lanc/previa')
def rota_previa(company_id: str, req: Request, comp: str):
    cid, _db = _ctx(req, company_id)
    _comp_ok(comp)
    with _db() as db:
        return _ser_previa(_previa(db, cid, comp))


@router.post('/company/{company_id}/folha-lanc/cfg')
async def rota_cfg(company_id: str, req: Request):
    """Grava partes da parametrização: {rubricas: {cod: {acao, debito, credito, historico} | null}, cc: {cc_folha: cc_contabil | ''},
    contas: {chave: {debito, credito}}}. Contas são conferidas no plano (analíticas)."""
    import notas_mv_v353 as MV
    cid, _db = _ctx(req, company_id, True)
    try:
        o = await req.json()
    except Exception:
        raise HTTPException(422, 'Envie a parametrização em JSON')
    if not isinstance(o, dict):
        raise HTTPException(422, 'Envie a parametrização em JSON')
    with _db() as db:
        cfg = _cfg(db, cid)
        for cod, r in (o.get('rubricas') or {}).items():
            if not re.fullmatch(r'\d{1,6}', str(cod)):
                raise HTTPException(422, f'Rubrica "{cod}": use o código numérico')
            if r is None:
                cfg['rubricas'].pop(str(cod), None)
                continue
            acao = str(r.get('acao') or '')
            if acao not in ACOES:
                raise HTTPException(422, f'Rubrica {cod}: ação deve ser débito, crédito, débito e crédito ou ignorar')
            item = {'acao': acao}
            if acao in ('debito', 'par'):
                item['debito'] = MV._conta_ok(db, cid, r.get('debito'))
            if acao in ('credito', 'par'):
                item['credito'] = MV._conta_ok(db, cid, r.get('credito'))
            h = re.sub(r'\s+', ' ', str(r.get('historico') or '')).strip()[:80]
            if h:
                item['historico'] = re.sub(r'[;\r\n]', ' ', h)
            cfg['rubricas'][str(cod)] = item
        for cc, alvo in (o.get('cc') or {}).items():
            if not re.fullmatch(r'\d{1,9}', str(cc)) or (alvo and not re.fullmatch(r'\d{1,9}', str(alvo))):
                raise HTTPException(422, 'Centro de custo: use os códigos numéricos (folha e contábil)')
            if alvo:
                cfg['cc'][str(cc)] = str(alvo)
            else:
                cfg['cc'].pop(str(cc), None)
        for cc, alvo in (o.get('mv_cc') or {}).items():                                # v3.0.202: centro de custo contábil → setor do MV
            if not re.fullmatch(r'\d{1,9}', str(cc)) or (alvo and not re.fullmatch(r'\d{1,4}', str(alvo))):
                raise HTTPException(422, 'Setor do MV: use os códigos numéricos (centro de custo contábil e setor de até 4 dígitos)')
            cfg.setdefault('mv_cc', {})
            if alvo:
                cfg['mv_cc'][str(cc)] = str(alvo)
            else:
                cfg['mv_cc'].pop(str(cc), None)
        for k, v in (o.get('contas') or {}).items():
            if k not in FIXAS:
                raise HTTPException(422, f'Conta fixa desconhecida: {k}')
            cfg['contas'][k] = {lado: MV._conta_ok(db, cid, (v or {}).get(lado)) for lado in FIXAS[k][1]}
        db.execute('INSERT OR REPLACE INTO folha_lanc_cfg_v3199 VALUES (?,?,?)', (cid, json.dumps(cfg, ensure_ascii=False), _agora()))
    return {'ok': True, 'cfg': cfg}


@router.get('/company/{company_id}/folha-lanc/txt')
def rota_txt(company_id: str, req: Request, comp: str, partes: str = 'folha,ferias,decimo', destino: str = 'dominio'):
    cid, _db = _ctx(req, company_id, True)
    _comp_ok(comp)
    if destino not in ('dominio', 'mv'):
        raise HTTPException(422, 'Destino do arquivo: dominio ou mv')
    quer = {p for p in partes.split(',') if p in ('folha', 'ferias', 'decimo')}
    if not quer:
        raise HTTPException(422, 'Escolha o que vai no arquivo: folha, ferias e/ou decimo')
    with _db() as db:
        p = _previa(db, cid, comp)
        if p['pendencias']:
            raise HTTPException(409, f'Há {len(p["pendencias"])} pendência(s) antes do arquivo. Ex.: {p["pendencias"][0]["texto"]}')
        lotes = [lt for lt in p['lotes'] if lt['tipo'] in quer]
        if not lotes:
            raise HTTPException(409, 'Nada para gerar neste mês com o que foi escolhido')
        total = sum((lt['total'] for lt in lotes), Z)
        depara = (_cfg(db, cid).get('mv_cc') or {}) if destino == 'mv' else {}
        db.execute('INSERT OR REPLACE INTO folha_lanc_exp_v3199 VALUES (?,?,?,?,?)', (cid, comp, _agora(), len(lotes), str(total)))
    foi = [t for t in ('folha', 'ferias', 'decimo') if any(lt['tipo'] == t for lt in lotes)]
    cab = {'X-DMF-Lotes': str(len(lotes)), 'X-DMF-Total': _br(total), 'X-DMF-Destino': destino}
    if destino == 'mv':
        try:
            corpo = arquivo_mv(lotes, depara)
        except ValueError as e:
            raise HTTPException(409, str(e))
        nome = f'FOLHA_{comp[5:7]}_{comp[:4]}_{"_".join(foi).upper()}_MV.txt'
        return Response(corpo, media_type='text/plain; charset=iso-8859-1', headers={'Content-Disposition': f'attachment; filename="{nome}"', **cab})
    nome = f'FOLHA_{comp[5:7]}_{comp[:4]}_{"_".join(foi).upper()}_LOTE_CC.txt'
    return Response(arquivo(lotes), media_type='text/plain; charset=windows-1252',
                    headers={'Content-Disposition': f'attachment; filename="{nome}"', **cab})
