# v3.0.205 — Portal do Gestor: composição por conta, lançamentos e produtos/serviços

**Nota v3.0.220: CHANGELOG reconstituído em 08/12/2026 a partir de ATUALIZACAO_v3_0_205_LEIA_PRIMEIRO.txt. Não é o registro original.**

Base: Saldovera v3.0.204. ZIPs aplicados em 01/12/2026 às 08h04 e às 09h07 (dois ZIPs v3.0.205, mesmo tamanho, em aplicados.txt).

## Portal do Gestor
- Visão geral, Resultado, Centros de custo, Evolução e Posição patrimonial: valores abrem a composição por conta.
- A composição usa o mês da coluna ou o acumulado do ano e respeita o filtro de centro quando aplicável.
- Com autorização do escritório, cada conta abre os lançamentos publicados do Razão com busca por histórico.
- Com a seção Produtos e serviços liberada, os lançamentos vinculados mostram itens do XML ou das Entradas de Produtos do MV e descrições de serviços.
- A taxa de margem e o peso dos custos sobre a receita são omitidos quando a receita é nula, negativa ou inferior a 1% da referência.

## Evidência no código (cópia v3.0.220)
- `portal_v3148.py`: seção "Lançamentos ao clicar numa conta" (histórico do Razão) e rota `GET /api/portal/lancamentos` (comentário "v3.0.160"); não há módulo com sufixo v3205 nem menção "v3.0.205" no código — a atribuição desta versão vem apenas da nota original.

## Instalação (conforme a nota original)
- Na Controladoria, abrir o Portal do cliente e marcar Lançamentos e Produtos e serviços para as empresas que devem ter acesso; salvar as seções e conferir os meses publicados. Se necessário, usar Ctrl+F5 no Portal do Gestor.

## Não registrado nas fontes consultadas
- Autores e testes executados: não registrados nas fontes consultadas.
