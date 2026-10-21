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
    for cid, cnpj, name, created in rows:
        m = meta.get(cid, ('', ''))
        p = plano.get(cid)
        out.append({'id': cid, 'cnpj': cnpj, 'name': name, 'created_at': created, 'tax_regime': m[0] or '',
                    'dominio_code': m[1] or '', 'plan_count': p[0] if p else 0, 'last_activity': ultima.get(cid) or (p[1] if p else created)})
    return {'companies': out}
