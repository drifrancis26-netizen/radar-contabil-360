"""v1.9.7 — leitor de layouts novos.

Um "layout" é uma receita curta (JSON) que diz como ler um extrato ou relatório financeiro em PDF/CSV:
qual linha é movimento (expressão regular com grupos nomeados), como vem o valor (sinal, D/C, colunas),
onde ficam saldo, conta, período, e o que ignorar. O MOTOR que aplica a receita é local e determinístico;
a IA (quando ligada) só ESCREVE a receita olhando as primeiras páginas, e a receita só é aceita se a leitura
do arquivo inteiro fechar: saldo anterior + cada movimento = saldo impresso (ou totais impressos).
Receitas aprovadas ficam na biblioteca (pasta de dados) e valem para os próximos meses sem IA.

Receita (campos):
  id, nome, tipo ('bank'|'finance'), banco, compe
  assinatura      lista de textos que precisam aparecer nas 2 primeiras páginas (maiúsculas não importam)
  linha           regex por linha de texto; grupos: data, descricao?, pessoa?, doc?, valor | credito+debito, saldo?
  formato_data    'dd/mm/aaaa' | 'dd/mm' (ano vem do período)
  valor           'sinal' (-1.234,56) | 'sufixo' (1.234,56-) | 'dc' (grupo dc = D/C) | 'colunas' (credito/debito)
  ignorar         regex de linhas a pular (saldos do dia, cabeçalhos, rodapés)
  descricao_extra 'nenhuma' | 'vizinhas_quando_vazia' (linha do valor sem histórico pega a linha de cima e a de baixo)
                  | 'abaixo' (linhas sem data continuam o histórico do movimento anterior)
  ordem           'crescente' | 'decrescente' (extratos que vêm do fim para o começo)
  saldo_inicial, saldo_final, periodo, conta, agencia, cnpj   regex com grupo nomeado (valor, ini/fim, conta…)
  total_creditos, total_debitos   regex (prova alternativa quando não há saldo por linha)
"""
from __future__ import annotations

from texto_pt import plur
import hashlib
import io
import json
import re
import secrets
from datetime import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request

router = APIRouter(prefix='/api/v19')

# ------------------------------------------------------------------ receitas embutidas

EMBUTIDAS = [{
    'id': 'btg-conta-corrente-pj', 'nome': 'BTG Pactual — Conta corrente PJ (PDF)', 'tipo': 'bank', 'banco': 'BTG PACTUAL', 'compe': '208',
    'assinatura': ['CONTA CORRENTE - PJ', 'DATA LANÇAMENTO', 'ENTRADAS / SAÍDAS'],
    'linha': r'^(?P<data>\d{2}/\d{2}/\d{4})\s+(?P<descricao>.*?)\s*(?P<valor>-?[\d.]+,\d{2})\s+(?P<saldo>-?[\d.]+,\d{2})$',
    'formato_data': 'dd/mm/aaaa', 'valor': 'sinal', 'ordem': 'decrescente',
    'ignorar': [r'^\d{2}/\d{2}/\d{4}\s+Saldo de (abertura|fechamento)\b', r'^Data lançamento', r'^Fale com', r'^Ligue para', r'^Atendimento 24',
                r'^Ouvidoria', r'^Das 9h', r'^©', r'^Conta corrente - PJ', r'^Razão social', r'^Período do extrato', r'^\d\d\. ', r'^Saldo ', r'^R\$ ',
                r'^Total de ', r'^(Outros|PIX|Fatura do cartão|Cobrança) .*%', r'^\d{2}/\d{2}/\d{4}:$'],
    'descricao_extra': 'vizinhas_quando_vazia',
    'saldo_inicial': r'\d{2}/\d{2}/\d{4} Saldo de abertura (?P<valor>-?[\d.]+,\d{2})',
    'saldo_final': r'\d{2}/\d{2}/\d{4} Saldo de fechamento (?P<valor>-?[\d.]+,\d{2})',
    'periodo': r'Período do extrato:\s*(?P<ini>\d{2}/\d{2}/\d{4})\s*-\s*(?P<fim>\d{2}/\d{2}/\d{4})',
    'conta': r'\n[^\n]*?\d{14}\s+208\s+(?P<agencia>\d+)\s+(?P<conta>\d{6,})\s*\n',
    'cnpj': r'\n[^\n]*?(?P<cnpj>\d{14})\s+208\s',
}]


def _pasta():
    from hub_api import STORE
    p = Path(STORE) / 'layouts'
    p.mkdir(parents=True, exist_ok=True)
    return p


def biblioteca():
    """Embutidas + aprovadas nesta máquina (as aprovadas vêm primeiro: o escritório pode corrigir uma embutida)."""
    salvas = []
    try:
        for f in sorted(_pasta().glob('*.json')):
            try:
                r = json.loads(f.read_text(encoding='utf-8'))
                if r.get('id') and (r.get('linha') or r.get('colunas') or r.get('csv_colunas') or (r.get('modo') == 'mapa' and r.get('mapa'))):
                    salvas.append({**r, 'origem': r.get('origem', 'aprovada')})
            except Exception:
                continue
    except Exception:
        pass
    ids = {r['id'] for r in salvas}
    return salvas + [{**r, 'origem': 'embutida'} for r in EMBUTIDAS if r['id'] not in ids]


