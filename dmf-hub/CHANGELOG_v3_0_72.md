# v3.0.72 — OpenAI (GPT) como provedor de IA e sugestão do mapa de colunas na importação

## Agentes → Conexão com a IA
- Novo provedor **OpenAI (GPT)**, pela Responses API (`POST /v1/responses`), com saída estruturada estrita
  (`text.format` = `json_schema`, `strict: true`) quando o agente pede um esquema. Modelo configurável; padrão
  `gpt-6-astra` (o recomendado na documentação de Structured Outputs em 10/11/2026).
- Chave: variável `OPENAI_API_KEY` do servidor ou arquivo próprio na pasta de dados (`ia/chave_openai`, separado da
  chave do Claude). Campo de escrita única: a API devolve só "configurada" (nem os últimos caracteres). Salvar só o
  modelo preserva a chave.
- Configurar e testar continuam só do administrador (rotas globais fora da lista do membro); a autorização por empresa
  é conferida em cada chamada. O teste de conexão envia uma frase sintética.
- Mensagens distintas: chave inválida, sem permissão, modelo indisponível, modelo sem saída estruturada, limite por
  minuto, sem crédito, falha de conexão, tempo excedido, recusa. O texto de erro do provedor não é repassado.
- Registro de uso: provedor, modelo, tamanhos, tokens, duração e `[código] mensagem fixa`. Nunca a chave nem o conteúdo.
- Claude, modelo local e IA desligada: sem mudança de comportamento.

## Importação: "Tentar leitura com GPT"
- Com a OpenAI selecionada, o botão do erro de layout vira **Tentar leitura com GPT** e abre o assistente
  "Ensinar a ler este arquivo" com o bloco **Sugestão do GPT**. Com Claude/local o botão "Tentar com IA" segue no
  fluxo antigo (receita); o bloco de sugestão também aparece dentro do assistente para esses provedores.
- A tela mostra o trecho que será enviado (cabeçalho e até 14 linhas, CNPJ/CPF/conta escondidos conforme a empresa)
  antes de enviar. Rotas: `GET/POST /api/v21/company/{id}/ensinar/{sessao}/ia`.
- O GPT devolve só: número da linha de cabeçalho, um papel por coluna (lista fechada) e se o histórico continua abaixo.
  O servidor valida (linha dentro do trecho, quantidade de colunas, papéis únicos, data + valor). O texto do documento
  é tratado como dado.
- A sugestão entra editável no assistente; quem lê o arquivo inteiro e aplica as provas (saldo por linha, saldo
  inicial + movimentos = final, totais, identidade da empresa) é o leitor do Saldovera. Saldo divergente continua
  bloqueado; títulos em aberto/cancelados continuam fora.
- Falha da IA ou mapa inválido: mensagem no bloco, mapeamento manual e substituição do arquivo continuam disponíveis;
  o original da sessão não é alterado nem duplicado.

## Limites desta entrega
- "Importar arquivos do mês" ainda não recupera um documento individual do lote (não há Ensinar no lote). Isso depende da
  pendência persistente desenhada na análise de recuperação de leitura.
- PDF protegido, corrompido, de imagem, extrato incompleto e conta divergente não oferecem GPT: seguem com a ação de cada
  causa, como antes.

## Testes
- `integrated_tests/test_openai_mapa_v372.py` (28 casos, rede simulada).
- Dependem de chave real (homologação): Testar conexão com a OpenAI, acesso do projeto ao modelo configurado e a
  qualidade da sugestão em layouts reais (inclusive Gerente MAX Pirita XP e Da Feira Santander, não disponíveis aqui).
