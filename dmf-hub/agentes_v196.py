"""v1.9.6 — agentes do Saldovera (API /api/v19).

Conciliação
  classificar   IA sugere a conta dos grupos sem contrapartida (camada "IA" do motor; aprovação humana)
  revisar       revisor antes de exportar: regras locais (natureza da conta × sentido, valor fora do padrão,
                duplicidade, cliente/fornecedor trocado) — funciona sem IA
  diferencas    investigador de diferenças do modo só financeiro: data trocada, sinal invertido, valor
                digitado trocado, soma — funciona sem IA
  mensagem      mensagem ao cliente pedindo a natureza dos pendentes (modelo local; IA reescreve se ligada)
Radar 360 / Demonstrativos
  analista      leitura automática por regras (sempre) + parecer financeiro/tributário escrito pela IA
"""
from __future__ import annotations

from texto_pt import plur
import json
import re
import secrets
from collections import defaultdict
from datetime import date
from decimal import Decimal

from fastapi import APIRouter, HTTPException, Request

import ia_nucleo as IA
from hub_api import _db, _local
from hub_setup import only, company_record, make_tables
from hub_v08 import ensure_plan

router = APIRouter(prefix='/api/v19')
Z = Decimal('0')


def _br_num(v, casas=2):
    try:
        d = Decimal(str(v))
    except Exception:
        return str(v)
    s = f'{d:,.{casas}f}'
    return s.replace(',', 'X').replace('.', ',').replace('X', '.')


def _br_data(iso):
    m = re.match(r'(\d{4})-(\d{2})-(\d{2})', str(iso or ''))
    return f'{m[3]}/{m[2]}/{m[1]}' if m else str(iso or '')


# ================================================================== configuração e consentimento

@router.get('/ia/config')
def ia_config(req: Request):
    _local(req, False)
    return IA.config_publica()


@router.post('/ia/config')
async def ia_config_salvar(req: Request):
    _local(req)
    return IA.salvar_config(await req.json())


@router.post('/ia/teste')
def ia_teste(req: Request, company_id: str = ''):
    """Chamada mínima para conferir chave e modelo (não envia dado de empresa)."""
    _local(req)
    cfg = IA.config()
    if cfg['provedor'] == 'desligado':
        raise HTTPException(409, 'Escolha um provedor antes de testar')
    with _db() as db:
        IA.schema(db)
        try:
            t = IA.perguntar(db, None, 'teste', 'Responda apenas com a palavra OK.', 'Teste de conexão.', max_tokens=10, timeout=60, consentimento=False)
        except IA.IAIndisponivel as e:
            raise HTTPException(502, str(e))
    return {'ok': True, 'resposta': t.strip()[:40], 'modelo': cfg['modelo'], 'provedor': cfg['provedor']}


@router.get('/company/{company_id}/ia')
def ia_empresa(company_id: str, req: Request):
    _local(req, False); cid = only(company_id)
    with _db() as db:
        make_tables(db); company_record(db, cid)
        e = IA.empresa(db, cid); ok, motivo = IA.disponivel(db, cid)
        return {**e, 'disponivel': ok, 'motivo': motivo, 'provedor': IA.config()['provedor'], 'chamadas': IA.chamadas(db, cid, 20)}


@router.post('/company/{company_id}/ia')
async def ia_empresa_salvar(company_id: str, req: Request):
    _local(req); cid = only(company_id)
    obj = await req.json()
    with _db() as db:
        make_tables(db); company_record(db, cid)
        return IA.salvar_empresa(db, cid, bool(obj.get('ativo')), obj.get('mascarar', True) is not False)


@router.get('/ia/chamadas')
def ia_chamadas(req: Request):
    _local(req, False)
    with _db() as db:
        return {'chamadas': IA.chamadas(db, None, 100)}


# ================================================================== Conciliação: classificador (IA)

def _schema(db):
    db.execute('''CREATE TABLE IF NOT EXISTS ia_sugestoes (company_id TEXT NOT NULL, chave TEXT NOT NULL, conta TEXT NOT NULL,
        confianca TEXT, motivo TEXT, modelo TEXT, quando TEXT NOT NULL, PRIMARY KEY(company_id, chave))''')
    db.execute('''CREATE TABLE IF NOT EXISTS ia_pareceres (id TEXT PRIMARY KEY, company_id TEXT NOT NULL, ferramenta TEXT NOT NULL,
        referencia TEXT, parecer_json TEXT NOT NULL, modelo TEXT, quando TEXT NOT NULL)''')


def chave_ia(s):
    """Grupo do lançamento para a IA: sentido + 3 primeiras palavras do histórico do financeiro (sem números)."""
    from classifier_v109 import norm
    base = s.get('fin_description') or s.get('description') or ''
    toks = [t for t in norm(base).split() if len(t) > 1 and not any(ch.isdigit() for ch in t)][:3]
    sinal = '+' if Decimal(str(s.get('amount') or 0)) > 0 else '-'
    return (sinal + ' '.join(toks)) if toks else ''


def aplicar_sugestoes_ia(db, cid, sugs, conta_banco):
    """Chamado pelo motor: lançamento ainda sem contrapartida recebe a conta sugerida pela IA para o grupo."""
    try:
        _schema(db)
        sug = {r[0]: {'conta': r[1], 'confianca': r[2], 'motivo': r[3], 'modelo': r[4]} for r in db.execute(
            'SELECT chave,conta,confianca,motivo,modelo FROM ia_sugestoes WHERE company_id=?', (cid,))}
    except Exception:
        return
    if not sug:
        return
    from classifier_v109 import _linhas, cents
    for s in sugs:
        if s.get('layer') != 'PENDENTE' or s.get('fora_do_banco') or (s.get('decision') or {}).get('status') == 'APROVADO':
            continue
        x = sug.get(chave_ia(s))
        if not x:
            continue
        s.update(contra=x['conta'], layer='IA', confidence={'alta': 'MEDIA'}.get(x['confianca'], 'BAIXA'), status='SUGERIDO',
                 reason=f'Sugestão da IA: {x["motivo"]}'.strip())
        s['lines'] = _linhas(s, cents(s['amount']), conta_banco)


