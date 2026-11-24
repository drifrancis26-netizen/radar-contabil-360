"""v3.0.1: leitor do "Acompanhamento de Serviços" do sistema contábil (serviços prestados e tomados).

Mesmo cuidado do leitor de Entradas/Saídas (fiscal_dominio): lê por posição de coluna, cada nota com Decimal,
e a soma das notas tem de fechar com cada "Total Cliente/Fornecedor" e com o "Total Geral" impressos — senão
nada é importado.

Diferenças do layout de serviços:
- não há CFOP; as colunas são Código · Data · Nota · Série · Espécie · Código+Cliente (ou Fornecedor) · AC.UF ·
  Valor Contábil · Tipo · Base · Alíq. · Valor · Isentas · Outras;
- o código do cliente vem colado no nome ("503BALI EDC ...") e o acumulador colado na UF ("9000BA"), impressos por
  cima do fim do nome;
- as posições das colunas são tiradas do cabeçalho de cada página (o relatório de tomados pode deslocá-las).

Duas versões: "CódigoCliente/Total Cliente" = serviços PRESTADOS (clientes, como as Saídas) e
"CódigoFornecedor/Total Fornecedor" = serviços TOMADOS (fornecedores, como as Entradas). Os valores podem vir com
milhar com espaço (15 024,45) ou com ponto (15.024,45).
"""
from __future__ import annotations

import re
from decimal import Decimal

import fiscal_dominio as F

DATA = F.DATA


def identificar(texto: str) -> str:
    up = texto.upper()
    if 'ACOMPANHAMENTO DE SERVI' not in up:
        return ''
    cli = 'CÓDIGOCLIENTE' in up or 'CODIGOCLIENTE' in up or 'TOTAL CLIENTE' in up or 'PRESTADOS' in up
    forn = 'CÓDIGOFORNECEDOR' in up or 'CODIGOFORNECEDOR' in up or 'TOTAL FORNECEDOR' in up or 'TOMADOS' in up
    if cli == forn:
        raise ValueError('Acompanhamento de Serviços: não foi possível saber se são serviços prestados (clientes) '
                         'ou tomados (fornecedores) pelo cabeçalho; importação bloqueada')
    return 'saidas' if cli else 'entradas'


# posições do relatório de exemplo (usadas se o cabeçalho da página não trouxer a coluna)
PADRAO = {'data_x1': 57.2, 'nota_x0': 100.0, 'serie_x0': 124.8, 'especie_x0': 150.0, 'parte_x0': 184.2,
          'acuf_x0': 282.7, 'valor_x0': 307.2,
          # borda direita de cada coluna de valor (os números vêm alinhados à direita)
          'fim': [349.0, 423.1, 440.2, 482.5, 524.8, 567.1]}
NOMES_VALORES = ('valor contábil', 'base', 'alíquota', 'imposto', 'isentas', 'outras')


def _colunas(toks_cabecalho):
    c = dict(PADRAO)
    fim = list(PADRAO['fim'])
    valores_vistos = 0
    for w in sorted(toks_cabecalho, key=lambda w: w['x0']):
        t = w['text']
        if t.startswith('Contábil') or t.startswith('Contabil'):
            fim[0] = w['x0'] + (w['x1'] - w['x0']) * 8 / len(t) + 1
        elif t in ('Cálculo', 'Calculo') or t.endswith('Cálculo'):
            fim[1] = w['x1']
        elif t.startswith('Alíq') or t.startswith('Aliq'):
            fim[2] = w['x1']
        elif t == 'Isentas':
            fim[4] = w['x1']
        elif t == 'Outras':
            fim[5] = w['x1']
        if t == 'Valor':
            valores_vistos += 1
            if valores_vistos == 2:
                fim[3] = w['x1']
        if t == 'Data':
            c['data_x1'] = w['x1']
        elif t.startswith('Série') or t == 'Serie':
            c['serie_x0'] = w['x0'] - 0.5
        elif t.endswith('Série') and t.startswith('Nota'):        # "NotaSérie" colado
            c['serie_x0'] = w['x0'] + (w['x1'] - w['x0']) * 4 / 9 - 0.5
        elif t.startswith('Espécie') or t.startswith('Especie'):
            c['especie_x0'] = w['x0'] - 2
        if re.search(r'C[óo]digo(?:Cliente|Fornecedor)', t):      # também colado: "EspécieCódigoCliente"
            i = re.search(r'C[óo]digo(?:Cliente|Fornecedor)', t).start()
            c['parte_x0'] = w['x0'] + (w['x1'] - w['x0']) * i / len(t)
        elif t.startswith('AC'):
            c['acuf_x0'] = w['x0']
        elif t == 'Valor' and w['x0'] > c['acuf_x0'] and 'valor_visto' not in c:
            c['valor_x0'] = w['x0']; c['valor_visto'] = True
    c['fim'] = fim
    return c


