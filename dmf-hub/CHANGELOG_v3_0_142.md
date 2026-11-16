# v3.0.142 — Trocar o centro de custo de um lançamento na Controladoria

## Ajuste de centro de custo sem reimportar o Razão
- Balancete › clique numa conta: cada lançamento do Razão mostra a coluna **Centro de custo** com um seletor. Trocar ali
  muda na hora o filtro, o Painel, o Resultado e o Balancete por centro de custo. **Nada é lançado na Domínio**: a
  correção lá continua sendo feita à mão.
- **Centro de custo › Ajustes** lista o que foi trocado aqui: data, conta, histórico, valor, centro que está na Domínio e
  para qual trocar, quem trocou e quando, com CSV.
- Ao importar o Razão de novo, cada ajuste é conferido sozinho:
  - **falta fazer na Domínio**: a Domínio ainda tem o centro antigo; vale o ajuste;
  - **já corrigido na Domínio**: a Domínio já tem o novo centro;
  - **Domínio tem outro centro**: vale o que está na Domínio;
  - **o lançamento não está mais no Razão**.
  "Tirar da lista os que a Domínio já tem" limpa os resolvidos. Voltar ao centro original desfaz o ajuste.
- O lançamento é identificado por data, conta, lado, valor e começo do histórico, contando a ocorrência quando há
  repetidos. Só são aceitos centros do cadastro, ou "sem centro de custo".
- Rotas novas (aditivas): `GET/POST /api/v13/company/{id}/dre-cc/ajustes`, `POST .../dre-cc/ajustes/limpar` e
  `GET .../dre-cc/lancamentos`. A composição do balancete traz o centro em cada lançamento (`centro`, `chave`, `ajuste`).

## Composição com filtro de centro de custo
- Com filtro ligado, os lançamentos de outros centros aparecem apagados e fora do saldo. A conferência "Razão ×
  balancete" passa a comparar só o que está no filtro. Antes, um falso "o Razão não bate" aparecia com o filtro ligado.
- O quadro "Por centro de custo" e as colunas por centro mostram o nome ("70 · OBRAS"), não só o código.
- Sem o Razão importado na tela Razão, os lançamentos do Razão por centro de custo fazem esse papel nas contas de
  resultado.

## Testes
- `integrated_tests/test_cc_ajustes_v3142.py` (5). Nesta máquina rodaram 707 testes com um substituto mínimo do FastAPI,
  sem regressão. Rodar a suíte completa no Windows.
