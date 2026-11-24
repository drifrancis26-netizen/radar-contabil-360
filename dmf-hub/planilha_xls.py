"""v3.0.20: leitor mínimo de planilha Excel 97-2003 (.xls, BIFF8) só com a biblioteca padrão.

Feito para os relatórios que o sistema contábil exporta em Excel (Razão, por exemplo), sem acrescentar dependência
ao Saldovera. Lê a PRIMEIRA aba de planilha e devolve uma grade (lista de linhas, cada linha uma lista de
valores): texto (str), número (float), data (datetime.date, quando o formato da célula é de data) ou None.

Não interpreta nada contábil: quem chama confere o resultado (no Razão, o saldo linha a linha). Valores de
fórmula vêm do resultado gravado no arquivo. Arquivo protegido por senha, BIFF5 ou anterior → ValueError.

Formato: [MS-CFB] (arquivo composto) e [MS-XLS] (registros BIFF8).
"""
from __future__ import annotations

import struct
from datetime import datetime, timedelta

ASSINATURA = b'\xD0\xCF\x11\xE0\xA1\xB1\x1A\xE1'
_FIM = 0xFFFFFFFE
_LIVRE = 0xFFFFFFFF
_LIMITE_LINHAS = 1_000_000
_LIMITE_COLUNAS = 256


def eh_xls(raw: bytes) -> bool:
    return raw[:8] == ASSINATURA


# ------------------------------------------------------------------ arquivo composto (OLE2/CFB)

def _fluxo(raw: bytes, nome: str) -> bytes:
    if not eh_xls(raw) or len(raw) < 512:
        raise ValueError('Não é uma planilha Excel 97-2003 (.xls).')
    shift, mini_shift = struct.unpack_from('<HH', raw, 30)
    if shift not in (9, 12) or mini_shift != 6:
        raise ValueError('Planilha .xls com cabeçalho inválido.')
    tam = 1 << shift
    n_fat, dir_ini = struct.unpack_from('<II', raw, 44)
    corte, mini_fat_ini, n_mini_fat, difat_ini, n_difat = struct.unpack_from('<IIIII', raw, 56)

    def setor(i):
        ini = (i + 1) * tam
        if ini >= len(raw):
            raise ValueError('Planilha .xls corrompida (setor fora do arquivo).')
        return raw[ini:ini + tam]

    difat = list(struct.unpack_from('<109I', raw, 76))
    prox, vistos = difat_ini, 0
    while prox not in (_FIM, _LIVRE) and vistos < n_difat:
        s = setor(prox)
        vals = struct.unpack(f'<{tam // 4}I', s)
        difat.extend(vals[:-1]); prox = vals[-1]; vistos += 1
    fat = []
    for i in difat[:n_fat]:
        if i in (_FIM, _LIVRE):
            continue
        fat.extend(struct.unpack(f'<{tam // 4}I', setor(i)))

    def cadeia(ini, por_setor, limite=None):
        out, i, passos = [], ini, 0
        while i not in (_FIM, _LIVRE):
            if i >= len(fat) or passos > len(fat):
                raise ValueError('Planilha .xls corrompida (cadeia de setores).')
            out.append(por_setor(i)); i = fat[i]; passos += 1
        dados = b''.join(out)
        return dados[:limite] if limite is not None else dados

    diretorio = cadeia(dir_ini, setor)
    entradas = []
    for off in range(0, len(diretorio) - 127, 128):
        n = struct.unpack_from('<H', diretorio, off + 64)[0]
        nome_e = diretorio[off:off + max(0, n - 2)].decode('utf-16-le', 'replace')
        tipo = diretorio[off + 66]
        ini = struct.unpack_from('<I', diretorio, off + 116)[0]
        tamanho = struct.unpack_from('<Q', diretorio, off + 120)[0] if shift == 12 else struct.unpack_from('<I', diretorio, off + 120)[0]
        entradas.append((nome_e, tipo, ini, tamanho))
    if not entradas:
        raise ValueError('Planilha .xls sem diretório.')
    raiz = entradas[0]
    alvo = next((e for e in entradas if e[0] == nome and e[1] == 2), None)
    if alvo is None:
        raise ValueError('Planilha .xls sem a parte "Workbook" (arquivo de outro programa ou protegido).')
    _, _, ini, tamanho = alvo
    if tamanho >= corte:
        return cadeia(ini, setor, tamanho)
    # fluxo pequeno: fica no "mini stream", dentro do fluxo da raiz
    mini = cadeia(raiz[2], setor, raiz[3])
    mini_fat = list(struct.unpack(f'<{(n_mini_fat * tam) // 4}I', cadeia(mini_fat_ini, setor)[:n_mini_fat * tam])) if n_mini_fat else []
    out, i, passos = [], ini, 0
    while i not in (_FIM, _LIVRE):
        if i >= len(mini_fat) or passos > len(mini_fat):
            raise ValueError('Planilha .xls corrompida (mini cadeia).')
        out.append(mini[i * 64:(i + 1) * 64]); i = mini_fat[i]; passos += 1
    return b''.join(out)[:tamanho]


