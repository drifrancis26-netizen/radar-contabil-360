"""v3.0.105 — Controladoria com base só no sistema contábil: Balancete (saldos) e Razão (lançamentos).

Quando a empresa tem Razão ou Balancete do sistema contábil importado e não pediu para somar o que o Saldovera classificou, a
Controladoria inteira (Painel, Resultado, Lançamentos, Conferência, Fontes) sai DESTA base — nada de relatórios do MV,
XML, extratos ou folha. Os meses da tela são só os que o Razão e os balancetes cobrem.

  balancete  fonte dos saldos e do movimento por conta (um por mês: vale o importado por último)
  razão      lançamento a lançamento (data, conta, lado, valor, histórico, contrapartida)
  conferência (só aponta; nada é corrigido):
     - balancete com débitos ≠ créditos;
     - conta em que o Razão não bate com o balancete no mês;
     - lançamento repetido no Razão (mesmo dia, conta, lado, valor e histórico);
     - lançamento cujo outro lado não aparece no Razão: em relatório emitido com filtro de centros de custo, o sistema contábil
       deixa de fora o lado de resultado que está SEM centro de custo — é a lista do que falta classificar;
     - conta analítica sem grupo (sintética) acima dela no plano.
Valores trafegam em centavos inteiros. Só leitura.
"""
from __future__ import annotations

import json
import re
from decimal import Decimal

from fastapi import APIRouter, Request

import controladoria_v370 as C
import controladoria_balancete_v372 as B
import controladoria_natureza_v3099 as N

router = APIRouter()
API = '/api/v22/company/{company_id}/controladoria/dominio'
Z = Decimal('0')
FOLHA = re.compile(r'^\s*(?:CONF\.?\s*)?FOLHA\s+(?:MES\s+)?\d{2}/\d{4}|^\s*PROVIS[AÃ]O\s+.*?\d{2}/\d{4}', re.I)
RETIDO = re.compile(r'^(?:ISS|INSS|IRRF|IR|PIS|COFINS|CSLL|CSRF|PCC)[A-Z/ ]*RETID[OA]S?\s*-\s*', re.I)


def _c(v) -> int:
    return int((C._dec(v) * 100).to_integral_value())


def _iso(d):
    d = str(d or '')
    return f'{d[6:10]}-{d[3:5]}-{d[:2]}' if re.fullmatch(r'\d{2}/\d{2}/\d{4}', d) else d[:10]


def raiz_historico(h: str) -> str:
    """Histórico sem o prefixo de retenção, para juntar as linhas do mesmo lançamento em lote."""
    return re.sub(r'\s+', ' ', RETIDO.sub('', str(h or ''))).strip()[:70].upper()


def _plano(db, cid):
    v = db.execute('SELECT id FROM plan_versions WHERE company_id=? ORDER BY created_at DESC LIMIT 1', (cid,)).fetchone()
    if not v:
        return {}
    return {str(c): {'c': k, 'n': d, 'a': 1 if a else 0} for c, k, d, a in
            db.execute('SELECT code,class_code,description,analytical FROM plan_accounts WHERE company_id=? AND version_id=?', (cid, v[0]))}


