"""v3.0.73 — Diagnóstico: registra as importações que dão erro e as quedas graves do servidor.

Fica tudo na pasta de dados, em `diagnostico/` (neste computador; nada é enviado para fora):
- `erros_importacao.jsonl`: uma linha por envio de arquivo que terminou em erro (quando, quem, empresa, rota, arquivo,
  código e mensagem). Também entra o envio que respondeu 200 mas trouxe "erro" (ex.: lote/identificar).
- `arquivos/`: cópia do envio que deu erro (o pedido inteiro, como chegou), para reproduzir o problema. Ficam os 30 mais
  recentes e no máximo 60 MB por envio.
- `falhas_graves.log`: rastro das threads quando o Python cai por erro nativo (biblioteca de PDF, memória).
Não altera o pedido nem a resposta.
"""
from __future__ import annotations

import asyncio
import faulthandler
import json
import re
import tempfile
import time
from datetime import datetime
from pathlib import Path

LIMITE_COPIA = 60 * 1024 * 1024
LIMITE_CORPO = 200 * 1024
MANTER = 30
_FALHAS = None


def pasta() -> Path:
    import hub_api
    p = Path(hub_api.STORE) / 'diagnostico'
    (p / 'arquivos').mkdir(parents=True, exist_ok=True)
    return p


DIAS_COPIA = 30          # v3.0.180: cópia de arquivo recusado (extrato, SPED, Razão) é apagada depois de 30 dias
LIMITE_JSONL = 2 * 1024 * 1024


def limpar_antigos(p=None):
    """Apaga as cópias de envios recusados com mais de 30 dias (trazem dados de cliente) e limita o registro a 2 MB."""
    n = 0
    try:
        p = p or pasta()
        corte = time.time() - DIAS_COPIA * 86400
        for f in (p / 'arquivos').glob('*.multipart'):
            try:
                if f.stat().st_mtime < corte:
                    f.unlink(); n += 1
            except OSError:
                pass
        j = p / 'erros_importacao.jsonl'
        if j.exists() and j.stat().st_size > LIMITE_JSONL:
            linhas = j.read_text(encoding='utf-8', errors='replace').splitlines()
            j.write_text('\n'.join(linhas[-2000:]) + '\n', encoding='utf-8')
    except Exception:
        pass
    return n


def ligar_falhas_graves():
    """faulthandler grava o rastro de todas as threads se o processo cair (ex.: código 3221226356 / 0xC0000374)."""
    global _FALHAS
    try:
        _FALHAS = open(pasta() / 'falhas_graves.log', 'a', encoding='utf-8')
        _FALHAS.write(f'\n=== servidor iniciado {datetime.now():%Y-%m-%d %H:%M:%S} ===\n'); _FALHAS.flush()
        faulthandler.enable(file=_FALHAS, all_threads=True)
        limpar_antigos()
    except Exception:
        pass


def _usuario(scope) -> str:
    try:
        import usuarios_v210 as SV
        from starlette.requests import Request
        u = SV.usuario_da_sessao(Request({'type': 'http', 'headers': scope.get('headers') or []}))
        return (u or {}).get('email') or (u or {}).get('nome') or ''
    except Exception:
        return ''


def _registrar(info: dict, spool, copiar: bool):
    try:
        p = pasta()
        if copiar and spool is not None:
            spool.seek(0)
            nome = re.sub(r'[^\w.-]+', '_', info.get('arquivo') or 'envio')[:80]
            alvo = p / 'arquivos' / f'{datetime.now():%Y%m%d_%H%M%S}_{nome}.multipart'
            with open(alvo, 'wb') as f:
                while True:
                    b = spool.read(1024 * 1024)
                    if not b:
                        break
                    f.write(b)
            info['copia'] = alvo.name
            for velho in sorted((p / 'arquivos').glob('*.multipart'))[:-MANTER]:
                velho.unlink(missing_ok=True)
            limpar_antigos(p)
        pid = ''
        try:
            import layouts_fila_v374 as LF          # v3.0.74: erro de layout vira pedido de adaptação
            if info.get('copia') and LF.eh_layout(info.get('status') or 0, info.get('mensagem') or ''):
                pid = LF.criar_pedido(info)
                info['pedido_layout'] = pid
        except Exception:
            pid = ''
        with open(p / 'erros_importacao.jsonl', 'a', encoding='utf-8') as f:
            f.write(json.dumps(info, ensure_ascii=False) + '\n')
        return pid
    except Exception:
        return ''


