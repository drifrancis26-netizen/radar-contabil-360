# Estado Atual

## Aplicação em produção

https://radar-contabil-360-pro-v2.vercel.app

## Recursos existentes

- upload de Balancete;
- upload de Comparativo de Movimento;
- identificação dinâmica da linha de cabeçalho;
- leitura de XLSX/XLS/CSV;
- dashboard;
- contas sintéticas destacadas;
- pesquisa de contas;
- conta virada baseada no Balancete;
- histórico mensal pelo Comparativo;
- conciliação Balancete × Comparativo;
- painel de pendências;
- workflow de revisão por conta;
- observação/status por conta;
- exceção validada de natureza;
- fechamento salvo no navegador;
- comparação com fechamento anterior;
- relatório cliente;
- exportação Excel;
- modo cliente;
- gráficos Chart.js;
- layout redesenhado no Figma.

## Limitações atuais

- app monolítico;
- parser ainda depende de heurísticas;
- persistência somente em `localStorage`;
- sem autenticação;
- sem banco de dados;
- sem suíte de testes;
- sem fixtures versionadas;
- sem razão contábil;
- sem contas a pagar/receber/estoque auxiliar;
- sem trilha de auditoria;
- CDN/execução no navegador;
- regras de natureza ainda precisam ser mais robustas por plano de contas.

## Prioridade de engenharia

1. estabilizar parser;
2. criar testes;
3. separar motor contábil da interface;
4. preservar UX simples;
5. só depois ampliar funcionalidades.
