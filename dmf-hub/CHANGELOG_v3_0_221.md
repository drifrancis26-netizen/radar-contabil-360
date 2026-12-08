# v3.0.221 — UI/UX mesclada à v3.0.220 + correção do versao.txt + hub Configurações

**Base:** Saldovera v3.0.220 (M-1 a M-12) + UI/UX v3.0.220 (listas a+b, Grupo 4 +
Configurações + Workspace, sobre a base v3.0.219). Aprovado por Rodrigo em 08/12/2026 às 13h25.
Nada foi aplicado na instalação viva.

## O que veio da UI/UX (85 arquivos alterados + 3 novos)

- **Camada unificada `sv_ui.css` / `sv_ui.js`** (novos, em `assets/`): foco único
  (anel `--ring`), botões, toast único (`SVToast`), confirmação (`SVConfirma` /
  `SVPergunta`), estados vazio/erro, abas, KPI e impressão. O `nav.js` injeta os dois
  por último, depois de `telas.css` → `refino.css` → `padrao.css`.
- **Tokens:** `dmf_ds.css` é a fonte dos tokens (`--ink`, `--muted`, `--line`,
  `--brand`, `--solid`, `--pos/--neg/--warn` + `-soft`/`-line`, `--campo-h: 36px`,
  `--fs-xs: 12px`, `--fs-2xl: 30px`, `--ring`). Removidos os `:root` de
  `workspace.css` / `v1.css` que sombreavam `--ink/--muted/--line/--indigo`.
  Nenhum texto de interface abaixo de 12px (`--fs-xs`); `--faint` nunca como cor
  de texto.
- **Telas:** Empresas, Usuários, Agentes, Normas, Início, Workspace, Entrar,
  Controle, Conciliação, Razão, Provisão, Fiscal, Controladoria, Portal, Radar,
  Demonstrativos, Carteira, Calendário, Apuração, ECD, Revisão, Cadastros, Saúde
  e Convênios — cabeçalho `.topline` + `h1.tl.sv-tl`, selos `.tag`, diálogos
  `.dialog`, interruptores `.switch`, campos com altura única de 36px e thead
  padrão (11,5px, maiúsculas, peso 600, `--muted`). Ver `DESIGN.md`.
- **Workspace migrado para o shell global (b6):** `workspace.html` agora carrega
  `shell.css` + `nav.js`, com `<div id="appbar" data-active="fiscal">`; a sidebar
  índigo `.side` foi removida e o menu lateral é o `.sv-lado` do shell. As seis
  seções ganharam abas `.ws-tabs` (Auditoria agora tem aba, antes só existia via
  hash). Preservados todos os IDs, funções, rotas e formulários. Ressalva:
  abrir `/workspace` sem nenhuma empresa salva agora redireciona para `/`
  (antes mostrava "Cadastre uma empresa"); o fluxo normal com `?c=` não muda.
- **Hub Configurações (b5):** `configuracoes.html` (novo) reúne atalhos para
  Usuários, Agentes/Vero, Configuração da empresa e Segurança/2FA, sem mover
  nenhuma tela.

## Correção do versao.txt (M-1, v3.0.221)

**Diagnóstico (verificado no código; instalação viva não tocada).** Depois de
aplicar a v3.0.220, `status.json` dizia 3.0.220 mas `versao.txt` não existia em
`Saldovera_v3.0.137/versao.txt` e o `vigia.log` ainda trazia
"Atualizado para 3.0.219". Causas, em ordem:

1. **O pacote v3.0.220 não trazia `versao.txt`.** O ZIP não continha o arquivo,
   então `copiar()` não tinha o que copiar.
2. **O vigia que aplicou a v3.0.220 era o da v3.0.219.** O `registrar_versao()`
   só existe no vigia novo; o vigia velho aplica o pacote, copia o vigia novo
   por cima e reinicia — mas o vigia novo só escreve `versao.txt` dentro de
   `atualizar()`, isto é, numa atualização *futura*. Na aplicação da 220,
   ninguém escreveu o arquivo.
3. **Leitura circular.** Mesmo com o vigia novo, `atualizar()` confiava em
   `/api/health`, mas o servidor lia `versao.txt` uma só vez, na importação
   (`_VERSAO`), antes de o vigia escrever o arquivo novo. Se existisse um
   `versao.txt` velho (3.0.219), o servidor responderia 3.0.219, o vigia
   registraria 3.0.219 e o log diria "Atualizado para 3.0.219" com os arquivos
   da 3.0.220 no ar. A linha "Atualizado para 3.0.219" vista no log é
   compatível com esse mecanismo (ou é o resto da aplicação anterior, já que
   o log não é limpo a cada versão); o fato verificado no código é que
   `versao.txt` nunca foi criado na aplicação da 220, pelos motivos 1 e 2.

**Correção (3 frentes, para que `versao.txt`, `status.json`, `/api/health` e
`vigia.log` batam):**

