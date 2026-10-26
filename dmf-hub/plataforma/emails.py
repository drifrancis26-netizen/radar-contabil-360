"""Envio de e-mail por SMTP (ex.: Gmail com senha de app). Sem SMTP configurado, nada finge ter sido enviado:
o envio fica registrado como 'nao_configurado' e as telas mostram o link para envio manual."""
from __future__ import annotations

import smtplib
import ssl
from email.message import EmailMessage

from . import central, config


def enviar(destino: str, assunto: str, texto: str) -> tuple[bool, str]:
    cfg = config.smtp()
    situacao, erro = 'nao_configurado', 'SMTP não configurado'
    if cfg:
        msg = EmailMessage()
        msg['From'] = f'Saldovera <{cfg["remetente"]}>'
        msg['To'] = destino
        msg['Subject'] = assunto
        msg.set_content(texto)
        try:
            ctx = ssl.create_default_context()
            if cfg['porta'] == 465:
                with smtplib.SMTP_SSL(cfg['host'], cfg['porta'], context=ctx, timeout=20) as s:
                    if cfg['usuario']:
                        s.login(cfg['usuario'], cfg['senha'])
                    s.send_message(msg)
            else:
                with smtplib.SMTP(cfg['host'], cfg['porta'], timeout=20) as s:
                    s.starttls(context=ctx)
                    if cfg['usuario']:
                        s.login(cfg['usuario'], cfg['senha'])
                    s.send_message(msg)
            situacao, erro = 'enviado', None
        except (OSError, smtplib.SMTPException) as e:
            situacao, erro = 'falhou', f'{type(e).__name__}: {str(e)[:200]}'
    with central.db() as con:
        con.execute('INSERT INTO emails (em, destino, assunto, situacao, erro) VALUES (?,?,?,?,?)', (central.agora(), destino, assunto[:200], situacao, erro))
    return situacao == 'enviado', situacao
