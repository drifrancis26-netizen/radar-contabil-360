# Saldovera v3.0.162 — automação do mês

Base: v3.0.161 (ramo `melhoria/v3161-mv-entradas`). Ramo: `melhoria/v3162-automacao`.

## Filtro do que vale a pena
| Ideia | Decisão | Por quê |
|---|---|---|
| XML de notas pela pasta de entrada | **Feito** | Tira o passo manual de importar zip por empresa; a empresa sai do tomador |
| Roteiro de fechamento conferindo mais coisas sozinho | **Feito** | O checklist já existia; faltavam provisões, contas novas, conta fora do plano e contas de passagem |
| Regras que aprendem e aprovação só do que é novo | Já existia | Memória das aprovações (v1.9), filtro "Confiança alta" e "Aprovar todos com conta" na Conciliação |
| Checklist de documentos e cobrança do cliente | Já existia | Controle de documentos da carteira (v1.9.8) marca "recebido" sozinho e registra cobranças |
| Extratos bancários pela pasta de entrada | Adiado | O extrato pede a conta bancária e a conferência de saldo na tela; o lote da Conciliação já recebe vários de uma vez |
| Busca automática no SIEG / Portal NFS-e, integração direta com a Domínio | Não agora | Depende de contrato, credencial e custo de terceiros |
| Perguntas do gestor no Portal, relatório por tipo de cliente, painel de produtividade | Não agora | Pouca automação real para o esforço |

## O que mudou
- **Pasta de entrada aceita XML de notas** (NF-e, NFS-e, CT-e), avulsos ou em `.zip`. A empresa é a tomadora, pelo CNPJ completo ou pela raiz de 8 dígitos quando só uma empresa tem essa raiz. Um zip com notas de várias empresas é dividido. A nota cujo tomador não está cadastrado fica de fora, com aviso. Mesmo caminho e mesmas conferências da tela (`provisao_xml_v356.gravar_pacote`, separado da rota). Reimportar não duplica.
- **Roteiro de fechamento** (painel da empresa e carteira), com quatro itens conferidos sozinhos:
  - *Notas do mês (XML) classificadas e exportadas*: quantas notas, quantas a classificar, prontas sem exportar e exportadas. Empresa que não usa XML fica "não se aplica".
  - *Contas novas enviadas à Domínio antes dos lançamentos*: lista as criadas no Saldovera e ainda não exportadas.
  - *Balancete sem conta fora do plano do Saldovera*: aponta conta criada direto na Domínio (ex.: banco novo).
  - *Contas transitórias e de pendências zeradas*: conta de passagem (transitória, pendências, a classificar, a identificar) com saldo no fim do mês. Fica "divergente" e só é dada como feita com observação.
- Painel: o link "Abrir" de "Apuração dos impostos" ia para `/undefined`; agora abre a Apuração. Os itens novos abrem a tela certa.

## Testes
`integrated_tests/test_automacao_v3162.py`:
- zip com duas empresas e uma desconhecida, sem duplicar ao reimportar;
- a pasta move para importados ou recusados;
- o roteiro com conta fora do plano, transitória com saldo, conta nova pendente e provisões;
- "não se aplica" para empresa sem XML.

Fluxo real: os 3 zips de XML de outubro de um cliente soltos na pasta de entrada entraram sozinhos (330 notas) e o roteiro mostrou o andamento.
