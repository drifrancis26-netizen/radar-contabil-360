# v3.0.74.1 — O vigia se atualiza sozinho

- Quando uma atualização traz um vigia novo, ele fecha o Saldovera e sai com código 99; o ABRIR_SALDOVERA_ONLINE.bat
  abre o vigia de novo (cerca de 10 s fora do ar). Antes, o vigia antigo continuava rodando até alguém reabrir a janela.
- Arquivo igual não é mais recopiado na atualização (o .bat em execução não muda debaixo do cmd).
- Esta versão precisa de UMA reabertura manual da janela do ABRIR_SALDOVERA_ONLINE.bat; depois, nunca mais.
