# v3.0.72.1 — Contas a pagar volta ao cruzamento 1 para 1 (sem "partes"); lote só no financeiro do MV

Problema (Tortarelli, Caixa, fev/2026): saídas do banco apareciam "Desmembradas pelo financeiro" com linhas do contas a
pagar que não eram delas (APLIC AUT −1.855,65 com BIGRAF 6.166,05 + VTE 35,40). Causa: um grupo N:M do mesmo dia
(vários movimentos do banco × vários lançamentos do financeiro) fazia cada movimento herdar TODAS as pessoas do grupo, e
o desmembramento (feito para o SISPAG do MV) era aplicado também ao contas a pagar.

Agora:
- Desmembrar a saída do banco em várias contas só com o financeiro do MV (que identifica o lote SISPAG linha a linha) e
  só quando as linhas somam o valor do banco (até R$ 0,10 de centavos, que ficam na maior parte).
- Contas a pagar (Tortarelli e outros) e planilhas de movimentação: o extrato é a base; o lançamento do financeiro que
  corresponde ao movimento (mesmo valor, 1 para 1, ou títulos do MESMO favorecido pagos juntos) é cruzado; o que não
  tiver correspondência segue só com o movimento do banco.
- Grupo N:M do mesmo dia não vincula mais pessoas a nenhum movimento.
- Lote com soma diferente do banco: não mostra as linhas do financeiro como se fossem do movimento; fica "Sem
  contrapartida" com o motivo.
- Trava final: nenhuma sugestão sai com lançamento que não some exatamente o valor do banco. A aprovação já exigia isso;
  o saldo bancário final continua preservado.

Testes: integrated_tests/test_lote_so_mv_v3072_1.py; os testes do SISPAG do MV (v3.0.66) seguem iguais.
