"""v2.0.0 — Calendário contábil do escritório: prazos de declarações e recolhimentos federais por empresa.

Como funciona: cada obrigação é uma REGRA ("dia 15 do mês seguinte, prorrogado se não for dia útil"), e não uma
data digitada. As datas são calculadas com os feriados nacionais e os dias sem expediente bancário em todo o país
(Carnaval e Corpus Christi). Cada empresa recebe só o que vale para o regime dela (DEFIS só no Simples, ECD e ECF
fora do Simples, IRPJ/CSLL trimestral ou por estimativa conforme a forma de apuração do Lucro Real).

O escritório marca "entregue" ou "não se aplica" por empresa e competência, desliga uma obrigação que não usa,
ajusta a data de uma competência (prorrogação publicada pela Receita) e cadastra obrigações próprias, como as
estaduais (ICMS, EFD ICMS/IPI) e municipais (ISS), que variam por local.

Limites assumidos e mostrados na tela: as regras seguem a legislação federal em vigor quando foram escritas; a
Receita publica a agenda tributária todo mês e pode prorrogar prazos. A tela pede para conferir a agenda oficial.
"""
from __future__ import annotations

import json
import re
import secrets
from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter, HTTPException, Request

from hub_api import _db, _local

router = APIRouter(prefix='/api/v20')
REAL, PRES, SIMP = 'Lucro Real', 'Lucro Presumido', 'Simples Nacional'
TODOS = (REAL, PRES, SIMP, 'Outro / confirmar', '')

# id, nome, tipo, periodicidade, regimes, regra, nota
# regra: (base, valor, ajuste) — base: 'dia' (dia N do mês alvo), 'util' (N-ésimo dia útil), 'ultimo_util', 'data' (dia/mês fixos)
#        alvo: meses depois do fim da competência (1 = mês seguinte); ajuste: 'antecipa' | 'prorroga' | None
CATALOGO = [
    ('dctfweb', 'DCTFWeb', 'declaração', 'mensal', TODOS, ('ultimo_util', 0, 1, None), 'Contribuições previdenciárias, IRRF e demais tributos do MIT.'),
    ('reinf', 'EFD-Reinf', 'declaração', 'mensal', TODOS, ('dia', 15, 1, 'prorroga'), 'Retenções e serviços tomados/prestados.'),
    ('esocial', 'eSocial (eventos periódicos)', 'declaração', 'mensal', TODOS, ('dia', 15, 1, 'antecipa'), 'Folha do mês: remunerações e pagamentos.'),
    ('fgts', 'FGTS Digital (guia)', 'pagamento', 'mensal', TODOS, ('dia', 20, 1, 'antecipa'), ''),
    ('inss', 'Contribuições previdenciárias (DARF da DCTFWeb)', 'pagamento', 'mensal', (REAL, PRES, 'Outro / confirmar', ''), ('dia', 20, 1, 'antecipa'), ''),
    ('irrf', 'IRRF', 'pagamento', 'mensal', TODOS, ('dia', 20, 1, 'antecipa'), 'Quando houver retenção no mês.'),
    ('das', 'PGDAS-D e DAS', 'pagamento', 'mensal', (SIMP,), ('dia', 20, 1, 'prorroga'), ''),
    ('piscofins', 'PIS e COFINS', 'pagamento', 'mensal', (REAL, PRES), ('dia', 25, 1, 'antecipa'), ''),
    ('efdcontrib', 'EFD-Contribuições', 'declaração', 'mensal', (REAL, PRES), ('util', 10, 2, None), '10º dia útil do segundo mês seguinte.'),
    ('irpj_est', 'IRPJ e CSLL — estimativa mensal', 'pagamento', 'mensal', ('real_anual',), ('ultimo_util', 0, 1, None), 'Lucro Real anual: pela receita ou por balancete de suspensão/redução.'),
    ('irpj_tri', 'IRPJ e CSLL — trimestral', 'pagamento', 'trimestral', ('real_trimestral', PRES), ('ultimo_util', 0, 1, None), 'Quota única ou 1ª quota; as demais vencem no último dia útil dos dois meses seguintes.'),
    ('ecd', 'ECD', 'declaração', 'anual', (REAL, PRES), ('data', (6, 'ultimo_util'), 0, None), 'Escrituração Contábil Digital do ano anterior. No Presumido, conforme o caso.'),
    ('ecf', 'ECF', 'declaração', 'anual', (REAL, PRES), ('data', (7, 'ultimo_util'), 0, None), 'Escrituração Contábil Fiscal do ano anterior.'),
    ('defis', 'DEFIS', 'declaração', 'anual', (SIMP,), ('data', (3, 31), 0, None), 'Declaração do Simples Nacional do ano anterior.'),
    ('informe', 'Informe de rendimentos', 'declaração', 'anual', TODOS, ('data', (2, 'ultimo_util'), 0, None), 'Aos beneficiários de rendimentos com retenção no ano anterior.'),
]
POR_ID = {c[0]: c for c in CATALOGO}


