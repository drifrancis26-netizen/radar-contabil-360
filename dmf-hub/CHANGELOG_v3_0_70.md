# Saldovera v3.0.70 — Controladoria (visão gerencial em cima do que já está importado)

Nova ferramenta **Controladoria** (menu, depois de Demonstrativos), para qualquer empresa. Só leitura: nada é lançado,
aprovado ou enviado à Domínio daqui.

## Base única
`controladoria_v370.fatos`: linhas com mês, centro, pessoa, categoria, tipo, natureza, conta e valor, montadas na hora:
folha por centro de custo (nova importação), notas do MV linha a linha do rateio, notas dos XML, financeiro
(pagamentos com favorecido; título repetido em dois relatórios entra uma vez), extratos e lançamentos já
classificados (provisões do MV e dos XML + conciliação aprovada). Valores em centavos inteiros até o navegador.

## Folha por centro de custo
`folha_cc_v370`: Domínio Folha › Movimentos com quebra por centro de custo (PDF). Só entra se fecharem os totais
impressos de cada empregado, de cada centro de custo e da empresa (inclui valor informado em horas "120:00").
Classifica as rubricas (salários, adicionais, férias, 13º, rescisão, FGTS, descontos, informativos).
Custo gerencial = proventos (sem troco/estouro) + FGTS; o relatório não traz INSS patronal nem provisões (avisado).
Uma folha por competência; reimportar substitui; CNPJ de outra empresa é recusado.

## Tela
- **Painel**: indicadores do mês com variação contra o mês anterior e evolução mensal; barras por centro de custo,
  natureza, setor, conta do MV, fornecedor, favorecido e histórico. Clicar numa barra abre a composição.
- **Explorar**: tabela móvel — arrastar campos para Linhas (até 4 níveis) e Colunas, filtros por campo, busca,
  soma/quantidade/média, variação mês a mês, % da coluna, ordenar por coluna, expandir níveis, composição de qualquer
  célula, CSV, visões prontas e visões salvas por empresa.
- **Balancete gerencial**: débitos, créditos, movimento e saldo por conta do que já foi classificado, com abertura
  pelo último balancete importado anterior ao mês (quando houver), prova débitos = créditos, variação do movimento e
  composição por conta. Mostra o que ficou de fora (notas sem classificação, folha). Não substitui o balancete da Domínio.
- **Fontes**: o que há por fonte e mês, e a importação da folha.

## Testes
integrated_tests/test_controladoria_v370.py (8). Conferido com dados reais locais: folha de 08/2026 (319 rubricas,
44 pessoas, 15 centros, total 237.751,70), XML do SIEG, financeiro do MV e extrato. Suite: mesmas 5 falhas antigas.
