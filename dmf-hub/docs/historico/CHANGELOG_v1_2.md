# v1.2 — Entrada por empresa, navegação no topo, Demonstrativos (DRE) e gestão de relatórios

## Fluxo de entrada
- **`/` é a lista de empresas**: busca por nome/CNPJ, regime, plano de contas e última atividade
  de cada uma; **Nova empresa** (CNPJ com busca opcional na BrasilAPI, razão social, regime,
  código na Domínio) cadastra e já entra. Backup de todas as empresas fica aqui.
- **"Entrar" leva ao painel da empresa** (`/empresa?c=…`): situação numa frase, ferramentas com
  status, base de cadastro e documentos. Dentro da empresa não há cadastro de empresa nem troca
  de empresa: o caminho é **← Empresas**, de volta à lista.
- Conciliação não oferece mais "+ Cadastrar nova empresa"; sem empresas, volta para a lista.

## Navegação: barra lateral removida
A lateral repetia os mesmos 4 links e tomava 232 px de todas as telas. Com a entrada por
empresa, ela virou uma **barra superior de tinta** (`assets/nav.js`): marca · ← Empresas ·
nome da empresa · Painel, Conciliação, Radar 360, Demonstrativos, Fiscal × Contábil. A largura
toda fica para o conteúdo (DRE, tabelas da conciliação, gráficos do Radar).

## Demonstrativos contábeis — DRE (`/demonstrativos`, `demonstrativos_v1.py`, `/api/v13`)
- Estrutura conforme a **Lei 6.404/76, art. 187** e o **CPC 26 (R1), item 82**, despesas por
  função (itens 99 e 103): receita bruta; deduções (devoluções/abatimentos; tributos sobre
  vendas); receita líquida; custo; lucro bruto; despesas com vendas, gerais e administrativas,
  tributárias, outras receitas e despesas, equivalência; resultado antes do financeiro;
  receitas e despesas financeiras; resultado antes dos tributos; IRPJ/CSLL; operações
  descontinuadas; participações; lucro (prejuízo) líquido. Linhas sem valor não aparecem.
- **Qualquer período**: o contador importa o Balancete do mês, trimestre, semestre, ano ou outro
  intervalo; o tipo é reconhecido ("2º trimestre de 2026", "Exercício de 2025"…). Valor de cada
  conta = débitos − créditos no período.
- **Comparação** com outro Balancete importado: colunas lado a lado, AV (% da receita líquida)
  e AH (variação).
- **Conferência**: o resultado da DRE é comparado com o saldo do período dos grupos de resultado
  do Balancete; aviso quando o Balancete parece incluir o **encerramento do exercício**.
- **Classificação editável**: cada conta cai numa linha pela hierarquia do plano; o contador pode
  mudar a linha de qualquer conta (vale para os próximos balancetes da empresa) e voltar à regra.
- Documento formal (folha, valores negativos entre parênteses, subtotais com fio, total com fio
  duplo), contas de cada linha sob demanda, **assinaturas** (responsável, contador, CRC, local),
  **Imprimir/PDF** em A4 e **Excel** (abas DRE e Contas).

## Relatórios importados: excluir e substituir
- `GET /api/v13/company/{id}/reports` lista Balancetes e Comparativos;
  `DELETE /api/v13/company/{id}/reports/{balancete|comparativo}/{id}` exclui (o original só é
  apagado quando nenhum outro registro o usa; registro em `reports_audit_v1`).
- No Radar, o botão **Relatórios** mostra os importados, qual está em uso e **Excluir**
  (com confirmação). Para corrigir: importar a versão nova (passa a valer) ou excluir a errada
  (o anterior volta a valer). Na tela de Demonstrativos, o mesmo para Balancetes.
- O Comparativo com **todas as contas** (não só resultado) já é aceito: o Radar mostra a
  hierarquia completa em "Todas as contas"; a DRE mensal continua usando os grupos 3 e 4.

## Testes
`test_demonstrativos_v1.py` (5): regras de classificação e tipo de período, DRE × Balancete e
reclassificação, aviso de encerramento, rotas (comparação, AV/AH, Excel, assinaturas, lista e
exclusão de relatórios), lista de empresas. Suíte: 151 passaram, 29 ignorados.
