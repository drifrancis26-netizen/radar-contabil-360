/* Saldovera v3.0.31 — camada de experiência comum a todas as telas (carregada pela barra, nav.js):
   - barra de progresso fina no topo enquanto a tela busca dados (só aparece se demorar mais de 0,15 s);
   - pré-carregamento das telas das ferramentas quando o mouse passa no link (navegação quase instantânea);
     só páginas da aplicação; nunca downloads nem API (um download tem efeito: grava trilha de exportação);
   - "/" abre a central de comandos e busca (Ctrl+K), fora de campos de texto.
   Nada aqui muda dados ou regras: é só apresentação. */
(function () {
  'use strict';
  if (window.SVUx) return; window.SVUx = {};
  // ---------------------------------------------------------------- barra de progresso
  const bar = document.createElement('div'); bar.id = 'svProg'; bar.setAttribute('aria-hidden', 'true');
  const pronto = () => document.body.appendChild(bar);
  if (document.body) pronto(); else document.addEventListener('DOMContentLoaded', pronto);
  let pend = 0, tShow = 0, tHide = 0, w = 0, tick = 0;
  const avanca = () => { w = w + (90 - w) * .08; bar.style.transform = `scaleX(${w / 100})`; tick = requestAnimationFrame(avanca); };
  const inicio = () => {
    if (pend++ > 0) return;
    clearTimeout(tHide);
    tShow = setTimeout(() => { w = 8; bar.className = 'on'; cancelAnimationFrame(tick); avanca(); }, 150);
  };
  const fim = () => {
    if (--pend > 0) return; pend = 0;
    clearTimeout(tShow);
    if (!bar.classList.contains('on')) return;
    cancelAnimationFrame(tick); bar.style.transform = 'scaleX(1)'; bar.className = 'on done';
    tHide = setTimeout(() => { bar.className = ''; bar.style.transform = 'scaleX(0)'; }, 320);
  };
  const orig = window.fetch;
  if (orig) window.fetch = function (input, init) {
    const url = typeof input === 'string' ? input : (input && input.url) || '';
    const conta = /\/api\//.test(url) && !/minhas-ferramentas|\/busca\?|bootstrap/.test(url);
    if (conta) inicio();
    const p = orig.apply(this, arguments);
    if (conta) p.then(fim, fim);
    return p;
  };
  // ---------------------------------------------------------------- pré-carregamento das telas
  const TELAS = /^\/(conciliar|radar|razao|demonstrativos|apuracao|fiscal|provisao|ecd|agentes|empresa|calendario|controle|cadastros|usuarios)\/?$/;
  const feitos = new Set();
  const prefetch = a => {
    try {
      const u = new URL(a.href, location.href);
      if (u.origin !== location.origin || !TELAS.test(u.pathname) || feitos.has(u.href) || a.hasAttribute('download')) return;
      feitos.add(u.href);
      const l = document.createElement('link'); l.rel = 'prefetch'; l.href = u.href; l.as = 'document'; document.head.appendChild(l);
    } catch (_) { /* link inválido: ignora */ }
  };
  let tp = 0;
  document.addEventListener('pointerover', e => { const a = e.target.closest && e.target.closest('a[href]'); if (!a) return; clearTimeout(tp); tp = setTimeout(() => prefetch(a), 70); }, { passive: true });
  document.addEventListener('focusin', e => { const a = e.target.closest && e.target.closest('a[href]'); if (a) prefetch(a); });
  // ---------------------------------------------------------------- continuar de onde parou (por empresa, neste computador)
  const NOMES = { conciliar: 'Conciliação', radar: 'Radar 360', razao: 'Razão', demonstrativos: 'Demonstrativos', apuracao: 'Apuração',
    fiscal: 'Fiscal × Contábil', provisao: 'Provisões', ecd: 'ECD', agentes: 'Agentes' };
  const KEY = 'sv.recentes';
  const ler = () => { try { return JSON.parse(localStorage.getItem(KEY) || '{}') || {}; } catch (_) { return {}; } };
  const cid = new URLSearchParams(location.search).get('c') || '';
  const tela = location.pathname.replace(/^\/|\/$/g, '');
  if (cid && NOMES[tela]) {
    try {
      const r = ler(); const lst = (r[cid] || []).filter(x => x.t !== tela);
      lst.unshift({ t: tela, at: Date.now(), u: location.pathname + location.search });
      r[cid] = lst.slice(0, 4);
      const ks = Object.keys(r); if (ks.length > 60) delete r[ks[0]];
      localStorage.setItem(KEY, JSON.stringify(r));
    } catch (_) { /* sem armazenamento: só não mostra */ }
  }
  const quando = ms => { const m = Math.round((Date.now() - ms) / 60000); if (m < 1) return 'agora'; if (m < 60) return `há ${m} min`;
    const h = Math.round(m / 60); if (h < 24) return `há ${h} h`; const d = Math.round(h / 24); return d === 1 ? 'ontem' : `há ${d} dias`; };
  const faixa = () => {
    const alvo = document.getElementById('close'); if (!alvo || document.getElementById('svRecentes')) return;
    const lst = (ler()[cid] || []).filter(x => NOMES[x.t]).slice(0, 3); if (!lst.length) return;
    const esc = s => String(s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
    const d = document.createElement('div'); d.id = 'svRecentes'; d.className = 'sv-recentes';
    d.innerHTML = '<span class="sv-rec-t">Continuar de onde parou</span>' + lst.map(x => `<a href="${esc(x.u)}"><b>${esc(NOMES[x.t])}</b><small>${quando(x.at)}</small></a>`).join('')
      + '<span class="sv-rec-k"><kbd>Ctrl</kbd> <kbd>K</kbd> ou <kbd>/</kbd> para ir a qualquer tela</span>';
    alvo.parentNode.insertBefore(d, alvo);
  };
  if (cid && tela === 'empresa') { if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', faixa); else faixa(); setTimeout(faixa, 1200); }
  // ---------------------------------------------------------------- atalho "/"
  document.addEventListener('keydown', e => {
    if (e.key !== '/' || e.ctrlKey || e.metaKey || e.altKey) return;
    const t = e.target, tag = (t && t.tagName) || '';
    if (/INPUT|TEXTAREA|SELECT/.test(tag) || (t && t.isContentEditable)) return;
    if (window.DMF && DMF.buscar) { e.preventDefault(); DMF.buscar(); }
  });
  // ---------------------------------------------------------------- painel de atalhos do teclado
  const ATALHOS = [['Ctrl', 'K'], ['/'], ['?'], ['F1'], ['Esc'], ['↑', '↓'], ['Enter']];
  const DESC = ['Central de comandos e busca: ir para uma tela, trocar de empresa, procurar um valor',
    'O mesmo, fora de campos de texto', 'Ajuda desta tela', 'Ajuda desta tela', 'Fechar janela, busca ou ajuda',
    'Escolher na central de comandos', 'Abrir o que está escolhido'];
  function atalhos() {
    let d = document.getElementById('svAtalhos');
    if (!d) {
      d = document.createElement('dialog'); d.id = 'svAtalhos'; d.className = 'sv-atalhos';
      d.innerHTML = '<h2>Atalhos do teclado</h2><table>' + ATALHOS.map((k, i) => `<tr><td>${k.map(x => `<kbd>${x}</kbd>`).join(' ')}</td><td>${DESC[i]}</td></tr>`).join('') +
        '</table><p>Na barra, clique no nome da empresa para trocar de empresa sem sair da tela.</p><form method="dialog"><button class="btn primary" autofocus>Fechar</button></form>';
      d.addEventListener('click', e => { if (e.target === d) d.close(); });
      document.body.appendChild(d);
    }
    if (d.showModal) d.showModal(); else d.setAttribute('open', '');
  }
  // ---------------------------------------------------------------- sino de prazos (Calendário) da empresa aberta
  function sino() {
    const find = document.getElementById('abFind');
    if (!cid || !find || document.getElementById('abBell')) return;
    fetch('/api/v20/calendario', { credentials: 'same-origin', cache: 'no-store' }).then(r => r.ok ? r.json() : null).then(j => {
      if (!j || !j.itens) return;
      const hoje = j.hoje, lim = new Date(new Date(hoje + 'T12:00:00').getTime() + 7 * 864e5).toISOString().slice(0, 10);
      const meus = j.itens.map(it => ({ ...it, e: (it.empresas || []).find(x => x.id === cid) }))
        .filter(it => it.e && !it.e.status && it.data <= lim).sort((a, b) => a.data.localeCompare(b.data));
      const atras = meus.filter(it => it.data < hoje).length;
      const b = document.createElement('button'); b.type = 'button'; b.id = 'abBell'; b.className = 'ab-bell' + (atras ? ' atras' : '');
      b.title = meus.length ? `Prazos pendentes: ${atras ? `${atras} atrasado(s)` : ''}${atras && meus.length > atras ? ' e ' : ''}${meus.length > atras ? `${meus.length - atras} nos próximos 7 dias` : ''}` : 'Sem prazos pendentes nos próximos 7 dias';
      b.setAttribute('aria-label', b.title);
      b.innerHTML = '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M6 8a6 6 0 1 1 12 0c0 7 3 8 3 8H3s3-1 3-8M10.3 21a1.9 1.9 0 0 0 3.4 0"/></svg>' + (meus.length ? `<span class="ab-bell-n">${meus.length}</span>` : '');
      find.parentNode.insertBefore(b, find);
      const pn = document.createElement('div'); pn.className = 'sv-bell-pn'; pn.hidden = true; pn.setAttribute('role', 'dialog'); pn.setAttribute('aria-label', 'Prazos da empresa');
      const br = iso => iso.split('-').reverse().join('/');
      const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
      pn.innerHTML = '<div class="sv-bell-h">Prazos desta empresa <small>atrasados e próximos 7 dias</small></div>' + (meus.length ? meus.slice(0, 8).map(it =>
        `<a class="sv-bell-i${it.data < hoje ? ' atras' : ''}" href="/calendario"><b>${esc(it.nome)}</b><span>${esc(it.rotulo_comp || it.competencia || '')}</span><em>${it.data < hoje ? 'atrasado · ' : it.data === hoje ? 'hoje · ' : ''}${br(it.data)}</em></a>`).join('')
        : '<p class="sv-bell-v">Nada pendente nos próximos 7 dias.</p>') + '<a class="sv-bell-f" href="/calendario">Abrir o Calendário</a>';
      document.body.appendChild(pn);
      const pos = () => { const r = b.getBoundingClientRect(); pn.style.top = (r.bottom + 8) + 'px'; pn.style.right = Math.max(8, innerWidth - r.right - 8) + 'px'; };
      b.addEventListener('click', e => { e.stopPropagation(); pos(); pn.hidden = !pn.hidden; });
      document.addEventListener('click', e => { if (!pn.contains(e.target)) pn.hidden = true; });
      document.addEventListener('keydown', e => { if (e.key === 'Escape') pn.hidden = true; });
    }).catch(() => {});
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', sino); else setTimeout(sino, 0);
  // ---------------------------------------------------------------- v3.0.78: botão "processando" até a resposta do servidor
  // O botão clicado que dispara um envio (POST/PUT/PATCH/DELETE à API) mostra que está processando e não aceita
  // clique duplo; ao responder, um brilho verde (confirmado) ou um balanço curto (falhou). Não mexe em disabled:
  // quem decide se o botão volta a valer é a própria tela.
  let ultimo = null, quandoClicou = 0;
  document.addEventListener('click', e => {
    const b = e.target.closest && e.target.closest('button,.btn,[role=button]');
    if (!b || b.closest('form[method=dialog]')) return;
    ultimo = b; quandoClicou = performance.now();
  }, true);
  const envio = window.fetch;
  if (envio) window.fetch = function (input, init) {
    const url = typeof input === 'string' ? input : (input && input.url) || '';
    const metodo = String((init && init.method) || (input && input.method) || 'GET').toUpperCase();
    const b = (metodo !== 'GET' && metodo !== 'HEAD' && /\/api\//.test(url) && ultimo && performance.now() - quandoClicou < 800 && document.contains(ultimo)) ? ultimo : null;
    if (b) { ultimo = null; b.classList.remove('sv-feito', 'sv-falhou'); b.classList.add('sv-ocupado'); b.setAttribute('aria-busy', 'true'); }
    const p = envio.apply(this, arguments);
    if (b) {
      const fim = ok => { b.classList.remove('sv-ocupado'); b.removeAttribute('aria-busy'); void b.offsetWidth; b.classList.add(ok ? 'sv-feito' : 'sv-falhou');
        setTimeout(() => b.classList.remove('sv-feito', 'sv-falhou'), 950); };
      p.then(r => fim(r && r.ok), () => fim(false));
    }
    return p;
  };
  // ---------------------------------------------------------------- v3.0.78: voltar devolve a posição da tela
  // Guarda a rolagem por endereço (empresa, competência e filtros vão no endereço) nesta aba; ao voltar com o botão
  // Voltar do navegador, devolve a posição assim que a tela tiver altura para isso (até 3 s ou até a pessoa rolar).
  const chaveRol = () => 'sv.rol.' + location.pathname + location.search + location.hash;
  const guardar = () => { try { sessionStorage.setItem(chaveRol(), String(Math.round(scrollY))); } catch (_) {} };
  addEventListener('pagehide', guardar);
  document.addEventListener('visibilitychange', () => { if (document.visibilityState === 'hidden') guardar(); });
  document.addEventListener('click', e => { const a = e.target.closest && e.target.closest('a[href]'); if (a) guardar(); }, true);
  try {
    const nav = performance.getEntriesByType && performance.getEntriesByType('navigation')[0];
    const y = +(sessionStorage.getItem(chaveRol()) || 0);
    if (nav && nav.type === 'back_forward' && y > 0) {
      if ('scrollRestoration' in history) history.scrollRestoration = 'manual';
      let mexeu = false; const parar = () => { mexeu = true; };
      addEventListener('wheel', parar, { once: true, passive: true }); addEventListener('touchstart', parar, { once: true, passive: true });
      addEventListener('keydown', parar, { once: true });
      const t0 = performance.now();
      const tenta = () => {
        if (mexeu) return;
        if (document.documentElement.scrollHeight - innerHeight >= y - 4) { scrollTo({ top: y, behavior: 'instant' }); return; }
        if (performance.now() - t0 < 3000) setTimeout(tenta, 120);
      };
      if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', tenta); else tenta();
    }
  } catch (_) { /* sem armazenamento: o navegador decide */ }
  window.SVUx = { atalhos };
})();
