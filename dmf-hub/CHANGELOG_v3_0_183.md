# Saldovera v3.0.183 — Varredura das telas: seções vazias que apareciam sem querer

Base: v3.0.182. Origem: varredura automática de 25 telas (Chrome sem janela, empresa sem dados), pedida pelo Francis em 19/11/2026.

- **Nenhum erro de JavaScript** em nenhuma das 25 telas.
- **Seções escondidas que apareciam vazias.** Em várias telas, uma regra de estilo mostrava blocos que o sistema mandava esconder: no Radar sem plano, cartões vazios ("Mês a mês", "De onde veio a receita"…) abaixo da mensagem; nas Provisões, uma barra de carregamento solta; nos Demonstrativos, um cartão em branco antes de importar o Balancete. Agora o que está escondido fica escondido em todas as telas.
- **Radar sem plano de contas:** em vez de "Não foi possível abrir o Radar", diz "Falta o plano de contas" e leva para a importação.
- **Controladoria hospitalar em empresa que não é hospital:** a mensagem não mostra mais caminhos de pasta do computador.
- `ferramentas/varredura_telas.py`: a varredura fica no repositório para repetir a cada versão.
