# v3.0.139 — Conciliação: canal de pagamento agrupa pela pessoa; contas parecidas e conta nova na escolha de conta

## Canal de pagamento (SISPAG, PIX, pagamento de título…) com pessoas diferentes
- O Saldovera percebe, pelos próprios dados do extrato, quando o começo do histórico é só o canal do pagamento
  (mesmas 2 primeiras palavras com pelo menos 3 pessoas diferentes e uma pessoa a cada 3 lançamentos). Nenhum banco
  ou palavra fixa no código.
- Nesses, o agrupamento é por quem recebe (o nome depois do " - ", sem CPF/CNPJ na frente), não pelo canal: acabou o
  grupo "SISPAG DIVERSOS PAG TIT" com 268 lançamentos de fornecedores diferentes.
- "Usar a mesma conta nos parecidos" oferece só os lançamentos da mesma pessoa e a regra vira "usar sempre esta conta
  para <pessoa> (fornecedor/cliente)", nunca "histórico contendo SISPAG DIVERSOS".
- O quadro de naturezas não sugere mais conta para o canal.

## Escolha de conta (Conciliação)
- Nada com o texto inteiro (ex.: o nome completo do extrato): mostra as contas **parecidas** pelas palavras que
  distinguem o nome (sem LTDA, COMÉRCIO, SISPAG…), com o aviso "Nenhuma conta com …. Parecidas pelo nome".
- Nenhuma parecida: "Nenhuma conta parecida no plano" e **+ Criar conta nova "<nome>"** em destaque. A janela de conta
  nova (a mesma das Provisões) já vem com a descrição; ao criar, a conta entra no campo da linha.
- Campo vazio numa linha: atalho "Procurar pelo nome: <pessoa>".
- Corrigido: criar conta nova a partir da Conciliação dava erro depois de gravar (a página tem outra lista "contas").
- Rota `GET /api/v3/company/{id}/plan/search` ganhou o campo `modo` (texto | parecidas | nenhuma), aditivo.

## Testes
- `integrated_tests/test_contas_parecidas_v3139.py` (3). Suíte: 1137 passaram; as 4 de `test_plataforma_v300.py` já falhavam.
