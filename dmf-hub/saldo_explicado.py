"""v3.0.135: Saldo explicado — composição do saldo de uma conta por documento e pontos de atenção (função pura).

Serve para qualquer conta com terceiros (clientes, fornecedores, adiantamentos), de qualquer empresa. A fonte é o
Razão já importado; o Balancete continua sendo a referência do saldo (a tela mostra a diferença entre os dois).

Composição: cada documento (número de nota, fatura ou título citado no histórico) com o que foi lançado no lado
natural da conta e o que foi baixado no lado oposto. O saldo anterior entra numa linha própria, "sem composição
detalhada": não é distribuído entre documentos. A soma das linhas é sempre igual ao saldo do Razão (nada é ajustado).

Vínculo: baixa e documento com o MESMO NÚMERO no histórico = vínculo pelo número. Baixa sem número que tem o valor de
um documento em aberto = CANDIDATO (mesmo valor não confirma pagamento; a tela mostra como candidato).

Pontos de atenção (indícios para revisão, nunca prova de erro):
  BAIXA_SEM_DOCUMENTO        baixa com número de documento que não está lançado na conta;
  DOCUMENTO_EM_OUTRA_CONTA   o documento está lançado em outra conta do mesmo grupo, com valor compatível e em aberto;
  DOCUMENTO_SO_NO_FISCAL     o documento está no relatório fiscal importado, mas não nesta conta;
  BAIXA_DUPLICADA            o mesmo documento baixado mais de uma vez pelo valor cheio;
  BAIXA_COM_ENCARGOS         baixa até 5% acima do documento (possíveis juros, multa ou outro valor no título);
  BAIXA_MAIOR                baixa acima do documento sem explicação nas fontes;
  LANCADO_ACIMA_DO_FISCAL    valor lançado para o documento maior que o valor dele no relatório fiscal;
  CITA_OUTRA_CONTA           o histórico da baixa traz o nome de outra conta do mesmo grupo;
  SALDO_ANTERIOR_CONTRARIO   o saldo já vinha do lado contrário no início do Razão;
  SEM_IDENTIFICACAO          baixa sem número e sem documento em aberto de valor compatível;
  CONTA_PARECIDA             (informativo) outra conta com nome parecido e saldo do lado natural.

Nada é lançado. A reclassificação aparece só como texto "a conferir", com as duas contas envolvidas.
"""
from __future__ import annotations

import re
import unicodedata
from collections import defaultdict
from datetime import date
from decimal import Decimal
from itertools import combinations

Z = Decimal('0')
CENT = Decimal('0.02')
ENCARGOS_MAX = Decimal('0.05')      # até 5% acima do documento: possíveis encargos
ENCARGOS_MIN = Decimal('1.00')
JANELA_AGRUPADA = 45                # dias entre baixas que, somadas, fecham um documento
JANELA_ANTERIOR = 120               # dias em que baixas sem documento ainda podem ser do saldo anterior

# número de documento no histórico: NF, NF-e, NFS-e, nota fiscal, fatura, duplicata, título, CT-e
_DOC = re.compile(r'(?<![A-Z0-9])(?:NFS?-?E|NF|N\.F\.?|NOTA\s+FISCAL|FAT(?:URA)?|DUPL(?:ICATA)?|TITULO|CT-?E)[\s.:\-]*'
                  r'(?:N[º°O.]?\s*)?(\d{2,20})(?!\d)')
