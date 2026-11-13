"""v3.0.131: empresas do grupo e partes relacionadas — o Saldovera procura e sugere; o contador cadastra.

Recebimento ou pagamento entre empresas do mesmo grupo não é cliente nem fornecedor: é empréstimo (mútuo), conta
corrente entre empresas ou aporte. Antes era preciso cadastrar cada empresa do grupo à mão (e não havia tela para isso).
Agora a configuração mostra sugestões, cada uma com o porquê:

- conta do plano com nome de empréstimo/mútuo com outra empresa ("EMPRESTIMO RESTAURANTE TERRITORIO"): a conta do
  passivo é sugerida para o que ENTRA no banco e a do ativo para o que SAI;
- quem aparece no extrato com a mesma marca da empresa e outro CNPJ ("TERRITORIO EVENTHUS" numa empresa
  "TERRITORIO HALL"), com quantos movimentos;
- outra empresa cadastrada no Saldovera com sócio em comum.

Empréstimo com banco (SANTANDER, SICREDI…) não é parte relacionada e fica de fora. Nada é cadastrado sozinho: o
contador escolhe as contas e cadastra; a partir daí o motor sugere a camada "Grupo" (sem aprovar).
"""
from __future__ import annotations

import json
import re
from collections import defaultdict

from fastapi import APIRouter, Request

from hub_api import _db, _local
from hub_setup import company_record, only
from hub_v08 import ensure_plan

router = APIRouter(prefix='/api/v11')

BANCOS = {'BANCO', 'BRASIL', 'BB', 'BRADESCO', 'ITAU', 'SANTANDER', 'CAIXA', 'SICOOB', 'SICREDI', 'NORDESTE', 'BNB',
          'SAFRA', 'SOFISA', 'BTG', 'INTER', 'NUBANK', 'DAYCOVAL', 'XP', 'C6', 'ORIGINAL', 'BANRISUL', 'MERCANTIL', 'BNDES',
          'PRONAMPE', 'FINAME', 'CEF', 'CRESOL', 'UNICRED', 'STONE', 'PAGBANK', 'PAGSEGURO', 'ASAAS', 'CORA'}
_TIRAR = {'EMPRESTIMO', 'EMPRESTIMOS', 'MUTUO', 'MUTUOS', 'CONTRATO', 'CONTA', 'CORRENTE', 'C', 'A', 'RECEBER', 'PAGAR',
          'RECEBIDO', 'RECEBIDOS', 'CONCEDIDO', 'CONCEDIDOS', 'PNC', 'LP', 'CP', 'PARTES', 'RELACIONADAS', 'SALDO', 'COM',
          'DE', 'DA', 'DO', 'DAS', 'DOS', 'E', 'EMPRESA', 'GRUPO', 'SOCIO', 'SOCIOS', 'X', 'Y', 'W', 'Z', 'ATIVO', 'PASSIVO',
          'LONGO', 'CURTO', 'PRAZO', 'OPERACOES', 'COLIGADAS', 'CONTROLADAS', 'LTDA', 'ME', 'EPP', 'SA', 'EIRELI'}


def _n(s):
    from classifier_v109 import norm
    return norm(s)


def nome_da_conta(desc):
    """'EMPRESTIMO RESTAURANTE TERRITORIO PNC' -> 'RESTAURANTE TERRITORIO'; '' quando não há nome de empresa/pessoa
    ou quando é empréstimo bancário."""
    d = _n(desc)
    if not re.search(r'\b(EMPRESTIMOS?|MUTUOS?|PARTES RELACIONADAS)\b', d):
        return ''
    palavras = re.findall(r'[A-Z0-9]+', d)
    if any(w in BANCOS for w in palavras) or re.search(
            r'\bFUNCIONARIO|\bEMPREGADO|\bCOLABORADOR|\bESTOQUE|\bCONTRATADOS?\b|\bCOMPULSORIO|\bTERCEIROS\b|\bPROVISAO|\bSOCIO|\bDIRETOR|\bADMINISTRADOR', d):
        return ''
    resto = [w for w in palavras if w not in _TIRAR and not w.isdigit()]
    nome = ' '.join(resto)
    return nome if len(nome) >= 4 and len(resto[0] if resto else '') >= 3 else ''


def contas_do_plano(plan):
    """Contas analíticas de empréstimo/mútuo com outra empresa, agrupadas pelo nome: {nome: {'in': [..], 'out': [..]}}."""
    out = defaultdict(lambda: {'in': [], 'out': []})
    sem_nome = []
    for code, p in plan.items():
        if not p.get('analytical'):
            continue
        nome = nome_da_conta(p.get('description'))
        cls = str(p.get('class_code') or '')
        d = _n(p.get('description'))
        if not nome:
            if re.search(r'\b(MUTUOS?|PARTES RELACIONADAS|EMPRESA DO GRUPO)\b', d) and not re.search(r'\bFUNCIONARIO|\bSOCIO', d):
                sem_nome.append({'conta': code, 'nome': p.get('description'), 'classificacao': cls})
            continue
        lado = 'in' if cls.startswith('2') else 'out' if cls.startswith('1') else ''
        if lado:
            out[nome][lado].append({'conta': code, 'nome': p.get('description'), 'classificacao': cls})
    return dict(out), sem_nome


