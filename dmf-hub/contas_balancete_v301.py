"""v3.0.1: Contas do balancete — quais contas já estão conciliadas no mês (pedido da equipe).

A partir de um balancete importado (o mesmo de Demonstrativos), lista as contas analíticas com o saldo final e
deixa a equipe marcar a situação de cada uma: pendente, em análise, conciliada ou não se aplica, com observação,
quem marcou e quando. A marcação vale por empresa + conta + data final do balancete (o mês fechado).

O Saldovera mostra a evidência que já tem, sem marcar sozinho (decisão é humana):
- Razão importado da conta: quantos lançamentos estão conciliados e se o saldo final confere com o balancete;
- conta bancária cadastrada na Conciliação: atalho para conferir lá.
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation

from fastapi import APIRouter, HTTPException, Request

from hub_api import _db, _local
from hub_setup import company_record, only

router = APIRouter(prefix='/api/v14')
SITUACOES = ('pendente', 'analise', 'conciliada', 'nao_aplica')


def _schema(db):
    db.execute('''CREATE TABLE IF NOT EXISTS contas_balancete_v301 (company_id TEXT NOT NULL, fim TEXT NOT NULL, conta TEXT NOT NULL,
        situacao TEXT NOT NULL, obs TEXT NOT NULL DEFAULT '', por TEXT NOT NULL, em TEXT NOT NULL, PRIMARY KEY(company_id, fim, conta))''')


def _dec(v):
    s = str(v or '').strip().replace(' ', '')
    neg = s.endswith('C') or s.startswith('-')
    s = s.rstrip('DC').lstrip('-')
    if ',' in s:
        s = s.replace('.', '').replace(',', '.')
    try:
        d = Decimal(s or '0')
    except InvalidOperation:
        d = Decimal(0)
    return -d if neg else d


def _quem(req):
    try:
        import acesso_v301
        u = acesso_v301.usuario(req)
    except Exception:
        u = None
    return (u or {}).get('nome') or (u or {}).get('email') or 'Este computador'


def _razoes(db, cid):
    """Contas com Razão importado: período, saldo final e quantos lançamentos já estão conciliados."""
    try:
        import razao_v14 as RZ
        RZ._schema(db)
        out = {}
        for conta, ini, fim, saldo, lj in db.execute('SELECT conta,inicio,fim,saldo_final,lancamentos_json FROM razao_v14_contas WHERE company_id=?', (cid,)):
            itens = json.loads(lj)
            ocup, _ = RZ._ocupadas({x['k']: x for x in itens}, RZ._ativas(db, cid, conta))
            out[str(conta)] = {'inicio': ini, 'fim': fim, 'saldo_final': Decimal(saldo), 'lancamentos': len(itens),
                               'conciliados': sum(1 for x in itens if x['k'] in ocup)}
        return out
    except Exception:
        return {}


@router.get('/company/{company_id}/contas-balancete')
def listar(company_id: str, req: Request, balancete: str = ''):
    _local(req, False)
    cid = only(company_id)
    from hub_v08 import ensure_plan
    import demonstrativos_v1 as DM
    version = ensure_plan(cid)['version_id']
    with _db() as db:
        _schema(db); DM._schema(db)
        company_record(db, cid)
        bals = DM._balancetes(db, cid, version)
        lista = [{k: b[k] for k in ('id', 'filename', 'start', 'end', 'label', 'count')} for b in bals]
        if not bals:
            return {'balancetes': [], 'base': None, 'contas': [], 'resumo': {}}
        base = next((b for b in bals if b['id'] == balancete), bals[0])
        fim = base['end'] or ''
        marcas = {r[0]: {'situacao': r[1], 'obs': r[2], 'por': r[3], 'em': r[4]} for r in db.execute(
            'SELECT conta,situacao,obs,por,em FROM contas_balancete_v301 WHERE company_id=? AND fim=?', (cid, fim))}
        razoes = _razoes(db, cid)
        bancos = {str(r[0]): r[1] for r in db.execute('SELECT dominio_code,name FROM bank_accounts WHERE company_id=? AND dominio_code<>?', (cid, ''))}
    contas = []
    rows = base['_data'].get('rows') or []
    from hierarquia import com_filhas
    pais = com_filhas(str(r.get('classificacao') or '') for r in rows)   # sem a coluna "analítica": folha da hierarquia
    for r in rows:
        an = r.get('analitica')
        if (str(an).upper() not in ('SIM', 'S', 'TRUE', '1')) if an not in (None, '') else (str(r.get('classificacao') or '') in pais):
            continue
        cod = str(r.get('codigo') or '')
        saldo = _dec(r.get('saldo_atual'))
        ev = None
        rz = razoes.get(cod)
        if rz and rz['lancamentos']:
            confere = rz['fim'] == fim and abs(rz['saldo_final']) == abs(saldo)
            tudo = rz['conciliados'] == rz['lancamentos']
            ev = {'tipo': 'razao', 'ok': bool(confere and tudo), 'link': f'/razao?c={cid}&conta={cod}',
                  'texto': f'Razão {rz["inicio"]} a {rz["fim"]}: {rz["conciliados"]} de {rz["lancamentos"]} conciliados'
                           + ('' if rz['fim'] == fim else ' · período diferente do balancete')
                           + ('' if rz['fim'] != fim or abs(rz['saldo_final']) == abs(saldo) else ' · saldo final diferente do balancete')}
        elif cod in bancos:
            ev = {'tipo': 'banco', 'ok': False, 'link': f'/conciliar?c={cid}', 'texto': f'Conta bancária ({bancos[cod]}): confira na Conciliação'}
        m = marcas.get(cod, {})
        contas.append({'codigo': cod, 'classificacao': r.get('classificacao') or '', 'descricao': r.get('descricao') or '',
                       'grupo': r.get('grupo') or '', 'saldo_anterior': str(_dec(r.get('saldo_anterior_relatorio') or r.get('saldo_anterior'))),
                       'debito': str(_dec(r.get('debito'))), 'credito': str(_dec(r.get('credito'))), 'saldo': str(saldo),
                       'situacao': m.get('situacao', 'pendente'), 'obs': m.get('obs', ''), 'por': m.get('por', ''), 'em': m.get('em', ''),
                       'evidencia': ev})
    return {'balancetes': lista, 'base': {k: base[k] for k in ('id', 'filename', 'start', 'end', 'label')}, 'contas': contas}


@router.post('/company/{company_id}/contas-balancete/marca')
async def marcar(company_id: str, req: Request):
    _local(req)
    cid = only(company_id)
    o = await req.json()
    fim, situacao = str(o.get('fim') or ''), str(o.get('situacao') or '')
    contas = o.get('contas') if isinstance(o.get('contas'), list) else [o.get('conta')]
    contas = [str(c) for c in contas if c]
    if not re.fullmatch(r'\d{2}/\d{2}/\d{4}', fim):
        raise HTTPException(422, 'Data final do balancete inválida')
    if situacao not in SITUACOES:
        raise HTTPException(422, 'Situação inválida')
    if not contas or len(contas) > 2000 or not all(re.fullmatch(r'[0-9A-Za-z.\-]{1,30}', c) for c in contas):
        raise HTTPException(422, 'Conta inválida')
    obs = str(o.get('obs') or '').strip()
    if len(obs) > 500:
        raise HTTPException(422, 'A observação deve ter até 500 caracteres. O texto não foi salvo nem cortado.')
    quem, agora = _quem(req), datetime.now(timezone.utc).isoformat(timespec='seconds')
    with _db() as db:
        _schema(db)
        company_record(db, cid)
        for c in contas:
            if 'obs' in o:
                db.execute('INSERT OR REPLACE INTO contas_balancete_v301 VALUES (?,?,?,?,?,?,?)', (cid, fim, c, situacao, obs, quem, agora))
            else:      # só a situação mudou: mantém a observação que já havia
                db.execute('''INSERT INTO contas_balancete_v301 VALUES (?,?,?,?,'',?,?) ON CONFLICT(company_id,fim,conta)
                    DO UPDATE SET situacao=excluded.situacao, por=excluded.por, em=excluded.em''', (cid, fim, c, situacao, quem, agora))
        # voltar a "pendente" sem observação = sem marcação
        db.execute("DELETE FROM contas_balancete_v301 WHERE company_id=? AND fim=? AND situacao='pendente' AND obs=''", (cid, fim))
    return {'ok': True, 'contas': len(contas), 'situacao': situacao, 'por': quem, 'em': agora}


@router.get('/company/{company_id}/contas-balancete.xlsx')
def exportar_excel(company_id: str, req: Request, balancete: str = '', grupo: str = 'patr',
                   situacao: str = '', q: str = '', com_saldo: bool = True):
    """Exporta exatamente o recorte consultado, incluindo observações completas."""
    import io
    import unicodedata
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from fastapi.responses import StreamingResponse
    if grupo not in ('patr', 'todas') or (situacao and situacao not in SITUACOES):
        raise HTTPException(422, 'Filtro de contas inválido')
    data = listar(company_id, req, balancete)
    if not data.get('base'):
        raise HTTPException(409, 'Importe um balancete antes de exportar')
    if balancete and data['base']['id'] != balancete:
        raise HTTPException(422, 'Balancete não pertence à empresa selecionada')
    def normalizar(s):
        return ''.join(c for c in unicodedata.normalize('NFD', str(s).lower()) if not unicodedata.combining(c))
    termos = normalizar(q).split()
    rows = [c for c in data['contas']
            if (grupo == 'todas' or re.match(r'^[12](\.|$)', c['classificacao']))
            and (not situacao or c['situacao'] == situacao)
            and (not com_saldo or any(Decimal(c[k]) != 0 for k in ('saldo', 'debito', 'credito')))
            and all(t in normalizar(' '.join(str(c.get(k) or '') for k in ('classificacao', 'codigo', 'descricao', 'obs'))) for t in termos)]
    nomes = {'pendente':'Pendente', 'analise':'Em análise', 'conciliada':'Conciliada', 'nao_aplica':'Não se aplica'}
    with _db() as db:
        cnpj, nome = company_record(db, only(company_id))
    # Textos vindos de documentos/anotações nunca viram fórmulas do Excel.
    def texto(v):
        s = str(v or '')
        return "'" + s if s.lstrip().startswith(('=', '+', '-', '@')) else s
    wb = Workbook(); ws = wb.active; ws.title = 'Contas do balancete'
    ws.append(['CONTAS DO BALANCETE'])
    ws.append([texto(nome), texto(cnpj)])
    ws.append(['Período', data['base']['start'] + ' a ' + data['base']['end']])
    ws.append(['Filtros', ('Patrimoniais' if grupo == 'patr' else 'Todas as contas') + ' | ' + nomes.get(situacao, 'Todas as situações') + ' | ' + ('Só com saldo ou movimento' if com_saldo else 'Inclui contas sem movimento')])
    ws.append(['Busca', texto(q), 'Contas exportadas', len(rows)])
    ws.append(['Código', 'Classificação', 'Conta', 'Saldo final (R$)', 'Evidência', 'Situação', 'Observação completa', 'Alterado por', 'Data/hora da alteração (UTC)'])
    for c in rows:
        ws.append([texto(c['codigo']), texto(c['classificacao']), texto(c['descricao']), float(Decimal(c['saldo'])),
                   texto((c.get('evidencia') or {}).get('texto')), nomes[c['situacao']], texto(c['obs']), texto(c['por']), texto(c['em'])])
        n = ws.max_row
        ws.cell(n, 4).number_format = '#,##0.00;[Red](#,##0.00)'
        for cell in ws[n]: cell.alignment = Alignment(vertical='top', wrap_text=True)
        ws.row_dimensions[n].height = min(300, max(32, 15 * (len(c['obs']) // 65 + c['obs'].count('\n') + 2)))
    for cell in ws[6]:
        cell.font = Font(color='FFFFFF', bold=True)
        cell.fill = PatternFill('solid', fgColor='103C46')
        cell.alignment = Alignment(wrap_text=True, vertical='center')
    for col, width in zip('ABCDEFGHI', [16, 22, 42, 20, 48, 20, 75, 28, 29]): ws.column_dimensions[col].width = width
    ws.row_dimensions[6].height = 32
    ws.freeze_panes = 'D7'; ws.auto_filter.ref = f'A6:I{max(6, ws.max_row)}'
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.page_setup.orientation = 'landscape'; ws.page_setup.paperSize = ws.PAPERSIZE_A4
    ws.page_setup.fitToWidth = 1; ws.page_setup.fitToHeight = 0
    ws.print_title_rows = '1:6'
    out = io.BytesIO(); wb.save(out); out.seek(0)
    filename = 'Contas_balancete_' + only(company_id) + '_' + data['base']['end'].replace('/', '') + '.xlsx'
    return StreamingResponse(out, media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
                             headers={'Content-Disposition': f'attachment; filename="{filename}"'})
