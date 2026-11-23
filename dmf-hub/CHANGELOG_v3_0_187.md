# Saldovera v3.0.187 — Revisão visual da aplicação inteira

Base: v3.0.186. Pedido do Francis (23/11/2026): melhorias visuais e de acessibilidade "na aplicação em geral, não só no celular".

As telas foram revistas no computador, claro e escuro, com a empresa e o escritório fictícios de `ferramentas/demo_video.py`: Painel da empresa, Conciliação, Razão, Radar, Controladoria, Demonstrativos, Provisões, Apuração, Empresas, Calendário e Controle. Correções:

- **Painel da empresa › Documentos guardados:** "Excluir" saía da tabela e só aparecia rolando para o lado. Agora o nome do arquivo ocupa o espaço que sobra (cortado com reticências) e "Baixar · Excluir" ficam sempre visíveis.
- **Radar › Da receita ao resultado:** o valor de um passo pequeno perto da base (Financeiro, IR e CSLL) encostava no nome do passo ("−210 mil" sobre "IR e CSLL"). Agora esse valor vai para cima da barra.
- **Radar › Pontos para revisar:** "Conta representa 85.49%" passa a "85,5%", com vírgula como no resto do sistema. Os encargos estimados da Controladoria também ("INSS patronal 20%", "Encargos sobre provisões 35,8%").
- **Controladoria › Pagamentos por favorecido:** quando o financeiro não traz o favorecido, a descrição entre parênteses aparece em cinza itálico, para não ser lida como nome de fornecedor.
- **Coruja (modo escuro):** pousada no canto em cima de texto (cartões da direita nos Demonstrativos e no Radar), fica translúcida para o texto ser lido; com o mouse nela, volta inteira.
- **Controle de documentos vazio:** símbolo da marca e coruja apareciam lado a lado; fica só a coruja.

Nada muda em regras, cálculos ou dados. Teste: integrated_tests/test_visual_v3187.py.