# palavras de ramo: não identificam o grupo ("RESTAURANTE RANCHO DO CUPIM" -> marca RANCHO)
RAMO = set('''RESTAURANTE RESTAURANTES COMERCIO COMERCIAL INDUSTRIA INDUSTRIAL SERVICOS SERVICO TRANSPORTE TRANSPORTES LOGISTICA
EMPRESA EMPRESAS GRUPO CONSTRUCOES CONSTRUCAO CONSTRUTORA MANUTENCOES MANUTENCAO DISTRIBUIDORA DISTRIBUICAO MERCADO
SUPERMERCADO SUPERMERCADOS FARMACIA DROGARIA CLINICA HOSPITAL REDE POSTO AUTO LOJA LOJAS CASA ATACADO ATACADAO HOTEL ESCOLA
COLEGIO INSTITUTO ASSOCIACAO COOPERATIVA AGRO AGRICOLA AGROPECUARIA AGRONEGOCIOS PARTICIPACOES HOLDING EMPREENDIMENTOS
IMOBILIARIOS IMOBILIARIA TECNOLOGIA SOLUCOES CONSULTORIA ASSESSORIA ADMINISTRACAO SAUDE MEDICOS MEDICA ODONTOLOGIA
COMERCIO ALIMENTOS ALIMENTACAO BEBIDAS MODA MODAS CONFECCOES VAREJO EVENTOS ENGENHARIA PRODUTOS GRAOS FAZENDA'''.split())
_PREFIXO = re.compile(r'^(?:REM|DEST|FAV|DES|PARA|DE|PIX|TED|DOC)\b\.?:?\s*')


def _marca(nome_empresa):
    from classifier_v109 import GENERICAS
    return next((w for w in _n(nome_empresa).split() if w not in GENERICAS and w not in RAMO and len(w) >= 4), '')


def _limpo(nome):
    n = _n(nome)
    m = list(re.finditer(r'\b(?:REM|DEST|FAV)\b\.?:?\s*', n))
    if m:
        n = n[m[-1].end():]
    for _ in range(2):
        n = _PREFIXO.sub('', n)
    return re.sub(r'(\s+\d+)+$', '', n).strip()


def pessoas_do_extrato(db, cid, limite_uploads=12):
    """Contrapartes que aparecem nos extratos recentes: {nome: {'n', 'cnpjs', 'entradas', 'saidas'}}."""
    from classifier_v109 import digits, doc_do_historico, nome_do_extrato, nome_do_historico
    from extrato_gemeo_v3128 import completar
    vistos = {}
    ups = db.execute("SELECT id,metadata_json FROM uploads WHERE company_id=? AND kind='bank' ORDER BY imported_at DESC LIMIT ?",
                     (cid, limite_uploads)).fetchall()
    for uid, meta in ups:
        ex = db.execute('SELECT rows_json FROM extractions WHERE company_id=? AND upload_id=?', (cid, uid)).fetchone()
        if not ex:
            continue
        rows = json.loads(ex[0])
        try:
            completar(db, cid, uid, json.loads(meta or '{}'), rows)
        except Exception:
            pass
        for r in rows:
            desc = str(r.get('descricao') or '')
            nome = _limpo(r.get('favorecido')) or _limpo(nome_do_extrato(desc)) or _limpo(nome_do_historico(desc))
            if len(nome) < 4:
                continue
            doc = digits(r.get('cnpj_cpf')) or doc_do_historico(desc)
            v = vistos.setdefault(nome, {'n': 0, 'cnpjs': set(), 'entradas': 0, 'saidas': 0})
            v['n'] += 1
            if len(doc) == 14:
                v['cnpjs'].add(doc)
            valor = str(r.get('valor') or '')
            v['saidas' if valor.strip().startswith('-') else 'entradas'] += 1
    return vistos


