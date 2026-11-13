"""v3.0.64: o que o financeiro pagou × o que foi provisionado — o que de fato fica em aberto em Fornecedores.

Fontes (todas já guardadas no Saldovera, nada é lançado aqui):
- provisões: notas dos XML (Provisões › XML, sem as ignoradas/canceladas) e notas do relatório de entradas do MV;
- pagamentos: linhas do financeiro do MV (Extrato Bancário Conciliado) com favorecido no histórico
  ("REF. A COMPRA/SERV. DE ...", "CONTA DE ADIANTAMENTO DE ...").

Casamento, do mais seguro ao menos seguro, sempre dentro do MESMO fornecedor:
  1. valor do pagamento = líquido de uma nota (ou de uma parcela);
  2. o que sobrou do fornecedor soma igual dos dois lados (vários pagamentos para várias notas);
  3. o resto fica à vista: nota em aberto (com vencimento) e pagamento sem nota provisionada.
É ponto de conferência, não prova de pagamento: nada é baixado nem aprovado sozinho.
"""
from __future__ import annotations

import io
import json
import re
from datetime import date
from decimal import Decimal

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import Response

from classifier_v109 import Partes, _conta_parte, norm

router = APIRouter(prefix='/api/v22')
Z = Decimal('0')
CENTAVOS = Decimal('0.10')   # diferença aceita como arredondamento (e mostrada)
JANELA_MESES = 6          # notas de até 6 meses antes do período podem ser pagas nele


def _d(v):
    try:
        return Decimal(str(v).replace('.', '').replace(',', '.')) if isinstance(v, str) and ',' in v else Decimal(str(v or '0'))
    except Exception:
        return Z


def _br(v):
    s = f'{abs(Decimal(v)):,.2f}'.replace(',', 'X').replace('.', ',').replace('X', '.')
    return ('-' if Decimal(v) < 0 else '') + s


def _br_d(iso):
    iso = str(iso or '')[:10]
    return f'{iso[8:10]}/{iso[5:7]}/{iso[:4]}' if len(iso) == 10 else ''


def _menos_meses(iso, n):
    a, m = int(iso[:4]), int(iso[5:7]) - n
    while m < 1:
        a, m = a - 1, m + 12
    return f'{a:04d}-{m:02d}-01'


# ------------------------------------------------------------------ provisões guardadas

def provisoes(db, cid):
    """Notas provisionadas da empresa: [{origem, chave, fornecedor, numero, emissao, valor, parcelas, cnpj, conta}].
    v3.0.102: cnpj (dos XML) e conta = conta de crédito do fornecedor na regra das Provisões, para a conciliação
    reconhecer o fornecedor pelo CNPJ do extrato e já sugerir a conta dele."""
    out, vistas = [], set()
    try:
        cred = {f: c for f, c in db.execute('SELECT fornecedor_cod,credito FROM notas_mv_regras_v353 WHERE company_id=?', (cid,)) if c}
    except Exception:
        cred = {}
    try:
        import provisao_xml_v356 as X
        for n in X._notas(db, cid):
            if n.get('ignorada') or not n.get('fornecedor'):
                continue
            k = n['chave']
            vistas.add(k)
            out.append({'origem': 'XML', 'chave': k, 'fornecedor': n['fornecedor'], 'numero': str(n.get('numero') or ''),
                        'cnpj': re.sub(r'\D', '', str(n.get('fornecedor_cod') or '')), 'conta': cred.get(str(n.get('fornecedor_cod') or ''), ''),
                        'emissao': str(n.get('emissao') or '')[:10], 'valor': Decimal(n['liquido']),
                        'parcelas': [{'valor': Decimal(p['valor']), 'vencimento': p.get('vencimento', '')} for p in n.get('parcelas') or []]})
    except Exception:
        pass
    try:
        import notas_mv_v353 as MV
        MV._tabelas(db)
        for (blob,) in db.execute('SELECT dados FROM notas_mv_arquivos_v353 WHERE company_id=?', (cid,)):
            for n in json.loads(blob).get('notas') or []:
                n = MV._des(n)
                if n.get('devolucao') or n['chave'] in vistas or not n.get('fornecedor'):
                    continue
                vistas.add(n['chave'])
                out.append({'origem': 'MV', 'chave': n['chave'], 'fornecedor': n['fornecedor'], 'numero': str(n.get('numero') or ''),
                            'cnpj': '', 'conta': cred.get(str(n.get('fornecedor_cod') or ''), ''),
                            'emissao': str(n.get('emissao') or '')[:10], 'valor': n['liquido'],
                            'parcelas': [{'valor': p['valor'], 'vencimento': p.get('vencimento', '')} for p in n.get('parcelas') or []]})
    except Exception:
        pass
    # a mesma nota no XML e no MV (o XML de NF-e já sai quando o MV levou): fica a primeira
    unicas, chaves = [], set()
    for n in out:
        k = (n['numero'].lstrip('0'), norm(n['fornecedor'])[:12], n['valor'])
        if k in chaves:
            continue
        chaves.add(k)
        unicas.append(n)
    return unicas


