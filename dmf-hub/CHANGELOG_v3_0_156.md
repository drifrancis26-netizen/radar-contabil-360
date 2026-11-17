# v3.0.156 — Provisões: a mesma NFS-e nos dois padrões entra uma vez só
- Provisões › XML: a mesma NFS-e importada no padrão Nacional e no municipal (ABRASF) entrava duas vezes quando o valor vinha escrito de forma diferente nos dois XML ("18400" e "18400.00"). A comparação passa a ser pelo valor numérico, pelo número da nota e pelo CNPJ só com dígitos. Caso real: DMF 8534, 8588 e 8607 e Alutec 483 na Rede Longevus.
- Nota que já foi para a Domínio em dobro: o Saldovera passa a mostrar a cópia como "fora da provisão"; o lançamento em dobro precisa ser excluído na Domínio.
- Teste: test_provisao_xml_v356.py::test_mesma_nfse_com_valor_escrito_diferente_entra_uma_vez_v3156.