def achar(texto_inicio):
    """Receita cuja assinatura aparece no começo do arquivo (texto das 2 primeiras páginas)."""
    t = texto_inicio.upper()
    for r in biblioteca():
        if r.get('modo') == 'mapa':        # v2.0.2: modelos ensinados são achados pelo cabeçalho inteiro (ensinar_v202)
            continue
        ass = [a.upper() for a in r.get('assinatura') or [] if a]
        if ass and all(a in t for a in ass):
            return r
    return None


# ------------------------------------------------------------------ motor

_MESES = {'JAN': 1, 'FEV': 2, 'MAR': 3, 'ABR': 4, 'MAI': 5, 'JUN': 6, 'JUL': 7, 'AGO': 8, 'SET': 9, 'OUT': 10, 'NOV': 11, 'DEZ': 12,
          'FEB': 2, 'APR': 4, 'MAY': 5, 'AUG': 8, 'SEP': 9, 'OCT': 10, 'DEC': 12}


def _dec(s):
    """'1.234,56' '-1.234,56' '1.234,56-' '(1.234,56)' 'R$ 1.234,56' '1.234,56 D' '1234,56' '1234.56' → Decimal com sinal."""
    s = str(s or '').strip().upper().replace('R$', '').replace(' ', ' ').strip()
    neg = False
    m = re.match(r'^(.*?)\s*([CD])$', s)
    if m and re.search(r'\d', m.group(1)):
        s, neg = m.group(1).strip(), m.group(2) == 'D'
    s = s.replace(' ', '')
    if s.startswith('(') and s.endswith(')'):
        neg, s = True, s[1:-1]
    if s.endswith('-'):
        neg, s = True, s[:-1]
    if s.startswith('-'):
        neg, s = True, s[1:]
    s = s.strip('+()')
    if ',' in s:
        s = s.replace('.', '').replace(',', '.')
    elif s.count('.') > 1:
        s = s.replace('.', '')
    try:
        d = Decimal(s)
    except InvalidOperation:
        raise ValueError(f'valor ilegível: {s!r}')
    return -d if neg else d


def _br(d):
    return f'{d:.2f}'.replace('.', ',')


def _ano(receita, texto):
    if receita.get('ano'):
        return str(receita['ano'])
    for k in ('ano_regex', 'periodo'):
        if receita.get(k):
            m = re.search(receita[k], texto)
            if m:
                g = m.groupdict()
                if g.get('ano'):
                    return g['ano'] if len(g['ano']) == 4 else '20' + g['ano']
                if g.get('fim'):
                    return re.findall(r'\d{4}|\d{2}$', g['fim'])[-1] if re.search(r'\d{4}', g['fim']) else '20' + g['fim'][-2:]
    return None


def _data(txt, fmt, ano):
    t = re.sub(r'\s+', ' ', str(txt or '').strip())
    if not t:
        return None
    fmt = fmt or 'dd/mm/aaaa'
    try:
        if fmt in ('dd/mm/aaaa', 'dd-mm-aaaa', 'dd.mm.aaaa'):
            d, m, a = re.split(r'[/.-]', t)[:3]; return f'{int(a):04d}-{int(m):02d}-{int(d):02d}'
        if fmt == 'dd/mm/aa':
            d, m, a = re.split(r'[/.-]', t)[:3]; return f'{2000 + int(a):04d}-{int(m):02d}-{int(d):02d}'
        if fmt == 'aaaa-mm-dd':
            a, m, d = re.split(r'[/.-]', t[:10]); return f'{int(a):04d}-{int(m):02d}-{int(d):02d}'
        if fmt == 'dd/mm':
            d, m = re.split(r'[/.-]', t)[:2]
            if not ano:
                raise ValueError('sem ano')
            return f'{int(ano):04d}-{int(m):02d}-{int(d):02d}'
        if fmt in ('dd mmm', 'dd/mmm', 'dd-mmm', 'dd mmm aaaa', 'dd/mmm/aaaa', 'dd-mmm-aaaa'):
            p = re.split(r'[\s/.-]+', t)
            d, mm = int(p[0]), _MESES[p[1][:3].upper()]
            a = int(p[2]) if len(p) > 2 else (int(ano) if ano else None)
            if a is None:
                raise ValueError('sem ano')
            a = a + 2000 if a < 100 else a
            return f'{a:04d}-{mm:02d}-{d:02d}'
    except ValueError as e:
        if str(e) == 'sem ano':
            raise ValueError('Layout com data sem ano: informe "ano", "ano_regex" ou "periodo" na receita')
        return None
    except (KeyError, IndexError):
        return None
    raise ValueError(f'Formato de data desconhecido na receita: {fmt}')


def _texto_csv(raw):
    try:
        return raw.decode('utf-8-sig')
    except UnicodeError:
        return raw.decode('cp1252')


def _linhas_pdf(raw):
    import pdfplumber
    with pdfplumber.open(io.BytesIO(raw)) as pdf:
        paginas = [(p.extract_text() or '') for p in pdf.pages]
    return paginas


def _linhas_texto(raw, nome):
    if raw.lstrip().startswith(b'%PDF-'):
        return _linhas_pdf(raw)
    return [_texto_csv(raw)]


def _norm_rot(s):
    import unicodedata
    s = unicodedata.normalize('NFKD', str(s or '')).encode('ascii', 'ignore').decode().upper()
    return re.sub(r'\s+', ' ', s).strip()


_NUM = re.compile(r'^\(?-?(?:R\$)?\s?\d[\d.]*,\d{2}\)?-?(?:\s?[CD])?$')