# ------------------------------------------------------------------ dias úteis

def _pascoa(ano):
    a, b, c = ano % 19, ano // 100, ano % 100
    d, e = b // 4, b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    L = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * L) // 451
    mes = (h + L - 7 * m + 114) // 31
    dia = ((h + L - 7 * m + 114) % 31) + 1
    return date(ano, mes, dia)


def feriados(ano):
    p = _pascoa(ano)
    fixos = [(1, 1), (4, 21), (5, 1), (9, 7), (10, 12), (11, 2), (11, 15), (11, 20), (12, 25)]
    return {date(ano, m, d) for m, d in fixos} | {p - timedelta(days=48), p - timedelta(days=47), p - timedelta(days=2), p + timedelta(days=60)}


def util(d):
    return d.weekday() < 5 and d not in feriados(d.year)


def _ultimo_util(ano, mes):
    d = date(ano + (mes == 12), mes % 12 + 1, 1) - timedelta(days=1)
    while not util(d):
        d -= timedelta(days=1)
    return d


def _n_util(ano, mes, n):
    d, k = date(ano, mes, 1), 0
    while True:
        if util(d):
            k += 1
            if k == n:
                return d
        d += timedelta(days=1)


def _soma_mes(ano, mes, n):
    t = ano * 12 + (mes - 1) + n
    return t // 12, t % 12 + 1


def vencimento(regra, ano, mes_fim):
    """Data de vencimento para a competência que termina em ano/mes_fim (no anual, ano = ano-calendário)."""
    base, valor, alvo, ajuste = regra
    if base == 'data':
        m, d = valor
        a = ano + 1
        if d == 'ultimo_util':
            return _ultimo_util(a, m)
        dt = date(a, m, d)
        return dt
    a, m = _soma_mes(ano, mes_fim, alvo)
    if base == 'ultimo_util':
        return _ultimo_util(a, m)
    if base == 'util':
        return _n_util(a, m, valor)
    dt = date(a, m, valor)
    if ajuste == 'antecipa':
        while not util(dt):
            dt -= timedelta(days=1)
    elif ajuste == 'prorroga':
        while not util(dt):
            dt += timedelta(days=1)
    return dt


def competencias(per, de, ate, alvo_max=3):
    """Competências cujo vencimento pode cair entre de e ate."""
    out = []
    if per == 'anual':
        return [(str(a), a, 12) for a in range(de.year - 2, ate.year + 1)]
    a, m = _soma_mes(de.year, de.month, -alvo_max)
    while (a, m) <= (ate.year, ate.month):
        if per == 'mensal':
            out.append((f'{a:04d}-{m:02d}', a, m))
        elif m % 3 == 0:
            out.append((f'{a:04d}-T{m // 3}', a, m))
        a, m = _soma_mes(a, m, 1)
    return out


# ------------------------------------------------------------------ banco

