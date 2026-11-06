# Saldovera v3.0.20 — integração no Git, segregação por empresa e Razão entre contas

Base: branch `melhoria/v300-plataforma` (equivalente à base v3.0.18 local) + pacote local
`Saldovera_v3_0_19_CPC51_OBSERVACOES_EXCEL.zip`. Branch: `melhoria/v3019-integracao`.

## Trazido do pacote local (antes só fora do Git)
- v3.0.18 integrada: Balancete SOULMV, Extrato Unificado Bradesco PJ e Raffinato (layouts de cliente); CNPJ do
  Plano Domínio só do cabeçalho.
- v3.0.19: DRE no modelo CPC 51 (adicional), observação integral e Excel das Contas do balancete no Razão.
- Gerado pelo `empacotar_avaliacao.py`, o pacote desta branch tem os mesmos arquivos da v3.0.19 local, com exceção das
  correções abaixo.

## Correções encontradas pela suíte completa (o pacote local tinha rodado 21 testes)
- Excel da DRE bloqueado: a mensagem volta a dizer o motivo (incompleta × revisão CPC 51 pendente).
- "conta(s)" → plural de verdade na revisão CPC 51.
- **Mudança de comportamento (desde a v3.0.18):** Plano de Contas Domínio em PDF sem CNPJ no cabeçalho não é importado.

## Segurança no modo com login
- Rotas sem empresa no endereço só abrem para membro se estiverem na lista `GLOBAIS_MEMBRO`; o resto é do
  administrador (padrão seguro da branch v301).
- Biblioteca de arquivos `/api/v2/library/<empresa>` passa pela checagem de empresa.
- Controle de documentos (carteira do escritório inteiro) vem desligado para membro; o administrador libera em
  Usuários › Ferramentas.
- Modo local (Windows) sem mudança.

## Conciliador de Razão
- Importa o Razão da Domínio também em **Excel (.xls/.xlsx)** e **vários arquivos de uma vez**, com a mesma prova de
  saldo do PDF.
- Nova ação **Cruzar contas**: pagamento lançado no Adiantamento × nota na conta do fornecedor (e qualquer outro par de
  contas importadas). Só sugere; aceito, concilia nas duas contas, marcado para reclassificar na Domínio. A conciliação
  dentro da conta continua igual.

## Testes e CI
- Suíte: 550 passaram, 36 pulados, 0 falhas (Python 3.13, fastapi 0.162).
- GitHub Actions roda a suíte em `main` e `melhoria/**`; `reportlab` em `requirements-dev.txt`.
- O teste da bateria de 84 casos não regrava mais arquivo versionado.

## Não homologado
Instalação no Windows, servidor online e impressão do PDF da DRE não foram testados. Os leitores Bradesco Unificado e Raffinato foram
validados só nos layouts testados. O cruzamento entre contas foi conferido em Razões reais de um cliente (base temporária),
e esses arquivos não estão no Git.

## v3.0.26 — relatórios financeiros de base (`financeiro_v326.py`)
- **Contas a pagar por plano de contas (analítico), PDF, situação pago**: um pagamento por título/parcela (valor bruto + ajuste),
  mesmo que o título esteja rateado em vários planos. Prova: soma de cada plano = total impresso e total geral; tolera só o
  arredondamento do rateio (até 1 centavo por linha rateada, avisado). Relatório sem "Situação: pago" é recusado. Pagos com
  cartão e em dinheiro são avisados (não aparecem título a título no banco).
- **Movimentações XLSX com "Conta de Pagamento"**: linhas rateadas por centro de custo do mesmo documento/data/conta viram um
  movimento; uma parte por conta de pagamento e mês, pelo mesmo lote do Extrato Analítico; caixa/dinheiro fica de fora;
  estorno negativo muda de lado com aviso; prova pelo líquido de Despesa/Receitas.
- Suíte: 588 passaram, 29 pulados, 0 falhas.