def partes_motor(provs, inicio='', fim=''):
    """No formato das notas de entrada do motor de conciliação (identifica o fornecedor do movimento)."""
    ini = str(inicio or '')[:10]
    lim = _menos_meses(ini, JANELA_MESES) if len(ini) == 10 else ''
    fim = str(fim or '')[:10]
    return [{'data': n['emissao'], 'numero': n['numero'], 'parte_nome': n['fornecedor'], 'valor': str(n['valor']),
             'valor_liquido': str(n['valor']), 'origem': 'PROVISAO_' + n['origem'],
             'parte_doc': n.get('cnpj') or '', 'parte_conta': n.get('conta') or ''}
            for n in provs if (not lim or n['emissao'] >= lim) and (not fim or n['emissao'] <= fim)]


# ------------------------------------------------------------------ pagamentos do financeiro

def pagamentos(fraw):
    """Linhas do financeiro com favorecido (pagamento/adiantamento), já sem os estornos do próprio MV
    (mesmo favorecido, mesma referência, mesmo valor com sinal contrário)."""
    from mv_extrato_v301 import completar_mv
    completar_mv(fraw)
    ls = [dict(f, _i=i, _v=_d(f.get('valor'))) for i, f in enumerate(fraw)
          if f.get('operacao') in ('pagamento', 'adiantamento') and f.get('pessoa')]
    estornos = set()
    for a in ls:
        if a['_v'] <= 0 or a['_i'] in estornos:
            continue
        par = next((b for b in ls if b['_v'] == -a['_v'] and b['_i'] not in estornos and b['pessoa'] == a['pessoa']
                    and b.get('referencia_mv') == a.get('referencia_mv')), None)
        if par:
            estornos |= {a['_i'], par['_i']}
    return [p for p in ls if p['_i'] not in estornos and p['_v'] < 0], len(estornos) // 2