# documento de outro estabelecimento citado só como referência: "(NF 82 FILIAL)", "NF 99 DA FILIAL"
_REF_FILIAL = re.compile(r'(?:NFS?-?E|NF|NOTA\s+FISCAL)\s*(\d{1,9})\s*(?:DA\s+|DE\s+)?(?:FILIAL|MATRIZ)')
_VAZIAS = {'LTDA', 'EIRELI', 'EPP', 'ME', 'SA', 'S/A', 'COMERCIO', 'COMERCIAL', 'INDUSTRIA', 'DISTRIBUIDORA', 'DISTRIBUICAO',
           'ALIMENTOS', 'SERVICOS', 'DE', 'DA', 'DO', 'DOS', 'DAS', 'E', 'EM', 'PAGTO', 'PAGAMENTO', 'RECEB', 'RECEBIMENTO',
           'NF', 'NFE', 'NFSE', 'REF', 'PIX', 'BOLETO', 'TED', 'DOC', 'FORNECEDOR', 'FORNECEDORES', 'CLIENTE', 'CLIENTES',
           'LOGISTICA', 'IMPORTACAO', 'EXPORTACAO', 'REPRESENTACAO', 'REPRESENTACOES', 'TRANSPORTES', 'BRASIL', 'GRUPO', 'CIA',
           'COMPANHIA', 'NOTA', 'FISCAL', 'PAGO', 'PAGA', 'PARC', 'PARCELA', 'JUROS', 'MULTA', 'ESTORNO', 'VALOR', 'CONFORME',
           'CFE', 'COMPRA', 'COMPRAS', 'VENDA', 'VENDAS', 'SERVICO', 'TITULO', 'FATURA', 'FILIAL', 'MATRIZ', 'CONTA', 'BANCO',
           'TRANSF', 'TRANSFERENCIA', 'DEB', 'CRED', 'DIVERSOS', 'NACIONAIS', 'OUTROS', 'OUTRAS', 'MATERIAIS', 'MATERIAL',
           'ATACADISTA', 'VAREJISTA', 'PRODUTOS', 'EQUIPAMENTOS', 'MAQUINAS', 'COOPERATIVA', 'CENTRAL', 'ASSOCIACAO',
           'IND', 'COM', 'IMP', 'EXP', 'ALIM', 'LOG', 'DIST', 'DISTR', 'ATAC', 'REPR', 'SERV', 'PROD', 'GERAL', 'NOVA', 'NOVO'}

TIPOS = {
    'BAIXA_SEM_DOCUMENTO': 'Baixa sem documento lançado',
    'DOCUMENTO_EM_OUTRA_CONTA': 'Documento lançado em outra conta',
    'DOCUMENTO_SO_NO_FISCAL': 'Documento no fiscal, fora desta conta',
    'BAIXA_DUPLICADA': 'Documento baixado mais de uma vez',
    'BAIXA_COM_ENCARGOS': 'Baixa com possíveis encargos',
    'BAIXA_MAIOR': 'Baixa acima do documento',
    'LANCADO_ACIMA_DO_FISCAL': 'Lançado acima do valor fiscal',
    'CITA_OUTRA_CONTA': 'Histórico cita outra conta',
    'SALDO_ANTERIOR_CONTRARIO': 'Saldo anterior do lado contrário',
    'SEM_IDENTIFICACAO': 'Baixa sem identificação',
    'CONTA_PARECIDA': 'Conta com nome parecido',
}
# pontos leves: comuns em conta genérica (baixa sem número, centavos de encargos); não puxam a conta para a fila sozinhos
LEVES = {'SEM_IDENTIFICACAO', 'BAIXA_COM_ENCARGOS', 'CONTA_PARECIDA'}
PROXIMA_ACAO = {
    'BAIXA_SEM_DOCUMENTO': 'Localizar o documento e conferir se foi escriturado.',
    'DOCUMENTO_EM_OUTRA_CONTA': 'Conferir se as duas contas são da mesma pessoa e reclassificar na contabilidade.',
    'DOCUMENTO_SO_NO_FISCAL': 'Conferir a integração do fiscal para esta conta.',
    'BAIXA_DUPLICADA': 'Confirmar com o financeiro: devolução, crédito ou outro documento com o mesmo número.',
    'BAIXA_COM_ENCARGOS': 'Conferir o comprovante e separar juros, multa ou imposto do principal.',
    'BAIXA_MAIOR': 'Conferir o comprovante: outro documento junto ou valor diferente do lançado.',
    'LANCADO_ACIMA_DO_FISCAL': 'Conferir o lançamento que não tem documento fiscal correspondente.',
    'CITA_OUTRA_CONTA': 'Conferir a quem a baixa pertence e reclassificar na contabilidade.',
    'SALDO_ANTERIOR_CONTRARIO': 'Compor o saldo do exercício anterior com o Razão daquele período.',
    'SEM_IDENTIFICACAO': 'Identificar a que documento a baixa se refere.',
    'CONTA_PARECIDA': 'Conferir o CNPJ/CPF das duas contas.',
}


def _sem_acento(s):
    return unicodedata.normalize('NFKD', str(s or '')).encode('ascii', 'ignore').decode().upper()


