# v3.0.140 — Controladoria: filtro de centro de custo vale também no Balancete; vários centros e "todos exceto"

## Corrigido: Balancete mostrava o consolidado com centro de custo escolhido
- Com um centro de custo escolhido no topo, Painel, Resultado e Lançamentos filtravam, mas a aba **Balancete** continuava
  com os números consolidados da Domínio (o balancete não traz centro de custo e a rota ignorava o filtro).
- Agora a rota `GET .../controladoria/balancete-dominio` aceita `cc` (códigos separados por vírgula, `sem` = sem centro
  de custo) e `cc_modo` (`so` ou `exceto`). Parâmetros opcionais: sem eles, a resposta é a mesma de antes.
- Com filtro, só as **contas de resultado** (grupos 3 e 4) são recortadas, pelo arquivo de lançamentos com centro de custo
  (leiaute 11758). Ativo e passivo não se dividem por centro de custo e seguem o saldo do Balancete, por isso o selo
  "débitos = créditos" dá lugar a "Filtro: …". O saldo anterior das contas de resultado fica zero no recorte.
- Regra do resíduo: o que o Balancete tem e o arquivo de centros de custo não tem conta como "sem centro de custo".
  Assim **"todos exceto 70" = Balancete − centro 70**, e **"só 70"** = o que o arquivo tem no 70. A mesma regra vale no
  Painel e no Resultado.
- Avisos: filtro não aplicado (sem arquivo com centro de custo no período); meses do balancete que o arquivo não cobre;
  contas do arquivo que não estão no balancete.
- Com filtro, a opção "Por centro de custo" do Balancete abre as colunas por centro (antes só no modo Saldovera), e a
  natureza (CAPEX/OPEX) usa as regras por centro de custo.

## Filtro de centro de custo melhor
- O seletor do topo virou um painel: **Todos · Só os marcados · Todos exceto**, com busca, marcar todos, limpar e
  inverter. Ex.: "Todos exceto" + 70 OBRAS = tudo menos obras.
- O botão mostra o filtro em uso ("Todos exceto 70 · OBRAS", "Só 3 centros"); o CSV do balancete leva o filtro no nome.
- "Importar mais lançamentos" com centro de custo direto no painel.

## Limites
- A composição de uma conta (clique) mostra os lançamentos do Razão sem recorte por centro de custo.
- Na lista de Lançamentos com "todos exceto", o resíduo (o que só existe no Balancete) entra nos totais, mas não aparece
  como lançamento.

## Testes
- `integrated_tests/test_controladoria_cc_v3140.py` (4). Nesta máquina (sem rede para instalar FastAPI) rodaram 697
  testes com um substituto mínimo; os que dependem de outras bibliotecas não foram coletados. Rodar a suíte completa no
  Windows antes de instalar.
