# Saldovera v3.0.171 — Buscar no SIEG: notas sem evento também vêm

Base: v3.0.170. Origem: conferência da busca de 01/11 a 19/11/2026 (Longevus) com os zips do portal do SIEG.

- Causa encontrada: com "BaixarEventos" ligado, a API do SIEG só devolve as notas QUE TÊM evento. Conferido nota a nota com o portal: 114 das 140 NF-e e 13 das 99 NFS-e têm evento, exatamente o que a API devolvia.
- A busca agora faz duas passadas por tipo: primeiro as notas (sem eventos), depois os eventos (para os cancelamentos). Arquivo repetido entre as passadas é descartado.
- A busca leva mais tempo (cerca do dobro de pedidos ao SIEG). A trava de segurança subiu para 200 pedidos por busca.