## v3.0.27 — Provisões do SPED Fiscal (`sped_provisao_v327.py`, tela `/provisao`)
- Para fiscal feito em outra unidade: notas de ENTRADA do SPED Fiscal (C100/C190, C500/C590, D100/D190) viram provisões
  (débito na conta do CFOP × crédito no fornecedor), no TXT de importação da Domínio (mesmo gerador validado da Conciliação).
- Provas: 0000/9999, contagem do 9900, soma dos CFOPs = valor de cada documento; CNPJ do SPED = empresa aberta.
- Regra por CFOP guardada por empresa (provisionar ou não lançar; conta de débito e, opcional, crédito); fornecedor por conta única
  ou por CNPJ; ICMS/IPI recuperáveis separados (opcional); data de entrada ou emissão. CFOP sem regra ou conta não analítica bloqueia.
- Canceladas/denegadas/inutilizadas e saídas ficam de fora. Excel de conferência e trilha de auditoria na exportação.
- Suíte: 594 passaram, 29 pulados, 0 falhas.

## v3.0.28 — Provisões do SPED: entradas, saídas e ICMS; tela no formato do Conciliador
- Saídas também (débito no cliente/caixa × crédito na conta do CFOP); devolução de compra no fornecedor; 5929 sugerido "não lançar".
- ICMS: destacado nas saídas (ICMS s/ vendas × ICMS a recolher) e cada ajuste do E111; conferido com o E110 (dez/25 e jan/26 da
  Rancho do Cupim: lançado = a recolher). Créditos de entrada/saldo credor: aviso (compensação não gerada).
