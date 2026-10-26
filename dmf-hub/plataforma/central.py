"""Banco CENTRAL da plataforma: escritórios, identidades, vínculos, sessões, convites, solicitações e auditoria.
Nenhum dado contábil fica aqui — esses ficam no banco de cada escritório."""
from __future__ import annotations

import hashlib
import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone

from . import config

VERSAO = 1
ESQUEMA = [
    '''CREATE TABLE escritorios (id TEXT PRIMARY KEY, nome TEXT NOT NULL, cnpj TEXT, status TEXT NOT NULL DEFAULT 'pendente'
        CHECK (status IN ('pendente','ativo','suspenso')), criado_em TEXT NOT NULL, aprovado_em TEXT, suspenso_em TEXT,
        motivo TEXT, versao_app TEXT, solicitacao_id TEXT)''',
    '''CREATE TABLE usuarios (id TEXT PRIMARY KEY, email TEXT UNIQUE NOT NULL, nome TEXT NOT NULL, senha TEXT,
        superadmin INTEGER NOT NULL DEFAULT 0, ativo INTEGER NOT NULL DEFAULT 1, totp_segredo TEXT, totp_ultimo INTEGER, totp_pendente TEXT,
        criado_em TEXT NOT NULL, ultimo_acesso TEXT)''',
    '''CREATE TABLE vinculos (usuario_id TEXT PRIMARY KEY REFERENCES usuarios(id), escritorio_id TEXT NOT NULL REFERENCES escritorios(id),
        papel TEXT NOT NULL CHECK (papel IN ('admin','usuario')), ativo INTEGER NOT NULL DEFAULT 1, criado_em TEXT NOT NULL)''',
    '''CREATE TABLE convites (id TEXT PRIMARY KEY, token_hash TEXT UNIQUE NOT NULL, escritorio_id TEXT NOT NULL REFERENCES escritorios(id),
        email TEXT NOT NULL, papel TEXT NOT NULL CHECK (papel IN ('admin','usuario')), criado_por TEXT NOT NULL, criado_em TEXT NOT NULL,
        expira TEXT NOT NULL, usado_em TEXT, revogado INTEGER NOT NULL DEFAULT 0)''',
    '''CREATE TABLE sessoes (id_hash TEXT PRIMARY KEY, usuario_id TEXT NOT NULL REFERENCES usuarios(id), csrf TEXT NOT NULL,
        criada TEXT NOT NULL, ultimo REAL NOT NULL, expira REAL NOT NULL, mfa_ok INTEGER NOT NULL DEFAULT 0,
        escritorio_id TEXT, suporte INTEGER NOT NULL DEFAULT 0, escrita INTEGER NOT NULL DEFAULT 0, ip TEXT, ua TEXT)''',
    '''CREATE TABLE tokens (token_hash TEXT PRIMARY KEY, tipo TEXT NOT NULL CHECK (tipo IN ('redefinir','ativar')),
        usuario_id TEXT NOT NULL REFERENCES usuarios(id), criado TEXT NOT NULL, expira TEXT NOT NULL, usado INTEGER NOT NULL DEFAULT 0)''',
    '''CREATE TABLE solicitacoes (id TEXT PRIMARY KEY, nome TEXT NOT NULL, escritorio TEXT NOT NULL, email TEXT NOT NULL,
        whatsapp TEXT NOT NULL, mensagem TEXT, criado_em TEXT NOT NULL, origem TEXT, status TEXT NOT NULL DEFAULT 'nova',
        notificacao TEXT, observacao TEXT)''',
    '''CREATE TABLE emails (id INTEGER PRIMARY KEY AUTOINCREMENT, em TEXT NOT NULL, destino TEXT NOT NULL, assunto TEXT NOT NULL,
        situacao TEXT NOT NULL, erro TEXT)''',
    '''CREATE TABLE auditoria (seq INTEGER PRIMARY KEY AUTOINCREMENT, em TEXT NOT NULL, ator TEXT NOT NULL, escritorio_id TEXT,
        acao TEXT NOT NULL, detalhe TEXT, ip TEXT, hash_anterior TEXT NOT NULL, hash TEXT NOT NULL)''',
    '''CREATE TABLE metricas (escritorio_id TEXT NOT NULL, dia TEXT NOT NULL, requisicoes INTEGER NOT NULL DEFAULT 0,
        erros INTEGER NOT NULL DEFAULT 0, envios INTEGER NOT NULL DEFAULT 0, PRIMARY KEY (escritorio_id, dia))''',
    '''CREATE TABLE falhas (id INTEGER PRIMARY KEY AUTOINCREMENT, em TEXT NOT NULL, escritorio_id TEXT, rota TEXT, situacao INTEGER, detalhe TEXT)''',
    # a trilha de auditoria só aceita inclusão: alterar ou apagar é recusado pelo próprio banco
    '''CREATE TRIGGER auditoria_sem_alterar BEFORE UPDATE ON auditoria BEGIN SELECT RAISE(ABORT, 'auditoria não pode ser alterada'); END''',
    '''CREATE TRIGGER auditoria_sem_apagar BEFORE DELETE ON auditoria BEGIN SELECT RAISE(ABORT, 'auditoria não pode ser apagada'); END''',
    'CREATE INDEX idx_sessoes_usuario ON sessoes(usuario_id)',
    'CREATE INDEX idx_convites_escritorio ON convites(escritorio_id)',
]


