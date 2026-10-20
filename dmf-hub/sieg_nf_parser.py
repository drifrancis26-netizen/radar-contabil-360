"""Leitor de XML de Nota Fiscal (NF-e modelo 55 e NFS-e) para o cruzamento.

Camada 1 da integração SIEG: interpreta o XML de uma nota já baixada e extrai
apenas os campos necessários para confrontar com os movimentos financeiros —
chave, número, datas, CNPJs de emitente e destinatário, valor total e sentido
(emitida pela empresa × recebida de terceiro).

NÃO faz rede, NÃO usa credenciais e NÃO decide pagamento: uma nota importada é
documento fiscal, não prova de baixa. O cruzamento com o financeiro é sempre
sugestão para revisão humana (feito em outra camada).

Robusto a namespace: o schema nacional da NF-e usa o namespace
http://www.portalfiscal.inf.br/nfe, mas layouts de NFS-e variam por município,
então a busca é feita ignorando o namespace (por nome local do elemento).
"""
from __future__ import annotations
import re
from decimal import Decimal, InvalidOperation
from datetime import datetime
from xml.etree import ElementTree as ET


def _digits(v):
    return re.sub(r'\D', '', str(v or ''))


def _local(tag):
    """Nome do elemento sem o namespace ('{ns}infNFe' -> 'infNFe')."""
    return tag.rsplit('}', 1)[-1]


def _find(node, *names):
    """Descendente cujo nome local esteja em names, na ordem de preferência dada.

    Percorre names em ordem: para cada nome, devolve o primeiro descendente com
    esse nome local (qualquer namespace). Assim 'Cnpj' é preferido a 'CpfCnpj'
    quando ambos são pedidos, e um container sem o campo não ganha de um nome
    posterior que existe.
    """
    if node is None:
        return None
    for name in names:
        for el in node.iter():
            if _local(el.tag) == name:
                return el
    return None


def _text(node, *names):
    """Texto do primeiro elemento (na ordem dos names) que tenha texto não vazio.

    Ignora containers sem texto direto (ex.: <CpfCnpj> que embrulha <Cnpj>):
    continua procurando até achar um elemento com conteúdo textual.
    """
    if node is None:
        return ''
    for name in names:
        for el in node.iter():
            if _local(el.tag) == name and el.text and el.text.strip():
                return el.text.strip()
    return ''


def _money(v):
    s = str(v or '').strip()
    if not s:
        return None
    # XML fiscal usa ponto decimal (ex.: "1234.56"); tolera vírgula por segurança.
    if ',' in s and '.' not in s:
        s = s.replace(',', '.')
    try:
        d = Decimal(s)
    except InvalidOperation:
        return None
    if not d.is_finite():
        return None
    return d.quantize(Decimal('0.01'))


def _date(v):
    """Aceita AAAA-MM-DD, AAAA-MM-DDThh:mm:ss e com timezone; retorna ISO date."""
    s = str(v or '').strip()
    if not s:
        return ''
    m = re.match(r'(\d{4})-(\d{2})-(\d{2})', s)
    if m:
        return m.group(0)
    for fmt in ('%d/%m/%Y', '%d-%m-%Y'):
        try:
            return datetime.strptime(s[:10], fmt).date().isoformat()
        except ValueError:
            pass
    return ''


def parse_nfe(root):
    """NF-e / NFC-e modelo 55/65 (schema nacional portalfiscal)."""
    inf = _find(root, 'infNFe')
    if inf is None:
        raise ValueError('XML não contém infNFe (não é NF-e)')
    # Chave de acesso: atributo Id="NFe<44 dígitos>"
    chave = _digits(inf.get('Id'))
    if len(chave) != 44:
        chave = ''
    ide = _find(inf, 'ide')
    numero = _text(ide, 'nNF')
    serie = _text(ide, 'serie')
    # tpNF: 0 = entrada (nota recebida), 1 = saída (nota emitida pela empresa)
    tp = _text(ide, 'tpNF')
    emit = _find(inf, 'emit')
    dest = _find(inf, 'dest')
    emit_cnpj = _digits(_text(emit, 'CNPJ', 'CPF'))
    dest_cnpj = _digits(_text(dest, 'CNPJ', 'CPF'))
    emit_nome = _text(emit, 'xNome')
    dest_nome = _text(dest, 'xNome')
    total = _find(inf, 'ICMSTot')
    valor = _money(_text(total, 'vNF')) if total is not None else None
    data = _date(_text(ide, 'dhEmi', 'dEmi'))
    return {
        'modelo': 'NFe',
        'chave': chave,
        'numero': numero,
        'serie': serie,
        'emit_cnpj': emit_cnpj,
        'emit_nome': emit_nome,
        'dest_cnpj': dest_cnpj,
        'dest_nome': dest_nome,
        'valor': str(valor) if valor is not None else '',
        'data_emissao': data,
        'tipo_operacao': {'0': 'entrada', '1': 'saida'}.get(tp, ''),
    }


