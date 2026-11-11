"""v3.0.63 — Natureza das notas de entrada: CFOP da NF-e, NCM dos itens e código do serviço (LC 116) da NFS-e.

O CFOP do XML é o do FORNECEDOR (5.xxx, 6.xxx, 7.xxx). Ele diz que operação o fornecedor fez — venda, bonificação,
comodato, conserto, transferência —, ou seja, SE HÁ algo a pagar. Ele NÃO diz se, para a empresa, a mercadoria é estoque,
material de consumo ou imobilizado: isso depende do uso na empresa (o CFOP de entrada, 1.102/1.556/1.551, é escolhido
por quem recebe). Por isso:
  - CFOP decide o que entra na provisão (remessa, bonificação, comodato, conserto, transferência: nada a pagar);
  - NCM + valor unitário indicam a natureza do item (possível imobilizado acima de R$ 1.200, RIR/2018, art. 313) e
    permitem classificar por NCM (a conta vale para o NCM em todas as notas, de qualquer fornecedor);
  - na NFS-e não há CFOP; o código do serviço (item da LC 116/2003) agrupa fornecedores do mesmo serviço e indica
    serviços que costumam ter retenção de INSS (cessão de mão de obra/empreitada, Lei 8.212/91, art. 31).
Tudo aqui é sugestão ou aviso para o usuário decidir; nada é lançado sozinho.
"""
import re
from decimal import Decimal

Z = Decimal('0')
LIMITE_IMOBILIZADO = Decimal('1200.00')        # RIR/2018 (Decreto 9.580/2018), art. 313; Lei 12.973/2014

_FAIXAS = {
    'compra': ['101-125', '251-258', '301-307', '351-360', '401-405', '551', '651-656', '922', '929', '932', '933'],
    # v3.0.72: 918/919 são devoluções de CONSIGNAÇÃO (a mercadoria veio em 5.917, sem cobrança): não reduzem o que se deve
    'remessa': ['116', '117', '414', '415', '657', '663-667', '901-917', '918', '919', '920', '921', '923-925', '934'],
    'transferencia': ['151-156', '208', '209', '408', '409', '552', '557', '658', '659'],
    'devolucao': ['201-207', '210', '410-413', '553', '555', '556', '660-662'],
    'outras': ['949'],
}
_TIPO = {}
for _t, _fx in _FAIXAS.items():
    for _f in _fx:
        _a, _, _b = _f.partition('-')
        for _n in range(int(_a), int(_b or _a) + 1):
            _TIPO[f'{_n:03d}'] = _t

NOMES = {
    '101': 'venda de produção', '102': 'venda de mercadoria', '401': 'venda de produção com ST', '403': 'venda com ST',
    '405': 'venda com ST (substituído)', '551': 'venda de bem do ativo imobilizado', '922': 'simples faturamento (entrega futura)',
    '933': 'prestação de serviço (ISS)', '116': 'remessa de entrega futura', '117': 'remessa de entrega futura',
    '901': 'remessa para industrialização', '902': 'retorno de industrialização', '908': 'remessa em comodato',
    '909': 'retorno de comodato', '910': 'bonificação, doação ou brinde', '911': 'amostra grátis', '912': 'remessa para demonstração',
    '913': 'retorno de demonstração', '915': 'remessa para conserto ou reparo', '916': 'retorno de conserto ou reparo',
    '917': 'remessa em consignação', '920': 'remessa de vasilhame ou sacaria', '921': 'devolução de vasilhame ou sacaria',
    '923': 'remessa por conta e ordem de terceiros', '934': 'remessa para depósito', '949': 'outra saída não especificada',
    '152': 'transferência entre estabelecimentos', '409': 'transferência com ST', '557': 'transferência de material de consumo',
    '552': 'transferência de bem do ativo', '202': 'devolução de compra', '411': 'devolução de compra com ST',
    '114': 'venda de mercadoria recebida em consignação', '929': 'venda registrada também em cupom fiscal (ECF)',
    '918': 'devolução de mercadoria em consignação', '919': 'devolução simbólica de mercadoria em consignação',
}

