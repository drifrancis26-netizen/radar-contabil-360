# Saldovera v1.9.9 — respostas às dúvidas do pacote de melhorias

## 1. Como emitir o Balancete e o Comparativo na Domínio

As telas que você mandou já estão quase todas certas. O que **precisa** estar assim para o Saldovera ler com segurança:

### Balancete — aba Geral
| Opção | Como deixar | Por quê |
|---|---|---|
| Data inicial / final | o período inteiro (ex.: 01/01/2026 a 30/09/2026) | tem de ser **o mesmo período do Comparativo** |
| Grau máximo | **5** (ou o maior grau do plano) | abaixo disso as analíticas não saem e a DRE não fecha |
| Destacar contas sintéticas | marcado | ajuda o Saldovera a separar grupo de conta |
| Desconsiderar zeramento no período da emissão | **marcado** | sem isso as contas de resultado vêm zeradas e a DRE sai vazia |
| Desconsiderar transferência de lucro/prejuízo | marcado | evita contar o resultado duas vezes |
| Emitir resumo no final | marcado | o resumo é a prova de que o relatório fechou |
| Imprimir plano | Total | o Saldovera confere conta a conta |
| Emitir com o plano referencial | **desmarcado** | muda os códigos das contas e quebra a ligação com o plano |

### Balancete — aba Imprimir
| Opção | Como deixar | Por quê |
|---|---|---|
| Classificação | **marcado** | é por ela que o Saldovera monta a hierarquia |
| Valores negativos entre parênteses | **desmarcado** | o leitor espera `1.234,56D` / `1.234,56C`; parênteses fazem a linha ser recusada |
| Somente contas sintéticas | **desmarcado** | sem as analíticas não há DRE nem conferência por conta |
| Não imprimir código da conta | **desmarcado** | o código é a chave do plano |
| Não emitir coluna saldo anterior | **desmarcado** | sem saldo anterior não dá para provar `anterior + débito − crédito = atual` |
| Contas sem movimento | pode ficar desmarcado | só reduz o tamanho do arquivo |
| Endereço, Inscrição na Junta | tanto faz | não atrapalha |

### Comparativo de Movimento
| Opção | Como deixar |
|---|---|
| Período | **o mesmo do Balancete** (01/2026 a 09/2026) |
| Desconsiderar zeramento | marcado |
| Destacar contas sintéticas / Destacar linhas | marcado |
| Desconsiderar saldo anterior | marcado (o Comparativo é fonte de movimento, não de saldo) |
| Emitir coluna de saldo acumulado | marcado |
| Emitir resumo no final | marcado |
| Imprimir classificação | **marcado** |
| Emitir contas com saldo zero | desmarcado |
| Emitir valores negativos entre parênteses | **desmarcado** |

**Regra que não muda:** Balancete é fonte de saldo, Comparativo é fonte de movimento. Os dois precisam ser do mesmo
período e da mesma empresa (ou do mesmo consolidado). Se um for consolidado e o outro não, os números não vão bater —
e o Saldovera vai acusar.

## 2. Por que a SC AGRO deu erro e o que mudou

**"Não confere com o Balancete. DRE 233.986.474,65; grupos de resultado 219.016.396,22"**

A conta analítica **3.1.7.01.002 (REEMBOLSO)** está fora da hierarquia do plano: não existe o grupo `3.1.7` nem o
`3.1.7.01`. A Domínio imprime essa conta logo abaixo de `3.1.6`, então, pela classificação, o `3.1.6` parecia não ter
contas filhas e era contado como se fosse analítico — somando o mesmo valor duas vezes (a diferença de
R$ 14.970.078,43).

Corrigido: agora vale o que o plano aprovado diz (sintética é sintética), e a demonstração avisa qual conta está fora da
hierarquia. Conferido no arquivo real: **DRE 219.016.396,22 = grupos de resultado 219.016.396,22**.

**O que fazer na Domínio:** corrija a classificação da conta 2620 (REEMBOLSO) para um grupo que exista, ou crie os
grupos 3.1.7 e 3.1.7.01. Enquanto não corrigir, o Saldovera trabalha certo e mostra o aviso.

