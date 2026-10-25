# Importador universal do Saldovera — relatório dos 84 casos (v2.0.1)

Branch `melhoria/v201-importador-universal`, IA desligada, base de dados descartável (pasta temporária).
Arquivos 100% sintéticos: **passar nestes casos não prova compatibilidade com extratos reais**.

## Resumo

| | Antes (v2.0.0) | Depois (v2.0.1) |
|---|---:|---:|
| Aprovados pelo avaliador | 20 | 84 |
| Falhas | 63 | 0 |
| Falhas críticas (aceitou o que devia barrar) | 1 | 0 |
| Aceitos / bloqueados / revisão | 10 / 74 / 0 | 71 / 10 / 3 |
| Tempo por arquivo p50 / p95 | 1,2 ms / 237 ms (quase tudo recusado logo) | 6,3 ms / 379 ms (máx. 1,3 s no PDF de 150 movimentos) |

Antes, 13 dos 20 "aprovados" eram arquivos que deviam ser barrados e foram barrados **pelo motivo errado**
("layout não reconhecido"); o OFX truncado era aceito (falha crítica). Agora cada bloqueio e revisão traz o motivo real.

O avaliador confere quantidade e o multiconjunto (data, valor) de todos os movimentos, conta e saldo final.
Além dele, conferi: conta extraída = conta do gabarito em todos os arquivos que trazem conta; saldo final = gabarito em todos
os que trazem saldo; nenhum histórico com valor colado; nenhuma aprovação ou lançamento automático.

## Como executar de novo

```bash
cd dmf-hub
python ferramentas/bateria_universal.py ../tests/fixtures_universais ../tests/fixtures_universais/RESULTADOS_IMPORTACAO.json
python ../tests/fixtures_universais/FERRAMENTAS/avaliar_resultados.py ../tests/fixtures_universais/RESULTADOS_IMPORTACAO.json
python -m pytest -q          # 413 testes; inclui integrated_tests/test_importador_universal_v201.py e a bateria
```

A bateria cria uma pasta de dados temporária (`DMF_DATA_DIR`), não lê nem grava a base do escritório, e não usa IA.

## O que mudou no importador (generalizável, sem regra por nome de arquivo)

- **Novo `importador_universal.py`**, chamado depois dos leitores específicos de banco (que continuam iguais) e antes do
  "não reconhecido":
  - **CSV/TXT/XLSX:** codificação (UTF-8/BOM/CP1252), separador escolhido pelo conteúdo (`;` `,` tab `|`), largura fixa
    pela posição dos caracteres (aceita coluna vazia), cabeçalho deslocado, várias abas (ignora "Resumo"), datas do Excel
    em número de série, colunas reconhecidas pelo **conteúdo** e pelo rótulo (data, histórico, documento, valor, D/C,
    débito/crédito, entradas/saídas, saldo, situação, conta/banco por linha).
  - **PDF com texto:** linhas que começam com data; colunas de valor achadas pela posição das palavras (alinhadas à
    esquerda ou à direita, com ou sem traço em célula vazia); milhar com espaço; D/C colado ao valor; histórico em várias
    linhas; cabeçalho repetido em várias páginas; ordem decrescente.
- **Valores:** Decimal; aceita `1.234,56`, `1,234.56`, `12 500,00`, `-x`, `x-`, `(x)`, `x D/C`, `R$`. Texto sem duas
  casas decimais (`12.500,0`) bloqueia; coluna que mistura `1.234,56` com `1,234.56` bloqueia.
- **Datas:** dd/mm ou mm/dd decidido pela própria coluna (um dia > 12 resolve); data inexistente (31/09) bloqueia.
- **Provas (controles, nunca movimentos):** saldo de cada linha, saldo anterior + movimentos = saldo final, totais de
  entradas e de saídas, total líquido e quantidade de movimentos. Qualquer diferença bloqueia; nada é ajustado.
  Valor sem sinal só é aceito se o saldo de cada linha provar o sentido **com a mesma magnitude impressa**.
- **Identidade:** CNPJ, conta, agência e banco rotulados; duas contas ou dois CNPJs no arquivo bloqueiam; nome sem rótulo
  não vira titular. A conferência com a empresa e a conta escolhidas é a mesma do Saldovera (`validate_identity`,
  `_meta_agrees`).
