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

8. **Ajustes com os XML reais do SIEG (Rede Longevus, agosto/2026: 153 arquivos, 140 NFS-e, 13 cancelamentos, 0 erros)**:
   - NFS-e **sem tomador** no XML (comum em nota de MEI) não some mais: entra **a revisar** com "a nota é desta empresa
     (incluir)". Antes ficava fora sem aviso visível (no lote real, R$ 13.094,72).
   - Código **99.01.01** ("sem incidência de ISSQN e ICMS", usado em locação de equipamentos, comunicação, assessoria)
     vira rótulo com a descrição do próprio XML, mas não agrupa fornecedores nem sugere conta.
   - **MEI** (`opSimpNac` = 2): sem o aviso de retenção de 11%; em obra/manutenção, aviso da contribuição patronal de
     20% a cargo da empresa (LC 123/2006, art. 18-B).
   - Lista de fornecedores do mesmo tipo em **tabela alinhada** (fornecedor, CNPJ, notas, total), nada marcado por
     padrão, "marcar todos" no cabeçalho, linha clicável e contador no botão.

9. **"Validação da sessão rejeitada" ao salvar (corrigido)**: no modo local, cada script da tela (SPED, MV/XML, Contas
   novas) e cada aba pedia uma sessão nova ao abrir, trocava o cookie e invalidava o token dos outros. Agora o
   `/api/bootstrap` reaproveita a sessão válida do navegador. Se a sessão vencer de verdade (3 h parado), a tela de
   Provisões renova sozinha e repete o salvamento uma vez. A mensagem de erro ficou legível (fundo claro, texto
   escuro, ícone; clique para fechar). Teste: `integrated_tests/test_sessao_v363.py`.

## Como usar depois de atualizar

Provisões › XML › Importar XML: importe de novo o zip do mês. A mensagem informa quantas notas foram atualizadas.

## Segurança

Nada é lançado nem aprovado sozinho: CFOP de remessa só tira a nota da provisão com o motivo visível e reversível;
imobilizado, INSS e fatura são avisos; sugestões só preenchem o campo quando o usuário clica em "Usar"; o lote só grava
nos fornecedores marcados. Contas validadas como analíticas no plano da empresa. Decimal em todos os valores.

## Validação

- `integrated_tests/test_notas_natureza_v363.py` (43 testes) + provisões (XML, MV, contas novas, paisagem): 110 aprovados.
- Leitor rodado sobre os 153 XML reais do SIEG de agosto (fora do Git): totais da tela iguais aos da v3.0.62 em produção
  (124 NFS-e, 13 canceladas, R$ 1.279.866,13).
- Tela renderizada no Chrome headless com o JS real e as rotas reais (SQLite em memória, dados sintéticos): lista com
  natureza, busca, sugestão, lote, itens da NF-e, diálogo de conta por NCM e lista de regras, sem erro de JavaScript.
- Não homologado no Windows.
