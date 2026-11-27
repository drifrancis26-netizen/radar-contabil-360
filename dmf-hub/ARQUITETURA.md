# Saldovera — mapa do projeto

Guia rápido para quem vai mexer no código (pessoa ou IA). O projeto cresceu por versões e cada versão
ganhou um prefixo de API próprio; isso preserva compatibilidade, mas dificulta achar as coisas. Este
mapa diz **onde está cada coisa**. Regras contábeis: `../AGENTS.md` e `CLAUDE.md`.

## Como roda
- `start.py` → `server.py` (FastAPI + Uvicorn) em `127.0.0.1`. Banco SQLite local (pasta de dados em
  `DMF_DATA_DIR`; padrão `%LOCALAPPDATA%\DMF_Contabil_Hub`). Originais importados ficam em disco (`uploads/`, `sources/`), nunca são alterados.
- Toda chamada que altera dados exige o cabeçalho `x-dmf-csrf` (vem de `GET /api/bootstrap`) e só é
  aceita da própria máquina (`hub_api._local`).
- Frontend: HTML + CSS + JS puros em `*.html` e `assets/` (sem build). `assets/nav.js` monta a barra de
  cima; `assets/theme.js` faz tema claro/escuro e a revelação da página.

## Telas → JS → APIs
| Tela (rota) | Arquivos | APIs que usa |
|---|---|---|
| Empresas `/` | `empresas.html`, `assets/empresas.js` | v4, v13, v16, v20 (resumo do controle) |
| Controle de documentos `/controle` (escritório, sem empresa) | `controle.html`, `assets/controle.js/.css` | v20 |
| Painel da empresa `/empresa` | `inicio.html`, `assets/inicio.js` | v3, v4, v5, v9, v11, v12, v14, v15, v16 |
| Conciliação `/conciliar` | `conciliar.html`, `assets/conciliar.js/.css` | v3, v4, v7, v9, v10, v11, v16, v17, v18 |
| Radar 360 `/radar` | `radar.html`, `assets/radar*.js` | v4, v5, v6, v12, v13 |
| Razão `/razao` | `razao.html`, `assets/razao.js` | v14 |
| Demonstrativos `/demonstrativos` | `demonstrativos.html`, `assets/demonstrativos.js` | v5, v13 |
| Fiscal × Contábil `/fiscal` | `fiscal.html`, `assets/fiscal.js` | v4, v16 |
| Auditoria da ECD `/ecd` | `ecd.html`, `assets/ecd.js/.css` | v20 |
| Agentes `/agentes` | `agentes.html`, `assets/agentes.js` | v19 (quadro Analista: `assets/analista.js` no Radar e nos Demonstrativos; Vero: `assets/pergunte.js`, injetada pelo `nav.js` nas telas da empresa; mascote: `assets/mascote.js`) |

## APIs por prefixo
| Prefixo | Módulo | O que faz |
|---|---|---|
| `/api/v2` | `hub_api.py` | base: tabelas, `_db`, `_local`, CSRF, uploads de extrato |
| `/api/v3` | `hub_setup.py` | empresa, plano de contas, contas bancárias, upload/prévia de extrato |
| `/api/v4` | `hub_v08.py` | financeiro (salvar e vincular à conta), identificação de arquivo, Comparativo |
| `/api/v5` | `hub_v1.py` | Balancete e análises |
| `/api/v6` | `radar_history.py` | histórico do Radar |
| `/api/v7` | `hub_quality_v103.py` | qualidade/avisos de importação |
| `/api/v8` | `hub_crosscheck_v104.py` | confronto antigo extrato × financeiro (1:1 + N:1) |
| `/api/v9` | `hub_import_flow_v106.py` | lista de importações da empresa |
| `/api/v10` | `hub_review_v107.py`, `hub_fiscal_docs_v107.py` | confronto atual (pares, somas, centavos, lotes) |
| `/api/v11` | `hub_motor_v109.py` | **motor contábil**: lançamentos, decisões, regras, exportação Domínio |
| `/api/v12` | `radar_v2.py` | Radar 360 |
| `/api/v13` | `demonstrativos_v1.py`, `empresas_v1.py` | demonstrativos e lista de empresas |
| `/api/v14` | `razao_v14.py` | Conciliador de Razão |
| `/api/v15` | `perfil_v15.py` | perfil da empresa |
| `/api/v16` | `fechamento_v19.py` | fechamento do mês (checklist) |
| `/api/v17` | `financeiro_unico_v19.py` | **modo só financeiro**: extrato virtual, conferência, ajuste pelo extrato |
| `/api/v18` | `arquivos_v194.py`, `contas_v195.py` | excluir arquivo; Contas do mês; importação em lote |
| `/api/v19` | `agentes_v196.py`, `layouts_v197.py`, `pergunte_v197.py` (+ `ia_nucleo.py`) | agentes: classificador (IA), revisor, investigador de diferenças, mensagem ao cliente, analista do Radar/Demonstrativos |
| `/api/v20` | `controle_v198.py`, `ecd_v198.py`, `escritorio_v199.py` | controle de documentos da carteira; auditoria da ECD; dados do escritório (marca nos demonstrativos) |