# v3.0.72: grupos de NCM para classificar os ITENS da NF-e (hospital): cada grupo vira regras de NCM (prefixo → conta), e a
# nota é dividida pelos itens (medicamento numa conta, material hospitalar em outra). "imobilizado" não é por NCM: vale para
# o item de bem durável acima de R$ 1.200 a unidade (possivel_imobilizado) e tem prioridade sobre o NCM.
GRUPOS_NCM = [
    ('medicamentos', 'Medicamentos', ['3001', '3002', '3003', '3004']),
    ('material_hospitalar', 'Material médico-hospitalar', ['3005', '3006', '3822', '4014', '4015', '9018', '9019', '9020', '9021', '9022', '9025']),
    ('gases', 'Gases medicinais', ['2804', '2811']),
    ('nutricao', 'Alimentação e nutrição', ['02', '03', '04', '07', '08', '09', '10', '11', '15', '16', '17', '18', '19', '20', '21', '22']),
    ('higiene_limpeza', 'Higiene e limpeza', ['3401', '3402', '3808', '4818', '9619']),
    ('rouparia', 'Rouparia e uniformes', ['61', '62', '6302']),
    ('manutencao', 'Manutenção e obras', ['25', '3208', '3209', '3210', '3214', '3917', '3922', '3925', '68', '69', '72', '73', '74', '76', '83',
                                          '8481', '8536', '8544',
                                          '3506', '3824', '7009', '8202', '8203', '8204', '8205', '8207', '8301', '8302']),   # v3.0.72.9
    ('escritorio', 'Escritório e informática (consumo)', ['4802', '4820', '4821', '8523', '4911', '9612']),
    ('combustivel', 'Combustíveis', ['2710']),
]
IMOBILIZADO = 'IMOB'
# v3.0.72.3: software e licenças (Windows, Office, antivírus, licença COA/OEM) — pela DESCRIÇÃO, porque o NCM não ajuda
#   (a etiqueta COA do Windows vem como 4821 = etiqueta de papel). A licença OEM comprada junto com o computador integra o
#   custo do equipamento (CPC 04, item 4: software sem o qual o equipamento não funciona); as demais têm conta própria.
SOFTWARE = 'SOFT'
OEM = 'OEM'
# v3.0.72.4: tipos de imobilizado (cada um com a sua conta do plano). Só valem para o item que JÁ é possível imobilizado
#   (bem durável acima de R$ 1.200 a unidade): a mesma posição 9018 é estoque na esponja e imobilizado no eletrocardiógrafo.
#   Prefixo de NCM mais longo vence; o que não cair em nenhum tipo usa a conta geral do Imobilizado.
SUBGRUPOS_IMOB = [
    ('IMOB:INFO', 'Imobilizado · Computadores e periféricos', ['8471', '8473', '8443', '8517', '852852', '852862']),
    ('IMOB:MED', 'Imobilizado · Equipamentos médico-hospitalares', ['9018', '9019', '9020', '9021', '9022', '9027', '9402', '8713', '842890', '841920']),
    ('IMOB:MOV', 'Imobilizado · Móveis e utensílios', ['94']),
    ('IMOB:ELE', 'Imobilizado · Eletrodomésticos e eletroeletrônicos', ['8415', '8418', '8450', '8451', '8508', '8509', '8516', '8519', '8521', '8528']),
    ('IMOB:VEI', 'Imobilizado · Veículos', ['8701', '8702', '8703', '8704', '8711']),
    ('IMOB:MAQ', 'Imobilizado · Máquinas, aparelhos e instrumentos (demais)', ['84', '85', '87', '90']),
]


