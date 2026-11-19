# Saldovera v3.0.170 — Buscar no SIEG: a busca não para numa página curta

Base: v3.0.169. Origem: conferência da busca de 01/11 a 19/11/2026 (Longevus) com os zips baixados do portal do SIEG.

- Portal: 140 NF-e, 99 NFS-e e 14 CT-e recebidos. API: 114 NF-e, 13 NFS-e e 2 CT-e.
- Os CT-e estão certos: dos 14, só 2 têm a Longevus como tomadora (nos outros 12, quem paga o frete é o remetente).
- As NFS-e vieram numa página de 13 notas e a busca parava ali, porque esperava páginas de 50. Agora o Skip avança pelo número de notas recebidas e a busca só termina quando o SIEG devolve uma página vazia. Isso custa um pedido a mais por tipo (cerca de 30 s).
- A conferência registra quantas notas vieram em cada página (`por_pagina` no diagnóstico).
- Conferido: os 3 zips do portal importados pelo caminho de sempre trazem 140 NF-e, 99 NFS-e e 2 CT-e. Ficam de fora 12 CT-e de outra tomadora e 1 NFS-e emitida pela própria Longevus.
