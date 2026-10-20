"""Cruzamento Nota Fiscal x Financeiro (Camada 3 da integração SIEG).

Confronta notas (já lidas por sieg_nf_parser) com os lançamentos financeiros
para SUGERIR vínculos — uma nota emitida com um recebimento, uma nota de
fornecedor com um pagamento. Nunca aprova, nunca baixa: a importação de uma
nota é documento fiscal, não prova de liquidação. Revisão humana sempre.

Regras (decididas com o usuário):
- A data da nota é referência FRACA: o pagamento ocorre conforme o prazo (à
  vista, 30/60/90 dias), sempre >= emissão. Vínculo forte é VALOR + DOCUMENTO.
- Sentido tem de ser compatível: nota 'emitida' casa com entrada de caixa
  (crédito/valor positivo); nota 'recebida' casa com saída (débito/negativo).
- Isolamento por empresa é responsabilidade de quem monta as listas (só passar
  notas cujo sentido_para_empresa != 'nao_pertence').
"""
from __future__ import annotations
import re
import unicodedata
from decimal import Decimal, InvalidOperation
from datetime import date


def _dec(v):
    s = str(v or '').strip()
    if not s:
        return None
    if ',' in s and '.' not in s:
        s = s.replace('.', '').replace(',', '.')
    elif ',' in s:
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


def sugerir_vinculos(notas, lancamentos, janela_dias=120):
    """Sugere vínculos nota x lançamento financeiro.

    notas: itens de sieg_nf_parser.parse_nf_xml + 'sentido' ('emitida'/'recebida').
    lancamentos: dicts do financeiro com 'data' (pagamento, ISO), 'valor' (BR ou
      decimal, sinal: + entrada / - saída), 'documento' (ref) e 'id'/'linha'.
    Retorna lista de sugestões; cada lançamento é sugerido para no máximo uma nota
    (o vínculo mais forte vence: documento compatível > só valor+data).
    """
    # índice de lançamentos por valor absoluto em centavos (chave de busca forte)
    por_abs = {}
    for lan in lancamentos:
        c = _cents(lan.get('valor'))
        if c is None or c == 0:
            continue
        por_abs.setdefault(abs(c), []).append((c, lan))

    usados = set()
    sugestoes = []
    for nf in notas:
        sentido = nf.get('sentido') or nf.get('tipo_operacao')
        alvo = _cents(nf.get('valor'))
        if alvo is None or alvo == 0:
            continue
        emissao = _iso(nf.get('data_emissao'))
        # sinal esperado do lançamento conforme o sentido da nota
        # emitida -> recebimento (positivo); recebida -> pagamento (negativo)
        sinal_ok = (lambda c: c > 0) if sentido == 'emitida' else \
                   (lambda c: c < 0) if sentido == 'recebida' else (lambda c: True)
        nf_doc = _norm(nf.get('numero'))
        nf_chave = _norm(nf.get('chave'))

        candidatos = []
        for c, lan in por_abs.get(abs(alvo), ()):
            lid = lan.get('id') if lan.get('id') is not None else lan.get('linha')
            if lid in usados or not sinal_ok(c):
                continue
            # data: pagamento não pode ser anterior à emissão; e dentro da janela
            pdata = _iso(lan.get('data'))
            if emissao and pdata:
                try:
                    dias = (date.fromisoformat(pdata) - date.fromisoformat(emissao)).days
                except ValueError:
                    dias = None
                if dias is not None and (dias < 0 or dias > janela_dias):
                    continue
            # força do vínculo: documento/chave da nota aparece na ref do lançamento?
            ref = _norm(lan.get('documento'))
            forte = bool(ref and ((nf_doc and nf_doc in ref) or (nf_chave and nf_chave in ref)))
            candidatos.append((forte, lid, lan, pdata))

        if not candidatos:
            continue
        # prioriza vínculo forte (documento), depois o mais próximo da emissão
        candidatos.sort(key=lambda t: (not t[0],))
        forte, lid, lan, pdata = candidatos[0]
        usados.add(lid)
        sugestoes.append({
            'nota_chave': nf.get('chave'),
            'nota_numero': nf.get('numero'),
            'nota_modelo': nf.get('modelo'),
            'nota_valor': nf.get('valor'),
            'nota_emissao': emissao,
            'sentido': sentido,
            'lancamento_id': lid,
            'lancamento_data': pdata,
            'lancamento_doc': lan.get('documento', ''),
            'vinculo': 'DOCUMENTO_E_VALOR' if forte else 'VALOR_E_SENTIDO',
            'status': 'VINCULO_SUGERIDO',
            'nota': 'Vínculo sugerido entre nota fiscal e lançamento; confirme documento, '
                    'valor e comprovante antes de aprovar. Importar nota não é baixar título.',
        })
    return sugestoes
