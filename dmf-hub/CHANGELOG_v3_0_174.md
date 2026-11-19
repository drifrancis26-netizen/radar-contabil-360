# Saldovera v3.0.174 — Radar e DRE: receita de serviço em grupo "… e outras receitas"

Base: v3.0.173. Origem: Radar com receita líquida negativa (só as deduções) em novembro/2026.

- Causa: a conta de receita estava dentro de um grupo do plano chamado "RECEITAS DE SERVIÇOS E OUTRAS RECEITAS". As palavras "outras receitas" no nome do grupo faziam todas as receitas dele caírem em "Outras receitas", e a Receita bruta ficava zerada. A Receita líquida virava só as deduções, com sinal negativo.
- Correção: "outras receitas" depois de " e " num nome de grupo composto não classifica mais. Contas e grupos que se chamam "Outras receitas…" continuam em Outras receitas; receitas financeiras e deduções não mudam.
- Vale para o Radar e para a DRE dos Demonstrativos (a regra é a mesma). A reclassificação feita à mão pelo contador continua valendo.