def D(v):
    if isinstance(v, Decimal):
        return v
    s = str(v if v is not None else '').strip()
    if not s:
        return Z
    if ',' in s:
        s = s.replace('.', '').replace(',', '.')
    return Decimal(s)


def _q(v):
    return str(D(v).quantize(Decimal('0.01')))


def _br(v):
    q = D(v).quantize(Decimal('0.01'))
    return ('-' if q < 0 else '') + f'{abs(q):,.2f}'.replace(',', 'X').replace('.', ',').replace('X', '.')


def _brd(iso):
    return f'{iso[8:10]}/{iso[5:7]}/{iso[:4]}' if iso and len(iso) >= 10 else str(iso or '')


def _dias(a, b):
    try:
        return abs((date.fromisoformat(a[:10]) - date.fromisoformat(b[:10])).days)
    except Exception:
        return 0


def documentos(historico):
    """Números de documento citados no histórico (sem zeros à esquerda), fora os de referência a outro estabelecimento."""
    t = _sem_acento(historico)
    ref = {m.lstrip('0') for m in _REF_FILIAL.findall(t)}
    out = []
    for m in _DOC.finditer(t):
        n = m.group(1).lstrip('0')
        if n and n not in ref and n not in out:
            out.append(n)
    return out


def palavras(nome):
    return {w for w in re.findall(r'[A-Z0-9]{3,}', _sem_acento(nome)) if w not in _VAZIAS and not w.isdigit()}


def natureza(conta):
    """Lado natural da conta patrimonial: 'D' (ativo), 'C' (passivo/PL); redutora inverte. None para resultado."""
    cls = str(conta.get('classificacao') or '')
    nome = _sem_acento(conta.get('nome'))
    if cls[:1] == '1':
        lado = 'D'
    elif cls[:1] == '2':
        lado = 'C'
    else:
        return None
    if nome.startswith('(-)') or nome.startswith('( - )') or re.search(r'DEPRECIA|AMORTIZA|EXAUST|PERDAS? ESTIMAD|\bPDD\b|\bPECLD\b|CAPITAL A INTEGRALIZAR', nome):
        lado = 'C' if lado == 'D' else 'D'
    return lado


def saldo_em(conta, ate):
    """Saldo da conta no Razão até a data (ISO), D positivo. Sem data: o saldo final do Razão."""
    if not ate:
        return D(conta['saldo_final'])
    s = D(conta['saldo_anterior'])
    for x in conta['itens']:
        if x['data'] <= ate:
            s += D(x['valor']) if x['lado'] == 'D' else -D(x['valor'])
    return s


def contrario(conta, ate=''):
    """True quando o saldo do Razão está do lado contrário à natureza (regra do projeto: confirmar no Balancete)."""
    nat = natureza(conta)
    if nat is None:
        return False
    s = saldo_em(conta, ate)
    return s < -CENT if nat == 'D' else s > CENT


def comparar_saldos(saldo_balancete, saldo_razao):
    """Balancete (referência do saldo) × Razão (explica a movimentação). Sem Balancete do mês: 'sem_balancete'."""
    if saldo_balancete is None:
        return {'status': 'sem_balancete', 'diferenca': None}
    dif = D(saldo_balancete) - D(saldo_razao)
    return {'status': 'ok' if abs(dif) <= Decimal('0.01') else 'divergente', 'diferenca': _q(dif)}


def _casa(v, aberto):
    """0 = mesmo valor; 1 = valor com encargos; 2 = parcela igual (metade, terço, quarto); None = não casa."""
    if abs(aberto - v) <= CENT:
        return 0
    if Z < v - aberto <= max(aberto * ENCARGOS_MAX, ENCARGOS_MIN):
        return 1
    if any(abs(aberto / k - v) <= CENT for k in (2, 3, 4)):
        return 2
    return None


def _resumo(i):
    return {'data': i['data'], 'numero': str(i.get('numero') or ''), 'lado': i['lado'], 'valor': _q(i['valor']),
            'historico': i.get('historico') or '', 'contrapartida': str(i.get('contrapartida') or ''),
            'k': i.get('k') or '', 'candidato': bool(i.get('candidato'))}


