"""v2.0.0 — Sócios da empresa e movimentação de sócio na Conciliação.

De onde vêm os sócios: do quadro societário (QSA) da consulta pública do CNPJ (a mesma do painel da empresa)
ou cadastrados à mão. A consulta pública traz o CPF mascarado (***123456**); o CNPJ de sócio pessoa jurídica
vem inteiro.

Para que servem: um PIX/TED entre a empresa e um sócio costuma ser aporte, empréstimo, adiantamento, retirada
ou distribuição de lucros, e não cliente ou fornecedor. O motor reconhece o sócio no histórico do extrato
(nome ou documento) e marca o movimento como "Sócio". Se o contador definiu a conta do sócio (uma para o que
entra, outra para o que sai), a sugestão já vem com a contrapartida.

Regras do projeto mantidas: é uma sugestão (camada SOCIO), nunca aprovação; o contador confirma com o
comprovante; o que já foi decidido (memória de aprovações, regra, cliente/fornecedor) não é sobrescrito.
"""
from __future__ import annotations

import re
import secrets
import unicodedata
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException, Request

from hub_api import _db, _local
from hub_setup import company_record, only

router = APIRouter(prefix='/api/v20')
PARTICULAS = {'DE', 'DA', 'DO', 'DAS', 'DOS', 'E', 'D'}
TIPO = {'1': 'PJ', '2': 'PF', '3': 'EST'}


def _agora():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


def _norm(s):
    s = unicodedata.normalize('NFKD', str(s or '')).encode('ascii', 'ignore').decode().upper()
    return re.sub(r'\s+', ' ', re.sub(r'[^A-Z0-9* ]', ' ', s)).strip()


def _schema(db):
    db.execute('''CREATE TABLE IF NOT EXISTS socios_v200 (id TEXT PRIMARY KEY, company_id TEXT NOT NULL, nome TEXT NOT NULL,
        documento TEXT NOT NULL DEFAULT '', tipo TEXT NOT NULL DEFAULT 'PF', qualificacao TEXT NOT NULL DEFAULT '',
        entrada TEXT NOT NULL DEFAULT '', origem TEXT NOT NULL, ativo INTEGER NOT NULL DEFAULT 1, na_receita INTEGER NOT NULL DEFAULT 1,
        conta_entrada TEXT NOT NULL DEFAULT '', conta_saida TEXT NOT NULL DEFAULT '', atualizado_em TEXT NOT NULL)''')
    db.execute('CREATE INDEX IF NOT EXISTS idx_socios_v200 ON socios_v200(company_id)')


def do_qsa(obj: dict) -> list[dict]:
    """Recorta o quadro societário da resposta da BrasilAPI / Minha Receita."""
    out = []
    for q in (obj.get('qsa') or []):
        nome = str(q.get('nome_socio') or '').strip()
        if not nome:
            continue
        doc = re.sub(r'[^0-9*]', '', str(q.get('cnpj_cpf_do_socio') or ''))
        tipo = TIPO.get(str(q.get('identificador_de_socio') or ''), 'PJ' if len(doc) == 14 and '*' not in doc else 'PF')
        out.append({'nome': nome[:160], 'documento': doc[:20], 'tipo': tipo,
                    'qualificacao': str(q.get('qualificacao_socio') or '').strip()[:80],
                    'entrada': str(q.get('data_entrada_sociedade') or '')[:10]})
    return out


def sincronizar(db, cid, qsa: list[dict]):
    """Grava os sócios da Receita sem perder o que o contador definiu (contas, ativo). Quem saiu do QSA fica
    marcado como "não consta mais na Receita" e deixa de ser reconhecido, mas o histórico não some."""
    _schema(db)
    atuais = {(_norm(r[1]), r[2]): r[0] for r in db.execute(
        "SELECT id,nome,documento FROM socios_v200 WHERE company_id=? AND origem='receita'", (cid,))}
    vistos = set()
    for s in qsa:
        k = (_norm(s['nome']), s['documento'])
        if k in atuais:
            db.execute('UPDATE socios_v200 SET tipo=?,qualificacao=?,entrada=?,na_receita=1,atualizado_em=? WHERE id=?',
                       (s['tipo'], s['qualificacao'], s['entrada'], _agora(), atuais[k]))
            vistos.add(atuais[k])
        else:
            i = secrets.token_urlsafe(10)
            db.execute('INSERT INTO socios_v200 VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)',
                       (i, cid, s['nome'], s['documento'], s['tipo'], s['qualificacao'], s['entrada'], 'receita', 1, 1, '', '', _agora()))
            vistos.add(i)
    for i in set(atuais.values()) - vistos:
        db.execute('UPDATE socios_v200 SET na_receita=0,atualizado_em=? WHERE id=?', (_agora(), i))


