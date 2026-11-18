# v3.0.161 — Produtos das notas pelo relatório Entradas de Produtos do MV

Junta-se à v3.0.160 (Book com meses escolhidos, Portal do gestor ampliado).

## Controladoria › Imobilizado e composição pelo Razão
- Novo botão na aba Imobilizado: "Importar Entradas de Produtos do MV (PDF)". Lê o relatório "Entradas de Produtos" do SoulMV (R_ENTRADA, PDF com texto ou TXT): documento, fornecedor, data de entrada e, por produto, descrição, unidade, quantidade, unitário e total.
- O botão "produtos" de um lançamento do Razão passa a mostrar os itens do MV quando o XML da nota não está no Saldovera (selo "itens do MV" e data de entrada). O XML continua vencendo quando existe; se o XML com o mesmo número é de outro fornecedor, vale o MV do fornecedor citado no histórico.
- Leitura: descrição em várias linhas, documento que continua na página seguinte (vira um só), lote colado no último valor e desconto ("Vl Real"). Conferido com um relatório real de 86 páginas: 498 produtos e os "Total Produtos" de todos os documentos batem (diferença de 1 centavo em um).
- Reimportar o mesmo período substitui os documentos (chave: número, fornecedor e data de entrada); duas entradas do mesmo documento em datas diferentes ficam as duas e a tela diz quantas.
- Só consulta: não gera lançamento nem muda classificação.
- Rotas: POST/GET /api/v22/company/{empresa}/controladoria/mv-entradas. Tabela nova mv_entradas_v3161 (criada sozinha).
- Teste: integrated_tests/test_mv_entradas_v3161.py (dados fictícios).
