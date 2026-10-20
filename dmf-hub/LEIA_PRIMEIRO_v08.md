# DMF Contábil Hub v0.8 — Refatoração integrada local

## Antes de instalar

- Feche a versão anterior (Ctrl+C). Faça backup da pasta `%LOCALAPPDATA%\DMF_Contabil_Hub` antes de atualizar.
- Descompacte este ZIP em uma PASTA NOVA. Não copie pastas `.venv` de outras versões.
- Duplo clique em `iniciar_windows.bat`; aguarde `[OK] API pronta` e abra `http://127.0.0.1:8501/workspace`.
- O frontend anterior permanece disponível em `http://127.0.0.1:8501/` e a análise PDF antiga em `/fiscal`.
- Não envie este servidor para a internet, pois NÃO possui autenticação multiusuário empresarial.

## Fluxo

1. Cadastre uma empresa com CNPJ válido. A opção "Consultar BrasilAPI" tenta buscar razão social; se a internet ou a API estiver indisponível, informe manualmente. A consulta é feita pelo Python, não pelo navegador.
2. Importe e confira o `Contas.pdf` (Domínio: Plano de Contas). O sistema exige aprovação humana e guarda a versão original e códigos reduzidos no SQLite do servidor.
3. A partir desse ponto o cadastro bancário, a inspeção de Relatório de Líquidos e o Radar ficam liberados. Agência e COMPE são opcionais; a conta de banco pode ficar em branco no cadastro, MAS extratos não poderão ser vinculados automaticamente sem número de conta identificado no arquivo e cadastro.
4. Auditoria: `Balancete.xlsx` preferencialmente. O PDF `Balancete_atualizado.pdf` do Domínio apresenta algumas linhas com texto visualmente sobreposto; a inspeção é PARCIAL, com quantidade de linhas rejeitadas e nenhuma conclusão de fechamento.
5. Conciliação: extrato PDF Banco do Brasil/Santander, financeiro CSV/XLSX, folha PDF e suporte PDF. Sugestões por documento/valor/data nunca são aprovação contábil; a folha informa competência e líquido, não a data da baixa.
6. Fiscal × Contábil: clique no módulo preservado, configure escopo comum e mapeamentos homologados (receita/devoluções). Estoque e provisões não são conciliados automaticamente sem um DE/PARA e bases de títulos/inventário compatíveis.

## Persistência e segurança

- Banco SQLite e originais ficam em `%LOCALAPPDATA%\DMF_Contabil_Hub` (Windows). A mudança de tela não apaga dados. A lista de empresas vem do servidor; apenas seleção é recordada pelo navegador.
- Não há backup automático criptografado. Cópias periódicas externas são indispensáveis, inclusive do SQLite e subpastas de documentos.
- Nenhuma chave SIEG está incluída; nenhuma chamada autenticada ao SIEG é realizada.
- Nenhum código de histórico, débito/crédito ou TXT definitivo é inventado/emitido.

## Arquivos homologados ou avaliados

- Plano de Contas `Contas.pdf`: leitura de 350 códigos, 244 contas analíticas neste exemplo.
- Folha `Relatório de Líquidos.pdf`: três competências; totais calculados conferidos com total impresso.
- PDF `Balancete_atualizado.pdf`: leitura PARCIAL. Há linhas rejeitadas por texto embaralhado; exporte XLSX para inspeção integral.
- Comparativo de Movimento e Resumo por Acumulador: motor legado `/fiscal` permanece disponível, sujeito a confirmação da abrangência fiscal.
- Acompanhamento de Entradas: layout de referência analisado, ainda sem DE/PARA homologado de provisões/estoque. Não afirmar integração automática.

## Testes

Na pasta do programa, ambiente Python preparado, execute:
`python -m pytest -q test_v08_new.py` (pytest é opcional, pode ser instalado separadamente no ambiente de testes).

## Próxima etapa para produção

Autenticação e permissões por tenant, isolamento por empresa na API, criptografia/backup versionado, revisão independente dos leitores PDF, homologação TXT Domínio e SIEG por backend com credenciais secretas. Este pacote é para uso local/testes, não SaaS pronto para produção.
