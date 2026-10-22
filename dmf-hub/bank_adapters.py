"""Institution-specific native statement readers. Never discard check digits."""
import hashlib, re, unicodedata
from datetime import datetime
from collections import Counter
from decimal import Decimal

def digits(value):
    return re.sub(r'\D','',str(value or ''))

def account_key(value):
    text=str(value or '').strip()
    if not digits(text) or not re.fullmatch(r'[\d.\s/-]+',text):raise ValueError('Conta deve conter somente número e separadores; informe o dígito verificador')
    return digits(text).lstrip('0') or '0'

def name_key(value):
    return re.sub(r'[^A-Z0-9]','',unicodedata.normalize('NFKD',value.upper()).encode('ascii','ignore').decode())

def validate_identity(meta, bank, cnpj, name, *, allow_unlinked=False):
    """Validate bank, account and legal owner; never mistake empty registration for a bad PDF.

    bank = (institution name, optional COMPE, optional branch, optional full account).
    For the explicit account-link preview ONLY, `allow_unlinked` accepts an empty
    account, but never an existing DIFFERENT account.
    """
    from_account = str(meta.get('account') or '').strip()
    saved_account = str(bank[3] or '').strip()
    if not from_account:
        raise ValueError('Extrato sem identificação confiável da conta bancária')
    statement_key = account_key(from_account)
    if saved_account:
        if statement_key != account_key(saved_account):
            raise ValueError(f"Conta diferente: o PDF identifica {from_account}, mas o cadastro selecionado é {saved_account}. Selecione ou cadastre a conta correta.")
    elif not allow_unlinked:
        raise ValueError(f"Cadastro bancário incompleto: o extrato identifica a conta {from_account}, mas a conta selecionada não tem número. Confirme o vínculo exibido na prévia.")
    compe = meta.get('compe') or meta.get('bank_id_ofx')
    registered_compe = digits(bank[1])
    if compe and registered_compe and digits(compe).zfill(3) != registered_compe.zfill(3):
        raise ValueError('Banco do extrato diferente do banco da conta cadastrada')
    # When COMPE was omitted, explicitly compare the institution's recognizable name.
    if not registered_compe and meta.get('bank'):
        bank_name = name_key(str(bank[0]))
        pdf_bank = name_key(str(meta['bank']))
        known = {'SANTANDER': ('SANTANDER',), 'BANCODOBRASIL': ('BANCODOBRASIL', 'BB'), 'ITAU': ('ITAU',)}
        candidates = known.get(pdf_bank, (pdf_bank,))
        if not any(k in bank_name for k in candidates):
            raise ValueError('Nome da instituição bancária diferente do extrato; selecione outra conta')
    if meta.get('branch') and bank[2] and account_key(meta['branch']) != account_key(bank[2]):
        raise ValueError('Agência do extrato diferente da conta cadastrada')
    if meta.get('cnpj'):
        if digits(meta['cnpj']) != digits(cnpj):
            raise ValueError('CNPJ do titular diferente da empresa')
    elif meta.get('company_detected'):
        if name_key(meta['company_detected']) != name_key(name):
            raise ValueError('Titular do extrato diferente da razão social cadastrada')
    else:
        raise ValueError('Titular não identificado: envie o documento para revisão, sem importação financeira')
    linked = bool(saved_account)
    return {'account': 'MATCH' if linked else 'VINCULO_PENDENTE',
            'branch': 'MATCH' if meta.get('branch') and bank[2] else 'NAO_CADASTRADA',
            'holder': 'CNPJ' if meta.get('cnpj') else 'NOME_EXATO',
            'note': ('Conta ainda não vinculada. Confirme a agência e o número extraídos do PDF para associar ao cadastro.'
                     if not linked else 'Banco, conta e titular conferidos. Confira os movimentos antes de importar.')}

