/* DMF Hub — Conciliação e lançamentos (v1.0.9). Ferramenta única.
   Configuração (empresa → plano → bancos → notas Domínio → contrapartidas) →
   extrato + financeiro do mês → contrapartida sugerida para cada movimento →
   aprovação (com edição livre da conta) → arquivo Domínio.
   Sugestor: ao escolher uma conta, oferece a mesma conta para os lançamentos parecidos
   e uma regra para os próximos meses. Nada é aprovado sem um clique do operador. */
(function () {
  'use strict';
  const $ = id => document.getElementById(id);
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const S = { csrf: '', companies: [], cid: '', detail: null, cfg: null, bankId: '', newCompany: false,
              sources: { bank: [], finance: [] }, sel: { bank: '', finance: '' }, review: null, motor: null, motorErr: '',
              tab: 'lanc', lfilter: 'todos', bankEdit: null, search: '', lpicked: new Set(), busy: {}, setupOpen: null, accNames: {}, editing: null };

  /* ---------------- formatos ---------------- */
  function toNum(v) {
    if (v === null || v === undefined || v === '') return null;
    let s = String(v).trim().replace(/\s/g, '');
    if (s.includes(',')) s = s.replace(/\./g, '').replace(',', '.');
    const n = Number(s); return Number.isFinite(n) ? n : null;
  }
  const BRL = new Intl.NumberFormat('pt-BR', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  const money = v => { const n = toNum(v); return n === null ? '—' : BRL.format(n); };
  const cents = v => Math.round((toNum(v) || 0) * 100);
  const date = s => { const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(s || ''); return m ? `${m[3]}/${m[2]}` : (s || ''); };
  const dateFull = s => { const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(s || ''); return m ? `${m[3]}/${m[2]}/${m[1]}` : (s || ''); };
  const sign = v => (toNum(v) || 0) < 0 ? 'neg' : 'pos';
  const fmtCnpj = c => String(c || '').replace(/^(\d{2})(\d{3})(\d{3})(\d{4})(\d{2})$/, '$1.$2.$3/$4-$5');
  const enc = encodeURIComponent;
  const normTxt = t => String(t || '').toUpperCase().normalize('NFD').replace(/[̀-ͯ]/g, '').replace(/[^A-Z0-9 ]/g, ' ').replace(/\s+/g, ' ').trim();

  /* ---------------- API ---------------- */
  async function api(path, opts = {}) {
    const headers = { ...(opts.headers || {}) };
    if (opts.method && opts.method !== 'GET') headers['x-dmf-csrf'] = S.csrf;
    if (opts.json !== undefined) { headers['content-type'] = 'application/json'; opts = { ...opts, body: JSON.stringify(opts.json) }; }
    const r = await fetch(path, { credentials: 'same-origin', cache: 'no-store', ...opts, headers });
    const body = await r.json().catch(() => ({ detail: 'Resposta inválida do servidor' }));
    if (r.status === 403 && /sess/i.test(String(body.detail))) await bootstrap();
    if (!r.ok) { const e = new Error(typeof body.detail === 'string' ? body.detail : 'Não foi possível concluir a operação'); e.status = r.status; throw e; }
    return body;
  }
  let toastTimer;
  function toast(msg, err) {
    const t = $('toast'); t.textContent = msg; t.className = 'toast' + (err ? ' err' : ''); t.hidden = false;
    clearTimeout(toastTimer); toastTimer = setTimeout(() => { t.hidden = true; }, err ? 7000 : 4000);
  }
  function notice(html) { const n = $('notice'); n.innerHTML = html || ''; n.hidden = !html; }
  const remember = (k, v) => { try { localStorage.setItem('dmf.conciliar.' + k, v); } catch (_) {} };
  const recall = k => { try { return localStorage.getItem('dmf.conciliar.' + k) || ''; } catch (_) { return ''; } };
  const C = () => '/api/v3/company/' + enc(S.cid);
  const M = () => '/api/v11/company/' + enc(S.cid) + '/motor';

  /* ---------------- início ---------------- */
  async function bootstrap() { S.csrf = (await fetch('/api/bootstrap', { credentials: 'same-origin', cache: 'no-store' }).then(r => r.json())).csrf; }
  async function boot() { await bootstrap(); await loadCompanies(new URLSearchParams(location.search).get('empresa') || recall('cid')); }
  async function loadCompanies(want) {
    S.companies = (await api('/api/v4/companies')).companies || [];
    const sel = $('company');
    sel.innerHTML = S.companies.map(x => `<option value="${esc(x.id)}">${esc(x.name)} · ${esc(fmtCnpj(x.cnpj))}</option>`).join('') + '<option value="__new">+ Cadastrar nova empresa</option>';
    if (!S.companies.length) { sel.value = '__new'; return startNewCompany(); }
    sel.value = S.companies.some(x => x.id === want) ? want : S.companies[0].id;
    await loadCompany(sel.value);
  }
  function startNewCompany() {
    Object.assign(S, { newCompany: true, cid: '', detail: null, cfg: null, review: null, motor: null, setupOpen: true });
    $('bankAccount').innerHTML = '<option>—</option>'; hideResults(); disableSlots(true); notice(''); renderSetup();
  }
  async function loadCompany(cid) {
    Object.assign(S, { newCompany: false, cid, review: null, motor: null }); remember('cid', cid); hideResults();
    await refreshConfig();
    const banks = S.detail.banks || [];
    renderBankSelect();
    const ready = !!(S.detail.plan && banks.length && S.cfg && S.cfg.ready);
    if (S.setupOpen === null || !ready) S.setupOpen = !ready;
    renderSetup(); disableSlots(!(S.detail.plan && banks.length));
    if (!banks.length) { S.bankId = ''; S.busy.bank = S.busy.finance = false; S.sources = { bank: [], finance: [] }; S.sel = { bank: '', finance: '' }; renderSaved('bank'); renderSaved('finance'); return; }
    const want = recall('bank:' + cid);
    $('bankAccount').value = banks.some(b => b.id === want) ? want : banks[0].id;
    await loadBank($('bankAccount').value);
  }
  function renderBankSelect() {
    const banks = (S.detail && S.detail.banks) || [], sel = $('bankAccount'), cur = S.bankId;
    sel.innerHTML = banks.length ? banks.map(b => `<option value="${esc(b.id)}">${esc(b.name)} · ${esc(b.account_number || 'sem número')}</option>`).join('') : '<option value="">Nenhuma conta</option>';
    if (banks.some(b => b.id === cur)) sel.value = cur;
  }
  async function refreshConfig() {
    S.detail = await api(C());
    S.cfg = S.detail.plan ? await api(M() + '/config') : null;
    if (!S.cfg) return;
    const n = S.cfg.params_names || {};
    for (const k of Object.keys(n)) if (S.cfg.params[k]) S.accNames[S.cfg.params[k]] = n[k];
    for (const p of S.cfg.parties) { if (p.account_in) S.accNames[p.account_in] = p.account_in_name; if (p.account_out) S.accNames[p.account_out] = p.account_out_name; }
    for (const r of S.cfg.rules) S.accNames[r.account] = r.account_name;
    for (const b of S.cfg.banks) if (b.dominio_code && b.dominio_name) S.accNames[b.dominio_code] = b.dominio_name;
  }
  async function loadBank(bankId) {
    if (bankId !== S.bankId) { S.busy.bank = false; S.busy.finance = false; }   // prévia era de outra conta
    S.bankId = bankId; remember('bank:' + S.cid, bankId); await refreshSources(); autoRun();
  }

  /* ---------------- campo de conta com lista própria ---------------- */
  function acct(id, value, label, opts = {}) {
    const v = value || '';
    const input = `<input id="${id}" data-acct value="${esc(v)}" autocomplete="off" spellcheck="false" placeholder="${esc(opts.placeholder || 'Código ou nome da conta')}" aria-autocomplete="list" aria-controls="acctPop">`;
    return label ? `<label class="field acct">${esc(label)}${input}<small data-acct-for="${id}">${esc(S.accNames[v] || '')}</small></label>`
                 : `<span class="acct-inline">${input}<small data-acct-for="${id}">${esc(S.accNames[v] || '')}</small></span>`;
  }
  const Pop = { input: null, items: [], idx: -1, timer: null, seq: 0 };
  function popOpen(inp) {
    Pop.input = inp; const q = inp.value.trim();
    clearTimeout(Pop.timer);
    Pop.timer = setTimeout(async () => {
      const seq = ++Pop.seq;
      try {
        const r = await api(C() + '/plan/search?q=' + enc(q));
        if (seq !== Pop.seq || Pop.input !== inp) return;
        Pop.items = (r.accounts || []).filter(a => a.analytical).slice(0, 12);
        for (const a of Pop.items) S.accNames[a.code] = a.description;
        Pop.idx = Pop.items.length ? 0 : -1; popRender(); showAccName(inp);
      } catch (_) {}
    }, q ? 140 : 0);
  }
  function popRender() {
    const pop = $('acctPop'), inp = Pop.input;
    if (!inp || !document.body.contains(inp)) { popClose(); return; }
    const r = inp.getBoundingClientRect();
    pop.style.left = Math.max(8, Math.min(r.left, window.innerWidth - 400)) + 'px';
    pop.style.top = (r.bottom + 4) + 'px';
    pop.style.minWidth = Math.max(r.width, 340) + 'px';
    pop.innerHTML = Pop.items.length ? Pop.items.map((a, i) => `<div class="acct-opt${i === Pop.idx ? ' on' : ''}" role="option" data-i="${i}" aria-selected="${i === Pop.idx}">
        <b class="num">${esc(a.code)}</b><span>${esc(a.description)}</span><small>${esc(a.class_code)}</small></div>`).join('')
      : '<div class="acct-empty">Nenhuma conta analítica encontrada</div>';
    pop.hidden = false;
    pop.querySelectorAll('.acct-opt').forEach(o => o.onmousedown = e => { e.preventDefault(); popPick(+o.dataset.i); });
  }
  function popPick(i) {
    const a = Pop.items[i], inp = Pop.input; if (!a || !inp) return;
    inp.value = a.code; S.accNames[a.code] = a.description; showAccName(inp); popClose();
  }
  function popClose() { $('acctPop').hidden = true; Pop.input = null; Pop.items = []; }
  function showAccName(inp) { const s = document.querySelector(`[data-acct-for="${inp.id}"]`); if (s) s.textContent = S.accNames[inp.value.trim()] || ''; }
  document.addEventListener('focusin', e => { if (e.target.matches && e.target.matches('input[data-acct]') && S.cid) popOpen(e.target); });
  document.addEventListener('input', e => { if (e.target.matches && e.target.matches('input[data-acct]')) { showAccName(e.target); if (S.cid) popOpen(e.target); } });
  document.addEventListener('focusout', e => { if (e.target === Pop.input) setTimeout(() => { if (document.activeElement !== Pop.input) popClose(); }, 120); });
  document.addEventListener('keydown', e => {
    if (!Pop.input || e.target !== Pop.input || $('acctPop').hidden) return;
    if (e.key === 'ArrowDown') { e.preventDefault(); Pop.idx = Math.min(Pop.items.length - 1, Pop.idx + 1); popRender(); }
    else if (e.key === 'ArrowUp') { e.preventDefault(); Pop.idx = Math.max(0, Pop.idx - 1); popRender(); }
    else if (e.key === 'Enter' && Pop.idx >= 0) { e.preventDefault(); e.stopPropagation(); popPick(Pop.idx); }
    else if (e.key === 'Escape') popClose();
  }, true);
  window.addEventListener('scroll', () => { if (Pop.input) popRender(); }, true);
  window.addEventListener('resize', () => { if (Pop.input) popRender(); });

  /* ---------------- configuração da empresa ---------------- */
  function stepState() {
    const d = S.detail, c = S.cfg;
    return { empresa: !!S.cid, plano: !!(d && d.plan), bancos: !!(d && (d.banks || []).length),
             notas: !!(c && c.fiscal.length), contas: !!(c && c.params && c.params.saved) };
  }
  function renderSetup() {
    const st = stepState(), d = S.detail || {}, c = S.cfg || { params: {}, parties: [], rules: [], fiscal: [] }, p = c.params || {};
    const resumo = [];
    if (S.cid) {
      resumo.push(d.plan ? `plano com ${S.cfg ? S.cfg.plan_count : ''} contas` : 'sem plano de contas');
      resumo.push(`${(d.banks || []).length} conta(s) bancária(s)`);
      resumo.push(`${c.fiscal.length} relatório(s) de notas`);
      if (p.saved) resumo.push(`clientes ${p.client_mode === 'analitica' ? 'por conta analítica' : (p.client_account || 'sem conta')} · fornecedores ${p.supplier_mode === 'analitica' ? 'por conta analítica' : (p.supplier_account || 'sem conta')} · transitória ${p.transit_account || 'não usada'}`);
    }
    $('setupSummary').textContent = S.newCompany ? 'Cadastre a empresa para começar.' : resumo.join(' · ');
    $('setupBody').hidden = !S.setupOpen;
    $('setupToggle').textContent = S.setupOpen ? 'Recolher' : 'Editar configuração';
    $('setupToggle').setAttribute('aria-expanded', String(!!S.setupOpen));
    const fiscalEl = $('slot-fiscal'); $('holder').appendChild(fiscalEl);     // preserva a prévia em andamento
    if (!S.setupOpen) return;
    const step = (key, n, title, done, body, lock) => `<li class="step${done ? ' done' : ''}${lock ? ' locked' : ''}" data-step="${key}">
        <div class="step-num" aria-hidden="true">${done ? '✓' : n}</div>
        <div class="step-main"><h3>${esc(title)}</h3>${lock ? `<p class="muted small">${esc(lock)}</p>` : body}</div></li>`;
    const banks = d.banks || [];
    $('steps').innerHTML = [
      step('empresa', 1, 'Empresa', st.empresa && !S.newCompany, S.newCompany || !S.cid ? `
        <form class="grid3" id="fCompany">
          <label class="field">CNPJ<input id="nCnpj" inputmode="numeric" maxlength="18" required placeholder="00.000.000/0000-00"></label>
          <label class="field">Razão social<input id="nName" required maxlength="250"></label>
          <label class="field">Regime<select id="nTax"><option>Lucro Real</option><option>Lucro Presumido</option><option>Simples Nacional</option><option>Outro / confirmar</option></select></label>
          <div class="row-actions"><button class="btn primary">Cadastrar empresa</button>${S.companies.length ? '<button type="button" class="btn ghost" id="cancelNew">Cancelar</button>' : ''}</div>
        </form>` : `<p class="small">${esc(d.company?.name || '')} · CNPJ ${esc(fmtCnpj(d.company?.cnpj))}</p>`),
      step('plano', 2, 'Plano de contas da Domínio', st.plano, `
        ${st.plano ? `<p class="small">Ativo: ${esc(S.cfg?.plan_count || '')} contas. Importe de novo só se o plano mudar.</p>` : '<p class="small muted">PDF "Plano de Contas" da Domínio, CSV ou XLSX. As contas analíticas viram as opções de contrapartida.</p>'}
        <div class="row-actions"><label class="btn ghost">Escolher arquivo<input type="file" id="planFile" accept=".pdf,.csv,.xlsx" hidden></label><span id="planStatus" class="small muted"></span></div>`,
        S.cid ? '' : 'Cadastre a empresa primeiro.'),
      step('bancos', 3, 'Contas bancárias', st.bancos, `
        ${banks.length ? `<table class="mini banks"><thead><tr><th>Banco</th><th>COMPE</th><th>Agência</th><th>Conta</th><th>Conta no plano</th><th></th></tr></thead><tbody>${banks.map(b => `<tr class="${S.bankEdit === b.id ? 'editing' : ''}"><td>${esc(b.name)}</td><td>${esc(b.compe || '—')}</td><td>${esc(b.branch || '—')}</td><td>${b.account_number ? esc(b.account_number) : '<span class="muted">vincula no 1º extrato</span>'}</td><td>${esc(b.dominio_code)} · ${esc(S.accNames[b.dominio_code] || '')}</td>
            <td class="act"><button type="button" class="btn link edit-link" data-bank-edit="${esc(b.id)}">Editar</button><button type="button" class="btn link" data-bank-del="${esc(b.id)}">Excluir</button></td></tr>`).join('')}</tbody></table>
          <p class="small muted">Com mais de uma conta, o motor reconhece transferências: o mesmo valor saindo de uma e entrando na outra no mesmo dia.</p>` : ''}
        ${bankForm(banks.find(b => b.id === S.bankEdit))}`, st.plano ? '' : 'Importe o plano de contas primeiro.'),
      step('notas', 4, 'Notas da Domínio (Entradas e Saídas)', st.notas, `
        <p class="small muted">Saídas trazem os clientes e Entradas os fornecedores. Importe antes das contrapartidas: é com elas que o motor reconhece quem é cliente e quem é fornecedor no extrato. Pode ser o ano todo de uma vez.</p>
        <div data-fiscal-host></div>`, st.bancos ? '' : 'Cadastre a conta bancária primeiro.'),
      step('contas', 5, 'Contrapartidas padrão', st.contas, `
        <p class="small muted">Entrada no banco de quem é cliente → conta de clientes. Saída para quem é fornecedor → conta de fornecedores. Valor que sai de uma conta da empresa e entra em outra no mesmo dia → transitória. Com uma conta por cliente ou fornecedor, você define a conta de cada um na aba Lançamentos, uma vez só.</p>
        <form class="grid3" id="fParams">
          <div class="field">Clientes
            <div class="seg" role="radiogroup"><label><input type="radio" name="cm" value="unica" ${p.client_mode !== 'analitica' ? 'checked' : ''}> Conta única</label><label><input type="radio" name="cm" value="analitica" ${p.client_mode === 'analitica' ? 'checked' : ''}> Uma conta por cliente</label></div>
            ${acct('pClient', p.client_account, 'Conta de clientes')}</div>
          <div class="field">Fornecedores
            <div class="seg" role="radiogroup"><label><input type="radio" name="sm" value="unica" ${p.supplier_mode !== 'analitica' ? 'checked' : ''}> Conta única</label><label><input type="radio" name="sm" value="analitica" ${p.supplier_mode === 'analitica' ? 'checked' : ''}> Uma conta por fornecedor</label></div>
            ${acct('pSupplier', p.supplier_account, 'Conta de fornecedores')}</div>
          <div class="field">Transferência entre contas da empresa
            ${acct('pTransit', p.transit_account, 'Conta transitória (só com 2 ou mais bancos)')}</div>
          <div class="row-actions"><button class="btn primary">Salvar contrapartidas</button></div>
        </form>`, st.bancos ? '' : 'Cadastre a conta bancária primeiro.'),
    ].join('');
    const host = document.querySelector('[data-fiscal-host]');
    if (host) { host.appendChild(fiscalEl); renderFiscal(); }
    syncAnalytic();
    wireSetup();
  }
  function bankForm(b) {
    const v = k => esc(b ? (b[k] || '') : '');
    return `<form class="grid5 bank-form${b ? ' is-edit' : ''}" id="fBank">
      ${b ? `<p class="form-title">Editando ${esc(b.name)} · ${esc(b.account_number || 'sem número')}</p>` : ''}
      <label class="field"><span class="lbl">Banco <span class="req">obrigatório</span></span><input id="bName" required value="${v('name')}" placeholder="Santander"></label>
      <label class="field"><span class="lbl">COMPE <span class="opt">opcional</span></span><input id="bCompe" maxlength="3" inputmode="numeric" value="${v('compe')}" placeholder="033"></label>
      <label class="field"><span class="lbl">Agência <span class="opt">opcional</span></span><input id="bBranch" value="${v('branch')}" placeholder="1788"></label>
      <label class="field"><span class="lbl">Conta com dígito <span class="opt">opcional</span></span><input id="bNumber" value="${v('account_number')}" placeholder="130024260"></label>
      <label class="field acct"><span class="lbl">Conta no plano <span class="req">obrigatório</span></span><input id="bCode" data-acct required value="${v('dominio_code')}" autocomplete="off" placeholder="Código reduzido ou nome"><small data-acct-for="bCode">${esc(b ? (S.accNames[b.dominio_code] || '') : '')}</small></label>
      <p class="small muted span">Sem o número da conta, ele é preenchido pelo primeiro extrato importado: você confere na prévia antes de salvar.</p>
      <div class="row-actions">${b ? '<button class="btn primary">Salvar alterações</button><button type="button" class="btn ghost" id="bankCancel">Cancelar</button>'
        : `<button class="btn ${(S.detail && (S.detail.banks || []).length) ? 'ghost' : 'primary'}">Adicionar conta bancária</button>`}</div>
    </form>`;
  }
  function syncAnalytic() {
    const f = $('fParams'); if (!f) return;
    const set = (name, id) => { const an = f[name].value === 'analitica'; const inp = $(id); inp.disabled = an; inp.placeholder = an ? 'definida por cliente/fornecedor' : 'Código ou nome da conta'; if (an) inp.value = ''; showAccName(inp); };
    set('cm', 'pClient'); set('sm', 'pSupplier');
  }
  function wireSetup() {
    const on = (id, fn) => { const f = $(id); if (f) f.onsubmit = async e => { e.preventDefault(); const btn = f.querySelector('button:not([type=button])'); if (btn.disabled) return; btn.disabled = true; try { await fn(f); } catch (x) { toast(x.message, true); } finally { btn.disabled = false; } }; };
    on('fCompany', async () => {
      const cn = $('nCnpj').value.replace(/\D/g, ''), id = 'company_' + cn;
      await api('/api/v4/company/upsert', { method: 'POST', json: { company_id: id, cnpj: cn, name: $('nName').value.trim(), tax_regime: $('nTax').value } });
      toast('Empresa cadastrada. Agora importe o plano de contas.'); S.setupOpen = true; await loadCompanies(id);
    });
    const cancel = $('cancelNew'); if (cancel) cancel.onclick = () => loadCompanies(recall('cid'));
    const pf = $('planFile'); if (pf) pf.onchange = () => planImport(pf.files[0]);
    on('fBank', async () => {
      const data = { name: $('bName').value.trim(), compe: $('bCompe').value.trim(), branch: $('bBranch').value.trim(), account_number: $('bNumber').value.trim(), dominio_code: $('bCode').value.trim() };
      if (S.bankEdit) { await api(M() + '/banks/' + enc(S.bankEdit), { method: 'POST', json: data }); toast('Conta bancária atualizada.'); }
      else { await api(C() + '/banks', { method: 'POST', json: data }); toast('Conta bancária cadastrada.'); }
      S.bankEdit = null; await loadCompany(S.cid);
    });
    document.querySelectorAll('[data-bank-edit]').forEach(b => b.onclick = () => { S.bankEdit = b.dataset.bankEdit; renderSetup(); const n = $('bNumber'); if (n) n.focus(); });
    const bc = $('bankCancel'); if (bc) bc.onclick = () => { S.bankEdit = null; renderSetup(); };
    document.querySelectorAll('[data-bank-del]').forEach(b => b.onclick = async () => {
      try { await api(M() + '/banks/' + enc(b.dataset.bankDel), { method: 'DELETE' }); toast('Conta bancária excluída.'); S.bankEdit = null; await loadCompany(S.cid); }
      catch (e) { toast(e.message, true); }
    });
    const fp = $('fParams');
    if (fp) fp.querySelectorAll('input[type=radio]').forEach(r => r.onchange = syncAnalytic);
    on('fParams', async f => {
      await api(M() + '/params', { method: 'POST', json: { client_mode: f.cm.value, supplier_mode: f.sm.value, client_account: $('pClient').value.trim(), supplier_account: $('pSupplier').value.trim(), transit_account: $('pTransit').value.trim() } });
      toast('Contrapartidas salvas.'); S.setupOpen = false; await reloadAll();
    });
  }
  async function reloadAll() { await refreshConfig(); renderSetup(); if (S.sel.bank && S.sel.finance) await autoRun(true); }
  async function planImport(file) {
    if (!file) return;
    const st = $('planStatus'); st.innerHTML = '<span class="spinner"></span> Lendo plano…';
    try {
      const f = new FormData(); f.append('file', file);
      const m = (await api(C() + '/plan/inspect', { method: 'POST', body: f })).metadata || {};
      st.innerHTML = `${esc(m.count)} contas · ${esc(m.analytics)} analíticas. <label class="check inline"><input type="checkbox" id="planOk"> Conferi o plano</label> <button type="button" class="btn primary small" id="planSave" disabled>Salvar plano</button>`;
      $('planOk').onchange = e => { $('planSave').disabled = !e.target.checked; };
      $('planSave').onclick = async () => {
        $('planSave').disabled = true;
        try { const f2 = new FormData(); f2.append('file', file); f2.append('confirm_all', 'true'); const s = await api(C() + '/plan/save', { method: 'POST', body: f2 }); toast(`Plano salvo: ${s.count || ''} contas.`); await loadCompany(S.cid); }
        catch (e) { toast(e.message, true); $('planSave').disabled = false; }
      };
    } catch (e) { st.innerHTML = `<span class="err">${esc(e.message)}</span>`; }
  }

  /* ---------------- arquivos ---------------- */
  const slot = kind => $('slot-' + kind);
  const part = (kind, role) => slot(kind).querySelector(`[data-role="${role}"]`);
  function disableSlots(off) { for (const k of ['bank', 'finance', 'fiscal']) { slot(k).classList.toggle('off', off); part(k, 'file').disabled = off; } }
  async function refreshSources(prefer) {
    const all = (await api('/api/v9/company/' + enc(S.cid) + '/imports')).sources || {};
    for (const kind of ['bank', 'finance']) {
      S.sources[kind] = (all[kind] || []).filter(x => x.bank_id === S.bankId)
        .sort((a, b) => String(b.end || '').localeCompare(String(a.end || '')) || String(b.created_at).localeCompare(String(a.created_at)));
      const list = S.sources[kind], keep = prefer && prefer[kind] ? prefer[kind] : S.sel[kind];
      S.sel[kind] = list.some(x => x.id === keep) ? keep : (list[0] ? list[0].id : '');
      renderSaved(kind);
    }
  }
  const shortName = f => { const s = String(f || '').replace(/^[0-9a-f]{8}-/, ''); return s.length > 34 ? s.slice(0, 31) + '…' : s; };
  const periodLabel = x => x.start && x.end ? `${dateFull(x.start)} a ${dateFull(x.end)}` : 'período não informado';
  function renderSaved(kind) {
    const list = S.sources[kind], sel = part(kind, 'saved');
    sel.innerHTML = list.length ? list.map(x => `<option value="${esc(x.id)}">${esc(periodLabel(x))} · ${esc(x.count)} mov. · ${esc(shortName(x.filename))}</option>`).join('') : '<option value="">Nenhum arquivo salvo nesta conta</option>';
    sel.value = S.sel[kind] || ''; sel.disabled = !list.length;
    if (!S.busy[kind]) renderSummary(kind);
  }
  function renderSummary(kind) {
    const body = part(kind, 'body'), cur = S.sources[kind].find(x => x.id === S.sel[kind]);
    if (!cur) { body.innerHTML = '<p class="muted small">Importe o arquivo do mês.</p>'; return; }
    const warn = (cur.warnings || []).filter(w => !/^Identificador GMX|^Gerente MAX: movimenta/.test(w));
    body.innerHTML = `<dl class="facts"><div><dt>Período</dt><dd>${esc(periodLabel(cur))}</dd></div><div><dt>Movimentos</dt><dd>${esc(cur.count)}</dd></div><div><dt>Salvo em</dt><dd>${esc(dateFull(String(cur.created_at || '').slice(0, 10)))}</dd></div></dl>
      ${warn.length ? `<details class="more"><summary>${warn.length} aviso(s) do leitor</summary><ul class="alerts">${warn.map(w => `<li>${esc(w)}</li>`).join('')}</ul></details>` : ''}`;
  }
  function wireSlot(kind) {
    const s = slot(kind), input = part(kind, 'file'), saved = part(kind, 'saved');
    const go = f => (kind === 'fiscal' ? previewFiscal : preview)(kind, f);
    if (saved) saved.addEventListener('change', e => { S.sel[kind] = e.target.value; renderSummary(kind); autoRun(); });
    input.addEventListener('change', () => { if (input.files[0]) go(input.files[0]); input.value = ''; });
    s.addEventListener('dragover', e => { e.preventDefault(); if (!s.classList.contains('off')) s.classList.add('dragover'); });
    s.addEventListener('dragleave', () => s.classList.remove('dragover'));
    s.addEventListener('drop', e => { e.preventDefault(); s.classList.remove('dragover'); if (!s.classList.contains('off') && e.dataTransfer.files[0]) go(e.dataTransfer.files[0]); });
  }
  const busyBody = (kind, text) => { part(kind, 'body').innerHTML = `<div class="status-line"><span class="spinner" aria-hidden="true"></span>${esc(text)}</div>`; };
  function failBody(kind, e, back) {
    part(kind, 'body').innerHTML = `<p class="err">${esc(e.message)}</p><div class="row-actions"><button type="button" class="btn ghost small" data-act="back">Voltar</button></div>`;
    part(kind, 'body').querySelector('[data-act=back]').onclick = () => { S.busy[kind] = false; back(); };
    S.busy[kind] = false;
  }
  const ocupado = kind => S.busy[kind] === 'lendo' || S.busy[kind] === 'salvando';
  async function preview(kind, file) {
    if (ocupado(kind)) return; S.busy[kind] = 'lendo';      // prévia aberta é substituída pelo novo arquivo
    busyBody(kind, `Lendo "${file.name}"…`);
    try {
      let meta, count, sha = '';
      const f = new FormData(); f.append('file', file);
      if (kind === 'bank') { f.append('kind', 'bank'); f.append('bank_id', S.bankId); f.append('action', 'preview');
        const r = await api(C() + '/upload', { method: 'POST', body: f }); meta = r.metadata || {}; count = (r.rows || []).length; sha = r.sha256; meta._link = !!r.requires_bank_link; }
      else { const r = await api('/api/v7/company/' + enc(S.cid) + '/finance/inspect', { method: 'POST', body: f });
        if (!r.valid) throw new Error(r.reason || 'Leitura não homologada para este arquivo.'); meta = r.metadata || {}; count = r.rows_count || 0; }
      renderPreview(kind, file, meta, count, sha);
    } catch (e) {
      failBody(kind, e, () => renderSummary(kind));
      // cadastro com número errado: oferece corrigir pelo número que o extrato mostra
      const m = /o PDF identifica ([\w.\/-]+), mas o cadastro selecionado é ([\w.\/-]+)/.exec(e.message || '');
      const b = (S.detail.banks || []).find(x => x.id === S.bankId);
      if (kind === 'bank' && m && b) {
        const box = part(kind, 'body').querySelector('.row-actions');
        box.insertAdjacentHTML('afterbegin', `<button type="button" class="btn primary small" data-act="fix">Corrigir cadastro para ${esc(m[1])}</button>`);
        box.querySelector('[data-act=fix]').onclick = async () => {
          try {
            await api(M() + '/banks/' + enc(b.id), { method: 'POST', json: { name: b.name, compe: b.compe || '', branch: b.branch || '', account_number: m[1], dominio_code: b.dominio_code } });
            toast(`Cadastro corrigido para a conta ${m[1]}.`); S.detail = await api(C()); renderBankSelect(); renderSetup(); preview(kind, file);
          } catch (x) { toast(x.message, true); }
        };
      }
    }
  }
  function renderPreview(kind, file, meta, count, sha) {
    const net = kind === 'bank' ? meta.netMovement : meta.liquido_movimento;
    const period = meta.start && meta.end ? `${dateFull(meta.start)} a ${dateFull(meta.end)}` : '—';
    const who = [meta.company_detected, meta.bank, meta.account || meta.account_printed].filter(Boolean).join(' · ');
    const warns = (meta.warnings || []).filter(w => !/^Identificador GMX|^Gerente MAX: movimenta/.test(w));
    const link = kind === 'bank' && meta._link;
    const okText = link ? `Conferi o extrato e autorizo gravar a conta ${meta.account || ''}${meta.branch ? ' (ag. ' + meta.branch + ')' : ''} no cadastro desta conta bancária.`
      : kind === 'bank' ? 'Conferi titular, conta e período no extrato original.' : 'Conferi banco, agência e conta no relatório e autorizo o vínculo com a conta selecionada.';
    const body = part(kind, 'body'); S.busy[kind] = 'previa';
    body.innerHTML = `<div class="preview"><h3>Prévia de "${esc(file.name)}" (ainda não salva)</h3>
      <dl class="facts"><div><dt>Período</dt><dd>${esc(period)}</dd></div><div><dt>Movimentos</dt><dd>${esc(count)}</dd></div><div><dt>Líquido</dt><dd class="num">${esc(money(net))}</dd></div></dl>
      ${who ? `<p class="small muted">${esc(who)}</p>` : ''}${warns.length ? `<ul class="alerts">${warns.map(w => `<li>${esc(w)}</li>`).join('')}</ul>` : ''}
      ${link ? `<p class="link-note">A conta bancária foi cadastrada sem número. O extrato identifica a conta <b>${esc(meta.account || '')}</b>${meta.branch ? `, agência <b>${esc(meta.branch)}</b>` : ''}: ao salvar, esse número fica gravado no cadastro.</p>` : ''}
      <label class="check"><input type="checkbox" data-role="ok"> <span>${esc(okText)}</span></label>
      <div class="row-actions"><button type="button" class="btn primary" data-act="save" disabled>Salvar ${kind === 'bank' ? 'extrato' : 'financeiro'}</button><button type="button" class="btn ghost" data-act="cancel">Descartar prévia</button></div></div>`;
    const ok = body.querySelector('[data-role=ok]'), save = body.querySelector('[data-act=save]');
    ok.onchange = () => { save.disabled = !ok.checked; };
    body.querySelector('[data-act=cancel]').onclick = () => { S.busy[kind] = false; renderSummary(kind); };
    save.onclick = async () => {
      if (save.disabled) return; save.disabled = true; ok.disabled = true;
      S.busy[kind] = 'salvando'; busyBody(kind, 'Salvando…');
      try {
        const f = new FormData(); f.append('file', file); let r, newId;
        if (kind === 'bank') {
          if (link) {   // grava o número da conta a partir do extrato conferido (rota de vínculo existente)
            const lf = new FormData(); lf.append('file', file); lf.append('confirmed_link', 'true'); lf.append('confirmed_hash', sha);
            await api(C() + '/banks/' + enc(S.bankId) + '/link-statement', { method: 'POST', body: lf });
            S.detail = await api(C()); renderBankSelect(); renderSetup();
          }
          f.append('kind', 'bank'); f.append('bank_id', S.bankId); f.append('confirmed_hash', sha); r = await api(C() + '/upload', { method: 'POST', body: f }); newId = r.upload_id; }
        else { f.append('confirm_company', 'true'); f.append('bank_id', S.bankId); f.append('confirm_bank_link', 'true'); r = await api('/api/v4/company/' + enc(S.cid) + '/sources/finance', { method: 'POST', body: f }); newId = r.source_id; }
        S.busy[kind] = false; await refreshSources({ [kind]: newId });
        toast(r.duplicate ? 'Este arquivo já estava salvo. Ele foi selecionado.' : (kind === 'bank' ? 'Extrato salvo.' : 'Financeiro salvo.'));
        autoRun();
      } catch (e) { failBody(kind, e, () => renderSummary(kind)); toast(e.message, true); }
    };
  }
  function renderFiscal() {
    if (S.busy.fiscal) return;
    const body = part('fiscal', 'body'), list = (S.cfg && S.cfg.fiscal) || [];
    const ultimo = t => list.find(x => x.tipo === t);
    const row = (t, label, papel) => { const x = ultimo(t); return `<div class="fiscal-row"><span class="tag ${x ? 'ok' : 'warn'}">${label}</span><span>${x
      ? `${esc(dateFull(x.start))} a ${esc(dateFull(x.end))} · ${esc(x.count)} notas · ${esc(x.parties)} ${papel}`
      : `<span class="muted">não importado: ${papel} não serão reconhecidos</span>`}</span></div>`; };
    body.innerHTML = row('saidas', 'Saídas', 'clientes') + row('entradas', 'Entradas', 'fornecedores');
  }
  async function previewFiscal(kind, file) {
    if (ocupado('fiscal')) return; S.busy.fiscal = 'lendo';
    busyBody('fiscal', `Lendo "${file.name}" e conferindo os totais impressos…`);
    try {
      const f = new FormData(); f.append('file', file);
      const r = await api(M() + '/fiscal/inspect', { method: 'POST', body: f });
      const m = r.metadata || {}, label = r.tipo === 'saidas' ? 'Saídas (clientes)' : 'Entradas (fornecedores)';
      const body = part('fiscal', 'body'); S.busy.fiscal = 'previa';
      body.innerHTML = `<div class="preview"><h3>${label}: prévia (ainda não salva)</h3>
        <dl class="facts"><div><dt>Período</dt><dd>${esc(dateFull(m.start))} a ${esc(dateFull(m.end))}</dd></div><div><dt>Notas</dt><dd>${esc(m.count)}</dd></div><div><dt>Total geral</dt><dd class="num">${esc(money(m.total_geral))}</dd></div></dl>
        <p class="small muted">${esc(m.parties)} ${r.tipo === 'saidas' ? 'clientes' : 'fornecedores'} · a soma das notas confere com o total impresso e com ${esc(m.blocos_conferidos)} subtotais.</p>
        <label class="check"><input type="checkbox" data-role="ok"> <span>Conferi empresa, período e total no relatório da Domínio.</span></label>
        <div class="row-actions"><button type="button" class="btn primary" data-act="save" disabled>Salvar notas</button><button type="button" class="btn ghost" data-act="cancel">Descartar prévia</button></div></div>`;
      const ok = body.querySelector('[data-role=ok]'), save = body.querySelector('[data-act=save]');
      ok.onchange = () => { save.disabled = !ok.checked; };
      body.querySelector('[data-act=cancel]').onclick = () => { S.busy.fiscal = false; renderFiscal(); };
      save.onclick = async () => {
        if (save.disabled) return; save.disabled = true; S.busy.fiscal = 'salvando'; busyBody('fiscal', 'Salvando notas…');
        try { const f2 = new FormData(); f2.append('file', file); f2.append('confirmed_hash', r.sha256); const s = await api(M() + '/fiscal/save', { method: 'POST', body: f2 });
              S.busy.fiscal = false; toast(s.duplicate ? 'Este relatório já estava salvo.' : 'Notas salvas.'); await reloadAll(); }
        catch (e) { failBody('fiscal', e, renderFiscal); toast(e.message, true); }
      };
    } catch (e) { failBody('fiscal', e, renderFiscal); }
  }

  /* ---------------- conciliação + lançamentos ---------------- */
  let runSeq = 0;
  async function autoRun(keepTab) {
    if (!S.sel.bank || !S.sel.finance) {
      hideResults(); $('empty').hidden = !S.cid || !(S.detail && S.detail.plan && (S.detail.banks || []).length);
      $('empty').textContent = !S.sel.bank && !S.sel.finance ? 'Importe o extrato e o relatório financeiro do mesmo mês para ver o fechamento e os lançamentos.'
        : !S.sel.bank ? 'Falta o extrato bancário desta conta.' : 'Falta o relatório financeiro desta conta.';
      return;
    }
    const seq = ++runSeq;
    if (!S.review) { $('empty').hidden = false; $('empty').innerHTML = '<span class="status-line center"><span class="spinner"></span>Conciliando…</span>'; }
    try {
      const q = `bank_upload_id=${enc(S.sel.bank)}&finance_source_id=${enc(S.sel.finance)}`;
      const r = await api(`/api/v10/company/${enc(S.cid)}/review?${q}`);
      let m = null, merr = '';
      if (S.cfg) { try { m = await api(M() + '/lancamentos?' + q); } catch (e) { merr = e.message; } }
      if (seq !== runSeq) return;
      Object.assign(S, { review: r, motor: m, motorErr: merr, q });
      S.lpicked.clear();
      for (const it of (m ? m.items : [])) for (const ln of it.lines || []) { if (ln.debit_name) S.accNames[ln.debit] = ln.debit_name; if (ln.credit_name) S.accNames[ln.credit] = ln.credit_name; }
      $('empty').hidden = true;
      if (!keepTab) S.tab = m ? 'lanc' : 'pend';
      renderClosing(); renderTabs(); renderPanel();
    } catch (e) { if (seq !== runSeq) return; hideResults(); $('empty').hidden = false; $('empty').textContent = e.message; }
  }
  function hideResults() { $('closing').hidden = true; $('work').hidden = true; }
  function derived() {
    const r = S.review;
    const gB = new Set([...(r.groups || []).map(g => g.bank_row), ...(r.residual || []).flatMap(x => x.bank_rows)]);
    const gF = new Set([...(r.groups || []).flatMap(g => g.finance_rows || []), ...(r.residual || []).flatMap(x => x.finance_rows)]);
    return { onlyBank: (r.only_bank || []).filter(x => !gB.has(x.row)), onlyFin: (r.only_finance || []).filter(x => !gF.has(x.row)) };
  }
  function renderClosing() {
    const r = S.review, d = derived();
    const bsrc = (r.sources.banks || []).find(x => x.id === r.bank_upload_id) || {}, fsrc = (r.sources.financial || []).find(x => x.id === r.finance_source_id) || {};
    const bm = bsrc.metadata || {}, fm = fsrc.metadata || {};
    const nb = toNum(bm.netMovement), nf = toNum(fm.liquido_movimento);
    $('closingTitle').textContent = 'Fechamento ' + monthName(bm.start || fm.start);
    $('closingPeriod').textContent = `Extrato ${dateFull(bm.start)} a ${dateFull(bm.end)} · financeiro ${dateFull(fm.start)} a ${dateFull(fm.end)}`;
    $('netBank').textContent = money(nb); $('netFin').textContent = money(nf);
    const diffEl = $('netDiff'), note = $('netDiffNote');
    if (nb === null || nf === null) { diffEl.textContent = '—'; diffEl.className = 'num'; note.textContent = 'Um dos arquivos não informa o líquido do período.'; }
    else {
      const dc = Math.round(nb * 100) - Math.round(nf * 100);
      diffEl.textContent = money(dc / 100); diffEl.className = 'num ' + (dc === 0 ? 'zero' : Math.abs(dc) <= 100 ? 'near' : 'off');
      const resid = (r.residual || []).reduce((n, x) => n + cents(x.diferenca), 0);
      const pend = d.onlyBank.reduce((n, x) => n + cents(x.amount), 0) - d.onlyFin.reduce((n, x) => n + cents(x.amount), 0);
      note.textContent = dc === 0 ? 'Banco e financeiro fecham no período.'
        : resid + pend === dc ? `Explicada: ${money(resid / 100)} em lançamentos do financeiro com centavos diferentes do banco` + (pend ? ` e ${money(pend / 100)} em pendências do confronto.` : '.')
        : 'Não é explicada só por centavos e pendências: confira saldo inicial e movimentos fora do período.';
    }
    const total = r.count_bank || 0;
    let seg, info;
    if (S.motor) {
      const L = S.motor.items, cnt = (...l) => L.filter(x => l.includes(x.layer) && x.status !== 'PENDENTE').length;
      const appr = L.filter(x => x.decision.status === 'APROVADO').length;
      const pend = L.filter(x => x.status === 'PENDENTE' && x.decision.status !== 'APROVADO').length;
      seg = [['c-strong', 'Cliente / fornecedor', cnt('CLIENTE', 'FORNECEDOR')], ['c-review', 'Transferência entre contas', cnt('TRANSFERENCIA', 'GRUPO')],
             ['c-group', 'Regra', cnt('REGRA')], ['c-appr', 'Escolhida por você', L.filter(x => x.status === 'PENDENTE' && x.decision.status === 'APROVADO').length], ['c-due', 'Sem contrapartida', pend]];
      info = `${L.length - pend} de ${L.length} movimentos com contrapartida (${pct(L.length - pend, L.length)}) · ${appr} aprovados para exportar`;
    } else {
      const covered = total - d.onlyBank.length;
      seg = [['c-strong', 'Com par no financeiro', covered], ['c-due', 'Sem par', d.onlyBank.length]];
      info = `${covered} de ${total} movimentos do banco com par no financeiro (${pct(covered, total)})` + (S.motorErr ? ` · ${S.motorErr}` : '');
    }
    const tot = seg.reduce((n, s) => n + s[2], 0) || 1;
    $('meter').innerHTML = seg.filter(s => s[2]).map(s => `<span class="${s[0]}" style="width:${(s[2] / tot * 100).toFixed(3)}%" title="${esc(s[1])}: ${s[2]}"></span>`).join('');
    $('meter').setAttribute('aria-label', info);
    $('meterLegend').innerHTML = seg.filter(s => s[2] || s[0] === 'c-due').map(s => `<li><i class="${s[0]}"></i>${esc(s[1])} <b>${s[2]}</b></li>`).join('') + `<li class="muted">${esc(info)}</li>`;
    $('closing').hidden = false;
  }
  const pct = (a, b) => b ? (a / b * 100).toLocaleString('pt-BR', { maximumFractionDigits: 1 }) + '%' : '—';
  function monthName(iso) {
    const m = /^(\d{4})-(\d{2})/.exec(iso || ''); if (!m) return 'do período';
    return `de ${['janeiro', 'fevereiro', 'março', 'abril', 'maio', 'junho', 'julho', 'agosto', 'setembro', 'outubro', 'novembro', 'dezembro'][+m[2] - 1]} de ${m[1]}`;
  }

  /* ---------------- abas ---------------- */
  function renderTabs() {
    const d = derived(), pend = S.motor ? S.motor.items.filter(x => x.status === 'PENDENTE' && x.decision.status !== 'APROVADO').length : 0;
    const tabs = [['lanc', 'Lançamentos', pend], ['pend', 'Pendências do confronto', d.onlyBank.length + d.onlyFin.length]];
    $('tabs').innerHTML = tabs.map(([k, label, n]) => `<button type="button" role="tab" class="tab${n ? ' due' : ''}" data-tab="${k}" aria-selected="${S.tab === k}">${esc(label)} <span class="count">${n}</span></button>`).join('');
    $('tabs').querySelectorAll('.tab').forEach(b => b.onclick = () => { S.tab = b.dataset.tab; renderTabs(); renderPanel(); });
    $('work').hidden = false;
  }
  const matches = (...vals) => { const q = S.search.trim().toLowerCase(); if (!q) return true; const qn = q.replace(/\./g, '').replace(',', '.');
    return vals.some(v => String(v ?? '').toLowerCase().includes(q) || String(toNum(v) ?? '').includes(qn) || money(v).toLowerCase().includes(q)); };
  function renderPanel() { $('panel').innerHTML = S.tab === 'lanc' ? panelLanc() : panelPending(derived()); wirePanel(); }

  /* ---------- Lançamentos ---------- */
  const LAYER = { CLIENTE: ['Cliente', 'ok'], FORNECEDOR: ['Fornecedor', 'ok'], TRANSFERENCIA: ['Transferência', 'info'], GRUPO: ['Grupo', 'info'], REGRA: ['Regra', 'group'], PENDENTE: ['Sem contrapartida', 'due'] };
  const isDone = x => x.decision.status === 'APROVADO';
  const contraOf = x => { if (isDone(x)) { const ln = x.lines[0] || {}; return toNum(x.amount) < 0 ? ln.debit : ln.credit; } return x.contra; };
  const rowWords = x => new Set(normTxt([x.description, x.party, x.fin_description].join(' ')).split(' '));
  const PREFIXO_BANCO = /^(PIX|TED|DOC|TEF|TRANSF(ERENCIA)?|PAGAMENTO|PAG|PGTO|BOLETO|DEPOSITO|DEP)( (ENVIAD[OA]|RECEBID[OA]|PAGO|PAGA|EFETUAD[OA]|AGENDAD[OA]|EMITID[OA]))?( (DE|PARA|A))?\s+/;
  const LIGA = new Set(['DE', 'DA', 'DO', 'DOS', 'DAS', 'E', 'A', 'O', 'REF', 'N', 'NO', 'NA', 'P', 'PARA', 'COM']);
  function patternOf(x) {
    // trecho que descreve a natureza do movimento: histórico do financeiro; sem ele, o do banco
    // financeiro genérico ("TRANSF. ENTRE CONTAS") não diz a natureza: usa o nome que o banco mostra
    const doBanco = normTxt(x.description).replace(PREFIXO_BANCO, ''), fin = normTxt(x.fin_description);
    const base = fin && !(/^TRANS?F/.test(fin) && /[A-Z]{3}/.test(doBanco)) ? fin : doBanco;
    const words = base.split(' ').filter(w => w && !/\d/.test(w) && w.length > 1);
    const k = [];
    for (const w of words) { if (k.length >= 4) break; k.push(w); if (k.length >= 2 && !LIGA.has(w)) break; }
    return k.filter(w => !LIGA.has(w)).join(' ');
  }
  const ruleHits = (pattern, sgn, except) => {
    const need = normTxt(pattern).split(' ').filter(Boolean); if (!need.length) return [];
    return S.motor.items.filter(x => x !== except && !isDone(x) && (toNum(x.amount) > 0 ? '+' : '-') === sgn && need.every(w => rowWords(x).has(w)));
  };
  function accCell(x, out) {
    const ln = (x.lines || [])[0] || {}, bank = S.motor.bank_code;
    const contra = contraOf(x), bankSide = out ? (ln.credit || bank) : (ln.debit || bank);
    const accTxt = c => c ? `<b class="num">${esc(c)}</b><small>${esc(S.accNames[c] || '')}</small>` : '';
    const editable = S.editing === x.bank_row || !contra;
    const contraHtml = editable ? acct('ct' + x.bank_row, S.editing === x.bank_row ? contra : '', '', { placeholder: 'Conta' })
      : `<button type="button" class="acc-btn" data-edit="${x.bank_row}" title="Alterar conta">${accTxt(contra)}<span class="pencil" aria-hidden="true">✎</span></button>`;
    return out ? [contraHtml, accTxt(bankSide)] : [accTxt(bankSide), contraHtml];
  }
  function panelLanc() {
    if (!S.motor) return `<section class="block"><p class="empty-state">${esc(S.motorErr || 'Não foi possível montar os lançamentos.')}</p></section>`;
    const L = S.motor.items;
    const semParam = !(S.motor.params && S.motor.params.saved);
    const fn = S.motor.fiscal_notes || {};
    const semNotas = !fn.clientes && !fn.fornecedores ? 'Nenhum relatório de notas da Domínio importado (passo 4).'
      : !fn.clientes ? 'Falta o relatório de Saídas da Domínio (clientes).' : !fn.fornecedores ? 'Falta o relatório de Entradas da Domínio (fornecedores).' : '';
    const F = { todos: ['Todos', () => true], pend: ['Sem contrapartida', x => x.status === 'PENDENTE' && !isDone(x)], alta: ['Confiança alta', x => x.confidence === 'ALTA' && !isDone(x)],
                sug: ['Sugeridos a aprovar', x => x.status === 'SUGERIDO' && !isDone(x)], apr: ['Aprovados', isDone] };
    const vis = L.filter(F[S.lfilter][1]).filter(x => matches(x.description, x.party, x.history, x.amount, x.contra));
    const appr = L.filter(isDone).length, sel = vis.filter(x => !isDone(x) && x.contra);
    const groups = S.lfilter === 'pend' ? groupPending(L.filter(F.pend[1])) : [];
    return `<section class="block"><div class="batch">
        <div class="chips">${Object.entries(F).map(([k, [lab, fn]]) => `<button type="button" class="chip${S.lfilter === k ? ' on' : ''}" data-lf="${k}">${esc(lab)} <span class="num">${L.filter(fn).length}</span></button>`).join('')}</div>
        <div class="row-actions">
          <button type="button" class="btn primary" id="approvePicked" ${S.lpicked.size ? '' : 'disabled'}>Aprovar selecionados (${S.lpicked.size})</button>
          <a class="btn ghost ${appr ? '' : 'disabled'}" href="${appr ? M() + '/export?' + S.q : '#'}" ${appr ? 'download' : 'aria-disabled="true"'}>Arquivo Domínio (${appr})</a>
          <a class="btn ghost ${appr ? '' : 'disabled'}" href="${appr ? M() + '/export?' + S.q + '&formato=csv' : '#'}" ${appr ? 'download' : 'aria-disabled="true"'}>Planilha</a>
        </div></div>
      ${semNotas ? `<div class="hint-bar"><span>${esc(semNotas)} Sem elas o motor não reconhece clientes e fornecedores no extrato.</span><button type="button" class="btn ghost small" data-go="notas">Importar notas</button></div>` : ''}
      ${semParam ? `<div class="hint-bar"><span>Contrapartidas padrão ainda não definidas: clientes e fornecedores reconhecidos pelas notas ficam sem conta. Você pode escolher as contas aqui mesmo ou definir o padrão uma vez.</span><button type="button" class="btn ghost small" data-go="contas">Definir contrapartidas</button></div>` : ''}
      ${groups.length ? `<div class="rules-hint"><h3>Naturezas que se repetem</h3><p class="small muted">O motor agrupou os movimentos sem contrapartida pelo histórico. Defina a conta de um grupo: ele mostra os lançamentos que vão receber a mesma conta e oferece uma regra para os próximos meses.</p>
        <div class="nat-grid">${groups.slice(0, 9).map((g, i) => `<div class="nat"><div class="nat-txt"><b>${esc(g.key)}</b><small>${g.items.length} movimentos · ${money(g.total / 100)} · ${g.sign === '+' ? 'entradas' : 'saídas'}</small><small class="muted">ex.: ${esc(g.items[0].description)}</small></div>
          <div class="nat-act">${acct('nat' + i, '', '', { placeholder: 'Conta' })}<button type="button" class="btn ghost small" data-nat="${i}">Definir</button></div></div>`).join('')}</div></div>` : ''}
      ${vis.length ? `<table class="lanc"><thead><tr><th><input type="checkbox" id="lpAll" aria-label="Selecionar todos com conta" ${sel.length && sel.every(x => S.lpicked.has(x.bank_row)) ? 'checked' : ''}></th><th>Data</th><th>Movimento</th><th>Débito</th><th>Crédito</th><th class="v">Valor</th><th>Por quê</th><th></th></tr></thead><tbody>${vis.map(lancRow).join('')}</tbody></table>`
        : '<p class="empty-state">Nada neste filtro.</p>'}
      ${rulesBox()}
      <p class="small muted pad">Arquivo no "Leiaute Domínio Sistemas com Separador" (registros 0000/6000/6100). Antes do primeiro uso, importe na Domínio um arquivo com poucos lançamentos para homologar.</p>
    </section>`;
  }
  S._groups = [];
  function groupPending(items) {
    const by = new Map();
    for (const x of items) {
      const key = patternOf(x); if (key.length < 3) continue;
      const sg = toNum(x.amount) > 0 ? '+' : '-', k = key + '|' + sg;
      if (!by.has(k)) by.set(k, { key, sign: sg, items: [], total: 0 });
      const g = by.get(k); g.items.push(x); g.total += Math.abs(cents(x.amount));
    }
    S._groups = [...by.values()].filter(g => g.items.length > 1).sort((a, b) => b.items.length - a.items.length || b.total - a.total);
    return S._groups;
  }
  function rulesBox() {
    const rules = (S.cfg && S.cfg.rules) || [];
    if (!rules.length) return '';
    return `<details class="rules-box"><summary>Regras da empresa (${rules.length})</summary><table class="mini"><thead><tr><th>Histórico contém</th><th>Sentido</th><th>Conta</th><th></th></tr></thead><tbody>${rules.map(r =>
      `<tr><td>${esc(r.pattern)}</td><td>${r.sign === '+' ? 'Entradas' : r.sign === '-' ? 'Saídas' : 'Ambos'}</td><td>${esc(r.account)} · ${esc(r.account_name || '')}</td><td><button type="button" class="btn link" data-del-rule="${esc(r.id)}">Remover</button></td></tr>`).join('')}</tbody></table></details>`;
  }
  function lancRow(x) {
    const done = isDone(x), out = toNum(x.amount) < 0;
    const manual = done && (x.status === 'PENDENTE' || contraOf(x) !== x.contra);
    const [lab, cls] = manual ? [x.status === 'PENDENTE' ? 'Escolhida por você' : 'Alterada por você', 'ok'] : (LAYER[x.layer] || [x.layer, 'info']);
    const [deb, cred] = accCell(x, out);
    const editing = S.editing === x.bank_row || (!x.contra && !done);
    return `<tr class="${done ? 'is-done' : ''}" data-row="${x.bank_row}">
      <td class="sel">${!done && x.contra && S.editing !== x.bank_row ? `<input type="checkbox" data-lpick="${x.bank_row}" ${S.lpicked.has(x.bank_row) ? 'checked' : ''} aria-label="Selecionar">` : ''}</td>
      <td class="d">${date(x.date)}</td>
      <td class="desc">${esc(x.description)}<small>${esc(x.party)}${x.finance_rows.length ? ` · ${x.finance_rows.length} lanç. no financeiro` : ' · sem par no financeiro'}</small></td>
      <td class="acc">${deb}</td><td class="acc">${cred}</td>
      <td class="v ${sign(x.amount)}">${money(x.amount)}</td>
      <td class="why"><span class="tag ${cls}">${esc(lab)}${!manual && x.confidence && x.confidence !== 'REGRA' ? ' · ' + esc(x.confidence.toLowerCase()) : ''}</span><small>${esc(manual ? (x.contra ? `Sugestão do motor era ${x.contra}.` : 'Conta definida na aprovação.') : x.reason)}</small></td>
      <td class="act">${editing ? `<button type="button" class="btn primary small" data-save="${x.bank_row}">Aprovar</button>${S.editing === x.bank_row ? `<button type="button" class="btn link muted-link" data-cancel="1">Cancelar</button>` : ''}`
        : done ? '<span class="tag ok">Aprovado</span>' : `<button type="button" class="btn ghost small" data-one="${x.bank_row}">Aprovar</button>`}</td></tr>`;
  }

  /* ---------- Pendências do confronto ---------- */
  function category(desc, amount) {
    const s = String(desc || '').toUpperCase();
    if (/TARIFA|TAXA|IOF|JUROS|ENCARGO|PACOTE DE SERV|MANUT/.test(s)) return 'Tarifas, juros e encargos';
    if (/TRANSF.*ENTRE|ENTRE CONTAS|APLICA|RESGATE|INVEST/.test(s)) return 'Transferências e aplicações';
    return (toNum(amount) || 0) > 0 ? 'Entradas' : 'Saídas';
  }
  function sideTable(rows, descOf, extraOf) {
    const vis = rows.filter(x => matches(descOf(x), x.amount, x.document));
    if (!vis.length) return `<p class="empty-state">${rows.length ? 'Nada encontrado na busca.' : 'Nenhuma pendência deste lado.'}</p>`;
    const by = new Map(); for (const x of vis) { const c = category(descOf(x), x.amount); if (!by.has(c)) by.set(c, []); by.get(c).push(x); }
    const order = ['Entradas', 'Saídas', 'Transferências e aplicações', 'Tarifas, juros e encargos'];
    return `<table><thead><tr><th>Data</th><th>Descrição</th><th class="v">Valor</th></tr></thead><tbody>${[...by.entries()].sort((a, b) => order.indexOf(a[0]) - order.indexOf(b[0])).map(([cat, list]) =>
      `<tr class="cat"><td colspan="2">${esc(cat)} · ${list.length}</td><td class="v">${money(list.reduce((n, x) => n + cents(x.amount), 0) / 100)}</td></tr>` +
      list.map(x => `<tr><td class="d">${date(x.date)}</td><td class="desc">${esc(descOf(x))}${extraOf ? `<small>${esc(extraOf(x))}</small>` : ''}</td><td class="v ${sign(x.amount)}">${money(x.amount)}</td></tr>`).join('')).join('')}</tbody></table>`;
  }
  function panelPending(d) {
    const sum = l => money(l.reduce((n, x) => n + cents(x.amount), 0) / 100);
    return `<p class="small muted">O que o confronto extrato × financeiro não conseguiu parear. Mesma data e valor, somas no mesmo dia e diferenças de centavos já são pareadas automaticamente.</p><div class="split">
      <section class="block"><div class="block-head"><h3>No banco, sem lançamento no financeiro (${d.onlyBank.length})</h3><span class="num">${sum(d.onlyBank)}</span></div>${sideTable(d.onlyBank, x => x.description, x => x.document ? 'Doc. ' + x.document : '')}</section>
      <section class="block"><div class="block-head"><h3>No financeiro, sem movimento no banco (${d.onlyFin.length})</h3><span class="num">${sum(d.onlyFin)}</span></div>${sideTable(d.onlyFin, x => x.description, x => [x.document && 'Doc. ' + x.document, x.origin].filter(Boolean).join(' · '))}</section></div>`;
  }

  /* ---------- ações ---------- */
  function wirePanel() {
    const p = $('panel');
    p.querySelectorAll('[data-lf]').forEach(b => b.onclick = () => { S.lfilter = b.dataset.lf; S.lpicked.clear(); S.editing = null; renderPanel(); });
    p.querySelectorAll('[data-lpick]').forEach(cb => cb.onchange = () => { const k = +cb.dataset.lpick; cb.checked ? S.lpicked.add(k) : S.lpicked.delete(k); syncBtn(); });
    const la = $('lpAll'); if (la) la.onchange = () => { p.querySelectorAll('[data-lpick]').forEach(cb => { cb.checked = la.checked; const k = +cb.dataset.lpick; la.checked ? S.lpicked.add(k) : S.lpicked.delete(k); }); syncBtn(); };
    const ap = $('approvePicked'); if (ap) ap.onclick = () => approve([...S.lpicked].map(r => ({ bank_row: r })));
    p.querySelectorAll('[data-one]').forEach(b => b.onclick = () => approve([{ bank_row: +b.dataset.one }]));
    p.querySelectorAll('[data-edit]').forEach(b => b.onclick = () => { S.editing = +b.dataset.edit; renderPanel(); const i = $('ct' + S.editing); if (i) { i.focus(); i.select(); } });
    p.querySelectorAll('[data-cancel]').forEach(b => b.onclick = () => { S.editing = null; renderPanel(); });
    p.querySelectorAll('[data-save]').forEach(b => b.onclick = () => saveManual(+b.dataset.save));
    p.querySelectorAll('input[id^=ct]').forEach(i => i.addEventListener('keydown', e => { if (e.key === 'Enter' && $('acctPop').hidden) saveManual(+i.id.slice(2)); }));
    p.querySelectorAll('[data-nat]').forEach(b => b.onclick = () => natDefine(+b.dataset.nat));
    p.querySelectorAll('[data-go]').forEach(b => b.onclick = () => { S.setupOpen = true; renderSetup(); const st = document.querySelector(`[data-step=${b.dataset.go}]`); if (st) st.scrollIntoView({ behavior: 'smooth', block: 'start' }); });
    p.querySelectorAll('[data-del-rule]').forEach(b => b.onclick = async () => { try { await api(M() + '/rules/' + enc(b.dataset.delRule), { method: 'DELETE' }); toast('Regra removida.'); await reloadAll(); } catch (e) { toast(e.message, true); } });
  }
  function syncBtn() { const b = $('approvePicked'); if (b) { b.disabled = !S.lpicked.size; b.textContent = `Aprovar selecionados (${S.lpicked.size})`; } }
  async function approve(items, quiet) {
    try {
      for (let i = 0; i < items.length; i += 500) await api(M() + '/decision', { method: 'POST', json: { bank_upload_id: S.review.bank_upload_id, finance_source_id: S.review.finance_source_id, action: 'APROVAR', items: items.slice(i, i + 500) } });
      if (!quiet) toast(`${items.length} lançamento(s) aprovado(s).`);
      S.lpicked.clear(); S.editing = null; await autoRun(true); return true;
    } catch (e) { toast(e.message, true); return false; }
  }
  async function saveManual(row) {
    const inp = $('ct' + row), x = S.motor.items.find(i => i.bank_row === row);
    const contra = (inp && inp.value || '').trim();
    if (!contra) { toast('Escolha a conta de contrapartida.', true); if (inp) inp.focus(); return; }
    const changed = contra !== (x.contra || '');
    if (!(await approve([{ bank_row: row, contra }], true))) return;
    toast('Lançamento aprovado.');
    if (changed) smartSuggest(S.motor.items.find(i => i.bank_row === row) || x, contra);
  }
  function natDefine(i) {
    const g = S._groups[i], inp = $('nat' + i), contra = (inp && inp.value || '').trim();
    if (!g || !contra) { toast('Escolha a conta para este grupo.', true); return; }
    if (!S.accNames[contra]) { toast('Escolha a conta na lista do plano.', true); return; }
    smartSuggest(g.items[0], contra, g.key, true);
  }

  /* ---------- sugestor: mesma conta para os parecidos + regra ---------- */
  function smartSuggest(x, contra, pattern, includeSelf) {
    const sgn = toNum(x.amount) > 0 ? '+' : '-';
    const analytic = ['CLIENTE', 'FORNECEDOR'].includes(x.layer);
    const papel = x.layer === 'CLIENTE' ? 'cliente' : 'fornecedor';
    let pat = pattern || patternOf(x);
    const dlg = $('smartDialog');
    $('smartText').innerHTML = `Conta <b>${esc(contra)} · ${esc(S.accNames[contra] || '')}</b> para "${esc(x.description)}".`;
    $('smartRule').innerHTML = analytic
      ? `<label class="check"><input type="checkbox" id="smRule" checked> <span>Usar sempre esta conta para <b>${esc(x.party)}</b> (${papel}) nos próximos meses</span></label>`
      : `<div class="smart-rule"><label class="check"><input type="checkbox" id="smRule" checked> <span>Criar regra para os próximos meses: ${sgn === '+' ? 'entradas' : 'saídas'} com histórico contendo</span></label>
         <input id="smPattern" value="${esc(pat)}" aria-label="Palavras da regra"></div>`;
    const draw = () => {
      const hits = analytic ? S.motor.items.filter(i => i !== x && !isDone(i) && normTxt(i.party) === normTxt(x.party) && (toNum(i.amount) > 0 ? '+' : '-') === sgn)
                            : ruleHits(pat, sgn, includeSelf ? null : x);
      $('smartTitle').textContent = hits.length ? `Usar a mesma conta em ${hits.length} lançamento(s) parecido(s)?` : 'Guardar para os próximos meses?';
      $('smartList').innerHTML = hits.length ? `<label class="check all"><input type="checkbox" id="smAll" checked> <span>Selecionar todos</span></label><table class="mini smart"><tbody>${hits.map(h => `<tr><td><input type="checkbox" data-sm="${h.bank_row}" checked aria-label="Incluir"></td><td class="d">${date(h.date)}</td><td>${esc(h.description)}<small> ${esc(h.party)}</small></td><td class="v ${sign(h.amount)}">${money(h.amount)}</td><td class="muted small">${h.contra ? 'hoje: ' + esc(h.contra) : 'sem conta'}</td></tr>`).join('')}</tbody></table>`
        : '<p class="small muted">Nenhum outro lançamento pendente com esse histórico neste extrato.</p>';
      const all = $('smAll'); if (all) all.onchange = () => $('smartList').querySelectorAll('[data-sm]').forEach(c => { c.checked = all.checked; });
      $('smartOk').textContent = hits.length ? 'Aplicar e aprovar' : 'Salvar';
    };
    draw();
    const pi = $('smPattern'); if (pi) pi.oninput = () => { pat = pi.value; draw(); };
    dlg.returnValue = ''; dlg.showModal();
    dlg.onclose = async () => {
      if (dlg.returnValue !== 'ok') { if (includeSelf) toast('Nada foi alterado.'); return; }
      const rows = [...$('smartList').querySelectorAll('[data-sm]:checked')].map(c => ({ bank_row: +c.dataset.sm, contra }));
      const ruleOn = $('smRule') && $('smRule').checked;
      try {
        if (ruleOn) {
          if (analytic) await api(M() + '/parties', { method: 'POST', json: { role: papel, name: x.party, account_in: contra, account_out: contra } });
          else if (normTxt(pat).length >= 3) await api(M() + '/rules', { method: 'POST', json: { pattern: normTxt(pat), sign: sgn, account: contra, label: '' } });
        }
        if (rows.length) await approve(rows, true);
        toast(`${rows.length ? rows.length + ' lançamento(s) aprovado(s)' : 'Nenhum lançamento alterado'}${ruleOn ? ' e regra salva para os próximos meses' : ''}.`);
        await reloadAll();
      } catch (e) { toast(e.message, true); }
    };
  }

  /* ---------------- eventos ---------------- */
  $('company').addEventListener('change', e => (e.target.value === '__new' ? Promise.resolve(startNewCompany()) : loadCompany(e.target.value)).catch(err => toast(err.message, true)));
  $('bankAccount').addEventListener('change', e => loadBank(e.target.value).catch(err => toast(err.message, true)));
  $('setupToggle').addEventListener('click', () => { S.setupOpen = !S.setupOpen; renderSetup(); });
  let st; $('search').addEventListener('input', e => { clearTimeout(st); st = setTimeout(() => { S.search = e.target.value; if (S.review) renderPanel(); }, 120); });
  wireSlot('bank'); wireSlot('finance'); wireSlot('fiscal');
  boot().catch(e => notice(esc(e.message) + ' — confira se o Hub está aberto (iniciar_windows.bat).'));
})();