def cruzar(provs, pags, inicio, fim):
    """Casa pagamentos e notas fornecedor a fornecedor. Devolve notas (paga/parcial/aberta) e pagamentos
    (com a nota que pagou ou sem nota provisionada)."""
    ini, fim = str(inicio)[:10], str(fim)[:10]
    lim = _menos_meses(ini, JANELA_MESES)
    janela = [dict(n, pago=Z, pagos=[], situacao='aberta') for n in provs if lim <= n['emissao'] <= fim]
    idx = Partes([{'parte_nome': n['fornecedor'], 'numero': n['numero']} for n in janela])
    por_nome = {}
    for n in janela:                    # a mesma razão social escrita de jeitos diferentes (XML x MV) cai no mesmo grupo
        por_nome.setdefault(idx.achar(n['fornecedor']) or norm(n['fornecedor']), []).append(n)
    saida = []
    grupos = {}
    for p in sorted(pags, key=lambda x: (x.get('data', ''), x['_i'])):
        nome = idx.achar(p['pessoa'])
        item = {'linha': p['_i'], 'data': str(p.get('data', ''))[:10], 'pessoa': p['pessoa'], 'operacao': p['operacao'],
                'referencia': p.get('referencia_mv', ''), 'valor': -p['_v'], 'notas': [], 'situacao': 'sem_nota',
                'fornecedor': nome or ''}
        saida.append(item)
        if nome:
            grupos.setdefault(nome, []).append(item)
    for nome, its in grupos.items():
        notas = sorted(por_nome.get(nome, []), key=lambda n: (n['emissao'], n['numero']))
        # 1. valor igual ao líquido de uma nota em aberto (a mais antiga emitida até a data do pagamento);
        #    depois, com diferença de centavos (arredondamento de retenção: 9.385,00 pago x 9.384,98 na nota)
        for tol in (Z, CENTAVOS):
            for it in its:
                if it['situacao'] != 'sem_nota':
                    continue
                cand = [n for n in notas if n['situacao'] == 'aberta' and abs(n['valor'] - it['valor']) <= tol]
                cand = [n for n in cand if n['emissao'] <= it['data']] or cand
                if cand:
                    n = cand[0]
                    n.update(situacao='paga', pago=n['valor']); n['pagos'].append(it['linha'])
                    dif = it['valor'] - n['valor']
                    it.update(situacao='nota', notas=[n['chave']], diferenca=dif,
                              como='valor igual ao líquido da nota' if not dif else f'líquido da nota com diferença de R$ {_br(dif)} (centavos)')
        #    ... ou ao valor de uma parcela
        for it in its:
            if it['situacao'] != 'sem_nota':
                continue
            n = next((n for n in notas if n['situacao'] in ('aberta', 'parcial') and n['valor'] - n['pago'] >= it['valor']
                      and any(pc['valor'] == it['valor'] for pc in n['parcelas'])), None)
            if n:
                n['pago'] += it['valor']; n['pagos'].append(it['linha'])
                n['situacao'] = 'paga' if n['pago'] == n['valor'] else 'parcial'
                it.update(situacao='nota', notas=[n['chave']], como='valor igual a uma parcela da nota')
        # 2. o resto do fornecedor fecha pela soma (vários pagamentos para várias notas)
        resto_p = [it for it in its if it['situacao'] == 'sem_nota']
        resto_n = [n for n in notas if n['situacao'] in ('aberta', 'parcial')]
        if resto_p and resto_n and sum(it['valor'] for it in resto_p) == sum(n['valor'] - n['pago'] for n in resto_n):
            for n in resto_n:
                n['pagos'] += [it['linha'] for it in resto_p]; n['pago'] = n['valor']; n['situacao'] = 'paga'
            for it in resto_p:
                it.update(situacao='nota', notas=[n['chave'] for n in resto_n], como='soma dos pagamentos = soma das notas do fornecedor')
    for it in saida:
        if it['situacao'] == 'sem_nota' and it['fornecedor']:
            # nota provável (não casa sozinha): mesmo fornecedor, em aberto, valor até 5% diferente
            prov = sorted((n for n in por_nome.get(it['fornecedor'], []) if n['situacao'] != 'paga'
                           and n['valor'] > 0 and abs(n['valor'] - n['pago'] - it['valor']) <= (n['valor'] - n['pago']) * Decimal('0.05')),
                          key=lambda n: abs(n['valor'] - n['pago'] - it['valor']))
            if prov:
                n = prov[0]
                it['provavel'] = {'chave': n['chave'], 'numero': n['numero'], 'valor': n['valor'] - n['pago'],
                                  'diferenca': it['valor'] - (n['valor'] - n['pago'])}
    for it in saida:
        if it['situacao'] == 'sem_nota':
            if it['operacao'] == 'adiantamento':
                it['motivo'] = 'Adiantamento: a nota ainda não chegou (adiantamento a fornecedores) ou é de outro mês.'
            elif it['fornecedor']:
                it['motivo'] = 'Há nota do fornecedor, mas nenhuma com este valor (parcela, desconto ou outro mês?).'
            else:
                it['motivo'] = 'Fornecedor sem nota nas provisões (XML/MV): nota de mês anterior, sem XML ou despesa sem nota.'
            if it.get('provavel'):
                pv = it['provavel']
                it['motivo'] += f' Provável: nota {pv["numero"]} de R$ {_br(pv["valor"])} (diferença R$ {_br(pv["diferenca"])}).'
    hoje = fim
    notas_out = []
    for n in janela:
        if n['emissao'] < ini and n['situacao'] == 'aberta':
            continue                    # nota de mês anterior não paga agora: não dá para saber daqui se já foi paga antes
        venc = sorted(pc['vencimento'] for pc in n['parcelas'] if pc.get('vencimento'))
        prox = next((v for v in venc if v), '')
        aviso = ''
        if n['situacao'] != 'paga':
            if prox and prox <= hoje:
                aviso = f'venceu em {_br_d(prox)} e não aparece paga no financeiro'
            elif prox:
                aviso = f'vence em {_br_d(prox)}'
        notas_out.append({'chave': n['chave'], 'origem': n['origem'], 'fornecedor': n['fornecedor'], 'numero': n['numero'],
                          'emissao': n['emissao'], 'valor': n['valor'], 'pago': n['pago'], 'aberto': n['valor'] - n['pago'],
                          'situacao': n['situacao'], 'vencimento': prox, 'aviso': aviso, 'pagos': n['pagos'],
                          'do_periodo': n['emissao'] >= ini})
    return {'notas': notas_out, 'pagamentos': saida}