def sugerir(db, cid):
    from classifier_v109 import mesmo_nome, digits
    from hub_motor_v109 import _plan, _schema
    _schema(db)
    cnpj, nome_emp = company_record(db, cid)
    plan = _plan(db, cid)
    cad = [dict(zip(('id', 'role', 'name', 'cnpj', 'account_in', 'account_out'), r)) for r in db.execute(
        "SELECT id,role,name,cnpj,account_in,account_out FROM motor_parties_v109 WHERE company_id=? AND role='grupo' ORDER BY name", (cid,))]
    ja = lambda nome, doc='': any(mesmo_nome(c['name'], nome) or (doc and digits(c.get('cnpj')) == doc) for c in cad)
    contas, sem_nome = contas_do_plano(plan)
    pessoas = pessoas_do_extrato(db, cid)
    marca = _marca(nome_emp)
    raiz = digits(cnpj)[:8]
    sug = {}

    def add(nome, motivo, **kw):
        k = _n(nome)
        s = sug.setdefault(k, {'nome': nome, 'cnpj': '', 'motivos': [], 'movimentos': 0, 'account_in': '', 'account_out': ''})
        if motivo not in s['motivos']:
            s['motivos'].append(motivo)
        for a, b in kw.items():
            if b and not s.get(a):
                s[a] = b

    for nome, lados in contas.items():
        ain = lados['in'][0]['conta'] if len(lados['in']) == 1 else ''
        aout = lados['out'][0]['conta'] if len(lados['out']) == 1 else ''
        nomes_c = ', '.join(f"{x['conta']} {x['nome']}" for x in lados['in'] + lados['out'])
        add(nome, f'Conta no plano: {nomes_c}', account_in=ain, account_out=aout)
    for pnome, v in pessoas.items():
        doc = next(iter(v['cnpjs'])) if len(v['cnpjs']) == 1 else ''
        if doc and doc[:8] == raiz:
            continue                                     # a própria empresa ou filial (transferência / filial)
        if mesmo_nome(pnome, nome_emp):
            continue
        alvo = next((k for k in sug if mesmo_nome(k, pnome) or (len(k) >= 6 and k in pnome)), None)
        if alvo:
            s = sug[alvo]
            s['movimentos'] += v['n']
            if doc and not s['cnpj']:
                s['cnpj'] = doc
            continue
        if marca and re.search(rf'\b{marca}\b', pnome):
            alvo = next((k for k in sug if mesmo_nome(k, pnome) or k in pnome or pnome in k), None)
            if alvo:                                   # "RESTAURANTE RANCHO DO" e "RESTAURANTE RANCHO DO CUPIM" = uma só
                sug[alvo]['movimentos'] += v['n']
                if len(pnome) > len(sug[alvo]['nome']):
                    sug[alvo]['nome'] = pnome
                continue
            add(pnome, f'Mesma marca da empresa ({marca}) no extrato' + (f', CNPJ {doc}' if doc else ''), cnpj=doc)
            sug[_n(pnome)]['movimentos'] += v['n']
    # outras empresas do Saldovera com sócio em comum
    try:
        meus = {(_n(n), str(d or '')) for n, d in db.execute('SELECT nome,documento FROM socios_v200 WHERE company_id=? AND ativo=1', (cid,))}
        if meus:
            for ocid, onome, ocnpj in db.execute('SELECT c.company_id,c.name,c.cnpj FROM companies c WHERE c.company_id<>?', (cid,)):
                deles = {(_n(n), str(d or '')) for n, d in db.execute('SELECT nome,documento FROM socios_v200 WHERE company_id=? AND ativo=1', (ocid,))}
                comum = [n for n, d in meus if any(n == n2 and (not d or not d2 or d == d2) for n2, d2 in deles)]
                if comum and digits(ocnpj)[:8] != raiz:
                    add(onome, f'Empresa cadastrada no Saldovera com sócio em comum ({comum[0].title()})', cnpj=digits(ocnpj))
    except Exception:
        pass
    lista = [s for s in sug.values() if not ja(s['nome'], s['cnpj'])]
    for s in lista:
        if s['movimentos'] and not any(m.startswith('Aparece') for m in s['motivos']):
            s['motivos'].append(f'Aparece em {s["movimentos"]} movimento(s) dos extratos recentes')
        s['forca'] = (2 if any(m.startswith('Conta no plano') for m in s['motivos']) else 0) + (1 if s['movimentos'] else 0) + \
                     (1 if any('sócio em comum' in m for m in s['motivos']) else 0)
    lista.sort(key=lambda s: (-s['forca'], -s['movimentos'], s['nome']))
    nomes = lambda c: (plan.get(c) or {}).get('description', '') if c else ''
    for c in cad:
        c['account_in_name'], c['account_out_name'] = nomes(c['account_in']), nomes(c['account_out'])
    for s in lista:
        s['account_in_name'], s['account_out_name'] = nomes(s['account_in']), nomes(s['account_out'])
    contas_opcoes = sorted({x['conta'] for v in contas.values() for x in v['in'] + v['out']} | {x['conta'] for x in sem_nome})
    return {'cadastradas': cad, 'sugestoes': lista[:20],
            'contas_relacionadas': [{'conta': c, 'nome': nomes(c), 'classificacao': (plan.get(c) or {}).get('class_code', '')} for c in contas_opcoes]}


@router.get('/company/{company_id}/motor/partes-relacionadas')
def partes_relacionadas(company_id: str, req: Request):
    _local(req, False); cid = only(company_id); ensure_plan(cid)
    with _db() as db:
        return sugerir(db, cid)
