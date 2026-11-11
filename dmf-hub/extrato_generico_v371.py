"""v3.0.71: leitor GENÉRICO de extrato bancário em PDF — a última tentativa antes de "layout não suportado".

Não conhece o banco: procura linhas com valores no fim (valor e, quando houver, saldo), carrega a data da linha (ou a
última data vista), e reconhece as linhas de saldo ("SALDO ANTERIOR", "SALDO DO DIA", "S A L D O"...).
Só devolve o extrato se o SALDO PROVAR a leitura:
  - parte de um saldo anterior impresso;
  - cada saldo impresso (na própria linha do lançamento ou em linha de saldo) tem de ser igual ao saldo calculado;
  - o sinal sem marca (D/C, "-") é deduzido pelo saldo da própria linha — e conferido pelo valor impresso;
  - não pode sobrar lançamento depois do último saldo conferido;
  - precisa de pelo menos 2 saldos conferidos, agência/conta no cabeçalho e período.
Qualquer dúvida = None (o chamador mantém o erro original). Um lançamento perdido ou lido errado quebra a conta do
saldo seguinte, então leitura errada não passa; o que passa vem marcado como "leitor genérico" para revisão.
"""
from __future__ import annotations

import re
from datetime import date
from decimal import Decimal

Z = Decimal('0')
_DT = re.compile(r'^(\d{2})/(\d{2})(?:/(\d{4}|\d{2}))?(?=\s|$)')
_MOEDA = r'(?:-\s?)?\d{1,3}(?:\.\d{3})*,\d{2}-?(?:\s?[DC]\b)?'
_CAUDA = re.compile(rf'^(.*?)((?:(?:^|\s){_MOEDA}){{1,3}})\s*$')
_UMA = re.compile(r'(-\s?)?(\d{1,3}(?:\.\d{3})*,\d{2})(-)?(?:\s?([DC])\b)?')
_SALDO_INI = re.compile(r'SALDO\s+(ANTERIOR|INICIAL)|SDO\.?\s+ANT', re.I)
_SALDO_CP = re.compile(r'SALDO\s+(ANTERIOR|INICIAL|DO\s+DIA|DIA\b|FINAL|TOTAL\s+DISPON[IÍ]VEL\s+DIA|EM\s+C/?C|ATUAL)|SDO\.?\s+ANT|S\s?A\s?L\s?D\s?O\s*$|^SALDO$', re.I)
_SALDO_QUALQUER = re.compile(r'\bSALDO\b|S A L D O|\bSDO\b', re.I)
BANCOS = (('ITAÚ', '341', r'ITA[UÚ]'), ('BRADESCO', '237', r'BRADESCO'), ('SANTANDER', '033', r'SANTANDER'), ('BANCO DO BRASIL', '001', r'BANCO DO BRASIL|\bBB\b'),
          ('CAIXA', '104', r'CAIXA ECON|SAC CAIXA|\bCEF\b'), ('SICOOB', '756', r'SICOOB'), ('SICREDI', '748', r'SICREDI'), ('SAFRA', '422', r'\bSAFRA\b'),
          ('BANCO DO NORDESTE', '004', r'BANCO DO NORDESTE|\bBNB\b'), ('INTER', '077', r'BANCO INTER\b'), ('BANRISUL', '041', r'BANRISUL'),
          ('BTG PACTUAL', '208', r'BTG'), ('C6 BANK', '336', r'C6 BANK'), ('NUBANK', '260', r'NU PAGAMENTOS|NUBANK'), ('STONE', '197', r'STONE'),
          ('MERCADO PAGO', '323', r'MERCADO PAGO'), ('PAGBANK', '290', r'PAGSEGURO|PAGBANK'), ('CORA', '403', r'\bCORA\b'), ('DAYCOVAL', '707', r'DAYCOVAL'),
          ('UNICRED', '136', r'UNICRED'), ('CRESOL', '133', r'CRESOL'), ('BANESE', '047', r'BANESE'), ('BRB', '070', r'\bBRB\b'), ('BANPARÁ', '037', r'BANPAR[AÁ]'))


def _moedas(trecho):
    out = []
    for neg, num, negf, dc in _UMA.findall(trecho):
        v = Decimal(num.replace('.', '').replace(',', '.'))
        sinal = -1 if (neg or negf or dc == 'D') else 1 if dc == 'C' else 0      # 0 = sem marca
        out.append((v, sinal))
    return out


def _br(v):
    s = f'{abs(v):,.2f}'.replace(',', 'X').replace('.', ',').replace('X', '.')
    return ('-' if v < 0 else '') + s


