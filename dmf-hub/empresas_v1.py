"""Tela de entrada: lista de empresas com regime, plano e última atividade (somente leitura)."""
from fastapi import APIRouter, Request

from hub_api import _db, _local

router = APIRouter(prefix='/api/v13')


def _q(db, sql, args=()):
    try:
        return db.execute(sql, args).fetchall()
    except Exception:          # tabela ainda não criada numa base nova
        return []


@router.get('/companies')
def companies(req: Request):
    _local(req, False)
    with _db() as db:
        rows = _q(db, 'SELECT company_id,cnpj,name,created_at FROM companies ORDER BY name')
        meta = {r[0]: r[1:] for r in _q(db, 'SELECT company_id,tax_regime,dominio_company_code FROM v08_company_meta')}
        plano = {}
        for cid, count, created in _q(db, 'SELECT company_id,count,created_at FROM plan_versions ORDER BY created_at'):
            plano[cid] = (count, created)
        ultima = {}
        for sql in ('SELECT company_id,MAX(imported_at) FROM uploads GROUP BY company_id',
                    'SELECT company_id,MAX(imported_at) FROM v08_sources GROUP BY company_id',
                    'SELECT company_id,MAX(created_at) FROM analysis_v1 GROUP BY company_id',
                    'SELECT company_id,MAX(created_at) FROM v082_movement_results GROUP BY company_id'):
            for cid, at in _q(db, sql):
                if at and at > ultima.get(cid, ''):
                    ultima[cid] = at
    out = []
    from acesso_v301 import permitidas      # v3.0.1: membro vê só as empresas liberadas
    p = permitidas(req)
    rows = [r for r in rows if p is None or r[0] in p]
    for cid, cnpj, name, created in rows:
        m = meta.get(cid, ('', ''))
        p = plano.get(cid)
        out.append({'id': cid, 'cnpj': cnpj, 'name': name, 'created_at': created, 'tax_regime': m[0] or '',
                    'dominio_code': m[1] or '', 'plan_count': p[0] if p else 0, 'last_activity': ultima.get(cid) or (p[1] if p else created)})
    return {'companies': out}


# v1.9.8 — excluir empresa. Antes de apagar, guarda um backup completo (banco + arquivos) em <dados>/exclusoes e
# move as pastas de arquivos da empresa para lá: dá para restaurar. Exige digitar o nome da empresa.
@router.post('/company/{cid}/excluir')
async def excluir_empresa(cid: str, req: Request):
    import re
    import shutil
    import unicodedata
    from datetime import datetime
    from fastapi import HTTPException
    import hub_api
    from backup_v1 import create_backup
    _local(req)
    if not re.fullmatch(r'[A-Za-z0-9_-]{1,100}', cid):
        raise HTTPException(422, 'Empresa inválida')
    obj = await req.json()
    norm = lambda s: re.sub(r'\s+', ' ', unicodedata.normalize('NFKD', str(s or '')).encode('ascii', 'ignore').decode().upper()).strip()
    with _db() as db:
        r = db.execute('SELECT name FROM companies WHERE company_id=?', (cid,)).fetchone()
    if not r:
        raise HTTPException(404, 'Empresa não encontrada')
    if norm(obj.get('confirmacao')) != norm(r[0]):
        raise HTTPException(422, 'Digite o nome da empresa exatamente como aparece para confirmar')
    marca = datetime.now().strftime('%Y%m%d_%H%M%S')
    pasta = hub_api.STORE / 'exclusoes' / f'{cid}_{marca}'
    pasta.mkdir(parents=True, exist_ok=True)
    (pasta / 'backup_antes_de_excluir.zip').write_bytes(create_backup())
    apagadas = {}
    with _db() as db:
        tabelas = [t for (t,) in db.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()]
        for t in tabelas:
            cols = [c[1] for c in db.execute(f'PRAGMA table_info("{t}")').fetchall()]
            if 'company_id' in cols:
                n = db.execute(f'DELETE FROM "{t}" WHERE company_id=?', (cid,)).rowcount
                if n:
                    apagadas[t] = n
    movidas = []
    for sub in hub_api.STORE.iterdir():
        alvo = sub / cid
        if sub.is_dir() and sub.name not in ('exclusoes', 'copias_diarias') and alvo.is_dir():
            shutil.move(str(alvo), str(pasta / sub.name))
            movidas.append(sub.name)
    return {'ok': True, 'empresa': r[0], 'registros_apagados': sum(apagadas.values()), 'tabelas': apagadas,
            'pastas_movidas': movidas, 'backup': str(pasta / 'backup_antes_de_excluir.zip')}
