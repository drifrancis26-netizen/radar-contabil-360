# DMF Contábil Hub v1.3 — Conciliador de Razão

## Nova ferramenta: Conciliador de Razão (`/razao`, API `/api/v14`)
- Importa o **Razão em PDF da Domínio** (uma ou mais contas). A camada de texto cinza duplicada
  é descartada; débito e crédito são decididos pela coluna (borda direita do valor) e **cada
  lançamento é conferido pela equação de saldo** (saldo anterior + D − C = Saldo-Exercício).
  Se não fechar, nada é gravado e os avisos aparecem. CNPJ diferente do cadastro é recusado.
- Histórico completo (linhas de continuação, inclusive na página seguinte), número, contrapartida e filial.
- Tela com **débitos de um lado e créditos do outro**, filtros (em aberto/conciliados/todos, mês,
  busca por texto ou valor), destaque no lado oposto dos valores iguais ao total selecionado.
- **Automática**: mesma data e mesmo valor, somente quando o par é único nos dois lados e os
  históricos não citam nomes diferentes (venda para A × devolução de B fica como sugestão).
- **Sugestões**: mesmo valor em até 120 dias, priorizando nome/CPF/CNPJ em comum; aceite em lote.
- **Conciliação manual N×M** (ex.: R$ 1.000 + R$ 500 contra a venda de R$ 1.500); diferença só
  com justificativa obrigatória.
- **Procurar combinação**: conjuntos de até 5 lançamentos do outro lado com a mesma soma.
- **Saldo anterior** vira um item que pode ser abatido aos poucos (recebimentos de vendas do ano anterior).
- Saldo em aberto = saldo final, conferido. **Excel do saldo em aberto** (composição + conciliações).
- Desfazer (individual ou todas as automáticas), trilha por conta, exclusão do Razão.
  Reimportar a conta com período maior mantém o que já foi conciliado (chave por data/número/lado/valor);
  conciliações de lançamentos que sumiram ficam guardadas como "órfãs".
- Ferramenta no painel da empresa e na barra superior.

## Correções
- Abrir uma ferramenta direto pelo link (sem passar pela lista) devolvia para a tela de empresas
  por falta de sessão; a barra agora espera a sessão da página, sem trocar o token CSRF.
- Leitura de PDF longa roda fora do laço do servidor (as outras telas não travam).

## Testes
- `integrated_tests/test_razao_v14.py` (7): PDF sintético gerado no teste, com a camada cinza.
- Conferido no Razão real da conta 504 (1.860 lançamentos, saldo final batendo) — arquivo não versionado.

