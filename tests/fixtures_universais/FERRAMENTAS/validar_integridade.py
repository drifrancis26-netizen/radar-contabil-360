#!/usr/bin/env python3
"""Valida integridade do pacote; não requer libs externas e não importa na aplicação."""
from pathlib import Path
import json,hashlib,zipfile,re,sys,collections
ROOT=Path(__file__).resolve().parent.parent
manifest=json.loads((ROOT/'GABARITO/gabarito_completo.json').read_text(encoding='utf-8'))['testes']
passed=0;errors=[]
for item in manifest:
    path=ROOT/item['arquivo']
    if not path.is_file():errors.append(item['arquivo']+': inexistente');continue
    data=path.read_bytes()
    if hashlib.sha256(data).hexdigest()!=item['sha256']:errors.append(item['arquivo']+': SHA256 diferente');continue
    if path.suffix=='.pdf' and not data.startswith(b'%PDF'):errors.append(item['arquivo']+': não é PDF')
    if path.suffix=='.xlsx' and not zipfile.is_zipfile(path):errors.append(item['arquivo']+': ZIP XLSX inválido')
    if path.suffix=='.ofx' and not (b'<OFX>' in data or b'OFXHEADER:' in data):errors.append(item['arquivo']+': sem cabeçalho OFX')
    passed+=1
print('Ficheiros conferidos:',passed,'/',len(manifest))
print('Tipos:',dict(collections.Counter(item['formato'] for item in manifest)))
print('Esperado:',dict(collections.Counter(item['politica'] for item in manifest)))
for e in errors:print('ERRO:',e)
if errors:sys.exit(1)
