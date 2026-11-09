# Saldovera v3.0.69 — extratos da Tortareli (BB, Banco do Nordeste, Santander) e zip no "Importar arquivos do mês"

## Conferência dos 5 extratos de jan/2026 (só local)
| Extrato | Antes | Agora |
|---|---|---|
| Bradesco | lia | lê (49, saldo conferido) |
| CAIXA | lia | lê (272, saldo conferido) |
| Banco do Brasil (Consultas › Extrato de conta corrente) | confundido com balancete | lê (476, 22 saldos impressos conferidos) |
| Banco do Nordeste (Extrato no período) | não reconhecido | lê (82, saldo de cada linha conferido) |
| Santander (Internet Banking, Documento/Saldo) | bloqueado | lê e confere, mas ESTE arquivo está cortado: 500 lançamentos, vai só até 23/01 |

## O que mudou
- extratos_v369 (novo): três leitores com prova de saldo (saldo anterior + lançamentos = cada saldo impresso);
  linha com data e valor fora do layout bloqueia. BB: nome do favorecido da linha de baixo, BB Rende Fácil como
  lançamento, titular abreviado pelo banco identificado por agência + conta (prévia de conta sem número: 1ª palavra
  igual à razão social, vínculo confirmado pelo operador). BNB: histórico centrado (linhas acima e abaixo do valor);
  "Detalhamento do Saldo" (saldo do dia da emissão) não entra. Santander: corte em 500 lançamentos antes do fim do
  período é BLOQUEADO; `juntar` emenda partes da mesma conta pelo saldo (dias da parte seguinte entram inteiros;
  saldo da anterior na véspera = saldo anterior da seguinte; parte cortada exige a seguinte começando no dia do corte).
- Zip: no "Importar arquivos do mês" (e solto no quadro do extrato/financeiro) o zip é aberto e vira os arquivos
  soltos, na ordem do zip — contas a pagar ficam juntos (pacote por mês de pagamento) e partes do extrato da mesma
  conta ficam juntas (emendadas). Limites: 60 arquivos, 120 MB descompactado.
- bank_adapters.validate_identity: Banco do Nordeste reconhecido pelo nome ("NORDESTE"/"BNB").

## Testes
integrated_tests/test_extratos_v369.py (8). Suite: mesmas 5 falhas antigas de ambiente.
