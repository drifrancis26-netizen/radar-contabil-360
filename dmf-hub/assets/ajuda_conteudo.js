/* Saldovera v3.0.1 — conteúdo da ajuda de tela ("?"). Uma entrada por tela (data-active da barra).
   Cada item: nome (como aparece na tela), texto (uma ou duas frases), sel (seletor CSS para "mostrar na tela"),
   abrir (seletor a clicar antes, se o controle estiver escondido) e quando (se o controle só aparece em certa situação).
   Use **negrito** no texto. Ao mudar uma tela, ajuste aqui. */
window.SV_AJUDA = {

  conciliar: {
    titulo: 'Conciliação e lançamentos',
    serve: 'Transforma o extrato do banco em **lançamentos contábeis prontos para o sistema contábil**. O Saldovera confronta o extrato com o relatório financeiro, sugere a contrapartida de cada movimento (cliente, fornecedor, regra, folha…) e você aprova. Só o que você aprova vai para o arquivo.',
    passos: [
      'Na primeira vez, faça a **Configuração da empresa**: plano de contas, contas bancárias, notas do sistema contábil e contrapartidas padrão.',
      'Escolha a **conta bancária** e o **mês**.',
      'Importe o **extrato** e o **relatório financeiro** do mês (ou use **Importar arquivos do mês** para vários de uma vez).',
      'Confira o **Fechamento**: saldo inicial + movimento tem de dar o saldo do banco.',
      'Na aba **Lançamentos**, revise as sugestões, escolha a conta do que ficou sem contrapartida e **aprove**.',
      'Baixe o **Arquivo contábil** e importe no sistema contábil.'
    ],
    regras: [
      'Nada é aprovado sozinho: toda sugestão (cliente, fornecedor, regra, memória, folha, sócio, IA) só entra no arquivo depois de **Aprovar**.',
      'Arquivo que não fecha com os próprios totais é **bloqueado** na importação: nada é gravado.',
      'Lançamento do financeiro que não aparece no extrato do banco **não pode ser exportado**.',
      'No **Desmembrar**, a soma das partes tem de ser igual ao valor do banco, ao centavo.'
    ],
    secoes: [
      { titulo: 'Topo da tela', itens: [
        { nome: 'Conta', sel: '#bankAccount', texto: 'Escolhe a conta bancária em que você está trabalhando. Extrato, financeiro e lançamentos abaixo são sempre desta conta.' },
        { nome: 'Configuração', sel: '#btnCfg', texto: 'Abre ou fecha a configuração da empresa (passos 1 a 7). Depois de pronta, ela fica recolhida.' }
      ] },
      { titulo: 'Contas do mês', texto: 'Visão de todas as contas bancárias da empresa no mês escolhido.', itens: [
        { nome: 'Mês', sel: '#ctMes', texto: 'Muda o mês mostrado nos cartões.' },
        { nome: 'Cartão da conta', sel: '.ct-card', texto: '**Fecha com o banco** (verde) = arquivo pronto; **Extrato + financeiro** = em andamento; diferença em destaque = algo não bate. Os números são: **total** de lançamentos, **com conta** (o motor achou a contrapartida) e **aprovados**. Clique para abrir a conta.' },
        { nome: 'Importar arquivos do mês', sel: 'label:has(#ctFiles)', texto: 'Solte de uma vez extratos e financeiros de várias contas: o Saldovera descobre de qual conta é cada arquivo e mostra antes de gravar.' },
        { nome: 'Recolher / Mostrar', sel: '#ctToggle', texto: 'Esconde os cartões para ganhar espaço.' }
      ] },
      { titulo: 'Arquivos do mês', itens: [
        { nome: 'Extrato bancário', sel: '#slot-bank', texto: 'PDF ou OFX do banco. A lista mostra os extratos já salvos; **Importar extrato** lê um novo e mostra uma prévia antes de salvar; **Excluir** apaga o escolhido.' },
        { nome: 'Relatório financeiro', sel: '#slot-finance', texto: 'Contas pagas e recebidas do sistema do cliente (Gerente MAX, MV, planilha…). É dele que vêm o nome da pessoa e a descrição de cada movimento.' },
        { nome: 'Não tenho o extrato: usar só o financeiro', sel: '#btnSoFin', quando: 'quando há financeiro e falta o extrato', texto: 'Trabalha só com o financeiro. Para provar que ele fecha com o banco, você informa o saldo final do banco.' },
        { nome: 'Avisos do leitor', sel: '#slot-bank details.more, #slot-finance details.more', quando: 'quando o leitor tem algo a dizer sobre o arquivo', texto: 'Observações da leitura do arquivo (linhas ignoradas, estornos, período). Vale abrir quando algo não bater.' }
      ] },
      { titulo: 'Fechamento do mês', itens: [
        { nome: 'Prova do arquivo', sel: '#closing', quando: 'depois de importar extrato e financeiro', texto: 'Saldo inicial + movimento do mês = saldo do banco. Se a diferença não for zero, o arquivo do sistema contábil não fecha.' },
        { nome: 'Barra colorida', sel: '#meter', quando: 'depois de importar extrato e financeiro', texto: 'Quanto do mês já tem contrapartida, por origem: transferência, cliente/fornecedor, regra ou memória, folha/sócio/IA, escolhida por você e sem contrapartida (cinza).' },
        { nome: 'Investigar a diferença', sel: '#btnInvestigar', quando: 'quando o extrato e o financeiro não fecham', texto: 'O agente compara financeiro e extrato e aponta data trocada, sinal invertido, valor digitado errado e lançamentos agrupados.' }
      ] },
      { titulo: 'Lançamentos', texto: 'Cada linha é um movimento do banco com a conta de débito e de crédito. Uma das contas é sempre a do banco.', itens: [
        { nome: 'Lançamentos / Pendências do confronto', sel: '#tabs', quando: 'depois de importar os arquivos', texto: '**Lançamentos** é onde você aprova. **Pendências do confronto** lista o que está só no banco ou só no financeiro, e os lotes do dia (vários pagamentos num débito só).' },
        { nome: 'Buscar', sel: '#search', quando: 'depois de importar os arquivos', texto: 'Filtra por descrição, pessoa ou valor.' },
        { nome: 'Filtros', sel: '[data-lf]', quando: 'na aba Lançamentos', texto: '**Sem contrapartida**: falta escolher a conta. **Confiança alta**: sugestões mais seguras. **Sugeridos a aprovar**: têm conta, faltam você aprovar. **Aprovados**: já vão para o arquivo.' },
        { nome: 'Agrupado / Linha a linha', sel: '[data-view]', quando: 'na aba Lançamentos', texto: '**Agrupado** junta movimentos parecidos (mesma pessoa ou histórico) para aprovar vários de uma vez. **Linha a linha** mostra um por um.' },
        { nome: 'Por quê', sel: 'td.why .tag', quando: 'na aba Lançamentos', texto: 'De onde veio a sugestão: Cliente, Fornecedor, Regra, Memória (você já aprovou igual antes), Transferência, Folha, Sócio, IA ou Sem contrapartida. Ao lado, a confiança.' },
        { nome: 'Campo Conta', sel: 'input[id^="ct"][data-acct]', quando: 'em lançamento sem contrapartida', texto: 'Digite o código reduzido ou o nome da conta e escolha na lista. **Enter** aprova. Se a conta foi criada no sistema contábil e não está no plano, a lista oferece incluí-la.' },
        { nome: 'Aprovar', sel: '[data-one], [data-save]', quando: 'em lançamento ainda não aprovado', texto: 'Aprova o lançamento com a conta mostrada. Depois de mudar a conta, o Saldovera oferece usar a mesma conta nos parecidos e criar uma regra.' },
        { nome: 'Desmembrar', sel: '[data-split]', quando: 'em lançamento ainda não aprovado', texto: 'Divide um movimento em várias contas, sempre contra o banco. Ex.: guia de 10.000 = 8.000 de INSS + 2.000 de IRRF. Só aprova quando a soma fecha com o banco.' },
        { nome: 'Desaprovar', sel: '[data-unapprove]', quando: 'em lançamento aprovado', texto: 'Tira o lançamento do arquivo e volta para a sugestão do motor.' },
        { nome: 'Aprovar todos com conta', sel: '#approveReady', quando: 'na aba Lançamentos', texto: 'Aprova de uma vez tudo deste filtro que já tem conta. Use depois de conferir as sugestões.' },
        { nome: 'Seleção e Preencher', sel: '#lpAll', quando: 'na aba Lançamentos', texto: 'Marque várias linhas para **Preencher** a mesma conta em todas, **Aprovar** ou **Desaprovar** juntas.' },
        { nome: 'Desfazer última aprovação', sel: '#undoLast, .kbd-hint', quando: 'logo depois de aprovar', texto: 'Volta a última aprovação (também com Ctrl+Z). Atalhos: ↑ ↓ andar, Espaço selecionar, A aprovar, C conta.' },
        { nome: 'Regras da empresa', sel: 'details.rules-box', quando: 'na aba Lançamentos', texto: 'Regras criadas ao aprovar ("TARIFA" → Despesas bancárias…). Valem para os próximos meses; dá para apagar aqui.' }
      ] },
      { titulo: 'Exportar e falar com o cliente', itens: [
        { nome: 'Arquivo contábil', sel: '[data-export="dominio"]', quando: 'na aba Lançamentos', texto: 'Baixa o TXT dos lançamentos aprovados no leiaute de importação do sistema contábil. Antes, pergunta o **usuário** que vai nos lotes: o padrão da empresa (GERENTE) ou o seu usuário do sistema contábil, para a auditoria saber quem lançou. Lançamento aprovado com alerta precisa ser revisto antes.' },
        { nome: 'Planilha dos aprovados (CSV)', sel: '[data-export="csv"]', quando: 'na aba Lançamentos', texto: 'Os mesmos lançamentos em planilha, para conferir ou arquivar.' },
        { nome: 'Planilha para o cliente', sel: '[data-export="pendencias"]', quando: 'quando há lançamentos sem contrapartida', texto: 'Gera um Excel com o que ficou sem contrapartida. O cliente preenche as colunas em amarelo e devolve.' },
        { nome: 'Importar resposta', sel: 'label:has(#clientReply)', quando: 'quando há lançamentos sem contrapartida', texto: 'Lê a planilha devolvida pelo cliente: a descrição dele aparece em cada lançamento. Você ainda escolhe a conta.' },
        { nome: 'Mensagem ao cliente', sel: '[data-ag="mensagem"]', quando: 'quando há lançamentos sem contrapartida', texto: 'Rascunho de mensagem pedindo ao cliente o que falta.' },
        { nome: 'Sugerir contas (IA) e Revisar', sel: '[data-ag="classificar"], [data-ag="revisar"]', quando: 'na aba Lançamentos, com IA configurada em Agentes', texto: '**Sugerir contas** pede à IA a conta dos grupos sem contrapartida (você aprova). **Revisar** aponta o que parece errado antes de exportar.' }
      ] },
      { titulo: 'Configuração da empresa', texto: 'Feita uma vez por empresa. Os passos concluídos ganham um ✓.', itens: [
        { nome: '1. Empresa', sel: '[data-step="empresa"]', abrir: '#btnCfg', texto: 'CNPJ, razão social e os dados do arquivo do sistema contábil (código da empresa no sistema contábil, usuário).' },
        { nome: '2. Plano de contas', sel: '[data-step="plano"]', abrir: '#btnCfg', texto: 'Importe o plano do sistema contábil (PDF, CSV ou XLSX), confira e salve. Só contas analíticas recebem lançamento.' },
        { nome: '3. Contas bancárias', sel: '[data-step="bancos"]', abrir: '#btnCfg', texto: 'Cada conta com banco, agência, número e o **código reduzido** da conta contábil do banco.' },
        { nome: '4. Notas do sistema contábil', sel: '[data-step="notas"]', abrir: '#btnCfg', texto: 'Acompanhamento de Entradas, Saídas e Serviços: é com eles que o motor sabe quem é cliente e quem é fornecedor. Pode ser o ano inteiro.' },
        { nome: '5. Contrapartidas padrão', sel: '[data-step="contas"]', abrir: '#btnCfg', texto: 'Conta de clientes, de fornecedores (única ou uma por pessoa) e a conta transitória para transferências entre contas da empresa.' },
        { nome: '6. Documentos adicionais', sel: '[data-step="folha"]', abrir: '#btnCfg', texto: 'Relatório de líquidos da folha: a saída do banco que bate com um funcionário ou com o total da folha recebe a sugestão "Folha".' },
        { nome: '7. Sócios', sel: '[data-step="socios"]', abrir: '#btnCfg', texto: 'PIX ou TED com um sócio vira sugestão "Sócio". Defina a conta de entrada e de saída de cada um.' }
      ] }
    ]
  },

  razao: {
    titulo: 'Conciliador de Razão',
    serve: 'Concilia uma conta do Razão do sistema contábil (clientes, fornecedores, adiantamentos, transitória): **débitos de um lado, créditos do outro**. O que sobra em aberto é a composição do saldo, que sai em Excel para conferir ou mandar ao cliente.',
    passos: [
      'No sistema contábil: **Relatórios › Contabilidade › Razão**, escolha a conta e o período e salve em PDF. Pode deixar **Totalizar por conta** e **Omitir coluna Saldo** marcados; só **não omita a coluna Saldo Exercício**: é com ela que a leitura é conferida linha a linha.',
      'Clique em **Importar Razão**. A leitura confere cada lançamento com o saldo do relatório; se não fechar, nada é gravado.',
      'O Saldovera concilia sozinho: **a mesma nota dos dois lados** ("nf 15" na venda e na baixa) quando a soma fecha, e o que tem **mesma data e mesmo valor**. Depois veja as **Sugestões** (mesmo valor em datas próximas).',
      'Para o resto, marque lançamentos dos dois lados e clique em **Conciliar**.',
      'O que ficar em aberto: anote a situação de cada um e baixe o **Excel em aberto**.'
    ],
    regras: [
      'Conciliação automática só com **mesma nota e mesma soma** dos dois lados, ou **mesma data e mesmo valor**; nota baixada em parte fica em aberto. O resto é sugestão ou escolha sua.',
      'Conciliar com diferença exige uma justificativa (desconto, juros, tarifa…).',
      'Nada aqui altera o sistema contábil: é conferência do saldo da conta.'
    ],
    secoes: [
      { titulo: 'Topo da tela', itens: [
        { nome: 'Conta', sel: '#selConta', quando: 'quando há mais de um Razão importado', texto: 'Troca entre as contas já importadas desta empresa.' },
        { nome: 'Importar Razão', sel: '#btnImport, #btnImport2', texto: 'Lê o PDF do Razão de uma conta. Reimportar a mesma conta com um período maior (mais meses) mantém o que já foi conciliado.' },
        { nome: 'Excel em aberto', sel: '#btnXlsx', quando: 'depois de importar um Razão', texto: 'Planilha com a composição do saldo: cada lançamento em aberto, com a anotação e a situação.' },
        { nome: 'Contas do balancete', sel: '#btnBalContas', texto: 'Lista as contas analíticas do balancete do mês para marcar a situação de cada uma: **pendente**, **em análise**, **conciliada** ou **não se aplica**, com observação e quem marcou. O Razão da conta aparece como evidência (quanto está conciliado e se o saldo confere), mas nada é marcado sozinho.' },
        { nome: 'Mais', sel: '#btnMore', quando: 'depois de importar um Razão', texto: '**Conciliar automáticos de novo**, **Desfazer conciliações automáticas**, **Marcar conta como revisada**, **Histórico desta conta** e **Excluir este Razão**.' }
      ] },
      { titulo: 'Resumo da conta', itens: [
        { nome: 'Saldo anterior, Débitos, Créditos, Saldo final', sel: '#nAnt', quando: 'depois de importar um Razão', texto: 'Os números do próprio relatório do sistema contábil.' },
        { nome: 'Saldo em aberto', sel: '#nOpen', quando: 'depois de importar um Razão', texto: 'O que ainda não foi conciliado: saldo anterior não abatido + débitos em aberto − créditos em aberto. Quando a conta está toda conciliada, é igual ao saldo final.' },
        { nome: 'Barra de andamento', sel: '.lh-prog', quando: 'depois de importar um Razão', texto: 'Quantos lançamentos já foram conciliados.' }
      ] },
      { titulo: 'Filtros e busca', itens: [
        { nome: 'Em aberto / Conciliados / Todos', sel: '#segShow', quando: 'depois de importar um Razão', texto: 'Escolhe o que aparece nas duas listas.' },
        { nome: 'Período e situação', sel: '#selMes, #selSit', quando: 'depois de importar um Razão', texto: 'Mostra só um mês, ou só os lançamentos com certa anotação (aguardando o cliente, em análise, ajustar no sistema contábil, justificado).' },
        { nome: 'Buscar nos dois lados', sel: '#q', quando: 'depois de importar um Razão', texto: 'Palavras do histórico, número ou valor. **1.500,00** acha o valor exato; **1500** acha de 1.500,00 a 1.500,99; **>5000**, **<100** e **1000-2000** são faixas. Atalho: tecla **/**.' },
        { nome: 'Busca de cada lado', sel: '#qD, #qC', quando: 'depois de importar um Razão', texto: 'A mesma busca, só nos débitos ou só nos créditos.' },
        { nome: 'Por pessoa', sel: '#btnPes', quando: 'depois de importar um Razão', texto: 'Saldo em aberto agrupado por cliente ou fornecedor (lido do histórico), com a idade. Clique numa pessoa para filtrar.' },
        { nome: 'Sugestões', sel: '#btnSug', quando: 'quando há pares de mesmo valor em datas próximas', texto: 'Pares de mesmo valor em datas próximas. Já vêm marcados os mais seguros (mesma data ou mesmo nome no histórico); confira e concilie de uma vez.' },
        { nome: 'Compacto', sel: '#btnDens', quando: 'depois de importar um Razão', texto: 'Uma linha por lançamento: cabe quase o dobro na tela. Fica lembrado neste computador.' }
      ] },
      { titulo: 'Conciliar', itens: [
        { nome: 'Listas de débitos e créditos', sel: '#listD', quando: 'depois de importar um Razão', texto: 'Clique para marcar; **Shift** + clique marca um intervalo. Ao marcar de um lado, o valor igual do outro lado fica destacado em amarelo.' },
        { nome: 'Selecionar visíveis', sel: '[data-all]', quando: 'depois de importar um Razão', texto: 'Marca tudo o que o filtro está mostrando daquele lado.' },
        { nome: 'Saldo anterior', sel: '.row.ant', quando: 'quando o Razão começa com saldo', texto: 'Linha do saldo que veio do período anterior. Marque-a junto com lançamentos do outro lado para abater.' },
        { nome: 'Barra de seleção', sel: '#tray', quando: 'quando há lançamentos marcados', texto: 'Soma dos débitos e dos créditos marcados e a diferença. **Conciliar** junta os dois lados (Enter); com diferença, pede a justificativa. **Limpar** desmarca (Esc).' },
        { nome: 'Procurar combinação', sel: '#btnComb', quando: 'quando há lançamentos marcados de um lado só', texto: 'Marcou um lado só? O Saldovera procura do outro lado os lançamentos que somam o mesmo valor (ex.: 1.000 + 500 contra 1.500).' },
        { nome: 'Lançamento conciliado', sel: '.row.done', quando: 'com "Conciliados" ou "Todos"', texto: 'Clique para ver com quem foi conciliado e, se preciso, **Desfazer conciliação**.' },
        { nome: 'Anotar', sel: 'button.ann', quando: 'em lançamento em aberto (passe o mouse no valor)', texto: 'Situação (aguardando o cliente, em análise, ajustar no sistema contábil, justificado) e uma observação. Sai no Excel em aberto.' }
      ] }
    ]
  },
  provisao: {
    titulo: 'Provisões (SPED Fiscal e notas de entrada do MV)',
    serve: 'Para quando o fiscal é feito em outra unidade e o sistema contábil da contabilidade não enxerga o módulo fiscal: lê o **SPED Fiscal (.txt)** e gera os lançamentos de **entradas, saídas e ICMS** no TXT do sistema contábil.',
    passos: [
      'Clique em **Importar SPED (.txt)**. O recibo **.REC** não serve: ele não traz as notas.',
      'Abra **Contas padrão**: conta de fornecedores, conta de clientes/caixa e a data das entradas (entrada ou emissão).',
      'Clique em cada CFOP da lista: **Provisionar** (com a conta) ou **Não lançar**, e como lançar: documento a documento, por dia ou no mês.',
      'Em **ICMS**, informe ICMS s/ vendas e ICMS a recolher para lançar o ICMS das saídas e os ajustes da apuração.',
      'Quando o rodapé mostrar tudo conferido, clique em **Gerar TXT do sistema contábil**.'
    ],
    regras: [
      'O arquivo é conferido inteiro e cada nota precisa fechar com a soma dos CFOPs; se não fechar, nada é importado.',
      'O CNPJ do SPED precisa ser o da empresa aberta.',
      'Nada é lançado sem a sua regra: CFOP sem regra ou conta inexistente no plano trava o TXT.',
      'Período fechado no sistema contábil recusa o lançamento: confira a data antes de importar.'
    ],
    secoes: [
      { titulo: 'Tela', itens: [
        { nome: 'SPED importado', sel: '#selArq', quando: 'com mais de um SPED importado', texto: 'Troca entre os meses já importados desta empresa.' },
        { nome: 'Lista de CFOPs', sel: '#lista', quando: 'depois de importar um SPED', texto: 'Entradas, saídas e ICMS, com a situação de cada um: **Provisionar**, **Não lançar** ou **Definir regra**.' },
        { nome: 'Regra, documentos e lançamentos', sel: '#det', quando: 'depois de importar um SPED', texto: 'A regra do CFOP escolhido e, embaixo, os documentos e os lançamentos. **Ajustar** num documento lança só ele com outras contas, ou não o lança.' },
        { nome: 'Rodapé de conferência', sel: '#foot', quando: 'depois de importar um SPED', texto: 'Provisionado + não lançado = total das notas, e o ICMS lançado contra o ICMS a recolher.' },
        { nome: 'Excel de conferência', sel: '#btnXlsx', quando: 'depois de importar um SPED', texto: 'Todos os lançamentos, os documentos do SPED e a conferência.' }
      ] }
    ]
  },

  radar: {
    titulo: 'Radar 360',
    serve: 'Lê o **Balancete** da empresa e mostra a DRE mês a mês, variações, patrimônio e índices financeiros, prontos para apresentar ao cliente.',
    passos: [
      'Importe o Balancete do sistema contábil (PDF) do período.',
      'Veja os alertas de cada conta e a evolução mês a mês.',
      'Use os índices e os gráficos na conversa com o cliente.'
    ],
    regras: [
      'O Balancete é a fonte dos saldos: o Radar não altera nada na contabilidade.',
      'Alerta é ponto para revisar, não prova de erro. Contas redutoras e lucros/prejuízos acumulados têm tratamento próprio.'
    ]
  },

  demonstrativos: {
    titulo: 'Demonstrativos contábeis',
    serve: 'Monta a **DRE** e o **Balanço Patrimonial** a partir do Balancete escolhido (mês, trimestre ou ano), com análise vertical e horizontal, pronta para assinar.',
    passos: [
      'Escolha o Balancete em **Balancetes**.',
      'Escolha o modelo da DRE (atual ou CPC 51) e o nível de detalhe.',
      'Confira em que linha cada conta caiu e reclassifique se precisar.',
      'Clique em **Imprimir ou salvar PDF**, ou baixe o **Excel**.'
    ],
    regras: ['Os valores vêm do Balancete importado; a reclassificação muda só a apresentação, não a contabilidade.']
  },

  apuracao: {
    titulo: 'Apuração IRPJ e CSLL',
    serve: 'Estimativa do **Lucro Real** pelo resultado do período: adições, exclusões, compensação de prejuízo, adicional do IR e a memória de cálculo.',
    passos: [
      'Escolha o período e a forma de apuração (trimestral ou anual com estimativas).',
      'Informe adições, exclusões, compensação e deduções.',
      'Confira a memória de cálculo e o valor estimado.'
    ],
    regras: ['É uma estimativa para revisão: não substitui o LALUR/ECF entregues.']
  },

  fiscal: {
    titulo: 'Fiscal × Contábil',
    serve: 'Confronta o **resumo por acumulador** do fiscal com o **Comparativo de Movimento** da contabilidade e mostra onde os totais do período não batem.',
    passos: [
      'Importe o resumo fiscal e o Comparativo de Movimento do mesmo período.',
      'Veja as diferenças por acumulador e por conta.',
      'Investigue cada diferença no sistema contábil.'
    ],
    regras: ['A conferência é por total do período; diferença é ponto para investigar, não erro certo.']
  },

  ecd: {
    titulo: 'Auditoria da ECD',
    serve: 'Lê o **TXT da ECD** exportado pelo sistema contábil e confere as regras do leiaute antes do programa da Receita, cruzando com o Balancete e os extratos já importados.',
    passos: [
      'Exporte a ECD do sistema contábil e importe o TXT aqui.',
      'Veja os **erros** (o arquivo viola uma regra), os **alertas** (ponto que costuma virar problema) e o que **não foi verificado**.',
      'Corrija no sistema contábil e audite de novo.'
    ],
    regras: ['Nada é alterado no arquivo. Passar aqui não dispensa a validação oficial no PGE.']
  },

  calendario: {
    titulo: 'Calendário contábil',
    serve: 'Prazos de declarações e recolhimentos federais de cada empresa, calculados por regra (dia útil, feriados nacionais) e conforme o regime.',
    passos: [
      'Confira as obrigações de cada empresa e competência.',
      'Marque **entregue** ou **não se aplica**.',
      'Cadastre as obrigações estaduais e municipais, que variam por local.'
    ],
    regras: ['As datas seguem a legislação federal; prorrogações publicadas depois precisam ser ajustadas na competência.']
  },

  controle: {
    titulo: 'Controle de documentos',
    serve: 'Mostra, por competência, quem mandou a documentação do mês, quem mandou só parte e o que exatamente falta (cada banco, cada aplicação, cada financeiro), para cobrar o cliente.',
    passos: [
      'Cadastre as empresas da carteira e os documentos esperados de cada uma.',
      'Marque a situação de cada documento no mês: pendente, parcial, recebido, conferido ou não se aplica.',
      'Use a lista de pendências para cobrar os clientes.'
    ]
  },

  agentes: {
    titulo: 'Agentes',
    serve: 'Ajudantes do Saldovera: classificar o que ficou sem contrapartida, revisar antes de exportar, investigar diferenças, escrever a mensagem ao cliente e o parecer do Radar.',
    passos: [
      'Escolha se a inteligência artificial fica ligada e qual provedor usar.',
      'Ligue ou desligue a mascote Vero em **Mostrar mascote**.'
    ],
    regras: ['Sugestão de IA sempre passa pela sua aprovação. A revisão e a investigação de diferenças funcionam também sem IA.']
  }

};
