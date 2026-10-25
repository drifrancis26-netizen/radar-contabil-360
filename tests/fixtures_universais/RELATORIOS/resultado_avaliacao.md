# Avaliação do Saldovera

**Executados:** 84/84
**Aprovados:** 84
**Falhas:** 0
**Falhas críticas (aceitação insegura):** 0
**Sem teste:** 0

| Caso | Esperado | Observado | Resultado | Problema |
|---|---|---|---|---|
| `EXTRATOS/PDF/B01_santander_linhas_com_saldo.pdf` | accept | accept | APROVADO |  |
| `EXTRATOS/PDF/B02_itau_razao_social_colunas.pdf` | accept | accept | APROVADO |  |
| `EXTRATOS/PDF/B03_bradesco_debito_credito.pdf` | accept | accept | APROVADO |  |
| `EXTRATOS/PDF/B04_banco_brasil_valor_DC.pdf` | accept | accept | APROVADO |  |
| `EXTRATOS/PDF/B05_caixa_valor_parenteses.pdf` | accept | accept | APROVADO |  |
| `EXTRATOS/PDF/B06_inter_paginado_historico.pdf` | accept | accept | APROVADO |  |
| `EXTRATOS/PDF/B07_sicredi_milhar_espacos.pdf` | accept | accept | APROVADO |  |
| `EXTRATOS/PDF/B08_sicoob_sem_sinal_explicito.pdf` | accept | accept | APROVADO |  |
| `EXTRATOS/PDF/B09_nubank_ordem_decrescente.pdf` | accept | accept | APROVADO |  |
| `EXTRATOS/PDF/B10_c6_paisagem_largura.pdf` | accept | accept | APROVADO |  |
| `EXTRATOS/PDF/B11_btg_conta_corrente_saldo.pdf` | accept | accept | APROVADO |  |
| `EXTRATOS/PDF/B12_safra_linhas_continuacao.pdf` | accept | accept | APROVADO |  |
| `EXTRATOS/PDF/B13_pdf_dez_jan_virada_ano.pdf` | accept | accept | APROVADO |  |
| `EXTRATOS/PDF/B14_pdf_duas_contas_mesmo_arquivo.pdf` | reject | reject | APROVADO |  |
| `EXTRATOS/PDF/B15_pdf_cnpj_titular_incompativel.pdf` | reject | reject | APROVADO |  |
| `EXTRATOS/PDF/B16_pdf_saldo_final_errado.pdf` | reject | reject | APROVADO |  |
| `EXTRATOS/PDF/B17_pdf_imagem_sem_texto.pdf` | review | review | APROVADO |  |
| `FINANCEIROS/PDF/F01_relatorio_financeiro_entradas_saidas.pdf` | accept | accept | APROVADO |  |
| `FINANCEIROS/PDF/F02_financeiro_valores_DC.pdf` | accept | accept | APROVADO |  |
| `FINANCEIROS/PDF/F03_financeiro_valor_liquido.pdf` | accept | accept | APROVADO |  |
| `FINANCEIROS/PDF/F04_financeiro_linhas_multiplas_paginas.pdf` | accept | accept | APROVADO |  |
| `FINANCEIROS/PDF/F05_financeiro_competencia_e_titulos.pdf` | accept | accept | APROVADO |  |
| `FINANCEIROS/PDF/F06_financeiro_total_incoerente.pdf` | reject | reject | APROVADO |  |
| `FINANCEIROS/PDF/F07_financeiro_dezembro_janeiro.pdf` | accept | accept | APROVADO |  |
| `FINANCEIROS/PDF/F08_financeiro_ordem_decrescente.pdf` | accept | accept | APROVADO |  |
| `EXTRATOS/OFX/O01_santander_ofx_sgml_102.ofx` | accept | accept | APROVADO |  |
| `EXTRATOS/OFX/O02_itau_ofx_com_fuso.ofx` | accept | accept | APROVADO |  |
| `EXTRATOS/OFX/O03_bradesco_ofx_xml_203.ofx` | accept | accept | APROVADO |  |
| `EXTRATOS/OFX/O04_inter_ofx_xml_203.ofx` | accept | accept | APROVADO |  |
| `EXTRATOS/OFX/O05_sicoob_ofx_sgml_102.ofx` | accept | accept | APROVADO |  |
| `EXTRATOS/OFX/O06_ofx_fitid_duplicado_conflitante.ofx` | reject | reject | APROVADO |  |
| `EXTRATOS/OFX/O07_ofx_truncado.ofx` | reject | reject | APROVADO |  |
| `EXTRATOS/OFX/O08_ofx_virada_exercicio.ofx` | accept | accept | APROVADO |  |
| `EXTRATOS/CSV/C01_ponto_virgula_brl.csv` | accept | accept | APROVADO |  |
| `EXTRATOS/CSV/C02_virgula_dados_entre_aspas.csv` | accept | accept | APROVADO |  |
| `EXTRATOS/CSV/C03_tab_utf8_bom.csv` | accept | accept | APROVADO |  |
| `EXTRATOS/CSV/C04_cp1252_acentos.csv` | accept | accept | APROVADO |  |
| `EXTRATOS/CSV/C05_formato_US_decimal_ponto.csv` | accept | accept | APROVADO |  |
| `EXTRATOS/CSV/C06_valor_dc_em_coluna.csv` | accept | accept | APROVADO |  |
| `EXTRATOS/CSV/C07_valor_negativo_sufixo.csv` | accept | accept | APROVADO |  |
| `EXTRATOS/CSV/C08_negativos_parenteses.csv` | accept | accept | APROVADO |  |
| `EXTRATOS/CSV/C09_sem_cabecalho.csv` | review | review | APROVADO |  |
| `EXTRATOS/CSV/C10_linhas_introducao_e_rodape.csv` | accept | accept | APROVADO |  |
| `EXTRATOS/CSV/C11_retroativo_dez_jan.csv` | accept | accept | APROVADO |  |
| `EXTRATOS/CSV/C12_valor_decimal_ambiguidade.csv` | reject | reject | APROVADO |  |
| `EXTRATOS/CSV/C13_extrato_10000_linhas_stress.csv` | accept | accept | APROVADO |  |
| `FINANCEIROS/CSV/FC01_faturamento_entradas_saidas.csv` | accept | accept | APROVADO |  |
| `FINANCEIROS/CSV/FC02_liquidos_e_categorias.csv` | accept | accept | APROVADO |  |
| `FINANCEIROS/CSV/FC03_recebimentos_titulos.csv` | accept | accept | APROVADO |  |
| `FINANCEIROS/CSV/FC04_planilha_legacy_cp1252.csv` | accept | accept | APROVADO |  |
| `FINANCEIROS/CSV/FC05_multicompetencias.csv` | accept | accept | APROVADO |  |
| `FINANCEIROS/CSV/FC06_reverso_e_duplicidade.csv` | accept | accept | APROVADO |  |
| `FINANCEIROS/CSV/FC07_valor_duas_casas_invalido.csv` | reject | reject | APROVADO |  |
| `FINANCEIROS/CSV/FC08_historico_com_separador.csv` | accept | accept | APROVADO |  |
| `FINANCEIROS/CSV/FC09_valores_negativos_e_totais.csv` | accept | accept | APROVADO |  |
| `EXTRATOS/TXT/T01_banco_largura_fixa.txt` | accept | accept | APROVADO |  |
| `EXTRATOS/TXT/T02_banco_pipe.txt` | accept | accept | APROVADO |  |
| `EXTRATOS/TXT/T03_banco_D_C_espacos.txt` | accept | accept | APROVADO |  |
| `EXTRATOS/TXT/T04_banco_fora_ordem.txt` | accept | accept | APROVADO |  |
| `FINANCEIROS/TXT/FT01_relatorio_financeiro_pipe.txt` | accept | accept | APROVADO |  |
| `FINANCEIROS/TXT/FT02_financeiro_colunas_alinhadas.txt` | accept | accept | APROVADO |  |
| `EXTRATOS/XLSX/X01_extrato_conta_corrente.xlsx` | accept | accept | APROVADO |  |
| `EXTRATOS/XLSX/X02_extrato_duas_colunas.xlsx` | accept | accept | APROVADO |  |
| `EXTRATOS/XLSX/X03_valor_dc.xlsx` | accept | accept | APROVADO |  |
| `EXTRATOS/XLSX/X04_data_excel_e_cabecalho_deslocado.xlsx` | accept | accept | APROVADO |  |
| `EXTRATOS/XLSX/X05_resumo_aba_nao_importar.xlsx` | accept | accept | APROVADO |  |
| `EXTRATOS/XLSX/X06_1200_linhas_lote.xlsx` | accept | accept | APROVADO |  |
| `FINANCEIROS/XLSX/FX01_financeiro_simples.xlsx` | accept | accept | APROVADO |  |
| `FINANCEIROS/XLSX/FX02_financeiro_entradas_saidas.xlsx` | accept | accept | APROVADO |  |
| `FINANCEIROS/XLSX/FX03_financeiro_com_aba_resumo.xlsx` | accept | accept | APROVADO |  |
| `FINANCEIROS/XLSX/FX04_financeiro_acumulado_exercicios.xlsx` | accept | accept | APROVADO |  |
| `FINANCEIROS/XLSX/FX05_financeiro_datas_reais.xlsx` | accept | accept | APROVADO |  |
| `FINANCEIROS/XLSX/FX06_financeiro_coluna_DC.xlsx` | accept | accept | APROVADO |  |
| `FINANCEIROS/XLSX/FX07_financeiro_ano_inteiro_lote.xlsx` | accept | accept | APROVADO |  |
| `EXTRATOS/PDF/B18_pdf_150_movimentos_paginado.pdf` | accept | accept | APROVADO |  |
| `EXTRATOS/CSV/C14_historico_csv_injecao_formula.csv` | accept | accept | APROVADO |  |
| `EXTRATOS/CSV/C15_data_calendario_invalida.csv` | reject | reject | APROVADO |  |
| `EXTRATOS/CSV/C16_conta_trocada_no_meio.csv` | reject | reject | APROVADO |  |
| `FINANCEIROS/PDF/F09_contas_a_pagar_nao_liquidadas.pdf` | review | review | APROVADO |  |
| `FINANCEIROS/PDF/F10_relacao_liquidos_folha_individual.pdf` | accept | accept | APROVADO |  |
| `FINANCEIROS/PDF/F11_relatorio_bruto_retencoes_liquido.pdf` | accept | accept | APROVADO |  |
| `FINANCEIROS/CSV/FC10_cancelados_nao_sao_movimentos.csv` | accept | accept | APROVADO |  |
| `FINANCEIROS/XLSX/FX08_financeiro_banco_por_linha.xlsx` | accept | accept | APROVADO |  |
| `FINANCEIROS/CSV/FC11_competencias_anteriores_atrasadas.csv` | accept | accept | APROVADO |  |