def _indice_fiscal(fiscal, nome_conta=''):
    """Separa notas do relatório fiscal (valor do documento) de títulos do financeiro (só evidência).

    Número de documento se repete entre pessoas diferentes (NF 43 de dois fornecedores). Quando a conta tem nome de
    pessoa, só valem os documentos cuja pessoa tem palavra em comum com o nome da conta; conta genérica aceita todos."""
    meu = palavras(nome_conta)
    notas, titulos = defaultdict(list), defaultdict(list)
    for n in fiscal or []:
        num = str(n.get('numero') or '').lstrip('0')
        if not num:
            continue
        if meu and n.get('parte_nome') and not (meu & palavras(n.get('parte_nome'))):
            continue
        origem = _sem_acento(n.get('origem'))
        (titulos if ('TITULO' in origem or n.get('vencimento')) else notas)[num].append(n)
    return notas, titulos


def compor(conta, ate='', fiscal=None):
    """Composição do saldo da conta por documento, até a data `ate` (ISO; vazio = tudo).

    Devolve linhas por documento, a linha do saldo anterior, as baixas sem documento e os totais. A soma
    (saldo anterior + lançado − baixado, no sentido da conta) é igual ao saldo do Razão; `diferenca_recomposicao`
    existe só para provar isso (deve ser 0.00)."""
    nat = natureza(conta) or 'D'
    oposto = 'C' if nat == 'D' else 'D'
    itens = sorted((x for x in conta['itens'] if not ate or x['data'] <= ate), key=lambda i: (i['data'], str(i.get('numero') or '')))
    grupos = {}
    soltas = []                                   # baixas sem número de documento

    def grupo(chave, rotulo):
        return grupos.setdefault(chave, {'doc': rotulo, 'lancado': Z, 'baixado': Z, 'itens': [], 'sem_numero': chave.startswith('#')})

    for x in itens:
        docs = documentos(x.get('historico'))
        if x['lado'] == oposto and not docs:
            soltas.append(dict(x)); continue
        if docs:
            g = grupo(docs[0], docs[0])
        else:                                     # documento lançado sem número: uma linha própria
            g = grupo(f'#{x.get("k") or x.get("numero") or ""}#{x["data"]}#{x["valor"]}', '')
        g['lancado' if x['lado'] == nat else 'baixado'] += D(x['valor'])
        g['itens'].append(x)
    notas, _ = _indice_fiscal(fiscal, conta.get('nome'))
    # valor lançado maior que o do relatório fiscal: a sobra sai do documento (vira ponto de atenção em `analisar`)
    acima = []
    for chave, g in grupos.items():
        if g['sem_numero'] or not notas.get(chave):
            continue
        fiscal_v = sum((D(n.get('valor')) for n in notas[chave]), Z)
        extra = g['lancado'] - fiscal_v
        # só é ponto de atenção se a sobra continua em aberto (sobra já baixada = juros lançados e pagos com o nº do documento)
        if extra > CENT and g['lancado'] - g['baixado'] >= extra - CENT:
            lanc = [i for i in g['itens'] if i['lado'] == nat]
            ref = next((i for i in lanc if abs(D(i['valor']) - extra) <= CENT), None)
            acima.append({'doc': chave, 'extra': extra, 'fiscal': fiscal_v, 'lancado': g['lancado'], 'ref': ref, 'itens': [ref] if ref else lanc})
            g['lancado'] -= extra
            g['acima_fiscal'] = extra
    # centavos lançados com o número do documento (ex.: arredondamento) não contam como o documento
    for g in grupos.values():
        if Z < g['lancado'] <= max(ENCARGOS_MIN, g['baixado'] * Decimal('0.01')) and g['baixado'] > g['lancado'] * 10:
            g['residuo'] = g['lancado']

    def abertos():
        return [(k, g['lancado'] - g['baixado']) for k, g in grupos.items() if g['lancado'] - g['baixado'] > CENT]

    def escolher(v, historico, niveis=(0, 1, 2), fora=()):
        """Documento em aberto de valor compatível com a baixa. Entre vários, só os que não são de outra pessoa
        (nomes dos históricos sem nada em comum = pessoas diferentes); dos que sobram, o mais antigo."""
        cands = sorted((t for t in ((_casa(v, ab), k) for k, ab in abertos() if k not in fora) if t[0] in niveis), key=lambda t: t[0])
        if not cands:
            return None
        px = palavras(historico)
        ok = []
        for n, k in cands:
            if n != cands[0][0]:
                continue
            pc = set().union(*(palavras(i.get('historico')) for i in grupos[k]['itens'] if i['lado'] == nat))
            if not px or not pc or px & pc:
                ok.append(k)
        return min(ok, key=lambda k: min(i['data'] for i in grupos[k]['itens'])) if ok else None

    # baixa com número que não existe na conta × documento em aberto de mesmo valor: CANDIDATO (número diferente)
    for chave in [k for k, g in grupos.items() if g['lancado'] <= CENT and g['baixado'] > CENT and not g['sem_numero']]:
        g = grupos[chave]
        alvo = escolher(g['baixado'], ' '.join(i.get('historico') or '' for i in g['itens']), (0, 1), fora=(chave,))
        if alvo:
            t = grupos[alvo]; t['baixado'] += g['baixado']; t['candidato'] = True
            t['itens'].extend(dict(i, candidato=True) for i in g['itens'])
            del grupos[chave]
    # baixa sem número × documento em aberto de valor compatível: CANDIDATO (mesmo valor não confirma a baixa)
    resto = []
    for x in soltas:
        v = D(x['valor'])
        alvo = escolher(v, x.get('historico'))
        if alvo:
            g = grupos[alvo]; g['baixado'] += v; g['itens'].append(dict(x, candidato=True)); g['candidato'] = True
        else:
            resto.append(x)
    for x in list(resto):                         # 2ª passada: o que sobrou de um documento parcelado (última parcela com encargos)
        alvo = escolher(D(x['valor']), x.get('historico'), (0, 1))
        if alvo:
            g = grupos[alvo]; g['baixado'] += D(x['valor']); g['itens'].append(dict(x, candidato=True)); g['candidato'] = True
            resto.remove(x)
    mudou = True
    while mudou and len(resto) >= 2:              # 2 ou 3 baixas próximas que somam um documento em aberto
        mudou = False
        for n in (2, 3):
            for comb in combinations(resto[:60], n):
                datas = sorted(i['data'] for i in comb)
                if _dias(datas[0], datas[-1]) > JANELA_AGRUPADA:
                    continue
                v = sum((D(i['valor']) for i in comb), Z)
                alvo = escolher(v, ' '.join(i.get('historico') or '' for i in comb), (0, 1))
                if alvo:
                    g = grupos[alvo]; g['baixado'] += v; g['candidato'] = True
                    g['itens'].extend(dict(i, candidato=True) for i in comb)
                    ids = {id(i) for i in comb}
                    resto = [i for i in resto if id(i) not in ids]
                    mudou = True; break
            if mudou:
                break
    ant = D(conta['saldo_anterior'])
    sinal = Decimal(1) if nat == 'D' else Decimal(-1)             # saldo no sentido natural da conta
    linhas = []
    for chave, g in grupos.items():
        datas = sorted(i['data'] for i in g['itens'])
        linhas.append({'doc': g['doc'], 'chave': chave, 'lancado': _q(g['lancado'] + g.get('acima_fiscal', Z)), 'baixado': _q(g['baixado']),
                       'aberto': _q(g['lancado'] + g.get('acima_fiscal', Z) - g['baixado']), 'primeira': datas[0], 'ultima': datas[-1],
                       'vinculo': 'candidato' if g.get('candidato') else ('numero' if g['lancado'] and g['baixado'] else ''),
                       'lancamentos': [_resumo(i) for i in g['itens']]})
    linhas.sort(key=lambda l: (-abs(D(l['aberto'])), l['primeira']))
    total_l = sum((D(l['lancado']) for l in linhas), Z)
    total_b = sum((D(l['baixado']) for l in linhas), Z) + sum((D(x['valor']) for x in resto), Z)
    saldo = saldo_em(conta, ate)
    recomposto = ant + (total_l - total_b) * sinal
    return {'conta': conta['conta'], 'nome': conta.get('nome', ''), 'classificacao': conta.get('classificacao', ''), 'natureza': nat,
            'ate': ate, 'saldo_anterior': _q(ant), 'saldo_razao': _q(saldo), 'lancado': _q(total_l), 'baixado': _q(total_b),
            'diferenca_recomposicao': _q(saldo - recomposto),
            'saldo_anterior_sem_composicao': ant != Z,
            'documentos': linhas, 'baixas_sem_documento': [_resumo(x) for x in resto],
            '_grupos': grupos, '_resto': resto, '_acima': acima}


