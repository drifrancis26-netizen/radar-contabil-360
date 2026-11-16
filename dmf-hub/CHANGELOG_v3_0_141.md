# v3.0.141 — Centro de custo pelo Razão da Domínio (PDF) e cadastro "Centros de Custos"

## Razão com quebra por centro de custo vira a fonte do filtro de centro de custo
- Na Domínio: Razão do período **com quebra por centro de custo** (PDF) e o relatório **Centros de Custos** (PDF).
  Importe os dois no botão de centro de custo da Controladoria (pode escolher os dois juntos) ou em Demonstrativos.
  Não precisa mais gerar o TXT de lote 11758 (ele continua aceito).
- O cadastro dá o código de cada centro ("70 · OBRAS"). O nome no Razão é casado com o cadastro sem acento e sem
  diferença de maiúsculas. Se um centro do Razão não estiver no cadastro (ou tiver nome repetido), o Razão é recusado
  e nada é gravado.
- Entram só os lançamentos das contas de resultado (3 e 4); "Sem Centro de Custo" fica sem código. A leitura só é
  aceita se cada bloco fechar com o Saldo-Exercício impresso e o CNPJ for o da empresa.
- O cadastro confere com o total impresso ("Total de centros de custos listados") e grava os nomes da Domínio na lista
  de centros usada em Provisões e na Conciliação.
- O Razão cobre o período inteiro: nos dias dele, substitui o que veio de arquivos de lote (reimportar corrige).

## Corrigido: Razão com quebra por centro de custo na tela Razão
- Nesse relatório a mesma conta aparece uma vez em cada centro de custo. O leitor tratava cada bloco como uma conta e a
  gravação guardava só o último bloco (ex.: conta com lançamentos em 18 centros ficava com 1). Agora os blocos são
  juntados por conta (saldo anterior e totais somados, lançamentos em ordem de data), e a importação na tela Razão também
  manda os centros de custo para a Controladoria.
- Razão sem quebra por centro de custo: leitura igual à de antes.

## Testes
- `integrated_tests/test_razao_cc_v3141.py` (5, PDFs sintéticos). Conferido também com um Razão real de 140 páginas
  (fora do Git): 534 contas, débitos = créditos, 24 centros, resultado por centro igual à leitura independente do PDF.
- Nesta máquina (sem rede para instalar FastAPI) rodaram 702 testes com um substituto mínimo; rodar a suíte completa no
  Windows.
