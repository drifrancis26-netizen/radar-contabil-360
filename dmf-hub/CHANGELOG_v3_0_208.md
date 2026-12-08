# v3.0.208 — Portal do Gestor: acesso por empresa, filtros, Resultado sem limite de colunas, logo

**Nota v3.0.220: CHANGELOG reconstituído em 08/12/2026 a partir de ATUALIZACAO_v3_0_208_LEIA_PRIMEIRO.txt. Não é o registro original.**

Base: Saldovera v3.0.207. Inclui os aprimoramentos anteriores do Portal do Gestor (v3.0.205–v3.0.207). ZIP aplicado em 01/12/2026 às 09h24 (aplicados.txt).

## Portal do Gestor — novo nesta versão
- Acesso por empresa: a prévia da Controladoria abre só a empresa selecionada. Em Acessos, "Manter só esta empresa" remove os demais vínculos do gestor mediante confirmação.
- Filtros e listas usam o componente de seleção da Controladoria.
- Resultado: período De/Até sem limite fixo de colunas, atalho Todos os meses e coluna Conta fixa ao rolar.
- Visão geral: indicadores com mini-gráficos, desempenho mensal com filtros e ranking dos maiores centros de custo.
- Resultado: botões para abrir todas as contas analíticas ou recolher os grupos. Sintéticas em negrito; analíticas com contraste mais suave.
- Logo cadastrada da empresa no cabeçalho e no Book de Resultados. As visões herdam a logo da principal quando não têm uma própria.

## Mantido das versões anteriores (repetido na nota original)
- Composição por conta, lançamentos com autorização do escritório, produtos e serviços do XML/MV e omissão de margem/peso com receita nula, negativa ou inferior a 1% da referência (v3.0.205).

## Evidência no código (cópia v3.0.220)
- `logo_empresa_v3203.py` (módulo da v3.0.203/204, conforme CHANGELOG_v3_0_204.md) e rota `GET /api/v22/logos`; não há módulo com sufixo v3208 nem menção "v3.0.208" no código.

## Não registrado nas fontes consultadas
- Autores e testes executados: não registrados nas fontes consultadas.
