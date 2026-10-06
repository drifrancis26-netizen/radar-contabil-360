# Auditoria da produção e checklist de paridade

## Origem e evidência

Produção: https://radar-contabil-360-pro-v2.vercel.app. Projeto Vercel `radar-contabil-360-pro-v2`, ID `prj_7pIMK1bRD09afql78lQ7meRoUkKY`. O proprietário confirmou que não há outro repositório/branch e autorizou migrar os arquivos públicos, sem deploy.

Em 06/10/2026, index.html, style.css, app.js e chart-fix.js retornaram HTTP 200. Cópias inalteradas, URLs, tamanhos e SHA-256 estão em `docs/reference/production-2026-10-06/`. Os arquivos de CDN também foram obtidos com TLS verificado. A auditoria funcional e visual foi feita em Chromium sobre replay local desses mesmos arquivos: é uma execução da versão capturada, não uma sessão da origem Vercel. Nenhum dado real ou armazenamento do usuário foi usado. Screenshots desktop/móvel estão em `/workspace/shared/production-reference/audit/`; os resultados textuais foram versionados em observations.json e followup.json.

O navegador integrado ainda não ativa: a plataforma não provisionou NODE_REPL_AUTH_TOKEN e não disponibiliza a ferramenta de execução exigida por browser. A revisão automática rejeitou alterar persistentemente a confiança TLS do Chromium. Foi usada a alternativa acima, com downloads verificados e sem desativar TLS.

## Inventário funcional observado antes da migração

| Tela / controle | Comportamento da versão capturada |
| --- | --- |
| Visão geral | Sidebar escura, hero com empresa, índice analítico, upload, seis KPIs, três componentes do índice, quatro gráficos e leitura executiva. |
| Análise de contas | Busca por código/classificação/descrição; filtros sintética/analítica, status e grupo; árvore recolhível; clique em linha abre painel lateral. |
| Pendências | Contas viradas, divergências e marcadas para corrigir, com contagens e tabela de revisão. |
| Conciliação | Variação do saldo, movimento, diferença, FECHA/REVISAR e cobertura. Requer dois arquivos. |
| O que mudou | Compara saldos analíticos com último registro da empresa; contagens de alteradas/novas/removidas e maiores diferenças. |
| Relatório cliente | Empresa/período, resumo executivo, índices, liquidez e até 12 pendências; suporte à impressão/PDF. |
| Fechamentos salvos | Lista empresa, período, número de contas e data; botão limpar histórico. Não há controle de reabrir na produção capturada. |
| Painel de conta | Saldo anterior, débitos, créditos, saldo final, natureza, conciliação, diagnóstico e gráfico histórico. Revisão: Pendente, Em análise, Justificado, Corrigir ou Concluído; observação e exceção de natureza. Salvar/fechar pelo botão e backdrop. |
| Arquivos | Dois uploads, empresa e competência editáveis, salvar fechamento, exportar Excel e limpar arquivos. Tipos declarados: XLSX/XLS/CSV. Metadados antes do cabeçalho, classificação e datas mensais Excel. |
| Maiores saldos | Dez analíticas por magnitude, nomes de contas no eixo horizontal de barras; texto “Clique para analisar”. O clique não abriu o painel no teste, pois onClick está fora de options. |
| Gráficos restantes | Composição patrimonial, receitas versus custos/despesas, resultado mensal e histórico da conta. |
| Modo cliente | Oculta uploads, rodapé lateral e menu de fechamentos; botão alterna saída do modo. |
| Impressão / PDF | Botão invoca window.print; CSS de impressão retira controles; PDF da versão capturada gerado no teste. |
| Excel | Download com Resumo, Pendencias, Balancete, Conciliacao e Variacoes quando disponíveis. |
| Armazenamento | localStorage para revisões e últimos fechamentos, sem login ou backend. Salvar outro período da mesma empresa substitui o registro anterior. Limpar arquivos preserva histórico. |
| Responsividade | Sidebar vira navegação horizontal no celular; cards, uploads e gráficos empilhados; tabela com rolagem própria. |

## Defeitos reproduzidos / correções obrigatórias

