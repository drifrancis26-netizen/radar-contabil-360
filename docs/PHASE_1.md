# Fase 1 — estabilização da base versionada

Esta implementação começa do scaffold auditado em [PHASE_1_AUDIT.md](PHASE_1_AUDIT.md). O código do aplicativo externo em produção não estava no repositório. Os módulos novos implementam os contratos documentados; não constituem migração nem demonstração de equivalência com aquele aplicativo.

## Arquitetura

- `src/core/parser/report.js`: SheetJS, descoberta de cabeçalho, leitura monetária e normalização com valores originais preservados.
- `src/core/accounting/accounts.js`: hierarquia, grupos, natureza padrão e exceções.
- `src/core/reconciliation/reconcile.js`: conciliação por conta e competência, com convenção de movimento inferida por evidência.
- `src/core/analytics/analysis.js`: resultado explícito/recomposto e maiores saldos analíticos.
- `src/ui/`: uploads, modelo de apresentação, HTML seguro, gráfico e ciclo de vida da interface. `main.js` apenas inicializa e remove a aplicação no HMR.

## Contrato de entrada

CSV deve ser UTF-8, com ou sem BOM; vírgula, ponto e vírgula e campos entre aspas são aceitos pelo decoder. XLS/XLSX devem ser workbooks válidos, sem senha. Só uma aba pode conter cabeçalho compatível: relatórios ambíguos não são escolhidos silenciosamente. Limites: 20 MB no upload, 100 mil linhas e 256 colunas na planilha.

O cabeçalho pode aparecer depois de títulos e metadados. São necessários `Conta`/`Classificação`/`Código` e `Descrição`/`Nome`. Se houver Classificação e código reduzido, Classificação é a identidade estrutural; o código original é retido. O Balancete exige `Saldo Anterior`/`Saldo Inicial` e `Saldo Final`/`Saldo Atual`. `Débitos`, `Créditos`, `Grupo` e `Tipo` são opcionais. O Comparativo exige colunas mensais com ano, como `01/2026`, `2026-01` ou `Jan/2026`.

Competência mensal do Balancete é obtida de metadado antes do cabeçalho, por exemplo `Período;01/2026` ou `Competência: 01/2026`. Ausência ou múltiplas competências impedem a conciliação; não escolhemos o último mês do Comparativo como competência presumida do Balancete.

Valores aceitam formato brasileiro (`1.234,56`), decimal simples com ponto (`1234.56`), números reais de células, sinais, parênteses e marcadores D/C. Valores vazios, inválidos, com mais de duas casas decimais ou fora da precisão em centavos são recusados. Células vazias não são transformadas em zero. Descrição ausente, conta duplicada e resultados explícitos duplicados também geram erro com indicação da linha ou período.

## Regras preservadas

Valores monetários são centavos inteiros. Strings são convertidas exatamente antes de se usar Number; somas do resultado usam BigInt e resultados fora do limite exigem revisão. As entradas ficam em `raw` e a linha explícita mantém `original`.

A representação canônica é devedora positiva e credora negativa. D/C é evidência explícita. Sem marcador, a convenção do Balancete é inferida quando `saldo final − saldo anterior = débitos − créditos` tem uma direção única entre contas analíticas. Evidência conflitante ou inexistente não é resolvida por maioria. Só saldos com sinal conhecido e grupo reconhecido podem indicar **possível conta virada**. A natureza vem do Grupo, de uma conta ancestral reconhecida ou do nome exato do grupo; prefixos numéricos arbitrários não definem natureza.

Depreciação/amortização acumulada, perdas estimadas, provisões redutoras, deduções da receita, capital a integralizar e ajustes de avaliação são exceções para revisão, não alertas automáticos de conta virada. O módulo também admite exceção validada explicitamente, sem oferecer parâmetros técnicos na tela.

Hierarquia usa segmentos separados por ponto e o ancestral existente mais próximo; `1` não é pai de `10`. Pais com descendentes e contas com Tipo Sintética/S são excluídos das somas do resultado e do gráfico. Códigos planos sem classificação estrutural não têm hierarquia inventada: exporte a classificação para evitar sobreposição de agregados.

A conciliação usa exclusivamente a competência do Balancete e o movimento do mês correspondente, com variação, movimento normalizado, diferença e status. A direção do Comparativo exige correspondência exata em contas analíticas; conflitos exigem revisão, e totais sintéticos não votam na inferência. Marcadores D/C normalizam individualmente. Movimento zero não depende da direção do sinal. Um centavo de diferença já indica revisão. Contas presentes só em uma fonte não desaparecem da tabela.

Resultado econômico é `−soma(movimentos canônicos de receitas, custos e despesas analíticas)`, incluindo estornos e deduções com seus sinais. Nunca é `abs(receitas) − abs(custos)`. Linhas `RESULTADO DO MES`/`RESULTADO DO EXERCÍCIO` são separadas das contas, priorizadas e comparadas com a recomposição. Com D/C na linha de resultado, C representa lucro e D prejuízo; sem marcador, o sinal econômico informado é preservado, sem aplicar automaticamente a convenção dos movimentos. Diferenças geram revisão. Classificação incompleta ou convenção não confirmada impedem recomposição automática.

O gráfico apresenta **nomes das contas** no eixo categórico e valores assinados exclusivamente do Balancete. O Comparativo isolado não gera gráfico de saldos, análise de conta virada ou indicadores patrimoniais. A interface não calcula liquidez a partir de movimentos.

## Upload e interface

Os dados são processados no navegador. Erros de extensão, leitura, formato, cabeçalho ou valor são apresentados em texto com região acessível de alerta. Um upload inválido mantém o relatório anterior. O mesmo arquivo pode ser selecionado novamente. Nomes, códigos e mensagens provenientes de arquivos são escapados no HTML. O gráfico é destruído antes de ser recriado, e listeners são removidos no HMR. Tabelas têm área própria de rolagem no celular.

## Validação

Os testes foram escritos antes dos módulos; a identidade e a distinção de fontes da tela original passaram antes da extração da interface. A suíte cobre decoder real XLS/XLSX gerado em memória, CSV com BOM/aspas, hierarquia, naturezas, todas as exceções documentadas, sinais desconhecidos/conflitantes, conciliação, períodos ausentes, contas ausentes, resultados com estorno/prejuízo, precisão monetária, segurança HTML e configuração do eixo do gráfico.

Use `npm ci`, `npm test` e `npm run build`. O smoke `python tests/browser_smoke.py URL` requer Playwright Python e Chromium e exercita uploads reais no navegador, erro recuperável, Comparativo isolado, resultado, exceção, divergência, gráfico, HTML não confiável e viewport móvel. Veja README para iniciar o servidor de preview.

Validação desta entrega: instalação limpa com `npm ci` concluída, **78 testes em 3 arquivos aprovados**, build aprovado e smoke funcional aprovado no Chromium tanto no servidor de desenvolvimento quanto no bundle de produção. O manifesto de dependências permaneceu inalterado; o novo lockfile foi exercitado na instalação limpa.

## Limites desta entrega

As fixtures são inteiramente sintéticas. Formatos particulares de ERP, hierarquias sem classificação e convenções da linha de resultado precisam de fixtures anonimizadas reais antes de ampliar a cobertura. A conciliação não escolhe arbitrariamente períodos ou tolerâncias e não comprova integridade contábil de um relatório completo. Não há fechamento salvo, exportação, workflow de aprovação por conta, autenticação ou banco central nesta fase. O build pode avisar sobre o bundle acima de 500 kB, devido a SheetJS e Chart.js; isso não impede a geração nem a execução. A base ainda não inclui favicon.
