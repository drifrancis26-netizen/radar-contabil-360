"""Leitor dos relatórios fiscais do sistema contábil: Acompanhamento de ENTRADAS e de SAÍDAS.

Lê o PDF por POSIÇÃO de coluna (o fluxo de texto desses relatórios mistura colunas
e o nome do fornecedor invade CFOP/AC/UF quando é longo). Cada nota vira um dict
no mesmo formato usado por sieg_nf_match, para cruzar com o financeiro.

Garantias:
- Decimal em todo valor; nenhum float.
- Soma das notas confere com o "Total Geral" impresso e com cada "Total
  Cliente/Fornecedor". Divergência acima de 1 centavo BLOQUEIA a importação
  (ValueError) — nunca se ajusta valor em silêncio.
- Linha de nota que não fecha (data/valor/CFOP ausentes) bloqueia, em vez de ser
  descartada.
- Só leitura: não aprova, não baixa, não lança.

Observações do layout (relatórios de exemplo do sistema contábil):
- "Data" é a data de ENTRADA/SAÍDA registrada no sistema contábil (não a emissão da nota).
- "Código" é o código do lançamento no sistema contábil (localizador, não é nº de nota).
- "NotaSérie": número da nota e série ficam em colunas coladas; separados pelo
  espaço entre colunas (série pode ser "2", "A" ou "930").
- Valor Contábil aparece só na 1ª linha da nota; linhas seguintes são impostos
  (ICMS, FUNRURAL, ISS, IRRF, CSRF, ...).
"""
from __future__ import annotations
import logging as _logging
_logging.getLogger('pdfminer').setLevel(_logging.ERROR)   # v3.0.1: avisos de fonte do PDF (FontBBox) enchiam a janela; não afetam a leitura
import io
import os
import re
from datetime import datetime
from decimal import Decimal

import pdfplumber

DATA = re.compile(r'^\d{2}/\d{2}/\d{4}$')
DINHEIRO = re.compile(r'\d{1,3}(?:[ .]\d{3})*,\d{2}')   # v1.9.10: milhar com espaço ou com ponto
CFOP = re.compile(r'^\d-\d{3}$')
# Impostos que o comprador RETÉM do fornecedor: o pagamento sai líquido deles.
RETENCOES = ('FUNRURAL', 'IRRF', 'CSRF', 'ISS RET', 'INSS-RET', 'INSS RET')   # v3.0.1: INSS retido
TIPOS_IMPOSTO = ('ICMS', 'IPI', 'ISS', 'ISS RET', 'DIFALI', 'IRRF', 'CSRF', 'FUNRURAL',
                 'PIS', 'COFINS', 'CSLL', 'INSS', 'INSS-RET', 'INSS RET')
UFS = {'AC', 'AL', 'AP', 'AM', 'BA', 'CE', 'DF', 'ES', 'GO', 'MA', 'MT', 'MS', 'MG', 'PA', 'PB', 'PR',
       'PE', 'PI', 'RJ', 'RN', 'RS', 'RO', 'RR', 'SC', 'SP', 'SE', 'TO', 'EX'}
LIMITE_SERIE = {'entradas': 116.0, 'saidas': 112.5}  # x onde começa a coluna de série


def _dec(txt):
    return Decimal(txt.replace(' ', '').replace('.', '').replace(',', '.')).quantize(Decimal('0.01'))


def _iso(br):
    return datetime.strptime(br, '%d/%m/%Y').date().isoformat()


def _separa_colados(w):
    """'730,00ISS' vem colado no PDF: separa o valor do tipo de imposto."""
    d = re.fullmatch(r'(\d{1,9})(\d{2}/\d{2}/\d{4})', w['text'])
    if d:   # v3.0.1: código do lançamento colado na data ("901/08/2026" = lançamento 9 de 01/08/2026)
        corte = w['x0'] + (w['x1'] - w['x0']) * len(d.group(1)) / len(w['text'])
        return [dict(w, text=d.group(1), x1=corte), dict(w, text=d.group(2), x0=corte)]
    m = re.fullmatch(r'(\d[\d.,]*)([A-Za-zÇç]{2,}(?:-[A-Za-zÇç]+)*)', w['text'])   # v3.0.1: '15.024,45ISS', '106,85INSS-RET'
    if not m:
        return [w]
    num, tip = m.groups()
    corte = w['x0'] + (w['x1'] - w['x0']) * len(num) / len(w['text'])
    return [dict(w, text=num, x1=corte), dict(w, text=tip, x0=corte)]


