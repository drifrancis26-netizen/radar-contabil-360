"""v1.9.2 — Modo "só financeiro": o relatório financeiro vira a lista de movimentos a classificar,
sem o extrato do banco, e uma conferência de saldo faz o papel de prova independente.

    saldo inicial da conta  +  movimento do financeiro  =  saldo final informado pelo banco

Regras do projeto preservadas:
- nada é aprovado, lançado ou baixado aqui; os movimentos entram como PENDENTES de decisão humana;
- o saldo inicial vem do Balancete (fonte de saldo), depois do próprio financeiro, ou é digitado;
- o saldo final do banco é informado pelo operador (internet banking / OFX); sem ele a conferência
  fica "sem dado" e o fechamento do mês não é dado como conferido;
- se a conta não fecha, o Saldovera avisa e, havendo extrato real do mesmo período, lista o que
  está só no banco (tarifas, rendimentos, IOF, transferências que o financeiro não registra).

Implementação: grava um "extrato virtual" (uploads kind='bank', metadata.origem='financeiro') com as
linhas do financeiro. Assim decisões, memória, exportação para o sistema contábil e fechamento continuam
funcionando sem nenhuma rota nova de lançamentos. O vínculo linha a linha com o financeiro é
direto (a linha i do extrato virtual é a linha i do financeiro).
"""
from __future__ import annotations

from texto_pt import plur
import hashlib
import json
import re
import secrets
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from fastapi import APIRouter, HTTPException, Request

from hub_api import _db, _local
from hub_setup import only, company_record, make_tables
from hub_v08 import ensure_plan, source_tables
from hub_imports import dec, br

router = APIRouter(prefix='/api/v17')
Z = Decimal('0')
TOL = Decimal('0.01')
ORIGEM = 'financeiro'


def _now():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


def _vs(x):
    """Valor de um saldo do metadado, venha como {'valor': ..} (leitores de banco) ou como texto (leitor universal)."""
    return x.get('valor') if isinstance(x, dict) else (x if x not in ('',) else None)


def _num(v):
    """Decimal de '1.234,56' / '-10,00' / 12.5; None se vazio. ValueError se inválido."""
    if v is None or str(v).strip() == '':
        return None
    return dec(v)


def _s(v):
    return None if v is None else str(Decimal(v).quantize(Decimal('0.01')))


def _br(iso):
    return f'{iso[8:10]}/{iso[5:7]}/{iso[:4]}' if len(iso or '') >= 10 else (iso or '')


def _m(v):
    q = Decimal(v).quantize(Decimal('0.01'))
    return ('-' if q < 0 else '') + f'{abs(q):,.2f}'.replace(',', 'X').replace('.', ',').replace('X', '.')


def eh_virtual(meta):
    return isinstance(meta, dict) and meta.get('origem') == ORIGEM


# ------------------------------------------------------------------ linhas

def texto_da_linha(r, empresa=''):
    """v3.0.52: histórico da linha do modo só financeiro. A Observação do lançamento vem primeiro ("CEASA",
    "TRANSPORTE PEDRO"); a pessoa do título entra depois, exceto quando é a própria empresa (Raffinato lança muito
    título no nome da empresa, e o histórico virava só "RANCHO DO CUPIM LAURO DE FREITAS" sem dizer o que era)."""
    from classifier_v109 import mesmo_nome
    pessoa = str(r.get('pessoa') or r.get('favorecido') or '').strip()
    desc = str(r.get('descricao') or '').strip()
    obs = re.sub(r'\s+', ' ', str(r.get('observacao_grupo') or r.get('observacao') or '')).strip()
    propria = lambda n: bool(empresa and n) and mesmo_nome(n, empresa)
    if propria(pessoa):
        pessoa = ''
    if propria(desc) or (pessoa and desc.upper() == pessoa.upper()):
        desc = ''
    partes = []
    for x in (obs, desc, pessoa):
        if x and not any(x.upper() in p.upper() for p in partes):
            partes.append(x)
    return ' - '.join(partes)


