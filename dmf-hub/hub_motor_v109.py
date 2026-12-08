"""v1.0.9 — Motor contábil: parametrização da empresa, notas do sistema contábil, lançamentos
sugeridos por movimento do extrato, aprovação humana e exportação para o sistema contábil.

Rotas em /api/v11. Regras do projeto preservadas:
- nada é aprovado sozinho: a sugestão só vira linha exportável após decisão humana
  com justificativa, gravada em tabela de auditoria aditiva;
- Decimal em todo valor; contas validadas contra o Plano de Contas ativo (analíticas);
- isolamento por empresa em todas as consultas; tabelas novas e aditivas (rollback:
  a versão anterior simplesmente as ignora).
"""
from __future__ import annotations
from texto_pt import plur
import csv
import hashlib
import io
import json
import re
import secrets
from collections import defaultdict
from datetime import datetime, timezone
from decimal import Decimal

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import Response

from hub_api import _db, _local
from hub_setup import only, company_record, make_tables
from hub_v08 import ensure_plan, source_tables

router = APIRouter(prefix='/api/v11')

PAPEIS = ('cliente', 'fornecedor', 'grupo')
MAX_BYTES = 15 * 1024 * 1024
FISCAL_MAX_BYTES = 150 * 1024 * 1024   # notas do ano inteiro (SC AGRO: 571 páginas, 55 MB)


def _now():
    return datetime.now(timezone.utc).isoformat()


def _schema(db):
    make_tables(db); source_tables(db)
    db.execute('''CREATE TABLE IF NOT EXISTS motor_params_v109 (
        company_id TEXT PRIMARY KEY, params_json TEXT NOT NULL, updated_at TEXT NOT NULL)''')
    db.execute('''CREATE TABLE IF NOT EXISTS motor_parties_v109 (
        id TEXT PRIMARY KEY, company_id TEXT NOT NULL, role TEXT NOT NULL, name TEXT NOT NULL,
        cnpj TEXT NOT NULL DEFAULT '', account_in TEXT NOT NULL DEFAULT '', account_out TEXT NOT NULL DEFAULT '',
        created_at TEXT NOT NULL)''')
    db.execute('''CREATE TABLE IF NOT EXISTS motor_rules_v109 (
        id TEXT PRIMARY KEY, company_id TEXT NOT NULL, pattern TEXT NOT NULL, sign TEXT NOT NULL,
        account TEXT NOT NULL, label TEXT NOT NULL DEFAULT '', priority INTEGER NOT NULL, created_at TEXT NOT NULL)''')
    db.execute('''CREATE TABLE IF NOT EXISTS motor_fiscal_v109 (
        id TEXT PRIMARY KEY, company_id TEXT NOT NULL, tipo TEXT NOT NULL, sha256 TEXT NOT NULL,
        filename TEXT NOT NULL, metadata_json TEXT NOT NULL, notes_json TEXT NOT NULL, imported_at TEXT NOT NULL,
        UNIQUE(company_id,tipo,sha256))''')
    db.execute('''CREATE TABLE IF NOT EXISTS motor_decisions_v109 (
        company_id TEXT NOT NULL, bank_upload_id TEXT NOT NULL, bank_row INTEGER NOT NULL,
        status TEXT NOT NULL, lines_json TEXT NOT NULL, rationale TEXT NOT NULL, reviewed_at TEXT NOT NULL,
        PRIMARY KEY(company_id,bank_upload_id,bank_row))''')
    db.execute('''CREATE TABLE IF NOT EXISTS motor_audit_v109 (
        id TEXT PRIMARY KEY, company_id TEXT NOT NULL, bank_upload_id TEXT NOT NULL, bank_row INTEGER NOT NULL,
        action TEXT NOT NULL, lines_json TEXT NOT NULL, rationale TEXT NOT NULL, reviewed_at TEXT NOT NULL,
        reviewer TEXT NOT NULL)''')
    db.execute('''CREATE TABLE IF NOT EXISTS motor_plan_extra_v109 (
        company_id TEXT NOT NULL, code TEXT NOT NULL, class_code TEXT NOT NULL DEFAULT '',
        description TEXT NOT NULL, created_at TEXT NOT NULL, PRIMARY KEY(company_id,code))''')
    db.execute('''CREATE TABLE IF NOT EXISTS motor_export_v109 (
        company_id TEXT PRIMARY KEY, settings_json TEXT NOT NULL, updated_at TEXT NOT NULL)''')
    db.execute('''CREATE TABLE IF NOT EXISTS motor_client_notes_v109 (
        company_id TEXT NOT NULL, bank_upload_id TEXT NOT NULL, bank_row INTEGER NOT NULL,
        tipo TEXT NOT NULL DEFAULT '', descricao TEXT NOT NULL DEFAULT '', documento TEXT NOT NULL DEFAULT '',
        obs TEXT NOT NULL DEFAULT '', imported_at TEXT NOT NULL, PRIMARY KEY(company_id,bank_upload_id,bank_row))''')
    db.execute('CREATE INDEX IF NOT EXISTS idx_motor_parties_v109 ON motor_parties_v109(company_id,role)')
    db.execute('CREATE INDEX IF NOT EXISTS idx_motor_rules_v109 ON motor_rules_v109(company_id,priority)')


def _plan(db, cid):
    if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='plan_versions'").fetchone():
        return {}      # v3.0.158: base nova, sem plano importado ainda (a tela de Provisões dava erro 500)
    v = db.execute('SELECT id FROM plan_versions WHERE company_id=? ORDER BY created_at DESC LIMIT 1', (cid,)).fetchone()
    if not v:
        return {}
    plan = {r[0]: {'description': r[1], 'analytical': bool(r[2]), 'class_code': r[3]} for r in db.execute(
        'SELECT code,description,analytical,class_code FROM plan_accounts WHERE company_id=? AND version_id=?', (cid, v[0]))}
    # contas criadas na Domínio e incluídas pelo operador nesta tela: valem mesmo depois de
    # um novo plano importado que ainda não as traga
    try:
        for code, cls, desc in db.execute('SELECT code,class_code,description FROM motor_plan_extra_v109 WHERE company_id=?', (cid,)):
            plan.setdefault(code, {'description': desc, 'analytical': True, 'class_code': cls, 'extra': True})
    except Exception:
        pass
    try:   # v3.0.58: contas criadas no Saldovera continuam valendo até a Domínio devolvê-las no plano reimportado
        for code, cls, tipo, desc in db.execute('SELECT code,class_code,tipo,descricao FROM contas_novas_v358 WHERE company_id=?', (cid,)):
            plan.setdefault(code, {'description': desc, 'analytical': tipo == 'A', 'class_code': cls, 'extra': True, 'nova': True})
    except Exception:
        pass
    return plan


# padrões tirados de um TXT importado com sucesso no Domínio (ver export_dominio_txt)
EXPORT_PADRAO = {'dominio_company_code': '', 'controle_cabecalho': 'N0500000117', 'usuario': 'GERENTE',
                 'complemento_02': '', 'sequencia': 'continua', 'bom': False, 'layout_v': 2}


def _export_settings(db, cid):
    row = db.execute('SELECT settings_json FROM motor_export_v109 WHERE company_id=?', (cid,)).fetchone()
    salvo = json.loads(row[0]) if row else {}
    if salvo.get('layout_v') != 2:        # gravado na 1.0.9e, antes do modelo validado: só o código vale
        salvo = {'dominio_company_code': salvo.get('dominio_company_code', ''), 'usuario': salvo.get('usuario') or 'GERENTE'}
    s = dict(EXPORT_PADRAO, **salvo)
    if not s['dominio_company_code']:
        try:
            m = db.execute('SELECT dominio_company_code FROM v08_company_meta WHERE company_id=?', (cid,)).fetchone()
            s['dominio_company_code'] = (m[0] or '') if m else ''
        except Exception:
            pass
    return s


def _check_account(plan, code, campo, obrigatoria=True):
    code = str(code or '').strip()
    if not code:
        if obrigatoria:
            raise HTTPException(422, f'Informe a conta: {campo}')
        return ''
    a = plan.get(code)
    if not a:
        raise HTTPException(422, f'{campo}: conta {code} não existe no Plano de Contas ativo')
    if not a['analytical']:
        raise HTTPException(422, f'{campo}: conta {code} ({a["description"]}) é sintética; escolha uma analítica')
    return code


def _load_config(db, cid):
    row = db.execute('SELECT params_json FROM motor_params_v109 WHERE company_id=?', (cid,)).fetchone()
    params = json.loads(row[0]) if row else {}
    if row:
        params.setdefault('saved', True)     # parâmetros gravados por versões anteriores
    parties = [dict(zip(('id', 'role', 'name', 'cnpj', 'account_in', 'account_out'), r)) for r in db.execute(
        'SELECT id,role,name,cnpj,account_in,account_out FROM motor_parties_v109 WHERE company_id=? ORDER BY role,name', (cid,))]
    rules = [dict(zip(('id', 'pattern', 'sign', 'account', 'label', 'priority'), r)) for r in db.execute(
        'SELECT id,pattern,sign,account,label,priority FROM motor_rules_v109 WHERE company_id=? ORDER BY priority,created_at', (cid,))]
    fiscal = []
    for r in db.execute('SELECT id,tipo,filename,metadata_json,imported_at FROM motor_fiscal_v109 WHERE company_id=? ORDER BY imported_at DESC', (cid,)):
        m = json.loads(r[3])
        fiscal.append({'id': r[0], 'tipo': r[1], 'filename': r[2], 'imported_at': r[4], 'start': m.get('start'),
                       'end': m.get('end'), 'count': m.get('count'), 'total_geral': m.get('total_geral'),
                       'parties': m.get('parties'), 'relatorio': m.get('relatorio', 'mercadorias'),   # v3.0.1: serviços
                       'cnpj': m.get('cnpj', '')})   # v3.0.118: estabelecimento (matriz/filial) do relatório
    return params, parties, rules, fiscal


# ------------------------------------------------------------------ configuração

def _anteriores_cfg(cid):
    try:
        import lanc_anteriores_v3122 as _LA
        with _db() as db:
            _LA._schema(db)
            return [{'id': i, 'arquivo': f, **json.loads(m)} for i, f, m in db.execute(
                'SELECT id,filename,metadata_json FROM lanc_anteriores_v3122 WHERE company_id=? ORDER BY imported_at DESC', (cid,))]
    except Exception:
        return []


@router.get('/company/{company_id}/motor/config')
def config(company_id: str, req: Request):
    _local(req, False); cid = only(company_id)
    with _db() as db:
        _schema(db); cnpj, name = company_record(db, cid)
        params, parties, rules, fiscal = _load_config(db, cid)
        plan = _plan(db, cid)
        banks = [dict(zip(('id', 'name', 'account_number', 'dominio_code'), r)) for r in db.execute(
            'SELECT id,name,account_number,dominio_code FROM bank_accounts WHERE company_id=? ORDER BY name', (cid,))]
        export_cfg = _export_settings(db, cid)
    names = {k: v['description'] for k, v in plan.items()}
    for p in parties:
        p['account_in_name'] = names.get(p['account_in'], ''); p['account_out_name'] = names.get(p['account_out'], '')
    for r in rules:
        r['account_name'] = names.get(r['account'], '')
    for b in banks:
        b['dominio_name'] = names.get(b['dominio_code'], '')
    pnames = {k: names.get(v, '') for k, v in params.items() if k.endswith('_account')}
    return {'company': {'id': cid, 'cnpj': cnpj, 'name': name}, 'plan_count': len(plan), 'banks': banks,
            'export': export_cfg,
            'params': params, 'params_names': pnames, 'parties': parties, 'rules': rules, 'fiscal': fiscal, 'anteriores': _anteriores_cfg(cid),
            'ready': bool(plan and banks and params.get('saved'))}


