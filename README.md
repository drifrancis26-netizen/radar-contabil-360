# DMF Contábil Hub e Radar Contábil 360

O projeto DMF Contábil Hub **v1.0.5** está em [`dmf-hub/`](dmf-hub/), com frontend, backend Python, testes e documentação. Para trabalhar com Claude/Codex, comece por [`docs/DMF_HUB_CURRENT_STATE.md`](docs/DMF_HUB_CURRENT_STATE.md) e [`dmf-hub/CLAUDE.md`](dmf-hub/CLAUDE.md).

No Windows, entre em `dmf-hub` e execute `iniciar_windows.bat`. Para uma base independente, consulte `LEIA_PRIMEIRO_v1_0_4.md` antes de usar `INICIAR_BASE_LIMPA_WINDOWS.bat`. A aplicação roda localmente em http://127.0.0.1:8501/workspace. `npm run dev` inicia apenas a estrutura anterior do Radar, não o Hub Python.

O código anterior abaixo foi preservado. Sua descrição de produção e links são históricos; esta importação não confirma nem atualiza o deployment Vercel.

---

# Radar Contábil 360 Pro

Aplicação web para análise contábil e controladoria com foco em **Balancete + Comparativo de Movimento**.

## Princípio central

- **Balancete = fonte principal da análise contábil**
  - saldo anterior;
  - débitos;
  - créditos;
  - saldo final;
  - natureza;
  - conta virada;
  - posição patrimonial;
  - liquidez e demais indicadores de saldo.
- **Comparativo de Movimento = histórico**
  - evolução mensal;
  - linha do tempo;
  - apoio à conciliação;
  - explicação de como a conta chegou ao saldo atual.

Nunca usar movimento mensal isolado para afirmar que uma conta está “virada”.

## Produção atual

- App: https://radar-contabil-360-pro-v2.vercel.app
- Referência visual no Figma: https://www.figma.com/design/ats0GBHSz4lsGqEjbIXObb

## Objetivo do repositório

Este repositório é a base versionada para evolução no Codex. A prioridade é transformar o protótipo atual em uma aplicação modular, testável, confiável e simples para o usuário.

## Como rodar

```bash
npm install
npm run dev
```

## Próximos passos

Leia primeiro:

1. `AGENTS.md`
2. `docs/ACCOUNTING_RULES.md`
3. `docs/CURRENT_STATE.md`
4. `docs/UPGRADE_PLAN.md`
5. `docs/CODEX_START_PROMPT.md`

## Regra de UX

A inteligência deve ficar por trás. O usuário deve basicamente:

1. carregar o Balancete;
2. carregar o Comparativo, quando disponível;
3. revisar pendências e contas;
4. salvar o fechamento;
5. exportar relatório/Excel.

Evitar telas de parametrização técnica desnecessárias.
