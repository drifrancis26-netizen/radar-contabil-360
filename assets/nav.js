/* v3.0.108: o Vero pode voar na tela quando um administrador mandar (brincadeira) e a tela avisa que a pessoa está online (ver assets/vero_brincadeira.js) */
(function () { try { if (window.__veroVoo || document.querySelector('script[src="/assets/vero_brincadeira.js"]')) return; const s = document.createElement('script'); s.src = '/assets/vero_brincadeira.js'; s.defer = true; (document.head || document.documentElement).appendChild(s); } catch (_) {} })();
/* Saldovera — barra superior comum. Uso: <div id="appbar" data-active="radar"></div> antes dos scripts
   da página. A empresa vem de ?c= (ou da última escolhida); sem empresa, volta para a lista.
   Expõe window.DMF = { cid, csrf(), companyName }. */
(function () {
  'use strict';
  const el = document.getElementById('appbar');
  const params = new URLSearchParams(location.search);
  const store = (k, v) => { try { if (v === undefined) return localStorage.getItem(k) || ''; localStorage.setItem(k, v); } catch (_) { return ''; } };
  let cid = params.get('c') || params.get('empresa') || store('dmf_company_selected') || store('dmf.cid');
  // telas do escritório (sem empresa escolhida): lista de empresas e controle de documentos da carteira
  const HOME = [['empresas', 'Empresas', '/'], ['controle', 'Controle de documentos', '/controle'], ['calendario', 'Calendário', '/calendario'], ['carteira', 'Carteira da equipe', '/carteira'], ['configuracoes', 'Configurações', '/configuracoes']];
  const SO_LIBERADA = new Set(['carteira']);   // v3.0.106: só aparece depois que o servidor confirma que está liberada
  const home = el && (HOME.some(([k]) => k === el.dataset.active) || el.dataset.active === 'usuarios' || el.dataset.active === 'saude-empresas');
  if (!cid && !home) { location.replace('/'); return; }
  if (cid && !home) { store('dmf_company_selected', cid); store('dmf.cid', cid); store('dmf.conciliar.cid', cid); }
  const APP = 'Saldovera';                                   // nome do produto: só aqui e nos <title>
  const q = c => '?c=' + encodeURIComponent(c);
  const esc = s => String(s ?? '').replace(/[&<>"']/g, ch => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[ch]));
  // v3.0.75: abas na ordem da rotina do escritório, agrupadas por seção (o separador fino marca a troca de seção)
  const TOOLS = [['painel', 'Painel', '/empresa'],
                 ['conciliar', 'Conciliação', '/conciliar'], ['provisao', 'Provisões', '/provisao'], ['fiscal', 'Fiscal × Contábil', '/fiscal'],
                 ['razao', 'Razão', '/razao'], ['apuracao', 'Apuração', '/apuracao'], ['ecd', 'ECD', '/ecd'],
                 ['radar', 'Radar 360', '/radar'], ['controladoria', 'Controladoria', '/controladoria'], ['demonstrativos', 'Demonstrativos', '/demonstrativos'], ['normas', 'Normas', '/normas'],
                 ['agentes', 'Agentes', '/agentes']];
  const SECAO = { painel: 'Painel da empresa', conciliar: 'Operação contábil', provisao: 'Operação contábil', fiscal: 'Operação contábil',
                  razao: 'Fechamento', apuracao: 'Fechamento', ecd: 'Fechamento', radar: 'Análises', controladoria: 'Análises',
                  demonstrativos: 'Análises', normas: 'Consulta', agentes: 'Configurações', hospital: 'Análises', saude: 'Saldovera Saúde', convenios: 'Saldovera Saúde', 'saude-empresas': 'Saldovera Saúde', 'saude-glosas': 'Saldovera Saúde',
    'saude-retorno': 'Saldovera Saúde', 'saude-caixa': 'Saldovera Saúde', 'saude-relatorio': 'Saldovera Saúde',
                  empresas: 'Carteira', controle: 'Documentos', calendario: 'Carteira', carteira: 'Carteira', usuarios: 'Configurações', configuracoes: 'Configurações' };
  // palavras do analista para a central de comandos ("importar extrato", "classificar XML", "abrir razão"…)
  const VOCAB = { conciliar: 'importar extrato financeiro ofx conciliar banco movimentos lancamentos aprovar arquivos do mes lote txt exportar dominio',
                  provisao: 'provisionar provisao notas xml sieg classificar ncm fornecedor imobilizado mv entradas',
                  fiscal: 'fiscal contabil confronto notas saidas entradas cfop', razao: 'razao abrir conta lancamentos conferir lote composicao saldo',
                  apuracao: 'apuracao impostos pis cofins irpj csll', ecd: 'ecd sped contabil', radar: 'radar indicadores alertas fechamento pendencias',
                  controladoria: 'controladoria balancete gerencial centro de custo orcamento dre', demonstrativos: 'demonstrativos balanco dre relatorios',
                  agentes: 'agentes leitor layout ia ensinar', normas: 'normas lei artigo reforma tributaria ibs cbs credito aliquota legislacao consulta', painel: 'painel fechamento pendencias resumo empresa' };
  // v3.0.30 (hospital): aba Hospital (controladoria hospitalar) só na empresa do hospital e só para administrador; o servidor confirma
  if (el && el.dataset.active === 'hospital') TOOLS.splice(1, 0, ['hospital', 'Hospital', '/hospital']);
  // v3.0.189 (Saldovera Saúde): esfera separada. Nas telas da Saúde o menu mostra só a Saúde, e as telas da
  // contabilidade não ganham nenhuma aba da Saúde (as duas esferas não se misturam).
  const SAUDE = [['saude', 'Início', '/saude'], ['convenios', 'Convênios', '/convenios'], ['saude-glosas', 'Glosas', '/saude/glosas'],
    ['saude-retorno', 'Sem retorno', '/saude/retorno'], ['saude-caixa', 'Caixa', '/saude/caixa'], ['saude-relatorio', 'Relatório', '/saude/relatorio']];
  if (el && SAUDE.some(([k]) => k === el.dataset.active)) TOOLS.splice(0, TOOLS.length, ...SAUDE);
  // cada aba fica presa à própria empresa: o endereço sempre leva ?c= (outra aba aberta com outra
  // empresa muda o "último usado", mas nunca a empresa desta aba)
  if (cid && !home && params.get('c') !== cid) { params.set('c', cid); params.delete('empresa'); history.replaceState(null, '', location.pathname + '?' + params + location.hash); }
  window.DMF = { cid: home ? '' : cid, companyName: '', app: APP };
  // mascote (Vero) e "Pergunte ao Vero" nas telas de uma empresa
  if (!home && cid) {
    const add = (tag, attrs) => { const e = document.createElement(tag); Object.assign(e, attrs); document.head.appendChild(e); return e; };
    add('link', { rel: 'stylesheet', href: '/assets/pergunte.css' });
    const m = window.SVMascote ? null : add('script', { src: '/assets/mascote.js' });
    const go = () => add('script', { src: '/assets/pergunte.js', defer: true });
    if (m) m.onload = go; else go();
  }
  // v2.1.0: no modo servidor, menu do usuário (sair, usuários) e volta à tela Entrar quando a sessão acaba
  if (!window.SVConta) { window.SVConta = 1;
    const l = document.createElement('link'); l.rel = 'stylesheet'; l.href = '/assets/conta.css'; document.head.appendChild(l);
    const sc = document.createElement('script'); sc.src = '/assets/conta.js'; sc.defer = true; document.head.appendChild(sc);
    const la = document.createElement('script'); la.src = '/assets/layouts_aviso.js'; la.defer = true; document.head.appendChild(la); }   // v3.0.74
  // v3.0.78: refino visual comum (por último, para valer sobre o estilo base de cada tela)
  // v3.0.82: sistema comum das telas (cabeçalho, cartões principais, estados vazios, indicadores)
  if (!document.querySelector('link[href="/assets/telas.css"]')) {
    const r2 = document.createElement('link'); r2.rel = 'stylesheet'; r2.href = '/assets/telas.css'; document.head.appendChild(r2); }
  if (!document.querySelector('link[href="/assets/refino.css"]')) {
    const r = document.createElement('link'); r.rel = 'stylesheet'; r.href = '/assets/refino.css'; document.head.appendChild(r); }
  // v3.0.188: padrão visual único (cartões, títulos, tabelas, campos, selos), sempre por último
  if (!document.querySelector('link[href="/assets/padrao.css"]')) {
    const r = document.createElement('link'); r.rel = 'stylesheet'; r.href = '/assets/padrao.css'; document.head.appendChild(r); }
  // v3.0.220 UI/UX — camada unificada (foco, botões, toast, vazio/erro, abas, KPI, impressão): por último de todas
  if (!document.querySelector('link[href="/assets/sv_ui.css"]')) {
    const r = document.createElement('link'); r.rel = 'stylesheet'; r.href = '/assets/sv_ui.css'; document.head.appendChild(r); }
  // v3.0.193: confirmação própria (SVConfirma). Até carregar, cai na confirmação do navegador.
  if (!window.SVConfirma) {
    const c = document.createElement('script'); c.src = '/assets/confirma.js'; document.head.appendChild(c);
    const u = document.createElement('script'); u.src = '/assets/sv_ui.js'; u.defer = true; document.head.appendChild(u);
    window.SVConfirma = m => Promise.resolve(window.confirm(m)); window.SVConfirma.provisoria = true; }
  // v3.0.192: indicadores que contam até o valor (sem biblioteca)
  if (!document.querySelector('script[src="/assets/movimento.js"]')) {
    const m = document.createElement('script'); m.src = '/assets/movimento.js'; m.defer = true; document.head.appendChild(m); }
  // v3.0.31: camada de experiência comum (progresso, pré-carregamento, atalho "/")
  if (!window.SVUxCarregando) { window.SVUxCarregando = 1;
    const u = document.createElement('script'); u.src = '/assets/ux.js'; document.head.appendChild(u); }
  // v3.0.49: saudação ao entrar (bom dia / boa tarde / boa noite)
  if (!document.querySelector('script[src="/assets/saudacao.js"]')) {
    const g = document.createElement('script'); g.src = '/assets/saudacao.js'; g.defer = true; document.head.appendChild(g); }
  // v3.0.30: a Vero voa e dorme no modo escuro (vero_voo.js)
  if (!window.SVVooCarregando) { window.SVVooCarregando = 1;
    const v = document.createElement('script'); v.src = '/assets/vero_voo.js'; v.defer = true; document.head.appendChild(v); }
  if (!el) return;
  const active = el.dataset.active;
  // v3.0.1: "?" ajuda de tela (conteúdo em ajuda_conteudo.js; telas sem conteúdo não mostram o botão)
  if (!window.SV_AJUDA_CARREGANDO) { window.SV_AJUDA_CARREGANDO = 1;
    const l = document.createElement('link'); l.rel = 'stylesheet'; l.href = '/assets/ajuda.css'; document.head.appendChild(l);
    const c = document.createElement('script'); c.src = '/assets/ajuda_conteudo.js';
    c.onload = () => { const a = document.createElement('script'); a.src = '/assets/ajuda.js'; document.head.appendChild(a); };
    document.head.appendChild(c); }
  el.className = 'appbar';
  // botão claro/escuro (theme.js guarda a escolha neste computador)
  const SUN = '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/></svg>';
  const MOON = '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M20 14.5A8 8 0 0 1 9.5 4a8 8 0 1 0 10.5 10.5z"/></svg>';
  const THEME_BTN = '<button type="button" class="ab-theme" id="abTheme"></button>';
  const FIND_BTN = '<button type="button" class="ab-find" id="abFind" title="Buscar um valor ou nome em todas as fontes da empresa (Ctrl+K)"><svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/></svg><span>Buscar</span><kbd>Ctrl K</kbd></button>';
  el.setAttribute('role', 'navigation');
  el.setAttribute('aria-label', 'Navegação');
  // dentro de uma ferramenta, voltar leva ao painel da empresa (as ferramentas); no painel, à lista de empresas
  // v2.0: o Painel já é uma aba; voltar sempre leva à lista de empresas (trocar de empresa)
  const back = ['/', 'Empresas', 'Voltar à lista de empresas'];
  if (!home) el.classList.add('ab-empresa');
  el.innerHTML = `<a class="ab-brand" href="/" aria-label="${APP}, lista de empresas"><svg class="ab-mark" viewBox="0 0 48 48" width="28" height="28" aria-hidden="true"><rect width="48" height="48" rx="13" fill="#0F4C5C"/><path d="M31.6 12H19.4a5.6 5.6 0 0 0 0 11.2h9.2a5.6 5.6 0 0 1 0 11.2H12.4" fill="none" stroke="#fff" stroke-width="5" stroke-linecap="round" stroke-linejoin="round"/><path d="M28.2 31.6l4 4 8-8.8" fill="none" stroke="#0F4C5C" stroke-width="10" stroke-linecap="round" stroke-linejoin="round"/><path d="M28.2 31.6l4 4 8-8.8" fill="none" stroke="#F2A541" stroke-width="5" stroke-linecap="round" stroke-linejoin="round"/></svg><span class="ab-name">saldo<b>vera</b></span></a>` +
    (home ? `<nav class="ab-tabs">${HOME.map(([k, label, href]) => `<a href="${href}"${k === el.dataset.active ? ' aria-current="page"' : ''}${SO_LIBERADA.has(k) && k !== el.dataset.active ? ` data-pend="${k}" hidden` : ''}>${esc(label)}${k === el.dataset.active ? '<span class="ab-ind" aria-hidden="true"></span>' : ''}</a>`).join('')}</nav>` : `<a class="ab-back" href="${back[0]}" title="${back[2]}"><svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M15 18l-6-6 6-6"/></svg><span>${back[1]}</span></a><span class="ab-co" id="abCo"></span>
      <nav class="ab-tabs" aria-label="Ferramentas da empresa">${TOOLS.map(([k, label, href], i) => (i && SECAO[k] !== SECAO[TOOLS[i - 1][0]] ? '<span class="ab-sep" aria-hidden="true"></span>' : '') + `<a href="${href.includes('#') ? href.replace('#', q(cid) + '#') : href + q(cid)}" title="${esc(SECAO[k] + ' › ' + label)}"${k === active ? ' aria-current="page"' : ''}>${esc(label)}${k === active ? '<span class="ab-ind" aria-hidden="true"></span>' : ''}</a>`).join('')}</nav>` + FIND_BTN) + THEME_BTN;
  /* v3.0.80: menu lateral. As ferramentas saem da barra de cima (onde faltava espaço e sobrava "Mais") e vão para um
     menu à esquerda, agrupadas pela rotina do escritório, com ícone e nome. Em tela larga fica aberto; em notebook vira
     um trilho só de ícones (o nome aparece ao passar o mouse); o botão no rodapé alterna e a escolha fica neste
     computador. Abaixo de 900 px continua a barra de cima de sempre. Nada muda nas telas nem nos endereços. */
  (function lateral() {
    const I = p => `<svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${p}</svg>`;
    const ICO = {
      empresas: I('<rect x="4" y="3" width="16" height="18" rx="2"/><path d="M9 21v-4h6v4M8.5 7.5h.01M12 7.5h.01M15.5 7.5h.01M8.5 11.5h.01M12 11.5h.01M15.5 11.5h.01"/>'),
      controle: I('<path d="M9 4h6a1 1 0 0 1 1 1v1H8V5a1 1 0 0 1 1-1z"/><path d="M16 5h2a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2h2"/><path d="m8.5 13 2.2 2.2L15.5 10"/>'),
      carteira: I('<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M3 10h18M9 4v16"/><path d="m12.5 14.5 1.5 1.5 3-3"/>'),
      normas: I('<path d="M5 4h9l5 5v11a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V5a1 1 0 0 1 1-1z"/><path d="M14 4v5h5M8 13h8M8 17h5"/>'),
      calendario: I('<rect x="4" y="5" width="16" height="15" rx="2"/><path d="M8 3v4M16 3v4M4 10h16"/>'),
      painel: I('<rect x="3.5" y="3.5" width="7" height="8" rx="1.5"/><rect x="13.5" y="3.5" width="7" height="5" rx="1.5"/><rect x="13.5" y="11.5" width="7" height="9" rx="1.5"/><rect x="3.5" y="14.5" width="7" height="6" rx="1.5"/>'),
      conciliar: I('<path d="M4 8h13l-3-3M20 16H7l3 3"/>'),
      provisao: I('<path d="M7 3h8l4 4v14H7z"/><path d="M15 3v4h4M10 12h6M10 16h6"/>'),
      fiscal: I('<path d="M12 21s7-3.5 7-9V6l-7-3-7 3v6c0 5.500 7 9 7 9z"/><path d="m9 12 2 2 4-4"/>'),
      razao: I('<path d="M5 4h11a3 3 0 0 1 3 3v13H8a3 3 0 0 1-3-3z"/><path d="M5 17a3 3 0 0 1 3-3h11M9 8h6"/>'),
      apuracao: I('<rect x="5" y="3" width="14" height="18" rx="2"/><path d="M8.500 7.500h7M8.500 12h.01M12 12h.01M15.500 12h.01M8.500 16h.01M12 16h.01M15.500 16h.01"/>'),
      ecd: I('<path d="M4 6c0-1.700 3.600-3 8-3s8 1.300 8 3-3.600 3-8 3-8-1.300-8-3z"/><path d="M4 6v6c0 1.700 3.600 3 8 3s8-1.300 8-3V6M4 12v6c0 1.700 3.600 3 8 3s8-1.300 8-3v-6"/>'),
      radar: I('<path d="M4 20V4M4 20h16"/><path d="m7.500 15 3.500-4 3 2.500 5-6.500"/>'),
      controladoria: I('<path d="M12 3a9 9 0 1 0 9 9h-9z"/><path d="M15 3.500A9 9 0 0 1 20.500 9H15z"/>'),
      demonstrativos: I('<path d="M5 20V10M10 20V4M15 20v-7M20 20V8"/>'),
      hospital: I('<rect x="4" y="4" width="16" height="16" rx="3"/><path d="M12 8v8M8 12h8"/>'),
      'saude-glosas': I('<path d="M4 4h16v4H4zM4 12h10M4 16h7"/><path d="m16 14 4 4m0-4-4 4"/>'),
      'saude-retorno': I('<circle cx="12" cy="12" r="8"/><path d="M12 8v4l3 2"/>'),
      'saude-caixa': I('<path d="M4 18 9 12l4 3 7-8"/><path d="M15 7h5v5"/>'),
      'saude-relatorio': I('<path d="M7 3h7l5 5v13H7z"/><path d="M14 3v5h5M10 13h6M10 17h6"/>'),
      saude: I('<path d="M12 20s-7-4.300-7-9.500A4 4 0 0 1 12 8a4 4 0 0 1 7 2.500C19 15.700 12 20 12 20z"/>'),
      convenios: I('<rect x="3" y="6" width="18" height="12" rx="2"/><path d="M3 10h18M7 14h4"/><path d="m14.5 14 1.500 1.500 3-3"/>'),
      agentes: I('<circle cx="12" cy="12" r="3"/><path d="M12 3v3M12 18v3M3 12h3M18 12h3M5.600 5.600l2.100 2.100M16.300 16.300l2.100 2.100M5.600 18.400l2.100-2.100M16.300 7.700l2.100-2.100"/>'),
      configuracoes: I('<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 1 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 1 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 1 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 1 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z"/>'),
      voltar: I('<path d="M15 18l-6-6 6-6"/>'),
      recolher: I('<rect x="3.500" y="4.500" width="17" height="15" rx="2.500"/><path d="M9 4.500v15"/>')
    };
    window.SV_ICO = ICO;
    // v3.0.82: o título de cada tela leva o mesmo ícone do menu (identidade comum a todas as ferramentas)
    const chipTitulo = () => {
      const h = document.querySelector('.topline h1.tl, .topbar .topbar-title, .ag-top h1');
      if (!h || h.querySelector('.sv-tl-ic') || !ICO[active]) return;
      const i = document.createElement('span'); i.className = 'sv-tl-ic'; i.setAttribute('aria-hidden', 'true'); i.innerHTML = ICO[active];
      h.prepend(i); h.classList.add('sv-tl');
    };
    if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', chipTitulo); else chipTitulo();
    const mq = window.matchMedia('(min-width: 900px)');
    const R = document.documentElement;
    const lado = document.createElement('aside'); lado.className = 'sv-lado'; lado.id = 'svLado'; lado.setAttribute('aria-label', 'Menu do ' + APP);
    const item = (k, label, href) => `<a class="sl-i" data-k="${k}" href="${href}" title="${esc(label)}"${k === active ? ' aria-current="page"' : ''}${SO_LIBERADA.has(k) && k !== active && !(window.SV_FERRAMENTAS_OFF && !window.SV_FERRAMENTAS_OFF.has(k)) ? ` data-pend="${k}" hidden` : ''}>${ICO[k] || ICO.painel}<span>${esc(label)}</span></a>`;
    const grupos = () => {
      if (home) return `<div class="sl-g"><span class="sl-t">Escritório</span>${HOME.map(([k, l, h]) => item(k, l, h)).join('')}</div>`;
      let h = `<div class="sl-g"><a class="sl-i sl-volta" href="/" title="Todas as empresas">${ICO.voltar}<span>Todas as empresas</span></a></div>`, sec = null;
      TOOLS.forEach(([k, label, href]) => {
        if (SECAO[k] !== sec) { h += (sec === null ? '' : '</div>') + `<div class="sl-g"><span class="sl-t">${esc(SECAO[k] === 'Painel da empresa' ? 'Empresa' : SECAO[k])}</span>`; sec = SECAO[k]; }
        h += item(k, label, href.includes('#') ? href.replace('#', q(cid) + '#') : href + q(cid));
      });
      return h + '</div>';
    };
    lado.innerHTML = `<a class="sl-marca" href="/" aria-label="${APP}, lista de empresas">${el.querySelector('.ab-mark').outerHTML.replace('ab-mark', 'sl-simb')}<span class="ab-name">saldo<b>vera</b></span></a>
      <nav class="sl-nav" aria-label="${home ? 'Escritório' : 'Ferramentas da empresa'}">${grupos()}</nav>
      <button type="button" class="sl-rec" id="slRec">${ICO.recolher}<span>Recolher menu</span></button>`;
    el.before(lado);
    const aplicar = () => {
      const liga = mq.matches;
      R.classList.toggle('sv-lateral', liga);
      const pref = store('sv.lado');                                        // 'aberto' | 'trilho' | '' (automático pela largura)
      const trilho = pref ? pref === 'trilho' : innerWidth < 1500;
      R.classList.toggle('sv-trilho', liga && trilho);
      const b = document.getElementById('slRec');
      if (b) { b.setAttribute('aria-expanded', String(!trilho)); b.title = trilho ? 'Abrir o menu' : 'Recolher o menu'; b.querySelector('span').textContent = trilho ? 'Abrir menu' : 'Recolher menu'; }
    };
    aplicar();
    mq.addEventListener ? mq.addEventListener('change', aplicar) : mq.addListener(aplicar);
    let tr = 0; addEventListener('resize', () => { clearTimeout(tr); tr = setTimeout(() => {
      aplicar();
      const off = window.SV_FERRAMENTAS_OFF;                                // ferramentas desligadas pelo administrador somem daqui também
      if (off) lado.querySelectorAll('.sl-i[data-k]').forEach(a => { if (off.has(a.dataset.k)) a.remove(); });
    }, 60); });
    document.getElementById('slRec').onclick = () => { store('sv.lado', R.classList.contains('sv-trilho') ? 'aberto' : 'trilho'); aplicar(); window.dispatchEvent(new Event('resize')); };
  })();
  /* v3.0.75: trilha "seção › tela" com o contexto em uso (competência, conta) logo abaixo da barra. Cada tela informa o
     contexto por SVContexto.definir({competencia:'2026-09', conta:'Santander 1300...'}); ele vale só nesta aba
     (sessionStorage), então duas empresas em abas diferentes nunca se misturam. */
  // v3.0.75: "Pular para o conteúdo" (primeiro Tab da página leva direto à área principal, passando a barra)
  const quandoPronto = f => document.readyState === 'loading' ? document.addEventListener('DOMContentLoaded', f) : f();
  quandoPronto(function pular() {
    const m = document.querySelector('main,[role="main"]'); if (!m) return;   // v3.0.87: Provisões e Agentes usam role=main
    // v3.0.86: id próprio — 'conteudo' já existia na Apuração (#conteudo) e escondia a tela inteira
    if (!m.id) m.id = 'svPrincipal';
    if (!m.hasAttribute('tabindex')) m.setAttribute('tabindex', '-1');
    const a = document.createElement('a'); a.className = 'sv-skip'; a.href = '#' + m.id; a.textContent = 'Pular para o conteúdo';
    a.onclick = e => { e.preventDefault(); m.focus(); m.scrollIntoView({ block: 'start' }); };
    document.body.prepend(a);
  });
  (function trilha() {
    const tela = (TOOLS.find(([k]) => k === active) || HOME.find(([k]) => k === active) || [active, document.title.split('·')[0].trim()])[1];
    const t = document.createElement('div'); t.className = 'sv-trilha'; t.id = 'svTrilha';
    t.innerHTML = `<nav aria-label="Você está em"><ol><li>${esc(SECAO[active] || 'Saldovera')}</li><li aria-current="page">${esc(tela || '')}</li></ol></nav><div class="sv-ctx" id="svCtx" aria-live="polite"></div>`;
    el.after(t);
    const chave = 'sv.ctx.' + (cid || '-');
    const MES = ['jan', 'fev', 'mar', 'abr', 'mai', 'jun', 'jul', 'ago', 'set', 'out', 'nov', 'dez'];
    const pintar = c => {
      const box = document.getElementById('svCtx'); if (!box) return;
      const it = [];
      if (c.competencia && /^\d{4}-\d{2}/.test(c.competencia)) it.push(['Competência', `${MES[+c.competencia.slice(5, 7) - 1]}/${c.competencia.slice(0, 4)}`]);
      if (c.conta) it.push(['Conta', c.conta]);
      box.innerHTML = it.map(([k, v]) => `<span class="sv-ctx-i"><span>${esc(k)}</span><b title="${esc(v)}">${esc(v)}</b></span>`).join('');
    };
    window.SVContexto = {
      ler() { try { return JSON.parse(sessionStorage.getItem(chave) || '{}') || {}; } catch (_) { return {}; } },
      definir(c) { const novo = Object.assign(this.ler(), c || {}); try { sessionStorage.setItem(chave, JSON.stringify(novo)); } catch (_) {} pintar(c || {}); return novo; }
    };
  })();
  /* v3.0.76: atalho do Saldovera Auditor só para quem tem auditor_acesso (para os demais a rota nem existe: 404) */
  fetch('/api/auditor/acesso', { credentials: 'same-origin', cache: 'no-store' }).then(r => r.ok ? r.json() : null).then(j => {
    if (!j || !j.ok || el.querySelector('.ab-aud')) return;
    const a = document.createElement('a'); a.className = 'ab-aud'; a.href = '/auditor'; a.textContent = 'Auditor'; a.title = 'Saldovera Auditor';
    const ref = document.getElementById('abTheme'); if (ref) ref.before(a); else el.appendChild(a);
  }).catch(() => {});
  /* v3.0.1: ferramentas desligadas pelo administrador somem da barra e dos atalhos do Painel (o servidor também recusa) */
  fetch('/api/v21/minhas-ferramentas', { credentials: 'same-origin', cache: 'no-store' }).then(r => r.ok ? r.json() : null).then(j => {
    const off = new Set((j && j.bloqueadas) || []);
    window.SV_FERRAMENTAS_OFF = off;
    document.querySelectorAll('[data-pend]').forEach(a => { if (off.has(a.dataset.pend)) a.remove(); else a.hidden = false; });
    if (!off.size) return;
    const PATH = Object.fromEntries([...TOOLS, ...HOME].map(([k, , h]) => [k, h]));
    window.SV_FERRAMENTAS_OFF = off;
    off.forEach(k => {
      const h = PATH[k]; if (!h) return;
      el.querySelectorAll(`.ab-tabs > a[href^="${h}?"], .ab-tabs > a[href="${h}"]`).forEach(a => a.remove());
      document.querySelectorAll(`a.tool[href^="${h}"]`).forEach(a => { a.hidden = true; });
    });
    if (off.has('vero')) { document.documentElement.classList.add('sem-vero'); }
    window.dispatchEvent(new Event('resize'));
  }).catch(() => {});
  if (params.get('bloqueada')) {
    const n = document.createElement('div'); n.className = 'sv-bloq'; n.setAttribute('role', 'status');
    n.textContent = 'Essa ferramenta não está liberada para o seu usuário. Se precisar dela, fale com o administrador.';
    document.addEventListener('DOMContentLoaded', () => document.body.appendChild(n)); setTimeout(() => n.remove(), 9000);
  }
  /* v1.9.10: abas que não cabem (notebook de 1366 px) vão para "Mais", em vez de sumir à direita */
  (function abasQueCabem() {
    const nav = el.querySelector('.ab-tabs'); if (!nav) return;
    const links = [...nav.querySelectorAll(':scope > a')];
    const mais = document.createElement('div'); mais.className = 'ab-more'; mais.hidden = true;
    mais.innerHTML = '<button type="button" class="ab-more-b" aria-haspopup="true" aria-expanded="false">Mais<svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><path d="m6 9 6 6 6-6"/></svg></button><div class="ab-more-m" role="menu" hidden></div>';
    nav.after(mais);
    const btn = mais.querySelector('button'), menu = mais.querySelector('.ab-more-m');
    const fechar = () => { menu.hidden = true; btn.setAttribute('aria-expanded', 'false'); };
    function encaixar() {
      const vivos = links.filter(a => a.isConnected);        // aba desligada pelo administrador sai da conta
      vivos.forEach(a => { a.hidden = false; }); menu.innerHTML = ''; mais.hidden = true; btn.classList.remove('on');
      if (nav.scrollWidth <= nav.clientWidth + 1) return;
      mais.hidden = false;
      for (const a of [...vivos].reverse()) {
        if (nav.scrollWidth <= nav.clientWidth + 1) break;
        if (a.hasAttribute('aria-current')) continue;
        const c = a.cloneNode(true); c.querySelector('.ab-ind')?.remove(); c.setAttribute('role', 'menuitem'); menu.prepend(c); a.hidden = true;
      }
      // v3.0.186: no celular nem a aba atual cabe (ficava uma lasca, parecendo um "I"): ela também vai para "Mais"
      const atual = vivos.find(a => a.hasAttribute('aria-current') && !a.hidden);
      if (atual && nav.scrollWidth > nav.clientWidth + 1) {
        const c = atual.cloneNode(true); c.querySelector('.ab-ind')?.remove(); c.setAttribute('role', 'menuitem'); menu.prepend(c); atual.hidden = true; btn.classList.add('on');
      }
      nav.querySelectorAll('.ab-sep').forEach(sp => { const n = sp.nextElementSibling; sp.hidden = !n || n.hidden; });
    }
    btn.onclick = e => { e.stopPropagation(); const abrir = menu.hidden; menu.hidden = !abrir; btn.setAttribute('aria-expanded', String(abrir)); };
    document.addEventListener('click', e => { if (!mais.contains(e.target)) fechar(); });
    document.addEventListener('keydown', e => { if (e.key === 'Escape') fechar(); });
    let t; addEventListener('resize', () => { clearTimeout(t); t = setTimeout(encaixar, 80); });
    encaixar(); if (document.fonts && document.fonts.ready) document.fonts.ready.then(encaixar);
  })();
  const tb = document.getElementById('abTheme');
  const paintTheme = () => { const dark = window.SVTheme && SVTheme.get() === 'dark'; tb.innerHTML = dark ? SUN : MOON; tb.title = dark ? 'Modo claro' : 'Modo escuro'; tb.setAttribute('aria-label', tb.title); };
  // v1.9.4: a troca claro/escuro é um esmaecimento curto (View Transitions), não um corte seco
  const trocar = () => { SVTheme.toggle(); paintTheme(); };
  const suave = () => document.startViewTransition && !matchMedia('(prefers-reduced-motion: reduce)').matches;
  if (tb) { paintTheme(); tb.onclick = () => { if (!window.SVTheme) return; if (suave()) { document.documentElement.classList.add('sv-theme-swap'); document.startViewTransition(trocar).finished.finally(() => document.documentElement.classList.remove('sv-theme-swap')); } else trocar(); }; document.addEventListener('sv-theme', paintTheme); }
  /* v1.9 — "onde está esse valor?": uma busca em extrato, financeiro, notas, Razão e Balancete */
  if (!home) {
    const FONTE = { extrato: 'Extrato', financeiro: 'Financeiro', nota_saidas: 'Nota de saída', nota_entradas: 'Nota de entrada', razao: 'Razão', balancete: 'Balancete' };
    const money = v => v === null || v === undefined ? '' : Number(v).toLocaleString('pt-BR', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
    const dtb = iso => /^\d{4}-\d{2}-\d{2}/.test(iso || '') ? `${iso.slice(8, 10)}/${iso.slice(5, 7)}/${iso.slice(0, 4)}` : '';
    const box = document.createElement('div');
    box.className = 'sv-find'; box.hidden = true; box.setAttribute('role', 'dialog'); box.setAttribute('aria-label', 'Buscar em todas as fontes');
    box.innerHTML = `<div class="svf-panel"><div class="svf-q"><svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/></svg>
      <input id="svfIn" type="search" autocomplete="off" placeholder="Ir para uma ferramenta, ou procurar um valor, nome, nota…" aria-label="Buscar"><kbd>Esc</kbd></div>
      <div class="svf-chips" id="svfChips"></div><div class="svf-list" id="svfList"><p class="svf-hint">Procura no extrato, no financeiro, nas notas do sistema contábil, no Razão e no Balancete desta empresa.<br>Valor acha o valor exato, com ou sem sinal; texto precisa ter todas as palavras.</p></div></div>`;
    document.body.appendChild(box);
    const inp = box.querySelector('#svfIn'), list = box.querySelector('#svfList'), chips = box.querySelector('#svfChips');
    let last = null, filtro = '', seq = 0, tt;
    // v3.0.31: paleta de comandos — ir para uma ferramenta ou executar uma ação, sem sair do teclado
    const sem = x => String(x || '').normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase();
    const ICO = { ir: '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><path d="M5 12h14M13 6l6 6-6 6"/></svg>',
      emp: '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4 21V5a1 1 0 0 1 1-1h9a1 1 0 0 1 1 1v16M15 9h4a1 1 0 0 1 1 1v11M8 8h3M8 12h3M8 16h3M3 21h18"/></svg>',
      rec: '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/></svg>',
      acao: '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><path d="M13 2 4 14h7l-1 8 9-12h-7z"/></svg>' };
    const comandos = () => {
      const off = window.SV_FERRAMENTAS_OFF || new Set();
      const ir = TOOLS.filter(([k]) => !off.has(k) && k !== active).map(([k, label, href]) => ({ tipo: 'ir', t: label, sub: SECAO[k], h: href + q(cid), extra: k + ' ' + (VOCAB[k] || '') }));
      const escuro = window.SVTheme && SVTheme.get() === 'dark';
      return ir.concat([
        { tipo: 'acao', t: 'Trocar de empresa', a: () => setTimeout(() => window.DMF.trocarEmpresa(), 0), extra: 'empresas lista mudar' },
        { tipo: 'ir', t: 'Lista de empresas', h: '/', extra: 'empresas inicio carteira' },
        { tipo: 'acao', t: escuro ? 'Modo claro' : 'Modo escuro', a: () => { const b = document.getElementById('abTheme'); if (b) b.click(); }, extra: 'tema escuro claro noite' },
        { tipo: 'acao', t: 'Ajuda desta tela', a: () => { const b = document.getElementById('abAjuda'); if (b) b.click(); }, extra: 'ajuda duvida como usar', so: () => !!document.getElementById('abAjuda') },
        { tipo: 'acao', t: 'Atalhos do teclado', a: () => { if (window.SVUx && SVUx.atalhos) SVUx.atalhos(); }, extra: 'teclado atalhos teclas' },
        { tipo: 'ir', t: 'Calendário de obrigações', h: '/calendario', extra: 'prazos obrigacoes' },
        { tipo: 'ir', t: 'Controle de documentos', h: '/controle', extra: 'documentos clientes cobrar', so: () => !off.has('controle') },
        { tipo: 'ir', t: 'Carteira da equipe', h: '/carteira', extra: 'carteira equipe fechamento rotinas emily controle', so: () => window.SV_FERRAMENTAS_OFF !== undefined && !off.has('carteira') }
      ]).filter(c => !c.so || c.so());
    };
    let cmds = [], modoEmp = false;
    const NOME_TELA = Object.fromEntries(TOOLS.map(([k, l]) => [k, l]));
    const recentes = () => { try { return JSON.parse(localStorage.getItem('sv.recentes') || '{}') || {}; } catch (_) { return {}; } };
    const empresas = (v, todas) => {
      const n = sem(v), dig = String(v || '').replace(/\D/g, '');
      const rec = recentes(), quando = id => Math.max(0, ...((rec[id] || []).map(x => x.at)));
      const lst = (window.DMF.empresas || []).filter(e => e.id !== cid && (todas ? !n || sem(e.name).includes(n) || (dig.length >= 3 && String(e.cnpj || '').includes(dig))
        : (n.length >= 2 && sem(e.name).includes(n)) || (dig.length >= 3 && String(e.cnpj || '').includes(dig))));
      lst.sort((a, b) => quando(b.id) - quando(a.id) || a.name.localeCompare(b.name));
      return lst.slice(0, todas ? 40 : 5).map(e => ({ tipo: 'emp', t: e.name, h: location.pathname + '?c=' + encodeURIComponent(e.id) + (location.hash || ''),
        sub: String(e.cnpj || '').replace(/^(\d{2})(\d{3})(\d{3})(\d{4})(\d{2})$/, '$1.$2.$3/$4-$5') }));
    };
    const outrasRecentes = () => {
      const rec = recentes(), nomes = Object.fromEntries((window.DMF.empresas || []).map(e => [e.id, e.name]));
      return Object.entries(rec).flatMap(([id, ls]) => (id === cid || !nomes[id]) ? [] : ls.map(x => ({ ...x, id })))
        .filter(x => NOME_TELA[x.t]).sort((a, b) => b.at - a.at).slice(0, 3)
        .map(x => ({ tipo: 'rec', t: `${NOME_TELA[x.t]} · ${nomes[x.id]}`, h: x.u }));
    };
    const linhaCmd = (c, i) => `<a class="svf-row svf-cmd" ${c.h ? `href="${esc(c.h)}"` : 'href="#"'} data-cmd="${i}"><span class="svf-ico">${ICO[c.tipo]}</span><span class="svf-t"><b>${esc(c.t)}</b>${c.sub ? `<small>${esc(c.sub)}</small>` : ''}</span><span class="svf-k">${c.tipo === 'emp' ? 'Trocar' : c.tipo === 'acao' ? 'Executar' : 'Abrir'}</span></a>`;
    const cmdHtml = v => {
      const n = sem(v);
      if (modoEmp) {
        cmds = empresas(v, true);
        return `<div class="svf-grp">Trocar de empresa · mesma tela</div>` + (cmds.length ? cmds.map(linhaCmd).join('') : '<p class="svf-hint">Nenhuma empresa encontrada.</p>');
      }
      // v3.0.75: cada palavra digitada precisa começar alguma palavra do comando ("importar extrato", "classificar xml")
      const pal = n.split(/\s+/).filter(Boolean);
      const casa = c => { const ws = sem(c.t + ' ' + (c.sub || '') + ' ' + (c.extra || '')).split(/\s+/); return pal.every(p => ws.some(w => w.startsWith(p))); };
      const ferr = comandos().filter(c => !n || casa(c) || sem(c.t).includes(n)).slice(0, n ? 6 : 12);
      const rec = n ? [] : outrasRecentes(), emp = n ? empresas(v, false) : [];
      cmds = [...rec, ...ferr, ...emp];
      let h = '', i = 0;
      const bloco = (tit, ls) => { if (!ls.length) return; h += `<div class="svf-grp">${tit}</div>` + ls.map(c => linhaCmd(c, i++)).join(''); };
      bloco('Recentes em outras empresas', rec); bloco(n ? 'Comandos' : 'Ir para ou fazer', ferr); bloco('Empresas', emp);
      return h;
    };
    const link = r => {
      const base = q(cid);
      if (r.link === 'conciliar') return '/conciliar' + base + (r.q ? '&q=' + encodeURIComponent(r.q) : '');
      if (r.link === 'razao') return '/razao' + base + '&conta=' + encodeURIComponent(r.conta || '') + (r.q ? '&q=' + encodeURIComponent(Number(r.q).toLocaleString('pt-BR', { minimumFractionDigits: 2 })) : '');
      if (r.link === 'demonstrativos') return '/demonstrativos' + base;
      return '';
    };
    const paint = () => {
      if (!last) return;
      const res = last.resultados.filter(r => !filtro || r.fonte === filtro);
      chips.innerHTML = last.total ? `<button type="button" data-f="" class="${filtro ? '' : 'on'}">Tudo <b>${last.total}</b></button>` +
        Object.entries(last.por_fonte).map(([k, n]) => `<button type="button" data-f="${k}" class="${filtro === k ? 'on' : ''}">${esc(FONTE[k] || k)} <b>${n}</b></button>`).join('') : '';
      list.innerHTML = cmdHtml(inp.value.trim()) + (res.length ? '<div class="svf-grp">Nos dados da empresa</div>' : '') + (res.length ? res.map(r => { const h = link(r); const tag = h ? 'a' : 'div';
        return `<${tag} class="svf-row"${h ? ` href="${esc(h)}"` : ''}><span class="svf-src s-${esc(r.fonte)}">${esc(FONTE[r.fonte] || r.fonte)}</span><span class="svf-d">${esc(dtb(r.data))}</span>
          <span class="svf-t"><b>${esc(r.descricao)}</b><small>${esc(r.fonte_nome)}${r.onde ? ' · ' + esc(String(r.onde).replace(/^[0-9a-f]{8}-/, '')) : ''}</small></span><span class="svf-v ${Number(r.valor) < 0 ? 'neg' : ''}">${esc(money(r.valor))}</span></${tag}>`; }).join('')
        + (last.total > last.resultados.length ? `<p class="svf-hint">Mostrando ${last.resultados.length} de ${last.total}. Refine a busca.</p>` : '')
        : cmds.length ? '' : `<p class="svf-hint">Nada encontrado para “${esc(last.q)}”${last.modo === 'valor' ? ' (valor exato R$ ' + esc(money(last.valor)) + ')' : ''}.</p>`);
      marcar(0);
    };
    const run = async () => {
      const v = inp.value.trim(), my = ++seq;
      if (modoEmp) { list.innerHTML = cmdHtml(v); marcar(0); return; }
      if (v.length < 2) { last = null; chips.innerHTML = ''; list.innerHTML = cmdHtml(v) + DICA; marcar(0); return; }
      list.innerHTML = cmdHtml(v) + '<p class="svf-hint">Procurando nos dados…</p>'; marcar(0);
      const r = await fetch('/api/v16/company/' + encodeURIComponent(cid) + '/busca?q=' + encodeURIComponent(v), { credentials: 'same-origin', cache: 'no-store' }).catch(() => null);
      if (my !== seq) return;
      if (!r || !r.ok) { list.innerHTML = '<p class="svf-hint">Busca indisponível agora.</p>'; return; }
      last = await r.json(); filtro = ''; paint();
    };
    const DICA = '<p class="svf-hint">Digite o nome de uma ferramenta, ou um valor (4.725,00), nome, nº de nota ou histórico para procurar no extrato, no financeiro, nas notas, no Razão e no Balancete.</p>';
    let sel = -1;
    const linhas = () => [...list.querySelectorAll('a.svf-row')];
    const marcar = i => { const ls = linhas(); ls.forEach(x => x.classList.remove('sel')); sel = ls.length ? Math.max(0, Math.min(i, ls.length - 1)) : -1; if (sel >= 0) { ls[sel].classList.add('sel'); ls[sel].scrollIntoView({ block: 'nearest' }); } };
    list.addEventListener('click', e => { const a = e.target.closest('[data-cmd]'); if (!a) return; const c = cmds[+a.dataset.cmd]; if (c && c.a) { e.preventDefault(); close(); c.a(); } });
    inp.addEventListener('keydown', e => {
      if (e.key === 'ArrowDown') { e.preventDefault(); marcar(sel + 1); }
      else if (e.key === 'ArrowUp') { e.preventDefault(); marcar(sel - 1); }
      else if (e.key === 'Enter') { const ls = linhas(); if (sel >= 0 && ls[sel]) { e.preventDefault(); ls[sel].click(); } }
    });
    const open = () => { box.hidden = false; document.body.classList.add('svf-open'); if (!inp.value.trim()) { list.innerHTML = cmdHtml('') + DICA; marcar(0); } else run(); inp.focus(); inp.select(); };
    const PH = inp.placeholder;
    const close = () => { box.hidden = true; document.body.classList.remove('svf-open'); if (modoEmp) { modoEmp = false; inp.placeholder = PH; inp.value = ''; } };
    inp.addEventListener('input', () => { clearTimeout(tt); tt = setTimeout(run, 220); });
    chips.addEventListener('click', e => { const b = e.target.closest('[data-f]'); if (b) { filtro = b.dataset.f; paint(); } });
    box.addEventListener('mousedown', e => { if (e.target === box) close(); });
    document.addEventListener('keydown', e => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') { e.preventDefault(); box.hidden ? open() : close(); }
      else if (e.key === 'Escape' && !box.hidden) { e.preventDefault(); close(); }
    });
    const fb = document.getElementById('abFind'); if (fb) fb.onclick = open;
    window.DMF.buscar = v => { open(); if (v) { inp.value = v; run(); } };
    window.DMF.trocarEmpresa = () => { modoEmp = true; inp.value = ''; inp.placeholder = 'Nome ou CNPJ da empresa…'; chips.innerHTML = ''; box.hidden = false; document.body.classList.add('svf-open'); list.innerHTML = cmdHtml(''); marcar(0); inp.focus(); };
  }

  // a sessão (cookie) nasce no /api/bootstrap que a própria página chama; aberta direto num link, a
  // lista de empresas pode responder 401 antes disso. Tenta de novo em vez de chamar outro bootstrap
  // (um segundo bootstrap trocaria o token CSRF que a página já guardou).
  const companies = (n = 0) => fetch('/api/v4/companies', { credentials: 'same-origin', cache: 'no-store' })
    .then(r => (r.status === 401 || r.status === 403) && n < 8 ? new Promise(ok => setTimeout(ok, 350)).then(() => companies(n + 1)) : r);
  if (!home) companies().then(r => r.ok ? r.json() : null).then(d => {
    if (!d) return;                                           // falha de rede/sessão: não expulsa da página
    const c = (d.companies || []).find(x => x.id === cid);
    if (!c) { location.replace('/'); return; }
    window.DMF.companyName = c.name; window.DMF.empresas = d.companies || [];
    // v3.0.196: visões da empresa (seletor ao lado do nome, só quando há mais de uma)
    if (!document.querySelector('script[src="/assets/visoes.js"]')) { const sv = document.createElement('script'); sv.src = '/assets/visoes.js'; sv.defer = true; document.head.appendChild(sv); }
    const co = document.getElementById('abCo');
    if (co) { co.textContent = c.name; co.title = c.name + ' · clique para trocar de empresa';
      // v3.0.204: logo da empresa ao lado do nome, em todas as telas (só aparece se a empresa tiver logo)
      { const lg = new Image(); lg.className = 'ab-lg'; lg.alt = ''; lg.onload = () => { if (!co.querySelector('.ab-lg')) co.prepend(lg); }; lg.src = '/api/v22/company/' + encodeURIComponent(cid) + '/logo'; }
      if ((d.companies || []).length > 1) { co.classList.add('ab-co-troca'); co.setAttribute('role', 'button'); co.tabIndex = 0;
        const t = () => window.DMF.trocarEmpresa && window.DMF.trocarEmpresa();
        co.addEventListener('click', t); co.addEventListener('keydown', e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); t(); } }); } }
  }).catch(() => {});
  // v3.0.30 (hospital): pergunta ao servidor se esta empresa tem a controladoria hospitalar liberada para este usuário
  // v3.0.190: nas telas do Saldovera Saúde a aba da contabilidade hospitalar não entra (as esferas não se misturam)
  if (!home && cid && active !== 'hospital' && active !== 'convenios' && !String(active).startsWith('saude')) companies().then(() => fetch('/api/v330/hospital/ativo?c=' + encodeURIComponent(cid), { credentials: 'same-origin', cache: 'no-store' }))
    .then(r => r && r.ok ? r.json() : null).then(j => {
      if (!j || !j.ativo) return;
      const nav = el.querySelector('.ab-tabs'); if (!nav || nav.querySelector('a[href^="/hospital"]')) return;
      const a = document.createElement('a'); a.href = '/hospital' + q(cid); a.textContent = 'Hospital';
      const p = nav.querySelector(':scope > a'); if (p) p.after(a); else nav.appendChild(a);
      window.dispatchEvent(new Event('resize'));
    }).catch(() => {});
})();

