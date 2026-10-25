# Saldovera v2.0.2 — "Ensinar a ler este arquivo"

Branch `melhoria/v202-ensinar-layout`, criada a partir da v2.0.1 (`melhoria/v201-importador-universal`).
A IA ficou desligada, os testes rodaram em base isolada e não foi usado nenhum dado real de empresa.

## Como funciona

1. **Primeiro, a importação normal.** Os leitores atuais rodam como antes: Santander, Bradesco, Itaú, BB, OFX, os
   layouts embutidos e o importador universal.
2. **Se a leitura falhar**, a resposta da API passa a trazer `codigo`, `mensagem`, `titulo` e `pode_ensinar`.
   - O botão **"Ensinar a ler este arquivo"** só aparece quando ensinar pode resolver: layout desconhecido, leitura
     ambígua, layout que mudou ou números que não fecham num layout deduzido pelo programa.
   - Senha, arquivo corrompido, PDF só com imagem (sem texto), titular ou conta errados, relatório "previsto" e erro
     interno têm mensagem própria e não oferecem o botão.
   - O erro interno informa uma referência e não mostra detalhes técnicos.
3. **A tela usa o arquivo que já foi enviado**, sem pedir um novo anexo. O arquivo fica numa quarentena separada por
   empresa e é apagado em 7 dias. Nada é gravado como extrato nessa etapa.
4. **PDF:** a página aparece renderizada, com as linhas clicáveis. A pessoa indica:
   - a linha de cabeçalho da tabela (o Saldovera já sugere uma);
   - o campo de cada coluna: data, histórico, documento, valor, entradas, saídas, saldo, D/C ou situação;
   - as linhas de cabeçalho ou rodapé a ignorar (os números variam: "Página 1 de 2" também ignora "Página 3 de 5");
   - onde a tabela termina;
   - se o histórico continua na linha de baixo.
5. **Planilha, CSV ou TXT:** aparece uma grade com letras de coluna. A pessoa escolhe a linha de cabeçalho (ou
   "Arquivo sem cabeçalho") e o campo de cada coluna.
6. **Prévia lado a lado:** o arquivo inteiro passa pelas mesmas provas do importador, ou seja, saldo linha a linha,
   saldo inicial + movimentos = saldo final, totais e quantidade, além da conferência do titular da empresa.
   - Ao clicar num movimento da prévia, a linha de origem é destacada no documento.
   - Se a leitura não fechar, a tela mostra onde falhou (página e data) e não deixa salvar.
7. **Salvar o modelo** exige uma prévia aprovada, a caixa "Conferi com o original" marcada e um nome. O servidor lê
   o arquivo de novo antes de gravar.
   - O modelo guarda os **títulos das colunas**, não coordenadas, e não guarda dados do cliente (nem titular, nem
     conta, nem valores).
   - A importação continua sendo a normal: prévia, depois "Salvar extrato", com o original guardado.
8. **Próximas importações:** quando a leitura normal falha e o cabeçalho ensinado aparece inteiro no arquivo, o modelo
   é aplicado automaticamente. Se o arquivo só lembrar o modelo (60% ou mais dos títulos, mas não todos), ele vai para
   revisão com a mensagem **"O layout deste arquivo mudou"**, citando o nome do modelo. Nunca é feita uma leitura
   aproximada.

## Resultados dos testes

| Teste | Resultado |
|---|---|
| Suíte completa (`python -m pytest -q`) | **425 passaram**, 33 pulados (dependem de PDFs externos) |
| Bateria dos 84 casos | **84/84**, 0 falhas críticas (p50 6,3 ms, p95 314 ms) |
| `test_ensinar_v202.py` | 12 testes, todos passando |

O que os 12 testes cobrem:

- **Fluxo completo do PDF:** importação normal funcionando, falha com código, sugestão de colunas, imagem da página,
  prévia (D/C, histórico em duas linhas, origem por página, saldo inicial e final), mapeamento errado recusado,
  salvamento, reutilização automática em outro mês com 3 páginas, confirmação sem duplicidade (o original salvo é
  idêntico byte a byte) e troca de "Valor" por "Débito/Crédito" gerando `layout_mudou`.
- **Reutilização com saldo errado:** é bloqueada e nada é ajustado.
- **Mensagens próprias:** PDF com senha, PDF corrompido, XLSX corrompido, XLSX protegido e erro interno (500 com
  referência, nada gravado).
