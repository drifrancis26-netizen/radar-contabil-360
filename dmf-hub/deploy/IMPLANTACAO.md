# Saldovera em saldovera.com.br — implantação

Situação atual: o Saldovera **não está hospedado em lugar nenhum**. Ele roda no Windows, preso a `127.0.0.1:8501`,
sem login. Esta pasta contém o necessário para rodá-lo num servidor (VPS) com HTTPS, login obrigatório e
`www.saldovera.com.br` redirecionando para `saldovera.com.br`.

O que fica exposto na internet:

- **Sem login:** só a tela **Entrar**, os arquivos de estilo e imagens (`/assets`) e o teste de saúde (`/api/health`,
  que não traz dados).
- **Com login:** todo o resto — páginas, APIs, backups, originais. Sem sessão, a página leva à tela Entrar e a API
  responde 401.
- **Porta do Saldovera:** não é publicada. Só o Caddy (portas 80 e 443) aceita conexões.

## 1. Contratar o servidor (você decide e paga)

Requisito mínimo: Linux (Ubuntu 24.04), 1 vCPU, **4 GB de RAM**, 40 GB de disco, de preferência no Brasil (LGPD e
latência).

Sugestão: **Hostinger VPS KVM 1**, com data center em São Paulo, 1 vCPU, 4 GB, 50 GB NVMe e backup semanal incluído.
Confira os valores na hora de contratar: a promoção exige pagamento antecipado de 12 ou 24 meses e a renovação fica
bem mais cara. A IA local (Ollama) não roda bem nesse porte; no servidor, use a IA desligada ou a IA externa
(Claude, cobrada por uso).

Na contratação, escolha **Ubuntu 24.04 (sem painel)** e anote o **endereço IPv4** que o painel mostrar. Esse é o valor
que vai no DNS.

## 2. DNS no Registro.br (depois de ter o IP)

Registro.br → seus domínios → `saldovera.com.br` → **DNS** → editar zona. Use os servidores DNS do Registro.br, a
menos que já use outro provedor.

| Tipo | Nome | Valor |
|---|---|---|
| A | *(em branco — o próprio saldovera.com.br)* | IPv4 do VPS (ex.: o número que o painel da hospedagem mostrar) |
| CNAME | www | saldovera.com.br |

- **Não apague** registros **MX**, **TXT** (SPF/DKIM/DMARC) nem outros que já existam. Eles são do e-mail.
- Não crie **AAAA** (IPv6) agora, a menos que o servidor tenha IPv6 configurado e testado.
- A propagação leva de minutos a algumas horas. Confira com `nslookup saldovera.com.br`: tem que responder o IP do VPS.

## 3. Instalar no servidor

```bash
ssh root@IP_DO_VPS
apt update && apt -y upgrade
curl -fsSL https://get.docker.com | sh
ufw allow OpenSSH && ufw allow 80 && ufw allow 443/tcp && ufw allow 443/udp && ufw --force enable
git clone -b melhoria/v210-servidor-web https://github.com/drifrancis26-netizen/radar-contabil-360.git saldovera
cd saldovera/dmf-hub/deploy
cp .env.example .env && nano .env        # confira DOMINIO e coloque seu e-mail em ACME_EMAIL
docker compose build
```

Se o repositório for privado, o `git clone` vai pedir usuário e um *token* do GitHub. Use um token só de leitura.

## 4. Levar os dados do Windows (opcional, mas preserva tudo)

1. **No Windows**, com o Saldovera aberto, clique em **"Baixar backup de todas as empresas"** (rodapé da tela
   Empresas). Ou abra `http://127.0.0.1:8501/api/v5/backup`. O resultado é o arquivo `DMF_backup.zip`.
2. Envie o arquivo para o servidor: `scp DMF_backup.zip root@IP_DO_VPS:/root/`
3. **No servidor**, antes de subir o Saldovera:

```bash
docker compose run --rm -v /root/DMF_backup.zip:/tmp/backup.zip:ro saldovera \
  python backup_v1.py /tmp/backup.zip --servidor-fechado
```

O backup é conferido arquivo a arquivo (hash) e o banco passa pela checagem de integridade antes de entrar.

## 5. Criar o primeiro administrador (sempre depois da restauração)

```bash
docker compose run --rm saldovera python usuarios_v210.py criar-admin seu-email@dmf.com.br "Seu Nome"
```

O comando pede a senha sem mostrá-la, com mínimo de 10 caracteres. Os demais usuários você cria na tela
**Usuários e acessos**. Eles entram com uma senha provisória e criam a própria senha no primeiro acesso.

## 6. Subir

```bash
docker compose up -d
docker compose logs -f caddy        # espere "certificate obtained successfully" para saldovera.com.br e www
```

O certificado HTTPS só é emitido **depois** que o DNS do passo 2 estiver apontando para o servidor.

## 7. Conferir

- `https://saldovera.com.br` deve abrir a tela Entrar.
- `http://saldovera.com.br` e `https://www.saldovera.com.br/qualquer-coisa` devem levar para
  `https://saldovera.com.br/...`.
- Entre com o administrador e confira as empresas, a Conciliação e o Controle.

## Dia a dia

- **Atualizar:** `git pull && docker compose up -d --build`. Os dados ficam no volume `dados` e não são afetados.
- **Cópias:**
  - o Saldovera faz uma cópia diária do banco dentro do servidor e guarda 10;
  - o plano da Hostinger tem backup semanal;
  - baixe também o backup completo pela tela uma vez por semana e guarde fora do servidor.
- **Nunca rode** `docker compose down -v`: o `-v` apaga os dados.
