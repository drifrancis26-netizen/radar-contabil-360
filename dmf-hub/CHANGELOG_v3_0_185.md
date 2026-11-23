# Saldovera v3.0.185 — O Saldovera volta sozinho se cair, e avisa

Base: v3.0.184. Decisão do Francis (23/11/2026): "faça o que achar que seja melhor para a aplicação". Motivo: de 20/11 a 23/11 o Saldovera online ficou fora do ar sem ninguém saber (o vigia parou e só voltou quando alguém abriu o .bat), e o backup diário não rodou nesses dias.

- **Guarda agendada no Windows.** Tarefa "Saldovera online (guarda)" do próprio usuário (sem senha, sem administrador): no logon e a cada 5 minutos confere se o Saldovera responde. Se não responde e o vigia não está rodando, abre o ABRIR_SALDOVERA_ONLINE.bat minimizado. Roda sem janela, também na bateria. Substitui o atalho da pasta Inicializar (os dois juntos abririam dois vigias).
- **O vigia liga a guarda sozinho** ao começar (Windows, fora do OneDrive). Para não usar: REMOVER_INICIO_AUTOMATICO.bat (cria atualizacao/sem_inicio_automatico.txt). INICIAR_COM_WINDOWS.bat religa.
- **Um vigia só por instalação** (trava em atualizacao/vigia.trava). A guarda usa a mesma trava para saber se o vigia está vivo.
- **Ctrl+C é respeitado.** Vigia parado de propósito não é reaberto até o computador reiniciar.
- **Registro de quedas.** O vigia grava um pulso a cada 30 s; ao abrir, se o último pulso ficou velho, anota em atualizacao/quedas.jsonl de quando até quando e a causa provável (computador reiniciou, janela fechada, Ctrl+C).
- **Aviso por e-mail.** Ao subir, o servidor manda aos administradores ativos um e-mail sobre cada queda de 10 minutos ou mais dos últimos 7 dias (se o e-mail de envio estiver configurado em Usuários). Cada queda é avisada uma vez; falha de envio tenta de novo na próxima subida.
- **Tela Usuários › Atualizações** mostra se o início automático está ligado e as últimas quedas.
- Limite conhecido: a guarda roda depois que o usuário entra no Windows. Com o computador reiniciado e ninguém logado, o Saldovera só volta no logon (ligue o logon automático do Windows no computador servidor, ou deixe-o sem reiniciar sozinho).
- Nada mexe no banco nem em lançamentos. Só biblioteca padrão do Python.
- Teste: integrated_tests/test_continuidade_v3185.py.
