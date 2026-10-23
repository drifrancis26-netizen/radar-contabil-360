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
PROVEDORES = ('desligado', 'anthropic', 'local')
MODELO_PADRAO = {'anthropic': 'claude-sonnet-5-5', 'local': 'llama3.1'}
URL_ANTHROPIC = 'https://api.anthropic.com/v1/messages'

# Para testes: função (sistema, usuario, cfg) -> (texto, uso) que substitui a chamada de rede.
_transporte = None


class IAIndisponivel(Exception):
    """A IA não está ligada (provedor ou empresa) ou a chamada falhou; o agente usa só as regras locais."""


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


def _chave():
    if os.environ.get('DMF_IA_CHAVE'):
        return os.environ['DMF_IA_CHAVE'].strip()
    try:
        return (PASTA / 'chave').read_text(encoding='utf-8').strip()
    except Exception:
        return ''


def config_publica():
    c = config(); k = _chave()
    return {**c, 'chave_configurada': bool(k), 'chave_final': ('…' + k[-4:]) if len(k) >= 8 else '',
            'chave_do_ambiente': bool(os.environ.get('DMF_IA_CHAVE')), 'pronta': pronta()}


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
    chave = obj.get('chave')
    if isinstance(chave, str) and chave.strip():
        if chave.strip() == 'APAGAR':
            try:
                (PASTA / 'chave').unlink()
            except FileNotFoundError:
                pass
        else:
            if len(chave.strip()) < 20 or re.search(r'\s', chave.strip()):
                raise HTTPException(422, 'Chave inválida')
            arq = PASTA / 'chave'
            arq.write_text(chave.strip(), encoding='utf-8')
            try:
                os.chmod(arq, 0o600)
            except Exception:
                pass
    return config_publica()


def pronta():
    c = config()
    if c['provedor'] == 'anthropic':
        return bool(_chave())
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

def _rede(url, corpo, cabecalhos, timeout):
    req = urllib.request.Request(url, data=json.dumps(corpo).encode('utf-8'), headers=cabecalhos, method='POST')
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode('utf-8'))
    except urllib.error.HTTPError as e:
        try:
            det = json.loads(e.read().decode('utf-8'))
            msg = (det.get('error') or {}).get('message') if isinstance(det.get('error'), dict) else det.get('error')
        except Exception:
            msg = ''
        if e.code in (401, 403):
            raise IAIndisponivel('A chave da IA foi recusada pelo provedor. Confira a chave na tela Agentes.')
        if e.code == 429:
            raise IAIndisponivel('O provedor da IA pediu para esperar (limite de uso). Tente de novo em alguns minutos.')
        raise IAIndisponivel(f'O provedor da IA respondeu com erro {e.code}' + (f': {msg}' if msg else '.'))
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise IAIndisponivel(f'Não consegui falar com o provedor da IA ({type(e).__name__}). Confira a internet ou o servidor local.')


def perguntar(db, cid, ferramenta, sistema, usuario, max_tokens=4000, timeout=180, consentimento=True):
    """Envia (sistema, usuario) ao provedor configurado e devolve o texto da resposta.
    consentimento=False só para o teste de conexão, que não leva dado de empresa."""
    if consentimento:
        ok, motivo = disponivel(db, cid)
    else:
        ok, motivo = (pronta(), 'A IA está desligada ou sem chave (tela Agentes).')
    if not ok:
        raise IAIndisponivel(motivo)
    cfg = config()
    if not consentimento or empresa(db, cid)['mascarar']:
        usuario = mascarar(usuario)
    t0 = time.monotonic(); uso = {}; texto = ''; erro = None
    try:
        if _transporte:
            texto, uso = _transporte(sistema, usuario, cfg)
        elif cfg['provedor'] == 'anthropic':
            r = _rede(URL_ANTHROPIC, {'model': cfg['modelo'], 'max_tokens': max_tokens, 'system': sistema,
                                      'messages': [{'role': 'user', 'content': usuario}]},
                      {'content-type': 'application/json', 'x-api-key': _chave(), 'anthropic-version': '2023-06-01'}, timeout)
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
            raise IAIndisponivel('A IA respondeu vazio.')
        return texto
    except IAIndisponivel as e:
        erro = str(e)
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
    raise IAIndisponivel('A resposta da IA não veio no formato esperado. Tente de novo.')


def chamadas(db, cid=None, limite=50):
    schema(db)
    q = 'SELECT company_id,ferramenta,provedor,modelo,enviado_chars,recebido_chars,entrada_tokens,saida_tokens,ms,ok,erro,quando FROM ia_chamadas'
    args = ()
    if cid:
        q += ' WHERE company_id=?'; args = (cid,)
    q += ' ORDER BY quando DESC LIMIT ?'
    cols = ('empresa', 'ferramenta', 'provedor', 'modelo', 'enviado', 'recebido', 'tokens_entrada', 'tokens_saida', 'ms', 'ok', 'erro', 'quando')
    return [dict(zip(cols, r)) for r in db.execute(q, args + (limite,))]