def subgrupo_imob(item):
    """Tipo de imobilizado do item pelo NCM (prefixo mais longo) ou '' quando não é possível imobilizado."""
    if not possivel_imobilizado(item):
        return ''
    ncm = ''.join(c for c in str(item.get('ncm') or '') if c.isdigit())
    melhor = ('', 0)
    for k, _, prefs in SUBGRUPOS_IMOB:
        for p in prefs:
            if ncm.startswith(p) and len(p) > melhor[1]:
                melhor = (k, len(p))
    return melhor[0]
_RE_SOFT = re.compile(r'\bLICEN[CS]|\bWINDOWS\b|\bOFFICE\b|SOFTWARE|ANTIVIRUS|\bCOA\b|\bOEM\b|ASSINATURA|SUBSCRI|\bSAAS\b')
_RE_OEM = re.compile(r'\bOEM\b|\bCOA\b')
_CAP_HARDWARE = {'84', '85', '87', '90', '94'}


def _sa(t):
    import unicodedata
    return ''.join(c for c in unicodedata.normalize('NFD', str(t or '').upper()) if not unicodedata.combining(c))


def eh_software(item):
    """Item que é licença/software pela descrição. Equipamento (capítulos 84, 85, 87, 90, 94) que cita o Windows na
    descrição ("NOTEBOOK ... WINDOWS 11") continua equipamento; mídia de software (8523) conta como software."""
    ncm = ''.join(c for c in str(item.get('ncm') or '') if c.isdigit())
    if ncm[:2] in _CAP_HARDWARE and ncm[:4] != '8523':
        return False
    return bool(_RE_SOFT.search(_sa(item.get('produto'))))


def eh_oem(item):
    return eh_software(item) and bool(_RE_OEM.search(_sa(item.get('produto'))))

_CAPITULO = {'30': 'produtos farmacêuticos', '84': 'máquinas e equipamentos', '85': 'máquinas e aparelhos elétricos', '87': 'veículos',
             '90': 'instrumentos e aparelhos (médicos, ópticos, de medida)', '94': 'móveis e mobiliário médico'}
_CAPITULOS_ATIVO = {'84', '85', '87', '88', '89', '90', '94'}

GRUPOS_LC116 = {
    '01': 'Informática', '02': 'Pesquisa e desenvolvimento', '03': 'Cessão de uso (locação de espaços)', '04': 'Saúde',
    '05': 'Medicina veterinária', '06': 'Cuidados pessoais e estética', '07': 'Engenharia, construção civil e limpeza',
    '08': 'Educação e treinamento', '09': 'Hospedagem e turismo', '10': 'Intermediação e representação',
    '11': 'Vigilância, guarda e estacionamento', '12': 'Diversões e eventos', '13': 'Fotografia, cinema e gráfica',
    '14': 'Manutenção e conserto de bens', '15': 'Serviços bancários', '16': 'Transporte municipal',
    '17': 'Apoio técnico, administrativo, jurídico e contábil', '18': 'Regulação de sinistros', '19': 'Loterias',
    '20': 'Portuários e aeroportuários', '21': 'Cartórios e registros', '22': 'Exploração de rodovia',
    '23': 'Programação e comunicação visual', '24': 'Chaves, carimbos e placas', '25': 'Funerários', '26': 'Correspondência e courier',
    '27': 'Assistência social', '28': 'Avaliação de bens', '29': 'Biblioteconomia', '30': 'Biologia e química',
    '31': 'Técnicos em edificações e eletrônica', '32': 'Desenho técnico', '33': 'Desembaraço aduaneiro', '34': 'Investigação',
    '35': 'Reportagem e relações públicas', '36': 'Meteorologia', '37': 'Artistas e atletas', '38': 'Museologia', '39': 'Ourivesaria',
    '40': 'Obras de arte sob encomenda',
    '99': 'Sem incidência de ISS (fora da lista; ex.: locação de bens móveis)',
}
# Itens em que a retenção de INSS é comum (cessão de mão de obra/empreitada, IN RFB 2.110/2022): só aviso
ITENS_INSS = {'07.02': 'execução de obra', '07.04': 'demolição', '07.05': 'reparação de edificações', '07.10': 'limpeza e conservação',
              '11.02': 'vigilância e segurança', '17.05': 'fornecimento de mão de obra'}


