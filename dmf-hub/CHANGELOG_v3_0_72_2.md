# v3.0.72.2 — Trava dupla contra "Desmembrar pelo financeiro" com valor diferente do banco

- Motor (`hub_motor_v109._travar_lotes`): as partes do financeiro só ficam no movimento quando somam exatamente o valor
  do banco e quando nenhuma linha do financeiro está em mais de um movimento. Caso contrário o movimento volta para
  "Sem contrapartida", sem linhas do financeiro, e é classificado pelo extrato.
- Tela (`assets/conciliar.js`): o quadro "Desmembrar pelo financeiro" e a lista "N lançamentos" só aparecem se a soma
  das partes fechar com o banco ao centavo. Senão o botão é o "Desmembrar" comum, partindo do valor do banco.
- Caso: Tortarelli, Caixa, 03/02/2026 — ENVIO TEV −4.345,72 e APLIC AUT −1.855,65 mostravam BIGRAF 6.166,05 + VTE 35,40.
- Testes: integrated_tests/test_lote_so_mv_v3072_1.py (+2).
