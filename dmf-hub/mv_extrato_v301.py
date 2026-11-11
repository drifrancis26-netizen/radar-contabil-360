"""v3.0.1: financeiro do MV — "Extrato Bancário Conciliado ou não" (SOULMV - Sistema de Controle Bancário).

É o razão da conta bancária dentro do MV (um banco/conta por relatório), usado como relatório financeiro na
conciliação. Lido linha a linha, com prova:
- cada dia: soma dos lançamentos = "Saldo do Dia" impresso;
- saldo anterior + saldos dos dias = cada "Saldo Atualizado" impresso e o "e) Saldo Atualizado" do resumo;
- qualquer linha com valor que não for entendida bloqueia a importação.

Armadilhas do layout: "DEB C/C-1476" é número do lançamento (não conta); o histórico continua na linha de baixo
("LTDA 27", "289373"); na virada de página o fim do histórico é repetido com a data ("20/08/2026 289373 DEB
C/C-1476 D") e não é um lançamento novo; valor com sinal e com C/D ("-1.452,92D", "100.000,00C").
"""
from __future__ import annotations

import hashlib
import re
from datetime import datetime
from decimal import Decimal

DATA = r'(\d{2}/\d{2}/\d{4})'
VALOR = r'(-?\d{1,3}(?:\.\d{3})*,\d{2}|-?\d+,\d{2})\s*([CD])'
LINHA_VALOR = re.compile(r'^(?:' + DATA + r'\s+)?(.*?)\s+' + VALOR + r'$')
CONTINUA_PAGINA = re.compile(r'^' + DATA + r'\s+(.*?)\s+[CD]$')
SALDO_DIA = re.compile(r'^Saldo do Dia\s*:\s*' + VALOR + r'$', re.I)
SALDO_ATU = re.compile(r'^Saldo Atualizado\s*:\s*' + VALOR + r'$', re.I)
CABECALHO_FIM = re.compile(r'^Data\s+Hist[óo]rico\b', re.I)


def e_extrato_mv(texto_pag1: str) -> bool:
    up = texto_pag1.upper()
    return 'SOULMV' in up and 'CONTROLE BANC' in up and 'EXTRATO BANC' in up


def _v(txt: str, dc: str) -> Decimal:
    v = Decimal(txt.replace('-', '').replace('.', '').replace(',', '.'))
    return -v if dc.upper() == 'D' else v


def _br(v: Decimal) -> str:
    return f'{v:.2f}'.replace('.', ',')


def _iso(d: str) -> str:
    return datetime.strptime(d, '%d/%m/%Y').date().isoformat()