def _itens_colunas(receita, raw):
    """Modo "colunas" (PDF): as colunas vêm do cabeçalho impresso (ex.: Data | Histórico | Crédito | Débito | Saldo).
    Texto vai para a coluna em cuja faixa está; número vai para a coluna numérica cuja borda direita está mais perto
    (extratos alinham valores à direita) — assim Crédito vazio e Débito preenchido não se confundem."""
    import pdfplumber
    cols = receita['colunas']                    # campo -> rótulo do cabeçalho
    numericos = {'valor', 'credito', 'debito', 'saldo'}
    itens = []
    with pdfplumber.open(io.BytesIO(raw)) as pdf:
        geo = None
        for pg_no, page in enumerate(pdf.pages, 1):
            linhas = []
            for w in sorted(page.extract_words(x_tolerance=1.5, y_tolerance=2, keep_blank_chars=False), key=lambda a: (round(a['top']), a['x0'])):
                if linhas and abs(linhas[-1]['top'] - w['top']) <= 2.5:
                    linhas[-1]['w'].append(w)
                else:
                    linhas.append({'top': w['top'], 'w': [w]})
            for ln in linhas:
                ln['w'].sort(key=lambda a: a['x0'])
                ln['t'] = ' '.join(a['text'] for a in ln['w'])
            # o cabeçalho pode se repetir no meio da página (ex.: "Últimos Lançamentos" + novo quadro); cada linha usa o
            # último cabeçalho visto, desta página ou da anterior — linhas antes dele não são descartadas
            for ln in linhas:
                if all(_norm_rot(r) in _norm_rot(ln['t']) for r in cols.values()):
                    g = {}
                    for campo, rot in cols.items():
                        alvo = _norm_rot(rot).split(); ws = ln['w']
                        for j in range(len(ws) - len(alvo) + 1):
                            if [_norm_rot(x['text']) for x in ws[j:j + len(alvo)]] == alvo:
                                g[campo] = (ws[j]['x0'], ws[j + len(alvo) - 1]['x1']); break
                    if len(g) == len(cols):
                        geo = g
                        continue
                if not geo:
                    continue
                g = geo
                centros = sorted(((c, (a + b) / 2) for c, (a, b) in g.items()), key=lambda kv: kv[1])
                # fronteira entre colunas: texto é alinhado à esquerda do rótulo, então a coluna de texto começa
                # 3pt antes do seu rótulo; antes de coluna numérica (alinhada à direita) usa-se o ponto médio
                def _fronteira(k):
                    c_dir = centros[k + 1][0]
                    if c_dir in numericos:
                        return (centros[k][1] + centros[k + 1][1]) / 2
                    return max(g[c_dir][0] - 3, centros[k][1])
                cortes = [_fronteira(k) for k in range(len(centros) - 1)]
                limites = [(c, cortes[k - 1] if k else -1e9, cortes[k] if k < len(cortes) else 1e9)
                           for k, (c, x) in enumerate(centros)]
                campos = {c: [] for c in cols}
                for w in ln['w']:
                    if _NUM.match(w['text']) and any(c in numericos for c in cols):
                        cand = [(abs(w['x1'] - g[c][1]), c) for c in cols if c in numericos]
                        dist, c = min(cand)
                        if dist <= 30:
                            campos[c].append(w['text']); continue
                    xc = (w['x0'] + w['x1']) / 2
                    c = next((c for c, e, d in limites if e <= xc < d), None)
                    if c in numericos:          # texto que transborda para a faixa numérica: é da coluna de texto à esquerda
                        esq = [cc for cc, e, d in limites if cc not in numericos and e <= xc]
                        c = esq[-1] if esq else ('descricao' if 'descricao' in cols else c)
                    if c:
                        campos[c].append(w['text'])
                d = {c: ' '.join(v).strip() for c, v in campos.items()}
                itens.append((d, pg_no, ln['t']))
    return itens


def _itens_csv(receita, raw):
    import csv
    texto = _texto_csv(raw)
    amostra = '\n'.join(texto.splitlines()[:30])
    try:
        dial = csv.Sniffer().sniff(amostra, delimiters=';,\t|')
        sep = dial.delimiter
    except csv.Error:
        sep = ';' if amostra.count(';') >= amostra.count(',') else ','
    linhas = list(csv.reader(io.StringIO(texto), delimiter=sep, quotechar='"'))
    mapa = receita['csv_colunas']
    cab_i, idx = None, {}
    for i, l in enumerate(linhas[:50]):
        norm = [_norm_rot(x) for x in l]
        if all(_norm_rot(r) in norm for r in mapa.values()):
            cab_i = i; idx = {c: norm.index(_norm_rot(r)) for c, r in mapa.items()}; break
    if cab_i is None:
        raise ValueError('Cabeçalho das colunas do CSV não encontrado: ' + ', '.join(mapa.values()))
    ign = {c: _norm_rot(v) for c, v in (receita.get('ignorar_csv') or {}).items()}
    tot = {c: _norm_rot(v) for c, v in (receita.get('total_csv') or {}).items()}
    itens = []
    for n, l in enumerate(linhas[cab_i + 1:], cab_i + 2):
        if not any(x.strip() for x in l):
            continue
        d = {c: (l[k].strip() if k < len(l) else '') for c, k in idx.items()}
        if tot and all(v and v in _norm_rot(d.get(c, '')) for c, v in tot.items()):
            receita.setdefault('_totais_csv', []).append(d); continue
        if any(ign_v and ign_v in _norm_rot(d.get(c, '')) for c, ign_v in ign.items()):
            continue
        itens.append((d, 1, ';'.join(l)))
    return itens


