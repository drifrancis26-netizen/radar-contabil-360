# v3.0.136 — Revisão do fechamento: dossiê, pendências anotadas e "revisar de novo" por reimportação

Continua só de leitura e sem tabela nova. Nada do que já existia mudou de comportamento.

## Novidades na tela Razão › Revisão do fechamento
- **Baixar dossiê (Excel)**: a revisão do mês numa pasta de trabalho para guardar ou mandar junto com o fechamento.
  Abas: Resumo (empresa, competência, contagens, critério, fontes e avisos), Contas a revisar, Pontos de atenção
  (texto, próxima ação, reclassificação a conferir, evidência), Lançamentos dos pontos, Repetidos, Transitórias,
  Contas de pendência, Bancos, O que mudou, Pendências anotadas e Limitações. Valores gravados como número, com
  formato brasileiro e saldo com D/C; filtros e cabeçalho fixo em todas as abas.
- **Pendências anotadas**: as anotações feitas no Conciliador de Razão (aguardando o cliente, ajustar na Domínio,
  em análise, justificado) reunidas numa fila da empresa, com o lançamento, o valor, "com quem" está a próxima ação
  (cliente ou escritório) e há quantos dias foi anotada. Anotação cujo lançamento sumiu numa reimportação aparece
  marcada. Filtros por situação.
- **"Revisar de novo" quando o Razão é reimportado**: além do critério do Conciliador (saldo ou itens em aberto
  mudaram), a conta revisada volta a pedir revisão quando o Razão dela foi importado de novo depois da revisão. O
  motivo aparece na tela e no dossiê.

## Arquivos
- `revisao_dossie.py` (novo, puro: só openpyxl): `gerar(visao, detalhes)` e `nome_arquivo()`.
- `revisao_dados.py`: `pendencias_anotadas()`, `dossie()` (lê as fontes uma vez para todas as contas) e o motivo
  da revisão (`_revisao_mudou` devolve mudou e motivo).
- `revisao_v3135.py`: `GET /api/v14/company/{id}/razao-revisao/dossie?competencia=AAAA-MM`.
- `revisao.html`, `assets/revisao.js`, `assets/revisao.css`: botão do dossiê, aba Pendências anotadas, motivo da revisão.

## Testes
`integrated_tests/test_revisao_v3135.py`: 29 testes (4 novos: fila de anotações com idade, lançamento sumido e
outra empresa isolada; reimportação depois da revisão; abas e números do dossiê; dossiê sem nada importado).

## Limitações
- A anotação do Razão não guarda o nome de quem vai agir: "com quem" vem da situação (cliente ou escritório).
- Mesma limitação da v3.0.135: a suíte que sobe o servidor não roda neste ambiente (FastAPI ausente). Rode
  `python -m pytest -q` no ambiente do Saldovera antes de publicar.
