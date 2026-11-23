# Saldovera v3.0.189 (em construção) — Saldovera Saúde › Convênios, primeiro passo

Base: v3.0.188. Pedido do Francis (23/11/2026): começar a aplicação de convênios para clínicas e hospitais e testar com dados fictícios.

**Ainda não é versão instalável.** Não há rota, tela nem tabela nova; o número da versão do aplicativo não mudou e nenhum pacote foi montado. Nada do que já funciona foi tocado.

## O que entrou
- `convenios_v3189.py` (função pura, sem FastAPI e sem banco):
  - `ler_demonstrativo()`: lê o Demonstrativo de Pagamento do Padrão TISS (ANS) em XML. Só aceita o que fecha ao centavo: soma dos protocolos = totais brutos; liberado − demais débitos + demais créditos = valor final a receber. Recusa XML com DOCTYPE, arquivo que não é demonstrativo de pagamento, valor ou data inválidos e demonstrativo repetido no arquivo.
  - `conferir()`: procura no extrato o crédito de cada demonstrativo (mesmo valor; de 1 dia antes a 5 dias depois da data de pagamento). Situações: recebido, não localizado, conferir (mais de um crédito igual) e sem valor. Um crédito do banco nunca serve a dois demonstrativos. São pontos para revisão; nada é baixado nem lançado.
  - `resumo()`: apresentado, processado, liberado, glosado, a receber, recebido e não localizado por operadora.
- `integrated_tests/tiss_sintetico.py`: gerador de demonstrativos inventados, com defeitos injetáveis, e um mês fictício de uma clínica com três operadoras.
- `ferramentas/demo_convenios.py`: mostra no terminal o que o módulo entrega com o mês fictício.

## Limites honestos
- A estrutura foi conferida no esquema público 3.00.01 do Padrão TISS. A versão vigente do componente de comunicação é a 04.03.00; o leitor procura os campos pelo nome, sem depender do espaço de nomes nem da profundidade, mas **falta validar com o XSD oficial 04.03.00 ou com um arquivo real de operadora**.
- Este demonstrativo vem por protocolo e lote. A glosa por item e por motivo está em outra mensagem (Demonstrativo de Análise de Conta), ainda não lida.
- Demonstrativo em PDF não é lido.
- Pagamento a menor aparece como "não localizado"; ainda não há sugestão de crédito com valor próximo.
- Retenções (IRRF, ISS) entram como demais débitos do demonstrativo; nenhuma conta contábil é sugerida ainda.

## Próximos passos
1. Validar com o XSD 04.03.00 (colocar o zip da ANS numa pasta de teste) ou com um XML real anonimizado.
2. Tabelas por empresa, rota de importação com CSRF e original preservado.
3. Tela: painel por operadora e lista de pontos para revisão.
4. Demonstrativo de Análise de Conta (glosa por motivo) e faturado × demonstrativo.

Teste: `integrated_tests/test_convenios_v3189.py` (24 testes, só dados sintéticos).