def aplicar(receita, raw, nome='arquivo'):
    """Lê o arquivo com a receita. Devolve o mesmo formato dos leitores nativos ({'kind','rows','metadata'}).
    Modos: 'linha' (regex por linha do texto, padrão), 'colunas' (PDF por posição das colunas do cabeçalho), 'csv'."""
    if receita.get('modo') == 'mapa':
        from ensinar_v202 import aplicar_modelo
        return aplicar_modelo(receita, raw, nome)
    modo_leitura = receita.get('modo') or ('csv' if receita.get('csv_colunas') else 'colunas' if receita.get('colunas') else 'linha')
    if modo_leitura == 'csv':
        texto = _texto_csv(raw); paginas = [texto]
    else:
        if not raw.lstrip().startswith(b'%PDF-'):
            raise ValueError('Este layout é de PDF e o arquivo não é PDF')
        paginas = _linhas_pdf(raw); texto = '\n'.join(paginas)
        if len(texto.strip()) < 30:
            raise ValueError('O PDF não tem texto (parece digitalizado/imagem): não dá para ler sem OCR')
    ign = [re.compile(x, re.I) for x in receita.get('ignorar') or []]
    ano = _ano(receita, texto)
    fmt = receita.get('formato_data', 'dd/mm/aaaa')
    modo = receita.get('valor', 'sinal')
    itens = []                       # ('mov', campos, pagina, linha) | ('solta', texto, pagina, linha)
    suspeitas = []                   # linhas puladas por "ignorar" que têm data e valor de movimento
    if modo_leitura == 'linha':
        rx = re.compile(receita['linha'])
        rx2 = re.compile(receita['linha_sem_data']) if receita.get('linha_sem_data') else None
        fim_rx = re.compile(receita['fim'], re.I) if receita.get('fim') else None
        acabou = False
        for pg, conteudo in enumerate(paginas, 1):
            for ln in conteudo.splitlines():
                ln = ln.strip()
                if fim_rx and fim_rx.search(ln):
                    acabou = True
                if acabou:
                    break
                if not ln:
                    continue
                if any(r.search(ln) for r in ign):
                    mi = rx.match(ln)
                    if mi and mi.groupdict().get('data') and (mi.groupdict().get('valor') or mi.groupdict().get('credito') or mi.groupdict().get('debito')):
                        suspeitas.append((pg, ln))
                    continue
                m = rx.match(ln)
                if m:
                    itens.append(('mov', m.groupdict(), pg, ln)); continue
                m = rx2.match(ln) if rx2 else None
                if m:
                    itens.append(('mov', {**m.groupdict(), 'data': None}, pg, ln)); continue
                itens.append(('solta', ln, pg, ln))
    else:
        brutos = _itens_colunas(receita, raw) if modo_leitura == 'colunas' else _itens_csv(receita, raw)
        fim_rx = re.compile(receita['fim'], re.I) if receita.get('fim') else None
        for d, pg, ln in brutos:
            if fim_rx and fim_rx.search(ln):
                break
            tem_valor = any(d.get(c) for c in ('valor', 'credito', 'debito'))
            if any(r.search(ln) for r in ign):
                if tem_valor and d.get('data'):
                    suspeitas.append((pg, ln))
                continue
            if tem_valor:
                itens.append(('mov', {**d, 'data': d.get('data') or None}, pg, ln))
            elif d.get('descricao') or d.get('pessoa'):
                itens.append(('solta', ' '.join(x for x in (d.get('descricao'), d.get('pessoa')) if x), pg, ln))
    extra = receita.get('descricao_extra', 'nenhuma')
    movs, data_atual = [], None
    for i, it in enumerate(itens):
        if it[0] != 'mov':
            continue
        g = dict(it[1]); partes = []
        if extra == 'vizinhas_quando_vazia' and not (g.get('descricao') or '').strip():
            if i > 0 and itens[i - 1][0] == 'solta':
                partes.append(itens[i - 1][1]); itens[i - 1] = ('usada', '', 0, '')
            if i + 1 < len(itens) and itens[i + 1][0] == 'solta':
                partes.append(itens[i + 1][1]); itens[i + 1] = ('usada', '', 0, '')
        elif extra == 'abaixo':
            j = i + 1
            while j < len(itens) and itens[j][0] == 'solta':
                partes.append(itens[j][1]); itens[j] = ('usada', '', 0, ''); j += 1
        elif extra == 'acima':
            j = i - 1; acima = []
            while j >= 0 and itens[j][0] == 'solta':
                acima.insert(0, itens[j][1]); itens[j] = ('usada', '', 0, ''); j -= 1
            partes = acima
        if g.get('data'):
            dt = _data(g['data'], fmt, ano)
            if not dt:
                raise ValueError(f'Data ilegível na página {it[2]}: "{it[3][:70]}"')
            data_atual = dt
        elif receita.get('ordem') == 'decrescente':
            raise ValueError(f'Linha sem data num extrato em ordem decrescente (página {it[2]}): "{it[3][:60]}"')
        if not data_atual:
            raise ValueError(f'Movimento antes da primeira data (página {it[2]}): "{it[3][:60]}"')
        desc = ' '.join(x for x in [(g.get('descricao') or '').strip()] + partes if x).strip()
        movs.append({'g': g, 'data': data_atual, 'desc': desc, 'pg': it[2], 'linha': it[3], 'partes': partes})
    if receita.get('ordem') == 'decrescente':
        movs.reverse()
    rows, falhas = [], []
    si = re.search(receita['saldo_inicial'], texto) if receita.get('saldo_inicial') else None
    corrente = _dec(si.group('valor')) if si else None
    abertura = corrente
    saldo_no_dia = {}
    sinal_fixo = receita.get('sinal_fixo')
    tol_cent = bool(receita.get('arredondamento_centavo'))
    arred = []
    for k, m in enumerate(movs):
        g = m['g']
        if g.get('credito') or g.get('debito'):
            c = abs(_dec(g['credito'])) if g.get('credito') else Decimal(0)
            dbt = abs(_dec(g['debito'])) if g.get('debito') else Decimal(0)
            valor = c - dbt
        else:
            valor = _dec(g.get('valor'))
            if modo == 'dc' and g.get('dc'):
                valor = abs(valor) * (-1 if str(g['dc']).strip().upper().startswith('D') else 1)
        if sinal_fixo in ('+', '-'):
            valor = abs(valor) * (-1 if sinal_fixo == '-' else 1)
        if valor == 0:
            continue
        if g.get('saldo'):
            saldo = _dec(g['saldo'])
            if corrente is None:
                corrente = saldo - valor; abertura = corrente
            dif = saldo - (corrente + valor)
            if dif and tol_cent and abs(dif) <= Decimal('0.01'):
                # ERP que guarda o valor com mais de 2 casas (ex.: Gerente MAX): o saldo anda 1 centavo diferente do
                # valor impresso. Nada é ajustado; a linha é marcada e somada no aviso.
                arred.append((m, dif))
            elif dif:
                falhas.append(f'{m["data"]} "{m["desc"][:40]}": {_br(corrente)} + {_br(valor)} ≠ {_br(saldo)} (pág. {m["pg"]})')
            corrente = saldo
        else:
            corrente = (corrente + valor) if corrente is not None else None
        if corrente is not None:
            saldo_no_dia[m['data']] = corrente
        nome_p = (g.get('pessoa') or '').strip()
        # favorecido: coluna/grupo "pessoa"; senão, só quando a linha do valor não tem histórico e ele veio das vizinhas
        fav = nome_p or (m['partes'][0] if m['partes'] and not (g.get('descricao') or '').strip() else '')
        fav = re.sub(r'^(?:Pix (?:recebido de|enviado para)|TED (?:recebida de|enviada para)|TRANSF ENTRE CONTAS -)\s*', '', fav, flags=re.I).strip()
        fp = hashlib.sha256(f'{m["data"]}|{m["desc"]}|{valor}|{k}'.encode()).hexdigest()[:20]
        rows.append({'data': m['data'], 'descricao': m['desc'] or nome_p or 'Sem histórico', 'favorecido': fav, 'pessoa': nome_p or fav,
                     'documento': (g.get('doc') or '').strip(), 'valor': _br(valor), 'referencia': f'{receita["id"]}:{fp}',
                     'natureza': 'C' if valor > 0 else 'D', 'banco': receita.get('banco', ''), 'estorno': 'SIM' if 'ESTORNO' in m['desc'].upper() else 'NAO',
                     'pagina': m['pg']})
        if arred and arred[-1][0] is m:
            rows[-1]['diferenca_saldo'] = _br(arred[-1][1])
    if not rows:
        raise ValueError('Nenhum movimento reconhecido com este layout')
    prova, avisos = 'sem_prova', []
    if any(m['g'].get('saldo') for m in movs):
        if falhas:
            raise ValueError(f'O saldo não fecha linha a linha em {plur(len(falhas), "ponto", "pontos")} ({falhas[0]}); leitura bloqueada')
        prova = 'saldo_por_linha'
        avisos.append('Saldo conferido linha a linha: saldo anterior + cada movimento = saldo impresso.')
        if arred:
            avisos.append(f'{plur(len(arred), "lançamento", "lançamentos")} com valor impresso 1 centavo diferente do quanto o saldo andou '
                          f'(soma {_br(sum((d for _, d in arred), Decimal(0)))}); valores mantidos como impressos — revise.')
    if receita.get('saldo_dia'):
        if abertura is None:
            raise ValueError('Para conferir pelo "saldo do dia" o layout precisa do saldo inicial')
        pontos = 0
        for md in re.finditer(receita['saldo_dia'], texto):
            gd = md.groupdict()
            dt = _data(gd.get('data'), receita.get('formato_data_saldo', fmt), ano) if gd.get('data') else None
            if dt is None or dt not in saldo_no_dia:
                continue
            if _dec(gd['valor']) != saldo_no_dia[dt]:
                raise ValueError(f'Saldo do dia {dt} impresso {gd["valor"]} difere do calculado {_br(saldo_no_dia[dt])}; leitura bloqueada')
            pontos += 1
        if pontos:
            prova = 'saldo_por_linha' if prova == 'saldo_por_linha' else 'saldo_do_dia'
            avisos.append(f'Saldo conferido em {plur(pontos, "fechamento", "fechamentos")} de dia impressos no extrato.')
    sf = re.search(receita['saldo_final'], texto) if receita.get('saldo_final') else None
    if sf and corrente is not None:
        if _dec(sf.group('valor')) != corrente:
            raise ValueError(f'Saldo final impresso {sf.group("valor")} difere do calculado {_br(corrente)}; leitura bloqueada')
        if prova == 'sem_prova':
            prova = 'saldo_final'
        avisos.append('Saldo final impresso confere com o saldo inicial + movimentos.')
    for t in receita.pop('_totais_csv', []):      # linha de total do CSV (colunas crédito/débito ou valor)
        c = sum((_dec(r['valor']) for r in rows if _dec(r['valor']) > 0), Decimal(0))
        dd = sum((-_dec(r['valor']) for r in rows if _dec(r['valor']) < 0), Decimal(0))
        tcr = abs(_dec(t['credito'])) if t.get('credito') else None
        tdb = abs(_dec(t['debito'])) if t.get('debito') else None
        if (tcr is not None and tcr != c) or (tdb is not None and tdb != dd):
            raise ValueError(f'Linha de total do arquivo (créditos {t.get("credito") or "—"}, débitos {t.get("debito") or "—"}) difere do lido; leitura bloqueada')
        if tcr is not None or tdb is not None:
            prova = prova if prova != 'sem_prova' else 'totais'
            avisos.append('Linha de total do arquivo confere com os movimentos lidos.')
    tc = re.search(receita['total_creditos'], texto) if receita.get('total_creditos') else None
    td = re.search(receita['total_debitos'], texto) if receita.get('total_debitos') else None
    if tc or td:
        c = sum((_dec(r['valor']) for r in rows if _dec(r['valor']) > 0), Decimal(0))
        dd = sum((-_dec(r['valor']) for r in rows if _dec(r['valor']) < 0), Decimal(0))
        if (tc and abs(_dec(tc.group('valor'))) != c) or (td and abs(_dec(td.group('valor'))) != dd):
            raise ValueError(f'Totais impressos (créditos {tc.group("valor") if tc else "—"}, débitos {td.group("valor") if td else "—"}) '
                             f'diferem do lido (créditos {_br(c)}, débitos {_br(dd)}); leitura bloqueada')
        if prova == 'sem_prova':
            prova = 'totais'
        avisos.append('Totais de entradas e saídas conferem com os impressos.')
    if suspeitas:
        avisos.append(f'{plur(len(suspeitas), "linha", "linhas")} com data e valor foram puladas pela regra "ignorar" — confira se não são lançamentos: '
                      + '; '.join(f'pág. {pg}: "{ln[:60]}"' for pg, ln in suspeitas[:3]))
    if prova == 'sem_prova':
        avisos.append('ATENÇÃO: este layout não tem saldo nem totais para conferir a leitura. Confira os movimentos com o original antes de usar.')
    def pega(campo, grupo):
        if not receita.get(campo):
            return ''
        mm = re.search(receita[campo], texto)
        return (mm.groupdict().get(grupo) or '') if mm else ''
    conta = pega('conta', 'conta')
    ag = pega('conta', 'agencia') or pega('agencia', 'agencia')
    cnpj = re.sub(r'\D', '', pega('cnpj', 'cnpj'))
    datas = sorted(r['data'] for r in rows)
    per = re.search(receita['periodo'], texto) if receita.get('periodo') else None
    pini = _data(per.group('ini'), 'dd/mm/aaaa', ano) if per else None
    pfim = _data(per.group('fim'), 'dd/mm/aaaa', ano) if per else None
    if pini and pfim and (datas[0] < pini or datas[-1] > pfim):
        raise ValueError(f'Movimentos fora do período impresso ({datas[0]} a {datas[-1]} × {pini} a {pfim}): data lida errado; leitura bloqueada')
    if not per:
        hoje = datetime.now().date().isoformat()
        if datas[-1] > hoje or datas[0] < str(int(hoje[:4]) - 3) + hoje[4:]:
            raise ValueError(f'Datas fora do esperado ({datas[0]} a {datas[-1]}): confira o formato/ano da data na receita')
        avisos.append('O arquivo não traz o período impresso: confira se o ano das datas está certo na prévia.')
    meta = {'bank': receita.get('banco', ''), 'compe': receita.get('compe', ''), 'branch': ag, 'account': conta,
            'cnpj': (f'{cnpj[:2]}.{cnpj[2:5]}.{cnpj[5:8]}/{cnpj[8:12]}-{cnpj[12:]}' if len(cnpj) == 14 else cnpj), 'company_detected': '',
            'start': pini or datas[0], 'end': pfim or datas[-1],
            'count': len(rows), 'saldo_anterior': {'data': pini or datas[0], 'valor': _br(abertura)} if abertura is not None else None,
            'saldo_final': {'data': pfim or datas[-1], 'valor': _br(corrente)} if corrente is not None else None,
            'netMovement': _br(sum((_dec(r['valor']) for r in rows), Decimal(0))), 'adapter': 'layout:' + receita['id'],
            'layout': {'id': receita['id'], 'nome': receita.get('nome'), 'origem': receita.get('origem', '')}, 'prova': prova,
            'warnings': [f'Lido pelo layout "{receita.get("nome")}".'] + avisos}
    if receita.get('tipo') == 'finance':
        meta['source'] = 'LAYOUT'
    return {'kind': receita.get('tipo', 'bank'), 'rows': rows, 'metadata': meta}


