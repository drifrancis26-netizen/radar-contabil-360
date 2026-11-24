"""v3.0.62: Acompanhamento de Entradas/Saídas do sistema contábil no layout paisagem (com Data Emissão, Data Entrada e
CNPJ/CPF do fornecedor). Neste layout o nome do fornecedor é impresso por cima do CNPJ e o texto da página sai
misturado ("EDINETE3 0D.A18 C3O..."); os campos são lidos pelos blocos contínuos do PDF (cada campo é desenhado
de uma vez) e cada coluna é localizada pelo cabeçalho da própria página. Somas conferidas por fornecedor e pelo
Total Geral: se algo não fecha, a importação é bloqueada (nada é presumido)."""
import re
from decimal import Decimal

D = Decimal
DATA = re.compile(r'\d{2}/\d{2}/\d{4}$')
DIN = re.compile(r'\d{1,3}(?:[. ]\d{3})*,\d{2}$')   # v3.0.118: milhar com ponto ou espaço ('3 906,52')
CFOP = re.compile(r'\d-\d{3}$')
RETENCOES = {'IRRF', 'INSS', 'INSS-RET', 'PIS-RET', 'COFINS-RET', 'CSLL-RET', 'CSRF', 'ISS-RET', 'ISSRF'}


def _iso(d):
    return f'{d[6:10]}-{d[3:5]}-{d[:2]}'


def _dec(t):
    return D(t.replace('.', '').replace(' ', '').replace(',', '.'))


def _cab(blocos):
    """Posições das colunas pelo cabeçalho da página (ou None se não for este layout)."""
    for b in blocos:
        if b['text'] == 'Data Entrada':
            linha = [x for x in blocos if abs(x['top'] - b['top']) <= 1.5]
            col = {}
            for x in linha:
                col.setdefault(x['text'], x)
            if 'CNPJ/CPF/CEI/CAEPF' in col and 'Valor Contábil' in col and 'CFOP' in col:
                return col, b['top']
    return None


def eh_paisagem(pagina):
    return _cab(getattr(pagina, 'blocos', []) or []) is not None


def _colunas_dinheiro(col):
    """Colunas numéricas alinhadas à direita: a borda direita do valor fica perto da borda direita do título."""
    nomes = [('valor', 'Valor Contábil'), ('base', 'Base Cálculo'), ('aliq', 'Alíq.'), ('imposto', 'Valor'),
             ('ipi', 'IPI'), ('st', 'Sub. Trib.'), ('isentas', 'Isentas'), ('outras', 'Outras')]
    out = []
    for k, t in nomes:
        if t == 'Valor':
            cand = [x for x in col.values() if x['text'] == 'Valor' and x['x0'] > col['Valor Contábil']['x1']]
            if not cand:
                continue
            x = cand[0]
        elif t in col:
            x = col[t]
        else:
            continue
        out.append((k, x['x1']))
    return out