def listar_socios(db, cid):
    _schema(db)
    cols = ('id', 'nome', 'documento', 'tipo', 'qualificacao', 'entrada', 'origem', 'ativo', 'na_receita', 'conta_entrada', 'conta_saida')
    return [dict(zip(cols, r)) for r in db.execute(
        f'SELECT {",".join(cols)} FROM socios_v200 WHERE company_id=? ORDER BY origem DESC, nome', (cid,))]


# ------------------------------------------------------------------ reconhecimento no extrato

def _tokens(nome):
    return [t for t in _norm(nome).split() if t not in PARTICULAS and len(t) > 1 and not any(ch.isdigit() for ch in t)]


def _bate_documento(doc, desc_digitos):
    """CPF mascarado (***123456**): os 6 dígitos do meio aparecem num número de 11 dígitos do histórico.
    CPF/CNPJ inteiro: aparece igual."""
    if not doc:
        return False
    if '*' in doc:
        meio = doc.strip('*')
        if len(meio) != 6:
            return False
        return any(len(n) == 11 and n[3:9] == meio for n in desc_digitos)
    return len(doc) in (11, 14) and doc in desc_digitos


def reconhecer(socios, descricao):
    """Devolve (sócio, confiança, como) quando o histórico do extrato aponta para um único sócio."""
    from classifier_v109 import nome_do_extrato
    hist = set(_norm(nome_do_extrato(descricao or '')).split())
    digitos = re.findall(r'\d{11,14}', re.sub(r'[.\-/]', '', str(descricao or '')))
    achados = []
    for s in socios:
        if _bate_documento(s['documento'], digitos):
            achados.append((s, 'ALTA', 'documento'))
            continue
        t = _tokens(s['nome'])
        if len(t) < 2:
            continue
        comuns = [x for x in t if x in hist]
        if t[0] in hist and t[-1] in hist:
            achados.append((s, 'ALTA' if len(comuns) >= 3 else 'MEDIA', 'nome'))
        elif len(comuns) >= 3:
            achados.append((s, 'MEDIA', 'nome'))
    if not achados:
        return None
    melhores = [a for a in achados if a[1] == 'ALTA'] or achados
    return melhores[0] if len({a[0]['id'] for a in melhores}) == 1 else None


def aplicar_socios(db, cid, sugs, conta_banco):
    """Movimento do banco ainda sem contrapartida cujo histórico traz o nome ou o documento de um sócio →
    sugestão "Sócio". Com a conta do sócio definida, já leva a contrapartida; sem ela, só marca."""
    try:
        socios = [s for s in listar_socios(db, cid) if s['ativo'] and (s['na_receita'] or s['origem'] == 'manual')]
    except Exception:
        return
    if not socios:
        return
    from classifier_v109 import _linhas, cents
    for s in sugs:
        if s.get('layer') != 'PENDENTE' or s.get('fora_do_banco') or (s.get('decision') or {}).get('status') == 'APROVADO':
            continue
        r = reconhecer(socios, s.get('description'))
        if not r:
            continue
        socio, conf, como = r
        try:
            c = cents(s['amount'])
        except Exception:
            continue
        entra = c > 0
        conta = socio['conta_entrada'] if entra else socio['conta_saida']
        qual = f', {socio["qualificacao"].lower()}' if socio['qualificacao'] else ''
        fonte = 'no cadastro da Receita' if socio['origem'] == 'receita' else 'cadastrado no Saldovera'
        motivo = (f'{"Entrada de" if entra else "Saída para"} {socio["nome"]}, sócio{qual} {fonte} '
                  f'(reconhecido pelo {"documento" if como == "documento" else "nome"} no extrato). '
                  'Pode ser aporte, empréstimo, adiantamento, retirada ou distribuição de lucros: confirme com o comprovante antes de aprovar.')
        if not conta:
            motivo += ' Defina a conta do sócio na Configuração (passo Sócios) para gerar o lançamento.'
        s['socio'] = {'id': socio['id'], 'nome': socio['nome'], 'qualificacao': socio['qualificacao'], 'sentido': 'entrada' if entra else 'saida'}
        s.update(layer='SOCIO', confidence=conf, status='SUGERIDO', reason=motivo)
        if conta:
            s['contra'] = conta
            s['history'] = f'MOVIMENTACAO DE SOCIO - {_norm(socio["nome"])} - {s.get("history") or ""}'.strip(' -')[:512]
            s['lines'] = _linhas(s, c, conta_banco)


