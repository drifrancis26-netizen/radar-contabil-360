# Ideias guardadas

## Importar DARF / Comprovante de Arrecadação (guardado em 26/10/2026)

Pedido: guia de impostos unificada (ex.: DCTFWeb 10.000 = 8.000 INSS + 2.000 IRRF) paga numa só saída do banco.
Hoje resolvido com **Desmembrar** na Conciliação (manual, soma fecha com o banco ao centavo).

Já implementado e desligado (`dmf-hub/darf_v301.py`, `ATIVO = False`; `DARF_ATIVO` em `assets/conciliar.js`):
- leitura da "Composição do Documento de Arrecadação" (código, principal, multa, juros, total) com prova de totais;
- conta por código de receita + contas de multa e juros, por empresa;
- sugestão "DARF" já desmembrada para a saída do banco de mesmo valor (comprovante: ±3 dias da arrecadação;
  guia: 40 dias antes a 5 dias depois do vencimento); nada é aprovado sozinho.

Para ligar: trocar as duas flags para verdadeiro e rodar `integrated_tests/test_darf_v301.py`.
Antes de liberar: validar com PDFs reais (DARF DCTFWeb, DARF Sicalc e Comprovante de Arrecadação do e-CAC).
