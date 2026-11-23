# Saldovera v3.0.186 — Acabamento de acessibilidade e celular

Base: v3.0.185. Pedido do Francis (23/11/2026): "veja outras melhorias da parte visual ou de acessibilidade".

Varredura nova (`ferramentas/acessibilidade_telas.py`): 23 telas em computador claro, computador escuro e celular (390 px). Ela confere contraste AA considerando a opacidade, foco pelo Tab, nomes de botões e campos, fonte mínima, área de clique e rolagem lateral. As telas já estavam em bom estado: nenhum botão sem nome, nenhum campo sem rótulo, nenhuma rolagem lateral. O que apareceu foi corrigido:

- **Celular: a barra mostrava um "I" solto** entre a marca e o "Mais". Era a aba atual cortada a 11 px. Agora ela também vai para o menu "Mais", destacada.
- **Conciliação › Configuração: passos ainda travados ilegíveis.** Eles estavam com opacidade de 50% (contraste de 1,7:1). Agora o título e o aviso ficam em cinza legível e só o número do passo fica apagado. O mesmo vale para os quadros de importação antes de cadastrar a conta: só a área de soltar fica apagada.
- **Campos de data sem contorno ao receber o foco pelo teclado** (Normas, Auditor e outros). O Chrome põe o foco dentro do campo e o contorno comum não aparecia. Agora aparece.
- **Botões com cara de link** ("Marcar", "Abrir", "ver"): área de clique de pelo menos 28 px de altura, sem mudar o desenho (WCAG 2.2, tamanho do alvo).
- **Caixas de marcar e opções** com 16 px e a cor da marca nas telas que não definiam tamanho (eram 13 px).
- **Rótulos de seção da barra lateral** de 10,5 para 11,5 px.
- **Atalho "Ctrl K ou /"** some no celular e em telas sem teclado.
- **Workspace (tela antiga):** contraste do texto de lista vazia, da trilha e do link "Baixar backup completo" no modo escuro.

Nada mexe em regras, cálculos ou dados. Teste: integrated_tests/test_acessibilidade_v3186.py (Chromium; pula sem fastapi/playwright).
