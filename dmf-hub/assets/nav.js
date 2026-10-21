/* DMF Hub — barra superior comum. Uso: <div id="appbar" data-active="radar"></div> antes dos scripts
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
  const q = c => '?c=' + encodeURIComponent(c);
  const esc = s => String(s ?? '').replace(/[&<>"']/g, ch => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[ch]));
  const TOOLS = [['painel', 'Painel', '/empresa'], ['conciliar', 'Conciliação', '/conciliar'], ['radar', 'Radar 360', '/radar'],
                 ['demonstrativos', 'Demonstrativos', '/demonstrativos'], ['fiscal', 'Fiscal × Contábil', '/workspace#fiscal']];
  // cada aba fica presa à própria empresa: o endereço sempre leva ?c= (outra aba aberta com outra
  // empresa muda o "último usado", mas nunca a empresa desta aba)
  if (cid && !home && params.get('c') !== cid) { params.set('c', cid); params.delete('empresa'); history.replaceState(null, '', location.pathname + '?' + params + location.hash); }
  window.DMF = { cid: home ? '' : cid, companyName: '' };
  if (!el) return;
  const active = el.dataset.active;
  el.className = 'appbar';
  el.setAttribute('role', 'navigation');
  el.setAttribute('aria-label', 'Navegação');
  el.innerHTML = `<a class="ab-brand" href="/" aria-label="DMF Hub, lista de empresas"><span class="ab-mark" aria-hidden="true">D</span><span class="ab-name">DMF Hub</span></a>` +
    (home ? '' : `<a class="ab-back" href="/" title="Voltar à lista de empresas"><svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M15 18l-6-6 6-6"/></svg><span>Empresas</span></a><span class="ab-co" id="abCo"></span>
      <nav class="ab-tabs">${TOOLS.map(([k, label, href]) => `<a href="${href.includes('#') ? href.replace('#', q(cid) + '#') : href + q(cid)}"${k === active ? ' aria-current="page"' : ''}>${esc(label)}</a>`).join('')}</nav>`);
  if (!home) fetch('/api/v4/companies', { credentials: 'same-origin', cache: 'no-store' }).then(r => r.ok ? r.json() : null).then(d => {
    const c = d && (d.companies || []).find(x => x.id === cid);
    if (!c) { location.replace('/'); return; }
    window.DMF.companyName = c.name;
    const co = document.getElementById('abCo'); if (co) { co.textContent = c.name; co.title = c.name; }
  }).catch(() => {});
})();
