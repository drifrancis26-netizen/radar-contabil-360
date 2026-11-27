# Saldovera v3.0.203 — logo da empresa no Book de Resultados

Base: v3.0.202. Pedido do Francis: pôr o logo do cliente no Book de Resultados da Controladoria, de forma que pareça parte do desenho.

## Novo
- **Logo por empresa.** Em Controladoria › Mais › "Logo da empresa no Book" envia-se um PNG ou JPEG (até 600 KB). Fica guardado na
  pasta de dados, por empresa; "Remover o logo do Book" volta ao padrão. Empresa sem logo: o Book sai exatamente como antes.
- **Onde aparece.** Na capa, dentro do círculo dos anéis (o arco âmbar passa a contornar o logo). Nas páginas, pequeno, no pé do
  trilho lateral, abaixo do número e do nome da seção.

## Limites
- O Book aberto pelo Portal do cliente ainda não leva o logo.
- O logo é mostrado em círculo: imagem quadrada com o desenho centralizado fica melhor.

## Testes
`integrated_tests/test_logo_empresa_v3203.py` e a bateria inteira.
