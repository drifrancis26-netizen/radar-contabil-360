# DMF Contábil Hub v1.0.6 — Conciliação orientada por etapas

**Pacote de teste Windows.** Aplicação Python/FastAPI/SQLite, sem React/CDN obrigatórios, sem contas, XMLs ou PDFs empresariais pré-importados.

## Instalação — escolha UM modo

- **`01_INSTALAR_E_ABRIR_TESTE_WINDOWS.bat`**: continua **a mesma base de TESTE** do instalador anterior `%LOCALAPPDATA%\DMF_Contabil_Hub_TESTE_GITHUB_20261020`. Faz uma cópia preventiva do SQLite antes de abrir; **feche o Hub antigo primeiro**. Assim documentos já importados nessa base continuarão visíveis. **Não toca na base de produção** da v1.0.5.
- **`01B_INICIAR_COM_BASE_NOVA_WINDOWS.bat`**: cria uma base totalmente nova em `%LOCALAPPDATA%\DMF_Contabil_Hub_TESTE_FLUXO_v1_0_6`; não reaproveita nada da base de testes anterior. Os cadastros de teste persistem entre execuções.

Extraia o ZIP em uma **pasta NOVA**; não sobreponha uma instalação já existente. Execute somente um inicializador acima, aguarde o ambiente Python da própria pasta e abra `http://127.0.0.1:8501/workspace`. Se a porta estiver ocupada, encerre o Hub antigo com Ctrl+C primeiro. Python compatível: 3.11–3.14. Dependências ausentes podem exigir internet no primeiro uso.

`02_VALIDAR_FLUXO_WINDOWS.bat`: diagnóstico breve com SQLite temporário, sem examinar a base da empresa e sem precisar de pytest/Node obrigatoriamente.

## Passo a passo da conciliação

1. **Contas bancárias:** registre a conta e relacione-a à analítica do Plano de Contas aprovado.
2. **Extratos:** escolha arquivo, confirme titularidade/conta/data, revise a **PRÉVIA NÃO SALVA**, marque a confirmação e salve. Somente depois ele entrará em **Arquivos salvos**.
3. **Relatórios financeiros:** importe Gerente MAX PDF, CSV ou XLSX homologado. Leia a prévia (não salva), revise empresa/conta e marque a confirmação manual de vínculo bancário, se aplicável; então salve. Arquivos de entrada e saída do financeiro são parte desta etapa, e não outra tela duplicada.
4. **Líquidos da folha:** fonte auxiliar — competência não é a data de pagamento.
5. **Comprovantes e notas:** importe comprovantes suportados; em tela separada nesta etapa é possível **pré-analisar XML de NF-e/NFS-e** sem salvar, inclusive contra um relatório financeiro já salvo. XML não é comprovação de baixa.
6. **Confronto e pendências:** selecione as fontes banco/financeiro da mesma conta e execute **manualmente**. Candidatos exatos, não encontrados, ambíguos e possíveis agrupamentos N:1 permanecem pendentes de revisão documental.

Cada etapa mostra **somente arquivos realmente armazenados no SQLite**, com nome, importação, período, quantidade, conta, avisos e link de download do original. Status “SALVO COM AVISOS” não significa conciliação. Não existe aprovação automática.

A escolha de arquivo **não altera silenciosamente o tipo**. Se um arquivo bancário for selecionado na tela de folha/financeiro, o sistema informa a incompatibilidade e bloqueia a ação até o usuário escolher a etapa correta.

## Alterações incorporadas — origem

**PRs #2 a #6 (GitHub `main`)**: correção de referência por token inteiro, melhora de performance `suggest/enrich`, migration 2 SQLite, novo gráfico de linha Radar 360 e tolerância de centavos Gerente MAX. **Sem mudanças nessas regras originais**.

**Branch experimental `melhoria/crosscheck-agrupamento-n1` (adaptada):** sugestões N:1 de 2–4 títulos por centavos, sinais e datas, limitadas a 18 candidatos por janela. Adicionamos proteção para não reutilizar o mesmo título entre agrupamentos candidatos. As sugestões **não somem da lista de pendências e não são aprovadas**.

**Branches SIEG (adaptação offline, sem autenticação):** módulo `sieg_nf_parser.py` extrai campos NF-e/NFS-e, valida CNPJ e bloqueia DTD/ENTITY; `sieg_nf_match.py` produz sugestões por documento/valor/sentido/data, sem confundir valor coincidente com pagamento; `sieg_client.py` contém um transporte experimental **deliberadamente desativado**, que NÃO faz download nem usa a API real. Integração online SIEG só será realizada após autorização, credenciais novas em ambiente seguro, contrato de API homologado e testes LGPD. **Não colocar chave, JWT, OAuth no frontend ou no ZIP.**

**Arquivos novos:** `assets/import_flow_v106.js/.css`, `hub_import_flow_v106.py`, testes isolados `integrated_tests/test_v106_import_flow.py` e `test_v106_sieg_layers.py`.

## Testes e limitações

- `21 passed` no conjunto direcionado de importação, crosscheck, conciliação, SQLite, Gerente MAX, Radar e workspaces; `8 passed` adicionais dos módulos opcionais SIEG — testes sintéticos.
- Navegador isolado, layout desktop 1440 px e móvel 390 px: seis etapas, links/status de arquivos, opções por documento e confronto final. Nenhum pedido de gravação disparado ao navegar.
- Smoke check (`VALIDAR_FLUXO_v106.py`) aprovado em SQLite temporário; não acessa documentos reais.
- **A suíte histórica completa não terminou** dentro do limite do ambiente no teste legado de PDFs reais; a regressão sem quatro arquivos de teste com PDFs demorados foi aprovada (ver relatório no pacote). Não representa homologação integral em produção nem do SIEG online.
- Aplicação no Windows do usuário ainda precisa de validação visual com empresa, conta, PDF bancário, financeiro e botão de confronto.

## Segurança e rollback

Não há automatização de pagamentos, baixas, lançamentos, conciliação “100%” ou configuração de IA externa. `Decimal`, sinais, controle de empresa/conta, originais e confirmação humana foram preservados. SIEG desativado.

1. Encerre o processo do Hub de testes.
2. Para voltar ao comportamento anterior, **execute o inicializador da versão anterior** na pasta antiga. Essa atualização não a modifica.
3. Se usou a mesma base de teste do instalador anterior e quiser reverter também o banco, ela foi copiada para `%LOCALAPPDATA%\DMF_Contabil_Hub_TESTE_GITHUB_20261020\backups_antes_v106`. Feche ambos os Hubs antes de restaurar o arquivo escolhido. Preserve outra cópia da base atual antes de copiar de volta.
4. `CREATE INDEX IF NOT EXISTS` adiciona índices sem excluir dados; rollback técnico dos índices em ambiente TESTE: `DROP INDEX IF EXISTS idx_matches_v1_company; DROP INDEX IF EXISTS idx_analysis_v1_latest;`. **Não execute SQL de rollback em produção sem backup e avaliação.**

Os módulos SIEG opcionais não alteram schema nem criam registros. A interface de prévia XML deliberadamente não persiste o XML. Excluir/alterar arquivos históricos não foi habilitado para evitar perda de rastreabilidade.
