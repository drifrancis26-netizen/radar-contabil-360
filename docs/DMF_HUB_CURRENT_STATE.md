# DMF Hub — fonte atual para Claude/Codex

> **v3.0.63 (09/11/2026):** Provisões por XML com natureza da operação: CFOP da NF-e decide se há o que pagar
> (remessa/bonificação/comodato/conserto fora por padrão; mista e 5.949 a revisar), NCM/valor unitário sinalizam
> possível imobilizado, contas por NCM (`notas_xml_ncm_v363`), código do serviço LC 116 na NFS-e com aviso de INSS,
> sugestões de débito/crédito e classificação em lote. Catálogo em `dmf-hub/notas_natureza_v363.py`; detalhes em
> `dmf-hub/CHANGELOG_v3_0_63.md`. Testes: `test_notas_natureza_v363.py` (provisões: 107 aprovados).
>
> **Estado em 09/11/2026 (v3.0.62, branch `melhoria/v3019-integracao`).** O pacote local Saldovera v3.0.62 (06/11/2026)
> foi aplicado sobre a v3.0.55: provisão por XML do SIEG (`provisao_xml_v356.py`, retenções CSRF/IRRF/ISS/INSS,
> cancelamentos, exclusão de importação), contas novas com TXT do plano (`contas_novas_v358.py`), Notas do MV só NF-e e
> Acompanhamento de Entradas/Saídas da Domínio no layout paisagem (`fiscal_paisagem_v362.py`). O que mudou de versão a
> versão está em `dmf-hub/ATUALIZACAO_v3_0_62_LEIA_PRIMEIRO.txt`. Os três módulos ganharam testes em 09/11/2026
> (`test_provisao_xml_v356.py`, `test_contas_novas_v358.py`, `test_fiscal_paisagem_v362.py`). A suíte completa não foi
> reexecutada aqui: testes com `fastapi.testclient` exigem o ambiente com as dependências instaladas.
>
> **Estado em 03/11/2026 (v3.0.20, branch `melhoria/v3019-integracao`).** A `main` ainda está na v1.0.8. A linha atual
> é `main` → `melhoria/v109` → `v201` → `v202` → `v210` → `v300` → `v3019-integracao`, que traz o pacote local v3.0.19,
> a segregação por empresa com padrão seguro (lógica da branch `v301`, que não deve ser mesclada separadamente) e o
> Razão em Excel com cruzamento entre contas. Leia `dmf-hub/CHANGELOG_v3_0_20.md` e `dmf-hub/ARQUITETURA.md`.
> O que vem abaixo é o registro histórico da importação v1.0.5.

Importado em 20/10/2026 do pacote DMF_Contabil_Hub_v1_0_5_NAVEGACAO_CORRIGIDA_COMPLETO.zip.
SHA256 do ZIP: f11953aa6887391989311ee1edad1d86be9758f3849e4e1a390516895cfed2bf.

## Estrutura

`dmf-hub/` contém os 101 arquivos textuais originais do pacote, preservados byte a byte, mais orientações de colaboração. O scaffold Vite da raiz e suas regras/documentos foram preservados. Os documentos `docs/CURRENT_STATE.md` e `docs/CODEX_START_PROMPT.md` na raiz descrevem o Radar anterior; não são especificação atual do backend do Hub. Para o Hub, usar este documento e os arquivos LEIA_PRIMEIRO_v1_0_4.md / LEIA_PRIMEIRO_v1_0_5.md.

## Stack e entrada

Python/FastAPI/Uvicorn/SQLite/pdfplumber/Decimal. Frontend principal: workspace.html e assets/workspace.js, v1.js, radar_elite.js, elite_selects.js, workspace_v103.js, com CSS local. Os arquivos React/HTML legados não são a entrada principal. `start.py` abre o servidor loopback na porta 8501; `server.py` serve `/workspace`.

Backend: hub_api.py (persistência), hub_setup.py (empresa/plano/banco), hub_v08.py (fontes/fiscal/movimento), hub_v1.py (auditoria/conciliação/aprovação), radar_history.py (saldos mensais), hub_quality_v103.py (cobertura/prévia), finance_gerente_max.py e hub_crosscheck_v104.py (leitor e confronto novo). Motores: engine.py, dominio_pdf.py, dominio_compare.py, radar_v1.py e reconciliation_v*.py.

## Evolução desde o dossiê v1.0.3

- v1.0.4: leitor PDF nativo Gerente MAX, vínculo bancário e confronto Santander × financeiro; base independente `%LOCALAPPDATA%\\DMF_Contabil_Hub_LIMPO_v1_0_4` pelo BAT específico. Não apaga bases anteriores e permanece persistente após primeiro uso.
- v1.0.5: navegação do onboarding, botão Nova empresa e redirecionamento ao cadastro quando não há empresa ativa.
- A documentação v1.0.4 registra 278 movimentos financeiros e 193 candidatos dentre 240 movimentos bancários na amostra. São resultados históricos declarados no pacote, não testes repetidos nesta publicação. Candidatos não são pagamentos definitivamente conciliados; diferenças de centavos permanecem sinalizadas.

## Validação desta publicação

