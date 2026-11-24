/* v2.1.0 — modo servidor: menu do usuário na barra (nome, Usuários, trocar senha, sair) e volta para a tela Entrar
   quando a sessão acaba. No modo local (Windows) não faz nada. Carregado pelo nav.js. */
(function () {
  'use strict';
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const irEntrar = () => { location.replace('/entrar?volta=' + encodeURIComponent(location.pathname + location.search)); };
  // sessão expirada em qualquer chamada → tela Entrar (o servidor marca essas respostas)
  const original = window.fetch.bind(window);
  window.fetch = async (...a) => { const r = await original(...a); if (r.status === 401 && r.headers.get('X-Saldovera-Login')) irEntrar(); return r; };

  original('/api/auth/eu', { credentials: 'same-origin', cache: 'no-store' }).then(r => r.ok ? r.json() : null).then(eu => {
    if (!eu || eu.modo !== 'servidor') return;
    document.documentElement.dataset.modo = 'servidor';
    const onde = document.getElementById('rodapeOnde');
    if (onde) onde.textContent = 'Os dados ficam no servidor do escritório, acessível só com login. Nada é lançado no sistema contábil pelo Saldovera.';
    const bar = document.getElementById('appbar'); if (!bar) return;
    const ini = (eu.nome || '?').trim().split(/\s+/).map(p => p[0]).slice(0, 2).join('').toUpperCase();
    const box = document.createElement('div'); box.className = 'ab-conta';
    box.innerHTML = `<button type="button" class="ab-conta-b" aria-haspopup="true" aria-expanded="false" title="${esc(eu.nome)}"><span class="ab-ini" aria-hidden="true">${esc(ini)}</span><span class="ab-conta-n">${esc(eu.nome.split(' ')[0])}</span></button>
      <div class="ab-conta-m" role="menu" hidden><p>${esc(eu.nome)}<br>${esc(eu.email)}</p>
      ${eu.papel === 'admin' ? '<a role="menuitem" href="/usuarios">Usuários e acessos</a>' : ''}
      <a role="menuitem" href="/usuarios#senha">Trocar minha senha</a>
      <button type="button" role="menuitem" data-sair>Sair</button></div>`;
    const tema = bar.querySelector('.ab-theme'); (tema || bar.lastElementChild).after(box);
    const b = box.querySelector('.ab-conta-b'), m = box.querySelector('.ab-conta-m');
    const fecha = () => { m.hidden = true; b.setAttribute('aria-expanded', 'false'); };
    b.onclick = () => { m.hidden = !m.hidden; b.setAttribute('aria-expanded', String(!m.hidden)); };
    document.addEventListener('click', e => { if (!box.contains(e.target)) fecha(); });
    box.addEventListener('keydown', e => { if (e.key === 'Escape') { fecha(); b.focus(); } });
    box.querySelector('[data-sair]').onclick = async () => {
      try {
        const { csrf } = await (await original('/api/bootstrap', { credentials: 'same-origin', cache: 'no-store' })).json();
        await original('/api/auth/sair', { method: 'POST', credentials: 'same-origin', headers: { 'x-dmf-csrf': csrf } });
      } catch (_) { /* sai mesmo assim */ }
      location.replace('/entrar');
    };
  }).catch(() => {});
})();
