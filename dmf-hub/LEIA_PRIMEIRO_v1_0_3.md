# DMF Contábil Hub v1.0.3 — Workspaces e cobertura documental

## Atualização sem apagar dados

1. Faça backup de `%LOCALAPPDATA%\DMF_Contabil_Hub` (ou `DMF_DATA_DIR`, quando configurado) e do ZIP anterior.
2. Feche o Hub com `Ctrl+C` e extraia a versão completa em uma **pasta nova**.
3. Execute `iniciar_windows.bat`, sem usar `INICIAR_BASE_LIMPA_WINDOWS.bat` para preservar a base.
4. Navegue a `http://127.0.0.1:8501/workspace` e atualize com `Ctrl+F5`.
5. Home da empresa sem barra lateral; escolha Conciliação, Radar 360° ou Fiscal × Contábil.
6. Na Conciliação: escolha **Relatórios financeiros**, selecione o arquivo, clique **Pré-visualizar** e confira a grade antes de **Ler e validar arquivo**. Arquivos não reconhecidos não são arquivados.

## O que foi alterado

- Home sem sidebar; navegação específica por ferramenta e botão de retorno.
- Conciliação segregada em Visão geral, Bancos, Extratos, Financeiro, Entradas/Saídas, Folha, Documentos/SIEG e Confronto.
- Inspeção financeira sem persistir documentos; cabeçalhos alternativos em CSV/XLSX para data efetiva, valor baixado e referência.
- Exibição de período coberto e número de fontes por empresa, além das lacunas de comprovação.
- Motivos claros quando índices do Radar são suspensos; TXT de resumo gerencial puramente determinístico.
- Integração SIEG real e resumo por IA externa **não estão ativados**; nenhuma credencial está no frontend.

## Limitações contábeis

- O sistema **não atesta conciliação bancária 100%** no estado atual: conferência documental, baixas parciais, agrupamentos, SIEG e integrações de folha/financeiro ainda exigem validação humana ou leitor homologado.
- Um PDF financeiro só pode ser processado se a disposição Data/Documento/Valor for reconhecida. Não confundir vencimento com data de pagamento. Para layouts novos, enviar o PDF e o layout financeiro original.
- Indicadores de liquidez exigem balancete completo, contas sintéticas correspondentes e Plano de Contas consistente. O Comparativo de Movimento demonstra variações, mas não substitui saldos de encerramento.
- O TXT gerencial não é parecer, não usa IA remota e nunca executa lançamentos.
- Autenticação multiusuário, armazenamento corporativo criptografado e backups automatizados ainda não estão habilitados. Restringir uso ao computador local.

## Arquivos alterados

- `workspace.html`, `assets/workspace_v103.{js,css}`: experiência e navegação.
- `hub_imports.py`: leitor financeiro estruturado mais flexível e conservador.
- `hub_quality_v103.py`, `server.py`: APIs de prévia e cobertura de conciliação.
- `hub_v1.py`: diagnóstico específico de índices não calculados.
- `integrated_tests/test_v103_workspaces.py`: testes adicionais.

## API de IA — próxima homologação

Quando autorizado, usar um adaptador apenas de servidor com variáveis de ambiente/armazenamento protegido, autenticação, limites, registros de consentimento e redator de dados sensíveis. O modelo deve receber somente um **resumo estruturado já validado**, nunca a base bruta/credencial por padrão. A resposta deve distinguir fatos quantitativos, hipóteses, ressalvas de cobertura e próximas conferências; toda conclusão deve citar contas/códigos, competências e fontes de origem. A aprovação humana é obrigatória.
