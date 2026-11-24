"""v3.0.20: Razão do sistema contábil exportado em Excel (.xls ou .xlsx) → mesma estrutura de razao_dominio.ler (PDF).

Layout (Domínio › Relatórios › Razão › Excel): cabeçalho com "Empresa:", "C.N.P.J.:", "Período:"; linha de títulos
"Data | Número | Histórico | Cta.C.Part. | [Filial] | Débito | Crédito | Saldo-Exercício"; para cada conta,
"Conta: <código> <classificação> <nome>", "SALDO ANTERIOR <valor>", os lançamentos e "Total da conta: <débito> <crédito>".
As colunas são achadas pelo título (o sistema contábil usa células mescladas e a posição muda entre versões).

Regras conservadoras (iguais às do PDF):
- valores em Decimal, ao centavo; valor com mais de 2 casas é aviso (nada é arredondado em silêncio);
- prova linha a linha: saldo anterior + débitos − créditos = Saldo-Exercício impresso em cada linha;
- prova da conta: soma dos débitos e dos créditos = "Total da conta";
- qualquer linha com data e valor que não for entendida vira aviso, e com aviso nada é gravado.
"""
from __future__ import annotations

import io
import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

Z = Decimal(0)
_CENT = Decimal('0.01')
_DATA = re.compile(r'^\d{2}/\d{2}/\d{4}$')


def _norm(t) -> str:
    import unicodedata
    s = unicodedata.normalize('NFKD', str(t or '')).encode('ascii', 'ignore').decode().upper()
    return re.sub(r'[^A-Z]', '', s)


_TITULOS = {'DATA': 'data', 'NUMERO': 'numero', 'HISTORICO': 'historico', 'CTACPART': 'cpart', 'CONTRAPARTIDA': 'cpart',
            'FILIAL': 'filial', 'DEBITO': 'debito', 'CREDITO': 'credito', 'SALDOEXERCICIO': 'saldo_exercicio', 'SALDO': 'saldo'}


def grade(raw: bytes, nome: str = '') -> list[list]:
    """Grade de valores da primeira aba: .xls (leitor próprio) ou .xlsx (openpyxl)."""
    import planilha_xls
    if planilha_xls.eh_xls(raw):
        return planilha_xls.grade(raw)
    if raw[:2] == b'PK':
        from openpyxl import load_workbook
        wb = load_workbook(io.BytesIO(raw), read_only=True, data_only=True)
        try:
            ws = wb.worksheets[0]
            return [list(r) for r in ws.iter_rows(values_only=True)]
        finally:
            wb.close()
    raise ValueError('Arquivo não é planilha Excel (.xls ou .xlsx).')


def _dec(v, avisos, onde):
    if v is None or v == '':
        return None
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        d = Decimal(repr(float(v))) if isinstance(v, float) else Decimal(v)
    else:
        t = str(v).strip().replace('R$', '').replace(' ', '').replace(' ', '')
        if not t:
            return None
        neg = t.endswith('-') or (t.startswith('(') and t.endswith(')'))
        t = t.strip('()').rstrip('-')
        if ',' in t:
            t = t.replace('.', '').replace(',', '.')
        try:
            d = Decimal(t)
        except InvalidOperation:
            return None
        if neg:
            d = -d
    q = d.quantize(_CENT)
    if abs(d - q) > Decimal('0.000001'):
        avisos.append(f'{onde}: valor {d} com mais de 2 casas decimais; confira o relatório.')
    return q


def _data_br(v):
    if isinstance(v, datetime):
        v = v.date()
    if isinstance(v, date):
        return v.strftime('%d/%m/%Y')
    t = str(v or '').strip()
    return t if _DATA.match(t) else ''


_MOJIBAKE = re.compile('[\u00c2\u00c3][\u0080-\u00bf]')


