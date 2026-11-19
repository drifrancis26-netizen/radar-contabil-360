# Saldovera v3.0.180 — SIEG automático diário, vigia mais rápido, painel de recusas e leitores de extrato menos rígidos

Base: v3.0.179. Origem: pedidos do Francis em 19/11/2026.

- **Buscar no SIEG sozinho, todo dia.** No diálogo do SIEG, "Busca automática diária": o administrador escolhe "Buscar desde" e liga na empresa (ou em todas as empresas do escritório de uma vez). O Saldovera busca o que falta, um mês por vez, e depois uma vez por dia, repetindo os 3 últimos dias para pegar nota que chegou atrasada ao SIEG. Nota repetida não duplica. Usa a chave do escritório da empresa e o mesmo limite de 2 pedidos por minuto (uma chamada ao SIEG por vez no servidor). Erro de chave espera 12 h; outro erro, 1 h. Nada é lançado. Só roda com o Saldovera aberto.
- **Vigia instala só a versão mais nova.** Com vários pacotes na pasta, instala o de versão mais alta e arquiva os outros (SUBSTITUIDO_), sem reiniciar uma vez por pacote.
- **Usuários › Importações recusadas.** Recusas dos últimos 30 dias por causa (com o que fazer), por empresa e por pessoa, e as últimas recusas.
- **Cópias de arquivos recusados apagadas em 30 dias.** Os arquivos guardados para diagnóstico (extratos, SPED, Razão) não ficam mais sem prazo; o registro de recusas fica limitado a 2 MB.
- **Só o saldo bloqueia, em mais bancos.** Banco do Brasil, Banco do Nordeste, Santander (internet banking), CAIXA, Safra e XP: linha não entendida, texto solto, lançamento zerado, sinal de Pix e data fora do período viram ATENÇÃO na prévia quando o saldo fecha. Sem saldo para conferir, continua bloqueando.
- **Arquivos com acentuação do DOS.** CSV e TXT exportados em cp850 (o byte 0x90 do "É") passam a ser lidos.
- **Bens do imobilizado também pelo MV.** Nota que só existe no relatório de notas do MV (sem XML) entra no arquivo PMBEM, com os produtos do relatório "Entradas de Produtos" quando importado. A nota que tem XML continua só pelo XML. A marcação de "já gerado" passou a usar a chave da nota (NF de mesmo número de fornecedores diferentes não colide).
- **Botões no padrão.** "Copiar pedido de documentos" (Início), botões do SIEG, dos Bens e de Contas novas com o estilo das outras telas.
