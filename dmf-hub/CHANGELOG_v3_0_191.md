# Saldovera v3.0.191 — Guia visual (doc 54): texto universal, lançamentos no celular e achados do detector

Base: v3.0.190. Pedido do Francis (24/11/2026): aplicar o doc 54 na ordem sugerida e o que os repositórios de referência trazem para a aplicação. Os repositórios foram baixados só para leitura, fora do produto; nenhum código deles entrou aqui.

## 1. "Domínio" vira "sistema contábil"
- Cerca de 255 textos de tela (42 arquivos) e 231 mensagens que o servidor escreve. Exemplos: botão "Arquivo contábil", "Notas do sistema contábil", "Código da empresa no sistema contábil", "já foi para o sistema contábil".
- Não mudou: o formato do arquivo exportado, os nomes de rotas e campos, e o texto que o leitor usa para reconhecer os relatórios ("Layout Balancete Domínio não identificado", cabeçalhos dos PDFs).
- A folha passa a ser "sistema de folha".

## 2. Fechamento e Prova do arquivo
- Não mexido: a redação aguarda a confirmação do Francis (dúvida contábil).

## 3. Lançamentos em telas estreitas (até 700 px)
- Cada lançamento vira um cartão: data e valor, movimento, débito e crédito com rótulo, motivo e o botão Aprovar. Antes só Data e Movimento cabiam na tela. Vale para "Linha a linha" e "Agrupado".
- Em tela larga, "Por quê" usa a largura que sobra e mostra duas linhas.
- O cumprimento do dia só aparece na lista de empresas e no painel; nas telas de trabalho ele cobria linhas da tabela.
- O convite "Primeira vez aqui?" foi para dentro da barra de cima, ao lado do "?"; no celular vira um ponto âmbar no "?".

## 4. Achados do detector de design
- Barra colorida de um lado só em caixa arredondada: Prova do arquivo, avisos da Controladoria, aviso de serviço prestado e erro das Provisões passam a ter borda inteira e fundo levemente tingido.
- Borda fina com sombra larga em todo cartão: cartão parado fica só com a borda; sombra só no que flutua ou sobe ao passar o mouse.
- Borda grossa em cartão arredondado: primeiro indicador da Evolução (fundo tingido) e indicadores do Book (cantos retos).
- Botão vermelho da Conciliação: ao passar o mouse o texto branco caía sobre fundo claro (1,2:1). Corrigido.
- Cumprimento sem "quique" e sem aceno em laço: entrada de 0,28 s com desaceleração.
- Deixados como estão, por serem decisão de marca: fonte e papel creme. O painel antigo (app.js, sem rota) não foi tocado.

Nada muda em regras, cálculos, dados ou rotas. Teste: integrated_tests/test_guia_visual_v3191.py.