@router.post('/company/{company_id}/motor/params')
async def save_params(company_id: str, req: Request):
    _local(req); cid = only(company_id); ensure_plan(cid)
    obj = await req.json()
    with _db() as db:
        _schema(db); company_record(db, cid); plan = _plan(db, cid)
        cm = 'analitica' if obj.get('client_mode') == 'analitica' else 'unica'
        sm = 'analitica' if obj.get('supplier_mode') == 'analitica' else 'unica'
        params = {
            'client_mode': cm, 'supplier_mode': sm,
            # Todas opcionais: sem conta, o motor deixa o movimento pendente para o operador.
            'client_account': _check_account(plan, obj.get('client_account'), 'Conta de clientes', False) if cm == 'unica' else '',
            'supplier_account': _check_account(plan, obj.get('supplier_account'), 'Conta de fornecedores', False) if sm == 'unica' else '',
            'transit_account': _check_account(plan, obj.get('transit_account'), 'Conta transitória', False),
            'saved': True,
        }
        db.execute('INSERT INTO motor_params_v109 VALUES (?,?,?) ON CONFLICT(company_id) DO UPDATE SET params_json=excluded.params_json,updated_at=excluded.updated_at',
                   (cid, json.dumps(params), _now()))
    return {'saved': True, 'params': params}


@router.post('/company/{company_id}/motor/parties')
async def add_party(company_id: str, req: Request):
    _local(req); cid = only(company_id); ensure_plan(cid)
    obj = await req.json()
    role = obj.get('role')
    if role not in PAPEIS:
        raise HTTPException(422, 'Papel inválido (cliente, fornecedor ou grupo)')
    name = re.sub(r'\s+', ' ', str(obj.get('name') or '')).strip()[:120]
    if len(name) < 3:
        raise HTTPException(422, 'Informe o nome como aparece nas notas/extrato')
    cnpj = re.sub(r'\D', '', str(obj.get('cnpj') or ''))[:14]
    with _db() as db:
        _schema(db); company_record(db, cid); plan = _plan(db, cid)
        ain = _check_account(plan, obj.get('account_in'), 'Conta (entrada no banco)', False)
        aout = _check_account(plan, obj.get('account_out'), 'Conta (saída do banco)', False)
        if not (ain or aout):
            raise HTTPException(422, 'Informe ao menos uma conta')
        pid = secrets.token_urlsafe(10)
        db.execute('INSERT INTO motor_parties_v109 VALUES (?,?,?,?,?,?,?,?)', (pid, cid, role, name, cnpj, ain, aout, _now()))
    return {'saved': True, 'id': pid}


@router.delete('/company/{company_id}/motor/parties/{party_id}')
def del_party(company_id: str, party_id: str, req: Request):
    _local(req); cid = only(company_id)
    with _db() as db:
        _schema(db)
        n = db.execute('DELETE FROM motor_parties_v109 WHERE company_id=? AND id=?', (cid, party_id)).rowcount
    if not n:
        raise HTTPException(404, 'Cadastro não encontrado nesta empresa')
    return {'deleted': True}


@router.post('/company/{company_id}/motor/rules')
async def add_rule(company_id: str, req: Request):
    _local(req); cid = only(company_id); ensure_plan(cid)
    obj = await req.json()
    pattern = re.sub(r'\s+', ' ', str(obj.get('pattern') or '')).strip()[:80]
    if len(pattern) < 3:
        raise HTTPException(422, 'O texto da regra precisa de pelo menos 3 caracteres')
    sign = obj.get('sign') if obj.get('sign') in ('+', '-', '*') else '*'
    with _db() as db:
        _schema(db); company_record(db, cid); plan = _plan(db, cid)
        acc = _check_account(plan, obj.get('account'), 'Conta da regra')
        prio = (db.execute('SELECT COALESCE(MAX(priority),0) FROM motor_rules_v109 WHERE company_id=?', (cid,)).fetchone()[0] or 0) + 10
        rid = secrets.token_urlsafe(10)
        db.execute('INSERT INTO motor_rules_v109 VALUES (?,?,?,?,?,?,?,?)',
                   (rid, cid, pattern, sign, acc, str(obj.get('label') or '')[:80], prio, _now()))
    return {'saved': True, 'id': rid}


@router.delete('/company/{company_id}/motor/rules/{rule_id}')
def del_rule(company_id: str, rule_id: str, req: Request):
    _local(req); cid = only(company_id)
    with _db() as db:
        _schema(db)
        n = db.execute('DELETE FROM motor_rules_v109 WHERE company_id=? AND id=?', (cid, rule_id)).rowcount
    if not n:
        raise HTTPException(404, 'Regra não encontrada nesta empresa')
    return {'deleted': True}


# ------------------------------------------------------------------ contas bancárias (edição)

@router.post('/company/{company_id}/motor/plan/accounts')
async def add_plan_account(company_id: str, req: Request):
    """Inclui no plano do Hub uma conta analítica que já existe no sistema contábil mas não veio no
    plano importado. Fica no plano ativo e numa tabela própria (auditável e preservada
    se um novo plano for importado sem ela)."""
    _local(req); cid = only(company_id); ensure_plan(cid)
    obj = await req.json()
    code = re.sub(r'\D', '', str(obj.get('code') or ''))
    desc = re.sub(r'\s+', ' ', str(obj.get('description') or '')).strip()[:120]
    cls = re.sub(r'[^0-9.]', '', str(obj.get('class_code') or ''))[:40]
    if not code or len(code) > 7:
        raise HTTPException(422, 'Código reduzido: só números, até 7 dígitos')
    if not desc:
        raise HTTPException(422, 'Informe a descrição da conta (como está no sistema contábil)')
    with _db() as db:
        _schema(db)
        v = db.execute('SELECT id FROM plan_versions WHERE company_id=? ORDER BY created_at DESC LIMIT 1', (cid,)).fetchone()
        if not v:
            raise HTTPException(409, 'Importe o plano de contas da empresa primeiro')
        atual = _plan(db, cid).get(code)
        if atual and not atual.get('extra'):
            if atual['analytical']:
                raise HTTPException(409, f'A conta {code} já existe no plano: {atual["description"]}')
            raise HTTPException(409, f'A conta {code} existe no plano como sintética ({atual["description"]}); corrija no sistema contábil e reimporte o plano')
        db.execute('INSERT OR REPLACE INTO motor_plan_extra_v109 VALUES (?,?,?,?,?)', (cid, code, cls, desc, _now()))
        db.execute('INSERT OR REPLACE INTO plan_accounts VALUES (?,?,?,?,?,?)', (v[0], cid, code, cls, desc, 1))
        db.execute('INSERT INTO motor_audit_v109 VALUES (?,?,?,?,?,?,?,?,?)', (secrets.token_urlsafe(14), cid, '', 0,
                   'INCLUIR_CONTA', json.dumps({'code': code, 'class_code': cls, 'description': desc}),
                   'Conta incluída no plano do Hub pelo operador', _now(), 'OPERADOR_LOCAL'))
    return {'saved': True, 'account': {'code': code, 'class_code': cls, 'description': desc, 'analytical': True}}


USUARIO_DOMINIO = re.compile(r'^[A-Za-z0-9][A-Za-z0-9 ._-]{0,29}$')


def _usuario_dominio(v):
    """v3.0.1: usuário gravado no registro 02 do TXT (até 30 caracteres, letras, números, ponto, hífen)."""
    u = str(v or '').strip()
    if not USUARIO_DOMINIO.match(u):
        raise HTTPException(422, 'Usuário do sistema contábil: de 1 a 30 caracteres, só letras, números, espaço, ponto, hífen ou sublinhado')
    return u.upper()


def _chave_usuario(req):
    """Quem está usando: o usuário do Saldovera no modo com login; 'local' no computador sem login."""
    try:
        import acesso_v301
        u = acesso_v301.usuario(req)
    except Exception:
        u = None
    return (u or {}).get('id') or 'local', (u or {}).get('email') or 'OPERADOR_LOCAL'


@router.get('/meu-usuario-dominio')
def meu_usuario_dominio(req: Request):
    _local(req, False)
    chave, _ = _chave_usuario(req)
    with _db() as db:
        db.execute('CREATE TABLE IF NOT EXISTS dominio_usuario_v301 (chave TEXT PRIMARY KEY, usuario TEXT NOT NULL, em TEXT NOT NULL)')
        r = db.execute('SELECT usuario FROM dominio_usuario_v301 WHERE chave=?', (chave,)).fetchone()
    return {'usuario': r[0] if r else ''}


@router.post('/meu-usuario-dominio')
async def salvar_meu_usuario_dominio(req: Request):
    _local(req)
    obj = await req.json()
    chave, _ = _chave_usuario(req)
    u = _usuario_dominio(obj.get('usuario')) if obj.get('usuario') else ''
    with _db() as db:
        db.execute('CREATE TABLE IF NOT EXISTS dominio_usuario_v301 (chave TEXT PRIMARY KEY, usuario TEXT NOT NULL, em TEXT NOT NULL)')
        if u:
            db.execute('INSERT OR REPLACE INTO dominio_usuario_v301 VALUES (?,?,?)', (chave, u, _now()))
        else:
            db.execute('DELETE FROM dominio_usuario_v301 WHERE chave=?', (chave,))
    return {'usuario': u}


@router.post('/company/{company_id}/motor/export-settings')
async def save_export_settings(company_id: str, req: Request):
    _local(req); cid = only(company_id)
    obj = await req.json()
    code = re.sub(r'\D', '', str(obj.get('dominio_company_code') or ''))
    if not code or len(code) > 7:
        raise HTTPException(422, 'Código da empresa no sistema contábil: só números, até 7 dígitos')
    ctrl = str(obj.get('controle_cabecalho') or '')
    if len(ctrl) > 11:
        raise HTTPException(422, 'Controle do cabeçalho: no máximo 11 caracteres')
    usuario = _usuario_dominio(obj.get('usuario') or 'GERENTE')
    comp = str(obj.get('complemento_02') or '')
    if len(comp) > 100:
        raise HTTPException(422, 'Complemento do registro 02: no máximo 100 caracteres')
    seq = obj.get('sequencia') or 'continua'
    if seq not in ('pareada', 'continua'):
        raise HTTPException(422, 'Sequência inválida')
    ctrl = ctrl if 'controle_cabecalho' in obj else EXPORT_PADRAO['controle_cabecalho']
    s = {'dominio_company_code': code, 'controle_cabecalho': ctrl, 'usuario': usuario, 'complemento_02': comp,
         'sequencia': seq, 'bom': bool(obj.get('bom')), 'layout_v': 2}
    with _db() as db:
        _schema(db); company_record(db, cid)
        db.execute('INSERT OR REPLACE INTO motor_export_v109 VALUES (?,?,?)', (cid, json.dumps(s), _now()))
    return {'saved': True, 'export': s}


