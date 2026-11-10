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