def resumo(c):
    ns, ps = c['notas'], c['pagamentos']
    dop = [n for n in ns if n['do_periodo']]
    soma = lambda xs, k: sum((x[k] for x in xs), Z)
    return {'notas_periodo': len(dop), 'provisionado': soma(dop, 'valor'),
            'pagas': sum(1 for n in dop if n['situacao'] == 'paga'), 'pago_das_notas': soma(dop, 'pago'),
            'em_aberto': soma(dop, 'aberto'), 'notas_abertas': sum(1 for n in dop if n['aberto'] > 0),
            'vencidas': sum(1 for n in dop if n['aberto'] > 0 and n['aviso'].startswith('venceu')),
            'pagamentos': len(ps), 'pago_total': soma(ps, 'valor'),
            'pago_com_nota': soma([p for p in ps if p['situacao'] == 'nota'], 'valor'),
            'pago_sem_nota': soma([p for p in ps if p['situacao'] == 'sem_nota'], 'valor'),
            'adiantamentos_sem_nota': soma([p for p in ps if p['situacao'] == 'sem_nota' and p['operacao'] == 'adiantamento'], 'valor'),
            'notas_de_meses_anteriores_pagas': sum(1 for n in ns if not n['do_periodo'])}


# ------------------------------------------------------------------ lote do banco (SISPAG) aberto por fornecedor

ROTULO = {'pagamento': 'pagamento', 'adiantamento': 'adiantamento', 'reembolso': 'reembolso', 'folha': 'folha',
          'imposto': 'guia/imposto', 'tarifa': 'tarifa', 'rendimento': 'rendimento', 'aporte': 'aporte',
          'ajuste': 'ajuste sem favorecido'}


LOTE_CAMADAS = ('PENDENTE', 'FORNECEDOR', 'CLIENTE', 'REGRA', 'MEMORIA')


def _situacao(f, p, chaves):
    op = f.get('operacao') or ''
    if p and p['situacao'] == 'nota':
        ns = [chaves[k] for k in p['notas'] if k in chaves]
        return ('nota ' + ', '.join(n['numero'] for n in ns[:3]) + (f' (+{len(ns) - 3})' if len(ns) > 3 else '') + ' provisionada') if ns else 'nota provisionada'
    if p:
        return 'adiantamento sem nota' if op == 'adiantamento' else 'sem nota provisionada'
    return 'sem favorecido' if op == 'ajuste' else ''


