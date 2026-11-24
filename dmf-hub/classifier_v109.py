"""Motor contábil v1.0.9: sugere a CONTRAPARTIDA de cada movimento do extrato.

Função pura (sem banco de dados, sem rede), para ser testada isoladamente.
Ordem das camadas — a primeira que decide vence:

  1. GRUPO          pessoa do movimento é empresa do grupo cadastrada → conta própria dela
  2. TRANSFERENCIA  o mesmo valor sai de um banco e entra em outro banco da empresa na
                    mesma data (exige os dois extratos) → conta transitória parametrizada
  3. CLIENTE        entrada no banco + pessoa consta nas notas de SAÍDA do sistema contábil
     FORNECEDOR     saída no banco + pessoa consta nas notas de ENTRADA do sistema contábil
                    → conta única parametrizada ou conta analítica da exceção cadastrada
  4. REGRA          histórico contém todas as palavras de uma regra da empresa
  5. MEMORIA        (v1.9) o mesmo histórico, no mesmo sentido, já foi aprovado em outro extrato
                    desta empresa sempre com a mesma conta → sugere essa conta (precisa de clique)
  6. PENDENTE       nada decidiu: o operador escolhe a conta (e pode virar regra)

Cada sugestão traz o motivo e a confiança. NADA é aprovado aqui: a aprovação é humana
e a exportação só leva lançamentos aprovados.
"""
from __future__ import annotations
from texto_pt import plur
import functools
import re
import unicodedata
from decimal import Decimal

PREFIXOS = re.compile(r'^(PIX|TED|DOC|TEF|TRANSF(ERENCIA)?|PAGAMENTO|PAG|PGTO|BOLETO|DEPOSITO|DEP)'
                      r'( (ENVIAD[OA]|RECEBID[OA]|PAGO|PAGA|EFETUAD[OA]|AGENDAD[OA]|EMITID[OA]))?( (DE|PARA|A))?\s+')
GENERICAS = {'LTDA', 'EIRELI', 'ME', 'EPP', 'SA', 'S', 'A', 'DE', 'DA', 'DO', 'DOS', 'DAS', 'E',
             'COMERCIO', 'INDUSTRIA', 'SERVICOS', 'TRANSPORTES', 'TRANSP', 'LTD'}


_GENERICAS_INICIO = {'COMERCIAL', 'COMERCIO', 'DISTRIBUIDORA', 'DISTRIBUIDOR', 'INDUSTRIA', 'INDUSTRIAL', 'MERCADO', 'MERCADORIA',
                     'ATACADAO', 'ATACADO', 'SUPERMERCADO', 'SERVICOS', 'EMPRESA', 'GRUPO', 'AUTO', 'POSTO', 'FARMACIA', 'PADARIA',
                     'PANIFICADORA', 'RESTAURANTE', 'TRANSPORTES', 'TRANSPORTADORA', 'CONSTRUTORA', 'CENTRO', 'CASA', 'BANCO',
                     'FUNDO', 'ASSOCIACAO', 'INSTITUTO', 'CLINICA', 'LOJA', 'LOJAS', 'MARIA', 'JOSE', 'ANTONIO', 'JOAO', 'CARLOS',
                     'PAULO', 'PEDRO', 'FRANCISCO', 'LUCAS', 'MARCOS', 'BRASIL', 'BAHIA', 'NACIONAL', 'NORDESTE', 'SALVADOR', 'IMPORTADORA'}
_NAO_ALNUM = re.compile(r'[^A-Z0-9 ]')
_ESPACOS = re.compile(r'\s+')


def norm(s):
    return _norm_txt(str(s or ''))


@functools.lru_cache(maxsize=65536)
def _norm_txt(s):
    # v1.9.10: função pura chamada dezenas de milhares de vezes por cálculo do motor
    s = unicodedata.normalize('NFKD', s.upper()).encode('ascii', 'ignore').decode()
    return _ESPACOS.sub(' ', _NAO_ALNUM.sub(' ', s)).strip()


def digits(s):
    return re.sub(r'\D', '', str(s or ''))


def cents(v):
    s = str(v).strip().replace(' ', '')
    if ',' in s:
        s = s.replace('.', '').replace(',', '.')
    return int((Decimal(s) * 100).to_integral_value())


def nome_do_extrato(desc):
    """'Pix Enviado RUDI GERTZ' -> 'RUDI GERTZ'; mantém o texto se não houver prefixo."""
    n = norm(desc)
    m = PREFIXOS.match(n)
    return n[m.end():].strip() if m else n


# v3.0.36: históricos de banco que trazem o nome depois de um texto fixo (Bradesco e afins).
#   Só alimenta a busca de cliente/fornecedor; a chave da memória continua a mesma.
_COM_NOME = re.compile(r'^(?:PAGTO ELETRON(?:ICO)? COBRANCA|PAGAMENTO (?:DE )?(?:BOLETO|TITULO|COBRANCA)'
                       r'|(?:TRANSFERENCIA PIX|PIX QR CODE (?:DINAMICO|ESTATICO)|PIX) (?:DES|REM)'
                       r'|TED DIF TITUL CC H ?BANK DEST|TED D CC H ?BANK DEST|TRANSF CC PARA CC PJ|TRANSF CC PARA CC PF)\s+(.+?)(?:\s+\d{2}\s+\d{2})?$')


