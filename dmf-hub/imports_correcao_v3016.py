"""Leitores restritos: Bradesco Unificado PJ e Raffinato Conta Financeira Analítico.
Valores Decimal, totais obrigatórios e rastreabilidade; sem ajuste de diferenças.
"""
import hashlib
import io
import re
from collections import Counter
from datetime import datetime
from decimal import Decimal
import pdfplumber

MONEY = r'-?\d[\d.]*,\d{2}'
D = r'\d{2}/\d{2}/\d{4}'

def money(s):
    return Decimal(s.replace('.', '').replace(',', '.'))

def br(v):
    return f'{v:.2f}'.replace('.', ',')

def iso(s):
    return datetime.strptime(s, '%d/%m/%Y').date().isoformat()

def lines(page):
    out = []
    for w in sorted(page.extract_words(x_tolerance=2, y_tolerance=2), key=lambda w: (w['top'], w['x0'])):
        if out and abs(out[-1][0] - w['top']) <= 2:
            out[-1][1].append(w)
        else:
            out.append((w['top'], [w]))
    return [sorted(ws, key=lambda w: w['x0']) for _, ws in out]

def text(ws):
    return ' '.join(w['text'] for w in ws)

def values(ws, edges):
    found = {}
    for w in ws:
        if not re.fullmatch(MONEY, w['text']):
            continue
        key = next((k for k, lo, hi in edges if lo <= (w['x0'] + w['x1']) / 2 < hi), None)
        if key:
            if key in found:
                raise ValueError('Mais de um valor na mesma coluna; leitura bloqueada')
            found[key] = money(w['text'])
    return found

def plan_cnpj(pages):
    # Nunca usar CNPJ dentro da descrição de contas/fundos como titular.
    rx = re.compile(r'^\s*C\.?\s*N\.?\s*P\.?\s*J\.?\s*:\s*'
                    r'(\d{2}\s*\.?\s*\d{3}\s*\.?\s*\d{3}\s*/?\s*\d{4}\s*-?\s*\d{2})(?!\d)', re.I)
    found = set()
    for page in pages:
        for line in page.splitlines():
            if re.search(r'PLANO DE CONTAS|C[óo]digo\s+T?\s*Classifica', line, re.I):
                break
            m = rx.match(line)
            if m:
                found.add(re.sub(r'\D', '', m[1]))
    if len(found) > 1:
        raise ValueError('Plano com CNPJs de empresas diferentes nos cabeçalhos. Envie um plano por empresa.')
    if not found:
        raise ValueError('CNPJ da empresa não identificado no cabeçalho do Plano Domínio; nada foi importado.')
    n = found.pop()
    return f'{n[:2]}.{n[2:5]}.{n[5:8]}/{n[8:12]}-{n[12:]}'

def is_bradesco_unificado(t):
    t = t.upper()
    return 'EXTRATO UNIFICADO - PESSOA JUR' in t and 'BRADESCO' in t and 'DEMONSTRATIVO DA MOVIMENTA' in t

