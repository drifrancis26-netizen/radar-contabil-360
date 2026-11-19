# Saldovera v3.0.179 — Extrato: só a prova de saldo bloqueia; movimento e acabamento em todas as telas

Base: v3.0.178. Origem: pedidos do Francis em 19/11/2026.

## Extrato bancário
- **Regra nova: o que bloqueia é o saldo não fechar.** Quando o extrato traz saldo linha a linha (ou por dia) e ele fecha, o resto vira ATENÇÃO na prévia e quem decide é o usuário:
  - Santander Empresas: linha não entendida, linha com valor zero, trecho de histórico solto, sinal do Pix diferente do esperado e datas fora de ordem.
  - Itaú: linha não entendida, desde que o extrato traga o saldo anterior e os saldos diários fechem.
  - Bradesco: linha não entendida (se ela tinha valor, o saldo da linha seguinte não fecha e aí bloqueia).
- Continua bloqueando: saldo que não fecha; total impresso diferente do lido (Bradesco); extrato sem nenhuma movimentação reconhecida; PDF que mistura contas; e os leitores que não têm saldo para provar (Santander pessoa física antigo), porque ali não há como garantir que nada faltou.
- Conta, agência, banco e titular diferentes do cadastro já eram aviso com confirmação desde a v3.0.113 e continuam assim.

## Visual (todas as telas que usam a casca do Saldovera)
- Troca de tela com transição suave; entrada do conteúdo em sequência.
- Botões com leve elevação ao passar o mouse e resposta ao clique; foco visível padronizado em botões, links e campos.
- Avisos, janelas e seções que abrem com animação curta; linhas de tabela com realce suave; barras de rolagem finas.
- Quem configurou "reduzir movimento" no computador não vê animação. Nada muda de tamanho ou de lugar.
