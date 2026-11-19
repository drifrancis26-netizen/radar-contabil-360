# Saldovera v3.0.176 — Bens do imobilizado no leiaute PMBEM do Patrimônio da Domínio

Base: v3.0.175. Origem: pedido do Francis (19/11/2026) para gerar no Saldovera, quando quiser, o arquivo de bens que vinha sendo montado à mão.

- **Provisões › XML › Bens do imobilizado.** Lista os itens das notas (XML) do período que foram classificados em conta do imobilizado e gera o TXT de bens do Patrimônio da Domínio (conjunto "Cadastro de Bens - Tabela PMBEM 1.1", leiaute 111): 81 campos, ponto e vírgula, decimal com vírgula, datas dd/mm/aaaa, Windows-1252. A linha gerada é idêntica, campo a campo, à do arquivo já importado na Domínio em 18/11/2026.
- **Um bem por unidade.** Item com 10 unidades vira 10 bens; a sobra de centavos fica no último. Identificação NF-item-sequência; descrição do produto, data de aquisição e de início da depreciação = emissão da nota, número da nota, valor, conta patrimonial e centro de custo (setor da nota).
- **Configuração por empresa:** código da empresa na Domínio, próximo código do bem e quais contas contábeis são do imobilizado, com a conta patrimonial de cada uma. Nada é fixo no código.
- **Sem duplicar:** o que já saiu num arquivo fica marcado e não sai de novo; "gerar de novo" repete com os mesmos códigos. O próximo código avança sozinho.
- **Planilha de conferência (.xlsx):** bem a bem, total por conta (para bater com o Razão) e avisos (bem sem centro de custo, nota sem divisão por item).
- Devolução, nota cancelada e nota fora da provisão não geram bem. Nada é lançado.
- Limite: vale para notas em XML. Nota que só existe no relatório do MV (sem XML) não entra.
