"""Perfil público da empresa (cadastro na Receita via BrasilAPI): atividade principal (CNAE),
atividades secundárias, início de atividade, município, porte, situação e sócios (QSA).

Serve para o painel da empresa dizer o que a empresa faz. A consulta pública é feita uma vez e
guardada; só é repetida quando o usuário pede "atualizar". Sem internet, o painel segue
funcionando sem o perfil. Nada aqui altera dados contábeis.
"""
from __future__ import annotations

import json
import urllib.error
import urllib.request
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException, Request

from hub_api import _db, _local
from hub_setup import only, company_record
from socios_v200 import do_qsa, sincronizar

router = APIRouter(prefix='/api/v15')
# a BrasilAPI usa a base da Minha Receita; se uma estiver fora do ar, tenta a outra (mesmo formato)
FONTES = ('https://brasilapi.com.br/api/cnpj/v1/{}', 'https://minhareceita.org/{}')


def _schema(db):
    db.execute('''CREATE TABLE IF NOT EXISTS company_profile_v15 (
        company_id TEXT PRIMARY KEY, cnpj TEXT NOT NULL, data_json TEXT NOT NULL, fetched_at TEXT NOT NULL)''')


def _cnae(codigo) -> str:
    d = ''.join(ch for ch in str(codigo or '') if ch.isdigit()).zfill(7)
    return f'{d[:4]}-{d[4]}/{d[5:]}' if d.strip('0') else ''


def resumir(obj: dict) -> dict:
    """Recorta da resposta da BrasilAPI só o que o painel usa."""
    sec = [{'codigo': _cnae(s.get('codigo')), 'descricao': str(s.get('descricao') or '').strip()}
           for s in (obj.get('cnaes_secundarios') or []) if s.get('codigo') and str(s.get('descricao') or '').strip()]
    return {
        'razao_social': obj.get('razao_social') or '',
        'nome_fantasia': obj.get('nome_fantasia') or '',
        'cnae': _cnae(obj.get('cnae_fiscal')),
        'atividade': str(obj.get('cnae_fiscal_descricao') or '').strip(),
        'secundarias': sec,
        'inicio_atividade': obj.get('data_inicio_atividade') or '',
        'municipio': obj.get('municipio') or '',
        'uf': obj.get('uf') or '',
        'porte': obj.get('porte') or obj.get('descricao_porte') or '',
        'natureza_juridica': obj.get('natureza_juridica') or '',
        'situacao': obj.get('descricao_situacao_cadastral') or '',
        'simples': obj.get('opcao_pelo_simples'),
        'mei': obj.get('opcao_pelo_mei'),
        'socios': do_qsa(obj),               # v2.0.0: quadro societário (CPF vem mascarado)
    }


def consultar(cnpj: str) -> dict:
    erro = None
    for url in FONTES:
        req = urllib.request.Request(url.format(cnpj), headers={'User-Agent': 'Saldovera/1.4', 'Accept': 'application/json'})
        try:
            with urllib.request.urlopen(req, timeout=8) as r:
                return json.load(r)
        except urllib.error.HTTPError as ex:
            if ex.code == 404:
                raise
            erro = ex
        except (urllib.error.URLError, TimeoutError, OSError, ValueError) as ex:
            erro = ex
    raise erro


def _regime(db, cid):
    try:
        r = db.execute('SELECT tax_regime FROM v08_company_meta WHERE company_id=?', (cid,)).fetchone()
    except Exception:                       # tabela ainda não criada nesta base
        return ''
    return (r[0] or '') if r else ''


def _ler(db, cid):
    _schema(db)
    row = db.execute('SELECT data_json, fetched_at FROM company_profile_v15 WHERE company_id=?', (cid,)).fetchone()
    out = {'perfil': json.loads(row[0]), 'consultado_em': row[1]} if row else {'perfil': None, 'consultado_em': None}
    out['regime'] = _regime(db, cid)
    return out


@router.get('/company/{company_id}/perfil')
def perfil(company_id: str, req: Request):
    _local(req, False)
    cid = only(company_id)
    with _db() as db:
        company_record(db, cid)
        return _ler(db, cid)


@router.post('/company/{company_id}/perfil')
def atualizar(company_id: str, req: Request):
    _local(req)
    cid = only(company_id)
    with _db() as db:
        cnpj = company_record(db, cid)[0]
    digits = ''.join(ch for ch in str(cnpj) if ch.isdigit())
    try:
        dados = resumir(consultar(digits))
    except urllib.error.HTTPError as ex:
        raise HTTPException(404 if ex.code == 404 else 503, 'CNPJ não encontrado na consulta pública.' if ex.code == 404 else 'Consulta pública indisponível agora; tente mais tarde.') from ex
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as ex:
        raise HTTPException(503, 'Sem acesso à consulta pública do CNPJ (internet). O painel funciona sem ela.') from ex
    if not dados['atividade']:
        raise HTTPException(502, 'A consulta pública não trouxe a atividade (CNAE) desta empresa.')
    em = datetime.now(timezone.utc).isoformat(timespec='seconds')
    with _db() as db:
        _schema(db)
        db.execute('INSERT OR REPLACE INTO company_profile_v15 VALUES (?,?,?,?)', (cid, digits, json.dumps(dados, ensure_ascii=False), em))
        sincronizar(db, cid, dados['socios'])
        return {'perfil': dados, 'consultado_em': em, 'regime': _regime(db, cid)}
