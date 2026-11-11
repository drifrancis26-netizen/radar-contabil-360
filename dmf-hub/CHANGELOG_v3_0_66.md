# Saldovera v3.0.66 — SISPAG desmembrado pelo financeiro (uma conta por lançamento)

## Problema
A v3.0.64 só MOSTRAVA quem recebeu dentro do SISPAG; a conta continuava sendo uma só para o lote inteiro, e uma regra
("FOLHA") que casava com UMA das linhas mandava o SISPAG todo para a conta da folha. Um SISPAG junta pagamentos de
naturezas diferentes (fornecedor, folha, ajuste...), então não pode ter uma contrapartida só.

## O que mudou
- Motor (hub_motor_v109): toda saída do banco ligada a 2+ linhas do financeiro tem cada linha classificada SOZINHA
  pelo mesmo motor (fornecedor pelas notas da Domínio/SPED/provisões, regras, memória).
- fornecedores_pagos_v364.desmembrar_lotes (substitui aplicar_lotes): o movimento vira um lançamento por linha do
  financeiro, cada um com a sua conta e histórico (pessoa + documento), sempre contra o banco. Todas com conta →
  sugestão "Desmembrado pelo financeiro" (aprovar gera N linhas). Alguma sem conta → pendente, cada linha guarda a
  sua sugestão e o operador completa só o que falta. Mesma conta em tudo → um lançamento. Centavos de diferença do
  banco vão na maior parte; diferença maior não sugere. Camadas GRUPO/TRANSFERÊNCIA e lançamentos aprovados não mudam.
- Conciliação: a lista mostra nome, valor, operação, situação da nota e a conta de cada linha; botão "Completar contas"
  abre o Desmembrar já preenchido (uma parte por linha, com quem recebeu e o motivo); a célula de conta mostra
  "N lançamentos · k sem conta"; o lote não recebe "conta do grupo" na visão agrupada.

## Testes
test_fornecedores_pagos_v364.py: 22 (classificação real por linha: fornecedor por provisão, regra FOLHA só na linha
da folha, ajuste sem favorecido pendente). Suite: mesmas 5 falhas antigas de ambiente.
