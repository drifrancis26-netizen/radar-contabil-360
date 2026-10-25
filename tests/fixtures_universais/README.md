# Saldovera — biblioteca de 84 testes sintéticos de importação

**Todos os documentos são fictícios.** Este diretório contém 84 casos de extratos e relatórios financeiros, em PDF, OFX, XLSX, CSV e TXT. Não representam layouts oficiais homologados por bancos.

## Objetivo

Evoluir o importador **sem IA ligada**, preservando data, valor, sinal, empresa, conta, saldo, origem e revisão humana. Nunca considerar um arquivo válido apenas por abrir sem erros. Arquivos inconsistentes têm de ser bloqueados ou enviados para revisão com justificativa.

## Estrutura

- `EXTRATOS/` — 52 casos de extratos bancários.
- `FINANCEIROS/` — 32 casos de relatórios financeiros.
- `GABARITO/` — dados esperados (inclui movimentos e política de aceitação/revisão/bloqueio).
- `FERRAMENTAS/` — validação de integridade e comparador de resultado do importador.
- `PROMPT_PARA_CLAUDE.txt` — instruções para o agente de desenvolvimento.

## Como executar

```bash
python tests/fixtures_universais/FERRAMENTAS/validar_integridade.py
# executar a aplicação isolada para obter os resultados JSON no formato LEIA_PRIMEIRO.md
python tests/fixtures_universais/FERRAMENTAS/avaliar_resultados.py <caminho-do-resultado.json>
```

Consulte `LEIA_PRIMEIRO.md` e `REGRAS_DE_OURO.md` antes de rodar a bateria.

## Regras de implantação

- Executar com banco de testes isolado; nunca sobre a base contábil operacional.
- `accept`: conferir número, datas, valores, sentido e saldos contra gabarito.
- `review`: aceitar somente após intervenção explícita do usuário e rastreabilidade.
- `reject`: não importar silenciosamente nem ajustar números por aproximação.
- Reportar taxa real de acerto dos 84 casos, tempos p50/p95 e os cenários não cobertos.
- Criar testes de regressão para os parsers, não regras frágeis específicas aos nomes destes arquivos.

**Importante:** a versão 1.9.9 enviada pelo usuário não foi publicada automaticamente junto deste pacote; o Claude deve confrontar estes testes com a versão mais recente do projeto, sem reverter melhorias já feitas.