# ------------------------------------------------------------------ rotas

def _conta(db, cid, code, campo):
    code = str(code or '').strip()
    if not code:
        return ''
    if not re.fullmatch(r'\d{1,10}', code):
        raise HTTPException(422, f'{campo}: use o código reduzido (numérico)')
    from hub_motor_v109 import _check_account, _plan
    return _check_account(_plan(db, cid), code, campo)


@router.get('/company/{company_id}/socios')
def socios(company_id: str, req: Request):
    _local(req, False)
    cid = only(company_id)
    with _db() as db:
        company_record(db, cid)
        return {'socios': listar_socios(db, cid)}


@router.post('/company/{company_id}/socios')
async def incluir(company_id: str, req: Request):
    """Sócio cadastrado à mão (consulta pública sem internet, QSA desatualizado, procurador que movimenta a conta)."""
    _local(req)
    cid = only(company_id)
    obj = await req.json()
    nome = re.sub(r'\s+', ' ', str(obj.get('nome') or '')).strip()
    doc = re.sub(r'\D', '', str(obj.get('documento') or ''))
    if len(_tokens(nome)) < 2:
        raise HTTPException(422, 'Informe o nome completo do sócio (nome e sobrenome).')
    if doc and len(doc) not in (11, 14):
        raise HTTPException(422, 'CPF deve ter 11 dígitos e CNPJ 14 (ou deixe em branco).')
    with _db() as db:
        company_record(db, cid)
        _schema(db)
        ce = _conta(db, cid, obj.get('conta_entrada'), 'Conta para entradas do sócio')
        cs = _conta(db, cid, obj.get('conta_saida'), 'Conta para saídas ao sócio')
        i = secrets.token_urlsafe(10)
        db.execute('INSERT INTO socios_v200 VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)',
                   (i, cid, nome[:160], doc, 'PJ' if len(doc) == 14 else 'PF', str(obj.get('qualificacao') or '')[:80].strip(), '',
                    'manual', 1, 0, ce, cs, _agora()))
        return {'id': i, 'socios': listar_socios(db, cid)}


@router.post('/company/{company_id}/socios/{sid}')
async def alterar(company_id: str, sid: str, req: Request):
    """Contas do sócio e se ele deve ser reconhecido no extrato."""
    _local(req)
    cid = only(company_id)
    obj = await req.json()
    with _db() as db:
        company_record(db, cid)
        _schema(db)
        if not db.execute('SELECT 1 FROM socios_v200 WHERE id=? AND company_id=?', (sid, cid)).fetchone():
            raise HTTPException(404, 'Sócio não encontrado')
        ce = _conta(db, cid, obj.get('conta_entrada'), 'Conta para entradas do sócio')
        cs = _conta(db, cid, obj.get('conta_saida'), 'Conta para saídas ao sócio')
        db.execute('UPDATE socios_v200 SET conta_entrada=?,conta_saida=?,ativo=?,atualizado_em=? WHERE id=?',
                   (ce, cs, 0 if obj.get('ativo') is False else 1, _agora(), sid))
        return {'socios': listar_socios(db, cid)}


@router.post('/company/{company_id}/socios/{sid}/excluir')
def excluir(company_id: str, sid: str, req: Request):
    """Só o sócio cadastrado à mão sai da lista; o da Receita pode ser desligado (ativo = não)."""
    _local(req)
    cid = only(company_id)
    with _db() as db:
        company_record(db, cid)
        _schema(db)
        r = db.execute('SELECT origem FROM socios_v200 WHERE id=? AND company_id=?', (sid, cid)).fetchone()
        if not r:
            raise HTTPException(404, 'Sócio não encontrado')
        if r[0] != 'manual':
            raise HTTPException(409, 'Sócio do cadastro da Receita não é excluído: desmarque "reconhecer no extrato".')
        db.execute('DELETE FROM socios_v200 WHERE id=?', (sid,))
        return {'socios': listar_socios(db, cid)}
