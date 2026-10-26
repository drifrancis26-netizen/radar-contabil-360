"""v3.0.1: leitor do "Acompanhamento de Serviços" da Domínio (serviços prestados e tomados).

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
          'acuf_x0': 282.7, 'valor_x0': 307.2}


def _colunas(toks_cabecalho):
    c = dict(PADRAO)
    for w in toks_cabecalho:
        t = w['text']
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
    return c


def _nota_serie(page, top, col):
    cs = sorted((ch for ch in page.chars if abs(ch['top'] - top) <= 2 and col['nota_x0'] <= ch['x0'] < col['especie_x0']),
                key=lambda ch: ch['x0'])
    nota = ''.join(ch['text'] for ch in cs if ch['x0'] < col['serie_x0']).strip()
    serie = ''.join(ch['text'] for ch in cs if ch['x0'] >= col['serie_x0']).strip()
    return nota, serie


def parse_servicos_dominio(raw: bytes):
    return parse_paginas(F._retratos(raw))


def parse_paginas(paginas):
    if not paginas:
        raise ValueError('PDF de serviços sem páginas')
    texto1 = paginas[0].extract_text() or ''
    tipo = identificar(texto1)
    if not tipo:
        raise ValueError('Documento não reconhecido como Acompanhamento de Serviços da Domínio')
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
        'warnings': ['Data = data do lançamento da nota de serviço na Domínio; não é a data de pagamento.',
                     'Nota de serviço comprova a operação, não a liquidação. Vínculo com o financeiro é sugestão.',
                     'ISS e IRRF retidos já saem do valor líquido esperado no banco.'],
        'requires_review': True}}
