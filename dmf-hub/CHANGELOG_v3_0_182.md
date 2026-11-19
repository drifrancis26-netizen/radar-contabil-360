# Saldovera v3.0.182 — Controladoria: abrir grupo do Balancete não pisca mais

Base: v3.0.181. Origem: Balancete da Controladoria piscava (texto sumia e voltava) ao abrir um grupo (19/11/2026).

- Causa: a camada visual da v3.0.179 pintava como "carregando" (texto transparente) qualquer elemento marcado como ocupado. A Controladoria marca a tela como ocupada a cada redesenho (abrir grupo, trocar filtro), e o texto sumia por um instante. Os botões em espera também perdiam o texto.
- Correção: o efeito de carregamento passou a valer só onde for pedido de propósito; e a animação de entrada das seções só roda ao abrir a tela, não a cada redesenho.
- Buscar no SIEG e Bens do imobilizado: o texto das caixas de marcar ("Baixar também as notas emitidas…", "Incluir as emitidas", "Gerar de novo…") ficava quebrado em colunas e a caixa saía grande. Agora fica numa linha que quebra normalmente, com a caixa no tamanho padrão.