**Balancete com linhas recusadas:** nomes longos de conta invadiam a coluna de valores (saía `…LT0D,A00`). O leitor
agora refaz a linha na ordem em que a Domínio escreveu os caracteres. As **1.264 contas** do Balancete da SC AGRO são
lidas sem nenhuma rejeição.

**Razão da SC AGRO:** no Razão consolidado a linha do CNPJ traz `Emissão: 23/10/2026` junto, e a data entrava no lugar
do CNPJ. Além disso, as colunas `Cta.C.Part.` e `Filial` do consolidado não eram lidas. Corrigido e conferido com o PDF
que você mandou.

## 3. Outros relatórios que ajudariam na conciliação

A sua ideia do **relatório de líquidos de folha / rescisão / férias** é a mais útil: resolve o caso mais chato, que é o
salário pago um a um. Além dela, por ordem de utilidade e sem poluir a tela, eu só acrescentaria:

1. **Guias de tributos (DARF, DAS, GPS, FGTS, ICMS, ISS)** com vencimento e valor — explicam débitos redondos que hoje
   caem em "pendente" e exigem abrir o razão.
2. **Contratos de empréstimo e financiamento** com o plano de parcelas — explicam o débito fixo mensal e separam juros
   de amortização, que é erro comum de classificação.
3. **Fatura detalhada do cartão corporativo** — um débito único no banco que vira dezenas de despesas.

O resto (títulos pagos e recebidos, extratos de aplicação) você já manda no relatório financeiro e no extrato. Cheques,
borderôs e adiantamentos eu deixaria de fora: aparecem pouco e cada novo campo pesa na tela.

Nada disso está implementado ainda — é a lista para a próxima versão, se você aprovar.

## 4. Ler a pasta do escritório ou o Onvio

**Pasta da rede: é possível e é o caminho mais simples.** O Saldovera já roda no computador do escritório, então dá para
cadastrar uma pasta por empresa (ou uma raiz com uma subpasta por cliente), e o programa:
- lista o que existe lá, identifica cada arquivo pelo próprio conteúdo (já faz isso na importação),
- marca no Controle o que chegou e em qual competência,
- importa o que serve para a conciliação, sem a pessoa subir de novo.

O que precisa ser decidido antes: se o Saldovera pode **ler** essa pasta (só leitura, sem mover nem renomear nada) e
como os clientes estão organizados lá (uma pasta por CNPJ? por nome? por mês?). Com uma amostra da estrutura real eu
monto isso.

**Onvio: depende do que a Thomson Reuters libera.** Não dá para afirmar sem verificar com eles se o plano de vocês tem
API ou exportação programada. Se tiver, o caminho é o mesmo da pasta. Se não tiver, a alternativa é continuar baixando
para a pasta da rede e deixar o Saldovera ler de lá — o que resolve na prática o mesmo problema.

## 5. O que foi feito e o que ficou para depois

**Feito nesta versão:** equipes e pessoas (com supervisor), atribuição em lote, regime automático, alerta de documento
que veio no mês passado e não veio agora, marcação retroativa por arquivo que abrange vários meses, gráfico corrigido,
cores do Radar, contas viradas em destaque, logo do escritório nos demonstrativos, correções da SC AGRO (Balancete, DRE
e Razão) e vários Resumos por Acumulador no Fiscal × Contábil.

**Ficou para depois:** subir o documento direto pela tela do Controle (hoje a ligação é ao contrário: o que você importa
na empresa já aparece marcado no Controle), relatório de líquidos de folha na conciliação e leitura da pasta da rede.

**Limitação importante:** o confronto Fiscal × Contábil continua homologado só para a empresa 743 (Grãos da Terra) —
as regras de acumulador × conta são dela. A tela já aceita vários Resumos por Acumulador, mas para rodar na SC AGRO é
preciso montar e aprovar as regras dessa empresa. Me diga se quer que eu prepare isso.