def linhas_do_financeiro(rows, empresa=''):
    """Financeiro -> linhas no formato do extrato. A linha i continua sendo a linha i do financeiro."""
    out = []
    for i, r in enumerate(rows):
        pessoa = str(r.get('pessoa') or '').strip()
        texto = texto_da_linha(r, empresa) or str(r.get('descricao') or '').strip()
        out.append({'data': str(r.get('data', ''))[:10], 'valor': r.get('valor'), 'descricao': texto or 'Sem descrição',
                    'favorecido': pessoa, 'documento': r.get('documento', ''), 'natureza': r.get('natureza', ''),
                    'estorno': r.get('estorno', 'NAO'), 'referencia': f'financeiro:{i}'})
    return out


def extrato_de_conferencia(db, cid, meta):
    """Extrato real da mesma conta que cobre o período INTEIRO do modo só financeiro (o mais recente)."""
    ini, fim = str(meta.get('start') or '')[:10], str(meta.get('end') or '')[:10]
    melhor = None
    for uid, m_json, rows_json, quando, nome in db.execute('''SELECT u.id,u.metadata_json,e.rows_json,u.imported_at,u.filename FROM uploads u JOIN extractions e
            ON e.upload_id=u.id AND e.company_id=u.company_id WHERE u.company_id=? AND u.kind='bank' ''', (cid,)):
        m = json.loads(m_json or '{}')
        if eh_virtual(m) or m.get('bank_id') != meta.get('bank_id'):
            continue
        if str(m.get('start') or '')[:10] <= ini and str(m.get('end') or '')[:10] >= fim and (not melhor or quando > melhor[3]):
            melhor = (uid, dict(m, filename=nome), json.loads(rows_json), quando)
    return melhor


def movimentos_do_virtual(db, cid, meta, braw, fin_rows):
    """v1.9.5 — com o extrato do banco importado para conferir, o arquivo do sistema contábil passa a fechar com o banco:
      * par com diferença de centavos: o lançamento leva o VALOR DO BANCO (o do financeiro fica anotado);
      * movimento que só o banco tem (tarifa, rendimento, IOF): entra como lançamento novo, no fim da lista;
      * lançamento que só o financeiro tem: marcado "fora do banco" e não pode ser aprovado.
    Sem extrato cobrindo o período inteiro, nada muda (o financeiro é a lista, como antes).
    Retorna (linhas, info). As linhas 0..n-1 continuam sendo as linhas do financeiro."""
    ext = extrato_de_conferencia(db, cid, meta)
    if not ext:
        return braw, {}
    from hub_review_v107 import _build
    from classifier_v109 import cents
    uid, m, brows, _ = ext
    ini, fim = str(meta.get('start') or '')[:10], str(meta.get('end') or '')[:10]
    idx_b = [i for i, x in enumerate(brows) if ini <= str(x.get('data', ''))[:10] <= fim]
    bsel = [brows[i] for i in idx_b]
    r = _build(bsel, fin_rows)
    linhas = [dict(x) for x in braw]
    ajustes, fora = {}, set()
    usados_b = {x['bank_row'] for x in r['strong'] + r['review']} | {g['bank_row'] for g in r['groups']}
    usados_f = {x['finance_row'] for x in r['strong'] + r['review']} | {f for g in r['groups'] for f in g.get('finance_rows', [])}
    for a in r['ambiguous']:
        usados_b |= set(a['bank_rows']); usados_f |= set(a['finance_rows'])
    for x in r['residual']:
        usados_b |= set(x['bank_rows']); usados_f |= set(x['finance_rows'])
        try:
            dif = int((Decimal(str(x.get('diferenca') or 0)) * 100).to_integral_value())
        except Exception:
            dif = 0
        if not dif or not x['finance_rows']:
            continue
        alvo = max(x['finance_rows'], key=lambda j: abs(cents(fin_rows[j]['valor'])))
        antes = cents(linhas[alvo]['valor'])
        depois = antes + dif
        if depois == 0 or (antes > 0) != (depois > 0):
            continue
        linhas[alvo]['valor'] = br(Decimal(depois) / 100)
        ajustes[alvo] = {'financeiro': _s(Decimal(antes) / 100), 'banco': _s(Decimal(depois) / 100), 'diferenca': _s(Decimal(dif) / 100)}
    for x in r['only_finance']:
        if x['row'] not in usados_f:
            fora.add(x['row'])
    so_banco = sorted((i for i in range(len(bsel)) if i not in usados_b), key=lambda i: (str(bsel[i].get('data', '')), i))
    base = len(linhas)
    for i in so_banco:
        b = bsel[i]
        linhas.append({'data': str(b.get('data', ''))[:10], 'valor': b['valor'], 'descricao': b.get('descricao', ''),
                       'favorecido': b.get('favorecido', ''), 'cnpj_cpf': b.get('cnpj_cpf', ''), 'documento': b.get('documento', ''),
                       'referencia': f'extrato:{uid}:{idx_b[i]}', 'origem': 'extrato'})
    return linhas, {'extrato_id': uid, 'extrato_nome': m.get('filename') or '', 'ajustes': ajustes, 'fora': fora,
                    'base': base, 'so_banco': len(so_banco),
                    'saldo_anterior': _vs(m.get('saldo_anterior')), 'saldo_final': _vs(m.get('saldo_final'))}