def ler_extrato_mv(paginas: list[str], raw: bytes) -> dict:
    txt1 = paginas[0]
    per = re.search(r'per[íi]odo:\s*' + DATA + r'\s*at[ée]\s*' + DATA, txt1, re.I)
    if not per:
        raise ValueError('Extrato do MV: período não encontrado no cabeçalho')
    banco = re.search(r'Banco\s*\.?\s*:\s*(\d+)\s*-\s*([^\n]+)', txt1)   # "Banco. :479 - BANCO ..." (não o filtro "Banco: TODOS")
    ag = re.search(r'Ag[êe]ncia\s*:\s*(\S+)', txt1)
    conta = re.search(r'\bConta\s*:?\s*(\d[\d.\-xX]*)\s*$', txt1, re.M)
    empresa = re.search(r'Empresa\s*:\s*\d+\s*-\s*([^\n,]+)', txt1)
    # o C/D é opcional e fica na mesma linha (não pegar o "D" de "Data" da linha de baixo)
    sa = re.search(r'Saldo Anterior\s*:\s*' + VALOR.replace(r'\s*([CD])', r'[ \t]*([CD]?)(?![A-Za-zÀ-ÿ])'), txt1)
    if not sa:
        raise ValueError('Extrato do MV: saldo anterior não encontrado; importação bloqueada')
    saldo = _v(sa.group(1), sa.group(2) or ('D' if sa.group(1).startswith('-') else 'C'))
    saldo_ant = saldo
    if len(re.findall(r'^Banco\s*\.?\s*:\s*\d', '\n'.join(paginas), re.M)) > 1:
        raise ValueError('Extrato do MV com mais de uma conta bancária: gere um relatório por conta')

    itens, ruins, dia_atual, dia_itens, provas = [], [], None, [], 0
    for pno, texto in enumerate(paginas, 1):
        linhas = [l.strip() for l in texto.splitlines()]
        if 'MV | SoulMV' in linhas:                       # rodapé: lema da empresa + "MV | SoulMV"
            k = linhas.index('MV | SoulMV')
            linhas = linhas[:max(k - 1, 0)]
        ini = next((i + 1 for i, l in enumerate(linhas) if CABECALHO_FIM.match(l)), None)
        if ini is None:
            ini = next((i + 1 for i, l in enumerate(linhas) if l.startswith('Considera data dos Cheques')), 0)
        for l in linhas[ini:]:
            if not l:
                continue
            if l.startswith(('a) Créditos', 'a) Creditos')):
                break
            m = SALDO_DIA.match(l)
            if m:
                impresso = _v(m.group(1), m.group(2))
                soma = sum((i['valor'] for i in dia_itens), Decimal('0'))
                if soma != impresso:
                    raise ValueError(f'Extrato do MV: lançamentos de {dia_atual} somam {_br(soma)} mas o Saldo do Dia impresso é '
                                     f'{_br(impresso)}; importação bloqueada')
                saldo += soma; provas += 1; dia_itens = []
                continue
            m = SALDO_ATU.match(l)
            if m:
                if saldo != _v(m.group(1), m.group(2)):
                    raise ValueError(f'Extrato do MV: saldo calculado {_br(saldo)} difere do Saldo Atualizado impresso em {dia_atual}; '
                                     'importação bloqueada')
                continue
            if CONTINUA_PAGINA.match(l) and not LINHA_VALOR.match(l):
                if itens:                                  # fim do histórico repetido na virada de página
                    itens[-1]['complemento'].append(CONTINUA_PAGINA.match(l).group(2))
                continue
            m = LINHA_VALOR.match(l)
            if m:
                data, hist, val, dc = m.groups()
                if data:
                    dia_atual = data
                if not dia_atual:
                    ruins.append(f'p{pno}: "{l[:70]}" sem data')
                    continue
                doc = re.search(r'(?:DOC\s*-\s*|C/C-)(\d+)\s*$', hist)
                it = {'data': _iso(dia_atual), 'historico': hist, 'valor': _v(val, dc), 'doc': doc.group(1) if doc else '',
                      'complemento': [], 'pagina': pno}
                itens.append(it); dia_itens.append(it)
                continue
            if re.search(r'\d,\d{2}\s*[CD]?$', l):
                ruins.append(f'p{pno}: "{l[:70]}"')
                continue
            if itens and dia_itens:                        # continuação do histórico ("LTDA 27", "289373")
                itens[-1]['complemento'].append(l)
    if ruins:
        raise ValueError(f'Extrato do MV: {len(ruins)} linha(s) com valor não foram entendidas; importação bloqueada. Ex.: {ruins[0]}')
    if dia_itens:
        raise ValueError('Extrato do MV: o último dia não tem "Saldo do Dia" impresso; o relatório parece incompleto')
    if not itens:
        raise ValueError('Extrato do MV: nenhum lançamento encontrado')
    final = re.search(r'e\)\s*Saldo Atualizado\s*:\s*([\d.]+,\d{2})\s*([CD])', paginas[-1])
    if not final or _v(final.group(1), final.group(2)) != saldo:
        raise ValueError('Extrato do MV: saldo final do resumo não confere com os lançamentos; importação bloqueada')

    rows = []
    for k, it in enumerate(itens, 1):
        desc = re.sub(r'\s*(?:DOC\s*-\s*\d+|DEB C/C-\d+)\s*$', '', it['historico']).strip()
        if it['complemento']:
            desc += ' ' + re.sub(r'\s*DEB C/C-\d+$', '', ' '.join(it['complemento']))
        rows.append({'data': it['data'], 'descricao': desc, 'valor': _br(it['valor']), 'linha': k,
                     'documento': it['doc'] or f'MV-{k}', 'pagina': it['pagina']})
    completar_mv(rows)
    cred = sum((i['valor'] for i in itens if i['valor'] > 0), Decimal('0'))
    deb = -sum((i['valor'] for i in itens if i['valor'] < 0), Decimal('0'))
    return {'kind': 'finance', 'rows': rows, 'metadata': {
        'source': 'MV_EXTRATO_BANCARIO', 'format': 'PDF - SOULMV Extrato Bancário Conciliado ou não',
        'account': conta.group(1) if conta else '', 'branch': ag.group(1) if ag else '', 'bank': '',
        'bank_printed': (banco.group(1) + ' - ' + banco.group(2).strip()) if banco else '',
        'cnpj': '', 'company_detected': empresa.group(1).strip() if empresa else '',
        'start': _iso(per.group(1)), 'end': _iso(per.group(2)), 'count': len(rows),
        'saldo_anterior': _br(saldo_ant), 'saldo_final_impresso': _br(saldo), 'total_creditos': _br(cred), 'total_debitos': _br(deb),
        'netMovement': _br(cred - deb), 'liquido_movimento': _br(cred - deb), 'dias_conferidos': provas, 'hash': hashlib.sha256(raw).hexdigest(),
        'warnings': ['Extrato do MV: movimentação registrada no sistema do hospital, não é o extrato do banco. A conciliação com o '
                     'extrato bancário continua necessária.',
                     'Banco e conta impressos pelo MV são códigos internos do MV ('
                     + ((banco.group(1) + ' - ' + banco.group(2).strip()) if banco else 'banco não impresso')
                     + (f', conta {conta.group(1)}' if conta else '') + '): confira que é a conta bancária escolhida antes de salvar.',
                     f'Conferido: soma de cada um dos {provas} dias = Saldo do Dia impresso; saldo final = {_br(saldo)}.'],
        'requires_review': True}}


