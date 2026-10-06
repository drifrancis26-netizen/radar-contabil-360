# Estado atual

## Base versionada — Fase 1

O repositório começou como scaffold Vite com uma tela estática. A Fase 1 foi implementada nesta base com testes escritos antes dos módulos; veja [a auditoria](PHASE_1_AUDIT.md) e [os contratos da implementação](PHASE_1.md).

Recursos implementados:

- upload de CSV UTF-8, XLS e XLSX com cabeçalho dinâmico;
- fixtures inteiramente sintéticas de Balancete e Comparativo;
- valores originais preservados e cálculos em centavos;
- hierarquia por classificação estrutural e tipo sintético;
- análise de natureza exclusivamente pelo saldo do Balancete, com exceções documentadas;
- conciliação por conta e competência com convenções de sinal verificadas;
- captura de resultado explícito e recomposição assinada, incluindo deduções e estornos;
- tabela de revisão e alertas que não afirmam irregularidade;
- gráfico de saldos analíticos com nomes de contas no eixo categórico;
- erros amigáveis, preservação do relatório anterior e renderização segura de nomes;
- suíte Vitest, smoke no Chromium, build Vite e lockfile de dependências.

## Migração do aplicativo publicado

A versão pública foi auditada em replay local dos arquivos capturados em
06/10/2026. O inventário, evidências, defeitos reproduzidos e checklist de
paridade estão em [MIGRATION_PARITY.md](MIGRATION_PARITY.md). O shell Pro agora
é a entrada da aplicação e reaproveita os módulos da Fase 1.

O leitor também foi validado com os anexos XLSX fornecidos pelo usuário.
A [correção de compatibilidade](IMPORT_COMPATIBILITY.md) cobre resíduos
numéricos do Excel, D/C no formato das células, resumos/rodapés, classificações
repetidas e separação entre resultado mensal e acumulado do exercício.

Recursos migrados e validados:

- as sete telas da produção, layout responsivo e painel lateral de conta;
- upload CSV/XLS/XLSX, metadados, estados vazios e erros recuperáveis;
- dashboard, KPIs, composição, maiores saldos com nomes e drill-down, evolução e resultado mensal;
- natureza, contas viradas, redutoras/exceções, pendências e conciliação por competência;
- revisões locais, fechamentos salvos, comparação de períodos, relatório cliente, modo cliente, impressão e Excel;
- proteção de HTML vindo dos arquivos e fonte explícita do dado em cada indicador.

## Limitações conhecidas

- formatos de ERP ainda precisam de fixtures reais anonimizadas;
- inferências sem evidência suficiente continuam marcadas para revisão;
- não há autenticação, banco central, razão contábil ou trilha de auditoria;
- o preview integrado do navegador não pôde ser ativado porque a plataforma não provisionou `NODE_REPL_AUTH_TOKEN`; o mesmo fluxo foi validado em Chromium local com screenshots versionados fora do repositório;
- o build mantém o aviso de bundle acima de 500 kB.

Não houve deploy em produção. A URL da Vercel continua sendo a referência
imutável para comparação.