def _carregar_financeiro(db, cid, fid):
    source_tables(db)
    row = db.execute("SELECT id,filename,metadata_json,rows_json FROM v08_sources WHERE company_id=? AND kind='finance' AND id=?", (cid, fid)).fetchone()
    if not row:
        raise HTTPException(404, 'Financeiro não encontrado nesta empresa')
    return row[0], row[1], json.loads(row[2] or '{}'), json.loads(row[3] or '[]')


# ------------------------------------------------------------------ saldo inicial

def _balancetes(db, cid):
    from fechamento_v19 import _balancetes as _b
    return _b(db, cid)


def _codigo_banco(db, cid, bank_id):
    r = db.execute('SELECT dominio_code,name,account_number FROM bank_accounts WHERE company_id=? AND id=?', (cid, bank_id)).fetchone()
    return r if r else (None, None, None)


def saldo_inicial(db, cid, meta, fin_meta, fin_rows, codigo):
    """(valor Decimal|None, origem, detalhe, aviso). Ordem: digitado > Balancete > financeiro."""
    from fechamento_v19 import D, _iso
    inicio = str(meta.get('start') or '')[:10]
    manual = (meta.get('saldo_inicial') or {}).get('valor')
    # saldo impresso no próprio financeiro (Gerente MAX traz o saldo depois de cada linha)
    do_fin = D(fin_meta.get('saldo_anterior_impresso')) if fin_meta.get('saldo_anterior_impresso') not in (None, '') else None
    if do_fin is None and fin_rows:
        try:
            s0, v0 = D(fin_rows[0].get('saldo_informado')), D(fin_rows[0].get('valor'))
            if s0 is not None and v0 is not None:
                do_fin = s0 - v0
        except Exception:
            do_fin = None
    do_bal = None; det_bal = ''
    if inicio and codigo:
        dia_antes = (date.fromisoformat(inicio) - timedelta(days=1)).isoformat()
        for b in _balancetes(db, cid):
            linha = next((r for r in b['rows'] if str(r.get('codigo')) == str(codigo)), None)
            if b['end'] == dia_antes:
                do_bal = D(linha.get('saldo_atual')) if linha else Z
                det_bal = f'saldo da conta no Balancete de {_br(b["end"])}'
                break
            if b['start'] == inicio and linha is not None and D(linha.get('saldo_anterior_relatorio')) is not None:
                do_bal = D(linha.get('saldo_anterior_relatorio'))
                det_bal = f'saldo anterior da conta no Balancete que começa em {_br(b["start"])}'
                break
    if manual not in (None, ''):
        return D(manual), 'informado', 'informado por você', ''
    if do_bal is not None:
        aviso = ''
        if do_fin is not None and abs(do_bal - do_fin) >= TOL:
            aviso = (f'O financeiro começa com saldo de R$ {_m(do_fin)}, mas o Balancete tem R$ {_m(do_bal)}. '
                     'A diferença vem de antes deste mês.')
        return do_bal, 'balancete', det_bal, aviso
    if do_fin is not None:
        return do_fin, 'financeiro', 'impresso no próprio financeiro (sem Balancete do mês anterior importado)', ''
    return None, None, 'Sem Balancete do mês anterior e sem saldo no financeiro.', ''


# ------------------------------------------------------------------ conferência

