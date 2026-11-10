"""v1.9.6 — núcleo dos agentes inteligentes do Saldovera.

Regras (as mesmas do resto do Saldovera, mais as da IA):
- IA DESLIGADA por padrão. Liga em dois lugares: o provedor (uma vez, nesta máquina) e a empresa
  (consentimento por empresa, porque os dados dela saem do computador quando o provedor é na nuvem).
- A chave fica só nesta máquina (pasta de dados, arquivo próprio); a API nunca devolve a chave.
- Mascaramento (ligado por padrão): CNPJ/CPF e números de conta saem trocados por marcadores.
- Toda chamada fica registrada (ferramenta, modelo, tamanho, tempo, erro), sem guardar o texto enviado.
- A IA sugere e escreve; NUNCA aprova, lança ou altera dado contábil. Tudo passa pelo operador.

Provedores:
  anthropic  → API da Anthropic (Claude), https://api.anthropic.com/v1/messages
  openai     → (v3.0.72) API da OpenAI (GPT) pela Responses API, https://api.openai.com/v1/responses, com saída estruturada
               (text.format json_schema strict) quando o agente pede um esquema. Chave: OPENAI_API_KEY ou arquivo próprio.
  local      → servidor compatível com OpenAI rodando nesta máquina/rede (ex.: Ollama, LM Studio)
  desligado  → nenhuma chamada; os agentes usam só as regras locais (sem IA)
"""
from __future__ import annotations

import json
import os
import re
import secrets
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from fastapi import HTTPException

from hub_api import STORE

PASTA = Path(STORE) / 'ia'
PROVEDORES = ('desligado', 'anthropic', 'openai', 'local')
# v3.0.72: modelo da OpenAI configurável; o padrão é o que a documentação oficial de Structured Outputs recomenda
# (developers.openai.com/docs/guides/structured-outputs, consultada em 10/11/2026).
MODELO_PADRAO = {'anthropic': 'claude-sonnet-5-5', 'openai': 'gpt-6-astra', 'local': 'llama3.1'}
URL_ANTHROPIC = 'https://api.anthropic.com/v1/messages'
URL_OPENAI = 'https://api.openai.com/v1/responses'
ARQ_CHAVE = {'anthropic': 'chave', 'openai': 'chave_openai'}
ENV_CHAVE = {'anthropic': 'DMF_IA_CHAVE', 'openai': 'OPENAI_API_KEY'}

# Para testes: função (sistema, usuario, cfg) -> (texto, uso) que substitui a chamada de rede.
_transporte = None


class IAIndisponivel(Exception):
    """A IA não está ligada (provedor ou empresa) ou a chamada falhou; o agente usa só as regras locais.
    codigo (v3.0.72): 'chave', 'modelo', 'limite', 'conexao', 'tempo', 'recusa', 'formato', 'provedor', 'desligada'."""
    def __init__(self, msg, codigo='provedor'):
        super().__init__(msg)
        self.codigo = codigo


def _agora():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


# ------------------------------------------------------------------ configuração (desta máquina)

def config():
    try:
        c = json.loads((PASTA / 'config.json').read_text(encoding='utf-8'))
    except Exception:
        c = {}
    prov = c.get('provedor') if c.get('provedor') in PROVEDORES else 'desligado'
    return {'provedor': prov, 'modelo': str(c.get('modelo') or MODELO_PADRAO.get(prov, '')),
            'url_local': str(c.get('url_local') or 'http://127.0.0.1:11434')}


def _chave(prov=None):
    """Chave do provedor (Anthropic: DMF_IA_CHAVE ou arquivo 'chave'; OpenAI: OPENAI_API_KEY ou 'chave_openai')."""
    prov = prov or config()['provedor']
    if prov not in ARQ_CHAVE:
        return ''
    if os.environ.get(ENV_CHAVE[prov]):
        return os.environ[ENV_CHAVE[prov]].strip()
    try:
        return (PASTA / ARQ_CHAVE[prov]).read_text(encoding='utf-8').strip()
    except Exception:
        return ''


def config_publica():
    """Nunca devolve a chave. Da OpenAI, nem os últimos caracteres: só 'configurada'."""
    c = config(); k = _chave()
    return {**c, 'chave_configurada': bool(k),
            'chave_final': ('…' + k[-4:]) if len(k) >= 8 and c['provedor'] == 'anthropic' else '',
            'chave_do_ambiente': bool(c['provedor'] in ENV_CHAVE and os.environ.get(ENV_CHAVE[c['provedor']])),
            'chaves': {p: bool(_chave(p)) for p in ARQ_CHAVE},
            'modelos_padrao': dict(MODELO_PADRAO), 'pronta': pronta()}