- **Isolamento entre empresas:** a sessão da empresa A não abre na B; um arquivo da A ensinado na B mostra a prévia,
  mas o titular não confere (409) e o modelo não é salvo; sem o token CSRF a chamada é recusada (403).
- **CSV com cabeçalho desconhecido:** ensinado, reconhecido em outro mês com as colunas em outra ordem; uma coluna
  renomeada vira `layout_mudou`.
- **Financeiro:** entradas e saídas em colunas separadas, conferidas pelo total impresso; um modelo de financeiro não
  é usado para extrato.
- **Tentativas que falham** (3 envios recusados e um salvamento recusado) não deixam upload, extração nem modelo.
- **C09 da bateria (sem cabeçalho):** ensinado, é lido com os sinais do próprio arquivo e marcado como "sem prova".
  Uma coluna a mais vira `layout_mudou`.
- **Os 29 PDFs da bateria:**
  - em todos os 23 casos aceitos, o modelo montado pela sugestão de colunas dá **exatamente** as mesmas datas e
    valores do importador normal;
  - duas contas, saldo final errado, total incoerente e relatório previsto continuam bloqueados;
  - o PDF só com imagem é recusado como "precisa de OCR".

**Teste no navegador (Playwright) na base de demonstração:** foram percorridos o caminho do PDF (senha, falha,
ensinar, ignorar rodapé, prévia, origem destacada, mapeamento errado, salvar, prévia normal, "Salvar extrato",
outubro reconhecido e layout mudado) e o do CSV. Não houve erro de JavaScript, a tela de 390 px não tem rolagem
lateral e o modo escuro foi conferido.

### Correções feitas no caminho (cada uma reproduzida antes de corrigir)

- **Extratos corretos recusados quando a conta não tem COMPE.** O importador universal preenchia o banco com o nome
  genérico "IMPORTADOR UNIVERSAL" e, sem COMPE cadastrado, a conferência comparava esse nome com o da conta e recusava
  o extrato. Agora o banco não identificado fica vazio. Conta, agência e CNPJ continuam conferidos.
- **PDF com senha aparecia como "corrompido".** O pdfplumber embrulha o erro de senha; a classificação passou a olhar
  a causa.
- **Mensagem de erro sumia em algumas telas.** Os erros estruturados aparecem corretamente também em Controle,
  Cadastros e na tela antiga, em vez de "Não foi possível processar".

## Limitações reais

- **PDF digitalizado (imagem)** continua precisando de OCR. Ensinar não resolve e a tela diz isso.
- **Datas sem ano** ("02/09") ainda não são lidas. São aceitas `dd/mm/aaaa`, `dd.mm.aaaa`, `dd-mm-aaaa`, `aa` com
  dois dígitos e `aaaa-mm-dd`.
- **No PDF, os valores precisam estar no fim da linha**, depois do histórico. Layouts com texto à direita dos valores
  ainda não são mapeáveis.
- **O cabeçalho precisa caber numa linha.** Títulos muito próximos (menos de cerca de 2,5 mm) viram uma peça só e não
  podem ser separados na tela.
- **Histórico que continua na página seguinte** não é juntado ao movimento da página anterior. Histórico **acima** da
  data também não é tratado.
- **Arquivo sem saldo nem totais** pode ser aceito depois da conferência humana, mas fica marcado como "sem prova" e
  com aviso. O C09 continua bloqueado no app porque não traz o número da conta, e essa regra de identidade foi mantida.
- **Os modelos valem para o computador inteiro**, não por empresa, porque o layout é do banco. A identidade de cada
  empresa continua conferida em toda importação. Para remover um modelo use a lista de layouts em Agentes; ainda não
  há tela própria para editar um modelo ensinado.
- **O modelo só entra quando a leitura normal falha.** Um arquivo que os leitores atuais já leem continua com eles.
- **A detecção de mudança é por semelhança do cabeçalho.** Um layout totalmente diferente aparece como "layout ainda
  não conhecido", não como "mudou"; as duas mensagens oferecem ensinar.
- **Limites de exibição:** a tela mostra até 40 páginas de PDF e 300 linhas de planilha. A prévia lê o arquivo
  inteiro.
- **Os testes usam documentos sintéticos.** Passar neles não comprova compatibilidade com todos os extratos reais.

## Como executar de novo

```bash
cd dmf-hub
python -m pytest -q                                        # suíte completa (inclui a bateria de 84 casos)
python -m pytest -q integrated_tests/test_ensinar_v202.py  # só o "Ensinar a ler este arquivo"
```
