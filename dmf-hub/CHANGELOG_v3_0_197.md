# Saldovera v3.0.197 — Visões: cadastros da principal

Base: v3.0.196. Encontrado ao subir o Razão por centro de custo numa visão nova: os centros não foram para a
Controladoria porque o cadastro de centros de custo ficava só na visão principal.

- **A visão nova já nasce com os cadastros da principal:** plano de contas, **centros de custo**, **contas bancárias** e
  as configurações da Controladoria e dos Demonstrativos. Movimentos e documentos continuam de cada visão.
- **"Trazer cadastros da principal"** no seletor VISÃO (só nas visões que não são a principal): acrescenta o que a
  principal tem e a visão ainda não tem (ex.: um plano ou um cadastro de centros importado depois). Não apaga nem troca
  nada da visão; repetir não duplica.
- **Pasta de entrada:** relatório salvo na pasta é importado na **visão principal** da empresa (antes, com duas visões do
  mesmo CNPJ, o arquivo era recusado). Para a visão, importe pela tela, com a visão escolhida na barra superior.
- Rota nova `POST /api/v3196/company/{cid}/visao/cadastros` (exige CSRF). Testes: 2 casos novos em
  `integrated_tests/test_visoes_v3196.py`.
