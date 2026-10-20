# DMF Contábil Hub v1.0.5 — Correção de navegação do onboarding

## Problema corrigido
- Ao abrir `/workspace#plan` sem selecionar uma empresa, o aplicativo agora direciona para `Cadastro de empresa` antes de permitir a importação.
- O cabeçalho exibe `+ Nova empresa` em todas as etapas, sem apagar a empresa ativa.
- Cadastro e Plano de Contas possuem botões para `Voltar ao Home`, `Voltar ao cadastro` e `Continuar para o plano`.
- Os links só navegam entre telas; não efetuam mutações no SQLite nem alteram arquivos importados.

## Atualização rápida
1. Pare o Hub atual (Ctrl+C). Faça backup de `%LOCALAPPDATA%\DMF_Contabil_Hub_LIMPO_v1_0_4`.
2. Extraia o ZIP de atualização **sobre a pasta do aplicativo**, mantendo os caminhos `workspace.html` e `assets/`.
3. Reinicie com o mesmo `.bat` de sua instalação e pressione `Ctrl+F5` no Chrome/Edge.
4. Teste com a barra de endereços `http://127.0.0.1:8501/workspace#plan`: se nenhuma empresa estiver cadastrada, a tela deverá mostrar `Cadastro e identificação da empresa`.

**Não execute o inicializador de base limpa se já possuir dados que deseje preservar.** Esta correção não altera o backend Python, o banco SQLite, as regras contábeis ou a importação financeira.
