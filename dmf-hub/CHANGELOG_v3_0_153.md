# v3.0.153 — Normas: importar pelo endereço oficial e simulador IBS/CBS
- Normas › Importar norma: além do arquivo salvo, aceita o endereço oficial (planalto.gov.br, gov.br, leg.br, jus.br). O próprio servidor do escritório baixa a página e divide por artigo; outros domínios são recusados.
- Normas › Simulador IBS/CBS: compara a carga do mês hoje (tributos e crédito informados) com um cenário de CBS e IBS (alíquotas, redução da atividade e alíquota nas compras informadas pelo usuário). Cálculo no servidor em Decimal, arredondamento por etapa (meio para cima), memória de cálculo linha a linha e premissas explícitas. Nenhuma alíquota oficial embutida; o resultado é simulação, não apuração.
- Testes: test_reforma_v3153.py; tela em test_normas_v3150.py.
