# Saldovera v3.0.169 — Buscar no SIEG: conferência detalhada e NFS-e pelas duas pontas

Base: v3.0.168. Origem: busca real de 01/11 a 19/11/2026 com 262 arquivos e só 129 notas lidas.

- A conferência mostra cada busca feita ao SIEG com o filtro usado (empresa destinatária, tomadora ou emitente) e separa **notas** de **eventos** (ciência, manifestação, carta de correção, cancelamento). Os eventos não são notas: por isso 262 arquivos podem virar 129 notas.
- Quando uma busca volta vazia, a tela mostra o que o SIEG respondeu.
- NFS-e recebida passa a ser buscada sempre pelo tomador **e** pelo destinatário (antes, só pelo destinatário se o tomador viesse vazio). O arquivo repetido entre as duas buscas é descartado.
- O resumo da última busca fica em `diagnostico/sieg_ultima_busca.json` (só contagens e respostas do SIEG; sem XML e sem chave), para o suporte conferir.