## v1.3.1
- Razão exportado com milhar em ponto (2.763.087,23) não era lido ("Não foi possível ler o PDF
  como Razão da Domínio"). Agora aceita milhar com espaço ou com ponto; os dois formatos do mesmo
  Razão dão exatamente os mesmos lançamentos e saldos, e as conciliações valem para ambos.

## v1.4 — Saldovera
- Novo nome do produto: **Saldovera** (antes "DMF Hub"; DMF é o nome do escritório). Barra superior,
  títulos das telas, inicializador (`ABRIR_SALDOVERA.bat`) e instruções. Quem já usava continua com a
  mesma pasta de dados (`%LOCALAPPDATA%\DMF_Contabil_Hub_Avaliacao`); instalação nova usa
  `%LOCALAPPDATA%\Saldovera`. Chaves internas (`dmf.*`, `x-dmf-csrf`, `DMF_DATA_DIR`) não mudaram.
- Voltar dentro de uma ferramenta (Conciliação, Razão, Radar, Demonstrativos, Fiscal) leva às
  ferramentas da empresa, não à lista de empresas. No painel, voltar continua indo para Empresas.
- Painel da empresa: o subtítulo passou a dizer o que a empresa faz — atividade principal (CNAE),
  resumo das secundárias, regime, município e tempo de atividade — a partir do cadastro público do
  CNPJ (BrasilAPI). A consulta é feita uma vez e guardada; "Atualizar" consulta de novo. Sem internet
  o painel funciona e mostra "Tentar de novo".
- Conciliador de Razão: o passo 1 da tela inicial ("Relatórios › Contabilidade › Razão") se
  sobrepunha ao número do passo; corrigido.

## v1.4.1
- Conciliador de Razão: busca própria em cada lado (Débitos e Créditos), além da busca geral.
  Por histórico (todas as palavras, sem diferenciar acento), número, contrapartida ou data, e por
  valor: `1.500,00` exato, `1500` de 1.500,00 a 1.500,99, `1.5` os que começam assim, faixas
  `>5000`, `<100`, `1000-2000`.
- Clicar no título da coluna (Data, Histórico, Valor) ordena aquele lado; clicar de novo inverte
  (valor começa do maior; histórico de A a Z). Duplo clique conta como um clique. A ordem escolhida
  fica guardada. O saldo anterior continua sempre no topo.

## v1.5 — marca Saldovera
- Símbolo novo: um S montado como numa folha de razão (traço de cima e de baixo = os dois lados
  do razonete; no meio, a linha do saldo em amarelo). Nome em Source Serif 4, a fonte dos títulos.
- Arquivos em `assets/brand/`: símbolo, logo horizontal (normal, negativo, uma cor), favicon
  (SVG, ICO 16/32/48/256) e ícone de atalho 180 px. O nome nos SVGs está em curvas, não depende
  da fonte instalada.
- Barra superior com o símbolo novo; na tela Empresas aparece também "Conciliação e análise
  contábil". Ícone na aba do navegador em todas as telas e em `/favicon.ico`.

## v1.6 — modo escuro
- Botão claro/escuro na barra superior (e no Fiscal × Contábil). Sem escolha feita, segue o tema do
  Windows; a escolha fica guardada neste computador e vale para todas as abas.
- Cores do modo escuro definidas uma vez (tokens em `dmf_ds.css`); telas ajustadas onde havia cor
  fixa (botões, destaques em amarelo, barra de progresso, diálogo, tela Fiscal). Impressão e PDF
  saem sempre no claro.
- Tela Empresas abre com a marca em destaque (símbolo, nome e "Conciliação e análise contábil");
  com nenhuma empresa cadastrada, mostra "Bem-vindo ao Saldovera". Nas demais telas a marca segue
  discreta na barra, para não tirar espaço dos números.

## v1.6.1
- DRE impressa: data e assinaturas ficam na mesma folha da demonstração (folha mais compacta no
  papel; o bloco de assinaturas nunca é separado nem vai sozinho para uma página nova). A impressão
  não traz mais o endereço da página, a data e "1/2" do navegador por cima do documento.

## v1.7 — planilhas e varredura
- Excel do Conciliador de Razão refeito: aba **Resumo** (números do Razão, % conciliado, saldo em
  aberto conferido com o saldo final, idade do saldo por faixa de dias, em aberto por mês), aba
  **Em aberto** como tabela do Excel (filtro, total que acompanha o filtro, saldo acumulado, dias e
  faixa de idade com destaque, coluna de observação para o cliente), **Conciliações** (uma linha por
  conciliação, tipo em português, totais) e **Lançamentos conciliados** (cada lançamento com o nº da
  conciliação). Números como número (sem o triângulo verde), fonte Arial, pronto para imprimir.
- Excel da DRE: cabeçalho centralizado, cabe numa folha ao imprimir, data e assinaturas salvas no
  final, aba Contas formatada com total.
- Conciliação: o financeiro é escolhido pelo mesmo período do extrato; a tela abre no mês mais
  recente que tem os dois arquivos; se extrato e financeiro forem de meses diferentes, aparece um
  aviso (antes a diferença comparava agosto com julho sem avisar).
- Painel: regime tributário pode ser escolhido ou alterado na "Base da empresa".

## v1.8 — varredura de melhorias nas ferramentas
Inspirada no que ferramentas profissionais de conciliação fazem (Xero, FloQast/BlackLine, Omie, NetSuite).
- **Razão — situação e observação por lançamento**: lápis em cada linha para marcar "Aguardando o cliente",
  "Em análise", "Ajustar na Domínio" ou "Justificado, permanece", com observação livre. Filtro por
  situação e as duas colunas saem no Excel em aberto. Fica na trilha.
- **Razão — revisão da conta**: botão "Marcar como revisada" guarda quem revisou, quando e com que saldo em
  aberto; se algo mudar depois (novo saldo ou outra quantidade de itens), a tela avisa que a revisão
  ficou desatualizada.
- **Demonstrativos — Balanço Patrimonial**: nova aba ao lado da DRE, a partir do Balancete: ativo e
  passivo + PL em circulante/não circulante, saldo final × saldo inicial, análise vertical (% do ativo),
  detalhe de 2 a 5 níveis, conferência ativo = passivo + PL (com o resultado do período em linha própria
  quando o Balancete não está encerrado), assinaturas, impressão numa folha e Excel.
- **Cópia diária automática do banco** ao abrir o Saldovera (guarda as 10 últimas em `copias_diarias`);
  o backup manual não leva essas cópias.
- Testes: 172 passando (balanço, notas/revisão, Excel com anotações, cópia diária).

## v1.9 — fechamento do mês, memória, busca geral e saldo por pessoa
Primeira leva das propostas validadas (documento "Saldovera — propostas de melhoria para validar").
- **Fechamento do mês (checklist) no painel da empresa**: 9 itens por competência — extrato, financeiro,
  notas da Domínio, movimentos com decisão, Balancete, saldo do banco × Balancete, Razão revisado (conferidos
  pelo Saldovera) e arquivo importado na Domínio / demonstrativos enviados (marcados por você). Cada item
  pode ser marcado como feito ou "não se aplica", com responsável e observação; item com diferença ou fora
  do mês exige explicação. Troca de mês no próprio quadro.
- **Tela Empresas como painel da carteira**: cada empresa mostra o mês mais recente, quantos itens do
  fechamento estão concluídos e se há diferença.
- **Saldo do banco × Balancete**: o saldo final do extrato (último saldo diário do PDF ou LEDGERBAL do OFX,
  que agora é guardado) é comparado com a conta banco no Balancete do mesmo mês. Aparece no checklist e no
  quadro "Fechamento" da Conciliação.
- **Memória das aprovações na Conciliação**: o que você aprovou em outro extrato da empresa (mesmo
  histórico, mesmo sentido, sempre a mesma conta) vira sugestão "Memória" com o motivo; regra explícita
  continua vencendo; histórico aprovado com contas diferentes não sugere nada. Nada é aprovado sozinho.
- **Busca "onde está esse valor?" (Ctrl+K ou botão Buscar)**: procura valor exato ou palavras no extrato,
  financeiro, notas de entrada/saída, Razão e Balancete da empresa; cada resultado leva à ferramenta já
  filtrada.
- **Razão — saldo em aberto por pessoa**: botão "Por pessoa" agrupa o que está em aberto por cliente ou
  fornecedor lido do histórico (nome, CNPJ ou CPF), com saldo, valor com mais de 90 dias e data mais antiga;
  clicar filtra os lançamentos. Nova aba "Por pessoa" no Excel em aberto.
- Correção: a "última atividade" da lista de empresas passa a considerar os extratos importados.
- Testes: 181 passando.

## v1.9.1 — listas, comparação pelo ano anterior, Fiscal × Contábil e índices financeiros
- **Listas suspensas no padrão do Saldovera** (todas as telas): a lista que abre deixou de ser a do
  Windows; tem o mesmo visual, funciona no modo escuro, dentro de janelas e pelo teclado. A setinha das
  listas também ficou igual em todas as telas.
- **Comparação por regra com o mesmo período do ano anterior**: a DRE do 1º trimestre de 2026 já abre
  comparada com o 1º trimestre de 2025 (quando esse Balancete foi importado); o Balanço compara com a mesma
  data do ano anterior e, sem ele, com o início do período. Você continua podendo escolher outro Balancete
  ou nenhum; a tela diz quando a comparação veio da regra e qual Balancete falta importar.
- **Fiscal × Contábil no padrão das outras ferramentas** (/fiscal): barra superior, os dois PDFs lado a
  lado, resultado com totais e situação por grupo, regras da empresa visíveis (acumuladores → conta, com o
  nome da conta), última conferência guardada e ZIP de evidências. Mesmo cálculo de antes; a tela antiga
  segue em /fiscal-antigo. Empresas sem regras ficam bloqueadas, com o aviso. O painel mostra a última
  conferência.
- **Radar: "Índices financeiros"** (antes "Indicadores"), cada índice com cor contínua de vermelho (ruim)
  a verde (bom) por faixas gerais de referência, rótulo ruim / atenção / bom e a faixa no tooltip.
- Testes: 184 passando.

## v1.9.2 — modo só financeiro, com conferência de saldo
- **Conciliação sem extrato**: no quadro "Extrato bancário", o botão "Não tenho o extrato: usar só o
  financeiro" transforma o relatório financeiro do mês na lista de movimentos a classificar (a pessoa e a
  descrição do financeiro já entram, e as regras, a memória e as notas da Domínio continuam valendo).
  Nada é aprovado sozinho e o arquivo da Domínio só leva o que você aprovar.
