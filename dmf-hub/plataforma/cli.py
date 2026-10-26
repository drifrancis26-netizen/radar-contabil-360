"""Comandos de administração no SERVIDOR (só quem tem acesso ao servidor consegue rodar).

  python -m plataforma.cli superadmin EMAIL "NOME"      cria/reativa o acesso mestre e gera o link de ativação
                                                        (senha + aplicativo autenticador). Se houver SMTP, o link vai
                                                        para o e-mail (prova que a caixa é sua); senão, aparece aqui.
  python -m plataforma.cli escritorio "NOME"            cria um escritório (já ativo) — útil para o escritório inicial
  python -m plataforma.cli restaurar ID ARQUIVO.zip     restaura o backup de UM escritório (ex.: base vinda do Windows)
  python -m plataforma.cli vincular EMAIL ID [admin]     liga um usuário já existente (ex.: o acesso mestre) a um escritório
  python -m plataforma.cli auditoria                    confere a integridade da trilha de auditoria
"""
from __future__ import annotations

import argparse
import asyncio
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import backups, central, config, emails, escritorios as ESC
from . import seguranca as S
from .app import EMAIL, _novo_id, _slug


def superadmin(email: str, nome: str, mostrar: bool):
    email = email.strip().lower()
    if not EMAIL.match(email):
        sys.exit('E-mail inválido.')
    t, th = S.token()
    with central.db() as con:
        u = con.execute('SELECT id FROM usuarios WHERE email=?', (email,)).fetchone()
        if u:
            uid = u[0]
            con.execute('UPDATE usuarios SET superadmin=1, nome=?, senha=NULL, totp_segredo=NULL, totp_pendente=NULL, ativo=1 WHERE id=?', (nome, uid))
            con.execute('DELETE FROM sessoes WHERE usuario_id=?', (uid,))
        else:
            uid = _novo_id('u')
            con.execute('INSERT INTO usuarios (id, email, nome, superadmin, criado_em) VALUES (?,?,?,1,?)', (uid, email, nome, central.agora()))
        con.execute("UPDATE tokens SET usado=1 WHERE usuario_id=? AND tipo='ativar'", (uid,))
        con.execute('INSERT INTO tokens VALUES (?,?,?,?,?,0)', (th, 'ativar', uid, central.agora(),
                                                               (datetime.now(timezone.utc) + timedelta(minutes=30)).isoformat(timespec='seconds')))
        central.auditar(con, 'servidor', 'acesso_mestre_preparado', None, {'email': email})
    link = f'{config.url_app()}/_sv/ativar#t={t}'
    if config.smtp() and not mostrar:
        ok, situacao = emails.enviar(email, 'Saldovera — ativar o acesso mestre',
                                     f'Link de ativação do acesso mestre (vale 30 minutos):\n\n{link}\n\nVocê vai criar a senha e ligar o aplicativo autenticador.')
        print('Link enviado para', email if ok else f'(falhou: {situacao}) — rode de novo com --mostrar-link')
    else:
        print('Abra em até 30 minutos (não compartilhe):\n', link)


def escritorio(nome: str) -> str:
    eid = _slug(nome)
    ESC.criar_pasta(eid)
    with central.db() as con:
        con.execute("INSERT INTO escritorios (id, nome, status, criado_em, aprovado_em) VALUES (?,?,?,?,?)",
                    (eid, nome, 'ativo', central.agora(), central.agora()))
        central.auditar(con, 'servidor', 'escritorio_criado', eid, {'nome': nome})
    print(eid)
    return eid


def restaurar(eid: str, arquivo: str):
    with central.db() as con:
        if not con.execute('SELECT 1 FROM escritorios WHERE id=?', (eid,)).fetchone():
            sys.exit('Escritório não encontrado.')
    asyncio.run(ESC.parar(eid))
    res = backups.restaurar(eid, Path(arquivo).read_bytes())
    with central.db() as con:
        central.auditar(con, 'servidor', 'backup_restaurado', eid, res)
    print(f'Restaurado: {res["empresas"]} empresa(s). Pasta anterior: {res["anterior"] or "nenhuma"}.')


def vincular(email: str, eid: str, papel: str):
    if papel not in ('admin', 'usuario'):
        sys.exit('Papel deve ser admin ou usuario.')
    with central.db() as con:
        u = con.execute('SELECT id FROM usuarios WHERE email=?', (email.strip().lower(),)).fetchone()
        if not u or not con.execute('SELECT 1 FROM escritorios WHERE id=?', (eid,)).fetchone():
            sys.exit('Usuário ou escritório não encontrado.')
        con.execute('INSERT OR REPLACE INTO vinculos VALUES (?,?,?,1,?)', (u[0], eid, papel, central.agora()))
        central.auditar(con, 'servidor', 'vinculo_criado', eid, {'email': email, 'papel': papel})
    print(f'{email} ligado a {eid} como {papel}.')


def main(argv=None):
    ap = argparse.ArgumentParser(prog='python -m plataforma.cli', description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='cmd', required=True)
    a = sub.add_parser('superadmin'); a.add_argument('email'); a.add_argument('nome'); a.add_argument('--mostrar-link', action='store_true')
    b = sub.add_parser('escritorio'); b.add_argument('nome')
    c = sub.add_parser('restaurar'); c.add_argument('id'); c.add_argument('arquivo')
    v = sub.add_parser('vincular'); v.add_argument('email'); v.add_argument('id'); v.add_argument('papel', nargs='?', default='admin')
    sub.add_parser('auditoria')
    o = ap.parse_args(argv)
    if o.cmd == 'superadmin':
        superadmin(o.email, o.nome, o.mostrar_link)
    elif o.cmd == 'escritorio':
        escritorio(o.nome)
    elif o.cmd == 'vincular':
        vincular(o.email, o.id, o.papel)
    elif o.cmd == 'restaurar':
        restaurar(o.id, o.arquivo)
    else:
        with central.db() as con:
            ok, n = central.verificar_auditoria(con)
        print(('ÍNTEGRA' if ok else 'ADULTERADA') + f' ({n} registros conferidos)')


if __name__ == '__main__':
    main()
