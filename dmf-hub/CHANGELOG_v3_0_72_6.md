# v3.0.72.6 — Saldovera online mais rápido e atualização automática

- Banco em modo WAL (SQLite): quem lê não trava quem grava; vários usuários no modo online deixam de esperar uns pelos
  outros. Fica gravado no arquivo; cópias diárias e backup .zip já eram compatíveis.
- Vigia (`vigia_saldovera.py`, aberto pelo ABRIR_SALDOVERA_ONLINE.bat): reabre o Saldovera se ele cair; aplica a
  atualização colocada em `atualizacao\Saldovera_ATUAL.zip` quando o sistema fica 2 minutos sem uso (máx. 20 min de
  espera), guarda a versão anterior em `_anterior` e volta para ela sozinho se a nova não responder.
  `atualizacao\reiniciar.txt` reinicia; `atualizacao\status.json` e `vigia.log` mostram a situação.
- `/api/health` informa a versão e há quantos segundos ninguém usa o sistema.
- ABRIR_SALDOVERA*.bat avisam quando a instalação está dentro do OneDrive (causa de lentidão).
- Testado: atualização ok, atualização quebrada desfeita, reinício pedido.
