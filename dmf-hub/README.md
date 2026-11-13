# Saldovera (DMF Contábil Hub)

Mesa de trabalho do escritório contábil que usa a Domínio: lê extratos (PDF/OFX), financeiros dos clientes e
relatórios da Domínio, concilia com o saldo do banco batendo, sugere contrapartida e histórico e gera o TXT de
importação da Domínio — sempre com aprovação humana. Também revisa (Radar 360, Razão, ECD, Fiscal × Contábil),
apresenta (Demonstrativos) e organiza o escritório (Controle de documentos, Calendário, Carteira).

Aplicação local Python/FastAPI + SQLite com telas em HTML/CSS/JS sem CDN. Versão em produção: ver o topo de
`ATUALIZACAO_LEIA_PRIMEIRO_modelo.txt`.

## Para quem vai mexer no código

- Leia antes: `CLAUDE.md` (regras do projeto), `ARQUITETURA.md` (telas, rotas e leitores), `../AGENTS.md` e
  `../docs/ACCOUNTING_RULES.md`.
- Rodar: `python start.py` (abre em `http://127.0.0.1:8501`). No Windows: `ABRIR_SALDOVERA.bat` (local) ou
  `ABRIR_SALDOVERA_ONLINE.bat` (com login). A pasta de dados vem de `DMF_DATA_DIR`.
- Testes: `python -m pytest -q` (os testes ficam em `integrated_tests/`; alguns pedem PDFs externos via
  `DMF_TEST_DOCUMENTS`). O GitHub Actions roda a suíte a cada push.
- Telas: `python ferramentas/conferir_telas.py` (17 telas em 3 tamanhos, com o servidor de demonstração).
- Pacote de atualização: `python ferramentas/montar_pacote.py <versão> "<nota>" <saída.zip>`; o vigia
  (`vigia_saldovera.py`) instala no escritório. Uma mudança por versão, com teste e commit próprios.

## Regras que não mudam

Não automatizar pagamentos, baixas nem lançamentos; preservar Decimal, sinais, plano por empresa, originais e
aprovação humana; Balancete é fonte de saldo, Comparativo é fonte de movimentos; alertas são pontos de revisão, não
prova. Não subir dados de clientes, `.env`, SQLite nem credenciais.

## Onde está o resto

- `CHANGELOG_v3_0_*.md`: notas das versões 3.0.x (vão no pacote).
- `docs/`: arquitetura, limitações, testes e capturas de tela; `docs/historico/` guarda as notas e scripts das
  versões 0.x a 1.x; `docs/clientes/` regras específicas de clientes.
