# Saldovera v3.0.188 — Padrão visual único

Base: v3.0.187. Pedido do Francis (23/11/2026): "faça um grande upgrade, quero padrão e beleza nas estéticas".

Antes, um inventário de 20 telas com a empresa fictícia de demonstração mostrou:
- cartões com quatro raios diferentes (8, 14, 16 e 20 px), uns com sombra e outros sem;
- títulos de seção em quatro tamanhos (16, 19, 20 e 21 px) e duas fontes;
- quatro estilos de cabeçalho de tabela;
- campos de 30 a 38 px de altura;
- largura máxima do conteúdo variando de 1.360 a 1.560 px.

A nova camada `assets/padrao.css`, carregada por último em todas as telas do escritório, aplica uma régua só:

- **Cartões de seção:** raio de 16 px, borda fina e sombra suave e igual em todas as telas. Os blocos dentro de um cartão ficam com raio de 12 px. Cartões clicáveis sobem levemente ao passar o mouse; isso desliga com "reduzir movimento". Sem sombra na impressão.
- **Títulos de seção:** fonte de título da marca, 19 px, peso 600. Agora "Contas do mês", "Analista" e "Configuração da apuração" seguem o mesmo padrão dos títulos do Radar, da Controladoria e do Fiscal.
- **Cabeçalhos de tabela:** 11,5 px, caixa alta espaçada e cinza da marca em todas as tabelas. As folhas de documento, como a DRE, ficam de fora.
- **Números:** algarismos de mesma largura em todas as tabelas, para as colunas alinharem.
- **Campos:** 36 px de altura e raio de 8 px fora das tabelas. Dentro das tabelas, o campo compacto continua.
- **Selos:** pílula de 22 px em todas as telas; a ECD tinha um selo próprio menor.
- **Largura do conteúdo:** no máximo 1.440 px em todas as telas de trabalho (Conciliação, Radar, Controladoria e Razão estavam diferentes).
- **Áreas de soltar arquivo** (Fiscal × Contábil): ícone de envio e fundo de papel, como na Conciliação.
- **Normas com a base vazia:** avisos em cartões do padrão, com título; antes eram dois tracejados e um título solto.
- **ECD:** o cartão "Do auditor ao gerador" passa a ter a mesma largura da apresentação acima dele.
- **Botão "Pergunte ao Vero" com a mascote desligada:** ficava um quadrado vazio; agora mostra um balão de conversa.

Conferido por imagem, nos modos claro e escuro, em Painel da empresa, Conciliação, Radar, Controladoria, Demonstrativos, Fiscal, Apuração, ECD, Normas, Usuários e Empresas. A varredura de acessibilidade não mostra nenhum problema novo. Nada muda em regras, cálculos, dados ou rotas.

Teste: integrated_tests/test_padrao_visual_v3188.py.
