# Saldovera v3.0.172 — Buscar no SIEG mais rápido

Base: v3.0.171. Origem: a busca de 01/11 a 19/11/2026 (Longevus, 241 notas) levou 11 minutos.

- A busca volta a terminar na página com menos de 50 notas (a "página curta" da v3.0.170 era efeito do filtro de eventos, corrigido na v3.0.171). Poupa um pedido de 30 s em cada passada.
- NFS-e recebida é buscada pelo destinatário; o tomador só é tentado se não vier nada.
- Mesma busca: de 22 pedidos ao SIEG para 15 com emitidas (cerca de 7 min) ou 11 sem emitidas (cerca de 5 min). O limite de 2 pedidos por minuto é do SIEG.
