# DMF Contábil Hub v0.8.2 — Workspaces independentes

## Instalação recomendada
1. Faça cópia da instalação antiga e de `%LOCALAPPDATA%\DMF_Contabil_Hub` (inclusive `arquivos.db` e pastas de fontes).
2. Feche o processo v0.8.1 com `Ctrl+C`.
3. Extraia o ZIP completo em uma **pasta nova**, sem sobrescrever a anterior.
4. Execute `iniciar_windows.bat`; após a instalação, abra `http://127.0.0.1:8501/workspace`.
5. Se estiver vendo a interface antiga, encerre as janelas antigas e use `Ctrl+F5`.

## Fluxo
- Selecione/cadastre a empresa.
- Importe e aprove seu Plano de Contas (uma única configuração obrigatória comum).
- Escolha **Conciliação Financeira**, **Radar Contábil 360°** ou **Fiscal × Contábil** por cartões na Visão Geral.
- O botão “Todas as ferramentas” retorna à escolha, sem apagar empresas nem documentos.

## Seleção correta dos documentos
- O formulário de Conciliação tenta identificar PDFs pela camada textual. **Santander IBPJ, Banco do Brasil, folha líquida e determinados cabeçalhos financeiros** são reconhecidos e o seletor é ajustado.
- Um PDF identificado como extrato não pode ser enviado disfarçado de “Relatório financeiro”.
- **Financeiro em PDF**: somente layouts textuais com título financeiro reconhecido, cabeçalho de colunas e linhas contendo **data, documento/referência e valor**. Um PDF arbitrário, digitalizado ou com colunas ambíguas é rejeitado para adaptação do leitor, sem criar títulos fictícios. XLSX/CSV estruturados continuam disponíveis.
- Extratos são associados à conta bancária correta, previamente cadastrada.
- Notas e comprovantes são *suporte*, nunca prova isolada de pagamento.

## Radar · Comparativo de Movimento
- Um único **Comparativo de Movimento PDF nativo do Domínio** permite ler todos os meses do layout homologado (8 ou 12 colunas mensais), com análise de **movimentação por conta analítica** e alertas para alterações superiores a 30%.
- **Movimentação mensal não é saldo final mensal**; a opção separada de dois balancetes XLSX consecutivos continua sendo usada para MoM de saldos.
- A comparação exclui contas sintéticas para evitar somar duas vezes os mesmos valores, e só usa contas presentes no Plano de Contas aprovado.
- Resultados e original do Comparativo validado ficam em `%LOCALAPPDATA%\DMF_Contabil_Hub`, vinculados ao ID da empresa.
- A análise exige revisão do Razão; oscilações não autorizam ajustes contábeis automáticos.

## Limitações e segurança
- Uso **local**, na mesma máquina, não é SaaS multiusuário; não publicar a porta na internet.
- O módulo SIEG permanece sem chamadas reais. Chave de API nunca deve ser inserida no HTML ou em chat público.
- A v0.8.2 não altera contas contábeis, lançamentos ou o arquivo TXT do Domínio. Ainda falta homologar novos layouts PDF do financeiro, especialmente relatórios sem referência explícita, boletos agrupados e lançamentos de liquidação parcial.
- Os documentos anexados na conversa **não** fazem parte do pacote de distribuição.
- Testes: `python -m pytest -q` (alguns testes usam arquivos opcionais e podem ser ignorados se indisponíveis).
