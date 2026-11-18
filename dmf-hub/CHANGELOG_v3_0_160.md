# v3.0.160 — Book com meses escolhidos e Portal do gestor ampliado

Junta-se à v3.0.159 (segurança dos arquivos da Domínio, IBS/CBS, auditoria).

## Book de Resultados
- Book de Resultados › barra superior da prévia: "Mês analisado" e "Comparar com" (ou "Sem comparação"). O padrão continua sendo o último mês do período e o anterior, mas agora o usuário troca e o Book é refeito na mesma janela com os dados já carregados. Comparar só com meses anteriores ao analisado; ao analisar um mês do meio do período, o acumulado e a evolução vão até ele.
- Variações significativas e ponte do resultado usam o mês de comparação escolhido (CTEvolucao.model aceita `compare`; sem ele, comportamento antigo).
- Centros de custo: a tabela não passa mais por baixo do rodapé nem corta o Total — continua na página seguinte com o cabeçalho repetido. Até 24 centros; acima disso, "Demais centros" soma o restante e o Total fecha.
- Paginação vale para qualquer tabela do Book (DRE, centros de custo, variações); a numeração das páginas é refeita.
- Evolução mensal: eixo com zero real. Resultado negativo fica abaixo da linha zero (antes era achatado em −12% e o valor encavalava nos meses); o valor fica junto ao ponto.
- Correção: mudar o detalhe da DRE com continuação aberta não duplica mais linhas.
- Teste: integrated_tests/test_controladoria_book_v3160.py (30 centros, resultado negativo, troca de meses).

## Portal do gestor
- Filtro "Centro de custo" no topo do portal (aparece quando há Razão por centro de custo publicado). Visão geral, Resultado, Evolução, Centros e o Book passam a mostrar as receitas e os custos lançados no centro escolhido. Caixa e posição patrimonial seguem sendo da empresa toda (aviso na faixa do filtro). Meses sem Razão por centro ficam "—".
- Posição patrimonial › "Composição dos saldos": árvore do Ativo e do Passivo/PL até a conta analítica (ex.: Equipamentos hospitalares, (-) Depreciação acumulada), com mês de comparação, variação, Abrir tudo/Recolher e contas zeradas opcionais.
- Lançamentos ao clicar (Resultado, Centros de custo e Composição dos saldos): data, histórico, contrapartida (pelo nome), débito e crédito; saldo anterior e final do Balancete; "Só o mês" ou "Acumulado até o mês"; busca no histórico. Só meses publicados.
- Segurança: a nova seção "Lançamentos ao clicar numa conta" vem DESMARCADA (o histórico do Razão traz nome de fornecedor e, na folha, de funcionário). O escritório marca por empresa no painel Portal do cliente. Rota nova só de leitura: GET /api/portal/lancamentos (checa acesso à empresa, seção liberada e mês publicado; até 3.000 lançamentos por consulta).
- Teste: integrated_tests/test_portal_v3160.py.
