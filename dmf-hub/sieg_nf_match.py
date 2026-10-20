"""Cruzamento Nota Fiscal x Financeiro.

Confronta notas (de sieg_nf_parser ou de fiscal_dominio) com os lançamentos
financeiros para SUGERIR vínculos — uma nota emitida com um recebimento, uma nota
de fornecedor com um pagamento. Nunca aprova, nunca baixa: a nota é documento
fiscal, não prova de liquidação. Revisão humana sempre.

Regras (decididas com o usuário):
- A data da nota é referência FRACA: o pagamento ocorre conforme o prazo (à
  vista, 30/60/90 dias), em regra >= emissão. Vínculo forte é VALOR + DOCUMENTO.
- Sentido tem de ser compatível: nota 'emitida' casa com entrada de caixa
  (valor positivo); nota 'recebida' casa com saída (negativo).
- Documento = igualdade do NÚMERO inteiro da nota com algum número citado no
  lançamento (nunca substring: nota "9" não pode casar com "12019").
- Se o lançamento cita a nota mas o valor NÃO bate, não é vínculo: vira
  DOCUMENTO_VALOR_DIVERGENTE, com a diferença, para revisão (ex.: frete, ajuste,
  pagamento parcial ou de várias notas).
- Quando a nota tem retenções (FUNRURAL, IRRF...), o pagamento pode sair líquido;
  o valor líquido também é aceito, sinalizado como LIQUIDO_DE_RETENCOES.
- Isolamento por empresa é responsabilidade de quem monta as listas.
"""
from __future__ import annotations
import re
import unicodedata
from decimal import Decimal, InvalidOperation
from datetime import date

MIN_DIGITOS_DOCUMENTO = 3   # "1", "9", "12" são comuns demais para provar vínculo

_NF_REF = re.compile(r'\bNF[S]?[-\s]*(?:E\b)?\s*(?:N[ºO°]?\s*)?[/:]?\s*'
                     r'((?:\d{3,9})(?:\s*(?:[/,;]|\bE\b)\s*\d{3,9})*)', re.I)


def _dec(v):
    s = str(v or '').strip()
    if not s:
        return None
    if ',' in s:
        s = s.replace('.', '').replace(',', '.')
    try:
        d = Decimal(s)
    except InvalidOperation:
        return None
    return d.quantize(Decimal('0.01')) if d.is_finite() else None


def _cents(v):
    d = _dec(v)
    return None if d is None else int((d * 100).to_integral_value())


def _norm(s):
    return re.sub(r'[^A-Z0-9]', '', unicodedata.normalize('NFKD', str(s or '').upper())
                  .encode('ascii', 'ignore').decode())


def _iso(v):
    m = re.match(r'(\d{4})-(\d{2})-(\d{2})', str(v or ''))
    return m.group(0) if m else ''


def _runs(texto):
    """Sequências de dígitos do texto, sem zeros à esquerda ("NF1001" -> {"1001"})."""
    return {r.lstrip('0') or '0' for r in re.findall(r'\d+', str(texto or ''))}


def _dias(de, ate):
    try:
        return (date.fromisoformat(ate) - date.fromisoformat(de)).days
    except ValueError:
        return None


def documentos_citados(lancamento):
    """Números de nota que o lançamento cita (campo documento + 'NF 123/456' na descrição)."""
    runs = _runs(lancamento.get('documento'))
    for m in _NF_REF.finditer(str(lancamento.get('descricao') or '')):
        runs |= _runs(m.group(1))
    return {r for r in runs if len(r) >= MIN_DIGITOS_DOCUMENTO}


def _chave_ou_numero_em(nf, citados):
    numero = (_norm(nf.get('numero')).lstrip('0') or '')
    numero = re.sub(r'\D', '', numero)   # "153A" -> "153"
    chave = re.sub(r'\D', '', str(nf.get('chave') or ''))
    if len(chave) == 44 and any(chave in c or c in chave for c in citados if len(c) >= 20):
        return True
    return len(numero) >= MIN_DIGITOS_DOCUMENTO and numero in citados


def _sinal_ok(sentido):
    if sentido == 'emitida':
        return lambda c: c > 0
    if sentido == 'recebida':
        return lambda c: c < 0
    return lambda c: True


_GENERICAS = {'LTDA', 'EIRELI', 'COMERCIO', 'INDUSTRIA', 'SERVICOS', 'TRANSPORTES', 'PRODUTOS',
              'DISTRIBUIDORA', 'COMERCIAL', 'AGROPECUARIA', 'EMPRESA'}


def _tokens_nome(s):
    txt = unicodedata.normalize('NFKD', str(s or '').upper()).encode('ascii', 'ignore').decode()
    return {t for t in re.findall(r'[A-Z]{4,}', txt)} - _GENERICAS


