# Referências visuais usadas no Saldovera (v3.0.192)

O Saldovera é HTML, CSS e JavaScript próprios, sem React nem biblioteca de animação. Dos repositórios abaixo aproveitamos regras e comportamentos, reescritos à mão em `assets/padrao.css` e `assets/movimento.js`. Nenhum arquivo deles foi copiado para o produto e nenhuma dependência foi instalada.

| Repositório | Licença | O que foi usado | Onde está |
|---|---|---|---|
| pbakaus/impeccable | Apache-2.0 | Curva de chegada `cubic-bezier(.16,1,.3,1)`; tempos de 120/200/320 ms; saída mais rápida que a entrada; alvo do mouse parado no hover; seleção, cursor de texto, sublinhado e rolagem na paleta; borda ou sombra, nunca as duas; sem barra de um lado só em caixa arredondada; "reduzir movimento" com caminho próprio | `padrao.css` (bloco v3.0.192), `conciliar.css`, `radar.css`, `saudacao.js` |
| magicuidesign/magicui | MIT | Comportamento do number-ticker (indicador conta até o valor), do blur-fade (diálogo chega saindo do desfoque), do animated-list (avisos entram de baixo), do highlighter (marca-texto passado uma vez) e do animated-circular-progress-bar (anel do fechamento enche) | `movimento.js`, `padrao.css` |
| Chadi11/animatekit-ui | MIT (segundo o README) | Comportamento do counting-number, do underline-draw (traço da aba ativa desenhado) e do animated-circular-progress | `movimento.js`, `padrao.css` |
| anthropics/knowledge-work-plugins (design) | Apache-2.0 | Roteiros de crítica de design, auditoria do sistema visual e texto de interface, usados como lista de conferência | este documento, CHANGELOG |
| anthropics/skills (frontend-design) | ver LICENSE.txt da pasta | Direção: uma coisa em foco por tela, tipografia com hierarquia clara | revisão das telas |
| alchaincyf/huashu-motion, iart-ai/motion-skills | MIT | Ritmo: movimento curto, leitura longa; animar só o que mudou | tempos em `padrao.css` |

## Auditoria do sistema visual (roteiro design-system)
- Tokens definidos em `assets/dmf_ds.css` (cores, raios, sombras, fontes) e em `assets/padrao.css` (cartão, campo, movimento).
- Cores escritas direto nos arquivos de tela, fora dos tokens: 859 ocorrências em 41 arquivos CSS. É a maior dívida do sistema visual; migrar tela a tela.
- Texto de interface (roteiro ux-copy): nenhuma confirmação do tipo "Tem certeza?" e nenhum erro genérico encontrados. Há 40 confirmações nativas do navegador, que não permitem dar nome de ação aos botões.
