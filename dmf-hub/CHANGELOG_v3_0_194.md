# Saldovera v3.0.194 — Cores conferidas pelo contraste e traço único nos ícones

Base: v3.0.193. Pedido do Francis (24/11/2026): aplicar o Leonardo (Adobe) e o Lucide da lista de repositórios.

- **Cores pelo contraste (método do Adobe Leonardo).** Ferramenta nova `ferramentas/contraste_tokens.py`: confere cada cor de texto dos tokens contra os fundos em que ela aparece, no claro e no escuro, e quando falta contraste propõe a mesma cor (mesmo matiz e saturação) com a luminosidade mínima para passar. Resultado: o modo escuro já passava inteiro; no claro, três cores ficavam abaixo do alvo e foram ajustadas:
  - texto de exemplo dos campos: 4,44:1 → 4,57:1;
  - texto apagado (itens desabilitados, detalhes): 2,35:1 → 3,04:1;
  - texto secundário da barra de cima: 4,11:1 → 4,54:1.
- **Ícones com traço único (padrão do Lucide).** Os ícones do sistema já eram desenhados na grade de 24 do Lucide, mas com traços de 1,5 a 2,4. Agora todos usam traço 2, com pontas arredondadas: menu lateral, telas e ícones de envio de arquivo.
- **DESIGN.md** (formato do Google): a identidade visual do Saldovera descrita para qualquer conversa futura. No repositório e no projeto.
- Nada muda em regras, cálculos, dados ou rotas. Teste: integrated_tests/test_guia_visual_v3191.py.