def _exemplos_aprovados(db, cid, limite=60):
    """O que o escritório já decidiu nesta empresa (histórico → conta), para a IA seguir o mesmo critério."""
    vistos, out = set(), []
    for lines_json, in db.execute("SELECT lines_json FROM motor_decisions_v109 WHERE company_id=? AND status='APROVADO' ORDER BY reviewed_at DESC LIMIT 3000", (cid,)):
        try:
            ln = json.loads(lines_json)[0]
        except Exception:
            continue
        h = re.sub(r'\d+', '', str(ln.get('history') or ''))[:70].strip()
        k = h[:30]
        if not h or k in vistos:
            continue
        vistos.add(k)
        out.append((h, ln.get('debit'), ln.get('credit')))
        if len(out) >= limite:
            break
    return out


@router.post('/company/{company_id}/agentes/classificar')
async def classificar(company_id: str, req: Request):
    _local(req); cid = only(company_id); ensure_plan(cid)
    obj = await req.json()
    def _corpo():  # v1.9.10: trabalho pesado fora do laço do servidor
        from hub_motor_v109 import _compute, _plan, _load_config
        with _db() as db:
            make_tables(db); _schema(db)
            cnpj, nome = company_record(db, cid)
            ok, motivo = IA.disponivel(db, cid)
            if not ok:
                raise HTTPException(409, motivo)
            out, plan = _compute(db, cid, obj.get('bank_upload_id', ''), obj.get('finance_source_id', ''))
            params, parties, rules, _ = _load_config(db, cid)
            grupos = defaultdict(list)
            for s in out['items']:
                if s['layer'] == 'PENDENTE' and s['decision']['status'] != 'APROVADO' and not s.get('fora_do_banco'):
                    k = chave_ia(s)
                    if k:
                        grupos[k].append(s)
            if not grupos:
                return {'grupos': 0, 'sugeridos': 0, 'mensagem': 'Não há lançamentos sem contrapartida para a IA olhar.'}
            ordem = sorted(grupos.items(), key=lambda kv: -len(kv[1]))[:120]
            contas = [(c, v['class_code'], v['description']) for c, v in plan.items() if v['analytical'] and c != str(out['bank_code'])]
            plano_txt = '\n'.join(f'{c} | {cl} | {d}' for c, cl, d in sorted(contas, key=lambda x: str(x[1])))
            exemplos = _exemplos_aprovados(db, cid)
            regras_txt = '\n'.join(f'- "{r["pattern"]}" ({"entrada" if r["sign"] == "+" else "saída" if r["sign"] == "-" else "ambos"}) → {r["account"]}' for r in rules[:60])
            ex_txt = '\n'.join(f'- {h} → D {d} / C {c}' for h, d, c in exemplos)
            sistema = ('Você é um contador brasileiro sênior que classifica movimentos bancários de uma empresa no plano de contas '
                       'da Domínio. Para cada grupo, escolha UMA conta analítica do plano (pelo código reduzido) que deve ser a '
                       'contrapartida do banco. Siga o critério do escritório mostrado nos exemplos e regras. Entradas no banco '
                       'normalmente creditam receita, cliente, empréstimo recebido ou transferência; saídas debitam despesa, custo, '
                       'fornecedor, imposto ou adiantamento. Se não houver conta adequada ou faltar informação, use null. '
                       'Responda SOMENTE com JSON: {"grupos":[{"id":n,"conta":"codigo ou null","confianca":"alta|media|baixa",'
                       '"motivo":"frase curta em português"}]}.')
            sugeridos, lotes = 0, [ordem[i:i + 60] for i in range(0, len(ordem), 60)]
            validas = {c for c, _, _ in contas}
            agora = IA._agora()
            for lote in lotes:
                linhas = []
                for i, (k, itens) in enumerate(lote):
                    tot = sum((abs(Decimal(s['amount'])) for s in itens), Z)
                    amostra = '; '.join(dict.fromkeys(s['history'][:110] for s in itens))[:420]
                    linhas.append(f'{i}. {"ENTRADA" if k.startswith("+") else "SAÍDA"} | {len(itens)} mov. | R$ {_br_num(tot)} | ex.: {amostra}')
                usuario = (f'Empresa: {nome}.\nConta do banco (não use): {out["bank_code"]}.\n'
                           f'Contas padrão: clientes {params.get("client_account") or "—"}, fornecedores {params.get("supplier_account") or "—"}, '
                           f'transitória {params.get("transit_account") or "—"}.\n\n'
                           f'Regras já cadastradas:\n{regras_txt or "(nenhuma)"}\n\nDecisões já aprovadas pelo escritório:\n{ex_txt or "(nenhuma)"}\n\n'
                           f'Plano de contas (código | classificação | descrição):\n{plano_txt}\n\nGrupos a classificar:\n' + '\n'.join(linhas))
                try:
                    resp = IA.perguntar(db, cid, 'classificar', sistema, usuario, max_tokens=6000)
                    dados = IA.json_da_resposta(resp)
                except IA.IAIndisponivel as e:
                    raise HTTPException(502, str(e))
                for g in (dados.get('grupos') if isinstance(dados, dict) else dados) or []:
                    try:
                        k, itens = lote[int(g.get('id'))]
                    except Exception:
                        continue
                    conta = str(g.get('conta') or '').strip()
                    if conta not in validas:
                        continue           # código inventado ou sintético: descartado
                    conf = str(g.get('confianca') or 'baixa').lower()[:5]
                    conf = 'alta' if conf.startswith('alt') else 'media' if conf.startswith('m') else 'baixa'
                    db.execute('''INSERT INTO ia_sugestoes VALUES (?,?,?,?,?,?,?) ON CONFLICT(company_id,chave) DO UPDATE SET
                        conta=excluded.conta,confianca=excluded.confianca,motivo=excluded.motivo,modelo=excluded.modelo,quando=excluded.quando''',
                               (cid, k, conta, conf, str(g.get('motivo') or '')[:300], IA.config()['modelo'], agora))
                    sugeridos += 1
        return {'grupos': len(ordem), 'sugeridos': sugeridos,
                'mensagem': f'A IA sugeriu conta para {sugeridos} de {plur(len(ordem), "grupo", "grupos")}. Elas aparecem como "Sugestão da IA" e só valem depois da sua aprovação.'}
    from starlette.concurrency import run_in_threadpool
    return await run_in_threadpool(_corpo)