def parte_confere(nome_nota, pessoa_lancamento):
    """True/False se os nomes compartilham alguma palavra relevante; None se faltar nome."""
    a, b = _tokens_nome(nome_nota), _tokens_nome(pessoa_lancamento)
    if not a or not b:
        return None
    return bool(a & b)


def lancamentos_do_financeiro(rows):
    """Converte linhas do financeiro (Gerente MAX) para o formato do cruzamento.

    Transferências entre contas ficam de fora: não são receita nem despesa.
    """
    out = []
    for r in rows:
        if str(r.get('categoria_operacional', '')).upper() == 'TRANSFERENCIA':
            continue
        out.append({
            'id': r.get('referencia') or r.get('localizador_origem'),
            'data': r.get('data'), 'valor': r.get('valor'),
            'documento': r.get('documento', ''), 'descricao': r.get('descricao', ''),
            'pessoa': r.get('pessoa', ''),
        })
    return out


def _lid(lan):
    return lan.get('id') if lan.get('id') is not None else lan.get('linha')


def _dentro_da_janela(emissao, pdata, janela_dias, antes_dias):
    if not (emissao and pdata):
        return True
    d = _dias(emissao, pdata)
    return d is None or (-antes_dias <= d <= janela_dias)


def sugerir_vinculos(notas, lancamentos, janela_dias=120, antes_dias=0):
    """Sugere vínculos nota x lançamento financeiro (valor igual).

    notas: dicts com 'valor', 'data_emissao', 'sentido', 'numero', 'chave' e,
      opcionalmente, 'valor_liquido' (valor após retenções).
    lancamentos: dicts com 'data' (ISO), 'valor' (+ entrada / - saída), 'documento',
      'descricao' e 'id'/'linha'.
    antes_dias: tolerância de pagamento ANTES da data da nota (a data da Domínio é a
      de entrada/saída, não a emissão).
    Cada lançamento é sugerido para no máximo uma nota (vínculo mais forte vence).
    """
    por_abs = {}
    citados_de = {}
    for lan in lancamentos:
        c = _cents(lan.get('valor'))
        if c is None or c == 0:
            continue
        por_abs.setdefault(abs(c), []).append((c, lan))
        citados_de[id(lan)] = documentos_citados(lan)

    usados = set()
    sugestoes = []
    for nf in notas:
        if nf.get('zerada'):
            continue
        sentido = nf.get('sentido') or nf.get('tipo_operacao')
        bruto = _cents(nf.get('valor'))
        if bruto is None or bruto == 0:
            continue
        liquido = _cents(nf.get('valor_liquido'))
        valores = [(bruto, 'BRUTO')]
        if liquido and liquido != bruto:
            valores.append((liquido, 'LIQUIDO_DE_RETENCOES'))
        emissao = _iso(nf.get('data_emissao'))
        sinal_ok = _sinal_ok(sentido)

        candidatos = []
        for alvo, tipo_valor in valores:
            for c, lan in por_abs.get(abs(alvo), ()):
                lid = _lid(lan)
                if lid in usados or not sinal_ok(c):
                    continue
                pdata = _iso(lan.get('data'))
                if not _dentro_da_janela(emissao, pdata, janela_dias, antes_dias):
                    continue
                citados = citados_de[id(lan)]
                forte = _chave_ou_numero_em(nf, citados)
                confere = parte_confere(nf.get('parte_nome'), lan.get('pessoa'))
                if not forte:
                    # só valor: coincidência é comum (valores redondos). Descarta se o
                    # lançamento cita OUTRA nota ou se o nome da outra parte não confere.
                    if citados or confere is False:
                        continue
                candidatos.append((forte, tipo_valor != 'BRUTO', lid, lan, pdata, tipo_valor, confere))
        if not candidatos:
            continue
        # vínculo forte primeiro; depois valor bruto antes do líquido
        candidatos.sort(key=lambda t: (not t[0], t[1]))
        forte, _, lid, lan, pdata, tipo_valor, confere = candidatos[0]
        usados.add(lid)
        sugestoes.append({
            'nota_chave': nf.get('chave'),
            'nota_numero': nf.get('numero'),
            'nota_modelo': nf.get('modelo') or nf.get('origem'),
            'nota_valor': nf.get('valor'),
            'nota_emissao': emissao,
            'nota_parte': nf.get('parte_nome', ''),
            'sentido': sentido,
            'lancamento_id': lid,
            'lancamento_data': pdata,
            'lancamento_doc': lan.get('documento', ''),
            'lancamento_pessoa': lan.get('pessoa', ''),
            'valor_casado': tipo_valor,
            'parte_confere': confere,
            'vinculo': 'DOCUMENTO_E_VALOR' if forte else 'VALOR_E_SENTIDO',
            'status': 'VINCULO_SUGERIDO',
            'nota': 'Vínculo sugerido entre nota fiscal e lançamento; confirme documento, '
                    'valor e comprovante antes de aprovar. Importar nota não é baixar título.',
        })
    return sugestoes


