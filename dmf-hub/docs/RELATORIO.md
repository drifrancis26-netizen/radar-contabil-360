# Relatório de execução — DMF 1.0 RC1

Data da finalização: 20/10/2026. A entrega evolui o projeto recebido; não é reimplementação do zero.

## Diagnóstico antes das alterações

- Base local FastAPI/SQLite com módulos `hub_api`, `hub_setup`, `hub_v08`, leitor Domínio e motor fiscal.
- Workspace HTML funcional coexistindo com frontend React legado; o inicializador já usava `/workspace`.
- Conta bancária comparada somente por dígitos exatos, sem conferir agência nem extrair genericamente a titularidade do layout Santander; mensagem não mostrava qual identificação divergia.
- PDF Santander real já retornava conta 130024260 e 240 movimentos na base recebida. O erro do cadastro local não pôde ser reproduzido sem o SQLite operacional, ausente do ZIP.
- Balancete PDF retornava somente 111 contas, rejeitando 150 linhas. A extração textual misturava a descrição duplicada de fonte maior com código/classificação da tabela.
- Análise de balancete não era recuperável no workspace, não havia tabela integral interativa e a mudança de empresa não limpava todos os resultados visuais.
- Sugestões de conciliação não tinham fluxo operacional de aprovação com reserva única das fontes.
- Comparativo mensal usava módulos antes de calcular a variação, ocultando mudanças de sinal.

## Alterações entregues

| Área | Evolução |
|---|---|
| Santander | Adaptador independente, titular/agência/conta, sinais Pix, saldos diários separados, prévia integral aprovada por hash |
| Balancete | Extração ajustada à fonte nativa da tabela, 252 contas, equação Decimal, conta fora do plano visível |
| Radar | Tabela integral, busca, filtros, detalhes por conta, exportação, natureza/redutoras, composição, ausência de movimento e concentração explícita |
| Gráficos | Movimento por conta em todas as competências, sinais mantidos, base zero e limite configurável na tela |
| Persistência | Histórico de análises associado a empresa/plano, resultados fiscais recuperáveis, biblioteca de originais e fila de revisão |
| Conciliação | Explicação de candidatos, agrupamentos N:1, parciais em revisão, evidência/justificativa obrigatórias, bloqueio de reaproveitamento |
| Backup | Snapshot SQLite, manifesto SHA-256 e restauração offline com cópia anterior preservada |
| Visual | Sidebar, três ferramentas independentes, interface local modular, alinhamento monetário, estados e filtros; correção de excesso horizontal em celular |
| Operação | Inicializadores, diagnóstico, documentação, base fictícia separada e capturas |

## Fontes reais examinadas, não distribuídas no ZIP

- `Extrato Corrente Santander_Agosto(1).pdf`: 240 movimentos, 21 saldos diários, agosto de 2026; líquido R$ 42,06. Pix enviados negativos, recebidos positivos; aplicações/resgates preservados.
- `Contas.pdf`: 350 contas, sendo 244 analíticas; reduzido 9 confirmado.
- `Balancete_atualizado.pdf`: 252 contas, equação saldo anterior + débito − crédito validada em todas as linhas extraídas. 25 incompatibilidades com plano sinalizadas; indicadores suspensos nessas condições.
- `Comparativo de Movimento grãos.pdf`: oito competências de janeiro a agosto de 2026, com cobertura de contas de receitas.
- `Entradas.pdf`: tentativa de leitura pelo motor fiscal rejeitada por incompatibilidade de layout. Não foi tratada como conferência bem-sucedida.

## Validação

O relatório bruto `TESTES_AUTOMATIZADOS.txt` registra **76 testes aprovados, 16 ignorados e um aviso de depreciação da dependência de testes**. Os ignorados dependem de amostras antigas indisponíveis; não contam como aprovação. O conjunto inclui o teste novo de persistência fiscal com fontes sintéticas e motor real de comparação.

Navegador Chromium: navegação nos módulos, busca de conta, expansão de detalhe, persistência após recarga e largura de tela móvel. Fluxo completo de interface com documentos reais em banco temporário: cadastro, plano, banco, prévia de 240 movimentos, confirmação, Radar com 252 contas, oito meses de movimento, recarga e troca para empresa vazia. Veja os logs separados. Capturas distribuídas usam apenas a empresa fictícia.

A aprovação contábil e a execução nativa no Windows continuam pertencendo à rodada operacional de homologação. Limitações detalhadas em `LIMITACOES.md`.
