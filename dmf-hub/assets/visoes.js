/* Saldovera — v3.0.196: visões da empresa. Uma empresa pode guardar mais de um conjunto de dados lado a lado (por
   exemplo o consolidado e só o que está no sistema do cliente). Aqui ficam o seletor da barra superior, a criação e a
   troca de nome. Trocar de visão só muda o conjunto mostrado: nada é somado nem copiado entre elas.
   Expõe window.SVVisoes = { criar(cid, aoCriar), mapa() }. */
(function () {
  'use strict';
  if (window.SVVisoes) return;
  const esc = s => String(s ?? '').replace(/[&<>"']/g, ch => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[ch]));
  const csrf = () => fetch('/api/bootstrap', { credentials: 'same-origin', cache: 'no-store' }).then(r => r.json()).then(b => b.csrf || '');
  const post = async (url, body) => {
    const r = await fetch(url, { method: 'POST', credentials: 'same-origin', headers: { 'content-type': 'application/json', 'x-dmf-csrf': await csrf() }, body: JSON.stringify(body) });
    const b = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(typeof b.detail === 'string' ? b.detail : 'Não foi possível concluir');
    return b;
  };
  // pergunta o nome numa janela própria; resolve com o texto ou null (cancelou)
  function perguntar(titulo, texto, valor, acao, gravar) {
    return new Promise(ok => {
      const d = document.createElement('dialog'); d.className = 'dialog sv-visao-dlg';
      d.innerHTML = `<form method="dialog"><h2>${esc(titulo)}</h2><p class="muted">${esc(texto)}</p>
        <label class="fld">Nome da visão<input id="svVisaoNome" maxlength="40" required minlength="2" autocomplete="off" value="${esc(valor || '')}" placeholder="ex.: Só o sistema do cliente"></label>
        <p class="err" id="svVisaoErr" hidden></p>
        <div class="new-actions" style="display:flex;gap:8px;justify-content:flex-end"><button type="button" class="btn ghost" id="svVisaoNao">Cancelar</button><button class="btn primary" id="svVisaoSim">${esc(acao)}</button></div></form>`;
      document.body.appendChild(d);
      const inp = d.querySelector('#svVisaoNome'), err = d.querySelector('#svVisaoErr'), sim = d.querySelector('#svVisaoSim');
      const fim = v => { d.close(); d.remove(); ok(v); };
      d.querySelector('#svVisaoNao').onclick = () => fim(null);
      d.addEventListener('cancel', e => { e.preventDefault(); fim(null); });
      d.querySelector('form').onsubmit = async e => {
        e.preventDefault(); err.hidden = true; sim.disabled = true;
        try { fim(await gravar(inp.value.trim())); } catch (x) { err.textContent = x.message; err.hidden = false; sim.disabled = false; inp.focus(); }
      };
      d.showModal(); inp.focus(); inp.select();
    });
  }
  const ir = id => { const p = /^\/($|controle|calendario|carteira)/.test(location.pathname) ? '/empresa' : location.pathname;
    try { localStorage.setItem('dmf_company_selected', id); localStorage.setItem('dmf.cid', id); } catch (_) {}
    location.href = p + '?c=' + encodeURIComponent(id); };
  const criar = (cid, aoCriar) => perguntar('Nova visão da empresa',
    'A visão nova começa vazia, com o mesmo CNPJ e o mesmo plano de contas. O que já está no Saldovera continua como está; você sobe o Razão e o Balancete da visão nova e troca de uma para a outra quando quiser.',
    '', 'Criar visão', nome => post('/api/v3196/company/' + encodeURIComponent(cid) + '/visoes', { nome }))
    .then(b => { if (b && b.id) (aoCriar || (x => ir(x.id)))(b); return b; });
  // a sessão nasce no /api/bootstrap que a própria página chama: antes disso a lista responde 401; tenta de novo (como a barra superior)
  const mapa = (n = 0) => fetch('/api/v3196/visoes', { credentials: 'same-origin', cache: 'no-store' })
    .then(r => (r.status === 401 || r.status === 403) && n < 8 ? new Promise(ok => setTimeout(ok, 350)).then(() => mapa(n + 1)) : r.ok ? r.json() : { visoes: {}, principais: {} })
    .catch(() => ({ visoes: {}, principais: {} }));
  window.SVVisoes = { criar, mapa };

  // seletor na barra superior: só aparece quando a empresa tem mais de uma visão
  const cid = window.DMF && window.DMF.cid;
  if (!cid) return;
  fetch('/api/v3196/company/' + encodeURIComponent(cid) + '/visoes', { credentials: 'same-origin', cache: 'no-store' }).then(r => r.ok ? r.json() : null).then(d => {
    const co = document.getElementById('abCo');
    if (!d || !co || (d.visoes || []).length < 2) return;
    const atual = d.visoes.find(v => v.id === cid) || d.visoes[0];
    window.DMF.visao = atual.nome;
    const wrap = document.createElement('span'); wrap.className = 'ab-visao';
    wrap.innerHTML = `<button type="button" class="ab-visao-b" id="abVisao" aria-haspopup="menu" aria-expanded="false" title="Trocar de visão desta empresa"><small>Visão</small>${esc(atual.nome)}</button>
      <span class="ab-visao-m" role="menu" hidden>${d.visoes.map(v => `<button type="button" role="menuitemradio" aria-checked="${v.id === cid}" data-v="${esc(v.id)}">${esc(v.nome)}${v.principal ? '<em>principal</em>' : ''}</button>`).join('')}
      <hr><button type="button" role="menuitem" data-a="nova">Nova visão…</button>${atual.principal ? '' : '<button type="button" role="menuitem" data-a="cad">Trazer cadastros da principal</button>'}<button type="button" role="menuitem" data-a="nome">Renomear esta visão…</button></span>`;
    co.insertAdjacentElement('afterend', wrap);
    const b = wrap.querySelector('#abVisao'), m = wrap.querySelector('.ab-visao-m');
    const abrir = v => { m.hidden = !v; b.setAttribute('aria-expanded', String(v)); if (v) (m.querySelector('[aria-checked="true"]') || m.querySelector('button')).focus(); };
    b.onclick = () => abrir(m.hidden);
    document.addEventListener('click', e => { if (!wrap.contains(e.target)) abrir(false); });
    wrap.addEventListener('keydown', e => {
      if (e.key === 'Escape') { abrir(false); b.focus(); }
      else if (!m.hidden && (e.key === 'ArrowDown' || e.key === 'ArrowUp')) { e.preventDefault(); const bs = [...m.querySelectorAll('button')], i = bs.indexOf(document.activeElement);
        bs[(i + (e.key === 'ArrowDown' ? 1 : -1) + bs.length) % bs.length].focus(); } });
    m.querySelectorAll('[data-v]').forEach(x => { x.onclick = () => { if (x.dataset.v !== cid) ir(x.dataset.v); else abrir(false); }; });
    m.querySelector('[data-a="nova"]').onclick = () => { abrir(false); criar(cid); };
    const cad = m.querySelector('[data-a="cad"]');
    if (cad) cad.onclick = () => { abrir(false);
      (window.SVConfirma ? window.SVConfirma('Trazer os cadastros da visão principal?\n\nPlano de contas, centros de custo, contas bancárias e configurações que esta visão ainda não tem. Nada desta visão é apagado e nenhum movimento é copiado.', { acao: 'Trazer cadastros' }) : Promise.resolve(true))
        .then(sim => sim && post('/api/v3196/company/' + encodeURIComponent(cid) + '/visao/cadastros', {}))
        .then(r => { if (!r) return; const n = Object.values(r.acrescentados || {}).reduce((a, b) => a + b, 0);
          const t = document.getElementById('toast'); const msg = n ? `Cadastros trazidos da principal (${n} itens novos).` : 'A visão já tinha todos os cadastros da principal.';
          if (t) { t.textContent = msg; t.hidden = false; setTimeout(() => { t.hidden = true; }, 5000); } })
        .catch(e => { const t = document.getElementById('toast'); if (t) { t.textContent = e.message; t.hidden = false; } }); };
    m.querySelector('[data-a="nome"]').onclick = () => { abrir(false);
      perguntar('Renomear esta visão', 'O nome aparece na barra superior e na lista de empresas.', atual.nome, 'Salvar',
        nome => post('/api/v3196/company/' + encodeURIComponent(cid) + '/visao/nome', { nome })).then(r => { if (r) location.reload(); }); };
  }).catch(() => {});
})();
