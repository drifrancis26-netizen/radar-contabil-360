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
                if r.get('id') and r.get('linha'):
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
        ass = [a.upper() for a in r.get('assinatura') or [] if a]
        if ass and all(a in t for a in ass):
            return r
    return None


# ------------------------------------------------------------------ motor

def _dec(s):
    s = str(s or '').strip().replace('R$', '').replace(' ', '')
    neg = s.endswith('-') or s.startswith('-') or (s.startswith('(') and s.endswith(')'))
    s = s.strip('-()+')
    if ',' in s:
        s = s.replace('.', '').replace(',', '.')
    try:
        d = Decimal(s)
    except InvalidOperation:
        raise ValueError(f'valor ilegível: {s!r}')
    return -d if neg else d


def _br(d):
    return f'{d:.2f}'.replace('.', ',')


def _linhas_pdf(raw):
    import pdfplumber
    with pdfplumber.open(io.BytesIO(raw)) as pdf:
        paginas = [(p.extract_text() or '') for p in pdf.pages]
    return paginas


def _linhas_texto(raw, nome):
    if raw.lstrip().startswith(b'%PDF-'):
        return _linhas_pdf(raw)
    try:
        t = raw.decode('utf-8-sig')
    except UnicodeError:
        t = raw.decode('cp1252')
    return [t.replace(';', ' ').replace('\t', ' ')]