# ------------------------------------------------------------------ v3.0.64: quem recebeu e por quê
# O banco mostra só "SISPAG DIVERSOS"; o MV escreve o favorecido dentro do histórico. Separar isso deixa o
# lote do banco legível (fornecedor por fornecedor) e permite procurar a pessoa nas provisões.
_COM_PESSOA = (
    ('pagamento', re.compile(r'^REF\.?\s*A\s+COMPRA\s*/\s*SERV\.?\s+DE\s+(.+)$', re.I)),
    ('adiantamento', re.compile(r'^CONTA\s+DE\s+ADIANTAMENTO\s+DE\s+(.+)$', re.I)),
    ('reembolso', re.compile(r'^REEMBOLSO\s+(?:(?:DE\s+)?FUNCION[AÁ]RI[OA]S?|DR[AS]?\.?|DRA\.?)?\s*(.+)$', re.I)),
)
_SEM_PESSOA = (
    ('folha', re.compile(r'^(?:ADIANTAMENTO\s+(?:DE\s+)?(?:SAL[AÁ]RIO|FUNCION[AÁ]RIO)|FOLHA\b|SAL[AÁ]RIO|F[EÉ]RIAS|RESCIS)', re.I)),
    ('imposto', re.compile(r'^(?:GUIA\b|DARF\b|DAE\b|GPS\b|FGTS\b|DAS\b|ISS\b|ICMS\b|IPTU\b)', re.I)),
    ('tarifa', re.compile(r'^(?:TARIFA|TAR\b|IOF\b|JUROS)', re.I)),
    ('rendimento', re.compile(r'^RENDIMENTO', re.I)),
    ('aporte', re.compile(r'^APORTE', re.I)),
    ('ajuste', re.compile(r'^AJUSTES?\s+FINANCEIROS?', re.I)),
)
OPERACOES = {'pagamento': 'Pagamento de nota/título', 'adiantamento': 'Adiantamento ao fornecedor', 'reembolso': 'Reembolso',
             'folha': 'Folha', 'imposto': 'Imposto/guia', 'tarifa': 'Tarifa bancária', 'rendimento': 'Rendimento',
             'aporte': 'Aporte de sócio', 'ajuste': 'Ajuste financeiro (sem favorecido)'}
