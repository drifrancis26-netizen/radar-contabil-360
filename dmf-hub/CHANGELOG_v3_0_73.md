# v3.0.73 — Diagnóstico de importações com erro e de quedas do servidor

- Todo envio de arquivo que termina em erro (4xx/5xx, ou 200 com "erro" como no lote/identificar) fica registrado em
  `<dados>/diagnostico/erros_importacao.jsonl` (quando, usuário, empresa, rota, arquivo, código, mensagem, tempo) e o
  envio é copiado para `diagnostico/arquivos/` (30 mais recentes, até 60 MB cada) para reproduzir o problema.
  Recusas de login/permissão (401/403) não entram. Nada sai do computador; a resposta ao usuário não muda.
- Queda nativa do Python (ex.: códigos 3221226356 e 3221226505 vistos hoje) grava o rastro das threads em
  `diagnostico/falhas_graves.log` (faulthandler).
