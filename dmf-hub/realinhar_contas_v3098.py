"""v3.0.98 — contas novas do Saldovera × plano reimportado do sistema contábil: acha o que não bate e realinha.

Caso real (REDE LONGEVUS, set/2026): o Saldovera criou as contas novas 1192 a 1232 olhando o plano importado dias antes.
Nesse meio tempo o sistema contábil usou esses mesmos códigos reduzidos para outras contas (fornecedores em 2.1.3.01.00.x).
O TXT das contas novas não criou nada com esses códigos e os lançamentos do TXT das provisões caíram nas contas da
Domínio (ex.: a despesa 1201 foi parar em "DETALHE LOCAÇÃO DE TOLDOS").

Depois de importar o plano atualizado do sistema contábil, para cada conta nova:
- o código existe no sistema contábil com a mesma conta (mesmo nome)          → 'confirmada' (a classificação passa a ser a do sistema contábil);
- o código existe no sistema contábil com OUTRA conta                           → conflito:
    · há no sistema contábil uma conta com o mesmo nome (criada lá à mão), num grupo que existe no plano → 'usar' essa conta;
    · senão → 'criar': novo código reduzido livre, classificação mantida se ainda livre (senão a próxima do grupo),
      e a conta volta para "a enviar" no TXT das contas novas;
- o código ainda não veio do sistema contábil, mas a classificação já é de outra conta lá → 'reclassificar'.
Aplicar troca o código em todas as regras de conta do Saldovera (provisões, notas XML, motor do banco, sócios, folha),
tira o código antigo da lista "sem centro de custo" e guarda o histórico (de → para, quem, quando). Lançamentos já
importados no sistema contábil NÃO são mexidos: o operador exclui lá e gera o TXT de novo.
"""
from __future__ import annotations

import re
import unicodedata
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException, Request

router = APIRouter(prefix='/api/v22')

# tabelas de regra que guardam código de conta (não mexe em Razão/balancete: são dados que vieram da Domínio)
REFERENCIAS = (
    ('notas_mv_regras_v353', ('debito', 'credito')),
    ('notas_mv_excecoes_v353', ('debito',)),
    ('notas_mv_contas_v363', ('debito',)),
    ('notas_xml_ncm_v363', ('debito',)),
    ('notas_xml_item_v3723', ('debito',)),
    ('notas_xml_produto_v3725', ('debito',)),
    ('motor_rules_v109', ('account',)),
    ('motor_parties_v109', ('account_in', 'account_out')),
    ('socios_v200', ('conta_entrada', 'conta_saida')),
    ('folha_contas_v20', ('conta',)),
)


def _agora():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


def _n(s) -> str:
    return re.sub(r'[^A-Z0-9]', '', unicodedata.normalize('NFKD', str(s or '').upper()).encode('ascii', 'ignore').decode())


def mesmo_nome(a, b) -> bool:
    x, y = _n(a), _n(b)
    if not x or not y:
        return False
    if x == y:
        return True
    curto, longo = sorted((x, y), key=len)
    return len(curto) >= 15 and longo.startswith(curto)


def _tabelas(db):
    db.execute('CREATE TABLE IF NOT EXISTS contas_realinhadas_v3098 (company_id TEXT, de TEXT, para TEXT, acao TEXT, '
               'classe_de TEXT, classe_para TEXT, descricao TEXT, motivo TEXT, por TEXT, em TEXT)')


def _dominio(db, cid):
    """Plano da última versão importada: code → (classificação, S/A, descrição)."""
    v = db.execute('SELECT id FROM plan_versions WHERE company_id=? ORDER BY created_at DESC LIMIT 1', (cid,)).fetchone()
    if not v:
        return None, {}
    return v, {c: (cls or '', 'A' if an else 'S', d) for c, cls, d, an in db.execute(
        'SELECT code,class_code,description,analytical FROM plan_accounts WHERE company_id=? AND version_id=?', (cid, v[0]))}


def _ordem(cls):
    return [int(p) if p.isdigit() else 0 for p in cls.split('.')]