- **A prova passa a ser o saldo**: saldo inicial da conta + movimento do financeiro = saldo esperado, comparado
  com o saldo final que o banco mostra (digitado na janela). O saldo inicial vem do Balancete do mês anterior;
  se não houver, do saldo impresso no próprio financeiro; ou do que você digitar. Se o financeiro e o
  Balancete discordarem no saldo de abertura, a tela avisa.
- **Se não fecha**: a tela diz o valor da diferença e, havendo extrato real do mesmo período importado, lista
  o que só o banco tem (tarifa, rendimento, IOF) e quanto da diferença é só de centavos.
- O fechamento do mês passa a contar o mês feito só pelo financeiro ("n de m contas, x só pelo financeiro") e
  o item "Saldo do banco confere com o Balancete" usa o saldo informado.
- Internamente: o financeiro vira um "extrato virtual" (origem `financeiro`), então decisões, memória e
  exportação seguem o mesmo caminho de sempre. Rotas novas em `/api/v17/.../financeiro-unico`.
- Testes: 195 passando.

## v1.9.3 — testes com outra empresa (SC AGRO, Itaú): extrato Itaú, lotes do dia e Gerente MAX
Testado com o extrato Itaú e o financeiro Gerente MAX de agosto/2026 da SC AGRO (499 movimentos no banco,
1.924 no financeiro).
- **Novo leitor: extrato Itaú Empresas em PDF** ("Lançamentos do período"). Lê titular, CNPJ, agência e
  conta, a razão social e o CNPJ/CPF da contraparte (inclusive nomes quebrados em 2 ou 3 linhas e na virada
  de página) e confere cada "SALDO TOTAL DISPONÍVEL DIA" com o saldo anterior + movimentos lidos; se um dia
  não fecha, a importação é bloqueada. Guarda o saldo final para o fechamento do mês.
- **Gerente MAX de outras empresas**: a razão social não depende mais de o endereço começar com "RUA", e a
  conta é lida também no formato "ITAU|8885|99786-9". O saldo anterior impresso passa a ser lido e a
  conferência do relatório usa saldo anterior + movimento. Lançamentos impressos com 1 centavo diferente do
  quanto o saldo do próprio relatório andou (frete guardado com 3 casas) ficam marcados e somados no aviso;
  nenhum valor é alterado.
- **Vínculo do financeiro com a conta**: deixou de exigir "Santander"; confere o banco e a agência impressos,
  e ignora zeros à esquerda na conta (0099786-9 = 99786-9).
- **Titular do extrato**: com o CNPJ completo igual ao da empresa, o nome curto do banco ("SC AGRO") não
  bloqueia mais a importação.
- **Lote do dia no confronto**: quando tudo o que sobrou num dia soma igual nos dois lados (SISPAG, Sem
  Parar, valores repetidos), o dia fecha como lote, com a diferença de centavos exibida. Com a SC AGRO, os
  ~1.600 lançamentos sem par viraram 31 lotes e nenhuma pendência. A aba de pendências lista os lotes.
- **CNPJ da contraparte na sugestão**: mesmo CNPJ ou mesma raiz da empresa sugere "Transferência" (média),
  exceto quando o financeiro pareado diz outra coisa (ex.: fatura de cliente). Empresas do grupo também são
  reconhecidas pelo CNPJ da coluna do extrato.
- **Modo só financeiro**: saldo inicial vem do "SALDO ANTERIOR" impresso no financeiro (quando não há
  Balancete); diferença abaixo de R$ 1,00 aparece como "só de centavos" (amarelo); com o extrato importado,
  mostra a conferência dia a dia e quanto da diferença é arredondamento do próprio financeiro.
- Testes: 205 passando (PDFs sintéticos no layout do Itaú e do Gerente MAX; teste opcional com os PDFs reais
  via DMF_TEST_DOCUMENTS).

## v1.9.4 — trocas de tela sem "pulos" e Conciliação mais rápida de usar
### Telas
- **Conteúdo aparece pronto**: cada tela mostra a barra e o título na hora e revela o conteúdo de uma vez,
  com um esmaecimento de 0,16 s, quando os dados da primeira carga chegam (teto de ~1 s). Fim dos
  "pulos" de layout: índice CLS medido caiu para 0 em todas as ferramentas (antes: Radar 1,14; Painel 0,31;
  Fiscal 0,29; Razão 0,12; Conciliação 0,11; Demonstrativos 0,06).
- **Barra superior estável**: desenhada antes da primeira pintura e com o símbolo embutido (não pisca).
- **Painel mais rápido**: as 8 consultas da tela saem juntas em vez de 5 esperas em fila.
- **Claro/escuro com esmaecimento** de 0,24 s em vez de corte seco.
- **Tokens de movimento** (`--dur-1/2/3`, curvas de entrada/saída) com base na IBM Carbon e na Microsoft Fluent;
  tudo desligado com "reduzir movimento" do Windows.