- O pacote **traz `versao.txt` na raiz** (`3.0.221`): ao copiar, o servidor já
  sobe respondendo a versão certa, mesmo que o vigia em execução ainda seja o
  velho. `remover_orfaos()` já excluía `versao.txt` da remoção.
- `server.py`: `/api/health` agora chama `_versao()` **a cada pedido**, em vez
  de devolver `_VERSAO` (lido na importação). `usuarios_v210.py`
  (`atualizacao_situacao`) também lê na hora, com fallback para `_VERSAO`.
- `vigia_saldovera.py`: em `atualizar()`, a versão no ar é a **do pacote**
  (nome do ZIP), não a respondida pelo servidor; divergência vira `ATENÇÃO`
  no log, sem sobrescrever a versão do pacote. Novo `reconciliar_versao()`,
  chamado no início do `main()`: se `versao.txt` falta (caso da instalação
  que aplicou a 220), deriva a versão do maior marcador `ATUALIZACAO_*` e
  registra — autocura para a instalação viva assim que a 221 subir.

**Caminho certo:** `C:\SALDOVERA\Saldovera_ATUAL\Saldovera_v3.0.137\versao.txt`
(raiz da instalação, ao lado de `server.py` — `RAIZ` no vigia e `ROOT` no
servidor são a pasta do próprio arquivo). Não fica em `atualizacao/`.

## Hub Configurações no menu e na rota (pendência da UI/UX, resolvida)

- `assets/nav.js`: entrada `['configuracoes', 'Configurações', '/configuracoes']`
  em `HOME` (tela do escritório, sem empresa), `configuracoes: 'Configurações'`
  em `SECAO` e ícone de engrenagem em `ICO`. O hub aparece no menu lateral
  ("Escritório") e na barra superior das telas do escritório.
- `server.py`: rota `GET /configuracoes` → `configuracoes.html` (antes: Not
  Found nas duas versões). `configuracoes.html` usa agora
  `data-active="configuracoes"` (antes, `"usuarios"`).

## Conflitos de merge (v3.0.220 × UI/UX v3.0.219) e resolução

As duas frentes partem da mesma base (v3.0.219). Arquivos em que só uma frente
mexeu foram tomados da frente que mexeu. Conflito real só houve nos 9 arquivos
abaixo, em que a UI/UX trazia a versão v3.0.219 original e a v3.0.220 trazia as
melhorias M-1..M-12: **ficou a versão v3.0.220, integral**, porque a UI/UX não
alterou lógica nesses arquivos (só os tinha copiados da base):

| Arquivo | Decisão |
|---|---|
| `contas_novas_v358.py` (M-6) | v3.0.220 (`_avisos_longevus`) |
| `notas_mv_v353.py` (M-7, M-11) | v3.0.220 (`Decimal`, pareamento por CNPJ, 1ª palavra qualquer tamanho) |
| `online_v301.py` (M-10) | v3.0.220 (SHA-256 do cloudflared) |
| `pendencias_909_v3211.py` (M-4) | v3.0.220 (conta 909/1180 por empresa) |
| `provisao_xml_v356.py` (M-5, M-7) | v3.0.220 (falha restritiva do MV, `_MV_ERROS`, colisões) |
| `server.py` (M-1) | v3.0.220 (`_versao()` lendo `versao.txt`) + correções v3.0.221 |
| `verificar_dependencias.py` (M-10) | v3.0.220 (8 módulos) |
| `vigia_saldovera.py` (M-1, M-2, M-9) | v3.0.220 + correções v3.0.221 |
| `requirements.txt` (M-10) | v3.0.220 (comentário do lock) |

Todo o resto (85 arquivos HTML/CSS/JS + `sv_ui.css`, `sv_ui.js`,
`configuracoes.html`) veio da UI/UX. Nenhum arquivo `.py` difere da v3.0.220
além de `server.py`, `vigia_saldovera.py` e `usuarios_v210.py` (correções
acima). Nenhum arquivo da v3.0.220 foi perdido: CHANGELOGs 158–159 e 205–220,
`ATUALIZACAO_v3_0_220_LEIA_PRIMEIRO.txt`, `requirements-lock.txt` e os testes
`test_v3220_*` estão todos na v3.0.221.

## Testes

`python -m pytest -q integrated_tests` — **22 passed** (17 da v3.0.220 + 5 novos
da v3.0.221: `versao.txt` presente com 3.0.221, `/api/health` lendo a versão na
hora, rota `/configuracoes` respondendo 200, `nav.js` com a entrada
Configurações e carregando `sv_ui`, `reconciliar_versao()` recriando
`versao.txt`). Dados fictícios; nenhum teste tocou na instalação viva nem em dados reais. `python -m compileall` nos arquivos
alterados — ok. Verificação de integração: tokens CSS conferidos (sem variável
sem definição nas camadas UI), `nav.js` injetando `sv_ui.css`/`sv_ui.js`.