/* v3.0.87: uso das telas, sem dado de empresa. Avisa ao servidor que a tela abriu (e em quanto tempo), os cliques em
   "Próximo passo" e os erros de JavaScript (até 5 por página). O servidor só soma contadores por dia e tela; o
   administrador vê o resumo em Usuários. Falhar aqui nunca atrapalha a tela. */
(function uso() {
  const tela = (location.pathname.replace(/^\/+|\/+$/g, '') || 'empresas').toLowerCase().replace(/[^a-z0-9-]/g, '-').slice(0, 30);
  if (!/^[a-z]/.test(tela) || tela === 'entrar' || tela === 'ativar' || tela === 'redefinir') return;
  const manda = d => { try { fetch('/api/v387/uso', { method: 'POST', credentials: 'same-origin', keepalive: true, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(Object.assign({ tela }, d)) }).catch(() => {}); } catch (_) {} };
  const abriu = () => setTimeout(() => manda({ evento: 'abrir', ms: Math.round(performance.now()) }), 1500);   // depois do bootstrap da sessão
  if (document.readyState === 'complete') abriu(); else addEventListener('load', abriu, { once: true });
  let erros = 0;
  const erro = m => { if (erros++ < 5) manda({ evento: 'erro', msg: String(m || '').slice(0, 300) }); };
  addEventListener('error', e => { if (e && e.message) erro(e.message); });
  addEventListener('unhandledrejection', e => { const r = e && e.reason; if (r && r.name !== 'AbortError' && !r.status) erro((r && r.message) || r); });
  document.addEventListener('click', e => { if (e.target.closest && e.target.closest('.px-ir')) manda({ evento: 'passo' }); }, true);
})();