# ------------------------------------------------------------------ IA propõe a receita

SISTEMA = ('Você escreve "receitas" de leitura de extratos bancários e relatórios financeiros brasileiros para um motor local. '
           'O motor aplica a receita no arquivo inteiro e só aceita a leitura se o saldo fechar (linha a linha, por dia ou por '
           'totais). Devolva SOMENTE um JSON. Campos comuns: id (minúsculas-com-hífen), nome, tipo ("bank" ou "finance"), banco, '
           'compe, assinatura (2 a 4 textos fixos do cabeçalho, sem dados do cliente), formato_data ("dd/mm/aaaa", "dd/mm/aa", '
           '"aaaa-mm-dd", "dd/mm" ou "dd mmm"), ano (quando a data não tem ano) ou ano_regex (grupo ano), ordem ("crescente" ou '
           '"decrescente"), ignorar (regex de linhas a pular: saldos, cabeçalhos, rodapés — sempre específicas, ancoradas e com o '
           'número, ex. "^Total\\s+-?[\\d.]+,\\d{2}"; nunca uma palavra solta que possa estar num histórico), fim (regex da '
           'linha onde a leitura acaba, ex. "Últimos Lançamentos"), descricao_extra ("nenhuma", "vizinhas_quando_vazia", "abaixo" '
           'ou "acima"), sinal_fixo ("-" para relatório só de pagamentos, "+" só de recebimentos), arredondamento_centavo (true '
           'apenas para ERP cujo saldo anda 1 centavo diferente do valor impresso), e quando existirem: saldo_inicial, saldo_final '
           '(regex com grupo valor), saldo_dia (grupos data e valor, para saldo impresso só no fim do dia), periodo (grupos ini e '
           'fim), conta (grupos conta e agencia), cnpj, total_creditos/total_debitos (grupo valor). '
           'Escolha UM modo: (1) modo "colunas" para PDF em colunas: colunas = {campo: rótulo exato do cabeçalho}, campos data, '
           'descricao, pessoa, doc, forma, valor ou credito+debito, saldo; (2) modo "linha": linha = regex com grupos nomeados '
           'data, descricao, valor (ou credito/debito, dc), saldo, pessoa, doc; linha_sem_data para movimentos sem data (herda a '
           'do anterior); valor = "sinal", "sufixo" (1.234,56-) ou "dc" (grupo dc); (3) modo "csv": csv_colunas = {campo: nome da '
           'coluna}, ignorar_csv, total_csv ({coluna: texto da linha de total}). Valores podem vir com R$, parênteses, C/D ou "-" '
           'no fim. Linhas de saldo NÃO são movimento. Não use dados do cliente (nomes, CNPJ, contas) na assinatura nem nos regex.')


