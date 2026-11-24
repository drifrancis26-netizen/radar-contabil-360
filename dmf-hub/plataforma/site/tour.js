/* Saldovera — tour das ferramentas: escolha a ferramenta, veja as telas passo a passo e os pontos marcados.
   Telas com dados fictícios (Horizonte Alimentos, Exemplo Contabilidade). Marcas em pixels de uma tela 1600×900. */
(function () {
  'use strict';
  const T = '/_site/img/tour/';
  const FERRAMENTAS = [
    { id: 'conciliacao', nome: 'Conciliação bancária', sub: 'Extrato × financeiro, com prova', rota: 'conciliacao',
      ic: '<path d="M7 7h11l-3-3M17 17H6l3 3"/>',
      passos: [
        { img: 'conc-topo', t: 'As contas do mês num relance',
          d: 'Cada conta bancária da empresa mostra se o extrato e o financeiro do mês chegaram, quantos movimentos foram reconhecidos e quantos já estão aprovados.',
          m: [[152, 251, 1296, 309, 'Situação de cada conta: extrato, financeiro, reconhecidos e aprovados']] },
        { img: 'conc-lista', t: 'Contrapartida sugerida, com o motivo',
          d: 'Para cada movimento do extrato, o Saldovera sugere débito e crédito pela regra do escritório, pelas notas de clientes e fornecedores do sistema contábil ou pela memória das decisões anteriores, e mostra por quê.',
          m: [[1080, 256, 262, 548, 'O porquê de cada sugestão: cliente, fornecedor, regra ou memória'], [1352, 256, 84, 548, 'Você aprova um por um ou em grupo']] },
        { img: 'conc-prova', t: 'A prova antes de exportar',
          d: 'Antes de gerar o arquivo de importação do sistema contábil, a prova mostra que o saldo inicial mais os lançamentos chega ao mesmo saldo do extrato. Nada é aprovado sozinho.',
          m: [[153, 120, 1294, 120, 'Saldo inicial + lançamentos = saldo do banco'], [166, 310, 710, 42, 'Aprovar, gerar o arquivo de importação ou a planilha']] },
        { img: 'painel-fechamento', t: 'O fechamento do mês vira um checklist',
          d: 'No painel da empresa, o Saldovera marca sozinho o que consegue conferir e deixa o resto para a equipe marcar, incluindo se o saldo do banco bate com o balancete.',
          m: [[818, 305, 537, 167, 'Saldo do banco confere com o balancete'], [962, 108, 230, 40, 'Quanto do fechamento já está pronto']] }
      ] },
    { id: 'provisoes', nome: 'Provisões por XML', sub: 'NFS-e, NF-e e CT-e do SIEG', rota: 'provisao',
      ic: '<path d="M9 4h6l4 4v12a1 1 0 0 1-1 1H6a1 1 0 0 1-1-1V5a1 1 0 0 1 1-1z"/><path d="M14 4v5h5M8.5 14l2 2 4-4"/>',
      passos: [
        { img: 'prov-servicos', t: 'As notas do mês, por fornecedor',
          d: 'Importe o zip de XML do SIEG: entram só as notas em que a empresa é a tomadora, as canceladas ficam de fora e as retenções são conferidas com o líquido. O Saldovera sugere a conta pelo que outros fornecedores do mesmo serviço já usam.',
          m: [[40, 246, 340, 646, 'Fornecedores com o tipo de serviço (LC 116) ou mercadoria'], [417, 414, 1122, 84, 'Conta sugerida, com o motivo: nada é gravado sem você'], [417, 562, 1122, 277, 'Mesmas contas para vários fornecedores do mesmo serviço, de uma vez']] },
        { img: 'prov-mercadorias', t: 'Mercadoria: CFOP e NCM em cada item',
          d: 'Na NF-e, o CFOP do fornecedor diz se há o que pagar: remessa, conserto e bonificação não viram provisão. O NCM de cada item permite classificar estoque, consumo e imobilizado, e o que passa de R$ 1.200 por unidade vem sinalizado.',
          m: [[512, 655, 132, 52, 'CFOP do fornecedor: venda, há o que pagar'], [427, 762, 1102, 129, 'Itens com NCM: a conta pode valer por NCM em todas as notas'], [669, 797, 127, 23, 'Possível imobilizado']] }
      ] },
    { id: 'leitura', nome: 'Leitura de extratos', sub: 'PDF, OFX, CSV e Excel', rota: 'conciliacao',
      ic: '<path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z"/><path d="M14 3v5h5M9 13h6M9 17h4"/>',
      passos: [
        { img: 'controle-gaveta', t: 'Solte o que o cliente mandou',
          d: 'Na gaveta da empresa, arraste os arquivos do mês. Extratos e financeiros reconhecidos entram direto na base da empresa e marcam o documento como recebido; o original fica guardado.',
          m: [[1103, 405, 475, 139, 'Arquivos do mês: reconhecidos e guardados']] },
        { src: '/_site/img/ensinar.webp', t: 'Layout novo? Ensine uma vez',
          d: 'O importador lê o arquivo pelo conteúdo, não pelo nome do banco. Se o layout for desconhecido, você mostra no próprio documento onde ficam data, histórico e valor. O modelo fica salvo e só é aceito se os saldos fecharem.',
          m: [] }
      ] },
    { id: 'controle', nome: 'Controle de documentos', sub: 'Quem mandou e quem falta', rota: 'controle',
      ic: '<rect x="4" y="4" width="16" height="16" rx="3"/><path d="m8.5 12 2.5 2.5 4.5-5"/>',
      passos: [
        { img: 'controle', t: 'A carteira inteira no mês',
          d: 'Quantas empresas estão com a documentação completa, parcial, em atraso ou sem registro, e a lista de quem precisa ser cobrado, das mais atrasadas para as menos.',
          m: [[100, 196, 1400, 136, 'Percentual da carteira com a documentação completa'], [100, 348, 1400, 116, 'Atrasadas, parciais e não recebidas'], [100, 608, 852, 292, 'Quem cobrar primeiro']] },
        { img: 'controle-equipes', t: 'Equipes e responsáveis',
          d: 'Organize o escritório em equipes, com supervisores e analistas. Cada empresa tem um responsável, e os filtros mostram a carteira de cada pessoa.',
          m: [[100, 277, 928, 348, 'Cada pessoa com a sua carteira de empresas']] }
      ] },
    { id: 'radar', nome: 'Radar 360', sub: 'O balancete virou painel', rota: 'radar',
      ic: '<circle cx="12" cy="12" r="8"/><path d="M12 12 17 7M12 4v2M20 12h-2"/>',
      passos: [
        { img: 'radar-topo', t: 'Os números que o cliente entende',
          d: 'Receita, lucro bruto, resultado e caixa do período, lidos do balancete, com a leitura automática apontando o que olhar primeiro.',
          m: [[100, 368, 1400, 138, 'Indicadores do período'], [121, 659, 669, 238, 'Leitura automática: o que revisar']] },
        { img: 'radar-indices', t: 'Índices com explicação',
          d: 'Liquidez e margens explicadas em português, comparadas com o início do período e marcadas em verde, âmbar ou vermelho.',
          m: [[818, 180, 674, 300, 'Faixa de cada índice: bom, atenção ou ruim']] },
        { img: 'radar-pontos', t: 'Pontos para revisar antes de apresentar',
          d: 'Contas com saldo de natureza invertida, concentrações e variações fortes aparecem em ordem de prioridade. São alertas para conferir, não erros por si só.',
          m: [[125, 656, 330, 123, 'Conta com saldo de natureza invertida']] }
      ] },
    { id: 'fiscal', nome: 'Fiscal × Contábil e ECD', sub: 'Confrontos e auditoria', rota: 'fiscal',
      ic: '<path d="M4 7h7M4 12h7M4 17h7M15 8l2 2 4-4M15 16l5 0"/>',
      passos: [
        { img: 'fiscal', t: 'Escrita fiscal contra a contabilidade',
          d: 'Compara os acumuladores da escrita fiscal com as contas contábeis e mostra o que está conciliado, divergente ou ausente, com as evidências para baixar.',
          m: [[145, 372, 926, 66, 'Grupo divergente e o valor da diferença']] },
        { img: 'ecd', t: 'Auditoria da ECD antes do PGE',
          d: 'Confere o arquivo da ECD antes do programa oficial: erros comprovados, alertas para revisão e o cruzamento com o balancete importado.',
          m: [[917, 157, 433, 165, 'Erros que o programa oficial apontaria'], [250, 532, 1100, 142, 'Cada erro com a regra que o comprova']] }
      ] },
    { id: 'razao', nome: 'Conciliador de Razão', sub: 'Débitos × créditos', rota: 'razao',
      ic: '<path d="M4 6h6M4 12h6M4 18h6M14 6h6M14 12h6M14 18h6"/>',
      passos: [
        { img: 'razao', t: 'Débitos de um lado, créditos do outro',
          d: 'Importe o Razão do sistema contábil e associe débitos e créditos por data e valor, com sugestões automáticas e seleção de vários contra vários.',
          m: [[61, 368, 1478, 532, 'Selecione dos dois lados para conciliar'], [1438, 192, 106, 34, 'Saldo em aberto da conta']] },
        { img: 'razao-pessoa', t: 'Saldo em aberto por pessoa',
          d: 'O saldo em aberto de cada cliente ou fornecedor, com a idade do saldo, para cobrar ou ajustar antes do fechamento.',
          m: [] }
      ] },
    { id: 'demonstrativos', nome: 'Demonstrativos', sub: 'DRE e Balanço em PDF', rota: 'demonstrativos',
      ic: '<path d="M5 20V10M12 20V4M19 20v-7"/>',
      passos: [
        { img: 'dre', t: 'DRE pronta a partir do balancete',
          d: 'Comparada com o mesmo período do ano anterior, com análise vertical e horizontal, e conferida contra o balancete antes de imprimir ou gerar PDF com o nome do escritório.',
          m: [[199, 340, 850, 560, 'Comparativo com análise vertical e horizontal'], [1160, 414, 320, 96, 'Confere com o balancete']] },
        { img: 'balanco', t: 'Balanço patrimonial',
          d: 'O Balanço sai do mesmo balancete, com o mesmo cuidado de conferência e o mesmo visual para entregar ao cliente.',
          m: [] }
      ] },
    { id: 'vero', nome: 'Vero e busca', sub: 'Pergunte em português', rota: 'conciliacao',
      ic: '<path d="M21 12a8 8 0 0 1-11.6 7.1L4 20l1-4.6A8 8 0 1 1 21 12z"/>',
      passos: [
        { img: 'vero-2', t: 'Pergunte ao Vero',
          d: 'O que falta conciliar? Quanto pagamos de tarifas? O Vero responde com os dados da empresa aberta, só para leitura, e mostra de onde veio cada número.',
          m: [[1145, 72, 438, 812, 'Resposta com os dados da empresa']] },
        { img: 'busca', t: 'Ache qualquer valor',
          d: 'Ctrl+K abre a busca: digite um valor, histórico ou número e encontre o lançamento nos dados importados da empresa.',
          m: [[390, 81, 820, 226, 'Busca por valor, histórico ou número']] },
        { img: 'agentes', t: 'IA opcional, sob o seu controle',
          d: 'A inteligência artificial vem desligada. O escritório escolhe se usa, qual provedor e quais empresas autoriza; o que a IA sugere só vale depois da aprovação de uma pessoa.',
          m: [[296, 518, 1008, 245, 'Desligada, nuvem ou modelo local']] }
      ] },
    { id: 'mais', nome: 'Calendário e Lucro Real', sub: 'Prazos e apuração', rota: 'calendario',
      ic: '<rect x="4" y="5" width="16" height="15" rx="2"/><path d="M4 10h16M9 3v4M15 3v4"/>',
      passos: [
        { src: '/_site/img/calendario.webp', t: 'Calendário contábil',
          d: 'Prazos de declarações e recolhimentos de cada empresa conforme o regime, com feriados e prorrogações.', m: [] },
        { src: '/_site/img/apuracao.webp', t: 'Apuração do Lucro Real',
          d: 'Estimativa de IRPJ e CSLL a partir do resultado contábil, mensal ou trimestral, com os ajustes informados pelo escritório.', m: [] }
      ] }
  ];

  const raiz = document.getElementById('tour');
  if (!raiz) return;
  const lista = raiz.querySelector('.tour-lista'), palco = raiz.querySelector('.tour-palco');
  const esc = s => String(s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  const svg = p => `<svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${p}</svg>`;
  const src = p => p.src || T + p.img + '.webp';

  lista.innerHTML = FERRAMENTAS.map((f, i) => `<button type="button" role="tab" class="tour-item" id="tab-${f.id}" aria-controls="tour-painel" aria-selected="false" data-i="${i}" tabindex="-1">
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
    if (foco) lista.children[fi].focus();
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