# ------------------------------------------------------------------ registros BIFF8

def _registros(wb: bytes, ini=0):
    i = ini
    while i + 4 <= len(wb):
        rid, n = struct.unpack_from('<HH', wb, i)
        yield i, rid, wb[i + 4:i + 4 + n]
        i += 4 + n


class _Leitor:
    """Lê texto unicode do BIFF8 que pode continuar em registros CONTINUE (cada pedaço novo de caracteres
    começa com um byte de opções que diz se vem comprimido ou em UTF-16)."""

    def __init__(self, pedacos):
        self.p, self.k, self.i = pedacos, 0, 0

    def _resto(self):
        return len(self.p[self.k]) - self.i

    def _proximo(self):
        self.k += 1; self.i = 0
        if self.k >= len(self.p):
            raise ValueError('Planilha .xls corrompida (texto incompleto).')

    def bytes_(self, n):
        out = b''
        while n:
            if self._resto() == 0:
                self._proximo()
            t = min(n, self._resto())
            out += self.p[self.k][self.i:self.i + t]; self.i += t; n -= t
        return out

    def u16(self):
        return struct.unpack('<H', self.bytes_(2))[0]

    def u32(self):
        return struct.unpack('<I', self.bytes_(4))[0]

    def texto(self):
        n = self.u16()
        op = self.bytes_(1)[0]
        runs = self.u16() if op & 0x08 else 0
        ext = self.u32() if op & 0x04 else 0
        largo = op & 0x01
        partes = []
        while n:
            if self._resto() == 0:
                self._proximo()
                largo = self.bytes_(1)[0] & 0x01      # novo pedaço: novo byte de opções
            cabe = self._resto() // (2 if largo else 1)
            t = min(n, cabe)
            if t == 0:
                self._proximo(); largo = self.bytes_(1)[0] & 0x01; continue
            b = self.bytes_(t * (2 if largo else 1))
            partes.append(b.decode('utf-16-le' if largo else 'latin-1')); n -= t
        self.bytes_(4 * runs + ext)
        return ''.join(partes)


def _texto_simples(d: bytes, off: int):
    """Texto BIFF8 dentro de um registro só (LABEL, FORMAT, STRING, BOUNDSHEET usa 1 byte de tamanho)."""
    n = struct.unpack_from('<H', d, off)[0]; op = d[off + 2]; p = off + 3
    if op & 0x08: p += 2
    if op & 0x04: p += 4
    return d[p:p + n * 2].decode('utf-16-le') if op & 0x01 else d[p:p + n].decode('latin-1')


def _rk(v: int) -> float:
    if v & 0x02:
        x = float(struct.unpack('<i', struct.pack('<I', v & 0xFFFFFFFC))[0] >> 2)
    else:
        x = struct.unpack('<d', struct.pack('<Q', (v & 0xFFFFFFFC) << 32))[0]
    return x / 100 if v & 0x01 else x


_DATAS_EMBUTIDAS = set(range(14, 23)) | set(range(27, 37)) | set(range(45, 48)) | set(range(50, 59))


def _formato_de_data(fmt: str) -> bool:
    s, dentro, esc = '', False, False
    for ch in fmt:
        if esc: esc = False; continue
        if ch == '\\': esc = True; continue
        if ch == '"': dentro = not dentro; continue
        if not dentro: s += ch
    import re
    s = re.sub(r'\[[^\]]*\]', '', s).lower()
    return any(c in s for c in 'dmy') and not set(s) <= set('0#,.%e+- ;()')


def _data(serial: float, base_1904: bool):
    if serial < 0 or serial > 2958465:
        return serial
    base = datetime(1904, 1, 1) if base_1904 else datetime(1899, 12, 30)
    d = base + timedelta(days=serial)
    return d.date() if d.hour == d.minute == d.second == 0 else d