def bradesco_unificado(raw):
    rows, balances, seen = [], [], Counter()
    current = opening = day = total = None
    finished = False
    with pdfplumber.open(io.BytesIO(raw)) as pdf:
        first = pdf.pages[0].extract_text() or ''
        per = re.search('('+D+r')\s*a\s*('+D+')', first)
        identity = re.search(r'Agência\s+Conta\s+Telefone Agência\s*\n(\d+)\s*-\s*\d[^\n]*?\s+(\d+)\s*-\s*([\dXx])\s+\(', first)
        if not is_bradesco_unificado(first) or not per or not identity:
            raise ValueError('Bradesco Unificado: cabeçalho, período ou conta não reconhecidos')
        start, end = iso(per[1]), iso(per[2])
        branch, account = identity[1], identity[2]+'-'+identity[3]
        name = first[per.end():].strip().splitlines()[0].strip()
        def short_date(s, previous=False):
            candidates = [iso(s+'/'+str(y)) for y in range(int(start[:4])-1, int(end[:4])+1)]
            valid = [d for d in candidates if d <= start] if previous else [d for d in candidates if start <= d <= end]
            if not valid:
                raise ValueError('Bradesco Unificado: data fora do período da conta corrente: '+s)
            return max(valid) if previous else valid[0]
        for pn, page in enumerate(pdf.pages, 1):
            if finished:
                break
            repeated = re.search(r'Agência:\s*(\d+)\s*-\s*\d\s*-\s*Conta:\s*(\d+)\s*-\s*([\dXx])', page.extract_text() or '')
            if pn > 1 and (not repeated or (repeated[1], repeated[2]+'-'+repeated[3]) != (branch, account)):
                raise ValueError('Bradesco Unificado: conta/agência diferente ou ausente na página '+str(pn))
            active = False
            for ws in lines(page):
                t = text(ws)
                if t == 'Data Histórico Docto Crédito Débito Saldo':
                    anchors = {w['text']: w['x0'] for w in ws}
                    edges = [('credit', anchors['Crédito']-15, anchors['Débito']-15),
                             ('debit', anchors['Débito']-15, anchors['Saldo']-15),
                             ('balance', anchors['Saldo']-15, page.width)]
                    active = True
                    continue
                if not active or t.startswith('Mod.:'):
                    continue
                v = values(ws, edges)
                if len([w for w in ws if re.fullmatch(MONEY,w['text'])]) != len(v):
                    raise ValueError(f'Bradesco Unificado: valor fora das colunas na página {pn}')
                desc = text([w for w in ws if anchors['Data']+23 <= w['x0'] < anchors['Docto']-15])
                if desc == 'Total' and 'credit' in v and 'debit' in v:
                    total = v; finished = True; break
                if t == 'Investimentos':
                    raise ValueError('Bradesco Unificado: total da conta corrente ausente antes de Investimentos')
                ds = next((w['text'] for w in ws if w['x0'] < anchors['Data']+23 and re.fullmatch(r'\d{2}/\d{2}', w['text'])), None)
                if 'Saldo Anterior' in desc:
                    if opening is not None or set(v) != {'balance'} or not ds:
                        raise ValueError('Bradesco Unificado: saldo anterior ambíguo')
                    opening = current = v['balance']; opening_day = short_date(ds, True)
                    continue
                if ds:
                    day = short_date(ds)
                moves = [k for k in ('credit','debit') if k in v]
                if moves:
                    if len(moves) != 1 or current is None or not day or not desc:
                        raise ValueError(f'Bradesco Unificado: movimento ambíguo na página {pn}')
                    k = moves[0]; amount = v[k] * (1 if k == 'credit' else -1)
                    if v[k] < 0:
                        raise ValueError('Bradesco Unificado: sinal inesperado na coluna')
                    doc = text([w for w in ws if anchors['Docto']-15 <= w['x0'] < edges[0][1]])
                    rows.append({'data':day,'descricao':desc,'documento':doc,'valor':br(amount),
                                 'pagina':pn,'natureza':'C' if amount>0 else 'D','banco':'BRADESCO',
                                 'conta_bancaria':account,'estorno':'SIM' if 'ESTORNO' in desc.upper() else 'NAO'})
                    current += amount
                elif desc and rows:
                    rows[-1]['descricao'] += ' '+desc
                    rows[-1]['favorecido'] = desc
                elif re.search(MONEY, t) and not v:
                    raise ValueError(f'Bradesco Unificado: valor fora das colunas na página {pn}')
                if 'balance' in v:
                    if current != v['balance']:
                        raise ValueError(f'Bradesco Unificado: saldo de {day} não confere: calculado {br(current)}, impresso {br(v["balance"])}')
                    balances.append({'data':day,'valor':br(current),'pagina':pn})
    if not rows or total is None or opening is None or not balances:
        raise ValueError('Bradesco Unificado: conta corrente incompleta (saldo ou total ausente)')
    credit = sum((money(r['valor']) for r in rows if money(r['valor'])>0),Decimal(0))
    debit = -sum((money(r['valor']) for r in rows if money(r['valor'])<0),Decimal(0))
    if credit != total['credit'] or debit != total['debit'] or current != total.get('balance'):
        raise ValueError('Bradesco Unificado: totais de créditos, débitos ou saldo final não conferem')
    for r in rows:
        key = hashlib.sha256(f'{r["data"]}|{r["documento"]}|{r["descricao"]}|{r["valor"]}'.encode()).hexdigest()[:20]
        seen[key] += 1; r['referencia'] = f'{key}:{seen[key]}'
    return {'kind':'bank','rows':rows,'metadata':{'adapter':'bradesco_unificado_pj_v3016','bank':'BRADESCO','compe':'237',
        'branch':branch,'account':account,'company_detected':name,'cnpj':'','start':start,'end':end,
        'count':len(rows),'competences':sorted({r['data'][:7] for r in rows}),'daily_balances':balances,
        'saldo_anterior':{'data':opening_day,'valor':br(opening)},'saldo_final':{'data':end,'valor':br(current)},
        'netMovement':br(credit-debit),'total_creditos':br(credit),'total_debitos':br(debit),
        'warnings':['Conta corrente: créditos, débitos e saldos impressos conferidos. Seções de investimentos não importadas como movimentos bancários; aplicações/resgates efetivos da conta corrente foram preservados.']}}

