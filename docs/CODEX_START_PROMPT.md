# Prompt inicial recomendado para o Codex

Você está trabalhando no projeto **Radar Contábil 360**.

Leia primeiro:
- `AGENTS.md`
- `docs/ACCOUNTING_RULES.md`
- `docs/CURRENT_STATE.md`
- `docs/UPGRADE_PLAN.md`

Objetivo da primeira etapa:

1. Audite a estrutura atual do repositório.
2. Crie uma arquitetura modular em Vite/JavaScript sem alterar o comportamento contábil.
3. Implemente testes antes de refatorar regras críticas.
4. Preserve:
   - Balancete = fonte principal de saldos/natureza/conta virada;
   - Comparativo = histórico/evolução/conciliação.
5. Não introduza login ou banco de dados.
6. Não exponha parametrizações técnicas desnecessárias.
7. Corrija qualquer cálculo de resultado que use módulo dos valores de forma indevida.
8. Garanta que o gráfico de maiores saldos exiba nomes das contas no eixo categórico.
9. Crie tratamento de erro robusto para upload.
10. Documente cada mudança relevante.

Primeiro entregue um diagnóstico técnico e um plano de refatoração incremental. Depois implemente a Fase 1 com testes.
