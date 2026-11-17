# v3.0.154 — Comparativo com "Saldo acumulado" e erro de importação mais claro
- Radar › Importar: o Comparativo de Movimento de poucos meses, que a Domínio emite com a coluna "Saldo acumulado" depois do último mês, passa a ser lido. A coluna não vira mês: é usada para conferir cada linha (soma dos meses = acumulado); linha que não confere é recusada. Comparativo sem essa coluna continua como antes.
- Radar › Importar: a caixa de erro diz o que aconteceu e o que fazer em linguagem comum, mostra o número do pedido quando o arquivo já ficou registrado para ajuste e deixa o detalhe técnico recolhido. A dica deixava de ser lida porque aparecia como um balão escuro por cima do texto.
- Testes: test_comparativo_saldo_acumulado_v3154.py (dados fictícios).
