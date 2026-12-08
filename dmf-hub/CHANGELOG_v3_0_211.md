# v3.0.211 — Conciliação: Pendências 909 (importar Razão PDF, classificar, modo só extrato)

**Nota v3.0.220: CHANGELOG reconstituído em 08/12/2026 a partir de ATUALIZACAO_v3_0_211_LEIA_PRIMEIRO.txt. Não é o registro original.**

Base: Saldovera v3.0.210. Inclui os aprimoramentos anteriores do Portal do Gestor. ZIP aplicado em 03/12/2026 às 14h18 (aplicados.txt).

## Conciliação e lançamentos — novo nesta versão
- Pendências 909: importe o Razão PDF da empresa, revise por competência ou contrapartida e classifique uma ou várias linhas em uma conta analítica.
- A reclassificação troca o lado da 909 e preserva a contrapartida, a data, o valor e o histórico conforme o leiaute TXT do Domínio.
- O ZIP mensal traz o TXT das linhas classificadas e a lista dos números originais correspondentes. Confira os pares no Domínio e exclua somente os originais da lista antes de importar.
- Com um extrato bancário real selecionado, clique em "Usar só o extrato" no cartão Extrato bancário. Confira as contrapartidas antes de aprovar.
- O Diário de Títulos segue disponível como complemento das sugestões quando houver vínculo pelo título. O modo só extrato usa os movimentos do banco selecionado.
- Os cartões mostram os arquivos disponíveis assim que abrem. Use "Calcular resumos" para conferir os números de todas as contas do mês com arquivos.
- A troca de conta carrega somente as fontes da conta selecionada. O servidor lê as linhas dos arquivos usados no confronto.

## Mantido das versões anteriores (repetido na nota original)
- Portal do Gestor: gráficos com grade monetária, seleção de mês, Evolução 6/12/todo o histórico (v3.0.209), acesso por empresa, filtros, Resultado sem limite de colunas, logo (v3.0.208), composição por conta, lançamentos e produtos/serviços (v3.0.205).

## Evidência no código (cópia v3.0.220)
- `pendencias_909_v3211.py`: módulo da reclassificação da conta 909 (tabelas `pendencias_909_lotes_v3211` e `pendencias_909_classificacoes_v3211`, rota `/company/{company_id}/motor/pendencias-909`), registrado em `server.py:626`.

## Não registrado nas fontes consultadas
- Autores e testes executados: não registrados nas fontes consultadas.
