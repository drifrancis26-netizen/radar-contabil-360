"""v3.0.135: Revisão do fechamento (tela /revisao) — rotas. Só leitura; a lógica está em revisao_dados.py.

  GET /api/v14/company/{id}/razao-revisao?competencia=AAAA-MM            visão da empresa no mês
  GET /api/v14/company/{id}/razao-revisao/conta/{conta}?competencia=...  composição e pontos de atenção de uma conta
  GET /api/v14/company/{id}/razao-revisao/dossie?competencia=...         dossiê do mês em Excel (v3.0.136)

O prefixo "razao-revisao" fica debaixo da ferramenta Razão (ferramentas_v301): quem não tem o Razão liberado não vê.
Marcar conta como revisada e anotar lançamento continuam nas rotas do Conciliador de Razão (razao_v14).
"""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import Response

import revisao_dados as RD
import revisao_dossie as RX
from hub_api import _db, _local
from hub_setup import company_record, only

router = APIRouter(prefix='/api/v14')


@router.get('/company/{company_id}/razao-revisao')
def revisao(company_id: str, req: Request, competencia: str = ''):
    _local(req, False); cid = only(company_id)
    with _db() as db:
        cnpj, nome = company_record(db, cid)
        try:
            out = RD.montar(db, cid, competencia)
        except ValueError as e:
            raise HTTPException(422, str(e))
    out['empresa'] = nome
    return out


@router.get('/company/{company_id}/razao-revisao/conta/{conta}')
def revisao_conta(company_id: str, conta: str, req: Request, competencia: str = ''):
    _local(req, False); cid = only(company_id)
    if not conta.isdigit() or len(conta) > 10:
        raise HTTPException(422, 'Conta inválida')
    with _db() as db:
        company_record(db, cid)
        try:
            out = RD.conta_detalhe(db, cid, conta, competencia)
        except ValueError as e:
            raise HTTPException(422, str(e))
    if out is None:
        raise HTTPException(404, 'Razão desta conta ainda não importado')
    return out


@router.get('/company/{company_id}/razao-revisao/dossie')
def revisao_dossie(company_id: str, req: Request, competencia: str = ''):
    _local(req, False); cid = only(company_id)
    with _db() as db:
        cnpj, nome = company_record(db, cid)
        try:
            visao, detalhes = RD.dossie(db, cid, competencia)
        except ValueError as e:
            raise HTTPException(422, str(e))
    if not visao.get('competencia') or visao.get('vazio'):
        raise HTTPException(409, visao.get('vazio') or 'Nada importado para montar o dossiê')
    visao['empresa'] = nome
    dados = RX.gerar(visao, detalhes)
    nome_arq = RX.nome_arquivo(nome, visao['competencia'])
    return Response(dados, media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
                    headers={'Content-Disposition': f'attachment; filename="{nome_arq}"', 'Cache-Control': 'no-store'})
