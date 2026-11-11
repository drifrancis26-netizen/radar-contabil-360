"""v3.0.20: financeiro "Extrato Bancário · Analítico" do sistema de controle financeiro (um PDF com VÁRIAS contas).

Layout: cabeçalho "EXTRATO BANCÁRIO · ANALÍTICO" e "Período: dd/mm/aaaa a dd/mm/aaaa"; para cada conta uma seção
"<conta> · <banco> Inicial: X Final: Y", colunas Pagamento | Vencimento | Favorecido | Descrição | Crédito | Débito |
Saldo, "Saldo inicial do período", os lançamentos (cada um seguido das linhas de categoria do plano gerencial, ex.:
"216 - Despesa Fixa - Financeiras / 21603 - Taxa de Adm Cartões 3,67") e "Saldo final do período".

O arquivo não traz número de agência/conta: cada seção é ligada a uma conta do Saldovera pelo operador (uma vez; a
escolha fica guardada por empresa em fin_secoes_v320). Relatório de vários meses é dividido em uma PARTE por conta e
por mês, com o saldo de abertura e fechamento de cada mês tirado do saldo do próprio relatório, para o confronto
continuar mensal.

Prova (bloqueia a conta que não fechar):
- saldo inicial + créditos − débitos = saldo impresso em cada linha; diferença de 1 centavo do próprio relatório é
  aceita e avisada (o sistema arredonda o acumulado), nunca corrigida;
- último saldo = "Saldo final do período" = "Final:" do cabeçalho da seção;
- linha com valor que não for entendida vira aviso e a conta fica de fora.
A categoria gerencial é guardada e mostrada; não muda a classificação contábil.
"""
from __future__ import annotations

import hashlib
import re
import unicodedata
from collections import OrderedDict
from datetime import datetime
from decimal import Decimal

Z = Decimal(0)
CENTAVO = Decimal('0.01')
V = r'-?\d{1,3}(?:\.\d{3})*,\d{2}'
_SECAO = re.compile(rf'^(?P<nome>.+?)\s+Inicial:\s*(?P<ini>{V})\s+Final:\s*(?P<fim>{V})\s*$')
_MOV = re.compile(rf'^(?P<pag>\d{{2}}/\d{{2}}/\d{{2}})\s+(?P<venc>\d{{2}}/\d{{2}}/\d{{2}})\s+(?P<meio>.*?)\s*(?P<c>{V}|—|-)\s+(?P<d>{V}|—|-)\s+(?P<s>{V})\s*$')
_MOV_SO_DATAS = re.compile(r'^\d{2}/\d{2}/\d{2}\s+\d{2}/\d{2}/\d{2}\s')
_FIM_VALORES = re.compile(rf'^(?P<meio>.*?)\s*(?P<c>{V}|—|-)\s+(?P<d>{V}|—|-)\s+(?P<s>{V})\s*$')
_CATEGORIA = re.compile(rf'^(?P<cat>\S.*?)\s+(?P<v>{V})\s*$')
_PERIODO = re.compile(r'Per[íi]odo:\s*(\d{2}/\d{2}/\d{4})\s*a\s*(\d{2}/\d{2}/\d{4})')
_IGNORAR = (re.compile(r'^\d{2}/\d{2}/\d{4},\s*\d{2}:\d{2}\s+Extrato Banc'), re.compile(r'^Extrato Banc[áa]rio\s*·\s*Anal[íi]tico'),
            re.compile(r'^about:blank'), re.compile(r'^Pagamento\s+Vencimento\s+Favorecido'), re.compile(r'^EXTRATO BANC[ÁA]RIO\s*·\s*ANAL'),
            re.compile(r'^Per[íi]odo:'), re.compile(r'^Nenhum lan[çc]amento no per[íi]odo'))


def eh_relatorio(texto_inicio: str) -> bool:
    t = (texto_inicio or '').upper()
    return 'EXTRATO BANCÁRIO · ANALÍTICO' in t and 'PAGAMENTO VENCIMENTO FAVORECIDO' in t and 'INICIAL:' in t


def paginas_rapidas(raw: bytes, aceita=None):
    """Texto das páginas pelo pypdfium2 (já instalado junto com o pdfplumber), uns 30 vezes mais rápido que o
    pdfplumber para este relatório (26 páginas: de ~19 s para menos de 1 s, com o mesmo resultado). Só devolve
    quando a primeira página é deste relatório; senão, ou sem a biblioteca, devolve None e vale a leitura de sempre."""
    try:
        import pypdfium2 as pdfium
        doc = pdfium.PdfDocument(raw)
        try:
            t0 = doc[0].get_textpage().get_text_bounded() if len(doc) else ''
            if not t0 or not any(f(t0) for f in (aceita or (eh_relatorio,))):
                return None
            return [doc[i].get_textpage().get_text_bounded() for i in range(len(doc))]
        finally:
            doc.close()
    except Exception:
        return None


