"""Configuração lida do ambiente (nada de senha ou chave no código)."""
from __future__ import annotations

import os
import secrets
from pathlib import Path

APP_DIR = Path(__file__).resolve().parents[1]          # onde está o server.py do Saldovera


def dados() -> Path:
    return Path(os.environ.get('SV_DADOS') or (Path.home() / '.saldovera_plataforma'))


def central_db() -> Path:
    p = dados() / 'central'
    p.mkdir(parents=True, exist_ok=True)
    return p / 'plataforma.db'


def pasta_escritorio(eid: str) -> Path:
    return dados() / 'escritorios' / eid


def sockets() -> Path:
    p = Path(os.environ.get('SV_SOCKETS') or (dados() / 'sockets'))
    p.mkdir(parents=True, exist_ok=True)
    return p


def dominio() -> str:
    return os.environ.get('SV_DOMINIO', 'saldovera.com.br').strip().lower()


def dominio_app() -> str:
    return os.environ.get('SV_DOMINIO_APP', 'app.' + dominio()).strip().lower()


def url_app() -> str:
    return 'https://' + dominio_app()


def email_notificacao() -> str:
    return os.environ.get('SV_NOTIFICAR', '').strip()


def segredo() -> bytes:
    """Segredo para assinar o formulário público (antispam). Gerado uma vez e guardado com permissão 600."""
    if os.environ.get('SV_SEGREDO'):
        return os.environ['SV_SEGREDO'].encode()
    f = dados() / 'central' / 'segredo'
    f.parent.mkdir(parents=True, exist_ok=True)
    if not f.exists():
        f.write_text(secrets.token_hex(32))
        os.chmod(f, 0o600)
    return f.read_text().strip().encode()


def smtp() -> dict | None:
    host = os.environ.get('SMTP_HOST', '').strip()
    if not host:
        return None
    return {'host': host, 'porta': int(os.environ.get('SMTP_PORTA') or 587), 'usuario': os.environ.get('SMTP_USUARIO', ''),
            'senha': os.environ.get('SMTP_SENHA', ''), 'remetente': os.environ.get('SMTP_REMETENTE') or os.environ.get('SMTP_USUARIO', '')}


OCIOSO_MIN = int(os.environ.get('SV_OCIOSO_MIN') or 20)      # processo de escritório sem uso é desligado
