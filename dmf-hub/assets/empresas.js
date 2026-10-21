/* Saldovera — tela de entrada: escolher a empresa ou cadastrar uma nova. */
(function () {
  'use strict';
  const $ = id => document.getElementById(id);
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const cnpjFmt = c => String(c || '').replace(/^(\d{2})(\d{3})(\d{3})(\d{4})(\d{2})$/, '$1.$2.$3/$4-$5');
  const br = iso => { const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(iso || ''); return m ? `${m[3]}/${m[2]}/${m[1]}` : ''; };
  let csrf = '', all = [];
  const enter = id => { try { localStorage.setItem('dmf_company_selected', id); localStorage.setItem('dmf.cid', id); } catch (_) {} location.href = '/empresa?c=' + encodeURIComponent(id); };

  async function boot() {
    csrf = (await fetch('/api/bootstrap', { credentials: 'same-origin', cache: 'no-store' }).then(r => r.json())).csrf;
    all = ((await fetch('/api/v13/companies', { credentials: 'same-origin', cache: 'no-store' }).then(r => r.json())).companies) || [];
    render();
    if (!all.length) openNew();
  }
  function render() {
    const q = $('q').value.trim().toLowerCase(), qd = q.replace(/\D/g, '');
    const list = all.filter(c => !q || c.name.toLowerCase().includes(q) || (qd && c.cnpj.includes(qd)));
    $('count').textContent = all.length ? `${all.length} empresa(s)` : '';
    $('list').innerHTML = list.length ? list.map(c => {
      const ini = c.name.replace(/[^A-Za-zÀ-ú ]/g, '').split(/\s+/).filter(Boolean).slice(0, 2).map(w => w[0]).join('').toUpperCase();
      return `<li class="co-row" data-id="${esc(c.id)}" tabindex="0" role="button" aria-label="Entrar em ${esc(c.name)}">
        <span class="co-ini" aria-hidden="true">${esc(ini)}</span>
        <span class="co-name"><b>${esc(c.name)}</b><span>CNPJ ${esc(cnpjFmt(c.cnpj))}</span></span>
        <span class="co-meta">${esc(c.tax_regime || 'Regime não informado')}<br>${c.plan_count ? `Plano com ${c.plan_count} contas` : '<span class="warn">Plano de contas pendente</span>'}</span>
        <span class="co-when">Última atividade<br>${esc(br(c.last_activity))}</span>
        <span class="btn ghost">Entrar</span></li>`;
    }).join('') : `<li class="empty-start">${all.length ? 'Nenhuma empresa encontrada.' : '<img src="/assets/brand/saldovera-simbolo.svg" width="88" height="88" alt=""><b>Bem-vindo ao Saldovera</b>Cadastre a primeira empresa em <b style="display:inline;font:inherit;color:var(--ink)">Nova empresa</b> para começar.'}</li>`;
    $('list').querySelectorAll('.co-row').forEach(r => { r.onclick = () => enter(r.dataset.id); r.onkeydown = e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); enter(r.dataset.id); } }; });
  }
  function openNew() { $('newPanel').hidden = false; $('btnNew').hidden = true; $('nCnpj').focus(); }
  function closeNew() { $('newPanel').hidden = true; $('btnNew').hidden = false; $('fNew').reset(); $('newErr').hidden = true; }
  $('btnNew').onclick = openNew;
  $('btnCancel').onclick = closeNew;
  $('q').oninput = render;
  $('nCnpj').oninput = e => { const d = e.target.value.replace(/\D/g, '').slice(0, 14); e.target.value = d.length === 14 ? cnpjFmt(d) : d; };
  $('btnLookup').onclick = async () => {
    const d = $('nCnpj').value.replace(/\D/g, ''), msg = $('lookupMsg');
    if (d.length !== 14) { msg.textContent = 'Digite os 14 dígitos do CNPJ.'; return; }
    msg.textContent = 'Consultando…';
    try {
      const r = await fetch('/api/v4/cnpj/' + d, { credentials: 'same-origin' }); const b = await r.json();
      if (!r.ok) throw new Error(b.detail || 'Consulta indisponível');
      $('nName').value = b.razao_social || ''; msg.textContent = [b.municipio, b.uf, b.situacao_cadastral].filter(Boolean).join(' · ') || 'Dados preenchidos.';
    } catch (e) { msg.textContent = e.message + '. Preencha manualmente.'; }
  };
  $('fNew').onsubmit = async e => {
    e.preventDefault();
    const err = $('newErr'); err.hidden = true;
    const cnpj = $('nCnpj').value.replace(/\D/g, ''), id = 'company_' + cnpj;
    if (all.some(c => c.cnpj === cnpj)) { err.textContent = 'Esta empresa já está cadastrada.'; err.hidden = false; return; }
    try {
      const r = await fetch('/api/v4/company/upsert', { method: 'POST', credentials: 'same-origin', headers: { 'content-type': 'application/json', 'x-dmf-csrf': csrf },
        body: JSON.stringify({ company_id: id, cnpj, name: $('nName').value.trim(), tax_regime: $('nTax').value, dominio_company_code: $('nCode').value.trim() }) });
      const b = await r.json().catch(() => ({}));
      if (!r.ok) throw new Error(typeof b.detail === 'string' ? b.detail : 'Não foi possível cadastrar');
      enter(id);
    } catch (x) { err.textContent = x.message; err.hidden = false; }
  };
  boot();
})();
