# v3.0.157 — Book: DRE analítica completa; pasta de entrada aceita o Comparativo
- Book de Resultados › DRE no nível "Analítico": a DRE parava na 13ª página e as contas seguintes sumiam (só apareciam ~130 de ~360 linhas). Agora continua em quantas páginas precisar e não deixa o "Resultado do período" sozinho na última página.
- Book › DRE: a coluna % passa a mostrar a variação da própria linha (custo que subiu 47% aparece +47%, em vermelho por piorar o resultado). Antes o sinal saía invertido nas linhas de custo e despesa.
- Book › DRE: grupo com um único subgrupo de mesmo nome vira uma linha só (ex.: "DESPESAS FINANCEIRAS POR NATUREZA" repetido).
- Book › DRE: a barra "Detalhe da DRE" fica acima da tabela, sem cobrir o título.
- Pasta de entrada: o Comparativo de Movimento da Domínio (PDF) também é importado sozinho, pela mesma leitura e conferências da tela (CNPJ, plano). A gravação da tela e da pasta é a mesma função (hub_v08.gravar_comparativo).
- Teste: test_entrada_v3143.py::test_comparativo_de_movimento_entra_pela_pasta_v3157.
