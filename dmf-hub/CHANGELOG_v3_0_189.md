# Saldovera v3.0.189 — Saldovera Saúde › Convênios (primeira versão)

Base: v3.0.188. Pedido do Francis (23/11/2026): começar a aplicação de convênios para clínicas e hospitais e testar com dados fictícios.

**Empacotada a pedido do Francis em 23/11/2026 sem a bateria completa do projeto**, que não pôde rodar no ambiente da entrega (sem FastAPI). O que foi e o que não foi verificado está em "Testes" e "Não verificado". Se algo falhar ao abrir, o vigia volta sozinho para a versão anterior.

## Esfera separada
O Saldovera Saúde é uma área à parte.
- **Porta de entrada: interruptor por empresa.** Em `/saude` (sem empresa) aparece a lista de empresas, cada uma com a caixa "usa o Saldovera Saúde". Empresa marcada passa a abrir direto na Saúde quando clicada na lista de empresas; as demais abrem na contabilidade, como sempre. Se a consulta do interruptor falhar ou não responder em 1,5 s, a empresa abre na contabilidade.
- `/saude?c=<empresa>` é o início da esfera, com os módulos (Convênios disponível; os demais marcados "em construção"), o mesmo interruptor e um botão para abrir a contabilidade da empresa.
- Nas telas da Saúde o menu mostra só a Saúde. As telas da contabilidade não ganharam aba, botão nem atalho da Saúde; a única mudança nelas é o destino do clique na lista de empresas.
- Primeira vez: abrir `/saude` pelo endereço e marcar a empresa.

## O que a tela faz
Tela `/convenios?c=<empresa>`:
- importa o Demonstrativo de Pagamento do Padrão TISS (ANS) em XML, um ou vários de uma vez;
- recusa o arquivo que não fecha ao centavo e diz onde não fechou;
- procura no extrato do banco já importado o crédito de cada demonstrativo (mesmo valor, de 1 dia antes a 5 dias depois da data de pagamento);
- reconhece um crédito só que paga todos os demonstrativos da mesma operadora com a mesma data (pagamento agrupado) e confirma todos de uma vez;
- quando não há crédito de valor igual, aponta o crédito mais próximo dentro de 10% (pagamento a menor ou a maior) e mostra a diferença;
- mostra o número principal, **"A receber que não entrou no banco"** (não localizado + o que falta nos pagamentos a menor e nos marcados para cobrar), os totais do mês, o quadro por operadora, os pontos para revisão e as retenções informadas pelas operadoras;
- registra a confirmação da pessoa: confirmar recebido (apontando o crédito), cobrar a diferença, aceitar como recebido, marcar para cobrar, "recebi por outro meio" e desfazer.

Nada é lançado nem baixado. "Recebido" sem confirmação é indício.

## Situações
| Situação | Quando |
|---|---|
| Recebido | um único crédito de mesmo valor na janela, ou um único crédito igual à soma dos demonstrativos da operadora naquela data (indício); ou confirmação da pessoa |
| Conferir | mais de um crédito de mesmo valor na janela; a pessoa escolhe |
| Valor diferente | sem crédito igual, há um crédito livre na janela com valor até 10% distante; mostra quanto falta ou sobra |
| Não localizado no banco | o extrato cobre a data e não há crédito desse valor nem próximo dele |
| Sem extrato do período | não há extrato importado cobrindo a data do pagamento; nunca vira "não localizado" |
| Para cobrar | marcado pela pessoa |
| Sem valor a receber | líquido zero ou negativo |

## Arquivos
- `convenios_v3189.py` (função pura): leitor com prova de fechamento, conferência e resumo.
- `convenios_dados_v3189.py` (só sqlite3): tabelas `conv_demonstrativos_v3189` e `conv_decisoes_v3189`, importação sem duplicar, painel e decisão. Mesmo número com valores diferentes é recusado; nada é sobrescrito em silêncio. Um crédito confirmado não serve a outro demonstrativo.
- `convenios_rotas_v3189.py`: `GET /api/v3189/company/{id}/convenios`, `POST …/importar`, `POST …/decisao`, `DELETE …/{registro}/{numero}`. As três que gravam exigem o token da tela. O XML original fica em `<dados>/convenios/<empresa>/<sha256>.xml`, sem alteração.
- `convenios.html`, `assets/convenios.js`, `assets/convenios.css`; `saude.html`, `assets/saude.js` (entrada da esfera).
- `assets/empresas.js`: o clique na empresa consulta o interruptor (com queda segura para a contabilidade).
- `server.py`: inclusão do roteador e das páginas `/convenios` e `/saude`. `assets/nav.js`: menu próprio da Saúde (`SAUDE`), usado só nas telas dela.
- `integrated_tests/tiss_sintetico.py` (dados inventados), `ferramentas/demo_convenios.py` (demonstração no terminal).

## Testes
- `test_convenios_v3189.py` (28) e `test_convenios_dados_v3189.py` (15): passam.
- `test_convenios_rotas_v3189.py` (6): escritos no padrão do projeto, **não rodaram** no ambiente desta entrega, que não tem FastAPI.
- Conferido de outro jeito: as funções das rotas chamadas diretamente com um substituto mínimo do FastAPI (importar, repetido, não fecha → 422, conflito → 409, decisão, exclusão); a tela aberta em navegador com a API simulada, nos modos claro e escuro, em 1440 px e 390 px (no celular cada linha vira um cartão), sem erro de script e sem rolagem lateral; os botões mandam o token e os dados esperados.

## Não verificado
- A bateria completa do projeto (em especial varredura de rotas, segregação por empresa, ferramentas por usuário e padrão visual) com as rotas e a página novas.
- A tela com o servidor real e com login.
- O leiaute contra o XSD oficial 04.03.00 da ANS ou contra um arquivo real de operadora. A estrutura veio do esquema público 3.00.01; o leitor procura os campos pelo nome, sem depender do espaço de nomes nem da profundidade.

## Limites
- Só o Demonstrativo de Pagamento em XML. PDF não é lido. A glosa por item e por motivo está em outra mensagem (Demonstrativo de Análise de Conta), ainda não lida.
- O pagamento agrupado só é reconhecido quando o crédito é a soma de todos os demonstrativos da operadora naquela data; soma de parte deles, ou de datas diferentes, não.
- A tolerância de 10% do "valor diferente" é fixa; ainda não é configurável por empresa.
- A primeira marcação de uma empresa é feita em `/saude`, aberto pelo endereço: não há link para lá nas telas de contabilidade (decisão do Francis: não misturar).
- O interruptor é por empresa e vale para todos os usuários; não há permissão separada por pessoa para a esfera Saúde.
- Nenhuma conta contábil é sugerida; não há lançamento de receita nem de recebimento.

## Próximos passos
1. Rodar a bateria completa num ambiente com FastAPI e corrigir o que aparecer.
2. Validar com o XSD 04.03.00 ou com um XML real anonimizado.
3. Glosas por motivo (Demonstrativo de Análise de Conta).
4. Página de convênios no Book do diretor.