def documentos_divergentes(notas, lancamentos, usados_ids=(), janela_dias=120, antes_dias=0):
    """Lançamentos que CITAM a nota mas cujo valor não bate com ela.

    É o ponto de revisão mais valioso: o financeiro diz que pagou/recebeu a NF 12010,
    mas o valor é outro. Não é vínculo — traz a diferença para o humano decidir.
    """
    usados_ids = set(usados_ids)
    por_doc = {}
    for lan in lancamentos:
        if _lid(lan) in usados_ids or not _cents(lan.get('valor')):
            continue
        for d in documentos_citados(lan):
            por_doc.setdefault(d, []).append(lan)
    achados = []
    for nf in notas:
        if nf.get('zerada'):
            continue
        bruto = _cents(nf.get('valor'))
        if not bruto:
            continue
        sentido = nf.get('sentido') or nf.get('tipo_operacao')
        sinal_ok = _sinal_ok(sentido)
        numero = re.sub(r'\D', '', _norm(nf.get('numero'))).lstrip('0')
        if len(numero) < MIN_DIGITOS_DOCUMENTO:
            continue
        emissao = _iso(nf.get('data_emissao'))
        lans = [l for l in por_doc.get(numero, [])
                if sinal_ok(_cents(l.get('valor'))) and
                _dentro_da_janela(emissao, _iso(l.get('data')), janela_dias, antes_dias)]
        # nota de fornecedor: número de nota se repete entre fornecedores; exige o mesmo nome
        if sentido == 'recebida':
            lans = [l for l in lans if parte_confere(nf.get('parte_nome'), l.get('pessoa')) is not False]
        if not lans:
            continue
        confere = [parte_confere(nf.get('parte_nome'), l.get('pessoa')) for l in lans]
        total = sum(abs(_cents(l.get('valor'))) for l in lans)
        liquido = _cents(nf.get('valor_liquido'))
        if total in (bruto, liquido):
            continue   # fecha por soma: é caso de vínculo múltiplo, não de divergência
        outras = sorted({n for l in lans for n in documentos_citados(l)} - {numero})
        achados.append({
            'status': 'DOCUMENTO_VALOR_DIVERGENTE',
            'nota_numero': nf.get('numero'), 'nota_parte': nf.get('parte_nome', ''),
            'nota_valor': nf.get('valor'), 'nota_emissao': emissao, 'sentido': sentido,
            'lancamentos': [_lid(l) for l in lans],
            'lancamentos_total': str((Decimal(total) / 100).quantize(Decimal('0.01'))),
            'diferenca': str((Decimal(total - bruto) / 100).quantize(Decimal('0.01'))),
            'cita_outras_notas': outras,
            'parte_confere': None if None in confere else all(confere),
            'nota': 'O lançamento cita esta nota, mas o valor difere. Pode ser frete, ajuste, '
                    'pagamento parcial ou pagamento de várias notas; não é vínculo confirmado.',
        })
    return achados


def cruzar(notas, lancamentos, janela_dias=120, antes_dias=0):
    """Cruzamento completo: vínculos, divergências e pendências dos dois lados."""
    vinculos = sugerir_vinculos(notas, lancamentos, janela_dias, antes_dias)
    usados = {v['lancamento_id'] for v in vinculos}
    ligadas = {(v['nota_numero'], v['nota_valor'], v['nota_emissao']) for v in vinculos}
    divergentes = documentos_divergentes(notas, lancamentos, usados, janela_dias, antes_dias)
    div_notas = {(d['nota_numero'], d['nota_valor'], d['nota_emissao']) for d in divergentes}
    div_lans = {i for d in divergentes for i in d['lancamentos']}
    sem_lancamento = [n for n in notas if not n.get('zerada') and
                      (n.get('numero'), n.get('valor'), _iso(n.get('data_emissao'))) not in ligadas
                      and (n.get('numero'), n.get('valor'), _iso(n.get('data_emissao'))) not in div_notas]
    sem_nota = [l for l in lancamentos if _lid(l) not in usados and _lid(l) not in div_lans]
    return {
        'vinculos': vinculos,
        'divergentes': divergentes,
        'notas_sem_lancamento': sem_lancamento,
        'lancamentos_sem_nota': sem_nota,
        'resumo': {
            'notas': sum(1 for n in notas if not n.get('zerada')),
            'vinculos': len(vinculos),
            'vinculos_por_documento': sum(1 for v in vinculos if v['vinculo'] == 'DOCUMENTO_E_VALOR'),
            'divergentes': len(divergentes),
            'notas_sem_lancamento': len(sem_lancamento),
            'lancamentos': len(lancamentos),
            'lancamentos_sem_nota': len(sem_nota),
        },
    }