def _aplicacao_automatica(db, cid, meta, data_saldo):
    """Saldo da aplicação automática no extrato real da mesma conta que termina na data do saldo (ou None)."""
    data_saldo = str(data_saldo or '')[:10]
    achado = None
    for m_json, quando in db.execute("SELECT metadata_json,imported_at FROM uploads WHERE company_id=? AND kind='bank'", (cid,)):
        m = json.loads(m_json or '{}')
        if eh_virtual(m) or m.get('bank_id') != meta.get('bank_id') or m.get('saldo_aplicacao_final') in (None, ''):
            continue
        sf = m.get('saldo_final') or {}
        fim = str((sf.get('data') if isinstance(sf, dict) else '') or m.get('end') or '')[:10]
        if fim == data_saldo and (not achado or quando > achado[1]):
            achado = (_num(m['saldo_aplicacao_final']), quando)
    return achado[0] if achado else None


def conferencia(db, cid, upload_id):
    from hub_motor_v109 import _schema as _ms  # noqa: F401  (garante as tabelas do motor)
    up = db.execute("SELECT filename,metadata_json FROM uploads WHERE company_id=? AND id=? AND kind='bank'", (cid, upload_id)).fetchone()
    if not up:
        raise HTTPException(404, 'Extrato não encontrado nesta empresa')
    meta = json.loads(up[1] or '{}')
    if not eh_virtual(meta):
        raise HTTPException(409, 'Este extrato veio do banco: a conferência de saldo só vale para o modo só financeiro')
    fid, fname, fin_meta, fin_rows = _carregar_financeiro(db, cid, meta['finance_source_id'])
    mov = sum((dec(r['valor']) for r in fin_rows), Z)
    codigo, bnome, bconta = _codigo_banco(db, cid, meta.get('bank_id'))
    ini, origem, det_ini, aviso = saldo_inicial(db, cid, meta, fin_meta, fin_rows, codigo)
    sb = meta.get('saldo_final') or {}
    banco = _num(sb.get('valor')) if sb.get('valor') not in (None, '') else None
    out = {'upload_id': upload_id, 'finance_source_id': fid, 'financeiro': fname, 'banco': f'{bnome or ""} {bconta or ""}'.strip(),
           'inicio': meta.get('start'), 'fim': meta.get('end'), 'movimentos': len(fin_rows),
           'saldo_inicial': _s(ini), 'saldo_inicial_origem': origem, 'saldo_inicial_detalhe': det_ini,
           'movimento': _s(mov), 'saldo_banco': _s(banco), 'data_saldo_banco': sb.get('data') or meta.get('end'),
           'aviso': aviso, 'faltam': [], 'faltam_total': None,
           'explicado_arredondamento': fin_meta.get('arredondamento_total') and _s(dec(fin_meta['arredondamento_total'])),
           'arredondamento_linhas': fin_meta.get('arredondamento_linhas') or 0}
    if banco is None:
        out.update(status='sem_dado', saldo_esperado=_s(ini + mov) if ini is not None else None,
                   detalhe='Informe o saldo final da conta no banco (internet banking ou OFX) para conferir o mês.')
        return out
    if ini is None:
        out.update(status='sem_dado', saldo_esperado=None,
                   detalhe='Não encontrei o saldo inicial da conta. Informe o saldo de abertura do período.')
        return out
    esperado = ini + mov
    dif = banco - esperado
    # v3.0.41: banco com aplicação automática (Safra: SALDO APLIC AUTOMATICA). O financeiro costuma tratar conta e
    #   aplicação como uma conta só; se conta corrente + aplicação do mesmo dia fecha com o financeiro, o mês fecha.
    aplic = _aplicacao_automatica(db, cid, meta, out['data_saldo_banco']) if abs(dif) >= TOL else None
    if aplic is not None and abs(banco + aplic - esperado) < TOL:
        out.update(saldo_esperado=_s(esperado), diferenca=_s(Z), status='ok', aplicacao_automatica=_s(aplic),
                   saldo_conta_corrente=_s(banco), saldo_banco=_s(banco + aplic),
                   detalhe=(f'Conta corrente R$ {_m(banco)} + aplicação automática R$ {_m(aplic)} = R$ {_m(banco + aplic)} em '
                            f'{_br(out["data_saldo_banco"])}, igual ao saldo do financeiro (R$ {_m(ini)} + R$ {_m(mov)}). O financeiro trata a '
                            f'aplicação automática como parte do banco: na contabilidade, R$ {_m(aplic)} fica em aplicação financeira '
                            '(reclassifique no fechamento) e os rendimentos da aplicação entram pelo extrato.'))
        return out
    out.update(saldo_esperado=_s(esperado), diferenca=_s(dif),
               status='ok' if abs(dif) < TOL else 'centavos' if abs(dif) < Decimal('1.00') else 'divergente')
    if out['status'] == 'centavos':
        out['detalhe'] = (f'O banco mostra R$ {_m(banco)} em {_br(out["data_saldo_banco"])} e o financeiro leva a R$ {_m(esperado)}: '
                          f'diferença de R$ {_m(dif)}, só de centavos. Costuma ser arredondamento do próprio financeiro ou tarifa '
                          'de centavos; confira antes de fechar o mês.')
        out.update(_o_que_falta(db, cid, meta, fin_rows, ini, dif, bool(fin_meta.get('start') and fin_meta.get('end'))))
    elif out['status'] == 'ok':
        out['detalhe'] = (f'R$ {_m(ini)} (saldo inicial) + R$ {_m(mov)} (movimento do financeiro) = R$ {_m(esperado)}, '
                          f'igual ao saldo do banco em {_br(out["data_saldo_banco"])}.')
    else:
        out['detalhe'] = (f'O banco mostra R$ {_m(banco)} em {_br(out["data_saldo_banco"])}, mas saldo inicial R$ {_m(ini)} + financeiro '
                          f'R$ {_m(mov)} dá R$ {_m(esperado)}. Diferença de R$ {_m(dif)}: há movimento no banco que o financeiro não tem '
                          '(tarifa, rendimento, IOF, transferência) ou o contrário.')
        out.update(_o_que_falta(db, cid, meta, fin_rows, ini, dif, bool(fin_meta.get('start') and fin_meta.get('end'))))
    return out


