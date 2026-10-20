# CORREÇÃO v0.7.1 — Balancete consolidado da empresa 743

**Regra operacional validada com o usuário:** os lançamentos contábeis da Grãos da Terra são centralizados na matriz no Domínio. Por isso, o **Balancete CONSOLIDADO** é o relatório correto para auditar as contas contábeis da empresa.

## Habilitar na tela

1. Feche a versão anterior com Ctrl+C e faça backup de `%LOCALAPPDATA%\DMF_Contabil_Hub`.
2. Extraia este ZIP em uma pasta nova e execute `iniciar_windows.bat`.
3. Abra **Cadastros & PDFs → Empresas & Bancos**.
4. Selecione a empresa real e clique em **Vincular empresa atual** se necessário.
5. Marque **Contabilidade centralizada na matriz** e clique em **Salvar padrão contábil**.
6. Na aba **Leitura de arquivos**, importe o Balancete.xlsx. Se o arquivo já estava arquivado, o sistema reaproveita a extração sem gravar um segundo original.
7. Volte ao **Dashboard → Auditoria**. O balancete consolidado, como um todo, pode alimentar alertas contábeis para essa empresa.

## Limites

- Não calcular saldos separados para matriz/filiais a partir do consolidado.
- **Fiscal × Contábil:** nunca comparar fiscal só da matriz com o contábil de todos os estabelecimentos sem conferir e harmonizar o escopo.
- Política por empresa; não se aplica automaticamente a outros CNPJs/clientes.
- Sem escrituração automática nem SIEG autenticado.
- É aplicativo local, ainda não homologado para operação multiusuário.
