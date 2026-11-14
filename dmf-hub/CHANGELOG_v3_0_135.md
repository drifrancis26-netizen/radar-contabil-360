# v3.0.135 — Revisão do fechamento (saldo explicado)

Tela nova, só de leitura: **Razão › Revisão do fechamento** (`/revisao`). Empresa + competência. Nada do que já
existia mudou de comportamento; nenhuma tabela nova; nada é lançado, baixado ou aprovado.

## O que a tela mostra
- **Contas a revisar** (bancos, clientes, fornecedores, adiantamentos; outras contas patrimoniais só quando têm saldo
  do lado contrário ou diferença): saldo do Balancete, saldo do Razão, diferença, o principal ponto de atenção e a
  situação da revisão (a mesma do Conciliador de Razão: "Revisada por", "Revisar de novo" quando a base mudou).
  O resumo é verificável: "X de Y contas com ponto de atenção revisadas", com o critério escrito ao lado.
- **Composição da conta** (clique na linha): saldo anterior (marcado como "sem composição detalhada"; não é
  distribuído), cada documento com lançado, baixado e em aberto, baixas sem documento, fontes usadas (arquivo, período,
  data da importação) e limitações. Baixa com o mesmo número do documento = vínculo pelo número; baixa sem número com
  o valor de um documento em aberto = **candidato** (mesmo valor não confirma a baixa).
- **Pontos de atenção**, cada um com evidência, lançamentos, próxima ação e, quando dá para saber as duas contas, a
  reclassificação "a conferir": baixa sem documento lançado, documento lançado em outra conta, documento só no fiscal,
  documento baixado mais de uma vez, baixa com possíveis encargos (até 5%), baixa acima do documento, valor lançado
  acima do relatório fiscal, histórico que cita outra conta, saldo anterior do lado contrário, baixa sem identificação.
  Valem para fornecedor com saldo devedor e para cliente com saldo credor, de qualquer empresa.
- **Conferência do Razão**: extrato × Balancete (do Fechamento), possíveis lançamentos repetidos (com banco: conferir
  no extrato; sem banco: possível duplicidade), contas transitórias que não fecham em zero e contas de pendência com
  saldo (com os lançamentos que formam o saldo).
- **O que mudou**: do Balancete do mês anterior para o do mês — conta que mudou de lado, variação relevante (critério
  na tela: pelo menos R$ 1.000 e 20% do saldo anterior), contas novas e zeradas. Só contas patrimoniais.

## Como usar
1. Importe o Razão (tela Razão) e o Balancete do mês; para "O que mudou", também o Balancete do mês anterior.
2. Razão › **Revisão do fechamento**. Escolha a competência.
3. Clique numa conta para ver a composição; "Abrir no Razão" leva ao Conciliador para anotar o lançamento ou marcar a
   conta como revisada (isso continua sendo feito lá).

## Regras preservadas
- O Balancete é a referência do saldo; o Razão explica. Saldo contrário no Razão é "possível", com pedido de
  confirmação no Balancete. Ponto de atenção é prioridade de revisão, não certeza de erro.
- Ausência nos arquivos importados não prova ausência do documento (o texto do ponto diz isso).
- Número de documento igual em pessoas diferentes não é vinculado: o relatório fiscal só vale para a conta quando a
  pessoa da nota tem o nome da conta; documento em outra conta exige valor compatível e saldo em aberto lá.
- Decimal em tudo; a soma da composição é sempre igual ao saldo do Razão (nada é ajustado para fechar).

## Arquivos
- `saldo_explicado.py`, `conferencia_razao.py`, `variacoes_balancete.py`: funções puras (sem banco nem rede).
- `revisao_dados.py`: lê o que já está importado e monta a visão; `revisao_v3135.py`: duas rotas GET.
- `revisao.html`, `assets/revisao.js`, `assets/revisao.css`. Em arquivos existentes: rota e página no fim de
  `server.py`, `/revisao` na ferramenta Razão (`ferramentas_v301.py`) e o botão no topo de `razao.html`.

## Testes
`integrated_tests/test_revisao_v3135.py`: 25 testes com dados fictícios (composição coerente, divergência
Balancete × Razão, saldo anterior sem composição, candidato por valor, valores iguais de pessoas diferentes sem
vínculo, parcial e agrupado sem dupla contagem, duplicidade, transitória, pendência, variações, visão da empresa em
banco de dados em memória, empresa diferente não enxerga o Razão da outra).

## Limitações
- As rotas e a tela foram conferidas com dados reais e num navegador com a API simulada; neste ambiente o FastAPI não
  está instalado, então a suíte que sobe o servidor não foi executada aqui. Rode `python -m pytest -q` no ambiente do
  Saldovera antes de publicar.
- O número do documento vem do histórico (NF, NFS-e, fatura, duplicata, título, CT-e). Histórico sem número só gera
  candidato por valor.
- Sem relatório fiscal importado, não há conferência "documento existe no fiscal".
- Dossiê em PDF/Excel da revisão e reabertura automática por arquivo substituído ficam para a próxima etapa (hoje a
  reabertura segue o critério do Conciliador: saldo em aberto ou quantidade de itens mudou).