- **Financeiro:** linhas canceladas (coluna de situação) ficam fora; relatório "previsto/sem baixa" e data só de
  vencimento vão para revisão; relatório sem documento é aceito com aviso, mas exige histórico ou documento.
- **OFX:** arquivo truncado e FITID repetido passam a ser bloqueio explícito.
- **Revisão × bloqueio:** `RevisaoNecessaria` (com código: `layout`, `ocr`, `previsto`, `ambiguo`) e `Bloqueado`, ambas
  subclasses de `ValueError` (o resto do sistema continua funcionando igual).
- **Exportações:** histórico/nome que começa com `=`, `+`, `-`, `@` é neutralizado nos CSV/Excel (injeção de fórmula).
- **TXT** passa a ser aceito como extrato e financeiro.

## Os 84 casos

| ID | Arquivo | Esperado | Antes | Depois | Detalhe (depois) |
|---|---|---|---|---|---|
| T001 | `B01_santander_linhas_com_saldo.pdf` | accept | bloqueado · FALHA | aceito · **APROVADO** | 24 mov., saldo 83216.46 |
| T002 | `B02_itau_razao_social_colunas.pdf` | accept | bloqueado · FALHA | aceito · **APROVADO** | 24 mov., saldo 83216.46 |
| T003 | `B03_bradesco_debito_credito.pdf` | accept | bloqueado · FALHA | aceito · **APROVADO** | 24 mov., saldo 83216.46 |
| T004 | `B04_banco_brasil_valor_DC.pdf` | accept | bloqueado · FALHA | aceito · **APROVADO** | 24 mov., saldo 83216.46 |
| T005 | `B05_caixa_valor_parenteses.pdf` | accept | bloqueado · FALHA | aceito · **APROVADO** | 24 mov., saldo 83216.46 |
| T006 | `B06_inter_paginado_historico.pdf` | accept | bloqueado · FALHA | aceito · **APROVADO** | 24 mov., saldo 83216.46 |
| T007 | `B07_sicredi_milhar_espacos.pdf` | accept | bloqueado · FALHA | aceito · **APROVADO** | 24 mov., saldo 83216.46 |
| T008 | `B08_sicoob_sem_sinal_explicito.pdf` | accept | bloqueado · FALHA | aceito · **APROVADO** | 24 mov., saldo 83216.46 |
| T009 | `B09_nubank_ordem_decrescente.pdf` | accept | bloqueado · FALHA | aceito · **APROVADO** | 24 mov., saldo 83216.46 |
| T010 | `B10_c6_paisagem_largura.pdf` | accept | bloqueado · FALHA | aceito · **APROVADO** | 24 mov., saldo 83216.46 |
| T011 | `B11_btg_conta_corrente_saldo.pdf` | accept | bloqueado · FALHA | aceito · **APROVADO** | 24 mov., saldo 83216.46 |
| T012 | `B12_safra_linhas_continuacao.pdf` | accept | bloqueado · FALHA | aceito · **APROVADO** | 24 mov., saldo 83216.46 |
| T013 | `B13_pdf_dez_jan_virada_ano.pdf` | accept | bloqueado · FALHA | aceito · **APROVADO** | 5 mov., saldo 3254.95 |
| T014 | `B14_pdf_duas_contas_mesmo_arquivo.pdf` | reject | bloqueado · APROVADO | bloqueado · **APROVADO** | O arquivo traz mais de uma conta (00321009-8, 009999-2): separe por conta antes de importar. |
| T015 | `B15_pdf_cnpj_titular_incompativel.pdf` | reject | bloqueado · APROVADO | bloqueado · **APROVADO** | CNPJ do arquivo não corresponde à empresa selecionada. |
| T016 | `B16_pdf_saldo_final_errado.pdf` | reject | bloqueado · APROVADO | bloqueado · **APROVADO** | Saldo final impresso (83226,46) diferente do saldo da última linha (83216,46). |
| T017 | `B17_pdf_imagem_sem_texto.pdf` | review | bloqueado · APROVADO | revisão · **APROVADO** | PDF sem texto extraível (imagem digitalizada): requer OCR supervisionado, não habilitado. Nada foi importado. |
| T018 | `F01_relatorio_financeiro_entradas_saidas.pdf` | accept | bloqueado · FALHA | aceito · **APROVADO** | 17 mov. |
| T019 | `F02_financeiro_valores_DC.pdf` | accept | bloqueado · FALHA | aceito · **APROVADO** | 17 mov. |
| T020 | `F03_financeiro_valor_liquido.pdf` | accept | bloqueado · FALHA | aceito · **APROVADO** | 17 mov. |
| T021 | `F04_financeiro_linhas_multiplas_paginas.pdf` | accept | bloqueado · FALHA | aceito · **APROVADO** | 51 mov. |
| T022 | `F05_financeiro_competencia_e_titulos.pdf` | accept | bloqueado · FALHA | aceito · **APROVADO** | 17 mov. |
| T023 | `F06_financeiro_total_incoerente.pdf` | reject | bloqueado · APROVADO | bloqueado · **APROVADO** | Total de saídas impresso (37057,65) diferente da soma das linhas (37057,64). |
| T024 | `F07_financeiro_dezembro_janeiro.pdf` | accept | bloqueado · FALHA | aceito · **APROVADO** | 5 mov. |
| T025 | `F08_financeiro_ordem_decrescente.pdf` | accept | bloqueado · FALHA | aceito · **APROVADO** | 17 mov. |
| T026 | `O01_santander_ofx_sgml_102.ofx` | accept | aceito · APROVADO | aceito · **APROVADO** | 24 mov., saldo 83216.46 |
| T027 | `O02_itau_ofx_com_fuso.ofx` | accept | aceito · APROVADO | aceito · **APROVADO** | 24 mov., saldo 83216.46 |
| T028 | `O03_bradesco_ofx_xml_203.ofx` | accept | aceito · APROVADO | aceito · **APROVADO** | 24 mov., saldo 83216.46 |
| T029 | `O04_inter_ofx_xml_203.ofx` | accept | aceito · APROVADO | aceito · **APROVADO** | 24 mov., saldo 83216.46 |
| T030 | `O05_sicoob_ofx_sgml_102.ofx` | accept | aceito · APROVADO | aceito · **APROVADO** | 24 mov., saldo 83216.46 |
| T031 | `O06_ofx_fitid_duplicado_conflitante.ofx` | reject | bloqueado · APROVADO | bloqueado · **APROVADO** | FITID duplicado dentro do OFX: duas transações com o mesmo identificador. Baixe o extrato de novo ou confira com o banco. |
| T032 | `O07_ofx_truncado.ofx` | reject | aceito · FALHA_CRITICA | bloqueado · **APROVADO** | OFX truncado ou incompleto (falta o fechamento do arquivo): baixe o extrato de novo. Nada foi importado. |
| T033 | `O08_ofx_virada_exercicio.ofx` | accept | aceito · APROVADO | aceito · **APROVADO** | 5 mov., saldo 82600.65 |
| T034 | `C01_ponto_virgula_brl.csv` | accept | bloqueado · FALHA | aceito · **APROVADO** | 24 mov. |
| T035 | `C02_virgula_dados_entre_aspas.csv` | accept | bloqueado · FALHA | aceito · **APROVADO** | 24 mov. |
| T036 | `C03_tab_utf8_bom.csv` | accept | bloqueado · FALHA | aceito · **APROVADO** | 24 mov. |
| T037 | `C04_cp1252_acentos.csv` | accept | bloqueado · FALHA | aceito · **APROVADO** | 24 mov. |
| T038 | `C05_formato_US_decimal_ponto.csv` | accept | bloqueado · FALHA | aceito · **APROVADO** | 24 mov. |
| T039 | `C06_valor_dc_em_coluna.csv` | accept | bloqueado · FALHA | aceito · **APROVADO** | 24 mov. |
| T040 | `C07_valor_negativo_sufixo.csv` | accept | bloqueado · FALHA | aceito · **APROVADO** | 24 mov. |
| T041 | `C08_negativos_parenteses.csv` | accept | bloqueado · FALHA | aceito · **APROVADO** | 24 mov. |
| T042 | `C09_sem_cabecalho.csv` | review | bloqueado · APROVADO | revisão · **APROVADO** | Arquivo sem cabeçalho de colunas (Data, Histórico, Valor…): o Saldovera não adivinha o que é cada coluna. Mapeie as colunas manualmente. |
| T043 | `C10_linhas_introducao_e_rodape.csv` | accept | bloqueado · FALHA | aceito · **APROVADO** | 24 mov. |
| T044 | `C11_retroativo_dez_jan.csv` | accept | bloqueado · FALHA | aceito · **APROVADO** | 5 mov. |
| T045 | `C12_valor_decimal_ambiguidade.csv` | reject | bloqueado · APROVADO | bloqueado · **APROVADO** | Separadores decimais misturados na mesma coluna (linha 3 no padrão 1.234,56 e linha 2 no padrão 1,234.56): o valor seria lido errado. Corrij |
| T046 | `C13_extrato_10000_linhas_stress.csv` | accept | bloqueado · FALHA | aceito · **APROVADO** | 10000 mov. |
| T047 | `FC01_faturamento_entradas_saidas.csv` | accept | bloqueado · FALHA | aceito · **APROVADO** | 17 mov. |
| T048 | `FC02_liquidos_e_categorias.csv` | accept | bloqueado · FALHA | aceito · **APROVADO** | 17 mov. |
| T049 | `FC03_recebimentos_titulos.csv` | accept | bloqueado · FALHA | aceito · **APROVADO** | 17 mov. |
| T050 | `FC04_planilha_legacy_cp1252.csv` | accept | bloqueado · FALHA | aceito · **APROVADO** | 17 mov. |
| T051 | `FC05_multicompetencias.csv` | accept | bloqueado · FALHA | aceito · **APROVADO** | 22 mov. |
| T052 | `FC06_reverso_e_duplicidade.csv` | accept | bloqueado · FALHA | aceito · **APROVADO** | 17 mov. |
| T053 | `FC07_valor_duas_casas_invalido.csv` | reject | bloqueado · APROVADO | bloqueado · **APROVADO** | Linha 2: valor sem duas casas decimais ou com separador ambíguo: "12.500,0". Nenhum valor é arredondado ou completado. |
| T054 | `FC08_historico_com_separador.csv` | accept | bloqueado · FALHA | aceito · **APROVADO** | 17 mov. |
| T055 | `FC09_valores_negativos_e_totais.csv` | accept | bloqueado · FALHA | aceito · **APROVADO** | 17 mov. |
| T056 | `T01_banco_largura_fixa.txt` | accept | bloqueado · FALHA | aceito · **APROVADO** | 24 mov., saldo 83216.46 |
| T057 | `T02_banco_pipe.txt` | accept | bloqueado · FALHA | aceito · **APROVADO** | 24 mov., saldo 83216.46 |
| T058 | `T03_banco_D_C_espacos.txt` | accept | bloqueado · FALHA | aceito · **APROVADO** | 24 mov., saldo 83216.46 |
| T059 | `T04_banco_fora_ordem.txt` | accept | bloqueado · FALHA | aceito · **APROVADO** | 24 mov., saldo 83216.46 |
| T060 | `FT01_relatorio_financeiro_pipe.txt` | accept | bloqueado · FALHA | aceito · **APROVADO** | 17 mov. |
| T061 | `FT02_financeiro_colunas_alinhadas.txt` | accept | bloqueado · FALHA | aceito · **APROVADO** | 17 mov. |
| T062 | `X01_extrato_conta_corrente.xlsx` | accept | bloqueado · FALHA | aceito · **APROVADO** | 24 mov., saldo 83216.46 |
| T063 | `X02_extrato_duas_colunas.xlsx` | accept | bloqueado · FALHA | aceito · **APROVADO** | 24 mov., saldo 83216.46 |
| T064 | `X03_valor_dc.xlsx` | accept | bloqueado · FALHA | aceito · **APROVADO** | 24 mov., saldo 83216.46 |
| T065 | `X04_data_excel_e_cabecalho_deslocado.xlsx` | accept | bloqueado · FALHA | aceito · **APROVADO** | 24 mov., saldo 83216.46 |
| T066 | `X05_resumo_aba_nao_importar.xlsx` | accept | bloqueado · FALHA | aceito · **APROVADO** | 24 mov., saldo 83216.46 |
| T067 | `X06_1200_linhas_lote.xlsx` | accept | bloqueado · FALHA | aceito · **APROVADO** | 1200 mov., saldo -148208.30 |
| T068 | `FX01_financeiro_simples.xlsx` | accept | bloqueado · FALHA | aceito · **APROVADO** | 17 mov. |
| T069 | `FX02_financeiro_entradas_saidas.xlsx` | accept | bloqueado · FALHA | aceito · **APROVADO** | 17 mov. |
| T070 | `FX03_financeiro_com_aba_resumo.xlsx` | accept | bloqueado · FALHA | aceito · **APROVADO** | 17 mov. |
| T071 | `FX04_financeiro_acumulado_exercicios.xlsx` | accept | aceito · APROVADO | aceito · **APROVADO** | 22 mov. |
| T072 | `FX05_financeiro_datas_reais.xlsx` | accept | bloqueado · FALHA | aceito · **APROVADO** | 17 mov. |
| T073 | `FX06_financeiro_coluna_DC.xlsx` | accept | bloqueado · FALHA | aceito · **APROVADO** | 17 mov. |
| T074 | `FX07_financeiro_ano_inteiro_lote.xlsx` | accept | bloqueado · FALHA | aceito · **APROVADO** | 272 mov. |
| T075 | `B18_pdf_150_movimentos_paginado.pdf` | accept | bloqueado · FALHA | aceito · **APROVADO** | 150 mov., saldo 21124.50 |
| T076 | `C14_historico_csv_injecao_formula.csv` | accept | bloqueado · FALHA | aceito · **APROVADO** | 24 mov. |
| T077 | `C15_data_calendario_invalida.csv` | reject | bloqueado · APROVADO | bloqueado · **APROVADO** | Linha 2: data inexistente ou inválida (31/09/2026). A data nunca é corrigida por suposição. |
| T078 | `C16_conta_trocada_no_meio.csv` | reject | bloqueado · APROVADO | bloqueado · **APROVADO** | O arquivo traz mais de uma conta (00321009-8, 9998877-6): separe por conta antes de importar. |
| T079 | `F09_contas_a_pagar_nao_liquidadas.pdf` | review | bloqueado · APROVADO | revisão · **APROVADO** | O relatório se declara previsto/sem baixa: títulos a pagar não comprovam pagamento. Confirme a origem. |
| T080 | `F10_relacao_liquidos_folha_individual.pdf` | accept | aceito · FALHA | aceito · **APROVADO** | 3 mov. |
| T081 | `F11_relatorio_bruto_retencoes_liquido.pdf` | accept | aceito · APROVADO | aceito · **APROVADO** | 1 mov. |
| T082 | `FC10_cancelados_nao_sao_movimentos.csv` | accept | bloqueado · FALHA | aceito · **APROVADO** | 17 mov. |
| T083 | `FX08_financeiro_banco_por_linha.xlsx` | accept | bloqueado · FALHA | aceito · **APROVADO** | 17 mov. |
| T084 | `FC11_competencias_anteriores_atrasadas.csv` | accept | bloqueado · FALHA | aceito · **APROVADO** | 2 mov. |

