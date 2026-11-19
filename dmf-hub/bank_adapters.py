"""Institution-specific native statement readers. Never discard check digits."""
from texto_pt import plur
import hashlib, re, unicodedata
from datetime import datetime
from collections import Counter
from decimal import Decimal

def digits(value):
    return re.sub(r'\D','',str(value or ''))

def account_key(value):
    text=str(value or '').strip()
    # v3.0.112: dígito verificador "X" do Banco do Brasil (conta 457-X) é dígito válido; o resto continua só número
    if not digits(text) or not re.fullmatch(r'[\d.\s/-]+(?:[-\s]?[Xx])?',text):raise ValueError('Conta deve conter somente número e separadores; informe o dígito verificador')
    return digits(text).lstrip('0') or '0'

def name_key(value):
    return re.sub(r'[^A-Z0-9]','',unicodedata.normalize('NFKD',value.upper()).encode('ascii','ignore').decode())

def titular_confere(impresso, cadastrado):
    """'EXATO', 'CORTADO' (v1.9.11: o banco cortou o nome, ex. Santander em 40 caracteres) ou None.

    O corte só vale se o nome impresso for o começo exato da razão social e tiver ao menos 25 letras/números,
    para não confundir empresas de nome parecido."""
    a, b = name_key(impresso), name_key(cadastrado)
    if a and a == b:
        return 'EXATO'
    if len(a) >= 25 and b.startswith(a):
        return 'CORTADO'
    return None

def titular_abreviado(impresso, cadastrado):
    """v3.0.38: nome abreviado pelo banco (CAIXA imprime "RESTAURANTE R DO CUPIM LAURO LTD").
    Cada palavra impressa precisa casar, NA ORDEM, com uma palavra da razão social: igual, a inicial ("R" = RANCHO)
    ou o começo da palavra com ao menos 2 letras ("LTD" = LTDA). O banco pode omitir palavras ("DE FREITAS").
    Exige: a 1ª palavra igual, ao menos 4 palavras inteiras iguais e a última impressa casando com a última da razão
    social (LTDA, ME, EIRELI, S/A...). Só é usado junto com agência e conta conferidas."""
    a = [w for w in name_key_words(impresso).split() if w]
    b = [w for w in name_key_words(cadastrado).split() if w]
    if len(a) < 4 or not b or a[0] != b[0] or len(a) > len(b):
        return False
    j = 0; inteiras = 0; ultimo = -1
    for x in a:
        while j < len(b):
            y = b[j]; j += 1
            if x == y:
                inteiras += 1; ultimo = j - 1; break
            if (len(x) == 1 and y.startswith(x)) or (len(x) >= 2 and y.startswith(x)):
                ultimo = j - 1; break
        else:
            return False
    return inteiras >= 4 and ultimo == len(b) - 1


def name_key_words(value):
    return re.sub(r'[^A-Z0-9 ]', '', unicodedata.normalize('NFKD', str(value or '').upper()).encode('ascii', 'ignore').decode())


class TitularNaoConfere(ValueError):
    """v3.0.95: só o titular (CNPJ ou nome) não confere — a conta, a agência e o banco conferem ou ainda não foram
    checados. O operador pode confirmar na prévia e seguir; conta, agência ou banco diferentes continuam bloqueando."""