def parse_nfse(root):
    """NFS-e (serviço). Layout varia por município; busca por nome local.

    Campos mínimos comuns: número, data de emissão, prestador (CNPJ),
    tomador (CNPJ), valor do serviço. Sem schema único, extrai o que houver.
    """
    inf = _find(root, 'InfNfse', 'Nfse', 'CompNfse') or root
    numero = _text(inf, 'Numero', 'nNFSe', 'NumeroNfse')
    data = _date(_text(inf, 'DataEmissao', 'dhProc', 'dEmi'))
    prest = _find(inf, 'PrestadorServico', 'Prestador', 'prest', 'emit')
    toma = _find(inf, 'TomadorServico', 'Tomador', 'toma', 'dest')
    prest_cnpj = _digits(_text(prest, 'Cnpj', 'CNPJ', 'CpfCnpj'))
    toma_cnpj = _digits(_text(toma, 'Cnpj', 'CNPJ', 'CpfCnpj'))
    prest_nome = _text(prest, 'RazaoSocial', 'xNome', 'xFant')
    toma_nome = _text(toma, 'RazaoSocial', 'xNome')
    valor = _money(_text(inf, 'ValorLiquidoNfse', 'ValorServicos', 'vServ', 'ValorServico'))
    return {
        'modelo': 'NFSe',
        'chave': '',
        'numero': numero,
        'serie': '',
        'emit_cnpj': prest_cnpj,
        'emit_nome': prest_nome,
        'dest_cnpj': toma_cnpj,
        'dest_nome': toma_nome,
        'valor': str(valor) if valor is not None else '',
        'data_emissao': data,
        'tipo_operacao': '',  # prestador=saída/tomador=entrada se decide pelo CNPJ da empresa
    }


def parse_nf_xml(raw):
    """Detecta NF-e vs NFS-e por conteúdo e retorna os campos normalizados.

    `raw`: bytes ou str do XML. Lança ValueError em XML inválido ou não suportado.
    """
    if isinstance(raw, bytes):
        try:
            text = raw.decode('utf-8-sig')
        except UnicodeDecodeError:
            text = raw.decode('latin-1')
    else:
        text = raw
    try:
        root = ET.fromstring(text)
    except ET.ParseError as e:
        raise ValueError(f'XML inválido: {e}') from e
    names = {_local(el.tag) for el in root.iter()}
    if 'infNFe' in names:
        return parse_nfe(root)
    if names & {'InfNfse', 'Nfse', 'CompNfse', 'ValorServicos', 'ValorLiquidoNfse'}:
        return parse_nfse(root)
    raise ValueError('XML não reconhecido como NF-e nem NFS-e')


def sentido_para_empresa(nota, cnpj_empresa):
    """Classifica a nota do ponto de vista da empresa ativa (isolamento por CNPJ).

    Retorna 'emitida' (a empresa é emitente/prestador — gera recebimento),
    'recebida' (a empresa é destinatário/tomador — gera pagamento) ou
    'nao_pertence' (nenhum dos lados é a empresa — NÃO deve ser importada).
    """
    alvo = _digits(cnpj_empresa)
    if not alvo:
        return 'nao_pertence'
    if _digits(nota.get('emit_cnpj')) == alvo:
        return 'emitida'
    if _digits(nota.get('dest_cnpj')) == alvo:
        return 'recebida'
    return 'nao_pertence'
