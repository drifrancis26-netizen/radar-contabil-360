# v3.0.71.1 — Itaú "Extrato Unificado" com aplicação automática

Problema: o extrato do Itaú Empresas de conta com aplicação automática (linhas "SALDO MOVIMENTAÇÃO CONTA" e
"SALDO APLIC. AUT." depois do "SALDO TOTAL DISPONÍVEL DIA") era bloqueado com "colunas ambíguas".

Agora:
- O saldo da conta corrente é o "SALDO MOVIMENTAÇÃO CONTA": saldo anterior + todos os movimentos tem que fechar com ele, dia a dia.
- O "SALDO TOTAL DISPONÍVEL DIA" (conta + aplicação) também é conferido: saldo anterior + movimentos, sem as transferências
  APL/RES APLIC AUT. E, no mesmo dia, total = conta + aplicação.
- O saldo anterior impresso pode ser o da conta ou o total; a prova que não fechar no 1º dia é ancorada no 1º saldo
  impresso dela, desde que a outra tenha fechado naquele dia, e isso fica escrito nos avisos. Qualquer outra diferença bloqueia.
- O saldo em aplicação automática do último dia aparece nos avisos, para conferir a conta de aplicação no balancete.
- Extratos do Itaú sem aplicação automática: sem mudança.

Testes: integrated_tests/test_itau_aplicacao_automatica_v3071_1.py (PDF sintético no mesmo leiaute). Extrato real de
agosto/2026 (88 lançamentos, 12 de 12 dias conferidos) lido só localmente, não versionado. Bateria universal 84/84.