@router.post('/company/{company_id}/motor/banks/{bank_id}')
async def update_bank(company_id: str, bank_id: str, req: Request):
    """Corrige o cadastro de uma conta bancária. Obrigatórios: nome do banco e conta no
    plano (código reduzido analítico). COMPE, agência e número são opcionais: sem número,
    ele é vinculado a partir do primeiro extrato, com confirmação na prévia."""
    _local(req); cid = only(company_id); ensure_plan(cid)
    o = await req.json()
    name = re.sub(r'\s+', ' ', str(o.get('name') or '')).strip()
    compe = re.sub(r'\D', '', str(o.get('compe') or ''))
    branch = str(o.get('branch') or '').strip()
    number = str(o.get('account_number') or '').strip()
    if not 3 <= len(name) <= 110:
        raise HTTPException(422, 'Informe o nome do banco (obrigatório)')
    if compe and not re.fullmatch(r'\d{3}', compe):
        raise HTTPException(422, 'COMPE deve ter 3 dígitos (ou fique em branco)')
    if branch and not re.fullmatch(r'[\dXx.-]{1,20}', branch):
        raise HTTPException(422, 'Agência inválida (ou deixe em branco)')
    if number and not re.fullmatch(r'[\dXx.-]{1,35}', number):
        raise HTTPException(422, 'Número da conta inválido (ou deixe em branco)')
    import sqlite3
    with _db() as db:
        _schema(db); company_record(db, cid); plan = _plan(db, cid)
        code = _check_account(plan, o.get('dominio_code'), 'Conta no plano (código reduzido)')
        if not db.execute('SELECT 1 FROM bank_accounts WHERE company_id=? AND id=?', (cid, bank_id)).fetchone():
            raise HTTPException(404, 'Conta bancária não encontrada nesta empresa')
        try:
            db.execute('UPDATE bank_accounts SET name=?,compe=?,branch=?,account_number=?,dominio_code=? WHERE company_id=? AND id=?',
                       (name, compe, branch, number, code, cid, bank_id))
        except sqlite3.IntegrityError:
            raise HTTPException(409, 'Já existe outra conta bancária com estes dados nesta empresa')
    return {'saved': True}


@router.delete('/company/{company_id}/motor/banks/{bank_id}')
def delete_bank(company_id: str, bank_id: str, req: Request):
    """Remove uma conta cadastrada por engano — só se nenhum arquivo estiver vinculado a ela."""
    _local(req); cid = only(company_id)
    with _db() as db:
        _schema(db)
        usos = sum(1 for (m,) in db.execute('SELECT metadata_json FROM uploads WHERE company_id=?', (cid,)) if json.loads(m).get('bank_id') == bank_id)
        usos += sum(1 for (m,) in db.execute('SELECT metadata_json FROM v08_sources WHERE company_id=?', (cid,)) if json.loads(m).get('bank_id') == bank_id)
        if usos:
            raise HTTPException(409, f'Esta conta já tem {plur(usos, "arquivo importado", "arquivos importados")}; corrija os dados em vez de excluir')
        n = db.execute('DELETE FROM bank_accounts WHERE company_id=? AND id=?', (cid, bank_id)).rowcount
    if not n:
        raise HTTPException(404, 'Conta bancária não encontrada nesta empresa')
    return {'deleted': True}


# ------------------------------------------------------------------ notas Domínio

_FISCAL_CACHE = {}
_PARTES_CACHE = {}       # v3.0.125: índice de participantes (Partes) por assinatura das notas — montar era ~70% do cálculo


def _indices_partes(sig_fiscal, clientes, fornecedores, n_cli, n_for):
    """Partes(clientes), Partes(fornecedores) reaproveitados enquanto as notas não mudam.
    A assinatura junta os relatórios do sistema contábil (id + data de importação, por estabelecimento) e o conteúdo das notas que
    vêm do SPED/provisões (filtradas pelo período, por isso entram inteiras na assinatura). Partes é só leitura."""
    from classifier_v109 import Partes
    extra = json.dumps([clientes[n_cli:], fornecedores[n_for:]], sort_keys=True, default=str, ensure_ascii=False)
    key = (sig_fiscal, n_cli, n_for, len(clientes), len(fornecedores), hashlib.sha256(extra.encode()).hexdigest())
    hit = _PARTES_CACHE.get(key)
    if hit is not None:
        return hit
    par = (Partes(clientes), Partes(fornecedores))
    if len(_PARTES_CACHE) >= 6:
        _PARTES_CACHE.pop(next(iter(_PARTES_CACHE)))
    _PARTES_CACHE[key] = par
    return par


def _parse_fiscal_cache(raw):
    """Prévia e salvamento usam a mesma leitura (mesmo conteúdo => mesmo resultado)."""
    import copy, time
    from fiscal_dominio import parse_fiscal_dominio
    key = hashlib.sha256(raw).hexdigest()
    hit = _FISCAL_CACHE.get(key)
    if hit and time.monotonic() - hit[0] < 1200:
        return copy.deepcopy(hit[1])
    import omie_titulos_v3119 as _OMIE                    # v3.0.119: Contas a Pagar/Receber do Omie (Excel)
    if raw.startswith(b'PK\x03\x04'):
        if not _OMIE.eh_omie(raw):
            raise ValueError('Planilha não reconhecida: aqui entram o PDF de Acompanhamento do sistema contábil ou o Contas a Pagar/Receber do Omie em Excel')
        parsed = _OMIE.ler(raw)
    else:
        parsed = parse_fiscal_dominio(raw)
    if len(_FISCAL_CACHE) >= 4:
        _FISCAL_CACHE.pop(next(iter(_FISCAL_CACHE)))
    _FISCAL_CACHE[key] = (time.monotonic(), copy.deepcopy(parsed))
    return parsed


# v3.0.163: arquivo certo no lugar errado (ex.: Plano de Contas enviado em "Notas da Domínio") não é layout novo:
# diz o que o arquivo é e onde ele entra, em vez de abrir pedido de adaptação.
_ONDE = {
    'plan': ('o Plano de Contas', 'no Painel da empresa › Base da empresa › Plano de contas'),
    'balancete': ('um Balancete', 'em Demonstrativos (ou no Radar 360)'),
    'movement': ('o Comparativo de Movimento', 'no Radar 360'),
    'razao': ('o Razão', 'no Conciliador de Razão'),
    'bank': ('um extrato bancário', 'na Conciliação, no passo do extrato'),
    'finance': ('um relatório financeiro', 'na Conciliação, no passo do financeiro'),
    'payroll': ('os líquidos da folha', 'na Conciliação › Documentos adicionais'),
    'folha_cc': ('a folha por centro de custo', 'na Controladoria › Fontes'),
    'sped': ('um SPED', 'em Provisões › SPED'),
    'lanc_anteriores': ('lançamentos do sistema contábil de período anterior', 'na Conciliação › Lançamentos anteriores'),
    'diario_titulos': ('o Diário de Títulos', 'na Conciliação › Documentos adicionais'),
}


def _outro_relatorio(raw, filename):
    try:
        from hub_imports import identify_document
        k = (identify_document(raw, filename or 'arquivo.pdf') or {}).get('kind')
    except Exception:
        return ''
    if k not in _ONDE:
        return ''
    o_que, onde = _ONDE[k]
    return (f'Este arquivo é {o_que}, outro relatório: aqui entra o Acompanhamento de Entradas, Saídas ou Serviços do sistema contábil. '
            f'Ele entra {onde}. Nada foi gravado.')


async def _read_fiscal(req, cid):
    form = await req.form(max_files=1, max_fields=4)
    try:
        f = form.get('file')
        if not f:
            raise HTTPException(422, 'Selecione o PDF de Acompanhamento de Entradas, Saídas ou Serviços do sistema contábil')
        raw = await f.read(FISCAL_MAX_BYTES + 1)
        if len(raw) > FISCAL_MAX_BYTES:
            raise HTTPException(413, 'Arquivo excede 150 MB. Exporte o relatório em partes (por trimestre, por exemplo).')
        try:
            # fora do laço principal: um relatório do ano leva minutos e não pode travar as outras telas
            from starlette.concurrency import run_in_threadpool
            parsed = await run_in_threadpool(_parse_fiscal_cache, raw)
        except ValueError as e:
            raise HTTPException(422, _outro_relatorio(raw, f.filename) or str(e))
        except Exception as e:   # v3.0.62: nunca devolver erro sem explicação (a tela mostrava "Resposta inválida do servidor")
            import logging
            logging.getLogger('saldovera').exception('Falha ao ler relatório fiscal')
            raise HTTPException(422, f'Não consegui ler este relatório ({type(e).__name__}: {str(e)[:200]}). Nada foi gravado.')
        with _db() as db:
            _schema(db); cnpj, _ = company_record(db, cid)
        found = re.sub(r'\D', '', parsed['metadata'].get('cnpj', ''))
        # v3.0.119: títulos do Omie da filial/matriz (mesma raiz) também identificam quem recebe o pagamento
        omie_ok = parsed['metadata'].get('relatorio') == 'omie_titulos' and found[:8] == cnpj[:8]
        if found != cnpj and not omie_ok:
            raise HTTPException(409, f'O relatório é do CNPJ {parsed["metadata"].get("cnpj")}, não da empresa selecionada')
        parsed['metadata']['parties'] = len({n['parte_nome'] for n in parsed['notas']})
        return parsed, raw, f.filename, str(form.get('confirmed_hash') or '')
    finally:
        await form.close()


@router.post('/company/{company_id}/motor/fiscal/inspect')
async def fiscal_inspect(company_id: str, req: Request):
    _local(req); cid = only(company_id); ensure_plan(cid)
    parsed, raw, filename, _ = await _read_fiscal(req, cid)
    m = parsed['metadata']
    return {'preview': True, 'tipo': parsed['tipo'], 'sha256': hashlib.sha256(raw).hexdigest(), 'metadata': m,
            'sample': [{k: n[k] for k in ('data', 'numero', 'parte_nome', 'valor', 'cfop')} for n in parsed['notas'][:8]]}


@router.post('/company/{company_id}/motor/fiscal/save')
async def fiscal_save(company_id: str, req: Request):
    _local(req); cid = only(company_id); ensure_plan(cid)
    parsed, raw, filename, confirmed = await _read_fiscal(req, cid)
    def _corpo():  # v1.9.10: trabalho pesado fora do laço do servidor
        digest = hashlib.sha256(raw).hexdigest()
        if confirmed != digest:
            raise HTTPException(409, 'Leia e confira a prévia do relatório antes de salvar')
        keep = ('data', 'numero', 'serie', 'parte_nome', 'parte_codigo', 'parte_documento', 'valor', 'valor_liquido', 'cfop', 'zerada',
                'vencimento', 'parcela', 'origem')   # v3.0.119: títulos do Omie
        notes = [{k: n.get(k) for k in keep if n.get(k) is not None} for n in parsed['notas']]
        with _db() as db:
            _schema(db)
            old = db.execute('SELECT id FROM motor_fiscal_v109 WHERE company_id=? AND tipo=? AND sha256=?', (cid, parsed['tipo'], digest)).fetchone()
            if old:
                return {'saved': True, 'duplicate': True, 'id': old[0], 'tipo': parsed['tipo']}
            fid = secrets.token_urlsafe(12)
            db.execute('INSERT INTO motor_fiscal_v109 VALUES (?,?,?,?,?,?,?,?)',
                       (fid, cid, parsed['tipo'], digest, filename[:170], json.dumps(parsed['metadata'], ensure_ascii=False),
                        json.dumps(notes, ensure_ascii=False, default=str), _now()))
        return {'saved': True, 'duplicate': False, 'id': fid, 'tipo': parsed['tipo'], 'count': len(notes)}
    from starlette.concurrency import run_in_threadpool
    return await run_in_threadpool(_corpo)