def _d(s: str) -> Decimal:
    return Decimal(s.replace('.', '').replace(',', '.'))


def _v(s: str) -> Decimal:
    return Z if s in ('—', '-') else _d(s)


def _br(v: Decimal) -> str:
    return f'{v:.2f}'.replace('.', ',')


def _iso(d: str) -> str:
    fmt = '%d/%m/%y' if len(d) == 8 else '%d/%m/%Y'
    return datetime.strptime(d, fmt).date().isoformat()


def chave_secao(nome: str) -> str:
    """Nome da seção normalizado (sem acento, espaços únicos, maiúsculas): é a chave do vínculo guardado."""
    t = unicodedata.normalize('NFKD', nome or '').encode('ascii', 'ignore').decode().upper()
    return re.sub(r'\s+', ' ', t).strip()


def _caixa(nome: str) -> bool:
    return 'BANCO VIRTUAL' in chave_secao(nome)


def ler(raw: bytes, paginas: list[str] | None = None) -> dict:
    if paginas is None:
        import io
        import pdfplumber
        with pdfplumber.open(io.BytesIO(raw)) as pdf:
            paginas = [(p.extract_text() or '') for p in pdf.pages]
    per = _PERIODO.search('\n'.join(paginas[:1]))
    if not per:
        raise ValueError('Extrato Bancário Analítico sem "Período:" no cabeçalho: nada foi importado.')
    inicio, fim = _iso(per.group(1)), _iso(per.group(2))
    secoes, sec, atual, pendente = [], None, None, None
    for pn, texto in enumerate(paginas, 1):
        for bruta in texto.splitlines():
            l = bruta.strip()
            if not l or any(rx.search(l) for rx in _IGNORAR):
                continue
            m = _SECAO.match(l)
            if m:
                nome = m.group('nome').strip()
                partes = [p.strip() for p in nome.split('·')]
                sec = {'nome': nome, 'conta': partes[0], 'banco': partes[1] if len(partes) > 1 else '', 'inicial_cab': _d(m.group('ini')),
                       'final_cab': _d(m.group('fim')), 'saldo_inicial': None, 'saldo_final': None, 'itens': [], 'avisos': [], 'centavos': 0}
                secoes.append(sec); atual = pendente = None
                continue
            if sec is None:
                continue
            if l.startswith('Saldo inicial do período'):
                sec['saldo_inicial'] = _d(l.split()[-1]); continue
            if l.startswith('Saldo final do período'):
                sec['saldo_final'] = _d(l.split()[-1]); atual = None; continue
            if pendente is not None:                      # lançamento quebrado: datas numa linha, valores na seguinte
                mf = _FIM_VALORES.match(l)
                if mf:
                    l = pendente + ' ' + l; pendente = None
                else:
                    pendente += ' ' + l; continue
            m = _MOV.match(l)
            if m:
                c, db = _v(m.group('c')), _v(m.group('d'))
                if (c == Z) == (db == Z):
                    sec['avisos'].append(f'Página {pn}: lançamento sem valor só de crédito ou só de débito ({l[:80]}).')
                atual = {'pagamento': _iso(m.group('pag')), 'vencimento': _iso(m.group('venc')), 'texto': re.sub(r'\s+', ' ', m.group('meio')).strip(),
                         'credito': c, 'debito': db, 'saldo': _d(m.group('s')), 'categorias': [], 'pagina': pn}
                sec['itens'].append(atual)
                continue
            if _MOV_SO_DATAS.match(l):
                pendente = l; continue
            mc = _CATEGORIA.match(l)
            if mc and atual is not None:
                atual['categorias'].append({'categoria': mc.group('cat').strip(), 'valor': _br(_d(mc.group('v')))})
                continue
            if re.search(V + r'\s*$', l):
                sec['avisos'].append(f'Página {pn}: linha com valor não entendida ({l[:90]}).')
    if not secoes:
        raise ValueError('Nenhuma conta encontrada no Extrato Bancário Analítico.')
    for s in secoes:
        _provar(s)
    return {'periodo': (inicio, fim), 'secoes': secoes, 'hash': hashlib.sha256(raw).hexdigest()}