def _o_que_falta(db, cid, meta, fin_rows, saldo_ini=None, dif=None, periodo_impresso=True):
    """Havendo extrato real da mesma conta, explica a diferença: saldo inicial diferente, lançamentos que só
    o banco tem, centavos entre pares e dias em que o líquido difere. Só compara as datas que o extrato cobre."""
    from hub_review_v107 import _build
    ini, fim = str(meta.get('start') or ''), str(meta.get('end') or '')
    for uid, m_json, rows_json in db.execute('''SELECT u.id,u.metadata_json,e.rows_json FROM uploads u JOIN extractions e
            ON e.upload_id=u.id AND e.company_id=u.company_id WHERE u.company_id=? AND u.kind='bank' ''', (cid,)):
        m = json.loads(m_json or '{}')
        if eh_virtual(m) or m.get('bank_id') != meta.get('bank_id'):
            continue
        if not (str(m.get('start') or '') <= fim and str(m.get('end') or '') >= ini):
            continue
        # v1.9.5: só o trecho em comum (extrato de 31/08 a 03/09 não acusa agosto inteiro como "faltando").
        #   Financeiro sem período impresso: o período dele é só "da 1ª à última data", então vale o do extrato.
        if not periodo_impresso:
            ini, fim = str(m.get('start') or ini)[:10], str(m.get('end') or fim)[:10]
        a, b = max(ini, str(m.get('start') or ini)[:10]), min(fim, str(m.get('end') or fim)[:10])
        dentro = lambda x: a <= str(x.get('data', ''))[:10] <= b
        brows = [x for x in json.loads(rows_json) if dentro(x)]
        frows = [x for x in fin_rows if dentro(x)]
        r = _build(brows, frows)
        # o que o confronto já pareou (soma no dia, centavos) não está "faltando": só difere por centavos
        pareado = {g['bank_row'] for g in r['groups']} | {b_ for x in r['residual'] for b_ in x['bank_rows']}
        itens = sorted((x for x in r['only_bank'] if x['row'] not in pareado), key=lambda x: x['date'])
        pareado_f = {f for g in r['groups'] for f in g.get('finance_rows', [])} | {f for x in r['residual'] for f in x.get('finance_rows', [])}
        so_fin = sorted((x for x in r.get('only_finance', []) if x['row'] not in pareado_f), key=lambda x: x.get('date', ''))
        total = sum((Decimal(x['amount']) for x in itens), Z)
        total_fin = sum((Decimal(str(x['amount'])) for x in so_fin), Z)
        centavos = sum((Decimal(str(x['diferenca'])) for x in r['residual']), Z)
        from collections import defaultdict
        dia_b, dia_f = defaultdict(Decimal), defaultdict(Decimal)
        for x in brows:
            dia_b[str(x.get('data', ''))[:10]] += dec(x['valor'])
        for x in frows:
            dia_f[str(x.get('data', ''))[:10]] += dec(x['valor'])
        todos = sorted(set(dia_b) | set(dia_f))
        dias = [{'data': d, 'banco': _s(dia_b[d]), 'financeiro': _s(dia_f[d]), 'diferenca': _s(dia_b[d] - dia_f[d])}
                for d in todos if dia_b[d] != dia_f[d]]
        out = {'extrato_real': True, 'faltam': [{'data': x['date'], 'valor': x['amount'], 'descricao': x['description']} for x in itens[:25]],
               'faltam_total': _s(total), 'faltam_qtd': len(itens), 'faltam_origem': m.get('filename') or uid,
               'sobram': [{'data': x.get('date'), 'valor': str(x.get('amount')), 'descricao': x.get('description', '')} for x in so_fin[:25]],
               'sobram_total': _s(total_fin), 'sobram_qtd': len(so_fin),
               'explicado_centavos': _s(centavos), 'dias_total': len(todos), 'dias_diferentes': dias}
        if (a, b) != (ini, fim):
            out['extrato_parcial'] = (f'O extrato importado cobre {_br(str(m.get("start"))[:10])} a {_br(str(m.get("end"))[:10])}; '
                                      f'a conferência linha a linha vale só para {_br(a)} a {_br(b)}. Importe o extrato do período inteiro.')
        # saldo de abertura: o do extrato × o usado na conferência
        sa = _vs(m.get('saldo_anterior'))
        dif_ini = None
        if saldo_ini is not None and sa not in (None, '') and str(m.get('start') or '')[:10] <= ini:
            dif_ini = _num(sa) - saldo_ini
            out.update(saldo_inicial_banco=_s(_num(sa)), diferenca_saldo_inicial=_s(dif_ini))
        if dif is not None and 'extrato_parcial' not in out:
            partes = []
            if dif_ini:
                partes.append({'motivo': 'Saldo inicial do financeiro diferente do saldo anterior do extrato', 'valor': _s(dif_ini)})
            if total:
                partes.append({'motivo': f'{plur(len(itens), "lançamento só no banco (falta no financeiro)", "lançamentos só no banco (faltam no financeiro)")}', 'valor': _s(total)})
            if total_fin:
                partes.append({'motivo': f'{plur(len(so_fin), "lançamento só no financeiro (não aparece no banco)", "lançamentos só no financeiro (não aparecem no banco)")}', 'valor': _s(-total_fin)})
            if centavos:
                partes.append({'motivo': 'Centavos entre lançamentos que existem nos dois', 'valor': _s(centavos)})
            resto = dif - sum((_num(x['valor']) for x in partes), Z)
            out.update(composicao=partes, nao_explicado=_s(resto))
        return out
    return {}


