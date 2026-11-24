# Saldovera v3.0.193 — Confirmações com a cara do Saldovera e clarão nos cartões

Base: v3.0.192 (já incluída, com a 3.0.191). Pedido do Francis (24/11/2026): um grande passo visual com base nos repositórios, e a pergunta "seria melhor usar React?".

## Por que não React
A aplicação tem cerca de 60 telas em HTML, CSS e JavaScript próprios, com 885 testes passando. Reescrever em React não mudaria a aparência por si só: o que o usuário vê vem do desenho (cores, espaços, movimento), e isso se faz igual sem React. A reescrita custaria meses, traria risco de quebrar o que funciona e pararia as funcionalidades. A regra do projeto já é "sem migração para React sem justificativa". Os comportamentos dos componentes React dos repositórios (Magic UI, AnimateKit) estão sendo reescritos em CSS e JavaScript simples.

## O que mudou
- **Confirmações próprias** (roteiro ux-copy das skills oficiais): 30 das 31 confirmações das telas em uso deixam a caixa cinza do navegador. A pergunta vira o título, a consequência vem embaixo e o botão leva o nome da ação ("Excluir", "Remover", "Marcar"), não "OK". Ação que apaga fica em vermelho e o foco começa em "Cancelar". Esc e clique fora cancelam. Uma confirmação da Controladoria continua nativa, porque está em um trecho que não pode esperar resposta.
- **Clarão nos cartões clicáveis** (Magic UI magic-card): indicadores do Radar, pontos do Analista, cartões do Controle. Um brilho âmbar suave acompanha o mouse; o cartão não se mexe. Não aparece em toque nem com "reduzir movimento".
- Nenhuma regra, cálculo, dado ou rota muda. As confirmações perguntam as mesmas coisas, nos mesmos momentos.

Teste: integrated_tests/test_guia_visual_v3191.py. Bateria: 885 passam; 84 não rodam neste ambiente (cliente de teste ausente), como antes.
