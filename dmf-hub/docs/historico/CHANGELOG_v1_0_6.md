# Changelog v1.0.6 — Conciliação guiada por estado persistente

## Interface (nova)
- Wizard de seis etapas e navegação lateral contextual; uma responsabilidade por etapa.
- Identificação de tipo sem alterar silenciosamente o select do usuário.
- Diferencia prévia financeira/bancária de armazenamento efetivo.
- Confronto apenas após escolha explícita; não navega sozinho quando pré-visualiza/salva.
- Histórico por etapa obtido da API SQLite, com status e origem arquivada.
- Financeiro exige checkbox de vínculo bancário selecionado; preserva verificação do backend Gerente MAX.
- Folha e documentos separados. Entradas/saídas ficam na etapa financeira, evitando duplicação.

## Backend (novo)
- GET `/api/v9/company/{cid}/imports`: lista apenas fontes persistidas daquela empresa. Somente leitura.
- POST `/api/v9/company/{cid}/nf/inspect`: prévia offline XML fiscal com isolação CNPJ; pode sugerir documento financeiro da mesma empresa; **não persiste e não aprova**.
- Confronto `/api/v8/.../crosscheck`: sugestões N:1 sem reutilizar títulos, permanecem entre as pendências.

## Manutenção
- PRs GitHub #2–#6 preservados; sem React; sem IA, SIEG online ou pagamentos.
- Scripts Windows para backup e continuidade da base teste anterior ou nova base isolada.
