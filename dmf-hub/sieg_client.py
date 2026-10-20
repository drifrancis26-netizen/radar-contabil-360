"""Experimental SIEG transport scaffold — intentionally INACTIVE by default.

Not mounted in any API route. Credentials are only read from environment.
DO NOT enable in production before provider contract and security review.
"""
import base64,io,os,re,zipfile

class SiegError(RuntimeError):pass
class SiegNotConfigured(SiegError):pass

def credentials_status():
    a=bool(os.getenv('DMF_SIEG_API_KEY'));b=bool(os.getenv('DMF_SIEG_JWT'));c=bool(os.getenv('DMF_SIEG_OAUTH_TOKEN'))
    return {'api_key':a,'jwt':b,'oauth_token':c,'ready':a and b and c and os.getenv('DMF_SIEG_ENABLED')=='1'}

def _maybe_b64(v):
    s=v if isinstance(v,str) else (v.get('xml') or v.get('Xml') or '' if isinstance(v,dict) else '')
    if not s:return ''
    if '<' in s:return s
    try:return base64.b64decode(s,validate=True).decode('utf-8')
    except (ValueError,UnicodeDecodeError):return ''

def _xmls_from_response(payload):
    if isinstance(payload,list):return [x for x in map(_maybe_b64,payload) if x]
    if not isinstance(payload,dict):return []
    rows=payload.get('xmls') or payload.get('Xmls')
    if isinstance(rows,list):return [x for x in map(_maybe_b64,rows) if x]
    blob=payload.get('zip') or payload.get('Zip') or payload.get('arquivo')
    if not blob:return []
    raw=base64.b64decode(blob,validate=True)
    if len(raw)>12_000_000:raise SiegError('Arquivo compactado excede limite')
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        entries=[f for f in archive.infolist() if f.filename.lower().endswith('.xml')]
        if len(entries)>50 or sum(f.file_size for f in entries)>25_000_000:raise SiegError('Lote XML excede limite')
        return [archive.read(f).decode('utf-8',errors='replace') for f in entries]

def baixar_xmls(cnpj,data_inicio,data_fim,*,tipo='nfe',como='dest',max_paginas=40):
    if not credentials_status()['ready']:
        raise SiegNotConfigured('SIEG desativado. Exige autorização explícita, contrato de API e credenciais ambientais.')
    if len(re.sub(r'\D','',str(cnpj)))!=14:raise SiegError('CNPJ inválido')
    if tipo not in ('nfe','nfce','nfse','cte','cfe'):raise SiegError('Tipo inválido')
    # Deliberately not connected to network until vendor API is verified.
    raise SiegNotConfigured('O download ativo do SIEG aguarda homologação do contrato e dos endpoints oficiais.')
