/* DMF Hub — tela Conciliar (v1.0.8).
   Uma página: empresa → conta → extrato + financeiro → fechamento e pendências.
   Usa SOMENTE os endpoints existentes (prévia, salvamento, revisão v10).
   Nada aqui aprova sozinho, baixa título ou gera lançamento: confirmar exige ação
   humana com justificativa, gravada no histórico de auditoria do backend. */
(function () {
  'use strict';
  const $ = id => document.getElementById(id);
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const S = { csrf: '', companies: [], cid: '', detail: null, bankId: '', sources: { bank: [], finance: [] },
              sel: { bank: '', finance: '' }, review: null, tab: 'pend', search: '', picked: new Set(), busy: {} };

  /* ---------- dinheiro e datas (padrão brasileiro) ---------- */
  function toNum(v) {
    if (v === null || v === undefined || v === '') return null;
    let s = String(v).trim().replace(/\s/g, '');
    if (s.includes(',')) s = s.replace(/\./g, '').replace(',', '.');
    const n = Number(s);
    return Number.isFinite(n) ? n : null;
  }
  const BRL = new Intl.NumberFormat('pt-BR', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  const money = v => { const n = toNum(v); return n === null ? '—' : BRL.format(n); };
  const cents = v => Math.round((toNum(v) || 0) * 100);
  const date = s => { const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(s || ''); return m ? `${m[3]}/${m[2]}` : (s || ''); };
  const dateFull = s => { const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(s || ''); return m ? `${m[3]}/${m[2]}/${m[1]}` : (s || ''); };
  const sign = v => (toNum(v) || 0) < 0 ? 'neg' : 'pos';

  /* ---------- API com a mesma sessão/CSRF do workspace ---------- */
  async function api(path, opts = {}) {
    const headers = { ...(opts.headers || {}) };
    if (opts.method && opts.method !== 'GET') headers['x-dmf-csrf'] = S.csrf;
    const r = await fetch(path, { credentials: 'same-origin', cache: 'no-store', ...opts, headers });
    const body = await r.json().catch(() => ({ detail: 'Resposta inválida do servidor' }));
    if (r.status === 403 && /sess/i.test(String(body.detail))) { await boot(true); }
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

  /* ---------- inicialização ---------- */
  async function boot(silent) {
    const b = await fetch('/api/bootstrap', { credentials: 'same-origin', cache: 'no-store' }).then(r => r.json());
    S.csrf = b.csrf;
    if (silent) return;
    const c = await api('/api/v4/companies');
    S.companies = c.companies || [];
    const sel = $('company');
    if (!S.companies.length) {
      sel.innerHTML = '<option>Nenhuma empresa</option>';
      notice('Nenhuma empresa cadastrada. <a href="/workspace#company">Cadastre a empresa no workspace</a> e volte aqui.');
      return;
    }
    sel.innerHTML = S.companies.map(x => `<option value="${esc(x.id)}">${esc(x.name)} · ${esc(fmtCnpj(x.cnpj))}</option>`).join('');
    const want = new URLSearchParams(location.search).get('empresa') || recall('cid');
    sel.value = S.companies.some(x => x.id === want) ? want : S.companies[0].id;
    await loadCompany(sel.value);
  }
  const fmtCnpj = c => String(c || '').replace(/^(\d{2})(\d{3})(\d{3})(\d{4})(\d{2})$/, '$1.$2.$3/$4-$5');

  async function loadCompany(cid) {
    S.cid = cid; remember('cid', cid); S.review = null; hideResults();
    S.detail = await api('/api/v3/company/' + encodeURIComponent(cid));
    const banks = S.detail.banks || [];
    const bsel = $('bankAccount');
    if (!S.detail.plan) {
      bsel.innerHTML = '<option>—</option>';
      notice('Esta empresa ainda não tem Plano de Contas aprovado. <a href="/workspace#plan">Importe o plano no workspace</a> (é feito uma vez só) e volte aqui.');
      disableSlots(true); return;
    }
    if (!banks.length) {
      bsel.innerHTML = '<option>Nenhuma conta</option>';
      notice('Cadastre a conta bancária desta empresa. <a href="/workspace#reconcile">Abrir cadastro de contas</a>');
      disableSlots(true); return;
    }
    notice('');
    disableSlots(false);
    bsel.innerHTML = banks.map(b => `<option value="${esc(b.id)}">${esc(b.name)} · ${esc(b.account_number || 'sem número')}</option>`).join('');
    const want = recall('bank:' + cid);
    bsel.value = banks.some(b => b.id === want) ? want : banks[0].id;
    await loadBank(bsel.value);
  }

  async function loadBank(bankId) {
    S.bankId = bankId; remember('bank:' + S.cid, bankId);
    await refreshSources();
    autoRun();
  }

  async function refreshSources(prefer) {
    const r = await api('/api/v9/company/' + encodeURIComponent(S.cid) + '/imports');
    const all = r.sources || {};
    for (const kind of ['bank', 'finance']) {
      // somente arquivos desta conta; mais recentes primeiro
      S.sources[kind] = (all[kind] || []).filter(x => x.bank_id === S.bankId)
        .sort((a, b) => String(b.end || '').localeCompare(String(a.end || '')) || String(b.created_at).localeCompare(String(a.created_at)));
      const list = S.sources[kind];
      const keep = prefer && prefer[kind] ? prefer[kind] : S.sel[kind];
      S.sel[kind] = list.some(x => x.id === keep) ? keep : (list[0] ? list[0].id : '');
      renderSaved(kind);
    }
  }

  /* ---------- fontes (extrato / financeiro) ---------- */
  const slot = kind => $('slot-' + kind);
  const part = (kind, role) => slot(kind).querySelector(`[data-role="${role}"]`);
  function disableSlots(off) { for (const k of ['bank', 'finance']) slot(k).style.opacity = off ? .5 : 1, part(k, 'file').disabled = off; }

  function renderSaved(kind) {
    const list = S.sources[kind], sel = part(kind, 'saved');
    sel.innerHTML = list.length
      ? list.map(x => `<option value="${esc(x.id)}">${esc(periodLabel(x))} · ${esc(x.count)} mov. · ${esc(shortName(x.filename))}</option>`).join('')
      : '<option value="">Nenhum arquivo salvo nesta conta</option>';
    sel.value = S.sel[kind] || '';
    sel.disabled = !list.length;
    if (!S.busy[kind]) renderSummary(kind);
  }
  const shortName = f => { const s = String(f || '').replace(/^[0-9a-f]{8}-/, ''); return s.length > 34 ? s.slice(0, 31) + '…' : s; };
  function periodLabel(x) { return x.start && x.end ? `${dateFull(x.start)} a ${dateFull(x.end)}` : 'período não informado'; }

  function renderSummary(kind) {
    const body = part(kind, 'body');
    const cur = S.sources[kind].find(x => x.id === S.sel[kind]);
    if (!cur) { body.innerHTML = '<p class="muted small">Importe o arquivo do mês para começar.</p>'; return; }
    const warn = (cur.warnings || []).filter(w => !/^Identificador GMX|^Gerente MAX: movimenta/.test(w));
    body.innerHTML = `<dl class="facts">
        <div><dt>Período</dt><dd>${esc(periodLabel(cur))}</dd></div>
        <div><dt>Movimentos</dt><dd>${esc(cur.count)}</dd></div>
        <div><dt>Salvo em</dt><dd>${esc(dateFull(String(cur.created_at || '').slice(0, 10)))}</dd></div>
      </dl>
      ${warn.length ? `<details class="more"><summary>${warn.length} aviso(s) do leitor</summary><ul class="alerts">${warn.map(w => `<li>${esc(w)}</li>`).join('')}</ul></details>` : ''}`;
  }

  function wireSlot(kind) {
    const s = slot(kind), input = part(kind, 'file');
    part(kind, 'saved').addEventListener('change', e => { S.sel[kind] = e.target.value; renderSummary(kind); autoRun(); });
    input.addEventListener('change', () => { if (input.files[0]) preview(kind, input.files[0]); input.value = ''; });
    s.addEventListener('dragover', e => { e.preventDefault(); s.classList.add('dragover'); });
    s.addEventListener('dragleave', () => s.classList.remove('dragover'));
    s.addEventListener('drop', e => { e.preventDefault(); s.classList.remove('dragover'); const f = e.dataTransfer.files[0]; if (f) preview(kind, f); });
  }

  function busyBody(kind, text) {
    part(kind, 'body').innerHTML = `<div class="status-line"><span class="spinner" aria-hidden="true"></span>${esc(text)}</div>`;
  }

  async function preview(kind, file) {
    if (S.busy[kind]) return;
    S.busy[kind] = true;
    const label = kind === 'bank' ? 'extrato' : 'relatório financeiro';
    busyBody(kind, `Lendo ${label} "${file.name}"… pode levar alguns segundos.`);
    try {
      let meta, count, sha = '', invalid = '';
      const f = new FormData(); f.append('file', file);
      if (kind === 'bank') {
        f.append('kind', 'bank'); f.append('bank_id', S.bankId); f.append('action', 'preview');
        const r = await api('/api/v3/company/' + encodeURIComponent(S.cid) + '/upload', { method: 'POST', body: f });
        meta = r.metadata || {}; count = (r.rows || []).length; sha = r.sha256;
      } else {
        const r = await api('/api/v7/company/' + encodeURIComponent(S.cid) + '/finance/inspect', { method: 'POST', body: f });
        if (!r.valid) invalid = r.reason || 'Leitura não homologada para este arquivo.';
        meta = r.metadata || {}; count = r.rows_count || 0;
      }
      if (invalid) throw new Error(invalid);
      renderPreview(kind, file, meta, count, sha);
    } catch (e) {
      part(kind, 'body').innerHTML = `<p class="err">${esc(e.message)}</p><div class="row-actions"><button type="button" class="btn ghost small" data-act="back">Voltar ao arquivo salvo</button></div>`;
      part(kind, 'body').querySelector('[data-act=back]').onclick = () => { S.busy[kind] = false; renderSummary(kind); };
      S.busy[kind] = false;
    }
  }

  function renderPreview(kind, file, meta, count, sha) {
    const net = kind === 'bank' ? meta.netMovement : meta.liquido_movimento;
    const period = meta.start && meta.end ? `${dateFull(meta.start)} a ${dateFull(meta.end)}` : '—';
    const who = [meta.company_detected, meta.bank, meta.account || meta.account_printed].filter(Boolean).join(' · ');
    const warns = (meta.warnings || []).filter(w => !/^Identificador GMX|^Gerente MAX: movimenta/.test(w));
    const confirmText = kind === 'bank'
      ? 'Conferi titular, conta e período no extrato original.'
      : 'Conferi banco, agência e conta no relatório e autorizo o vínculo com a conta selecionada.';
    const body = part(kind, 'body');
    body.innerHTML = `<div class="preview">
        <h3>Prévia de "${esc(file.name)}" (ainda não salva)</h3>
        <dl class="facts">
          <div><dt>Período</dt><dd>${esc(period)}</dd></div>
          <div><dt>Movimentos</dt><dd>${esc(count)}</dd></div>
          <div><dt>Líquido</dt><dd class="num">${esc(money(net))}</dd></div>
        </dl>
        ${who ? `<p class="small muted">${esc(who)}</p>` : ''}
        ${warns.length ? `<ul class="alerts">${warns.map(w => `<li>${esc(w)}</li>`).join('')}</ul>` : ''}
        <label class="check"><input type="checkbox" data-role="ok"> <span>${esc(confirmText)}</span></label>
        <div class="row-actions">
          <button type="button" class="btn primary" data-act="save" disabled>Salvar ${kind === 'bank' ? 'extrato' : 'financeiro'}</button>
          <button type="button" class="btn ghost" data-act="cancel">Descartar prévia</button>
        </div>
      </div>`;
    const ok = body.querySelector('[data-role=ok]'), save = body.querySelector('[data-act=save]');
    ok.onchange = () => { save.disabled = !ok.checked; };
    body.querySelector('[data-act=cancel]').onclick = () => { S.busy[kind] = false; renderSummary(kind); };
    save.onclick = async () => {
      if (save.disabled) return;
      save.disabled = true; ok.disabled = true;           // evita envio duplo
      busyBody(kind, 'Salvando e conferindo totais…');
      try {
        const f = new FormData(); f.append('file', file);
        let r, newId;
        if (kind === 'bank') {
          f.append('kind', 'bank'); f.append('bank_id', S.bankId); f.append('confirmed_hash', sha);
          r = await api('/api/v3/company/' + encodeURIComponent(S.cid) + '/upload', { method: 'POST', body: f });
          newId = r.upload_id;
        } else {
          f.append('confirm_company', 'true'); f.append('bank_id', S.bankId); f.append('confirm_bank_link', 'true');
          r = await api('/api/v4/company/' + encodeURIComponent(S.cid) + '/sources/finance', { method: 'POST', body: f });
          newId = r.source_id;
        }
        S.busy[kind] = false;
        await refreshSources({ [kind]: newId });
        toast(r.duplicate ? 'Este arquivo já estava salvo. Ele foi selecionado.' : (kind === 'bank' ? 'Extrato salvo.' : 'Financeiro salvo.'));
        autoRun();
      } catch (e) {
        S.busy[kind] = false;
        part(kind, 'body').innerHTML = `<p class="err">${esc(e.message)}</p>`;
        toast(e.message, true);
      }
    };
  }

  /* ---------- conciliação ---------- */
  let runSeq = 0;
  async function autoRun() {
    if (!S.sel.bank || !S.sel.finance) {
      hideResults();
      $('empty').hidden = false;
      $('empty').textContent = !S.sel.bank && !S.sel.finance ? 'Importe o extrato e o relatório financeiro do mesmo mês para ver o fechamento.'
        : !S.sel.bank ? 'Falta o extrato bancário desta conta.' : 'Falta o relatório financeiro desta conta.';
      return;
    }
    const seq = ++runSeq;
    $('empty').hidden = false; $('empty').innerHTML = '<span class="status-line" style="justify-content:center"><span class="spinner"></span>Conciliando…</span>';
    try {
      const q = `bank_upload_id=${encodeURIComponent(S.sel.bank)}&finance_source_id=${encodeURIComponent(S.sel.finance)}`;
      const r = await api(`/api/v10/company/${encodeURIComponent(S.cid)}/review?${q}`);
      if (seq !== runSeq) return;
      S.review = r; S.picked.clear();
      $('exportCsv').href = `/api/v10/company/${encodeURIComponent(S.cid)}/review/export?${q}`;
      $('empty').hidden = true;
      renderClosing(); renderTabs(); renderPanel();
    } catch (e) {
      if (seq !== runSeq) return;
      hideResults(); $('empty').hidden = false; $('empty').textContent = e.message;
    }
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
             finById: new Map((r.only_finance || []).map(x => [x.row, x])),
             bankById: new Map((r.only_bank || []).map(x => [x.row, x])),
             suggestions: (r.groups || []).length + (r.residual || []).length };
  }

  function renderClosing() {
    const r = S.review, d = derived();
    const bsrc = (r.sources.banks || []).find(x => x.id === r.bank_upload_id) || {};
    const fsrc = (r.sources.financial || []).find(x => x.id === r.finance_source_id) || {};
    const bm = bsrc.metadata || {}, fm = fsrc.metadata || {};
    const nb = toNum(bm.netMovement), nf = toNum(fm.liquido_movimento);
    $('closingTitle').textContent = 'Fechamento ' + monthName(bm.start || fm.start);
    $('closingPeriod').textContent = `Extrato ${dateFull(bm.start)} a ${dateFull(bm.end)} · financeiro ${dateFull(fm.start)} a ${dateFull(fm.end)}`;
    $('netBank').textContent = money(nb); $('netFin').textContent = money(nf);
    const diffEl = $('netDiff'), note = $('netDiffNote');
    if (nb === null || nf === null) { diffEl.textContent = '—'; diffEl.className = 'num'; note.textContent = 'Um dos arquivos não informa o líquido do período.'; }
    else {
      const dc = Math.round(nb * 100) - Math.round(nf * 100);
      diffEl.textContent = money(dc / 100);
      diffEl.className = 'num ' + (dc === 0 ? 'zero' : Math.abs(dc) <= 100 ? 'near' : 'off');
      // ponte: a diferença deve ser explicada pelas diferenças de centavos sugeridas + pendências
      const resid = (r.residual || []).reduce((n, x) => n + cents(x.diferenca), 0);
      const pend = d.onlyBank.reduce((n, x) => n + cents(x.amount), 0) - d.onlyFin.reduce((n, x) => n + cents(x.amount), 0);
      const explained = resid + pend === dc;
      if (dc === 0) note.textContent = 'Banco e financeiro fecham no período.';
      else if (explained) note.textContent = `Explicada: ${money(resid / 100)} em lançamentos com centavos diferentes (aba Sugestões)` + (pend ? ` e ${money(pend / 100)} em pendências (aba A resolver).` : '.');
      else note.textContent = 'A diferença não é explicada só pelas sugestões e pendências: confira saldo inicial e movimentos fora do período.';
    }
    const total = r.count_bank || 0;
    const seg = [
      ['c-strong', 'Batidos (mesma data e valor)', d.strong.length],
      ['c-review', 'Batidos que exigem revisão', d.review.length],
      ['c-group', 'Sugeridos (somas e centavos)', d.groupedBank.size],
      ['c-amb', 'Valores repetidos no dia', d.ambBank],
      ['c-due', 'Sem correspondência', d.onlyBank.length],
    ];
    const covered = total - d.onlyBank.length;
    $('meter').innerHTML = seg.filter(s => s[2]).map(s => `<span class="${s[0]}" style="width:${(s[2] / Math.max(total, 1) * 100).toFixed(3)}%" title="${esc(s[1])}: ${s[2]}"></span>`).join('');
    $('meter').setAttribute('aria-label', `${covered} de ${total} movimentos do banco com correspondência sugerida`);
    $('meterLegend').innerHTML = seg.map(s => `<li><i class="${s[0]}"></i>${esc(s[1])} <b>${s[2]}</b></li>`).join('')
      + `<li class="muted">${covered} de ${total} movimentos do banco com sugestão (${pct(covered, total)}) · ${d.confirmed} confirmados por você</li>`;
    $('closing').hidden = false;
  }
  const pct = (a, b) => b ? (a / b * 100).toLocaleString('pt-BR', { maximumFractionDigits: 1 }) + '%' : '—';
  function monthName(iso) {
    const m = /^(\d{4})-(\d{2})/.exec(iso || ''); if (!m) return 'do período';
    const n = ['janeiro', 'fevereiro', 'março', 'abril', 'maio', 'junho', 'julho', 'agosto', 'setembro', 'outubro', 'novembro', 'dezembro'][+m[2] - 1];
    return `de ${n} de ${m[1]}`;
  }

  /* ---------- abas ---------- */
  const TABS = [
    ['pend', 'A resolver', d => d.onlyBank.length + d.onlyFin.length, true],
    ['group', 'Sugestões', d => d.suggestions],
    ['review', 'Revisar', d => d.review.length + (S.review.ambiguous || []).length],
    ['strong', 'Batidos', d => d.strong.length],
  ];
  function renderTabs() {
    const d = derived();
    $('tabs').innerHTML = TABS.map(([k, label, count, due]) =>
      `<button type="button" role="tab" class="tab${due && count(d) ? ' due' : ''}" data-tab="${k}" aria-selected="${S.tab === k}">${esc(label)} <span class="count">${count(d)}</span></button>`).join('');
    $('tabs').querySelectorAll('.tab').forEach(b => b.onclick = () => { S.tab = b.dataset.tab; renderTabs(); renderPanel(); });
    $('work').hidden = false;
  }
  const matches = (...vals) => { const q = S.search.trim().toLowerCase(); if (!q) return true; const qn = q.replace(/\./g, '').replace(',', '.');
    return vals.some(v => String(v ?? '').toLowerCase().includes(q) || String(toNum(v) ?? '').includes(qn) || money(v).toLowerCase().includes(q)); };

  function renderPanel() {
    const p = $('panel'), d = derived();
    if (S.tab === 'pend') p.innerHTML = panelPending(d);
    else if (S.tab === 'group') p.innerHTML = panelGroups(d);
    else if (S.tab === 'review') p.innerHTML = panelReview(d);
    else p.innerHTML = panelStrong(d);
    wirePanel();
  }

  function category(desc, amount) {
    const s = String(desc || '').toUpperCase();
    if (/TARIFA|TAXA|IOF|JUROS|ENCARGO|PACOTE DE SERV|MANUT/.test(s)) return 'Tarifas, juros e encargos';
    if (/TRANSF.*ENTRE|ENTRE CONTAS|APLICA|RESGATE|INVEST/.test(s)) return 'Transferências e aplicações';
    return (toNum(amount) || 0) > 0 ? 'Entradas' : 'Saídas';
  }
  function grouped(rows, descOf) {
    const by = new Map();
    for (const x of rows) { const c = category(descOf(x), x.amount); if (!by.has(c)) by.set(c, []); by.get(c).push(x); }
    const order = ['Entradas', 'Saídas', 'Transferências e aplicações', 'Tarifas, juros e encargos'];
    return [...by.entries()].sort((a, b) => order.indexOf(a[0]) - order.indexOf(b[0]));
  }
  function sideTable(rows, descOf, extraOf) {
    const vis = rows.filter(x => matches(descOf(x), x.amount, x.document));
    if (!vis.length) return `<p class="empty-state">${rows.length ? 'Nada encontrado na busca.' : 'Nenhuma pendência deste lado.'}</p>`;
    return `<table><thead><tr><th>Data</th><th>Descrição</th><th class="v">Valor</th></tr></thead><tbody>${
      grouped(vis, descOf).map(([cat, list]) =>
        `<tr class="cat"><td colspan="2">${esc(cat)} · ${list.length}</td><td class="v">${money(list.reduce((n, x) => n + cents(x.amount), 0) / 100)}</td></tr>` +
        list.map(x => `<tr><td class="d">${date(x.date)}</td><td class="desc">${esc(descOf(x))}${extraOf ? `<small>${esc(extraOf(x))}</small>` : ''}</td><td class="v ${sign(x.amount)}">${money(x.amount)}</td></tr>`).join('')
      ).join('')}</tbody></table>`;
  }
  function panelPending(d) {
    const sum = l => money(l.reduce((n, x) => n + cents(x.amount), 0) / 100);
    return `<div class="split">
      <section class="block"><div class="block-head"><h3>No banco, sem lançamento no financeiro (${d.onlyBank.length})</h3><span class="num">${sum(d.onlyBank)}</span></div>
        <p class="block-intro">Movimentos que o extrato mostra e o financeiro não registrou. Tarifas costumam cair aqui: lance no financeiro ou justifique.</p>
        ${sideTable(d.onlyBank, x => x.description, x => x.document ? 'Doc. ' + x.document : '')}</section>
      <section class="block"><div class="block-head"><h3>No financeiro, sem movimento no banco (${d.onlyFin.length})</h3><span class="num">${sum(d.onlyFin)}</span></div>
        <p class="block-intro">Lançamentos do financeiro que não aparecem neste extrato: outra conta, outra data ou pagamento não realizado.</p>
        ${sideTable(d.onlyFin, x => x.description, x => [x.document && 'Doc. ' + x.document, x.origin].filter(Boolean).join(' · '))}</section>
    </div>`;
  }
  function finCell(d, rows) {
    return rows.map(fr => { const f = d.finById.get(fr); return f ? `${esc(f.description)} <span class="num muted">${money(f.amount)}</span>` : esc('linha ' + fr); }).join('<br>');
  }
  function bankCell(d, rows) {
    return rows.map(br => { const b = d.bankById.get(br); return b ? `${esc(b.description)} <span class="num muted">${money(b.amount)}</span>` : esc('linha ' + br); }).join('<br>');
  }
  function panelGroups(d) {
    const res = (S.review.residual || []);
    const cent = res.filter(x => x.tipo === 'DIFERENCA_CENTAVOS');
    const somas = [
      ...(S.review.groups || []).map(g => ({ date: g.date, bank_rows: [g.bank_row], finance_rows: g.finance_rows || [], bank_total: g.amount, finance_total: g.amount, diferenca: '0' })),
      ...res.filter(x => x.tipo === 'SOMA_NO_DIA'),
    ].sort((a, b) => String(a.date).localeCompare(String(b.date)));
    const vis = list => list.filter(x => matches(x.bank_total, x.finance_total,
      ...x.bank_rows.map(r => (d.bankById.get(r) || {}).description), ...x.finance_rows.map(r => (d.finById.get(r) || {}).description)));
    const diffTag = v => { const c = cents(v); return c === 0 ? '<span class="tag ok">Exato</span>' : `<span class="tag warn">${money(v)}</span>`; };
    const table = list => `<table><thead><tr><th>Data</th><th>No banco</th><th>No financeiro</th><th class="v">Banco</th><th>Diferença</th></tr></thead><tbody>${
      list.map(x => `<tr><td class="d">${date(x.date)}</td><td class="desc">${bankCell(d, x.bank_rows)}</td><td class="desc">${finCell(d, x.finance_rows)}</td><td class="v ${sign(x.bank_total)}">${money(x.bank_total)}</td><td>${diffTag(x.diferenca)}</td></tr>`).join('')}</tbody></table>`;
    const vc = vis(cent), vs = vis(somas);
    if (!vc.length && !vs.length) return `<p class="empty-state">${cent.length + somas.length ? 'Nada encontrado na busca.' : 'Nenhuma sugestão adicional.'}</p>`;
    return `${vs.length ? `<section class="block"><div class="block-head"><h3>Soma de vários lançamentos no mesmo dia (${vs.length})</h3></div>
        <p class="block-intro">Um ou mais movimentos do banco batem com a soma de lançamentos do financeiro no mesmo dia (ex.: um TED que paga cinco notas). Confira os títulos.</p>${table(vs)}</section>` : ''}
      ${vc.length ? `<section class="block" style="margin-top:16px"><div class="block-head"><h3>Mesmo lançamento com diferença de centavos (${vc.length})</h3><span class="num">${money(vc.reduce((n, x) => n + cents(x.diferenca), 0) / 100)}</span></div>
        <p class="block-intro">Mesmo dia e mesmo sentido, valores diferentes em até R$ 0,10 — comum em tarifas Pix e guias. A diferença não é ajustada: corrija o financeiro ou justifique.</p>${table(vc)}</section>` : ''}`;
  }
  function statusTag(x) {
    const s = x.decision && x.decision.status;
    if (s === 'CONFIRMADO') return '<span class="tag ok">Confirmado</span>';
    if (s === 'REJEITADO') return '<span class="tag due">Rejeitado</span>';
    return x.status === 'REGRA_FORTE' ? '<span class="tag info">A confirmar</span>' : '<span class="tag warn">Revisar</span>';
  }
  function pairRow(x, withPick) {
    const pend = !x.decision || x.decision.status === 'PENDENTE' || x.decision.status === 'REABERTO';
    const key = x.bank_row + ':' + x.finance_row;
    return `<tr>${withPick ? `<td class="sel">${pend ? `<input type="checkbox" data-pick="${key}" ${S.picked.has(key) ? 'checked' : ''} aria-label="Selecionar">` : ''}</td>` : ''}
      <td class="d">${date(x.date)}</td>
      <td class="desc">${esc(x.bank_description)}</td>
      <td class="desc">${esc(x.financial_description)}<small>${esc([x.financial_party, x.financial_document && 'Doc. ' + x.financial_document].filter(Boolean).join(' · '))}</small></td>
      <td class="v ${sign(x.amount)}">${money(x.amount)}</td><td>${statusTag(x)}</td>
      ${withPick ? '' : `<td>${pend ? `<button type="button" class="btn ghost small" data-one="${key}">Confirmar</button>` : ''}</td>`}</tr>`;
  }
  function panelStrong(d) {
    const rows = d.strong.filter(x => matches(x.bank_description, x.financial_description, x.financial_party, x.amount));
    const pend = rows.filter(x => !x.decision || ['PENDENTE', 'REABERTO'].includes(x.decision.status));
    return `<section class="block"><div class="batch">
        <label class="check"><input type="checkbox" id="pickAll" ${pend.length && pend.every(x => S.picked.has(x.bank_row + ':' + x.finance_row)) ? 'checked' : ''}> <span>Selecionar os ${pend.length} pendentes${S.search ? ' da busca' : ''}</span></label>
        <button type="button" class="btn primary" id="confirmPicked" ${S.picked.size ? '' : 'disabled'}>Confirmar selecionados (${S.picked.size})</button>
      </div>
      ${rows.length ? `<table><thead><tr><th></th><th>Data</th><th>No banco</th><th>No financeiro</th><th class="v">Valor</th><th>Situação</th></tr></thead><tbody>${rows.map(x => pairRow(x, true)).join('')}</tbody></table>` : '<p class="empty-state">Nada encontrado.</p>'}
    </section>`;
  }
  function panelReview(d) {
    const rows = d.review.filter(x => matches(x.bank_description, x.financial_description, x.financial_party, x.amount));
    const amb = (S.review.ambiguous || []).filter(a => matches(a.amount));
    return `<section class="block"><p class="block-intro">Mesma data e valor, mas o financeiro indica transferência entre contas ou outro ponto de atenção. Confirme um a um.</p>
      ${rows.length ? `<table><thead><tr><th>Data</th><th>No banco</th><th>No financeiro</th><th class="v">Valor</th><th>Situação</th><th></th></tr></thead><tbody>${rows.map(x => pairRow(x, false)).join('')}</tbody></table>` : '<p class="empty-state">Nada para revisar.</p>'}
    </section>
    ${amb.length ? `<section class="block" style="margin-top:16px"><div class="block-head"><h3>Valores repetidos no mesmo dia (${amb.length})</h3></div>
      <p class="block-intro">O mesmo valor aparece mais de uma vez no dia nos dois arquivos. O sistema não escolhe o par sozinho: confira pelos comprovantes.</p>
      <table><thead><tr><th>Data</th><th>Ocorrências</th><th class="v">Valor</th></tr></thead><tbody>${amb.map(a => `<tr><td class="d">${date(a.date)}</td><td>${(a.bank_rows || []).length} no banco · ${(a.finance_rows || []).length} no financeiro</td><td class="v ${sign(a.amount)}">${money(a.amount)}</td></tr>`).join('')}</tbody></table></section>` : ''}`;
  }

  function wirePanel() {
    const p = $('panel');
    p.querySelectorAll('[data-pick]').forEach(cb => cb.onchange = () => { cb.checked ? S.picked.add(cb.dataset.pick) : S.picked.delete(cb.dataset.pick); syncPickButton(); });
    const all = $('pickAll');
    if (all) all.onchange = () => {
      p.querySelectorAll('[data-pick]').forEach(cb => { cb.checked = all.checked; all.checked ? S.picked.add(cb.dataset.pick) : S.picked.delete(cb.dataset.pick); });
      syncPickButton();
    };
    const btn = $('confirmPicked'); if (btn) btn.onclick = () => askConfirm([...S.picked]);
    p.querySelectorAll('[data-one]').forEach(b => b.onclick = () => askConfirm([b.dataset.one], true));
  }
  function syncPickButton() { const b = $('confirmPicked'); if (b) { b.disabled = !S.picked.size; b.textContent = `Confirmar selecionados (${S.picked.size})`; } }

  function askConfirm(keys, single) {
    if (!keys.length) return;
    const dlg = $('confirmDialog');
    $('confirmTitle').textContent = keys.length === 1 ? 'Confirmar correspondência' : `Confirmar ${keys.length} correspondências`;
    $('confirmText').textContent = single
      ? 'Este par exige revisão (ex.: transferência entre contas). Explique o que você conferiu.'
      : 'Mesma conta, mesma data e mesmo valor, com par único. Confirme somente o que você conferiu.';
    $('confirmReason').value = single ? '' : 'Conferi conta, data e valor no extrato e no financeiro.';
    dlg.returnValue = '';
    dlg.showModal();
    dlg.onclose = async () => {
      if (dlg.returnValue !== 'ok') return;
      const reason = $('confirmReason').value.trim();
      if (reason.length < 12) { toast('Escreva uma justificativa de pelo menos 12 caracteres.', true); return; }
      await sendDecision(keys, reason);
    };
  }
  async function sendDecision(keys, rationale) {
    const r = S.review;
    const pairs = keys.map(k => { const [b, f] = k.split(':').map(Number); return { bank_row: b, finance_row: f }; });
    try {
      for (let i = 0; i < pairs.length; i += 200) {
        await api(`/api/v10/company/${encodeURIComponent(S.cid)}/review/decision`, { method: 'POST', headers: { 'content-type': 'application/json' },
          body: JSON.stringify({ bank_upload_id: r.bank_upload_id, finance_source_id: r.finance_source_id, source_fingerprint: r.source_fingerprint,
            action: 'CONFIRMAR', confirmed: true, pairs: pairs.slice(i, i + 200), rationale }) });
      }
      toast(`${pairs.length} correspondência(s) confirmada(s). Nenhuma baixa ou lançamento foi gerado.`);
      S.picked.clear(); await autoRun();
    } catch (e) { toast(e.message, true); }
  }

  /* ---------- eventos globais ---------- */
  $('company').addEventListener('change', e => loadCompany(e.target.value).catch(err => toast(err.message, true)));
  $('bankAccount').addEventListener('change', e => loadBank(e.target.value).catch(err => toast(err.message, true)));
  let st; $('search').addEventListener('input', e => { clearTimeout(st); st = setTimeout(() => { S.search = e.target.value; if (S.review) renderPanel(); }, 120); });
  wireSlot('bank'); wireSlot('finance');
  boot().catch(e => { notice(esc(e.message) + ' — confira se o Hub está aberto (iniciar_windows.bat).'); });
})();