def aplicar(receita, raw, nome='arquivo'):
    """Lê o arquivo com a receita. Devolve o mesmo formato dos leitores nativos ({'kind','rows','metadata'})."""
    paginas = _linhas_texto(raw, nome)
    texto = '\n'.join(paginas)
    rx = re.compile(receita['linha'])
    ign = [re.compile(x, re.I) for x in receita.get('ignorar') or []]
    modo = receita.get('valor', 'sinal')
    ano = None
    per = re.search(receita['periodo'], texto) if receita.get('periodo') else None
    if per:
        ano = per.group('fim')[-4:]
    itens = []                      # (indice_da_linha, dict) ou ('solta', texto)
    for pg, conteudo in enumerate(paginas, 1):
        for ln in conteudo.splitlines():
            ln = ln.strip()
            if not ln:
                continue
            if any(r.search(ln) for r in ign):
                continue
            m = rx.match(ln)
            if m:
                itens.append(('mov', m.groupdict(), pg, ln))
            else:
                itens.append(('solta', ln, pg, ln))
    extra = receita.get('descricao_extra', 'nenhuma')
    movs = []
    for i, it in enumerate(itens):
        if it[0] != 'mov':
            continue
        g = dict(it[1]); partes = []
        if extra == 'vizinhas_quando_vazia' and not (g.get('descricao') or '').strip():
            if i > 0 and itens[i - 1][0] == 'solta' and not itens[i - 1][1].startswith('\0'):
                partes.append(itens[i - 1][1]); itens[i - 1] = ('usada', '\0', 0, '')
            if i + 1 < len(itens) and itens[i + 1][0] == 'solta':
                partes.append(itens[i + 1][1]); itens[i + 1] = ('usada', '\0', 0, '')
        elif extra == 'abaixo':
            j = i + 1
            while j < len(itens) and itens[j][0] == 'solta':
                partes.append(itens[j][1]); itens[j] = ('usada', '\0', 0, ''); j += 1
        desc = ' '.join(x for x in [(g.get('descricao') or '').strip()] + partes if x).strip()
        movs.append({'g': g, 'desc': desc, 'pg': it[2], 'linha': it[3], 'partes': partes})
    if receita.get('ordem') == 'decrescente':
        movs.reverse()
    rows, falhas = [], []
    si = re.search(receita['saldo_inicial'], texto) if receita.get('saldo_inicial') else None
    corrente = _dec(si.group('valor')) if si else None
    abertura = corrente
    for k, m in enumerate(movs):
        g = m['g']
        d = g.get('data') or ''
        if receita.get('formato_data') == 'dd/mm':
            if not ano:
                raise ValueError('Layout sem ano: informe o período (regex "periodo")')
            d = f'{d}/{ano}'
        try:
            data = datetime.strptime(d, '%d/%m/%Y').strftime('%Y-%m-%d')
        except ValueError:
            raise ValueError(f'Data inválida na página {m["pg"]}: "{m["linha"][:60]}"')
        if modo == 'colunas':
            c = _dec(g['credito']) if g.get('credito') else Decimal(0)
            dbt = _dec(g['debito']) if g.get('debito') else Decimal(0)
            valor = abs(c) - abs(dbt)
        else:
            valor = _dec(g['valor'])
            if modo == 'dc':
                valor = abs(valor) * (-1 if str(g.get('dc', '')).upper().startswith('D') else 1)
        if valor == 0:
            continue
        if g.get('saldo'):
            saldo = _dec(g['saldo'])
            if corrente is None:
                corrente = saldo - valor; abertura = corrente
            if corrente + valor != saldo:
                falhas.append(f'{data} "{m["desc"][:40]}": {_br(corrente)} + {_br(valor)} ≠ {_br(saldo)} (pág. {m["pg"]})')
            corrente = saldo
        else:
            corrente = (corrente + valor) if corrente is not None else None
        nome_p = (g.get('pessoa') or '').strip()
        fav = nome_p or (m['partes'][0] if m['partes'] else '')
        fav = re.sub(r'^(?:Pix (?:recebido de|enviado para)|TED (?:recebida de|enviada para)|TRANSF ENTRE CONTAS -)\s*', '', fav, flags=re.I).strip()
        fp = hashlib.sha256(f'{data}|{m["desc"]}|{valor}|{k}'.encode()).hexdigest()[:20]
        rows.append({'data': data, 'descricao': m['desc'] or 'Sem histórico', 'favorecido': fav, 'pessoa': nome_p or fav,
                     'documento': (g.get('doc') or '').strip(), 'valor': _br(valor), 'referencia': f'{receita["id"]}:{fp}',
                     'natureza': 'C' if valor > 0 else 'D', 'banco': receita.get('banco', ''), 'estorno': 'SIM' if 'ESTORNO' in m['desc'].upper() else 'NAO',
                     'pagina': m['pg']})
    if not rows:
        raise ValueError('Nenhum movimento reconhecido com este layout')
    prova, avisos = 'sem_prova', []
    sf = re.search(receita['saldo_final'], texto) if receita.get('saldo_final') else None
    if any(m['g'].get('saldo') for m in movs):
        if falhas:
            raise ValueError(f'O saldo não fecha linha a linha em {len(falhas)} ponto(s) ({falhas[0]}); leitura bloqueada')
        prova = 'saldo_por_linha'
        avisos.append('Saldo conferido linha a linha: saldo anterior + cada movimento = saldo impresso.')
    if sf and corrente is not None:
        if _dec(sf.group('valor')) != corrente:
            raise ValueError(f'Saldo final impresso {sf.group("valor")} difere do calculado {_br(corrente)}; leitura bloqueada')
        prova = 'saldo_por_linha' if prova == 'saldo_por_linha' else 'saldo_final'
        avisos.append('Saldo final impresso confere com o saldo inicial + movimentos.')
    tc = re.search(receita['total_creditos'], texto) if receita.get('total_creditos') else None
    td = re.search(receita['total_debitos'], texto) if receita.get('total_debitos') else None
    if tc or td:
        c = sum((_dec(r['valor']) for r in rows if _dec(r['valor']) > 0), Decimal(0))
        dd = sum((-_dec(r['valor']) for r in rows if _dec(r['valor']) < 0), Decimal(0))
        if (tc and abs(_dec(tc.group('valor'))) != c) or (td and abs(_dec(td.group('valor'))) != dd):
            raise ValueError('Totais impressos de entradas/saídas diferem do lido; leitura bloqueada')
        if prova == 'sem_prova':
            prova = 'totais'
        avisos.append('Totais de entradas e saídas conferem com os impressos.')
    if prova == 'sem_prova':
        avisos.append('ATENÇÃO: este layout não tem saldo nem totais para conferir a leitura. Confira os movimentos com o original antes de usar.')
    pega = lambda campo, grupo: (re.search(receita[campo], texto).group(grupo) if receita.get(campo) and re.search(receita[campo], texto) else '')
    conta, ag = pega('conta', 'conta'), ''
    try:
        ag = pega('conta', 'agencia') if receita.get('conta') and 'agencia' in re.compile(receita['conta']).groupindex else pega('agencia', 'agencia')
    except Exception:
        ag = ''
    cnpj = pega('cnpj', 'cnpj')
    datas = sorted(r['data'] for r in rows)
    iso = lambda s: datetime.strptime(s, '%d/%m/%Y').strftime('%Y-%m-%d')
    meta = {'bank': receita.get('banco', ''), 'compe': receita.get('compe', ''), 'branch': ag, 'account': conta,
            'cnpj': (f'{cnpj[:2]}.{cnpj[2:5]}.{cnpj[5:8]}/{cnpj[8:12]}-{cnpj[12:]}' if len(cnpj) == 14 else cnpj), 'company_detected': '',
            'start': iso(per.group('ini')) if per else datas[0], 'end': iso(per.group('fim')) if per else datas[-1],
            'count': len(rows), 'saldo_anterior': {'data': iso(per.group('ini')) if per else datas[0], 'valor': _br(abertura)} if abertura is not None else None,
            'saldo_final': {'data': iso(per.group('fim')) if per else datas[-1], 'valor': _br(corrente)} if corrente is not None else None,
            'netMovement': _br(sum((_dec(r['valor']) for r in rows), Decimal(0))), 'adapter': 'layout:' + receita['id'],
            'layout': {'id': receita['id'], 'nome': receita.get('nome'), 'origem': receita.get('origem', '')}, 'prova': prova,
            'warnings': [f'Lido pelo layout "{receita.get("nome")}".'] + avisos}
    if receita.get('tipo') == 'finance':
        meta['source'] = 'LAYOUT'
    return {'kind': receita.get('tipo', 'bank'), 'rows': rows, 'metadata': meta}


