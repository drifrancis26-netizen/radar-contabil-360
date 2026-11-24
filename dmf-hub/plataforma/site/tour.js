/* Saldovera — tour das ferramentas: todas as ferramentas, agrupadas como no menu da aplicação (v3.0.192).
   Telas reais com dados fictícios (Horizonte Alimentos, Clínica Bem Viver, Exemplo Contabilidade). Marcas em pixels de uma tela 1600×900. */
(function () {
  'use strict';
  const T = '/_site/img/tour/';
  const FERRAMENTAS = [
 {
  "g": "Escritório",
  "id": "empresas",
  "nome": "Empresas",
  "sub": "A carteira do escritório",
  "rota": "",
  "ic": "<path d=\"M4 20V8l8-4 8 4v12M9 20v-6h6v6\"/>",
  "passos": [
   {
    "img": "empresas",
    "t": "Todas as empresas numa lista",
    "d": "Cada empresa com regime, andamento do fechamento e acesso direto. No topo, os avisos do escritório: quem já mandou os documentos do mês e os próximos prazos.",
    "m": [
     [
      228,
      88,
      544,
      104,
      "Avisos do escritório no topo: documentos e prazos"
     ],
     [
      494,
      588,
      411,
      55,
      "Cada empresa com regime e o andamento do fechamento"
     ]
    ]
   }
  ]
 },
 {
  "g": "Escritório",
  "id": "controle",
  "nome": "Controle de documentos",
  "sub": "Quem mandou e quem falta",
  "rota": "controle",
  "ic": "<rect x=\"4\" y=\"4\" width=\"16\" height=\"16\" rx=\"3\"/><path d=\"m8.5 12 2.5 2.5 4.5-5\"/>",
  "passos": [
   {
    "img": "controle",
    "t": "A carteira inteira no mês",
    "d": "Quantas empresas estão com a documentação completa, parcial, em atraso ou sem registro, e a lista de quem precisa ser cobrado, das mais atrasadas para as menos.",
    "m": [
     [
      311,
      307,
      312,
      99,
      "Quanto da carteira já mandou tudo"
     ],
     [
      282,
      567,
      785,
      333,
      "Quem cobrar primeiro"
     ]
    ]
   }
  ]
 },
 {
  "g": "Escritório",
  "id": "calendario",
  "nome": "Calendário contábil",
  "sub": "Prazos de cada empresa",
  "rota": "calendario",
  "ic": "<rect x=\"4\" y=\"5\" width=\"16\" height=\"15\" rx=\"2\"/><path d=\"M4 10h16M9 3v4M15 3v4\"/>",
  "passos": [
   {
    "img": "calendario",
    "t": "Os prazos do mês, por empresa",
    "d": "As obrigações calculadas pelo regime de cada empresa, com o que já foi entregue e o que está pendente no dia.",
    "m": [
     [
      632,
      573,
      120,
      108,
      "Obrigações do dia, por empresa"
     ]
    ]
   }
  ]
 },
 {
  "g": "Operação contábil",
  "id": "conciliacao",
  "nome": "Conciliação bancária",
  "sub": "Extrato × financeiro, com prova",
  "rota": "conciliar",
  "ic": "<path d=\"M7 7h11l-3-3M17 17H6l3 3\"/>",
  "passos": [
   {
    "img": "conc-topo",
    "t": "As contas do mês num relance",
    "d": "Cada conta bancária mostra se o extrato e o financeiro do mês chegaram, quantos movimentos já têm conta e quantos estão aprovados. O arquivo entra como veio do banco: PDF, OFX, CSV ou Excel.",
    "m": [
     [
      282,
      200,
      1284,
      285,
      "Situação de cada conta bancária do mês"
     ],
     [
      282,
      489,
      640,
      142,
      "Extrato e financeiro importados, com o período"
     ]
    ]
   },
   {
    "img": "conc-lista",
    "t": "Conta sugerida, com o motivo",
    "d": "Para cada movimento, o Saldovera sugere débito e crédito pela regra do escritório, pelas notas de clientes e fornecedores ou pela memória das decisões anteriores, e mostra por quê. Você aprova um por um ou em grupo.",
    "m": [
     [
      687,
      166,
      517,
      710,
      "Débito e crédito sugeridos"
     ],
     [
      1206,
      166,
      234,
      710,
      "O porquê: regra, cliente, fornecedor ou memória"
     ]
    ]
   },
   {
    "img": "arquivo",
    "t": "Arquivo só com o que foi aprovado",
    "d": "O arquivo de importação para o sistema contábil leva só os lançamentos aprovados, no período escolhido. A prova da conciliação é a do extrato: saldo inicial mais movimentos igual ao saldo final.",
    "m": [
     [
      559,
      428,
      482,
      229,
      "Só entram lançamentos aprovados, do período escolhido"
     ]
    ]
   }
  ]
 },
 {
  "g": "Operação contábil",
  "id": "provisoes",
  "nome": "Provisões",
  "sub": "XML de entrada e SPED",
  "rota": "provisao",
  "ic": "<path d=\"M9 4h6l4 4v12a1 1 0 0 1-1 1H6a1 1 0 0 1-1-1V5a1 1 0 0 1 1-1z\"/><path d=\"M14 4v5h5M8.5 14l2 2 4-4\"/>",
  "passos": [
   {
    "img": "prov-xml",
    "t": "As notas do mês, com o que falta",
    "d": "Importe o zip de XML: entram só as notas em que a empresa é a tomadora, as canceladas ficam de fora e as retenções são conferidas com o líquido. O próximo passo mostra quantas notas ainda precisam de conta.",
    "m": [
     [
      323,
      392,
      1043,
      71,
      "Próximo passo: notas que ainda precisam de conta"
     ]
    ]
   },
   {
    "img": "provisao",
    "t": "SPED vira lançamento",
    "d": "Entradas, saídas e ICMS do SPED Fiscal viram lançamentos para importar, com débito, crédito e histórico prontos.",
    "m": []
   }
  ]
 },
 {
  "g": "Operação contábil",
  "id": "fiscal",
  "nome": "Fiscal × Contábil",
  "sub": "Confronto por acumulador",
  "rota": "fiscal",
  "ic": "<path d=\"M4 7h7M4 12h7M4 17h7M15 8l2 2 4-4M15 16l5 0\"/>",
  "passos": [
   {
    "img": "fiscal",
    "t": "Fiscal e contábil, lado a lado",
    "d": "Importe o resumo por acumulador e o comparativo de movimento: o Saldovera confronta os dois pelas regras de cada empresa e aponta a diferença.",
    "m": [
     [
      1194,
      392,
      372,
      508,
      "Regras de confronto por empresa"
     ]
    ]
   }
  ]
 },
 {
  "g": "Fechamento",
  "id": "razao",
  "nome": "Conciliador de Razão",
  "sub": "Débitos × créditos",
  "rota": "razao",
  "ic": "<path d=\"M4 6h6M4 12h6M4 18h6M14 6h6M14 12h6M14 18h6\"/>",
  "passos": [
   {
    "img": "razao",
    "t": "O que ficou em aberto na conta",
    "d": "Importe o Razão em PDF ou Excel: o Saldovera separa débitos e créditos, junta os pares de mesmo valor e mostra o que ficou em aberto, com a composição do saldo.",
    "m": [
     [
      331,
      457,
      991,
      71,
      "Próximo passo: o que falta compor"
     ]
    ]
   }
  ]
 },
 {
  "g": "Fechamento",
  "id": "apuracao",
  "nome": "Apuração IRPJ e CSLL",
  "sub": "Lucro Real e Presumido",
  "rota": "apuracao",
  "ic": "<path d=\"M6 4h12v16H6zM9 8h6M9 12h2M13 12h2M9 16h2M13 16h2\"/>",
  "passos": [
   {
    "img": "apuracao",
    "t": "A apuração configurada por empresa",
    "d": "Trimestral ou anual com estimativas, alíquotas e presunções configuradas uma vez. A base vem do comparativo de movimento do período.",
    "m": [
     [
      282,
      180,
      1284,
      398,
      "Forma de apuração, alíquotas e presunção"
     ]
    ]
   }
  ]
 },
 {
  "g": "Fechamento",
  "id": "ecd",
  "nome": "Auditoria da ECD",
  "sub": "Antes do programa oficial",
  "rota": "ecd",
  "ic": "<path d=\"M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z\"/><path d=\"M14 3v5h5M9 14l2 2 4-4\"/>",
  "passos": [
   {
    "img": "ecd",
    "t": "Os erros antes do validador",
    "d": "O TXT da ECD é auditado antes de ir para o programa oficial: o que vai ser recusado, o que merece revisão e o cruzamento com o balancete importado.",
    "m": [
     [
      368,
      417,
      190,
      62,
      "O que o validador oficial vai recusar"
     ],
     [
      368,
      482,
      1112,
      99,
      "Cruzamento com o balancete importado"
     ]
    ]
   }
  ]
 },
 {
  "g": "Análises",
  "id": "radar",
  "nome": "Radar 360",
  "sub": "O balancete virou painel",
  "rota": "radar",
  "ic": "<circle cx=\"12\" cy=\"12\" r=\"8\"/><path d=\"M12 12 17 7M12 4v2M20 12h-2\"/>",
  "passos": [
   {
    "img": "radar",
    "t": "O período numa frase",
    "d": "Receita, lucro, resultado e caixa do período, lidos do balancete, com os pontos que precisam de revisão antes de apresentar ao cliente.",
    "m": [
     [
      282,
      196,
      1284,
      139,
      "O resumo do período em uma frase"
     ],
     [
      282,
      699,
      1284,
      201,
      "O que revisar antes de apresentar"
     ]
    ]
   },
   {
    "img": "radar-2",
    "t": "Da receita ao resultado",
    "d": "O caminho da receita bruta ao resultado em barras, e de onde veio a receita.",
    "m": [
     [
      282,
      337,
      746,
      427,
      "Da receita ao resultado, em barras"
     ]
    ]
   },
   {
    "img": "radar-3",
    "t": "Índices explicados",
    "d": "Patrimônio no início e no fim do período e os índices financeiros explicados em português, marcados em verde, âmbar ou vermelho.",
    "m": [
     [
      928,
      430,
      638,
      470,
      "Índices explicados em português"
     ]
    ]
   }
  ]
 },
 {
  "g": "Análises",
  "id": "controladoria",
  "nome": "Controladoria",
  "sub": "Grupos gerenciais e book",
  "rota": "controladoria",
  "ic": "<path d=\"M4 19h16M7 16V9M12 16V5M17 16v-4\"/>",
  "passos": [
   {
    "img": "contr-bala",
    "t": "O balancete em grupos gerenciais",
    "d": "Saldos e movimentos do balancete organizados em grupos gerenciais, com variações, resultado por grupo e o book de resultados para o cliente.",
    "m": [
     [
      1416,
      226,
      150,
      38,
      "Balancete conferido: débitos iguais a créditos"
     ],
     [
      282,
      574,
      321,
      326,
      "Grupos gerenciais montados a partir do plano"
     ]
    ]
   }
  ]
 },
 {
  "g": "Análises",
  "id": "demonstrativos",
  "nome": "Demonstrativos",
  "sub": "DRE e Balanço em PDF",
  "rota": "demonstrativos",
  "ic": "<path d=\"M5 20V10M12 20V4M19 20v-7\"/>",
  "passos": [
   {
    "img": "dre",
    "t": "DRE pronta para apresentar",
    "d": "A Demonstração do Resultado sai do balancete, no modelo do escritório, comparada com o período equivalente e conferida antes de imprimir.",
    "m": [
     [
      339,
      422,
      818,
      159,
      "DRE no modelo do escritório"
     ],
     [
      1283,
      688,
      264,
      70,
      "Conferida com o balancete antes de imprimir"
     ]
    ]
   },
   {
    "img": "balanco",
    "t": "Balanço que fecha",
    "d": "O Balanço Patrimonial com análise vertical e a conferência de que o ativo é igual ao passivo mais o patrimônio líquido.",
    "m": [
     [
      1283,
      659,
      264,
      90,
      "Ativo igual a passivo mais patrimônio líquido"
     ]
    ]
   }
  ]
 },
 {
  "g": "Consulta e apoio",
  "id": "vero",
  "nome": "Vero e busca",
  "sub": "Pergunte em português",
  "rota": "conciliar",
  "ic": "<path d=\"M21 12a8 8 0 0 1-11.6 7.1L4 20l1-4.6A8 8 0 1 1 21 12z\"/>",
  "passos": [
   {
    "img": "vero",
    "t": "Pergunte ao Vero",
    "d": "Pergunte sobre lançamentos, contas e notas da empresa. A resposta vem com os números e a fonte. Somente leitura: o Vero não altera nada.",
    "m": [
     [
      1433,
      159,
      142,
      48,
      "Pergunta em português"
     ],
     [
      1205,
      208,
      370,
      270,
      "Resposta com os números da empresa e a fonte"
     ]
    ]
   },
   {
    "img": "busca",
    "t": "Busca em todas as fontes",
    "d": "Ctrl+K procura um nome, valor ou nota no extrato, no financeiro, no Razão e nas notas, e leva direto à tela.",
    "m": []
   }
  ]
 },
 {
  "g": "Consulta e apoio",
  "id": "agentes",
  "nome": "Agentes",
  "sub": "IA opcional, sob controle",
  "rota": "agentes",
  "ic": "<circle cx=\"12\" cy=\"12\" r=\"3\"/><path d=\"M12 3v3M12 18v3M3 12h3M18 12h3M5.6 5.6l2.1 2.1M16.3 16.3l2.1 2.1M5.6 18.4l2.1-2.1M16.3 7.7l2.1-2.1\"/>",
  "passos": [
   {
    "img": "agentes",
    "t": "A IA é escolha do escritório",
    "d": "Os assistentes vêm desligados. O escritório decide se usa, qual usa e se os documentos e contas são escondidos antes de qualquer consulta.",
    "m": [
     [
      414,
      220,
      1020,
      253,
      "IA desligada por padrão; o escritório escolhe"
     ]
    ]
   }
  ]
 },
 {
  "g": "Saldovera Saúde",
  "id": "saude",
  "nome": "Saldovera Saúde",
  "sub": "Para clínicas e hospitais",
  "rota": "saude",
  "ic": "<path d=\"M12 20s-7-4.4-7-10a4 4 0 0 1 7-2.6A4 4 0 0 1 19 10c0 5.6-7 10-7 10z\"/><path d=\"M9 11h6M12 8v6\"/>",
  "passos": [
   {
    "img": "saude",
    "t": "Uma área própria para a saúde",
    "d": "Convênios, glosas, contas sem retorno, caixa projetado e o relatório do diretor, separados das ferramentas de contabilidade.",
    "m": []
   },
   {
    "img": "convenios",
    "t": "Convênios conferidos com o banco",
    "d": "Os demonstrativos de pagamento em XML do padrão TISS viram um resumo por operadora: apresentado, glosado, a receber e o que entrou no banco.",
    "m": [
     [
      282,
      470,
      1284,
      316,
      "Apresentado, glosado e a receber por operadora"
     ]
    ]
   }
  ]
 }
];

  const raiz = document.getElementById('tour');
  if (!raiz) return;
  const lista = raiz.querySelector('.tour-lista'), palco = raiz.querySelector('.tour-palco');
  const esc = s => String(s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  const svg = p => `<svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${p}</svg>`;
  const src = p => p.src || T + p.img + '.webp';

  lista.innerHTML = FERRAMENTAS.map((f, i) => (i === 0 || FERRAMENTAS[i - 1].g !== f.g ? `<span class="tour-grupo" role="presentation">${esc(f.g)}</span>` : '') + `<button type="button" role="tab" class="tour-item" id="tab-${f.id}" aria-controls="tour-painel" aria-selected="false" data-i="${i}" tabindex="-1">
    <span class="tour-ic">${svg(f.ic)}</span><span><b>${esc(f.nome)}</b><small>${esc(f.sub)}</small></span></button>`).join('');
  palco.innerHTML = `<div class="tour-txt" id="tour-painel" role="tabpanel" aria-live="polite">
      <div class="tour-nav"><span id="tourPasso"></span><div class="tour-pontos" id="tourPontos"></div>
        <button type="button" class="tour-seta" id="tourAnt" aria-label="Tela anterior">${svg('<path d="m15 6-6 6 6 6"/>')}</button>
        <button type="button" class="tour-seta" id="tourProx" aria-label="Próxima tela">${svg('<path d="m9 6 6 6-6 6"/>')}</button></div>
      <h3 id="tourTit"></h3><p id="tourDesc"></p><ol class="tour-legenda" id="tourLeg"></ol>
    </div>
    <div class="tour-tela">
      <div class="janela"><span></span><span></span><span></span><b id="tourUrl"></b></div>
      <button type="button" class="tour-img" id="tourAmpliar" aria-label="Ampliar a tela"><img id="tourImg" alt="" width="1600" height="900" loading="lazy" decoding="async"><span class="tour-marcas" id="tourMarcas"></span>
        <span class="tour-zoom" aria-hidden="true">${svg('<circle cx="11" cy="11" r="6"/><path d="m20 20-4.5-4.5M11 8v6M8 11h6"/>')}Ampliar</span></button>
    </div>`;
  const $ = id => document.getElementById(id);
  let fi = 0, pi = 0;

  // pré-carrega as telas da ferramenta escolhida para a troca ser instantânea
  const pre = f => f.passos.forEach(p => { const im = new Image(); im.src = src(p); });

  function mostrar(nf, np, foco) {
    fi = (nf + FERRAMENTAS.length) % FERRAMENTAS.length;
    const f = FERRAMENTAS[fi];
    pi = Math.max(0, Math.min(np, f.passos.length - 1));
    const p = f.passos[pi];
    lista.querySelectorAll('.tour-item').forEach((b, i) => { b.setAttribute('aria-selected', i === fi); b.tabIndex = i === fi ? 0 : -1; });
    if (foco) lista.querySelectorAll('.tour-item')[fi].focus();
    raiz.querySelector('.tour-tela').classList.remove('entra'); void raiz.offsetWidth; raiz.querySelector('.tour-tela').classList.add('entra');
    const img = $('tourImg'); img.src = src(p); img.alt = `${f.nome}: ${p.t} (dados fictícios)`;
    img.classList.toggle('alto', !!p.src);
    $('tourUrl').textContent = 'app.saldovera.com.br/' + f.rota;
    $('tourPasso').textContent = `Tela ${pi + 1} de ${f.passos.length}`;
    $('tourPontos').innerHTML = f.passos.map((q, i) => `<button type="button" aria-label="Tela ${i + 1}: ${esc(q.t)}" aria-current="${i === pi}" data-p="${i}"></button>`).join('');
    $('tourTit').textContent = p.t; $('tourDesc').textContent = p.d;
    $('tourMarcas').innerHTML = p.m.map(([x, y, w, h, r], i) =>
      `<span class="marca-t" data-m="${i}" style="left:${x / 16}%;top:${y / 9}%;width:${w / 16}%;height:${h / 9}%"><i>${i + 1}</i></span>`).join('');
    $('tourLeg').innerHTML = p.m.map(([, , , , r], i) => `<li data-m="${i}"><i>${i + 1}</i>${esc(r)}</li>`).join('');
    $('tourAnt').disabled = fi === 0 && pi === 0;
    $('tourProx').disabled = fi === FERRAMENTAS.length - 1 && pi === f.passos.length - 1;
    pre(f);
  }

  lista.addEventListener('click', e => { const b = e.target.closest('.tour-item'); if (b) mostrar(+b.dataset.i, 0); });
  lista.addEventListener('keydown', e => {
    const d = { ArrowDown: 1, ArrowRight: 1, ArrowUp: -1, ArrowLeft: -1 }[e.key];
    if (d) { e.preventDefault(); mostrar(fi + d, 0, true); }
  });
  $('tourPontos').addEventListener('click', e => { const b = e.target.closest('[data-p]'); if (b) mostrar(fi, +b.dataset.p); });
  // as setas seguem para a próxima ferramenta quando acabam as telas desta
  $('tourProx').addEventListener('click', () => { const f = FERRAMENTAS[fi]; pi < f.passos.length - 1 ? mostrar(fi, pi + 1) : mostrar(fi + 1, 0); });
  $('tourAnt').addEventListener('click', () => { pi > 0 ? mostrar(fi, pi - 1) : mostrar(fi - 1, FERRAMENTAS[(fi - 1 + FERRAMENTAS.length) % FERRAMENTAS.length].passos.length - 1); });
  // passar o mouse na legenda acende a marca na tela, e vice-versa
  const acender = (i, on) => raiz.querySelectorAll(`[data-m="${i}"]`).forEach(el => el.classList.toggle('acesa', on));
  ['tourLeg', 'tourMarcas'].forEach(id => {
    $(id).addEventListener('mouseover', e => { const el = e.target.closest('[data-m]'); if (el) acender(el.dataset.m, true); });
    $(id).addEventListener('mouseout', e => { const el = e.target.closest('[data-m]'); if (el) acender(el.dataset.m, false); });
  });

  // ampliar a tela
  const dlg = document.createElement('dialog');
  dlg.className = 'tour-dlg';
  dlg.innerHTML = `<button type="button" class="tour-fechar" aria-label="Fechar">${svg('<path d="M6 6l12 12M18 6 6 18"/>')}</button><figure><div class="tour-dlg-img"><img alt=""><span class="tour-marcas"></span></div><figcaption></figcaption></figure>`;
  document.body.appendChild(dlg);
  $('tourAmpliar').addEventListener('click', () => {
    const f = FERRAMENTAS[fi], p = f.passos[pi];
    const im = dlg.querySelector('img'); im.src = src(p); im.alt = $('tourImg').alt;
    dlg.querySelector('.tour-marcas').innerHTML = $('tourMarcas').innerHTML;
    dlg.querySelector('figcaption').textContent = `${f.nome} · ${p.t} · dados fictícios`;
    dlg.showModal();
  });
  dlg.addEventListener('click', e => { if (e.target === dlg || e.target.closest('.tour-fechar')) dlg.close(); });

  mostrar(0, 0);
})();
