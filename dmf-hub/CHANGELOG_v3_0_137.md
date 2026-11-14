# v3.0.137 — Excluir documentos guardados e Razão grande sem travar

## Documentos guardados (Início da empresa)
- Botão **Excluir** em cada documento e caixas para marcar vários; **Excluir selecionados**.
- Antes de excluir, a tela mostra o que sai junto (decisões de conciliação do extrato, confirmações do confronto,
  modo só financeiro). A exclusão só acontece com confirmação.
- O Plano de Contas em uso (o mais recente) não sai; versões antigas saem. Extrato e financeiro usam a mesma exclusão
  que já existia em Conciliação (mesma trilha). Balancete/Comparativo: o original só sai quando nenhum outro registro o usa.
- A lista mostra todos os documentos ("Mostrar todos"), não só os 12 mais recentes.
- Cada exclusão fica registrada (`documentos_excluidos_v3137`). Nada é lançado nem apagado na Domínio.
- Rotas novas: `POST /api/v5/company/{id}/documents/impacto` e `POST /api/v5/company/{id}/documents/excluir`.
  `GET /documents` ganhou o campo `origem` (aditivo).

## Razão em PDF grande
- Leitura das páginas em blocos, com cada página fechada logo depois (antes ficavam todas na memória), e em paralelo
  com 8 páginas ou mais (até 4 processos). Resultado idêntico à leitura sequencial (testado); falha no paralelo volta
  ao sequencial. Em 2 núcleos: 40 páginas de 8,0 s para 4,5 s; mais núcleos, mais ganho.
- Importação em segundo plano com andamento ("página X de Y", tempo e quanto falta). Pelo link online o Cloudflare
  corta requisições com mais de 100 s; a importação agora não depende disso. A rota antiga continua igual.
- Limite do arquivo de 25 MB para 80 MB.
- Dica: o Razão em Excel (.xls) da Domínio continua muito mais rápido que o PDF (30 mil lançamentos em ~7 s).

## Testes
- `integrated_tests/test_documentos_razao_v3137.py` (8 testes). Suíte: 1134 passaram; as 4 falhas de
  `test_plataforma_v300.py` já existiam antes desta versão (ambiente).
