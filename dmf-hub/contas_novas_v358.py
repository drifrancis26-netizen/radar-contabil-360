"""v3.0.58: contas contábeis criadas no Saldovera (ainda não existem no sistema contábil) → TXT de importação do plano no sistema contábil.

Leiaute (o mesmo do plano exportado pelo sistema contábil):  reduzido;classificação;S|A;descrição;;
Regras: o código reduzido e a classificação não podem repetir nenhuma conta do plano nem outra conta nova; a conta fica
debaixo de uma sintética que já existe (no plano ou criada aqui antes) e o último nível segue a largura dos irmãos.
A conta analítica criada vale na hora em todo o Saldovera (entra no plano ativo e na tabela de contas incluídas), e o
arquivo é para importar no sistema contábil ANTES dos lançamentos que a usam.
"""
import re
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import Response

router = APIRouter(prefix='/api/v22')
MAX_DESC = 60


def _agora():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


def _ctx(req, company_id, gravar=False):
    from hub_api import _db, _local
    from hub_setup import only
    _local(req, gravar)
    return only(company_id), _db


def _tabelas(db):
    db.execute('CREATE TABLE IF NOT EXISTS contas_novas_v358 (company_id TEXT, code TEXT, class_code TEXT, tipo TEXT, '
               'descricao TEXT, criada_em TEXT, exportada_em TEXT, PRIMARY KEY(company_id, code))')


def novas(db, cid):
    _tabelas(db)
    return [dict(zip(('code', 'class_code', 'tipo', 'descricao', 'criada_em', 'exportada_em'), r)) for r in db.execute(
        'SELECT code,class_code,tipo,descricao,criada_em,exportada_em FROM contas_novas_v358 WHERE company_id=? ORDER BY class_code', (cid,))]


def _todas(db, cid):
    """Plano importado (todas, sintéticas inclusive) + contas novas: code → (classificação, S/A, descrição, nova?)."""
    out = {}
    v = db.execute('SELECT id FROM plan_versions WHERE company_id=? ORDER BY created_at DESC LIMIT 1', (cid,)).fetchone()
    if v:
        for code, cls, desc, an in db.execute('SELECT code,class_code,description,analytical FROM plan_accounts WHERE company_id=? AND version_id=?', (cid, v[0])):
            out[code] = (cls or '', 'A' if an else 'S', desc, False)
    for n in novas(db, cid):
        out[n['code']] = (n['class_code'], n['tipo'], n['descricao'], True)
    return out, v


def _sugestao(todas, pai):
    """Próximo código reduzido livre e próxima classificação debaixo da sintética 'pai'."""
    nums = [int(c) for c in todas if c.isdigit()]
    code = str(max(nums) + 1 if nums else 1)
    filhos = [cls for cls, *_ in todas.values() if cls.startswith(pai + '.') and '.' not in cls[len(pai) + 1:]]
    larg = max((len(f.rsplit('.', 1)[1]) for f in filhos), default=_largura_nivel(todas, pai.count('.') + 1))
    usados = {int(f.rsplit('.', 1)[1]) for f in filhos if f.rsplit('.', 1)[1].isdigit()}
    seq = 1
    while seq in usados:
        seq += 1
    return code, f'{pai}.{str(seq).zfill(larg)}'


def _largura_nivel(todas, nivel):
    """Largura do segmento no nível (0 = 1º) olhando o plano todo: segue a máscara da empresa."""
    ws = [len(cls.split('.')[nivel]) for cls, *_ in todas.values() if cls and cls.count('.') >= nivel]
    return max(set(ws), key=ws.count) if ws else 2


def _plano_ativo_inclui(db, cid, v, code, cls, tipo, desc):
    if not v:
        return
    db.execute('INSERT OR REPLACE INTO plan_accounts VALUES (?,?,?,?,?,?)', (v[0], cid, code, cls, desc, 1 if tipo == 'A' else 0))
    if tipo == 'A':
        from hub_motor_v109 import _schema
        _schema(db)
        db.execute('INSERT OR REPLACE INTO motor_plan_extra_v109 VALUES (?,?,?,?,?)', (cid, code, cls, desc, _agora()))


