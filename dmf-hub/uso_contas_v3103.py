"""v3.0.103 — Na busca de conta, mostra qual conta já tem lançamento e avisa quando há conta com a mesma descrição.

Plano do sistema contábil com duas contas de mesmo nome (ex.: 383 "TELEFONIA/ INTERNET" e 472 "TELEFONIA E INTERNET"): o
usuário não precisa excluir uma e reimportar o plano para saber qual usar. Para cada conta da busca:
  uso.saldo      saldo atual no último balancete importado (Radar 360 / Controladoria);
  uso.razao      lançamentos no Razão do sistema contábil importado;
  uso.aprovados  lançamentos aprovados na conciliação do Saldovera;
  uso.provisoes  regras das Provisões que usam a conta (débito ou crédito);
  gemeas         outras contas analíticas com a mesma descrição (sem acento, pontuação e "E/DE/DA…").
Só informação: nenhuma conta é escolhida ou bloqueada sozinha.
"""
from __future__ import annotations

import json
import re
import unicodedata
from decimal import Decimal

_CACHE: dict = {}
_LIGA = {'E', 'DE', 'DA', 'DO', 'DAS', 'DOS', 'EM', 'A', 'O', 'C', 'S'}


def chave_descricao(t: str) -> str:
    t = unicodedata.normalize('NFD', str(t or '').upper())
    t = ''.join(ch for ch in t if not unicodedata.combining(ch))
    t = re.sub(r'\[MV \d+\]', ' ', t)
    pal = [w for w in re.split(r'[^A-Z0-9]+', t) if w and w not in _LIGA]
    return ' '.join(pal)


def _dec(v):
    t = str(v or '0').strip()
    try:
        return Decimal(t.replace('.', '').replace(',', '.') if ',' in t else t)
    except Exception:
        return Decimal(0)


def _existe(db, t):
    return bool(db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (t,)).fetchone())


def _assinatura(db, cid):
    s = []
    for t, sql in (('analysis_v1', "SELECT MAX(created_at) FROM analysis_v1 WHERE company_id=? AND kind='balancete'"),
                   ('razao_v14_contas', 'SELECT MAX(imported_at)||COUNT(*) FROM razao_v14_contas WHERE company_id=?'),
                   ('motor_decisions_v109', "SELECT COUNT(*)||MAX(reviewed_at) FROM motor_decisions_v109 WHERE company_id=? AND status='APROVADO'"),
                   ('notas_mv_regras_v353', 'SELECT COUNT(*)||MAX(em) FROM notas_mv_regras_v353 WHERE company_id=?')):
        s.append(db.execute(sql, (cid,)).fetchone()[0] if _existe(db, t) else None)
    return tuple(s)


def uso_por_conta(db, cid) -> dict:
    """{código: {'saldo','razao','aprovados','provisoes'}} — guardado em memória até mudar alguma fonte."""
    sig = _assinatura(db, cid)
    hit = _CACHE.get(cid)
    if hit and hit[0] == sig:
        return hit[1]
    u: dict = {}
    pega = lambda c: u.setdefault(str(c), {'saldo': '', 'razao': 0, 'aprovados': 0, 'provisoes': 0})
    if _existe(db, 'analysis_v1'):
        r = db.execute("SELECT result_json FROM analysis_v1 WHERE company_id=? AND kind='balancete' ORDER BY created_at DESC LIMIT 1", (cid,)).fetchone()
        if r:
            try:
                for x in json.loads(r[0]).get('rows') or []:
                    if x.get('analitica') != 'SIM':
                        continue
                    sd = _dec(x.get('saldo_atual'))
                    mov = _dec(x.get('debito')) or _dec(x.get('credito'))
                    if sd or mov:
                        pega(x.get('codigo'))['saldo'] = str(sd)
            except Exception:
                pass
    if _existe(db, 'razao_v14_contas'):
        for c, lj in db.execute('SELECT conta,lancamentos_json FROM razao_v14_contas WHERE company_id=?', (cid,)):
            try:
                n = len(json.loads(lj or '[]'))
            except Exception:
                n = 0
            if n:
                pega(c)['razao'] += n
    if _existe(db, 'motor_decisions_v109'):
        for (lj,) in db.execute("SELECT lines_json FROM motor_decisions_v109 WHERE company_id=? AND status='APROVADO'", (cid,)):
            try:
                for l in json.loads(lj or '[]'):
                    for k in ('debit', 'credit'):
                        if l.get(k):
                            pega(l[k])['aprovados'] += 1
            except Exception:
                continue
    if _existe(db, 'notas_mv_regras_v353'):
        for d, c in db.execute('SELECT debito,credito FROM notas_mv_regras_v353 WHERE company_id=?', (cid,)):
            for x in (d, c):
                if x:
                    pega(x)['provisoes'] += 1
    _CACHE[cid] = (sig, u)
    return u


def anotar(db, cid, version_id, contas: list) -> list:
    """Põe 'uso' e 'gemeas' em cada conta da busca; com gêmeas, a conta em uso vem primeiro."""
    if not contas:
        return contas
    try:
        uso = uso_por_conta(db, cid)
    except Exception:
        uso = {}
    chaves = {chave_descricao(a['description']) for a in contas if a.get('analytical')}
    gem: dict = {}
    if chaves:
        for code, desc in db.execute('SELECT code,description FROM plan_accounts WHERE company_id=? AND version_id=? AND analytical=1', (cid, version_id)):
            k = chave_descricao(desc)
            if k in chaves:
                gem.setdefault(k, []).append({'code': code, 'description': desc})
    vazio = {'saldo': '', 'razao': 0, 'aprovados': 0, 'provisoes': 0}
    em_uso = lambda c: any((uso.get(c) or vazio)[k] for k in ('saldo', 'razao', 'aprovados', 'provisoes'))
    for a in contas:
        a['uso'] = uso.get(str(a['code'])) or dict(vazio)
        a['em_uso'] = em_uso(str(a['code']))
        outras = [g for g in gem.get(chave_descricao(a['description']), []) if g['code'] != a['code']] if a.get('analytical') else []
        a['gemeas'] = [{**g, 'em_uso': em_uso(g['code'])} for g in outras]
    # entre contas de mesma descrição, a usada sobe (o resto da ordem fica como veio)
    pos = {id(a): i for i, a in enumerate(contas)}
    grupo = lambda a: chave_descricao(a['description']) if a.get('gemeas') else f'#{pos[id(a)]}'
    primeiro = {}
    for a in contas:
        primeiro.setdefault(grupo(a), pos[id(a)])
    return sorted(contas, key=lambda a: (primeiro[grupo(a)], not a['em_uso'], pos[id(a)]))