def _pdfs_do_lote(raw, filename):
    """v3.0.118: um .zip com vários Acompanhamentos (matriz e filiais) ou um PDF só."""
    import io, zipfile
    if raw[:4] == b'PK\x03\x04':
        out = []
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            for i in z.infolist():
                nome = i.filename.replace('\\', '/')
                if i.is_dir() or '__MACOSX' in nome or not nome.lower().endswith('.pdf'):
                    continue
                if i.file_size > FISCAL_MAX_BYTES:
                    raise HTTPException(413, f'"{nome}" excede 150 MB')
                legivel = re.sub(r'#U([0-9a-fA-F]{4})', lambda m: chr(int(m.group(1), 16)), nome.rsplit('/', 1)[-1])
                out.append((legivel, z.read(i)))
        if not out:
            raise HTTPException(422, 'O .zip não tem nenhum PDF')
        if len(out) > 40:
            raise HTTPException(422, 'Mande no máximo 40 relatórios por vez')
        return out
    if raw[:5] == b'%PDF-':
        return [(filename or 'relatorio.pdf', raw)]
    raise HTTPException(422, 'Envie o .zip com os relatórios de Acompanhamento de Entradas/Saídas do sistema contábil (ou um PDF)')


def _lote_ler(cid, raw, filename):
    from fiscal_dominio import parse_fiscal_dominio
    with _db() as db:
        _schema(db)
        cnpj, nome_emp = company_record(db, cid)
        cadastradas = {re.sub(r'\D', '', c or ''): (o, n) for o, c, n in db.execute('SELECT company_id,cnpj,name FROM companies')}
    itens = []
    for nome, pdf in _pdfs_do_lote(raw, filename):
        it = {'arquivo': nome, 'sha256': hashlib.sha256(pdf).hexdigest()}
        try:
            parsed = parse_fiscal_dominio(pdf)
        except ValueError as e:
            it.update(ok=False, erro=_outro_relatorio(pdf, nome) or str(e)); itens.append(it); continue
        except Exception as e:
            it.update(ok=False, erro=f'Não consegui ler ({type(e).__name__})'); itens.append(it); continue
        m = parsed['metadata']; doc = re.sub(r'\D', '', m.get('cnpj', ''))
        if doc[:8] != cnpj[:8]:
            it.update(ok=False, erro=f'O relatório é do CNPJ {m.get("cnpj")}, de outra empresa (raiz diferente)'); itens.append(it); continue
        dest = cadastradas.get(doc)
        destino, destino_nome = (dest if dest else (cid, nome_emp))
        estab = 'Matriz' if doc[8:12] == '0001' else f'Filial {doc[8:12]}'
        it.update(ok=True, tipo=parsed['tipo'], relatorio=m.get('relatorio') or 'mercadorias', cnpj=m.get('cnpj'), estabelecimento=estab,
                  start=m.get('start'), end=m.get('end'), count=m.get('count'), total_geral=m.get('total_geral'),
                  parties=len({n['parte_nome'] for n in parsed['notas']}), blocos=m.get('blocos_conferidos'),
                  destino=destino, destino_nome=destino_nome,
                  destino_obs=('' if dest else ('' if doc == cnpj else 'filial não cadastrada no Saldovera: as notas ficam nesta empresa, marcadas com o CNPJ da filial')))
        it['_parsed'] = parsed
        itens.append(it)
    return itens


async def _lote_form(req):
    form = await req.form(max_files=1, max_fields=4)
    try:
        f = form.get('file')
        if not f:
            raise HTTPException(422, 'Selecione o .zip com os relatórios')
        raw = await f.read(FISCAL_MAX_BYTES + 1)
        if len(raw) > FISCAL_MAX_BYTES:
            raise HTTPException(413, 'Arquivo excede 150 MB')
        return raw, f.filename or '', str(form.get('confirmed_hash') or '')
    finally:
        await form.close()


@router.post('/company/{company_id}/motor/fiscal/lote/inspect')
async def fiscal_lote_inspect(company_id: str, req: Request):
    """v3.0.118: prévia de um .zip de Acompanhamentos (matriz e filiais). Nada é gravado."""
    _local(req); cid = only(company_id); ensure_plan(cid)
    raw, filename, _ = await _lote_form(req)
    from starlette.concurrency import run_in_threadpool
    itens = await run_in_threadpool(_lote_ler, cid, raw, filename)
    return {'preview': True, 'sha256': hashlib.sha256(raw).hexdigest(),
            'itens': [{k: v for k, v in i.items() if not k.startswith('_')} for i in itens]}


@router.post('/company/{company_id}/motor/fiscal/lote/save')
async def fiscal_lote_save(company_id: str, req: Request):
    _local(req); cid = only(company_id); ensure_plan(cid)
    raw, filename, confirmed = await _lote_form(req)
    if confirmed != hashlib.sha256(raw).hexdigest():
        raise HTTPException(409, 'Leia e confira a prévia do .zip antes de salvar')
    from starlette.concurrency import run_in_threadpool
    itens = await run_in_threadpool(_lote_ler, cid, raw, filename)
    keep = ('data', 'numero', 'serie', 'parte_nome', 'parte_codigo', 'parte_documento', 'valor', 'valor_liquido', 'cfop', 'zerada')
    out = []
    with _db() as db:
        _schema(db)
        for it in itens:
            if not it.get('ok'):
                out.append({'arquivo': it['arquivo'], 'salvo': False, 'erro': it.get('erro')}); continue
            parsed, dest = it['_parsed'], it['destino']
            meta = dict(parsed['metadata'], parties=it['parties'], lote=filename[:120])
            old = db.execute('SELECT id FROM motor_fiscal_v109 WHERE company_id=? AND tipo=? AND sha256=?', (dest, parsed['tipo'], it['sha256'])).fetchone()
            if old:
                out.append({'arquivo': it['arquivo'], 'salvo': True, 'duplicado': True, 'destino_nome': it['destino_nome']}); continue
            db.execute('INSERT INTO motor_fiscal_v109 VALUES (?,?,?,?,?,?,?,?)',
                       (secrets.token_urlsafe(12), dest, parsed['tipo'], it['sha256'], it['arquivo'][:170], json.dumps(meta, ensure_ascii=False),
                        json.dumps([{k: n.get(k) for k in keep} for n in parsed['notas']], ensure_ascii=False, default=str), _now()))
            out.append({'arquivo': it['arquivo'], 'salvo': True, 'duplicado': False, 'destino_nome': it['destino_nome'], 'count': it['count']})
    return {'saved': True, 'itens': out}


@router.delete('/company/{company_id}/motor/fiscal/{report_id}')
def fiscal_delete(company_id: str, report_id: str, req: Request):
    _local(req); cid = only(company_id)
    with _db() as db:
        _schema(db)
        n = db.execute('DELETE FROM motor_fiscal_v109 WHERE company_id=? AND id=?', (cid, report_id)).rowcount
    if not n:
        raise HTTPException(404, 'Relatório não encontrado nesta empresa')
    return {'deleted': True}


# ------------------------------------------------------------------ lançamentos

# v3.0.72.1: só o financeiro do MV identifica um lote (SISPAG com a referência de cada linha) e permite desmembrar a saída do
# banco. Contas a pagar (Tortarelli e outros) e planilhas de movimentação: cruzamento 1 para 1 com o extrato; o que não tiver
# par fica com o movimento do banco, como antes. O valor do lançamento é sempre o do banco.
FONTES_COM_LOTE = ('MV_EXTRATO_BANCARIO',)


def _pessoa_fin(f):
    return re.sub(r'\s+', ' ', str(f.get('pessoa') or f.get('favorecido') or f.get('fornecedor') or f.get('descricao') or '')).strip().upper()


def _links(r, fraw=None, lotes=True):
    """Movimento do banco → linhas do financeiro que o explicam.
    lotes=False: um movimento do banco só herda várias linhas do financeiro se forem todas do MESMO favorecido (dois títulos
    pagos juntos); grupo de pessoas diferentes não vincula. N:M no mesmo dia (vários do banco × vários do financeiro) nunca
    vincula: cada movimento do banco herdaria pessoas e valores que não são dele."""
    links = defaultdict(list)
    for x in r.get('strong', []) + r.get('review', []):
        # par rejeitado pelo operador no confronto não pode orientar a contrapartida
        if (x.get('decision') or {}).get('status') == 'REJEITADO':
            continue
        links[x['bank_row']].append(x['finance_row'])
    for g in r.get('groups', []):
        fs = list(g.get('finance_rows', []))
        if not lotes and fraw is not None and len({_pessoa_fin(fraw[j]) for j in fs if 0 <= j < len(fraw)}) > 1:
            continue
        links[g['bank_row']] += fs
    for x in r.get('residual', []):
        if x.get('tipo') == 'LOTE_DO_DIA':      # dezenas de pessoas num débito: não vira "pessoa" do movimento
            continue
        if x.get('vincula') is False:          # v3.0.32: sinal invertido / digitação são só aviso
            continue
        if len(x['bank_rows']) == 1:
            fs = list(x['finance_rows'])
            if not lotes and fraw is not None and len({_pessoa_fin(fraw[j]) for j in fs if 0 <= j < len(fraw)}) > 1:
                continue
            links[x['bank_rows'][0]] += fs
        # v3.0.72.1: N:M no mesmo dia não vincula (antes cada movimento do banco herdava todas as pessoas do grupo)
    return links


def _shift(iso, dias):
    from datetime import date, timedelta
    try:
        return (date.fromisoformat(iso[:10]) + timedelta(days=dias)).isoformat()
    except Exception:
        return iso


def _travar_lotes(sugs):
    # v3.0.72.2: trava do lote — partes do financeiro só aparecem no movimento se somarem exatamente o valor do banco e se
    #   nenhuma linha do financeiro estiver em mais de um movimento (APLIC AUT e ENVIO TEV não dividem o mesmo BIGRAF)
    _uso = defaultdict(int)
    for s in sugs:
        for p in s.get('lote_fin') or []:
            _uso[p.get('linha')] += 1
    for s in sugs:
        lf = s.get('lote_fin') or []
        if not lf:
            continue
        try:
            ok = sum((abs(Decimal(str(p['valor']))) for p in lf), Decimal(0)) == abs(Decimal(str(s['amount'])))
        except Exception:
            ok = False
        if not ok or any(_uso[p.get('linha')] > 1 for p in lf):
            s.update(contra='', layer='PENDENTE', confidence='', status='PENDENTE', partes=[], lines=[], lote_fin=None,
                     finance_rows=[], reason='As linhas do financeiro perto deste movimento não fecham com o valor do banco (ou já explicam outro '
                                             'movimento): não são o mesmo pagamento. Classifique pelo extrato.')


def memoria(db, cid, excluir=''):
    """v1.9 — aprendizado com o que o operador já aprovou em OUTROS extratos da empresa.
    Só entra a chave (sentido + histórico sem números) que sempre recebeu a MESMA conta; se a
    mesma chave foi aprovada com contas diferentes, a memória fica calada (ambíguo = humano decide)."""
    from classifier_v109 import chave_memoria, chave_pessoa, cents
    contas = defaultdict(lambda: defaultdict(int)); ultima = {}
    linhas = {}
    for bid, row, lines_json, quando in db.execute(
            "SELECT bank_upload_id,bank_row,lines_json,reviewed_at FROM motor_decisions_v109 WHERE company_id=? AND status='APROVADO' AND bank_upload_id<>?",
            (cid, excluir)):
        if bid not in linhas:
            r = db.execute('SELECT rows_json FROM extractions WHERE company_id=? AND upload_id=?', (cid, bid)).fetchone()
            linhas[bid] = json.loads(r[0]) if r else []
            try:      # v3.0.129: a pessoa do OFX sem nome vem do PDF gêmeo também no aprendizado
                from extrato_gemeo_v3128 import completar as _gm
                _um = db.execute('SELECT metadata_json FROM uploads WHERE company_id=? AND id=?', (cid, bid)).fetchone()
                _gm(db, cid, bid, json.loads(_um[0]) if _um else {}, linhas[bid])
            except Exception:
                pass
        mov = linhas[bid][row] if 0 <= row < len(linhas[bid]) else None
        lines = json.loads(lines_json or '[]')
        if not mov or len(lines) != 1:
            continue
        try:
            positivo = cents(mov['valor']) > 0
        except Exception:
            continue
        conta = str(lines[0].get('credit') if positivo else lines[0].get('debit') or '')
        if not conta:
            continue
        d = str(mov.get('data', ''))[:10]
        for k in {chave_memoria(mov.get('descricao', ''), positivo), chave_pessoa(mov, positivo)} - {''}:
            contas[k][conta] += 1
            if d > ultima.get(k, ''):
                ultima[k] = d
    out = {}
    for k, por_conta in contas.items():
        if len(por_conta) == 1:
            conta, vezes = next(iter(por_conta.items()))
            d = ultima.get(k, '')
            out[k] = {'conta': conta, 'vezes': vezes, 'ultima': f'{d[8:10]}/{d[5:7]}/{d[:4]}' if len(d) == 10 else ''}
    return out