def salvar_config(obj):
    prov = str(obj.get('provedor') or 'desligado')
    if prov not in PROVEDORES:
        raise HTTPException(422, 'Provedor inválido')
    modelo = re.sub(r'[^A-Za-z0-9._:/-]', '', str(obj.get('modelo') or MODELO_PADRAO.get(prov, '')))[:80]
    url = str(obj.get('url_local') or 'http://127.0.0.1:11434').strip()[:200]
    if prov == 'local' and not re.match(r'^https?://', url):
        raise HTTPException(422, 'Endereço do servidor local deve começar com http:// ou https://')
    PASTA.mkdir(parents=True, exist_ok=True)
    (PASTA / 'config.json').write_text(json.dumps({'provedor': prov, 'modelo': modelo, 'url_local': url}), encoding='utf-8')
    chave = obj.get('chave')          # escrita única: em branco mantém a chave guardada (só o modelo muda)
    if isinstance(chave, str) and chave.strip() and prov in ARQ_CHAVE:
        if chave.strip() == 'APAGAR':
            try:
                (PASTA / ARQ_CHAVE[prov]).unlink()
            except FileNotFoundError:
                pass
        else:
            if len(chave.strip()) < 20 or re.search(r'\s', chave.strip()):
                raise HTTPException(422, 'Chave inválida')
            arq = PASTA / ARQ_CHAVE[prov]
            arq.write_text(chave.strip(), encoding='utf-8')
            try:
                os.chmod(arq, 0o600)
            except Exception:
                pass
    return config_publica()


def pronta():
    c = config()
    if c['provedor'] in ARQ_CHAVE:
        return bool(_chave(c['provedor']))
    return c['provedor'] == 'local'


# ------------------------------------------------------------------ consentimento por empresa e registro

def schema(db):
    db.execute('''CREATE TABLE IF NOT EXISTS ia_empresa (company_id TEXT PRIMARY KEY, ativo INTEGER NOT NULL,
        mascarar INTEGER NOT NULL, atualizado TEXT NOT NULL)''')
    db.execute('''CREATE TABLE IF NOT EXISTS ia_chamadas (id TEXT PRIMARY KEY, company_id TEXT, ferramenta TEXT NOT NULL,
        provedor TEXT, modelo TEXT, enviado_chars INTEGER, recebido_chars INTEGER, entrada_tokens INTEGER,
        saida_tokens INTEGER, ms INTEGER, ok INTEGER NOT NULL, erro TEXT, quando TEXT NOT NULL)''')
    db.execute('CREATE INDEX IF NOT EXISTS ia_chamadas_emp ON ia_chamadas(company_id, quando)')


def empresa(db, cid):
    schema(db)
    r = db.execute('SELECT ativo,mascarar,atualizado FROM ia_empresa WHERE company_id=?', (cid,)).fetchone()
    return {'ativo': bool(r and r[0]), 'mascarar': True if not r else bool(r[1]), 'atualizado': r[2] if r else None}


def salvar_empresa(db, cid, ativo, mascarar):
    schema(db)
    db.execute('''INSERT INTO ia_empresa VALUES (?,?,?,?) ON CONFLICT(company_id) DO UPDATE SET
        ativo=excluded.ativo, mascarar=excluded.mascarar, atualizado=excluded.atualizado''', (cid, int(bool(ativo)), int(bool(mascarar)), _agora()))
    return empresa(db, cid)


def disponivel(db, cid):
    """(pode_usar, motivo) — os agentes mostram o motivo quando a IA não está disponível."""
    if config()['provedor'] == 'desligado':
        return False, 'A IA está desligada nesta máquina (tela Agentes).'
    if not pronta():
        return False, 'Falta a chave da IA (tela Agentes).'
    if not empresa(db, cid)['ativo']:
        return False, 'A IA não foi autorizada para esta empresa (tela Agentes).'
    return True, ''


# ------------------------------------------------------------------ mascaramento

_DOC = re.compile(r'\b\d{2}\.?\d{3}\.?\d{3}/?\d{4}-?\d{2}\b|\b\d{3}\.?\d{3}\.?\d{3}-?\d{2}\b')
_CONTA = re.compile(r'\b(?:C/?C|CONTA|AG|AGENCIA|AGÊNCIA)\s*:?\s*[\d./-]{4,}', re.I)