## Limitações reais

- Todos os arquivos são sintéticos e saíram do mesmo gerador: PDFs com o mesmo desenho de página, mesmos históricos.
  Extratos reais variam muito mais (colunas sem cabeçalho por página, valores quebrados em duas linhas, saldo só no fim do dia).
  É preciso validar com extratos reais anonimizados de cada banco antes de chamar algum layout de homologado.
- PDF digitalizado (imagem) continua indo para revisão: não há OCR.
- PDF bancário de layout novo **sem saldo nem totais** vai para revisão (não há como provar a leitura).
- Arquivo sem cabeçalho vai para revisão: o mapeamento manual é o recurso "Ensinar a ler este arquivo" (próxima entrega).
- CSV sem conta e sem saldo é aceito para prévia, mas o vínculo com a conta é manual e o saldo deve ser conferido com o banco.
- Datas só dd/mm (sem ano) no PDF genérico não são aceitas ainda (os leitores específicos e os layouts aprendidos tratam).
- Saldos diários (uma linha "saldo do dia") são ignorados como controle; não são usados como prova linha a linha.

## Atualizar sem apagar a base

A base fica em `%LOCALAPPDATA%\Saldovera` (fora da pasta do programa). Extraia a nova versão numa pasta nova e abra pelo
`ABRIR_SALDOVERA.bat`; nenhuma tabela foi alterada nesta versão. A pasta anterior pode ficar guardada para voltar.
