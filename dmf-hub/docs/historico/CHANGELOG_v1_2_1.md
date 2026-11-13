# v1.2.1 — Correções da revisão externa (relatório do ChatGPT)

Cada apontamento foi reproduzido no código antes de corrigir. Os 8 se confirmaram
(o de desempenho mediu 6,0 s com profiler e 1,0 s sem; a causa era real).

| # | Apontamento | Causa | Correção |
|---|---|---|---|
| 1 | DRE só com receitas mostrava "lucro", conferência OK e exportava | sem verificação de cobertura | `montar()` mede cobertura (receitas e custos/despesas). Incompleta: para na receita líquida, conferência falha, aviso na folha, Excel (409) e impressão bloqueados |
| 2 | Reclassificação da DRE não valia no Radar | duas regras de classificação | `radar_v2.bucket` usa `demonstrativos_v1.linha_padrao` + `dre_map_v1`; Radar ganha operações descontinuadas e participações |
| 3 | Com duas abas, o Fiscal podia abrir a empresa da outra aba | link sem empresa e workspace lendo o "último usado" | todos os links levam `?c=`; cada página fixa a empresa no endereço; workspace lê `?c=`; seletor e "Nova empresa" escondidos no workspace |
| 4 | Financeiro CSV/XLSX salvo sem conta, sumia do confronto | vínculo só gravado para Gerente MAX | vínculo com a conta escolhida e confirmada (`confirm_bank_link`) para qualquer financeiro; conta inexistente = 404 |
| 5 | openpyxl ausente na instalação | faltava no `requirements.txt` | declarado; `verificar_dependencias.py` confere `pdfplumber` e `openpyxl` |
| 6 | Par rejeitado no confronto orientava a sugestão | `_links` ignorava a decisão | pares `REJEITADO` não entram na sugestão; aprovação humana segue obrigatória |
| 7 | Telas estourando no celular | grade do painel e tabela de documentos | painel em uma coluna sem estouro; abas com indicação de rolagem; tabelas largas rolam dentro do quadro |
| 8 | Motor residual lento com valores repetidos | gerava todas as combinações e comparava empates de dois em dois | busca por tamanho crescente (para no primeiro tamanho com solução) e empates por contagem: 100×100 repetidos caiu de 6,0 s (profiler) para menos de 0,1 s, mesmas sugestões |

Testes novos: DRE incompleta, Radar × DRE após reclassificação, par rejeitado, financeiro CSV
com vínculo. Suíte: 155 passaram, 29 ignorados.