## Leitores de arquivo
| Arquivo | Leitor |
|---|---|
| Extrato Itaú "Lançamentos do período" (PDF) | `bank_adapters.itau_lancamentos` |
| Extrato Bradesco Net Empresa (PDF) | `bank_adapters.bradesco_extrato` |
| Extrato Santander IBPJ / Banco do Brasil (PDF) | `bank_adapters.santander_ibpj`, `hub_imports.parse_bank_pdf` |
| Extrato Santander Empresas (PDF do portal/app novo) | `bank_adapters.santander_empresas` |
| OFX (qualquer banco; Bradesco com vírgula; Itaú com agência+conta) | `hub_imports.parse_bank_ofx` |
| Financeiro Gerente MAX (PDF) | `finance_gerente_max.parse_gerente_max` |
| Financeiro CSV/XLSX | `hub_imports.parse_finance` |
| Notas Domínio (Entradas/Saídas) | `fiscal_dominio.py` |
| Plano, Balancete, Comparativo, Razão Domínio | `hub_setup.normalize_plan`, `hub_v1`, `dominio_pdf.py`, `razao_dominio.py` |
| Razão Domínio em Excel (.xls/.xlsx) | `razao_planilha.py` (+ `planilha_xls.py`, leitor .xls só com a biblioteca padrão) |
| Plano de Contas MV (SOULMV Contabilidade) | `plano_mv_v301.py` |
| Financeiro MV — Extrato Bancário Conciliado ou não (SOULMV) | `mv_extrato_v301.py` |
| Balancete SOULMV (PDF; prévia obrigatória em Demonstrativos) | `balancete_soulmv_v302.py` |
| Extrato Unificado Bradesco PJ (PDF) | `imports_correcao_v3016.bradesco_unificado` |
| Financeiro Raffinato — Conta Financeira Analítico (PDF) | `imports_correcao_v3016.raffinato` |
| Qual é o arquivo? | `hub_imports.identify_document` (lê só as 2 primeiras páginas) |

Todo leitor de extrato confere o saldo (linha a linha ou por dia) e **bloqueia** se não fechar.

## Fluxo do motor contábil (`/api/v11`)
1. `_compute` monta as linhas: extrato real (com pares do confronto) **ou** extrato virtual do modo só
   financeiro. Com extrato do banco cobrindo o mês, `financeiro_unico_v19.movimentos_do_virtual` acerta
   centavos pelo banco, inclui o que só o banco tem e marca o que só o financeiro tem.
2. `classifier_v109.classificar` (função pura): GRUPO → TRANSFERÊNCIA → CLIENTE/FORNECEDOR → REGRA →
   MEMÓRIA → PENDENTE. Nada é aprovado aqui.
3. `POST /motor/decision`: aprovação humana (auditada em `motor_audit_v109`).
4. `GET /motor/export`: só aprovados; `export_dominio_txt.gerar` (leiaute 01/02/03 validado).

## Testes
`python -m pytest -q` dentro de `dmf-hub/`. Testes com arquivos reais são opcionais
(`DMF_TEST_DOCUMENTS=<pasta>`), porque dados de cliente não vão para o Git. PDFs de teste são sintéticos
(reportlab) no mesmo layout dos originais.

## Para mudar algo
- Uma mudança por commit, com teste. Nada de lançar ou aprovar sozinho.
- Rota nova: módulo próprio com `APIRouter(prefix=...)` e `app.include_router` no fim de `server.py`.
- Valor monetário: sempre `Decimal` (ou centavos inteiros); nunca `float`.

