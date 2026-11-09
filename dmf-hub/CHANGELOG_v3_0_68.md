# Saldovera v3.0.68 — um relatório financeiro para várias contas bancárias

## Problema
O contas a pagar da Tortareli não diz de qual banco saiu cada pagamento, mas cobre mais de uma conta. Cada financeiro
só podia ser ligado a UMA conta: na conciliação da conta A, os pagamentos feitos pela conta B apareciam como
"só no financeiro".

## O que mudou
- financeiro_compartilhado_v368 (novo): o financeiro pode ter `bank_ids` (contas escolhidas pelo operador, com
  confirmação). Ao conciliar a conta A, as linhas que casaram com o extrato de OUTRA conta ligada (par de mesma data e
  valor, revisão, grupo, resíduo vinculado ou par CONFIRMADO lá; par REJEITADO não conta) saem do confronto de A — sem
  mudar a posição das linhas, então decisões antigas continuam valendo. Se A também tem movimento de mesma data e valor,
  a linha fica nas duas ("em dúvida"). O que não casou com nenhum extrato continua em Pendências. Extrato de outra conta
  que falta no período é avisado.
- hub_review_v107: aceita extrato de qualquer conta ligada ao financeiro; aplica a separação acima.
- Importação: "Importar arquivos do mês" tem "Todas as contas (relatório sem banco)" para financeiro; reimportar o mesmo
  arquivo para várias contas atualiza as contas do já salvo. Rota POST /api/v22/company/{id}/financeiro/{fonte}/contas
  (Gerente MAX, que traz a conta impressa, continua de uma conta só).
- Conciliação: no quadro do financeiro, "Usado em N contas · Alterar contas" (diálogo com as contas e confirmação);
  aviso com quantos lançamentos foram para outra conta, quantos ficaram sem par em nenhuma e qual extrato falta.

## Testes
integrated_tests/test_financeiro_compartilhado_v368.py (5): divisão por conta, linha em dúvida nas duas, extrato que
falta, par rejeitado/confirmado, financeiro de uma conta igual a antes. Suite: mesmas 5 falhas antigas de ambiente.
