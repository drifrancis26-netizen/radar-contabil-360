"""v3.0.180 — decodificação de arquivos de texto exportados por sistemas brasileiros.

UTF-8 → Windows-1252 → DOS (cp850, usado por exportações antigas do sistema contábil: "É" sai como o byte 0x90, que não existe no
Windows-1252) → Latin-1. Antes, o byte 0x90 recusava o arquivo inteiro ("charmap codec can't decode byte 0x90")."""


def decodificar(raw: bytes) -> str:
    try:
        return raw.decode('utf-8-sig')
    except UnicodeDecodeError:
        pass
    try:
        return raw.decode('cp1252')
    except UnicodeDecodeError:
        pass
    try:
        return raw.decode('cp850')
    except UnicodeDecodeError:
        return raw.decode('latin-1')
