# Saldovera v3.0.202 — folha de pagamento também no leiaute do MV

Base: v3.0.201. Pedido do Francis: em Provisões › Folha de pagamento, gerar o mesmo arquivo também para o MV (SoulMV),
escolhendo na tela se o arquivo é para a Domínio ou para o MV.

## Novo
- **Arquivo para: Domínio / MV (SoulMV).** A escolha fica ao lado do botão de gerar e é lembrada no navegador. O conteúdo é
  o mesmo (lotes, contas, valores e históricos); muda só o leiaute. A Domínio continua sendo o padrão e o arquivo dela não mudou.
- **Leiaute do MV:** TXT de 216 posições da tela Contabilidade › Liberação de Movimentações › Geral, tipo "Geral". Cada lote
  vira um código de movimento, com um lado por registro, e todas as partidas levam o setor do lote (o MV recusa despesa sem setor).
  Histórico sem acento, até 60 posições. Nome do arquivo: `FOLHA_MM_AAAA_..._MV.txt`.
- **Setor do MV diferente:** campo opcional, por empresa, para quando o setor do MV tem código diferente do centro de custo
  contábil (ex.: `11=12`). Sem preencher, o setor é o próprio centro de custo contábil.

## Cuidados
- As contas da parametrização da folha precisam ser os códigos reduzidos que existem no MV.
- A importação no MV continua manual; o Saldovera só gera o arquivo, depois da prévia sem pendências.

## Testes
`integrated_tests/test_folha_mv_v3202.py` (4 testes) e a bateria inteira.
