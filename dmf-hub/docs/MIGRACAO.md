# Migração da v0.8.2 para 1.0 RC1

1. Feche a versão anterior e o servidor Python (Ctrl+C).
2. Copie a pasta completa `%LOCALAPPDATA%\DMF_Contabil_Hub` para um local seguro. Inclua `arquivos.db` e subpastas de documentos, planos e evidências.
3. Extraia a nova versão em outra pasta. Não reutilize a `.venv` incluída em pacotes antigos.
4. Execute `iniciar_windows.bat` e selecione a empresa existente. O diretório de dados padrão permanece o mesmo.
5. Confira empresas, planos, contas bancárias e biblioteca. Importe novamente um documento de teste: o hash evita duplicação do mesmo arquivo.
6. Confira uma análise do Radar e uma conciliação antes de usar a versão na rotina.

As tabelas anteriores são preservadas. As novas tabelas `schema_migrations`, `analysis_v1`, `matches_v1` e `allocations_v1` são adicionadas com `CREATE TABLE IF NOT EXISTS`. Não há DROP de tabela nem conversão destrutiva de saldos.

Novas análises do Radar e resultados fiscais são persistidos em `analysis_v1`, ligados à empresa e à versão aprovada do plano. Ao aprovar outro plano, resultados da versão antiga continuam guardados no histórico documental; a visualização da última análise passa a procurar a versão atual.

O identificador da empresa vem do servidor. O navegador armazena somente a seleção da empresa como preferência. Dados exclusivamente mantidos no localStorage do frontend React legado não são migrados automaticamente: preserve o navegador antigo/exportação e reimporte as fontes na interface principal. Não limpar o armazenamento do navegador antes de verificar isso.

O ZIP recebido não incluía a base SQLite operacional do computador. Assim, a causa exata do cadastro bancário que originou o erro anterior não pôde ser demonstrada. Testes confirmaram a diferença de formatação e o bloqueio de contas/agências/titulares diferentes. Número de conta não deve ser substituído pelo código reduzido.

## Retorno à versão anterior

Feche a RC1. Preserve uma cópia da pasta de dados atual. Restaure a cópia integral feita antes da migração e abra a instalação antiga. Não copie apenas o arquivo SQLite sem seus originais.

## Backup da RC1

A visão geral oferece backup completo. A restauração é exclusivamente offline, pelo comando de `README_V1.md`. O procedimento verifica hashes e integridade do SQLite e preserva a base anterior. Nunca executar restauração enquanto outro processo usa a base.
