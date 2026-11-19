"""v3.0.95 — titular (CNPJ/razão social) do extrato que não confere: aviso claro + confirmação do operador, em vez de
bloqueio.

Antes, qualquer diferença de titular travava a importação ("CNPJ do arquivo não corresponde", "Razão social difere",
"Titular não identificado"), mesmo quando o problema era só o banco abreviar o nome ou o leitor não achar o CNPJ.

Regra agora:
- CNPJ do arquivo de OUTRA empresa cadastrada no Saldovera → continua bloqueado, dizendo qual (quase certo: empresa
  errada escolhida na tela);
- conta, agência ou banco diferentes do cadastro → continua bloqueado (é outra conta);
- só o titular não confere ou não foi reconhecido → a prévia mostra o aviso e pede uma marca a mais; com a marca, o
  extrato entra e o arquivo guarda quem confirmou e quando.
"""
from __future__ import annotations

import re
from datetime import datetime, timezone

from fastapi import HTTPException


def _dig(v) -> str:
    return re.sub(r'\D', '', str(v or ''))


def outra_empresa(db, cid: str, meta: dict):
    """Nome da outra empresa cadastrada com o CNPJ do arquivo (ou None)."""
    c = _dig((meta or {}).get('cnpj'))
    if len(c) != 14:
        return None
    r = db.execute('SELECT name FROM companies WHERE cnpj=? AND company_id<>?', (c, cid)).fetchone()
    return r[0] if r else None


def _fmt(c):
    c = _dig(c)
    return f'{c[:2]}.{c[2:5]}.{c[5:8]}/{c[8:12]}-{c[12:]}' if len(c) == 14 else c


def _texto(meta: dict, cnpj: str, name: str) -> str:
    """Aviso em linguagem clara: o que o arquivo traz × o que está cadastrado."""
    c, n = _dig((meta or {}).get('cnpj')), str((meta or {}).get('company_detected') or (meta or {}).get('titular_impresso') or '').strip()
    if c and c != _dig(cnpj):
        return f'O CNPJ do extrato ({_fmt(c)}{" — " + n if n else ""}) é diferente do CNPJ da empresa ({_fmt(cnpj)} — {name})'
    if n:
        return f'O nome do titular no extrato ("{n}") é diferente da razão social cadastrada ("{name}")'
    return 'O extrato não traz CNPJ nem nome do titular que o Saldovera reconheça'


def quem(req) -> str:
    try:
        import usuarios_v210 as SV
        u = SV.usuario_da_sessao(req) or {}
        return u.get('email') or u.get('nome') or 'operador'
    except Exception:
        return 'operador'


def conferir_extrato(db, req, cid: str, cnpj: str, name: str, meta: dict, banco, *, allow_unlinked: bool, confirmado: bool):
    """Confere titular e conta do extrato. Devolve (validação, aviso). aviso != None: o titular não confere e o operador
    ainda precisa confirmar (prévia) ou já confirmou (confirmado=True). Bloqueios de conta/agência/banco sobem como 409."""
    from hub_api import _meta_agrees
    from bank_adapters import validate_identity, TitularNaoConfere
    aviso = None
    try:
        _meta_agrees(meta, cnpj, name, 'bank')
    except HTTPException as ex:
        outra = outra_empresa(db, cid, meta)
        # v3.0.101: CNPJ de outra empresa cadastrada não bloqueia mais: vira o aviso de titular, e o operador confirma
        aviso = (f'O extrato traz o CNPJ de {outra} ({meta.get("cnpj")}), outra empresa cadastrada no Saldovera' if outra
                 else (_texto(meta, cnpj, name) or str(ex.detail)))
    # v3.0.113: conta, agência, banco ou cadastro sem número que não conferem também viram ATENÇÃO + confirmação do
    # operador (não travam): o arquivo já foi lido e os saldos já fecharam no leitor — isso é o que continua bloqueando.
    conta_aviso = None
    try:
        v = validate_identity(meta, banco, cnpj, name, allow_unlinked=allow_unlinked, titular_confirmado=bool(aviso))
    except TitularNaoConfere as ex:
        aviso = _texto(meta, cnpj, name) or str(ex)
        try:
            v = validate_identity(meta, banco, cnpj, name, allow_unlinked=allow_unlinked, titular_confirmado=True)
        except ValueError as ex2:
            conta_aviso, v = str(ex2), 'CONFIRMAR_CONTA'
    except ValueError as ex:
        conta_aviso, v = str(ex), 'CONFIRMAR_CONTA'
    if conta_aviso and conta_aviso.startswith('Conta diferente'):
        # v3.0.178: o extrato é de OUTRA conta já cadastrada desta empresa? Diz qual, para não importar na conta errada
        try:
            from bank_adapters import account_key
            ch = account_key(str(meta.get('account') or ''))
            for nome_b, num_b in db.execute('SELECT name,account_number FROM bank_accounts WHERE company_id=?', (cid,)):
                if ch and num_b and account_key(num_b) == ch:
                    conta_aviso = (f'Este extrato é da conta {num_b} ({nome_b}), que já está cadastrada nesta empresa, e não da conta '
                                   f'selecionada ({banco[3]}). Cancele e importe na conta {num_b}')
                    break
        except Exception:
            pass
    if conta_aviso:
        conta_aviso = conta_aviso.rstrip('. ')
        meta['conta_aviso'] = conta_aviso
        aviso = conta_aviso + (f'. Além disso: {aviso}' if aviso else '')
    if aviso and confirmado:
        em = datetime.now(timezone.utc).isoformat(timespec='seconds')
        meta.setdefault('warnings', []).append(
            (f'Identificação não conferida automaticamente ({aviso}). Importado com a confirmação de {quem(req)} em {em[:10]}: '
             'o extrato fecha pelos saldos impressos.') if conta_aviso else
            (f'Titular não conferido automaticamente ({aviso}). Importado com a confirmação de '
             f'{quem(req)} em {em[:10]}: conta, agência e banco conferem com o cadastro.'))
        meta['titular_confirmado'] = {'por': quem(req), 'em': em, 'motivo': aviso}
        if conta_aviso:
            v = 'CONFIRMADO_PELO_OPERADOR'
    return v, aviso