def _linhas(page):
    """Agrupa as palavras (em ordem de fluxo => tokens limpos) por linha visual."""
    linhas = []
    palavras = [p for w in page.extract_words(use_text_flow=True) for p in _separa_colados(w)]
    for w in palavras:
        if linhas and abs(linhas[-1][0] - w['top']) <= 2:
            linhas[-1][1].append(w)
        else:
            linhas.append([w['top'], [w]])
    return linhas


def _nota_serie(page, top, tipo):
    """Separa número e série pelos caracteres da coluna (gap entre as colunas)."""
    # v3.0.1: nº de nota longo começa antes de x=95 ("5625251A" em 94,9 cortava o 5); a coluna começa depois da data
    cs = sorted((c for c in page.chars if abs(c['top'] - top) <= 2 and 60 <= c['x0'] <= 135),
                key=lambda c: c['x0'])
    limite = LIMITE_SERIE[tipo]
    nota = ''.join(c['text'] for c in cs if c['x0'] < limite).strip()
    serie = ''.join(c['text'] for c in cs if c['x0'] >= limite).strip()
    return nota, serie


def _dinheiro_da_linha(tokens, x_min=0):
    """Valores monetários de uma linha, tolerando separador de milhar com espaço."""
    partes = [w['text'] for w in sorted(tokens, key=lambda w: w['x0'])
              if w['x0'] >= x_min and re.fullmatch(r'\d{1,3}(?:\.\d{3})+,\d{2}|[\d,]+', w['text'])]
    return [_dec(m) for m in DINHEIRO.findall(' '.join(partes))]


def _tipo_do_imposto(tokens):
    txt = ' '.join(w['text'] for w in sorted(tokens, key=lambda w: w['x0'])
                   if re.fullmatch(r'[A-Za-zÇç]+(?:-[A-Za-zÇç]+)*', w['text']) and w['x0'] > 0)
    up = txt.upper()
    for t in sorted(TIPOS_IMPOSTO, key=len, reverse=True):
        if re.search(r'(?<![A-Z])' + re.escape(t) + r'(?![A-Z])', up):
            return t
    return ''


def _cabecalho(primeira_pagina_texto):
    cnpj = re.search(r'CNPJ:\s*(\d{2}\.\d{3}\.\d{3}/\d{4}-\d{2})', primeira_pagina_texto)
    per = re.search(r'Per[ií]odo:\s*(\d{2}/\d{2}/\d{4})\s*at[ée]\s*(\d{2}/\d{2}/\d{4})',
                    primeira_pagina_texto)
    nome = primeira_pagina_texto.strip().splitlines()[0].split('Página:')[0].strip()
    return cnpj, per, nome


def identificar(texto):
    up = texto.upper()
    if 'ACOMPANHAMENTO DE ENTRADAS' in up:
        return 'entradas'
    if 'ACOMPANHAMENTO DE SAÍDAS' in up or 'ACOMPANHAMENTO DE SAIDAS' in up:
        return 'saidas'
    return ''


class _Retrato:
    """Retrato leve de uma página: só o que o leitor usa (palavras em ordem de fluxo,
    caracteres da coluna Nota/Série e o texto da 1ª página). Pode ser gerado em outro
    processo e é o que permite ler as páginas em paralelo."""

    def __init__(self, palavras, chars, texto='', blocos=None):
        self._palavras, self.chars, self._texto = palavras, chars, texto
        self.blocos = blocos or []

    def extract_words(self, **kw):
        return self._palavras

    def extract_text(self, **kw):
        return self._texto