def _provar(s):
    si = s['saldo_inicial'] if s['saldo_inicial'] is not None else s['inicial_cab']
    if s['saldo_inicial'] is not None and s['saldo_inicial'] != s['inicial_cab']:
        s['avisos'].append(f'Saldo inicial do período ({_br(s["saldo_inicial"])}) diferente do cabeçalho ({_br(s["inicial_cab"])}).')
    saldo = si
    for it in s['itens']:
        calc = saldo + it['credito'] - it['debito']
        dif = it['saldo'] - calc
        if dif and abs(dif) == CENTAVO:
            s['centavos'] += 1                              # arredondamento do acumulado no próprio relatório
        elif dif:
            s['avisos'].append(f'{it["pagamento"]} {it["texto"][:50]}: saldo impresso {_br(it["saldo"])} difere do calculado {_br(calc)}.')
        saldo = it['saldo']
    if s['saldo_final'] is None:
        s['avisos'].append('Seção sem "Saldo final do período".')
    elif saldo != s['saldo_final'] or s['saldo_final'] != s['final_cab']:
        s['avisos'].append(f'Saldo final não fecha: calculado {_br(saldo)}, impresso {_br(s["saldo_final"])}, cabeçalho {_br(s["final_cab"])}.')
    for it in s['itens']:
        tot = sum((_d(c['valor']) for c in it['categorias']), Z)
        it['categorias_conferem'] = not it['categorias'] or tot == it['credito'] + it['debito']
    s['saldo_inicial_usado'] = si


def partes(lido: dict) -> list[dict]:
    """Uma parte por conta e por mês (pela data de pagamento), com o saldo de abertura e de fechamento do mês."""
    out = []
    ini_rel, fim_rel = lido['periodo']
    for i, s in enumerate(lido['secoes']):
        meses = OrderedDict()
        for it in s['itens']:
            meses.setdefault(it['pagamento'][:7], []).append(it)
        if not meses:
            meses[fim_rel[:7]] = []
        abertura = s['saldo_inicial_usado']
        for mes, itens in meses.items():
            fechamento = itens[-1]['saldo'] if itens else abertura
            p_ini, p_fim = max(ini_rel, mes + '-01'), min(fim_rel, _ultimo_dia(mes))
            out.append({'parte': f's{i + 1}|{mes}', 'secao': s['nome'], 'chave_secao': chave_secao(s['nome']), 'conta': s['conta'], 'banco': s['banco'],
                        'mes': mes, 'inicio': p_ini, 'fim': p_fim, 'caixa': _caixa(s['nome']), 'sem_movimento': not itens,
                        'saldo_inicial': abertura, 'saldo_final': fechamento, 'itens': itens, 'avisos': list(s['avisos']),
                        'centavos': s['centavos'], 'conferido': not s['avisos']})
            abertura = fechamento
    return out


def _ultimo_dia(mes: str) -> str:
    import calendar
    a, m = int(mes[:4]), int(mes[5:7])
    return f'{mes}-{calendar.monthrange(a, m)[1]:02d}'


def resultado_da_parte(lido: dict, p: dict) -> dict:
    """Parte → resultado no formato dos outros leitores de financeiro (process)."""
    rows = []
    for k, it in enumerate(p['itens'], 1):
        fav, desc = it['texto'], it['texto']
        cred, deb = it['credito'], it['debito']
        rows.append({'data': it['pagamento'], 'vencimento': it['vencimento'], 'descricao': desc, 'pessoa': '',
                     'credito': _br(cred), 'debito': _br(deb), 'valor': _br(cred - deb), 'saldo_informado': _br(it['saldo']),
                     'natureza': 'C' if cred else 'D', 'documento': '', 'linha': k, 'pagina': it['pagina'],
                     'categorias': it['categorias'], 'categoria': ' | '.join(c['categoria'] for c in it['categorias'])})
    avisos = list(p['avisos'])
    if p['centavos']:
        avisos.append(f'O próprio relatório arredondou o saldo acumulado em 1 centavo em {p["centavos"]} '
                      f'{"linha" if p["centavos"] == 1 else "linhas"}; valores mantidos como impressos (confira pelo extrato do banco).')
    if any(not it['categorias_conferem'] for it in p['itens']):
        avisos.append('Há lançamento cuja soma das categorias difere do valor; a categoria é só informativa.')
    cred = sum((it['credito'] for it in p['itens']), Z); deb = sum((it['debito'] for it in p['itens']), Z)
    return {'kind': 'finance', 'rows': rows, 'metadata': {
        'source': 'SISTEMA_CONTROLE_EXTRATO_ANALITICO', 'format': 'PDF - Extrato Bancário · Analítico (várias contas)',
        'parte': p['parte'], 'secao': p['secao'], 'chave_secao': p['chave_secao'], 'account_printed': '', 'bank_printed': p['banco'],
        'conta_relatorio': p['conta'], 'cnpj': '', 'start': p['inicio'], 'end': p['fim'], 'count': len(rows),
        'saldo_anterior': _br(p['saldo_inicial']), 'saldo_final_impresso': _br(p['saldo_final']),
        'total_creditos': _br(cred), 'total_debitos': _br(deb), 'liquido_movimento': _br(cred - deb), 'netMovement': _br(cred - deb),
        'arredondamento_linhas': p['centavos'], 'hash': lido['hash'], 'warnings': avisos, 'requires_review': True,
        'kind_scope': 'CAIXA POR CONTA BANCARIA'}}


