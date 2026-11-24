# Saldovera v3.0.198 — Produtos e serviço da nota também nas visões

Base: v3.0.197. Pedido do Francis (24/11/2026): na visão nova, o botão "produtos" dos lançamentos não mostrava os itens
nem a descrição do serviço ("não encontrada nos XML nem nas Entradas de Produtos do MV importadas").

- Os XML das notas e o relatório Entradas de Produtos do MV são documentos da empresa e ficam na visão principal. Agora,
  numa visão, quando a nota não está nos documentos da própria visão, o Saldovera procura na principal. A nota aparece
  com o selo **"da visão principal"**.
- Vale para a Controladoria (lançamentos da conta e Imobilizado). Nada é copiado nem gravado: é só consulta.
- Teste novo em `integrated_tests/test_visoes_v3196.py`.
