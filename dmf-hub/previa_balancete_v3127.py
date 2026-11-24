"""v3.0.127: prévia do balancete antes de gerar o arquivo do sistema contábil.

Pergunta que responde: "se eu importar estes lançamentos, como ficam as contas?" — antes de importar.

Base: o Balancete do sistema contábil mais recente desta empresa que TERMINA ANTES do período do arquivo (Balancete é fonte de
saldo). Em cima dele entram os lançamentos APROVADOS no Saldovera depois da data do balancete até o fim do período:
os deste arquivo e os das outras contas bancárias da empresa (o mesmo movimento de extratos reimportados conta uma vez).

Alertas (pontos de revisão, não prova de erro):
- conta do banco projetada diferente do saldo do extrato no fim do período;
- conta que fica com saldo contrário à natureza por causa destes lançamentos (nova) — e as que já estavam;
- transitória e pendências que não zeram.
Nada é gravado: é só leitura.
"""
from __future__ import annotations

import json
import re
import unicodedata
from collections import defaultdict
from decimal import Decimal

from fastapi import APIRouter, HTTPException, Request

from hub_api import _db, _local
from hub_setup import only
from hub_v08 import ensure_plan

router = APIRouter(prefix='/api/v11')
Z = Decimal('0')
CENT = Decimal('0.01')


def _dec(v):
    if v in (None, ''):
        return Z
    s = str(v).strip()
    if ',' in s:
        s = s.replace('.', '').replace(',', '.')
    return Decimal(s)


def _iso(br):
    m = re.match(r'(\d{2})/(\d{2})/(\d{4})', str(br or ''))
    return f'{m.group(3)}-{m.group(2)}-{m.group(1)}' if m else str(br or '')[:10]


def _u(s):
    return unicodedata.normalize('NFKD', str(s or '')).encode('ascii', 'ignore').decode().upper()


def balancete_base(db, cid, inicio):
    """Balancete mais recente que termina antes de `inicio` (o mais novo importado, se houver dois iguais)."""
    melhor = None
    for fn, rj in db.execute("SELECT filename,result_json FROM analysis_v1 WHERE company_id=? AND kind='balancete'", (cid,)):
        try:
            d = json.loads(rj)
        except Exception:
            continue
        m = d.get('metadata') or {}
        fim = _iso(m.get('end'))
        if not fim or fim >= inicio:
            continue
        chave = (fim, str(d.get('saved_at') or ''))
        if melhor is None or chave > melhor[0]:
            melhor = (chave, fn, _iso(m.get('start')), fim, d.get('rows') or [])
    if not melhor:
        return None
    _, fn, ini, fim, rows = melhor
    contas = {}
    for r in rows:
        if r.get('analitica') != 'SIM':
            continue
        contas[str(r['codigo'])] = {'saldo': _dec(r.get('saldo_atual')), 'nome': r.get('descricao') or '',
                                    'classificacao': r.get('classificacao') or '', 'natureza': r.get('natureza_esperada') or '',
                                    'redutora': r.get('redutora') == 'SIM'}
    return {'arquivo': fn, 'inicio': ini, 'fim': fim, 'contas': contas}


def natureza(conta, base_contas, plan):
    b = base_contas.get(conta)
    if b and b['natureza'] in ('D', 'C'):
        return b['natureza']
    p = plan.get(conta) or {}
    cls, nome = str(p.get('class_code') or ''), _u(p.get('description'))
    n = 'D' if cls[:1] in ('1', '4') else 'C' if cls[:1] in ('2', '3') else ''
    if n and (nome.startswith('(-)') or 'DEPRECIACAO ACUM' in nome or 'AMORTIZACAO ACUM' in nome):
        n = 'C' if n == 'D' else 'D'
    return n


def _ancestrais(cls, por_cls):
    partes = str(cls or '').split('.')
    return [por_cls.get('.'.join(partes[:i]), '') for i in range(1, len(partes))]


def eh_participante(conta, plan, por_cls):
    """Conta de fornecedor ou cliente (pelo nome dos grupos acima dela no plano)."""
    cls = (plan.get(conta) or {}).get('class_code') or ''
    return any(re.search(r'FORNEC|CLIENT|DUPLICATA', _u(n)) for n in _ancestrais(cls, por_cls))


def _contraria(saldo, nat):
    return (nat == 'D' and saldo <= -CENT) or (nat == 'C' and saldo >= CENT)