def resumo_partes(lido: dict) -> list[dict]:
    return [{k: (str(v) if isinstance(v, Decimal) else v) for k, v in p.items() if k != 'itens'} | {'linhas': len(p['itens'])}
            for p in partes(lido)]


# ------------------------------------------------------------------ vínculo seção → conta do Saldovera (guardado)

_GENERICAS = {'BANCO', 'CONTA', 'CORRENTE', 'FILIAL', 'LTDA', 'DE', 'DA', 'DO', 'S', 'A', 'SA'}
_BANCOS = {'ITAU': '341', 'BRADESCO': '237', 'SANTANDER': '033', 'CAIXA': '104', 'BB': '001', 'BRASIL': '001', 'INTER': '077',
           'SICOOB': '756', 'SICREDI': '748', 'BTG': '208', 'NUBANK': '260', 'C6': '336'}


def schema(db):
    db.execute('''CREATE TABLE IF NOT EXISTS fin_secoes_v320 (company_id TEXT NOT NULL, chave TEXT NOT NULL, bank_id TEXT NOT NULL,
        em TEXT NOT NULL, PRIMARY KEY(company_id, chave))''')


def vinculos(db, cid) -> dict:
    schema(db)
    return {k: b for k, b in db.execute('SELECT chave,bank_id FROM fin_secoes_v320 WHERE company_id=?', (cid,))}


def guardar(db, cid, chave, bank_id):
    from datetime import timezone
    schema(db)
    db.execute('INSERT OR REPLACE INTO fin_secoes_v320 VALUES (?,?,?,?)', (cid, chave, bank_id, datetime.now(timezone.utc).isoformat(timespec='seconds')))


def _tokens(t) -> set:
    return {w for w in re.findall(r'[A-Z0-9]+', chave_secao(t)) if not w.isdigit() and w not in _GENERICAS and len(w) >= 2}


def sugerir_conta(p: dict, bancos: list, guardados: dict):
    """(bank_id, motivo). Vínculo guardado primeiro; senão uma única conta cujo nome tem o banco e a loja da seção."""
    existentes = {b[0] for b in bancos}
    g = guardados.get(p['chave_secao'])
    if g and g in existentes:
        return g, 'Vínculo guardado da importação anterior.'
    # v3.0.72.8: número da conta impresso no nome da seção ("... C.C13004875-0") igual ao da conta cadastrada
    num = re.sub(r'\D', '', str(p.get('numero') or '')).lstrip('0')
    if len(num) >= 5:
        iguais = [b[0] for b in bancos if len(b) > 4 and re.sub(r'\D', '', str(b[4] or '')).lstrip('0') == num]
        if len(iguais) == 1:
            return iguais[0], 'Mesmo número de conta do relatório; confira antes de importar.'
    alvo = _tokens(p['conta'])
    banco = next((c for w, c in _BANCOS.items() if w in alvo), '')
    loja = alvo - set(_BANCOS) - {'PAGAR', 'ME'} if banco else alvo
    cands = []
    for bid, nome, compe, *_ in bancos:
        tn = _tokens(nome)
        mesmo_banco = (not banco) or str(compe or '').zfill(3) == banco or any(w in tn for w, c in _BANCOS.items() if c == banco)
        if mesmo_banco and loja and loja <= tn:
            cands.append(bid)
    if len(cands) == 1:
        return cands[0], 'Sugerida pelo nome da conta; confira antes de importar.'
    if len(cands) > 1:
        return None, 'Mais de uma conta com esse nome: escolha.'
    return None, 'O relatório não traz número de conta: escolha a conta (a escolha fica guardada).'
