# Saldovera v3.0.168 — SIEG: período por dia, notas emitidas na Conciliação, chave só do escritório

Base: v3.0.167. Origem: conferência pedida pelo Francis (19/11/2026) comparando a tela do SIEG com a das Provisões.

- **Chave por escritório, sem vazar.** Empresa que pertence a um escritório usa só a chave do SIEG daquele escritório. A chave geral (salva antes de existir escritório) passa a valer só para empresa sem escritório. Na tela aparece o botão "Usar a chave já salva só neste escritório", que move a chave geral para o escritório (ela deixa de ser geral). A chave continua guardada no computador (não precisa colar de novo) e nunca volta para a tela.
- **Período por dia.** O "Mês de emissão" virou "De / Até" (datas). Até 1 ano por busca. Vem preenchido com o mês da tela.
- **NFS-e recebida pelo tomador.** A busca de NFS-e recebidas passa a filtrar pelo CNPJ do tomador (CnpjTom); se o SIEG não devolver nada assim, tenta pelo destinatário. Antes filtrava só pelo destinatário e podia não trazer nenhuma NFS-e.
- **Notas emitidas (opcional).** A caixa "Baixar também as notas emitidas" traz NF-e, NFS-e e NFC-e emitidas pela empresa. Elas NÃO entram nas Provisões: ficam guardadas para a Conciliação reconhecer o cliente de um recebimento (nome, CNPJ/CPF, número, data, valor), como o relatório de Saídas da Domínio. Nota cancelada (evento no pacote), devolução e nota de outra emitente ficam fora.
- **Conferência por tipo.** Ao terminar, a tela mostra quantos arquivos vieram de cada tipo (Recebidas NF-e, NFS-e, CT-e; Emitidas NF-e, NFS-e, NFC-e), para comparar com a Visão geral do SIEG. Se a busca parar no limite de segurança, avisa para dividir o período.
- Nada é lançado nem baixado no financeiro: as notas só identificam.