def _linhas_outras_contas(db, cid, bank_upload_id, desde, ate, vistos, codigos_banco):
    """Aprovados de outros extratos da empresa com data em (desde, ate]: (data, linhas) — o mesmo movimento uma vez."""
    saida, sem_data = [], 0
    ups = db.execute("SELECT id,metadata_json,imported_at FROM uploads WHERE company_id=? AND kind='bank' AND id<>? ORDER BY imported_at DESC",
                     (cid, bank_upload_id)).fetchall()
    for uid, meta, _imp in ups:
        try:
            bm = json.loads(meta or '{}')
        except Exception:
            bm = {}
        if bm.get('end') and str(bm['end'])[:10] <= desde:
            continue
        if bm.get('start') and str(bm['start'])[:10] > ate:
            continue
        dec = db.execute("SELECT bank_row,lines_json FROM motor_decisions_v109 WHERE company_id=? AND bank_upload_id=? AND status='APROVADO'",
                         (cid, uid)).fetchall()
        if not dec:
            continue
        ex = db.execute('SELECT rows_json FROM extractions WHERE company_id=? AND upload_id=?', (cid, uid)).fetchone()
        rows = json.loads(ex[0]) if ex else []
        cod = codigos_banco.get(bm.get('bank_id'), '')
        for br, lj in dec:
            r = rows[br] if 0 <= br < len(rows) else None
            if not r or not r.get('data'):
                sem_data += 1
                continue
            d = str(r['data'])[:10]
            if not (desde < d <= ate):
                continue
            chave = (cod, d, str(r.get('valor')), re.sub(r'\s+', ' ', _u(r.get('descricao'))).strip())
            if chave in vistos:
                continue
            vistos.add(chave)
            try:
                saida.append((d, json.loads(lj)))
            except Exception:
                continue
    return saida, sem_data