def _compute(db, cid, bank_upload_id, finance_source_id):
    from hub_review_v107 import _result
    from classifier_v109 import classificar, Partes, cents, resumo
    _schema(db)
    cnpj, name = company_record(db, cid)
    # v1.9.2 — modo só financeiro: o "extrato" é o próprio financeiro, linha a linha (sem confronto com banco)
    from financeiro_unico_v19 import eh_virtual
    pre = db.execute('SELECT metadata_json FROM uploads WHERE company_id=? AND id=?', (cid, bank_upload_id)).fetchone() if bank_upload_id else None
    virtual = bool(pre) and eh_virtual(json.loads(pre[0] or '{}'))
    if virtual:
        bid, fid = bank_upload_id, json.loads(pre[0])['finance_source_id']
        r = {'strong': [], 'review': [], 'groups': [], 'residual': []}
    else:
        r = _result(db, cid, bank_upload_id, finance_source_id, detalhar=False)
        if not r.get('ready'):
            raise HTTPException(409, r.get('reason') or 'Selecione o extrato e o financeiro da mesma conta')
        bid, fid = r['bank_upload_id'], r['finance_source_id']
    up = db.execute('SELECT metadata_json FROM uploads WHERE company_id=? AND id=?', (cid, bid)).fetchone()
    bmeta = json.loads(up[0])
    bank = db.execute('SELECT dominio_code,name,account_number FROM bank_accounts WHERE company_id=? AND id=?', (cid, bmeta.get('bank_id'))).fetchone()
    if not bank or not bank[0]:
        raise HTTPException(409, 'A conta bancária do extrato não tem código reduzido do sistema contábil cadastrado')
    braw = json.loads(db.execute('SELECT rows_json FROM extractions WHERE company_id=? AND upload_id=?', (cid, bid)).fetchone()[0])
    # v3.0.128: OFX sem o remetente + PDF do mesmo extrato: o nome/CNPJ vem do movimento gêmeo (só em memória)
    try:
        from extrato_gemeo_v3128 import completar as _gemeo
        _n_gemeo = _gemeo(db, cid, bid, bmeta, braw)
    except Exception:
        _n_gemeo = 0
    _fr = db.execute('SELECT rows_json,metadata_json FROM v08_sources WHERE company_id=? AND id=?', (cid, fid)).fetchone()
    fraw = json.loads(_fr[0])
    _fonte_fin = str((json.loads(_fr[1] or '{}') or {}).get('source') or '')
    _com_lote = _fonte_fin in FONTES_COM_LOTE
    # v3.0.64: financeiro do MV: favorecido e operação saem do histórico ("REF. A COMPRA/SERV. DE ...")
    try:
        from mv_extrato_v301 import completar_mv
        completar_mv(fraw)
    except Exception:
        pass
    # v3.0.39: Diário de Títulos importado complementa o histórico (Observação/competência) pelo Nº do título
    try:
        from diario_titulos_v339 import indice, complementar
        _diario_n = complementar(fraw, indice(db, cid))
    except Exception:
        _diario_n = 0
    ajinfo = {}
    if virtual:
        # v3.0.52: históricos refeitos a cada vez (Observação primeiro, sem o nome da própria empresa); vale também para
        #   modos só financeiro criados antes desta versão
        try:
            from financeiro_unico_v19 import texto_da_linha
            from hub_setup import company_record as _cr
            _emp = _cr(db, cid)[1]
            for _i, _b in enumerate(braw):
                if str(_b.get('referencia', '')).startswith('financeiro:') and _i < len(fraw):
                    _b['descricao'] = texto_da_linha(fraw[_i], _emp) or _b.get('descricao', '')
        except Exception:
            pass
        # v1.9.5: com o extrato importado para conferir, o arquivo da Domínio fecha com o banco
        from financeiro_unico_v19 import movimentos_do_virtual
        braw, ajinfo = movimentos_do_virtual(db, cid, bmeta, braw, fraw)
    params, parties, rules, _ = _load_config(db, cid)
    clientes, fornecedores = [], []
    # v3.0.118: notas da Domínio da própria empresa e dos outros estabelecimentos com a mesma raiz de CNPJ (a matriz paga
    #   notas da filial e vice-versa); só identificam o participante e a nota — não lançam nada
    _raiz = re.sub(r'\D', '', cnpj or '')[:8]
    _ests = [cid] + ([o for (o, oc) in db.execute('SELECT company_id,cnpj FROM companies WHERE company_id<>?', (cid,))
                      if re.sub(r'\D', '', oc or '')[:8] == _raiz] if len(_raiz) == 8 else [])
    _sig_fiscal = []
    for _e in _ests:
        for _fid, _fimp, tipo, blob, fmeta in db.execute('SELECT id,imported_at,tipo,notes_json,metadata_json FROM motor_fiscal_v109 WHERE company_id=?', (_e,)):
            _sig_fiscal.append((_e, _fid, _fimp))
            _est = (json.loads(fmeta or '{}').get('cnpj') or '')
            _ns = json.loads(blob)
            _orig = 'Domínio' + (f' {_est}' if _est and re.sub(r'\D', '', _est) != re.sub(r'\D', '', cnpj or '') else '')
            for _n in _ns:                          # v3.0.125: origem calculada uma vez por relatório, não por nota
                _n.setdefault('origem', _orig)
            (clientes if tipo == 'saidas' else fornecedores).extend(_ns)
    _n_cli_dom, _n_for_dom = len(clientes), len(fornecedores)
    # v3.0.36: SPED importado nas Provisões também identifica clientes e fornecedores (dispensa o relatório de notas)
    try:
        from sped_provisao_v327 import partes_do_sped
        _sc, _sf, _sped_arqs = partes_do_sped(db, cid, bmeta.get('start'), bmeta.get('end'))
        clientes.extend(_sc); fornecedores.extend(_sf)
    except Exception:
        _sc, _sf, _sped_arqs = [], [], 0
    # v3.0.168: notas EMITIDAS baixadas do SIEG identificam o cliente de um recebimento (como o Acompanhamento de Saídas)
    try:
        import notas_emitidas_v3168 as NE
        clientes.extend(NE.partes_motor(db, cid, bmeta.get('start'), bmeta.get('end')))
    except Exception:
        pass
    # v3.0.64: notas provisionadas no Saldovera (XML e relatório de entradas do MV) também identificam fornecedores
    try:
        import fornecedores_pagos_v364 as FP
        _provs = FP.provisoes(db, cid)
        _pf = FP.partes_motor(_provs, bmeta.get('start'), bmeta.get('end'))
        fornecedores.extend(_pf)
    except Exception:
        _provs, _pf = [], []
    # movimentos das OUTRAS contas da mesma empresa (transferência própria confirmada pelos dois lados)
    outros = []
    for uid, meta, rows in db.execute('''SELECT u.id,u.metadata_json,e.rows_json FROM uploads u JOIN extractions e
            ON e.upload_id=u.id AND e.company_id=u.company_id WHERE u.company_id=? AND u.kind='bank' AND u.id<>?''', (cid, bid)):
        if json.loads(meta).get('bank_id') == bmeta.get('bank_id'):
            continue
        for x in json.loads(rows):
            try:
                outros.append((str(x.get('data', ''))[:10], cents(x['valor'])))
            except Exception:
                continue
    # v1.9.5: movimentos das contas das filiais (outras empresas cadastradas com a mesma raiz de CNPJ).
    #   Lê só data e valor, para achar a outra ponta de uma transferência matriz ↔ filial.
    filiais = []
    raiz = re.sub(r'\D', '', cnpj or '')[:8]
    if len(raiz) == 8:
        for ocid, ocnpj, onome in db.execute('SELECT company_id,cnpj,name FROM companies WHERE company_id<>?', (cid,)).fetchall():
            if re.sub(r'\D', '', ocnpj or '')[:8] != raiz or re.sub(r'\D', '', ocnpj or '') == re.sub(r'\D', '', cnpj or ''):
                continue
            for (orows,) in db.execute('''SELECT e.rows_json FROM uploads u JOIN extractions e ON e.upload_id=u.id AND e.company_id=u.company_id
                    WHERE u.company_id=? AND u.kind='bank' ''', (ocid,)):
                for x in json.loads(orows):
                    try:
                        filiais.append((str(x.get('data', ''))[:10], cents(x['valor']), ocnpj, onome))
                    except Exception:
                        continue
    vinculos = {i: [i] for i in range(min(len(braw), len(fraw)))} if virtual else _links(r, fraw, _com_lote)
    _px_cli, _px_for = _indices_partes(tuple(_sig_fiscal), clientes, fornecedores, _n_cli_dom, _n_for_dom)
    sugs = classificar(braw, bank[0], vinculos, fraw, params, parties, _px_cli, _px_for,
                       rules, outros, {'name': name, 'cnpj': cnpj}, memoria(db, cid, bid), filiais=filiais)
    # v3.0.66: saída do banco que junta várias linhas do financeiro (SISPAG DIVERSOS): cada linha é classificada
    #   sozinha (fornecedor pelas notas/provisões, regra, memória) e o movimento vira um lançamento por linha
    try:
        _lotes = sorted({j for s in sugs if len(s.get('finance_rows') or []) > 1 for j in s['finance_rows'] if 0 <= j < len(fraw)})
        if _lotes and not virtual and _com_lote:
            _fl = [fraw[j] for j in _lotes]
            _sub = classificar(_fl, bank[0], {k: [k] for k in range(len(_fl))}, _fl, params, parties, _px_cli,
                               _px_for, rules, [], {'name': name, 'cnpj': cnpj}, memoria(db, cid, bid), filiais=[])
            import fornecedores_pagos_v364 as FP
            _cruz = None
            if _provs and any(f.get('operacao') for f in fraw):
                _pags, _ = FP.pagamentos(fraw)
                _ini = str(bmeta.get('start') or min((str(f.get('data', ''))[:10] for f in fraw), default=''))[:10]
                _fim = str(bmeta.get('end') or max((str(f.get('data', ''))[:10] for f in fraw), default=''))[:10]
                _cruz = FP.cruzar(_provs, _pags, _ini, _fim)
            FP.desmembrar_lotes(sugs, fraw, {j: _sub[k] for k, j in enumerate(_lotes)}, _cruz, bank[0])
    except Exception:
        import logging; logging.getLogger('saldovera').exception('Desmembrar lotes do financeiro')
    _travar_lotes(sugs)
    # v3.0.122: lançamentos anteriores da Domínio (período que vai ser refeito) dão a natureza; o extrato manda no valor
    _anteriores = 0
    try:
        import lanc_anteriores_v3122 as _LA
        _lt = _LA.lotes_da_empresa(db, cid)
        if _lt:
            _ini = str(bmeta.get('start') or '')[:10]; _fim = str(bmeta.get('end') or '')[:10]
            _lt = [x for x in _lt if (not _ini or x['data'] >= _shift(_ini, -5)) and (not _fim or x['data'] <= _shift(_fim, 5))]
            _bancos = [c for (c,) in db.execute('SELECT dominio_code FROM bank_accounts WHERE company_id=?', (cid,)) if c]
            _anteriores = _LA.aplicar(sugs, bank[0], _lt, _bancos, params.get('transit_account') or '')
    except Exception:
        import logging; logging.getLogger('saldovera').exception('Lançamentos anteriores')
    # v3.0.72.1: trava final — nenhuma sugestão sai com lançamento que não some exatamente o valor do banco
    for s in sugs:
        ls = s.get('lines') or []
        if not ls:
            continue
        try:
            alvo = abs(Decimal(str(s['amount'])))
            deb = sum((Decimal(str(l['value'])) for l in ls), Decimal(0))
        except Exception:
            alvo, deb = None, None
        if alvo is None or deb != alvo:
            s.update(contra='', layer='PENDENTE', confidence='', status='PENDENTE', partes=[], lines=[], lote_fin=None,
                     reason='A sugestão não fechava com o valor do banco e foi descartada; classifique o movimento pelo extrato.')
    # v1.9.3 — movimento que é um lote do dia (SISPAG etc.): explica em vez de "sem par no financeiro"
    # v3.0.32 — o porquê da sugestão do confronto aparece no movimento (data próxima, tarifa, sinal, digitação…)
    ROT = {'DATA_PROXIMA': 'Data próxima no financeiro', 'NOME_NO_HISTORICO': 'Nome no histórico', 'DIFERENCA_TARIFA': 'Possível tarifa/desconto',
           'SINAL_INVERTIDO': 'Sinal invertido no financeiro', 'DIGITACAO': 'Possível erro de digitação'}
    for x in r.get('residual', []):
        if x.get('tipo') in ROT:
            for s in sugs:
                if s['bank_row'] in x['bank_rows']:
                    s['confronto'] = {'tipo': x['tipo'], 'rotulo': ROT[x['tipo']], 'texto': x.get('note', '')}
    for x in r.get('residual', []):
        if x.get('tipo') != 'LOTE_DO_DIA':
            continue
        for s in sugs:
            if s['bank_row'] in x['bank_rows'] and s['layer'] == 'PENDENTE':
                s['reason'] = (f'Faz parte do lote de {_br(x["date"])}: {plur(len(x["bank_rows"]), "movimento", "movimentos")} do banco = {plur(len(x["finance_rows"]), "lançamento", "lançamentos")} '
                               'do financeiro, mesmo total. Para lançar fornecedor por fornecedor, use o modo só financeiro.')
                s['lote'] = {'data': x['date'], 'financeiro': len(x['finance_rows'])}
    dec = {row[0]: {'status': row[1], 'lines': json.loads(row[2]), 'rationale': row[3], 'reviewed_at': row[4]}
           for row in db.execute('SELECT bank_row,status,lines_json,rationale,reviewed_at FROM motor_decisions_v109 WHERE company_id=? AND bank_upload_id=?', (cid, bid))}
    plan = _plan(db, cid)
    notas = {r[0]: {'tipo': r[1], 'descricao': r[2], 'documento': r[3], 'obs': r[4], 'imported_at': r[5]} for r in db.execute(
        'SELECT bank_row,tipo,descricao,documento,obs,imported_at FROM motor_client_notes_v109 WHERE company_id=? AND bank_upload_id=?', (cid, bid))}
    for s in sugs:
        n = notas.get(s['bank_row'])
        if n:
            s['client_note'] = n
            # o que o cliente contou vira o começo do histórico (o contador ainda escolhe a conta)
            frase = ' - '.join(x for x in (n['descricao'] or n['tipo'], n['documento'] and f'DOC {n["documento"]}') if x)
            if frase:
                s['history'] = f'{frase} - {s["history"]}'[:512]
                for ln in s['lines']:
                    ln['history'] = s['history']
        d = dec.get(s['bank_row'])
        s['decision'] = d or {'status': 'PENDENTE'}
        for ln in (d['lines'] if d and d['status'] == 'APROVADO' else s['lines']):
            ln['debit_name'] = plan.get(ln['debit'], {}).get('description', '')
            ln['credit_name'] = plan.get(ln['credit'], {}).get('description', '')
        if d and d['status'] == 'APROVADO':
            s['lines'] = d['lines']
    if virtual:
        _marcar_ajustes(sugs, ajinfo)
    # v1.9.6: grupos ainda sem contrapartida recebem a conta sugerida pela IA (se o operador pediu)
    # v2.0.0: PIX/TED de ou para um sócio vira sugestão "Sócio" antes da IA (identidade pesa mais que palpite)
    from socios_v200 import aplicar_socios
    aplicar_socios(db, cid, sugs, bank[0])
    from agentes_v196 import aplicar_sugestoes_ia
    aplicar_sugestoes_ia(db, cid, sugs, bank[0])
    from folha_v199 import aplicar_folha
    aplicar_folha(db, cid, sugs, bank[0])
    from darf_v301 import aplicar_darf      # v3.0.1: guia de impostos unificada já desmembrada
    aplicar_darf(db, cid, sugs, bank[0])
    for s in sugs:
        if s.get('layer') in ('IA', 'FOLHA', 'SOCIO', 'DARF'):
            for ln in s['lines']:
                ln['debit_name'] = plan.get(ln['debit'], {}).get('description', '')
                ln['credit_name'] = plan.get(ln['credit'], {}).get('description', '')
    fechamento = _fechamento_do_arquivo(db, cid, bmeta, fid, sugs, ajinfo, bank[0]) if virtual else None
    return {'bank_upload_id': bid, 'fechamento': fechamento, 'conferido_com_extrato': bool(ajinfo) and {
                'extrato': ajinfo.get('extrato_nome'), 'ajustes_centavos': len(ajinfo.get('ajustes', {})),
                'so_no_banco': ajinfo.get('so_banco', 0), 'fora_do_banco': len(ajinfo.get('fora', ()))}, 'finance_source_id': fid, 'bank_code': bank[0], 'bank_name': f'{bank[1]} · {bank[2]}',
            'company': {'name': name, 'cnpj': cnpj}, 'items': sugs, 'summary': resumo(sugs),
            'approved': sum(1 for s in sugs if s['decision']['status'] == 'APROVADO'),
            'diario_titulos': _diario_n, 'anteriores': _anteriores, 'pessoa_pelo_outro_arquivo': _n_gemeo, 'fiscal_notes': {'clientes': len(clientes), 'fornecedores': len(fornecedores), 'das_provisoes': len(_pf), 'do_sped': {'arquivos': _sped_arqs, 'clientes': len(_sc), 'fornecedores': len(_sf)}},
            'params_ok': bool(params.get('saved')), 'params': params}, plan