def _avisos_longevus(todas, cls, desc):
    """v3.0.220 (M-6): avisos das regras de plano de contas da Rede Longevus — AVISO, não bloqueio.
    (1) uma conta de passivo por fornecedor; (2) confirmar a máscara do grupo 2.1.3.01.* antes de criar contas
    nele; (3) pessoas físicas e adiantamentos vão em 2.1.1.03.02."""
    avisos = []
    if cls.startswith('2.1.3.'):
        avisos.append('Confira a máscara do grupo 2.1.3.01.* no plano antes de importar esta conta no sistema contábil.')
    if cls.startswith('2.1.'):
        parecida = next((f'{c} {d}' for c, (k, _, d, _) in todas.items()
                         if k.startswith('2.1.') and d and d.upper() == desc.upper()), None)
        if parecida:
            avisos.append(f'Já existe conta de passivo com a mesma descrição ({parecida}): a regra da Longevus é '
                          f'uma conta de passivo por fornecedor — confira se não é a mesma conta.')
    if any(p in desc.upper() for p in ('ADIANTAMENTO', 'PESSOA FISICA', 'PESSOA FÍSICA')) and not cls.startswith('2.1.1.03.02'):
        avisos.append('Pessoas físicas e adiantamentos vão na conta 2.1.1.03.02 (confira a conta analítica no plano da empresa).')
    return avisos


@router.get('/company/{company_id}/contas-novas')
def rota_lista(company_id: str, req: Request, pai: str = ''):
    cid, _db = _ctx(req, company_id)
    with _db() as db:
        _tabelas(db)
        todas, _ = _todas(db, cid)
        r = {'contas': novas(db, cid),
             'sinteticas': sorted(({'code': c, 'class_code': cls, 'description': d} for c, (cls, t, d, _) in todas.items() if t == 'S' and cls),
                                  key=lambda x: [int(p) if p.isdigit() else 0 for p in x['class_code'].split('.')])}
        if pai:
            if not any(cls == pai and t == 'S' for cls, t, *_ in todas.values()):
                raise HTTPException(404, 'Grupo (conta sintética) não encontrado')
            r['sugestao'] = dict(zip(('code', 'class_code'), _sugestao(todas, pai)))
    r['pendentes'] = sum(1 for c in r['contas'] if not c['exportada_em'])
    return r


@router.post('/company/{company_id}/contas-novas')
async def rota_criar(company_id: str, req: Request):
    cid, _db = _ctx(req, company_id, True)
    o = await req.json()
    code = str(o.get('code') or '').strip()
    cls = str(o.get('class_code') or '').strip()
    tipo = 'S' if str(o.get('tipo') or 'A').upper() == 'S' else 'A'
    desc = re.sub(r'\s+', ' ', str(o.get('descricao') or '')).strip().upper()
    if not re.fullmatch(r'\d{1,7}', code):
        raise HTTPException(422, 'Código reduzido: só números, até 7 dígitos')
    if not re.fullmatch(r'\d+(\.\d+)+', cls):
        raise HTTPException(422, 'Classificação no formato da máscara (ex.: 2.1.1.03.03.036)')
    if not desc or ';' in desc:
        raise HTTPException(422, 'Informe a descrição (sem ponto e vírgula)')
    if len(desc) > MAX_DESC:
        raise HTTPException(422, f'Descrição com até {MAX_DESC} letras')
    with _db() as db:
        _tabelas(db)
        todas, v = _todas(db, cid)
        if not v:
            raise HTTPException(409, 'Importe o plano de contas da empresa primeiro')
        if code in todas:
            c = todas[code]
            raise HTTPException(409, f'O código reduzido {code} já existe: {c[0]} {c[2]}')
        mesma = next((f'{c} {d}' for c, (k, _, d, _n) in todas.items() if k == cls), None)
        if mesma:
            raise HTTPException(409, f'A classificação {cls} já existe: conta {mesma}')
        pai = cls.rsplit('.', 1)[0]
        tp = next((t for k, t, *_ in todas.values() if k == pai), None)
        if tp is None:
            raise HTTPException(409, f'O grupo {pai} não existe no plano: crie primeiro a conta sintética dele')
        if tp != 'S':
            raise HTTPException(409, f'O grupo {pai} é uma conta analítica: a conta nova precisa ficar debaixo de uma sintética')
        irmaos = [k.rsplit('.', 1)[1] for k, *_ in todas.values() if k.startswith(pai + '.') and '.' not in k[len(pai) + 1:]]
        larg = max((len(i) for i in irmaos), default=_largura_nivel(todas, cls.count('.')))
        if len(cls.rsplit('.', 1)[1]) != larg:
            raise HTTPException(409, f'O último nível da classificação tem {larg} dígitos neste grupo (ex.: {pai}.{"1".zfill(larg)})')
        db.execute('INSERT INTO contas_novas_v358 VALUES (?,?,?,?,?,?,?)', (cid, code, cls, tipo, desc, _agora(), None))
        _plano_ativo_inclui(db, cid, v, code, cls, tipo, desc)
        # v3.0.220 (M-6): avisos Longevus (não bloqueiam). Só para a Rede Longevus (CNPJ 56228293000113).
        avisos = []
        try:
            from hub_setup import company_record
            cnpj_emp, _ = company_record(db, cid)
            if re.sub(r'\D', '', cnpj_emp or '') == '56228293000113':
                avisos = _avisos_longevus(todas, cls, desc)
        except Exception:
            pass
    return {'saved': True, 'avisos': avisos, 'conta': {'code': code, 'class_code': cls, 'tipo': tipo, 'description': desc, 'analytical': tipo == 'A'}}