def base(db, cid) -> dict:
    tem_rz = C._existe(db, 'razao_v14_contas') and db.execute('SELECT 1 FROM razao_v14_contas WHERE company_id=? LIMIT 1', (cid,)).fetchone()
    bals = B.balancetes(db, cid)
    ncfg = N.config(db, cid)
    ativo = bool(tem_rz or bals) and not N.usa_saldovera(ncfg, bool(tem_rz))
    if not (tem_rz or bals):
        return {'ativo': False, 'tem_base': False, 'usa_saldovera': True}
    contas = _plano(db, cid)

    # balancetes: um por mês de término (o importado por último vence; B.balancetes já ordena assim)
    por_mes, lista_b = {}, []
    for b in bals:
        mes = b['fim'][:7]
        um_mes = (b['inicio'] or b['fim'])[:7] == mes
        lista_b.append({**b, 'mes': mes, 'um_mes': um_mes, 'usado': False})
        if um_mes and mes not in por_mes:
            por_mes[mes] = b
            lista_b[-1]['usado'] = True
    # v3.0.115: um balancete de vários meses importado DEPOIS (ex.: 01/08 a 30/09, reemitido sem filtro de centro de custo)
    # substitui os mensais antigos do período: esses meses passam a usar o movimento do Razão, e a conferência compara o
    # Razão com o balancete do período inteiro.
    periodos = [b for b in bals if (b['inicio'] or b['fim'])[:7] != b['fim'][:7]]
    superados = {}
    for mes, b in list(por_mes.items()):
        novo = next((p for p in periodos if (p['inicio'] or '')[:7] <= mes <= p['fim'][:7] and (p.get('em') or '') > (b.get('em') or '')), None)
        if novo:
            del por_mes[mes]; superados[b['id']] = novo
    conf_periodos = []
    vistos_p = set()
    for p in periodos:
        if (p['inicio'], p['fim']) in vistos_p:
            continue
        vistos_p.add((p['inicio'], p['fim']))
        mais_novo_mensal = any(b['inicio'][:7] >= (p['inicio'] or '')[:7] and b['fim'][:7] <= p['fim'][:7] and (b.get('em') or '') > (p.get('em') or '')
                               for b in por_mes.values())
        if not mais_novo_mensal:
            conf_periodos.append(p)
    for l in lista_b:
        if l['id'] in superados:
            l['usado'] = False; l['substituido_por'] = superados[l['id']]['nome']
        if any(l['id'] == p['id'] for p in conf_periodos):
            l['periodo_conferencia'] = True
    bal_out = {}
    for mes, b in por_mes.items():
        linhas, sint = [], []
        td = tc = 0
        for r in B._linhas(db, cid, b['id']):
            cod, cls = str(r.get('codigo') or ''), str(r.get('classificacao') or '')
            if not cod or not cls:
                continue
            an = str(r.get('analitica') or '').upper() == 'SIM'
            contas.setdefault(cod, {'c': cls, 'n': str(r.get('descricao') or ''), 'a': 1 if an else 0})
            if cod in contas and not contas[cod].get('n'):
                contas[cod]['n'] = str(r.get('descricao') or '')
            ant, d, c, at = _c(r.get('saldo_anterior_relatorio')), _c(r.get('debito')), _c(r.get('credito')), _c(r.get('saldo_atual'))
            if an:
                linhas.append([cod, ant, d, c, at]); td += d; tc += c
            else:
                sint.append(cod)
        bal_out[mes] = {'id': b['id'], 'inicio': b['inicio'], 'fim': b['fim'], 'nome': b['nome'], 'em': b.get('em', ''), 'linhas': linhas,
                        'debitos': td, 'creditos': tc}

    # razão
    lanc, arqs = [], {}
    if tem_rz:
        for conta, cls, nome, ini, fim, arq, em, lj, sha in db.execute(
                'SELECT conta,classificacao,nome,inicio,fim,filename,imported_at,lancamentos_json,sha256 FROM razao_v14_contas WHERE company_id=?', (cid,)):
            conta = str(conta)
            contas.setdefault(conta, {'c': cls or '', 'n': nome or '', 'a': 1})
            a = arqs.setdefault(sha or arq or '', {'nome': arq or '', 'sha': sha or '', 'inicio': _iso(ini), 'fim': _iso(fim), 'em': em or '', 'contas': 0, 'lancamentos': 0})
            a['em'] = max(a['em'], em or '')
            a['contas'] += 1
            a['inicio'], a['fim'] = min(a['inicio'], _iso(ini)), max(a['fim'], _iso(fim))
            try:
                ls = json.loads(lj or '[]')
            except Exception:
                ls = []
            a['lancamentos'] += len(ls)
            for x in ls:
                lanc.append([x.get('data') or '', conta, 0 if x.get('lado') == 'D' else 1, _c(x.get('valor')), x.get('historico') or '',
                             str(x.get('contrapartida') or '')])
        lanc.sort(key=lambda x: (x[0], x[1]))

    meses = sorted(set(bal_out) | {x[0][:7] for x in lanc if x[0]})
    # grupos (sintéticas) vêm do plano; marca contas de fornecedor (algum grupo acima com FORNECEDOR no nome, ou "soltas" no passivo)
    por_classe = {v['c']: k for k, v in contas.items() if not v['a']}
    def ancestrais(cls):
        p = cls.split('.')
        return ['.'.join(p[:i]) for i in range(len(p) - 1, 0, -1)]
    soltas = []
    for k, v in contas.items():
        if not v['a'] or not v['c']:
            continue
        anc = ancestrais(v['c'])
        if anc and anc[0] not in por_classe:
            v['s'] = 1
            soltas.append(k)
        if any('FORNECEDOR' in (contas[por_classe[a]]['n'] or '').upper() for a in anc if a in por_classe) or (v.get('s') and v['c'].startswith('2.')):
            v['f'] = 1
        if any(re.search(r'DISPON|CAIXA|BANCO|APLI?CA', (contas[por_classe[a]]['n'] or '').upper()) for a in anc if a in por_classe) and v['c'].startswith('1.'):
            v['d'] = 1
    usadas = {x[1] for x in lanc} | {l[0] for b in bal_out.values() for l in b['linhas']}
    soltas = sorted((k for k in soltas if k in usadas), key=lambda k: contas[k]['c'])

    # v3.0.114: lançamentos com centro de custo (arquivo de lote 11758 importado em Demonstrativos) — só contas de resultado,
    # para filtrar Painel, Resultado e Lançamentos por centro de custo. O saldo das contas patrimoniais segue o Balancete.
    cc_out = None
    try:
        import dre_cc_v3114 as DCC
        cl = DCC._linhas_periodo(db, cid, '0000-00-00', '9999-12-31')
        if cl:
            nomes = DCC.centros_nomes(db, cid)
            cc_lanc = [[d, conta, 0 if lado == 'D' else 1, _c(v), h, cc or DCC.SEM] for d, conta, lado, v, cc, h in cl
                       if (contas.get(conta, {}).get('c') or '')[:1] in ('3', '4')]
            usados = sorted({l[5] for l in cc_lanc}, key=lambda k: (k == DCC.SEM, int(k) if k.isdigit() else 0))
            cc_out = {'centros': [{'cc': k, 'nome': 'Sem centro de custo' if k == DCC.SEM else nomes.get(k, '')} for k in usados],
                      'lanc': cc_lanc, 'meses': sorted({l[0][:7] for l in cc_lanc}),
                      'ajustes_pendentes': sum(1 for a in DCC.listar_ajustes(db, cid) if a['estado'] == 'pendente')}
    except Exception:
        cc_out = None

    return {'ativo': ativo, 'tem_base': True, 'usa_saldovera': not ativo, 'fonte_auto': ncfg.get('saldovera') is None, 'cc': cc_out,
            'meses': meses, 'contas': contas, 'balancetes': bal_out, 'balancetes_lista': lista_b,
            'razao': {'arquivos': sorted(arqs.values(), key=lambda a: a['em'], reverse=True), 'lanc': lanc},
            'natureza': {k: ncfg.get(k) for k in ('naturezas', 'padrao', 'escopo', 'regras', 'sugerido')},
            'conferencia': {**conferencia(contas, bal_out, lanc, soltas), 'periodos': conf_periodo(db, cid, conf_periodos, contas, lanc)}}


