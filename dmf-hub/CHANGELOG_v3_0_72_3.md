# v3.0.72.3 — Software e licenças separados do equipamento; conta de um item só nesta nota

- Provisões › XML: item de licença/software é reconhecido pela descrição (LICENÇA, WINDOWS, OFFICE, SOFTWARE, ANTIVÍRUS,
  COA, OEM, ASSINATURA); o NCM não ajuda (a etiqueta COA do Windows vem como 4821, "etiqueta de papel"). Equipamento que
  cita o Windows na descrição continua equipamento.
- Novos grupos em "Contas por grupo de itens": "Software e licenças" e "Licença OEM/COA". Licença OEM na mesma nota de um
  equipamento imobilizado segue a conta do equipamento (CPC 04, item 4: integra o custo); com conta própria no grupo
  "Licença OEM", vai para ela. Sem conta de software, a licença NÃO cai na regra da etiqueta (4821): fica com a conta do
  fornecedor e a tela avisa.
- "só nesta nota" em cada item: conta de um item apenas naquela nota, acima de todas as regras; vazio volta à regra.
- Ordem de decisão do item: só nesta nota > imobilizado > licença (OEM/software) > NCM > conta do fornecedor.
- Testes: integrated_tests/test_licenca_software_v3072_3.py (4).

## v3.0.72.4 — Um tipo de imobilizado, uma conta

- "Contas por grupo de itens" passa a ter uma conta para cada tipo de imobilizado: Computadores e periféricos (8471,
  8473, 8443, 8517, monitores), Equipamentos médico-hospitalares (9018–9022, 9027, 9402, cadeira de rodas, elevador de
  pacientes, esterilizador), Móveis e utensílios (94), Eletrodomésticos e eletroeletrônicos (ar, geladeira, TV…),
  Veículos e Máquinas (demais 84/85/87/90). Só vale para o item que já é possível imobilizado (acima de R$ 1.200 a
  unidade): a esponja 9018 de R$ 900 continua no estoque. Tipo sem conta usa a conta geral do Imobilizado.
- A licença OEM segue a conta do computador da mesma nota.

## v3.0.72.5 — Menos cliques e menos falso imobilizado

- Descartável, acessório e peça de reposição (esponja, reservatório, refil, kit, cabo, filtro, placa, bateria…) não são
  mais "possível imobilizado", mesmo acima de R$ 1.200 e com NCM de aparelho (CPC 27, itens 7 e 8): seguem a regra do
  NCM/grupo (estoque, consumo, manutenção). A tela marca "consumo ou peça".
- "só nesta nota" ganhou "Usar também nas próximas notas deste produto deste fornecedor": a conta fica lembrada por
  fornecedor + descrição do produto e vale acima dos grupos (abaixo só da escolha feita na própria nota).
- Ordem: só nesta nota > produto lembrado > imobilizado por tipo > licença > NCM > conta do fornecedor.