def calcular(db, cid, out, plan, inicio, fim):
    base = balancete_base(db, cid, inicio)
    desde = base['fim'] if base else ''
    mov = defaultdict(lambda: [Z, Z])                    # conta -> [débitos, créditos]
    deste = 0
    vistos = set()
    cod_banco = str(out.get('bank_code') or '')
    ex = db.execute('SELECT rows_json FROM extractions WHERE company_id=? AND upload_id=?', (cid, out.get('bank_upload_id') or '')).fetchone()
    ex_rows = json.loads(ex[0]) if ex else []
    for s in out['items']:
        if (s.get('decision') or {}).get('status') != 'APROVADO' or s.get('fora_do_banco'):
            continue
        d = str(s['date'])[:10]
        if d > fim or (desde and d <= desde) or (not desde and d < inicio):
            continue
        try:
            r = ex_rows[int(s['bank_row'])]
            vistos.add((cod_banco, str(r.get('data'))[:10], str(r.get('valor')), re.sub(r'\s+', ' ', _u(r.get('descricao'))).strip()))
        except (IndexError, ValueError, TypeError, AttributeError):
            pass
        for ln in s.get('lines') or []:
            v = _dec(ln['value'])
            mov[str(ln['debit'])][0] += v
            mov[str(ln['credit'])][1] += v
        deste += 1
    outros, sem_data = [], 0
    if base:
        codigos = {bid: str(c or '') for bid, c in db.execute('SELECT id,dominio_code FROM bank_accounts WHERE company_id=?', (cid,))}
        outros, sem_data = _linhas_outras_contas(db, cid, out.get('bank_upload_id') or '', desde, fim, vistos, codigos)
        for _d, linhas in outros:
            for ln in linhas:
                v = _dec(ln.get('value'))
                mov[str(ln.get('debit'))][0] += v
                mov[str(ln.get('credit'))][1] += v
    bc = base['contas'] if base else {}
    params = (out.get('params') or {})
    transit = str(params.get('transit_account') or '')
    por_cls = {str(p.get('class_code') or ''): p.get('description') or '' for p in plan.values()}
    contas, alertas = [], []
    for c, (deb, cred) in mov.items():
        if not c:
            continue
        antes = bc.get(c, {}).get('saldo', Z)
        depois = antes + deb - cred
        nat = natureza(c, bc, plan)
        nome = (plan.get(c) or {}).get('description') or bc.get(c, {}).get('nome', '')
        situ = ''
        zerar = c == transit or bool(re.search(r'PENDENC|TRANSITORI|TRANSFERENCIAS? ENTRE CONTAS', _u(nome)))
        if zerar and abs(depois) >= CENT:
            situ = 'deveria_zerar'
        elif base and nat and _contraria(depois, nat):
            situ = 'invertida_ja' if _contraria(antes, nat) else (
                'participante_invertido' if eh_participante(c, plan, por_cls) else 'invertida_nova')
        contas.append({'conta': c, 'nome': nome, 'classificacao': (plan.get(c) or {}).get('class_code') or bc.get(c, {}).get('classificacao', ''),
                       'natureza': nat, 'saldo_antes': str(antes) if base else None, 'debitos': str(deb), 'creditos': str(cred),
                       'saldo_depois': str(depois) if base else None, 'movimento': str(deb - cred), 'situacao': situ})
        if situ == 'deveria_zerar':
            alertas.append({'tipo': situ, 'conta': c, 'texto': f'{c} {nome}: fica com {_fmt(depois)} — deveria zerar.'})
        elif situ == 'invertida_nova':
            alertas.append({'tipo': situ, 'conta': c, 'texto': f'{c} {nome}: passa a ficar {"credora" if nat == "D" else "devedora"} '
                                                              f'({_fmt(depois)}) por causa destes lançamentos. Confira a conta ou se falta '
                                                              f'a provisão do mês no sistema contábil.'})
        elif situ == 'participante_invertido':
            alertas.append({'tipo': situ, 'conta': c, 'texto': f'{c} {nome}: fica {"credor" if nat == "D" else "devedor"} ({_fmt(depois)}). '
                                                              f'Confira se a nota já está lançada no sistema contábil ou se o pagamento/recebimento é de outro participante.'})
    # conta do banco x extrato
    banco = None
    f = out.get('fechamento') or {}
    if base and cod_banco and f.get('saldo_banco') not in (None, ''):
        proj = bc.get(cod_banco, {}).get('saldo', Z) + mov[cod_banco][0] - mov[cod_banco][1]
        ext = _dec(f['saldo_banco'])
        banco = {'conta': cod_banco, 'projetado': str(proj), 'extrato': str(ext), 'diferenca': str(ext - proj),
                 'valido': fim >= max((str(s['date'])[:10] for s in out['items'] if s.get('date')), default=fim)}
        if banco['valido'] and abs(ext - proj) >= CENT:
            alertas.insert(0, {'tipo': 'banco', 'conta': cod_banco,
                               'texto': f'Conta {cod_banco} do banco fica com {_fmt(proj)}; o extrato fecha em {_fmt(ext)} '
                                        f'(diferença {_fmt(ext - proj)}). Falta aprovar lançamento, o balancete-base não fecha com o '
                                        f'extrato ou há lançamento fora do Saldovera.'})
    lacuna = 0
    if base:
        from datetime import date
        lacuna = (date.fromisoformat(inicio) - date.fromisoformat(base['fim'])).days - 1
        if banco and lacuna > 0:
            banco['valido'] = False                  # meses no meio podem ter lançamentos feitos fora do Saldovera
    ordem = {'banco': 0, 'deveria_zerar': 1, 'invertida_nova': 2, 'participante_invertido': 3}
    alertas.sort(key=lambda a: ordem.get(a['tipo'], 9))
    contas.sort(key=lambda x: (x['situacao'] == '', -abs(_dec(x['movimento']))))
    return {'base': base and {k: base[k] for k in ('arquivo', 'inicio', 'fim')}, 'periodo': {'inicio': inicio, 'fim': fim},
            'lancamentos_deste_arquivo': deste, 'lancamentos_outras_contas': len(outros), 'sem_data': sem_data,
            'banco': banco, 'alertas': alertas, 'contas': contas,
            'resumo': {'invertidas_novas': sum(1 for x in contas if x['situacao'] == 'invertida_nova'),
                       'participantes_invertidos': sum(1 for x in contas if x['situacao'] == 'participante_invertido'),
                       'invertidas_ja': sum(1 for x in contas if x['situacao'] == 'invertida_ja'),
                       'deveria_zerar': sum(1 for x in contas if x['situacao'] == 'deveria_zerar')},
            'lacuna_dias': lacuna,
            'aviso': (f'O Balancete-base termina {lacuna} dias antes do período. Entraram só os lançamentos aprovados no Saldovera nesse '
                      f'intervalo; o que foi lançado direto no sistema contábil (notas, folha, ajustes) não aparece. Importe o Balancete do mês '
                      f'anterior ao período para uma prévia completa.') if base and lacuna > 0 else None if base else 'Nenhum Balancete do sistema contábil desta empresa termina antes do período: a prévia mostra só o '
                                       'movimento destes lançamentos por conta. Importe o Balancete do mês anterior para ver os saldos.'}


def _fmt(v):
    v = Decimal(v).quantize(CENT)
    s = f'{abs(v):,.2f}'.replace(',', 'X').replace('.', ',').replace('X', '.')
    return s + ('D' if v > 0 else 'C' if v < 0 else '')


@router.get('/company/{company_id}/motor/previa-balancete')
def previa(company_id: str, req: Request, bank_upload_id: str = '', finance_source_id: str = '', inicio: str = '', fim: str = ''):
    _local(req, False); cid = only(company_id); ensure_plan(cid)
    from hub_motor_v109 import _compute, _periodo_export
    with _db() as db:
        out, plan = _compute(db, cid, bank_upload_id, finance_source_id)
        ini, fim_ = _periodo_export(out, inicio, fim)
        try:
            return calcular(db, cid, out, plan, ini, fim_)
        except HTTPException:
            raise
        except Exception as e:      # a prévia nunca impede gerar o arquivo
            raise HTTPException(409, f'Não foi possível montar a prévia do balancete: {e}')