def _prefixo(conta):
    return '.'.join(str(conta.get('classificacao') or '').split('.')[:3])


def preparar(contas, ate=''):
    """Contexto montado uma vez para analisar muitas contas: documento -> conta -> [débitos, créditos], palavras do
    nome de cada conta e as contas de cada grupo (mesmo começo de classificação)."""
    ix = defaultdict(lambda: defaultdict(lambda: [Z, Z]))
    nomes, grupos = {}, defaultdict(list)
    for c in contas:
        nomes[c['conta']] = palavras(c.get('nome'))
        if _prefixo(c):
            grupos[_prefixo(c)].append(c)
        for x in c['itens']:
            if ate and x['data'] > ate:
                continue
            for d in documentos(x.get('historico'))[:1]:
                ix[d][c['conta']][0 if x['lado'] == 'D' else 1] += D(x['valor'])
    freq = {}
    for pre, cs in grupos.items():
        f = defaultdict(int)
        for c in cs:
            for w in nomes[c['conta']]:
                f[w] += 1
        freq[pre] = f
    return {'indice': ix, 'nomes': nomes, 'grupos': grupos, 'freq': freq}


def analisar(conta, todas=(), fiscal=None, ate='', inicio_competencia='', contexto=None):
    """Composição + pontos de atenção da conta. `todas`: as outras contas importadas (para achar documento em outra
    conta e nome citado). `inicio_competencia`: 1º dia do mês em revisão (separa o que vem de antes)."""
    comp = compor(conta, ate, fiscal)
    nat = comp['natureza']
    ctx = contexto or preparar(todas, ate)
    indice = ctx['indice']
    grupos, resto, acima = comp.pop('_grupos'), comp.pop('_resto'), comp.pop('_acima')
    notas, titulos = _indice_fiscal(fiscal, conta.get('nome'))
    cod, nome = conta['conta'], conta.get('nome', '')
    prefixo = _prefixo(conta)
    irmas = [c for c in ctx['grupos'].get(prefixo, []) if c['conta'] != cod]
    nomes = ctx['nomes']
    freq = ctx['freq'].get(prefixo, {})
    meu = palavras(nome)
    proprio = next((w for w in re.findall(r'[A-Z0-9]{2,}', _sem_acento(nome)) if not w.isdigit()), '')
    pontos = []

    def ponto(tipo, valor, texto, evidencias, itens=(), reclassificar=None, antes=False):
        pontos.append({'tipo': tipo, 'rotulo': TIPOS[tipo], 'peso': 'leve' if tipo in LEVES else 'forte', 'valor': _q(valor), 'texto': texto, 'evidencias': evidencias,
                       'proxima_acao': PROXIMA_ACAO[tipo], 'antes_da_competencia': bool(antes),
                       'lancamentos': [_resumo(i) for i in itens if i], 'reclassificar': reclassificar})

    def cita(historico):
        """Outra conta do grupo cujo nome aparece no histórico (duas palavras em comum, ou uma palavra rara e longa)."""
        t = _sem_acento(historico)
        if proprio and re.search(r'(?<![A-Z0-9])' + re.escape(proprio) + r'(?![A-Z0-9])', t):
            return None
        h = palavras(historico) - meu
        for c in irmas:
            comuns = h & nomes[c['conta']]
            if len([w for w in comuns if len(w) >= 4]) >= 2 or any(len(w) >= 5 and freq[w] == 1 for w in comuns):
                return c
        return None

    for a in acima:
        ref = a['ref']
        ponto('LANCADO_ACIMA_DO_FISCAL', a['extra'],
              f'Documento {a["doc"]}: lançado por R$ {_br(a["lancado"])}; no relatório fiscal vale R$ {_br(a["fiscal"])}.'
              + (f' O lançamento {ref.get("numero") or ""} de {_brd(ref["data"])} (R$ {_br(ref["valor"])}) não tem documento fiscal correspondente.' if ref else ''),
              [f'Relatório fiscal: documento {a["doc"]} = R$ {_br(a["fiscal"])}'], a['itens'])
    ant = D(conta['saldo_anterior'])
    ant_contrario = ant < -CENT if nat == 'D' else ant > CENT
    if ant_contrario:
        ponto('SALDO_ANTERIOR_CONTRARIO', abs(ant), f'O Razão começa com saldo do lado contrário: R$ {_br(abs(ant))}. Saldo anterior sem composição detalhada.',
              ['Saldo anterior do Razão importado'], antes=True)
    # saldo anterior do lado natural cobre baixas antigas sem documento (documentos do exercício anterior)
    pool = Z if ant_contrario else abs(ant)
    inicio = str(conta.get('inicio_iso') or '')
    for chave, g in sorted(grupos.items(), key=lambda t: min(i['data'] for i in t[1]['itens'])):
        lanc = g['lancado'] - g.get('residuo', Z)
        baix = g['baixado'] - g.get('residuo', Z)
        dif = baix - lanc
        if dif <= CENT:
            continue
        baixas = [i for i in g['itens'] if i['lado'] != nat]
        primeiro = min(i['data'] for i in baixas)
        antes = bool(inicio_competencia) and primeiro < inicio_competencia
        doc = g['doc']
        ev_tit = [f'Financeiro: título {doc} de {str(t.get("parte_nome") or "")[:40]} (R$ {_br(t.get("valor_liquido") or t.get("valor"))})'
                  for t in titulos.get(doc, [])[:2]]
        if lanc <= CENT:
            if pool >= dif - CENT and inicio and _dias(inicio, primeiro) <= JANELA_ANTERIOR:
                pool -= dif                                   # baixa de documento do exercício anterior: coberta pelo saldo anterior
                continue
            outra = None
            for c in irmas:                                   # mesmo número lançado em outra conta, com valor compatível e em aberto
                dc = indice.get(doc, {}).get(c['conta'])
                if not dc:
                    continue
                l2, b2 = (dc[0], dc[1]) if nat == 'D' else (dc[1], dc[0])
                if l2 > CENT and l2 - b2 >= dif - max(dif * ENCARGOS_MAX, ENCARGOS_MIN) and _casa(dif, l2) in (0, 1):
                    outra = (c, l2); break
            citada = cita(' '.join(i.get('historico') or '' for i in baixas))
            if outra:
                c2, l2 = outra
                ponto('DOCUMENTO_EM_OUTRA_CONTA', dif, f'Documento {doc}: baixado nesta conta, mas lançado na conta {c2["conta"]} ({c2.get("nome", "")}).',
                      [f'Conta {c2["conta"]}: documento {doc} lançado por R$ {_br(l2)}, em aberto'] + ev_tit, baixas,
                      reclassificar={'de': cod, 'para': c2['conta'], 'valor': _q(min(dif, l2))}, antes=antes)
            elif citada:
                ponto('CITA_OUTRA_CONTA', dif, f'Documento {doc}: o histórico da baixa cita {citada.get("nome", "")} (conta {citada["conta"]}).',
                      [f'Histórico: {(baixas[0].get("historico") or "")[:90]}'] + ev_tit, baixas,
                      reclassificar={'de': cod, 'para': citada['conta'], 'valor': _q(dif)}, antes=antes)
            elif notas.get(doc):
                n0 = notas[doc][0]
                ponto('DOCUMENTO_SO_NO_FISCAL', dif, f'Documento {doc}: está no relatório fiscal, mas não foi lançado nesta conta.',
                      [f'Relatório fiscal: documento {doc} de {str(n0.get("parte_nome") or "")[:40]} em {_brd(str(n0.get("data") or ""))}, R$ {_br(n0.get("valor"))}'] + ev_tit,
                      baixas, antes=antes)
            else:
                ponto('BAIXA_SEM_DOCUMENTO', dif, f'Documento {doc}: baixado em {_brd(primeiro)} (R$ {_br(dif)}) e não está lançado nesta conta'
                      + (' nem no relatório fiscal importado.' if fiscal else '.'),
                      (['Não localizado nos arquivos importados (isso não prova que o documento não existe)'] + ev_tit), baixas, antes=antes)
            continue
        cheias = [i for i in baixas if abs(D(i['valor']) - lanc) <= CENT]
        if len(cheias) >= 2 and abs(dif - lanc * (len(cheias) - 1)) <= CENT * len(baixas):
            ponto('BAIXA_DUPLICADA', dif, f'Documento {doc} (R$ {_br(lanc)}): baixado {len(cheias)} vezes pelo valor cheio.',
                  ['Mesmo número de documento em mais de uma baixa'] + ev_tit, baixas, antes=antes)
        elif dif <= max(lanc * ENCARGOS_MAX, ENCARGOS_MIN):
            ponto('BAIXA_COM_ENCARGOS', dif, f'Documento {doc}: baixado R$ {_br(baix)} para R$ {_br(lanc)} lançados; a diferença pode ser juros, multa ou outro valor do título.',
                  ['Diferença de até 5% do documento'] + ev_tit, baixas, antes=antes)
        else:
            ponto('BAIXA_MAIOR', dif, f'Documento {doc}: baixado R$ {_br(baix)} para R$ {_br(lanc)} lançados.', ['Sem explicação nos arquivos importados'] + ev_tit, baixas, antes=antes)
    for x in resto:
        v = D(x['valor'])
        if pool >= v - CENT and inicio and _dias(inicio, x['data']) <= JANELA_ANTERIOR:
            pool -= v
            continue
        antes = bool(inicio_competencia) and x['data'] < inicio_competencia
        citada = cita(x.get('historico'))
        if citada:
            ponto('CITA_OUTRA_CONTA', v, f'A baixa de {_brd(x["data"])} cita {citada.get("nome", "")} (conta {citada["conta"]}).',
                  [f'Histórico: {(x.get("historico") or "")[:90]}'], [x], reclassificar={'de': cod, 'para': citada['conta'], 'valor': _q(v)}, antes=antes)
        else:
            ponto('SEM_IDENTIFICACAO', v, f'Baixa de {_brd(x["data"])} sem número de documento e sem documento em aberto de valor compatível.',
                  [f'Histórico: {(x.get("historico") or "")[:90]}'], [x], antes=antes)
    eh_contrario = contrario(conta, ate)
    if eh_contrario:
        for c in irmas:
            comuns = meu & nomes[c['conta']]
            if comuns and len(comuns) >= min(2, len(meu), len(nomes[c['conta']])) and not contrario(c, ate) and abs(saldo_em(c, ate)) > CENT:
                pontos.append({'tipo': 'CONTA_PARECIDA', 'rotulo': TIPOS['CONTA_PARECIDA'], 'peso': 'leve', 'valor': '0.00', 'informativo': True,
                               'texto': f'A conta {c["conta"]} ({c.get("nome", "")}) tem nome parecido e saldo de R$ {_br(abs(saldo_em(c, ate)))} do lado natural. '
                                        'Pode ser a mesma pessoa em duas contas, ou outro estabelecimento.',
                               'evidencias': [f'Palavras em comum no nome: {", ".join(sorted(comuns))}'], 'proxima_acao': PROXIMA_ACAO['CONTA_PARECIDA'],
                               'antes_da_competencia': False, 'lancamentos': [], 'reclassificar': None})
    ordem = {t: i for i, t in enumerate(TIPOS)}
    pontos.sort(key=lambda p: (p.get('informativo', False), -abs(D(p['valor'])), ordem[p['tipo']]))
    for i, p in enumerate(pontos):
        p['id'] = f'{cod}-{i}'
    comp['contrario'] = eh_contrario
    comp['pontos'] = pontos
    comp['valor_pontos'] = _q(sum((D(p['valor']) for p in pontos), Z))
    return comp


def resumo_conta(conta, todas=(), fiscal=None, ate='', inicio_competencia='', contexto=None):
    """Versão curta de `analisar` para a fila: só contagem e valor dos pontos (sem as listas)."""
    a = analisar(conta, todas, fiscal, ate, inicio_competencia, contexto)
    reais = [p for p in a['pontos'] if not p.get('informativo')]
    fortes = [p for p in reais if p['peso'] == 'forte']
    return {'conta': a['conta'], 'contrario': a['contrario'], 'pontos': len(reais), 'pontos_fortes': len(fortes),
            'pontos_da_competencia': sum(1 for p in fortes if not p['antes_da_competencia']),
            'valor_pontos': _q(sum((D(p['valor']) for p in fortes), Z)),
            'principal': (fortes or reais)[0]['rotulo'] if reais else '', 'saldo_razao': a['saldo_razao'],
            'saldo_anterior_sem_composicao': a['saldo_anterior_sem_composicao'],
            'documentos_abertos': sum(1 for l in a['documentos'] if abs(D(l['aberto'])) > CENT)}
