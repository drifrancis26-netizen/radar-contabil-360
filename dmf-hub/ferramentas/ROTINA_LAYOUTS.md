# Rotina de adaptação de layouts (tarefa agendada)

Roda em dia útil, de hora em hora, numa sessão do Claude ligada ao computador do Saldovera (DESKTOP-T243PET).
Objetivo: arquivo que o Saldovera não leu vira leitor novo, testado, e um pacote **pendente** que o administrador aprova
no próprio Saldovera (o vigia instala sozinho se ninguém responder em 30 minutos).

## Caminhos no computador do Saldovera

- Fila: `C:\Users\DMF-CONTABILIDADE015\AppData\Local\DMF_Contabil_Hub_Avaliacao\diagnostico\fila_layouts\L*.json`
- Cópias dos envios: `...\DMF_Contabil_Hub_Avaliacao\diagnostico\arquivos\<copia>` (pedido HTTP multipart inteiro)
- Pacotes pendentes: `C:\SALDOVERA\Saldovera_ATUAL\Saldovera_v3.0.72.6\atualizacao\pendentes\<id>.zip` + `<id>.json`
- Registro do vigia: `C:\SALDOVERA\Saldovera_ATUAL\Saldovera_v3.0.72.6\atualizacao\vigia.log`

## Passos

1. Liste a fila (device_list_dir) e leia os pedidos com `status` = `novo`. Nenhum? Termine sem fazer nada e sem aviso.
2. Para cada pedido novo (no máximo 2 por execução):
   1. Grave o pedido com `status: em_analise` (baixe o json, altere, devolva com device_commit_files para o mesmo caminho).
   2. Copie o envio (`copia`) para a sessão e extraia o arquivo do multipart (`email.parser` com o cabeçalho
      `Content-Type: multipart/form-data; boundary=...` da primeira linha). Guarde só no diretório de rascunho da sessão.
   3. Clone o repositório (branch `melhoria/v3019-integracao`) e reproduza o erro com `hub_imports.process(raw, nome, kind)`
      (kind pela rota: bank/finance/...). Leia o CLAUDE.md e AGENTS.md: Decimal, sinais, nada presumido, saldo provado.
   4. Decida:
      - **Arquivo com problema** (truncado, relatório que não fecha, tipo errado, campo errado, conta errada): não adapte.
        Grave `status: nao_adaptavel` e `nota` explicando ao usuário o que fazer. Avise no resumo final.
      - **Layout novo ou variação**: escreva/ajuste o leitor com prova (saldo linha a linha, totais impressos). Teste com o
        arquivo real (teste com `skipif` pelo `DMF_TEST_DOCUMENTS`, arquivo FORA do Git) e com um teste sintético.
   5. Rode a suíte: `python -m pytest -q --continue-on-collection-errors` a partir de `dmf-hub` (os 5 testes que dependem
      de PDFs externos já falham antes; nenhum outro pode falhar) e a bateria universal (84/84).
   6. Commit + push no branch (mensagem com a atribuição pedida). Nunca suba o arquivo do cliente.
   7. Versão: pegue a do topo de `ATUALIZACAO_LEIA_PRIMEIRO_modelo.txt` e some 1 no último número (3.0.74 → 3.0.74.1).
      `python ferramentas/montar_pacote.py <versão> "<novidade em uma linha>" /mnt/user-data/outputs/<id>.zip`
      (o script atualiza o modelo: faça commit dele também).
   8. Escreva `/mnt/user-data/outputs/<id>.json`:
      `{"id": "<id>", "versao": "<versão>", "criado_em": "<agora ISO>", "resumo": "<o que passou a ler e o que foi conferido>"}`
      e envie os dois para `...\atualizacao\pendentes\` com device_commit_files (o .json primeiro, o .zip por último).
   9. Grave o pedido com `status: pronto`, `pronto_em`, `versao` e `nota` (resumo curto).
3. Termine com um resumo curto: arquivo, empresa, o que foi feito e "aprovar no Saldovera (instala sozinho em 30 min)".
   É esse resumo que chega como aviso no celular.

## Atenção

- device_commit_files pode entregar uma cópia antiga se o nome do arquivo de origem já foi usado na sessão: use sempre
  nomes novos em /mnt/user-data/outputs (o <id> do pedido resolve) e confira o tamanho no computador depois.

## Nunca

- Mexer em lançamentos, banco de dados ou arquivos da pasta de dados fora de `diagnostico\fila_layouts`.
- Colocar pacote direto em `atualizacao\` (sem passar por `pendentes`): a aprovação é do administrador.
- Subir arquivo de cliente, .db ou credencial para o Git.
