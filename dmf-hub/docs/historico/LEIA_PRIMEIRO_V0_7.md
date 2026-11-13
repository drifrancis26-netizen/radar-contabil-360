# DMF Contábil Hub v0.7 — PDF e Cadastros por Empresa

## Instalação Windows (não sobrescreva a versão antiga)

1. Faça **backup JSON** no Hub anterior. Preserve também a pasta `%LOCALAPPDATA%\DMF_Contabil_Hub` e os arquivos originais.
2. Extraia todo o ZIP desta versão em **uma pasta nova**. Não execute dentro do ZIP.
3. Feche qualquer versão anterior em `127.0.0.1:8501` (`Ctrl+C` no terminal dela).
4. Execute `iniciar_windows.bat`. O inicializador cria/usa um ambiente Python 3.11–3.14 e prepara React local.
5. Abra `http://127.0.0.1:8501`. Clique em **Cadastros & PDFs** no canto inferior direito.
6. Cadastre ou selecione uma empresa na **Gestão de Empresas**. Na tela de Cadastros & PDFs, clique em **Vincular empresa atual**.
7. Cadastre as contas bancárias nos campos separados (nome/COMPE/agência/conta; código reduzido opcional).
8. Importe o **Plano de Contas** em CSV/XLSX ou tente um PDF nativo. Confira a prévia e confirme antes de salvar.
9. Em **Leitura de arquivos**, selecione Balancete XLSX ou Extrato PDF, uma conta bancária cadastrada e o escopo correto.
10. Em **Fiscal × Contábil** continue a conferir Resumo por Acumulador PDF versus Comparativo PDF.

## O que foi preservado

- Motor fiscal `engine.py` da v0.6 (sem alteração).
- Módulos e interface React da v0.6, seus cadastros locais do navegador e a biblioteca local de documentos.
- Importação PDF Banco do Brasil e Santander e Excel Balancete do Domínio, em layouts **já testados**.
- Separação dos originais por empresa, deduplicação pelo hash SHA-256, extratos sem baixa ou classificação automáticas.

## Limites e avisos contábeis

- **Balancete PDF:** layout ainda não homologado; utilize XLSX (o enviado foi homologado).
- **Plano de Contas PDF:** o leitor tenta identificar linhas com código reduzido, classificação e descrição; precisa de **um PDF real do Domínio** para homologação. Não aceite informações ambíguas sem validar.
- **Extratos PDF:** somente modelos homologados Santander IBPJ e Banco do Brasil; arquivos com outros layouts são rejeitados.
- **Consolidado:** o Balancete consolidado pode ser guardado somente após confirmação, **não alimenta saldos exclusivos da empresa no painel**.
- O botão **Fiscal × Contábil** conserva a conferência PDF de receitas e devoluções; o comparativo consolidado requer confirmação de abrangência.
- Os novos cadastros e extrações completas são armazenados em SQLite em `%LOCALAPPDATA%\DMF_Contabil_Hub`. O React também guarda dados de trabalho no `localStorage`. Isso **não equivale** a armazenamento corporativo com backups garantidos.
- O módulo SIEG **não faz chamadas autenticadas**. Revogue a chave anteriormente enviada em chat; futura integração exige backend com credencial nova e autorização.
- Não publica na internet, não possui autenticação multiusuário, não emite lote TXT homologado do Domínio e não realiza lançamentos.

## Validação

Execute `TESTAR_WINDOWS.bat`. Caso o aplicativo não abra, execute `DIAGNOSTICO_WINDOWS.bat` e envie o trecho final do erro. Os testes locais foram feitos com os PDFs bancários e o balancete que você enviou; esses documentos **não** estão dentro do ZIP.
