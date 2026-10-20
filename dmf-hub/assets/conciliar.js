/* DMF Hub — Conciliação e lançamentos (v1.0.9). Ferramenta única.
   Configuração da empresa (uma vez) → extrato + financeiro + notas Domínio do mês →
   fechamento, contrapartida sugerida para cada movimento, aprovação e arquivo Domínio.
   Nada aqui aprova sozinho: aprovar exige ação humana com justificativa (auditoria). */
(function () {
  'use strict';
  const $ = id => document.getElementById(id);
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const S = { csrf: '', companies: [], cid: '', detail: null, cfg: null, bankId: '', newCompany: false,
              sources: { bank: [], finance: [] }, sel: { bank: '', finance: '' }, review: null, motor: null,
              tab: 'lanc', lfilter: 'todos', search: '', picked: new Set(), lpicked: new Set(), busy: {},
              setupOpen: null, accNames: {} };

  /* ---------------- formatos (padrão brasileiro) ---------------- */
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

  /* ---------------- API (mesma sessão/CSRF do workspace) ---------------- */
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
  async function bootstrap() {
    const b = await fetch('/api/bootstrap', { credentials: 'same-origin', cache: 'no-store' }).then(r => r.json());
    S.csrf = b.csrf;
  }
  async function boot() {
    await bootstrap();
    await loadCompanies(new URLSearchParams(location.search).get('empresa') || recall('cid'));
  }
  async function loadCompanies(want) {
    const c = await api('/api/v4/companies');
    S.companies = c.companies || [];
    const sel = $('company');
    sel.innerHTML = S.companies.map(x => `<option value="${esc(x.id)}">${esc(x.name)} · ${esc(fmtCnpj(x.cnpj))}</option>`).join('')
      + '<option value="__new">+ Cadastrar nova empresa</option>';
    if (!S.companies.length) { sel.value = '__new'; return startNewCompany(); }
    sel.value = S.companies.some(x => x.id === want) ? want : S.companies[0].id;
    await loadCompany(sel.value);
  }
  function startNewCompany() {
    S.newCompany = true; S.cid = ''; S.detail = null; S.cfg = null; S.review = null; S.motor = null;
    $('bankAccount').innerHTML = '<option>—</option>'; hideResults(); disableSlots(true); notice('');
    S.setupOpen = true; renderSetup();
  }

  async function loadCompany(cid) {
    S.newCompany = false; S.cid = cid; remember('cid', cid); S.review = null; S.motor = null; hideResults();
    await refreshConfig();
    const banks = S.detail.banks || [];
    const bsel = $('bankAccount');
    bsel.innerHTML = banks.length ? banks.map(b => `<option value="${esc(b.id)}">${esc(b.name)} · ${esc(b.account_number || 'sem número')}</option>`).join('') : '<option value="">Nenhuma conta</option>';
    const ready = !!(S.detail.plan && banks.length && S.cfg && S.cfg.ready);
    if (S.setupOpen === null || !ready) S.setupOpen = !ready;
    renderSetup();
    disableSlots(!(S.detail.plan && banks.length));
    if (!banks.length) { renderFiscal(); return; }
    const want = recall('bank:' + cid);
    bsel.value = banks.some(b => b.id === want) ? want : banks[0].id;
    await loadBank(bsel.value);
  }
  async function refreshConfig() {
    S.detail = await api(C());
    S.cfg = S.detail.plan ? await api(M() + '/config') : null;
    if (S.cfg) {
      const n = S.cfg.params_names || {};
      for (const k of Object.keys(n)) if (S.cfg.params[k]) S.accNames[S.cfg.params[k]] = n[k];
      for (const p of S.cfg.parties) { if (p.account_in) S.accNames[p.account_in] = p.account_in_name; if (p.account_out) S.accNames[p.account_out] = p.account_out_name; }
      for (const r of S.cfg.rules) S.accNames[r.account] = r.account_name;
      for (const b of S.cfg.banks) if (b.dominio_code) S.accNames[b.dominio_code] = S.accNames[b.dominio_code] || b.name;
    }
  }
  async function loadBank(bankId) {
    S.bankId = bankId; remember('bank:' + S.cid, bankId);
    await refreshSources();
    renderFiscal();
    autoRun();
  }

  /* ---------------- configuração da empresa ---------------- */
  function acct(id, value, label) {
    const v = value || '';
    return `<label class="field acct">${esc(label)}<input id="${id}" list="planList" value="${esc(v)}" inputmode="numeric" autocomplete="off" placeholder="Código ou nome da conta"><small data-acct-for="${id}">${esc(S.accNames[v] || '')}</small></label>`;
  }
  function stepState() {
    const d = S.detail, c = S.cfg;
    return {
      empresa: !!S.cid,
      plano: !!(d && d.plan),
      bancos: !!(d && (d.banks || []).length),
      contas: !!(c && c.params && c.params.transit_account),
      grupo: !!(c && c.parties.length),
      regras: !!(c && c.rules.length),
    };
  }
  function renderSetup() {
    const st = stepState(), d = S.detail || {}, c = S.cfg || { params: {}, parties: [], rules: [], fiscal: [] };
    const p = c.params || {};
    const resumo = [];
    if (S.cid) {
      resumo.push(d.plan ? `Plano com ${S.cfg ? S.cfg.plan_count : ''} contas` : 'sem plano de contas');
      resumo.push(`${(d.banks || []).length} conta(s) bancária(s)`);
      if (p.transit_account) resumo.push(`clientes ${p.client_mode === 'analitica' ? 'analítica' : p.client_account} · fornecedores ${p.supplier_mode === 'analitica' ? 'analítica' : p.supplier_account} · transitória ${p.transit_account}`);
      resumo.push(`${c.parties.length} empresa(s) do grupo/exceções · ${c.rules.length} regra(s)`);
    }
    $('setupSummary').textContent = S.newCompany ? 'Cadastre a empresa para começar.' : resumo.join(' · ');
    $('setupBody').hidden = !S.setupOpen;
    $('setupToggle').textContent = S.setupOpen ? 'Recolher' : 'Editar configuração';
    $('setupToggle').setAttribute('aria-expanded', String(!!S.setupOpen));
    if (!S.setupOpen) return;
    const step = (key, n, title, done, body, lock) => `<li class="step${done ? ' done' : ''}${lock ? ' locked' : ''}" data-step="${key}">
        <div class="step-num" aria-hidden="true">${done ? '✓' : n}</div>
        <div class="step-main"><h3>${esc(title)}</h3>${lock ? `<p class="muted small">${esc(lock)}</p>` : body}</div></li>`;
    const banks = (d.banks || []);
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
        ${banks.length ? `<table class="mini"><tbody>${banks.map(b => `<tr><td>${esc(b.name)}</td><td>${esc(b.branch || '')}</td><td>${esc(b.account_number || '')}</td><td>conta ${esc(b.dominio_code)} ${esc(S.accNames[b.dominio_code] || '')}</td></tr>`).join('')}</tbody></table>` : ''}
        <form class="grid5" id="fBank">
          <label class="field">Banco<input id="bName" required placeholder="Santander"></label>
          <label class="field">COMPE<input id="bCompe" maxlength="3" inputmode="numeric" placeholder="033"></label>
          <label class="field">Agência<input id="bBranch" placeholder="1788"></label>
          <label class="field">Conta com dígito<input id="bNumber" required placeholder="130024260"></label>
          ${acct('bCode', '', 'Conta no plano (código reduzido)')}
          <div class="row-actions"><button class="btn ${banks.length ? 'ghost' : 'primary'}">Adicionar conta bancária</button></div>
        </form>`, st.plano ? '' : 'Importe o plano de contas primeiro.'),
      step('contas', 4, 'Contrapartidas padrão', st.contas, `
        <p class="small muted">Entrada no banco de quem é cliente (notas de saída) → conta de clientes. Saída para quem é fornecedor (notas de entrada) → conta de fornecedores. Transferência entre contas da própria empresa → transitória.</p>
        <form class="grid3" id="fParams">
          <div class="field">Clientes
            <div class="seg" role="radiogroup"><label><input type="radio" name="cm" value="unica" ${p.client_mode !== 'analitica' ? 'checked' : ''}> Conta única</label><label><input type="radio" name="cm" value="analitica" ${p.client_mode === 'analitica' ? 'checked' : ''}> Analítica por cliente</label></div>
            ${acct('pClient', p.client_account, 'Conta de clientes')}</div>
          <div class="field">Fornecedores
            <div class="seg" role="radiogroup"><label><input type="radio" name="sm" value="unica" ${p.supplier_mode !== 'analitica' ? 'checked' : ''}> Conta única</label><label><input type="radio" name="sm" value="analitica" ${p.supplier_mode === 'analitica' ? 'checked' : ''}> Analítica por fornecedor</label></div>
            ${acct('pSupplier', p.supplier_account, 'Conta de fornecedores')}</div>
          <div class="field">Transferência entre contas próprias
            ${acct('pTransit', p.transit_account, 'Conta transitória')}</div>
          <div class="row-actions"><button class="btn primary">Salvar contrapartidas</button></div>
        </form>`, st.bancos ? '' : 'Cadastre a conta bancária primeiro.'),
      step('grupo', 5, 'Empresas do grupo e contas analíticas', st.grupo, `
        <p class="small muted">Empresas do grupo usam conta própria (não a transitória). Cadastre aqui também o cliente ou fornecedor que tem conta analítica.</p>
        ${c.parties.length ? `<table class="mini"><thead><tr><th>Tipo</th><th>Nome</th><th>Entrada no banco</th><th>Saída do banco</th><th></th></tr></thead><tbody>${c.parties.map(x => `<tr><td>${esc({ grupo: 'Grupo', cliente: 'Cliente', fornecedor: 'Fornecedor' }[x.role])}</td><td>${esc(x.name)}${x.cnpj ? `<small> ${esc(fmtCnpj(x.cnpj))}</small>` : ''}</td><td>${esc(x.account_in)} ${esc(x.account_in_name || '')}</td><td>${esc(x.account_out)} ${esc(x.account_out_name || '')}</td><td><button type="button" class="btn link" data-del-party="${esc(x.id)}">Remover</button></td></tr>`).join('')}</tbody></table>` : ''}
        <form class="grid5" id="fParty">
          <label class="field">Tipo<select id="yRole"><option value="grupo">Empresa do grupo</option><option value="cliente">Cliente (analítica)</option><option value="fornecedor">Fornecedor (analítica)</option></select></label>
          <label class="field">Nome<input id="yName" required placeholder="Como aparece nas notas/extrato"></label>
          <label class="field">CNPJ (opcional)<input id="yCnpj" inputmode="numeric"></label>
          ${acct('yIn', '', 'Conta p/ entrada no banco')}
          ${acct('yOut', '', 'Conta p/ saída do banco')}
          <div class="row-actions"><button class="btn ghost">Adicionar</button></div>
        </form>`, st.contas ? '' : 'Salve as contrapartidas padrão primeiro.'),
      step('regras', 6, 'Regras por histórico', st.regras, `
        <p class="small muted">Para o que não é cliente, fornecedor nem transferência: tarifas, impostos, empréstimos, despesas. A primeira regra que combinar vence. Você também cria regras direto na aba Lançamentos.</p>
        ${c.rules.length ? `<table class="mini"><thead><tr><th>Histórico contém</th><th>Sentido</th><th>Conta</th><th></th></tr></thead><tbody>${c.rules.map(r => `<tr><td>${esc(r.pattern)}${r.label ? `<small> ${esc(r.label)}</small>` : ''}</td><td>${r.sign === '+' ? 'Entradas' : r.sign === '-' ? 'Saídas' : 'Ambos'}</td><td>${esc(r.account)} ${esc(r.account_name || '')}</td><td><button type="button" class="btn link" data-del-rule="${esc(r.id)}">Remover</button></td></tr>`).join('')}</tbody></table>` : ''}
        ${ruleForm('fRule', '', '-')}`, st.contas ? '' : 'Salve as contrapartidas padrão primeiro.'),
    ].join('');
    wireSetup();
  }
  function ruleForm(id, pattern, signv) {
    return `<form class="grid5" id="${id}">
      <label class="field">Histórico contém<input name="pattern" required minlength="3" value="${esc(pattern)}" placeholder="TARIFA"></label>
      <label class="field">Sentido<select name="sign"><option value="-" ${signv === '-' ? 'selected' : ''}>Saídas</option><option value="+" ${signv === '+' ? 'selected' : ''}>Entradas</option><option value="*" ${signv === '*' ? 'selected' : ''}>Ambos</option></select></label>
      ${acct(id + 'Acc', '', 'Conta')}
      <label class="field">Nome (opcional)<input name="label" placeholder="Tarifas bancárias"></label>
      <div class="row-actions"><button class="btn primary">Criar regra</button></div></form>`;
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
      await api(C() + '/banks', { method: 'POST', json: { name: $('bName').value.trim(), compe: $('bCompe').value.trim(), branch: $('bBranch').value.trim(), account_number: $('bNumber').value.trim(), dominio_code: $('bCode').value.trim() } });
      toast('Conta bancária cadastrada.'); await loadCompany(S.cid);
    });
    on('fParams', async f => {
      await api(M() + '/params', { method: 'POST', json: { client_mode: f.cm.value, supplier_mode: f.sm.value, client_account: $('pClient').value.trim(), supplier_account: $('pSupplier').value.trim(), transit_account: $('pTransit').value.trim() } });
      toast('Contrapartidas salvas.'); await reloadAll();
    });
    on('fParty', async () => {
      await api(M() + '/parties', { method: 'POST', json: { role: $('yRole').value, name: $('yName').value, cnpj: $('yCnpj').value, account_in: $('yIn').value.trim(), account_out: $('yOut').value.trim() } });
      toast('Cadastro adicionado.'); await reloadAll();
    });
    on('fRule', async f => { await saveRule(f, 'fRuleAcc'); });
    document.querySelectorAll('[data-del-party]').forEach(b => b.onclick = async () => { try { await api(M() + '/parties/' + enc(b.dataset.delParty), { method: 'DELETE' }); await reloadAll(); } catch (e) { toast(e.message, true); } });
    document.querySelectorAll('[data-del-rule]').forEach(b => b.onclick = async () => { try { await api(M() + '/rules/' + enc(b.dataset.delRule), { method: 'DELETE' }); await reloadAll(); } catch (e) { toast(e.message, true); } });
    wireAccts($('steps'));
  }
  async function saveRule(f, accId) {
    await api(M() + '/rules', { method: 'POST', json: { pattern: f.pattern.value, sign: f.sign.value, account: $(accId).value.trim(), label: f.label.value } });
    toast(`Regra "${f.pattern.value}" criada.`); await reloadAll();
  }
  async function reloadAll() {
    await refreshConfig(); renderSetup(); renderFiscal();
    if (S.sel.bank && S.sel.finance) await autoRun(true);
  }
  async function planImport(file) {
    if (!file) return;
    const st = $('planStatus'); st.innerHTML = '<span class="spinner"></span> Lendo plano…';
    try {
      const f = new FormData(); f.append('file', file);
      const r = await api(C() + '/plan/inspect', { method: 'POST', body: f });
      const m = r.metadata || {};
      st.innerHTML = `${esc(m.count)} contas · ${esc(m.analytics)} analíticas. <label class="check inline"><input type="checkbox" id="planOk"> Conferi o plano</label> <button type="button" class="btn primary small" id="planSave" disabled>Salvar plano</button>`;
      $('planOk').onchange = e => { $('planSave').disabled = !e.target.checked; };
      $('planSave').onclick = async () => {
        $('planSave').disabled = true;
        try { const f2 = new FormData(); f2.append('file', file); f2.append('confirm_all', 'true'); const s = await api(C() + '/plan/save', { method: 'POST', body: f2 }); toast(`Plano salvo: ${s.count || ''} contas.`); await loadCompany(S.cid); }
        catch (e) { toast(e.message, true); $('planSave').disabled = false; }
      };
    } catch (e) { st.innerHTML = `<span class="err">${esc(e.message)}</span>`; }
  }

  /* contas: busca no plano enquanto digita (só analíticas) */
  let accTimer;
  function wireAccts(root) {
    root.querySelectorAll('input[list=planList]').forEach(inp => {
      inp.addEventListener('input', () => {
        clearTimeout(accTimer);
        const q = inp.value.trim(); showAccName(inp);
        if (q.length < 1 || !S.cid) return;
        accTimer = setTimeout(async () => {
          try {
            const r = await api(C() + '/plan/search?q=' + enc(q));
            const list = (r.accounts || []).filter(a => a.analytical);
            for (const a of list) S.accNames[a.code] = a.description;
            $('planList').innerHTML = list.map(a => `<option value="${esc(a.code)}">${esc(a.code)} · ${esc(a.description)} (${esc(a.class_code)})</option>`).join('');
            showAccName(inp);
          } catch (_) {}
        }, 160);
      });
      inp.addEventListener('change', () => showAccName(inp));
    });
  }
  function showAccName(inp) { const s = document.querySelector(`[data-acct-for="${inp.id}"]`); if (s) s.textContent = S.accNames[inp.value.trim()] || ''; }

  /* ---------------- arquivos: extrato e financeiro ---------------- */
  const slot = kind => $('slot-' + kind);
  const part = (kind, role) => slot(kind).querySelector(`[data-role="${role}"]`);
  function disableSlots(off) { for (const k of ['bank', 'finance', 'fiscal']) { slot(k).classList.toggle('off', off); part(k, 'file').disabled = off; } }

  async function refreshSources(prefer) {
    const r = await api('/api/v9/company/' + enc(S.cid) + '/imports');
    const all = r.sources || {};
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
    if (saved) saved.addEventListener('change', e => { S.sel[kind] = e.target.value; renderSummary(kind); autoRun(); });
    input.addEventListener('change', () => { if (input.files[0]) (kind === 'fiscal' ? previewFiscal : preview)(kind, input.files[0]); input.value = ''; });
    s.addEventListener('dragover', e => { e.preventDefault(); if (!s.classList.contains('off')) s.classList.add('dragover'); });
    s.addEventListener('dragleave', () => s.classList.remove('dragover'));
    s.addEventListener('drop', e => { e.preventDefault(); s.classList.remove('dragover'); if (s.classList.contains('off')) return; const f = e.dataTransfer.files[0]; if (f) (kind === 'fiscal' ? previewFiscal : preview)(kind, f); });
  }
  const busyBody = (kind, text) => { part(kind, 'body').innerHTML = `<div class="status-line"><span class="spinner" aria-hidden="true"></span>${esc(text)}</div>`; };
  function failBody(kind, e, back) {
    part(kind, 'body').innerHTML = `<p class="err">${esc(e.message)}</p><div class="row-actions"><button type="button" class="btn ghost small" data-act="back">Voltar</button></div>`;
    part(kind, 'body').querySelector('[data-act=back]').onclick = () => { S.busy[kind] = false; back(); };
    S.busy[kind] = false;
  }

  async function preview(kind, file) {
    if (S.busy[kind]) return; S.busy[kind] = true;
    busyBody(kind, `Lendo "${file.name}"… pode levar alguns segundos.`);
    try {
      let meta, count, sha = '';
      const f = new FormData(); f.append('file', file);
      if (kind === 'bank') {
        f.append('kind', 'bank'); f.append('bank_id', S.bankId); f.append('action', 'preview');
        const r = await api(C() + '/upload', { method: 'POST', body: f }); meta = r.metadata || {}; count = (r.rows || []).length; sha = r.sha256;
      } else {
        const r = await api('/api/v7/company/' + enc(S.cid) + '/finance/inspect', { method: 'POST', body: f });
        if (!r.valid) throw new Error(r.reason || 'Leitura não homologada para este arquivo.');
        meta = r.metadata || {}; count = r.rows_count || 0;
      }
      renderPreview(kind, file, meta, count, sha);
    } catch (e) { failBody(kind, e, () => renderSummary(kind)); }
  }
  function renderPreview(kind, file, meta, count, sha) {
    const net = kind === 'bank' ? meta.netMovement : meta.liquido_movimento;
    const period = meta.start && meta.end ? `${dateFull(meta.start)} a ${dateFull(meta.end)}` : '—';
    const who = [meta.company_detected, meta.bank, meta.account || meta.account_printed].filter(Boolean).join(' · ');
    const warns = (meta.warnings || []).filter(w => !/^Identificador GMX|^Gerente MAX: movimenta/.test(w));
    const okText = kind === 'bank' ? 'Conferi titular, conta e período no extrato original.' : 'Conferi banco, agência e conta no relatório e autorizo o vínculo com a conta selecionada.';
    const body = part(kind, 'body');
    body.innerHTML = `<div class="preview"><h3>Prévia de "${esc(file.name)}" (ainda não salva)</h3>
      <dl class="facts"><div><dt>Período</dt><dd>${esc(period)}</dd></div><div><dt>Movimentos</dt><dd>${esc(count)}</dd></div><div><dt>Líquido</dt><dd class="num">${esc(money(net))}</dd></div></dl>
      ${who ? `<p class="small muted">${esc(who)}</p>` : ''}${warns.length ? `<ul class="alerts">${warns.map(w => `<li>${esc(w)}</li>`).join('')}</ul>` : ''}
      <label class="check"><input type="checkbox" data-role="ok"> <span>${esc(okText)}</span></label>
      <div class="row-actions"><button type="button" class="btn primary" data-act="save" disabled>Salvar ${kind === 'bank' ? 'extrato' : 'financeiro'}</button><button type="button" class="btn ghost" data-act="cancel">Descartar prévia</button></div></div>`;
    const ok = body.querySelector('[data-role=ok]'), save = body.querySelector('[data-act=save]');
    ok.onchange = () => { save.disabled = !ok.checked; };
    body.querySelector('[data-act=cancel]').onclick = () => { S.busy[kind] = false; renderSummary(kind); };
    save.onclick = async () => {
      if (save.disabled) return; save.disabled = true; ok.disabled = true;
      busyBody(kind, 'Salvando e conferindo totais…');
      try {
        const f = new FormData(); f.append('file', file); let r, newId;
        if (kind === 'bank') { f.append('kind', 'bank'); f.append('bank_id', S.bankId); f.append('confirmed_hash', sha); r = await api(C() + '/upload', { method: 'POST', body: f }); newId = r.upload_id; }
        else { f.append('confirm_company', 'true'); f.append('bank_id', S.bankId); f.append('confirm_bank_link', 'true'); r = await api('/api/v4/company/' + enc(S.cid) + '/sources/finance', { method: 'POST', body: f }); newId = r.source_id; }
        S.busy[kind] = false; await refreshSources({ [kind]: newId });
        toast(r.duplicate ? 'Este arquivo já estava salvo. Ele foi selecionado.' : (kind === 'bank' ? 'Extrato salvo.' : 'Financeiro salvo.'));
        autoRun();
      } catch (e) { failBody(kind, e, () => renderSummary(kind)); toast(e.message, true); }
    };
  }

  /* ---------------- arquivos: notas da Domínio ---------------- */
  function renderFiscal() {
    if (S.busy.fiscal) return;
    const body = part('fiscal', 'body'), list = (S.cfg && S.cfg.fiscal) || [];
    const ultimo = t => list.find(x => x.tipo === t);
    const row = (t, label, papel) => { const x = ultimo(t); return `<div class="fiscal-row"><span class="tag ${x ? 'ok' : 'warn'}">${label}</span> ${x
      ? `${esc(dateFull(x.start))} a ${esc(dateFull(x.end))} · ${esc(x.count)} notas · ${esc(x.parties)} ${papel}`
      : `<span class="muted">não importado: ${papel} não serão reconhecidos</span>`}</div>`; };
    body.innerHTML = S.cid && S.detail && S.detail.plan ? row('saidas', 'Saídas', 'clientes') + row('entradas', 'Entradas', 'fornecedores') : '<p class="muted small">Configure a empresa primeiro.</p>';
  }
  async function previewFiscal(kind, file) {
    if (S.busy.fiscal) return; S.busy.fiscal = true;
    busyBody('fiscal', `Lendo "${file.name}" e conferindo os totais impressos…`);
    try {
      const f = new FormData(); f.append('file', file);
      const r = await api(M() + '/fiscal/inspect', { method: 'POST', body: f });
      const m = r.metadata || {}, label = r.tipo === 'saidas' ? 'Saídas (clientes)' : 'Entradas (fornecedores)';
      const body = part('fiscal', 'body');
      body.innerHTML = `<div class="preview"><h3>${label}: prévia (ainda não salva)</h3>
        <dl class="facts"><div><dt>Período</dt><dd>${esc(dateFull(m.start))} a ${esc(dateFull(m.end))}</dd></div><div><dt>Notas</dt><dd>${esc(m.count)}</dd></div><div><dt>Total geral</dt><dd class="num">${esc(money(m.total_geral))}</dd></div></dl>
        <p class="small muted">${esc(m.parties)} ${r.tipo === 'saidas' ? 'clientes' : 'fornecedores'} · soma das notas confere com o total impresso e com ${esc(m.blocos_conferidos)} subtotais.</p>
        <label class="check"><input type="checkbox" data-role="ok"> <span>Conferi empresa, período e total no relatório da Domínio.</span></label>
        <div class="row-actions"><button type="button" class="btn primary" data-act="save" disabled>Salvar notas</button><button type="button" class="btn ghost" data-act="cancel">Descartar prévia</button></div></div>`;
      const ok = body.querySelector('[data-role=ok]'), save = body.querySelector('[data-act=save]');
      ok.onchange = () => { save.disabled = !ok.checked; };
      body.querySelector('[data-act=cancel]').onclick = () => { S.busy.fiscal = false; renderFiscal(); };
      save.onclick = async () => {
        if (save.disabled) return; save.disabled = true; busyBody('fiscal', 'Salvando notas…');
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
      if (S.cfg && S.cfg.params && S.cfg.params.transit_account) {
        try { m = await api(M() + '/lancamentos?' + q); } catch (e) { merr = e.message; }
      }
      if (seq !== runSeq) return;
      S.review = r; S.motor = m; S.motorErr = merr; S.picked.clear(); S.lpicked.clear(); S.q = q;
      for (const it of (m ? m.items : [])) for (const ln of it.lines || []) { if (ln.debit_name) S.accNames[ln.debit] = ln.debit_name; if (ln.credit_name) S.accNames[ln.credit] = ln.credit_name; }
      $('empty').hidden = true;
      if (!keepTab && !m) S.tab = 'pend';
      renderClosing(); renderTabs(); renderPanel();
    } catch (e) { if (seq !== runSeq) return; hideResults(); $('empty').hidden = false; $('empty').textContent = e.message; }
  }
  function hideResults() { $('closing').hidden = true; $('work').hidden = true; }

  function derived() {
    const r = S.review;
    const groupedBank = new Set([...(r.groups || []).map(g => g.bank_row), ...(r.residual || []).flatMap(x => x.bank_rows)]);
    const groupedFin = new Set([...(r.groups || []).flatMap(g => g.finance_rows || []), ...(r.residual || []).flatMap(x => x.finance_rows)]);
    const ambBank = (r.ambiguous || []).reduce((n, a) => n + (a.bank_rows || []).length, 0);
    const onlyBank = (r.only_bank || []).filter(x => !groupedBank.has(x.row));
    const onlyFin = (r.only_finance || []).filter(x => !groupedFin.has(x.row));
    const strong = r.strong || [], review = r.review || [];
    const confirmed = [...strong, ...review].filter(x => x.decision && x.decision.status === 'CONFIRMADO').length;
    return { groupedBank, groupedFin, ambBank, onlyBank, onlyFin, strong, review, confirmed,
             finById: new Map((r.only_finance || []).map(x => [x.row, x])), bankById: new Map((r.only_bank || []).map(x => [x.row, x])),
             suggestions: (r.groups || []).length + (r.residual || []).length };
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
      if (dc === 0) note.textContent = 'Banco e financeiro fecham no período.';
      else if (resid + pend === dc) note.textContent = `Explicada: ${money(resid / 100)} em lançamentos com centavos diferentes (Sugestões)` + (pend ? ` e ${money(pend / 100)} em pendências do confronto.` : '.');
      else note.textContent = 'A diferença não é explicada só pelas sugestões e pendências: confira saldo inicial e movimentos fora do período.';
    }
    // barra: com contrapartida definida (motor) quando houver; senão, cobertura do confronto
    const total = r.count_bank || 0;
    let seg, info;
    if (S.motor) {
      const L = S.motor.items, cnt = l => L.filter(x => x.layer === l).length;
      const appr = L.filter(x => x.decision.status === 'APROVADO').length;
      seg = [['c-strong', 'Cliente / fornecedor', cnt('CLIENTE') + cnt('FORNECEDOR')], ['c-review', 'Transferência / grupo', cnt('TRANSFERENCIA') + cnt('GRUPO')],
             ['c-group', 'Regra por histórico', cnt('REGRA')], ['c-due', 'Sem contrapartida', L.filter(x => x.status === 'PENDENTE').length]];
      const com = L.length - seg[3][2];
      info = `${com} de ${L.length} movimentos com contrapartida sugerida (${pct(com, L.length)}) · ${appr} aprovados para exportar`;
    } else {
      seg = [['c-strong', 'Batidos (mesma data e valor)', d.strong.length], ['c-review', 'Batidos que exigem revisão', d.review.length],
             ['c-group', 'Sugeridos (somas e centavos)', d.groupedBank.size], ['c-amb', 'Valores repetidos no dia', d.ambBank], ['c-due', 'Sem correspondência', d.onlyBank.length]];
      const covered = total - d.onlyBank.length;
      info = `${covered} de ${total} movimentos do banco com par no financeiro (${pct(covered, total)})` + (S.motorErr ? ` · contrapartidas: ${S.motorErr}` : ' · configure as contrapartidas (passo 4) para ver os lançamentos');
    }
    const tot = seg.reduce((n, s) => n + s[2], 0) || 1;
    $('meter').innerHTML = seg.filter(s => s[2]).map(s => `<span class="${s[0]}" style="width:${(s[2] / tot * 100).toFixed(3)}%" title="${esc(s[1])}: ${s[2]}"></span>`).join('');
    $('meter').setAttribute('aria-label', info);
    $('meterLegend').innerHTML = seg.map(s => `<li><i class="${s[0]}"></i>${esc(s[1])} <b>${s[2]}</b></li>`).join('') + `<li class="muted">${esc(info)}</li>`;
    $('closing').hidden = false;
  }
  const pct = (a, b) => b ? (a / b * 100).toLocaleString('pt-BR', { maximumFractionDigits: 1 }) + '%' : '—';
  function monthName(iso) {
    const m = /^(\d{4})-(\d{2})/.exec(iso || ''); if (!m) return 'do período';
    return `de ${['janeiro', 'fevereiro', 'março', 'abril', 'maio', 'junho', 'julho', 'agosto', 'setembro', 'outubro', 'novembro', 'dezembro'][+m[2] - 1]} de ${m[1]}`;
  }

  /* ---------------- abas ---------------- */
  const TABS = [
    ['lanc', 'Lançamentos', d => S.motor ? S.motor.items.filter(x => x.status === 'PENDENTE').length : 0, true],
    ['pend', 'Pendências do confronto', d => d.onlyBank.length + d.onlyFin.length, true],
    ['group', 'Sugestões', d => d.suggestions],
    ['review', 'Revisar', d => d.review.length + (S.review.ambiguous || []).length],
    ['strong', 'Batidos', d => d.strong.length],
  ];
  function renderTabs() {
    const d = derived();
    $('tabs').innerHTML = TABS.map(([k, label, count, due]) => { const n = count(d); return `<button type="button" role="tab" class="tab${due && n ? ' due' : ''}" data-tab="${k}" aria-selected="${S.tab === k}">${esc(label)} <span class="count">${n}</span></button>`; }).join('');
    $('tabs').querySelectorAll('.tab').forEach(b => b.onclick = () => { S.tab = b.dataset.tab; renderTabs(); renderPanel(); });
    $('work').hidden = false;
  }
  const matches = (...vals) => { const q = S.search.trim().toLowerCase(); if (!q) return true; const qn = q.replace(/\./g, '').replace(',', '.');
    return vals.some(v => String(v ?? '').toLowerCase().includes(q) || String(toNum(v) ?? '').includes(qn) || money(v).toLowerCase().includes(q)); };
  function renderPanel() {
    const p = $('panel'), d = derived();
    p.innerHTML = S.tab === 'lanc' ? panelLanc() : S.tab === 'pend' ? panelPending(d) : S.tab === 'group' ? panelGroups(d) : S.tab === 'review' ? panelReview(d) : panelStrong(d);
    wirePanel();
  }

  /* ---------- aba Lançamentos (motor contábil) ---------- */
  const LAYER = { CLIENTE: ['Cliente', 'ok'], FORNECEDOR: ['Fornecedor', 'ok'], TRANSFERENCIA: ['Transferência', 'info'], GRUPO: ['Grupo', 'info'], REGRA: ['Regra', 'group'], PENDENTE: ['Sem contrapartida', 'due'] };
  const accLabel = c => c ? `<b class="num">${esc(c)}</b> <small>${esc(S.accNames[c] || '')}</small>` : '<span class="muted">—</span>';
  function panelLanc() {
    if (!S.motor) return `<section class="block"><p class="empty-state">${S.motorErr ? esc(S.motorErr) : 'Salve as contrapartidas padrão (passo 4 da configuração) para o motor sugerir o lançamento de cada movimento.'}</p></section>`;
    const L = S.motor.items;
    const F = { todos: ['Todos', () => true], pend: ['Sem contrapartida', x => x.status === 'PENDENTE'], alta: ['Confiança alta', x => x.confidence === 'ALTA' && x.decision.status !== 'APROVADO'],
                sug: ['Sugeridos a aprovar', x => x.status === 'SUGERIDO' && x.decision.status !== 'APROVADO'], apr: ['Aprovados', x => x.decision.status === 'APROVADO'] };
    const vis = L.filter(F[S.lfilter][1]).filter(x => matches(x.description, x.party, x.history, x.amount, x.contra));
    const appr = L.filter(x => x.decision.status === 'APROVADO').length;
    const sel = vis.filter(x => x.decision.status !== 'APROVADO' && x.contra);
    const pend = L.filter(x => x.status === 'PENDENTE');
    const groups = groupPending(pend);
    return `<section class="block"><div class="batch">
        <div class="chips">${Object.entries(F).map(([k, [lab, fn]]) => `<button type="button" class="chip${S.lfilter === k ? ' on' : ''}" data-lf="${k}">${esc(lab)} <span class="num">${L.filter(fn).length}</span></button>`).join('')}</div>
        <div class="row-actions">
          <button type="button" class="btn primary" id="approvePicked" ${S.lpicked.size ? '' : 'disabled'}>Aprovar selecionados (${S.lpicked.size})</button>
          <a class="btn ghost ${appr ? '' : 'disabled'}" id="expDominio" href="${appr ? M() + '/export?' + S.q : '#'}" ${appr ? 'download' : 'aria-disabled="true"'}>Arquivo Domínio (${appr})</a>
          <a class="btn ghost ${appr ? '' : 'disabled'}" href="${appr ? M() + '/export?' + S.q + '&formato=csv' : '#'}" ${appr ? 'download' : 'aria-disabled="true"'}>Planilha</a>
        </div></div>
      ${S.lfilter === 'pend' && groups.length ? `<div class="rules-hint"><h3>Criar regra para os que se repetem</h3><p class="small muted">Agrupados pelo histórico. Uma regra resolve o grupo inteiro agora e nos próximos meses.</p>
        ${groups.slice(0, 8).map((g, i) => `<details class="rg"><summary><b>${esc(g.key)}</b> · ${g.items.length} movimento(s) · ${money(g.total / 100)} · ${g.sign === '+' ? 'entradas' : 'saídas'} <small class="muted">ex.: ${esc(g.items[0].party)}</small></summary>${ruleForm('fRuleG' + i, g.key, g.sign)}</details>`).join('')}</div>` : ''}
      ${vis.length ? `<table class="lanc"><thead><tr><th><input type="checkbox" id="lpAll" aria-label="Selecionar todos visíveis" ${sel.length && sel.every(x => S.lpicked.has(x.bank_row)) ? 'checked' : ''}></th><th>Data</th><th>Movimento</th><th>Débito</th><th>Crédito</th><th class="v">Valor</th><th>Por quê</th><th></th></tr></thead><tbody>${vis.map(lancRow).join('')}</tbody></table>`
        : '<p class="empty-state">Nada neste filtro.</p>'}
      <p class="small muted pad">Arquivo no "Leiaute Domínio Sistemas com Separador" (registros 0000/6000/6100). Antes do primeiro uso, importe na Domínio um arquivo com poucos lançamentos para homologar.</p>
    </section>`;
  }
  function lancRow(x) {
    const done = x.decision.status === 'APROVADO', rej = x.decision.status === 'REJEITADO';
    const ln = (x.lines || [])[0] || {}, out = toNum(x.amount) < 0;
    const [lab, cls] = done && x.layer === 'PENDENTE' ? ['Escolhida por você', 'ok'] : (LAYER[x.layer] || [x.layer, 'info']);
    const contraCell = id => done || x.contra ? accLabel(id) : `<span class="acct-inline"><input id="ct${x.bank_row}" list="planList" inputmode="numeric" placeholder="Conta" aria-label="Contrapartida"><small data-acct-for="ct${x.bank_row}"></small></span>`;
    const deb = out ? contraCell(ln.debit) : accLabel(ln.debit || S.motor.bank_code);
    const cred = out ? accLabel(ln.credit || S.motor.bank_code) : contraCell(ln.credit);
    return `<tr class="${done ? 'is-done' : ''}">
      <td class="sel">${!done && x.contra ? `<input type="checkbox" data-lpick="${x.bank_row}" ${S.lpicked.has(x.bank_row) ? 'checked' : ''} aria-label="Selecionar">` : ''}</td>
      <td class="d">${date(x.date)}</td>
      <td class="desc">${esc(x.description)}<small>${esc(x.party)}${x.finance_rows.length ? ` · ${x.finance_rows.length} lanç. no financeiro` : ' · sem par no financeiro'}</small></td>
      <td class="acc">${deb}</td><td class="acc">${cred}</td>
      <td class="v ${sign(x.amount)}">${money(x.amount)}</td>
      <td class="why"><span class="tag ${cls}">${esc(lab)}${x.confidence && x.confidence !== 'REGRA' ? ' · ' + esc(x.confidence.toLowerCase()) : ''}</span><small>${esc(done && x.layer === 'PENDENTE' ? (x.decision.rationale || '') : x.reason)}</small></td>
      <td class="act">${done ? '<span class="tag ok">Aprovado</span>' : rej ? '<span class="tag due">Rejeitado</span>' : x.contra ? '' : `<button type="button" class="btn ghost small" data-one="${x.bank_row}">Aprovar</button>`}</td></tr>`;
  }
  const normTxt = t => String(t || '').toUpperCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/[^A-Z0-9 ]/g, ' ').replace(/\s+/g, ' ').trim();
  const LIGA = new Set(['DE', 'DA', 'DO', 'DOS', 'DAS', 'E', 'A', 'REF', 'N', 'NO', 'NA', 'P', 'PARA']);
  function ruleKey(x) {
    // trecho contíguo do histórico do financeiro (casa com a regra no servidor); sem financeiro, o nome
    const words = normTxt(x.fin_description).split(' ').filter(w => w && !/^\d+$/.test(w));
    if (words.length) {
      const k = [words[0]];
      for (let i = 1; i < words.length && k.length < 4; i++) { k.push(words[i]); if (!LIGA.has(words[i]) && k.length >= 2) break; }
      return k.join(' ');
    }
    return normTxt(x.party).split(' ').slice(0, 3).join(' ');
  }
  function groupPending(items) {
    const by = new Map();
    for (const x of items) {
      const key = ruleKey(x); if (key.length < 3) continue;
      const sg = toNum(x.amount) > 0 ? '+' : '-', k = key + '|' + sg;
      if (!by.has(k)) by.set(k, { key, sign: sg, items: [], total: 0 });
      const g = by.get(k); g.items.push(x); g.total += Math.abs(cents(x.amount));
    }
    return [...by.values()].filter(g => g.items.length > 1).sort((a, b) => b.items.length - a.items.length);
  }

  /* ---------- abas do confronto (pares banco × financeiro) ---------- */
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
    return `<div class="split">
      <section class="block"><div class="block-head"><h3>No banco, sem lançamento no financeiro (${d.onlyBank.length})</h3><span class="num">${sum(d.onlyBank)}</span></div>
        <p class="block-intro">O extrato mostra e o financeiro não registrou. Tarifas costumam cair aqui.</p>${sideTable(d.onlyBank, x => x.description, x => x.document ? 'Doc. ' + x.document : '')}</section>
      <section class="block"><div class="block-head"><h3>No financeiro, sem movimento no banco (${d.onlyFin.length})</h3><span class="num">${sum(d.onlyFin)}</span></div>
        <p class="block-intro">Lançamentos do financeiro que não aparecem neste extrato: outra conta, outra data ou pagamento não realizado.</p>${sideTable(d.onlyFin, x => x.description, x => [x.document && 'Doc. ' + x.document, x.origin].filter(Boolean).join(' · '))}</section></div>`;
  }
  const finCell = (d, rows) => rows.map(fr => { const f = d.finById.get(fr); return f ? `${esc(f.description)} <span class="num muted">${money(f.amount)}</span>` : esc('linha ' + fr); }).join('<br>');
  const bankCell = (d, rows) => rows.map(br => { const b = d.bankById.get(br); return b ? `${esc(b.description)} <span class="num muted">${money(b.amount)}</span>` : esc('linha ' + br); }).join('<br>');
  function panelGroups(d) {
    const res = S.review.residual || [];
    const cent = res.filter(x => x.tipo === 'DIFERENCA_CENTAVOS');
    const somas = [...(S.review.groups || []).map(g => ({ date: g.date, bank_rows: [g.bank_row], finance_rows: g.finance_rows || [], bank_total: g.amount, finance_total: g.amount, diferenca: '0' })), ...res.filter(x => x.tipo === 'SOMA_NO_DIA')].sort((a, b) => String(a.date).localeCompare(String(b.date)));
    const vis = list => list.filter(x => matches(x.bank_total, ...x.bank_rows.map(r => (d.bankById.get(r) || {}).description), ...x.finance_rows.map(r => (d.finById.get(r) || {}).description)));
    const diffTag = v => cents(v) === 0 ? '<span class="tag ok">Exato</span>' : `<span class="tag warn">${money(v)}</span>`;
    const table = list => `<table><thead><tr><th>Data</th><th>No banco</th><th>No financeiro</th><th class="v">Banco</th><th>Diferença</th></tr></thead><tbody>${list.map(x => `<tr><td class="d">${date(x.date)}</td><td class="desc">${bankCell(d, x.bank_rows)}</td><td class="desc">${finCell(d, x.finance_rows)}</td><td class="v ${sign(x.bank_total)}">${money(x.bank_total)}</td><td>${diffTag(x.diferenca)}</td></tr>`).join('')}</tbody></table>`;
    const vc = vis(cent), vs = vis(somas);
    if (!vc.length && !vs.length) return `<p class="empty-state">${cent.length + somas.length ? 'Nada encontrado na busca.' : 'Nenhuma sugestão adicional.'}</p>`;
    return `${vs.length ? `<section class="block"><div class="block-head"><h3>Soma de vários lançamentos no mesmo dia (${vs.length})</h3></div><p class="block-intro">Um ou mais movimentos do banco batem com a soma de lançamentos do financeiro no mesmo dia (ex.: um TED que paga cinco notas).</p>${table(vs)}</section>` : ''}
      ${vc.length ? `<section class="block gap"><div class="block-head"><h3>Mesmo lançamento com diferença de centavos (${vc.length})</h3><span class="num">${money(vc.reduce((n, x) => n + cents(x.diferenca), 0) / 100)}</span></div><p class="block-intro">Mesmo dia e sentido, valores diferentes em até R$ 0,10 (tarifas Pix, guias). A diferença não é ajustada.</p>${table(vc)}</section>` : ''}`;
  }
  function statusTag(x) {
    const s = x.decision && x.decision.status;
    if (s === 'CONFIRMADO') return '<span class="tag ok">Confirmado</span>';
    if (s === 'REJEITADO') return '<span class="tag due">Rejeitado</span>';
    return x.status === 'REGRA_FORTE' ? '<span class="tag info">A confirmar</span>' : '<span class="tag warn">Revisar</span>';
  }
  function pairRow(x, withPick) {
    const pend = !x.decision || x.decision.status === 'PENDENTE' || x.decision.status === 'REABERTO', key = x.bank_row + ':' + x.finance_row;
    return `<tr>${withPick ? `<td class="sel">${pend ? `<input type="checkbox" data-pick="${key}" ${S.picked.has(key) ? 'checked' : ''} aria-label="Selecionar">` : ''}</td>` : ''}
      <td class="d">${date(x.date)}</td><td class="desc">${esc(x.bank_description)}</td>
      <td class="desc">${esc(x.financial_description)}<small>${esc([x.financial_party, x.financial_document && 'Doc. ' + x.financial_document].filter(Boolean).join(' · '))}</small></td>
      <td class="v ${sign(x.amount)}">${money(x.amount)}</td><td>${statusTag(x)}</td>
      ${withPick ? '' : `<td>${pend ? `<button type="button" class="btn ghost small" data-pair="${key}">Confirmar</button>` : ''}</td>`}</tr>`;
  }
  function panelStrong(d) {
    const rows = d.strong.filter(x => matches(x.bank_description, x.financial_description, x.financial_party, x.amount));
    const pend = rows.filter(x => !x.decision || ['PENDENTE', 'REABERTO'].includes(x.decision.status));
    return `<section class="block"><div class="batch">
        <label class="check"><input type="checkbox" id="pickAll" ${pend.length && pend.every(x => S.picked.has(x.bank_row + ':' + x.finance_row)) ? 'checked' : ''}> <span>Selecionar os ${pend.length} pares pendentes${S.search ? ' da busca' : ''}</span></label>
        <button type="button" class="btn primary" id="confirmPicked" ${S.picked.size ? '' : 'disabled'}>Confirmar pares (${S.picked.size})</button></div>
      <p class="block-intro">Conferência opcional dos pares extrato × financeiro. A aprovação contábil é feita na aba Lançamentos.</p>
      ${rows.length ? `<table><thead><tr><th></th><th>Data</th><th>No banco</th><th>No financeiro</th><th class="v">Valor</th><th>Situação</th></tr></thead><tbody>${rows.map(x => pairRow(x, true)).join('')}</tbody></table>` : '<p class="empty-state">Nada encontrado.</p>'}</section>`;
  }
  function panelReview(d) {
    const rows = d.review.filter(x => matches(x.bank_description, x.financial_description, x.financial_party, x.amount));
    const amb = (S.review.ambiguous || []).filter(a => matches(a.amount));
    return `<section class="block"><p class="block-intro">Mesma data e valor, mas o financeiro indica transferência entre contas ou outro ponto de atenção.</p>
      ${rows.length ? `<table><thead><tr><th>Data</th><th>No banco</th><th>No financeiro</th><th class="v">Valor</th><th>Situação</th><th></th></tr></thead><tbody>${rows.map(x => pairRow(x, false)).join('')}</tbody></table>` : '<p class="empty-state">Nada para revisar.</p>'}</section>
      ${amb.length ? `<section class="block gap"><div class="block-head"><h3>Valores repetidos no mesmo dia (${amb.length})</h3></div><p class="block-intro">O mesmo valor aparece mais de uma vez no dia nos dois arquivos; o sistema não escolhe o par sozinho.</p>
      <table><thead><tr><th>Data</th><th>Ocorrências</th><th class="v">Valor</th></tr></thead><tbody>${amb.map(a => `<tr><td class="d">${date(a.date)}</td><td>${(a.bank_rows || []).length} no banco · ${(a.finance_rows || []).length} no financeiro</td><td class="v ${sign(a.amount)}">${money(a.amount)}</td></tr>`).join('')}</tbody></table></section>` : ''}`;
  }

  function wirePanel() {
    const p = $('panel');
    // lançamentos
    p.querySelectorAll('[data-lf]').forEach(b => b.onclick = () => { S.lfilter = b.dataset.lf; S.lpicked.clear(); renderPanel(); });
    p.querySelectorAll('[data-lpick]').forEach(cb => cb.onchange = () => { const k = +cb.dataset.lpick; cb.checked ? S.lpicked.add(k) : S.lpicked.delete(k); syncBtn('approvePicked', S.lpicked.size, 'Aprovar selecionados'); });
    const la = $('lpAll'); if (la) la.onchange = () => { p.querySelectorAll('[data-lpick]').forEach(cb => { cb.checked = la.checked; const k = +cb.dataset.lpick; la.checked ? S.lpicked.add(k) : S.lpicked.delete(k); }); syncBtn('approvePicked', S.lpicked.size, 'Aprovar selecionados'); };
    const ap = $('approvePicked'); if (ap) ap.onclick = () => askApprove([...S.lpicked].map(r => ({ bank_row: r })));
    p.querySelectorAll('[data-one]').forEach(b => b.onclick = () => {
      const row = +b.dataset.one, v = ($('ct' + row) || {}).value || '';
      if (!v.trim()) { toast('Informe a conta de contrapartida deste movimento.', true); return; }
      askApprove([{ bank_row: row, contra: v.trim() }], true);
    });
    p.querySelectorAll('form[id^=fRuleG]').forEach(f => f.onsubmit = async e => { e.preventDefault(); try { await saveRule(f, f.id + 'Acc'); } catch (x) { toast(x.message, true); } });
    wireAccts(p);
    // confronto
    p.querySelectorAll('[data-pick]').forEach(cb => cb.onchange = () => { cb.checked ? S.picked.add(cb.dataset.pick) : S.picked.delete(cb.dataset.pick); syncBtn('confirmPicked', S.picked.size, 'Confirmar pares'); });
    const all = $('pickAll'); if (all) all.onchange = () => { p.querySelectorAll('[data-pick]').forEach(cb => { cb.checked = all.checked; all.checked ? S.picked.add(cb.dataset.pick) : S.picked.delete(cb.dataset.pick); }); syncBtn('confirmPicked', S.picked.size, 'Confirmar pares'); };
    const cp = $('confirmPicked'); if (cp) cp.onclick = () => askPairs([...S.picked]);
    p.querySelectorAll('[data-pair]').forEach(b => b.onclick = () => askPairs([b.dataset.pair], true));
  }
  function syncBtn(id, n, label) { const b = $(id); if (b) { b.disabled = !n; b.textContent = `${label} (${n})`; } }

  function dialog(title, text, reason, foot, onOk) {
    const dlg = $('confirmDialog');
    $('confirmTitle').textContent = title; $('confirmText').textContent = text; $('confirmReason').value = reason; $('confirmFoot').textContent = foot;
    dlg.returnValue = ''; dlg.showModal();
    dlg.onclose = async () => {
      if (dlg.returnValue !== 'ok') return;
      const r = $('confirmReason').value.trim();
      if (r.length < 12) { toast('Escreva uma justificativa de pelo menos 12 caracteres.', true); return; }
      await onOk(r);
    };
  }
  function askApprove(items, single) {
    dialog(items.length === 1 ? 'Aprovar lançamento' : `Aprovar ${items.length} lançamentos`,
      single ? 'Você escolheu a contrapartida deste movimento.' : 'Contrapartidas sugeridas pelo motor. Aprove somente o que você conferiu.',
      single ? '' : 'Conferi pessoa, conta de contrapartida e valor.', 'Aprovar inclui o lançamento no arquivo de exportação. Nada é lançado na Domínio até você importar o arquivo.',
      async rationale => {
        try {
          for (let i = 0; i < items.length; i += 500) await api(M() + '/decision', { method: 'POST', json: { bank_upload_id: S.review.bank_upload_id, finance_source_id: S.review.finance_source_id, action: 'APROVAR', items: items.slice(i, i + 500), rationale } });
          toast(`${items.length} lançamento(s) aprovado(s).`); S.lpicked.clear(); await autoRun(true);
        } catch (e) { toast(e.message, true); }
      });
  }
  function askPairs(keys, single) {
    dialog(keys.length === 1 ? 'Confirmar par' : `Confirmar ${keys.length} pares`,
      single ? 'Este par exige revisão (ex.: transferência entre contas). Explique o que você conferiu.' : 'Mesma conta, data e valor, com par único.',
      single ? '' : 'Conferi conta, data e valor no extrato e no financeiro.', 'Confirmar registra a sua revisão do par. Não baixa título nem gera lançamento.',
      async rationale => {
        const r = S.review, pairs = keys.map(k => { const [b, f] = k.split(':').map(Number); return { bank_row: b, finance_row: f }; });
        try {
          for (let i = 0; i < pairs.length; i += 200) await api(`/api/v10/company/${enc(S.cid)}/review/decision`, { method: 'POST', json: { bank_upload_id: r.bank_upload_id, finance_source_id: r.finance_source_id, source_fingerprint: r.source_fingerprint, action: 'CONFIRMAR', confirmed: true, pairs: pairs.slice(i, i + 200), rationale } });
          toast(`${pairs.length} par(es) confirmado(s).`); S.picked.clear(); await autoRun(true);
        } catch (e) { toast(e.message, true); }
      });
  }

  /* ---------------- eventos ---------------- */
  $('company').addEventListener('change', e => (e.target.value === '__new' ? Promise.resolve(startNewCompany()) : loadCompany(e.target.value)).catch(err => toast(err.message, true)));
  $('bankAccount').addEventListener('change', e => loadBank(e.target.value).catch(err => toast(err.message, true)));
  $('setupToggle').addEventListener('click', () => { S.setupOpen = !S.setupOpen; renderSetup(); });
  let st; $('search').addEventListener('input', e => { clearTimeout(st); st = setTimeout(() => { S.search = e.target.value; if (S.review) renderPanel(); }, 120); });
  wireSlot('bank'); wireSlot('finance'); wireSlot('fiscal');
  boot().catch(e => notice(esc(e.message) + ' — confira se o Hub está aberto (iniciar_windows.bat).'));
})();
