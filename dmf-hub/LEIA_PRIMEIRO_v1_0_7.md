# DMF Contábil Hub v1.0.7 — Confronto inteligente e fiscal Domínio (teste)

## Status
Edição de TESTE, construída sobre o Hub v1.0.6, mantendo Python/FastAPI/SQLite e módulos de Radar e Fiscal. Não substitua a instalação operacional sem homologação. Nenhuma importação converte nota em baixa, pagamento ou lançamento contábil.

## Fluxo linear
Empresa → conta bancária → extrato bancário → relatório financeiro → folha → comprovantes/SIEG → **Acompanhamento de Entradas e Saídas Domínio** → **Confronto e pendências**.

Acompanhamento de Entradas/ Saídas do Domínio é documento FISCAL, não relatório de entradas/saídas de caixa. Na versão v1.0.7, o leitor **Entradas PDF nativo** está validado com o arquivo fornecido: 10 páginas, 487 notas fiscais, R$ 5.774.378,75 somados, iguais ao total impresso. Cinco valores estavam visualmente sobrepostos por texto de fornecedores: extraídos da coluna Outras independente sob campos tributários zerados, conferidos pelo Total Geral e **marcados para revisão humana**. Não são novos lançamentos.

O arquivo real de **Saídas** não estava disponível: seleção e reconhecimento preliminar foram previstos, mas salvamento permanece bloqueado até homologar uma amostra verdadeira.

## Central de decisão de confronto
- Classificação preliminar 1:1 por empresa, conta, mesma data, valor absoluto e sinal exatos, com unicidade das duas fontes.
- Transferências e operações internas ficam em aba de revisão, fora da confirmação rápida em lote.
- Abas para pendências, ambiguidades, agrupamentos N:1, validados e evidências; cada lista exibe até 100 linhas por página. Check-all só seleciona linhas dessa página.
- Confirmações/rejeições/reabertura EXIGEM ação humana explícita e justificativa; histórico em `review_decisions_v107` e `review_audit_v107` com data/hora e marcador `OPERADOR_LOCAL` (a instalação local **não autentica usuário individual**).
- Operação restrita à empresa, às fontes com mesmo ID de conta, a hashes de fonte imutáveis e às linhas 1:1 elegíveis; índices únicos impedem dupla confirmação de um mesmo movimento ou título.
- Não modifica `matches_v1`, `allocations_v1`, `v08_approvals`, nem a contabilidade.
- CSV de auditoria exportável pelo botão **Exportar revisão CSV**.
- Pontuação é indicador determinístico para ordenação, **NÃO probabilidade calibrada ou prova de quitação**.

## Fontes auxiliares
Folha e comprovantes aparecem como documentação de apoio. Documentos fiscais arquivados no módulo Domínio podem ser referenciados na evidência de um par somente quando número da nota, valor exato, direção coerente e cronologia não contradizem o movimento. A data da nota não substitui a data bancária. A integração SIEG online continua desativada; o leitor de XML local, disponibilizado na v1.0.6, não realiza downloads.

## Instalação Windows
1. Feche o Hub anterior.
2. Descompacte o ZIP em pasta NOVA, sem sobrescrever seu executável anterior.
3. `01_INSTALAR_E_ABRIR_TESTE_WINDOWS.bat` continua na mesma base de teste usada no PR2–6/v1.0.6; realiza backup do `arquivos.db` antes de iniciar. Faça backup adicional da pasta inteira se houver documentos de teste importantes.
4. Alternativamente, `01B_INICIAR_COM_BASE_NOVA_WINDOWS.bat` usa `%LOCALAPPDATA%\DMF_Contabil_Hub_TESTE_CONFRONTO_v1_0_7`, sem cadastros de teste anteriores.
5. Acesse `http://127.0.0.1:8501/workspace`, abra a conciliação e importe apenas os documentos de teste da empresa selecionada.
6. `03_VALIDAR_CONFRONTO_WINDOWS.bat` executa os testes rápidos com bancos temporários, sem tocar nas empresas salvas.

## Rollback
Feche o Hub. Para voltar apenas o código, execute a pasta ZIP anterior v1.0.6: as tabelas v1.0.7 são aditivas e a versão antiga as ignora. **Não apague automaticamente as tabelas** se quiser preservar as revisões e os PDFs fiscais novos.
Para voltar a base ao estado de antes da primeira abertura v1.0.7, use o backup `backups_antes_v107/arquivos_AAAAmmdd_HHMMSS.db` **com o Hub fechado**, sabendo que isso DESCARTA revisões/cadastros posteriores; preserve também os originais no diretório de dados.

## Limitações e validação
- Leitura real do Acompanhamento de Entradas: 487 notas, total exato. Saídas não homologado sem PDF real.
- Testes de regressão focados e navegador isolado em desktop e mobile. Não há prova de que todo relatório Domínio de qualquer versão possa ser lido.
- A aprovação em lote altera apenas a situação na tela de REVISÃO, não gera baixa no Domínio e não prova quitação.
- A base local não autentica individualmente aprovadores; ambiente multiusuário ou produção requer autenticação, permissões e auditoria de identidade.
- O programa deve continuar exclusivamente em loopback; nunca exponha FastAPI na rede pública.
