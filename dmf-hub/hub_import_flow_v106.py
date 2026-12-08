"""Persisted, company-scoped import ledger for the linear reconciliation workspace.
Read-only: no approval, deletion, settlement or accounting entries.
"""
import json
from fastapi import APIRouter, Request
from hub_api import _db, _local
from hub_setup import only, company_record, make_tables
from hub_v08 import ensure_plan, source_tables

router = APIRouter(prefix='/api/v9')


def _meta(raw):
    try:
        value = json.loads(raw or '{}')
        return value if isinstance(value, dict) else {}
    except (ValueError, TypeError):
        return {}


def _entry(source, row, company_id, bank_names):
    id_, kind, filename, raw_metadata, imported_at, stored_count = row
    m = _meta(raw_metadata)
    count = m.get('count')
    if count is None:
        count = stored_count
    warnings = m.get('warnings') or []
    return {
        'id': id_, 'kind': kind, 'filename': filename,
        'saved': True, 'status': 'SALVO_COM_AVISOS' if warnings else 'SALVO',
        'bank_id': m.get('bank_id') or '',
        'bank_ids': m.get('bank_ids') or ([m['bank_id']] if m.get('bank_id') else []),
        'bank_name': bank_names.get(m.get('bank_id') or '', 'Conta não vinculada') if kind in ('bank','finance') else '',
        'start': m.get('start') or '', 'end': m.get('end') or '',
        'periods': m.get('periods') or [], 'count': count,
        'created_at': imported_at, 'warnings': warnings,
        'original_url': ('/api/v2/download/'+id_+'?company_id='+company_id) if source == 'bank' else
                        ('/api/v5/company/'+company_id+'/source/'+id_),
        'requires_review': bool(warnings) or bool(m.get('requires_review')),
        'origem': m.get('origem') or '',
        'finance_source_id': m.get('finance_source_id') or '',
        'bank_upload_id': m.get('bank_upload_id') or '',
        'saldo_final': m.get('saldo_final') or None,
    }


@router.get('/company/{company_id}/imports')
def imports(company_id: str, req: Request, conta: str = ''):
    _local(req, False)
    cid = only(company_id)
    ensure_plan(cid)
    with _db() as db:
        company_record(db, cid)
        make_tables(db)
        source_tables(db)
        bank_names = {
            row[0]: f'{row[1]} · {row[2] or "conta não informada"}'
            for row in db.execute('SELECT id,name,account_number FROM bank_accounts WHERE company_id=?', (cid,))
        }
        conta = only(conta) if conta else ''
        filtro_banco = " AND json_extract(u.metadata_json,'$.bank_id')=?" if conta else ''
        filtro_fonte = """ AND kind='finance' AND (json_extract(metadata_json,'$.bank_id')=?
            OR EXISTS (SELECT 1 FROM json_each(metadata_json,'$.bank_ids') WHERE value=?))""" if conta else ''
        bank = list(db.execute("""SELECT u.id,u.kind,u.filename,u.metadata_json,u.imported_at,
           COALESCE(json_extract(u.metadata_json,'$.count'),
                    (SELECT json_array_length(e.rows_json) FROM extractions e
                     WHERE e.upload_id=u.id AND e.company_id=u.company_id))
           FROM uploads u WHERE u.company_id=? AND u.kind='bank'""" + filtro_banco + ' ORDER BY u.imported_at DESC',
           (cid, conta) if conta else (cid,)))
        finance = list(db.execute("""SELECT id,kind,filename,metadata_json,imported_at,
            COALESCE(json_extract(metadata_json,'$.count'), json_array_length(rows_json))
            FROM v08_sources WHERE company_id=?""" + filtro_fonte + ' ORDER BY imported_at DESC',
            (cid, conta, conta) if conta else (cid,)))
    grouped = {k: [] for k in ('bank','finance','payroll','support')}
    for row in bank:
        grouped['bank'].append(_entry('bank', row, cid, bank_names))
    for row in finance:
        if row[1] in grouped:
            grouped[row[1]].append(_entry('v08', row, cid, bank_names))
    return {'company_id': cid, 'sources': grouped, 'counts': {k:len(v) for k,v in grouped.items()},
            'account_count': len(bank_names), 'read_only': True,
            'message': 'SALVO significa original arquivado e identificado, não pagamento conciliado ou baixa confirmada.'}

@router.post('/company/{company_id}/nf/inspect')
async def inspect_nf(company_id: str, req: Request):
    """Optional, read-only XML inspector; source bytes are NOT persisted.

    Ignores arbitrary company identifiers inside XML unless the note belongs to
    the active company. Financial comparison is just evidence for manual review.
    """
    from fastapi import HTTPException
    from sieg_nf_parser import parse_nf_xml, sentido_para_empresa
    from sieg_nf_match import sugerir_vinculos
    _local(req)
    cid = only(company_id)
    ensure_plan(cid)
    with _db() as db:
        cnpj = company_record(db, cid)[0]
    form = await req.form(max_files=1, max_fields=3)
    try:
        file = form.get('file')
        if not file or not str(getattr(file, 'filename', '')).lower().endswith('.xml'):
            raise HTTPException(422, 'Selecione um XML de NF-e ou NFS-e para conferência; nada será salvo')
        raw = await file.read(3_000_001)
        if len(raw)>3_000_000:raise HTTPException(413, 'XML excede 3 MB')
        try:
            note = parse_nf_xml(raw)
        except ValueError as exc:raise HTTPException(422, str(exc)) from exc
        direction = sentido_para_empresa(note, cnpj)
        if direction=='nao_pertence':raise HTTPException(409,'A nota não pertence ao CNPJ da empresa ativa')
        note['sentido'] = direction
        financial_id = str(form.get('finance_source_id') or '').strip()
        proposals = []
        if financial_id:
            with _db() as db:
                source_tables(db)
                row = db.execute("SELECT rows_json FROM v08_sources WHERE company_id=? AND kind='finance' AND id=?",(cid,financial_id)).fetchone()
            if not row:raise HTTPException(404,'Relatório financeiro não encontrado para esta empresa')
            rows = json.loads(row[0])
            financial = [{**entry,'id':i} for i,entry in enumerate(rows)]
            proposals = sugerir_vinculos([note], financial)
        return {'preview_only':True,'saved':False,'confirmed':False,'note':note,
                'proposals':proposals,
                'warning':'Nota fiscal não é comprovante de pagamento. Prévia não foi salva nem cruzada automaticamente; nenhuma baixa ou lançamento efetuado.'}
    finally:
        await form.close()
