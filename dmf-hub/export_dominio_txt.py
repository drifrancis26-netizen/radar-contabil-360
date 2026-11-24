"""Exportação de lançamentos para o sistema contábil — TXT de largura fixa, registros 01/02/03.

Implementa as REGRAS TÉCNICAS informadas pelo escritório (modelo com importação bem-
sucedida no sistema contábil). Não vale automaticamente para outros leiautes.

  01  54 caracteres   cabeçalho: tipo, código da empresa (7), CNPJ (14), data inicial,
                      data final (DD/MM/AAAA), controle (11, reproduz o modelo validado)
  02 150 caracteres   tipo, sequência (7), 'X', data (DD/MM/AAAA), usuário (30: "GERENTE" no
                      modelo validado; v3.0.1 pode ser o usuário de quem importa, para auditoria),
                      complemento reservado (100, em branco no modelo)
  03 664 caracteres   tipo, sequência (7), débito (7), crédito (7), valor em centavos
                      (15), 7 espaços, histórico (512), '0000000', 100 espaços

Ordem: 01, depois pares 02/03 (exatamente um 03 para cada 02). Sem registro 99.
Quebras CRLF, sem linhas vazias. Toda falha de validação BLOQUEIA o arquivo (nunca gera
um TXT que o Domínio recusaria ou importaria errado).

Conferido contra um arquivo importado com sucesso no sistema contábil (outra empresa, 1.761
lançamentos), que fixou o que as regras escritas deixavam "conforme modelo":
- controle do cabeçalho (pos. 44–54) = "N0500000117";
- numeração contínua: cada registro tem o seu número (02=1, 03=2, 02=3, 03=4…);
- registro 02: "GERENTE" e o restante em branco; 03: código de histórico em branco;
- arquivo SEM BOM, histórico em MAIÚSCULAS sem acento (o modelo era de "históricos
  limpos"). Aqui o histórico é reduzido a ASCII, então posição = caractere = byte.
"""
from __future__ import annotations
from texto_pt import plur
import re
import unicodedata
from datetime import date
from decimal import Decimal

TAM = {'01': 54, '02': 150, '03': 664}


def _d(iso):
    y, m, d = (int(x) for x in str(iso)[:10].split('-'))
    return date(y, m, d)


def _br(dt):
    return dt.strftime('%d/%m/%Y')


def _num(v, n):
    s = re.sub(r'\D', '', str(v or ''))
    if not s or len(s) > n:
        raise ValueError(f'valor numérico "{v}" não cabe em {n} dígitos')
    return s.zfill(n)


CONTROLE_PADRAO = 'N0500000117'
_TROCA = {'º': '.', '°': '.', 'ª': '.', '–': '-', '—': '-', '“': '"', '”': '"', '‘': "'", '’': "'"}


def limpar(v):
    """Maiúsculas, sem acento e só ASCII imprimível (como o modelo validado)."""
    s = ''.join(_TROCA.get(c, c) for c in str(v or ''))
    s = unicodedata.normalize('NFKD', s).encode('ascii', 'ignore').decode('ascii')
    s = re.sub(r'[^\x20-\x7e]', ' ', s).upper()
    return re.sub(r'\s+', ' ', s).strip()


def _txt(v, n):
    return limpar(v)[:n].ljust(n)


def _centavos(valor):
    c = int((Decimal(str(valor)) * 100).to_integral_value())
    if c <= 0:
        raise ValueError(f'valor {valor} precisa ser positivo')
    return c


