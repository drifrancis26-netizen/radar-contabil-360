"""Transporte SIEG (Camada 2): baixa XMLs de notas da nuvem SIEG.

Desativado por padrão. Só opera quando as credenciais estão presentes no
AMBIENTE do servidor (nunca no código, nunca no frontend, nunca em log):

  DMF_SIEG_API_KEY     chave de API do cliente SIEG (menor privilégio: leitura)
  DMF_SIEG_JWT         JWT Token (header Authorization: Bearer) — identifica o
                       sistema integrador
  DMF_SIEG_OAUTH_TOKEN OAuth Token (header X-OAuth-Token) — identifica o usuário

O endpoint oficial de download (POST https://api.sieg.com/api/v1/baixar-xmls)
exige Authorization: Bearer <JWT> E X-OAuth-Token simultaneamente, retornando um
ZIP de XMLs em Base64. Limite: 2 req/min, 50 XMLs por requisição -> paginação
por Skip + exponential backoff no HTTP 429.

Esta camada apenas TRANSPORTA. Interpretar os XMLs é sieg_nf_parser; cruzar com
o financeiro é sieg_nf_match (sempre como sugestão, nunca baixa/aprova).

Usa somente a biblioteca padrão (urllib) para não adicionar dependências.
"""
from __future__ import annotations
import base64
import io
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile

BASE_URL = 'https://api.sieg.com/api/v1'
DOWNLOAD_PATH = '/baixar-xmls'
MAX_TAKE = 50              # teto do endpoint
RATE_LIMIT_SLEEP = 30.0   # 2 req/min -> ~30s entre chamadas
TIMEOUT = 60

TIPO_XML = {'nfe': 1, 'cte': 2, 'nfse': 3, 'nfce': 4, 'cfe': 5}


class SiegError(RuntimeError):
    pass


class SiegNotConfigured(SiegError):
    """Credenciais ausentes — a integração não foi ativada pelo operador."""


def _env(name):
    return (os.environ.get(name) or '').strip()


def credentials_status():
    """Diz o que está configurado, SEM revelar nenhum valor."""
    return {
        'api_key': bool(_env('DMF_SIEG_API_KEY')),
        'jwt': bool(_env('DMF_SIEG_JWT')),
        'oauth_token': bool(_env('DMF_SIEG_OAUTH_TOKEN')),
        'ready': all(_env(k) for k in ('DMF_SIEG_API_KEY', 'DMF_SIEG_JWT', 'DMF_SIEG_OAUTH_TOKEN')),
    }


def _require_credentials():
    st = credentials_status()
    if not st['ready']:
        faltam = [k for k, v in (('API Key', st['api_key']), ('JWT', st['jwt']),
                                 ('OAuth Token', st['oauth_token'])) if not v]
        raise SiegNotConfigured(
            'Integração SIEG não ativada. Configure no ambiente do servidor: '
            + ', '.join(faltam) + '. As credenciais nunca vão no código nem no frontend.')


def _post(body, *, max_retries=4):
    """POST autenticado ao endpoint, com backoff no 429. Retorna o JSON cru."""
    _require_credentials()
    url = BASE_URL + DOWNLOAD_PATH + '?api_key=' + urllib.parse.quote(_env('DMF_SIEG_API_KEY'))
    data = json.dumps(body).encode('utf-8')
    headers = {
        'Content-Type': 'application/json',
        'Authorization': 'Bearer ' + _env('DMF_SIEG_JWT'),
        'X-OAuth-Token': _env('DMF_SIEG_OAUTH_TOKEN'),
    }
    delay = RATE_LIMIT_SLEEP
    for attempt in range(max_retries):
        req = urllib.request.Request(url, data=data, headers=headers, method='POST')
        try:
            with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
                return json.loads(resp.read().decode('utf-8'))
        except urllib.error.HTTPError as e:
            if e.code == 429 and attempt < max_retries - 1:
                time.sleep(delay)
                delay *= 2  # exponential backoff
                continue
            # nunca inclui credenciais na mensagem de erro
            raise SiegError(f'SIEG HTTP {e.code} ao baixar XMLs') from None
        except urllib.error.URLError as e:
            raise SiegError('Falha de conexão com o SIEG (verifique rede/credenciais)') from None
    raise SiegError('SIEG: limite de requisições excedido após múltiplas tentativas (429)')


def _xmls_from_response(payload):
    """Extrai a lista de XMLs da resposta. A resposta traz um ZIP em Base64;
    tolera também uma lista direta de XMLs em Base64, conforme a conta/rota."""
    xmls = []
    # formatos conhecidos: {'zip': '<base64>'} ou {'xmls': ['<base64>', ...]} ou lista
    blob = None
    if isinstance(payload, dict):
        blob = payload.get('zip') or payload.get('Zip') or payload.get('arquivo')
        lst = payload.get('xmls') or payload.get('Xmls')
        if lst and isinstance(lst, list):
            for item in lst:
                xmls.append(_maybe_b64(item))
            return [x for x in xmls if x]
    elif isinstance(payload, list):
        return [x for x in (_maybe_b64(i) for i in payload) if x]
    if blob:
        raw = base64.b64decode(blob)
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            for name in z.namelist():
                if name.lower().endswith('.xml'):
                    xmls.append(z.read(name).decode('utf-8', errors='replace'))
    return xmls


def _maybe_b64(item):
    s = item if isinstance(item, str) else (item.get('xml') or item.get('Xml') or '' if isinstance(item, dict) else '')
    if not s:
        return ''
    # heurística: string sem '<' provavelmente é Base64 de um XML
    if '<' in s:
        return s
    try:
        return base64.b64decode(s).decode('utf-8', errors='replace')
    except Exception:
        return ''


def baixar_xmls(cnpj, data_inicio, data_fim, *, tipo='nfe', como='dest', max_paginas=40):
    """Baixa XMLs de um CNPJ num período, paginando por Skip.

    cnpj: só dígitos, a empresa ativa (isolamento).
    data_inicio/fim: 'AAAA-MM-DD'.
    tipo: 'nfe' | 'nfse' | 'nfce' | 'cte' | 'cfe'.
    como: 'dest' (CnpjDest — notas recebidas) ou 'emit' (CnpjEmit — emitidas).
          Para cobrir os dois sentidos, chame duas vezes.
    Retorna lista de strings XML. Respeita o rate limit (pausa entre páginas).
    """
    cnpj = re.sub(r'\D', '', str(cnpj or ''))
    if len(cnpj) != 14:
        raise SiegError('CNPJ inválido para download SIEG (14 dígitos)')
    tp = TIPO_XML.get(tipo.lower())
    if not tp:
        raise SiegError(f'Tipo de XML não suportado: {tipo}')
    campo_cnpj = 'CnpjDest' if como == 'dest' else 'CnpjEmit'
    todos = []
    for pagina in range(max_paginas):
        body = {'TipoXml': tp, 'Take': MAX_TAKE, 'Skip': pagina * MAX_TAKE,
                'DataEmissaoInicio': data_inicio, 'DataEmissaoFim': data_fim,
                campo_cnpj: cnpj}
        lote = _xmls_from_response(_post(body))
        if not lote:
            break
        todos.extend(lote)
        if len(lote) < MAX_TAKE:
            break   # última página
        if pagina < max_paginas - 1:
            time.sleep(RATE_LIMIT_SLEEP)  # respeita 2 req/min
    return todos
