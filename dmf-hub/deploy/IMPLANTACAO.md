# Saldovera — publicação em saldovera.com.br (plataforma para vários escritórios)

## Situação de hoje

O Saldovera **não está hospedado em lugar nenhum**: roda no Windows, em `127.0.0.1:8501`. O domínio `saldovera.com.br`
já está registrado no Registro.br. Para publicar falta:

1. contratar um servidor (VPS);
2. preencher o DNS no Registro.br com o IP **real** desse servidor;
3. instalar e configurar seguindo este guia.

## Endereços

| Endereço | O que abre | Acesso |
|---|---|---|
| `saldovera.com.br` | página comercial e formulário de demonstração | público |
| `www.saldovera.com.br` | redireciona (301) para `saldovera.com.br`, mantendo o caminho | público |
| `app.saldovera.com.br` | aplicação: login, convites, equipe, painel da plataforma e o Saldovera de cada escritório | só com login |

Sem login, ficam abertos só:

- a tela **Entrar** e as telas de convite, recuperação de senha e ativação (estas exigem o link recebido);
- os arquivos de estilo, imagens e scripts do programa (`/assets`), que não contêm dado de cliente.

Todo o resto exige sessão: telas, APIs, backups, originais e exportações.

## Arquitetura e custos

Tudo roda num servidor só:

- **Caddy:** cuida do HTTPS automático e do redirecionamento do `www`.
- **Portal:** cuida de login, permissões, painel, solicitações e auditoria. O banco central, mínimo, guarda só
  escritórios, identidades, convites, sessões e auditoria.
- **Um processo por escritório:** é o Saldovera de sempre, com **banco SQLite e pasta de arquivos próprios**
  (`/dados/escritorios/<id>/`). O portal escolhe o escritório pela sessão no banco central, nunca pelo que o navegador
  envia. O processo é ligado no primeiro acesso e desligado depois de 20 minutos sem uso.

Medido aqui:

- cada escritório em uso ocupa cerca de **95 MB de memória**; parado, não ocupa nada;
- um servidor de **4 GB** atende com folga 15 a 20 escritórios usando ao mesmo tempo, e mais escritórios cadastrados.

**Custos estimados**, sem nada contratado até você decidir (preços de 2026, que mudam; confira na hora):

| Item | Opção | Custo |
|---|---|---|
| Domínio | `saldovera.com.br` (Registro.br) | já pago |
| Servidor | Hostinger VPS **KVM 1** (1 vCPU, 4 GB, 50 GB NVMe, data center em São Paulo, backup semanal incluído) | promoção ~R$ 25–28/mês **pagando 12 ou 24 meses adiantado**; renovação ~R$ 48/mês |
| Servidor, se crescer | Hostinger **KVM 2** (2 vCPU, 8 GB, 100 GB) | promoção ~R$ 35–39/mês; renovação ~R$ 70/mês |
| Certificado HTTPS | Let's Encrypt (automático pelo Caddy) | grátis |
| E-mail (convites, recuperação, avisos) | Gmail com **senha de app** do `francis02work@gmail.com` | grátis (limite diário do Gmail, ~500 envios) |
| IA local (Ollama) | não recomendada nesse porte de servidor | — |

Limitações a conhecer:

- **Isolamento:** os escritórios ficam em processos, pastas e bancos separados, mas sob o mesmo usuário do sistema
  operacional, no mesmo servidor. Isso é isolamento de aplicação, não de máquina. Se um dia um cliente exigir servidor
  dedicado, a arquitetura permite separar.
- **Sem cópia fora do servidor:** o backup semanal da Hostinger e a cópia diária do Saldovera ficam com o mesmo
  provedor. Baixe o backup de cada escritório pelo painel com regularidade.
- **IA:** a IA local não roda bem nesse servidor. Para usar o Vero e o Analista com IA, configure a IA externa por
  escritório na tela Agentes (cobrada por uso).

## 1. DNS no Registro.br (depois de ter o IP do servidor)

Registro.br → `saldovera.com.br` → **DNS** → "Editar zona" (servidores DNS do Registro.br).

| Tipo | Nome | Valor |
|---|---|---|
| A | *(em branco: o próprio saldovera.com.br)* | o **IPv4** que o painel da Hostinger mostrar para o VPS |
| CNAME | www | saldovera.com.br |
| CNAME | app | saldovera.com.br |

- **Não apague** registros **MX** nem **TXT** (SPF/DKIM/DMARC) que já existam: eles são do e-mail. Hoje não foi
  possível consultar a zona daqui; confira no painel antes de salvar.
