# DMF Contábil Hub v0.7.1 — Consolidação contábil configurável

## Correção do fluxo para a Grãos da Terra (empresa 743)

- O Domínio pode manter os lançamentos de estabelecimentos centralizados na matriz. Para essa empresa, configure **Empresas & Bancos → Escopo contábil → Contabilidade centralizada na matriz** e salve.
- O balancete identificado `CONSOLIDADO` passa a ser aceito sem uma segunda confirmação por arquivo e alimenta os alertas do Dashboard 360°.
- Não há divisão automática de saldos consolidados entre filiais.
- Configuração persistente por empresa no banco SQLite local (`%LOCALAPPDATA%/DMF_Contabil_Hub/arquivos.db`). Migração automática sem apagar arquivos existentes.
- Se a configuração não estiver marcada, a importação de balancete consolidado continua exigindo confirmação explícita.
- A conferência Fiscal × Contábil **continua exigindo** verificar o escopo do relatório fiscal. Relatório fiscal exclusivo da matriz não pode ser comparado diretamente com um contábil do conjunto de estabelecimentos sem reconciliação do perímetro.
- Isso **não** altera a importação de extratos nem valida saldos por estabelecimento isoladamente.

## Atualização

1. Faça backup de `%LOCALAPPDATA%/DMF_Contabil_Hub` e feche o Hub antigo.
2. Extraia o ZIP completo em pasta nova.
3. Inicie com `iniciar_windows.bat` e abra `Cadastros & PDFs`.
4. Selecione e vincule a empresa 743; habilite a contabilidade centralizada e salve.
5. Volte a importar o Balancete.xlsx; se já foi arquivado, ele pode ser identificado como duplicado. O original continua preservado. Para a integração visual de um arquivo já arquivado, use uma cópia do arquivo e um fluxo de reprocessamento futuro; não modifique o PDF/Excel só para forçar o hash.

**Não há login empresarial ou integração SIEG real nesta versão local.**