def desmembrar_lotes(sugs, fraw, sub, cruz, conta_banco):
    """v3.0.66: saída do banco que junta várias linhas do financeiro (SISPAG DIVERSOS, PAG TIT…) vira UM LANÇAMENTO POR
    LINHA do financeiro, cada uma com a sua conta. `sub` = sugestão do motor para cada linha do financeiro classificada
    sozinha ({índice da linha: sugestão}); `cruz` = pago × provisões (situação da nota de cada pagamento).
    O lote todo nunca recebe uma conta só por causa de um nome ou de uma regra: cada parte tem a sua.
    Sugere desmembrado quando todas as partes têm conta; senão fica pendente e o operador completa em "Desmembrar".
    Nada é aprovado aqui."""
    por_linha = {p['linha']: p for p in (cruz or {}).get('pagamentos', [])}
    chaves = {n['chave']: n for n in (cruz or {}).get('notas', [])}
    for s in sugs:
        fins = [j for j in s.get('finance_rows') or [] if 0 <= j < len(fraw)]
        if len(fins) < 2 or (s.get('decision') or {}).get('status') == 'APROVADO' or s.get('layer') not in LOTE_CAMADAS:
            continue
        partes = []
        for j in fins:
            f, x = fraw[j], sub.get(j) or {}
            v = abs(_d(f.get('valor')))
            op = f.get('operacao') or ''
            pessoa = f.get('pessoa') or f.get('favorecido') or x.get('party') or ''
            partes.append({'linha': j, 'pessoa': pessoa, 'descricao': f.get('descricao', ''), 'operacao': ROTULO.get(op, op),
                           'referencia': f.get('referencia_mv', ''), 'valor': str(v), 'conta': str(x.get('contra') or ''),
                           'camada': x.get('layer') or 'PENDENTE', 'motivo': x.get('reason') or '',
                           'historico': re.sub(r'\s+', ' ', str(x.get('history') or f.get('descricao') or ''))[:200],
                           'situacao': _situacao(f, por_linha.get(j), chaves)})
        banco, soma = abs(_d(s['amount'])), sum((_d(x['valor']) for x in partes), Z)
        if banco != soma:
            if abs(banco - soma) > CENTAVOS:
                # v3.0.72.1: não é lote deste movimento — não mostra as linhas do financeiro como se fossem dele, não
                # desmembra; o movimento segue pelo banco (o valor é sempre o do extrato)
                s.update(contra='', layer='PENDENTE', confidence='', status='PENDENTE', partes=[], lines=[], lote_fin=None,
                         finance_rows=[], reason=f'O financeiro tem {len(partes)} lançamentos perto deste movimento, mas eles somam '
                                                 f'R$ {_br(soma)} e o banco R$ {_br(banco)}: não são o mesmo pagamento. Classifique pelo extrato.')
                continue
            maior = max(partes, key=lambda x: _d(x['valor']))           # centavos do banco ficam na maior parte
            maior['valor'] = str(_d(maior['valor']) + banco - soma)
            maior['ajuste_centavos'] = str(banco - soma)
        s['lote_fin'] = partes
        com = [x for x in partes if x['conta']]
        cab = f'Lote de {len(partes)} lançamentos do financeiro'
        if len(com) < len(partes):
            falta = [x for x in partes if not x['conta']]
            s.update(contra='', layer='LOTE', confidence='', status='PENDENTE', partes=[], lines=[],
                     reason=f'{cab}: {len(com)} com conta sugerida, {len(falta)} sem conta ('
                            + '; '.join(f'{x["pessoa"] or x["descricao"]} R$ {_br(_d(x["valor"]))}' for x in falta[:3])
                            + (f' e mais {len(falta) - 3}' if len(falta) > 3 else '') + '). Clique em "Completar contas".')
            continue
        contas = {x['conta'] for x in partes}
        if len(contas) == 1:                           # mesma conta em tudo (ex.: dois títulos do mesmo fornecedor)
            c = contas.pop()
            s.update(contra=c, layer='LOTE', confidence='MEDIA', status='SUGERIDO', partes=[],
                     reason=f'{cab}, todos na mesma conta.',
                     lines=[{'debit': c, 'credit': conta_banco, 'value': str(banco), 'history': s['history']}] if _d(s['amount']) < 0
                     else [{'debit': conta_banco, 'credit': c, 'value': str(banco), 'history': s['history']}])
            continue
        s['partes'] = [{'conta': x['conta'], 'valor': x['valor'], 'historico': x['historico']} for x in partes]
        s.update(contra=partes[0]['conta'], layer='LOTE', confidence='MEDIA', status='SUGERIDO',
                 reason=f'{cab}, desmembrado: {len(contas)} contas, uma para cada linha.')
        saida = _d(s['amount']) < 0
        s['lines'] = [{'debit': x['conta'] if saida else conta_banco, 'credit': conta_banco if saida else x['conta'],
                       'value': x['valor'], 'history': x['historico']} for x in s['partes']]


