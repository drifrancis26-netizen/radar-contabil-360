# v1.1 — Nova identidade e Radar 360 reconstruído

## Identidade visual (rebrand)
- **Arquétipo**: o Sábio que governa os números — o contador que traduz o balancete para o
  dono da empresa. Metáfora do ofício: caneta azul sobre o papel do razão e **marca-texto** no
  número que conta a história (usado uma vez por tela).
- **Paleta**: papel frio `#F2F3F5`, tinta `#121A2B` (barra lateral e texto), cobalto `#2F4BD8`
  (seleção, foco, série dos gráficos), marca-texto `#FFE066`, vermelhão `#E0532A` (só o lado
  negativo das variações; par cobalto × vermelhão validado para daltonismo). Botão principal
  em tinta.
- **Tipografia**: Source Serif 4 (títulos, frases de abertura e grandes números) + Inter
  (interface e tabelas, algarismos tabulares). Ambas empacotadas em `assets/fonts/` (OFL),
  funcionam sem internet.
- **Moldura única** (`assets/shell.css`): barra lateral de tinta com Início, Conciliação,
  Radar 360 e Fiscal × Contábil; a empresa escolhida numa tela vale para todas.
- **Início novo** (`/`): o estado da empresa numa frase, as três ferramentas com o status
  atual (último extrato, meses no Radar), a base de cadastro como lista de conferência e os
  documentos guardados. O workspace anterior continua em `/workspace` (Empresas, Plano,
  Fiscal × Contábil e etapas antigas), já com a nova identidade.
- Conciliação dentro da moldura nova, títulos e números serifados, botão principal em tinta.

## Radar 360 v2 (`/radar`, `radar_v2.py`, rota `GET /api/v12/company/{id}/radar`)
Antes: cartões estáticos e "Aguardando…"; o Comparativo era guardado só com as contas
analíticas (as linhas da DRE — receita bruta, deduções — eram descartadas).
Agora, um painel de apresentação em que tudo está ligado a um estado só (mês, visão, conta):
- **Frase de abertura** escrita a partir dos números ("Em agosto, a receita líquida foi de
  R$ 4,31 mi, 22% abaixo de julho"), com melhor e pior mês, peso das deduções e resultado.
- **Régua de meses** (mini-barras) e alternância **Mês × Acumulado no ano**; ← → trocam o mês.
- **Linha de indicadores** em régua de razão: receita bruta, receita líquida, deduções,
  resultado e caixa, com variação e mini-gráfico.
- **Mês a mês**: colunas por métrica (receita bruta/líquida, deduções, custos, despesas,
  resultado) com média; clicar numa barra leva o painel inteiro para o mês.
- **De onde veio a receita**: composição por conta, com as deduções.
- **Da receita ao resultado**: gráfico em cascata (receita bruta → deduções → receita líquida →
  custos → lucro bruto → despesas → financeiro → resultado). Mensal quando o Comparativo traz
  o grupo 4; senão, acumulado do Balancete, com o aviso.
- **O que mais mudou**: contas analíticas com maior variação contra o mês anterior.
- **DRE viva**: linhas da DRE × meses com intensidade por linha, total e tendência; modo
  "Todas as contas" com a hierarquia do Comparativo, abrindo e fechando níveis.
- **Patrimônio início × fim** (Balancete): ativo circulante/não circulante, passivo,
  patrimônio líquido e resultado do período, com leitura em texto (ex.: PL negativo) e a
  conferência ativo = passivo + PL + resultado.
- **Indicadores** com leitura simples e fórmula: liquidez corrente, seca, imediata e geral,
  endividamento, dívida de curto prazo, margens bruta e líquida — fim × início do período.
- **Gaveta da conta**: valor do mês, acumulado, variação, peso no grupo, gráfico mensal, contas
  abaixo, saldos do Balancete (com D/C) e pontos de revisão.
- **Conferência cruzada**: soma dos meses do Comparativo × movimento do Balancete por grupo
  ("Comparativo e Balancete conferem").
- **Pontos para revisar antes de apresentar**: variações fortes do mês + regras do Balancete.
- **Apresentar** (tela cheia, sem menus, tipografia maior) e **Exportar PDF** (impressão em A4
  paisagem). Importação do Comparativo e do Balancete na própria tela.

Regras preservadas: somente leitura; Decimal no servidor; nenhum mês é estimado; valores
ausentes ficam ausentes; a DRE soma só contas analíticas (sem contar níveis duas vezes) e não
mostra "lucro" quando o relatório não tem custos e despesas.

Resultado com os relatórios reais (jan–ago/2026): receitas do Comparativo = Balancete
(R$ 32.398.772,90); DRE acumulada fecha com o Balancete (resultado R$ 2.560.364,86 =
ativo − passivo − PL).

## Testes
`test_radar_v2.py` (5): classificação da DRE, fórmula, patrimônio/indicadores, Comparativo sem
grupo 4, rota completa. `test_v060.py` atualizado: `/` serve o início novo, `/workspace` o
workspace. Suíte: 146 passaram, 29 ignorados.
