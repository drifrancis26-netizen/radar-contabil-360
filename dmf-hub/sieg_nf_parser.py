"""Experimental offline NF-e/NFS-e XML reader adapted from Claude's SIEG branch.
No network, posting, tax recognition or payment action. XML may be untrusted.
"""
import re
from datetime import datetime
from decimal import Decimal, InvalidOperation
from xml.etree import ElementTree as ET


def _digits(value): return re.sub(r'\D','',str(value or ''))
def _local(tag): return tag.rsplit('}',1)[-1]
def _find(node,*names):
    if node is None:return None
    for name in names:
        for el in node.iter():
            if _local(el.tag)==name:return el
    return None

def _text(node,*names):
    if node is None:return ''
    for name in names:
        for el in node.iter():
            if _local(el.tag)==name and el.text and el.text.strip():return el.text.strip()
    return ''

def _money(value):
    text=str(value or '').strip()
    if not text:return None
    try:
        d=Decimal(text.replace(',','.'))
        return d.quantize(Decimal('0.01')) if d.is_finite() else None
    except InvalidOperation:return None

def _date(value):
    text=str(value or '')
    m=re.match(r'\d{4}-\d{2}-\d{2}',text)
    if m:
        try:return datetime.strptime(m.group(),'%Y-%m-%d').date().isoformat()
        except ValueError:return ''
    for pattern in ('%d/%m/%Y','%d-%m-%Y'):
        try:return datetime.strptime(text[:10],pattern).date().isoformat()
        except ValueError:pass
    return ''

def parse_nfe(root):
    inf=_find(root,'infNFe')
    if inf is None:raise ValueError('Não é NF-e')
    ide=_find(inf,'ide');emit=_find(inf,'emit');dest=_find(inf,'dest')
    total=_find(inf,'ICMSTot');v=_money(_text(total,'vNF'))
    chave=_digits(inf.get('Id'))
    return dict(modelo='NFe',chave=chave if len(chave)==44 else '',numero=_text(ide,'nNF'),
        serie=_text(ide,'serie'),emit_cnpj=_digits(_text(emit,'CNPJ','CPF')),
        emit_nome=_text(emit,'xNome'),dest_cnpj=_digits(_text(dest,'CNPJ','CPF')),
        dest_nome=_text(dest,'xNome'),valor=str(v) if v is not None else '',
        data_emissao=_date(_text(ide,'dhEmi','dEmi')),
        tipo_operacao={'0':'entrada','1':'saida'}.get(_text(ide,'tpNF'),''))

def parse_nfse(root):
    inf=_find(root,'InfNfse','Nfse','CompNfse')
    if inf is None:inf=root
    emit=_find(inf,'PrestadorServico','Prestador','prest','emit');dest=_find(inf,'TomadorServico','Tomador','toma','dest')
    v=_money(_text(inf,'ValorLiquidoNfse','ValorServicos','vServ','ValorServico'))
    return dict(modelo='NFSe',chave='',numero=_text(inf,'Numero','nNFSe','NumeroNfse'),serie='',
        emit_cnpj=_digits(_text(emit,'Cnpj','CNPJ','CpfCnpj')),
        emit_nome=_text(emit,'RazaoSocial','xNome','xFant'),
        dest_cnpj=_digits(_text(dest,'Cnpj','CNPJ','CpfCnpj')),
        dest_nome=_text(dest,'RazaoSocial','xNome'),
        valor=str(v) if v is not None else '',
        data_emissao=_date(_text(inf,'DataEmissao','dhProc','dEmi')),tipo_operacao='')

def parse_nf_xml(raw):
    if isinstance(raw,bytes):
        if len(raw)>3_000_000:raise ValueError('XML excede limite de segurança')
        try:raw=raw.decode('utf-8-sig')
        except UnicodeDecodeError:raw=raw.decode('latin-1')
    if len(raw)>3_000_000:raise ValueError('XML excede limite de segurança')
    # DTD and entities are not necessary for NF data. No external resolution.
    if re.search(r'<!DOCTYPE|<!ENTITY',raw,re.I):raise ValueError('Declaração DTD/ENTITY não permitida')
    try:root=ET.fromstring(raw)
    except ET.ParseError as exc:raise ValueError('XML inválido') from exc
    names={_local(e.tag) for e in root.iter()}
    if 'infNFe' in names:return parse_nfe(root)
    if names & {'InfNfse','Nfse','CompNfse','ValorServicos','ValorLiquidoNfse'}:return parse_nfse(root)
    raise ValueError('Documento não reconhecido como NF-e ou NFS-e')

def sentido_para_empresa(nota,cnpj_empresa):
    cnpj=_digits(cnpj_empresa)
    if len(cnpj)!=14:return 'nao_pertence'
    if _digits(nota.get('emit_cnpj'))==cnpj:return 'emitida'
    if _digits(nota.get('dest_cnpj'))==cnpj:return 'recebida'
    return 'nao_pertence'
