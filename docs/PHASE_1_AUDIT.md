# Auditoria e plano da Fase 1

## Evidência inicial

O HEAD inicial `c127bc99f2fa7c994e4a991b147afcec7434623d` contém uma tela estática em `src/main.js`, CSS e infraestrutura Vite. Não contém parser, motor contábil, gráfico, upload, testes ou fixtures. Os recursos descritos em CURRENT_STATE.md pertencem ao aplicativo externo em produção, não a este checkout. Não é possível afirmar equivalência com esse aplicativo sem seu código e exemplos anonimizados de ERP.

Node 24.19.0, npm 11.9.0, Vite 6 e Vitest 3 estão disponíveis. Chart.js e SheetJS já são dependências. Não há lockfile nem CI. O build inicial passa; o teste inicial falha por ausência de arquivos. Nenhum backend, login ou banco é necessário.

## Ordem de implementação

1. Caracterizar a tela inicial e escrever fixtures sintéticas e contratos de parser, hierarquia, natureza, conciliação e resultado antes dos módulos.
2. Implementar leitura de CSV/XLS/XLSX e normalização sem perder valores originais. Cabeçalhos são encontrados dinamicamente; entradas ambíguas geram revisão ou erro amigável.
3. Implementar módulos puros com valores monetários em centavos, saldos exclusivamente do Balancete, exceções de natureza, conciliação por período e resultado assinado sem duplicar contas sintéticas.
4. Extrair a interface e integrar uploads, revisão e gráfico com nomes de contas. Não implementar funcionalidades de fases posteriores.
5. Executar testes, build e smoke no navegador, incluindo erro de upload e fluxo com os dois relatórios; documentar limites.

## Critérios contábeis

O Balancete determina saldo e natureza; o Comparativo fornece apenas movimentos. Convenções de sinal exigem marcadores D/C ou evidência da equação entre saldos, débitos e créditos. Sem evidência, não afirmar conta virada nem resultado recomposto. A conciliação exige período conhecido do Balancete e mês correspondente, sem somar períodos arbitrários. Redutoras e exceções são explícitas; nomes ambíguos não justificam conclusões. Resultado explícito é preservado e reconciliado com recomposição assinada de receitas, custos e despesas analíticas. Alertas indicam revisão, nunca irregularidade comprovada.

As fixtures são inventadas, sem dados de clientes. Não há validação de formatos reais de todos os ERPs ou migração do aplicativo de produção nesta etapa.
