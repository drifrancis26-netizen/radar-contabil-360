# DMF Contábil Hub — Edição de testes das atualizações GitHub

Base: aplicativo **v1.0.5** + código funcional da `main` após os PRs #2 a #6, commit `2a42b1d30a7ad226a6d5310c460cf3cb10809e78`.

## Windows — instalar e abrir

1. Extraia **todo** o ZIP em uma pasta nova, por exemplo `C:\DMF-Hub-Teste`.
2. Encerre outro Hub que esteja usando `http://127.0.0.1:8501` (Ctrl+C na janela preta).
3. Execute **`01_INSTALAR_E_ABRIR_TESTE_WINDOWS.bat`**. Na primeira execução, a aplicação criará um ambiente Python isolado e verificará as dependências. Precisa de Python 3.11–3.14 instalado e, se faltarem bibliotecas, conexão para instalá-las.
4. O navegador abrirá `http://127.0.0.1:8501/workspace`. A base de testes inicia sem empresas. Cadastre uma empresa e importe fontes **somente para teste**.
5. Para reabrir o Hub, execute o mesmo `.bat`. Os dados de teste permanecem salvos entre execuções.
6. Com a aplicação fechada, opcionalmente execute **`02_VALIDAR_ATUALIZACOES_WINDOWS.bat`** para verificar código, SQLite, conciliação e interface.

## Onde fica a base de dados de TESTE

`%LOCALAPPDATA%\DMF_Contabil_Hub_TESTE_GITHUB_20261020`

O pacote não inclui SQLite, `.env`, tokens ou dados empresariais. **O inicializador não apaga, restaura nem importa documentos automaticamente.** Não sobrescreva sua pasta da v1.0.5. Para zerar **apenas esta base de testes**, encerre o Hub e mova/renomeie a pasta acima, mantendo uma cópia.

## Atualizações presentes

- PR #2: referências do título por token inteiro, sem falso positivo por substring;
- PR #3: índice de títulos por empresa/data e otimização da conciliação;
- PR #4: migration 2, índices SQLite idempotentes;
- PR #5: curva suave, gradiente e acessibilidade dos gráficos de saldo/movimento;
- PR #6: tolerância proporcional do leitor Gerente MAX (máx. 10 centavos), com aviso obrigatório.

As **aprovações bancárias continuam exigindo revisão humana**. Não há pagamentos, baixas ou lançamentos contábeis automáticos.

## Validação nesta entrega

Os arquivos de código e testes alterados por PR #2–#6 foram checados por hash Git SHA-1 contra a `main`. Node confirmou a sintaxe do Radar. Testes novos (14) passaram. Regressão sem os dois arquivos históricos de testes envolvendo leitura pesada de PDFs externos: **96 passed, 10 skipped**. A regressão completa com PDFs reais não foi concluída nesta rodada; Windows ainda não foi homologado.

## Como voltar atrás

Encerre o Hub de testes e volte a executar o `.bat` da sua instalação anterior; esta edição não altera a pasta antiga. O rollback dos índices também é possível com `DROP INDEX IF EXISTS idx_matches_v1_company` e `DROP INDEX IF EXISTS idx_analysis_v1_latest` **somente na base que recebeu a migration**, mas esta ação não é necessária para retornar à instalação anterior porque o banco de teste é separado.

Se ocorrer erro: execute `DIAGNOSTICO_WINDOWS.bat`, copie a mensagem e informe qual etapa falhou.
