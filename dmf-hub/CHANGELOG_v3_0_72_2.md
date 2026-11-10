# v3.0.72.2 — Trava dupla contra "Desmembrar pelo financeiro" com valor diferente do banco

- Motor (`hub_motor_v109._travar_lotes`): as partes do financeiro só ficam no movimento quando somam exatamente o valor
  do banco e quando nenhuma linha do financeiro está em mais de um movimento. Caso contrário o movimento volta para
  "Sem contrapartida", sem linhas do financeiro, e é classificado pelo extrato.
- Tela (`assets/conciliar.js`): o quadro "Desmembrar pelo financeiro" e a lista "N lançamentos" só aparecem se a soma
  das partes fechar com o banco ao centavo. Senão o botão é o "Desmembrar" comum, partindo do valor do banco.
- Caso: Tortarelli, Caixa, 03/02/2026 — ENVIO TEV −4.345,72 e APLIC AUT −1.855,65 mostravam BIGRAF 6.166,05 + VTE 35,40.
- Testes: integrated_tests/test_lote_so_mv_v3072_1.py (+2).

## OFX do Santander com FITID repetido

- O Santander grava o mesmo FITID (e o mesmo CHECKNUM) em transações diferentes: "00027987" em todos os cartões GETNET
  do mês, "00010119" em três pagamentos a fornecedores do mesmo dia. O leitor bloqueava o arquivo inteiro ("FITID
  duplicado"). Agora: mesmo FITID + mesmo CHECKNUM em transações diferentes = lido, com referência própria (FITID#2…);
  FITID igual com CHECKNUM diferente continua bloqueado (caso T031 da bateria); transação idêntica repetida bloqueia.
- Aviso quando o OFX passa do mês (ex.: "JAN26" com 65 movimentos de 01 e 02/02).
- Caso real: EXT_SANT_PITUBA_JAN26.ofx, 802 movimentos, 120 FITID repetidos. Bateria universal 84/84.
- Testes: integrated_tests/test_ofx_santander_fitid_v3072_2.py (3) e test_importador_universal_v201.py (ajustado).
- Transação idêntica no mesmo dia (ex.: dois "PAGAMENTO A FORNECEDORES" de 585,00 em 20/02, mesmo FITID 00010220): o
  Santander não informa o favorecido, então pagamentos diferentes saem iguais. Aceita só quando o arquivo comprova que o
  banco usa o FITID como código (FITID repetido em transações diferentes); a linha vem marcada "conferir" e a importação
  avisa. Em banco com FITID único, transação idêntica continua bloqueada.