def _valores_por_coluna(toks, col):
    """v3.0.1: valores lidos pela posição de cada coluna. Usado quando a linha não traz os seis valores (nota sem
    imposto, com Base/Alíquota/Valor em branco): coluna vazia vale zero. Valor contábil é obrigatório."""
    nums = []
    for w in sorted((w for w in toks if w['x0'] >= col['valor_x0'] - 3), key=lambda w: w['x0']):
        t = w['text']
        colado = nums and nums[-1][2] and w['x0'] - nums[-1][1] <= 3
        if re.fullmatch(r'\d{3}', t) and colado:
            nums[-1] = [nums[-1][0] + t, w['x1'], True]             # "1 236 155,00": grupo do meio
        elif re.fullmatch(r'\d{1,3}', t):
            nums.append([t, w['x1'], True])                       # pode ser milhar com espaço: espera o resto
        elif re.fullmatch(r'\d{3},\d{2}|\d{3}(?:\.\d{3})*,\d{2}', t) and nums and nums[-1][2] and w['x0'] - nums[-1][1] <= 3:
            nums[-1] = [nums[-1][0] + t, w['x1'], False]
        elif re.fullmatch(r'\d{1,3}(?:\.\d{3})*,\d{2}|\d+,\d{2}', t):
            nums.append([t, w['x1'], False])
    nums = [n for n in nums if ',' in n[0]]
    saida = [None] * 6
    for txt, x1, _ in nums:
        i = min(range(6), key=lambda k: abs(col['fim'][k] - x1))
        if abs(col['fim'][i] - x1) > 6 or saida[i] is not None:
            return None                                              # fora de coluna: ambíguo
        saida[i] = F._dec(txt.replace('.', '').replace(' ', ''))
    if saida[0] is None:
        return None
    return [v if v is not None else Decimal('0') for v in saida]


def _nota_serie(page, top, col):
    cs = sorted((ch for ch in page.chars if abs(ch['top'] - top) <= 2 and col['data_x1'] + 2 < ch['x0'] < col['especie_x0']),
                key=lambda ch: ch['x0'])
    nota = ''.join(ch['text'] for ch in cs if ch['x0'] < col['serie_x0']).strip()
    serie = ''.join(ch['text'] for ch in cs if ch['x0'] >= col['serie_x0']).strip()
    return nota, serie