def nome_do_historico(desc):
    m = _COM_NOME.match(norm(desc))
    return m.group(1).strip() if m and len(m.group(1).strip()) >= 3 else ''


def chave_memoria(desc, positivo):
    """Chave da memória de aprovações: sentido + nome/histórico do extrato sem números
    ('Pix Enviado RUDI GERTZ 123' e 'PIX ENVIADO RUDI GERTZ' dão a mesma chave)."""
    toks = [t for t in nome_do_extrato(desc).split() if not any(ch.isdigit() for ch in t) and len(t) > 1]
    k = ' '.join(toks)
    return (('+' if positivo else '-') + k) if len(k) >= 4 else ''


def chave_pessoa(mov, positivo):
    """v3.0.129: chave da memória pela PESSOA do movimento (CPF/CNPJ do extrato; sem ele, o favorecido): o mesmo
    histórico genérico ('TRANSF.RECEBIDA - PIX SICOOB') serve a várias pessoas; a pessoa decide a conta."""
    doc = digits(mov.get('cnpj_cpf')) or doc_do_historico(mov.get('descricao', ''))
    sinal = '+' if positivo else '-'
    if len(doc) in (11, 14):
        return 'P' + sinal + doc
    fav = norm(mov.get('favorecido'))
    return ('N' + sinal + fav[:60]) if len(fav) >= 4 else ''


def _tokens(n):
    return [t for t in n.split() if t not in GENERICAS and len(t) > 1]


def mesmo_nome(a, b):
    """Compara nomes tolerando truncamento do financeiro ('INDUSTRIA DE ALIMENTOS GUA')."""
    a, b = norm(a), norm(b)
    if not a or not b or a.isdigit() or b.isdigit():
        return False
    if a == b:
        return True
    curto, longo = (a, b) if len(a) <= len(b) else (b, a)
    if len(curto) >= 10 and longo.startswith(curto):
        return True
    ta, tb = set(_tokens(a)), set(_tokens(b))
    if len(ta) >= 2 and len(tb) >= 2:
        comum = ta & tb
        return len(comum) >= 2 and len(comum) / min(len(ta), len(tb)) >= 0.75
    return False


def cnpj_valido(d):
    d = digits(d)
    if len(d) != 14 or d == d[0] * 14:
        return False
    def dv(base, pesos):
        r = sum(int(a) * b for a, b in zip(base, pesos)) % 11
        return '0' if r < 2 else str(11 - r)
    p1 = [5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]
    return d[12] == dv(d[:12], p1) and d[13] == dv(d[:13], [6] + p1)


def doc_do_historico(desc):
    """v3.0.120: CNPJ (formatado, com espaço no lugar da barra, ou 14 dígitos com dígito verificador certo) ou CPF
    formatado escrito no histórico do banco."""
    t = str(desc or '')
    for m in re.finditer(r'(?<!\d)(\d{2})\.?(\d{3})\.?(\d{3})\s?[/ ]?\s?(\d{4})-?(\d{2})(?!\d)', t):
        d = ''.join(m.groups())
        if cnpj_valido(d):
            return d
    m = re.search(r'(?<!\d)(\d{3})\.(\d{3})\.(\d{3})-(\d{2})(?!\d)', t)
    return ''.join(m.groups()) if m else ''


_SEM_NOME = re.compile(r'T[IÍ]T\.?\s*COMPE|T[IÍ]TULO|BOLETO|COBRAN[CÇ]A|PAGTO\s+TIT|PAG(AMENTO)?\s+DE\s+T[IÍ]T|LIQUIDACAO\s+BOLETO|COMPENSA', re.I)


def _sem_nome(desc):
    """v3.0.120: históricos de boleto/cobrança que não dizem a quem foi pago."""
    return bool(_SEM_NOME.search(str(desc or '')))


def _perto(d1, d2, dias):
    from datetime import date
    try:
        return abs((date.fromisoformat(str(d1)[:10]) - date.fromisoformat(str(d2)[:10])).days) <= dias
    except Exception:
        return False