@router.delete('/company/{company_id}/agentes/sugestoes')
def limpar_sugestoes(company_id: str, req: Request):
    _local(req); cid = only(company_id)
    with _db() as db:
        _schema(db)
        n = db.execute('DELETE FROM ia_sugestoes WHERE company_id=?', (cid,)).rowcount
    return {'removidas': n}


# ================================================================== Conciliação: revisor (regras locais)

def revisar_itens(itens, plan, params, bank_code, conferido_pelo_banco=True):
    """Pontos de revisão nos lançamentos com conta (aprovados ou sugeridos). Não bloqueia nada."""
    achados = []
    por_conta = defaultdict(list)
    for s in itens:
        ln = (s.get('lines') or [{}])[0]
        if not ln.get('debit'):
            continue
        entrada = Decimal(s['amount']) > 0
        contra = ln['credit'] if entrada else ln['debit']
        por_conta[contra].append(abs(Decimal(s['amount'])))
    medianas = {c: sorted(v)[len(v) // 2] for c, v in por_conta.items() if len(v) >= 5}
    vistos = defaultdict(list)
    for s in itens:
        ln = (s.get('lines') or [{}])[0]
        if not ln.get('debit'):
            continue
        entrada = Decimal(s['amount']) > 0
        contra = str(ln['credit'] if entrada else ln['debit'])
        cl = str((plan.get(contra) or {}).get('class_code') or '')
        nome = (plan.get(contra) or {}).get('description', '')
        v = abs(Decimal(s['amount']))
        base = {'bank_row': s['bank_row'], 'data': s['date'], 'valor': s['amount'], 'historico': s['history'][:120],
                'conta': contra, 'conta_nome': nome, 'aprovado': s['decision']['status'] == 'APROVADO'}
        if entrada and cl.startswith('4'):
            achados.append({**base, 'tipo': 'natureza', 'gravidade': 'atencao',
                            'texto': f'Entrada no banco creditando conta de custo/despesa ({nome}). Só faz sentido em estorno, reembolso ou devolução.'})
        if not entrada and cl.startswith('3'):
            achados.append({**base, 'tipo': 'natureza', 'gravidade': 'atencao',
                            'texto': f'Saída do banco debitando conta de receita ({nome}). Só faz sentido em devolução/cancelamento de venda.'})
        if not entrada and params.get('client_account') and contra == str(params['client_account']):
            achados.append({**base, 'tipo': 'papel', 'gravidade': 'atencao', 'texto': 'Pagamento lançado na conta de clientes: confira se é devolução a cliente.'})
        if entrada and params.get('supplier_account') and contra == str(params['supplier_account']):
            achados.append({**base, 'tipo': 'papel', 'gravidade': 'atencao', 'texto': 'Recebimento lançado na conta de fornecedores: confira se é devolução de fornecedor.'})
        m = medianas.get(contra)
        if m and m > 0 and v > m * 20 and v > 1000:
            achados.append({**base, 'tipo': 'valor', 'gravidade': 'info',
                            'texto': f'Valor {_br_num(v / m, 0)}× maior que o normal desta conta (mediana R$ {_br_num(m)}).'})
        k = (s['date'], s['amount'], contra)
        vistos[k].append(s)
    # duplicidade só preocupa quando os movimentos NÃO foram confirmados pelo banco (modo só financeiro sem
    # extrato): no extrato, dois débitos iguais no mesmo dia são dois débitos de verdade
    for (d, a, c), ss in ([] if conferido_pelo_banco else vistos.items()):
        if len(ss) > 1 and c != str(params.get('transit_account') or '') and abs(Decimal(a)) >= 100:
            for s in ss[1:]:
                achados.append({'bank_row': s['bank_row'], 'data': d, 'valor': a, 'historico': s['history'][:120], 'conta': c,
                                'conta_nome': (plan.get(c) or {}).get('description', ''), 'aprovado': s['decision']['status'] == 'APROVADO',
                                'tipo': 'duplicidade', 'gravidade': 'atencao',
                                'texto': f'Mesmo dia, mesmo valor e mesma conta em {len(ss)} lançamentos: confira se não é o mesmo pagamento duas vezes.'})
    ordem = {'atencao': 0, 'info': 1}
    achados.sort(key=lambda x: (ordem.get(x['gravidade'], 2), x['data']))
    return achados


@router.get('/company/{company_id}/agentes/revisar')
def revisar(company_id: str, req: Request, bank_upload_id: str = '', finance_source_id: str = ''):
    _local(req, False); cid = only(company_id); ensure_plan(cid)
    from hub_motor_v109 import _compute, _load_config
    with _db() as db:
        out, plan = _compute(db, cid, bank_upload_id, finance_source_id)
        params, _, _, _ = _load_config(db, cid)
    itens = [s for s in out['items'] if s['decision']['status'] == 'APROVADO' or s.get('contra')]
    conferido = not out.get('fechamento') or bool(out.get('conferido_com_extrato'))
    ach = revisar_itens(itens, plan, params, out['bank_code'], conferido)
    return {'revisados': len(itens), 'achados': ach[:200], 'total': len(ach),
            'resumo': (f'{plur(len(ach), "ponto", "pontos")} para revisar em {plur(len(itens), "lançamento", "lançamentos")} com conta.' if ach
                       else f'Nenhum ponto de atenção nos {plur(len(itens), "lançamento", "lançamentos")} com conta.')}


# ================================================================== Conciliação: investigador de diferenças

def hipoteses_diferenca(faltam, sobram):
    """faltam: só no banco; sobram: só no financeiro. Lista de explicações prováveis (para conferir)."""
    hip, usados_f, usados_s = [], set(), set()
    cent = lambda v: int((Decimal(str(v)) * 100).to_integral_value())
    dia = lambda d: date.fromisoformat(str(d)[:10])
    for i, s in enumerate(sobram):
        for j, f in enumerate(faltam):
            if j in usados_f or i in usados_s:
                continue
            vs, vf = cent(s['valor']), cent(f['valor'])
            dd = abs((dia(s['data']) - dia(f['data'])).days)
            if vs == vf and 0 < dd <= 5:
                hip.append({'tipo': 'data', 'texto': f'Mesmo valor (R$ {_br_num(Decimal(vf) / 100)}) com data diferente: financeiro {_br_data(s["data"])}, banco {_br_data(f["data"])}. Provável lançamento com a data trocada.',
                            'financeiro': s, 'banco': f}); usados_f.add(j); usados_s.add(i)
            elif vs == -vf and dd <= 5:
                hip.append({'tipo': 'sinal', 'texto': f'R$ {_br_num(abs(Decimal(vf)) / 100)} aparece como {"entrada" if vs > 0 else "saída"} no financeiro e {"entrada" if vf > 0 else "saída"} no banco. Provável sinal invertido.',
                            'financeiro': s, 'banco': f}); usados_f.add(j); usados_s.add(i)
            elif (vs > 0) == (vf > 0) and vs != vf and sorted(str(abs(vs))) == sorted(str(abs(vf))) and dd <= 5:
                hip.append({'tipo': 'digitacao', 'texto': f'Valores com os mesmos algarismos em outra ordem: financeiro R$ {_br_num(Decimal(vs) / 100)}, banco R$ {_br_num(Decimal(vf) / 100)}. Provável erro de digitação.',
                            'financeiro': s, 'banco': f}); usados_f.add(j); usados_s.add(i)
    # um lançamento do financeiro = soma de 2 ou 3 do banco no mesmo dia (ou o contrário)
    from itertools import combinations
    def soma(um, lista, usados, lado_um, lado_lista):
        for i, a in enumerate(um):
            if i in usados[0]:
                continue
            alvo = cent(a['valor'])
            cand = [(j, b) for j, b in enumerate(lista) if j not in usados[1] and str(b['data'])[:10] == str(a['data'])[:10] and (cent(b['valor']) > 0) == (alvo > 0)]
            achou = None
            for n in (2, 3):
                for combo in combinations(cand[:12], n):
                    if sum(cent(b['valor']) for _, b in combo) == alvo:
                        achou = combo; break
                if achou:
                    break
            if achou:
                usados[0].add(i); usados[1].update(j for j, _ in achou)
                hip.append({'tipo': 'soma', 'texto': f'{lado_um} de R$ {_br_num(Decimal(alvo) / 100)} em {_br_data(a["data"])} = soma de {len(achou)} lançamentos do {lado_lista} no mesmo dia. Provável lançamento agrupado de um lado e separado do outro.',
                            lado_um.lower(): a, lado_lista: [b for _, b in achou]})
    soma(sobram, faltam, (usados_s, usados_f), 'Financeiro', 'banco')
    soma(faltam, sobram, (usados_f, usados_s), 'Banco', 'financeiro')
    resto_f = [f for j, f in enumerate(faltam) if j not in usados_f]
    resto_s = [s for i, s in enumerate(sobram) if i not in usados_s]
    tar = [f for f in resto_f if re.search(r'TAR|TARIFA|IOF|JUROS|RENTAB|REND|APLIC|RESGATE|CESTA|MANUT', str(f.get('descricao', '')).upper())]
    if tar:
        hip.append({'tipo': 'banco', 'texto': f'{plur(len(tar), "movimento típico", "movimentos típicos")} do banco (tarifa, rendimento, IOF, aplicação) que o financeiro não registra, somando R$ {_br_num(sum((Decimal(str(x["valor"])) for x in tar), Z))}. Com o extrato importado eles já entram no arquivo da Domínio.',
                    'banco': tar[:10]})
    outros = [f for f in resto_f if f not in tar]
    if outros:
        hip.append({'tipo': 'falta', 'texto': f'{plur(len(outros), "movimento", "movimentos")} do banco sem explicação no financeiro (R$ {_br_num(sum((Decimal(str(x["valor"])) for x in outros), Z))}). Pergunte ao cliente.', 'banco': outros[:10]})
    if resto_s:
        hip.append({'tipo': 'sobra', 'texto': f'{plur(len(resto_s), "lançamento", "lançamentos")} do financeiro sem movimento no banco (R$ {_br_num(sum((Decimal(str(x["valor"])) for x in resto_s), Z))}): duplicidade, pagamento não feito ou feito por outra conta.', 'financeiro': resto_s[:10]})
    return hip


@router.get('/company/{company_id}/agentes/diferencas')
def diferencas(company_id: str, upload_id: str, req: Request):
    _local(req, False); cid = only(company_id); ensure_plan(cid)
    from financeiro_unico_v19 import conferencia, extrato_de_conferencia, _carregar_financeiro, eh_virtual
    from hub_review_v107 import _build
    with _db() as db:
        make_tables(db); company_record(db, cid)
        up = db.execute("SELECT metadata_json FROM uploads WHERE company_id=? AND id=? AND kind='bank'", (cid, upload_id)).fetchone()
        if not up or not eh_virtual(json.loads(up[0] or '{}')):
            raise HTTPException(404, 'Modo só financeiro não encontrado')
        meta = json.loads(up[0])
        c = conferencia(db, cid, upload_id)
        ext = extrato_de_conferencia(db, cid, meta)
        if not ext:
            return {'status': c.get('status'), 'diferenca': c.get('diferenca'), 'hipoteses': [],
                    'mensagem': 'Importe o extrato do mês desta conta (só para conferir) para o agente achar onde está a diferença.'}
        _, _, _, fin_rows = _carregar_financeiro(db, cid, meta['finance_source_id'])
    ini, fim = str(meta.get('start'))[:10], str(meta.get('end'))[:10]
    brows = [x for x in ext[2] if ini <= str(x.get('data', ''))[:10] <= fim]
    r = _build(brows, fin_rows)
    pb = {g['bank_row'] for g in r['groups']} | {b for x in r['residual'] for b in x['bank_rows']}
    pf = {f for g in r['groups'] for f in g.get('finance_rows', [])} | {f for x in r['residual'] for f in x.get('finance_rows', [])}
    faltam = [{'data': x['date'], 'valor': x['amount'], 'descricao': x['description']} for x in r['only_bank'] if x['row'] not in pb]
    sobram = [{'data': x['date'], 'valor': str(x['amount']), 'descricao': x.get('description', '')} for x in r['only_finance'] if x['row'] not in pf]
    hip = hipoteses_diferenca(faltam, sobram)
    return {'status': c.get('status'), 'diferenca': c.get('diferenca'), 'hipoteses': hip,
            'mensagem': ('Nada a investigar: o financeiro e o extrato têm os mesmos movimentos (só centavos, já ajustados no arquivo).' if not hip
                         else f'{plur(len(hip), "explicação provável", "explicações prováveis")} para conferir.')}


# ================================================================== Conciliação: mensagem ao cliente

def _mensagem_modelo(nome, banco, grupos, canal):
    saud = 'Olá! Tudo bem?' if canal == 'whatsapp' else 'Prezados, bom dia.'
    linhas = [saud, '', f'Estamos fechando a contabilidade de {nome} ({banco}) e precisamos entender alguns movimentos. '
              'Pode nos dizer a natureza de cada um (o que foi, e se tem nota ou contrato)?', '']
    for k, itens in grupos[:12]:
        titulo = k[1:].title() or 'Outros'
        linhas.append(f'• {titulo} ({"entradas" if k.startswith("+") else "saídas"}, {plur(len(itens), "movimento", "movimentos")}):')
        for s in itens[:4]:
            linhas.append(f'   - {_br_data(s["date"])} · R$ {_br_num(abs(Decimal(s["amount"])))} · {s["history"][:70]}')
        if len(itens) > 4:
            linhas.append(f'   - e mais {len(itens) - 4}')
    linhas += ['', 'Se preferir, respondemos com a planilha completa para preencher. Obrigado!']
    return '\n'.join(linhas)


@router.post('/company/{company_id}/agentes/mensagem-cliente')
async def mensagem_cliente(company_id: str, req: Request):
    _local(req); cid = only(company_id); ensure_plan(cid)
    obj = await req.json()
    def _corpo():  # v1.9.10: trabalho pesado fora do laço do servidor
        canal = 'whatsapp' if obj.get('canal') == 'whatsapp' else 'email'
        from hub_motor_v109 import _compute
        with _db() as db:
            make_tables(db); _schema(db)
            cnpj, nome = company_record(db, cid)
            out, _ = _compute(db, cid, obj.get('bank_upload_id', ''), obj.get('finance_source_id', ''))
            pend = [s for s in out['items'] if s['decision']['status'] != 'APROVADO' and s['layer'] == 'PENDENTE' and not s.get('fora_do_banco')]
            if not pend:
                raise HTTPException(409, 'Não há lançamentos sem contrapartida para perguntar ao cliente')
            g = defaultdict(list)
            for s in pend:
                g[chave_ia(s) or '-Outros'].append(s)
            grupos = sorted(g.items(), key=lambda kv: -sum(abs(Decimal(s['amount'])) for s in kv[1]))
            modelo = _mensagem_modelo(nome, out['bank_name'], grupos, canal)
            ok, motivo = IA.disponivel(db, cid)
            if not ok or obj.get('sem_ia'):
                return {'texto': modelo, 'ia': False, 'motivo': motivo, 'pendentes': len(pend)}
            sistema = ('Você é assistente de um escritório de contabilidade brasileiro. Reescreva a mensagem ao cliente para ficar clara, '
                       'cordial e objetiva, agrupando por assunto e perguntando o que for preciso para classificar cada movimento '
                       '(natureza, documento, se é empréstimo, adiantamento, despesa pessoal, transferência). Não invente movimentos '
                       'nem valores: use só os listados. ' + ('Formato de WhatsApp, frases curtas.' if canal == 'whatsapp' else 'Formato de e-mail com assunto na primeira linha.'))
            try:
                texto = IA.perguntar(db, cid, 'mensagem_cliente', sistema, modelo, max_tokens=2000)
            except IA.IAIndisponivel as e:
                return {'texto': modelo, 'ia': False, 'motivo': str(e), 'pendentes': len(pend)}
            return {'texto': texto.strip(), 'ia': True, 'pendentes': len(pend)}
    from starlette.concurrency import run_in_threadpool
    return await run_in_threadpool(_corpo)


# ================================================================== Radar 360 / Demonstrativos: analista

def _D(v):
    try:
        return Decimal(str(v)) if v not in (None, '') else None
    except Exception:
        return None


def resumo_para_analista(radar):
    """Recorte compacto e numérico do Radar para o analista (regras e IA)."""
    bal, cmp = radar.get('balancete') or {}, radar.get('comparativo') or {}
    est = bal.get('structure') or {}
    ind = [{'indicador': i['label'], 'inicio': i.get('start'), 'atual': i.get('value'), 'melhor': i.get('better'), 'formula': i.get('formula')}
           for i in bal.get('indicators') or []]
    dre_m = {l['label']: l['values'] for l in cmp.get('dre') or []}
    alerts = bal.get('alerts') or []
    cont = defaultdict(int)
    for a in alerts:
        cont[f'{a["rule"]} ({a["severity"]})'] += 1
    revisar = [f'{a["code"]} {a["description"]}: {a["details"]}' for a in alerts if a.get('severity') == 'REVISAR'][:12]
    # contas de resultado com maior variação no último mês × média dos anteriores
    periodos = cmp.get('periods') or []
    variacoes = []
    if len(periodos) >= 3:
        ult, ant = periodos[-1], periodos[:-1]
        for l in cmp.get('lines') or []:
            if not l.get('analytic') or str(l.get('cls', ''))[:1] not in ('3', '4'):
                continue
            vals = l.get('values') or {}
            u = _D(vals.get(ult)) or Z
            media = sum(((_D(vals.get(p)) or Z) for p in ant), Z) / len(ant)
            if abs(u - media) > 0:
                variacoes.append((abs(u - media), l['desc'], str(l['cls']), u, media))
        variacoes.sort(reverse=True)
    return {'empresa': (radar.get('company') or {}).get('name'), 'balancete_periodo': f'{bal.get("start")} a {bal.get("end")}',
            'comparativo_periodo': f'{periodos[0]} a {periodos[-1]}' if periodos else None,
            'estrutura_inicio': est.get('prev'), 'estrutura_atual': est.get('curr'), 'dre_acumulada': bal.get('dre_ytd'),
            'dre_mensal': dre_m, 'indicadores': ind, 'alertas_por_tipo': dict(cont), 'alertas_a_revisar': revisar,
            'maiores_variacoes_ultimo_mes': [{'conta': d, 'classificacao': c, 'ultimo_mes': str(u), 'media_anterior': str(m.quantize(Decimal('0.01')))}
                                             for _, d, c, u, m in variacoes[:12]],
            'conferencia_comparativo_balancete': (radar.get('check') or {}).get('status'),
            'depreciacao': _depreciacao(bal.get('rows') or [])}


_RX_DEPR = re.compile(r'DEPRECIA|AMORTIZA|EXAUST', re.I)
_RX_IMOB = re.compile(r'IMOBILIZ|INTANG', re.I)


def _depreciacao(rows):
    """v3.0.49 (sugestão da Emile): imobilizado/intangível com saldo e a depreciação/amortização do período.
    Conta redutora = descrição com DEPRECIA/AMORTIZA/EXAUST dentro do grupo do imobilizado/intangível (ou do ativo não
    circulante). Movimento do período = crédito da redutora; sem crédito em nenhuma, o lançamento pode ter faltado."""
    if not rows:
        return None
    grupos = [r for r in rows if _RX_IMOB.search(str(r.get('desc') or '')) and not _RX_DEPR.search(str(r.get('desc') or ''))
              and str(r.get('cls', '')).startswith('1')]
    raizes = sorted({str(g['cls']) for g in grupos}, key=len)
    raizes = [c for c in raizes if not any(c != o and c.startswith(o + '.') for o in raizes)]
    if not raizes:
        return None
    dentro = lambda r: any(str(r.get('cls', '')) == c or str(r.get('cls', '')).startswith(c + '.') for c in raizes)
    folhas = [r for r in rows if r.get('leaf') and dentro(r)]
    bens = [r for r in folhas if not _RX_DEPR.search(str(r.get('desc') or ''))]
    redut = [r for r in folhas if _RX_DEPR.search(str(r.get('desc') or ''))]
    custo = sum((abs(_D(r.get('curr')) or Z) for r in bens), Z)
    mov = sum((abs(_D(r.get('credit')) or Z) for r in redut), Z)
    acum = sum((abs(_D(r.get('curr')) or Z) for r in redut), Z)
    paradas = [r['desc'] for r in redut if (abs(_D(r.get('curr')) or Z)) > 0 and not (_D(r.get('credit')) or Z)]
    return {'grupos': [g['desc'] for g in grupos if str(g['cls']) in raizes], 'custo': str(custo), 'acumulada': str(acum),
            'no_periodo': str(mov), 'contas_redutoras': len(redut), 'sem_movimento': paradas[:6]}


def leitura_automatica(r):
    """Pontos objetivos, por regra, a partir do resumo. Servem sozinhos e também orientam a IA."""
    P = []
    add = lambda tipo, grav, titulo, texto: P.append({'tipo': tipo, 'gravidade': grav, 'titulo': titulo, 'texto': texto})
    ind = {i['indicador']: i for i in r['indicadores']}
    def val(nome, k='atual'):
        return _D((ind.get(nome) or {}).get(k))
    lc, lc0 = val('Liquidez corrente'), val('Liquidez corrente', 'inicio')
    if lc is not None:
        if lc < 1:
            add('financeiro', 'alta', 'Liquidez corrente abaixo de 1', f'O ativo circulante cobre {_br_num(lc)}× o passivo circulante: faltaria dinheiro de curto prazo para pagar as dívidas de curto prazo.')
        elif lc0 and lc < lc0 * Decimal('0.8'):
            add('financeiro', 'media', 'Liquidez corrente caiu', f'De {_br_num(lc0)} para {_br_num(lc)} no período.')
    li, li0 = val('Liquidez imediata'), val('Liquidez imediata', 'inicio')
    if li is not None and li0 and li0 > 0 and li < li0 * Decimal('0.2'):
        add('financeiro', 'alta', 'Caixa quase zerado frente às dívidas de curto prazo', f'Liquidez imediata foi de {_br_num(li0, 4)} para {_br_num(li, 4)}: o disponível ficou muito pequeno perto do passivo circulante.')
    en = val('Endividamento geral')
    if en is not None and en > Decimal('0.7'):
        add('financeiro', 'media', 'Endividamento alto', f'{_br_num(en * 100, 1)}% do ativo é financiado por terceiros.')
    cp = val('Dívida de curto prazo')
    if cp is not None and cp > Decimal('0.85'):
        add('financeiro', 'media', 'Dívida concentrada no curto prazo', f'{_br_num(cp * 100, 1)}% das dívidas vencem no curto prazo.')
    dre = r.get('dre_acumulada') or {}
    rb, ded, ir, antes = _D(dre.get('receita_bruta')), _D(dre.get('deducoes')), _D(dre.get('ir_csll')), _D(dre.get('resultado_antes'))
    if rb and rb > 0 and ded is not None:
        add('tributario', 'info', 'Peso dos tributos sobre a receita', f'Deduções (tributos sobre vendas, devoluções) = {_br_num(ded / rb * 100, 1)}% da receita bruta no período.')
    if antes and antes > 0 and ir is not None:
        efetiva = (ir / antes * 100) if antes else Z
        if efetiva < 15:
            add('tributario', 'alta', 'IRPJ/CSLL muito abaixo do esperado para o lucro',
                f'IRPJ/CSLL contabilizados = R$ {_br_num(ir)} sobre resultado antes dos tributos de R$ {_br_num(antes)} ({_br_num(efetiva, 2)}%). '
                'No Lucro Real a carga nominal é de até 34%. Verifique se falta a provisão do período, se há prejuízo fiscal a compensar, incentivo ou se o regime é outro.')
    if rb and rb > Decimal('78000000'):
        add('tributario', 'media', 'Receita acima do limite do Lucro Presumido',
            f'Receita bruta de R$ {_br_num(rb)} no período, acima de R$ 78 milhões/ano: a empresa fica obrigada ao Lucro Real (Lei 9.718/1998, art. 14). Confirme o regime adotado.')
    mb, ml = val('Margem bruta'), val('Margem líquida')
    if mb is not None and ml is not None:
        add('financeiro', 'info', 'Margens do período', f'Margem bruta {_br_num(mb * 100, 1)}% e margem líquida {_br_num(ml * 100, 1)}%.')
    e0, e1 = r.get('estrutura_inicio') or {}, r.get('estrutura_atual') or {}
    for k, nome, verbo in (('ativo', 'Ativo total', 'cresceu'), ('pc', 'Passivo circulante', 'cresceu'), ('estoques', 'Estoques', 'cresceram'), ('pl', 'Patrimônio líquido', 'cresceu')):
        a, b = _D(e0.get(k)), _D(e1.get(k))
        if a and b and a > 0 and b / a > 5:
            add('contabil', 'media', f'{nome} {verbo} {_br_num(b / a, 1)} vezes', f'De R$ {_br_num(a)} para R$ {_br_num(b)}. Confirme se o crescimento é real ou se há saldo importado em duplicidade/sem baixa.')
    rec = (r.get('dre_mensal') or {}).get('Receita bruta') or {}
    meses = sorted(rec)
    if len(meses) >= 4:
        u = _D(rec[meses[-1]]) or Z
        media = sum(((_D(rec[m]) or Z) for m in meses[:-1]), Z) / (len(meses) - 1)
        if media > 0 and (u > media * Decimal('1.5') or u < media * Decimal('0.5')):
            add('financeiro', 'info', 'Receita do último mês fora do padrão', f'{meses[-1]}: R$ {_br_num(u)} contra média de R$ {_br_num(media)} nos meses anteriores.')
    al = r.get('alertas_por_tipo') or {}
    inv = sum(v for k, v in al.items() if k.startswith('NATUREZA_INVERTIDA'))
    if inv:
        add('contabil', 'media', 'Contas com saldo de natureza invertida', f'{plur(inv, "conta", "contas")} com saldo do lado contrário ao natural (ex.: fornecedor devedor, caixa credor). Revise antes de entregar demonstrativos.')
    if r.get('conferencia_comparativo_balancete') == 'DIVERGENTE':
        add('contabil', 'alta', 'Comparativo e Balancete não batem', 'A soma dos meses do Comparativo difere do Balancete: os demonstrativos podem estar incompletos.')
    dp = r.get('depreciacao')     # v3.0.49: lembrete da depreciação/amortização (sugestão da Emile)
    if dp and _D(dp['custo']) and _D(dp['custo']) > 0:
        if not dp['contas_redutoras']:
            add('contabil', 'alta', 'Imobilizado/intangível sem conta de depreciação',
                f'Há R$ {_br_num(_D(dp["custo"]))} em {", ".join(dp["grupos"])} e nenhuma conta de depreciação ou amortização acumulada no balancete. '
                'Verifique se os bens são depreciáveis (terrenos não são) e se a depreciação está sendo lançada.')
        elif not _D(dp['no_periodo']):
            add('contabil', 'alta', 'Depreciação e amortização não lançadas no período',
                f'{", ".join(dp["grupos"])}: R$ {_br_num(_D(dp["custo"]))} em bens e nenhuma depreciação/amortização creditada no período '
                f'(acumulada parada em R$ {_br_num(_D(dp["acumulada"]))}). Confira se o lançamento do mês foi feito.')
        else:
            txt = (f'R$ {_br_num(_D(dp["no_periodo"]))} lançados no período sobre R$ {_br_num(_D(dp["custo"]))} em bens '
                   f'(acumulada R$ {_br_num(_D(dp["acumulada"]))}).')
            if dp['sem_movimento']:
                txt += ' Sem lançamento no período: ' + '; '.join(dp['sem_movimento']) + '. Confira se esses bens já estão totalmente depreciados.'
            add('contabil', 'media' if dp['sem_movimento'] else 'info', 'Depreciação e amortização do período', txt)
    ordem = {'alta': 0, 'media': 1, 'info': 2}
    P.sort(key=lambda p: ordem.get(p['gravidade'], 3))
    return P


SISTEMA_ANALISTA = (
    'Você é um analista financeiro e tributário sênior de um escritório de contabilidade brasileiro. Escreva um parecer '
    'para o contador responsável (não para o cliente final), sobre a situação da empresa a partir dos números fornecidos. '
    'Regras: use SOMENTE os números dados (cite-os); não invente fatos; quando algo for hipótese, diga que é hipótese e '
    'o que confirmar; não dê conclusão tributária definitiva — aponte o risco e a verificação; seja direto e prático. '
    'Considere liquidez, endividamento, margens, evolução mês a mês, estrutura patrimonial, carga tributária efetiva, '
    'regime tributário provável e consistência contábil (alertas). '
    'Responda SOMENTE com JSON: {"resumo":"3 a 5 frases","situacao":"boa|atencao|critica",'
    '"pontos":[{"titulo":"...","tipo":"financeiro|tributario|contabil","gravidade":"alta|media|info","texto":"2 a 4 frases com números"}],'
    '"perguntas_ao_cliente":["..."],"proximos_passos":["..."]}')


@router.get('/company/{company_id}/agentes/analista')
def analista_ver(company_id: str, req: Request, ferramenta: str = 'radar'):
    """Leitura automática (sempre) + último parecer da IA guardado."""
    _local(req, False); cid = only(company_id)
    from radar_v2 import radar as radar_dados
    r = radar_dados(cid, req)
    if not r.get('balancete'):
        return {'leitura': [], 'parecer': None, 'mensagem': 'Importe o Balancete (e o Comparativo) para o analista trabalhar.'}
    resumo = resumo_para_analista(r)
    with _db() as db:
        _schema(db)
        row = db.execute('SELECT parecer_json,modelo,quando,referencia FROM ia_pareceres WHERE company_id=? AND ferramenta=? ORDER BY quando DESC LIMIT 1',
                         (cid, ferramenta)).fetchone()
        ok, motivo = IA.disponivel(db, cid)
    parecer = {'conteudo': json.loads(row[0]), 'modelo': row[1], 'quando': row[2], 'referencia': row[3]} if row else None
    ref = f'{resumo["balancete_periodo"]} · {resumo["comparativo_periodo"]}'
    if parecer:
        parecer['desatualizado'] = parecer['referencia'] != ref
    return {'leitura': leitura_automatica(resumo), 'parecer': parecer, 'ia_disponivel': ok, 'ia_motivo': motivo, 'referencia': ref}


@router.post('/company/{company_id}/agentes/analista')
async def analista_gerar(company_id: str, req: Request):
    _local(req); cid = only(company_id)
    obj = await req.json() if (await req.body()) else {}
    def _corpo():  # v1.9.10: trabalho pesado fora do laço do servidor
        ferramenta = 'demonstrativos' if obj.get('ferramenta') == 'demonstrativos' else 'radar'
        from radar_v2 import radar as radar_dados
        r = radar_dados(cid, req)
        if not r.get('balancete'):
            raise HTTPException(409, 'Importe o Balancete antes de pedir o parecer')
        resumo = resumo_para_analista(r)
        leitura = leitura_automatica(resumo)
        foco = ('Foco: relatório de demonstrativos (DRE e Balanço) que o escritório vai entregar ao cliente.' if ferramenta == 'demonstrativos'
                else 'Foco: diagnóstico geral da empresa no período, com o que mudou no último mês.')
        usuario = (foco + '\n\nDados da empresa (JSON, valores em R$, índices como fração):\n' + json.dumps(resumo, ensure_ascii=False, default=str)
                   + '\n\nPontos já identificados pelas regras automáticas (confirme, aprofunde ou descarte com justificativa):\n'
                   + json.dumps(leitura, ensure_ascii=False))
        with _db() as db:
            make_tables(db); _schema(db); company_record(db, cid)
            try:
                texto = IA.perguntar(db, cid, 'analista_' + ferramenta, SISTEMA_ANALISTA, usuario, max_tokens=5000)
                dados = IA.json_da_resposta(texto)
            except IA.IAIndisponivel as e:
                raise HTTPException(409 if 'desligada' in str(e) or 'autorizada' in str(e) or 'Falta a chave' in str(e) else 502, str(e))
            if not isinstance(dados, dict) or not dados.get('resumo'):
                raise HTTPException(502, 'A IA não devolveu um parecer válido. Tente de novo.')
            limpo = {'resumo': str(dados.get('resumo'))[:2000], 'situacao': str(dados.get('situacao') or '')[:10],
                     'pontos': [{k: str(p.get(k) or '')[:1200] for k in ('titulo', 'tipo', 'gravidade', 'texto')} for p in (dados.get('pontos') or [])[:15] if isinstance(p, dict)],
                     'perguntas_ao_cliente': [str(x)[:400] for x in (dados.get('perguntas_ao_cliente') or [])[:10]],
                     'proximos_passos': [str(x)[:400] for x in (dados.get('proximos_passos') or [])[:10]]}
            ref = f'{resumo["balancete_periodo"]} · {resumo["comparativo_periodo"]}'
            db.execute('INSERT INTO ia_pareceres VALUES (?,?,?,?,?,?,?)', (secrets.token_urlsafe(10), cid, ferramenta, ref,
                       json.dumps(limpo, ensure_ascii=False), IA.config()['modelo'], IA._agora()))
        return {'parecer': {'conteudo': limpo, 'modelo': IA.config()['modelo'], 'quando': IA._agora(), 'referencia': ref, 'desatualizado': False},
                'leitura': leitura}
    from starlette.concurrency import run_in_threadpool
    return await run_in_threadpool(_corpo)
