# v1.0.7 — 2026-10-20

- UI de confronto com abas, evidências, paginação e confirmação humana individual/em lote.
- Endpoint read-only de classificação `GET /api/v10/company/{cid}/review`; exportação CSV auditável.
- Endpoint de decisões do operador com CSRF, fingerprint, isolamento por empresa, integridade 1:1 e log aditivo; não gera baixas.
- Leitor exclusivo de Acompanhamento de Entradas/ Saídas do Domínio, com total e CNPJ validados e registro de colunas sobrepostas.
- Prévia e salvamento fiscal por SHA confirmado, persistência do original por empresa.
- Acompanhamento de Saídas bloqueado para salvamento até layout real ser homologado.
- SIEG online permanece desligado; as cinco atualizações PR2–6 e agrupamentos N:1 são preservadas.