def mascarar(texto):
    t = _DOC.sub('[documento]', str(texto))
    return _CONTA.sub('[conta]', t)


# ------------------------------------------------------------------ chamada

def _eh_tempo(e):
    import socket
    return isinstance(e, (TimeoutError, socket.timeout)) or isinstance(getattr(e, 'reason', None), (TimeoutError, socket.timeout))


def _rede(url, corpo, cabecalhos, timeout, provedor=''):
    req = urllib.request.Request(url, data=json.dumps(corpo).encode('utf-8'), headers=cabecalhos, method='POST')
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode('utf-8'))
    except urllib.error.HTTPError as e:
        try:
            det = json.loads(e.read().decode('utf-8'))
            err = det.get('error') if isinstance(det.get('error'), dict) else {}
            msg = err.get('message') if err else det.get('error')
            cod = str(err.get('code') or err.get('type') or '')
        except Exception:
            msg, cod = '', ''
        if provedor == 'openai':
            # v3.0.72: mensagens fixas por causa; o texto do provedor não é repassado (pode citar parte da chave)
            if e.code == 401:
                raise IAIndisponivel('A OpenAI recusou a chave da API (chave inválida ou revogada). Confira a chave em Agentes → Conexão com a IA.', 'chave')
            if e.code == 403:
                raise IAIndisponivel('A chave da OpenAI não tem permissão para este modelo ou projeto. Confira o projeto da chave na OpenAI.', 'chave')
            if e.code == 404 or cod == 'model_not_found':
                raise IAIndisponivel('O modelo configurado não está disponível para esta chave da OpenAI. Escolha outro modelo em Agentes.', 'modelo')
            if e.code == 429:
                if cod == 'insufficient_quota':
                    raise IAIndisponivel('A conta da OpenAI está sem crédito ou atingiu a cota. Confira o faturamento na OpenAI.', 'limite')
                raise IAIndisponivel('A OpenAI pediu para esperar (limite de uso por minuto). Tente de novo em alguns minutos.', 'limite')
            if e.code == 400 and re.search(r'json_schema|text\.format|response_format|structured', str(msg or ''), re.I):
                raise IAIndisponivel('O modelo configurado não aceita saída estruturada. Escolha um modelo compatível em Agentes.', 'modelo')
            raise IAIndisponivel(f'A OpenAI respondeu com erro {e.code}.', 'provedor')
        if e.code in (401, 403):
            raise IAIndisponivel('A chave da IA foi recusada pelo provedor. Confira a chave na tela Agentes.', 'chave')
        if e.code == 429:
            raise IAIndisponivel('O provedor da IA pediu para esperar (limite de uso). Tente de novo em alguns minutos.', 'limite')
        raise IAIndisponivel(f'O provedor da IA respondeu com erro {e.code}' + (f': {msg}' if msg else '.'))
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        if _eh_tempo(e):
            raise IAIndisponivel(f'O provedor da IA não respondeu em {int(timeout)} segundos (tempo excedido). Tente de novo.', 'tempo')
        raise IAIndisponivel(f'Não consegui falar com o provedor da IA ({type(e).__name__}). Confira a internet ou o servidor local.', 'conexao')


def _texto_openai(r):
    """Responses API: output[] → itens 'message' → content[] 'output_text' (texto) ou 'refusal' (recusa)."""
    partes = []
    for item in r.get('output') or []:
        if item.get('type') != 'message':
            continue
        for c in item.get('content') or []:
            if c.get('type') == 'refusal':
                raise IAIndisponivel('A OpenAI recusou responder a este pedido.', 'recusa')
            if c.get('type') == 'output_text':
                partes.append(c.get('text') or '')
    if not partes and r.get('status') == 'incomplete':
        raise IAIndisponivel('A resposta da OpenAI veio incompleta (limite de tamanho). Tente de novo.', 'formato')
    return ''.join(partes)


