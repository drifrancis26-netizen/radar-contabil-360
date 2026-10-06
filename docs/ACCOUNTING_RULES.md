# Regras Contábeis do Radar Contábil 360

## 1. Fontes

### Balancete
Fonte principal para:
- saldo anterior;
- débitos;
- créditos;
- saldo final;
- natureza;
- conta virada;
- estrutura patrimonial;
- liquidez e indicadores derivados de saldo.

### Comparativo de Movimento
Fonte para:
- histórico mensal;
- tendência;
- picos e quedas;
- linha do tempo da conta;
- conciliação com a variação do saldo.

## 2. Conta virada

Só sinalizar como `CONTA VIRADA` quando houver:
- saldo no Balancete;
- natureza esperada definida/inferida;
- saldo em sinal incompatível;
- conta não classificada como redutora/exceção.

No Comparativo usar, no máximo, linguagem como:
- "movimento com sinal invertido";
- "comportamento atípico";
- "revisar histórico".

Nunca chamar movimento de "conta virada".

## 3. Naturezas padrão

Como regra inicial:
- Ativo: devedora;
- Passivo: credora;
- Patrimônio Líquido: credora;
- Receitas: credora;
- Custos/Despesas: devedora.

A convenção de sinal do ERP pode variar. O motor deve permitir inferência/normalização sem alterar o valor original.

## 4. Contas redutoras

Tratar explicitamente:
- depreciação acumulada;
- amortização acumulada;
- perdas estimadas;
- provisões redutoras;
- deduções da receita;
- capital a integralizar;
- ajustes de avaliação, quando cabível.

## 5. Conciliação

Objetivo:
`saldo anterior + movimento do período = saldo final`

A implementação deve considerar a convenção de sinal do relatório e registrar:
- variação do saldo;
- movimento do Comparativo;
- diferença;
- status.

## 6. Resultado

Preferência:
1. capturar linha explícita `RESULTADO DO MES` / `RESULTADO DO EXERCÍCIO`;
2. reconstituir resultado por sinais;
3. reconciliar ambos;
4. alertar divergência.

Não usar regra cega baseada em módulo dos valores.

## 7. Linguagem

Alertas automáticos devem usar:
- "possível";
- "indício";
- "revisar";
- "divergência identificada".

Evitar afirmar erro, fraude ou descumprimento sem evidência documental.
