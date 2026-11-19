"""v3.0.92 — Extrato em PDF da Conta Digital XP (Banco XP S.A.).

Layout (do mais recente para o mais antigo):
    PIRITA AGRONEGOCIOS LTDA Banco XP S.A | Agência: 0001 | Conta: 19587167
    Documento: 668129.790.001-00 De: 01/10/2026 Até: 31/10/2026
    Data Descrição Valor Saldo
    31/10/26 às 11:07:41 Pix enviado para Posto Santa Helena Lem Ltda -R$ 17.483,45 R$ 15.584,20
    Pix enviado para Rede Jg Gonzagao Comercio de Combustiveis e      ← nome longo: começa ACIMA da linha da data
    27/10/26 às 10:47:38 -R$ 4.656,84 R$ 42.995,87                     ← linha da data sem descrição
    Lubrificantes Ltda                                                 ← e termina ABAIXO
O sinal vem grudado no R$ ("-R$ 17.483,45"). Prova: saldo linha a linha (saldo da linha = saldo da anterior + valor);
qualquer linha que não feche bloqueia a leitura. O rodapé do banco não entra em descrição nenhuma.
"""
from __future__ import annotations

import hashlib
import io
import re
from collections import Counter
from decimal import Decimal

MOV = re.compile(r'^(\d{2})/(\d{2})/(\d{2}) às (\d{2}:\d{2}:\d{2})\s*(.*?)\s*(-?)R\$ ([\d.]+,\d{2}) (-?)R\$ ([\d.]+,\d{2})$')
FIM = ('Extrato simples para conferência', 'Importante:', 'Banco XP S.A Atendimento')


class LeituraBloqueada(ValueError):
    pass


def _d(s):
    return Decimal(s.replace('.', '').replace(',', '.'))


def _br(v):
    return f'{v:.2f}'.replace('.', ',')


def eh_xp(texto: str) -> bool:
    return 'Conta Digital XP' in texto and 'Banco XP S.A' in texto and bool(re.search(r'Agência:\s*\d+\s*\|\s*Conta:\s*\d+', texto))


def _linhas(raw):
    import pdfplumber
    out = []
    with pdfplumber.open(io.BytesIO(raw)) as pdf:
        for pi, pg in enumerate(pdf.pages, 1):
            dentro = False
            for l in (pg.extract_text() or '').splitlines():
                l = l.strip()
                if l.startswith('Data Descrição Valor Saldo'):
                    dentro = True
                    continue
                if any(l.startswith(f) for f in FIM):
                    dentro = False
                if dentro and l:
                    out.append((pi, l))
    return out