def is_raffinato(t):
    return 'RAFFINATO' in t.upper() and 'EXTRATO CONTA FINANCEIRA - ANALÍTICO' in t.upper()

def _caixa_fisico(nome):
    n = re.sub(r'\s+', ' ', str(nome or '')).upper()
    return bool(re.search(r'\bCOFRE\b|CAIXA F[IÍ]SICO|^CAIXA$|CAIXA LOJA|CAIXA GERAL|CAIXA INTERNO', n)) and 'ECON' not in n


def raffinato(raw):
    # v3.0.36: o relatório pode trazer várias contas (uma seção "<Banco> Saldo Anterior (R$) X" por conta, cada uma
    #   com o seu resumo de 4 linhas). Cada seção é provada sozinha; com uma seção só, a saída é a de sempre.
    secs = []; started = False
    def nova(nome, saldo, pn):
        secs.append({'nome': nome.strip(), 'opening': saldo, 'current': saldo, 'groups': [], 'summary': {}, 'pagina': pn})
    with pdfplumber.open(io.BytesIO(raw)) as pdf:
        first = pdf.pages[0].extract_text() or ''
        per = re.search(r'A partir de ('+D+r') até ('+D+')',first)
        cnpj = re.search(r'^CNPJ:\s*([\d./-]+)',first,re.M)
        initial = re.search(r'([^\n]+) Saldo Anterior \(R\$\) ('+MONEY+')',first)
        if not is_raffinato(first) or not per or not cnpj or not initial:
            raise ValueError('Raffinato: cabeçalho incompleto')
        start,end = iso(per[1]),iso(per[2]); nova(initial[1], money(initial[2]), 1)
        names = first.splitlines(); name = names[names.index(next(l for l in names if l.startswith('CNPJ:')))-1]
        main = re.compile(r'^(\d+)\s+('+D+r')\s+('+D+r')\b')
        title = re.compile(r'^Nº Título:\s*(.*?)\s+Vencimento:\s*('+D+r')\s+Valor:\s*('+MONEY+r')\s+Pessoa:\s*(.+)$')
        cab = re.compile(r'(.+?) Saldo Anterior \(R\$\) ('+MONEY+')')
        for pn,page in enumerate(pdf.pages,1):
            for ws in lines(page):
                t = text(ws)
                if t.startswith('Nº Lancto.'):
                    a = {w['text']:w['x0'] for w in ws}
                    edges = [('credit',a['Entrada']-15,a['Saída']-15),('debit',a['Saída']-15,a['Saldo']-5),('balance',a['Saldo']-5,page.width)]
                    started = True;continue
                if not started or not t or t.startswith('Raffinato '):continue
                sec = secs[-1]; summary = sec['summary']; groups = sec['groups']
                hm = cab.fullmatch(t)
                if hm:
                    if len(summary) != 4:
                        raise ValueError(f'Raffinato: a conta {sec["nome"]} terminou sem o resumo completo (página {pn})')
                    nova(hm[1], money(hm[2]), pn); continue
                sm = re.fullmatch(r'(Total de Entrada do Período|Total de Saída do Período|Saldo do Período|Saldo Acumulado):\s*R\$\s*('+MONEY+')',t)
                if sm:
                    if sm[1] in summary:raise ValueError('Raffinato: resumo duplicado')
                    summary[sm[1]]=money(sm[2]);continue
                m = main.match(t)
                if m:
                    if len(summary) == 4:
                        raise ValueError(f'Raffinato: lançamento {m[1]} depois do resumo da conta {sec["nome"]}')
                    v = values(ws,edges); moves=[k for k in ('credit','debit') if k in v]
                    if len(moves)!=1 or 'balance' not in v or v[moves[0]]<0:
                        raise ValueError(f'Raffinato: colunas ambíguas no lançamento {m[1]}')
                    amount=v[moves[0]]*(1 if moves[0]=='credit' else -1)
                    if sec['current']+amount!=v['balance']:
                        raise ValueError(f'Raffinato: saldo acumulado não confere no lançamento {m[1]}')
                    sec['current']=v['balance']
                    desc=text([w for w in ws if 215<=w['x0']<edges[0][1]])
                    groups.append({'id':m[1],'emissao':iso(m[2]),'data':iso(m[3]),'valor':amount,'saldo':sec['current'],'desc':desc,'pagina':pn,'titles':[]})
                    continue
                m=title.match(t)
                if m:
                    if not groups:raise ValueError('Raffinato: título sem lançamento')
                    groups[-1]['titles'].append({'documento':m[1],'vencimento':iso(m[2]),'valor':money(m[3]),'pessoa':m[4],'pagina':pn})
                    continue
                # v3.0.50: continuação da Observação pode citar um valor ("Quebra de caixa no valor de R$ 0,02"); só é
                #   aceita se TODO o texto está antes da coluna Entrada (não é valor de movimento) e há lançamento aberto
                if groups and not t.startswith('Nº Título:') and ws and max(w['x1'] for w in ws) < edges[0][1]:
                    if groups[-1]['titles']:groups[-1]['titles'][-1]['pessoa']+=' '+t
                    else:groups[-1]['desc']+=' '+t
                    continue
                if re.search(MONEY,t) or t.startswith('Nº Título:'):
                    raise ValueError(f'Raffinato: linha monetária não interpretada na página {pn}: {t[:80]}')
                if groups:
                    if groups[-1]['titles']:groups[-1]['titles'][-1]['pessoa']+=' '+t
                    else:groups[-1]['desc']+=' '+t
    for sec in secs:
        # v3.0.51: caixa físico (Conta Cofre / Caixa, nunca Caixa Econômica) vai pela data de EMISSÃO: o fechamento de
        #   caixa de 28/02 lançado em 02/03 é de fevereiro, e o mês fecha certinho pelo relatório
        if _caixa_fisico(sec['nome']):
            for g in sec['groups']:
                g['lancto'] = g['data']; g['data'] = g['emissao']
            sec['por_emissao'] = True
    for sec in secs:
        groups, summary, current = sec['groups'], sec['summary'], sec['current']
        rot = f' (conta {sec["nome"]})' if len(secs) > 1 else ''
        if len(summary)!=4 or (not groups and len(secs) == 1):raise ValueError('Raffinato: resumo final incompleto'+rot)
        if len({g['id'] for g in groups})!=len(groups):raise ValueError('Raffinato: lançamento repetido'+rot)
        credit=sum((g['valor'] for g in groups if g['valor']>0),Decimal(0));debit=-sum((g['valor'] for g in groups if g['valor']<0),Decimal(0))
        if (credit,debit,credit-debit,current)!=(summary['Total de Entrada do Período'],summary['Total de Saída do Período'],summary['Saldo do Período'],summary['Saldo Acumulado']):
            raise ValueError('Raffinato: totais das linhas não conferem com o resumo'+rot)
        sec.update(credit=credit, debit=debit, rows=_raff_rows(groups))
    if len(secs) > 1:
        return _raff_multi(raw, secs, start, end, cnpj[1], name)
    sec = secs[0]; rows = sec['rows']; groups = sec['groups']; credit, debit, current, opening = sec['credit'], sec['debit'], sec['current'], sec['opening']
    r = _raff_result(raw, rows, groups, start, end, cnpj[1], name, sec['nome'], opening, current, credit, debit)
    if sec.get('por_emissao'):
        r['metadata']['data_usada'] = 'emissao'
        r['metadata'].setdefault('warnings', []).append('Caixa físico: lançamentos pela data de emissão (o fechamento do último dia, '
                                                         'lançado no mês seguinte, fica no mês dele).')
        ds = [x['data'] for x in r['rows']]
        if ds: r['metadata']['start'], r['metadata']['end'] = max(start, min(ds)), max(ds)
    return r


