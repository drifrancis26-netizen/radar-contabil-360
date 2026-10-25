# Regras de contabilidade e segurança a preservar

1. **Identidade primeiro:** banco, COMPE, conta completa, agência, titular e raiz/estabelecimento CNPJ quando presente. Filial não é autorização para misturar contas.
2. **Integridade por movimento:** a data real, o sinal, o histórico e o valor devem vir do documento. Saldos e subtotais não são movimentos.
3. **Fechamento aritmético:** `saldo_inicial + entradas - saídas = saldo_final`. Confronte também saldos de cada linha ou dia quando disponíveis. Se a prova falha, não inventar ajuste.
4. **Deduplicação cuidadosa:** mesmo valor e data podem ser duas operações; FITID repetido e inconsistente devem acionar alerta.
5. **Documento financeiro não é extrato:** a quitação precisa de fonte independente. Valores de provisões/títulos pendentes não entram como pagamento confirmado.
6. **Salários em lote:** 1:N só como sugestão, exigindo soma exata e evidência de folha/lote. Não converter funcionário individual em fornecedor genérico sem base.
7. **Transferência/aplicação/resgate:** classificar sua natureza apenas quando comprovada; principal de aplicação não vira receita.
8. **Vários períodos:** não marcar todos os meses de um intervalo como documentados se o relatório não demonstrar cobertura ou competência em cada mês.
9. **Exportações seguras:** textos iniciados em `=`, `+`, `-`, `@` devem ser sanitizados ao produzir CSV/planilhas, evitando interpretação como fórmulas.
10. **Erros explicáveis:** mostrar linha/página de origem, natureza da ambiguidade, impacto numérico e ação humana necessária.
11. **Aprendizado sem IA:** layouts aprovados e versionados passam a ser reaplicados deterministicamente; se o banco alterar o formato, detectar a incompatibilidade em vez de ler errado.
12. **Zero efeitos colaterais em teste:** nenhuma criação de lançamentos Domínio, baixa, aprovação, exclusão ou alteração de base real.

## Casos de conciliação relacionados

`GABARITO/conciliacao_setembro_2026.json` contém movimentos do banco e financeiro separados, sugestões 1:1, 1:N (salários) e N:1 (pagamentos agrupados), além de oito movimentos do banco sem correspondência financeira. As associações são **candidatos**, não aprovações.

Repetições intencionais em alguns documentos devem ser preservadas até o sistema distinguir duplicidade de operações genuinamente diferentes.
