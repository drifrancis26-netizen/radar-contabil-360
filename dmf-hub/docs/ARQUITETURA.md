# Arquitetura e decisões da RC1

## Base preservada

`server.py` continua a hospedar a API local FastAPI, sessões e proteção CSRF. `engine.py`, `dominio_pdf.py` e `dominio_compare.py` permanecem como motores fiscais anteriores. `hub_api.py` mantém o armazenamento de originais; `hub_setup.py` mantém empresas, planos versionados e bancos. `hub_v08.py` preserva folha, análise mensal, política consolidada e interfaces anteriores.

## Evolução

- `bank_adapters.py`: adaptador Santander IBPJ, saldos separados, sinais, identidade e referências determinísticas com contador de ocorrências legítimas iguais.
- `radar_v1.py`: balancete nativo sem camada duplicada, equação com Decimal, compatibilidade de plano, natureza, redutoras herdadas, composição sintética, ausência de movimento e concentração explícita.
- `hub_v1.py`: endpoints v5, persistência de análises, biblioteca unificada, fila de revisão, aprovação com alocações únicas, download de backup.
- `reconciliation_v1.py`: enriquece candidatos anteriores com evidências textuais, parciais, N:1 e hipóteses de transferência. Nenhuma baixa automática.
- `backup_v1.py`: snapshot SQLite, manifesto SHA-256, validação de restauração offline e preservação da base anterior.
- `sieg_adapter.py`: fronteira desativada de integração futura; nenhuma requisição de produção.
- `assets/workspace.js`, `assets/workspace.css`, `assets/v1.js`, `assets/v1.css`: UI principal local, sem dependência de fontes/CDN. `workspace.html` é o shell. Rotas `/` e `/workspace` abrem essa UI.

## Integridade

Valores são Decimal no backend. Frontend formata números para exibição e gráficos; não exporta lançamentos oficiais. Nenhum código contábil é inventado para resolver divergência de plano. Identificadores internos não dependem de nome da empresa. Queries de fontes e análises usam company_id. Aprovações têm unicidade por empresa, tipo de fonte e referência; reutilização é rejeitada. Documentos não reconhecidos não geram movimentos.

A pasta de dados é independente da instalação. Migrações são aditivas. A interface limpa resultados e arquivos selecionados ao trocar empresa. Leituras assíncronas do Radar/Comparativo/Conciliação/Fiscal verificam a empresa antes de exibir o resultado.

## Decisões de produto

Foi mantido o workspace funcional em JS local para evitar introduzir build Node e dependências remotas na instalação do usuário. Não foi criado um projeto Figma separado, pois os componentes e a aparência foram implementados e validados diretamente no navegador. Dados fictícios ficam em banco separado, aberto por inicializador explícito.
