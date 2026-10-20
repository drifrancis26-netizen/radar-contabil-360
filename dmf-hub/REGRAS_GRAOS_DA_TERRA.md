# Grãos da Terra — matriz · empresa 743

## Fontes documentais reutilizadas

- Memória de conciliação fiscal-contábil, janeiro a agosto de 2026;
- Conciliação contábil-fiscal mensal, com abas de resumo, acumuladores fiscais e movimento contábil;
- Estado executável dos projetos de 16 de outubro de 2026.

Os arquivos contábeis reais utilizados como referência **não são distribuídos com a aplicação**. Os mapeamentos desta versão foram recuperados da documentação anterior e **precisam ser conferidos** com o plano de contas e as fontes novas antes de sua utilização.

## Mapeamentos disponíveis no seletor do aplicativo

| Grupo | Fiscal | Contábil | Observação |
|---|---|---|---|
| Vendas | 5000, 5001, 5002, 6000, 6001, 6002 | 408 | Validar que os acumuladores representam apenas a rubrica selecionada |
| Serviços | 5651 | 411 | Aparece no relatório fiscal na coluna de saídas, não na coluna Serviços |
| Devoluções | 1402 | 417 | Deve ser segregado, não somado às vendas brutas |
| Imobilizado | 6902 | 2334 | Segregado do resultado operacional |

## O que NÃO está implementado no módulo 01

- Equação global de faturamento fiscal vs contabilidade **404 − 417**; apesar da conciliação anterior documentada em R$ 33.130.609,54, ela não é simulada nem transportada como prova para períodos futuros;
- Confronto de impostos de vendas da conta 424, nem apuração de ICMS da matriz nas contas 426 e 172;
- Comparação de valores consolidados contábeis com fiscal apenas da matriz;
- Importação automática de relatórios em PDF/matriz com cabeçalhos múltiplos.

## Como preparar as bases reais

Para cada fonte, exporte uma tabela detalhada com: **empresa, estabelecimento, competência, código, valor** e, quando existir, **documento**. A conversão de relatórios nativos para esta estrutura deve **preservar valores, sinal e origem**. Evite qualquer reconciliação baseada apenas no fato de que os totais coincidem, sem verificar as rubricas e a mesma abrangência.

## Critério de conclusão

`CONCILIADO` no aplicativo significa somente que *ambos os lados têm linhas de origem* e que as somas com os sinais confirmados são iguais para o grupo e competência. A comprovação fiscal-contábil definitiva ainda depende da confiabilidade das bases, dos mapeamentos e da documentação disponível. Competência sem registros fica `SEM EVIDÊNCIA`.