class Partes:
    """Índice de nomes (clientes das notas de saída, fornecedores das notas de entrada)."""

    def __init__(self, notas):
        self.nomes = {}          # nome normalizado -> {'numeros': set, 'docs': set, 'contas': {conta: vezes}}
        self.por_doc = {}        # v3.0.102: CNPJ/CPF da nota -> nome normalizado
        self.titulos_por_valor = {}   # v3.0.119: centavos -> [(nome, título do Omie)]
        self.por_raiz = {}            # v3.0.120: raiz do CNPJ (8 dígitos) -> {nome: notas}
        self.notas_por_valor = {}     # v3.0.120: centavos -> [(nome, nota da Domínio/SPED)]
        for n in notas:
            nome = norm(n.get('parte_nome'))
            if not nome:
                continue
            x = self.nomes.setdefault(nome, {'numeros': set(), 'docs': set(), 'contas': {}, 'notas': []})
            x['numeros'].add(str(n.get('numero') or '').lstrip('0'))
            # v3.0.118: valor e data de cada nota, para o lançamento citar a nota que o pagamento/recebimento quita
            try:
                vb = Decimal(str(n.get('valor') or '0'))
                vl = Decimal(str(n.get('valor_liquido') or vb))
            except Exception:
                vb = vl = None
            if vb:
                nt = {'numero': str(n.get('numero') or '').lstrip('0'), 'data': str(n.get('data') or '')[:10],
                      'centavos': {int(vb * 100), int(vl * 100)},
                      'origem': ('Domínio' if str(n.get('origem') or 'Domínio').upper().startswith('DOMINIO_') else (n.get('origem') or 'Domínio')),
                      'titulo': bool(n.get('vencimento')), 'parcela': str(n.get('parcela') or '')}
                x['notas'].append(nt)
                for cv in nt['centavos']:        # v3.0.119/120: achar pelo valor quando o banco não diz quem é (boleto)
                    (self.titulos_por_valor if nt['titulo'] else self.notas_por_valor).setdefault(cv, []).append((nome, nt))
            doc = digits(n.get('parte_doc') or n.get('parte_documento'))
            if len(doc) in (11, 14):
                x['docs'].add(doc)
                self.por_doc.setdefault(doc, nome)
                if len(doc) == 14:
                    rz = self.por_raiz.setdefault(doc[:8], {})
                    rz[nome] = rz.get(nome, 0) + 1
            ct = str(n.get('parte_conta') or '').strip()
            if ct:
                x['contas'][ct] = x['contas'].get(ct, 0) + 1
        # índice por primeiro token para não comparar com todos
        self._por_token = {}
        for nome in self.nomes:
            for t in _tokens(nome)[:1] or [nome.split()[0]]:
                self._por_token.setdefault(t, []).append(nome)

    def nota_do_valor(self, nome, centavos, data):
        """v3.0.118: a nota deste participante cujo valor (bruto ou líquido de retenções) é o do movimento.
        Só devolve quando é UMA nota (mesmo nº vindo do sistema contábil e do SPED conta uma vez) emitida até a data do movimento;
        sendo várias, a mais recente antes do movimento — e diz quantas havia. Ponto de conferência, não baixa."""
        cands = {}
        for nt in (self.nomes.get(nome) or {}).get('notas') or []:
            if abs(centavos) not in nt['centavos']:
                continue
            if nt.get('titulo'):                # título: vencimento até 5 dias antes ou depois do movimento
                if not _perto(nt['data'], data, 5):
                    continue
            elif data and nt['data'] and nt['data'] > data:
                continue
            cands.setdefault((nt['numero'], nt.get('parcela', '')) if nt['numero'] else (id(nt),), nt)
        if not cands:
            return None, 0
        melhor = max(cands.values(), key=lambda nt: nt['data'])
        return melhor, len(cands)

    def doc(self, doc):
        """v3.0.120: participante pelo CNPJ/CPF; sem o CNPJ exato, pela raiz (outra filial do mesmo fornecedor/cliente) quando
        a raiz é de um só participante, ou de vários com a mesma 1ª palavra (filiais com nome de fantasia diferente).
        Devolve (nome, 'exato'|'raiz') ou (None, '')."""
        doc = digits(doc)
        if doc in self.por_doc:
            return self.por_doc[doc], 'exato'
        if len(doc) == 14:
            rz = self.por_raiz.get(doc[:8]) or {}
            if len(rz) == 1 or (rz and len({(_tokens(n)[:1] or [n])[0] for n in rz}) == 1):
                return max(rz, key=rz.get), 'raiz'
        return None, ''

    def titulo_do_valor(self, centavos, data, dias=5):
        """v3.0.119: o débito/crédito sem nome (boleto: "DÉB.TIT.COMPE EFETIVADO") é de UM título em aberto do Omie com o
        mesmo valor e vencimento a até `dias` dias? Devolve (nome, título) só quando é um único título; senão None."""
        achados = [(nm, nt) for nm, nt in self.titulos_por_valor.get(abs(centavos), []) if _perto(nt['data'], data, dias)]
        unicos = {(nm, nt['numero'], nt['parcela'], nt['data']): (nm, nt) for nm, nt in achados}
        return next(iter(unicos.values())) if len(unicos) == 1 else None

    def nota_sem_nome(self, centavos, data, dias=45):
        """v3.0.120: boleto sem nome no banco cujo valor é o de UMA nota (Domínio/SPED) lançada até `dias` dias antes.
        A mesma nota vinda do sistema contábil e do SPED conta uma vez. Várias notas do MESMO participante: devolve o participante sem
        a nota. Participantes diferentes: None."""
        achados = [(nm, nt) for nm, nt in self.notas_por_valor.get(abs(centavos), [])
                   if nt['data'] and data and nt['data'] <= data and _perto(nt['data'], data, dias)]
        unicos = {(nm, nt['numero']): (nm, nt) for nm, nt in achados}
        if len(unicos) == 1:
            return next(iter(unicos.values()))
        if unicos and len({nm for nm, _ in unicos.values()}) == 1:
            return next(iter(unicos.values()))[0], None
        return None

    def conta(self, nome):
        """Conta do participante nas Provisões, se for uma só (crédito da regra do fornecedor)."""
        cs = (self.nomes.get(nome) or {}).get('contas') or {}
        return next(iter(cs)) if len(cs) == 1 else ''

    def achar(self, nome, aproximado=True):
        n = norm(nome)
        if not n:
            return None
        cands = []
        for t in (_tokens(n)[:1] or n.split()[:1]):
            cands += self._por_token.get(t, [])
        for c in cands:
            if mesmo_nome(n, c):
                return c
        # v3.0.36: banco abrevia ou corta a razão social ('SEARA' x 'SEARA ALIMENTOS LTDA',
        #   'TRIGAL IMPORTACAO E EXPORTACAO' x 'TRIGAL IMP. E EXP.'). Aceita só quando a primeira palavra é
        #   distintiva (5+ letras, não genérica) e existe em UM único participante; senão, fica pendente.
        t = (_tokens(n)[:1] or [''])[0]
        if aproximado and len(t) >= 5 and t.isalpha() and t not in _GENERICAS_INICIO:
            unicos = {c for c in self._por_token.get(t, []) if (_tokens(c)[:1] or [''])[0] == t}
            if len(unicos) == 1:
                return unicos.pop()
        return None