## Agentes (v1.9.6)
- `ia_nucleo.py`: provedor (desligado / Anthropic / servidor local compatível com OpenAI), chave só na pasta
  de dados (`ia/chave`, nunca devolvida pela API) ou `DMF_IA_CHAVE`, autorização por empresa (`ia_empresa`),
  mascaramento de CNPJ/CPF/conta, registro de cada chamada (`ia_chamadas`, sem o conteúdo). Testes trocam a rede
  por `ia_nucleo._transporte`.
- `agentes_v196.py`: o classificador grava `ia_sugestoes` (por grupo de histórico) e o motor aplica como camada
  `IA` só em lançamento sem contrapartida e não aprovado; revisor, investigador de diferenças, leitura automática
  do analista e mensagem-modelo funcionam sem IA. Pareceres ficam em `ia_pareceres`.
- Regra: a IA sugere e escreve; aprovação e exportação continuam humanas. Conta sugerida que não existe no plano é
  descartada.

## Layouts e Vero (v1.9.7)
- `layouts_v197.py`: receitas embutidas (`EMBUTIDAS`, ex.: BTG PDF) + aprovadas (`<dados>/layouts/*.json`).
  `hub_imports.identify_document`, `parse_bank_pdf` e o caminho de financeiro em PDF consultam `achar()` antes de
  recusar o arquivo. `aplicar()` bloqueia se o saldo não fechar.
- `pergunte_v197.py`: `CONSULTAS` (lancamentos, maiores, contas, notas, indicadores, buscar) são a única fonte da
  resposta; `interpretar()` é o caminho sem IA. Rota GET (somente leitura).

## Leitor de layouts: modos (v1.9.8)
Receita em três modos: `linha` (regex por linha; `linha_sem_data` herda a data), `colunas` (PDF pela posição dos rótulos do
cabeçalho; texto alinhado à esquerda, número à direita; cabeçalho pode se repetir no meio da página) e `csv`. Chaves de
prova: saldo por linha, `saldo_dia`, `saldo_final`, `total_creditos/total_debitos`, `total_csv`. `fim` encerra a leitura;
`arredondamento_centavo` aceita (e marca) diferença de 1 centavo por linha de ERP. Linha com data e valor pulada por
`ignorar` gera aviso. Bateria: `integrated_tests/bateria_layouts_docs.py` + `test_bateria_layouts_v198.py`.

## Controle de documentos (v1.9.8)
`controle_v198.py` (tabelas `carteira_v20`, `docs_itens_v20`, `docs_status_v20`, `docs_mes_v20`, `docs_cobrancas_v20`,
`docs_trilha_v20`, `docs_historico_v20`, `docs_config_v20`). A carteira é separada de `companies`: liga pelo CNPJ quando a
empresa existe no Saldovera. Situação do mês: por documento esperado (extrato, aplicação, financeiro, outro) ou pelo mês
inteiro. "Recebido" automático só quando o arquivo da conta foi importado cobrindo o mês; "conferido" é sempre humano.
Importação da planilha DMF: prévia antes de gravar; nada registrado no Saldovera é sobrescrito.

## Auditoria da ECD (v1.9.8)
`ecd_v198.py`: `ler()` (TXT → estrutura), `auditar()` (achados `erro` / `alerta` / `nao_verificado`, com regra do Manual do
Leiaute 9, linha, conta, lançamento, período, evidência, como investigar e onde corrigir) e `_cruzar()` (Balancete e
extratos do Saldovera). O TXT original fica em `<dados>/ecd/<empresa>/<sha256>.txt`; nada é alterado. Testes com ECD
sintética (`integrated_tests/ecd_sintetica.py`, defeitos injetáveis).

## Equipes e pessoas (v1.9.9)
`pessoas_v20` (id, nome, equipe, papel, email) é o cadastro do escritório, semeado de quem já está em `carteira_v20`.
Renomear uma pessoa ou mudar de equipe atualiza as empresas dela; `/controle/pessoa/excluir` move a carteira para outra
pessoa (ou deixa sem responsável); `/controle/atribuir` faz a atribuição em lote e leva a equipe da pessoa escolhida.