def _marcar_ajustes(sugs, info):
    """Anota no lançamento o que veio do extrato (v1.9.5) e o que não pode ir para o sistema contábil."""
    aj, fora, base = info.get('ajustes', {}), info.get('fora', set()), info.get('base')
    for s in sugs:
        i = s['bank_row']
        if i in aj:
            a = aj[i]
            s['ajuste_banco'] = a
            s['reason'] = (s.get('reason') or '') + f' Valor ajustado ao extrato: financeiro {a["financeiro"]}, banco {a["banco"]}.'
        if base is not None and i >= base:
            s['origem'] = 'extrato'
            if s['layer'] == 'PENDENTE':
                s['reason'] = 'Está no extrato do banco e não no financeiro (tarifa, rendimento, IOF...). Escolha a conta para lançar.'
        if i in fora:
            s['fora_do_banco'] = True
            s['status'] = 'PENDENTE'
            s['reason'] = 'Este lançamento do financeiro não aparece no extrato do banco no período: não vai para o sistema contábil. Confira com o cliente (duplicidade, data ou ainda não compensado).'
        d = s.get('decision') or {}
        if d.get('status') == 'APROVADO':
            if i in fora:
                s['alerta'] = 'Aprovado, mas não aparece no extrato do banco. Reabra e rejeite, ou confira com o cliente.'
            elif d.get('lines') and sum((Decimal(str(l.get('value') or 0)) for l in d['lines']), Decimal(0)) != abs(Decimal(s['amount'])):
                s['alerta'] = (f'O valor mudou depois da aprovação (aprovado {sum((Decimal(str(l.get("value") or 0)) for l in d["lines"]), Decimal(0))}, banco {abs(Decimal(s["amount"]))}). '
                               'Reabra e aprove de novo.')


def _fechamento_do_arquivo(db, cid, bmeta, fid, sugs, info, codigo):
    """Prova do arquivo: saldo inicial + lançamentos = saldo do banco?"""
    from financeiro_unico_v19 import saldo_inicial, _carregar_financeiro, _num, _s
    try:
        _, _, fin_meta, fin_rows = _carregar_financeiro(db, cid, fid)
        ini, origem, _det, _av = saldo_inicial(db, cid, bmeta, fin_meta, fin_rows, codigo)
    except HTTPException:
        ini, origem = None, ''
    if origem == 'financeiro' and info.get('saldo_anterior') not in (None, ''):
        ini, origem = _num(info['saldo_anterior']), 'extrato'
    sf = (bmeta.get('saldo_final') or {}).get('valor')
    banco = _num(sf) if sf not in (None, '') else (_num(info['saldo_final']) if info.get('saldo_final') else None)
    validos = [s for s in sugs if not s.get('fora_do_banco')]
    todos = sum((Decimal(s['amount']) for s in validos), Decimal(0))
    aprov = sum((Decimal(s['amount']) for s in validos if (s.get('decision') or {}).get('status') == 'APROVADO' and not s.get('alerta')), Decimal(0))
    falta = [s for s in validos if (s.get('decision') or {}).get('status') != 'APROVADO']
    out = {'saldo_inicial': _s(ini), 'saldo_inicial_origem': origem, 'movimento_total': _s(todos), 'movimento_aprovado': _s(aprov),
           'saldo_banco': _s(banco), 'lancamentos_faltando': len(falta),
           'valor_faltando': _s(sum((Decimal(s['amount']) for s in falta), Decimal(0))),
           'fora_do_banco': sum(1 for s in sugs if s.get('fora_do_banco')), 'com_extrato': bool(info)}
    if ini is not None:
        out['saldo_com_tudo_aprovado'] = _s(ini + todos)
        out['saldo_com_aprovados'] = _s(ini + aprov)
        if banco is not None:
            out['diferenca_com_tudo_aprovado'] = _s(banco - (ini + todos))
    return out


@router.get('/company/{company_id}/motor/lancamentos')
def lancamentos(company_id: str, req: Request, bank_upload_id: str = '', finance_source_id: str = ''):
    _local(req, False); cid = only(company_id); ensure_plan(cid)
    with _db() as db:
        out, plan = _compute(db, cid, bank_upload_id, finance_source_id)
        try:      # v3.0.104: centro de custo nas contas de resultado (empresas que usam)
            import centro_custo_conc_v3104 as _CCC
            if _CCC.modo(db, cid):
                out['centro_custo'] = {'ativo': True, 'pendentes': len(_CCC.pendentes_de_cc(out['items'], plan))}
        except Exception:
            pass
    return out