def _amostra(raw, nome):
    paginas = _linhas_texto(raw, nome)
    t = '\n'.join(paginas[:2])
    return t[:9000], '\n'.join(paginas)[:400]


def propor(db, cid, raw, nome, tipo_desejado=None):
    """IA escreve a receita; o motor aplica no arquivo inteiro; se não fechar, a IA corrige uma vez."""
    import ia_nucleo as IA
    amostra, _ = _amostra(raw, nome)
    pedido = ('Tipo esperado: ' + ({'bank': 'extrato bancário', 'finance': 'relatório financeiro'}.get(tipo_desejado) or 'descubra') +
              '.\n\nTexto das primeiras páginas:\n' + amostra)
    erro, receita, lido = None, None, None
    for tentativa in range(3):
        msg = pedido if not erro else (pedido + f'\n\nA receita anterior falhou ao ler o arquivo inteiro: {erro}\nReceita anterior:\n'
                                        + json.dumps(receita, ensure_ascii=False) + '\nCorrija e devolva a receita completa.')
        txt = IA.perguntar(db, cid, 'leitor_layout', SISTEMA, msg, max_tokens=3000)
        try:
            receita = IA.json_da_resposta(txt)
        except IA.IAIndisponivel:
            erro = 'a resposta não veio em JSON'; receita = None; continue
        if not isinstance(receita, dict) or not (receita.get('linha') or receita.get('colunas') or receita.get('csv_colunas')):
            erro = 'a resposta não trouxe "linha", "colunas" nem "csv_colunas"'; continue
        try:
            receita = _limpar_receita(receita)
            lido = aplicar(receita, raw, nome)
            return receita, lido, None
        except (ValueError, re.error, KeyError, IndexError) as e:
            erro = str(e)
    return receita, None, erro


