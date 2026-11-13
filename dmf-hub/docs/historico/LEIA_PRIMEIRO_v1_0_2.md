# DMF Contábil Hub v1.0.2 — Radar 360° interativo

## Instalação segura

1. Faça cópia da pasta de instalação **e** de `%LOCALAPPDATA%\DMF_Contabil_Hub` (ou do `DMF_DATA_DIR` que você configurou). A versão 1.0.2 não apaga registros nem realiza migração destrutiva.
2. Feche o Hub (`Ctrl+C` na janela do terminal).
3. **Pacote completo:** extraia em uma pasta nova e execute o inicializador usado na sua v1.0.1 (`INICIAR_BASE_LIMPA_WINDOWS.bat` somente se você quiser continuar na base separada de testes). Não aponte para outra pasta de dados sem necessidade.
4. **Patch:** na pasta de instalação da v1.0.1, extraia os arquivos do patch preservando a estrutura, substituindo `workspace.html` e `server.py` e acrescentando `radar_history.py`, `assets/radar_elite.js` e `assets/radar_elite.css`. Não apague o banco.
5. Execute o inicializador, abra `http://127.0.0.1:8501/workspace` e pressione `Ctrl+F5`.

## O que foi implementado

- Clique em qualquer conta reduzida no Balancete para exibir saldos, débitos, créditos, equação de fechamento, alertas explicados, fonte e página quando disponível.
- Gráfico de **saldo mensal efetivo** por conta: usa apenas balancetes fechados de uma competência, completos, com plano aprovado e mesmo escopo. Se houver um balancete acumulado janeiro–agosto, **não** cria pontos mensais artificiais. Importe fechamentos mensais adicionais para ter série real.
- Gráfico de **movimento por competência** por conta: utiliza o Comparativo de Movimento previamente importado; está rotulado de maneira diferente do saldo.
- Visão de principais contas: maiores saldos analíticos em módulo, clicáveis. Quando há Comparativo, gráfico multisséries para cinco contas com movimentos relevantes, filtros de legendas.
- Indicadores patrimoniais calculados **somente** quando o backend identifica balancete completo e componentes válidos; resumo textual de saúde financeira com ressalvas da cobertura.
- Tabela de apontamentos com explicação da regra, evidência e próxima verificação recomendada; clique no código para abrir a conta.
- Seletores pesquisáveis no Workspace e na tela secundária Cadastros & PDFs, mantendo os `select` originais como fonte de verdade para as rotinas Python e JavaScript anteriores.

## Limitações deliberadas

- Gráfico de saldos **não** equivale ao gráfico de movimentos. O Hub não reconstrói saldos dos meses sem um saldo inicial e períodos homologados.
- Dados do gráfico das contas principais são valores de movimentação, não saldos patrimoniais.
- Contas sintéticas não podem ser somadas junto com analíticas como se fossem entidades independentes.
- Se o PDF do Balancete for extraído parcialmente, os índices ficam suspensos.
- Ausência de alerta **não** significa parecer contábil favorável.
- Esta aplicação continua local; ainda não tem autenticação multiusuário, nem integração SIEG operacional.

## Verificação executada

- `python -m py_compile radar_history.py server.py`
- `node --check assets/radar_elite.js`
- `pytest -q integrated_tests` → 85 aprovados, 8 ignorados (ambiente de teste).
- Teste de renderização com respostas fictícias via Chromium: painel de indicadores, abertura da conta, ponto do gráfico, seletores pesquisáveis, larguras 1440/900/390 sem rolagem horizontal indevida. O navegador automatizado deste ambiente bloqueou navegação HTTP para o servidor real, portanto ainda é necessária validação no Windows.

Nenhum PDF empresarial real, credencial SIEG ou banco de produção integra este pacote.
