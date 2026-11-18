# v3.0.158 — Book: meses escolhidos, tabelas paginadas e gráfico com resultado negativo
- Book de Resultados › barra superior da prévia: "Mês analisado" e "Comparar com" (ou "Sem comparação"). O padrão continua sendo o último mês do período e o anterior, mas agora o usuário troca e o Book é refeito na mesma janela com os dados já carregados. Comparar só com meses anteriores ao analisado; ao analisar um mês do meio do período, o acumulado e a evolução vão até ele.
- Variações significativas e ponte do resultado usam o mês de comparação escolhido (CTEvolucao.model aceita `compare`; sem ele, comportamento antigo).
- Centros de custo: a tabela não passa mais por baixo do rodapé nem corta o Total — continua na página seguinte com o cabeçalho repetido. Até 24 centros; acima disso, "Demais centros" soma o restante e o Total fecha.
- Paginação vale para qualquer tabela do Book (DRE, centros de custo, variações); a numeração das páginas é refeita.
- Evolução mensal: eixo com zero real. Resultado negativo fica abaixo da linha zero (antes era achatado em −12% e o valor encavalava nos meses); o valor fica junto ao ponto.
- Correção: mudar o detalhe da DRE com continuação aberta não duplica mais linhas.
- Teste: integrated_tests/test_controladoria_book_v3158.py (30 centros, resultado negativo, troca de meses).