# ------------------------------------------------------------------ rotas

def _fontes_mv(db, cid, inicio, fim, fid=''):
    q = 'SELECT id,metadata_json,rows_json FROM v08_sources WHERE company_id=?' + (' AND id=?' if fid else '')
    out = []
    for i, meta, rows in db.execute(q, (cid, fid) if fid else (cid,)):
        m = json.loads(meta or '{}')
        if not fid and m.get('source') != 'MV_EXTRATO_BANCARIO':
            continue
        if not fid and (str(m.get('end', ''))[:10] < inicio or str(m.get('start', ''))[:10] > fim):
            continue
        out.append((i, m, json.loads(rows)))
    return out


def calcular(db, cid, inicio, fim, fid=''):
    if not re.fullmatch(r'\d{4}-\d{2}-\d{2}', inicio or '') or not re.fullmatch(r'\d{4}-\d{2}-\d{2}', fim or '') or inicio > fim:
        raise HTTPException(422, 'Informe o período (início e fim)')
    fontes = _fontes_mv(db, cid, inicio, fim, fid)
    if not fontes:
        raise HTTPException(409, 'Nenhum relatório financeiro do MV (Extrato Bancário Conciliado) importado para este período')
    pags, estornos = [], 0
    for i, m, rows in fontes:
        ps, e = pagamentos(rows)
        estornos += e
        for p in ps:
            if inicio <= str(p.get('data', ''))[:10] <= fim:
                p['_i'] = f'{i}:{p["_i"]}'
                p['conta_mv'] = m.get('account', '')
                pags.append(p)
    provs = provisoes(db, cid)
    c = cruzar(provs, pags, inicio, fim)
    c['resumo'] = resumo(c)
    c['estornos_ignorados'] = estornos
    c['fontes'] = [{'id': i, 'conta': m.get('account', ''), 'inicio': m.get('start'), 'fim': m.get('end')} for i, m, _ in fontes]
    c['provisoes'] = {'xml': sum(1 for n in provs if n['origem'] == 'XML'), 'mv': sum(1 for n in provs if n['origem'] == 'MV')}
    return c


def _json(c):
    def conv(o):
        if isinstance(o, Decimal):
            return str(o)
        if isinstance(o, dict):
            return {k: conv(v) for k, v in o.items()}
        if isinstance(o, list):
            return [conv(v) for v in o]
        return o
    return conv(c)


@router.get('/company/{company_id}/fornecedores/pagos-abertos')
def rota(company_id: str, req: Request, inicio: str = '', fim: str = '', finance_source_id: str = ''):
    from hub_api import _db, _local
    from hub_setup import only
    _local(req, False); cid = only(company_id)
    with _db() as db:
        return _json(calcular(db, cid, inicio, fim, finance_source_id))