def banco_do_texto(t):
    for nome, compe, rx in BANCOS:
        if re.search(rx, t, re.I):
            return nome, compe
    return '', ''


def _cabecalho(t):
    ag = re.search(r'Ag(?:[êe]ncia|\.)?\s*[:|]?\s*(\d{3,5}(?:-[\dXx])?)\b', t, re.I)
    ct = (re.search(r'(?:Conta(?:\s+corrente)?|C/?C)\s*[:|]?\s*((?:\d[\d.]*\s*\|\s*)*\d[\d.]{2,}-?[\dXx]?)', t, re.I))
    conta = re.split(r'\s*\|\s*', ct.group(1))[-1] if ct else ''
    cnpj = re.search(r'\d{2}\.\d{3}\.\d{3}/\d{4}-\d{2}', t)
    return (ag.group(1) if ag else ''), conta, (cnpj.group(0) if cnpj else '')


def _ano_de(pages):
    anos = re.findall(r'\b\d{2}/\d{2}/(\d{4})\b', '\n'.join(pages[:2]))
    return int(max(set(anos), key=anos.count)) if anos else None


MOTIVOS = ['data sem ano e sem período no cabeçalho', 'data inválida', 'linha com 3+ valores', 'nenhum lançamento', 'lançamento antes do saldo anterior', 'sem saldo anterior e 1º lançamento sem saldo/sinal', 'segundo saldo anterior no meio', 'saldo impresso {i[v]} ≠ calculado', 'saldo da linha não fecha', 'valor sem sinal e sem saldo na linha', 'sobrou lançamento sem saldo depois / poucos saldos conferidos', 'poucos saldos conferidos', 'conta não encontrada no cabeçalho']


class Nao(Exception):
    pass


def ler(pages: list[str]):
    """Resultado no formato dos extratos, ou None se a prova de saldo não fechar por completo."""
    try:
        ler.motivo = ''
        return _ler(pages)
    except Nao as e:
        k = e.args[0]
        ler.motivo = MOTIVOS[k] if k < len(MOTIVOS) else 'prova de saldo não fechou'
        ler.detalhe = getattr(e, 'detalhe', '')
        return None
    except Exception as e:
        ler.motivo = f'erro interno: {e!r}'
        return None


