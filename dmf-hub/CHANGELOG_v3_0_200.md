# Saldovera v3.0.200 — ajustes da Folha de pagamento (Provisões)

Base: v3.0.199. Defeitos vistos no primeiro uso real e melhorias da tela.

## Correções
- **Abrir direto na aba Folha:** `/provisao#folha` caía no modo guardado (XML ou MV). Agora abre na Folha.
- **Importação travava o sistema:** a leitura dos PDF (Resumo de 30+ páginas) rodava na linha principal do servidor e
  deixava todas as telas sem resposta por cerca de um minuto. Passou para segundo plano.

## Melhorias
- **Andamento da importação:** o botão mostra "Lendo 2 de 4: arquivo…" e, no fim, um resumo único do que entrou e do que
  foi recusado (antes, um aviso por arquivo, que sumia).
- **Rubricas pendentes primeiro** na tabela.
- **Salvar alterações:** grava de uma vez todas as rubricas alteradas (mês com várias rubricas novas); a linha alterada
  fica marcada até salvar. O "Salvar" por linha continua.

## Testes
- `integrated_tests/test_folha_lanc_v3199.py` (11) e a bateria inteira. Tela conferida em navegador com dados fictícios.
