# Saldovera v3.0.64 — SISPAG aberto por fornecedor e Fornecedores: pago × em aberto

## Problema
No extrato do Itaú as saídas aparecem como "SISPAG DIVERSOS" (lote de vários pagamentos). O relatório financeiro do MV
(SOULMV · Extrato Bancário Conciliado) já tem o favorecido, mas dentro do histórico ("REF. A COMPRA/SERV. DE NOXTEC
SERVICOS LTDA 21660", "CONTA DE ADIANTAMENTO DE ... 27"). O motor procurava a pessoa só nas notas da Domínio: o lote
ficava "Pessoa não consta nas notas", ou ia inteiro para Fornecedores pelo primeiro nome achado — mesmo com um
"AJUSTES FINANCEIROS (-) 65.000,00" sem favorecido dentro dele.

## O que mudou
- mv_extrato_v301: `separar_historico` / `completar_mv` — favorecido, operação (pagamento, adiantamento, reembolso,
  folha, imposto, tarifa, rendimento, aporte, ajuste), referência do MV e CPF/CNPJ colado no nome. Vale também para
  financeiros já importados (aplicado ao calcular). Descrição curta ("PAGTO REF 21660"); o texto do MV fica em historico_mv.
- fornecedores_pagos_v364 (novo):
  - `provisoes`: notas do XML (sem ignoradas/canceladas) + notas do relatório de entradas do MV.
  - O motor da conciliação passa a reconhecer fornecedores também pelas provisões (6 meses antes do período).
  - `aplicar_lotes`: saída do banco ligada a 2+ linhas do MV mostra "Quem recebeu" (favorecido, operação, valor, nota).
    Só sugere conta quando TODAS as partes têm nota provisionada; com conta igual, um lançamento; com contas diferentes
    (fornecedor com conta analítica cadastrada), já desmembrado contra o banco. Centavos de diferença do banco ficam na
    maior parte; diferença maior não sugere. Com qualquer parte sem nota (adiantamento, ajuste, folha), fica pendente
    e o motivo diz quais.
  - `cruzar`: pago × em aberto por fornecedor — valor igual ao líquido, diferença de até R$ 0,10, parcela, soma do
    fornecedor; "nota provável" (até 5%) só como dica. Notas de meses anteriores sem pagamento agora não são afirmadas
    como abertas. Vencimento passado sem pagamento é destacado.
  - Rotas GET /api/v22/company/{id}/fornecedores/pagos-abertos e .xlsx (abas Notas, Pagamentos, Resumo).
- Conciliação: composição do lote embaixo do movimento, busca pelo nome do fornecedor dentro do lote, aviso
  "Fornecedores também identificados pelas Provisões" e botão "Pago × em aberto".

## Conferência com dados reais (agosto/2026, só local)
Relatório do MV (70 linhas) + XML do SIEG: 40 pagamentos com favorecido, 1 estorno do MV ignorado (SÓLIDES);
os 3 SISPAG de 31/08 e 18/08 abrem nas linhas certas (75.584,00 = 5.500 + 2.585 + 65.000 ajuste + 2.499 folha).
NOXTEC 9.385,00 casa com a nota de 9.384,98 (diferença de centavos mostrada).

## Testes
integrated_tests/test_fornecedores_pagos_v364.py (21) e test_mv_extrato_v301.py atualizado. Nada é aprovado,
baixado ou lançado sozinho.
