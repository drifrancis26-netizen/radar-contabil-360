# Plano de Upgrade

## Fase 1 — Estabilização
- criar fixtures anonimizadas de Balancete e Comparativo;
- testes de parser;
- testes de hierarquia;
- testes de conta virada;
- testes de conciliação;
- testes do resultado mensal;
- tratamento de erro amigável.

## Fase 2 — Modularização
Estrutura sugerida:

```
src/
  core/
    parser/
    accounting/
    reconciliation/
    analytics/
  ui/
  storage/
  export/
tests/
fixtures/
```

## Fase 3 — Experiência
- loading states;
- progresso do processamento;
- empty states;
- melhor acessibilidade;
- ícones consistentes;
- tooltips explicativos;
- dashboard com drill-down;
- tela de pendências orientada a ação.

## Fase 4 — Análise
- variações relevantes automáticas;
- conta sem movimento;
- conta nova/descontinuada;
- mudança de sinal;
- análise por grupo;
- score explicável;
- resumo executivo baseado em fatos calculados.

## Fase 5 — Novas fontes
- Razão;
- Contas a Pagar;
- Contas a Receber;
- Estoque;
- DRE;
- Bancos.

## Fase 6 — Plataforma
Somente quando solicitado:
- login;
- banco de dados;
- multiusuário;
- permissões;
- trilha de auditoria;
- LGPD e retenção;
- armazenamento centralizado.

## Não fazer agora
- adicionar login sem pedido;
- expor parâmetros técnicos ao usuário;
- reescrever tudo de uma vez;
- chamar alerta automático de erro confirmado.