- **Opcional**: transição entre ferramentas pelo próprio navegador (sublinhado amarelo desliza, conteúdo
  esmaece). Liga com `?transicao=1` em qualquer endereço e desliga com `?transicao=0`. Custa ~0,2 s por troca.

### Conciliação
- **Lançamentos agrupados** (visão padrão; "Linha a linha" continua disponível): parecidos viram um grupo
  (mesmo cliente/fornecedor, ou mesmas 3 primeiras palavras do histórico, no mesmo sentido), com quantidade,
  total, quantos já aprovados e a conta. "Aprovar 25" aprova o grupo com a conta digitada ou com a sugerida
  em cada linha; depois oferece "Usar sempre (regra)". A lista da SC AGRO caiu de 66.997 px para ~6.000 px
  de altura; a da Grãos, de 30.823 px para ~4.900 px.
- **Motivo curto**: o "Por quê" mostra 2 linhas e o texto inteiro ao passar o mouse.
- **Barra de ação presa no rodapé**: seleção com quantidade e soma, conta para preencher, aprovar e limpar.
- **Teclado**: ↑ ↓ andar, Espaço selecionar, A aprovar, C escolher a conta, Enter abrir o grupo, Esc limpar.
- **Desfazer**: toda aprovação mostra "Desfazer" no aviso (e Ctrl+Z), em vez de pedir confirmação antes.
- **Soltar arquivos em qualquer lugar da Conciliação**: o Saldovera reconhece extrato, financeiro e notas da
  Domínio e abre a prévia no quadro certo (vários de uma vez); Razão, Balancete, Comparativo e Resumo por
  Acumulador dizem em que ferramenta entram. O reconhecimento agora distingue as notas da Domínio e o Razão
  (antes caíam como financeiro) e lê só as 2 primeiras páginas.
### Plano de contas
- **Classificação repetida na Domínio não bloqueia mais a importação** quando as contas repetidas são analíticas
  (caso da SC AGRO: 489 e 1657 em 2.1.4.01.021). O Saldovera trabalha pelo código reduzido, mantém as duas e
  mostra o aviso na prévia. Continua bloqueando código reduzido repetido e classificação repetida com subcontas,
  agora dizendo quais contas e em que página.
### Notas da Domínio grandes
- **Relatório de Entradas/Saídas do ano inteiro** (SC AGRO: 571 páginas, 55 MB, 38.518 notas) agora importa:
  o limite de envio subiu para 150 MB nesse relatório e o leitor processa em blocos de 20 páginas,
  liberando a memória a cada bloco (antes guardava ~15 MB por página e esgotava a memória). A leitura roda
  fora da fila principal: as outras telas continuam respondendo enquanto ela termina (~2,5 min nesse caso).
  A tela avisa quando o arquivo é grande. O reconhecimento por "soltar arquivo" também aceita esse tamanho.
### Contas bancárias
- **Selo do banco** ao lado do nome (IT, SA, BR, BB, CX, BTG…), reconhecido pelo COMPE ou pelo nome, nas cores
  do Saldovera.
### Testes com os 7 documentos da SC AGRO
- **Comparativo de Movimento — correção de valor**: valores mensais de R$ 100 milhões ou mais encostam no valor
  da coluna anterior no PDF e o leitor perdia o primeiro dígito (SC AGRO: R$ 700 mi a menos de receita e R$ 500 mi
  a menos de custos; a conferência Comparativo × Balancete do Radar acusava). Agora a linha inteira é lida e cada
  valor tem de terminar na borda da sua coluna. O Comparativo da Grãos é lido igual ao de antes.
- **Comparativo com qualquer número de meses** (antes só 8 ou 12; SC AGRO tem jan–set = 9) e com até 400 páginas
  (antes 60; SC AGRO tem 63). A leitura (~15 s) não trava as outras telas.
- **Mensagem de erro do Radar** ao importar relatório: caixa com o motivo e o que fazer, em vez de uma linha
  vermelha corrida.
- **Excluir extrato ou relatório financeiro** na Conciliação (botão "Excluir" ao lado da lista): mostra antes o que
  sai (movimentos, lançamentos aprovados, respostas do cliente, modo só financeiro ligado) e só exclui com
  confirmação. O arquivo original continua guardado; a exclusão fica na trilha de auditoria.
- O link "usar só o financeiro" aparecia só depois de trocar de extrato em alguns casos; agora aparece ao abrir.
- Testes: 213 passando.