def _retratar(page, primeira=False):
    chave = ('text', 'x0', 'x1', 'top')
    palavras = [{k: w[k] for k in chave} for w in page.extract_words(use_text_flow=True)]
    chars = [{'text': c['text'], 'x0': c['x0'], 'top': c['top']} for c in page.chars if 58 <= c['x0'] <= 150]   # v3.0.1: nº de nota longo começa em x≈77
    return _Retrato(palavras, chars, (page.extract_text() or '') if primeira else '', _blocos(page))


def _blocos(page):
    """v3.0.1: campos na ordem em que o sistema contábil os desenha (o nome inteiro, depois cada valor). Quando um nome longo
    é impresso por cima das colunas de valor, as palavras se misturam ("G0,E0R0AL"), mas cada campo continua sendo
    um bloco contínuo de caracteres no PDF."""
    out, atual, prev = [], None, None
    for c in page.chars:
        novo = (prev is None or abs(c['top'] - prev['top']) > 1.5 or c['x0'] < prev['x1'] - 0.5 or c['x0'] - prev['x1'] > 1.5)
        if novo:
            atual = {'text': '', 'x0': c['x0'], 'x1': c['x1'], 'top': c['top']}
            out.append(atual)
        atual['text'] += c['text']; atual['x1'] = c['x1']; prev = c
    for b in out:
        b['text'] = b['text'].strip()
    return [b for b in out if b['text']]


_VALOR_BLOCO = re.compile(r'\d{1,3}(?:[ .]\d{3})*,\d{2}|\d+,\d{2}')


def _linha_por_blocos(page, top):
    """Lê a linha da nota pelos blocos (ver _blocos). Só devolve algo se cada coluna tiver exatamente o que se espera;
    senão a linha continua bloqueando a importação."""
    bl = [b for b in getattr(page, 'blocos', []) if abs(b['top'] - top) <= 2.5 and b['x0'] >= 6]
    dinheiro = lambda b: _VALOR_BLOCO.fullmatch(b['text'])
    valor = [b for b in bl if 320 <= b['x0'] < 352 and dinheiro(b)]
    direita = sorted((b for b in bl if b['x0'] >= 395 and dinheiro(b)), key=lambda b: b['x0'])
    cfop = [b for b in bl if 255 <= b['x0'] < 292 and CFOP.match(b['text'])]
    nome = [b for b in bl if 185 <= b['x0'] < 200 and re.search(r'[A-Za-zÀ-ÿ]', b['text'])]
    if len(valor) != 1 or len(direita) != 5 or len(cfop) != 1 or len(nome) != 1:
        return None
    ac = next((b['text'] for b in bl if 278 <= b['x0'] < 300 and re.fullmatch(r'\d{3,5}', b['text'])), '')
    uf = next((b['text'] for b in bl if 295 <= b['x0'] < 320 and b['text'] in UFS), '')
    cod = next((b['text'] for b in bl if 165 <= b['x0'] < 188 and re.fullmatch(r'\d+', b['text'])), '')
    tipo = next((b['text'].upper() for b in bl if 350 <= b['x0'] < 395 and re.fullmatch(r'[A-Za-zÇç]+(?:[ -][A-Za-zÇç]+)*', b['text'])), '')
    return {'vals': [_dec(valor[0]['text'])] + [_dec(b['text']) for b in direita], 'cfop': cfop[0]['text'], 'ac': ac,
            'uf': uf, 'nome': nome[0]['text'], 'cod': cod, 'tipo': tipo if tipo in TIPOS_IMPOSTO else ''}


# v1.9.4: relatórios do ano inteiro passam de 500 páginas (SC AGRO: 571 páginas, 55 MB). O pdfplumber guarda
# cada página lida (~15 MB cada neste layout); lendo tudo de uma vez a memória acaba. Agora cada bloco de
# BLOCO páginas abre o PDF, retrata as páginas, fecha cada uma e fecha o PDF: a memória fica limitada.
BLOCO = 20


def _retratar_intervalo(args):
    raw, inicio, fim = args
    out = []
    for a in range(inicio, fim, BLOCO):
        with pdfplumber.open(io.BytesIO(raw)) as pdf:
            for i in range(a, min(a + BLOCO, fim)):
                p = pdf.pages[i]
                out.append(_retratar(p, i == 0))
                p.close()
    return out