def d3(cfop):
    s = ''.join(c for c in str(cfop or '') if c.isdigit())
    return s[-3:] if len(s) == 4 else ''


def tipo_cfop(cfop):
    """'compra' | 'remessa' | 'transferencia' | 'devolucao' | 'outras' | 'desconhecido' (pelo final do CFOP do fornecedor)."""
    return _TIPO.get(d3(cfop), 'desconhecido')


def fmt_cfop(cfop):
    s = ''.join(c for c in str(cfop or '') if c.isdigit())
    return f'{s[0]}.{s[1:]}' if len(s) == 4 else str(cfop or '')


def nome_cfop(cfop):
    return f'{fmt_cfop(cfop)} {NOMES.get(d3(cfop), "")}'.strip()


def fmt_ncm(ncm):
    s = ''.join(c for c in str(ncm or '') if c.isdigit())
    return f'{s[:4]}.{s[4:6]}.{s[6:]}' if len(s) == 8 else s


def operacao(itens):
    """Natureza da NF-e pelos CFOPs dos itens → {'tipo', 'cfops', 'texto'}.
    tipo: 'compra' (há o que pagar), 'remessa' (nada a pagar), 'mista' (itens de compra e de remessa), 'outras' (5.949),
    'devolucao', 'desconhecido'."""
    cfops = sorted({i['cfop'] for i in itens if i.get('cfop')})
    tipos = {tipo_cfop(c) for c in cfops}
    sem_pagar = {'remessa', 'transferencia'}
    if not cfops:
        t = 'desconhecido'
    elif tipos <= {'compra'}:
        t = 'compra'
    elif tipos <= sem_pagar:
        t = 'remessa'
    elif 'compra' in tipos and tipos & sem_pagar:
        t = 'mista'
    elif 'outras' in tipos:
        t = 'outras'
    elif tipos <= {'devolucao'}:
        t = 'devolucao'
    else:
        t = 'desconhecido'
    return {'tipo': t, 'cfops': cfops, 'texto': ' · '.join(nome_cfop(c) for c in cfops)}


_RE_CONSUMO = re.compile(r'ESPONJA|\bRESERV|REFIL|DESCARTAV|CURATIVO|\bKIT\b|\bCABO|FILTRO|ELETRODO|CATETER|\bSONDA|LAMINA|'
                         r'BATERIA|TONER|CARTUCHO|\bPECA|\bPLACA\b|REPOSICAO|\bCANULA|CIRCUITO|\bSENSOR')


def eh_consumo_ou_peca(item):
    """Descartável, acessório ou peça de reposição pela descrição (esponja de terapia a vácuo, kit de cabos, placa): mesmo
    caro e com NCM de aparelho, é estoque/consumo ou manutenção (CPC 27, itens 7 e 8), não imobilizado."""
    return bool(_RE_CONSUMO.search(_sa(item.get('produto'))))


def chave_produto(texto):
    """Descrição do produto normalizada (sem acento, espaços simples) para lembrar a conta escolhida."""
    return ' '.join(_sa(texto).split())[:120]


def possivel_imobilizado(item):
    """Item de capítulo de bens duráveis (máquinas, aparelhos, veículos, instrumentos, móveis) com valor unitário acima de
    R$ 1.200: sugere conferir se é imobilizado. Só aviso."""
    ncm = ''.join(c for c in str(item.get('ncm') or '') if c.isdigit())
    unit = item.get('unitario') or Z
    if eh_consumo_ou_peca(item):       # v3.0.72.5: CPC 27, itens 7 e 8 — descartável e peça de reposição não são ativo
        return False
    return ncm[:2] in _CAPITULOS_ATIVO and unit > LIMITE_IMOBILIZADO