def _por_blocos(page, top, col):
    """v3.0.1: lê a linha da nota pelos campos na ordem em que o sistema contábil os desenha (F._blocos). Resolve nome impresso
    por cima do AC/UF e do Valor contábil ("PBAARTICIPACOES2 .L0T9D0A,00") e nº de nota longo que começa antes da
    coluna. Só devolve a linha se cada campo estiver no seu lugar; senão volta para a leitura por palavras."""
    bl = [b for b in getattr(page, 'blocos', []) if abs(b['top'] - top) <= 2.5 and b['x0'] >= 6]
    if not bl:
        return None
    lim_serie = col['serie_x0']
    nota = [b for b in bl if re.fullmatch(r'\d+', b['text']) and col['data_x1'] + 2 < b['x0'] and b['x1'] <= lim_serie + 1]
    serie = [b for b in bl if lim_serie - 1 <= b['x0'] < col['especie_x0'] - 2 and re.fullmatch(r'[0-9A-Za-z]{1,5}', b['text'])]
    especie = [b for b in bl if col['especie_x0'] <= b['x0'] < col['parte_x0'] - 1 and re.fullmatch(r'\d{1,3}', b['text'])]
    parte = sorted((b for b in bl if col['parte_x0'] - 2 <= b['x0'] < col['acuf_x0'] - 3), key=lambda b: b['x0'])
    ac = [b for b in bl if abs(b['x0'] - col['acuf_x0']) <= 3 and re.fullmatch(r'\d{1,6}', b['text'])]
    uf = [b for b in bl if col['acuf_x0'] < b['x0'] < col['valor_x0'] and b['text'] in F.UFS]
    colado = [re.fullmatch(r'(\d{1,6})([A-Z]{2})', b['text']) for b in bl if abs(b['x0'] - col['acuf_x0']) <= 3]
    colado = [m for m in colado if m and m.group(2) in F.UFS]
    if not ac and not uf and len(colado) == 1:          # "9000BA" num campo só
        ac, uf = [{'text': colado[0].group(1)}], [{'text': colado[0].group(2)}]
    dinheiro = [b for b in bl if b['x0'] >= col['valor_x0'] - 3 and F._VALOR_BLOCO.fullmatch(b['text'])]
    tipo = [b['text'].upper() for b in bl if col['valor_x0'] + 20 <= b['x0'] < col['fim'][1] - 25
            and re.fullmatch(r'[A-Za-zÇç]+(?:[ -][A-Za-zÇç]+)*', b['text'])]
    if len(nota) != 1 or len(serie) > 1 or len(ac) > 1 or len(uf) > 1 or not parte:
        return None
    cod = ''
    if re.fullmatch(r'\d+', parte[0]['text']):
        cod = parte[0]['text']; parte = parte[1:]
    nome = ' '.join(re.sub(r'\s+', ' ', b['text']) for b in parte).strip()
    m = re.fullmatch(r'(\d+)([A-Za-zÀ-ÿ].*)', nome) if not cod else None
    if m:                                       # código colado no nome no mesmo campo
        cod, nome = m.group(1), m.group(2)
    if not ac:                                  # nome colado no acumulador (e às vezes na UF): "LTDA9000" / "LTDA9000BA"
        m = re.fullmatch(r'(.*?[A-Za-zÀ-ÿ.)])(\d{1,6})([A-Z]{2})?', nome)
        if m and (not m.group(3) or m.group(3) in F.UFS):
            nome, ac = m.group(1).strip(), [{'text': m.group(2)}]
            if m.group(3):
                if uf:
                    return None
                uf = [{'text': m.group(3)}]
    if not re.search(r'[A-Za-zÀ-ÿ]', nome):
        return None
    vals = [None] * 6
    for b in dinheiro:
        i = min(range(6), key=lambda k: abs(col['fim'][k] - b['x1']))
        if abs(col['fim'][i] - b['x1']) > 6 or vals[i] is not None:
            return None
        vals[i] = F._dec(b['text'])
    if vals[0] is None:
        return None
    return {'nota': nota[0]['text'], 'serie': serie[0]['text'] if serie else '', 'especie': especie[0]['text'] if especie else '',
            'cod': cod, 'nome': nome, 'ac': ac[0]['text'] if ac else '', 'uf': uf[0]['text'] if uf else '',
            'vals': [v if v is not None else Decimal('0') for v in vals],
            'tipo': next((t for t in tipo if t in F.TIPOS_IMPOSTO), '')}


def parse_servicos_dominio(raw: bytes):
    return parse_paginas(F._retratos(raw))