Todos os fontes Python foram analisados sintaticamente por AST; verificação de nomes de arquivos de credencial/base e padrões comuns de segredos não encontrou itens. Não há banco operacional, extrato empresarial ou chave de API no pacote. Seis arquivos binários de apoio (cinco screenshots históricos e um PDF sintético vazio de teste) foram omitidos desta publicação. A aprovação automática bloqueou o envio de screenshot; os fontes, testes e documentação textual foram publicados. Cenários que exigem o PDF de exemplo precisam receber a fixture antes de execução. Os PDFs externos necessários a alguns testes não são distribuídos. Suite funcional e Windows não foram reexecutados nesta publicação. Logs e screenshots são históricos.

## Desenvolvimento

```bash
cd dmf-hub
python -m venv .venv
# Ative o ambiente conforme seu sistema
python -m pip install -r requirements-dev.txt
python -m pytest -q
python start.py
```

Para testes com PDFs externos, conferir `DMF_TEST_DOCUMENTS` nos testes e fornecer amostras autorizadas fora do Git. Nunca commitar bases, extratos de clientes, credenciais ou ambientes virtuais.

## Pendências e regras

SIEG real desativado; IA externa (v1.9.6, a pedido do usuário) é opcional e vem desligada: exige provedor + chave nesta máquina e autorização por empresa, com mascaramento de CNPJ/CPF e registro de uso, e só sugere/escreve (nunca aprova nem lança); sem autenticação multiusuário. v1.9.8: controle de documentos da carteira (local, por computador) e auditoria da ECD a partir do TXT (erro comprovado / alerta / não verificado; não substitui o PGE e não altera o arquivo). Não há atestado de conciliação integral. Preservar Decimal, sinais, plano por empresa, originais e aprovação humana. Movimentos não substituem saldos. As sugestões recebidas de revisão externa precisam ser verificadas contra v1.0.5: não presumir que uma ação solicitada já está implementada. Aplicar uma mudança de cada vez com teste e retorno possível pelo Git. Não alterar o deploy Vercel como parte de uma melhoria local do Hub.


## v3.0.64 – v3.0.71 (nov/2026)
- v3.0.64/66: SISPAG e outros lotes do banco desmembrados pelo financeiro (uma conta por linha); Fornecedores pago × em aberto pelas provisões (`fornecedores_pagos_v364`).
- v3.0.65/67: contas a pagar por vencimento e zip de vários meses (`financeiro_v326`), leitura rápida conferida pelos totais.
- v3.0.68: um financeiro para várias contas bancárias (`financeiro_compartilhado_v368`).
- v3.0.69: extratos BB (Consultas), Banco do Nordeste e Santander IBPJ com prova de saldo; partes emendadas; zip no lote (`extratos_v369`, `lote_zip_v369`).
- v3.0.70: Controladoria (`controladoria_v370`, `folha_cc_v370`, `controladoria.html`): base gerencial única, painel, tabela móvel, balancete gerencial. Ver CHANGELOG_v3_0_70.md.
- v3.0.71: leitura mais rápida/segura (contas a pagar ~1,3 s, arquivo no campo errado redirecionado, OFX BR, zip aninhado, lote com cancelar) e Controladoria com encargos estimados, folha no balancete gerencial por natureza e orçado × realizado. Ver CHANGELOG_v3_0_71.md.
- v3.0.71.1: Itaú "Extrato Unificado" com aplicação automática (saldo da conta e saldo total conferidos).
- v3.0.72: XML das provisões conferido com o SIEG (NFS-e ListaNfse, consignação fora, histórico padrão, filtro mês/tipo, contas por grupo de itens) e Balancete da Domínio interativo na Controladoria (composição, centro de custo, grupos arrastáveis, sem duplicar MV × XML). Ver CHANGELOG_v3_0_72_release.md.
- v3.0.135 (branch `melhoria/v3135-revisao-fechamento`): Revisão do fechamento em `/revisao` (saldo explicado por documento, pontos de atenção, conferência do Razão, variações do Balancete); só leitura, sem tabela nova. Ver CHANGELOG_v3_0_135.md.
- v3.0.136 (mesma branch): dossiê da revisão em Excel, fila das pendências anotadas e "revisar de novo" por reimportação. Ver CHANGELOG_v3_0_136.md.


## v3.0.145 — Comparativo e evolução por conta (16/11/2026)
Branch `melhoria/v3145-evolucao-contas-comparativo`, sobre a v3.0.144 do Claude (`99985ae1`). Nova aba `Controladoria → Evolução das contas`, com gráficos e variações mensais, fonte Balancete/Razão existente, isolamento por empresa e filtros de CC preservados. Módulo `assets/controladoria_evolucao.js`; sem migração de banco.
O parser `dominio_pdf.py` passa a isolar o início do primeiro valor e valida toda a linha até sua borda final, para evitar truncamento silencioso. O erro foi reproduzido por testes sintéticos antes da correção. O PDF real anexado não pôde ser executado nesta conversa: ambiente local indisponível. Resultados efetivos dos testes e pacote de atualização nos pipelines/PR da branch. Leia `dmf-hub/CHANGELOG_v3_0_145.md` para escopo, critérios, aplicação e retorno. Não afirmar que a instalação do usuário ou análises salvas já foram atualizadas.
