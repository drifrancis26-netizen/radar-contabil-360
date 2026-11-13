# v1.0.8 — Conciliação rápida (tela única) e sugestões residuais

## Por quê
Na v1.0.7 o motor já acertava 85% dos movimentos com os dados reais de julho, mas
chegar ao resultado exigia 7 etapas e 8 abas, e havia falhas que confundiam:
- "Confirmar e salvar" do financeiro ficava ativo antes de a leitura terminar
  (~8 s): clicar nesse intervalo não salvava nada e não mostrava erro.
- Após salvar o extrato, a lista continuava em "0 arquivos salvos".
- Salvar a conta bancária disparava duas vezes: aparecia "já cadastrada" (409).
- Com uma única conta, um extrato e um financeiro, nada vinha pré-selecionado.
- Valores sem formato brasileiro ("-47419.97", "-7.4") e título cortado pelo cabeçalho.

## Novo
- **Tela `/conciliar`** (atalho "Conciliação rápida" no workspace): empresa e conta
  já selecionadas, importação do extrato e do financeiro com prévia automática,
  "Salvar" só habilita após a leitura e a conferência (sem envio duplo), e a
  conciliação roda sozinha quando os dois arquivos existem.
- **Fechamento do mês**: líquido do banco × líquido do financeiro, diferença e a
  ponte que a explica (centavos sugeridos + pendências).
- **Sugestões residuais** (`reconciliation_residual_v108.py`, somente leitura) sobre o
  que sobra sem par: `DIFERENCA_CENTAVOS` (mesmo dia e sinal, até R$ 0,10) e
  `SOMA_NO_DIA` (vários movimentos = vários lançamentos no mesmo dia). Empate entre
  soluções que disputam a mesma linha não é sugerido. Diferença nunca é ajustada.
- Pendências separadas por lado e agrupadas (Entradas, Saídas, Transferências,
  Tarifas) com subtotais; busca; exportação CSV; confirmação em lote só de pares
  fortes, com justificativa gravada na auditoria v1.0.7.

## Resultado com os PDFs reais de julho (Grãos da Terra, Santander)
| | v1.0.7 | v1.0.8 |
|---|---|---|
| Movimentos do banco com sugestão | 223 + 10 N:1 (88,9%) | 261 de 262 (99,6%) |
| Pendências (banco + financeiro) | 40 | 1 (Pix de R$ 0,01) |
| Diferença do mês (−0,03) | sem explicação | explicada: −0,02 centavos de tarifas/guias + −0,01 pendente |

## Inalterado
Regras 1:1/N:1, decisões v1.0.7, tabelas e tela antiga continuam iguais; a resposta
de `/api/v10/.../review` só ganhou a chave `residual`. Nada aprova, baixa ou lança.

## Testes
`integrated_tests/test_v108_residual.py` (9 testes). Suíte: 119 passaram, 27 ignorados
(dependem de PDFs reais externos). Incluído `exemplos/teste_pdf_vazio_sem_dados.pdf`,
que faltava no ZIP da v1.0.7 e fazia 2 testes falharem.