def _ler(pages):
    ano_padrao = _ano_de(pages)
    itens, data, texto_antes = [], None, []
    tem_negativo = False
    for pi, pg in enumerate(pages, 1):
        for ln in pg.splitlines():
            ln = ln.strip()
            if not ln:
                continue
            md = _DT.match(ln)
            resto = ln
            if md:
                d, m, a = md.groups()
                a = int(a) if a else ano_padrao
                if a is None:
                    raise Nao(0)
                a = a + 2000 if a < 100 else a
                try:
                    data = date(a, int(m), int(d)).isoformat()
                except ValueError:
                    raise Nao(1)
                resto = ln[md.end():].strip()
                m2 = _DT.match(resto)                       # "data balancete  data movimento"
                if m2 and m2.group(3):
                    resto = resto[m2.end():].strip()
            mc = _CAUDA.match(resto)
            if not mc or data is None:
                if data is not None and not _UMA.search(ln):
                    texto_antes.append(ln)
                continue
            desc, cauda = mc.group(1).strip(), mc.group(2)
            ms = _moedas(cauda)
            if any(s < 0 for _, s in ms):
                tem_negativo = True
            if _SALDO_QUALQUER.search(desc):
                if _SALDO_CP.search(desc):
                    v, s = ms[-1]
                    itens.append({'t': 'saldo', 'ini': bool(_SALDO_INI.search(desc)), 'v': -v if s < 0 else v, 'data': data, 'pg': pi})
                texto_antes = []
                continue                                     # outros "saldos" (investimento, limite) não são lançamento
            if len(ms) > 2:
                raise Nao(2)
            itens.append({'t': 'mov', 'desc': desc, 'antes': texto_antes, 'depois': [], 'valor': ms[0], 'saldo': ms[1] if len(ms) == 2 else None,
                          'data': data, 'pg': pi, 'dated': bool(md)})
            texto_antes = []
    movs = [i for i in itens if i['t'] == 'mov']
    if len(movs) < 1:
        raise Nao(3)
    # ordem decrescente (Itaú): inverte
    ds = [i['data'] for i in movs]
    if ds[0] > ds[-1] and sum(a >= b for a, b in zip(ds, ds[1:])) >= len(ds) - 1:
        itens.reverse()
    # saldo de abertura
    ini = next((k for k, i in enumerate(itens) if i['t'] == 'saldo' and i['ini']), None)
    derivado = False
    if ini is not None:
        if any(i['t'] == 'mov' for i in itens[:ini]):
            raise Nao(4)
        saldo = itens[ini]['v']
        itens = itens[ini + 1:]
    else:
        p = next((i for i in itens if i['t'] == 'mov'), None)
        if not p or p['saldo'] is None or p['valor'][1] == 0 or itens[0] is not p:
            raise Nao(5)
        sv, ss = p['saldo']
        saldo = (-sv if ss < 0 else sv) - p['valor'][0] * p['valor'][1]
        derivado = True
    abertura = saldo
    rows, conferidos, proprios, pend = [], 0, 0, 0
    for i in itens:
        if i['t'] == 'saldo':
            if i['ini']:
                raise Nao(6)
            if i['v'] != saldo:
                raise Nao(7)
            conferidos += 1
            pend = 0
            continue
        v, s = i['valor']
        if i['saldo'] is not None:
            sv, ss = i['saldo']
            alvo = -sv if ss < 0 else sv
            cands = [s] if s else [1, -1]
            ok = [c for c in cands if saldo + c * v == alvo]
            if not ok and not s and v == 0:
                ok = [1]
            if len(ok) != 1 and not (v == 0 and alvo == saldo):
                raise Nao(8)
            s = ok[0] if ok else 1
            saldo = alvo
            conferidos += 1
            proprios += 1
            pend = 0
        else:
            if not s:
                if not tem_negativo:
                    raise Nao(9)                              # sem marca de sinal e sem saldo na linha: não dá para provar
                s = 1
            saldo += s * v
            pend += 1
        valor = s * v
        desc = i['desc']
        if len(re.sub(r'[^A-Za-zÀ-ÿ]', '', desc)) < 3 and i['antes']:
            desc = ' '.join(i['antes'] + ([desc] if desc else []))
        rows.append({'data': i['data'], 'descricao': re.sub(r'\s+', ' ', desc).strip() or '(sem histórico)', 'valor': _br(valor),
                     'natureza': 'C' if valor > 0 else 'D', 'documento': '', 'pagina': i['pg'],
                     'estorno': 'SIM' if re.search(r'\bESTORNO\b|\bEST\b', desc.upper()) else 'NAO'})
    if pend or conferidos < 2 or not rows:
        raise Nao(10)
    if derivado:
        conferidos -= 1
        if conferidos < 2:
            raise Nao(11)
    cab = '\n'.join(pages[:1])
    ag, conta, cnpj = _cabecalho(cab)
    banco, compe = banco_do_texto('\n'.join(pages[:2]) + '\n' + pages[-1])
    if not conta:
        raise Nao(12)
    datas = [r['data'] for r in rows]
    for k, r in enumerate(rows, 1):
        r.update(banco=banco or 'BANCO', conta_bancaria=conta, linha_extrato=k, referencia=f'{banco}|{r["data"]}|{k}|{r["valor"]}')
    meta = {'bank': banco or 'BANCO NÃO IDENTIFICADO', 'compe': compe, 'branch': ag, 'account': conta, 'company_detected': '', 'cnpj': cnpj,
            'start': min(datas), 'end': max(datas), 'competences': sorted({d[:7] for d in datas}), 'count': len(rows),
            'saldo_inicial': {'data': min(datas), 'valor': _br(abertura)}, 'saldo_anterior': {'data': min(datas), 'valor': _br(abertura)},
            'saldo_final': {'data': max(datas), 'valor': _br(saldo)}, 'netMovement': _br(saldo - abertura),
            'reversals': sum(r['estorno'] == 'SIM' for r in rows), 'adapter': 'generico_saldo_conferido_v1', 'leitor_generico': True,
            'requires_review': True,
            'warnings': [f'Layout sem leitor próprio: lido pelo leitor genérico e ACEITO PELA PROVA DE SALDO — saldo anterior {_br(abertura)} + '
                         f'{len(rows)} lançamentos = {conferidos} saldos impressos conferidos (o último, {_br(saldo)}). '
                         'Confira o período e passe os olhos nos históricos antes de conciliar.']
                        + (['O saldo anterior não está impresso numa linha própria: foi tirado do primeiro lançamento.'] if derivado else [])}
    return {'kind': 'bank', 'rows': rows, 'metadata': meta}