def _limpar_receita(r):
    ok = {'id', 'nome', 'tipo', 'banco', 'compe', 'assinatura', 'modo', 'linha', 'linha_sem_data', 'colunas', 'csv_colunas', 'ignorar_csv',
          'total_csv', 'fim', 'arredondamento_centavo', 'formato_data', 'formato_data_saldo', 'ano', 'ano_regex', 'valor', 'sinal_fixo', 'ordem', 'ignorar', 'descricao_extra',
          'saldo_inicial', 'saldo_final', 'saldo_dia', 'periodo', 'conta', 'cnpj', 'agencia', 'total_creditos', 'total_debitos'}
    r = {k: v for k, v in r.items() if k in ok}
    r['id'] = re.sub(r'[^a-z0-9-]', '-', str(r.get('id') or 'layout').lower())[:50].strip('-') or 'layout'
    r['tipo'] = 'finance' if r.get('tipo') == 'finance' else 'bank'
    r['assinatura'] = [str(a)[:80] for a in (r.get('assinatura') or [])[:4] if str(a).strip()]
    r['ignorar'] = [str(a)[:200] for a in (r.get('ignorar') or [])[:40]]
    for k in ('linha', 'linha_sem_data', 'fim', 'saldo_inicial', 'saldo_final', 'saldo_dia', 'ano_regex', 'periodo', 'conta', 'cnpj', 'agencia', 'total_creditos', 'total_debitos'):
        if r.get(k):
            re.compile(r[k])          # regex inválida: erro claro
    return r


