"""Monthly closing snapshots for the Radar.
Only real, complete, month-scoped balancetes from the active company and plan.
No interpolation or fabrication of intermediate balances.
"""
import json
from datetime import datetime
from decimal import Decimal
from fastapi import APIRouter, Request
from hub_api import _db, _local
from hub_setup import only, company_record
from hub_v08 import ensure_plan

router = APIRouter(prefix='/api/v6')

def series_from_audits(records):
    """Transform saved audit results into explicit month-end balances.

    Does not accept a multi-month closing as if it were a monthly snapshot.
    A partial PDF, unmapped code, or conflicting scope is excluded.
    """
    latest = {}
    skipped = []
    for data in records:
        meta = data.get('metadata') or {}
        filename = data.get('filename', '')
        try:
            start = datetime.strptime(str(meta['start']), '%d/%m/%Y')
            end = datetime.strptime(str(meta['end']), '%d/%m/%Y')
        except (KeyError, ValueError, TypeError):
            skipped.append({'file': filename, 'reason': 'Datas de fechamento não reconhecidas'})
            continue
        if (start.year, start.month) != (end.year, end.month):
            skipped.append({'file':filename,'reason':'Balancete abrange mais de uma competência'})
            continue
        if meta.get('complete') is False or meta.get('rejected_count', 0) or meta.get('unmapped_count',0):
            skipped.append({'file':filename,'reason':'Extração parcial ou contas sem correspondência no plano'})
            continue
        scope = str(meta.get('scope') or 'NÃO INFORMADO')
        month = end.strftime('%Y-%m')
        stamp = str(data.get('saved_at', ''))
        key = (month, scope)
        if key not in latest or stamp > latest[key][0]:
            latest[key] = (stamp, data)
    scopes = {key[1] for key in latest}
    if len(scopes)>1:
        return {'status':'ESCOPO_MISTO', 'periods':[], 'accounts':[], 'skipped':skipped,
                'reason':'Existem balancetes com escopos diferentes. Não é seguro traçar uma série única.'}
    accounts = {}
    for (month, scope), (stamp, data) in sorted(latest.items()):
        for r in data.get('rows', []):
            if r.get('analitica') != 'SIM': continue
            code = str(r.get('codigo',''))
            classification = str(r.get('classificacao',''))
            if not code or not classification:continue
            try: value = Decimal(str(r['saldo_atual']).replace(',','.'))
            except (ValueError, KeyError, TypeError): continue
            item = accounts.setdefault(code,{'code':code,'description':r.get('descricao',''),
                      'classification':classification,'balances':{}})
            if item['classification'] != classification:
                item['conflict'] = True
            else:
                item['balances'][month] = str(value)
    out = sorted((x for x in accounts.values() if not x.get('conflict')),key=lambda x:x['classification'])
    months = sorted({m for a in out for m in a['balances']})
    return {'status':'OK' if months else 'SEM_FECHAMENTOS', 'periods':months,
            'accounts':out, 'scope':next(iter(scopes),'—'),'skipped':skipped,
            'reason':'Saldos finais de balancetes de uma única competência; meses sem fechamento não são estimados.'}

@router.get('/company/{company_id}/audit/monthly-balances')
def monthly_balances(company_id:str, req:Request):
    _local(req,False)
    cid=only(company_id)
    plan=ensure_plan(cid)['version_id']
    with _db() as db:
        company_record(db,cid)
        from hub_v1 import tables
        tables(db)
        records=[json.loads(x[0]) for x in db.execute('SELECT result_json FROM analysis_v1 WHERE company_id=? AND plan_version=? AND kind=? ORDER BY created_at', (cid,plan,'balancete'))]
    result=series_from_audits(records)
    result['company_id']=cid
    result['plan_version']=plan
    return result