# ------------------------------------------------------------------ IA propõe a receita

SISTEMA = ('Você escreve "receitas" de leitura de extratos bancários e relatórios financeiros brasileiros para um motor '
           'que usa expressões regulares Python linha a linha sobre o texto extraído do PDF. Olhe o texto e devolva SOMENTE '
           'um JSON com os campos: id (minúsculas-com-hífen), nome, tipo ("bank" ou "finance"), banco, compe, assinatura '
           '(2 a 4 textos fixos do cabeçalho que identificam o layout, sem dados do cliente), linha (regex com grupos '
           'nomeados data, descricao, valor ou credito/debito, saldo quando houver, pessoa/doc se houver), formato_data '
           '("dd/mm/aaaa" ou "dd/mm"), valor ("sinal", "sufixo", "dc" com grupo dc, ou "colunas"), ordem ("crescente" ou '
           '"decrescente"), ignorar (lista de regex de linhas a pular: saldos do dia, cabeçalhos, rodapés, resumos), '
           'descricao_extra ("nenhuma", "vizinhas_quando_vazia" ou "abaixo"), e quando existirem: saldo_inicial e '
           'saldo_final (regex com grupo valor), periodo (grupos ini e fim, dd/mm/aaaa), conta (grupos conta e, se der, '
           'agencia), cnpj (grupo cnpj, só dígitos), total_creditos/total_debitos (grupo valor). Valores no formato '
           'brasileiro 1.234,56. Linhas de saldo NÃO são movimento: coloque em ignorar. Não use dados do cliente na '
           'assinatura nem nos regex (nomes, CNPJ, números de conta): use padrões genéricos.')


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
    for tentativa in range(2):
        msg = pedido if not erro else (pedido + f'\n\nA receita anterior falhou ao ler o arquivo inteiro: {erro}\nReceita anterior:\n'
                                        + json.dumps(receita, ensure_ascii=False) + '\nCorrija e devolva a receita completa.')
        txt = IA.perguntar(db, cid, 'leitor_layout', SISTEMA, msg, max_tokens=3000)
        receita = IA.json_da_resposta(txt)
        if not isinstance(receita, dict) or not receita.get('linha'):
            erro = 'a resposta não trouxe o campo "linha"'; continue
        receita = _limpar_receita(receita)
        try:
            lido = aplicar(receita, raw, nome)
            return receita, lido, None
        except (ValueError, re.error, KeyError, IndexError) as e:
            erro = str(e)
    return receita, None, erro


def _limpar_receita(r):
    ok = {'id', 'nome', 'tipo', 'banco', 'compe', 'assinatura', 'linha', 'formato_data', 'valor', 'ordem', 'ignorar', 'descricao_extra',
          'saldo_inicial', 'saldo_final', 'periodo', 'conta', 'cnpj', 'agencia', 'total_creditos', 'total_debitos'}
    r = {k: v for k, v in r.items() if k in ok}
    r['id'] = re.sub(r'[^a-z0-9-]', '-', str(r.get('id') or 'layout').lower())[:50].strip('-') or 'layout'
    r['tipo'] = 'finance' if r.get('tipo') == 'finance' else 'bank'
    r['assinatura'] = [str(a)[:80] for a in (r.get('assinatura') or [])[:4] if str(a).strip()]
    r['ignorar'] = [str(a)[:200] for a in (r.get('ignorar') or [])[:40]]
    for k in ('linha', 'saldo_inicial', 'saldo_final', 'periodo', 'conta', 'cnpj', 'agencia', 'total_creditos', 'total_debitos'):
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
            'saldo_inicial': (m.get('saldo_anterior') or {}).get('valor'), 'saldo_final': (m.get('saldo_final') or {}).get('valor'),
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
