# Saldovera v3.0.65 — Contas a pagar por vencimento e zip com vários meses (Tortareli)

## Problema
O leitor de "Contas a pagar por plano de contas (analítico)" só aceitava o relatório emitido por data de
PAGAMENTO e só com "Situação: pago". Dos 9 relatórios enviados (jan–set/2026), 7 foram emitidos por VENCIMENTO com
"previsão, em aberto, pago" e eram recusados; o de março também quebrava num título com o nº colado no credor
("CARRO1…DETRAN", sem espaço).

## O que mudou
- financeiro_v326: aceita filtro "Vencimento" e as situações previsão/em aberto (entram na prova dos totais e ficam
  de fora como pagamento, listadas); título pago sem data de pagamento bloqueia; nº colado no credor é lido.
  Arquivo por vencimento sozinho: entram só os pagos dentro do mês, com aviso do que ficou fora.
- Zip com vários relatórios (`ler_pacote`/`resultado_pacote`): cada PDF é lido e provado sozinho (um que não confere
  bloqueia o zip), os pagamentos são juntados sem repetir e separados pelo MÊS DO PAGAMENTO — uma parte por mês no
  "Importar arquivos do mês". Cada mês diz se é completo (relatório por pagamento) ou montado por vencimento e quais
  vencimentos vizinhos faltam no zip.
- Lote: com uma só conta bancária cadastrada, ela é sugerida para o relatório sem conta (confira).
- Telas de importação aceitam .zip.

## Conferência com os arquivos reais (só local)
9/9 PDFs conferem com o total impresso; 7.162 pagamentos em 9 meses; 22 repetidos entre relatórios entraram uma vez;
R$ 4.877,66 pagos em meses sem relatório (dez/2025, out/2026) ficaram de fora. Leitura do zip: ~35 s.

## Testes
integrated_tests/test_contas_pagar_zip_v365.py (5). Suite: mesmas 5 falhas antigas de folha/líquidos (ambiente).