def validate_identity(meta, bank, cnpj, name, *, allow_unlinked=False, titular_confirmado=False):
    """Validate bank, account and legal owner; never mistake empty registration for a bad PDF.

    bank = (institution name, optional COMPE, optional branch, optional full account).
    For the explicit account-link preview ONLY, `allow_unlinked` accepts an empty
    account, but never an existing DIFFERENT account.
    """
    def _tit(msg):
        if titular_confirmado:
            return 'CONFIRMADO_PELO_OPERADOR'
        raise TitularNaoConfere(msg)
    from_account = str(meta.get('account') or '').strip()
    saved_account = str(bank[3] or '').strip()
    caixa_op = digits(meta.get('operacao')) if meta.get('bank') == 'CAIXA' else ''
    # v3.0.38: na CAIXA, quem cadastrou só a operação (1292) no número da conta ainda não vinculou a conta: vale como
    # conta sem número (prévia + confirmação explícita do vínculo), nunca como conta conferida
    if caixa_op and saved_account and digits(saved_account).lstrip('0') == caixa_op.lstrip('0'):
        saved_account = ''
    if not from_account:
        raise ValueError('Extrato sem identificação confiável da conta bancária')
    statement_key = account_key(from_account)
    # v3.0.38: CAIXA imprime agência | operação | conta; o cadastro pode ter a conta com a operação na frente (1292...)
    if saved_account and meta.get('bank') == 'CAIXA' and meta.get('operacao') and \
            account_key(saved_account) == (digits(meta['operacao']) + digits(from_account)).lstrip('0'):
        statement_key = account_key(saved_account)
    # v1.9.5: OFX do Itaú traz ACCTID = agência + conta ("8885" + "997869")
    if saved_account and meta.get('bank') == 'OFX' and bank[2] and statement_key == (digits(bank[2]) + digits(saved_account)).lstrip('0'):
        statement_key = account_key(saved_account)
    if saved_account:
        if statement_key != account_key(saved_account):
            raise ValueError(f"Conta diferente: o extrato identifica {from_account}, mas o cadastro selecionado é {saved_account}. Selecione ou cadastre a conta correta.")
    elif not allow_unlinked:
        raise ValueError(f"Cadastro bancário incompleto: o extrato identifica a conta {from_account}, mas a conta selecionada não tem número. Confirme o vínculo exibido na prévia.")
    compe = meta.get('compe') or meta.get('bank_id_ofx')
    registered_compe = digits(bank[1])
    if compe and registered_compe and digits(compe).zfill(3) != registered_compe.zfill(3):
        # v3.0.38: o campo COMPE só aceita 3 dígitos; na CAIXA é comum digitar ali a agência (3462 → "346").
        # Só vale se a conta cadastrada for da CAIXA e o "COMPE" for exatamente o começo da agência do extrato;
        # o vínculo confirmado na prévia grava o COMPE certo (104) e a agência.
        compe_e_agencia = bool(caixa_op and meta.get('branch') and any(k in name_key(str(bank[0])) for k in ('CAIXA', 'CEF'))
                               and len(registered_compe) == 3 and digits(meta['branch']).startswith(registered_compe))
        if not compe_e_agencia:
            raise ValueError(f'Banco do extrato diferente do banco da conta cadastrada (extrato: {meta.get("bank") or ""} {digits(compe).zfill(3)}; '
                             f'cadastro: {bank[0]} {registered_compe}). Confira o COMPE da conta em Configuração › Contas bancárias.')
    # When COMPE was omitted, explicitly compare the institution's recognizable name.
    if not registered_compe and meta.get('bank') and meta['bank'] != 'OFX':
        bank_name = name_key(str(bank[0]))
        pdf_bank = name_key(str(meta['bank']))
        known = {'SANTANDER': ('SANTANDER',), 'BANCODOBRASIL': ('BANCODOBRASIL', 'BB'), 'ITAU': ('ITAU',), 'BRADESCO': ('BRADESCO',),
                 'CAIXA': ('CAIXA', 'CEF'), 'SAFRA': ('SAFRA',),   # v3.0.38
                 'BANCODONORDESTE': ('NORDESTE', 'BNB')}          # v3.0.69
        candidates = known.get(pdf_bank, (pdf_bank,))
        if not any(k in bank_name for k in candidates):
            raise ValueError('Nome da instituição bancária diferente do extrato; selecione outra conta')
    agencia_ok = bool(meta.get('branch') and bank[2] and account_key(meta['branch']) == account_key(bank[2]))
    # v3.0.38: CAIXA imprime "agência | operação | conta"; operação digitada no campo agência também identifica
    if not agencia_ok and caixa_op and bank[2] and digits(bank[2]).lstrip('0') == caixa_op.lstrip('0'):
        agencia_ok = True
    if meta.get('branch') and bank[2] and not agencia_ok:
        raise ValueError('Agência do extrato diferente da conta cadastrada')
    linked = bool(saved_account)
    holder = 'CNPJ' if meta.get('cnpj') else 'NOME_EXATO'
    if meta.get('cnpj'):
        if digits(meta['cnpj']) != digits(cnpj):
            # v1.9.5: filial (mesma raiz de CNPJ) com contabilidade centralizada na matriz, desde que a conta
            # do extrato seja a conta cadastrada (com número) nesta empresa
            if not (linked and len(digits(meta['cnpj'])) == 14 and digits(meta['cnpj'])[:8] == digits(cnpj)[:8]):
                holder = _tit('CNPJ do titular diferente da empresa')
            else:
                holder = 'CNPJ_FILIAL'
    elif meta.get('company_detected'):
        conf = titular_confere(meta['company_detected'], name)
        if not conf and meta.get('nome_abreviado_pelo_banco') and titular_abreviado(meta['company_detected'], name) \
                and ((agencia_ok and (linked or allow_unlinked))
                     or (allow_unlinked and not linked and not str(bank[2] or '').strip())):
            # v3.0.38: CAIXA abrevia ("R DO CUPIM"); só vale com a agência (ou operação) cadastrada igual e a conta
            # igual, ou na prévia/vínculo explícito de conta ainda sem número e sem agência (o operador confirma
            # agência e número do extrato, que ficam gravados; a importação seguinte já exige os dois iguais)
            conf = 'ABREVIADO'
        if not conf:
            holder = _tit(f'Titular do extrato diferente da razão social cadastrada ("{meta["company_detected"]}")')
        if conf == 'CORTADO':
            holder = 'NOME_CORTADO_PELO_BANCO'
        if conf == 'ABREVIADO':
            holder = 'NOME_ABREVIADO_PELO_BANCO'
        # v3.0.38: SAFRA imprime a raiz do CNPJ: se vier, precisa ser a da empresa
        if meta.get('cnpj_raiz') and digits(meta['cnpj_raiz'])[-8:] != digits(cnpj)[:8]:
            holder = _tit('Raiz do CNPJ do extrato diferente da empresa')
    elif linked and ((re.search(r'-[\dXx]$', from_account) and meta.get('branch') and bank[2])
                     or (meta.get('bank') == 'OFX' and len(digits(from_account).lstrip('0')) >= 6)):
        # v1.9.5: o extrato do Bradesco não imprime titular; agência + conta com dígito iguais às da conta
        # cadastrada nesta empresa identificam o titular (OFX: ACCTID completo igual ao da conta cadastrada)
        holder = 'CONTA_CADASTRADA'
    elif meta.get('bank') == 'OFX' and linked and len(digits(from_account).lstrip('0')) >= 4:
        # v1.9.10: OFX nunca traz o titular; conta com número curto igual ao da conta cadastrada nesta empresa basta
        holder = 'CONTA_CADASTRADA'
    elif meta.get('titular_impresso') and not linked and allow_unlinked and \
            name_key_words(meta['titular_impresso']).split()[:1] == name_key_words(name).split()[:1]:
        # v3.0.69: Banco do Brasil abrevia o titular ("TORTARELLI COM DE T L EPP"): na prévia de conta ainda sem número,
        # a 1ª palavra igual à razão social basta para mostrar; o operador confirma o vínculo e a conta fica gravada
        holder = 'VINCULO_A_CONFIRMAR'
    elif meta.get('bank') == 'OFX' and not linked and allow_unlinked:
        # v1.9.10: conta cadastrada ainda sem número — só na prévia; o operador confirma o vínculo e o número fica gravado
        holder = 'VINCULO_A_CONFIRMAR'
    else:
        holder = _tit('Titular não identificado: o arquivo não traz CNPJ nem nome do titular que o Saldovera reconheça')
    return {'account': 'MATCH' if linked else 'VINCULO_PENDENTE',
            'branch': 'MATCH' if meta.get('branch') and bank[2] else 'NAO_CADASTRADA',
            'holder': holder,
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
ITAU_SALDO = re.compile(r'(?i)^SALDO\s+(ANTERIOR|TOTAL\s+DISPON[IÍ]VEL\s+DIA|DO\s+DIA|EM\s+CONTA\s+CORRENTE|MOVIMENTA[ÇC][ÃA]O\s+CONTA|APLIC\.?\s*AUT\.?)\b')
# v3.0.71.1: conta com aplicação automática ("Extrato Unificado"): APL/RES APLIC AUT são transferências entre a conta
# corrente e a aplicação; o saldo da conta é "SALDO MOVIMENTAÇÃO CONTA" e o "SALDO TOTAL DISPONÍVEL DIA" é conta + aplicação.
ITAU_TRANSF_APLIC = re.compile(r'(?i)^(APL|RES)\s+APLIC')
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
    avisos_saldo = []
    seen = Counter()
    corrente = None
    # v3.0.71.1: com aplicação automática há duas provas por dia, as duas obrigatórias:
    #   conta corrente: saldo anterior + todos os movimentos             = SALDO MOVIMENTAÇÃO CONTA
    #   total:          saldo anterior + movimentos exceto APL/RES APLIC  = SALDO TOTAL DISPONÍVEL DIA
    #   e no mesmo dia: SALDO TOTAL DISPONÍVEL DIA = MOVIMENTAÇÃO CONTA + APLIC. AUT.
    # O saldo anterior impresso pode ser o da conta ou o total; a cadeia que não fechar no 1º dia é ancorada no 1º saldo
    # impresso dela (a outra cadeia já conferiu aquele dia), e isso fica dito nos avisos.
    com_aplic = bool(re.search(r'(?im)^\d{2}/\d{2}/\d{4}\s+SALDO\s+MOVIMENTA[ÇC][ÃA]O\s+CONTA', texto))
    total, total_anc, total_pend, conta_ancorada, conf_total, ultimo_aplic = None, False, None, False, 0, None
    no_dia = {}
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
            tipo = m.group(1).upper()
            if com_aplic and tipo != 'ANTERIOR':
                no_dia.setdefault(data, {})[tipo[:5]] = valor
                if tipo.startswith('TOTAL'):
                    if total is not None and total != valor:
                        if not total_anc:            # 1º dia: pode ser que o saldo anterior seja o da conta; decide no MOVIMENTAÇÃO
                            total_pend = (data, total, valor)
                        else:
                            falhas.append(f'{data} (saldo total): calculado {br(total)}, impresso {br(valor)}')
                    elif total is not None:
                        conf_total += 1
                    total_anc = True
                    total = valor
                elif tipo.startswith('MOVIM'):
                    conta_bate = corrente is None or corrente == valor
                    if total_pend and total_pend[0] == data:
                        if conta_bate and not conta_ancorada:
                            avisos_saldo.append(f'O saldo anterior impresso é o da conta corrente; o saldo total (conta + aplicação) foi '
                                                f'ancorado em {data} e conferido dia a dia a partir daí.')
                        else:
                            falhas.append(f'{data} (saldo total): calculado {br(total_pend[1])}, impresso {br(total_pend[2])}')
                    elif not conta_bate:
                        if not conta_ancorada and conf_total:
                            avisos_saldo.append(f'O saldo anterior impresso é o saldo total (conta + aplicação); o saldo da conta corrente '
                                                f'foi ancorado em {data} ({br(valor)}) e conferido dia a dia a partir daí.')
                        else:
                            falhas.append(f'{data} (conta corrente): calculado {br(corrente)}, impresso {br(valor)}')
                    if conta_bate and corrente is not None:
                        conferidos += 1
                    total_pend = None
                    conta_ancorada = True
                    corrente = valor
                    saldos.append({'data': data, 'valor': br(valor), 'pagina': it['pagina']})
                else:
                    ultimo_aplic = {'data': data, 'valor': br(valor)}
                d = no_dia[data]
                if {'TOTAL', 'MOVIM', 'APLIC'} <= set(d) and d['TOTAL'] != d['MOVIM'] + d['APLIC']:
                    falhas.append(f'{data}: saldo total {br(d["TOTAL"])} ≠ conta {br(d["MOVIM"])} + aplicação {br(d["APLIC"])}')
                continue
            if tipo == 'ANTERIOR':
                abertura = {'data': data, 'valor': br(valor)}; corrente = valor; total = valor
            else:
                saldos.append({'data': data, 'valor': br(valor), 'pagina': it['pagina']})
                if m.group(1).upper().startswith('EM') and corrente is not None and corrente != valor:
                    # v1.9.5: "SALDO EM CONTA CORRENTE" é o saldo do instante da emissão (extrato tirado no meio do
                    # dia, pode incluir rendimento ainda não lançado); não é saldo de fechamento do dia.
                    avisos_saldo.append(f'Saldo "em conta corrente" de {data} ({br(valor)}) difere do calculado ({br(corrente)}): '
                                        'é o saldo do momento em que o extrato foi tirado, não o fechamento do dia.')
                    saldos[-1]['valor'] = br(corrente)
                    continue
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
        if com_aplic and total is not None and not ITAU_TRANSF_APLIC.match(lanc):
            total += valor
        desc = lanc if not razao or razao.upper() in lanc.upper() else f'{lanc} - {razao}'
        fp = hashlib.sha256(f'{account_key(conta)}|{data}|{desc}|{valor}'.encode()).hexdigest(); seen[fp] += 1
        rows.append({'data': data, 'descricao': desc, 'favorecido': razao or re.sub(r'^(?:PIX (?:RECEBIDO|ENVIADO)|TED(?: RECEBIDA| ENVIADA)?)\s*', '', lanc, flags=re.I),
                     'cnpj_cpf': doc, 'valor': br(valor), 'referencia': f'{fp}:{seen[fp]}', 'natureza': 'C' if valor > 0 else 'D',
                     'banco': 'ITAU', 'conta_bancaria': conta, 'estorno': 'SIM' if 'ESTORNO' in desc.upper() else 'NAO', 'pagina': it['pagina']})
    # v3.0.179: linha não entendida só bloqueia quando não há prova de saldo (sem saldo anterior) ou quando o saldo não fecha
    if recusadas and not (abertura and conferidos and not falhas):
        raise ValueError(f'Itaú: {plur(len(recusadas), "linha", "linhas")} com colunas ambíguas'
                         + (' e o saldo diário não fecha' if falhas else ' e o extrato não traz saldo anterior para provar que nada faltou')
                         + f'; leitura bloqueada. Exemplo: página {recusadas[0][0]}, "{recusadas[0][1]}"')
    if not rows:
        raise ValueError('Itaú: nenhuma movimentação reconhecida')
    if falhas:
        raise ValueError(f'Itaú: o saldo diário não fecha com os movimentos lidos em {plur(len(falhas), "dia", "dias")} ({falhas[0]}); leitura bloqueada para não perder lançamento')
    datas = [r['data'] for r in rows]
    fim = saldos[-1] if saldos else None
    avisos = [f'Saldos diários conferidos: {conferidos} de {len(saldos)} dias fecham com o saldo anterior + movimentos lidos.' if abertura
              else 'O extrato não traz o saldo anterior: os saldos diários não puderam ser conferidos linha a linha.']
    if com_aplic:
        avisos.append(f'Conta com aplicação automática: o saldo da conta corrente é o "SALDO MOVIMENTAÇÃO CONTA"; o saldo total '
                      f'(conta + aplicação) também foi conferido em {plur(conf_total, "dia", "dias")}. APL/RES APLIC AUT são transferências para a aplicação.'
                      + (f' Saldo em aplicação automática em {ultimo_aplic["data"][8:]}/{ultimo_aplic["data"][5:7]}/{ultimo_aplic["data"][:4]}: '
                         f'{ultimo_aplic["valor"]} (confira com a conta de aplicação no balancete).' if ultimo_aplic else ''))
    avisos += avisos_saldo
    if recusadas:
        avisos.append(f'ATENÇÃO: {plur(len(recusadas), "linha não entendida ficou", "linhas não entendidas ficaram")} fora (página {recusadas[0][0]}: '
                      f'"{recusadas[0][1]}"). Os saldos diários fecham sem ela, então nenhum lançamento ficou de fora: confira a prévia e siga se estiver certo.')
    if soltas:
        avisos.append(f'{plur(soltas, "trecho", "trechos")} de texto fora da tabela foram ignorados (cabeçalho, rodapé ou quebra de página).')
    return {'kind': 'bank', 'rows': rows, 'metadata': {
        'bank': 'ITAU', 'compe': '341', 'branch': agencia, 'account': conta, 'company_detected': nome, 'cnpj': cnpj,
        'start': iso(per.group(1)) if per else min(datas), 'end': iso(per.group(2)) if per else max(datas),
        'competences': sorted({d[:7] for d in datas}), 'count': len(rows), 'daily_balances': saldos,
        'saldo_anterior': abertura, 'saldo_final': {'data': fim['data'], 'valor': fim['valor']} if fim else None,
        'netMovement': br(sum((dec(r['valor']) for r in rows), Decimal(0))),
        'reversals': sum(r['estorno'] == 'SIM' for r in rows), 'adapter': 'itau_lancamentos_v1', 'warnings': avisos}}


# ---------------------------------------------------------------------------------------------
# v1.9.5 — Bradesco Net Empresa: "Extrato de: Ag: 7914 | CC: 0000045-0 | Entre dd/mm/aaaa e dd/mm/aaaa"
# Colunas: Data | Lançamento | Dcto. | Crédito (R$) | Débito (R$) | Saldo (R$). O histórico quebra em uma
# linha acima e outra abaixo da linha do valor; a data só aparece no 1º lançamento do dia.
# Prova de leitura completa: cada linha tem o saldo impresso; saldo anterior + valor = saldo da linha,
# linha a linha. Qualquer diferença bloqueia a importação. Depois da linha "Total" vêm "Últimos
# Lançamentos" (dias seguintes à emissão) e "Saldos Invest Fácil": nada disso entra.
# ---------------------------------------------------------------------------------------------
_BR_MONEY = re.compile(r'-?\d{1,3}(?:\.\d{3})*,\d{2}')
_BR_DATE = re.compile(r'\d{2}/\d{2}/\d{4}')


def is_bradesco_extrato(text):
    t = text.upper()
    return 'EXTRATO DE: AG:' in t and '| CC:' in t and ('DCTO.' in t or 'NÃO HÁ LANÇAMENTOS' in t)


def bradesco_extrato(raw):
    import io
    import pdfplumber
    from hub_imports import dec, br
    with pdfplumber.open(io.BytesIO(raw)) as pdf:
        texto = '\n'.join(p.extract_text() or '' for p in pdf.pages)
        paginas = []
        for p in pdf.pages:
            linhas = []
            for w in sorted(p.extract_words(x_tolerance=2, y_tolerance=2), key=lambda a: (a['top'], a['x0'])):
                if linhas and abs(linhas[-1]['top'] - w['top']) <= 2:
                    linhas[-1]['w'].append(w)
                else:
                    linhas.append({'top': w['top'], 'w': [w]})
            for ln in linhas:
                ln['w'].sort(key=lambda a: a['x0'])
                ln['t'] = ' '.join(a['text'] for a in ln['w'])
            paginas.append(linhas)
    cab = re.search(r'Extrato de:\s*Ag:\s*(\d+)\s*\|\s*CC:\s*([\d.]+-[\dXx])\s*\|\s*Entre\s*(\d{2}/\d{2}/\d{4})\s*e\s*(\d{2}/\d{2}/\d{4})', texto)
    if not cab:
        raise ValueError('Bradesco: cabeçalho "Extrato de: Ag | CC | Entre" não encontrado')
    agencia, conta = cab.group(1), cab.group(2)
    iso = lambda d: datetime.strptime(d, '%d/%m/%Y').strftime('%Y-%m-%d')
    # posição das colunas pelo cabeçalho (lado direito do "(R$)")
    col = None
    for ln in paginas[0]:
        if ln['t'].startswith('Data Lançamento') or ('Dcto.' in ln['t'] and 'Saldo' in ln['t']):
            ws = ln['w']
            rs = [w for w in ws if w['text'] == '(R$)']
            dc = next((w for w in ws if w['text'].startswith('Dcto')), None)
            if len(rs) >= 3 and dc:
                col = {'cred': rs[-3]['x1'], 'deb': rs[-2]['x1'], 'saldo': rs[-1]['x1'], 'doc': dc['x0'], 'desc': 95}
            break
    if not col:
        if re.search(r'(?i)Não há lançamentos para este tipo de extrato', texto.split('Últimos Lançamentos')[0]):
            raise ValueError(f'Bradesco: a conta {conta} não teve movimentação no período (o extrato diz "Não há lançamentos"). Não é preciso importar.')
        raise ValueError('Bradesco: cabeçalho das colunas não encontrado')

    def coluna(w):
        if not _BR_MONEY.fullmatch(w['text']):
            return None
        d = {k: abs(w['x1'] - col[k]) for k in ('cred', 'deb', 'saldo')}
        k = min(d, key=d.get)
        return k if d[k] <= 12 else None

    itens, fim, total = [], False, None
    for pagina, linhas in enumerate(paginas, 1):
        if fim:
            break
        ancoras, soltas = [], []
        for ln in linhas:
            if re.match(r'(?i)^(Total)\b', ln['t']) and ln['w'][0]['x0'] < col['desc']:
                vals = [w for w in ln['w'] if coluna(w)]
                total = {coluna(w): dec(w['text']) for w in vals}
                fim = True
                break
            if re.search(r'(?i)últimos lançamentos|saldos invest', ln['t']):
                fim = True
                break
            vals = [w for w in ln['w'] if coluna(w)]
            if any(coluna(w) == 'saldo' for w in vals):
                ancoras.append({'ln': ln, 'vals': vals, 'pagina': pagina, 'desc': []})
            else:
                soltas.append(ln)
        for ln in soltas:
            desc = [w for w in ln['w'] if col['desc'] <= w['x0'] < col['doc'] - 4]
            if not desc:
                continue
            if not ancoras:
                if itens:
                    itens[-1]['desc'].append((ln['top'] + 1000, desc))
                continue
            perto = min(ancoras, key=lambda a: abs(a['ln']['top'] - ln['top']))
            if abs(perto['ln']['top'] - ln['top']) <= 8:
                perto['desc'].append((ln['top'], desc))
            elif ln['top'] < ancoras[0]['ln']['top'] and itens:
                itens[-1]['desc'].append((ln['top'] + 1000, desc))  # continuação da página anterior
        for a in ancoras:
            a['desc'].append((a['ln']['top'], [w for w in a['ln']['w'] if col['desc'] <= w['x0'] < col['doc'] - 4]))
            itens.append(a)
    if not itens:
        raise ValueError('Bradesco: nenhuma movimentação reconhecida')

    rows, saldos, falhas, abertura, corrente, data = [], [], [], None, None, None
    seen = Counter()
    ambiguas = []
    for it in itens:
        ln = it['ln']
        dw = next((w['text'] for w in ln['w'] if w['x0'] < col['desc'] and _BR_DATE.fullmatch(w['text'])), None)
        if dw:
            data = iso(dw)
        partes = [' '.join(w['text'] for w in ws) for _, ws in sorted(it['desc'], key=lambda d: d[0]) if ws]
        desc = re.sub(r'\s+', ' ', ' '.join(partes)).strip()
        doc = next((w['text'] for w in ln['w'] if abs(w['x0'] - col['doc']) <= 12 and w['text'].isdigit()), '')
        saldo = dec(next(w['text'] for w in it['vals'] if coluna(w) == 'saldo'))
        if re.match(r'(?i)^SALDO ANTERIOR', desc):
            abertura = {'data': data, 'valor': br(saldo)}; corrente = saldo
            continue
        mov = [w for w in it['vals'] if coluna(w) in ('cred', 'deb')]
        if len(mov) != 1 or data is None:
            # v3.0.179: a linha fica de fora; se ela tinha valor, o saldo da linha seguinte não fecha e aí sim bloqueia
            ambiguas.append((it['pagina'], desc[:60]))
            continue
        valor = dec(mov[0]['text'])
        if coluna(mov[0]) == 'deb' and valor > 0:
            valor = -valor
        if corrente is not None and corrente + valor != saldo:
            falhas.append(f'{data} "{desc[:40]}": saldo anterior {br(corrente)} + {br(valor)} ≠ {br(saldo)}')
        corrente = saldo
        saldos.append({'data': data, 'valor': br(saldo), 'pagina': it['pagina']})
        fav = ''
        if len(partes) > 1:
            fav = re.sub(r'^(?:REMET\.|REM:\s*|DEST\.|DES:\s*)', '', partes[-1], flags=re.I)
            fav = re.sub(r'\s+\d{2}/\d{2}$', '', fav).strip()
        fp = hashlib.sha256(f'{data}|{desc}|{doc}|{valor}'.encode()).hexdigest()[:20]
        seen[fp] += 1
        rows.append({'data': data, 'descricao': desc, 'favorecido': fav, 'documento': doc, 'valor': br(valor),
                     'referencia': f'{fp}:{seen[fp]}', 'natureza': 'C' if valor > 0 else 'D', 'banco': 'BRADESCO',
                     'conta_bancaria': conta, 'estorno': 'SIM' if 'ESTORNO' in desc.upper() else 'NAO', 'pagina': it['pagina']})
    if falhas:
        raise ValueError(f'Bradesco: o saldo não fecha linha a linha em {plur(len(falhas), "ponto", "pontos")} ({falhas[0]}); leitura bloqueada para não perder lançamento')
    if not rows:
        raise ValueError('Bradesco: o extrato não tem movimentação no período')
    mov_total = sum((dec(r['valor']) for r in rows), Decimal(0))
    avisos = ['Saldo conferido linha a linha: saldo anterior + cada lançamento = saldo impresso.' if abertura
              else 'O extrato não traz o saldo anterior: a primeira linha não pôde ser conferida.']
    if ambiguas:
        avisos.append(f'ATENÇÃO: {plur(len(ambiguas), "linha não entendida ficou", "linhas não entendidas ficaram")} fora (página {ambiguas[0][0]}: '
                      f'"{ambiguas[0][1]}"). O saldo fecha linha a linha sem ela: confira a prévia e siga se estiver certo.')
    if total:
        c = sum((dec(r['valor']) for r in rows if dec(r['valor']) > 0), Decimal(0))
        d = sum((dec(r['valor']) for r in rows if dec(r['valor']) < 0), Decimal(0))
        if total.get('cred') is not None and total['cred'] != c or total.get('deb') is not None and -abs(total['deb']) != d:
            raise ValueError(f'Bradesco: total impresso (créditos {br(total.get("cred", 0))}, débitos {br(total.get("deb", 0))}) '
                             f'difere do lido (créditos {br(c)}, débitos {br(d)}); leitura bloqueada')
        avisos.append('Totais de créditos e débitos conferem com a linha "Total" do extrato.')
    if re.search(r'(?i)últimos lançamentos', texto):
        avisos.append('A seção "Últimos Lançamentos" (dias após o período) foi ignorada; só o período do extrato entra.')
    fim_s = saldos[-1]
    return {'kind': 'bank', 'rows': rows, 'metadata': {
        'bank': 'BRADESCO', 'compe': '237', 'branch': agencia, 'account': conta, 'company_detected': '', 'cnpj': '',
        'start': iso(cab.group(3)), 'end': iso(cab.group(4)), 'competences': sorted({r['data'][:7] for r in rows}),
        'count': len(rows), 'daily_balances': saldos, 'saldo_anterior': abertura,
        'saldo_final': {'data': iso(cab.group(4)), 'valor': fim_s['valor']}, 'netMovement': br(mov_total),
        'reversals': sum(r['estorno'] == 'SIM' for r in rows), 'adapter': 'bradesco_extrato_v1', 'warnings': avisos}}


# ---------------------------------------------------------------------------------------------
# v1.9.11 — Santander Empresas (app/portal novo): cabeçalho "Santander Empresas", "<TITULAR> Agência: N Conta: N",
# "Períodos: dd/mm/aaaa a dd/mm/aaaa" e colunas Data | Histórico | Documento | Valor (R$) | Saldo (R$).
# O extrato vem do mais novo para o mais antigo; o histórico quebra em uma linha acima e outra abaixo da data
# (e às vezes continua no topo da página seguinte). O nome do titular sai cortado em 40 caracteres.
# Prova de leitura completa: cada linha tem o saldo impresso; em ordem cronológica, saldo anterior + valor =
# saldo da linha, linha a linha. Qualquer diferença bloqueia a importação. O quadro "Saldo / Posição em"
# do fim (saldo de hoje, ContaMax, limites) não entra.
# ---------------------------------------------------------------------------------------------
_SE_FIM = re.compile(r'(?i)^(Saldo de ContaMax|Saldo Dispon[ií]vel\s+-?[\d.]+,\d{2}|Saldo$|Posição em|Entenda a composição)')


def is_santander_empresas(text):
    t = re.sub(r'\s+', '', text.upper())
    return ('SANTANDEREMPRESAS' in t and 'PERÍODOS:' in t and 'HISTÓRICO' in t and 'DOCUMENTO' in t
            and 'VALOR(R$)' in t and 'SALDO(R$)' in t)


def santander_empresas(raw):
    import io
    import pdfplumber
    from hub_imports import dec, br
    with pdfplumber.open(io.BytesIO(raw)) as pdf:
        texto = '\n'.join(p.extract_text() or '' for p in pdf.pages)
        paginas = []
        for p in pdf.pages:
            linhas = []
            for w in sorted(p.extract_words(x_tolerance=2, y_tolerance=2), key=lambda a: (round(a['top']), a['x0'])):
                if linhas and abs(linhas[-1]['top'] - w['top']) <= 2:
                    linhas[-1]['w'].append(w)
                else:
                    linhas.append({'top': w['top'], 'w': [w]})
            for ln in linhas:
                ln['w'].sort(key=lambda a: a['x0'])
                ln['t'] = ' '.join(a['text'] for a in ln['w'])
            paginas.append(linhas)
    cab = re.search(r'(?m)^(.+?)\s+Ag[eê]ncia:\s*([\d.-]+)\s+Conta:\s*([\d.-]+)\s*$', texto)
    if not cab:
        raise ValueError('Santander Empresas: cabeçalho titular/agência/conta não encontrado')
    nome, agencia, conta = cab.group(1).strip(), cab.group(2), cab.group(3)
    for outra in re.findall(r'Ag[eê]ncia:\s*([\d.-]+)\s+Conta:\s*([\d.-]+)', texto):
        if account_key(outra[0]) != account_key(agencia) or account_key(outra[1]) != account_key(conta):
            raise ValueError('Santander Empresas: o PDF mistura contas bancárias')
    per = re.search(r'Per[ií]odos?:\s*(\d{2}/\d{2}/\d{4})\s*a\s*(\d{2}/\d{2}/\d{4})', texto)
    iso = lambda d: datetime.strptime(d, '%d/%m/%Y').strftime('%Y-%m-%d')
    col, cab_pag, cab_top = None, None, None
    for pi, linhas in enumerate(paginas):
        for ln in linhas:
            if ln['t'].startswith('Data Histórico') and 'Documento' in ln['t']:
                ws = ln['w']
                rs = [w for w in ws if w['text'].endswith('(R$)')]
                h = next(w for w in ws if w['text'] == 'Histórico')
                d = next(w for w in ws if w['text'] == 'Documento')
                if len(rs) >= 2:
                    col = {'desc': h['x0'] - 6, 'doc': d['x0'] - 10, 'valor': rs[-2]['x1'], 'saldo': rs[-1]['x1']}
                    cab_pag, cab_top = pi, ln['top']
                break
        if col:
            break
    if not col:
        raise ValueError('Santander Empresas: cabeçalho das colunas (Data | Histórico | Documento | Valor | Saldo) não encontrado')

    def coluna(w):
        if not _BR_MONEY.fullmatch(w['text']):
            return None
        dist = {k: abs(w['x1'] - col[k]) for k in ('valor', 'saldo')}
        k = min(dist, key=dist.get)
        return k if dist[k] <= 14 else None

    def trecho(ln):
        return [w for w in ln['w'] if col['desc'] <= w['x0'] < col['doc']]

    itens, soltos, fim = [], [], False
    for pagina, linhas in enumerate(paginas, 1):
        if fim or pagina - 1 < cab_pag:
            continue
        ancoras, resto = [], []
        for ln in linhas:
            if pagina - 1 == cab_pag and ln['top'] <= cab_top:
                continue
            if _SE_FIM.match(ln['t']):
                fim = True
                break
            dw = ln['w'][0]
            if dw['x0'] < col['desc'] and _BR_DATE.fullmatch(dw['text']):
                ancoras.append({'ln': ln, 'pagina': pagina, 'desc': [], 'data': iso(dw['text'])})
            elif trecho(ln):
                resto.append(ln)
        for ln in resto:
            if ancoras:
                perto = min(ancoras, key=lambda a: abs(a['ln']['top'] - ln['top']))
                if abs(perto['ln']['top'] - ln['top']) <= 10:
                    perto['desc'].append((ln['top'], trecho(ln)))
                    continue
                if ln['top'] < ancoras[0]['ln']['top'] and itens:
                    itens[-1]['desc'].append((ln['top'] + 10000, trecho(ln)))  # continuação da página anterior
                    continue
            elif itens:
                itens[-1]['desc'].append((ln['top'] + 10000, trecho(ln)))
                continue
            soltos.append((pagina, ln['t'][:60]))
        for a in ancoras:
            a['desc'].append((a['ln']['top'], trecho(a['ln'])))
            itens.append(a)
    # v3.0.179: só a prova de saldo bloqueia. Texto solto, linha não entendida, sinal de Pix e ordem das datas viram
    #   ATENÇÃO na prévia quando o saldo fecha linha a linha (se faltasse um lançamento, o saldo não fecharia).
    atencao = []
    if soltos:
        atencao.append(f'{plur(len(soltos), "trecho", "trechos")} de histórico sem lançamento correspondente (página {soltos[0][0]}: "{soltos[0][1]}")')
    if not itens:
        raise ValueError('Santander Empresas: nenhuma movimentação reconhecida')

    lidos, recusadas = [], []
    for it in itens:
        ln = it['ln']
        partes = [' '.join(w['text'] for w in ws) for _, ws in sorted(it['desc'], key=lambda d: d[0]) if ws]
        desc = re.sub(r'\s+', ' ', ' '.join(partes)).strip()
        vals = [w for w in ln['w'] if coluna(w)]
        v = [w for w in vals if coluna(w) == 'valor']
        s = [w for w in vals if coluna(w) == 'saldo']
        if len(v) != 1 or len(s) != 1 or not desc:
            recusadas.append((it['pagina'], f'{it["data"]} {desc}'[:60])); continue
        valor = dec(v[0]['text'])
        # v3.0.166: linha de valor zero (ex.: "Abertura 0,00 0,00" da conta nova) não é lançamento; entra só na prova de saldo
        if valor == 0 and not re.search(r'(?i)^(abertura|saldo|encerramento)\b', desc):
            recusadas.append((it['pagina'], f'{it["data"]} {desc} valor zero'[:60])); continue
        doc = next((w['text'] for w in ln['w'] if col['doc'] <= w['x0'] and w['x1'] < col['valor'] - 40 and w['text'].isdigit()), '')
        if ('pix enviado' in desc.lower() and valor > 0) or ('pix recebido' in desc.lower() and valor < 0):
            atencao.append(f'sinal do Pix diferente do esperado na página {it["pagina"]} ("{desc[:50]}"): confira o valor')
        lidos.append({'data': it['data'], 'desc': desc, 'doc': doc, 'valor': valor, 'saldo': dec(s[0]['text']), 'pagina': it['pagina']})
    if recusadas:
        atencao.append(f'{plur(len(recusadas), "linha não entendida ficou", "linhas não entendidas ficaram")} fora (página {recusadas[0][0]}: "{recusadas[0][1]}")')
    if not lidos:
        raise ValueError('Santander Empresas: nenhuma movimentação reconhecida')

    def falhas_em(seq):
        return [f'{b["data"]} "{b["desc"][:40]}": saldo anterior {br(a["saldo"])} + {br(b["valor"])} ≠ {br(b["saldo"])}'
                for a, b in zip(seq, seq[1:]) if a['saldo'] + b['valor'] != b['saldo']]
    # O Santander imprime do mais novo para o mais antigo; aceita também a ordem crescente.
    candidatas = [list(reversed(lidos)), lidos] if lidos[0]['data'] >= lidos[-1]['data'] else [lidos, list(reversed(lidos))]
    cron, falhas = None, None
    for seq in candidatas:
        f = falhas_em(seq)
        if falhas is None or len(f) < len(falhas):
            cron, falhas = seq, f
        if not f:
            break
    if falhas:
        raise ValueError(f'Santander Empresas: o saldo não fecha linha a linha em {plur(len(falhas), "ponto", "pontos")} ({falhas[0]}); '
                         'leitura bloqueada para não perder lançamento'
                         + (f'. Também: {"; ".join(atencao[:2])}' if atencao else ''))
    if any(a['data'] > b['data'] for a, b in zip(cron, cron[1:])):
        atencao.append('há datas fora de ordem no extrato')

    rows, seen, por_dia = [], Counter(), {}
    zeradas = [r for r in cron if r['valor'] == 0]
    for r in cron:
        if r['valor'] == 0:
            por_dia[r['data']] = r['saldo']
            continue
        desc = r['desc']
        resto_desc = re.sub(r'(?i)^(?:Pix (?:Enviado|Recebido)|Ted (?:Enviada|Recebida)|Pagamento De Boleto(?: Outros Bancos)?|'
                            r'Pagamento Cartao De (?:Debito|Credito)|Pagamento Darf Em Canais(?: INTERNET)?)\s*', '', desc).strip()
        doc_fav = resto_desc if re.fullmatch(r'\d{11}|\d{14}', resto_desc) else ''
        fav = '' if doc_fav else re.sub(r'^\d{1,10}\s+', '', resto_desc)
        fp = hashlib.sha256(f'{account_key(conta)}|{r["data"]}|{desc}|{r["valor"]}|{r["saldo"]}'.encode()).hexdigest()
        seen[fp] += 1
        rows.append({'data': r['data'], 'descricao': desc, 'favorecido': fav, 'cnpj_cpf': doc_fav, 'documento': r['doc'],
                     'valor': br(r['valor']), 'referencia': f'{fp}:{seen[fp]}', 'natureza': 'C' if r['valor'] > 0 else 'D',
                     'banco': 'SANTANDER', 'conta_bancaria': conta, 'estorno': 'SIM' if 'ESTORNO' in desc.upper() else 'NAO',
                     'pagina': r['pagina']})
        por_dia[r['data']] = r['saldo']
    inicio = iso(per.group(1)) if per else cron[0]['data']
    final = iso(per.group(2)) if per else cron[-1]['data']
    abertura = cron[0]['saldo'] - cron[0]['valor']
    avisos = [f'Saldo conferido linha a linha ({len(rows)} lançamentos): saldo anterior + cada lançamento = saldo impresso.',
              'Extrato impresso do mais novo para o mais antigo: os lançamentos foram colocados em ordem cronológica.']
    if len(nome) >= 40:
        avisos.append(f'O Santander imprime o titular cortado em 40 caracteres ("{nome}").')
    if fim:
        avisos.append('O quadro "Saldo / Posição em" do fim do extrato (saldo de hoje, ContaMax, limites) foi ignorado.')
    if atencao:
        avisos.append('ATENÇÃO: ' + '; '.join(atencao) + '. O saldo fecha linha a linha, então nenhum lançamento ficou de fora: '
                      'confira a prévia e siga se estiver certo.')
    if zeradas:
        avisos.append(f'{plur(len(zeradas), "linha sem valor ficou", "linhas sem valor ficaram")} fora dos lançamentos '
                      f'({"; ".join(dict.fromkeys(z["data"][8:] + "/" + z["data"][5:7] + " " + z["desc"][:30] for z in zeradas))}): '
                      + ('não movimenta o saldo.' if len(zeradas) == 1 else 'não movimentam o saldo.'))
    return {'kind': 'bank', 'rows': rows, 'metadata': {
        'bank': 'SANTANDER', 'compe': '033', 'branch': agencia, 'account': conta, 'company_detected': nome, 'cnpj': '',
        'start': inicio, 'end': final, 'competences': sorted({r['data'][:7] for r in rows}), 'count': len(rows),
        'daily_balances': [{'data': d, 'valor': br(v)} for d, v in sorted(por_dia.items())],
        'saldo_anterior': {'data': inicio, 'valor': br(abertura)},
        'saldo_final': {'data': final, 'valor': br(cron[-1]['saldo'])},
        'netMovement': br(sum((r['valor'] for r in cron), Decimal(0))),
        'reversals': sum(r['estorno'] == 'SIM' for r in rows), 'adapter': 'santander_empresas_v1', 'warnings': avisos}}
