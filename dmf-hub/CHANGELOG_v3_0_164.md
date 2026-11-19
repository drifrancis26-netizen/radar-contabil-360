# Saldovera v3.0.164 — Buscar no SIEG

Base: v3.0.163.

- **Provisões › XML › Buscar no SIEG.** Baixa do SIEG as NF-e, NFS-e e CT-e do mês emitidas contra o CNPJ da empresa e grava pelo mesmo caminho da importação de XML: só as notas em que ela é tomadora, sem duplicar. Roda em segundo plano, com andamento. Nada é lançado.
- **Contrato** conferido na documentação oficial (integracoes.sieg.com › API SIEG para Clientes SIEG) em 18/11/2026:
  - `POST /api/v1/create-jwt` com `X-Access-Mode: direct`; o token vale 24 h;
  - `POST /api/v1/baixar-xmls` com `Authorization: Bearer` e `X-API-Key`;
  - 50 XML por pedido e 2 pedidos por minuto por chave (HTTP 429 ao exceder; o Saldovera espera e tenta de novo).
- **Chave API.** O usuário cola a chave na própria tela. Ela fica só neste computador (pasta de dados, fora do Git), não volta para a tela (só os 4 últimos caracteres) e pode ser apagada. No modo servidor, só administrador grava.
- **Limite honesto.** O formato da resposta foi programado para os dois que a documentação descreve (lista de XML em Base64 e zip em Base64). A primeira busca real, com a chave do escritório, é a validação final.
- Teste: `integrated_tests/test_sieg_v3164.py` (SIEG simulado).