def conf_periodo(db, cid, periodos, contas, lanc) -> list:
    """v3.0.115: Razão × balancete de vários meses (ex.: 01/08 a 30/09), conta a conta, no período inteiro do balancete."""
    out = []
    for p in periodos[:4]:
        ini, fim = p['inicio'] or '', p['fim']
        bal, td, tc = {}, 0, 0
        for r in B._linhas(db, cid, p['id']):
            cod = str(r.get('codigo') or '')
            if not cod or str(r.get('analitica') or '').upper() != 'SIM':
                continue
            d, c = _c(r.get('debito')), _c(r.get('credito'))
            bal[cod] = (d, c); td += d; tc += c
        rz = {}
        for x in lanc:
            if ini <= x[0] <= fim:
                a = rz.setdefault(x[1], [0, 0]); a[x[2]] += x[3]
        tem_rz = bool(rz)
        dif = []
        for k in set(bal) | set(rz):
            bd, bc = bal.get(k, (0, 0)); rd, rc = rz.get(k, (0, 0))
            if tem_rz and (bd, bc) != (rd, rc):
                dif.append({'conta': k, 'c': contas.get(k, {}).get('c', ''), 'n': contas.get(k, {}).get('n', ''), 'bd': bd, 'rd': rd, 'bc': bc, 'rc': rc})
        dif.sort(key=lambda x: -max(abs(x['bd'] - x['rd']), abs(x['bc'] - x['rc'])))
        out.append({'nome': p['nome'], 'inicio': ini, 'fim': fim, 'debitos': td, 'creditos': tc, 'fecha': td == tc,
                    'com_razao': tem_rz, 'quantidade': len(dif), 'itens': dif[:600]})
    return out