class RegistroErros:
    """Middleware ASGI puro: copia o envio enquanto ele passa e, se a resposta for erro, registra. v3.0.74: a resposta
    (JSON pequeno) é segurada até o fim para, quando o erro é de layout, abrir o pedido de adaptação e dizer isso ao
    usuário na própria mensagem."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope.get('type') != 'http' or scope.get('method') != 'POST':
            return await self.app(scope, receive, send)
        headers = {k.decode('latin-1').lower(): v.decode('latin-1') for k, v in scope.get('headers') or []}
        if 'multipart/form-data' not in headers.get('content-type', ''):
            return await self.app(scope, receive, send)
        spool = tempfile.SpooledTemporaryFile(max_size=8 * 1024 * 1024)
        tam = [0, False]
        estado = {'start': None, 'corpo': bytearray(), 'passou': False}
        inicio = time.monotonic()

        async def rx():
            msg = await receive()
            if msg.get('type') == 'http.request':
                b = msg.get('body') or b''
                if tam[0] + len(b) <= LIMITE_COPIA:
                    spool.write(b)
                else:
                    tam[1] = True
                tam[0] += len(b)
            return msg

        async def tx(msg):
            if estado['passou']:
                return await send(msg)
            if msg.get('type') == 'http.response.start':
                estado['start'] = msg
                return
            if msg.get('type') == 'http.response.body':
                estado['corpo'] += msg.get('body') or b''
                if len(estado['corpo']) > LIMITE_CORPO:          # resposta grande: não é erro; segue sem segurar
                    estado['passou'] = True
                    await send(estado['start'])
                    await send({'type': 'http.response.body', 'body': bytes(estado['corpo']), 'more_body': msg.get('more_body', False)})
                    return
                if not msg.get('more_body'):
                    await _final()
                return
            await send(msg)

        async def _final():
            st = estado['start'].get('status', 0)
            corpo = bytes(estado['corpo'])
            novo = await _avaliar(st, corpo, None)
            hs = [(k, v) for k, v in estado['start'].get('headers') or [] if k.lower() != b'content-length']
            if novo is not None:
                corpo = novo
            hs.append((b'content-length', str(len(corpo)).encode()))
            estado['passou'] = True
            await send(dict(estado['start'], headers=hs))
            await send({'type': 'http.response.body', 'body': corpo, 'more_body': False})

        async def _avaliar(st, corpo, excecao):
            """Registra o erro; se for layout, abre o pedido e devolve o corpo com o aviso (ou None)."""
            texto = corpo.decode('utf-8', 'replace')
            try:
                d = json.loads(texto) if texto.strip().startswith('{') else None
            except Exception:
                d = None
            mensagem, erro_200 = '', False
            if isinstance(d, dict):
                det = d.get('detail') if st >= 400 else d.get('erro')
                mensagem = det if isinstance(det, str) else json.dumps(det, ensure_ascii=False)[:2000] if det else ''
                erro_200 = st < 400 and bool(d.get('erro'))
            elif st >= 400:
                mensagem = texto[:2000]
            if excecao is not None:
                mensagem = f'{type(excecao).__name__}: {excecao}'[:2000]
            if not ((st >= 400 and st not in (401, 403)) or erro_200):
                return None
            spool.seek(0)
            cab = spool.read(65536).decode('latin-1', 'replace')
            arqs = re.findall(r'filename="([^"]*)"', cab)
            path = scope.get('path') or ''
            emp = re.search(r'/company/([\w-]+)', path)
            info = {'quando': datetime.now().isoformat(timespec='seconds'), 'status': st, 'rota': path,
                    'empresa': emp.group(1) if emp else '', 'usuario': _usuario(scope),
                    'arquivo': arqs[0] if arqs else '', 'arquivos': arqs[:10], 'bytes': tam[0],
                    'segundos': round(time.monotonic() - inicio, 1), 'mensagem': mensagem, 'copia_incompleta': tam[1]}
            pid = await asyncio.to_thread(_registrar, info, spool, not tam[1])
            if not pid or not isinstance(d, dict):
                return None
            aviso = (f' · O Saldovera ainda não lê este layout: ele foi enviado para adaptação (pedido {pid}). '
                     'Você verá um aviso no topo da tela quando estiver pronto; aí é só atualizar a página e importar de novo.')
            chave = 'detail' if st >= 400 else 'erro'
            if isinstance(d.get(chave), str):
                d[chave] += aviso
            elif isinstance(d.get(chave), dict):
                d[chave]['mensagem'] = str(d[chave].get('mensagem') or '') + aviso
            d['pedido_layout'] = pid
            return json.dumps(d, ensure_ascii=False).encode('utf-8')

        try:
            await self.app(scope, rx, tx)
            if not estado['passou'] and estado['start'] is not None:     # app terminou sem more_body=False
                await _final()
        except Exception as e:
            try:
                await _avaliar(500, b'', e)
            except Exception:
                pass
            raise
        finally:
            spool.close()
