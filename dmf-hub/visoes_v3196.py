"""v3.0.196 — Visões da empresa.

Uma empresa pode ter mais de um conjunto de dados lado a lado, sem que um apague o outro: a visão principal (o que já
está no Saldovera) e outras visões criadas pelo escritório, por exemplo "consolidado" e "só o que está no sistema do
cliente". Cada visão é um conjunto separado (Razão, Balancete, conciliação, demonstrativos), com o mesmo CNPJ e o mesmo
plano de contas da empresa, e todas as telas funcionam nela sem mudança. Trocar de visão é trocar o conjunto mostrado;
nada é somado, copiado ou lançado entre elas.

Por dentro, a visão é um cadastro irmão da empresa (company_id próprio) ligado à principal por esta tabela.
"""
import re
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException, Request

from hub_api import SAFE_ID, _db, _local

router = APIRouter(prefix='/api/v3196')
NOME_PRINCIPAL = 'Principal'
CONFIG_COPIADA = ('ctrl_cfg_v371', 'ctrl_bal_grupos_v372', 'ctrl_natureza_v3099', 'dre_map_v1', 'dre_settings_v1', 'company_accounting_policies',
                  'notas_setores_v359')   # v3.0.197: cadastro de centros de custo (o Razão por centro precisa dele)


def _schema(db):
    db.execute('''CREATE TABLE IF NOT EXISTS empresa_visoes_v3196 (company_id TEXT PRIMARY KEY, base_id TEXT NOT NULL,
        nome TEXT NOT NULL, criada_em TEXT NOT NULL)''')
    # nome dado à visão principal (a linha some junto com a empresa na exclusão, pela coluna company_id)
    db.execute('CREATE TABLE IF NOT EXISTS empresa_visao_principal_v3196 (company_id TEXT PRIMARY KEY, nome TEXT NOT NULL)')


def _agora():
    return datetime.now(timezone.utc).isoformat()


def _nome(valor):
    nome = re.sub(r'\s+', ' ', str(valor or '')).strip()
    if not 2 <= len(nome) <= 40:
        raise HTTPException(422, 'Dê um nome de 2 a 40 letras para a visão')
    return nome


def _empresa(db, cid):
    if not SAFE_ID.fullmatch(cid or ''):
        raise HTTPException(422, 'Empresa inválida')
    r = db.execute('SELECT company_id,cnpj,name FROM companies WHERE company_id=?', (cid,)).fetchone()
    if not r:
        raise HTTPException(404, 'Empresa não encontrada')
    return r


def base_de(db, cid):
    """Empresa principal de uma visão (ou a própria empresa). Visão cuja principal foi excluída passa a valer sozinha."""
    _schema(db)
    r = db.execute('SELECT base_id FROM empresa_visoes_v3196 WHERE company_id=?', (cid,)).fetchone()
    if r and db.execute('SELECT 1 FROM companies WHERE company_id=?', (r[0],)).fetchone():
        return r[0]
    return cid


def ids_de_visoes(db) -> set:
    """v3.0.197: cadastros que são visões de outra empresa (a pasta de entrada e outros caminhos por CNPJ ficam na principal)."""
    try:
        return {r[0] for r in db.execute('SELECT company_id FROM empresa_visoes_v3196')}
    except Exception:
        return set()


def _familia(db, base, permitidas=None):
    p = db.execute('SELECT nome FROM empresa_visao_principal_v3196 WHERE company_id=?', (base,)).fetchone()
    itens = [{'id': base, 'nome': p[0] if p else NOME_PRINCIPAL, 'principal': True}]
    for cid, nome in db.execute('''SELECT v.company_id,v.nome FROM empresa_visoes_v3196 v JOIN companies c ON c.company_id=v.company_id
                                   WHERE v.base_id=? ORDER BY v.criada_em''', (base,)):
        itens.append({'id': cid, 'nome': nome, 'principal': False})
    return [i for i in itens if permitidas is None or i['id'] in permitidas]


def _copiar(db, tabela, de, para, trocar=None):
    """Copia as linhas de configuração de uma empresa para a visão nova (tabela ausente numa base antiga: segue)."""
    try:
        cols = [c[1] for c in db.execute(f'PRAGMA table_info("{tabela}")').fetchall()]
        if 'company_id' not in cols:
            return 0
        n = 0
        for linha in db.execute(f'SELECT {",".join(cols)} FROM "{tabela}" WHERE company_id=?', (de,)).fetchall():
            d = dict(zip(cols, linha))
            d['company_id'] = para
            for col, mapa in (trocar or {}).items():
                if col in d:
                    d[col] = mapa.get(d[col], d[col])
            db.execute(f'INSERT OR IGNORE INTO "{tabela}" ({",".join(cols)}) VALUES ({",".join("?" * len(cols))})', [d[c] for c in cols])
            n += 1
        return n
    except Exception:
        return 0


def _cadastros(db, base, novo):
    """Copia da principal para a visão o que é cadastro (plano de contas, centros de custo, contas bancárias e configurações
    das telas de análise). Só acrescenta o que falta: nada da visão é apagado ou trocado, e nenhum movimento é copiado."""
    sufixo = novo[len(base):] if novo.startswith(base) else '_' + novo
    n = {}
    for t in CONFIG_COPIADA:
        n[t] = _copiar(db, t, base, novo)
    versoes, bancos = {}, {}
    try:
        versoes = {v: f'{v}{sufixo}' for (v,) in db.execute('SELECT id FROM plan_versions WHERE company_id=?', (base,)).fetchall()}
    except Exception:
        pass
    try:
        bancos = {b: f'{b}{sufixo}' for (b,) in db.execute('SELECT id FROM bank_accounts WHERE company_id=?', (base,)).fetchall()}
    except Exception:
        pass
    n['plan_versions'] = _copiar(db, 'plan_versions', base, novo, {'id': versoes})
    n['plan_accounts'] = _copiar(db, 'plan_accounts', base, novo, {'version_id': versoes})
    n['bank_accounts'] = _copiar(db, 'bank_accounts', base, novo, {'id': bancos})
    return n


