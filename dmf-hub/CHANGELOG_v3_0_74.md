# v3.0.74 — Layout novo: pedido de adaptação, aprovação no Saldovera e instalação pelo vigia

- Importação que falha por layout (não por operação: conta errada, arquivo truncado, duplicado…) abre um pedido em
  `<dados>/diagnostico/fila_layouts/` e a mensagem ao usuário diz que o arquivo foi enviado para adaptação.
- A rotina de adaptação (tarefa agendada, ferramentas/ROTINA_LAYOUTS.md) escreve o leitor, testa e deixa o pacote em
  `atualizacao/pendentes/`. O administrador vê no topo das telas "Layout novo pronto" com Aprovar / Recusar.
- O vigia instala na hora quando aprovado; sem resposta em 30 minutos, instala sozinho; recusado, arquiva. Depois marca o
  pedido "aplicado" e quem importou vê "O Saldovera já lê o arquivo X: atualize a página e importe de novo".
- ferramentas/montar_pacote.py: o pacote passa a sair do repositório (mesmo conteúdo dos pacotes manuais).