## v1.9.5 — todas as contas da empresa (matriz, filiais, Itaú, Bradesco, BTG) no modo só financeiro
Testado com os 16 relatórios do Gerente MAX de agosto da SC AGRO (9 estabelecimentos) e os extratos/OFX
de cada conta. Os 16 importam e fecham com o banco (diferença máxima de R$ 0,11, arredondamento do ERP).
- **Gerente MAX — linha da conta**: além de `ITAU|8885|99786-9 BA`, lê `BRADESCO 7914 38-8 GO`,
  `ITAU 8885 99587-1 ES` e `BANCO BTG 50/02094657-0` (antes 14 dos 16 eram recusados com "Conta bancária não
  identificada"). Guarda a UF impressa (`uf_printed`).
- **Vínculo financeiro × conta**: conta curta com dígito (Bradesco `45-0`) passa a valer; "BANCO BTG" casa
  com a conta "BTG PACTUAL"; agência impressa sem um dígito (`885` para `8885`) com a conta completa conferida
  vira aviso em vez de bloqueio; relatório emitido com o CNPJ da matriz é aceito numa filial cadastrada à
  parte (mesma raiz de CNPJ e conta da filial conferida), com aviso.
- **Extrato Bradesco PDF (Net Empresa)**: leitor novo. Histórico que quebra acima e abaixo da linha do valor,
  saldo conferido linha a linha, totais conferidos com a linha "Total"; "Últimos Lançamentos" (dias após o
  período) e "Saldos Invest Fácil" não entram. Extrato sem movimento explica que não precisa importar.
- **OFX do Bradesco**: valores com vírgula decimal; saldo sem data (é o do momento da emissão) não é usado
  como fechamento; OFX vazio explica que a conta não teve movimento.
- **Itaú "Lançamentos do período"**: aceita a linha "SALDO EM CONTA CORRENTE" (extrato tirado no meio do
  dia) como aviso, sem bloquear.
- **Transferências entre contas**: o valor igual em outra conta no mesmo dia só vira transferência se o
  financeiro não nomear um terceiro. Na SC AGRO, 53 de 251 "transferências" eram coincidência de valor
  (ex.: recebe R$ 1.500.000 de um cliente e paga R$ 1.500.000 a um fornecedor no mesmo dia).
- **Filial cadastrada como outra empresa** (mesma raiz de CNPJ): o par da transferência é procurado também
  nas contas dela e sugere a conta da filial cadastrada em "Empresas do grupo" (só data e valor são lidos).
- Identificação diz o que fazer com o extrato mensal Itaú e o PDF do BTG (ainda sem leitor: usar o PDF de
  lançamentos ou o OFX).
- **Onde está a diferença** (modo só financeiro com o extrato importado junto para conferir): a diferença é
  decomposta em saldo inicial do financeiro × saldo anterior do extrato, lançamentos só no banco, lançamentos
  só no financeiro (novo) e centavos entre pares, com o "não explicado" separado. Só compara as datas que o
  extrato cobre (extrato de 31/08 a 03/09 avisa em vez de acusar agosto inteiro). Nas contas da SC AGRO com
  diferença (Itaú matriz 0,11, Itaú PI −0,04, Bradesco matriz 0,04, Itaú SP −0,01) a diferença ficou 100%
  explicada (ex.: Bradesco: 4 rendimentos Invest Fácil de centavos que o financeiro não lançou).
- Extrato de conta de filial (CNPJ da filial, mesma raiz) entra na matriz quando a conta é a cadastrada;
  extrato Bradesco (sem titular impresso) e OFX sem titular entram quando agência + conta batem com a conta
  cadastrada.
- **Arquivo da Domínio fecha com o saldo do extrato** (modo só financeiro com o extrato importado para
  conferir): par com diferença de centavos vai pelo valor do banco (o do financeiro fica anotado); o que só o
  banco tem (rendimento, tarifa, IOF) entra como lançamento a classificar; o que só o financeiro tem fica
  "fora do banco" e não pode ser aprovado. Aprovação feita antes de um ajuste pede revisão e trava a
  exportação. **Prova do arquivo** no topo dos lançamentos: saldo inicial + lançamentos = saldo do banco.
  Nas 16 contas da SC AGRO, com os extratos de agosto, todas fecham exatamente (ex.: Bradesco matriz:
  4 valores ajustados + 4 rendimentos de centavos incluídos).
- **Contas do mês**: cartões com todas as contas da empresa (financeiro/extrato importados, fecha com o
  banco, reconhecidos, aprovados); clique abre a conta. Conta em modo só financeiro abre nele.
- **Importação em lote**: solte todos os arquivos do mês (ou "Importar arquivos do mês"): cada um vai para a
  conta impressa nele, PDF do banco tem preferência sobre OFX, repetidos e sem leitor ficam de fora com o
  motivo; opção "só o financeiro" já cria o modo com o saldo do banco no último dia do financeiro. SC AGRO:
  57 arquivos → 32 importados em uma vez, 16 contas prontas.
- OFX do Itaú (ACCTID = agência + conta) reconhecido; extrato Bradesco vazio explica que não precisa importar.
- `ARQUITETURA.md`: mapa de telas, rotas por prefixo, leitores e fluxo do motor.
- Testes: 233 passando (+ teste opcional com os arquivos reais via DMF_TEST_DOCUMENTS).


## v1.9.6 — agentes
Tela nova **Agentes** (`/agentes`): conexão com a IA (desligada, Claude/Anthropic ou modelo local tipo Ollama),
autorização por empresa, esconder CNPJ/CPF/contas, catálogo dos agentes e registro de uso. IA vem **desligada**;
nada sai do computador sem provedor configurado + empresa autorizada. Nenhum agente aprova ou lança.
- **Classificador (IA)** — Conciliação → "Sugerir contas (IA)": a IA recebe os grupos sem contrapartida, o plano,
  as regras e as decisões já aprovadas na empresa e sugere a conta por grupo. Aparece como "Sugestão da IA" com o
  motivo; conta fora do plano é descartada; só vale depois da aprovação.
- **Revisor** (sem IA) — Conciliação → "Revisar": entrada contra custo/despesa, saída contra receita, pagamento na
  conta de clientes / recebimento na de fornecedores, valor muito acima do normal da conta, possível duplicidade
  (só quando os movimentos não foram confirmados pelo extrato).
- **Investigador de diferenças** (sem IA) — modo só financeiro com extrato: data trocada, sinal invertido,
  algarismos trocados, lançamento agrupado × separado, tarifas/rendimentos, o que falta e o que sobra.
- **Mensagem ao cliente** — texto para WhatsApp ou e-mail com os pendentes agrupados; modelo local sem IA, a IA
  reescreve quando ligada.
- **Analista financeiro e tributário** — quadro no Radar 360 e nos Demonstrativos: leitura automática por regras
  (liquidez, caixa, endividamento, dívida de curto prazo, margens, peso dos tributos, IRPJ/CSLL × resultado,
  limite do Lucro Presumido, saltos de saldo, natureza invertida, receita fora do padrão, Comparativo × Balancete)
  e **parecer escrito pela IA** (resumo, situação, pontos com números, perguntas ao cliente, próximos passos),
  guardado com data/modelo e marcado quando os números mudam. Não sai na impressão.
- Correção: o quadro Analista usa a sessão da página (`window.DMF.token`) em vez de abrir outra.
- Limitação: a chamada real à API da Anthropic não pôde ser exercitada neste ambiente (sem acesso à internet);
  os testes usam transporte falso. Faça o "Testar conexão" na tela Agentes depois de colocar a chave.
- Testes: 244 passando.


## v1.9.7 — Vera, leitor de layouts e mascote
- **Pergunte à Vera** (botão no canto de todas as telas da empresa): perguntas em português sobre os dados,
  somente leitura. Consultas locais — lançamentos do mês de todas as contas, ranking (sem transferências entre
  contas próprias), contas que fecham com o banco, notas da Domínio por pessoa/mês, indicadores do Balancete,
  busca geral por valor/texto. Sem IA, um interpretador por regras atende as perguntas comuns ("quanto pagamos de
  frete em agosto?", "quais contas não fecham?", "maiores fornecedores", "notas do fornecedor X", "liquidez");
  com IA, a Vera escolhe as consultas e escreve a resposta só com os números devolvidos. Cada resposta traz
  "Ver dados" com a tabela que a sustenta. Testado na SC AGRO: frete de agosto = 1.007 saídas, R$ 8.251.318,62.
- **Leitor de layouts** (agente "Leitor"): receita de leitura (JSON) aplicada por um motor local; a IA só
  escreve a receita a partir das 2 primeiras páginas, o arquivo inteiro é lido e a receita só é aceita se o saldo
  fechar linha a linha (ou saldo final/totais). Se falhar, a IA corrige uma vez com o erro. Aprovada, fica na
  biblioteca (pasta de dados) e vale nos próximos meses sem IA. Na Conciliação, arquivo não reconhecido mostra
  "Ensinar o Saldovera a ler este arquivo". Tela Agentes lista os layouts.
- **Extrato BTG Pactual em PDF** passa a ser lido (primeira receita embutida): ordem decrescente, histórico nas
  linhas vizinhas, saldo conferido linha a linha — SC AGRO agosto: 65 movimentos, iguais ao OFX.
- **Mascote "Vera"** (desenho próprio): o corpo é o ícone do Saldovera e a faixa amarela da marca vira o cinto;
  cada agente tem cor e objeto (Analista, Investigador, Revisor, Classificador, Mensageiro, Leitor, Vera) e
  estados parado / pensando / pronto / alerta. Aparece no Analista, nos diálogos dos agentes, na investigação de
  diferenças, na tela Agentes e na Vera. Animação desliga com "reduzir movimento" do sistema.
- Extrato mensal do Itaú (mistura conta e aplicação automática) continua sem leitor: use o PDF de lançamentos ou o OFX.
- Testes: 250 passando.

## v1.9.8 — Controle de documentos, auditoria da ECD, bateria do leitor de layouts e nova marca

### Controle de documentos da carteira (`/controle`, API `/api/v20/controle`)
- Acesso na tela inicial, com o resumo do mês anterior. Funciona para todas as empresas do escritório, mesmo as que não
  usam o Saldovera para conciliar (CNPJ ou CPF).
- Por empresa: documentos esperados todo mês (extrato de cada conta, de cada aplicação, financeiro, outro), com vigência
  para conta aberta/encerrada no meio do ano. "Trazer contas do Saldovera" sugere a lista a partir das contas cadastradas.
- Por documento e mês: pendente, parcial, recebido, conferido ou não se aplica, com observação, quem e quando. Empresa sem
  documentos detalhados é controlada pelo mês inteiro.
- Recebido × conferido: o Saldovera marca sozinho só "recebido (importado)" quando o extrato/financeiro daquela conta foi
  importado cobrindo o mês; "conferido" é sempre uma pessoa.
- Prazo padrão (dia do mês seguinte) e prazo por empresa; atraso em dias; cobranças registradas (canal, observação) e
  mensagem de cobrança com exatamente o que falta (copiada, nunca enviada pelo Saldovera).
- Visões: Painel (percentual completo, em atraso, parciais, a conferir, quem cobrar, o que trava por tipo de documento,
  evolução no ano, por equipe/responsável), Empresas (filtros, seleção e marcação em lote, teclado) e Ano (matriz 12 meses).
- Importação da planilha de controle do escritório (abas Empresas, Pendências, Observações e quadro de evolução):
  prévia antes de gravar; "Recebido" da planilha antiga entra como Conferida; anotação no nome vai para a observação;
  reimportar não sobrescreve o que a equipe já registrou. A evolução antiga (só totais) aparece marcada como "planilha".
- Trilha de cada alteração. Empresa que sai da carteira fica inativa, com o histórico.

### Auditoria da ECD (`/ecd`, API `/api/v20/company/{id}/ecd`)
- Lê o TXT da ECD (leiaute 9) e confere estrutura e totalizadores, abertura, plano de contas (hierarquia, natureza, nível
  das analíticas, I051/I052), saldos periódicos (equação, continuidade, soma zero, débitos/créditos = lançamentos),
  lançamentos e partidas (soma, conta, histórico, datas, extemporâneos), encerramento do resultado (I350/I355 × lançamentos
  E), Balanço (somas, Ativo = Passivo, linha × I155), DRE (linha × I355) e signatários.
- Três classes: erro comprovado (regra do Manual do Leiaute 9 provada no arquivo), alerta para revisão (aviso do PGE ou
  ponto contábil: natureza invertida, resultado não encerrado, 4ª fórmula, diferença com Balancete/extrato do Saldovera) e
  não verificado aqui (plano referencial da RFB, Junta, assinatura, municípios, versão do PGE).
- Cada apontamento: regra, linha do arquivo, conta, lançamento, período, evidência numérica, como investigar e onde corrigir.
  Repetições agrupadas. Relatório copiável e para impressão; histórico de auditorias; original guardado; nada é alterado.
- Geração da ECD pelo Saldovera: etapa futura, depende de dados que o Saldovera não tem (lista em `/api/v20/ecd/lacunas`).

### Leitor de layouts
- Bateria com 19 documentos sintéticos difíceis e 11 receitas erradas que têm de ser bloqueadas; receitas genéricas leem
  igual aos leitores nativos nos 18 PDFs reais do cliente de teste (teste opcional com `DMF_TEST_DOCUMENTS`).
- Correções do motor: cabeçalho repetido no meio da página, fronteira de colunas de texto pelo rótulo, texto que transborda
  para coluna numérica, `fim`, `arredondamento_centavo`, aviso de linha com cara de movimento pulada por `ignorar`.

### Marca
- Paleta Petróleo & Âmbar, símbolo "S com visto", wordmark saldo**vera** ("o saldo que confere"), favicon e ícones novos.
- Mascote Vero (coruja-buraqueira) substitui o robô: aparece só na conversa (Pergunte ao Vero), na espera e em telas
  vazias; resultados sérios levam o selo "Escrito por IA · revise" ou "Regras do Saldovera". Opção "Mostrar mascote".

### Limitações
- O controle de documentos é local (SQLite deste computador). Para a equipe inteira usar a mesma base é preciso decidir
  uma instalação central (o servidor hoje só aceita acesso da própria máquina).
- A auditoria não substitui o PGE: regras que dependem de tabelas oficiais ou da versão do programa ficam como "não
  verificado aqui". Nenhum arquivo real de ECD da Domínio foi testado nesta versão (só ECD sintética).

## v1.9.8.1 — importar a carteira com qualquer planilha e excluir empresa
- Importação da carteira aceita qualquer aba com as colunas Empresa (ou Razão social/Nome) e CNPJ / CPF, em qualquer
  ordem; CNPJ salvo como número no Excel tem os zeros à esquerda recompostos. Planilha-modelo para baixar no diálogo.
- Excluir empresa na tela inicial (lixeira na linha): exige digitar o nome; antes de apagar guarda backup completo em
  `<dados>/exclusoes/<empresa>_<data>/` e move para lá as pastas de arquivos da empresa. O Controle de documentos não muda.

## v1.9.9 — pacote de melhorias apontadas pelos usuários

### Controle de documentos
- **Equipes e pessoas** (aba Equipes): cadastro das pessoas do escritório, com papel (supervisor ou analista) e equipe.
  O cadastro nasce sozinho de quem já está nas empresas da carteira. Renomear alguém ou mudar de equipe leva junto as
  empresas dela; excluir pergunta quem assume. Renomear a equipe atualiza empresas e pessoas.
- **Atribuir em lote**: na aba Empresas, selecione as empresas e use "Atribuir responsável" — a empresa passa a contar
  na equipe da pessoa escolhida. Dá para desatribuir (sem responsável) e trocar só a equipe.
- **Tributação automática**: a empresa sem regime na carteira usa o regime do cadastro dela no Saldovera.
- **Alerta "mandaram menos que no mês passado"**: documento recebido no mês anterior e pendente agora aparece no painel,
  na lista (filtro) e na gaveta da empresa, para confirmar com o cliente.
- **Arquivo que abrange vários meses** já marca todos os meses que ele cobre (continua valendo para meses retroativos).
- **Gráfico de evolução**: mês sem nenhum registro deixa de ser desenhado como "sem registro" (barra cheia) e vira um
  contorno vazio — não dá mais a entender que ninguém enviou nada. Meses futuros repetidos pela planilha antiga não
  entram como histórico.

### Radar 360
- Índices financeiros em três tons da marca: vermelho (ruim), **âmbar** (atenção) e verde (bom) — sem o verde-limão.
- **Contas viradas no Balancete** (natureza invertida) passam a ser o primeiro ponto da lista, destacadas em vermelho
  como "Urgente", com a contagem no alto do quadro.

### Demonstrativos
- **Marca do escritório**: em "Dados do escritório" (tela inicial) cadastre nome e logotipo; a DRE e o Balanço passam a
  sair com a faixa do escritório no topo e "Elaborado por …" no rodapé, na tela, na impressão e no PDF.

### Correções apontadas na SC AGRO
- **Balancete**: nome de conta longo invadindo a coluna de valores ("…LT0D,A00") fazia a linha ser recusada. O leitor
  refaz a linha na ordem em que a Domínio escreveu os caracteres. As 1.264 contas do Balancete da SC AGRO passam a ser
  lidas sem nenhuma rejeição.
- **DRE "Não confere com o Balancete"**: conta analítica fora da hierarquia do plano (3.1.7.01.002 sem 3.1.7 e 3.1.7.01,
  que a Domínio imprime sob 3.1.6) fazia o grupo ser contado em dobro. Agora vale o que o plano aprovado diz, e a
  demonstração avisa qual conta está fora da hierarquia para corrigir na Domínio.
- **Conciliador de Razão**: no Razão consolidado a linha do CNPJ traz "Emissão: dd/mm/aaaa" junto, e a data entrava no
  CNPJ; as colunas "Cta.C.Part." e "Filial" passam a ser lidas pela posição do cabeçalho.

### Fiscal × Contábil
- **Um Resumo por Acumulador por estabelecimento**: a Domínio não consolida esse relatório. A tela aceita vários PDFs e
  o Saldovera soma acumulador por acumulador, exigindo mesma raiz de CNPJ e mesmo período, recusando arquivo repetido ou
  do mesmo estabelecimento, e conferindo a soma com os totais impressos de cada arquivo.

### Limitações desta versão
- O confronto Fiscal × Contábil continua homologado só para a empresa 743 (Grãos da Terra): as regras de acumulador ×
  conta são dela. Para rodar na SC AGRO é preciso montar e aprovar as regras dessa empresa.
- Nenhuma ECD real foi testada; a auditoria não substitui o programa oficial (PGE).

## v1.9.10 — conclusão do pacote, bateria de testes da Conciliação e Vero mais esperto

### Itens do pacote que faltavam
- **Relatório de líquidos da folha na Conciliação** (configuração → passo 6 "Documentos adicionais", opcional):
  importe o relatório de líquidos da Domínio Folha (salário, férias, rescisão, 13º, adiantamento) em PDF, CSV ou XLSX e
  informe a conta da folha de cada tipo. A saída do banco igual ao líquido de um funcionário (com o nome no histórico ou
  valor único na folha) ou ao total da folha paga em lote recebe a sugestão **Folha**, com o nome no histórico. Vale a
  folha da competência do pagamento e a do mês anterior. Só sugere: nada é aprovado sozinho. A leitura é recusada se a
  soma dos líquidos não bater com o total impresso. Pode excluir o relatório quando quiser.
- **Fiscal × Contábil para qualquer empresa**: regras de acumulador × conta por empresa, montadas na própria tela
  ("Listar acumuladores e contas dos PDFs" → editar → aprovar). Sem regras aprovadas, a empresa não compara (a 743
  continua com as regras homologadas).
- **Arquivos carregados pelo Controle**: na gaveta da empresa, "Arquivos do mês" — extratos e financeiros reconhecidos
  entram direto na base da empresa (prontos para a Conciliação) e marcam o documento; o resto fica guardado no mês.

### Bateria de testes da Conciliação (`ferramentas/bateria_conciliacao.py`, 35 verificações)
Rodada na cópia da base da SC AGRO (16 contas, até 1.924 movimentos por conta). Achados e correções:
- **Travamento**: a aprovação, os agentes de IA (chamada de rede de até 180 s) e a leitura de extrato, financeiro,
  plano e notas rodavam no laço principal do servidor — enquanto um calculava, todas as telas paravam. Agora rodam em
  segundo plano: o servidor responde em 0,07 s durante aprovações simultâneas (antes 2,4 s).
- **Lentidão**: o cálculo do motor caiu de 0,8 s para 0,48 s na maior conta (normalização de texto com cache).
- **Erros 500**: corpo JSON malformado agora é 400 e item de decisão em formato errado é 422.
- **Concorrência**: o banco espera até 30 s por outro gravador em vez de falhar com "database is locked"; 19
  aprovações em paralelo e aprovar/reabrir a mesma linha ao mesmo tempo terminam coerentes com a trilha de auditoria.
- **Menu**: em telas de até ~1.500 px (notebook de 1.366 px) as últimas abas sumiam; agora vão para "Mais".
- **Folha**: limite de expansão de XLSX (zip-bomba), como nos extratos.
- Conferido sem achados: sessão/CSRF/origem/Host, IDs maliciosos, upload declarado de 900 MB e chunked de 120 MB,
  arquivo vazio/corrompido/executável renomeado, texto com script no histórico (exibido como texto), troca rápida de
  conta (a tela descarta resposta atrasada), soma das linhas = valor, sinal de entrada/saída, linha única por movimento.

### Vero (Pergunte ao Saldovera), sem IA
- Entende **assuntos por sinônimo**: tarifas bancárias, impostos e guias (DARF, DAS, FGTS, INSS, ICMS…), folha, juros e
  encargos, empréstimos e financiamentos, energia, água, telefone, combustível, frete, aluguel, aplicações, cartão.
- **Conta bancária** pelo nome ("no itaú", "bradesco mtz"), **faixa de valor** ("acima de 100 mil", "entre 1.000 e
  5.000"), "este mês", "mês passado", meses abreviados.
- Perguntas novas: **o que falta conciliar**, **saldo** das contas, **resumo do mês**, **comparação entre meses** e
  **como usar o Saldovera** (exportar, ligar a IA, importar, aprovar, folha, Controle, regras).
- **Continuação**: "e em julho?", "e de entrada?", "só no itaú", "e juros?" reaproveitam a pergunta anterior.
- Respostas com o mês anterior, a divisão por conta e os maiores lançamentos; pagamentos e recebimentos não somam
  transferências entre contas da própria empresa (informadas à parte); mês sem dados é dito claramente.
- Instantâneo a partir da 2ª pergunta (cache invalidado por qualquer gravação no banco).

### Agentes
- Quadro **"Como usar, em 3 passos"** no topo, mostrando o que já está feito: escolher a IA → autorizar a empresa →
  usar os botões nas telas (com onde fica cada agente).

### Limitações
- O leitor do relatório de líquidos foi validado com PDF/CSV/XLSX no formato padrão (nome, CPF, líquido, total); ainda
  não com um relatório real da Domínio Folha da SC AGRO.
- O Resumo por Acumulador real da SC AGRO ainda não foi lido pelo Fiscal × Contábil.

## v1.9.10.1 / v1.9.10.2
- **Importar sem relatório financeiro** (empresa nova, sem sistema financeiro): botão "Não tenho o financeiro: usar só o
  extrato" na Conciliação. As linhas do extrato viram o financeiro; motor, aprovação humana e arquivo da Domínio
  funcionam igual. Nada é aprovado sozinho; um financeiro de verdade importado depois passa a ser usado.
- **OFX "Titular não identificado"**: o OFX não traz titular; agora a conta cadastrada com o mesmo número identifica a
  empresa, e conta cadastrada sem número vai para confirmação na prévia.
- **Notas de Saídas "Total Geral 0,00"**: relatórios com milhar em ponto (9.494,11) passam a ser lidos.

## v1.9.11 — Extrato Santander Empresas
- Novo leitor do PDF do **Santander Empresas** (portal/app novo, "Períodos: … Data | Histórico | Documento | Valor |
  Saldo"), que antes dava "Extrato PDF não reconhecido". Junta o histórico em duas linhas (inclusive quando continua na
  página seguinte), coloca em ordem cronológica e confere o saldo **linha a linha**: se um lançamento faltar ou um valor
  for lido errado, a importação é bloqueada. O quadro de saldo do fim (ContaMax, limites) não entra.
- O Santander imprime o titular cortado em 40 caracteres; o nome agora confere quando é o começo exato da razão social
  (com pelo menos 25 letras/números). Nome diferente ou curto continua bloqueado; banco, agência e conta seguem conferidos.
- Testes: `test_santander_empresas_v1911.py` (PDF fictício no mesmo desenho). Conferido no extrato real de setembro
  (12 páginas, 296 lançamentos, saldo 1.917,23 → 11,38, contagem independente igual) — arquivo de cliente não versionado.

