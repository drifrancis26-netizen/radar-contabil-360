"""v1.9.9 — Regras do Fiscal × Contábil por empresa.

A conferência compara grupos de acumuladores (Resumo por Acumulador da Escrita Fiscal) com contas do Comparativo de
Movimento. As regras da empresa 743 vieram homologadas; para as demais, a pessoa monta os grupos aqui (o Saldovera lista
os acumuladores e as contas que encontrou nos PDFs para ajudar) e APROVA. Sem aprovação, a comparação não roda.
Cada versão fica guardada com quem aprovou e quando."""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException, Request

from hub_api import _db, _local
from hub_setup import company_record, only

router = APIRouter(prefix='/api/v20')


def _now():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


def _schema(db):
    db.execute('''CREATE TABLE IF NOT EXISTS fiscal_regras_v20 (company_id TEXT NOT NULL, versao INTEGER NOT NULL, regras_json TEXT NOT NULL,
        aprovado INTEGER NOT NULL DEFAULT 0, por TEXT NOT NULL DEFAULT '', em TEXT NOT NULL, PRIMARY KEY(company_id, versao))''')


def regras_vigentes(db, cid):
    """Última versão APROVADA das regras da empresa (ou None)."""
    _schema(db)
    r = db.execute('SELECT regras_json,versao,por,em FROM fiscal_regras_v20 WHERE company_id=? AND aprovado=1 ORDER BY versao DESC LIMIT 1', (cid,)).fetchone()
    return ({'regras': json.loads(r[0]), 'versao': r[1], 'por': r[2], 'em': r[3]}) if r else None


def rascunho(db, cid):
    _schema(db)
    r = db.execute('SELECT regras_json,versao,aprovado,por,em FROM fiscal_regras_v20 WHERE company_id=? ORDER BY versao DESC LIMIT 1', (cid,)).fetchone()
    return ({'regras': json.loads(r[0]), 'versao': r[1], 'aprovado': bool(r[2]), 'por': r[3], 'em': r[4]}) if r else None


def _limpar(regras):
    out = []
    for r in regras or []:
        grupo = str(r.get('grupo') or '').strip()[:60]
        acs = [a for a in re.split(r'[;,\s]+', str(r.get('acumuladores') if isinstance(r.get('acumuladores'), str) else ';'.join(map(str, r.get('acumuladores') or [])))) if a]
        cts = [c for c in re.split(r'[;,\s]+', str(r.get('contas') if isinstance(r.get('contas'), str) else ';'.join(map(str, r.get('contas') or [])))) if c]
        if not grupo and not acs and not cts:
            continue
        if not grupo:
            raise HTTPException(422, 'Dê um nome a cada grupo')
        if not acs or not cts:
            raise HTTPException(422, f'Grupo {grupo}: informe acumuladores e contas')
        if any(not re.fullmatch(r'\d{1,6}', a) for a in acs):
            raise HTTPException(422, f'Grupo {grupo}: acumulador deve ser numérico')
        if any(not re.fullmatch(r'\d{1,10}', c) for c in cts):
            raise HTTPException(422, f'Grupo {grupo}: conta deve ser o código reduzido (numérico)')
        out.append({'grupo': grupo, 'acumuladores': acs, 'secao': 'ENTRADAS' if str(r.get('secao', '')).upper().startswith('ENT') else 'SAÍDAS',
                    'contas': cts, 'natureza': 'D' if str(r.get('natureza', 'C')).upper().startswith('D') else 'C', 'operacional': bool(r.get('operacional', True))})
    if not out:
        raise HTTPException(422, 'Informe pelo menos um grupo')
    from dominio_compare import perfil_da_empresa
    from engine import ValidationError
    try:
        perfil_da_empresa(out)
    except ValidationError as e:
        raise HTTPException(422, str(e))
    return out


@router.post('/company/{company_id}/fiscal/regras')
async def salvar(company_id: str, req: Request):
    _local(req)
    cid = only(company_id)
    obj = await req.json()
    regras = _limpar(obj.get('regras'))
    aprovar = bool(obj.get('aprovar'))
    por = str(obj.get('por') or '').strip()[:80] or 'equipe'
    with _db() as db:
        company_record(db, cid)
        _schema(db)
        v = (db.execute('SELECT MAX(versao) FROM fiscal_regras_v20 WHERE company_id=?', (cid,)).fetchone()[0] or 0) + 1
        db.execute('INSERT INTO fiscal_regras_v20 VALUES (?,?,?,?,?,?)', (cid, v, json.dumps(regras, ensure_ascii=False), int(aprovar), por, _now()))
    return {'ok': True, 'versao': v, 'aprovado': aprovar, 'regras': regras}


@router.post('/company/{company_id}/fiscal/ler')
async def ler(company_id: str, req: Request):
    """Lista os acumuladores (com seção e valor) e as contas do Comparativo que aparecem nos PDFs escolhidos,
    para ajudar a montar as regras. Não grava nada."""
    _local(req)
    cid = only(company_id)
    form = await req.form(max_files=21, max_fields=4)
    from dominio_pdf import parse_dominio_pdf, somar_fiscais
    from engine import ValidationError
    try:
        fs = [x for x in form.getlist('fiscal') if getattr(x, 'filename', '')]
        c = form.get('contabil')
        out = {'acumuladores': [], 'contas': [], 'avisos': []}
        try:
            if fs:
                docs = [parse_dominio_pdf(await x.read(15 * 1024 * 1024 + 1), x.filename, 'fiscal') for x in fs]
                fp, av = somar_fiscais(docs)
                out['avisos'] += av
                out['acumuladores'] = [{'codigo': e['codigo'], 'secao': e['secao'], 'valor': str(e['valor'])} for e in fp.entries]
            if c and getattr(c, 'filename', ''):
                cp = parse_dominio_pdf(await c.read(15 * 1024 * 1024 + 1), c.filename, 'contabil')
                tot = {}
                for e in cp.entries:
                    t = tot.setdefault(e['codigo'], {'codigo': e['codigo'], 'valor': 0, 'naturezas': set()})
                    t['valor'] += float(e['valor'] or 0); t['naturezas'].add(e['natureza'] or '')
                with _db() as db:
                    ver = db.execute('SELECT id FROM plan_versions WHERE company_id=? ORDER BY created_at DESC LIMIT 1', (cid,)).fetchone()
                    nomes = {a: d for a, d in db.execute('SELECT code,description FROM plan_accounts WHERE version_id=?', (ver[0],)).fetchall()} if ver else {}
                out['contas'] = sorted(({'codigo': k, 'nome': nomes.get(k, ''), 'movimento': round(v['valor'], 2), 'natureza': ''.join(sorted(n for n in v['naturezas'] if n))}
                                        for k, v in tot.items() if v['valor']), key=lambda x: -x['movimento'])[:400]
        except ValidationError as e:
            raise HTTPException(422, str(e))
    finally:
        await form.close()
    return out