@router.post('/company/{company_id}/motor/decision')
async def decision(company_id: str, req: Request):
    _local(req); cid = only(company_id); ensure_plan(cid)
    obj = await req.json()
    def _corpo():  # v1.9.10: trabalho pesado fora do laço do servidor
        action = obj.get('action')
        if action not in ('APROVAR', 'REJEITAR', 'REABRIR'):
            raise HTTPException(422, 'Ação inválida')
        items = obj.get('items')
        # v3.0.40: até 5000 por vez — cada pedido recalcula as sugestões uma vez; lotes de 500 recalculavam várias
        if not isinstance(items, list) or not 1 <= len(items) <= 5000:
            raise HTTPException(422, 'Selecione de 1 a 5000 movimentos')
        if not all(isinstance(it, dict) for it in items):
            raise HTTPException(422, 'Movimento em formato inválido')
        # Justificativa opcional (pedido do usuário): a decisão continua sendo humana e auditada.
        rationale = str(obj.get('rationale') or '').strip()[:2000] or {
            'APROVAR': 'Aprovado pelo operador', 'REJEITAR': 'Rejeitado pelo operador', 'REABRIR': 'Reaberto pelo operador'}[action]
        with _db() as db:
            out, plan = _compute(db, cid, obj.get('bank_upload_id', ''), obj.get('finance_source_id', ''))
            by_row = {s['bank_row']: s for s in out['items']}
            bid = out['bank_upload_id']; now = _now(); n = 0
            # v3.0.104: empresa com centro de custo nas contas de resultado: a aprovação pede o CC (nada é gravado sem ele)
            import centro_custo_conc_v3104 as _CCC
            _usa_cc = action == 'APROVAR' and _CCC.modo(db, cid)
            _sug_cc = _CCC.ultimo_cc_por_conta(db, cid) if _usa_cc else {}
            _faltam, _grava = [], []
            for it in items:
                row = it.get('bank_row')
                s = by_row.get(row)
                if s is None:
                    raise HTTPException(404, f'Movimento {row} não pertence a este extrato')
                if action == 'APROVAR' and s.get('fora_do_banco'):
                    raise HTTPException(409, f'O lançamento de {_br(s["date"])} ({s["amount"]}) não aparece no extrato do banco: '
                                             'não pode ir para o sistema contábil. Rejeite-o ou confira com o cliente.')
                if action == 'APROVAR':
                    c = Decimal(s['amount'])
                    hist = re.sub(r'[|\r\n]', ' ', str(it.get('history') or s['history']))[:512]
                    partes = it.get('partes')
                    if partes is None and s.get('partes') and (not it.get('contra') or it.get('contra') == s.get('contra')):
                        partes = s['partes']          # v3.0.1: sugestão já desmembrada (DARF)
                    if partes:
                        lines = _desmembrar(plan, s, c, partes, out['bank_code'], hist)
                    else:
                        contra = str(it.get('contra') or s['contra'] or '').strip()
                        contra = _check_account(plan, contra, f'Contrapartida do movimento de {s["date"]}')
                        deb, cred = (out['bank_code'], contra) if c > 0 else (contra, out['bank_code'])
                        lines = [{'debit': deb, 'credit': cred, 'value': str(abs(c)), 'history': hist}]
                    if _usa_cc:
                        if partes:
                            for k, p in enumerate(partes):
                                if isinstance(p, dict) and p.get('cc') and k < len(lines):
                                    _CCC.aplicar([lines[k]], {'*': p['cc']}, plan)
                        _CCC.aplicar(lines, it.get('ccs') or ({'*': it['cc']} if it.get('cc') else {}), plan)
                        for k in _CCC.faltam(lines, plan):
                            ct = _CCC.conta_resultado(lines[k], plan)
                            _faltam.append({'bank_row': row, 'linha': k, 'conta': ct, 'nome': plan.get(str(ct), {}).get('description', ''),
                                            'valor': lines[k]['value'], 'data': s['date'], 'historico': lines[k]['history'][:160],
                                            'sugestao': _sug_cc.get(str(ct), '')})
                    status = 'APROVADO'
                else:
                    lines = []; status = 'REJEITADO' if action == 'REJEITAR' else 'PENDENTE'
                _grava.append((row, status, lines))
            if _faltam:
                raise HTTPException(409, {'codigo': 'CENTRO_CUSTO', 'faltam': _faltam[:500], 'centros': _CCC.centros(db, cid),
                                          'mensagem': f'Informe o centro de custo: {plur(len(_faltam), "lançamento usa", "lançamentos usam")} conta de resultado.'})
            for row, status, lines in _grava:
                db.execute('''INSERT INTO motor_decisions_v109 VALUES (?,?,?,?,?,?,?) ON CONFLICT(company_id,bank_upload_id,bank_row)
                    DO UPDATE SET status=excluded.status,lines_json=excluded.lines_json,rationale=excluded.rationale,reviewed_at=excluded.reviewed_at''',
                           (cid, bid, row, status, json.dumps(lines), rationale, now))
                db.execute('INSERT INTO motor_audit_v109 VALUES (?,?,?,?,?,?,?,?,?)',
                           (secrets.token_urlsafe(14), cid, bid, row, action, json.dumps(lines), rationale, now, 'OPERADOR_LOCAL'))
                n += 1
        return {'saved': True, 'count': n, 'action': action,
                'scope': 'Aprovação de lançamento sugerido para exportação; nada foi lançado no sistema contábil.'}
    from starlette.concurrency import run_in_threadpool
    return await run_in_threadpool(_corpo)


def nome_arquivo(empresa, banco, ini, fim):
    """v3.0.43: EMPRESA_BANCO_COMPETENCIA (ex.: RANCHO_DO_CUPIM_LAURO_BRADESCO_01-2026). Só letras sem acento,
    números e _ (vai no cabeçalho do download e no Windows)."""
    import unicodedata
    def limpo(t, max_pal):
        t = unicodedata.normalize('NFKD', str(t or '')).encode('ascii', 'ignore').decode().upper()
        pal = [w for w in re.findall(r'[A-Z0-9]+', t) if w not in ('LTDA', 'ME', 'EPP', 'EIRELI', 'SA', 'S', 'A')]
        return '_'.join(pal[:max_pal])
    emp = limpo(empresa, 5) or 'EMPRESA'
    bco = limpo(str(banco or '').split('·')[0], 3) or 'BANCO'
    m1, m2 = f'{ini[5:7]}-{ini[:4]}', f'{fim[5:7]}-{fim[:4]}'
    return f'{emp}_{bco}_{m1 if m1 == m2 else m1 + "_a_" + m2}'


MAX_PARTES = 30


def _desmembrar(plan, s, valor_banco, partes, conta_banco, hist_padrao):
    """v3.0.1: um movimento do banco em várias contas (ex.: guia de impostos unificada: INSS + IRRF).
    A contrapartida de cada parte é sempre o banco, e a soma das partes tem de ser o valor do banco ao centavo."""
    if not isinstance(partes, list) or not 2 <= len(partes) <= MAX_PARTES:
        raise HTTPException(422, f'Para desmembrar, informe de 2 a {MAX_PARTES} partes')
    total, lines = Decimal(0), []
    for i, p in enumerate(partes, 1):
        if not isinstance(p, dict):
            raise HTTPException(422, f'Parte {i} em formato inválido')
        conta = _check_account(plan, p.get('conta'), f'Parte {i} do movimento de {_br(s["date"])}')
        try:
            v = Decimal(str(p.get('valor')).replace(' ', ''))
        except Exception:
            raise HTTPException(422, f'Parte {i}: valor inválido')
        if v != v.quantize(Decimal('0.01')) or v <= 0:
            raise HTTPException(422, f'Parte {i}: o valor precisa ser maior que zero e ter no máximo 2 casas')
        total += v
        h = re.sub(r'[|\r\n]', ' ', str(p.get('historico') or hist_padrao))[:512]
        deb, cred = (conta_banco, conta) if valor_banco > 0 else (conta, conta_banco)
        lines.append({'debit': deb, 'credit': cred, 'value': str(v), 'history': h})
    if total != abs(valor_banco):
        raise HTTPException(422, f'As partes somam {total} e o movimento do banco é {abs(valor_banco)}: '
                                 f'a diferença de {abs(valor_banco) - total} precisa ir para alguma conta')
    return lines


@router.get('/company/{company_id}/motor/pendencias.xlsx')
def pendencias_xlsx(company_id: str, req: Request, bank_upload_id: str = '', finance_source_id: str = ''):
    """Planilha para o cliente descrever os movimentos que ficaram sem contrapartida."""
    _local(req, False); cid = only(company_id); ensure_plan(cid)
    from planilha_pendencias import montar
    with _db() as db:
        out, _ = _compute(db, cid, bank_upload_id, finance_source_id)
    itens = [s for s in out['items'] if s['decision']['status'] != 'APROVADO' and not s.get('contra')]
    if not itens:
        raise HTTPException(409, 'Não há lançamentos sem contrapartida neste extrato')
    datas = sorted(s['date'] for s in out['items'])
    raw = montar(out['company']['name'], _fmt_cnpj(out['company']['cnpj']), out['bank_name'],
                 f'{_br(datas[0])} a {_br(datas[-1])}', itens,
                 {'company_id': cid, 'bank_upload_id': out['bank_upload_id']})
    nome = f'pendencias_{out["company"]["cnpj"]}_{datas[0][:7]}.xlsx'
    return Response(raw, media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
                    headers={'Content-Disposition': f'attachment; filename="{nome}"', 'X-DMF-Linhas': str(len(itens))})


@router.post('/company/{company_id}/motor/pendencias/import')
async def pendencias_import(company_id: str, req: Request):
    """Volta da planilha preenchida pelo cliente: grava as descrições por movimento."""
    _local(req); cid = only(company_id); ensure_plan(cid)
    from planilha_pendencias import ler
    form = await req.form(max_files=1, max_fields=4)
    try:
        f = form.get('file')
        if not f:
            raise HTTPException(422, 'Selecione a planilha preenchida pelo cliente')
        raw = await f.read(MAX_BYTES + 1)
    finally:
        await form.close()
    def _corpo():  # v1.9.10: trabalho pesado fora do laço do servidor
        if len(raw) > MAX_BYTES:
            raise HTTPException(413, 'Arquivo excede 15 MB')
        try:
            meta, respostas = ler(raw)
        except ValueError as e:
            raise HTTPException(422, str(e))
        if meta.get('company_id') != cid:
            raise HTTPException(409, 'Esta planilha é de outra empresa')
        bid = str(meta.get('bank_upload_id') or '')
        with _db() as db:
            _schema(db)
            row = db.execute("SELECT 1 FROM uploads WHERE company_id=? AND id=? AND kind='bank'", (cid, bid)).fetchone()
            if not row:
                raise HTTPException(409, 'O extrato desta planilha não está mais salvo nesta empresa')
            from classifier_v109 import cents
            extrato = json.loads(db.execute('SELECT rows_json FROM extractions WHERE company_id=? AND upload_id=?', (cid, bid)).fetchone()[0])
            from financeiro_unico_v19 import eh_virtual, movimentos_do_virtual
            vmeta = json.loads(db.execute('SELECT metadata_json FROM uploads WHERE company_id=? AND id=?', (cid, bid)).fetchone()[0] or '{}')
            if eh_virtual(vmeta):   # v1.9.5: as linhas que vieram do extrato de conferência também recebem resposta
                fr = db.execute('SELECT rows_json FROM v08_sources WHERE company_id=? AND id=?', (cid, vmeta.get('finance_source_id'))).fetchone()
                if fr:
                    extrato, _ = movimentos_do_virtual(db, cid, vmeta, extrato, json.loads(fr[0]))
            ok, recusadas, now = 0, [], _now()
            for r in respostas:
                i = r['bank_row']
                x = extrato[i] if 0 <= i < len(extrato) else None
                # a linha precisa continuar sendo o mesmo movimento (data e valor), senão é ignorada
                if not x or str(x.get('data', ''))[:10] != r['date'] or cents(x['valor']) != int(r['amount'] * 100):
                    recusadas.append(i); continue
                db.execute('''INSERT INTO motor_client_notes_v109 VALUES (?,?,?,?,?,?,?,?) ON CONFLICT(company_id,bank_upload_id,bank_row)
                    DO UPDATE SET tipo=excluded.tipo,descricao=excluded.descricao,documento=excluded.documento,obs=excluded.obs,imported_at=excluded.imported_at''',
                           (cid, bid, i, r['tipo'], r['descricao'], r['documento'], r['obs'], now))
                ok += 1
            db.execute('INSERT INTO motor_audit_v109 VALUES (?,?,?,?,?,?,?,?,?)', (secrets.token_urlsafe(14), cid, bid, -1,
                       'RESPOSTAS_CLIENTE', json.dumps({'gravadas': ok, 'recusadas': recusadas}), 'Planilha do cliente importada', now, 'OPERADOR_LOCAL'))
        return {'saved': ok, 'rejected': len(recusadas), 'bank_upload_id': bid}
    from starlette.concurrency import run_in_threadpool
    return await run_in_threadpool(_corpo)