@router.delete('/company/{company_id}/contas-novas/{code}')
def rota_apagar(company_id: str, code: str, req: Request):
    cid, _db = _ctx(req, company_id, True)
    with _db() as db:
        _tabelas(db)
        r = db.execute('SELECT exportada_em FROM contas_novas_v358 WHERE company_id=? AND code=?', (cid, code)).fetchone()
        if not r:
            raise HTTPException(404, 'Conta nova não encontrada')
        if r[0]:
            raise HTTPException(409, 'Esta conta já foi para o sistema contábil: exclua lá e reimporte o plano')
        filhos = db.execute("SELECT code FROM contas_novas_v358 WHERE company_id=? AND class_code LIKE (SELECT class_code FROM contas_novas_v358 "
                            "WHERE company_id=? AND code=?) || '.%'", (cid, cid, code)).fetchone()
        if filhos:
            raise HTTPException(409, f'Exclua antes a conta {filhos[0]}, que está debaixo desta')
        db.execute('DELETE FROM contas_novas_v358 WHERE company_id=? AND code=?', (cid, code))
        db.execute('DELETE FROM motor_plan_extra_v109 WHERE company_id=? AND code=?', (cid, code))
        v = db.execute('SELECT id FROM plan_versions WHERE company_id=? ORDER BY created_at DESC LIMIT 1', (cid,)).fetchone()
        if v:
            db.execute('DELETE FROM plan_accounts WHERE company_id=? AND version_id=? AND code=?', (cid, v[0], code))
    return {'deleted': True}


@router.get('/company/{company_id}/contas-novas/dominio.txt')
def rota_txt(company_id: str, req: Request, todas: int = 0):
    """Contas ainda não exportadas (ou todas, com todas=1), em ordem de classificação: o grupo vem antes das contas dele."""
    cid, _db = _ctx(req, company_id, True)      # v3.0.158: marca as contas como enviadas: exige o token da tela (CSRF)
    with _db() as db:
        cs = [c for c in novas(db, cid) if todas or not c['exportada_em']]
        if not cs:
            raise HTTPException(409, 'Nenhuma conta nova para enviar ao sistema contábil' + ('' if todas else ' (as criadas já foram; marque "todas" para gerar de novo)'))
        cs.sort(key=lambda c: [int(p) for p in c['class_code'].split('.')])
        body = ''.join(f"{c['code']};{c['class_code']};{c['tipo']};{c['descricao']};;\r\n" for c in cs).encode('cp1252', errors='replace')
        db.executemany('UPDATE contas_novas_v358 SET exportada_em=? WHERE company_id=? AND code=?', [(_agora(), cid, c['code']) for c in cs])
    return Response(body, media_type='text/plain; charset=windows-1252',
                    headers={'Content-Disposition': f'attachment; filename="CONTAS_NOVAS_{datetime.now():%d-%m-%Y}.txt"', 'X-DMF-Contas': str(len(cs))})
