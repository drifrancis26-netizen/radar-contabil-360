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
        known = {'SANTANDER': ('SANTANDER',), 'BANCODOBRASIL': ('BANCODOBRASIL', 'BB')}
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
