# Saldovera v3.0.63 — Provisões por XML: natureza da operação (CFOP, NCM e serviço)

09/11/2026 · sobre a v3.0.62 · branch `melhoria/v3019-integracao`

## Por que CFOP para mercadoria e código do serviço para serviço

- O CFOP do XML da NF-e é o do **fornecedor** (5.xxx/6.xxx). Ele diz que operação o fornecedor fez e, portanto,
  **se há algo a pagar**: venda (5.102, 5.405…) gera provisão; bonificação (5.910), amostra, comodato, conserto,
  demonstração, remessa e transferência não geram.
- Ele **não** diz se, para a empresa, o item é estoque, material de consumo ou imobilizado: isso depende do uso na
  empresa (o CFOP de entrada 1.102/1.556/1.551 é escolhido por quem recebe). Quem identifica o item é o **NCM**.
- NFS-e não tem CFOP. O equivalente é o **código do serviço** (item da LC 116/2003, `cTribNac` / `ItemListaServico`),
  que agrupa fornecedores do mesmo serviço e indica serviços que costumam ter retenção de INSS.

## O que mudou

1. **NF-e lida item a item**: CFOP, NCM, produto, quantidade, valor unitário e valor do item (produto − desconto +
   frete + seguro + outras + IPI + ST + FCP-ST + IPI devolvido). Natureza da operação (`natOp`) guardada.
2. **CFOP decide o que entra na provisão**:
   - só remessa/bonificação/comodato/conserto/transferência → **fora da provisão por padrão**, com o motivo; "incluir
     mesmo assim" se houver cobrança;
   - nota com itens de compra **e** de remessa/bonificação → **a revisar** (o valor a pagar pode não ser o total);
   - 5.949 (outras saídas) → **a revisar**: o usuário escolhe se entra;
   - CFOP de devolução em nota não marcada como devolução, CFOP desconhecido e fatura (`cobr/fat/vLiq`) diferente do
     total → aviso.
3. **Possível imobilizado**: item de capítulo de bens duráveis (84, 85, 87, 88, 89, 90, 94) com valor unitário acima de
   R$ 1.200 (RIR/2018, art. 313) gera aviso e vem marcado na lista de itens. Só aviso: nada é reclassificado sozinho.
4. **Contas por NCM** (novo item na lista à esquerda): a conta escolhida para um NCM (8 dígitos), uma posição (4) ou um
   capítulo (2) vale para os itens desse NCM em **todas** as NF-e, de qualquer fornecedor, com destino opcional
   (estoque, consumo, imobilizado, despesa). A nota com itens de contas diferentes sai com um débito por conta.
   Ordem: "débito só desta nota" > conta do NCM > conta do fornecedor (para os itens sem regra). Se os itens não
   fecham com o total da nota (> 1%), a classificação por NCM não é usada naquela nota.
5. **NFS-e com código do serviço**: item da LC 116 e grupo (ex.: 07.02 · Engenharia, construção civil e limpeza) na
   nota e na lista de fornecedores. Serviço de cessão de mão de obra/empreitada (07.02, 07.04, 07.05, 07.10, 11.02,
   17.05) sem INSS retido no XML → aviso para conferir com o contrato.
6. **Agilidade na classificação**:
   - **sugestão de débito**: a conta usada por outro fornecedor do mesmo serviço (ou NCM), com o motivo e botão "Usar";
   - **sugestão da conta do fornecedor**: conta do plano com o nome do fornecedor ou, se não houver, a conta de
     fornecedores usada em 3 ou mais fornecedores;
   - **classificação em lote**: ao abrir um fornecedor, os do mesmo serviço/NCM ainda sem classificação aparecem
     marcados; "Salvar aqui e aplicar aos marcados" grava as mesmas contas em todos (campo vazio mantém o que cada um
     já tem);
   - **busca** de fornecedor por nome, CNPJ ou serviço e filtro "só a classificar".
7. **Importar o zip do SIEG de novo atualiza** as notas guardadas por versões anteriores (com CFOP, NCM e serviço);
   continua sem duplicar. Classificações, ajustes e o controle do que já foi para a Domínio são mantidos.

## Como usar depois de atualizar

Provisões › XML › Importar XML: importe de novo o zip do mês. A mensagem informa quantas notas foram atualizadas.

## Segurança

Nada é lançado nem aprovado sozinho: CFOP de remessa só tira a nota da provisão com o motivo visível e reversível;
imobilizado, INSS e fatura são avisos; sugestões só preenchem o campo quando o usuário clica em "Usar"; o lote só grava
nos fornecedores marcados. Contas validadas como analíticas no plano da empresa. Decimal em todos os valores.

## Validação

- `integrated_tests/test_notas_natureza_v363.py` (40 testes) + provisões (XML, MV, contas novas, paisagem): 107 aprovados.
- Tela renderizada no Chrome headless com o JS real e as rotas reais (SQLite em memória, dados sintéticos): lista com
  natureza, busca, sugestão, lote, itens da NF-e, diálogo de conta por NCM e lista de regras, sem erro de JavaScript.
- Não homologado com XML reais do SIEG nem no Windows.
