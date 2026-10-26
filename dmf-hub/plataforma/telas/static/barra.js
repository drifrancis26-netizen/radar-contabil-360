/* Saldovera plataforma — injetado nas telas do escritório: quem está logado, sair, equipe/painel e, no acesso de
   suporte, a faixa com o ambiente aberto e o modo (somente leitura ou alterações habilitadas). */
(function () {
  'use strict';
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const f0 = window.fetch.bind(window);
  window.fetch = async (...a) => { const r = await f0(...a); if (r.status === 401 && r.headers.get('X-Saldovera-Login')) location.replace('/_sv/entrar?volta=' + encodeURIComponent(location.pathname + location.search)); return r; };
  const post = (url, corpo, csrf) => f0(url, { method: 'POST', credentials: 'same-origin', headers: { 'content-type': 'application/json', 'x-sv-csrf': csrf }, body: JSON.stringify(corpo || {}) })
    .then(async r => { if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || 'Falhou'); return r.json(); });
  f0('/_sv/api/eu', { credentials: 'same-origin', cache: 'no-store' }).then(r => r.ok ? r.json() : null).then(eu => {
    if (!eu) return;
    const amb = eu.ambiente || {};
    // outro ambiente aberto neste navegador: esquece a empresa escolhida no anterior
    try { if (localStorage.getItem('sv.amb') !== amb.id) { Object.keys(localStorage).filter(k => /^dmf/.test(k)).forEach(k => localStorage.removeItem(k)); localStorage.setItem('sv.amb', amb.id || ''); if (location.pathname !== '/') { location.replace('/'); return; } } } catch (_) { /* sem armazenamento */ }
    const onde = document.getElementById('rodapeOnde');
    if (onde) onde.textContent = `Dados do escritório ${amb.nome || ''}, num banco só dele e acessível só com login. Nada é lançado na Domínio pelo Saldovera.`;
    const bar = document.getElementById('appbar');
    const ini = (eu.nome || '?').trim().split(/\s+/).map(p => p[0]).slice(0, 2).join('').toUpperCase();
    const box = document.createElement('div'); box.className = 'svp-conta';
    box.innerHTML = `<button type="button" class="svp-b" aria-haspopup="true" aria-expanded="false"><span class="svp-ini" aria-hidden="true">${esc(ini)}</span><span class="svp-n">${esc(eu.nome.split(' ')[0])}</span></button>
      <div class="svp-m" role="menu" hidden><p><b>${esc(eu.nome)}</b><br>${esc(eu.email)}<br>${esc(amb.nome || '')}${eu.suporte ? ' (suporte)' : eu.papel === 'admin' ? ' · administrador' : ''}</p>
      ${eu.papel === 'admin' && !eu.suporte ? '<a role="menuitem" href="/_sv/equipe">Equipe e acessos</a>' : ''}
      ${eu.superadmin ? '<a role="menuitem" href="/_sv/painel">Painel da plataforma</a>' : ''}
      <a role="menuitem" href="/_sv/conta">Minha conta</a><button type="button" role="menuitem" data-sair>Sair</button></div>`;
    if (bar) { const t = bar.querySelector('.ab-theme'); (t || bar.lastElementChild || bar).after(box); }
    else { box.style.cssText = 'position:fixed;top:10px;right:12px;z-index:95'; document.body.appendChild(box); }
    const b = box.querySelector('.svp-b'), m = box.querySelector('.svp-m');
    b.onclick = () => { m.hidden = !m.hidden; b.setAttribute('aria-expanded', String(!m.hidden)); };
    document.addEventListener('click', e => { if (!box.contains(e.target)) { m.hidden = true; b.setAttribute('aria-expanded', 'false'); } });
    box.addEventListener('keydown', e => { if (e.key === 'Escape') { m.hidden = true; b.focus(); } });
    box.querySelector('[data-sair]').onclick = async () => { try { await post('/_sv/api/sair', {}, eu.csrf); } catch (_) { /* sai */ } location.replace('/_sv/entrar?aviso=saiu'); };
    if (!eu.suporte) return;
    const f = document.createElement('div'); f.className = 'svp-sup' + (eu.escrita ? ' escrita' : ''); f.setAttribute('role', 'status');
    f.innerHTML = `<span>Ambiente de suporte: <b>${esc(amb.nome)}</b> · ${eu.escrita ? '<b>ALTERAÇÕES HABILITADAS</b>' : 'somente leitura'} · tudo fica registrado</span>
      <button type="button" data-e>${eu.escrita ? 'Voltar a somente leitura' : 'Habilitar alterações'}</button><button type="button" data-x>Sair do ambiente</button>`;
    document.body.appendChild(f);
    f.querySelector('[data-e]').onclick = async () => {
      let motivo = '';
      if (!eu.escrita) { motivo = prompt('O que você vai alterar neste escritório? (fica registrado e visível para o escritório)') || ''; if (motivo.trim().length < 5) return; }
      try { await post('/_sv/api/ambiente/escrita', { habilitar: !eu.escrita, motivo }, eu.csrf); location.reload(); } catch (e) { alert(e.message); }
    };
    f.querySelector('[data-x]').onclick = async () => { try { await post('/_sv/api/ambiente/sair', {}, eu.csrf); } catch (_) { /* segue */ } location.replace('/_sv/painel'); };
  }).catch(() => {});
})();
