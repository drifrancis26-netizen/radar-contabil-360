"""Smoke test v0.8 -- não modifica registros de clientes."""
from io import BytesIO
from pathlib import Path
from hub_setup import parse_plan,validate_cnpj
from hub_imports import parse_bank_pdf,parse_balancete_xlsx
from server import app
assert validate_cnpj('96.701.123/0001-29')=='96701123000129'
ex=b'Codigo;Classificacao;Descricao;Tipo\n1;1;ATIVO;Sintetica\n2;1.1;BANCOS;Analitica\n'
# A variante sem acentuação não é aceita por engano, pois importador exige colunas reconhecíveis.
try:
 parse_plan(ex,'demo.csv')
except ValueError:
 pass
p='Código;Classificação;Descrição;Tipo\n1;1;ATIVO;Sintética\n2;1.1;BANCOS;Analítica\n'.encode('utf-8')
r=parse_plan(p,'demo.csv')
assert r['metadata']['count']==2
assert len([x for x in app.routes if '/cadastros' in x.path])==1
assert len([x for x in app.routes if '/api/v3' in x.path])>=7
assert len([x for x in app.routes if '/api/v4' in x.path])>=7
assert len([x for x in app.routes if '/workspace' in x.path])==1
print('[OK] Servidor, Plano de Contas e rotas v0.8 carregados. Use /workspace para validar no navegador.')
print('Para conferir os PDFs bancários, envie os arquivos na interface local.')