# ------------------------------------------------------------------ rotas

@router.post('/company/{company_id}/financeiro-unico')
async def criar_ou_atualizar(company_id: str, req: Request):
    """Cria (ou atualiza os saldos de) o extrato virtual de um financeiro."""
    _local(req); cid = only(company_id); ensure_plan(cid)
    obj = await req.json()
    def _corpo():  # v1.9.10: trabalho pesado fora do laço do servidor
        fid = str(obj.get('finance_source_id') or '')
        try:
            saldo_final = _num((obj.get('saldo_final') or {}).get('valor'))
            saldo_ini = _num(obj.get('saldo_inicial'))
        except ValueError as e:
            raise HTTPException(422, str(e))
        data_saldo = str((obj.get('saldo_final') or {}).get('data') or '')[:10]
        with _db() as db:
            make_tables(db); company_record(db, cid)
            fid, fname, fin_meta, fin_rows = _carregar_financeiro(db, cid, fid)
            bank_id = fin_meta.get('bank_id')
            if not bank_id:
                raise HTTPException(409, 'Este financeiro não está vinculado a uma conta bancária. Importe-o de novo escolhendo a conta.')
            if not fin_rows:
                raise HTTPException(409, 'O financeiro não tem movimentos')
            datas = sorted(str(r.get('data', ''))[:10] for r in fin_rows if r.get('data'))
            inicio = str(fin_meta.get('start') or datas[0])[:10]; fim = str(fin_meta.get('end') or datas[-1])[:10]
            try:
                _emp = company_record(db, cid)[1]
            except Exception:
                _emp = ''
            linhas = linhas_do_financeiro(fin_rows, _emp)
            sha = hashlib.sha256(f'financeiro:{cid}:{fid}'.encode()).hexdigest()
            antigo = db.execute("SELECT id,metadata_json FROM uploads WHERE company_id=? AND kind='bank' AND sha256=?", (cid, sha)).fetchone()
            meta_ant = json.loads(antigo[1]) if antigo else {}
            meta = {'origem': ORIGEM, 'finance_source_id': fid, 'bank_id': bank_id, 'start': inicio, 'end': fim, 'count': len(linhas),
                    'netMovement': br(sum((dec(r['valor']) for r in fin_rows), Z)), 'bank': 'Financeiro (sem extrato)',
                    'warnings': ['Sem extrato do banco: os movimentos vêm do relatório financeiro e a prova é a conferência de saldo.'],
                    'saldo_final': {'data': data_saldo or fim, 'valor': _s(saldo_final)} if saldo_final is not None else meta_ant.get('saldo_final'),
                    'saldo_inicial': {'valor': _s(saldo_ini)} if 'saldo_inicial' in obj else meta_ant.get('saldo_inicial')}
            if 'saldo_final' in obj and saldo_final is None:
                meta['saldo_final'] = None
            if antigo:
                uid = antigo[0]
                db.execute('UPDATE uploads SET metadata_json=?,filename=? WHERE company_id=? AND id=?',
                           (json.dumps(meta, ensure_ascii=False), 'Financeiro sem extrato · ' + fname[:150], cid, uid))
                db.execute('UPDATE extractions SET rows_json=? WHERE company_id=? AND upload_id=?', (json.dumps(linhas, ensure_ascii=False), cid, uid))
                acao = 'FINANCEIRO_SEM_EXTRATO_ATUALIZADO'
            else:
                uid = secrets.token_urlsafe(15)
                db.execute('INSERT INTO uploads VALUES (?,?,?,?,?,?,?,?)',
                           (uid, cid, 'bank', sha, 'Financeiro sem extrato · ' + fname[:150], 0, _now(), json.dumps(meta, ensure_ascii=False)))
                db.execute('INSERT INTO extractions VALUES (?,?,?)', (uid, cid, json.dumps(linhas, ensure_ascii=False)))
                acao = 'FINANCEIRO_SEM_EXTRATO'
            from hub_motor_v109 import _schema as _ms
            _ms(db)
            db.execute('INSERT INTO motor_audit_v109 VALUES (?,?,?,?,?,?,?,?,?)',
                       (secrets.token_urlsafe(14), cid, uid, -1, acao,
                        json.dumps({'financeiro': fid, 'saldo_final': (meta.get('saldo_final') or {}).get('valor')}), 'Modo só financeiro', _now(), 'OPERADOR_LOCAL'))
            conf = conferencia(db, cid, uid)
        return {'saved': True, 'upload_id': uid, 'conferencia': conf,
                'scope': 'Nenhum lançamento foi aprovado. Os movimentos do financeiro aguardam a sua decisão.'}
    from starlette.concurrency import run_in_threadpool
    return await run_in_threadpool(_corpo)


@router.get('/company/{company_id}/financeiro-unico/{upload_id}')
def ver(company_id: str, upload_id: str, req: Request):
    _local(req, False); cid = only(company_id); ensure_plan(cid)
    with _db() as db:
        make_tables(db); company_record(db, cid)
        return conferencia(db, cid, upload_id)
