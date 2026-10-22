# Orientações para trabalhar no DMF Hub

Leia ../AGENTS.md, ../docs/ACCOUNTING_RULES.md, ../docs/DMF_HUB_CURRENT_STATE.md e LEIA_PRIMEIRO_v1_0_4.md / LEIA_PRIMEIRO_v1_0_5.md.

Este diretório é o DMF Contábil Hub v1.0.5, Python/FastAPI/SQLite com frontend HTML/CSS/JS local. O projeto Vite na raiz é anterior e independente. Não substitua a persistência SQLite por localStorage nem aplique ao Hub a antiga instrução de não introduzir banco: o banco local já existe.

- Não automatizar pagamentos, baixas ou lançamentos.
- Preservar Decimal, sinais, plano por empresa, originais e aprovação humana.
- Balancete é fonte de saldo; Comparativo é fonte de movimentos.
- Alertas e candidatos são pontos para revisão, não prova de erro/pagamento.
- Sem migração para React ou reescrita completa sem justificativa.
- Antes de corrigir, reproduza o problema; faça uma mudança por vez com teste e rollback por commit.
- Trabalhe em branch de melhoria e descreva os testes/limitações no PR.
- Execute testes a partir deste diretório: python -m pytest -q. Alguns exigem PDFs externos via DMF_TEST_DOCUMENTS.
- Não subir dados empresariais, arquivos .env, SQLite ou credenciais.
- Não confundir logs da RC1/v1.0.2 com aprovação atual da v1.0.5.

Entradas principais: start.py, server.py, workspace.html. Mapa de telas, rotas e leitores: ARQUITETURA.md. Leia as rotas e testes antes de alterar contratos. A importação inicial no Git preservou os fontes; não representa homologação integral.