def _retratos(raw):
    with pdfplumber.open(io.BytesIO(raw)) as pdf:
        n = len(pdf.pages)
    if n == 0:
        return []
    trabalhadores = min(4, os.cpu_count() or 1)
    if n < 8 or trabalhadores < 2 or os.environ.get('DMF_PDF_SEQUENCIAL'):
        return _retratar_intervalo((raw, 0, n))
    # Leitura em paralelo (pdfminer é CPU puro). Qualquer falha volta para o sequencial.
    passo = -(-n // trabalhadores)
    partes = [(raw, i, min(i + passo, n)) for i in range(0, n, passo)]
    try:
        from concurrent.futures import ProcessPoolExecutor
        with ProcessPoolExecutor(max_workers=len(partes)) as ex:
            return [r for bloco in ex.map(_retratar_intervalo, partes) for r in bloco]
    except Exception:
        return _retratar_intervalo((raw, 0, n))


def parse_fiscal_dominio(raw: bytes):
    """Lê um PDF 'Acompanhamento de Entradas/Saídas' do sistema contábil (bytes do arquivo)."""
    return parse_paginas(_retratos(raw))


def parse_paginas(paginas):
    """Núcleo do leitor, separado do PDF para ser testável com páginas sintéticas.

    Retorna {'kind':'fiscal', 'tipo':'entradas'|'saidas', 'notas':[...], 'metadata':{...}}.
    """
    pdf = type('PaginasPdf', (), {'pages': paginas})()
    if not pdf.pages:
        raise ValueError('PDF fiscal sem páginas')
    texto1 = pdf.pages[0].extract_text() or ''
    tipo = identificar(texto1)
    if not tipo:
        if 'ACOMPANHAMENTO DE SERVI' in texto1.upper():          # v3.0.1: notas de serviço
            from servicos_dominio_v301 import parse_paginas as servicos
            return servicos(paginas)
        raise ValueError('Documento não reconhecido como Acompanhamento de Entradas/Saídas/Serviços do sistema contábil')
    cnpj, per, nome = _cabecalho(texto1)
    if not cnpj:
        raise ValueError('CNPJ da empresa não identificado no relatório fiscal')
    if not per:
        raise ValueError('Período não identificado no relatório fiscal')
    from fiscal_paisagem_v362 import eh_paisagem, parse as _paisagem     # v3.0.62: layout com Data Entrada e CNPJ
    if eh_paisagem(pdf.pages[0]):
        return _paisagem(pdf.pages, tipo, cnpj.group(1), per.groups(), nome)
    sentido = 'recebida' if tipo == 'entradas' else 'emitida'

    notas = []
    blocos = []          # (soma das notas do bloco, total impresso)
    atual = None          # nota em construção (recebe linhas de imposto)
    bloco_soma = Decimal('0')
    aguardando_total = None   # 'parte' | 'geral'
    total_geral = None
    total_geral_impostos = {}
    problemas = []
    sobrepostas = []

    for pno, page in enumerate(pdf.pages, 1):
        for top, toks in _linhas(page):
            # ruído de impressão: o "1" solto na margem esquerda
            toks = [w for w in toks if not (w['text'] == '1' and w['x0'] < 6)]
            if not toks:
                continue
            ordenados = sorted(toks, key=lambda w: w['x0'])
            texto = ' '.join(w['text'] for w in ordenados)
            texto_sem_marg = re.sub(r'^1(?=Total)', '', texto)

            # --- linhas de total ---
            if texto_sem_marg.startswith('Total'):
                aguardando_total = 'geral' if 'Geral' in texto_sem_marg else 'parte'
                continue
            if aguardando_total:
                vals = _dinheiro_da_linha(toks, 0)
                if not vals:
                    continue
                if aguardando_total == 'parte':
                    blocos.append((bloco_soma, vals[0], pno))
                    bloco_soma = Decimal('0')
                    atual = None
                else:
                    total_geral = vals[0]
                    aguardando_total = None
                    atual = None
                    continue
                aguardando_total = None
                continue
            if total_geral is not None:
                # linhas de impostos do Total Geral (sem "Total" na frente)
                t = _tipo_do_imposto(toks)
                v = _dinheiro_da_linha(toks, 0)
                if t and v:
                    total_geral_impostos[t] = v
                continue

            # --- linha de nota? (código do lançamento + data) ---
            datas = [w for w in toks if DATA.match(w['text']) and 15 <= w['x0'] <= 60]   # v3.0.1: 15 (data descolada do código)
            # v3.0.1: o código é alinhado à direita, colado na data; com 1 dígito começa em x≈22 (antes exigia x<20
            # e o lançamento sumia — o total do fornecedor ficava sem a nota). O "1" da margem (x<6) não é código.
            codigos = [w for w in toks if re.fullmatch(r'\d+', w['text']) and 6 <= w['x0'] and datas
                       and w['x1'] <= datas[0]['x0'] + 0.5]
            if datas and codigos:
                nota_num, serie = _nota_serie(page, top, tipo)
                esp = [w['text'] for w in toks if 150 <= w['x0'] <= 166 and re.fullmatch(r'\d{2}', w['text'])]
                zona = [w for w in toks if 165 <= w['x0'] < 316 and not re.fullmatch(r'[\d,]+', w['text'])
                        or (165 <= w['x0'] < 188 and re.fullmatch(r'\d+', w['text']))]
                # código da parte: dígitos em x~178; nome: o resto a partir de x~188
                cod_parte = next((w['text'] for w in toks if 165 <= w['x0'] < 187
                                  and re.fullmatch(r'\d+', w['text'])), '')
                # CFOP / AC / UF: três últimos tokens "UF, AC, CFOP" na ordem do fluxo
                fluxo = [w for w in toks if 165 <= w['x0'] < 316]
                cfop = ac = uf = ''
                usados = set()
                for i, w in enumerate(fluxo):
                    if CFOP.match(w['text']):
                        cfop = w['text']
                        usados.add(id(w))
                        if i >= 1 and re.fullmatch(r'\d{3,5}', fluxo[i - 1]['text']):
                            ac = fluxo[i - 1]['text']
                            usados.add(id(fluxo[i - 1]))
                            if i >= 2 and re.fullmatch(r'[A-Z]{2}', fluxo[i - 2]['text']):
                                uf = fluxo[i - 2]['text']
                                usados.add(id(fluxo[i - 2]))
                        break
                if cod_parte:
                    usados.update(id(w) for w in toks if 165 <= w['x0'] < 187
                                  and w['text'] == cod_parte)
                nome_tokens = [w for w in fluxo if id(w) not in usados and w['x0'] >= 187]
                nome_parte = ' '.join(w['text'] for w in sorted(nome_tokens, key=lambda w: w['x0']))

                if not uf and nome_parte[-2:] in UFS and len(nome_parte) > 3:
                    # a UF cai por cima do fim do nome ("LTDA.PE", "LTDABA"): separa
                    uf = nome_parte[-2:]
                    nome_parte = nome_parte[:-2].rstrip('. ').strip()
                vals = _dinheiro_da_linha(toks, 326)   # nomes longos invadem até ~x=320
                tipo_imp = _tipo_do_imposto([w for w in toks if w['x0'] >= 350])
                falta = [k for k, v in (('data', datas), ('codigo', codigos), ('nota', nota_num),
                                        ('cfop', cfop), ('valores', len(vals) >= 6 and vals)) if not v]
                if falta:
                    alt = _linha_por_blocos(page, top)
                    if alt:          # v3.0.1: nome longo impresso por cima das colunas
                        vals, cfop, ac, uf, nome_parte, tipo_imp = alt['vals'], alt['cfop'], alt['ac'], alt['uf'], alt['nome'], alt['tipo']
                        cod_parte = alt['cod'] or cod_parte
                        sobrepostas.append(f'p{pno} lançamento {codigos[0]["text"]}')
                        falta = [k for k, v in (('nota', nota_num),) if not v]
                if falta:
                    problemas.append(f'p{pno} lançamento {codigos[0]["text"]}: faltou {", ".join(falta)}')
                    atual = None
                    continue
                valor, base, aliq, imposto, isentas, outras = vals[:6]
                atual = {
                    'origem': 'DOMINIO_' + tipo.upper(),
                    'sentido': sentido,
                    'lancamento_dominio': codigos[0]['text'],
                    'data': _iso(datas[0]['text']),
                    'data_emissao': _iso(datas[0]['text']),   # data de entrada/saída na Domínio
                    'numero': nota_num,
                    'serie': serie,
                    'especie': esp[0] if esp else '',
                    'parte_codigo': cod_parte,
                    'parte_nome': nome_parte,
                    'cfop': cfop,
                    'acumulador': ac,
                    'uf': uf,
                    'valor': str(valor),
                    'impostos': [],
                    'chave': '',
                    'pagina': pno,
                }
                if tipo_imp or base or imposto:
                    atual['impostos'].append({'tipo': tipo_imp, 'base': str(base),
                                              'aliquota': str(aliq), 'valor': str(imposto)})
                notas.append(atual)
                bloco_soma += valor
                continue

            # --- linha de imposto adicional da nota em construção ---
            if atual is not None:
                t = _tipo_do_imposto(toks)
                v = _dinheiro_da_linha(toks, 0)
                if t and len(v) >= 3:
                    atual['impostos'].append({'tipo': t, 'base': str(v[0]),
                                              'aliquota': str(v[1]), 'valor': str(v[2])})

    if problemas:
        raise ValueError(f'Relatório fiscal: {len(problemas)} linhas de nota com colunas ambíguas; '
                         f'importação bloqueada. Exemplo: {problemas[0]}')
    if not notas:
        raise ValueError('Relatório fiscal: nenhuma nota reconhecida')
    if total_geral is None:
        raise ValueError('Relatório fiscal: Total Geral impresso não encontrado; importação bloqueada')

    soma = sum((Decimal(n['valor']) for n in notas), Decimal('0'))
    if abs(soma - total_geral) > Decimal('0.01'):
        raise ValueError(f'Relatório fiscal: soma das notas {soma} não fecha com o Total Geral '
                         f'impresso {total_geral}; importação bloqueada')
    for soma_b, impresso, pno in blocos:
        if abs(soma_b - impresso) > Decimal('0.01'):
            raise ValueError(f'Relatório fiscal: bloco encerrado na página {pno} soma {soma_b} '
                             f'mas o total impresso é {impresso}; importação bloqueada')

    for n in notas:
        ret = sum((Decimal(i['valor']) for i in n['impostos'] if i['tipo'].upper() in RETENCOES),
                  Decimal('0'))
        n['retencoes'] = str(ret)
        n['valor_liquido'] = str(Decimal(n['valor']) - ret)
        n['zerada'] = Decimal(n['valor']) == 0

    return {'kind': 'fiscal', 'tipo': tipo, 'notas': notas, 'metadata': {
        'source': 'DOMINIO_ACOMPANHAMENTO_' + tipo.upper(),
        'cnpj': cnpj.group(1), 'company_detected': nome,
        'start': _iso(per.group(1)), 'end': _iso(per.group(2)),
        'count': len(notas), 'zeradas': sum(1 for n in notas if n['zerada']),
        'total_geral': str(total_geral), 'soma_notas': str(soma),
        'blocos_conferidos': len(blocos),
        'linhas_sobrepostas': len(sobrepostas),
        'warnings': ([f'{len(sobrepostas)} notas com nome longo impresso por cima das colunas foram lidas campo a campo '
                      f'e conferidas pelos totais impressos (ex.: {sobrepostas[0]}).'] if sobrepostas else []) + [
            'Data = data de entrada/saída lançada no sistema contábil; não é a data de emissão nem de pagamento.',
            'Relatório fiscal comprova a operação, não a liquidação. Vínculo com o financeiro é sugestão.',
        ],
        'requires_review': True,
    }}
