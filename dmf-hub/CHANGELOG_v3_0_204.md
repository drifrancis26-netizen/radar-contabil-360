# Saldovera v3.0.204 — logo da empresa em todas as telas

Base: v3.0.203. Pedido do Francis: o logo do cliente também na "capa" da empresa e em todas as telas.

## Novo
- **Barra de cima:** a empresa com logo mostra o logo ao lado do nome, em todas as telas.
- **Lista de empresas:** o logo entra no lugar das iniciais.
- **Visões:** a visão de uma empresa usa o logo da empresa principal quando não tem um próprio (vale também para o Book).
- Rota `GET /api/v22/logos` diz quais empresas têm logo. Empresa sem logo: nada muda.

## Testes
`integrated_tests/test_logo_empresa_v3203.py` e a bateria inteira.