def agora() -> str:
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


@contextmanager
def db():
    con = sqlite3.connect(config.central_db(), timeout=15, isolation_level=None)
    con.execute('PRAGMA journal_mode=WAL')
    con.execute('PRAGMA foreign_keys=ON')
    con.execute('PRAGMA busy_timeout=15000')
    try:
        _migrar(con)
        con.execute('BEGIN IMMEDIATE')
        yield con
        con.execute('COMMIT')
    except BaseException:
        if con.in_transaction:
            con.execute('ROLLBACK')
        raise
    finally:
        con.close()


_PRONTO: set[str] = set()


def _migrar(con):
    chave = str(config.central_db())
    if chave in _PRONTO:
        return
    v = con.execute('PRAGMA user_version').fetchone()[0]
    if v < 1:
        con.execute('BEGIN IMMEDIATE')
        for sql in ESQUEMA:
            con.execute(sql)
        con.execute(f'PRAGMA user_version={VERSAO}')
        con.execute('COMMIT')
    _PRONTO.add(chave)


def h(texto: str) -> str:
    return hashlib.sha256(texto.encode()).hexdigest()


# ------------------------------------------------------------------ auditoria encadeada

def auditar(con, ator: str, acao: str, escritorio_id: str | None = None, detalhe=None, ip: str | None = None):
    """Cada linha guarda o hash da anterior: apagar ou editar uma linha quebra a corrente (e o banco recusa)."""
    ant = con.execute('SELECT hash FROM auditoria ORDER BY seq DESC LIMIT 1').fetchone()
    anterior = ant[0] if ant else '0' * 64
    em = agora()
    det = json.dumps(detalhe, ensure_ascii=False, sort_keys=True) if detalhe is not None else None
    corpo = json.dumps([anterior, em, ator, escritorio_id, acao, det, ip], ensure_ascii=False)
    con.execute('INSERT INTO auditoria (em, ator, escritorio_id, acao, detalhe, ip, hash_anterior, hash) VALUES (?,?,?,?,?,?,?,?)',
                (em, ator, escritorio_id, acao, det, ip, anterior, h(corpo)))


def verificar_auditoria(con) -> tuple[bool, int]:
    anterior = '0' * 64
    n = 0
    for em, ator, eid, acao, det, ip, ha, hh in con.execute(
            'SELECT em, ator, escritorio_id, acao, detalhe, ip, hash_anterior, hash FROM auditoria ORDER BY seq'):
        if ha != anterior or h(json.dumps([anterior, em, ator, eid, acao, det, ip], ensure_ascii=False)) != hh:
            return False, n
        anterior, n = hh, n + 1
    return True, n