def _raff_rows(groups):
    rows=[]
    for g in groups:
        titles=g['titles']
        if titles and sum((t['valor'] for t in titles),Decimal(0))!=abs(g['valor']):
            raise ValueError(f'Raffinato: soma dos títulos difere do grupo {g["id"]}; nenhum ajuste automático')
        details=titles or [{'documento':g['id'],'pessoa':g['desc'],'valor':abs(g['valor']),'pagina':g['pagina'],'vencimento':''}]
        for ix,t in enumerate(details,1):
            rows.append({'data':g['data'],'data_emissao':g['emissao'],'data_vencimento':t['vencimento'],
                'descricao':t['pessoa'],'favorecido':t['pessoa'] if titles else '', 'documento':t['documento'],
                'valor':br(t['valor']*(1 if g['valor']>0 else -1)), 'linha':len(rows)+1,'pagina':t['pagina'],
                'lancamento_grupo':g['id'],'valor_grupo':br(g['valor']),'saldo_grupo':br(g['saldo']),
                'referencia':f'RAFF-{g["id"]}-{ix}','observacao_grupo':g['desc']})
    return rows


def _raff_result(raw, rows, groups, start, end, cnpj, name, impresso, opening, current, credit, debit):
    outside=sum(not start<=r['data']<=end for r in rows)
    return {'kind':'finance','rows':rows,'metadata':{'source':'RAFFINATO_CONTA_FINANCEIRA','format':'PDF - Raffinato Analítico',
        'cnpj':cnpj,'company_detected':name,'account':'','account_printed':impresso,
        'start':min(r['data'] for r in rows),'end':max(r['data'] for r in rows),'periodo_impresso_inicio':start,'periodo_impresso_fim':end,
        'count':len(rows),'groups_count':len(groups),'saldo_anterior_impresso':br(opening),'saldo_atual_impresso':br(current),
        'saldo_final_impresso':br(current),'total_creditos':br(credit),'total_debitos':br(debit),'netMovement':br(credit-debit),
        'liquido_movimento':br(credit-debit),'hash':hashlib.sha256(raw).hexdigest(),'requires_review':True,'fora_periodo_impresso':outside,
        'warnings':['Títulos desmembrados com soma exata por grupo; totais e saldo acumulado conferidos. Grupos não duplicados como movimentos.',
                    'Usada a Dt. Lancto como data do movimento; emissão e vencimento preservados. O relatório financeiro não comprova a baixa bancária.',
                    f'{outside} itens com Dt. Lancto fora do período impresso foram preservados. Não compare o saldo deste relatório diretamente com o fechamento bancário mensal sem revisar o corte.',
                    'O arquivo não informa agência/número bancário; confirme a conta selecionada.']}}