def _schema(db):
    db.execute('''CREATE TABLE IF NOT EXISTS cal_status_v200 (company_id TEXT NOT NULL, obrig TEXT NOT NULL, competencia TEXT NOT NULL,
        status TEXT NOT NULL, em TEXT NOT NULL, PRIMARY KEY(company_id, obrig, competencia))''')
    db.execute('''CREATE TABLE IF NOT EXISTS cal_cfg_v200 (obrig TEXT PRIMARY KEY, ativo INTEGER NOT NULL)''')
    db.execute('''CREATE TABLE IF NOT EXISTS cal_data_v200 (obrig TEXT NOT NULL, competencia TEXT NOT NULL, data TEXT NOT NULL, PRIMARY KEY(obrig, competencia))''')
    db.execute('''CREATE TABLE IF NOT EXISTS cal_meta_v200 (chave TEXT PRIMARY KEY, valor TEXT NOT NULL)''')
    db.execute('''CREATE TABLE IF NOT EXISTS cal_proprias_v200 (id TEXT PRIMARY KEY, nome TEXT NOT NULL, tipo TEXT NOT NULL, dia INTEGER NOT NULL,
        alvo INTEGER NOT NULL, ajuste TEXT NOT NULL, regimes_json TEXT NOT NULL, empresas_json TEXT NOT NULL DEFAULT '[]', em TEXT NOT NULL)''')


def _empresas(db):
    from hub_v08 import company_meta_table
    company_meta_table(db)
    try:
        from apuracao_v200 import _schema as ap_schema
        ap_schema(db)
        formas = dict(db.execute('SELECT company_id,forma FROM apuracao_cfg_v200').fetchall())
    except Exception:
        formas = {}
    regs = dict(db.execute('SELECT company_id,tax_regime FROM v08_company_meta').fetchall())
    return [{'id': c, 'nome': n, 'regime': regs.get(c, '') or '', 'forma': formas.get(c) or 'trimestral'}
            for c, n in db.execute('SELECT company_id,name FROM companies ORDER BY name')]


def _aplica(regimes, emp):
    if emp['regime'] == REAL and ('real_anual' in regimes or 'real_trimestral' in regimes):
        return f'real_{emp["forma"]}' in regimes
    return emp['regime'] in regimes


def _obrigacoes(db):
    off = {o for o, a in db.execute('SELECT obrig,ativo FROM cal_cfg_v200') if not a}
    out = [{'id': c[0], 'nome': c[1], 'tipo': c[2], 'per': c[3], 'regimes': c[4], 'regra': c[5], 'nota': c[6], 'ativo': c[0] not in off, 'propria': False}
           for c in CATALOGO]
    for i, nome, tipo, dia, alvo, aj, regs, emps in db.execute('SELECT id,nome,tipo,dia,alvo,ajuste,regimes_json,empresas_json FROM cal_proprias_v200'):
        out.append({'id': 'p_' + i, 'nome': nome, 'tipo': tipo, 'per': 'mensal', 'regimes': tuple(json.loads(regs)), 'empresas': json.loads(emps),
                    'regra': ('dia', dia, alvo, None if aj == 'nenhum' else aj), 'nota': 'Obrigação cadastrada pelo escritório.', 'ativo': True, 'propria': True})
    return out


def _rotulo_comp(per, comp):
    if per == 'anual':
        return f'ano-calendário {comp}'
    if 'T' in comp:
        return f'{comp[-1]}º trimestre de {comp[:4]}'
    return f'{comp[5:]}/{comp[:4]}'