- Por CFOP: documento a documento, agrupado por dia ou no mês; histórico por natureza (ex.: "VENDA DE MERCADORIA DO DIA 01/12/2025
  CONF. 210 NFC-E (258371 A 258580) - CONSUMIDOR FINAL - CFOP 5102"), editável com {doc} {participante} {periodo} {cfop} {competencia}.
- Exceção por documento (outras contas ou não lançar), lançado sozinho fora do agrupamento.
- Tela: lista de CFOPs à esquerda (Entradas, Saídas, Apuração) com situação; à direita a regra, os documentos e os lançamentos.
- Suíte: 597 passaram, 29 pulados, 0 falhas.

## v3.0.29 — SPED com IPI contado duas vezes no C190
- Documento cujo C190 soma o valor do documento + IPI (diferença exatamente igual ao IPI) é aceito com aviso, usando o valor do documento.
  Qualquer outra diferença continua bloqueando o arquivo. Caso real: NF 781779 (devolução de compra, CFOP 5411) de 05/2026.
- Aviso aparece no rodapé da tela e no Excel de conferência.
- Suíte: 598 passaram, 29 pulados, 0 falhas.

## v3.0.30 — Vero no modo escuro, ajuda nas telas, atualizador
- Vero (`assets/vero_voo.js`): ao ligar o modo escuro, entra voando, pousa num galho no canto (acima de rodapés fixos) e dorme;
  clique acorda, ela fala uma frase e volta a dormir; no modo claro sai voando. Respeita "Mostrar mascote" e "reduzir movimento".
- Provisões do SPED na barra superior; tela de Provisões com as cores do tema (modo escuro).
- Ajuda "?" em mais 9 telas (Provisões, Radar, Demonstrativos, Apuração, Fiscal × Contábil, ECD, Calendário, Controle, Agentes).
- `ATUALIZAR_SALDOVERA.bat`: procura o `Saldovera_ATUAL.zip`, guarda a versão atual em `_anterior` e copia a nova, mantendo o
  `.venv` e os dados. Não testado no Windows ainda.
- Suíte: 598 passaram, 29 pulados, 0 falhas.

## v3.0.31 — experiência de uso em todas as telas
- Central de comandos no Ctrl+K (e na tecla "/"): ir para qualquer ferramenta, trocar de empresa, modo escuro, ajuda da tela,
  além da busca de valores que já existia; setas e Enter.
- Transição suave entre telas (View Transitions entre páginas; a barra superior fica parada), barra de progresso fina no topo
  quando a tela busca dados, pré-carregamento da tela ao passar o mouse no link (só páginas, nunca downloads nem API).
- Microinterações: retorno ao clicar nos botões, foco visível pelo teclado, seleção na cor da marca; tudo desliga com
  "reduzir movimento".
- Painel: "Continuar de onde parou" com as últimas telas usadas naquela empresa (neste computador).
- Provisões do SPED: o cálculo fica guardado enquanto regras, contas e exceções não mudam (clique num CFOP: ~80 ms → ~20 ms).
- Suíte: 598 passaram, 29 pulados, 0 falhas.

## v3.0.32 — Conciliação mais certeira, Radar com mapa de calor que diz algo, recursos de ERP
- Confronto extrato × financeiro (`reconciliation_proximos_v332.py`), só sugestão, candidato único dos dois lados:
  data próxima (até 4 dias; 10 com o mesmo documento), nome no histórico (desfaz "ambíguo" de mesmo dia e valor),
  tarifa/desconto (até 3% e R$ 30, com nome ou documento), sinal invertido e digitação (só aviso, não herdam a pessoa).
  Bateria de 21 cenários de erro + falsos positivos + volume (3.000 × 3.000 em < 1 s). O motivo aparece no movimento.
- Radar 360: mapa de calor da DRE pela média da linha (verde = mês melhor para o resultado, vermelho = pior; linha sem
  variação sem cor), cores do tema, legenda. Aviso da ajuda não cobre mais os botões do topo.
- Troca de empresa sem sair da tela (clique no nome da empresa ou Ctrl+K), recentes de outras empresas no Ctrl+K,
  sino de prazos do Calendário (atrasados e próximos 7 dias) e painel de atalhos do teclado.
- Suíte: 613 passaram, 29 pulados, 0 falhas.

## v3.0.33 — leitor universal: .xls, "xls" em HTML e bateria de leitura
- Extrato e financeiro em .xls (Excel 97-2003) e em "xls" que é página HTML (exportação comum de bancos e ERPs) passam a ser lidos:
  convertidos só por dentro para planilha com as mesmas células (`planilha_conversao_v333.py`); XLSX com senha continua com a
  mensagem de arquivo protegido. Botões de importação aceitam .xls/.htm/.html.
- Bateria permanente (`test_leitura_universal_v333.py`): o mesmo extrato em 25 formatos (CSV ; , tab, D/C, sinal no fim,
  parênteses, R$, ano com 2 dígitos, latin-1, BOM, cabeçalho e saldos no meio, aspas, XLSX numérico/texto/cabeçalho, XLS,
  HTML, OFX SGML/XML/vírgula, PDF com D/C e com crédito/débito) + 3 financeiros + recusa de relatório só com vencimento +
  arquivos com erro barrados (saldo que não fecha, 31/09, valor sem centavos).
- Fechamento da Conciliação: saldo final do extrato vindo do saldo da última linha conferida; líquido do financeiro do leitor
  universal; explicação da diferença sem "0,00".
- Mensagem do movimento pendente diz o nome da pessoa do financeiro e o que fazer.
- Suíte: 646 passaram, 29 pulados, 0 falhas.

## v3.0.34 — modo só financeiro sem saldo obrigatório e acabamento visual
- Modo só financeiro: o saldo final do banco é opcional (tela); sem ele os lançamentos saem do mesmo jeito, só sem a conferência.
  Informado e depois apagado, a conferência volta a "sem dado" sem travar.
- Corrigido: modo só financeiro com extrato de conferência lido pelo leitor universal (saldo em texto) dava "Resposta inválida
  do servidor" na lista de lançamentos.
- Acabamento: números alinhados em todas as tabelas e campos de valor, títulos sem palavra órfã, barras de rolagem finas na cor
  do tema, janelas que entram suaves com fundo desfocado, borda dos campos acende ao focar.
- Suíte: 648 passaram, 29 pulados, 0 falhas.

## v3.0.35 — desempenho: cache e compressão dos arquivos da aplicação
- Dados e páginas continuam `no-store`. Código e estilos (`/assets`) passam a `private, no-cache` (o navegador confere o ETag e
  recebe 304 sem baixar de novo); fontes e imagens da marca ficam 7 dias. Atualização muda o ETag: vale o arquivo novo na hora.
- Compressão gzip só em `/assets` (JS, CSS, SVG; sem dado sigiloso). Trocar de tela baixava 350–600 KB; agora 36–107 KB.
- Suíte: 648 passaram, 29 pulados, 0 falhas.

## v3.0.36 — SPED ligado ao conciliador e Conta Financeira Raffinato com vários bancos
- **SPED → conciliador:** o SPED importado em Provisões passa a identificar clientes e fornecedores no motor (participante 0150 das notas C100/D100), sem precisar do relatório de notas da Domínio. Só nome e número da nota entram; nenhum valor do SPED vira lançamento. Janela: SPEDs cujo período toca os 6 meses anteriores ao extrato até o fim dele. Consumidor final e a própria empresa ficam fora. O painel de lançamentos mostra quantas notas vieram do SPED.
- **Nomes do Bradesco:** "Pagto Eletron Cobranca", "Transferencia Pix Des:", "Ted Dif.titul.cc H.bank Dest.", "Transf Cc Para Cc Pj" — o nome depois do texto fixo agora é usado para achar o participante (a chave da memória de aprovações não muda).
- **Razão social abreviada pelo banco:** aceita quando a primeira palavra é distintiva (5+ letras, não genérica) e só UM participante começa com ela ("SEARA" → SEARA ALIMENTOS LTDA); havendo dois, fica pendente.
- **Raffinato Conta Financeira com várias contas:** cada seção "<Banco> Saldo Anterior" vira uma parte do lote (como o Extrato Analítico do v3.0.20), provada sozinha: cadeia do saldo acumulado, os 4 totais do resumo e a soma dos títulos. Seção sem resumo ou com total divergente bloqueia o arquivo. Com uma conta só, a saída é a mesma de antes. A identificação já manda o arquivo para "Importar arquivos do mês".

## v3.0.37 — Controladoria hospitalar integrada
- Ferramenta "Hospital" (feita em outra conversa sobre a v3.0.29, lá chamada v3.0.30) trazida para esta linha: `hospital_v330.py`, `hospital.html`, `assets/hospital.js`, `assets/hospital.css`; `server.py` inclui o módulo e `nav.js` mostra a aba só quando o servidor libera (empresa CNPJ 56.228.293/0001-13, administrador). Pacotes lidos de `%USERPROFILE%\OneDrive - DMF\Documents\HCRSF` (ou `SALDOVERA_HOSPITAL_PASTA`).
- Teste de fumaça: rotas sobem com o resto da aplicação e a empresa comum não vê a aba.

## v3.0.38 — pessoa do financeiro Raffinato e a própria empresa como pessoa
- O motor só lia a pessoa do financeiro no campo `pessoa`; o Raffinato traz a pessoa do título em `favorecido`. Agora vale também — o fornecedor do título (ex.: SOST IND COMERCIO DE ALIMENTOS EIRELI) é cruzado com as notas/SPED.
- Título lançado no financeiro com a própria empresa como pessoa (ex.: RANCHO DO CUPIM LAURO DE FREITAS em PIX para terceiros) não vira nome do movimento, nem histórico, nem chave de agrupamento: cada PIX agrupa pelo próprio favorecido do banco.

## v3.0.39 — Diário de Títulos (Raffinato) complementa os históricos
- Novo leitor `diario_titulos_v339.py` para o "Relatório Diário de Títulos · Pagos". Campos separados pela ordem de desenho (o PDF sobrepõe colunas). Prova: soma do Pago de cada dia = "Total do Dia … Baixas" e soma geral = "Total Geral"; divergência bloqueia. Pago em branco usa valor + multa − desconto, com aviso. CNPJ diferente da empresa é recusado.
- Guardado por empresa (`diario_titulos_v339`). O motor junta pelo Nº do título (o mesmo "Nº Título" da Conta Financeira) e acrescenta a Observação e a competência ao histórico ("JAMIRIS DA CRUZ LIMA - FÉRIAS 30 DIAS COMP 01/2026"; título da própria empresa → "FOLHA SALARIAL", "RESCISÃO-JOSÉ", "FGTS RESCISÓRIO"). Lançamentos sem contrapartida passam a agrupar pela natureza da Observação. Nenhum valor ou data muda; nada é lançado a partir do Diário.
- Conciliação: soltar o PDF (sozinho ou no "Importar vários arquivos") guarda o Diário e refaz as sugestões.
- Rancho do Cupim Lauro 01/2026: 619 títulos, total 1.271.508,19 conferido; todas as saídas da Conta Financeira com título casam (as que sobram são transferências entre contas).

## v3.0.40 — aprovar muitos lançamentos de uma vez sem esperar
- "Usar a mesma conta em N lançamentos parecidos" com 1490 tarifas recalculava a conciliação 7 vezes (3 lotes de 500 no servidor + 2 recargas na tela). Agora o servidor aceita até 5000 por pedido (um recálculo) e a tela recarrega uma vez só.

## v3.0.41 — extratos Safra e Caixa (leitor da outra conversa) e aplicação automática no fechamento
- Integrado o leitor `bancos_v3031.py` (feito em outra conversa sobre a v3.0.29, lá v3.0.31): Safra "Extrato de Movimentação" (saldos de cada dia provados: conta corrente do dia = anterior + lançamentos; total = conta + aplicação automática) e Caixa "Extrato por período" (saldo linha a linha). `bank_adapters.py` (titular abreviado da Caixa, raiz do CNPJ do Safra) trazido inteiro (não tinha mudado desde a v3.0.29); ganchos do `hub_imports.py` aplicados à mão.
- Modo só financeiro: quando conta corrente + aplicação automática do extrato (mesma conta, mesmo dia) fecha com o financeiro, o mês fecha, com a explicação de que a aplicação fica em aplicação financeira na contabilidade.

## v3.0.42 — Caixa da outra conversa (v3.0.38 de lá) e atualizador dentro do pacote
- Trazidos inteiros da "Saldovera_v3.0.38" da outra conversa (feita sobre a v3.0.37 desta linha): `bank_adapters.py` (titular abreviado da Caixa casando palavra a palavra, na ordem), `hub_setup.py` (Caixa: operação 1292 no número da conta, agência no campo COMPE) e `hub_api.py`. Nenhum dos três tinha mudança desta linha desde a v3.0.37.
- O pacote passa a levar `ATUALIZAR_SALDOVERA.bat` e `atualizar_saldovera.ps1` (antes ficavam de fora do zip).

## v3.0.43 — nome do arquivo da Domínio
- O TXT (e o CSV) exportado pela Conciliação passa a se chamar EMPRESA_BANCO_COMPETENCIA (ex.: RESTAURANTE_RANCHO_DO_CUPIM_LAURO_BRADESCO_01-2026.txt). Sem acento, sem LTDA/ME/EIRELI; período em dois meses vira 01-2026_a_02-2026.

## v3.0.44 — aprovar no Safra (3279 linhas) sem esperar
- Medido na base real do Rancho do Cupim Lauro: cada recálculo da Conciliação do Safra levava ~2,2 s (78% no confronto de sobras, `sugerir_residuais`), e uma aprovação fazia 3 recálculos. O confronto (`_build`) só depende das linhas do extrato e do financeiro — que não mudam ao aprovar — e agora fica guardado pelo hash das próprias linhas (8 últimos, sempre devolvido em cópia). Aprovar 1490 tarifas: 0,22 s; recarga da tela: 0,05 s + 0,29 s.

## v3.0.45 — cada mês só com os arquivos dele
- "Contas do mês": o mês de um arquivo passa a ser o que tem mais dias no período (financeiro de 02/01 a 13/02 é de janeiro). Antes valia qualquer mês tocado e o arquivo de janeiro aparecia em fevereiro.
- Clicar numa conta abre a Conciliação exatamente nos arquivos daquele mês; sem extrato ou financeiro do mês, o quadro fica vazio (nada do mês anterior). Trocar o financeiro escolhe o extrato do mesmo mês ou nenhum.
- Servidor: extrato e financeiro só conciliam se os dias em comum cobrem ao menos metade do período mais curto (o modo só financeiro é o próprio par). Regras e contas guardadas continuam valendo para todos os meses.
- Validado na base do Rancho do Cupim Lauro: fevereiro mostra só os 4 financeiros de 02/2026, sem lançamentos; janeiro continua com os seus.

## v3.0.46 — Diário de Títulos solto no quadro do financeiro
- Soltar (ou escolher) o Diário de Títulos no quadro do extrato/financeiro guardava o Diário e, ao mesmo tempo, tentava lê-lo como financeiro ("Layout ainda não conhecido"). O quadro agora identifica o arquivo primeiro e, sendo o Diário, só o guarda. O leitor de financeiro também recusa o Diário com mensagem clara.

## v3.0.47 — modo online mais leve (aprovar, recarregar, gerar o arquivo da Domínio)
- Medido na base do Rancho do Cupim Lauro: no servidor cada passo leva milissegundos (aprovar 0,06 s, exportar 0,07 s); a espera no modo online era o volume sem compressão pela internet do escritório (~560 KB por aprovação no Bradesco, MB no Safra).
- Respostas de dados das empresas (`/api/vN/company…`, `/api/vN/companies`) agora vão comprimidas: lançamentos 351→29 KB, confronto 207→20 KB, TXT da Domínio 318→11 KB. Nunca comprimidas: login, sessão, senha, usuários, acesso, online e IA (teste cobre a lista).
- Depois de aprovar/reabrir, a tela baixa só os lançamentos (o confronto extrato × financeiro não muda); na recarga completa, confronto e lançamentos vão em paralelo. Conferido no navegador: aprovar 1 = decisão + lançamentos + checklist + cartão da conta, sem erro.

## v3.0.48 — natureza da folha na linha do banco
- Cada lançamento traz `natureza` (Observação do título no Diário de Títulos) e a tela mostra uma etiqueta ao lado do histórico do banco: "FOL PAGTO [RESCISÃO]", "[FOLHA SALARIAL]", "[FÉRIAS 30 DIAS]". A busca também acha pela natureza; os lançamentos sem contrapartida agrupam por ela.
- Confronto: valor igual, único dos dois lados, a partir de R$ 1.000 e no mesmo mês casa com até 15 dias de distância (folha paga 20/02 e lançada no financeiro 28/02). Abaixo disso ou em meses diferentes, continua até 4 dias (10 com o mesmo documento).
- Conferido na Caixa de 02/2026 do Rancho do Cupim Lauro: os 4 FOL PAGTO saem com RESCISÃO, FOLHA SALARIAL, FOLHA ADIANTAMENTO e FÉRIAS 30 DIAS.

## v3.0.49 — arquivo da Domínio por período e sem duplicar; lembrete de depreciação; saudação
- Exportar: escolhe o período (padrão: o mês com mais lançamentos do extrato). Extrato de 02/02 a 31/03 gera fevereiro (343) e, à parte, março (23). Cada lançamento exportado fica registrado por conta + data + valor + histórico do banco (`motor_exportados_v349`), então o mesmo movimento vindo em outro extrato (ex.: o de março que repete o fim de fevereiro) não vai de novo; "Gerar de novo tudo do período" refaz se a importação foi excluída na Domínio. Nome do arquivo pelo período.
- Analista (Radar/Demonstrativos), sugestão da Emile: confere imobilizado e intangível no balancete — sem conta de depreciação/amortização, nada creditado no período (alerta) ou contas redutoras paradas (observar).
- Saudação ao entrar: "Bom dia/Boa tarde/Boa noite, <nome>!" com frase curta, uma vez após o login (online) ou no primeiro acesso do dia (local). Some em 5 s, respeita "reduzir movimento".

## v3.0.50 — Conta Financeira do caixa físico (Conta Cofre)
- Leitor Raffinato: a continuação da Observação pode citar um valor ("Quebra de caixa no valor de R$ -0,02"); é aceita quando todo o texto fica antes da coluna Entrada e há lançamento aberto. Valor nas colunas de movimento/saldo continua bloqueando.
- Conferido com a CONTA FINANCEIRA - COFRE 02.26 do Rancho do Cupim Lauro: 356 lançamentos, resumo conferido (29.623,41 → 37.201,91). Em uma cópia da base: conta "COFRE (CAIXA FÍSICO)" com código 5, modo só financeiro, transferências Safra/CEF ↔ Cofre na 1212.

## v3.0.51 — caixa físico pela data de emissão; Vero de contadora na saudação
- Conta Financeira Raffinato de caixa físico (Conta Cofre / Caixa, nunca Caixa Econômica): lançamentos pela data de EMISSÃO. Cofre 02/2026: 356 lançamentos todos em fevereiro (pela data de lançamento, 12 caíam em março). Bancos continuam pela data de lançamento.
- Saudação ao entrar: quem fala é a Vero vestida de contadora (viseira verde, óculos de aro grosso, gravata, canetas no bolso). Modo escuro: acorda no galho, fala e volta a dormir. Modo claro: chega voando, fala e vai embora. Mascote desligada ou tela estreita: o cartão continua.

## v3.0.52 — modo só financeiro com a Observação no histórico
- A linha do modo só financeiro passa a ter a Observação do lançamento primeiro (Raffinato: "CEASA", "EXTRA RETAGUARDA", "TRANSPORTE PEDRO") e a pessoa do título depois, exceto quando é a própria empresa. Refeito a cada cálculo, então vale também para os modos só financeiro já criados. Cofre 01/2026 do Rancho do Cupim Lauro: de "RANCHO DO CUPIM LAURO DE FREITAS" em quase tudo para 95 naturezas distintas.

## v3.0.53 — Provisões › Notas de entrada (MV)
- Nova aba em Provisões: "Relatório de Nota de Entrada" do SoulMV (PDF, uma nota por página) vira a planilha de importação de lançamentos da Domínio (modelo do escritório: Data, Débito, Crédito, Valor, Cód. Histórico, Complemento, Inicia Lote, Matriz/Filial, Centro de Custo Débito/Crédito).
- Conta contábil do MV ignorada. Classificação por fornecedor (débito e conta do fornecedor), guardada para os próximos meses; exceção de débito por nota; sugestão (um clique) quando o código da natureza do MV é uma conta do plano.
- Setor do rateio = centro de custo (o MV junta as colunas do rateio sem espaço; o setor é o último campo "número-NOME"). Retenções (ISS, IRRF, CSRF, PIS, COFINS, INSS) a crédito em contas a recolher, uma por imposto. Devolução invertida. Data = emissão; período escolhido ao gerar e nota já exportada não vai de novo.
- Provas por nota: original + acréscimo − desconto = total; líquido + retenções = total; rateio = total (rateio repetido do MV tratado). Nota que não fecha, repetida no relatório ou com conta não analítica fica para revisar.
- Rede Longevus (524 notas, 07–11/2026): 523 prontas depois de classificar, 1 repetida no relatório; débitos = créditos = R$ 2.147.961,84.

## v3.0.54 — notas do MV em CSV
- O arquivo das notas de entrada do MV sai em CSV separado por vírgula (cabeçalho do modelo, data dd/mm/aaaa, valor com vírgula decimal entre aspas, codificação Windows/ANSI). A planilha .xlsx continua disponível pela rota antiga.

## v3.0.55 — Provisões no padrão visual; CSRF única; setor editável
- Escolha de conta em Provisões (SPED e MV) com a lista do Saldovera (`assets/conta_pop.js`, mesmo desenho da Conciliação: número, nome, classificação, teclado), no lugar da lista nativa do navegador.
- Retenções: PIS e COFINS retidos (Lei 10.833/2003, art. 30) entram na conta da CSRF; a tela pede só CSRF, IRRF, ISS e INSS. Cada imposto continua numa linha com o nome no histórico.
- Setor (centro de custo) editável: por fornecedor (todas as notas) e por nota, escolhido na lista dos setores do relatório. Ordem: nota > fornecedor > MV. O MV continua visível embaixo.
