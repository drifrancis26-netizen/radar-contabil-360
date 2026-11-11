# v3.0.71 — leitura mais rápida e à prova de engano + Controladoria completa

## Leitura (financeiro e bancos)
- Contas a pagar em PDF: caminho rápido (pypdfium) reconhecido já na 1ª página — de 4–9 s para ~1,3 s por arquivo; mesmo resultado do leitor antigo (conferido linha a linha).
- Arquivo no lugar errado (extrato no financeiro, financeiro no extrato, folha, razão, diário, notas): erro `tipo_errado` com o tipo detectado; na Conciliação o arquivo é levado sozinho uma vez para o campo certo, com aviso. Folha por centro de custo oferece ir para Controladoria › Fontes.
- Relatório financeiro do MV e folha por centro de custo agora identificados na triagem.
- OFX com valor no formato brasileiro ("-1.234,56") lido; TRNAMT inválido bloqueia com mensagem clara; OFX no campo do financeiro é redirecionado.
- PDF escaneado: código `ocr` (revisão), sem tentar adivinhar.
- Zip dentro de zip (um nível) aberto no "Importar arquivos do mês"; zip de financeiro que não é contas a pagar orienta a usar a importação do mês.
- Lote: identificação com prazo (240 s) e botão Cancelar que interrompe o envio em andamento.
- Bateria universal: 84/84 fixtures aprovadas antes e depois. Nenhuma prova (saldo anterior + lançamentos = saldo impresso, totais) foi afrouxada.

## Controladoria
- Encargos patronais e provisões ESTIMADOS por percentual da empresa (INSS, RAT/FAP, terceiros, férias + 1/3, 13º, opcional encargos sobre provisões). Sem percentual, nada é estimado. Base: proventos que entram no custo, por empregado e centro.
- Folha no balancete gerencial: contas de débito e crédito por natureza (Fontes › Encargos e contas da folha). Só entra o que tem as duas contas, analíticas e do plano da empresa; o resto aparece como "fora do balancete" com valor. Se a folha já vem pela integração da Domínio, deixar em branco evita contar duas vezes.
- Orçado × realizado por centro de custo (folha e compras do MV): aba Orçamento, copiar de outro mês, "+ centro sem realizado", cartão no Painel. "25.000" é lido como vinte e cinco mil.
- Hospital ↔ Controladoria: link "Controladoria ao vivo" no painel do hospital e aviso na Controladoria quando a empresa tem o painel do hospital. O painel do hospital continua sendo a fotografia do pacote SoulMV (meses fixos do pacote); a Controladoria mostra o que está importado agora — nada é copiado entre os dois.

## Testes
- integrated_tests/test_leitura_v371.py, integrated_tests/test_controladoria_v371.py.
- Suíte: 463 passaram; as 5 falhas e 70 erros de coleta são do ambiente (preexistentes).