@router.get('/company/{company_id}/fornecedores/pagos-abertos.xlsx')
def rota_xlsx(company_id: str, req: Request, inicio: str = '', fim: str = '', finance_source_id: str = ''):
    from hub_api import _db, _local
    from hub_setup import only
    _local(req, False); cid = only(company_id)
    with _db() as db:
        c = calcular(db, cid, inicio, fim, finance_source_id)
    raw = planilha(c, inicio, fim)
    return Response(raw, media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
                    headers={'Content-Disposition': f'attachment; filename="FORNECEDORES_PAGO_X_ABERTO_{inicio[5:7]}-{inicio[:4]}.xlsx"'})


def planilha(c, inicio, fim):
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    wb = Workbook()
    neg = Font(bold=True)
    fundo = PatternFill('solid', fgColor='E8EEF2')

    def aba(ws, cab, linhas, larg, moeda):
        ws.append(cab)
        for cel in ws[1]:
            cel.font = neg; cel.fill = fundo
        for l in linhas:
            ws.append(l)
        for i, w in enumerate(larg):
            ws.column_dimensions[chr(65 + i)].width = w
        for row in ws.iter_rows(min_row=2):
            for i in moeda:
                row[i].number_format = '#,##0.00'
        ws.freeze_panes = 'A2'

    SIT = {'paga': 'Paga', 'parcial': 'Paga em parte', 'aberta': 'Em aberto'}
    ws = wb.active; ws.title = 'Notas'
    aba(ws, ['Situação', 'Fornecedor', 'Nota', 'Emissão', 'Origem', 'Líquido', 'Pago no período', 'Em aberto', 'Vencimento', 'Observação'],
        [[SIT[n['situacao']], n['fornecedor'], n['numero'], _br_d(n['emissao']), n['origem'], float(n['valor']), float(n['pago']),
          float(n['aberto']), _br_d(n['vencimento']), n['aviso'] + ('' if n['do_periodo'] else ' (nota de mês anterior)')]
         for n in sorted(c['notas'], key=lambda n: ({'aberta': 0, 'parcial': 1, 'paga': 2}[n['situacao']], n['fornecedor']))],
        (14, 44, 14, 12, 8, 14, 14, 14, 12, 50), (5, 6, 7))
    ws = wb.create_sheet('Pagamentos')
    aba(ws, ['Data', 'Favorecido', 'Operação', 'Ref. MV', 'Valor', 'Situação', 'Observação'],
        [[_br_d(p['data']), p['pessoa'], p['operacao'], p['referencia'], float(p['valor']),
          'Com nota provisionada' if p['situacao'] == 'nota' else 'Sem nota provisionada', p.get('como') or p.get('motivo', '')]
         for p in c['pagamentos']], (12, 44, 14, 12, 14, 22, 70), (4,))
    ws = wb.create_sheet('Resumo')
    r = c['resumo']
    for k, v in [('Período', f'{_br_d(inicio)} a {_br_d(fim)}'), ('Notas provisionadas no período', r['notas_periodo']),
                 ('Valor provisionado (líquido)', float(r['provisionado'])), ('Pago dessas notas no período', float(r['pago_das_notas'])),
                 ('Fica em aberto em Fornecedores', float(r['em_aberto'])), ('Notas em aberto', r['notas_abertas']),
                 ('   das quais já vencidas', r['vencidas']), ('Pagamentos a fornecedores no financeiro', float(r['pago_total'])),
                 ('   com nota provisionada', float(r['pago_com_nota'])), ('   sem nota provisionada', float(r['pago_sem_nota'])),
                 ('   adiantamentos sem nota', float(r['adiantamentos_sem_nota'])),
                 ('Aviso', 'Conferência: casamento por fornecedor e valor. Não é baixa nem lançamento.')]:
        ws.append([k, v])
    ws.column_dimensions['A'].width = 42; ws.column_dimensions['B'].width = 30
    for row in ws.iter_rows(min_row=1):
        if isinstance(row[1].value, float):
            row[1].number_format = '#,##0.00'
    buf = io.BytesIO(); wb.save(buf)
    return buf.getvalue()
