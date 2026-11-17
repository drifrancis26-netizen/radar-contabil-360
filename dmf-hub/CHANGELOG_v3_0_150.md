# v3.0.150 — Cabeçalhos das telas e base interna de normas (etapa 1 do Vero consultor / Reforma Tributária)
- Cabeçalhos: padrão da Controladoria aplicado a todas as telas. [hidden] sempre respeitado no cabeçalho; cabeçalho quebra linha em vez de estourar; no celular rola com a página (não fica fixo ocupando a tela); botões com resposta ao clique.
  Provisões, Controle de documentos e Carteira em duas linhas (título + ações em cima; origem/visão, competência e busca embaixo). "Contas novas" foi para junto das ações.
  Saudação ("Boa noite…") no celular aparece embaixo, sem cobrir o título.
- Normas (nova tela, menu Consulta): base interna de textos OFICIAIS importados pelo administrador (.html salvo do Planalto/Sefaz/prefeitura, .txt ou .pdf), quebrados por artigo, com esfera, publicação, vigência, fonte e versão. Reimportar cria versão nova e preserva a anterior; a busca usa a versão em vigor na data escolhida. Texto riscado no oficial = revogado/alterado.
  Busca do jeito que se fala: sem acento, corrige erro de digitação pelo vocabulário da base e amplia por sinônimos ("nota" → documento fiscal, "hospital" → serviços de saúde, "crédito" → apropriação/não cumulatividade). Sem resultado = lacuna declarada. Nada é gerado por IA.
- Testes: test_cabecalhos_ui_v3150.py (13 telas × 5 larguras) e test_normas_v3150.py.
- Ainda não: carga da LC 214/2025 (importar pela tela), Vero respondendo com a base, simulador IBS/CBS.
