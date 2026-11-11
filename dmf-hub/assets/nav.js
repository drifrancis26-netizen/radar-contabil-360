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
  const HOME = [['empresas', 'Empresas', '/'], ['controle', 'Controle de documentos', '/controle'], ['calendario', 'Calendário', '/calendario']];
  const home = el && (HOME.some(([k]) => k === el.dataset.active) || el.dataset.active === 'usuarios');
  if (!cid && !home) { location.replace('/'); return; }
  if (cid && !home) { store('dmf_company_selected', cid); store('dmf.cid', cid); store('dmf.conciliar.cid', cid); }
  const APP = 'Saldovera';                                   // nome do produto: só aqui e nos <title>
  const q = c => '?c=' + encodeURIComponent(c);
  const esc = s => String(s ?? '').replace(/[&<>"']/g, ch => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[ch]));
  // v3.0.75: abas na ordem da rotina do escritório, agrupadas por seção (o separador fino marca a troca de seção)
  const TOOLS = [['painel', 'Painel', '/empresa'],
                 ['conciliar', 'Conciliação', '/conciliar'], ['provisao', 'Provisões', '/provisao'], ['fiscal', 'Fiscal × Contábil', '/fiscal'],
                 ['razao', 'Razão', '/razao'], ['apuracao', 'Apuração', '/apuracao'], ['ecd', 'ECD', '/ecd'],
                 ['radar', 'Radar 360', '/radar'], ['controladoria', 'Controladoria', '/controladoria'], ['demonstrativos', 'Demonstrativos', '/demonstrativos'],
                 ['agentes', 'Agentes', '/agentes']];
  const SECAO = { painel: 'Painel da empresa', conciliar: 'Operação contábil', provisao: 'Operação contábil', fiscal: 'Operação contábil',
                  razao: 'Fechamento', apuracao: 'Fechamento', ecd: 'Fechamento', radar: 'Análises', controladoria: 'Análises',
                  demonstrativos: 'Análises', agentes: 'Configurações', hospital: 'Análises',
                  empresas: 'Carteira', controle: 'Documentos', calendario: 'Carteira', usuarios: 'Configurações' };
  // palavras do analista para a central de comandos ("importar extrato", "classificar XML", "abrir razão"…)
  const VOCAB = { conciliar: 'importar extrato financeiro ofx conciliar banco movimentos lancamentos aprovar arquivos do mes lote txt exportar dominio',
                  provisao: 'provisionar provisao notas xml sieg classificar ncm fornecedor imobilizado mv entradas',
                  fiscal: 'fiscal contabil confronto notas saidas entradas cfop', razao: 'razao abrir conta lancamentos conferir lote composicao saldo',
                  apuracao: 'apuracao impostos pis cofins irpj csll', ecd: 'ecd sped contabil', radar: 'radar indicadores alertas fechamento pendencias',
                  controladoria: 'controladoria balancete gerencial centro de custo orcamento dre', demonstrativos: 'demonstrativos balanco dre relatorios',
                  agentes: 'agentes leitor layout ia ensinar', painel: 'painel fechamento pendencias resumo empresa' };
  // v3.0.30 (hospital): aba Hospital (controladoria hospitalar) só na empresa do hospital e só para administrador; o servidor confirma
  if (el && el.dataset.active === 'hospital') TOOLS.splice(1, 0, ['hospital', 'Hospital', '/hospital']);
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
  if (!document.querySelector('link[href="/assets/refino.css"]')) {
    const r = document.createElement('link'); r.rel = 'stylesheet'; r.href = '/assets/refino.css'; document.head.appendChild(r); }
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
    (home ? `<nav class="ab-tabs">${HOME.map(([k, label, href]) => `<a href="${href}"${k === el.dataset.active ? ' aria-current="page"' : ''}>${esc(label)}${k === el.dataset.active ? '<span class="ab-ind" aria-hidden="true"></span>' : ''}</a>`).join('')}</nav>` : `<a class="ab-back" href="${back[0]}" title="${back[2]}"><svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M15 18l-6-6 6-6"/></svg><span>${back[1]}</span></a><span class="ab-co" id="abCo"></span>
      <nav class="ab-tabs" aria-label="Ferramentas da empresa">${TOOLS.map(([k, label, href], i) => (i && SECAO[k] !== SECAO[TOOLS[i - 1][0]] ? '<span class="ab-sep" aria-hidden="true"></span>' : '') + `<a href="${href.includes('#') ? href.replace('#', q(cid) + '#') : href + q(cid)}" title="${esc(SECAO[k] + ' › ' + label)}"${k === active ? ' aria-current="page"' : ''}>${esc(label)}${k === active ? '<span class="ab-ind" aria-hidden="true"></span>' : ''}</a>`).join('')}</nav>` + FIND_BTN) + THEME_BTN;
  /* v3.0.75: trilha "seção › tela" com o contexto em uso (competência, conta) logo abaixo da barra. Cada tela informa o
     contexto por SVContexto.definir({competencia:'2026-09', conta:'Santander 1300...'}); ele vale só nesta aba
     (sessionStorage), então duas empresas em abas diferentes nunca se misturam. */
  // v3.0.75: "Pular para o conteúdo" (primeiro Tab da página leva direto à área principal, passando a barra)
  const quandoPronto = f => document.readyState === 'loading' ? document.addEventListener('DOMContentLoaded', f) : f();
  quandoPronto(function pular() {
    const m = document.querySelector('main'); if (!m) return;
    if (!m.id) m.id = 'conteudo';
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
    const off = new Set((j && j.bloqueadas) || []); if (!off.size) return;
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
    mais.innerHTML = '<button type="button" class="ab-more-b" aria-haspopup="true" aria-expanded="false">Mais<svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" aria-hidden="true"><path d="m6 9 6 6 6-6"/></svg></button><div class="ab-more-m" role="menu" hidden></div>';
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
      <div class="svf-chips" id="svfChips"></div><div class="svf-list" id="svfList"><p class="svf-hint">Procura no extrato, no financeiro, nas notas da Domínio, no Razão e no Balancete desta empresa.<br>Valor acha o valor exato, com ou sem sinal; texto precisa ter todas as palavras.</p></div></div>`;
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
        { tipo: 'ir', t: 'Controle de documentos', h: '/controle', extra: 'documentos clientes cobrar', so: () => !off.has('controle') }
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
    const co = document.getElementById('abCo');
    if (co) { co.textContent = c.name; co.title = c.name + ' · clique para trocar de empresa';
      if ((d.companies || []).length > 1) { co.classList.add('ab-co-troca'); co.setAttribute('role', 'button'); co.tabIndex = 0;
        const t = () => window.DMF.trocarEmpresa && window.DMF.trocarEmpresa();
        co.addEventListener('click', t); co.addEventListener('keydown', e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); t(); } }); } }
  }).catch(() => {});
  // v3.0.30 (hospital): pergunta ao servidor se esta empresa tem a controladoria hospitalar liberada para este usuário
  if (!home && cid && active !== 'hospital') companies().then(() => fetch('/api/v330/hospital/ativo?c=' + encodeURIComponent(cid), { credentials: 'same-origin', cache: 'no-store' }))
    .then(r => r && r.ok ? r.json() : null).then(j => {
      if (!j || !j.ativo) return;
      const nav = el.querySelector('.ab-tabs'); if (!nav || nav.querySelector('a[href^="/hospital"]')) return;
      const a = document.createElement('a'); a.href = '/hospital' + q(cid); a.textContent = 'Hospital';
      const p = nav.querySelector(':scope > a'); if (p) p.after(a); else nav.appendChild(a);
      window.dispatchEvent(new Event('resize'));
    }).catch(() => {});
})();
