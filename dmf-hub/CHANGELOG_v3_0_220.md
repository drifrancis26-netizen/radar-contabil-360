# v3.0.220 — Melhorias do vigia, da provisão MV×XML e das regras Longevus

**Base:** Saldovera v3.0.219. Inclui todos os aprimoramentos anteriores e os CHANGELOGs
reconstituídos 158–159 e 205–217 (marcados como reconstituídos; não são os registros originais).

## Vigia e versão (M-1, M-2, M-9)

- **Fonte única de versão (M-1):** `versao.txt` na raiz da instalação, escrito pelo vigia
  (atomicamente, tmp + replace) só depois de confirmar `/api/health` com a versão no ar.
  `server._versao()` e `vigia.versao_atual()` leem `versao.txt` primeiro; sem ele, caem para
  o maior marcador `ATUALIZACAO_*` (legado, pré-220). Isso resolve a divergência 218 × 219
  vista em 08/12/2026 (status.json dizia 3.0.218 com os arquivos da 3.0.219 no ar).
- **Órfãos removidos (M-1):** ao aplicar, o vigia apaga os arquivos que a versão nova não
  traz mais (ex.: marcador `ATUALIZACAO_v3_0_218` esquecido). Nunca toca em `.venv`,
  `_anterior(_2)`, `atualizacao/` nem `versao.txt`.
- **Hash e anti-downgrade (M-2):** o vigia confere o SHA-256 do pacote, publicado no arquivo
  `.sha256` ao lado do ZIP (ex.: `Saldovera_v3.0.220.zip.sha256` — copie os dois arquivos).
  Pacote com hash divergente é recusado. Versão menor ou igual à atual é recusada, salvo
  `atualizacao/permitir_downgrade.txt`. O hash aplicado é registrado em `status.json`
  (`hash_zip`) e no `vigia.log`. Pacote sem `.sha256` ainda é aceito em modo de transição,
  com aviso no log.
- **Rollback e log (M-9):** duas gerações de rollback (`_anterior` e `_anterior2`);
  `vigia.log` rotaciona aos 512 KB (como `guarda.log`); `status()` sob trava; o pulso de
  30 s vai em `ultimo_pulso` — `atualizado_em` só muda quando há fato novo.

## Provisão MV × XML (M-5, M-7, M-11)

- **Falha restritiva (M-5):** se o relatório do MV não puder ser lido, a NFS-e/CT-e sem par
  **não entra** na provisão (antes, entrava pelo XML como se o mês não tivesse notas de
  serviço). A nota fica fora, com o motivo "Não foi possível ler o relatório do MV" e
  aviso na tela. A leitura por relatório agora registra o erro em vez de abortar a tela.
- **Pareamento por CNPJ (M-7):** a mesma nota é encontrada também por número + CNPJ do
  fornecedor, quando o CNPJ está nos dois lados; colisões de (número, palavra) e
  (número, total) são registradas em `indice_mv.colisoes` em vez de sobrescritas em
  silêncio. A 1ª palavra do fornecedor vale com qualquer tamanho — antes, palavra com
  menos de 3 letras virava `''` e colidia com todas as outras nessa situação.
- **XLSX do MV (M-11):** o valor vai como `Decimal` (2 casas), não mais `float()`.

## Pendências e plano de contas (M-4, M-6)

- **Conta de pendências por empresa (M-4):** a conta não é mais `909` fixa. Sem configuração,
  a Rede Longevus (CNPJ 56.228.293/0001-13) usa **1180** e as demais usam **909**.
  Configurável em `GET/POST /api/v11/company/{empresa}/motor/pendencias-conta`.
  O Razão importado precisa ser da conta da empresa; o fluxo 909 não se aplica à Longevus.
  Os arquivos exportados passam a se chamar `PENDENCIAS_<conta>_<cnpj>_<mes>.txt`.
- **Avisos Longevus (M-6):** ao criar conta nova, a Longevus recebe avisos (não bloqueiam):
  conferir a máscara do grupo `2.1.3.01.*`; uma conta de passivo por fornecedor (avisa se
  já existe passivo com a mesma descrição); pessoas físicas e adiantamentos em `2.1.1.03.02`.

## Testes e cadeia de suprimento (M-8, M-10)

- **Testes (M-8):** a suíte completa agora acompanha o ZIP (`integrated_tests/`): 17 testes,
  incluindo o teste HTTP da rota nova `GET /api/v22/company/{cid}/notas-xml/fora?mes=AAAA-MM`
  (TestClient) e testes das melhorias v3.0.220 (M-4, M-5, M-6, M-7, M-11, M-1/M-2).
  Rodar: `python -m pytest -q integrated_tests`.
- **Cadeia de suprimento (M-10):** `online_v301.py` confere o SHA-256 do `cloudflared.exe`
  (registrado em `cloudflared.sha256` na pasta de dados, ou `SALDOVERA_CLOUDFLARED_SHA256`);
  hash divergente recusa o download. `verificar_dependencias.py` confere os 8 módulos do
  `requirements.txt`; as versões exatas validadas estão em `requirements-lock.txt`.

## Versionamento e documentação (M-3, M-12)

- **M-3:** código 205–219 versionado na branch `melhoria/v3220-melhorias` do repositório
  `drifrancis26-netizen/radar-contabil-360` (sem merge na `main`); CHANGELOGs 158–159 e
  205–217 reconstituídos a partir das notas `ATUALIZACAO_*` da instalação e dos ZIPs em
  `aplicados/`, marcados como reconstituídos. Sem `.env`, SQLite ou dados de clientes.
- **M-12:** registro datado 08/12/2026 acrescentado ao documento principal da Longevus no
  Drive ("00 LEIA PRIMEIRO · Rede Longevus no SaldoVera"), sem sobrescrever o original:
  v3.0.219, correção NFS-e/CT-e, divergência 218/219 e folha nov/2026.

## Testes

`python -m pytest -q integrated_tests` — **17 passed** (6 do encontro MV×XML v3.0.218/219,
9 das melhorias v3.0.220, 2 HTTP da rota `/notas-xml/fora`). Dados fictícios, SQLite em
memória/temporário; nenhum teste tocou na instalação viva nem em dados reais.
