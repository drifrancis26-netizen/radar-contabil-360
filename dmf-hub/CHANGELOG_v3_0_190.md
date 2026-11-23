# Saldovera v3.0.190 — Saldovera Saúde: glosas, contas sem retorno, caixa projetado e relatório do diretor

Base: v3.0.189. Pedido do Francis (23/11/2026): construir os módulos que estavam "em construção" no Saldovera Saúde.

**Empacotada sem a bateria completa do projeto**, que não pôde rodar no ambiente da entrega (sem FastAPI), como a v3.0.189. Ver "Testes" e "Não verificado". Se algo falhar ao abrir, o vigia volta sozinho para a versão anterior.

Tudo fica dentro da esfera Saúde (menu próprio). Nada é lançado, baixado, cobrado nem pago.

## Glosas por motivo (`/saude/glosas`)
- Importa o **Demonstrativo de Análise de Conta** do Padrão TISS em XML. Só aceita o que fecha: guias somam o protocolo (descontada a glosa do protocolo inteiro), protocolos somam o geral, e a glosa distribuída por motivo soma a glosa geral. Arquivo que não fecha é recusado inteiro, com o motivo.
- Distribui a glosa: item a item pelo código do motivo; a parte da guia sem item, pelo motivo da guia (um só) ou "vários motivos na guia"; a do protocolo, pelo motivo do protocolo; sem código, "sem motivo informado".
- Mostra: glosado no mês e % do apresentado; motivos que mais pesam; por operadora com o motivo maior; procedimentos mais glosados; glosa nos últimos 6 meses; guias glosadas (para o faturamento decidir o recurso); análises importadas.
- **Não guarda nome do beneficiário, carteirinha nem senha.** Fica o número da guia, o procedimento e os valores. O XML original é guardado sem alteração em `<dados>/saude/<empresa>/` (contém dados do paciente; fica só na instalação).
- A descrição do motivo vem do próprio XML quando a operadora manda; sem descrição, aparece o código da tabela 38 da TUSS. A tabela de descrições não foi embutida.

## Contas sem retorno (`/saude/retorno`)
- **Analisado e não pago:** automático. Protocolos com análise de conta (valor liberado) que nenhum demonstrativo de pagamento cita.
- **Enviado sem resposta:** o hospital informa os lotes enviados (formulário ou várias linhas coladas de uma planilha, tudo ou nada). A resposta é procurada sozinha nos demonstrativos de pagamento e de análise, pelo lote ou protocolo.
- Faixas: até 30, 31 a 60, 61 a 90 e mais de 90 dias; por operadora.

## Caixa projetado (`/saude/caixa`)
- 12 semanas a partir de hoje: saldo final dos extratos importados (soma das contas) + entradas previstas dos convênios + outras entradas − saídas.
- Entradas previstas: demonstrativos de pagamento com data futura; analisados e não pagos (liberado, na data do protocolo + prazo); enviados sem resposta (valor − glosa histórica da operadora, na data de envio + prazo).
- Prazo: mediana medida no histórico da operadora (3 protocolos ou mais); sem histórico, 74 dias (referência: média de recebimento dos hospitais da Anahp no 1º tri/2026), editável.
- Saídas e outras entradas: médias semanais dos últimos 90 dias do extrato; créditos que são ou podem ser de convênio ficam fora de "outras entradas". Editáveis na tela, sem gravar.
- **Previsão já atrasada não entra na projeção** (pode não vir): aparece à parte. Sem extrato, a tela não inventa saldo.

## Relatório do diretor (`/saude/relatorio`)
- Um resumo do mês para imprimir ou salvar em PDF (A4): pontos de atenção em frases curtas, convênios, glosas por motivo e tendência, contas sem retorno por faixa e caixa das próximas 12 semanas.

## Início da Saúde
- Os quatro módulos deixam de aparecer como "em construção" e mostram seu número do mês.
- O menu das telas da Saúde tem Início, Convênios, Glosas, Sem retorno, Caixa e Relatório. A aba "Hospital" da contabilidade não entra nas telas da Saúde.

## Arquivos
- `saude_v3190.py` (puro), `saude_dados_v3190.py` (sqlite3), `saude_rotas_v3190.py` (`/api/v3190/company/{id}/…`).
- `saude_glosas.html`, `saude_retorno.html`, `saude_caixa.html`, `saude_relatorio.html`; `assets/saude_comum.js`, `assets/saude_glosas.js`, `assets/saude_retorno.js`, `assets/saude_caixa.js`, `assets/saude_relatorio.js`, `assets/saude.css`.
- `server.py` (roteador e páginas), `assets/nav.js` (menu da Saúde e ícones), `saude.html` e `assets/saude.js` (início).
- Tabelas novas: `saude_analises_v3190`, `saude_enviados_v3190`.

## Testes
- `test_saude_v3190.py` (19) passa, com os 43 da v3.0.189: 62 no total.
- `test_saude_rotas_v3190.py` (5): **não rodou** (sem FastAPI). As funções das rotas foram chamadas diretamente com um substituto mínimo do FastAPI.
- As quatro telas abertas em navegador com API simulada e o mês fictício, no computador e no celular: sem erro de script, sem rolagem lateral, menu só da Saúde. O relatório foi impresso em PDF (2 páginas A4).

## Não verificado
- Bateria completa do projeto; telas no servidor real com login.
- O leiaute da análise de conta contra o XSD oficial 04.03.00 ou um arquivo real de operadora (a estrutura veio do esquema público 3.00.01).

## Limites
- Só XML; PDF de operadora não é lido.
- Sem tabela de descrições dos motivos (tabela 38 da TUSS).
- "Enviado sem resposta" depende de o hospital informar os lotes enviados; o XML do lote de guias não é lido.
- O caixa projetado é estimativa simples (médias e prazos); não lê contas a pagar.