def analisar(db, cid, mapa: dict | None = None) -> dict:
    """Prévia: o que fazer com cada conta nova que não bate com o plano importado. mapa = {código antigo: código da
    Domínio} escolhido pelo operador (vale sobre a busca por nome)."""
    import contas_novas_v358 as CN
    CN._tabelas(db)
    v, dom = _dominio(db, cid)
    if not v:
        raise HTTPException(409, 'Importe o plano de contas da empresa primeiro')
    mapa = {str(k).strip(): str(x).strip() for k, x in (mapa or {}).items() if str(x or '').strip()}
    novas = CN.novas(db, cid)
    cods_novas = {n['code'] for n in novas}
    classes_dom = {cls: c for c, (cls, _t, _d) in dom.items() if cls}
    sinteticas = {cls for cls, t, _d in dom.values() if t == 'S'}
    acoes, conflito = [], []
    for n in novas:
        p = dom.get(n['code'])
        if p and (p[0] == n['class_code'] or mesmo_nome(p[2], n['descricao'])):
            if p[0] != n['class_code'] or p[1] != n['tipo']:
                acoes.append({'acao': 'confirmada', 'de': n['code'], 'para': n['code'], 'classe_de': n['class_code'], 'classe_para': p[0],
                              'descricao': n['descricao'], 'tipo': p[1],
                              'motivo': f'O sistema contábil tem a conta {n["code"]} em {p[0]}: o Saldovera passa a usar essa classificação.'})
            continue
        if p:
            conflito.append((n, f'No sistema contábil o código {n["code"]} é {p[0]} {p[2]}'))
        elif n['class_code'] in classes_dom and classes_dom[n['class_code']] != n['code']:
            c = classes_dom[n['class_code']]
            conflito.append((n, f'No sistema contábil a classificação {n["class_code"]} é da conta {c} {dom[c][2]}'))
    if not conflito:
        return {'acoes': acoes, 'conflitos': 0, 'versao': v[0]}
    usados_cod = set(dom) | cods_novas
    usados_cls = set(classes_dom) | {n['class_code'] for n in novas if n['code'] not in {x['code'] for x, _ in conflito}}
    proximo = max(int(c) for c in usados_cod if c.isdigit()) + 1
    conflito.sort(key=lambda x: int(x[0]['code']) if x[0]['code'].isdigit() else 0)
    alvos = {}
    for n, _m in conflito:
        alvo = mapa.get(n['code'])
        if not alvo:
            alvo = next((c for c, (cls, t, d) in sorted(dom.items(), key=lambda x: int(x[0]) if x[0].isdigit() else 0)
                         if t == n['tipo'] and c not in cods_novas and cls.split('.')[0] == n['class_code'].split('.')[0]
                         and cls.rsplit('.', 1)[0] in sinteticas and mesmo_nome(d, n['descricao'])), None)
        alvos[n['code']] = alvo
    # quem vai ser criada de novo guarda a própria classificação quando a Domínio não a usa (evita efeito cascata)
    usados_cls |= {n['class_code'] for n, _m in conflito if not alvos[n['code']] and n['class_code'] not in classes_dom}
    for n, motivo in conflito:
        alvo = alvos[n['code']]
        if alvo and mapa.get(n['code']):
            if alvo not in dom:
                raise HTTPException(422, f'A conta {alvo} escolhida para {n["code"]} não está no plano importado')
            if dom[alvo][1] != n['tipo']:
                raise HTTPException(422, f'A conta {alvo} é {"sintética" if dom[alvo][1] == "S" else "analítica"} e a {n["code"]} não')
        if alvo:
            acoes.append({'acao': 'usar', 'de': n['code'], 'para': alvo, 'classe_de': n['class_code'], 'classe_para': dom[alvo][0],
                          'descricao': dom[alvo][2], 'tipo': n['tipo'],
                          'motivo': f'{motivo}. A conta "{n["descricao"]}" já existe no sistema contábil como {alvo}' + (' (escolhida pelo operador)' if mapa.get(n['code']) else '') + '.'})
            continue
        if n['tipo'] == 'S':
            acoes.append({'acao': 'manual', 'de': n['code'], 'para': '', 'classe_de': n['class_code'], 'classe_para': '',
                          'descricao': n['descricao'], 'tipo': 'S', 'motivo': f'{motivo}. Conta sintética (grupo): corrija à mão.'})
            continue
        cls = n['class_code']
        if cls in classes_dom:
            pai, ult = cls.rsplit('.', 1)
            larg, seq = len(ult), 1
            while f'{pai}.{str(seq).zfill(larg)}' in usados_cls:
                seq += 1
            cls = f'{pai}.{str(seq).zfill(larg)}'
        usados_cls.add(cls)
        novo = n['code'] if n['code'] not in dom else str(proximo)
        if novo != n['code']:
            proximo += 1
        acoes.append({'acao': 'criar' if novo != n['code'] else 'reclassificar', 'de': n['code'], 'para': novo,
                      'classe_de': n['class_code'], 'classe_para': cls, 'descricao': n['descricao'], 'tipo': n['tipo'],
                      'motivo': f'{motivo}. A conta "{n["descricao"]}" vai para o sistema contábil como {novo} · {cls} (TXT das contas novas).'})
    return {'acoes': acoes, 'conflitos': len(conflito), 'versao': v[0]}