def gerar(codigo_empresa, cnpj, inicio, fim, lancamentos, contas_validas, *,
          controle_cabecalho=CONTROLE_PADRAO, usuario='GERENTE', complemento_02='', sequencia='continua', bom=False):
    """
    lancamentos: [{'date': 'AAAA-MM-DD', 'debit', 'credit', 'value', 'history'}]
    contas_validas: conjunto de códigos reduzidos analíticos existentes na empresa
    sequencia: 'continua' (cada registro com o seu nº: 1,2,3,4… — modelo validado) ou
               'pareada' (02 e 03 do mesmo lançamento com o mesmo nº: 1,1,2,2…)
    Retorna (bytes_do_arquivo, resumo). Levanta ValueError com a lista de problemas.
    """
    erros = []
    ini, fi = _d(inicio), _d(fim)
    if fi < ini:
        erros.append('Período inválido: data final antes da inicial')
    cnpj_d = re.sub(r'\D', '', str(cnpj or ''))
    if len(cnpj_d) != 14:
        erros.append('CNPJ da empresa deve ter 14 dígitos')
    if not re.sub(r'\D', '', str(codigo_empresa or '')):
        erros.append('Informe o código da empresa no sistema contábil (até 7 dígitos)')
    if len(str(controle_cabecalho or '')) > 11:
        erros.append('Campo de controle do cabeçalho tem no máximo 11 caracteres')
    if not lancamentos:
        erros.append('Nenhum lançamento aprovado para exportar')
    if erros:
        raise ValueError('; '.join(erros))

    linhas = []
    try:
        linhas.append('01' + _num(codigo_empresa, 7) + cnpj_d + _br(ini) + _br(fi) + _txt(controle_cabecalho, 11))
    except ValueError as e:
        raise ValueError(f'Cabeçalho: {e}')
    total_deb = total_cred = 0
    seq = 0
    for i, ln in enumerate(lancamentos, 1):
        onde = f'lançamento {i} ({ln.get("date")})'
        try:
            dt = _d(ln['date'])
            if not ini <= dt <= fi:
                erros.append(f'{onde}: data fora do período {_br(ini)} a {_br(fi)}'); continue
            for lado in ('debit', 'credit'):
                if str(ln[lado]) not in contas_validas:
                    erros.append(f'{onde}: conta {ln[lado]} não existe como analítica no plano da empresa')
            if str(ln['debit']) == str(ln['credit']):
                erros.append(f'{onde}: débito e crédito na mesma conta {ln["debit"]}')
            c = _centavos(ln['value'])
            s02 = seq + 1
            s03 = s02 if sequencia == 'pareada' else s02 + 1
            seq = s02 if sequencia == 'pareada' else s03
            # usuário em 30 posições + 100 de complemento = as mesmas 130 de antes ("GERENTE" sai idêntico)
            linhas.append('02' + _num(s02, 7) + 'X' + _br(dt) + _txt(usuario, 30) + _txt(complemento_02, 100))
            linhas.append('03' + _num(s03, 7) + _num(ln['debit'], 7) + _num(ln['credit'], 7) + _num(c, 15)
                          + ' ' * 7 + _txt(ln.get('history', ''), 512) + '0000000' + ' ' * 100)
            total_deb += c; total_cred += c
        except (ValueError, KeyError) as e:
            erros.append(f'{onde}: {e}')
    # validações estruturais do arquivo inteiro
    if not erros:
        erros += conferir(linhas, sequencia)
    q02 = sum(1 for l in linhas if l[:2] == '02')
    if total_deb != total_cred:
        erros.append('total de débitos diferente do total de créditos')
    if erros:
        raise ValueError(f'{plur(len(erros), "problema", "problemas")} — arquivo não gerado: ' + '; '.join(erros[:12]))
    corpo = ('\r\n'.join(linhas) + '\r\n').encode('ascii')
    return (b'\xef\xbb\xbf' if bom else b'') + corpo, {
        'lancamentos': q02, 'linhas': len(linhas), 'total': str(Decimal(total_deb) / 100),
        'periodo': f'{_br(ini)} a {_br(fi)}'}


def conferir(linhas, sequencia='continua'):
    """Validações estruturais do arquivo inteiro (também usadas contra o modelo validado)."""
    erros = []
    if not linhas or linhas[0][:2] != '01':
        return ['o arquivo precisa começar pelo registro 01']
    if sum(1 for l in linhas if l[:2] == '01') != 1:
        erros.append('deve haver exatamente um registro 01')
    for n, l in enumerate(linhas, 1):
        t = l[:2]
        if t not in TAM:
            erros.append(f'linha {n}: tipo de registro "{t}" fora do leiaute'); continue
        if len(l) != TAM[t]:
            erros.append(f'linha {n} (registro {t}) com {len(l)} caracteres; o leiaute exige {TAM[t]}')
        if not l.isascii():
            erros.append(f'linha {n}: caractere fora do ASCII')
    corpo = linhas[1:]
    if len(corpo) % 2 or any(corpo[i][:2] != '02' or corpo[i + 1][:2] != '03' for i in range(0, len(corpo) - 1, 2)):
        erros.append('depois do 01 os registros devem vir em pares 02/03')
        return erros
    esperado = 0
    for i in range(0, len(corpo), 2):
        a, b = int(corpo[i][2:9]), int(corpo[i + 1][2:9])
        ok = (a, b) == ((esperado + 1, esperado + 2) if sequencia == 'continua' else (esperado + 1, esperado + 1))
        if not ok:
            erros.append(f'numeração fora de sequência no lançamento {i // 2 + 1}'); break
        esperado = b
    return erros