_CURTO = {'pagamento': ('PAGTO', 'PAGTO REF'), 'adiantamento': ('ADIANTAMENTO', 'ADIANTAMENTO'), 'reembolso': ('REEMBOLSO', 'REEMBOLSO')}


def separar_historico(desc: str) -> dict:
    """'REF. A COMPRA/SERV. DE NOXTEC SERVICOS LTDA 21660' -> pagamento, NOXTEC SERVICOS LTDA, ref 21660.
    Para históricos sem favorecido (folha, guia, tarifa...) devolve só a operação."""
    d = re.sub(r'\s+', ' ', str(desc or '')).strip()
    for op, rx in _COM_PESSOA:
        m = rx.match(d)
        if not m:
            continue
        nome, ref, doc = m.group(1).strip(), '', ''
        r = re.search(r'\s+(\d{1,10})$', nome)                 # nº do título/adiantamento no MV (não é o nº da nota)
        if r and op != 'reembolso':
            ref, nome = r.group(1), nome[:r.start()].strip()
        c = re.search(r'\s+(\d{11}|\d{14})$', nome)            # CPF/CNPJ colado no fim do nome
        if c:
            doc, nome = c.group(1), nome[:c.start()].strip()
        c = re.match(r'^(\d{2}\.\d{3}\.\d{3}(?:/\d{4}-\d{2})?)\s+(.+)$', nome)   # MEI: "53.459.951 ANA CARINA..."
        if c:
            doc, nome = re.sub(r'\D', '', c.group(1)), c.group(2).strip()
        rep = re.match(r'^(.{10,}?)\1$', nome)                 # nome repetido colado ("...LTDACASA DA SAUDE...LTDA")
        if rep:
            nome = rep.group(1).strip()
        nome = re.sub(r'\s*-\s*$', '', nome).strip()
        if len(re.sub(r'[^A-Za-zÀ-ÿ]', '', nome)) < 3:
            return {'operacao': op, 'pessoa': '', 'referencia': ref, 'cpf_cnpj': doc}
        return {'operacao': op, 'pessoa': nome, 'referencia': ref, 'cpf_cnpj': doc}
    for op, rx in _SEM_PESSOA:
        if rx.match(d):
            return {'operacao': op, 'pessoa': '', 'referencia': '', 'cpf_cnpj': ''}
    return {'operacao': '', 'pessoa': '', 'referencia': '', 'cpf_cnpj': ''}


def completar_mv(rows: list) -> int:
    """Põe pessoa/operação nas linhas do financeiro do MV (também nas já importadas antes da v3.0.64).
    A descrição passa a ser curta ("PAGTO REF 21660") porque o histórico do lançamento junta pessoa + descrição;
    o texto do MV fica em historico_mv. Idempotente."""
    n = 0
    for r in rows:
        if r.get('historico_mv') or r.get('pessoa'):
            continue
        s = separar_historico(r.get('descricao', ''))
        if not s['operacao']:
            continue
        r['operacao'] = s['operacao']
        if s['pessoa']:
            r['historico_mv'] = r.get('descricao', '')
            r['pessoa'] = s['pessoa']
            r['referencia_mv'] = s['referencia']
            if s['cpf_cnpj']:
                r['cpf_cnpj'] = s['cpf_cnpj']
            curto, com_ref = _CURTO[s['operacao']]
            r['descricao'] = f"{com_ref} {s['referencia']}" if s['referencia'] else curto
            n += 1
    return n