def texto_limpo(t: str) -> str:
    """Acentuação quebrada do Excel do sistema contábil ("tÃ\u00adtulo" → "título"): só os pares UTF-8 lidos como Latin-1 são
    trocados; o resto do texto (inclusive acento certo) fica igual. O arquivo original continua guardado como veio."""
    if not t or not _MOJIBAKE.search(t):
        return t
    def um(m):
        try:
            return m.group().encode('latin-1').decode('utf-8')
        except UnicodeError:
            return m.group()
    return _MOJIBAKE.sub(um, t)


def _inteiro_txt(v):
    if v is None or v == '':
        return ''
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v).strip()


def ler_grade(linhas: list[list]) -> dict:
    meta = {'empresa': '', 'cnpj': '', 'inicio': '', 'fim': ''}
    contas, conta, ultimo, col = [], None, None, None
    avisos = []
    for n, r in enumerate(linhas, 1):
        cel = [(j, v) for j, v in enumerate(r or []) if v not in (None, '')]
        if not cel:
            continue
        txt = [_inteiro_txt(v) if isinstance(v, (int, float)) else str(v).strip() for _, v in cel]
        primeiro = txt[0]
        if primeiro.startswith('Empresa:'):
            resto = primeiro[8:].strip() or (txt[1] if len(txt) > 1 else '')
            meta['empresa'] = re.sub(r'\s*Folha:.*$', '', resto).strip(); continue
        if primeiro.startswith('C.N.P.J.') or _norm(primeiro) == 'CNPJ':
            mc = re.search(r'\d{2}\.?\d{3}\.?\d{3}/?\d{4}-?\d{2}', ' '.join(txt))
            meta['cnpj'] = re.sub(r'\D', '', mc.group()) if mc else ''; continue
        if _norm(primeiro).startswith('PERIODO'):
            m = re.search(r'(\d{2}/\d{2}/\d{4})\s*-\s*(\d{2}/\d{2}/\d{4})', ' '.join(txt))
            if m:
                meta['inicio'], meta['fim'] = m.groups()
            continue
        nomes = {_TITULOS.get(_norm(v)): j for j, v in cel if _TITULOS.get(_norm(v))}
        if {'data', 'debito', 'credito'} <= set(nomes):
            col = nomes; continue
        if col is None or primeiro.startswith('Sistema licenciado'):
            continue
        if primeiro == 'Conta:' or primeiro.startswith('Conta:'):
            resto = [t for t in ([primeiro[6:].strip()] if primeiro != 'Conta:' else []) + txt[1:] if t]
            partes = ' '.join(resto).split()
            if len(partes) >= 2 and partes[0].isdigit():
                codigo, classif = partes[0], partes[1]
                nome = texto_limpo(' '.join(resto)[len(codigo):].strip()[len(classif):].strip())
                if not conta or conta['codigo'] != codigo:
                    conta = {'codigo': codigo, 'classificacao': classif, 'nome': nome, 'saldo_anterior': Z,
                             'lancamentos': [], 'totais': None}
                    contas.append(conta); ultimo = None
            else:
                avisos.append(f'Linha {n}: conta não entendida ({" ".join(txt)[:80]}).')
            continue
        if conta is None:
            continue
        up = _norm(' '.join(txt))
        if up.startswith('SALDOANTERIOR'):
            vals = [_dec(v, avisos, f'Linha {n}') for j, v in cel if isinstance(v, (int, float)) and not isinstance(v, bool)]
            conta['saldo_anterior'] = vals[-1] if vals else Z; ultimo = None; continue
        if up.startswith('TOTAL'):
            conta['totais'] = [_dec(v, avisos, f'Linha {n}') for j, v in cel if isinstance(v, (int, float)) and not isinstance(v, bool)]
            ultimo = None; continue
        d = _data_br(r[col['data']] if col['data'] < len(r) else None)
        if d:
            g = lambda k: (r[col[k]] if k in col and col[k] < len(r) else None)
            e = {'data': d, 'numero': _inteiro_txt(g('numero')), 'historico': texto_limpo(re.sub(r'\s{2,}', ' ', str(g('historico') or '')).strip()),
                 'contrapartida': _inteiro_txt(g('cpart')), 'filial': _inteiro_txt(g('filial')),
                 'debito': _dec(g('debito'), avisos, f'Linha {n}') or Z, 'credito': _dec(g('credito'), avisos, f'Linha {n}') or Z,
                 'saldo': _dec(g('saldo'), avisos, f'Linha {n}') if 'saldo' in col else None,
                 'saldo_exercicio': _dec(g('saldo_exercicio'), avisos, f'Linha {n}') if 'saldo_exercicio' in col else None}
            # valor numérico fora das colunas conhecidas = linha mal entendida
            conhecidas = set(col.values())
            soltos = [j for j, v in cel if isinstance(v, (int, float)) and not isinstance(v, bool) and j not in conhecidas]
            if soltos:
                avisos.append(f"Linha {n} ({d} nº {e['numero']}): valor fora das colunas de Débito/Crédito/Saldo.")
            conta['lancamentos'].append(e); ultimo = e
        elif ultimo is not None and not any(isinstance(v, (int, float)) and not isinstance(v, bool) for _, v in cel):
            ultimo['historico'] = texto_limpo((ultimo['historico'] + ' ' + ' '.join(txt)).strip())   # histórico em mais de uma linha
        elif any(isinstance(v, (int, float)) and not isinstance(v, bool) for _, v in cel):
            avisos.append(f'Linha {n}: linha com valor não entendida ({" ".join(txt)[:80]}).')
    for c in contas:
        s = c['saldo_anterior']
        for e in c['lancamentos']:
            s += e['debito'] - e['credito']
            if e['saldo_exercicio'] is not None and e['saldo_exercicio'] != s:
                avisos.append(f"Conta {c['codigo']}, {e['data']} nº {e['numero']}: saldo lido {e['saldo_exercicio']} difere do calculado {s}.")
                s = e['saldo_exercicio']
            if (e['debito'] == Z) == (e['credito'] == Z):
                avisos.append(f"Conta {c['codigo']}, {e['data']} nº {e['numero']}: valor sem coluna de débito/crédito definida.")
        c['total_debito'] = sum((e['debito'] for e in c['lancamentos']), Z)
        c['total_credito'] = sum((e['credito'] for e in c['lancamentos']), Z)
        c['saldo_final'] = c['saldo_anterior'] + c['total_debito'] - c['total_credito']
        if not c['lancamentos']:
            avisos.append(f"Conta {c['codigo']} sem lançamentos no período.")
        tot = [v for v in (c['totais'] or []) if v is not None]
        if len(tot) >= 2 and (c['total_debito'], c['total_credito']) != (abs(tot[0]), abs(tot[1])):
            avisos.append(f"Conta {c['codigo']}: soma lida (D {c['total_debito']} · C {c['total_credito']}) diferente do "
                          f"Total da conta ({abs(tot[0])} · {abs(tot[1])}).")
        if c['lancamentos'] and not any(e['saldo_exercicio'] is not None for e in c['lancamentos']) and len(tot) < 2:
            avisos.append(f"Conta {c['codigo']}: sem Saldo-Exercício por linha nem Total da conta para conferir a leitura.")
    if col is None:
        avisos.append('Não achei a linha de títulos (Data, Débito, Crédito): o arquivo não parece um Razão do sistema contábil.')
    elif not contas:
        avisos.append('Nenhuma conta encontrada: o arquivo não parece um Razão do sistema contábil.')
    if not meta['inicio']:
        avisos.append('Período do relatório não encontrado no cabeçalho.')
    return {'metadata': meta, 'contas': contas, 'avisos': avisos, 'conferido': not avisos}


def ler(raw: bytes, nome: str = '') -> dict:
    return ler_grade(grade(raw, nome))
