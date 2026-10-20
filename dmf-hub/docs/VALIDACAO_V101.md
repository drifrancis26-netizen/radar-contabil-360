# Validação da correção bancária v1.0.1

- Comando: `DMF_TEST_DOCUMENTS=<pasta_de_PDFs_externos> pytest -q integrated_tests/test_v101_bank_link.py --disable-warnings`.
- Resultado: **3 testes aprovados**.
- Extratos: Santander agosto (240 movimentos), Santander julho (262 movimentos) e Banco do Brasil julho (142 movimentos).
- API: cadastro sem número, prévia, bloqueio de salvamento, vínculo explícito, revalidação, importação confirmada, prevenção de duplicidade e isolamento entre empresas.
- `node --check assets/v1.js` e `node --check assets/workspace.js` passaram.
- Testes históricos: 3 expectativas antigas foram atualizadas para respeitar o novo fluxo obrigatório de prévia e bloqueio de arquivo com tipo errado.
- Execução completa da suíte histórica não foi confirmada nesta rodada: a execução ultrapassou o tempo do ambiente após avançar por 86 testes. Não interpretar como 100% aprovado.
- PDFs utilizados nos testes NÃO acompanham o ZIP. Não foram salvas movimentações reais em banco entregue.

**Escopo de homologação:** conferir visualmente no Windows e comparar linha a linha os valores, sinais e saldos antes de utilizar para conciliações reais. Nenhum pagamento, baixa ou lançamento automático é produzido.