def conferencia(contas, bals, lanc, soltas) -> dict:
    out = {'meses': {}, 'soltas': [{'conta': k, 'classe': contas[k]['c'], 'nome': contas[k]['n']} for k in soltas]}
    por_mes = {}
    for x in lanc:
        por_mes.setdefault(x[0][:7], []).append(x)
    for mes in sorted(set(bals) | set(por_mes)):
        ls, b = por_mes.get(mes, []), bals.get(mes)
        m = {'tem_razao': bool(ls), 'tem_balancete': bool(b)}
        if b:
            m['balancete'] = {'debitos': b['debitos'], 'creditos': b['creditos'], 'fecha': b['debitos'] == b['creditos']}
        if ls:
            rd = sum(x[3] for x in ls if x[2] == 0); rc = sum(x[3] for x in ls if x[2] == 1)
            m['razao'] = {'debitos': rd, 'creditos': rc, 'fecha': rd == rc, 'lancamentos': len(ls)}
            # repetidos
            vez = {}
            for x in ls:
                k = (x[0], x[1], x[2], x[3], x[4])
                vez[k] = vez.get(k, 0) + 1
            rep = [{'data': k[0], 'conta': k[1], 'lado': 'DC'[k[2]], 'valor': k[3], 'historico': k[4], 'vezes': n} for k, n in vez.items() if n > 1]
            rep.sort(key=lambda r: -r['valor'] * (r['vezes'] - 1))
            m['repetidos'] = {'quantidade': sum(r['vezes'] - 1 for r in rep), 'valor': sum(r['valor'] * (r['vezes'] - 1) for r in rep), 'itens': rep[:300]}
            # lançamentos cujo outro lado não aparece (lado de resultado sem centro de custo, em Razão filtrado por CC)
            grupos = {}
            for x in ls:
                fol = FOLHA.match(x[4] or '')     # a folha é um lote só, com um histórico por rubrica: junta pelo prefixo
                g = grupos.setdefault(('', fol.group(0).upper()) if fol else (x[0], raiz_historico(x[4])), {'saldo': 0, 'linhas': []})
                g['saldo'] += x[3] if x[2] == 0 else -x[3]
                g['linhas'].append(x)
            falta = []
            for (data, _), g in grupos.items():
                if not g['saldo']:
                    continue
                data = data or g['linhas'][0][0]
                cps = sorted({x[5] for x in g['linhas'] if x[5]})
                falta.append({'data': data, 'historico': g['linhas'][0][4], 'falta_lado': 'D' if g['saldo'] < 0 else 'C', 'valor': abs(g['saldo']),
                              'contas': sorted({x[1] for x in g['linhas']}), 'contrapartidas': cps,
                              'resultado': any((contas.get(c, {}).get('c') or '')[:1] in ('3', '4') for c in cps)})
            # v3.0.115: dentro de um mesmo lote, linhas com histórico diferente (ex.: "CSRF RETIDA ...", "INSS RETIDO ..." no lote
            # da nota, ou o saldo de abertura 691 × capital 167) viram grupos "sozinhos" que se anulam no mesmo dia. Se tudo o que
            # sobrou num dia soma zero, o dia está completo e nada falta; um lado ausente de verdade deixa o dia desequilibrado.
            por_dia = {}
            for f in falta:
                por_dia[f['data']] = por_dia.get(f['data'], 0) + (f['valor'] if f['falta_lado'] == 'C' else -f['valor'])
            falta = [f for f in falta if por_dia[f['data']] != 0]
            falta.sort(key=lambda f: -f['valor'])
            m['sem_outro_lado'] = {'quantidade': len(falta), 'debitos_faltando': sum(f['valor'] for f in falta if f['falta_lado'] == 'D'),
                                   'creditos_faltando': sum(f['valor'] for f in falta if f['falta_lado'] == 'C'), 'itens': falta[:600]}
        if b and ls:
            rz = {}
            for x in ls:
                a = rz.setdefault(x[1], [0, 0]); a[x[2]] += x[3]
            dif = []
            bl = {l[0]: l for l in b['linhas']}
            for c in sorted(set(bl) | set(rz), key=lambda c: contas.get(c, {}).get('c', '')):
                bd, bc = (bl[c][2], bl[c][3]) if c in bl else (0, 0)
                rd, rc = rz.get(c, (0, 0))
                if bd != rd or bc != rc:
                    dif.append({'conta': c, 'classe': contas.get(c, {}).get('c', ''), 'nome': contas.get(c, {}).get('n', ''),
                                'bal_debito': bd, 'bal_credito': bc, 'raz_debito': rd, 'raz_credito': rc})
            m['razao_x_balancete'] = {'quantidade': len(dif), 'itens': dif[:600]}
        out['meses'][mes] = m
    return out


@router.get(API)
def rota_base(company_id: str, req: Request):
    cid, _db = C._ctx(req, company_id)
    with _db() as db:
        return base(db, cid)