def _raff_multi(raw, secs, start, end, cnpj, name):
    """v3.0.36: várias contas no mesmo relatório → uma parte por conta (formato do lote de importação do v3.0.20)."""
    import sistema_controle_v320 as SC
    partes, resumo = {}, []
    for i, sec in enumerate(secs, 1):
        rows = sec['rows']
        parte = f's{i}|{start[:7]}'
        if rows:
            r = _raff_result(raw, rows, sec['groups'], start, end, cnpj, name, sec['nome'], sec['opening'], sec['current'],
                             sec['credit'], sec['debit'])
        else:
            r = {'kind': 'finance', 'rows': [], 'metadata': {'source': 'RAFFINATO_CONTA_FINANCEIRA', 'cnpj': cnpj, 'start': start,
                 'end': end, 'saldo_anterior_impresso': br(sec['opening']), 'saldo_final_impresso': br(sec['current']), 'warnings': []}}
        trans = sum(1 for g in sec['groups'] if re.search(r'transfer[êe]ncia|transferido', g['desc'], re.I))
        m = r['metadata']
        m.update(parte=parte, secao=sec['nome'], chave_secao=SC.chave_secao(sec['nome']), conta_relatorio=sec['nome'],
                 bank_printed=sec['nome'], saldo_anterior=br(sec['opening']), kind_scope='CAIXA POR CONTA BANCARIA',
                 transferencias_entre_contas=trans)
        if trans:
            m['warnings'] = list(m.get('warnings') or []) + [
                f'{trans} transferência{"s" if trans > 1 else ""} entre contas da própria empresa: importe também as outras contas '
                'deste relatório para o motor casar as duas pontas na conta transitória.']
        partes[parte] = r
        resumo.append({'parte': parte, 'secao': sec['nome'], 'chave_secao': SC.chave_secao(sec['nome']), 'conta': sec['nome'],
                       'banco': sec['nome'], 'mes': start[:7], 'inicio': start, 'fim': end, 'caixa': False, 'sem_movimento': not rows,
                       'saldo_inicial': br(sec['opening']), 'saldo_final': br(sec['current']), 'linhas': len(rows),
                       'avisos': [], 'centavos': 0, 'conferido': True,
                       'entradas': br(sec['credit']), 'saidas': br(sec['debit']), 'transferencias': trans})
    return {'kind': 'finance', 'rows': [], 'partes': partes, 'metadata': {
        'source': 'RAFFINATO_CONTA_FINANCEIRA', 'format': 'PDF - Raffinato Analítico (várias contas)', 'multi_contas': True,
        'partes': resumo, 'start': start, 'end': end, 'cnpj': cnpj, 'company_detected': name,
        'count': sum(p['linhas'] for p in resumo), 'hash': hashlib.sha256(raw).hexdigest(),
        'warnings': [f'Relatório com {len(secs)} contas ({", ".join(s["nome"] for s in secs)}), cada uma conferida com o seu resumo: '
                     'importe por Conciliação › "Importar arquivos do mês" (ou solte o arquivo na tela).']}}
