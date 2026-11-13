# Atualização segura 0.6

- Prefira o **pacote completo**. Não copie arquivos isolados sobre v0.5.x: mudou o frontend e foram adicionados novos módulos.
- Não exclua o HTML standalone antigo até exportar em Configurações seu backup JSON.
- Na primeira execução de 0.6 via `127.0.0.1`, importe o backup JSON se estava usando `file://`.
- Para refazer os testes: `TESTAR_WINDOWS.bat`. Para falhas de dependências: `DIAGNOSTICO_WINDOWS.bat`.
- Os arquivos do usuário são arquivados separadamente em `%LOCALAPPDATA%\DMF_Contabil_Hub`, e não dentro da pasta descompactada. Faça backup próprio regularmente.