def _fmt_cnpj(c):
    c = re.sub(r'\D', '', str(c or ''))
    return f'{c[:2]}.{c[2:5]}.{c[5:8]}/{c[8:12]}-{c[12:]}' if len(c) == 14 else c


def _fmt_valor(v, modo):
    d = Decimal(v).quantize(Decimal('0.01'))
    return str(int(d * 100)) if modo == 'centavos' else f'{d:.2f}'.replace('.', ',')


def _schema_exportados(db):
    db.execute('''CREATE TABLE IF NOT EXISTS motor_exportados_v349 (company_id TEXT NOT NULL, chave TEXT NOT NULL, bank_upload_id TEXT,
        data TEXT, em TEXT, PRIMARY KEY(company_id, chave))''')


def _chave_exp(out, s):
    """Lançamento do banco identificado por conta, data, valor e histórico do banco (não pela linha do arquivo): reimportar
    um extrato de 01/02 a 10/03 depois de outro de 01/02 a 28/02 dá a mesma chave para o mesmo movimento. Ocorrências
    iguais no mesmo dia são numeradas."""
    hist = re.sub(r'\s+', ' ', str(s.get('description') or '')).strip().upper()
    base = f"{out.get('bank_code') or out.get('bank_name') or ''}|{str(s['date'])[:10]}|{Decimal(str(s['amount'])):.2f}|{hist}"
    rep = out.setdefault('_rep_exp', {})
    if s['bank_row'] not in rep:
        n = sum(1 for k in rep.values() if k.rsplit('#', 1)[0] == base)
        rep[s['bank_row']] = f'{base}#{n}'
    return hashlib.sha256(rep[s['bank_row']].encode()).hexdigest()[:40]


def _ja_exportados(db, cid, out, itens):
    for s in sorted(out['items'], key=lambda s: (s['date'], s['bank_row'])):   # numeração estável das repetições
        _chave_exp(out, s)
    ch = {_chave_exp(out, s): s for s in itens}
    if not ch:
        return {}
    q = ','.join('?' * len(ch))
    return {k: em for k, em in db.execute(f'SELECT chave, em FROM motor_exportados_v349 WHERE company_id=? AND chave IN ({q})', (cid, *ch))}


def _periodo_export(out, inicio, fim):
    import calendar
    datas = sorted(str(s['date'])[:10] for s in out['items'] if s.get('date'))
    if not datas:
        raise HTTPException(409, 'Nenhum lançamento para exportar')
    ok = lambda v: bool(re.fullmatch(r'\d{4}-\d{2}-\d{2}', v or ''))
    if not (ok(inicio) and ok(fim)):
        # mês com mais lançamentos (o extrato de 02/02 a 31/03 com 343 de 366 em fevereiro é de fevereiro)
        cont = defaultdict(int)
        for d in datas:
            cont[d[:7]] += 1
        m = sorted(cont, key=lambda k: (-cont[k], k))[0]; y, mm = int(m[:4]), int(m[5:])
        inicio, fim = f'{m}-01', f'{m}-{calendar.monthrange(y, mm)[1]:02d}'
    if fim < inicio:
        raise HTTPException(422, 'A data final do período é antes da inicial')
    return inicio, fim


@router.get('/company/{company_id}/motor/export')
def export(company_id: str, req: Request, bank_upload_id: str = '', finance_source_id: str = '',
           formato: str = 'dominio', valor: str = 'virgula', usuario: str = '', inicio: str = '', fim: str = '',
           repetir: int = 0):
    _local(req, True); cid = only(company_id); ensure_plan(cid)      # v3.0.158: grava "exportado": exige o token da tela (CSRF)
    with _db() as db:
        out, plan = _compute(db, cid, bank_upload_id, finance_source_id)
        _schema_exportados(db)
    # v3.0.49: só o período escolhido (padrão: o mês principal do extrato) e nunca o que já foi para a Domínio
    ini, fim_ = _periodo_export(out, inicio, fim)
    no_periodo = [s for s in out['items'] if s['decision']['status'] == 'APROVADO' and ini <= str(s['date'])[:10] <= fim_]
    with _db() as db:
        ja = _ja_exportados(db, cid, out, no_periodo) if formato != 'csv' else {}
    aprovados = [s for s in no_periodo if repetir == 1 or _chave_exp(out, s) not in ja]
    if not aprovados:
        raise HTTPException(409, f'Nenhum lançamento aprovado de {_br(ini)} a {_br(fim_)}' + (
            f' que ainda não tenha ido para o sistema contábil: os {len(ja)} desse período já foram (último em {_br(max(ja.values())[:10])}). '
            'Se você excluiu essa importação no sistema contábil, marque "Gerar de novo tudo do período".' if ja else ''))
    alertas = [s for s in aprovados if s.get('alerta')]
    if alertas:
        a = alertas[0]
        raise HTTPException(409, f'{plur(len(alertas), "lançamento aprovado precisa", "lançamentos aprovados precisam")} de revisão antes de exportar. '
                                 f'Ex.: {_br(a["date"])} {a["amount"]}: {a["alerta"]}')
    aprovados.sort(key=lambda s: (s['date'], s['bank_row']))
    base = nome_arquivo(out['company']['name'], out['bank_name'], ini, fim_)
    if formato == 'csv':
        buf = io.StringIO()
        w = csv.writer(buf, delimiter=';')
        w.writerow(['Data', 'Débito', 'Conta débito', 'Crédito', 'Conta crédito', 'Valor', 'Histórico', 'Camada', 'Confiança', 'Movimento no banco'])
        for s in aprovados:
            for ln in s['lines']:
                from texto_pt import seguro
                w.writerow([_br(s['date']), ln['debit'], seguro(ln.get('debit_name', '')), ln['credit'], seguro(ln.get('credit_name', '')),
                            _fmt_valor(ln['value'], 'virgula'), seguro(ln['history']), s['layer'], s['confidence'], seguro(s['description'])])
        return Response('﻿' + buf.getvalue(), media_type='text/csv; charset=utf-8',
                        headers={'Content-Disposition': f'attachment; filename="{base}.csv"'})
    # v3.0.104: empresa com centro de custo nas contas de resultado: mesmo leiaute das provisões e da folha (lote com CC)
    import centro_custo_conc_v3104 as _CCC
    with _db() as db:
        _usa_cc = _CCC.modo(db, cid)
    if formato == 'lote_cc' or (_usa_cc and formato == 'dominio'):
        sem = _CCC.pendentes_de_cc(aprovados, plan)
        if sem and _usa_cc:
            raise HTTPException(409, f'{plur(len(sem), "lançamento aprovado está", "lançamentos aprovados estão")} em conta de resultado sem centro de custo '
                                     f'(ex.: {_br(sem[0]["data"])} conta {sem[0]["conta"]} {sem[0]["nome"]}). Informe o centro de custo em "Centro de custo dos aprovados" e gere de novo.')
        lancs = [{'date': s['date'], **ln} for s in aprovados for ln in s['lines']]
        body = _CCC.arquivo_lote_cc(lancs)
        with _db() as db:
            _, quem = _chave_usuario(req)
            agora = _now()
            db.executemany('INSERT OR REPLACE INTO motor_exportados_v349 VALUES (?,?,?,?,?)',
                           [(cid, _chave_exp(out, x), out['bank_upload_id'], str(x['date'])[:10], agora) for x in aprovados])
            db.execute('INSERT INTO motor_audit_v109 VALUES (?,?,?,?,?,?,?,?,?)', (secrets.token_urlsafe(14), cid, out['bank_upload_id'], -1,
                       'EXPORTADO_DOMINIO', json.dumps({'lancamentos': len(lancs), 'leiaute': '11758 lote com centro de custo', 'inicio': ini, 'fim': fim_}),
                       'Arquivo do sistema contábil no leiaute de lote com centro de custo', agora, quem))
        return Response(body, media_type='text/plain; charset=windows-1252',
                        headers={'Content-Disposition': f'attachment; filename="{base}_LOTE_CC.txt"', 'X-DMF-Lancamentos': str(len(lancs)),
                                 'X-DMF-Ja-Exportados': str(0 if repetir else len(ja)), 'X-DMF-Periodo': f'{ini}|{fim_}', 'X-DMF-Leiaute': 'lote_cc'})
    # Leiaute de largura fixa 01/02/03 (regras técnicas do escritório) — export_dominio_txt
    from export_dominio_txt import gerar
    with _db() as db:
        cfg = _export_settings(db, cid)
    if usuario:      # v3.0.1: usuário escolhido na hora de exportar (auditoria dentro da Domínio)
        cfg['usuario'] = _usuario_dominio(usuario)
    datas = sorted(s['date'] for s in out['items'] if s.get('date'))
    lancs = [{'date': s['date'], **ln} for s in aprovados for ln in s['lines']]
    contas = {k for k, v in plan.items() if v['analytical']}
    try:
        body, info = gerar(cfg['dominio_company_code'], out['company']['cnpj'], max(datas[0], ini), min(datas[-1], fim_), lancs, contas,
                           controle_cabecalho=cfg['controle_cabecalho'], usuario=cfg['usuario'],
                           complemento_02=cfg['complemento_02'], sequencia=cfg['sequencia'], bom=cfg['bom'])
    except ValueError as e:
        raise HTTPException(422, str(e))
    with _db() as db:   # v3.0.1: quem exportou e com qual usuário da Domínio (trilha de auditoria)
        _, quem = _chave_usuario(req)
        agora = _now()
        db.executemany('INSERT OR REPLACE INTO motor_exportados_v349 VALUES (?,?,?,?,?)',
                       [(cid, _chave_exp(out, x), out['bank_upload_id'], str(x['date'])[:10], agora) for x in aprovados])
        db.execute('INSERT INTO motor_audit_v109 VALUES (?,?,?,?,?,?,?,?,?)', (secrets.token_urlsafe(14), cid, out['bank_upload_id'], -1,
                   'EXPORTADO_DOMINIO', json.dumps({'lancamentos': info['lancamentos'], 'usuario_dominio': cfg['usuario'], 'inicio': ini, 'fim': fim_}),
                   f'Arquivo do sistema contábil com usuário {cfg["usuario"]}', _now(), quem))
    return Response(body, media_type='text/plain; charset=utf-8',
                    headers={'Content-Disposition': f'attachment; filename="{base}.txt"', 'X-DMF-Usuario-Dominio': cfg['usuario'],
                             'X-DMF-Lancamentos': str(info['lancamentos']), 'X-DMF-Ja-Exportados': str(0 if repetir else len(ja)),
                             'X-DMF-Periodo': f'{ini}|{fim_}'})


def _br(iso):
    m = re.match(r'(\d{4})-(\d{2})-(\d{2})', str(iso))
    return f'{m[3]}/{m[2]}/{m[1]}' if m else str(iso)