def parse_paginas(paginas):
    if not paginas:
        raise ValueError('PDF de serviços sem páginas')
    texto1 = paginas[0].extract_text() or ''
    tipo = identificar(texto1)
    if not tipo:
        raise ValueError('Documento não reconhecido como Acompanhamento de Serviços do sistema contábil')
    cnpj, per, nome = F._cabecalho(texto1)
    if not cnpj:
        raise ValueError('CNPJ da empresa não identificado no relatório de serviços')
    if not per:
        raise ValueError('Período não identificado no relatório de serviços')
    sentido = 'emitida' if tipo == 'saidas' else 'recebida'
    relatorio = 'servicos_prestados' if tipo == 'saidas' else 'servicos_tomados'

    notas, blocos, problemas = [], [], []
    atual, bloco_soma, aguardando, total_geral = None, Decimal('0'), None, None
    for pno, page in enumerate(paginas, 1):
        col = dict(PADRAO)
        for top, toks in F._linhas(page):
            toks = [w for w in toks if not (w['text'] == '1' and w['x0'] < 6)]
            if not toks:
                continue
            ordenados = sorted(toks, key=lambda w: w['x0'])
            texto = re.sub(r'^1(?=Total)', '', ' '.join(w['text'] for w in ordenados))
            if re.search(r'C[óo]digo(?:Cliente|Fornecedor)', texto):
                col = _colunas(toks)
                continue
            if texto.startswith('Total'):
                aguardando = 'geral' if 'Geral' in texto else 'parte'
                vals = F._dinheiro_da_linha(toks, col['valor_x0'] - 3)   # às vezes o valor vem na mesma linha
                if not vals:
                    continue
            elif aguardando:
                vals = F._dinheiro_da_linha(toks, 0)
                if not vals:
                    continue
            if aguardando:
                if aguardando == 'parte':
                    blocos.append((bloco_soma, vals[0], pno))
                    bloco_soma = Decimal('0')
                else:
                    total_geral = vals[0]
                aguardando, atual = None, None
                continue
            if total_geral is not None:
                continue

            datas = [w for w in toks if DATA.match(w['text']) and 15 <= w['x0'] <= col['data_x1'] + 5]
            codigos = [w for w in toks if re.fullmatch(r'\d+', w['text']) and 6 <= w['x0'] and w['x1'] <= datas[0]['x0']] if datas else []
            if datas and codigos and (pb := _por_blocos(page, top, col)):
                valor, base, aliq, imposto, isentas, outras = pb['vals']
                atual = {'origem': 'DOMINIO_' + relatorio.upper(), 'sentido': sentido,
                         'lancamento_dominio': codigos[-1]['text'], 'data': F._iso(datas[0]['text']),
                         'data_emissao': F._iso(datas[0]['text']), 'numero': pb['nota'], 'serie': pb['serie'],
                         'especie': pb['especie'], 'parte_codigo': pb['cod'], 'parte_nome': pb['nome'],
                         'cfop': '', 'acumulador': pb['ac'], 'uf': pb['uf'], 'valor': str(valor), 'impostos': [], 'chave': '',
                         'pagina': pno, 'servico': True}
                if pb['tipo'] or base or imposto:
                    atual['impostos'].append({'tipo': pb['tipo'], 'base': str(base), 'aliquota': str(aliq), 'valor': str(imposto)})
                notas.append(atual)
                bloco_soma += valor
                continue
            if datas and codigos:
                nota_num, serie = _nota_serie(page, top, col)
                esp = [w['text'] for w in toks if col['especie_x0'] <= w['x0'] < col['parte_x0'] - 1 and re.fullmatch(r'\d{1,3}', w['text'])]
                zona = sorted((w for w in toks if col['parte_x0'] - 2 <= w['x0'] < col['valor_x0'] - 1), key=lambda w: w['x0'])
                # acumulador + UF: dígitos começando na coluna AC.UF, com a UF colada logo depois
                ac = uf = ''
                usados = set()
                for i, w in enumerate(zona):
                    if re.fullmatch(r'\d{1,6}', w['text']) and abs(w['x0'] - col['acuf_x0']) <= 2.5:
                        ac = w['text']; usados.add(id(w))
                        prox = next((z for z in zona if z is not w and abs(z['x0'] - w['x1']) <= 0.6 and z['text'] in F.UFS), None)
                        if prox:
                            uf = prox['text']; usados.add(id(prox))
                        break
                resto = [w for w in zona if id(w) not in usados]
                cod_parte = ''
                if resto and re.fullmatch(r'\d+', resto[0]['text']):
                    cod_parte = resto[0]['text']; resto = resto[1:]
                nome_parte = ' '.join(w['text'] for w in resto).strip()
                if not ac:
                    # nome colado no acumulador e na UF: "LTDA9000BA"
                    m = re.fullmatch(r'(.*?[A-Za-zÀ-ÿ.)])(\d{1,6})([A-Z]{2})', nome_parte)
                    if m and m.group(3) in F.UFS:
                        nome_parte, ac, uf = m.group(1).strip(), m.group(2), m.group(3)
                vals = F._dinheiro_da_linha(toks, col['valor_x0'] - 3)
                if len(vals) < 6:
                    vals = _valores_por_coluna(toks, col) or vals
                tipo_imp = F._tipo_do_imposto([w for w in toks if w['x0'] >= col['valor_x0'] + 20])
                falta = [k for k, v in (('nota', nota_num), ('cliente/fornecedor', nome_parte),
                                        ('valores', len(vals) >= 6 and vals)) if not v]
                if falta:
                    problemas.append(f'p{pno} lançamento {codigos[-1]["text"]}: faltou {", ".join(falta)}')
                    atual = None
                    continue
                valor, base, aliq, imposto, isentas, outras = vals[:6]
                atual = {'origem': 'DOMINIO_' + relatorio.upper(), 'sentido': sentido,
                         'lancamento_dominio': codigos[-1]['text'], 'data': F._iso(datas[0]['text']),
                         'data_emissao': F._iso(datas[0]['text']), 'numero': nota_num, 'serie': serie,
                         'especie': esp[0] if esp else '', 'parte_codigo': cod_parte, 'parte_nome': nome_parte,
                         'cfop': '', 'acumulador': ac, 'uf': uf, 'valor': str(valor), 'impostos': [], 'chave': '',
                         'pagina': pno, 'servico': True}
                if tipo_imp or base or imposto:
                    atual['impostos'].append({'tipo': tipo_imp, 'base': str(base), 'aliquota': str(aliq), 'valor': str(imposto)})
                notas.append(atual)
                bloco_soma += valor
                continue
            if atual is not None:
                t = F._tipo_do_imposto(toks)
                v = F._dinheiro_da_linha(toks, 0)
                if t and len(v) >= 3:
                    atual['impostos'].append({'tipo': t, 'base': str(v[0]), 'aliquota': str(v[1]), 'valor': str(v[2])})

    if problemas:
        raise ValueError(f'Relatório de serviços: {len(problemas)} linhas de nota com colunas ambíguas; '
                         f'importação bloqueada. Exemplo: {problemas[0]}')
    if not notas:
        raise ValueError('Relatório de serviços: nenhuma nota reconhecida')
    if total_geral is None:
        raise ValueError('Relatório de serviços: Total Geral impresso não encontrado; importação bloqueada')
    soma = sum((Decimal(n['valor']) for n in notas), Decimal('0'))
    if abs(soma - total_geral) > Decimal('0.01'):
        raise ValueError(f'Relatório de serviços: soma das notas {soma} não fecha com o Total Geral impresso '
                         f'{total_geral}; importação bloqueada')
    for soma_b, impresso, pno in blocos:
        if abs(soma_b - impresso) > Decimal('0.01'):
            raise ValueError(f'Relatório de serviços: bloco encerrado na página {pno} soma {soma_b} mas o total '
                             f'impresso é {impresso}; importação bloqueada')
    for n in notas:
        ret = sum((Decimal(i['valor']) for i in n['impostos'] if i['tipo'].upper() in F.RETENCOES), Decimal('0'))
        n['retencoes'] = str(ret)
        n['valor_liquido'] = str(Decimal(n['valor']) - ret)
        n['zerada'] = Decimal(n['valor']) == 0
    return {'kind': 'fiscal', 'tipo': tipo, 'notas': notas, 'metadata': {
        'source': 'DOMINIO_ACOMPANHAMENTO_' + relatorio.upper(), 'relatorio': relatorio,
        'cnpj': cnpj.group(1), 'company_detected': nome,
        'start': F._iso(per.group(1)), 'end': F._iso(per.group(2)),
        'count': len(notas), 'zeradas': sum(1 for n in notas if n['zerada']),
        'total_geral': str(total_geral), 'soma_notas': str(soma), 'blocos_conferidos': len(blocos),
        'warnings': ['Data = data do lançamento da nota de serviço no sistema contábil; não é a data de pagamento.',
                     'Nota de serviço comprova a operação, não a liquidação. Vínculo com o financeiro é sugestão.',
                     'ISS e IRRF retidos já saem do valor líquido esperado no banco.'],
        'requires_review': True}}