def grade(raw: bytes) -> list[list]:
    try:
        wb = _fluxo(raw, 'Workbook')
    except ValueError as e:
        if 'Workbook' not in str(e):
            raise
        wb = _fluxo(raw, 'Book')                              # Excel 5/95 grava "Book" (recusado adiante)
    sst, formatos, xf_fmt, abas = [], {}, [], []
    base_1904 = False
    regs = list(_registros(wb))
    if not regs or regs[0][1] != 0x0809:
        raise ValueError('Planilha .xls sem início de pasta (BOF).')
    versao = struct.unpack_from('<H', regs[0][2], 0)[0]
    if versao != 0x0600:
        raise ValueError('Planilha Excel muito antiga (anterior ao Excel 97). Salve como .xlsx e envie de novo.')
    j = 0
    while j < len(regs):
        off, rid, d = regs[j]
        if rid == 0x002F:
            raise ValueError('Planilha protegida por senha. Salve sem senha e envie de novo.')
        if rid == 0x0022 and len(d) >= 2:                     # DATEMODE
            base_1904 = bool(struct.unpack_from('<H', d)[0])
        elif rid == 0x041E:                                   # FORMAT
            formatos[struct.unpack_from('<H', d)[0]] = _texto_simples(d, 2)
        elif rid == 0x00E0:                                   # XF
            xf_fmt.append(struct.unpack_from('<H', d, 2)[0])
        elif rid == 0x0085:                                   # BOUNDSHEET
            ini, vis, tipo = struct.unpack_from('<IBB', d)
            abas.append((ini, tipo))
        elif rid == 0x00FC:                                   # SST (+ CONTINUE)
            pedacos = [d[8:]]
            total = struct.unpack_from('<I', d, 4)[0]
            while j + 1 < len(regs) and regs[j + 1][1] == 0x003C:
                j += 1; pedacos.append(regs[j][2])
            lt = _Leitor(pedacos)
            for _ in range(total):
                sst.append(lt.texto())
        elif rid == 0x000A:                                   # EOF da pasta
            break
        j += 1
    planilhas = [ini for ini, tipo in abas if tipo == 0]
    if not planilhas:
        raise ValueError('Planilha .xls sem aba de dados.')
    datas_xf = {i for i, f in enumerate(xf_fmt) if f in _DATAS_EMBUTIDAS or (f in formatos and _formato_de_data(formatos[f]))}

    celulas, max_l, max_c = {}, -1, -1

    def poe(l, c, v, xf=None):
        nonlocal max_l, max_c
        if l >= _LIMITE_LINHAS or c >= _LIMITE_COLUNAS:
            return
        if isinstance(v, float) and xf in datas_xf:
            v = _data(v, base_1904)
        celulas[(l, c)] = v; max_l = max(max_l, l); max_c = max(max_c, c)

    formula_pendente = None
    for off, rid, d in _registros(wb, planilhas[0]):
        if rid == 0x000A:                                     # EOF da aba
            break
        if rid == 0x00FD and len(d) >= 10:                    # LABELSST
            l, c, xf, k = struct.unpack_from('<HHHI', d)
            poe(l, c, sst[k] if k < len(sst) else '')
        elif rid == 0x0203 and len(d) >= 14:                  # NUMBER
            l, c, xf = struct.unpack_from('<HHH', d); poe(l, c, struct.unpack_from('<d', d, 6)[0], xf)
        elif rid == 0x027E and len(d) >= 10:                  # RK
            l, c, xf, v = struct.unpack_from('<HHHI', d); poe(l, c, _rk(v), xf)
        elif rid == 0x00BD and len(d) >= 6:                   # MULRK
            l, c0 = struct.unpack_from('<HH', d)
            n = (len(d) - 6) // 6
            for t in range(n):
                xf, v = struct.unpack_from('<HI', d, 4 + 6 * t); poe(l, c0 + t, _rk(v), xf)
        elif rid in (0x0204, 0x00D6) and len(d) >= 8:         # LABEL, RSTRING
            l, c, xf = struct.unpack_from('<HHH', d); poe(l, c, _texto_simples(d, 6))
        elif rid == 0x0205 and len(d) >= 8:                   # BOOLERR
            l, c, xf, v, err = struct.unpack_from('<HHHBB', d)
            poe(l, c, None if err else bool(v))
        elif rid == 0x0006 and len(d) >= 20:                  # FORMULA (valor guardado)
            l, c, xf = struct.unpack_from('<HHH', d)
            res = d[6:14]
            if res[6:8] == b'\xFF\xFF':
                if res[0] == 0:
                    formula_pendente = (l, c)                 # o texto vem no STRING seguinte
                elif res[0] == 1:
                    poe(l, c, bool(res[2]))
                else:
                    poe(l, c, None)
            else:
                poe(l, c, struct.unpack('<d', res)[0], xf)
        elif rid == 0x0207 and formula_pendente:              # STRING (resultado de fórmula)
            poe(*formula_pendente, _texto_simples(d, 0)); formula_pendente = None
    linhas = [[None] * (max_c + 1) for _ in range(max_l + 1)]
    for (l, c), v in celulas.items():
        linhas[l][c] = v
    return linhas
