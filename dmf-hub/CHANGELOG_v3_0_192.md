# Saldovera v3.0.192 — Movimento e acabamento a partir dos repositórios de referência

Base: v3.0.191 (já incluída neste pacote). Pedido do Francis (24/11/2026): usar de fato o que os repositórios trazem, e ver o que dá para aproveitar da lista de conectores e skills de design.

Os comportamentos foram reescritos em CSS e JavaScript simples; nada foi copiado nem instalado. A lista do que veio de cada repositório, com a licença, está em `REFERENCIAS_VISUAIS.md`.

- **Indicadores que contam até o valor** (Magic UI number-ticker, AnimateKit counting-number): no Radar e na Controladoria, o número parte de zero e chega ao valor em 0,45 s. O texto final é exatamente o que a tela calculou; nada é recalculado.
- **Diálogos** chegam saindo de um leve desfoque, em 0,32 s (Magic UI blur-fade); **avisos** entram de baixo (animated-list).
- **Anel do fechamento** no Painel enche até o valor (animated-circular-progress).
- **Marca-texto do número principal** do Radar é passado uma vez (highlighter); **traço da aba ativa** é desenhado da esquerda para a direita (AnimateKit underline-draw).
- **Regras do impeccable:**
  - uma curva de chegada e três tempos (0,12 s, 0,20 s, 0,32 s) para todo o sistema;
  - botão cede 1 px ao ser pressionado;
  - cartão clicável não se mexe mais ao passar o mouse (responde com sombra e borda);
  - seleção de texto, cursor de digitação e sublinhado de links nas cores da marca;
  - cartões "Urgente" do Radar sem a barra lateral.
- **Reduzir movimento:** com essa opção do sistema ligada, nada conta, desliza ou é desenhado; fica só uma mudança rápida de opacidade.
- **Auditoria pelos roteiros oficiais** (design-system e ux-copy): 859 cores escritas fora dos tokens em 41 arquivos (dívida anotada); nenhuma confirmação "Tem certeza?" nem erro genérico.

Nada muda em regras, cálculos, dados ou rotas. Teste: integrated_tests/test_guia_visual_v3191.py.