def montar(db, de, ate, hoje=None):
    _schema(db)
    hoje = hoje or date.today()
    emps = _empresas(db)
    obr = [o for o in _obrigacoes(db) if o['ativo']]
    # o calendário só cobra como "vencido" o que venceu depois do primeiro uso: no primeiro dia, o histórico
    # inteiro do escritório não aparece como atraso
    db.execute('INSERT OR IGNORE INTO cal_meta_v200 VALUES (?,?)', ('inicio', hoje.isoformat()))
    inicio = date.fromisoformat(db.execute("SELECT valor FROM cal_meta_v200 WHERE chave='inicio'").fetchone()[0])
    st = {(c, o, k): s for c, o, k, s in db.execute('SELECT company_id,obrig,competencia,status FROM cal_status_v200')}
    ajustadas = {(o, k): d for o, k, d in db.execute('SELECT obrig,competencia,data FROM cal_data_v200')}
    itens = []
    for o in obr:
        alcance = [e for e in emps if _aplica(o['regimes'], e) and (not o.get('empresas') or e['id'] in o['empresas'])]
        if not alcance:
            continue
        for comp, a, m in competencias(o['per'], de, ate):
            ajust = ajustadas.get((o['id'], comp))
            venc = date.fromisoformat(ajust) if ajust else vencimento(o['regra'], a, m)
            if not (de <= venc <= ate):
                continue
            lista = [{'id': e['id'], 'nome': e['nome'], 'status': st.get((e['id'], o['id'], comp), '')} for e in alcance]
            pend = sum(1 for x in lista if not x['status'])
            itens.append({'data': venc.isoformat(), 'obrig': o['id'], 'nome': o['nome'], 'tipo': o['tipo'], 'competencia': comp,
                          'rotulo_comp': _rotulo_comp(o['per'], comp), 'nota': o['nota'], 'ajustada': bool(ajust), 'empresas': lista,
                          'pendentes': pend, 'atrasada': inicio <= venc < hoje and pend > 0})
    itens.sort(key=lambda x: (x['data'], x['nome']))
    return itens


def _agora():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


# ------------------------------------------------------------------ rotas

@router.get('/calendario')
def calendario(req: Request, de: str = '', ate: str = ''):
    _local(req, False)
    hoje = date.today()
    try:
        d0 = date.fromisoformat(de) if de else hoje - timedelta(days=45)
        d1 = date.fromisoformat(ate) if ate else hoje + timedelta(days=45)
    except ValueError:
        raise HTTPException(422, 'Datas inválidas')
    if (d1 - d0).days > 400 or d1 < d0:
        raise HTTPException(422, 'Intervalo de até um ano')
    with _db() as db:
        itens = montar(db, d0, d1, hoje)
        obr = _obrigacoes(db)
    from acesso_v301 import permitidas      # v3.0.1: membro vê só as empresas liberadas
    p = permitidas(req)
    if p is not None:
        for it in itens:
            it['empresas'] = [e for e in it['empresas'] if e['id'] in p]
            it['pendentes'] = sum(1 for x in it['empresas'] if not x['status'])
            it['atrasada'] = it['atrasada'] and it['pendentes'] > 0
        itens = [it for it in itens if it['empresas']]
    with _db() as db:
        inicio = db.execute("SELECT valor FROM cal_meta_v200 WHERE chave='inicio'").fetchone()[0]
    return {'hoje': hoje.isoformat(), 'inicio': inicio, 'de': d0.isoformat(), 'ate': d1.isoformat(), 'itens': itens,
            'feriados': sorted(x.isoformat() for a in {d0.year, d1.year} for x in feriados(a)),
            'obrigacoes': [{k: (list(v) if isinstance(v, tuple) else v) for k, v in o.items() if k != 'regra'} for o in obr],
            'aviso': 'Datas calculadas pelas regras federais com feriados nacionais, Carnaval e Corpus Christi. A Receita publica a agenda tributária todo mês e pode prorrogar prazos: confira a agenda oficial e ajuste a data aqui quando houver prorrogação.'}


@router.post('/calendario/marca')
async def marca(req: Request):
    _local(req)
    o = await req.json()
    cid, obrig, comp, status = str(o.get('company_id') or ''), str(o.get('obrig') or ''), str(o.get('competencia') or ''), str(o.get('status') or '')
    if status not in ('entregue', 'nao_se_aplica', ''):
        raise HTTPException(422, 'Situação inválida')
    if not re.fullmatch(r'\d{4}(-(0[1-9]|1[0-2]|T[1-4]))?', comp) or not re.fullmatch(r'[a-z_]{2,20}|p_[A-Za-z0-9_-]{6,30}', obrig):
        raise HTTPException(422, 'Obrigação ou competência inválida')
    with _db() as db:
        _schema(db)
        if not db.execute('SELECT 1 FROM companies WHERE company_id=?', (cid,)).fetchone():
            raise HTTPException(404, 'Empresa não encontrada')
        if status:
            db.execute('INSERT OR REPLACE INTO cal_status_v200 VALUES (?,?,?,?,?)', (cid, obrig, comp, status, _agora()))
        else:
            db.execute('DELETE FROM cal_status_v200 WHERE company_id=? AND obrig=? AND competencia=?', (cid, obrig, comp))
    return {'ok': True}


