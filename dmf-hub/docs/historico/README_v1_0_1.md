# DMF Contábil Hub v1.0.1 — Corrigido

Para começar novamente com base isolada execute **INICIAR_BASE_LIMPA_WINDOWS.bat**. Consulte **LEIA_PRIMEIRO_CORRECAO_BANCARIA.md**. Esta atualização preserva o motor contábil do RC1.

# DMF Contábil Hub 1.0 RC1

Versão candidata para homologação operacional. Aplicação local FastAPI + SQLite, com interface HTML/CSS/JavaScript sem CDN. Preserva os motores anteriores; não efetua lançamentos nem pagamentos. O frontend principal foi modularizado, sem migração para React/Tailwind nesta entrega para manter instalação simples e funcionamento offline após instalar as dependências.

## Instalação Windows

1. Extraia todo o ZIP em uma pasta nova. Não execute de dentro do ZIP.
2. Instale Python 3.12, se ainda não disponível, com a opção de adicionar ao PATH.
3. Execute `iniciar_windows.bat`. A primeira instalação requer internet para obter as dependências Python.
4. Aguarde o navegador abrir `http://127.0.0.1:8501/workspace`.
5. Para fechar o servidor, use Ctrl+C na janela do inicializador.

O inicializador foi revisado; este ambiente de validação é Linux/Python 3.12. A execução nativa do BAT no Windows ainda precisa da rodada de homologação do usuário. Não transportar `.venv` entre computadores: cada instalação cria seu próprio ambiente.

Linux/macOS: `python3 -m venv .venv`, `.venv/bin/python -m pip install -r requirements.txt`, `.venv/bin/python start.py`.

## Fluxo principal

- Cadastre ou selecione uma empresa. A consulta de CNPJ é opcional; pode preencher manualmente.
- Importe o Plano de Contas, confira a prévia e confirme sua completude.
- Se aplicável, marque **Contabilidade centralizada na matriz** no cadastro da empresa.
- Escolha uma das três ferramentas independentes.

### Conciliação

Cadastre banco, COMPE, agência, conta completa com dígito e código reduzido validado no plano. Importe o extrato, confira toda a tabela e aprove a prévia. Banco, agência quando presente, número completo e titular são verificados. Pontuação e zeros à esquerda são normalizados; dígitos verificadores nunca são descartados.

Relatórios financeiros devem preservar sinais: saídas negativas e entradas positivas. Um título positivo não é convertido em saída automaticamente. Importe o comprovante ou a folha e gere sugestões. Revise cada candidato, selecione a evidência e justifique a aprovação. O sistema bloqueia fonte já utilizada, empresa diferente e soma divergente. Sugestões 1:1, 1:N e N:1 são candidatos, não prova automática de liquidação. Parciais ficam em revisão; não há alocação automática de saldo residual.

Documentos não reconhecidos podem ser arquivados na fila de revisão sem gerar movimentos. O histórico está na visão geral. Reimportar o mesmo arquivo não duplica os registros.

### Radar

Importe o balancete na aba **Importar & comparar**. O resultado é salvo no servidor com a versão do plano. A tabela mostra as contas integralmente e oferece busca, filtros de grupo, tipo, saldo e apontamentos. Clique no código/descrição para detalhes e equação do saldo. Exportação CSV respeita os filtros.

As contas que não correspondem ao plano continuam visíveis como **Plano pendente**. Não são transformadas em contas válidas por suposição. Indicadores dependentes da integridade do plano são suspensos nesses casos. A análise de concentração usa critério explícito de 40% da soma dos módulos de saldos analíticos presentes no grupo; não é score nem conclusão de erro.

O Comparativo de Movimento permite selecionar uma conta e visualizar todos os meses. A variação considera o sinal; base zero gera percentual indefinido. Limite inicial de 30%, ajustável no gráfico. **Movimentação mensal não é saldo de encerramento**. Para saldos MoM, utilize dois balancetes XLSX mensais consecutivos.

### Fiscal × Contábil

Mantido o motor do perfil homologado 743: vendas, serviços, devoluções e receita de imobilizado. Confirme os mapeamentos e a equivalência de abrangência. O resultado exibe contas/acumuladores, valores e diferenças, fica recuperável na empresa e permite baixar evidências. A base fiscal sem quebra mensal é comparada pelo total do período. Regras de compras/estoques e outros perfis não foram homologados nesta versão.

## Demonstração

`DEMONSTRACAO_WINDOWS.bat` usa a pasta `demo_data`, independente da base operacional. A empresa e todos os saldos são fictícios e identificados na tela. Não há arquivos de clientes no pacote. O banco de demonstração já está incluído; `demo_v1.py` permite recriá-lo. Para voltar à base real, encerre o servidor e use `iniciar_windows.bat`.

## Dados, backup e restauração

Base real no Windows: `%LOCALAPPDATA%\DMF_Contabil_Hub`. Linux/macOS: `~/.local/share/DMF_Contabil_Hub`. A variável opcional `DMF_DATA_DIR` define diretório isolado para testes/demonstração. O banco é `arquivos.db`; mantenha também todas as subpastas de originais.

Na visão geral, **Baixar backup completo** cria ZIP com cópia consistente SQLite, originais e manifesto SHA-256. Para restaurar, feche completamente o Hub e execute no ambiente instalado:

```
.venv\Scripts\python.exe backup_v1.py "C:\caminho\DMF_backup.zip" --servidor-fechado
```

A restauração verifica hashes, integridade SQLite e caminhos, e preserva a pasta anterior como `DMF_Contabil_Hub_antes_restauracao`. Não substitui silenciosamente um backup anterior com esse nome. Não restaurar com o servidor aberto. Veja `docs/MIGRACAO.md`.

## Testes e evidências

- `python -m pip install -r requirements-dev.txt`
- `python -m pytest -q`
- Arquivos reais de teste são externos: defina `DMF_TEST_DOCUMENTS` para a pasta que contém os quatro PDFs citados em `docs/RELATORIO.md`.
- Instale o Chromium com `python -m playwright install chromium` para os testes de navegador em `tests_ui/`.
- Capturas fictícias: `docs/screenshots/`.
- Relatórios de execução: `docs/TESTES_AUTOMATIZADOS.txt` e `docs/TESTES_INTERFACE.txt`.

Leia `docs/LIMITACOES.md` antes de homologar. SIEG permanece desativado. TXT oficial do Domínio não é gerado.
