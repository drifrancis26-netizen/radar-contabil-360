# Saldovera v3.0.163 — Notas da Domínio: como emitir e arquivo no lugar errado

Base: v3.0.162. Origem: apontamento de uma usuária (18/11/2026).

- **Como emitir na Domínio.** No passo 4 da Conciliação (Notas da Domínio), um quadro que abre e fecha lista o que conferir antes de gerar o PDF:
  - relatórios de Entradas, Saídas e Serviços;
  - período;
  - agrupado por fornecedor ou cliente, com o total de cada um;
  - Total Geral no fim;
  - coluna CNPJ/CPF, quando houver;
  - salvar em PDF;
  - CNPJ da empresa.
- **Arquivo no lugar errado.** O caso real foi um Plano de Contas enviado como Notas: a tela dizia "layout novo enviado para adaptação". Agora diz o que o arquivo é e onde ele entra, e não abre pedido de adaptação. O mesmo vale para Balancete, Comparativo, Razão, extrato, financeiro, folha, SPED, lançamentos anteriores e Diário de Títulos, no envio avulso e no .zip.
- O Acompanhamento de Saídas da usuária (ago–out/2026, 276 notas, Total Geral R$ 15.808,12) já era lido sem mudança no leitor. A tela de prévia e a gravação foram conferidas.
- Teste: `integrated_tests/test_notas_arquivo_errado_v3163.py`.
