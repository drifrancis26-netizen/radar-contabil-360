# Saldovera v3.0.145 — Comparativo e evolução das contas

Base: v3.0.144 do Claude, commit 99985ae1ac0b5bd63e23120f6cec65531a06b6c5, branch melhoria/v3140-controladoria-centro-custo.
Trabalho atual: melhoria/v3145-evolucao-contas-comparativo. Interface e dados continuam no aplicativo existente.

## Comparativo de Movimento
- Mantém a correção v3.0.144: a expressão "Saldo acumulado" não é obrigatória.
- Corrige perda de dígitos no primeiro mês: início do valor localizado pela borda direita e pelos caracteres da linha, sem janela fixa que trunque o número.
- Valida toda a linha numérica, incluindo caracteres depois da última borda esperada. Um valor deslocado não pode ser aceito com a natureza ou os dígitos finais cortados.
- Mantém Decimal, CNPJ, escopo, sequência mensal, natureza, posição por coluna e rejeição de duplicidade.
- Corrige a mensagem do limite de páginas para refletir MAX_PDF_PAGES.
- Regressão reproduzida ANTES da correção em PDFs sintéticos: 127.494.782,10C era lido como 7.494.782,10C; deslocamento na última coluna também era aceito. Testes de 8, 9, 10 e 12 meses.
- O anexo Comparativo de Movimentograoss1.pdf não pôde ser executado nesta conversa porque o ambiente local está indisponível. Não declarar homologação desse arquivo específico.

## Controladoria → Evolução das contas
- Nova aba na Controladoria que usa Balancete e Razão da Domínio; atalho no Painel.
- Gráfico de evolução por conta com valores exatos e foco por clique/teclado.
- Maiores variações em reais e mapa mensal com percentuais; busca por código/nome e grupos.
- Alternância entre movimento mensal e saldo final. Saldos de meses diferentes não são somados.
- Composição no Razão pelo diálogo existente e CSV completo com lacunas preservadas.
- Reutiliza a empresa, o período, as fontes escolhidas e o filtro de CC já preparados pela Controladoria. Não soma Razão e Balancete.
- Somente contas analíticas, centavos inteiros seguros, sem novos endpoints, tabelas ou alterações na escrituração.
- Ausência de dado permanece ausência. Comparação usa o mês calendário anterior; não pula lacunas.
- Base anterior zero e troca de sinal recebem indicação própria, sem percentual infinito.
- Com filtro de CC, resultado sem cobertura mensal não vira zero; saldos patrimoniais permanecem consolidados e isso aparece na tela.
- Fontes por mês, tokens Petróleo & Âmbar, Inter/Source Serif, temas claro/escuro e layout responsivo.
- Não interpreta direção da variação como prova de erro ou melhora.

## Verificações
- integrated_tests/test_comparativo_limites_v3145.py: regressões sintéticas de leitura e rejeição de CNPJ/coluna.
- integrated_tests/js/test_evolucao_v3145.cjs: 18 cenários de cálculo e apresentação; executado também pelo pytest.
- integrated_tests/test_controladoria_evolucao_ui_v3145.py: desktop/celular e claro/escuro, filtros, CC70/exceto70, composição, teclado, CSV e largura.
- Pipelines do repositório registram os resultados efetivos; consulte o PR desta branch. Testes com documentos externos ausentes podem ser ignorados com justificativa.
- Ajustado o teste histórico do Razão para incluir por_centro=False, campo introduzido pela v3.0.141. O parser do Razão não foi alterado para satisfazer o teste.

## Aplicar a atualização local
O pacote de atualização é para uma instalação na base v3.0.144. Não apague nem substitua a pasta de dados do Saldovera.

1. Feche o processo do Saldovera e guarde cópia dos cinco arquivos de código que serão substituídos.
2. Na pasta que contém server.py, copie os arquivos do pacote mantendo assets/:
   dominio_pdf.py; controladoria.html; assets/controladoria_dominio.js;
   assets/controladoria_evolucao.js; assets/controladoria_evolucao.css.
3. Reinicie pelo inicializador habitual da instalação e pressione Ctrl+F5 no navegador.
4. Na mesma empresa da Grãos da Terra, tente importar o Comparativo em Radar 360/Comparativo. Confira a prévia, os meses, os valores do primeiro/último mês e a identidade antes de confirmar.
5. Na empresa Rede Longevus, abra Controladoria → Evolução das contas. Use as fontes já importadas. O novo painel não preenche meses sem fonte.
6. Se o Comparativo já foi lido com uma versão antiga, confronte os valores existentes com o PDF e reimporte pela interface; esta atualização não edita análises anteriormente salvas.

Se a instalação for mais antiga ou tiver código personalizado, use a fonte completa desta branch com preservação da configuração e da pasta de dados, ou faça a integração dos cinco arquivos. Não executar inicializador de base limpa.

Retorno: pare o aplicativo e restaure as cópias dos arquivos substituídos; os dados não recebem migração nesta atualização.
A branch e o PR não atualizam automaticamente a instalação no computador.
