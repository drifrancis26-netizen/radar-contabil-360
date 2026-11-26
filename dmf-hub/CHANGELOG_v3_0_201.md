# Saldovera v3.0.201 — conferência de estoque no Conciliador de Razão

Base: v3.0.200. Pedido do Francis: cruzar o relatório de estoque que o cliente manda com o Razão das contas de estoque e
propor o ajuste do CMV, dentro do Conciliador de Razão e na mesma estrutura de dois lados (relatório × Razão).

## Novo
- **Conta de estoque no Razão:** conta do ativo com nome de estoque (ou com produtos ligados) mostra a faixa
  "Conferir estoque". A conferência troca os dois lados do Razão por:
  - **Prova:** relatório do cliente (estoque final avaliado a custo) | diferença | saldo final do Razão;
  - **Ponte do CMV:** estoque inicial + entradas (débitos) − estoque final avaliado = CMV apurado, contra o CMV já baixado;
  - **Ajuste proposto** estoque × CMV, com conta de CMV, centro de custo e histórico. Só existe depois de "Aprovar
    ajuste"; o arquivo sai no leiaute de lote com centro de custo (o das provisões). "Desfazer aprovação" tira o lançamento
    do arquivo;
  - **Produtos do relatório:** quantidades, custo unitário (clique para informar outro), método, valor e conta ligada.
    Produto com o nome da conta aparece como "Sugerida", mas só é ligado por quem confere;
  - **Entradas: relatório × Razão:** compras do relatório casadas com os débitos pelo número da nota e fornecedor (até 1%
    de diferença) ou pelo valor em até 5 dias; o que sobra em cada lado fica listado. Excel da conferência.
- **Leitura do relatório de estoque** (`estoque_relatorio_v3201.py`): "Relatório de Histórico de Produtos" em PDF
  (vários produtos por arquivo) e planilha de posição (XLSX/CSV). Um arquivo por vez, vários de uma vez, a pasta inteira
  (a subpasta vira o local, ex.: BA) ou ZIP. Prova: saldo anterior + entradas − saídas = estoque, e cada linha confere
  com a anterior (até 2 unidades da última casa exibida, porque o relatório mostra quantidades arredondadas). Página
  faltando é recusada. Relatório de CNPJ de outra empresa (raiz diferente) é recusado.
- **Custo:** informado pelo contador > valor do próprio relatório > custo médio móvel (estoque avaliado e aprovado no mês
  anterior + compras do mês) > custo médio das compras do mês > último custo aprovado. Devolução de venda não entra no
  custo médio. A aprovação guarda a avaliação de cada produto, que vira o estoque inicial do mês seguinte.
- Quantidade final negativa fica fora do valor do estoque, com alerta para corrigir no sistema do cliente.

## Testes
- `integrated_tests/test_estoque_razao_v3201.py` (6) e a bateria inteira. Leitura conferida com 49 relatórios reais
  (pdftotext e pdfplumber, mesmo resultado); tela conferida em navegador.
