# Saldovera v3.0.67 — zip do contas a pagar ~5x mais rápido

O tempo da importação estava quase todo na extração de texto dos PDFs pelo pdfplumber (~3,5 s por PDF de 27 páginas).
`financeiro_v326.paginas_rapidas` monta o mesmo texto pelo pypdfium2 (já instalado com o pdfplumber): letras na mesma
altura viram uma linha, em ordem da esquerda para a direita, espaço onde há espaço ou vão > 3 pt, sem os caracteres
que o pdfium inventa. `ler_contas_pagar_rapido` usa esse texto e, se a prova dos totais impressos não fechar (ou faltar
o pypdfium2), lê aquele PDF de novo pelo pdfplumber.

Conferência com os 9 relatórios reais (só local): mesmos pagamentos, valores e totais em todos os meses; só 4
diferenças de texto em observação/nome (um espaço, uma letra repetida). Zip: 34 s → 6 s neste ambiente.