def _trocar_referencias(db, cid, de, para) -> dict:
    feitos = {}
    for t, cols in REFERENCIAS:
        for c in cols:
            try:
                n = db.execute(f'UPDATE OR IGNORE "{t}" SET "{c}"=? WHERE company_id=? AND "{c}"=?', (para, cid, de)).rowcount
            except Exception:       # tabela ainda não criada nesta instalação
                continue
            if n:
                feitos[f'{t}.{c}'] = feitos.get(f'{t}.{c}', 0) + n
    return feitos


def aplicar(db, cid, mapa=None, por='operador') -> dict:
    import contas_novas_v358 as CN
    r = analisar(db, cid, mapa)
    _tabelas(db)
    v = (r['versao'],)
    em, total = _agora(), {}
    feitas = [a for a in r['acoes'] if a['acao'] != 'manual']
    for a in feitas:
        de, para = a['de'], a['para']
        if a['acao'] == 'confirmada':
            db.execute('UPDATE contas_novas_v358 SET class_code=?, tipo=? WHERE company_id=? AND code=?', (a['classe_para'], a['tipo'], cid, de))
            if _existe(db, 'motor_plan_extra_v109'):
                db.execute('UPDATE motor_plan_extra_v109 SET class_code=? WHERE company_id=? AND code=?', (a['classe_para'], cid, de))
        elif a['acao'] == 'usar':
            db.execute('DELETE FROM contas_novas_v358 WHERE company_id=? AND code=?', (cid, de))
            if _existe(db, 'motor_plan_extra_v109'):
                db.execute('DELETE FROM motor_plan_extra_v109 WHERE company_id=? AND code=?', (cid, de))
        else:   # criar / reclassificar
            db.execute('DELETE FROM contas_novas_v358 WHERE company_id=? AND code=?', (cid, de))
            if _existe(db, 'motor_plan_extra_v109'):
                db.execute('DELETE FROM motor_plan_extra_v109 WHERE company_id=? AND code=?', (cid, de))
            db.execute('INSERT INTO contas_novas_v358 VALUES (?,?,?,?,?,?,?)', (cid, para, a['classe_para'], a['tipo'], a['descricao'], em, None))
            CN._plano_ativo_inclui(db, cid, v, para, a['classe_para'], a['tipo'], a['descricao'])
        if para != de:
            for k, n in _trocar_referencias(db, cid, de, para).items():
                total[k] = total.get(k, 0) + n
        db.execute('INSERT INTO contas_realinhadas_v3098 VALUES (?,?,?,?,?,?,?,?,?,?)',
                   (cid, de, para, a['acao'], a['classe_de'], a['classe_para'], a['descricao'], a['motivo'], por, em))
    trocados = {a['de'] for a in feitas if a['para'] != a['de']}
    if trocados and _existe(db, 'notas_sem_cc_v3097'):
        row = db.execute('SELECT contas FROM notas_sem_cc_v3097 WHERE company_id=?', (cid,)).fetchone()
        if row:
            fica = [c for c in (row[0] or '').split(',') if c and c not in trocados]
            db.execute('UPDATE notas_sem_cc_v3097 SET contas=?, em=? WHERE company_id=?', (','.join(fica), em, cid))
    return {'acoes': r['acoes'], 'aplicadas': len(feitas), 'referencias': total,
            'a_enviar': sum(1 for a in feitas if a['acao'] in ('criar', 'reclassificar'))}


def _existe(db, t):
    return bool(db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (t,)).fetchone())


def historico(db, cid):
    _tabelas(db)
    return [dict(zip(('de', 'para', 'acao', 'classe_de', 'classe_para', 'descricao', 'motivo', 'por', 'em'), r)) for r in db.execute(
        'SELECT de,para,acao,classe_de,classe_para,descricao,motivo,por,em FROM contas_realinhadas_v3098 WHERE company_id=? ORDER BY em DESC, CAST(de AS INTEGER)', (cid,))]


def _ctx(req, company_id, gravar=False):
    from hub_api import _db, _local
    from hub_setup import only
    _local(req, gravar)
    return only(company_id), _db


@router.get('/company/{company_id}/contas-novas/conferir-dominio')
def rota_conferir(company_id: str, req: Request):
    cid, _db = _ctx(req, company_id)
    with _db() as db:
        r = analisar(db, cid)
        r['historico'] = historico(db, cid)[:200]
    return r


@router.post('/company/{company_id}/contas-novas/realinhar')
async def rota_realinhar(company_id: str, req: Request):
    cid, _db = _ctx(req, company_id, True)
    o = await req.json()
    if o.get('confirmar') is not True:
        raise HTTPException(409, 'Confira a prévia e confirme a correção')
    try:
        from titular_v3095 import quem
        por = quem(req)
    except Exception:
        por = 'operador'
    with _db() as db:
        return aplicar(db, cid, o.get('mapa') or {}, por)