def santander_ibpj(pages):
    from hub_imports import dec,br
    text='\n'.join(pages)
    header=re.search(r'(?m)^(.+?)\s+Ag[eê]ncia:\s*([\d.-]+)\s+Conta:\s*([\d. -]+)\s*$',text,re.I)
    if not header:raise ValueError('Santander: cabeçalho titular/agência/conta ausente ou ambíguo')
    name,branch,account=header.groups();account=account.strip()
    for other in re.findall(r'Ag[eê]ncia:\s*([\d.-]+)\s+Conta:\s*([\d.-]+)',text,re.I):
        if account_key(other[0])!=account_key(branch) or account_key(other[1])!=account_key(account):raise ValueError('PDF mistura contas bancárias')
    # Only a labelled header CNPJ qualifies; counterparty tax IDs never identify the holder.
    tax=re.search(r'CNPJ(?: do titular)?\s*:\s*([\d./-]+)',text,re.I)
    rows=[];balances=[];seen=Counter();rejected=[]
    rx=re.compile(r'^\s*(\d{2}/\d{2}/\d{4})\s+(.+?)\s+(-?\s*R\$\s*[\d.]+,\d{2})\s*$')
    for pn,page in enumerate(pages,1):
        for line in page.splitlines():
            m=rx.match(line)
            if not m:
                if re.match(r'^\d{2}/\d{2}/\d{4}\s',line) and 'R$' in line:rejected.append(pn)
                continue
            dt,desc,value=m.groups();date=datetime.strptime(dt,'%d/%m/%Y').date().isoformat();amount=dec(value)
            if re.search(r'\bsaldo\b',desc,re.I):
                balances.append({'data':date,'valor':br(amount),'pagina':pn});continue
            if ('pix enviado' in desc.lower() and amount>=0) or ('pix recebido' in desc.lower() and amount<=0):raise ValueError('Sinal Pix inconsistente; revisar PDF')
            fingerprint=hashlib.sha256(f'{account_key(account)}|{date}|{desc}|{amount}'.encode()).hexdigest();seen[fingerprint]+=1
            party=re.sub(r'^(?:Pix Enviado|Pix Recebido|Ted Recebida|Ted Enviada)\s*','',desc,flags=re.I)
            rows.append({'data':date,'descricao':desc,'favorecido':party,'valor':br(amount),
              'referencia':fingerprint+':'+str(seen[fingerprint]),'natureza':'C' if amount>0 else 'D',
              'banco':'SANTANDER','conta_bancaria':account,'estorno':'SIM' if 'ESTORNO' in desc.upper() else 'NAO','pagina':pn})
    if rejected or not rows:raise ValueError('Santander: linhas monetárias não reconhecidas; leitura bloqueada')
    dates=[r['data'] for r in rows]
    return {'kind':'bank','rows':rows,'metadata':{'bank':'SANTANDER','compe':'033','branch':branch,'account':account,
      'company_detected':name.strip(),'cnpj':tax.group(1) if tax else '', 'start':min(dates),'end':max(dates),
      'competences':sorted(set(d[:7] for d in dates)),'count':len(rows),'daily_balances':balances,
      'netMovement':br(sum((dec(r['valor']) for r in rows),Decimal(0))),
      'reversals':sum(r['estorno']=='SIM' for r in rows),'adapter':'santander_ibpj_v1',
      'warnings':['Saldos diários separados dos movimentos. Aprovação da prévia obrigatória.']}}


# ---------------------------------------------------------------- Itaú (v1.9.3)
ITAU_SALDO = re.compile(r'(?i)^SALDO\s+(ANTERIOR|TOTAL\s+DISPON[IÍ]VEL\s+DIA|DO\s+DIA)\b')
_VAL = re.compile(r'^-?[\d.]+,\d{2}$')
_DT = re.compile(r'^\d{2}/\d{2}/\d{4}$')


def is_itau_lancamentos(text):
    t = text.upper()
    return 'LANÇAMENTOS DO PERÍODO' in t and 'RAZÃO SOCIAL' in t and ('SALDO TOTAL DISPONÍVEL DIA' in t or 'ITAU.COM.BR' in t)


