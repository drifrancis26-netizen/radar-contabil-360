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
npm ci
npm test
npm run dev
```

Node 24.19.0 foi usado na validação. O lockfile fixa as versões das dependências sem mudar o manifesto.

## Aplicação migrada

O shell publicado foi auditado e migrado para esta base. Ele lê
CSV UTF-8/XLS/XLSX, revisa natureza com saldos do Balancete, concilia
movimentos por competência, reconcilia resultado explícito com recomposição
assinada e preserva as sete telas da produção. Inclui revisões e fechamentos
locais, comparação histórica, relatório cliente, modo cliente e exportação
Excel. O [checklist de paridade](docs/MIGRATION_PARITY.md) registra a auditoria
visual/funcional e as diferenças intencionais.

Para experimentar, carregue `fixtures/balancete.csv` e
`fixtures/comparativo.csv`. Os dados são inventados e incluem indicadores para
revisão. Não há login, banco de dados ou configurações técnicas para o usuário.

Validação do build e da interface (o smoke requer Playwright Python e Chromium):

```bash
npm run build
npm run preview -- --host 0.0.0.0 --port 4173 --strictPort
# Em outro terminal:
python tests/browser_smoke.py http://127.0.0.1:4173
```

O smoke abre as sete telas, carrega os dois relatórios, verifica gráficos,
revisão da conta, fechamento salvo e download Excel. Um screenshot do preview
validado fica em `/workspace/shared/radar-preview-dashboard.png` no ambiente
de execução.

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
