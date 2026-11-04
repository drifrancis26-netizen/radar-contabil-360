/* Saldovera v3.0.31 — camada de experiência comum a todas as telas (carregada pela barra, nav.js):
   - barra de progresso fina no topo enquanto a tela busca dados (só aparece se demorar mais de 0,15 s);
   - pré-carregamento das telas das ferramentas quando o mouse passa no link (navegação quase instantânea);
     só páginas da aplicação; nunca downloads nem API (um download tem efeito: grava trilha de exportação);
   - "/" abre a central de comandos e busca (Ctrl+K), fora de campos de texto.
   Nada aqui muda dados ou regras: é só apresentação. */
(function () {
  'use strict';
  if (window.SVUx) return; window.SVUx = 1;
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
    fiscal: 'Fiscal × Contábil', provisao: 'Provisões do SPED', ecd: 'ECD', agentes: 'Agentes' };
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
})();