# v3.0.72.9: o capítulo 30 é "produtos farmacêuticos", não só medicamentos — 3005 é curativo e 3006 é artigo farmacêutico
#   (sutura, ostomia, gel, kit): material médico-hospitalar. O rótulo passa a ser o da POSIÇÃO (4 dígitos) quando conhecida.
_POSICAO = {'3001': 'medicamentos (origem humana/animal)', '3002': 'vacinas, soros e hemoderivados', '3003': 'medicamentos',
            '3004': 'medicamentos', '3005': 'curativos e material de penso', '3006': 'artigos farmacêuticos (sutura, ostomia, gel, kits)',
            '9018': 'instrumentos e aparelhos médicos', '9019': 'aparelhos de terapia respiratória e massagem',
            '9021': 'órteses, próteses e implantes', '9022': 'aparelhos de raios X', '9402': 'mobiliário médico-hospitalar',
            '4015': 'luvas e vestuário de borracha', '4014': 'artigos de higiene de borracha', '2804': 'gases (oxigênio, nitrogênio)',
            '8471': 'computadores e periféricos'}


def capitulo(ncm):
    s = ''.join(c for c in str(ncm or '') if c.isdigit())
    return _POSICAO.get(s[:4]) or _CAPITULO.get(s[:2], '')


def item_lc116(codigo):
    """'070201' (cTribNac) / '7.02' / '0702' / '07.02' → '07.02' (item da LC 116)."""
    s = str(codigo or '').strip()
    if '.' in s:
        a, b = (s.split('.') + [''])[:2]
        a, b = ''.join(c for c in a if c.isdigit()), ''.join(c for c in b if c.isdigit())
        return f'{int(a):02d}.{b[:2].zfill(2)}' if a and b else ''
    s = ''.join(c for c in s if c.isdigit())
    if len(s) in (3, 4):
        s = s.zfill(4)
        return f'{s[:2]}.{s[2:]}'
    if len(s) >= 6:
        return f'{s[:2]}.{s[2:4]}'
    return ''


def servico(codigo, codigo_municipal='', descricao=''):
    """Código do serviço da NFS-e → {'codigo', 'item', 'grupo', 'inss', 'generico', 'descricao'} ou {}.
    O 99.01.01 da NFS-e Nacional ("sem incidência de ISSQN e ICMS") é genérico: serve de rótulo, mas não agrupa
    fornecedores nem sugere conta (cada um pode ser uma coisa: locação de equipamento, comunicação, assessoria...)."""
    it = item_lc116(codigo)
    if not it or it[:2] not in GRUPOS_LC116:
        return {}
    return {'codigo': str(codigo).strip(), 'municipal': str(codigo_municipal or '').strip(), 'item': it,
            'grupo': GRUPOS_LC116[it[:2]], 'inss': ITENS_INSS.get(it, ''), 'generico': it[:2] == '99',
            'descricao': str(descricao or '').strip()[:300]}


# MEI contratado para estes serviços: sem retenção, mas a contratante recolhe 20% de CPP (LC 123/2006, art. 18-B)
ITENS_CPP_MEI = {'07.02', '07.04', '07.05', '14.01', '14.06'}
REGIME_SN = {'1': 'não optante do Simples', '2': 'MEI', '3': 'ME/EPP do Simples'}


def ratear(total, valores):
    """Divide 'total' na proporção dos 'valores' (Decimal), ao centavo, com a sobra de arredondamento no maior item."""
    q = lambda v: v.quantize(Decimal('0.01'))
    soma = sum(valores, Z)
    if soma <= 0:
        return None
    partes = [q(total * v / soma) for v in valores]
    i = max(range(len(valores)), key=lambda k: valores[k])
    partes[i] += total - sum(partes, Z)
    return partes


def regra_ncm(regras, ncm):
    """Regra de NCM pelo prefixo mais longo (8, 6, 4 ou 2 dígitos) → (prefixo, regra) ou (None, None)."""
    s = ''.join(c for c in str(ncm or '') if c.isdigit())
    for k in (8, 6, 4, 2):
        if len(s) >= k and s[:k] in regras:
            return s[:k], regras[s[:k]]
    return None, None