- Não crie **AAAA** (IPv6) a menos que o servidor tenha IPv6 configurado.
- Confira a propagação com `nslookup app.saldovera.com.br`: tem que responder o IP do VPS.

## 2. Instalar no servidor (Ubuntu 24.04)

```bash
ssh root@IP_DO_VPS
apt update && apt -y upgrade
curl -fsSL https://get.docker.com | sh
ufw allow OpenSSH && ufw allow 80 && ufw allow 443/tcp && ufw allow 443/udp && ufw --force enable
git clone -b melhoria/v300-plataforma https://github.com/drifrancis26-netizen/radar-contabil-360.git saldovera
cd saldovera/dmf-hub/deploy
cp .env.example .env && nano .env     # e-mail do certificado; SMTP opcional (veja abaixo)
docker compose build
```

**E-mail pelo Gmail:**

1. Ative a verificação em duas etapas na conta.
2. Crie uma "senha de app" em `myaccount.google.com/apppasswords`.
3. No `.env`, preencha:
   - `SMTP_HOST=smtp.gmail.com`
   - `SMTP_PORTA=587`
   - `SMTP_USUARIO=francis02work@gmail.com`
   - `SMTP_SENHA=<senha de app>`
   - `SMTP_REMETENTE=francis02work@gmail.com`

A senha fica só no `.env` do servidor, que nunca vai para o GitHub.

## 3. Escritório inicial (DMF) com os dados que estão no Windows

1. **No Windows**, com o Saldovera aberto, clique em **"Baixar backup de todas as empresas"**. Isso gera o
   `DMF_backup.zip`.
2. Envie o arquivo para o servidor: `scp DMF_backup.zip root@IP_DO_VPS:/root/`
3. **No servidor:**

```bash
docker compose run --rm saldovera python -m plataforma.cli escritorio "DMF Contabilidade"      # mostra o ID
docker compose run --rm -v /root/DMF_backup.zip:/tmp/b.zip:ro saldovera python -m plataforma.cli restaurar ID_MOSTRADO /tmp/b.zip
```

## 4. Seu acesso mestre (superadministrador)

```bash
docker compose run --rm saldovera python -m plataforma.cli superadmin francis02work@gmail.com "Francis"
docker compose run --rm saldovera python -m plataforma.cli vincular francis02work@gmail.com ID_DO_ESCRITORIO_DMF admin
```

- **Com SMTP configurado,** o link de ativação vai para o e-mail. Isso prova que a caixa é sua.
- **Sem SMTP,** acrescente `--mostrar-link` ao primeiro comando e o link aparece na tela.
- O link vale 30 minutos. Nele você cria a senha e liga o aplicativo autenticador (Google Authenticator,
  Microsoft Authenticator ou similar).
- Todo login seu pede o código do aplicativo.
- Ninguém vira superadministrador por se cadastrar com esse e-mail: o acesso mestre só nasce por esse comando, no
  servidor.

## 5. Subir e conferir

```bash
docker compose up -d
docker compose logs -f caddy      # espere "certificate obtained successfully" para os 3 endereços
```

Confira:

- `https://saldovera.com.br` abre a página comercial;
- `http://www.saldovera.com.br` leva para `https://saldovera.com.br`;
- `https://app.saldovera.com.br` abre a tela Entrar;
- entre com o acesso mestre: o painel da plataforma aparece e "Abrir meu escritório" mostra as empresas da DMF;
- envie uma solicitação de teste pelo formulário: ela aparece no painel, na aba Demonstrações.

## Dia a dia

- **Novo escritório:** no painel, "Cadastrar escritório" com o e-mail do administrador. O convite vai por e-mail ou
  aparece o link para você enviar. O escritório só entra depois que você clicar em **Aprovar**.
- **Suspender** derruba na hora as sessões abertas do escritório. **Reativar** devolve o acesso com os dados intactos.
- **Suporte:**
  - "Acessar" pede o motivo e abre o escritório em modo **somente leitura**;
  - para alterar algo, use "Habilitar alterações" na faixa e informe o motivo;
  - tudo vai para a trilha de auditoria, e o administrador do escritório vê esses acessos na tela Equipe.
- **Backup e restauração por escritório:** pelo painel ("Backup" e "Restaurar"). Restaurar troca só a pasta daquele
  escritório e guarda o estado anterior ao lado.
- **Atualizar a versão:** `git pull && docker compose up -d --build`. Bancos e arquivos ficam no volume `dados`.
  A estrutura de cada banco é atualizada pelo próprio Saldovera quando o escritório é aberto.
- **Nunca rode** `docker compose down -v`: o `-v` apaga os dados.
