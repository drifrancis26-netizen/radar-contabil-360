# Saldovera v3.0.78 — renovação visual (1ª etapa)

Cores (petróleo #0F4C5C, âmbar #F2A541, papel #F7F5F0) e fontes (Inter + Source Serif 4) preservadas: os tokens continuam
só em `assets/dmf_ds.css`. Nada aqui muda cálculo, regra contábil, permissão ou contrato de API.

## O que mudou
| Peça | Arquivo | Efeito |
|---|---|---|
| Marca refinada | `ferramentas/marca.py` → `assets/brand/*` | S com curvas iguais, visto âmbar recortado (não encosta no S, legível em 16 px), nome em curvas (não depende da fonte instalada), variações claro/negativo/mono, favicon/ICO/PNG |
| Assinatura do Auditor | `saldovera-auditor*.svg`, `auditor.html/.css` | selo âmbar "AUDITOR", filete âmbar sob a barra, favicon próprio; acesso continua só do administrador |
| Entrada | `refino.css` (sv-entrar), `saldovera-painel.svg` | painel da marca à esquerda em telas ≥ 1024 px; formulário igual |
| Refino comum | `assets/refino.css` (por último em todas as telas) | números tabulares e à direita, linha em foco/revisão com filete âmbar, totais em destaque, campos com foco/erro junto ao campo, botões desabilitados, janelas/painéis/detalhes com movimento de 120–220 ms, esqueleto de carregamento, estado vazio com o símbolo, barras de rolagem discretas, impressão com a marca e cabeçalho de tabela repetido |
| Processando | `assets/ux.js` | botão clicado que envia à API mostra "processando" até a resposta; brilho verde se confirmado, balanço curto se falhou; não aceita clique duplo |
| Voltar | `assets/ux.js` | o botão Voltar do navegador devolve a posição da tela (por endereço, nesta aba) |
| Convite da ajuda | `refino.css` | foi para o canto inferior esquerdo: não cobre mais "Importar Razão", "Gerar TXT" etc. |
| Movimento reduzido | `refino.css` | "reduzir movimento" do Windows desliga animações; alto contraste mantém foco visível |

## Inventário das telas
Todas recebem o refino comum pela barra (nav.js): Carteira, Painel da empresa, Controle de documentos, Calendário, Conciliação,
Provisões/XML, Razão, Apuração, ECD, Fiscal × Contábil, Demonstrativos, Radar 360, Controladoria, Hospital, Agentes, Usuários.
Entrar, Auditor, Workspace e as telas da plataforma (ativar, convite, 2 fatores, recuperar/redefinir, equipe, painel) recebem por link direto.
Ficam para as próximas etapas: cabeçalho padrão de tela (contexto + filtros + ação principal) tela a tela, seletores de conta/fornecedor
com busca pelo teclado unificados, ligação indicador → composição no Radar/Controladoria, painel de evidência lateral.

## Roteiro de homologação (no servidor)
1. Entrar: em monitor largo aparece o painel petróleo "O saldo que confere." à esquerda; no notebook estreito, só o cartão. Modo escuro: cartão escuro, painel igual.
2. Barra: símbolo novo; aba do navegador com o favicon novo (Ctrl+F5 se mostrar o antigo).
3. Conciliação → selecionar empresa e conta → clicar "Salvar" ou "Aprovar" em um item: o botão gira enquanto o servidor responde e pisca verde ao confirmar. Com o servidor parado, o botão balança (falhou) e o que foi preenchido continua lá.
4. Razão → rolar até o meio da lista → abrir outra tela → Voltar do navegador: volta na mesma altura.
5. Tabelas: valores alinhados à direita com algarismos do mesmo tamanho; linha marcada com filete âmbar.
6. Windows → Acessibilidade → Efeitos visuais → desligar animações: telas sem movimento, tudo funciona.
7. Imprimir (Ctrl+P) um relatório: logo no topo, sem a barra; cabeçalho da tabela repete a cada página.
8. Auditor (só o administrador): barra com selo âmbar "AUDITOR" e filete âmbar; outro usuário continua recebendo 404.
9. Zoom 200% (Ctrl +): barra e ações continuam acessíveis; tabelas largas rolam dentro do bloco.

## Limitações conhecidas
- Capturas antes/depois feitas com dados sintéticos e API simulada (o ambiente de desenvolvimento não roda o servidor completo); a aceitação final é nas telas reais.
- O refino comum usa seletores de peso zero: onde a tela já tem estilo próprio, o da tela prevalece — de propósito, para não quebrar nada.
- Reestruturação tela a tela (cabeçalhos, filtros, painel de evidência) fica para as próximas versões, uma tela por vez com captura antes/depois.
