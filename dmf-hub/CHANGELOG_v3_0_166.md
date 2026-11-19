# Saldovera v3.0.166 — Santander Empresas: linha "Abertura" da conta nova

Base: v3.0.165.

- O extrato Santander Empresas de uma conta aberta no período imprime a linha "Abertura 0,00 0,00". A leitura era bloqueada por "colunas ambíguas".
- Agora a linha de valor zero de Abertura, Saldo ou Encerramento entra só na prova de saldo e não vira lançamento, com aviso na prévia.
- Qualquer outro lançamento zerado continua bloqueando a leitura.
- Conferido com os dois extratos reais da usuária (16/07–14/09/2026, 215 lançamentos; ago/2026, 76 lançamentos): o saldo fecha linha a linha. O motivo da falha foi esse; o layout não era novo.
- Teste: `test_linha_de_abertura_com_valor_zero_v3166` em `integrated_tests/test_santander_empresas_v1911.py`.
