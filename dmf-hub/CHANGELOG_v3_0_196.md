# Saldovera v3.0.196 — Visões da empresa

Base: v3.0.195. Pedido do Francis (24/11/2026): subir um Razão e um Balancete novos de uma empresa sem perder o que já
está no Saldovera, e ver as duas coisas — o consolidado e só o que está no sistema do cliente.

## O que é
Uma **visão** é outro conjunto de dados da mesma empresa, lado a lado com o que já existe. Mesmo CNPJ, mesmo regime,
mesmo plano de contas e as mesmas configurações da Controladoria e dos Demonstrativos; Razão, Balancete, conciliação,
lançamentos e documentos são de cada visão. Todas as telas funcionam na visão como funcionam na empresa.

Trocar de visão só muda o conjunto mostrado. **Nada é somado, copiado ou lançado entre as visões**, e criar uma visão
não mexe em nada do que já está na empresa.

## Como usar
- **Lista de empresas:** passe o mouse na empresa e use o botão de camadas (ao lado do Excluir) → dê um nome
  (ex.: "Só o sistema do cliente"). A visão nova abre vazia; importe o Razão e o Balancete dela.
- **Barra superior:** quando a empresa tem mais de uma visão, aparece o seletor **VISÃO** ao lado do nome. Por ele você
  troca de visão, cria outra e renomeia a atual (ex.: chamar a original de "Consolidado").
- **Lista de empresas:** cada cadastro mostra a etiqueta "visão: …". A faixa de abertura conta empresas, não visões.
- **Excluir uma visão** é excluir aquele cadastro (mesma confirmação de sempre, com backup antes). A principal não é tocada.

## Por dentro
- `visoes_v3196.py`: rotas `/api/v3196/company/{cid}/visoes` (listar, criar), `/api/v3196/company/{cid}/visao/nome`
  (renomear) e `/api/v3196/visoes` (mapa para a lista). Exigem sessão; as que gravam exigem o token CSRF.
- A visão é um cadastro irmão (`<empresa>_v2`, `_v3`…) ligado à principal pela tabela `empresa_visoes_v3196`. Herda o
  acesso dos usuários e o escritório da principal.
- `assets/visoes.js` (seletor e janelas próprias, sem diálogos do navegador), estilos em `shell.css` e `empresas.css`.
- Teste: `integrated_tests/test_visoes_v3196.py` (6 casos: empresa sem visão fica igual, CSRF e nome, visão nasce vazia
  com plano e configuração da DRE sem tocar na principal, nomes repetidos e renomear, excluir a visão não toca na principal,
  telas carregam o seletor).

## Limitações
- O plano de contas é copiado no momento da criação; um plano importado depois na principal não passa sozinho para a visão.
- A aba Hospital (controladoria hospitalar) é de cada cadastro: numa visão nova ela só aparece se o pacote for carregado nela.
- O Calendário e o Controle de documentos tratam cada visão como um cadastro (podem aparecer as duas).