# ------------------------------------------------------------------ descrição da nota (o que o fornecedor escreveu)
import re as _re
import unicodedata as _ud

_BR_TAG = _re.compile(r'\s*(?:<|&lt;)\s*br\s*/?\s*(?:>|&gt;)\s*', _re.I)
_BR_COLADO = _re.compile(r'(?<=[A-Za-zÀ-ÿ0-9.,:;)\]])BR(?=\s|$)|(?<=\s)BR(?=\s|$)')
_PAGAMENTO = _re.compile(r'\b(dados\s+(?:para\s+|de\s+)?(?:pagamento|banc[aá]rios)|dados\s+banc|favorecido|chave\s+pix|pix\s*[:\-]|banco\s*[:\-]?\s*\d{3}|'
                         r'banco\s+(?:do\s+brasil|inter|ita[uú]|bradesco|santander|caixa|sicoob|sicredi|nubank|c6|original|safra|nordeste)|'
                         r'ag[eê]ncia\s*[:\-]?\s*\d|ag\.?\s*[:\-]?\s*\d{3,}|conta\s*(?:corrente|poupan[cç]a)?\s*[:\-]?\s*\d|c/c\s*[:\-]?\s*\d|forma\s+de\s+pag|'
                         r'vencimento\s*[:\-]?\s*\d|dep[oó]sito\s+(?:em|na)\s+conta)', _re.I)
_VAZIAS = {'SERVICO', 'SERVICOS', 'PRESTADO', 'PRESTADOS', 'PRESTACAO', 'DE', 'DO', 'DA', 'DOS', 'DAS', 'REF', 'REFERENTE', 'AO', 'A', 'AOS',
           'MES', 'NOTA', 'FISCAL', 'NF', 'NFSE', 'CONFORME', 'CONTRATO', 'COMPETENCIA', 'PERIODO', 'NO', 'NA', 'EM', 'E', 'COM', 'PARA', 'POR', 'VALOR',
           'JANEIRO', 'FEVEREIRO', 'MARCO', 'ABRIL', 'MAIO', 'JUNHO', 'JULHO', 'AGOSTO', 'SETEMBRO', 'OUTUBRO', 'NOVEMBRO', 'DEZEMBRO', 'R'}


def _sem_acento(t):
    return ''.join(c for c in _ud.normalize('NFD', t) if not _ud.combining(c))


def limpar_descricao(texto):
    """Descrição da NFS-e → {'servico', 'pagamento', 'generica'}.
    - quebras de linha escritas como texto ("<br>", "BR" grudado) viram " · ";
    - a partir dos dados de pagamento (banco, agência, conta, PIX, favorecido) o texto vai para 'pagamento': não é o
      serviço e não deve ir para o histórico do lançamento;
    - 'generica' = o que sobra não diz o serviço ("SERVIÇOS PRESTADOS", "ref. ao mês de julho"): usar o código oficial."""
    t = str(texto or '')
    t = _BR_TAG.sub(' · ', t)
    if len(_BR_COLADO.findall(t)) >= 2:          # um "BR" sozinho pode ser rodovia (BR 324); dois ou mais = quebra de linha
        t = _BR_COLADO.sub(' · ', t)
    t = _re.sub(r'\s+', ' ', t)
    t = _re.sub(r'(?:\s*·\s*)+', ' · ', t).strip(' ·-:;,')
    m = _PAGAMENTO.search(t)
    servico, pagamento = (t[:m.start()], t[m.start():]) if m else (t, '')
    servico = servico.strip(' ·-:;,*')
    pagamento = pagamento.strip(' ·-:;,*')
    palavras = [w for w in _re.findall(r'[A-Z0-9]+', _sem_acento(servico).upper()) if w not in _VAZIAS and not w.isdigit() and len(w) > 2]
    return {'servico': servico, 'pagamento': pagamento, 'generica': not palavras}
