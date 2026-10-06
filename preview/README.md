# Preview corrigido — importação XLSX

O leitor foi corrigido e validado com os dois arquivos enviados. Os anexos de cliente não estão no repositório nem no pacote.

## Baixar e abrir

1. Abra `radar-contabil-360-preview-corrigido.zip` nesta pasta e clique em **Download raw file** (seta para baixo).
2. Extraia em uma pasta nova e abra `radar-contabil-360-preview-corrigido.html` no Chrome ou Edge.
3. Carregue seus relatórios. A pasta fixtures do ZIP contém apenas dados inventados.

Foram corrigidos resíduos numéricos do Excel, D/C em formatos de células, resumos/rodapés, classificações repetidas com códigos distintos e separação de resultado mensal/acumulado.

Validação: 129 testes em cinco arquivos, build Vite, smoke com fixtures sintéticas e carregamento dos próprios anexos no build e no HTML portátil, sem erro JS. Balancete com 1.102 contas e Comparativo com 808, janeiro a junho de 2026. Os seis resultados mensais explícitos conciliam com a recomposição assinada.

A aplicação modular e os testes também estão nesta branch. Ver `docs/IMPORT_COMPATIBILITY.md`. A branch main e a produção Vercel não foram alteradas.