## Folha, robustez e Vero (v1.9.10)
- `folha_v199.py` (`/api/v20/company/{id}/folha`): relatório de líquidos (tabela `folha_v20`, original em
  `STORE/folha/<empresa>/<sha>.bin`), contas por tipo (`folha_contas_v20`). `aplicar_folha()` roda no fim de
  `hub_motor_v109._compute`, depois da IA, e só muda linhas `PENDENTE` não aprovadas para a camada `FOLHA`.
- `fiscal_regras_v199.py` (`/api/v20/company/{id}/fiscal/regras|ler`): regras de acumulador × conta por empresa, com
  versão, rascunho e aprovação; `hub_v08.fiscal_compare` exige regras aprovadas fora da 743.
- Rotas pesadas (`decision`, agentes, leitura de arquivos) mandam o trabalho para `run_in_threadpool`; o teste
  `test_robustez_v1910` garante isso. `hub_api._db()` usa `timeout=30`.
- `pergunte_v197.py`: `interpretar(p, meses, contas, anterior)` → consultas (`lancamentos`, `maiores`, `pendencias`,
  `saldos`, `resumo`, `comparar`, `contas`, `notas`, `indicadores`, `buscar`, `ajuda`). `TEMAS` mapeia gatilhos da
  pergunta → padrões no histórico. Cache de lançamentos por (empresa, mês) invalidado pelo mtime/tamanho do SQLite.
- `ferramentas/bateria_conciliacao.py`: bateria contra servidor local numa cópia dos dados.

## Importação sem financeiro, OFX e Santander Empresas (v1.9.10.1 a v1.9.11)
- `extrato_unico_v1910.py` (`POST /api/v17/company/{id}/so-extrato`): cria um financeiro derivado do extrato
  (`v08_sources`, metadata `origem='extrato'`, sha `so-extrato:{sha}`), idempotente. Botão na Conciliação.
- `bank_adapters.validate_identity`: OFX sem titular é identificado pela conta cadastrada (`CONTA_CADASTRADA`) ou fica
  `VINCULO_A_CONFIRMAR` na prévia. `titular_confere()` é a regra única de nome do titular (exato, ou cortado pelo banco
  quando o impresso é o começo da razão social com 25+ caracteres) — usada também em `hub_api` (conferência da empresa).
- `bank_adapters.santander_empresas`: colunas pelo cabeçalho; histórico montado pelas linhas a até 10 pt da data e
  continuação no topo da página seguinte; prova de saldo linha a linha na ordem cronológica (o banco imprime do mais
  novo para o mais antigo); o quadro "Saldo / Posição em" do fim é ignorado.
- `fiscal_dominio`: valores com milhar em ponto ou espaço.

## v3.0.18 integrada e v3.0.19 (do pacote local, no Git desde a v3.0.20)
- Leitores acima: SoulMV (balancete), Bradesco Unificado e Raffinato (layouts de cliente). Reconhecidos pelo
  cabeçalho em `hub_imports.identify_document`, sem IA. São homologados só nos layouts testados.
- Plano de Contas Domínio em PDF: o CNPJ da empresa vem **só do cabeçalho** (`imports_correcao_v3016.plan_cnpj`). Sem CNPJ no
  cabeçalho ou com dois CNPJs diferentes, nada é importado. CNPJ de terceiro na descrição de conta é ignorado.
- `dre_cpc51_v319.py`: modelo de DRE baseado no CPC 51, adicional ao clássico (`?modelo=cpc51`). Classificação revisada por
  empresa, origem/plano e perfil (tabela `dre_map_cpc51_v319`), nunca aprovada sozinha. Excel/PDF só depois da revisão
  (409 com o motivo). Não é certificação de conformidade: sem notas explicativas, MDDA ou reconciliação de transição.
- Razão › Contas do balancete: observação de até 500 caracteres (a API recusa o excesso, não corta) e exportação Excel
  dos filtros da tela (`contas_balancete_v301.py`).

## Acesso no modo com login (v3.0.1 → v3.0.20)
- `acesso_v301.checar` (chamado pelo middleware em `server.py`): administrador vê tudo; membro vê as empresas liberadas
  (`acesso_empresas_v301`) e as que cadastrou. Empresa no endereço (`/company/<id>`, `/api/v2/library/<id>`), em `?c=`/
  `company_id=` ou no corpo JSON das rotas de `CORPO`; empresa não liberada → 404.