1. CSV UTF-8 das fixtures foi recusado com cabeçalho não encontrado; XLSX equivalente foi aceito. A leitura por bytes da produção não decodifica esse CSV corretamente.
2. O parser remove D/C sem normalizar polaridade: Banco em revisão de 200 C virou +200 e não foi indicado para revisão.
3. Natureza usa sinal do total/maioria do grupo. Isso pode tomar um grupo inteiro invertido como normal.
4. Conciliação soma todos os meses, escolhe a direção com menor erro e tolera um centavo. Janeiro foi comparado também com dezembro, gerando divergências falsas.
5. Objetos novos em cada chamada de unified() quebram lookup por identidade: a tabela/painel não mostram conciliação mesmo quando há linha na tela dedicada.
6. Resultado explícito é tratado como conta e ignorado no cálculo. A fixture informa lucro de R$ 1.900; o gráfico original apresentou −R$ 1.900. Receitas/custos são exibidos por módulo, perdendo estornos/deduções.
7. Composição patrimonial inclui contas de resultado (receitas e despesas). Liquidez pressupõe que qualquer 1.1/2.1 seja circulante, mesmo quando são Caixa/Fornecedores.
8. Maiores saldos precisa configurar eixo categórico e drill-down durante criação do gráfico. O patch periódico produziu erro t.startsWith is not a function, com stack em chart-fix.js:16.
9. Campos vindos do arquivo e observações são concatenados em HTML sem escape; códigos são combinados removendo pontuação e podem colidir.
10. Índices e KPIs exibem números sem base suficiente (ex.: saldos zero quando só existe Comparativo). Não devem sugerir saldo ou qualidade contábil confirmados.
11. Histórico só retém um período por empresa, e pode comparar o fechamento consigo mesmo após salvar.

## Checklist de auditoria concluída antes da implementação

- [x] Obter os quatro arquivos, HTTP 200 e hashes.
- [x] Inspecionar o CSS/HTML e imagens desktop/móvel.
- [x] Inventariar as sete telas, painel, estados vazios e controles.
- [x] Ler todas as funções de app.js e chart-fix.js.
- [x] Exercitar uploads isolados e conjuntos, CSV e XLSX, com fixtures sintéticas.
- [x] Exercitar busca, filtros, árvore, painel e revisão/exceção.
- [x] Exercitar salvar/listar/substituir/limpar histórico e comparação com registro anterior.
- [x] Exercitar Excel, PDF/print e modo cliente.
- [x] Conferir nomes, dados e erro do patch dos gráficos.
- [x] Registrar diferenças de resultado, natureza, conciliação e liquidez.

## Checklist de paridade da implementação

Os itens abaixo só serão marcados após validação da nova aplicação. Corrigir os defeitos acima é diferença intencional, não perda de funcionalidade.

- [x] Layout profissional e sete telas preservados em desktop/celular.
- [x] Upload CSV/XLS/XLSX, metadados, cabeçalhos e datas compatíveis; erros recuperáveis.
- [x] Dashboard, KPIs/índice e composição patrimonial com fontes e limites corretos.
- [x] Pesquisa, filtros, árvore, tabelas e painel de conta.
- [x] Natureza, redutoras, possíveis contas viradas e exceções validadas.
- [x] Conciliação por competência/intervalo conhecido, cobertura, contas ausentes e diferenças.
- [x] Histórico, receitas/custos e resultado explícito/recomposto assinado.
- [x] Maiores saldos com nomes, ordenação e clique para conta, sem timer.
- [x] Revisões/observações/exceções persistidas localmente e isoladas por empresa/conta.
- [x] Salvar/listar/limpar fechamentos e comparação com período anterior.
- [x] Relatório cliente, modo cliente, impressão/PDF e Excel verificado após download.
- [x] Comparativo isolado sem natureza, conta virada ou indicadores patrimoniais.
- [x] Testes e build aprovados; diferenças restantes registradas.
- [ ] Preview aberto no navegador integrado (pendente de provisionamento da plataforma).

Validação da implementação em 06/10/2026: `npm test` aprovou 104 testes em
4 arquivos; `npm run build` concluiu; `tests/migration_browser_smoke.py`
aprovou uploads, sete telas, gráficos, painel, revisão, fechamento e Excel em
Chromium local. O preview visual completo está em
`/workspace/shared/radar-preview-dashboard.png`.

Diferenças intencionais em relação à captura: os cálculos agora usam a regra
documentada (Balancete como fonte de saldo/natureza e Comparativo como
histórico), resultado mensal assinado, conciliação pela competência, liquidez
com contas classificadas e nomes escapados. O armazenamento é local ao
navegador, como na produção; não foi adicionado login, banco ou deploy.

Não considerar a migração concluída enquanto houver função sem aceite ou testes falhando. Não executar deploy em produção.

## Atualização da importação

Os XLSX fornecidos pelo usuário revelaram incompatibilidades não exercitadas
pelas primeiras fixtures. A correção foi validada com os próprios arquivos,
sem incluí-los no repositório ou no ZIP. A suíte atual é de 129 testes, com 25
regressões adicionais para o layout do exportador. Consulte
[IMPORT_COMPATIBILITY.md](IMPORT_COMPATIBILITY.md) para os contratos e limites.