@router.post('/company/{cid}/visao/cadastros')
def trazer_cadastros(cid: str, req: Request):
    """v3.0.197: traz para uma visão os cadastros da principal que ela ainda não tem (ex.: centros de custo importados depois)."""
    _local(req)
    with _db() as db:
        _empresa(db, cid)
        base = base_de(db, cid)
        if base == cid:
            raise HTTPException(422, 'Esta é a visão principal: os cadastros já são dela')
        antes = {t: db.execute(f'SELECT COUNT(*) FROM "{t}" WHERE company_id=?', (cid,)).fetchone()[0] for t in _tabelas_com(db)}
        _cadastros(db, base, cid)
        depois = {t: db.execute(f'SELECT COUNT(*) FROM "{t}" WHERE company_id=?', (cid,)).fetchone()[0] for t in _tabelas_com(db)}
    novos = {t: depois[t] - antes.get(t, 0) for t in depois if depois[t] - antes.get(t, 0) > 0}
    return {'ok': True, 'id': cid, 'base': base, 'acrescentados': novos}


def _tabelas_com(db):
    existe = {t for (t,) in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    return [t for t in (*CONFIG_COPIADA, 'plan_versions', 'plan_accounts', 'bank_accounts') if t in existe]


@router.get('/visoes')
def todas(req: Request):
    """Mapa de todas as visões (para a lista de empresas marcar quais cadastros são visões de outra)."""
    _local(req, False)
    from acesso_v301 import permitidas
    p = permitidas(req)
    with _db() as db:
        _schema(db)
        linhas = db.execute('''SELECT v.company_id,v.base_id,v.nome FROM empresa_visoes_v3196 v
                               JOIN companies c ON c.company_id=v.base_id''').fetchall()
        principais = dict(db.execute('SELECT company_id,nome FROM empresa_visao_principal_v3196').fetchall())
    return {'visoes': {cid: {'base': base, 'nome': nome} for cid, base, nome in linhas if p is None or cid in p},
            'principais': {b: principais.get(b, NOME_PRINCIPAL) for b in {l[1] for l in linhas} if p is None or b in p}}


@router.get('/company/{cid}/visoes')
def visoes(cid: str, req: Request):
    _local(req, False)
    from acesso_v301 import permitidas
    with _db() as db:
        _empresa(db, cid)
        base = base_de(db, cid)
        itens = _familia(db, base, permitidas(req))
    return {'atual': cid, 'base': base, 'visoes': itens}


@router.post('/company/{cid}/visoes')
async def criar(cid: str, req: Request):
    """Cria uma visão vazia da empresa, com o mesmo CNPJ, regime e plano de contas. Não copia movimentos nem documentos."""
    _local(req)
    try:
        obj = await req.json()
    except Exception:
        raise HTTPException(422, 'Dados inválidos')
    nome = _nome((obj or {}).get('nome') if isinstance(obj, dict) else '')
    with _db() as db:
        _empresa(db, cid)
        base = base_de(db, cid)
        _, cnpj, razao = _empresa(db, base)
        usados = {i['nome'].casefold() for i in _familia(db, base)}
        if nome.casefold() in usados:
            raise HTTPException(409, 'Já existe uma visão com este nome nesta empresa')
        n = 2
        while db.execute('SELECT 1 FROM companies WHERE company_id=?', (f'{base}_v{n}',)).fetchone():
            n += 1
        novo = f'{base}_v{n}'
        if not SAFE_ID.fullmatch(novo):
            raise HTTPException(422, 'Não foi possível criar a visão para esta empresa')
        db.execute('INSERT INTO companies VALUES (?,?,?,?)', (novo, cnpj, razao, _agora()))
        db.execute('INSERT INTO empresa_visoes_v3196 VALUES (?,?,?,?)', (novo, base, nome, _agora()))
        _copiar(db, 'v08_company_meta', base, novo)
        _copiar(db, 'acesso_empresas_v301', base, novo)
        _copiar(db, 'empresa_escritorio_v3165', base, novo)
        _cadastros(db, base, novo)
    return {'ok': True, 'id': novo, 'nome': nome, 'base': base}


@router.post('/company/{cid}/visao/nome')
async def renomear(cid: str, req: Request):
    _local(req)
    try:
        obj = await req.json()
    except Exception:
        raise HTTPException(422, 'Dados inválidos')
    nome = _nome((obj or {}).get('nome') if isinstance(obj, dict) else '')
    with _db() as db:
        _empresa(db, cid)
        base = base_de(db, cid)
        if any(i['nome'].casefold() == nome.casefold() and i['id'] != cid for i in _familia(db, base)):
            raise HTTPException(409, 'Já existe uma visão com este nome nesta empresa')
        if cid == base:
            db.execute('INSERT INTO empresa_visao_principal_v3196 VALUES (?,?) ON CONFLICT(company_id) DO UPDATE SET nome=excluded.nome', (cid, nome))
        else:
            db.execute('UPDATE empresa_visoes_v3196 SET nome=? WHERE company_id=?', (nome, cid))
    return {'ok': True, 'id': cid, 'nome': nome}