def _conta_parte(partes_cadastradas, papel, nome):
    for p in partes_cadastradas:
        if p.get('role') == papel and p.get('name') and mesmo_nome(p['name'], nome):
            return p
    return None


def classificar(movimentos, conta_banco, vinculos, financeiro, params, partes_cadastradas=(),
                clientes=None, fornecedores=None, regras=(), outros_bancos=(), empresa=None, memoria=None,
                filiais=()):
    """
    movimentos: linhas do extrato [{'data','valor','descricao'}] (índice = bank_row)
    conta_banco: código reduzido Domínio da conta do extrato
    vinculos: {bank_row: [finance_row, ...]} (pares exatos, somas e centavos do confronto)
    financeiro: linhas do financeiro [{'pessoa','descricao','documento',...}]
    params: {'client_mode','client_account','supplier_mode','supplier_account','transit_account'}
    partes_cadastradas: [{'role': cliente|fornecedor|grupo, 'name','cnpj','account_in','account_out'}]
    clientes / fornecedores: Partes (de notas de saída / de entrada)
    regras: [{'id','pattern','sign': '+'|'-'|'*','account','label'}] em ordem de prioridade
    outros_bancos: [(data_iso, centavos)] movimentos das OUTRAS contas da mesma empresa
    empresa: {'name','cnpj'} da própria empresa
    memoria: {chave_memoria: {'conta','vezes','ultima'}} aprovações de OUTROS extratos (só chaves
             que sempre receberam a mesma conta)
    filiais: [(data_iso, centavos, cnpj, nome)] movimentos das contas de OUTRAS empresas cadastradas
             com a mesma raiz de CNPJ (matriz/filiais que o sistema contábil trata como empresas separadas)
    """
    memoria = memoria or {}
    params = params or {}
    clientes = clientes or Partes([])
    fornecedores = fornecedores or Partes([])
    grupo = [p for p in partes_cadastradas if p.get('role') == 'grupo']
    outros = {}
    for d, c in outros_bancos:
        outros[(d, c)] = outros.get((d, c), 0) + 1
    fil = {}
    for d, c, fc, fn in filiais:
        fil.setdefault((d, c), []).append((digits(fc), fn))
    regras_n = [dict(r, _p=norm(r.get('pattern'))) for r in regras if norm(r.get('pattern'))]
    empresa_cnpj = (empresa or {}).get('cnpj') or ''
    _nome_emp = (empresa or {}).get('name') or ''
    _propria = lambda n: bool(_nome_emp) and mesmo_nome(n, _nome_emp)
    # 1ª palavra significativa da razão social, sem espaços ("SCAGRO" casa "SC AGRO" e "SCAGRO INDUSTRIAL LTD")
    marca = next((w for w in norm((empresa or {}).get('name') or '').split() if w not in GENERICAS and len(w) >= 4), '')

    saida = []
    for i, mov in enumerate(movimentos):
        c = cents(mov['valor'])
        data = str(mov.get('data', ''))[:10]
        desc = mov.get('descricao', '')
        fins = [financeiro[j] for j in vinculos.get(i, []) if 0 <= j < len(financeiro)]
        # v3.0.38: financeiros que trazem a pessoa do título em 'favorecido' (Raffinato) também valem; a própria
        #   empresa como pessoa do título não identifica ninguém (fica fora do nome e do agrupamento)
        pessoas_todas = [f.get('pessoa') or f.get('favorecido') or '' for f in fins]
        pessoas = [x for x in pessoas_todas if x and not _propria(x)]
        # v1.9.3: extratos que trazem a razão social em coluna própria (Itaú) usam esse nome
        nome_banco = str(mov.get('favorecido') or '').strip() or nome_do_extrato(desc)
        doc_mov = digits(mov.get('cnpj_cpf')) or doc_do_historico(desc)   # v3.0.120: OFX/PDF com o CNPJ só no histórico
        texto = norm(' '.join([desc] + [x for x in pessoas_todas if x] + [f.get('descricao', '') for f in fins]))
        nomes = pessoas + [nome_banco] + [x for x in (nome_do_historico(desc),) if x and x != nome_banco]
        sug = {'bank_row': i, 'date': data, 'amount': str(Decimal(c) / 100), 'description': desc,
               'finance_rows': vinculos.get(i, []), 'party': (pessoas[0] if pessoas else nome_banco)[:80],
               'natureza': ' / '.join(dict.fromkeys(f['complemento'] for f in fins if f.get('complemento')))[:160],
               'history': _historico(desc, fins, _propria), 'fin_description': (fins[0].get('complemento') or (fins[0].get('descricao', '') if not _propria(fins[0].get('descricao', '')) else '') if fins else '')[:160],
               'contra': '', 'layer': 'PENDENTE', 'confidence': '',
               'reason': '', 'status': 'PENDENTE'}

        def decide(conta, camada, conf, motivo, parte=None):
            sug.update(contra=str(conta or ''), layer=camada, confidence=conf, reason=motivo)
            if parte:
                sug['party'] = parte[:80]
            if not conta:
                sug.update(status='PENDENTE', reason=motivo + ' Falta conta parametrizada.')
            else:
                sug['status'] = 'SUGERIDO'

        # v1.9.5: o financeiro pareado diz quem é a outra ponta. Se ele nomeia um terceiro (cliente,
        #   fornecedor, FIDC) e não fala em transferência nem na própria empresa, um valor igual em outra
        #   conta no mesmo dia é coincidência (ex.: recebe 1.500.000 de um cliente e paga 1.500.000 a um
        #   fornecedor). Visto na SC AGRO: 53 de 251 "transferências" eram isso.
        fin_contradiz = bool(fins) and not any(
            re.search(r'TRANSF|TRASF', norm(' '.join(str(f.get(k) or '') for k in ('descricao', 'pessoa'))))
            or (marca and marca in norm(str(f.get('pessoa') or '')).replace(' ', ''))
            for f in fins)
        # 1. empresa do grupo (CNPJ no histórico do banco ou nome)
        g = next((p for p in grupo if p.get('cnpj') and len(digits(p['cnpj'])) >= 11
                  and (digits(p['cnpj']) in digits(desc) or digits(p['cnpj']) == doc_mov)), None)
        conf_g = 'ALTA'
        if not g:
            g = next((p for p in grupo for n in nomes if mesmo_nome(p.get('name'), n)), None)
            conf_g = 'MEDIA'
        if g:
            conta = (g.get('account_in') if c > 0 else g.get('account_out')) or g.get('account_in') or g.get('account_out')
            decide(conta, 'GRUPO', conf_g, f'Movimento com empresa do grupo ({g.get("name")}).', g.get('name'))
        # 2. transferência entre contas da própria empresa: SOMENTE quando o mesmo valor
        #    sai de uma conta e entra em outra conta da empresa na mesma data (os dois
        #    extratos importados). Histórico "transferência" sozinho não basta.
        elif outros.get((data, -c)) and not fin_contradiz:
            decide(params.get('transit_account'), 'TRANSFERENCIA', 'ALTA',
                   'O mesmo valor sai de uma conta e entra em outra conta da empresa na mesma data.')
        # 2a. v1.9.5: o mesmo valor entra (ou sai) numa conta de OUTRA empresa do mesmo CNPJ raiz
        #     (filial cadastrada à parte, como na Domínio) na mesma data → conta dessa filial,
        #     cadastrada em "Empresas do grupo". Só uma filial pode ter o par; com duas, fica pendente.
        elif len({f for f, _ in fil.get((data, -c), [])}) == 1 and not fin_contradiz:
            fc, fn = fil[(data, -c)][0]
            gf = next((p for p in grupo if digits(p.get('cnpj')) == fc), None)
            sentido = 'entra' if c < 0 else 'sai'
            motivo = f'O mesmo valor {sentido} na conta da filial {fn} ({_fmt_doc(fc)}) na mesma data.'
            if gf:
                conta = (gf.get('account_in') if c > 0 else gf.get('account_out')) or gf.get('account_in') or gf.get('account_out')
                decide(conta, 'GRUPO', 'ALTA', motivo, gf.get('name'))
            else:
                decide('', 'GRUPO', 'ALTA', motivo + ' Cadastre essa filial em Empresas do grupo com a conta dela.', fn)
        # 2b. v1.9.3: o banco mostra o CNPJ da contraparte e ele tem a mesma raiz da empresa
        #     (outra conta própria, matriz ou filial). Sugestão média: confirme a outra ponta.
        elif (len(doc_mov) == 14 and len(digits(empresa_cnpj)) == 14 and doc_mov[:8] == digits(empresa_cnpj)[:8]
              # se o financeiro pareado diz outra coisa (ex.: fatura de um cliente), vale o financeiro
              # (a forma de pagamento "TRANSFERENCIA" é só o meio, TED/Pix: não conta)
              and (not fins or any(re.search(r'TRANSF', norm(' '.join(str(f.get(k) or '') for k in ('descricao', 'pessoa')))) for f in fins))):
            mesma = doc_mov == digits(empresa_cnpj)
            decide(params.get('transit_account'), 'TRANSFERENCIA', 'MEDIA',
                   ('Contraparte é a própria empresa (mesmo CNPJ): transferência entre contas próprias.' if mesma else
                    f'Contraparte com a mesma raiz de CNPJ da empresa ({mov.get("cnpj_cpf")}): matriz/filial ou conta própria.')
                   + ' Confirme a outra ponta antes de aprovar.')
        else:
            papel, idx, conta_unica, modo = (('cliente', clientes, params.get('client_account'), params.get('client_mode'))
                                             if c > 0 else
                                             ('fornecedor', fornecedores, params.get('supplier_account'), params.get('supplier_mode')))
            # v3.0.102: o extrato traz o CNPJ/CPF da contraparte (Itaú): ele identifica o participante antes do nome; e um
            #   nome parecido com CNPJ/CPF diferente do que a nota conhece não é a mesma pessoa ("DANIEL MOTA CRUZ" x
            #   "DANIEL SANTOS DE SOUZA TRANSPORTES"). Pessoa física (CPF) só casa pelo nome inteiro, nunca pela 1ª palavra.
            por_doc, como_doc = idx.doc(doc_mov) if len(doc_mov) in (11, 14) else (None, '')
            achado = (nome_banco or desc, por_doc) if por_doc else next(((n, a) for n in nomes for a in [idx.achar(n, aproximado=len(doc_mov) != 11)] if a), None)
            if (achado and not por_doc and len(doc_mov) in (11, 14) and idx.nomes[achado[1]]['docs'] and doc_mov not in idx.nomes[achado[1]]['docs']
                    and not (len(doc_mov) == 14 and doc_mov[:8] in {d[:8] for d in idx.nomes[achado[1]]['docs']})):
                achado = None
            if achado:
                nome_mov, nome_nota = achado
                exc = _conta_parte(partes_cadastradas, papel, nome_nota) or _conta_parte(partes_cadastradas, papel, nome_mov)
                docs = {digits(f.get('documento')).lstrip('0') for f in fins if digits(f.get('documento'))}
                bate_nota = bool(docs & idx.nomes[nome_nota]['numeros'])
                origem = 'notas de saída' if papel == 'cliente' else 'notas de entrada'
                motivo = (f'{nome_nota.title()} consta nas {origem} (sistema contábil ou Provisões)'
                          + ((' pela raiz do CNPJ do extrato (outro estabelecimento do mesmo ' + papel + ')') if como_doc == 'raiz'
                             else ' pelo CNPJ/CPF do extrato' if por_doc else '')
                          + (' e o nº da nota bate.' if bate_nota else '.'))
                # v3.0.118: a nota que este movimento quita/recebe vai no lançamento (histórico) e no motivo
                nf_num = sorted(docs & idx.nomes[nome_nota]['numeros'])[0] if bate_nota else ''
                if not bate_nota:
                    nt, qtd = idx.nota_do_valor(nome_nota, c, data)
                    if nt:
                        nf_num = nt['numero']
                        dt = nt['data']
                        motivo += (f' Valor igual ao da NF {nf_num}' + (f' de {dt[8:10]}/{dt[5:7]}/{dt[:4]}' if len(dt) == 10 else '')
                                   + f' ({nt["origem"]})' + (f'; há {qtd} notas com esse valor, citada a mais recente — confira.' if qtd > 1 else '.'))
                        bate_nota = qtd == 1
                if nf_num:
                    sug['nota_ref'] = nf_num
                    if not re.search(rf'\bNF\.? ?(N[º°O]?\.? ?)?0*{re.escape(nf_num)}\b', sug['history']):
                        sug['history'] = (sug['history'] + f' - NF {nf_num}')[:250]
                conf = 'ALTA' if bate_nota else 'MEDIA'
                conta_prov = idx.conta(nome_nota)
                if exc:
                    conta = exc.get('account_in') if c > 0 else exc.get('account_out')
                    decide(conta or exc.get('account_in') or exc.get('account_out'), papel.upper(), conf,
                           motivo + ' Conta analítica cadastrada.', nome_nota)
                elif conta_prov and (modo == 'analitica' or not conta_unica):
                    decide(conta_prov, papel.upper(), 'ALTA' if (bate_nota or por_doc) else conf, motivo + f' Conta do {papel} nas Provisões: {conta_prov}.', nome_nota)
                elif modo == 'analitica':
                    decide('', papel.upper(), conf, motivo + f' Empresa usa conta analítica por {papel}: cadastre a conta deste {papel}.', nome_nota)
                else:
                    decide(conta_unica, papel.upper(), conf, motivo, nome_nota)
            elif idx.titulo_do_valor(c, data):
                # v3.0.119: banco sem nome (boleto), mas o valor é o de UM título em aberto do Omie com vencimento próximo
                nome_nota, nt = idx.titulo_do_valor(c, data)
                exc = _conta_parte(partes_cadastradas, papel, nome_nota)
                dt = nt['data']
                motivo = (f'Valor igual ao do título {("NF " + nt["numero"]) if nt["numero"] else "sem NF"}'
                          + (f' parcela {nt["parcela"]}' if nt['parcela'] else '') + f' de {nome_nota.title()}'
                          + f', vencimento {dt[8:10]}/{dt[5:7]}/{dt[:4]} ({nt["origem"]}). O banco não traz o nome: confira o comprovante.'
                          + ' O título segue sem baixa no Omie.')
                if nt['numero']:
                    sug['nota_ref'] = nt['numero']
                    sug['history'] = (sug['history'] + f' - {nome_nota[:40]} - NF {nt["numero"]}')[:250]
                else:
                    sug['history'] = (sug['history'] + f' - {nome_nota[:40]}')[:250]
                conta_prov = idx.conta(nome_nota)
                if exc:
                    decide(exc.get('account_in') if c > 0 else exc.get('account_out'), papel.upper(), 'MEDIA', motivo + ' Conta analítica cadastrada.', nome_nota)
                elif conta_prov and (modo == 'analitica' or not conta_unica):
                    decide(conta_prov, papel.upper(), 'MEDIA', motivo + f' Conta do {papel} nas Provisões: {conta_prov}.', nome_nota)
                elif modo == 'analitica':
                    decide('', papel.upper(), 'MEDIA', motivo + f' Empresa usa conta analítica por {papel}: cadastre a conta deste {papel}.', nome_nota)
                else:
                    decide(conta_unica, papel.upper(), 'MEDIA', motivo, nome_nota)
            elif not doc_mov and not pessoas and _sem_nome(desc) and idx.nota_sem_nome(c, data):
                # v3.0.120: boleto/cobrança sem nome nem CNPJ no banco; o valor é o de UMA nota lançada nos 45 dias anteriores
                nome_nota, nt = idx.nota_sem_nome(c, data)
                exc = _conta_parte(partes_cadastradas, papel, nome_nota)
                if nt:
                    dt = nt['data']
                    motivo = (f'Valor igual ao da NF {nt["numero"]} de {nome_nota.title()}, lançada em {dt[8:10]}/{dt[5:7]}/{dt[:4]} ({nt["origem"]}); '
                              'é a única nota com esse valor nos 45 dias anteriores. O banco não traz o nome: confira o boleto antes de aprovar.')
                    sug['nota_ref'] = nt['numero']
                    sug['history'] = (sug['history'] + f' - {nome_nota[:40]} - NF {nt["numero"]}')[:250]
                else:
                    motivo = (f'Valor igual ao de mais de uma nota de {nome_nota.title()} nos 45 dias anteriores (só desse {papel}). '
                              'O banco não traz o nome: confira o boleto antes de aprovar.')
                    sug['history'] = (sug['history'] + f' - {nome_nota[:40]}')[:250]
                conta_prov = idx.conta(nome_nota)
                if exc:
                    decide(exc.get('account_in') if c > 0 else exc.get('account_out'), papel.upper(), 'BAIXA', motivo + ' Conta analítica cadastrada.', nome_nota)
                elif conta_prov and (modo == 'analitica' or not conta_unica):
                    decide(conta_prov, papel.upper(), 'BAIXA', motivo + f' Conta do {papel} nas Provisões: {conta_prov}.', nome_nota)
                elif modo == 'analitica':
                    decide('', papel.upper(), 'BAIXA', motivo + f' Empresa usa conta analítica por {papel}: cadastre a conta deste {papel}.', nome_nota)
                else:
                    decide(conta_unica, papel.upper(), 'BAIXA', motivo, nome_nota)
            else:
                # 4. regras por histórico
                sinal = '+' if c > 0 else '-'
                palavras = set(texto.split())
                r = next((r for r in regras_n if r.get('sign', '*') in ('*', sinal)
                          and set(r['_p'].split()) <= palavras), None)
                if r:
                    decide(r.get('account'), 'REGRA', 'REGRA', f'Regra "{r.get("label") or r.get("pattern")}": histórico contém {", ".join(r["_p"].split())}.')
                    sug['rule_id'] = r.get('id')
                else:
                    m = memoria.get(chave_memoria(desc, c > 0))
                    if m:
                        vezes = m.get('vezes', 1)
                        decide(m['conta'], 'MEMORIA', 'MEDIA' if vezes >= 2 else 'BAIXA',
                               f'Memória: histórico igual aprovado com esta conta {plur(vezes, "vez", "vezes")}, a última em {m.get("ultima") or "outro extrato"}.')
                    elif memoria.get(chave_pessoa(mov, c > 0)):
                        m = memoria[chave_pessoa(mov, c > 0)]
                        vezes = m.get('vezes', 1)
                        decide(m['conta'], 'MEMORIA', 'MEDIA' if vezes >= 2 else 'BAIXA',
                               f'Memória pela pessoa ({"CPF/CNPJ" if chave_pessoa(mov, c > 0)[0] == "P" else "nome"} do extrato): '
                               f'aprovada com esta conta {plur(vezes, "vez", "vezes")}, a última em {m.get("ultima") or "outro extrato"}.')
                    else:
                        pessoa = next((f.get('pessoa') for f in fins if f.get('pessoa')), '')
                        outro_idx = fornecedores if c > 0 else clientes
                        outro, _ = outro_idx.doc(doc_mov) if len(doc_mov) in (11, 14) else (None, '')
                        if outro:   # v3.0.120: CNPJ conhecido, mas no papel oposto (recebe de fornecedor / paga cliente)
                            sug['party'] = outro[:80]
                            sug['reason'] = (f'{outro.title()} consta nas notas de {"entrada como FORNECEDOR" if c > 0 else "saída como CLIENTE"} '
                                             f'(CNPJ/CPF do extrato), mas este movimento é um {"recebimento" if c > 0 else "pagamento"}: '
                                             'pode ser devolução, reembolso, adiantamento, empréstimo ou empresa ligada. '
                                             'Defina a conta e crie uma regra para os próximos.')
                            sug['lines'] = _linhas(sug, c, conta_banco)
                            saida.append(sug)
                            continue
                        sug['reason'] = ('Sem par no financeiro e sem regra.' if not fins
                                         else (f'O financeiro diz "{pessoa}", mas essa pessoa não consta nas notas (sistema contábil ou Provisões). ' if pessoa
                                               else 'Pessoa não consta nas notas (sistema contábil ou Provisões). ')
                                         + 'Importe as notas de entrada/saída do mês, cadastre a pessoa ou crie uma regra.')
        sug['lines'] = _linhas(sug, c, conta_banco)
        saida.append(sug)
    return saida