def ler(raw: bytes):
    import pdfplumber
    with pdfplumber.open(io.BytesIO(raw)) as pdf:
        ini = pdf.pages[0].extract_text() or '' if pdf.pages else ''
    if not eh_xp(ini):
        return None
    cab = re.search(r'^(.*?)\s+Banco XP S\.A\s*\|\s*Agência:\s*(\d+)\s*\|\s*Conta:\s*(\d+)', ini, re.M)
    per = re.search(r'De:\s*(\d{2})/(\d{2})/(\d{4})\s*Até:\s*(\d{2})/(\d{2})/(\d{4})', ini)
    doc = re.search(r'Documento:\s*([\d./-]+)', ini)
    if not cab or not per:
        raise LeituraBloqueada('Banco XP: titular, conta ou período não encontrados no cabeçalho')
    nome, agencia, conta = cab.group(1).strip(), cab.group(2), cab.group(3)
    inicio, fim = f'{per.group(3)}-{per.group(2)}-{per.group(1)}', f'{per.group(6)}-{per.group(5)}-{per.group(4)}'
    linhas = _linhas(raw)
    movs, pend, recusadas = [], [], []
    for i, (pi, l) in enumerate(linhas):
        m = MOV.match(l)
        if not m:
            pend.append((i, pi, l))
            continue
        dd, mm, aa, hora, desc, s1, v, s2, sd = m.groups()
        mv = {'i': i, 'pagina': pi, 'data': f'20{aa}-{mm}-{dd}', 'hora': hora, 'desc': desc,
              'valor': -_d(v) if s1 else _d(v), 'saldo': -_d(sd) if s2 else _d(sd)}
        if not desc:
            # nome longo: a parte de cima é a linha logo antes; a de baixo, a linha logo depois
            if pend and pend[-1][0] == i - 1:
                mv['desc'] = pend.pop()[2]
            mv['_completa'] = True
        movs.append(mv)
    # linhas soltas logo abaixo de um movimento sem descrição própria completam esse nome
    por_i = {m['i']: m for m in movs}
    for i, pi, l in pend:
        alvo = por_i.get(i - 1)
        if alvo and alvo.pop('_completa', None):
            alvo['desc'] = (alvo['desc'] + ' ' + l).strip()
        else:
            recusadas.append((pi, l))
    for m in movs:
        m.pop('_completa', None)
    if not movs:
        raise LeituraBloqueada('Banco XP: nenhum movimento no extrato')
    # o arquivo vem do mais recente para o mais antigo: prova linha a linha na ordem do arquivo
    falhas = [f'{movs[k]["data"]} {movs[k]["desc"][:40]}' for k in range(len(movs) - 1)
              if movs[k + 1]['saldo'] + movs[k]['valor'] != movs[k]['saldo']]
    if falhas:
        raise LeituraBloqueada(f'Banco XP: o saldo impresso não fecha em {len(falhas)} linha(s) ({falhas[0]}); leitura bloqueada')
    if recusadas and len(movs) < 2:
        raise LeituraBloqueada(f'Banco XP: {len(recusadas)} linha(s) fora do layout e saldo insuficiente para conferir; leitura bloqueada. Exemplo: página {recusadas[0][0]}, "{recusadas[0][1][:80]}"')
    final = re.search(r'Saldo disponível no final do período filtrado:\s*(-?)R\$\s*([\d.]+,\d{2})', ini)
    if final and (-_d(final.group(2)) if final.group(1) else _d(final.group(2))) != movs[0]['saldo']:
        raise LeituraBloqueada('Banco XP: o saldo final do cabeçalho não confere com o saldo do último movimento')
    movs.reverse()                                      # ordem de data
    saldo_ini = movs[0]['saldo'] - movs[0]['valor']
    seen, rows = Counter(), []
    for n, m in enumerate(movs, 1):
        fp = hashlib.sha256(f'{conta}|{m["data"]}|{m["hora"]}|{m["desc"]}|{m["valor"]}'.encode()).hexdigest()
        seen[fp] += 1
        rows.append({'data': m['data'], 'descricao': m['desc'], 'valor': _br(m['valor']), 'linha': n, 'referencia': f'{fp}:{seen[fp]}',
                     'natureza': 'C' if m['valor'] > 0 else 'D', 'conta_bancaria': conta, 'estorno': 'NAO', 'pagina': m['pagina'],
                     'saldo': _br(m['saldo'])})
    dias = {}
    for r in rows:
        dias[r['data']] = r['saldo']
    return {'kind': 'bank', 'rows': rows, 'metadata': {
        'bank': 'Banco XP', 'compe': '348', 'branch': agencia, 'account': conta, 'company_detected': nome,
        'documento_titular': doc.group(1) if doc else '', 'cnpj': '', 'start': inicio, 'end': fim,
        'competences': sorted({r['data'][:7] for r in rows}), 'count': len(rows),
        'daily_balances': [{'data': d, 'valor': v} for d, v in sorted(dias.items())],
        'saldo_anterior': {'data': inicio, 'valor': _br(saldo_ini)}, 'saldo_final': {'data': rows[-1]['data'], 'valor': rows[-1]['saldo']},
        'netMovement': _br(sum((m['valor'] for m in movs), Decimal(0))), 'reversals': 0, 'adapter': 'banco_xp_extrato_v1',
        'warnings': ([f'ATENÇÃO: {len(recusadas)} linha(s) não entendida(s) ficaram fora (página {recusadas[0][0]}: "{recusadas[0][1][:60]}"). O saldo fecha linha a linha, então nenhum lançamento ficou de fora: confira a prévia e siga se estiver certo.'] if recusadas else []) + [f'Saldo conferido linha a linha: {len(rows)} lançamentos fecham com o saldo impresso pelo banco.',
                     'O banco imprime do mais recente para o mais antigo; os movimentos foram postos em ordem de data.']}}