def itau_lancamentos(raw):
    """Extrato Itaú Empresas, tela "Lançamentos do período" exportada em PDF.

    Colunas: Data | Lançamentos | Razão Social | CNPJ/CPF | Valor (R$) | Saldo (R$). O nome da contraparte
    pode quebrar em linhas acima e abaixo da linha da data; por isso a leitura é por posição.
    Prova de leitura completa: saldo anterior + movimentos do dia = cada "SALDO TOTAL DISPONÍVEL DIA".
    Se algum saldo diário não fecha, a importação é bloqueada (linha perdida ou valor lido errado).
    """
    import io
    import pdfplumber
    from hub_imports import dec, br
    with pdfplumber.open(io.BytesIO(raw)) as pdf:
        texto = '\n'.join(p.extract_text() or '' for p in pdf.pages)
        paginas = []
        for p in pdf.pages:
            linhas = []
            for w in sorted(p.extract_words(x_tolerance=2, y_tolerance=2), key=lambda a: (a['top'], a['x0'])):
                if linhas and abs(linhas[-1]['top'] - w['top']) <= 2.5:
                    linhas[-1]['w'].append(w)
                else:
                    linhas.append({'top': w['top'], 'w': [w]})
            for ln in linhas:
                ln['w'].sort(key=lambda a: a['x0'])
            paginas.append(linhas)
    cab = re.search(r'(?m)^(.+?)\s+CNPJ:?\s*(\d{2}\.\d{3}\.\d{3}/\d{4}-\d{2})\s+Ag[eê]ncia\s+(\d{3,5})\s+Conta\s+([\d.-]+)\s*$', texto)
    if not cab:
        raise ValueError('Itaú: cabeçalho com titular, CNPJ, agência e conta não encontrado; leitura bloqueada')
    nome, cnpj, agencia, conta = (x.strip() for x in cab.groups())
    for outra in re.findall(r'Ag[eê]ncia\s+(\d{3,5})\s+Conta\s+([\d.-]+)', texto):
        if account_key(outra[0]) != account_key(agencia) or account_key(outra[1]) != account_key(conta):
            raise ValueError('PDF mistura contas bancárias')
    per = re.search(r'Lan[çc]amentos do per[ií]odo:\s*(\d{2}/\d{2}/\d{4})\s*at[ée]\s*(\d{2}/\d{2}/\d{4})', texto, re.I)
    iso = lambda d: datetime.strptime(d, '%d/%m/%Y').date().isoformat()
    # colunas pelo cabeçalho da tabela (só na 1ª página); valores são alinhados à direita
    col = None
    for ln in paginas[0]:
        tx = [w['text'] for w in ln['w']]
        if 'Data' in tx and 'Lançamentos' in tx and 'CNPJ/CPF' in tx:
            g = {w['text']: w for w in ln['w']}
            reais = [w for w in ln['w'] if w['text'] == '(R$)']
            if len(reais) < 2:
                break
            col = {'top': ln['top'], 'lanc': g['Lançamentos']['x0'] - 2, 'razao': g['Razão']['x0'] - 2, 'cnpj': g['CNPJ/CPF']['x0'] - 2,
                   'valor_dir': reais[0]['x1'], 'saldo_dir': reais[1]['x1']}
            break
    if not col:
        raise ValueError('Itaú: cabeçalho da tabela (Data, Lançamentos, Razão Social, CNPJ/CPF, Valor, Saldo) não encontrado')
    meio = (col['valor_dir'] + col['saldo_dir']) / 2

    def partes(ws):
        out = {'lanc': [], 'razao': [], 'cnpj': [], 'valor': [], 'saldo': [], 'resto': []}
        for w in ws:
            if _VAL.match(w['text']) and w['x1'] > col['cnpj'] + 60:
                out['valor' if w['x1'] < meio else 'saldo'].append(w['text'])
            elif col['lanc'] <= w['x0'] < col['razao']:
                out['lanc'].append(w['text'])
            elif col['razao'] <= w['x0'] < col['cnpj']:
                out['razao'].append(w['text'])
            elif col['cnpj'] <= w['x0'] < col['valor_dir'] - 40:
                out['cnpj'].append(w['text'])
            else:
                out['resto'].append(w['text'])
        return out

    itens, recusadas, soltas = [], [], 0
    pendente_topo, pendente_topo_ant = [], []   # trecho no fim de uma página que continua no topo da próxima
    for pn, linhas in enumerate(paginas, 1):
        datas = []
        for ln in linhas:
            if pn == 1 and ln['top'] <= col['top'] + 1:
                continue
            ws = ln['w']
            if ws and _DT.match(ws[0]['text']) and ws[0]['x0'] < col['lanc']:
                datas.append({'top': ln['top'], 'data': ws[0]['text'], 'p': partes(ws[1:]), 'antes': [], 'depois': [], 'pagina': pn})
        for ln in linhas:
            ws = ln['w']
            if (pn == 1 and ln['top'] <= col['top'] + 1) or (ws and _DT.match(ws[0]['text']) and ws[0]['x0'] < col['lanc']):
                continue
            if not ws or ws[0]['x0'] < col['lanc'] - 1:          # rodapé, avisos, cabeçalho: começam na margem
                continue
            p = partes(ws)
            if p['valor'] or p['saldo']:
                recusadas.append((pn, ' '.join(w['text'] for w in ws)[:60]))
                continue
            if not (p['lanc'] or p['razao'] or p['cnpj']):
                continue
            perto = min(datas, key=lambda d: abs(d['top'] - ln['top']), default=None)
            if perto and abs(perto['top'] - ln['top']) <= 12:          # nome em 2 ou 3 linhas em volta da data
                (perto['antes'] if ln['top'] < perto['top'] else perto['depois']).append(p)
            elif datas and ln['top'] < datas[0]['top'] and itens:       # continuação da última linha da página anterior
                itens[-1]['depois'].append(p)
            elif datas and ln['top'] > datas[-1]['top']:                # começo da 1ª linha da próxima página
                pendente_topo.append(p)
            else:
                soltas += 1
        if datas and pendente_topo_ant:
            datas[0]['antes'][:0] = pendente_topo_ant
        pendente_topo_ant = pendente_topo; pendente_topo = []
        itens.extend(datas)
    soltas += len(pendente_topo_ant)

    rows, saldos, abertura, conferidos, falhas = [], [], None, 0, []
    seen = Counter()
    corrente = None
    for it in itens:
        p = it['p']
        juntar = lambda k: ' '.join(' '.join(x[k]) for x in it['antes'] + [p] + it['depois'] if x[k]).strip()
        lanc, razao, doc = juntar('lanc'), juntar('razao'), juntar('cnpj')
        data = iso(it['data'])
        m = ITAU_SALDO.match(lanc)
        if m:
            v = p['saldo'] or p['valor']
            if len(v) != 1:
                recusadas.append((it['pagina'], lanc[:60])); continue
            valor = dec(v[0])
            if m.group(1).upper() == 'ANTERIOR':
                abertura = {'data': data, 'valor': br(valor)}; corrente = valor
            else:
                saldos.append({'data': data, 'valor': br(valor), 'pagina': it['pagina']})
                if corrente is not None:
                    if corrente != valor:
                        falhas.append(f'{data}: calculado {br(corrente)}, impresso {br(valor)}')
                    else:
                        conferidos += 1
                    corrente = valor
            continue
        if len(p['valor']) != 1 or p['saldo']:
            recusadas.append((it['pagina'], f'{it["data"]} {lanc}'[:60])); continue
        valor = dec(p['valor'][0])
        if valor == 0:
            recusadas.append((it['pagina'], f'{it["data"]} {lanc} valor zero'[:60])); continue
        if corrente is not None:
            corrente += valor
        desc = lanc if not razao or razao.upper() in lanc.upper() else f'{lanc} - {razao}'
        fp = hashlib.sha256(f'{account_key(conta)}|{data}|{desc}|{valor}'.encode()).hexdigest(); seen[fp] += 1
        rows.append({'data': data, 'descricao': desc, 'favorecido': razao or re.sub(r'^(?:PIX (?:RECEBIDO|ENVIADO)|TED(?: RECEBIDA| ENVIADA)?)\s*', '', lanc, flags=re.I),
                     'cnpj_cpf': doc, 'valor': br(valor), 'referencia': f'{fp}:{seen[fp]}', 'natureza': 'C' if valor > 0 else 'D',
                     'banco': 'ITAU', 'conta_bancaria': conta, 'estorno': 'SIM' if 'ESTORNO' in desc.upper() else 'NAO', 'pagina': it['pagina']})
    if recusadas:
        raise ValueError(f'Itaú: {len(recusadas)} linha(s) com colunas ambíguas; leitura bloqueada. Exemplo: página {recusadas[0][0]}, "{recusadas[0][1]}"')
    if not rows:
        raise ValueError('Itaú: nenhuma movimentação reconhecida')
    if falhas:
        raise ValueError(f'Itaú: o saldo diário não fecha com os movimentos lidos em {len(falhas)} dia(s) ({falhas[0]}); leitura bloqueada para não perder lançamento')
    datas = [r['data'] for r in rows]
    fim = saldos[-1] if saldos else None
    avisos = [f'Saldos diários conferidos: {conferidos} de {len(saldos)} dias fecham com o saldo anterior + movimentos lidos.' if abertura
              else 'O extrato não traz o saldo anterior: os saldos diários não puderam ser conferidos linha a linha.']
    if soltas:
        avisos.append(f'{soltas} trecho(s) de texto fora da tabela foram ignorados (cabeçalho, rodapé ou quebra de página).')
    return {'kind': 'bank', 'rows': rows, 'metadata': {
        'bank': 'ITAU', 'compe': '341', 'branch': agencia, 'account': conta, 'company_detected': nome, 'cnpj': cnpj,
        'start': iso(per.group(1)) if per else min(datas), 'end': iso(per.group(2)) if per else max(datas),
        'competences': sorted({d[:7] for d in datas}), 'count': len(rows), 'daily_balances': saldos,
        'saldo_anterior': abertura, 'saldo_final': {'data': fim['data'], 'valor': fim['valor']} if fim else None,
        'netMovement': br(sum((dec(r['valor']) for r in rows), Decimal(0))),
        'reversals': sum(r['estorno'] == 'SIM' for r in rows), 'adapter': 'itau_lancamentos_v1', 'warnings': avisos}}
