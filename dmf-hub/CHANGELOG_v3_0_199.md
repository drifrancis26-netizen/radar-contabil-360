# Saldovera v3.0.199 — Provisões › Folha de pagamento

Base: v3.0.198. Pedido do Francis (25/11/2026): o Saldovera ler os relatórios da folha (movimentos com funcionários e centro de
custo, e as provisões), deixar os lançamentos pré-montados, só pedir as contas na primeira vez e gerar o arquivo de importação.

## Nova aba "Folha de pagamento" em Provisões
- Importa os PDF do sistema de folha (vários de uma vez), cada um conferido pelos totais impressos:
  - **Movimentos** (por empregado, quebra por centro de custo): total de cada empregado, centro de custo e empresa.
  - **Resumo Mensal** totalizado por centro de custo com "Emitir resumo das bases": INSS da empresa, RAT e terceiros de cada
    centro de custo, conferidos com o Resumo Geral (diferença de arredondamento de até R$ 1,00 vai para o maior centro, com aviso).
  - **Provisão de Férias** e **Provisão de 13º** (modelo Analítico, por centro de custo): valor do mês, INSS e FGTS; soma dos
    empregados = total do centro; soma dos centros = Total Geral. Provisão negativa (baixa) entra invertida.
- Parametrização por empresa, guardada para os próximos meses: ação e conta de cada rubrica (débito, crédito, débito e
  crédito, ignorar), centro de custo da folha → centro de custo contábil, e contas fixas (líquido a pagar, INSS patronal e as
  três provisões com INSS e FGTS).
- Prévia com os lotes (um por centro de custo para a folha e um por centro para cada provisão), conferências e pendências.
  Rubrica nova, centro sem correspondência, conta fora do plano ou líquido que não bate com o Resumo **bloqueiam** o arquivo.
- TXT no leiaute de lote com centro de custo (o mesmo das provisões e da conciliação). Centro de custo só nas contas que o
  aceitam (mesma regra e configuração das notas). Nada é lançado sozinho.
- Relatório de outro CNPJ e relatório repetido (mesmo arquivo ou mesmo conteúdo emitido de novo) são recusados.

## Leitores com milhar com ponto
- Windows em pt-BR imprime "4.680,00"; em pt-PT, "4 680,00". O Movimentos da folha, o Balancete em PDF e os Lançamentos
  anteriores só aceitavam o espaço. Agora aceitam os dois.
- No Movimentos com milhar com ponto, o sistema de folha imprime o total do "valor informado" sem as rubricas acima de mil:
  essa divergência vira aviso. O valor calculado (o que vira lançamento) continua provado linha a linha.

## Conferência com dados reais (fora do Git)
- A folha de um mês de cliente gerada pela ferramenta foi comparada com o arquivo montado à mão: todas as contas (débito e
  crédito) batem. O INSS patronal agora vem exato por centro de custo (antes era rateado).

## Testes
- `integrated_tests/test_folha_lanc_v3199.py` (11 testes, dados fictícios): leitores com ponto e com espaço, Resumo e
  provisões (provas e bloqueios), geração (lotes fechados, CC só em resultado, estorno invertido, pendências) e rotas.