@router.post('/calendario/obrigacao/{obrig}')
async def configurar(obrig: str, req: Request):
    """Liga/desliga uma obrigação do catálogo no escritório ou ajusta a data de uma competência."""
    _local(req)
    o = await req.json()
    if obrig not in POR_ID and not obrig.startswith('p_'):
        raise HTTPException(404, 'Obrigação não encontrada')
    with _db() as db:
        _schema(db)
        if 'ativo' in o and obrig in POR_ID:
            db.execute('INSERT OR REPLACE INTO cal_cfg_v200 VALUES (?,?)', (obrig, 1 if o['ativo'] else 0))
        if o.get('competencia'):
            comp = str(o['competencia'])
            if not re.fullmatch(r'\d{4}(-(0[1-9]|1[0-2]|T[1-4]))?', comp):
                raise HTTPException(422, 'Competência inválida')
            if o.get('data'):
                try:
                    d = date.fromisoformat(str(o['data']))
                except ValueError:
                    raise HTTPException(422, 'Data inválida')
                db.execute('INSERT OR REPLACE INTO cal_data_v200 VALUES (?,?,?)', (obrig, comp, d.isoformat()))
            else:
                db.execute('DELETE FROM cal_data_v200 WHERE obrig=? AND competencia=?', (obrig, comp))
    return {'ok': True}


@router.post('/calendario/proprias')
async def nova_propria(req: Request):
    """Obrigação do escritório (estadual, municipal ou interna): todo mês, no dia N do mês seguinte (ou do 2º)."""
    _local(req)
    o = await req.json()
    nome = re.sub(r'\s+', ' ', str(o.get('nome') or '')).strip()[:80]
    if len(nome) < 3:
        raise HTTPException(422, 'Dê um nome à obrigação (ex.: "ICMS — apuração", "ISS").')
    try:
        dia, alvo = int(o.get('dia')), int(o.get('alvo') or 1)
    except (TypeError, ValueError):
        raise HTTPException(422, 'Dia do vencimento inválido')
    if not 1 <= dia <= 28 or alvo not in (1, 2):
        raise HTTPException(422, 'Use um dia de 1 a 28, no mês seguinte ou no segundo mês seguinte.')
    aj = str(o.get('ajuste') or 'antecipa')
    tipo = 'pagamento' if o.get('tipo') == 'pagamento' else 'declaração'
    regs = [r for r in (o.get('regimes') or []) if r in TODOS] or list(TODOS)
    emps = [str(x) for x in (o.get('empresas') or [])][:500]
    if aj not in ('antecipa', 'prorroga', 'nenhum'):
        raise HTTPException(422, 'Ajuste inválido')
    with _db() as db:
        _schema(db)
        i = secrets.token_urlsafe(9)
        db.execute('INSERT INTO cal_proprias_v200 VALUES (?,?,?,?,?,?,?,?,?)', (i, nome, tipo, dia, alvo, aj, json.dumps(regs), json.dumps(emps), _agora()))
    return {'id': 'p_' + i}


@router.post('/calendario/proprias/{pid}/excluir')
def excluir_propria(pid: str, req: Request):
    _local(req)
    with _db() as db:
        _schema(db)
        if not db.execute('DELETE FROM cal_proprias_v200 WHERE id=?', (pid.removeprefix('p_'),)).rowcount:
            raise HTTPException(404, 'Obrigação não encontrada')
        db.execute("DELETE FROM cal_status_v200 WHERE obrig=?", ('p_' + pid.removeprefix('p_'),))
    return {'ok': True}