- **Padrão seguro (v3.0.20):** rota global (sem empresa) só abre para membro se estiver em `GLOBAIS_MEMBRO`. Rota nova
  global é do administrador até ser classificada ali. Ao criar rota global para membro, inclua-a na lista **e** filtre a
  resposta pelo usuário (`acesso_v301.permitidas`).
- `ferramentas_v301`: o administrador desliga ferramentas por usuário. `PADRAO_DESLIGADA = {'controle'}`: o Controle de
  documentos (carteira inteira do escritório) só abre para membro quando o administrador liga.
- Testes: `test_acesso_empresas_v301.py`, `test_ferramentas_v301.py`, `test_segregacao_v3020.py`.

## Conciliador de Razão: duas ações (v3.0.20)
- **Dentro da conta** (como sempre, `razao_v14.py`): débitos × créditos da mesma conta — pela nota, mesma data e valor,
  sugestões, combinações, manual com justificativa.
- **Entre contas** (`razao_cruzamento_v320.py`, `GET|POST /api/v14/company/{id}/razao/{conta}/cruzamento[?com=1630,1631]`):
  mesma nota em aberto em outra conta importada, lado oposto, mesma soma, mesmo fornecedor. Fora: espelho (as duas
  pernas do mesmo lançamento, mesmo número) e nota que fecha dentro da própria conta. Aceito, grava uma conciliação
  `tipo='entre_contas'` em cada conta (diferença = débitos − créditos daquele lado) ligadas em `razao_v320_cruzamentos`;
  `DELETE …/conciliacao/{mid}` de um lado desfaz os dois (`desfazer_ligada`). Resumo: `entre_contas` separado de
  `diferencas_justificadas`. Sempre reclassificação a fazer na Domínio; nada é lançado.


## Revisão do fechamento (v3.0.135)
Tela `/revisao` (`revisao.html`, `assets/revisao.js/.css`), aberta pelo botão no topo do Razão; faz parte da ferramenta
Razão em `ferramentas_v301`. Só leitura, sem tabela nova.
- `saldo_explicado.py` (puro): `compor()` (saldo por documento; a soma sempre fecha com o Razão), `analisar()` (pontos de
  atenção com evidência; `preparar()` monta o contexto uma vez para muitas contas), `natureza()`/`contrario()`.
- `conferencia_razao.py` (puro): `duplicidades()`, `transitorias()`, `pendencias()`.
- `variacoes_balancete.py` (puro): `comparar(atual, anterior)`.
- `revisao_dados.py`: `montar(db, cid, comp)` e `conta_detalhe(db, cid, conta, comp)`; lê `razao_v14_contas`,
  `analysis_v1` (balancete), `plan_accounts`, `bank_accounts`, `motor_fiscal_v109`, `razao_v18_revisao/notas`. Não importa
  o FastAPI (testável sozinho). A revisão "mudou" usa `razao_v14._visao`; extrato × Balancete usa `fechamento_v19`.
- `revisao_v3135.py`: `GET /api/v14/company/{id}/razao-revisao` e `…/razao-revisao/conta/{conta}`.
Marcar como revisada e anotar lançamento continuam nas rotas do Conciliador (`razao_v14`).
- v3.0.136: `revisao_dossie.py` (Excel do dossiê, puro) e `GET …/razao-revisao/dossie`; `revisao_dados.pendencias_anotadas()`
  (fila das anotações `razao_v18_notas`) e `dossie()`; a revisão volta a "revisar de novo" quando `razao_v14_contas.imported_at`
  é posterior a `razao_v18_revisao.em`.

## Saldovera Saúde › Convênios (v3.0.189, em construção)
Esfera separada da contabilidade: entrada `/saude` (`saude.html`, `assets/saude.js`) e tela `/convenios` (`convenios.html`, `assets/convenios.js/.css`).
No `nav.js`, a lista `SAUDE` substitui `TOOLS` só nas telas da Saúde; a lista da contabilidade não tem nenhuma aba da Saúde.
Porta de entrada: interruptor por empresa (`saude_empresas_v3189`, `GET|POST /api/v3189/company/{id}/saude`); `assets/empresas.js` (`enter`) abre a empresa marcada em `/saude` e, em qualquer falha, em `/empresa`. `/saude` sem `?c=` lista as empresas com o interruptor.
- `convenios_v3189.py` (puro): `ler_demonstrativo()` lê o Demonstrativo de Pagamento TISS em XML e recusa o que não fecha ao centavo;
  `conferir()` procura o crédito no extrato (mesmo valor, −1 a +5 dias; sem igual, o mais próximo até 10%: "valor diferente"); `resumo()` por operadora.