def perguntar(db, cid, ferramenta, sistema, usuario, max_tokens=4000, timeout=180, consentimento=True, esquema=None):
    """Envia (sistema, usuario) ao provedor configurado e devolve o texto da resposta.
    consentimento=False só para o teste de conexão, que não leva dado de empresa.
    esquema (v3.0.72): {'name', 'schema'} — na OpenAI vira saída estruturada estrita; nos outros provedores o agente
    pede JSON no texto e o servidor valida do mesmo jeito."""
    if consentimento:
        ok, motivo = disponivel(db, cid)
    else:
        ok, motivo = (pronta(), 'A IA está desligada ou sem chave (tela Agentes).')
    if not ok:
        raise IAIndisponivel(motivo, 'desligada')
    cfg = config()
    if not consentimento or empresa(db, cid)['mascarar']:
        usuario = mascarar(usuario)
    t0 = time.monotonic(); uso = {}; texto = ''; erro = None
    try:
        if _transporte:
            texto, uso = _transporte(sistema, usuario, cfg) if esquema is None else _transporte(sistema, usuario, cfg, esquema)
        elif cfg['provedor'] == 'openai':
            corpo = {'model': cfg['modelo'], 'max_output_tokens': max_tokens, 'store': False,
                     'input': [{'role': 'system', 'content': sistema}, {'role': 'user', 'content': usuario}]}
            if esquema:
                corpo['text'] = {'format': {'type': 'json_schema', 'name': esquema['name'], 'schema': esquema['schema'], 'strict': True}}
            r = _rede(URL_OPENAI, corpo, {'content-type': 'application/json', 'authorization': 'Bearer ' + _chave('openai')}, timeout, 'openai')
            texto = _texto_openai(r)
            uso = {'entrada': (r.get('usage') or {}).get('input_tokens'), 'saida': (r.get('usage') or {}).get('output_tokens')}
        elif cfg['provedor'] == 'anthropic':
            r = _rede(URL_ANTHROPIC, {'model': cfg['modelo'], 'max_tokens': max_tokens, 'system': sistema,
                                      'messages': [{'role': 'user', 'content': usuario}]},
                      {'content-type': 'application/json', 'x-api-key': _chave('anthropic'), 'anthropic-version': '2023-06-01'}, timeout)
            texto = ''.join(b.get('text', '') for b in r.get('content', []) if b.get('type') == 'text')
            uso = {'entrada': (r.get('usage') or {}).get('input_tokens'), 'saida': (r.get('usage') or {}).get('output_tokens')}
        else:
            r = _rede(cfg['url_local'].rstrip('/') + '/v1/chat/completions',
                      {'model': cfg['modelo'], 'max_tokens': max_tokens, 'temperature': 0.2,
                       'messages': [{'role': 'system', 'content': sistema}, {'role': 'user', 'content': usuario}]},
                      {'content-type': 'application/json'}, timeout)
            texto = ((r.get('choices') or [{}])[0].get('message') or {}).get('content', '')
            uso = {'entrada': (r.get('usage') or {}).get('prompt_tokens'), 'saida': (r.get('usage') or {}).get('completion_tokens')}
        if not texto.strip():
            raise IAIndisponivel('A IA respondeu vazio.', 'formato')
        return texto
    except IAIndisponivel as e:
        erro = f'[{e.codigo}] {e}'          # só o código e a mensagem fixa: nem chave nem conteúdo do documento
        raise
    finally:
        schema(db)
        db.execute('INSERT INTO ia_chamadas VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)',
                   (secrets.token_urlsafe(10), cid, ferramenta, cfg['provedor'], cfg['modelo'], len(sistema) + len(usuario), len(texto),
                    uso.get('entrada'), uso.get('saida'), int((time.monotonic() - t0) * 1000), int(erro is None), erro, _agora()))


def json_da_resposta(texto):
    """A IA às vezes envolve o JSON em texto ou em ```json; pega o primeiro objeto/lista válido."""
    t = re.sub(r'```(?:json)?', '', str(texto))
    for abre, fecha in (('{', '}'), ('[', ']')):
        i = t.find(abre)
        while i != -1:
            j = t.rfind(fecha)
            while j > i:
                try:
                    return json.loads(t[i:j + 1])
                except Exception:
                    j = t.rfind(fecha, i, j)
            i = t.find(abre, i + 1)
    raise IAIndisponivel('A resposta da IA não veio no formato esperado. Tente de novo.', 'formato')


def chamadas(db, cid=None, limite=50):
    schema(db)
    q = 'SELECT company_id,ferramenta,provedor,modelo,enviado_chars,recebido_chars,entrada_tokens,saida_tokens,ms,ok,erro,quando FROM ia_chamadas'
    args = ()
    if cid:
        q += ' WHERE company_id=?'; args = (cid,)
    q += ' ORDER BY quando DESC LIMIT ?'
    cols = ('empresa', 'ferramenta', 'provedor', 'modelo', 'enviado', 'recebido', 'tokens_entrada', 'tokens_saida', 'ms', 'ok', 'erro', 'quando')
    return [dict(zip(cols, r)) for r in db.execute(q, args + (limite,))]
