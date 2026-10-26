"""Senha (scrypt), tokens de uso único, TOTP (pyotp, RFC 6238) e limite de tentativas."""
from __future__ import annotations

import hashlib
import hmac
import secrets
import time
from threading import RLock

import pyotp

MIN_SENHA = 10
COMUNS = {'saldovera123', 'contabilidade', '1234567890', 'senha12345', 'senha123456', 'qwertyuiop', 'abcdefghij', 'escritorio1'}


def hash_senha(senha: str) -> str:
    sal = secrets.token_bytes(16)
    d = hashlib.scrypt(senha.encode(), salt=sal, n=2 ** 15, r=8, p=1, maxmem=64 * 1024 * 1024, dklen=32)
    return f'scrypt${2 ** 15}$8$1${sal.hex()}${d.hex()}'


def confere_senha(senha: str, guardado: str | None) -> bool:
    try:
        alg, n, r, p, sal, d = (guardado or '').split('$')
        calc = hashlib.scrypt(senha.encode(), salt=bytes.fromhex(sal), n=int(n), r=int(r), p=int(p), maxmem=64 * 1024 * 1024, dklen=len(d) // 2)
        return alg == 'scrypt' and hmac.compare_digest(calc.hex(), d)
    except (ValueError, TypeError):
        return False


SENHA_FALSA = hash_senha(secrets.token_hex(8))   # tempo de resposta igual quando o e-mail não existe


def problema_senha(senha: str, email: str = '') -> str:
    if len(senha) < MIN_SENHA:
        return f'A senha precisa ter pelo menos {MIN_SENHA} caracteres.'
    if len(senha) > 200:
        return 'Senha longa demais.'
    local = email.split('@')[0].lower() if email else ''
    if senha.lower() in COMUNS or len(set(senha)) < 5 or (len(local) >= 4 and local in senha.lower()):
        return 'Escolha uma senha menos previsível (não use o e-mail, sequências ou caracteres repetidos).'
    return ''


def token() -> tuple[str, str]:
    """(token para o link, hash guardado no banco). O banco nunca guarda o token em si."""
    t = secrets.token_urlsafe(32)
    return t, hashlib.sha256(t.encode()).hexdigest()


def hash_token(t: str) -> str:
    return hashlib.sha256((t or '').encode()).hexdigest()


# ------------------------------------------------------------------ dois fatores

def novo_segredo_totp() -> str:
    return pyotp.random_base32()


def uri_totp(segredo: str, email: str) -> str:
    return pyotp.TOTP(segredo).provisioning_uri(name=email, issuer_name='Saldovera')


def confere_totp(segredo: str, codigo: str, ultimo: int | None) -> int | None:
    """Devolve o passo de tempo aceito (para impedir reuso do mesmo código) ou None."""
    codigo = ''.join(c for c in str(codigo or '') if c.isdigit())
    if not segredo or len(codigo) != 6:
        return None
    t = pyotp.TOTP(segredo)
    agora = int(time.time()) // 30
    for passo in (agora - 1, agora, agora + 1):
        if hmac.compare_digest(t.generate_otp(passo), codigo):
            if ultimo is not None and passo <= ultimo:
                return None
            return passo
    return None


# ------------------------------------------------------------------ tentativas

class Limite:
    def __init__(self, maximo: int, janela: int):
        self.maximo, self.janela, self._d, self._lock = maximo, janela, {}, RLock()

    def bloqueado(self, *chaves) -> int:
        agora = time.monotonic()
        with self._lock:
            for k in chaves:
                v = [t for t in self._d.get(k, []) if agora - t < self.janela]
                self._d[k] = v
                if len(v) >= self.maximo:
                    return int(self.janela - (agora - v[0])) // 60 + 1
        return 0

    def conta(self, *chaves):
        with self._lock:
            for k in chaves:
                self._d.setdefault(k, []).append(time.monotonic())

    def zera(self, *chaves):
        with self._lock:
            for k in chaves:
                self._d.pop(k, None)

    def limpa(self):
        with self._lock:
            self._d.clear()


LOGIN = Limite(5, 15 * 60)
TOTP = Limite(5, 15 * 60)
RECUPERAR = Limite(3, 60 * 60)
FORMULARIO = Limite(5, 60 * 60)
