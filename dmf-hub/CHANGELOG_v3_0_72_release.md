# v3.0.72 — XML das provisões conferido com o SIEG + Balancete da Domínio interativo na Controladoria

(O rascunho da integração com a OpenAI, na branch melhoria/v372-openai-mapeamento, ganha outro número quando for aprovado.)

## Provisões › XML
- NFS-e de Salvador em "ConsultarNfseResposta/ListaNfse" (inclusive com várias notas no mesmo XML) agora é lida. Antes, 2 de
  148 notas de setembro ficavam de fora (R$ 37.114,93), entre elas a da DMF.
- CFOP 1.918/1.919 (devolução de CONSIGNAÇÃO) sai da provisão: a mercadoria veio em 5.917, sem cobrança. Antes entrava
  como devolução e reduzia o fornecedor (R$ 24.302,10 em setembro: 3 notas da HL MED e da Prime Medical). CFOP 5.929 (venda também em cupom) é compra.
- Histórico padrão e curto: "VALOR REF. NF 954 - FORNECEDOR" (NFS-e, CT-e e devolução no mesmo formato; retenção:
  "ISS RETIDO REF. NFS-e ..."). A descrição do serviço continua na tela para classificar.
- Filtro por mês e por tipo (mercadorias, serviços, fretes): números, lista, fornecedor e TXT seguem o filtro.
- "Conferência com o SIEG": por mês e tipo, notas lidas (valor bruto, como o SIEG soma), na provisão, fora (com o
  motivo: comodato, consignação, entrega futura, bonificação, valor zero…) e canceladas.
- "Contas por grupo de itens": medicamentos, material médico-hospitalar, gases, nutrição, higiene, rouparia,
  manutenção, escritório, combustíveis e imobilizado (bem durável acima de R$ 1.200 a unidade). A nota é dividida
  pelos itens: medicamento e material da mesma nota vão para contas diferentes. Cria regras por NCM (editáveis).
- Notas guardadas antes são reavaliadas pelo CFOP na hora (não precisa importar de novo). As 2 NFS-e que não eram
  lidas precisam do zip de novo (as que já estão não duplicam).

## Controladoria › Balancete
- Parte do balancete da Domínio (Radar 360 › Balancete): os saldos e o movimento são os da Domínio, sem nada somado
  por cima. O Saldovera explica o movimento de cada conta (provisões, conciliação, folha) e o resto aparece como
  "Outros lançamentos na Domínio".
- Por centro de custo: colunas/barras com o movimento por centro de custo (setor da nota, rateio do MV, folha); o que
  não tem centro de custo identificado fica em "(sem centro de custo)", sem rateio inventado.
- Grupos gerenciais: arrastar contas (ou uma conta sintética com as filhas) entre grupos, criar, renomear, excluir,
  "abrir contas" de uma sintética, voltar ao sugerido. Fica guardado para a empresa.
- Composição: saldo anterior + débitos − créditos = saldo atual, de onde vem o movimento, por centro de custo e a
  lista de lançamentos do Saldovera (CSV).
- Duplicidade corrigida: a mesma nota no relatório do MV e no XML contava duas vezes no Painel e na prévia do
  balancete; agora vale a do MV (que traz o rateio por setor). Devolução do XML entra negativa no Painel.
- A visão anterior continua como "Prévia do Saldovera" (o que o Saldovera já classificou, sem o balancete da Domínio).

## Testes
- integrated_tests/test_xml_conferencia_v3072.py, test_controladoria_balancete_v3072.py; test_notas_mv_v353 com o
  histórico novo. Suíte local: 480 ok (5 falhas e 70 erros de coleta são do ambiente). Bateria universal 84/84.
- XMLs reais de setembro (Rede Longevus) conferidos só localmente, não versionados.