- `convenios_dados_v3189.py` (só sqlite3, testável sem FastAPI): `conv_demonstrativos_v3189`, `conv_decisoes_v3189`; `importar()`, `painel()`,
  `decidir()`, `excluir()`. Os créditos vêm de `uploads` (kind='bank') + `extractions`. Sem extrato cobrindo a data: "sem extrato", nunca "não localizado".
- `convenios_rotas_v3189.py`: `/api/v3189/company/{id}/convenios[...]`. Original em `<dados>/convenios/<empresa>/<sha256>.xml`.
- Regra: a tela aponta e registra a confirmação humana; nada é lançado nem baixado. Testes só com `integrated_tests/tiss_sintetico.py`.

## Saldovera Saúde › Glosas, Sem retorno, Caixa e Relatório (v3.0.190)
Telas `/saude/glosas`, `/saude/retorno`, `/saude/caixa`, `/saude/relatorio` (`saude_*.html`, `assets/saude_*.js`, `assets/saude.css`, utilidades em `assets/saude_comum.js`).
- `saude_v3190.py` (puro): `ler_analise()` (Demonstrativo de Análise de Conta TISS; prova de fechamento guia → protocolo → geral e glosa por motivo = glosa geral; sem dado do paciente),
  `envelhecer()`, `prazo_mediano()`, `projetar_caixa()` (previsão atrasada fica fora).
- `saude_dados_v3190.py` (sqlite3): `saude_analises_v3190`, `saude_enviados_v3190`; `glosas_painel()`, `retorno_painel()`, `caixa_painel()`, `relatorio()`.
  Saldo do caixa = `saldo_final` do metadata dos extratos (`uploads` kind='bank'), último por conta.
- `saude_rotas_v3190.py`: `/api/v3190/company/{id}/…`. As páginas são servidas por `_pagina_saude()` em `server.py` (sem parâmetro vindo do endereço).


## Provisões › Folha de pagamento (v3.0.199)
- `folha_lanc_v3199.py` (`/api/v22/company/{id}/folha-lanc`): lê Movimentos (via `folha_cc_v370.ler`), Resumo por centro de custo
  com as bases, Provisão de férias e de 13º (analíticos). Originais em `STORE/folha_lanc/<empresa>/<sha>.pdf`; leitura em
  `folha_lanc_docs_v3199`; parametrização (rubricas, de-para de CC, contas fixas) em `folha_lanc_cfg_v3199`; arquivos gerados em
  `folha_lanc_exp_v3199`. `gerar()` monta os lotes e as pendências; `arquivo()` escreve o leiaute de lote com CC.
- Tela: modo "Folha de pagamento" em `provisao.html`, `assets/provisao_folha.js`.
- v3.0.200: leitura em segundo plano (`run_in_threadpool`), `#folha` abre a aba, andamento da importação e "Salvar alterações".

## Conciliador de Razão › Conferência de estoque (v3.0.201)
- `estoque_relatorio_v3201.py`: leitura com prova do relatório de estoque (Histórico de Produtos em PDF; posição em XLSX/CSV).
- `estoque_razao_v3201.py` (`/api/v3201/company/{id}/estoque/...`): relatórios em `estoque_rel_v3201`, produto→conta em
  `estoque_mapa_v3201`, custo informado em `estoque_custo_v3201`, conta de CMV em `estoque_conta_v3201`, avaliação aprovada
  em `estoque_aval_v3201` (estoque inicial do mês seguinte), ajustes aprovados em `estoque_ajuste_v3201`. `conferencia()` monta
  prova, ponte do CMV, cruzamento das entradas e a proposta; `aprovar` recalcula no servidor e recusa se o valor mudou.
- Tela: `assets/razao_estoque.js` e `.css` em `razao.html`; `razao.js` dispara `sv:razao-conta` ao abrir cada conta.

- v3.0.203 — `logo_empresa_v3203.py`: logo por empresa para o Book de Resultados (`GET/POST/DELETE /api/v22/company/{id}/logo`, arquivo em `<dados>/logos`). Tela: Controladoria › Mais; uso em `assets/controladoria_book.js` (capa e trilho).
