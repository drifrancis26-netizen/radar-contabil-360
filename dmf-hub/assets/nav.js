/* Saldovera — barra superior comum. Uso: <div id="appbar" data-active="radar"></div> antes dos scripts
   da página. A empresa vem de ?c= (ou da última escolhida); sem empresa, volta para a lista.
   Expõe window.DMF = { cid, csrf(), companyName }. */
(function () {
  'use strict';
  const el = document.getElementById('appbar');
  const params = new URLSearchParams(location.search);
  const store = (k, v) => { try { if (v === undefined) return localStorage.getItem(k) || ''; localStorage.setItem(k, v); } catch (_) { return ''; } };
  let cid = params.get('c') || params.get('empresa') || store('dmf_company_selected') || store('dmf.cid');
  const home = el && el.dataset.active === 'empresas';
  if (!cid && !home) { location.replace('/'); return; }
  if (cid && !home) { store('dmf_company_selected', cid); store('dmf.cid', cid); store('dmf.conciliar.cid', cid); }
  const APP = 'Saldovera';                                   // nome do produto: só aqui e nos <title>
  const q = c => '?c=' + encodeURIComponent(c);
  const esc = s => String(s ?? '').replace(/[&<>"']/g, ch => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[ch]));
  const TOOLS = [['painel', 'Painel', '/empresa'], ['conciliar', 'Conciliação', '/conciliar'], ['radar', 'Radar 360', '/radar'],
                 ['razao', 'Razão', '/razao'], ['demonstrativos', 'Demonstrativos', '/demonstrativos'], ['fiscal', 'Fiscal × Contábil', '/workspace#fiscal']];
  // cada aba fica presa à própria empresa: o endereço sempre leva ?c= (outra aba aberta com outra
  // empresa muda o "último usado", mas nunca a empresa desta aba)
  if (cid && !home && params.get('c') !== cid) { params.set('c', cid); params.delete('empresa'); history.replaceState(null, '', location.pathname + '?' + params + location.hash); }
  window.DMF = { cid: home ? '' : cid, companyName: '', app: APP };
  if (!el) return;
  const active = el.dataset.active;
  el.className = 'appbar';
  // botão claro/escuro (theme.js guarda a escolha neste computador)
  const SUN = '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/></svg>';
  const MOON = '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M20 14.5A8 8 0 0 1 9.5 4a8 8 0 1 0 10.5 10.5z"/></svg>';
  const THEME_BTN = '<button type="button" class="ab-theme" id="abTheme"></button>';
  el.setAttribute('role', 'navigation');
  el.setAttribute('aria-label', 'Navegação');
  // dentro de uma ferramenta, voltar leva ao painel da empresa (as ferramentas); no painel, à lista de empresas
  const back = active === 'painel' ? ['/', 'Empresas', 'Voltar à lista de empresas'] : ['/empresa' + q(cid), 'Ferramentas', 'Voltar às ferramentas da empresa'];
  el.innerHTML = `<a class="ab-brand" href="/" aria-label="${APP}, lista de empresas"><img class="ab-mark" src="/assets/brand/saldovera-simbolo.svg" width="28" height="28" alt=""><span class="ab-name">${APP}</span></a>` +
    (home ? '' : `<a class="ab-back" href="${back[0]}" title="${back[2]}"><svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M15 18l-6-6 6-6"/></svg><span>${back[1]}</span></a><span class="ab-co" id="abCo"></span>
      <nav class="ab-tabs">${TOOLS.map(([k, label, href]) => `<a href="${href.includes('#') ? href.replace('#', q(cid) + '#') : href + q(cid)}"${k === active ? ' aria-current="page"' : ''}>${esc(label)}</a>`).join('')}</nav>`) + THEME_BTN;
  const tb = document.getElementById('abTheme');
  const paintTheme = () => { const dark = window.SVTheme && SVTheme.get() === 'dark'; tb.innerHTML = dark ? SUN : MOON; tb.title = dark ? 'Modo claro' : 'Modo escuro'; tb.setAttribute('aria-label', tb.title); };
  if (tb) { paintTheme(); tb.onclick = () => { if (window.SVTheme) { SVTheme.toggle(); paintTheme(); } }; document.addEventListener('sv-theme', paintTheme); }
  // a sessão (cookie) nasce no /api/bootstrap que a própria página chama; aberta direto num link, a
  // lista de empresas pode responder 401 antes disso. Tenta de novo em vez de chamar outro bootstrap
  // (um segundo bootstrap trocaria o token CSRF que a página já guardou).
  const companies = (n = 0) => fetch('/api/v4/companies', { credentials: 'same-origin', cache: 'no-store' })
    .then(r => (r.status === 401 || r.status === 403) && n < 8 ? new Promise(ok => setTimeout(ok, 350)).then(() => companies(n + 1)) : r);
  if (!home) companies().then(r => r.ok ? r.json() : null).then(d => {
    if (!d) return;                                           // falha de rede/sessão: não expulsa da página
    const c = (d.companies || []).find(x => x.id === cid);
    if (!c) { location.replace('/'); return; }
    window.DMF.companyName = c.name;
    const co = document.getElementById('abCo'); if (co) { co.textContent = c.name; co.title = c.name; }
  }).catch(() => {});
})();