def parse(paginas, tipo, cnpj, per, nome):
    notas, problemas, blocos_tot = [], [], []
    total_geral = None
    bloco_soma = D('0')
    atual = None
    aguardando = None
    for pno, pg in enumerate(paginas, 1):
        bl = getattr(pg, 'blocos', []) or []
        c = _cab(bl)
        if not c:
            raise ValueError(f'Relatório fiscal (paisagem): cabeçalho das colunas não encontrado na página {pno}')
        col, ytop = c
        x = lambda t: col[t]['x0']
        dinheiro = _colunas_dinheiro(col)
        linhas = {}
        for b in bl:
            if b['top'] <= ytop + 2:
                continue
            k = next((t for t in linhas if abs(t - b['top']) <= 1.5), b['top'])
            linhas.setdefault(k, []).append(b)
        for top in sorted(linhas):
            L = sorted(linhas[top], key=lambda b: b['x0'])
            txt = ' '.join(b['text'] for b in L if b['text'] != '1')
            if 'Total Geral' in txt:
                aguardando = 'geral'; continue
            if 'Total Fornecedor' in txt or 'Total' == txt.strip():
                aguardando = 'parte'; continue
            vals = {}
            for b in L:
                if DIN.match(b['text']) and b['x0'] >= x('Valor Contábil') - 25:
                    k = min(dinheiro, key=lambda kv: abs(kv[1] - b['x1']))[0]
                    vals[k] = _dec(b['text'])
            tipo_imp = next((b['text'].upper() for b in L if x('Valor Contábil') < b['x0'] < x('Base Cálculo') and re.fullmatch(r'[A-Za-z-]+', b['text'])), '')
            datas = [b for b in L if DATA.match(b['text']) and b['x0'] < x('Nota') - 20]
            if aguardando:
                if 'valor' in vals:
                    if aguardando == 'geral' and total_geral is None:
                        total_geral = vals['valor']
                    elif aguardando == 'parte':
                        blocos_tot.append((bloco_soma, vals['valor'], pno)); bloco_soma = D('0')
                        aguardando = None
                    if aguardando == 'geral':
                        aguardando = 'geral_impostos'
                continue
            if len(datas) >= 1 and any(re.fullmatch(r'\d+', b['text']) and b['x1'] <= x('Data Emissão') + 1 for b in L):
                cod = next(b['text'] for b in L if re.fullmatch(r'\d+', b['text']) and b['x1'] <= x('Data Emissão') + 1 and b['x1'] > 6)   # v3.0.118: código de 1 dígito; o '1' da margem fica em x≈0
                pega = lambda a, z, pat=None: next((b['text'] for b in L if a <= b['x0'] < z and (not pat or re.fullmatch(pat, b['text']))), '')
                emis = next((b['text'] for b in datas if b['x0'] < x('Data Entrada') - 2), '')
                ent = next((b['text'] for b in datas if b['x0'] >= x('Data Entrada') - 2), '')
                numero = pega(x('Data Entrada') + 30, x('Série'), r'\d+')
                serie = pega(x('Série'), x('Espécie'))
                esp = pega(x('Espécie'), x('Espécie') + 25, r'\d+')
                forn = [b for b in L if x('Espécie') + 20 <= b['x0'] < x('Fornecedor') and re.fullmatch(r'\d+', b['text'])]
                nome_p = pega(x('Fornecedor') - 6, x('CNPJ/CPF/CEI/CAEPF') - 2, r'.*[A-Za-zÀ-ú].*')   # v3.0.118: nome começa antes do título
                doc = pega(x('CNPJ/CPF/CEI/CAEPF') - 2, x('Insc. Est.') if 'Insc. Est.' in col else x('CFOP'))
                cfop = pega(x('CFOP') - 2, x('AC.'), CFOP.pattern[:-1])
                ac = pega(x('AC.') - 3, x('UF'), r'\d{3,5}')
                uf = pega(x('UF'), x('Valor Contábil'), r'[A-Z]{2}')
                falta = [k for k, v in (('nota', numero), ('cfop', cfop), ('valor', 'valor' in vals), ('fornecedor', nome_p)) if not v]
                if falta:
                    problemas.append(f'p{pno} lançamento {cod}: faltou {", ".join(falta)}'); atual = None; continue
                data = ent or emis
                atual = {'origem': 'DOMINIO_' + tipo.upper(), 'sentido': 'recebida' if tipo == 'entradas' else 'emitida',
                         'lancamento_dominio': cod, 'data': _iso(data), 'data_emissao': _iso(emis or data),
                         'numero': numero, 'serie': serie, 'especie': esp, 'parte_codigo': forn[0]['text'] if forn else '',
                         'parte_nome': re.sub(r'^\d{2}\.\d{3}\.\d{3} ', '', nome_p), 'parte_documento': re.sub(r'\D', '', doc),
                         'cfop': cfop, 'acumulador': ac, 'uf': uf, 'valor': str(vals['valor']), 'impostos': [], 'chave': '', 'pagina': pno}
                if tipo_imp or vals.get('imposto'):
                    atual['impostos'].append({'tipo': tipo_imp, 'base': str(vals.get('base', D('0'))), 'aliquota': str(vals.get('aliq', D('0'))),
                                              'valor': str(vals.get('imposto', D('0')))})
                notas.append(atual); bloco_soma += vals['valor']
                continue
            if atual is not None and tipo_imp and ('imposto' in vals or 'base' in vals):
                atual['impostos'].append({'tipo': tipo_imp, 'base': str(vals.get('base', D('0'))), 'aliquota': str(vals.get('aliq', D('0'))),
                                          'valor': str(vals.get('imposto', D('0')))})
    if problemas:
        raise ValueError(f'Relatório fiscal: {len(problemas)} linhas de nota com colunas ambíguas; importação bloqueada. Exemplo: {problemas[0]}')
    if not notas:
        raise ValueError('Relatório fiscal: nenhuma nota reconhecida')
    if total_geral is None:
        raise ValueError('Relatório fiscal: Total Geral impresso não encontrado; importação bloqueada')
    soma = sum((D(n['valor']) for n in notas), D('0'))
    if abs(soma - total_geral) > D('0.01'):
        raise ValueError(f'Relatório fiscal: soma das notas {soma} não fecha com o Total Geral impresso {total_geral}; importação bloqueada')
    for s, imp, pno in blocos_tot:
        if abs(s - imp) > D('0.01'):
            raise ValueError(f'Relatório fiscal: fornecedor encerrado na página {pno} soma {s} mas o total impresso é {imp}; importação bloqueada')
    for n in notas:
        ret = sum((D(i['valor']) for i in n['impostos'] if i['tipo'].upper() in RETENCOES), D('0'))
        n['retencoes'] = str(ret); n['valor_liquido'] = str(D(n['valor']) - ret); n['zerada'] = D(n['valor']) == 0
    return {'kind': 'fiscal', 'tipo': tipo, 'notas': notas, 'metadata': {
        'source': 'DOMINIO_ACOMPANHAMENTO_' + tipo.upper(), 'cnpj': cnpj, 'company_detected': nome,
        'start': _iso(per[0]), 'end': _iso(per[1]), 'count': len(notas), 'zeradas': sum(1 for n in notas if n['zerada']),
        'total_geral': str(total_geral), 'soma_notas': str(soma), 'blocos_conferidos': len(blocos_tot), 'linhas_sobrepostas': 0,
        'layout': 'paisagem (Data Emissão, Data Entrada e CNPJ do fornecedor)',
        'warnings': ['Layout paisagem do sistema contábil: o nome do fornecedor é impresso por cima do CNPJ; os campos foram lidos um a um e conferidos pelos totais impressos.',
                     'Data = data de entrada/saída lançada no sistema contábil; não é a data de emissão nem de pagamento.',
                     'Relatório fiscal comprova a operação, não a liquidação. Vínculo com o financeiro é sugestão.'],
        'requires_review': True}}
