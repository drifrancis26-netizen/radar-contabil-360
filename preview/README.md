# Preview portátil do Radar Contábil 360

Esta branch contém uma cópia de revisão da aplicação migrada. A produção da Vercel e a branch main não foram alteradas.

## Baixar

Abra `radar-contabil-360-preview.zip` nesta pasta e use **Download raw file** no GitHub. Extraia o ZIP e abra `radar-contabil-360-preview.html` no Chrome ou Edge. Os dois arquivos da pasta `fixtures` são sintéticos e servem para experimentar a aplicação.

## Validação

O pacote inclui o build com CSS, Chart.js e leitor de Excel incorporados. Foi validado por HTTP local em Chromium: sete telas, upload, gráficos, revisão, fechamento salvo, Excel, modo cliente e mobile. A abertura direta via file:// não pôde ser validada devido à política do navegador da plataforma. O ZIP inclui LEIA-ME.txt com a alternativa de servir localmente.

Os testes do repositório aprovado foram 104 em quatro arquivos, além do build e smoke funcional. Este pacote serve para comparação; não é um deploy de produção.
