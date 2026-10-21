"""Exportação de lançamentos para a Domínio — TXT de largura fixa, registros 01/02/03.

Implementa as REGRAS TÉCNICAS informadas pelo escritório (modelo com importação bem-
sucedida no Domínio). Não vale automaticamente para outros leiautes.

  01  54 caracteres   cabeçalho: tipo, código da empresa (7), CNPJ (14), data inicial,
                      data final (DD/MM/AAAA), controle (11, reproduz o modelo validado)
  02 150 caracteres   tipo, sequência (7), 'X', data (DD/MM/AAAA), usuário/origem (7),
                      complemento reservado (123, conforme modelo)
  03 664 caracteres   tipo, sequência (7), débito (7), crédito (7), valor em centavos
                      (15), 7 espaços, histórico (512), '0000000', 100 espaços

Ordem: 01, depois pares 02/03 (exatamente um 03 para cada 02). Sem registro 99.
UTF-8 com BOM, quebras CRLF, sem linhas vazias. Toda falha de validação BLOQUEIA o
arquivo (nunca gera um TXT que o Domínio recusaria ou importaria errado).
"""
from __future__ import annotations
import re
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


def _txt(v, n):
    s = re.sub(r'[\r\n\t]', ' ', str(v or ''))
    return s[:n].ljust(n)


def _centavos(valor):
    c = int((Decimal(str(valor)) * 100).to_integral_value())
    if c <= 0:
        raise ValueError(f'valor {valor} precisa ser positivo')
    return c


def gerar(codigo_empresa, cnpj, inicio, fim, lancamentos, contas_validas, *,
          controle_cabecalho='', usuario='GERENTE', complemento_02='', sequencia='pareada'):
    """
    lancamentos: [{'date': 'AAAA-MM-DD', 'debit', 'credit', 'value', 'history'}]
    contas_validas: conjunto de códigos reduzidos analíticos existentes na empresa
    sequencia: 'pareada' (02 e 03 do mesmo lançamento com o mesmo nº: 1,1,2,2…) ou
               'continua' (cada registro com o seu nº: 1,2,3,4…)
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
        erros.append('Informe o código da empresa na Domínio (até 7 dígitos)')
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
            linhas.append('02' + _num(s02, 7) + 'X' + _br(dt) + _txt(usuario, 7) + _txt(complemento_02, 123))
            linhas.append('03' + _num(s03, 7) + _num(ln['debit'], 7) + _num(ln['credit'], 7) + _num(c, 15)
                          + ' ' * 7 + _txt(ln.get('history', ''), 512) + '0000000' + ' ' * 100)
            total_deb += c; total_cred += c
        except (ValueError, KeyError) as e:
            erros.append(f'{onde}: {e}')
    # validações estruturais do arquivo inteiro
    for n, l in enumerate(linhas, 1):
        if len(l) != TAM[l[:2]]:
            erros.append(f'linha {n} (registro {l[:2]}) com {len(l)} caracteres; o leiaute exige {TAM[l[:2]]}')
    q02 = sum(1 for l in linhas if l[:2] == '02'); q03 = sum(1 for l in linhas if l[:2] == '03')
    if q02 != q03:
        erros.append(f'{q02} registros 02 para {q03} registros 03')
    if total_deb != total_cred:
        erros.append('total de débitos diferente do total de créditos')
    if erros:
        raise ValueError(f'{len(erros)} problema(s) — arquivo não gerado: ' + '; '.join(erros[:12]))
    corpo = '\r\n'.join(linhas) + '\r\n'
    return b'\xef\xbb\xbf' + corpo.encode('utf-8'), {
        'lancamentos': q02, 'linhas': len(linhas), 'total': str(Decimal(total_deb) / 100),
        'periodo': f'{_br(ini)} a {_br(fi)}'}