def salvar(receita):
    r = _limpar_receita(receita)
    if not r['assinatura']:
        raise ValueError('O layout precisa de assinatura (textos fixos do cabeçalho)')
    r['origem'] = 'aprovada'
    r['salvo_em'] = datetime.now().isoformat(timespec='seconds')
    (_pasta() / f'{r["id"]}.json').write_text(json.dumps(r, ensure_ascii=False, indent=1), encoding='utf-8')
    return r


# ------------------------------------------------------------------ rotas

def _resumo(lido):
    m = lido['metadata']
    return {'tipo': lido['kind'], 'movimentos': len(lido['rows']), 'inicio': m.get('start'), 'fim': m.get('end'),
            'conta': m.get('account'), 'agencia': m.get('branch'), 'banco': m.get('bank'), 'prova': m.get('prova'),
            'saldo_inicial': (lambda x: x.get('valor') if isinstance(x, dict) else x)(m.get('saldo_anterior')), 'saldo_final': (lambda x: x.get('valor') if isinstance(x, dict) else x)(m.get('saldo_final')),
            'avisos': m.get('warnings', []), 'amostra': lido['rows'][:12]}


@router.get('/layouts')
def layouts(req: Request):
    from hub_api import _local
    _local(req, False)
    return {'layouts': [{'id': r['id'], 'nome': r.get('nome'), 'tipo': r.get('tipo'), 'origem': r.get('origem'), 'salvo_em': r.get('salvo_em')}
                        for r in biblioteca()]}


@router.post('/company/{company_id}/agentes/layout/propor')
async def layout_propor(company_id: str, req: Request):
    from hub_api import _db, _local
    from hub_setup import only, company_record, make_tables
    import ia_nucleo as IA
    from starlette.concurrency import run_in_threadpool
    _local(req); cid = only(company_id)
    form = await req.form(max_files=1, max_fields=3)
    try:
        up = form.get('file')
        if not up:
            raise HTTPException(422, 'Selecione o arquivo')
        raw = await up.read(30 * 1024 * 1024 + 1); nome = up.filename
        tipo = str(form.get('tipo') or '') or None
    finally:
        await form.close()
    if len(raw) > 30 * 1024 * 1024:
        raise HTTPException(413, 'Arquivo acima de 30 MB')
    with _db() as db:
        make_tables(db); company_record(db, cid)
        ok, motivo = IA.disponivel(db, cid)
    if not ok:
        raise HTTPException(409, motivo)

    def trabalho():                       # SQLite: a conexão precisa nascer na mesma thread que a usa
        with _db() as db2:
            return propor(db2, cid, raw, nome, tipo)
    try:
        receita, lido, erro = await run_in_threadpool(trabalho)
    except IA.IAIndisponivel as e:
        raise HTTPException(502, str(e))
    if not lido:
        return {'ok': False, 'receita': receita, 'erro': erro or 'Não consegui montar um layout que feche com o saldo.'}
    return {'ok': True, 'receita': receita, 'leitura': _resumo(lido)}


@router.post('/company/{company_id}/agentes/layout/testar')
async def layout_testar(company_id: str, req: Request):
    """Aplica uma receita (editada pelo operador ou vinda da IA) a um arquivo, sem gravar nada."""
    from hub_api import _local
    from hub_setup import only
    _local(req); only(company_id)
    form = await req.form(max_files=1, max_fields=3)
    if not hasattr(form.get('file'), 'read'):              # v3.0.155: sem arquivo era erro 500
        raise HTTPException(422, 'Envie o arquivo de exemplo para testar o layout.')
    try:
        up = form.get('file'); raw = await up.read(30 * 1024 * 1024 + 1); nome = up.filename
        receita = json.loads(str(form.get('receita') or '{}'))
    finally:
        await form.close()
    try:
        r = _limpar_receita(receita)
        return {'ok': True, 'receita': r, 'leitura': _resumo(aplicar(r, raw, nome))}
    except (ValueError, re.error, KeyError, IndexError) as e:
        return {'ok': False, 'erro': str(e)}


@router.post('/agentes/layout/salvar')
async def layout_salvar(req: Request):
    from hub_api import _local
    _local(req)
    obj = await req.json()
    try:
        r = salvar(obj.get('receita') or {})
    except (ValueError, re.error) as e:
        raise HTTPException(422, str(e))
    return {'salvo': True, 'id': r['id'], 'nome': r.get('nome')}


@router.delete('/agentes/layout/{layout_id}')
def layout_apagar(layout_id: str, req: Request):
    from hub_api import _local
    _local(req)
    f = _pasta() / f'{re.sub(r"[^a-z0-9-]", "", layout_id)}.json'
    if not f.exists():
        raise HTTPException(404, 'Layout aprovado não encontrado (os embutidos não podem ser apagados)')
    f.unlink()
    return {'apagado': True}