def _historico(desc, fins, propria=None):
    if len(fins) == 1:
        f = fins[0]
        partes = [x for x in (f.get('pessoa', ''), f.get('descricao', '')) if x and not (propria and propria(x))]
        partes = list(dict.fromkeys(partes))
        if f.get('complemento'):             # v3.0.39: Observação do Diário de Títulos (FÉRIAS, RESCISÃO...)
            partes.append(f['complemento'] + (f' COMP {f["competencia"]}' if f.get('competencia') else ''))
        h = ' - '.join(partes) or desc
    elif fins:
        pes = sorted({f.get('pessoa', '') for f in fins if f.get('pessoa')})
        comp = sorted({f['complemento'] for f in fins if f.get('complemento')})
        h = f'{desc} ({len(fins)} lançamentos do financeiro' + (': ' + ', '.join(pes) if pes else '') + ')'
        if comp:
            h = f'{desc} - ' + ' / '.join(comp) + f' ({len(fins)} títulos)'
    else:
        h = desc
    return re.sub(r'\s+', ' ', h).strip()[:250]


def _linhas(sug, c, conta_banco):
    if not sug['contra']:
        return []
    valor = str(Decimal(abs(c)) / 100)
    deb, cred = (conta_banco, sug['contra']) if c > 0 else (sug['contra'], conta_banco)
    return [{'debit': str(deb or ''), 'credit': str(cred), 'value': valor, 'history': sug['history']}]


def resumo(sugestoes):
    out = {}
    for s in sugestoes:
        k = s['layer']
        out.setdefault(k, {'count': 0, 'value': Decimal('0')})
        out[k]['count'] += 1
        out[k]['value'] += abs(Decimal(s['amount']))
    return {k: {'count': v['count'], 'value': str(v['value'])} for k, v in out.items()}


def _fmt_doc(d):
    d = digits(d)
    return f'{d[:2]}.{d[2:5]}.{d[5:8]}/{d[8:12]}-{d[12:]}' if len(d) == 14 else d
