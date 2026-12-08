var plur = window.plur || function (n, um, varios) { return n + ' ' + (Number(n) === 1 ? um : varios); }; window.plur = plur;  // v1.9.12: plural de verdade
/* Saldovera — Radar 360 v2. Painel para o contador apresentar os números ao cliente.
   Um estado só (empresa, mês, visão, métrica, conta) liga tudo: escolher um mês na régua, numa
   barra ou no cabeçalho da DRE move o painel inteiro; clicar numa conta abre a gaveta da conta.
   Gráficos em SVG próprio (o Saldovera roda sem internet). Somente leitura. */
(function () {
  'use strict';
  const $ = id => document.getElementById(id);
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const enc = encodeURIComponent;
  const S = { csrf: '', cid: '', data: null, idx: 0, view: 'mes', metric: 'receita_liquida', depth: 'dre', open: new Set(), drawer: null, showAllAlerts: false };

  /* ---------------- números ---------------- */
  // As linhas do Balancete chegam como "-9612400,00" (vírgula decimal); o resto da API usa ponto.
  const N = v => {
    if (v === null || v === undefined || v === '') return null;
    if (typeof v === 'number') return v;
    const s = String(v).trim();
    return Number(s.includes(',') ? s.replace(/\./g, '').replace(',', '.') : s);
  };
  const MINUS = '−';
  const BRL = new Intl.NumberFormat('pt-BR', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  const money = v => v === null || v === undefined || isNaN(v) ? '—' : 'R$ ' + BRL.format(v).replace(/^-/, MINUS);
  function short(v, cur = true) {
    if (v === null || v === undefined || isNaN(v)) return '—';
    const a = Math.abs(v), s = v < 0 ? MINUS : '';
    let t;
    if (a >= 1e6) t = (a / 1e6).toLocaleString('pt-BR', { minimumFractionDigits: a >= 1e8 ? 0 : 2, maximumFractionDigits: a >= 1e8 ? 0 : 2 }) + ' mi';
    else if (a >= 1e3) t = (a / 1e3).toLocaleString('pt-BR', { maximumFractionDigits: a >= 1e5 ? 0 : 1 }) + ' mil';
    else t = a.toLocaleString('pt-BR', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
    return s + (cur ? 'R$ ' : '') + t;
  }
  const pct = (v, d = 1) => v === null || v === undefined || !isFinite(v) ? '—' : (v * 100).toLocaleString('pt-BR', { minimumFractionDigits: d, maximumFractionDigits: d }).replace(/^-/, MINUS) + '%';
  // saldo contábil como no Balancete: valor absoluto + natureza (D devedor, C credor)
  const dc = v => v === null || v === undefined || isNaN(v) ? '—' : v === 0 ? 'R$ 0,00' : 'R$ ' + BRL.format(Math.abs(v)) + (v < 0 ? ' C' : ' D');
  const times = v => v === null || !isFinite(v) ? '—' : v.toLocaleString('pt-BR', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  const MES = ['janeiro', 'fevereiro', 'março', 'abril', 'maio', 'junho', 'julho', 'agosto', 'setembro', 'outubro', 'novembro', 'dezembro'];
  const mName = p => { const m = /^(\d{4})-(\d{2})/.exec(p || ''); return m ? MES[+m[2] - 1] : p; };
  const mShort = p => mName(p).slice(0, 3);
  const mYear = p => (p || '').slice(0, 4);
  const brDate = s => s || '';

  /* ---------------- API ---------------- */
  async function api(path, opts = {}) {
    const headers = { ...(opts.headers || {}) };
    if (opts.method && opts.method !== 'GET') headers['x-dmf-csrf'] = S.csrf;
    const r = await fetch(path, { credentials: 'same-origin', cache: 'no-store', ...opts, headers });
    const body = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(typeof body.detail === 'string' ? body.detail : 'Não foi possível concluir a operação');
    return body;
  }
  let tt; function toast(m, err) { if (window.SVToast) { window.SVToast(m, err ? 'erro' : 'ok'); return; } const t = $('toast'); if (!t) return; t.textContent = m; t.className = 'toast' + (err ? ' err' : ''); t.hidden = false; clearTimeout(tt); tt = setTimeout(() => { t.hidden = true; }, err ? 9000 : 4500); }
  const remember = (k, v) => { try { localStorage.setItem('dmf.' + k, v); if (k === 'cid') { localStorage.setItem('dmf.conciliar.cid', v); localStorage.setItem('dmf_company_selected', v); } } catch (_) {} };
  const recall = k => { try { return (k === 'cid' && localStorage.getItem('dmf_company_selected')) || localStorage.getItem('dmf.' + k) || localStorage.getItem('dmf.conciliar.' + k) || ''; } catch (_) { return ''; } };

  /* ---------------- dados derivados ---------------- */
  const C = () => S.data && S.data.comparativo;
  const B = () => S.data && S.data.balancete;
  const periods = () => (C() ? C().periods : []);
  const cur = () => periods()[S.idx];
  const prevP = () => periods()[S.idx - 1];
  const dreLine = k => C() && C().dre.find(l => l.key === k);
  const RECEITA = new Set(['receita_bruta', 'rec_fin', 'outras_rec', 'descontinuadas']);
  const natural = (line, v) => v === null ? null : (line.bucket ? (RECEITA.has(line.bucket) ? -v : v) : (line.cls.startsWith('3') ? -v : v));
  function dreVal(k, i = S.idx, view = S.view) {
    const l = dreLine(k); if (!l) return null;
    const ps = periods();
    if (view === 'acum') { let s = 0, any = false; for (let j = 0; j <= i; j++) { const v = N(l.values[ps[j]]); if (v !== null) { s += v; any = true; } } return any ? s : null; }
    return N(l.values[ps[i]]);
  }
  function lineVal(line, i = S.idx, view = S.view) {
    const ps = periods();
    if (view === 'acum') { let s = 0; for (let j = 0; j <= i; j++) s += N(line.values[ps[j]]) || 0; return natural(line, s); }
    return natural(line, N(line.values[ps[i]]));
  }
  const hasMonthlyCosts = () => !!(C() && C().coverage.custos_despesas);
  const ytd = k => (B() && B().dre_ytd ? N(B().dre_ytd[k]) : null);
  const st = (k, when = 'curr') => (B() && B().structure && B().structure[when] ? N(B().structure[when][k]) : null);
  const periodTxt = () => { const ps = periods(); return ps.length ? `${mShort(ps[0])}–${mShort(ps[ps.length - 1])} de ${mYear(ps[ps.length - 1])}` : (B() ? `${brDate(B().start)} a ${brDate(B().end)}` : ''); };

  /* ---------------- início ---------------- */
  async function boot() {
    S.csrf = (await fetch('/api/bootstrap', { credentials: 'same-origin', cache: 'no-store' }).then(r => r.json())).csrf;
    if (window.DMF) window.DMF.token = S.csrf;   // v1.9.6: o quadro Analista usa a mesma sessão (um 2º bootstrap derrubaria esta)
    if (window.DMF && window.DMF.cid) await load(window.DMF.cid);
  }
  async function load(cid) {
    S.cid = cid; remember('cid', cid); closeDrawer();
    if (!S.data) { $('state').hidden = false; if (window.SVEstado) window.SVEstado($('state'), 'carregando', { texto: 'Montando o Radar…' }); else $('state').innerHTML = '<div class="sv-esqueleto" role="status">Montando o Radar…</div>'; }
    try { S.data = await api('/api/v12/company/' + enc(cid) + '/radar'); }
    catch (e) {   // v3.0.183: falta de plano é passo a fazer, não erro
      if (/plano de contas/i.test(e.message)) { showState('Falta o plano de contas', 'O Radar usa o plano de contas da empresa para ler o Balancete. Importe o plano em Conciliação › Configuração e volte aqui.', '<a class="btn primary" href="/conciliar">Importar o plano de contas</a>'); return; }
      for (const id of ['hero', 'kpis', 'board']) $(id).hidden = true; $('state').hidden = false;
      if (window.SVEstado) window.SVEstado($('state'), 'erro', { titulo: 'Não foi possível abrir o Radar', texto: e.message, tentar: () => load(cid) });
      else showState('Não foi possível abrir o Radar', esc(e.message), '<a class="btn ghost" href="/">Voltar ao início</a>'); return; }
    S.idx = Math.max(0, periods().length - 1);
    if (!dreLine(S.metric)) S.metric = dreLine('receita_liquida') ? 'receita_liquida' : (C() && C().dre[0] ? C().dre[0].key : 'receita_liquida');
    render();
  }
  function showState(title, text, actions) {
    for (const id of ['hero', 'kpis', 'board']) $(id).hidden = true;
    $('state').hidden = false;
    $('state').innerHTML = `<h2>${esc(title)}</h2><p>${text}</p><div class="row">${actions || ''}</div>`;
  }

  /* ---------------- render geral ---------------- */
  function render() {
    const c = C(), b = B();
    $('period').textContent = periodTxt() ? `Período ${periodTxt()}` : '';
    if (!c && !b) {
      showState('Traga os números da empresa', 'Importe o <b>Comparativo de Movimento</b> (movimento mês a mês) e o <b>Balancete</b> do mesmo período, exportados do sistema contábil em PDF. O Radar monta a DRE mensal, as variações, o patrimônio e os índices financeiros — prontos para apresentar ao cliente.',
        '<button type="button" class="btn brand" id="stImport">Importar relatórios</button>');
      $('stImport').onclick = openImport; return;
    }
    $('state').hidden = true;
    for (const id of ['hero', 'kpis', 'board']) $(id).hidden = false;
    renderHero(); renderKpis(); renderTrend(); renderMix(); renderBridge(); renderMovers(); renderDre(); renderStructure(); renderIndicators(); renderAlerts();
    arrumarQuadros();
    if (S.drawer) openDrawer(S.drawer, true);
  }
  function setIdx(i) { const n = periods().length; if (!n) return; S.idx = Math.max(0, Math.min(n - 1, i)); render(); }

  /* ---------------- abertura: frase + régua de meses ---------------- */
  function renderHero() {
    const ps = periods(), p = cur();
    const months = $('months');
    if (ps.length) {
      const vals = ps.map((_, i) => dreVal(S.metric, i, 'mes') || 0), mx = Math.max(...vals.map(Math.abs), 1);
      months.innerHTML = ps.map((q, i) => `<button type="button" class="month${S.view === 'acum' && i < S.idx ? ' inrange' : ''}" role="tab" aria-selected="${i === S.idx}" data-i="${i}" title="${esc(mName(q))} de ${mYear(q)}: ${esc(short(vals[i]))}"><span class="mbar"><i style="height:${Math.max(3, Math.abs(vals[i]) / mx * 44)}px"></i></span><span class="mlbl">${mShort(q)}</span></button>`).join('');
      months.querySelectorAll('.month').forEach(b => b.onclick = () => setIdx(+b.dataset.i));
      months.hidden = false;
    } else months.hidden = true;
    document.querySelectorAll('#viewToggle button').forEach(b => { b.setAttribute('aria-checked', String(b.dataset.view === S.view)); b.disabled = !ps.length; b.onclick = () => { S.view = b.dataset.view; render(); }; });

    let h = '', sub = [];
    if (ps.length && dreLine('receita_liquida')) {
      const rl = dreVal('receita_liquida'), rb = dreVal('receita_bruta'), ded = dreVal('deducoes');
      if (S.view === 'mes') {
        const prev = S.idx > 0 ? dreVal('receita_liquida', S.idx - 1) : null;
        const var_ = prev ? (rl - prev) / Math.abs(prev) : null;
        h = `Em ${mName(p)}, a receita líquida foi de <span class="mark num">${esc(short(rl))}</span>` +
          (var_ === null ? '.' : Math.abs(var_) < 0.005 ? `, praticamente igual a ${mName(prevP())}.` : `, ${pct(Math.abs(var_), 0)} ${var_ > 0 ? 'acima' : 'abaixo'} de ${mName(prevP())}.`);
      } else {
        h = `De ${mName(ps[0])} a ${mName(p)}, a receita líquida somou <span class="mark num">${esc(short(rl))}</span>, média de ${esc(short(rl / (S.idx + 1)))} por mês.`;
      }
      if (rb && ded !== null) sub.push(`As deduções (devoluções e impostos sobre vendas) levaram <b>${pct(ded / rb)}</b> da receita bruta.`);
      const all = ps.map((_, i) => dreVal('receita_liquida', i, 'mes'));
      const best = all.indexOf(Math.max(...all)), worst = all.indexOf(Math.min(...all));
      if (ps.length > 2) sub.push(`Melhor mês: <b>${mName(ps[best])}</b> (${short(all[best])}); mais fraco: <b>${mName(ps[worst])}</b> (${short(all[worst])}).`);
    } else if (B()) {
      const rl = ytd('receita_liquida');
      // v2.0: o período já está no topo da tela; a frase fica no número
      h = rl !== null ? `Receita líquida de <span class="mark num">${esc(short(rl))}</span> no período.` : `Balancete de ${brDate(B().start)} a ${brDate(B().end)}.`;
    }
    const res = hasMonthlyCosts() ? dreVal('resultado') : null;
    if (res !== null) sub.push(`Resultado ${S.view === 'mes' ? 'do mês' : 'acumulado'}: <b>${short(res)}</b>.`);
    else if (ytd('resultado') !== null) {
      const r = ytd('resultado'), rl = ytd('receita_liquida');
      sub.push(`Resultado de <b>${short(r)}</b>${rl ? `, margem de ${pct(r / rl)}` : ''}, no acumulado do Balancete.`);
    }
    const ck = S.data.check;
    if (ck && ck.status === 'OK') sub.push('Comparativo e Balancete conferem.');
    $('headline').innerHTML = h;
    $('subline').innerHTML = sub.join(' ');
  }

  /* ---------------- régua de indicadores ---------------- */
  function spark(values, sel) {
    const v = values.map(x => x ?? 0), w = 200, hh = 30, mn = Math.min(...v), mx = Math.max(...v), rg = mx - mn || 1;
    const pts = v.map((x, i) => [v.length > 1 ? i / (v.length - 1) * (w - 6) + 3 : w / 2, hh - 4 - (x - mn) / rg * (hh - 8)]);
    const d = pts.map((q, i) => (i ? 'L' : 'M') + q[0].toFixed(1) + ' ' + q[1].toFixed(1)).join(' ');
    const a = d + ` L${pts[pts.length - 1][0].toFixed(1)} ${hh} L${pts[0][0].toFixed(1)} ${hh} Z`;
    const s = pts[sel] || pts[pts.length - 1];
    return `<svg class="spark" viewBox="0 0 ${w} ${hh}" preserveAspectRatio="none" aria-hidden="true"><defs><linearGradient id="sparkFill" x1="0" x2="0" y1="0" y2="1"><stop offset="0" stop-color="#1F7A8C" stop-opacity=".16"/><stop offset="1" stop-color="#1F7A8C" stop-opacity="0"/></linearGradient></defs><path class="ar" d="${a}"/><path class="ln" d="${d}" vector-effect="non-scaling-stroke"/><circle cx="${s[0].toFixed(1)}" cy="${s[1].toFixed(1)}" r="3" vector-effect="non-scaling-stroke"/></svg>`;
  }
  function delta(curV, prevV, better = 'maior', label = '') {
    if (curV === null || prevV === null || prevV === 0 || prevV === undefined) return '';
    const d = (curV - prevV) / Math.abs(prevV);
    if (Math.abs(d) < 0.0005) return `<span class="delta flat">= ${esc(label)}</span>`;
    const cls = d > 0 ? 'up' : 'down';
    return `<span class="delta ${cls}" title="${better === 'maior' ? '' : 'Neste indicador, menor é melhor'}">${d > 0 ? '▲' : '▼'} ${pct(Math.abs(d), 1)}</span>${label ? `<span>${esc(label)}</span>` : ''}`;
  }
  function renderKpis() {
    const ps = periods(), items = [];
    const monthly = (k, label, better) => {
      if (!dreLine(k)) return;
      const v = dreVal(k), pv = S.view === 'mes' && S.idx > 0 ? dreVal(k, S.idx - 1) : null;
      items.push({ k, label, value: short(v), full: money(v), foot: S.view === 'mes' ? delta(v, pv, better, S.idx > 0 ? `vs ${mShort(prevP())}` : '') : `<span>acumulado ${mShort(ps[0])}–${mShort(cur())}</span>`, spark: spark(ps.map((_, i) => dreVal(k, i, 'mes')), S.idx) });
    };
    if (ps.length) {
      monthly('receita_bruta', 'Receita bruta', 'maior');
      monthly('receita_liquida', 'Receita líquida', 'maior');
      if (dreLine('deducoes')) {
        const d = dreVal('deducoes'), rb = dreVal('receita_bruta');
        items.push({ k: 'deducoes', label: 'Deduções', value: short(d), full: money(d), foot: `<span>${pct(rb ? d / rb : null)} da receita bruta</span>`, spark: spark(ps.map((_, i) => dreVal('deducoes', i, 'mes')), S.idx) });
      }
    } else if (B()) {
      for (const [k, l] of [['receita_bruta', 'Receita bruta'], ['receita_liquida', 'Receita líquida'], ['lucro_bruto', 'Lucro bruto']]) if (ytd(k) !== null) items.push({ k, label: l, value: short(ytd(k)), full: money(ytd(k)), foot: '<span>acumulado no período</span>' });
    }
    if (hasMonthlyCosts() && dreLine('resultado')) monthly('resultado', 'Resultado', 'maior');
    else if (ytd('resultado') !== null) {
      const r = ytd('resultado'), rl = ytd('receita_liquida');
      items.push({ k: 'resultado', label: 'Resultado do período', value: short(r), full: money(r), foot: `<span>margem ${pct(rl ? r / rl : null)} · Balancete ${esc(B().start.slice(3))}–${esc(B().end.slice(3))}</span>` });
    }
    if (st('disponivel') !== null) items.push({ k: 'disponivel', label: 'Caixa e bancos', value: short(st('disponivel')), full: money(st('disponivel')), foot: delta(st('disponivel'), st('disponivel', 'prev'), 'maior', 'vs início') });
    $('kpis').innerHTML = items.slice(0, 5).map(x => `<button type="button" class="kpi" data-k="${x.k}" title="${esc(x.full || x.value)}"><span class="kpi-label">${esc(x.label)}</span><span class="kpi-value">${esc(x.value)}</span><span class="kpi-foot">${x.foot || ''}</span>${x.spark || ''}</button>`).join('');
    $('kpis').querySelectorAll('.kpi').forEach(b => b.onclick = () => {
      if (dreLine(b.dataset.k)) { S.metric = b.dataset.k; render(); $('pTrend').scrollIntoView({ behavior: 'smooth', block: 'center' }); }
      else if (b.dataset.k === 'disponivel') $('pStructure').scrollIntoView({ behavior: 'smooth', block: 'center' });
      else $('pBridge').scrollIntoView({ behavior: 'smooth', block: 'center' });
    });
  }

  /* ---------------- gráfico de colunas ---------------- */
  const W = el => Math.max(320, Math.round(el.clientWidth || 640));
  function niceStep(v) { if (v <= 0) return 1; const e = Math.pow(10, Math.floor(Math.log10(v))); const f = v / e; return (f <= 1 ? 1 : f <= 2 ? 2 : f <= 2.5 ? 2.5 : f <= 5 ? 5 : 10) * e; }
  const niceMax = v => { const st = niceStep(v / 4); return Math.max(st, Math.ceil(v / st) * st); };
  function columns(el, items, o) {
    const w = W(el), h = o.height || 260, L = 64, R = 8, T = 22, Bt = 28;
    const vals = items.map(x => x.value ?? 0), mx = niceMax(Math.max(...vals.map(Math.abs), 0)), hasNeg = vals.some(v => v < 0);
    const mn = hasNeg ? -niceMax(Math.max(...vals.filter(v => v < 0).map(Math.abs))) : 0;
    const y = v => T + (mx - v) / (mx - mn) * (h - T - Bt);
    const n = items.length, slot = (w - L - R) / n, bw = Math.min(56, slot * 0.62);
    let g = `<g class="grid">`;
    const step = niceStep(Math.max(mx, -mn) / 4), ticks = [];
    for (let v = mn; v <= mx + step / 2; v += step) ticks.push(Math.abs(v) < step / 1e6 ? 0 : v);
    for (const v of ticks) { const yy = y(v); g += `<line x1="${L}" x2="${w - R}" y1="${yy.toFixed(1)}" y2="${yy.toFixed(1)}"/>`; }
    g += `</g><g class="ax">`;
    for (const v of ticks) g += `<text x="${L - 10}" y="${(y(v) + 4).toFixed(1)}" text-anchor="end">${esc(v === 0 ? '0' : short(v, false))}</text>`;
    g += `<line class="base" x1="${L}" x2="${w - R}" y1="${y(0).toFixed(1)}" y2="${y(0).toFixed(1)}"/></g>`;
    let bars = '';
    items.forEach((x, i) => {
      const v = x.value ?? 0, cx = L + slot * i + slot / 2, y0 = y(0), yv = y(v), top = Math.min(y0, yv), hgt = Math.max(1.5, Math.abs(yv - y0));
      const on = o.isSel(i), r = Math.min(4, bw / 2);
      const path = v >= 0
        ? `M${cx - bw / 2},${y0} V${top + r} Q${cx - bw / 2},${top} ${cx - bw / 2 + r},${top} H${cx + bw / 2 - r} Q${cx + bw / 2},${top} ${cx + bw / 2},${top + r} V${y0} Z`
        : `M${cx - bw / 2},${y0} V${top + hgt - r} Q${cx - bw / 2},${top + hgt} ${cx - bw / 2 + r},${top + hgt} H${cx + bw / 2 - r} Q${cx + bw / 2},${top + hgt} ${cx + bw / 2},${top + hgt - r} V${y0} Z`;
      bars += `<g class="col" data-i="${i}" data-tip="${esc(x.tip || '')}"><rect class="hit" x="${(cx - slot / 2).toFixed(1)}" y="${T}" width="${slot.toFixed(1)}" height="${h - T - Bt + 22}"/><path class="bar${on ? ' sel' : ''}${v < 0 ? ' neg' : ''}" d="${path}"/>` +
        `<text class="lbl" x="${cx.toFixed(1)}" y="${h - 8}" text-anchor="middle"${on ? ' style="fill:var(--ink);font-weight:600"' : ''}>${esc(x.label)}</text>` +
        (on && o.labelSel ? `<text class="vlabel" x="${cx.toFixed(1)}" y="${(v >= 0 ? top - 7 : top + hgt + 15).toFixed(1)}" text-anchor="middle">${esc(short(v, false))}</text>` : '') + `</g>`;
    });
    let avg = '';
    if (o.avg && n > 2) { const a = vals.reduce((s, v) => s + v, 0) / n, ya = y(a).toFixed(1); avg = `<line class="avg" x1="${L}" x2="${w - R}" y1="${ya}" y2="${ya}"/><text class="avg-lbl" x="${L + 6}" y="${(+ya - 6).toFixed(1)}">média ${esc(short(a, false))}</text>`; }
    el.innerHTML = `<svg viewBox="0 0 ${w} ${h}" width="${w}" height="${h}" role="img" aria-label="${esc(o.aria || '')}">${g}${bars}${avg}</svg>`;
    el.querySelectorAll('.col').forEach(c => c.onclick = () => o.onPick && o.onPick(+c.dataset.i));
  }

  /* ---------------- mês a mês ---------------- */
  const METRICS = [['receita_bruta', 'Receita bruta'], ['receita_liquida', 'Receita líquida'], ['deducoes', 'Deduções'], ['custos', 'Custos'], ['despesas', 'Despesas'], ['resultado', 'Resultado']];
  // v2.0: sem Comparativo, os dois quadros que dependem dele dão lugar a um aviso só, e a receita por
  // conta vai para o lado da ponte (antes: três quadros vazios espalhados pela página)
  function arrumarQuadros() {
    const sem = !periods().length, mix = $('pMix');
    $('pTrend').hidden = sem; $('pMovers').hidden = sem; $('pSemCmp').hidden = !sem;
    if (sem) { $('pBridge').after(mix); mix.classList.replace('span-4', 'span-5'); }
    else { $('pTrend').after(mix); mix.classList.replace('span-5', 'span-4'); }
  }
  function renderTrend() {
    const ps = periods(), el = $('cTrend'), seg = $('trendMetric');
    if (!ps.length) { seg.innerHTML = ''; $('trendSub').textContent = ''; el.innerHTML = `<div class="empty-note">A evolução mês a mês vem do <b>Comparativo de Movimento</b>. Importe-o para ver as barras por mês.</div>`; return; }
    const avail = METRICS.filter(([k]) => dreLine(k));
    seg.innerHTML = avail.map(([k, l]) => `<button type="button" role="radio" data-k="${k}" aria-checked="${k === S.metric}">${l}</button>`).join('');
    seg.querySelectorAll('button').forEach(b => b.onclick = () => { S.metric = b.dataset.k; render(); });
    const line = dreLine(S.metric), label = (METRICS.find(m => m[0] === S.metric) || [, line.label])[1];
    $('trendSub').textContent = S.view === 'acum' ? `${label} por mês; em destaque, os meses do acumulado.` : `${label} por mês. Clique numa barra para analisar o mês.`;
    columns(el, ps.map((p, i) => {
      const v = dreVal(S.metric, i, 'mes'), pv = i ? dreVal(S.metric, i - 1, 'mes') : null;
      return { label: mShort(p), value: v, tip: `<b>${esc(money(v))}</b><br><span>${esc(label)} · ${esc(mName(p))}</span>${pv ? `<br>${pv && v !== null ? esc((v >= pv ? '+' : MINUS) + pct(Math.abs((v - pv) / pv)) + ' vs ' + mName(ps[i - 1])) : ''}` : ''}` };
    }), { isSel: i => S.view === 'acum' ? i <= S.idx : i === S.idx, labelSel: S.view === 'mes', avg: true, onPick: setIdx, aria: `${label} por mês` });
  }

  /* ---------------- composição da receita ---------------- */
  function leavesOf(bucketSet) { return C() ? C().lines.filter(l => l.leaf && bucketSet.has(l.bucket)) : []; }
  function renderMix() {
    const el = $('cMix'), ps = periods();
    if (!ps.length) {
      const b = B(); if (!b) { el.innerHTML = ''; return; }
      const rows = b.rows.filter(r => r.leaf && r.cls.startsWith('3') && !/\(-\)/.test(r.desc)).map(r => ({ r, v: -(N(r.curr) || 0) })).filter(x => x.v > 0).sort((a, b) => b.v - a.v);
      $('mixSub').textContent = 'Contas de receita no acumulado do Balancete.';
      el.innerHTML = mixHtml(rows.map(x => ({ name: x.r.desc, v: x.v, code: x.r.code })), rows.reduce((s, x) => s + x.v, 0), 'Receita no período');
      wireMix(el); return;
    }
    const rows = leavesOf(new Set(['receita_bruta', 'outras_rec', 'rec_fin'])).map(l => ({ name: l.desc, v: lineVal(l), code: l.code })).filter(x => x.v);
    rows.sort((a, b) => b.v - a.v);
    const ded = leavesOf(new Set(['deducoes'])).map(l => ({ name: l.desc.replace(/^\(-\)\s*/, ''), v: lineVal(l), code: l.code })).filter(x => x.v).sort((a, b) => b.v - a.v);
    const tot = rows.reduce((s, x) => s + x.v, 0);
    $('mixSub').textContent = S.view === 'mes' ? `Receitas de ${mName(cur())}, por conta.` : `Receitas de ${mName(periods()[0])} a ${mName(cur())}, por conta.`;
    el.innerHTML = mixHtml(rows, tot, 'Receita total') + (ded.length ? `<div class="mix" style="margin-top:20px"><div class="p-sub" style="margin:0 0 2px">Deduções</div>${ded.slice(0, 4).map(x => mixRow(x, tot, true)).join('')}</div>` : '');
    wireMix(el);
  }
  const mixRow = (x, tot, neg) => `<div class="mix-row" data-code="${esc(x.code)}"><span class="mix-name" title="${esc(x.name)}">${esc(x.name)}</span><span class="mix-val">${esc(short(neg ? -x.v : x.v))}<span class="mix-pct">${pct(tot ? x.v / tot : null, 1)}</span></span><span class="mix-track"><i class="${neg ? 'neg' : ''}" style="width:${Math.max(1, Math.min(100, Math.abs(x.v) / (tot || 1) * 100)).toFixed(1)}%"></i></span></div>`;
  function mixHtml(rows, tot, totLabel) {
    if (!rows.length) return '<div class="empty-note">Sem receitas neste período.</div>';
    const top = rows.slice(0, 6), rest = rows.slice(6).reduce((s, x) => s + x.v, 0);
    return `<div class="mix">${top.map(x => mixRow(x, tot)).join('')}${rest ? mixRow({ name: `Outras ${rows.length - 6} contas`, v: rest, code: '' }, tot) : ''}<div class="mix-total"><span>${esc(totLabel)}</span><b>${esc(money(tot))}</b></div></div>`;
  }
  function wireMix(el) { el.querySelectorAll('.mix-row[data-code]').forEach(r => { if (r.dataset.code) r.onclick = () => openDrawer({ code: r.dataset.code }); }); }

  /* ---------------- ponte da receita ao resultado ---------------- */
  const STEPS = [['receita_bruta', 'Receita bruta', 1], ['deducoes', 'Deduções', -1], ['receita_liquida', 'Receita líquida', 0], ['custos', 'Custos', -1], ['lucro_bruto', 'Lucro bruto', 0], ['despesas', 'Despesas', -1], ['outras_rec', 'Outras receitas', 1], ['financeiro', 'Financeiro', 1], ['ir_csll', 'IR e CSLL', -1], ['descontinuadas', 'Descontinuadas', 1], ['participacoes', 'Participações', -1], ['resultado', 'Resultado', 0]];
  function renderBridge() {
    const el = $('cBridge');
    const monthly = hasMonthlyCosts();
    const base = monthly ? (k => dreVal(k)) : (k => ytd(k));
    // receitas e despesas financeiras viram um passo só (líquido), para não espremer o gráfico
    const get = k => k === 'financeiro' ? ((base('rec_fin') ?? null) === null && (base('desp_fin') ?? null) === null ? null : (base('rec_fin') || 0) - (base('desp_fin') || 0)) : base(k);
    if (!monthly && !B()) { $('bridgeSub').textContent = ''; el.innerHTML = '<div class="empty-note">O caminho até o resultado precisa de custos e despesas: importe o <b>Balancete</b> ou um Comparativo com o grupo 4.</div>'; return; }
    $('bridgeSub').innerHTML = monthly ? (S.view === 'mes' ? `${esc(mName(cur()))} de ${mYear(cur())}.` : `Acumulado de ${esc(mName(periods()[0]))} a ${esc(mName(cur()))}.`)
      : `Acumulado do Balancete, ${esc(B().start)} a ${esc(B().end)}.${C() ? ' O Comparativo importado não traz custos e despesas (grupo 4); com ele completo, esta ponte passa a acompanhar o mês escolhido.' : ''}`;
    const steps = STEPS.map(([k, l, s]) => ({ k, l, s, v: get(k) })).filter(x => x.v !== null && x.v !== undefined && (x.s === 0 || Math.abs(x.v) > 0.004));
    if (!steps.length) { el.innerHTML = '<div class="empty-note">Sem valores de resultado.</div>'; return; }
    const w = W(el), h = 300, L = 8, R = 8, T = 26, Bt = 46, n = steps.length, slot = (w - L - R) / n, bw = Math.min(64, slot * 0.6);
    let run = 0, lo = 0, hi = 0; const geo = [];
    for (const x of steps) {
      if (x.s === 0) { geo.push({ a: 0, b: x.v, x }); run = x.v; }
      else { const nv = run + x.s * x.v; geo.push({ a: run, b: nv, x }); run = nv; }
      lo = Math.min(lo, geo[geo.length - 1].a, geo[geo.length - 1].b); hi = Math.max(hi, geo[geo.length - 1].a, geo[geo.length - 1].b);
    }
    const PADB = lo < 0 ? 24 : 0;   // v3.0.100: espaço para o valor que fica embaixo da barra mais baixa, sem encostar no nome do passo
    const y = v => T + (hi - v) / ((hi - lo) || 1) * (h - T - Bt - PADB);
    let s = `<g class="ax"><line class="base" x1="${L}" x2="${w - R}" y1="${y(0).toFixed(1)}" y2="${y(0).toFixed(1)}"/></g>`;
    geo.forEach((g, i) => {
      const cx = L + slot * i + slot / 2, top = y(Math.max(g.a, g.b)), hgt = Math.max(1.5, Math.abs(y(g.a) - y(g.b)));
      const cls = g.x.s === 0 ? 'wf-total' : g.x.s > 0 ? 'wf-up' : 'wf-down';
      const rl = get('receita_liquida'), share = rl && g.x.s !== 0 ? ` · ${pct(Math.abs(g.x.v) / rl)} da receita líquida` : '';
      s += `<g data-tip="${esc(`<b>${money(g.x.s < 0 ? -g.x.v : g.x.v)}</b><br><span>${g.x.l}${share}</span>`)}" class="wf" data-k="${g.x.k}" style="cursor:pointer"><rect x="${(cx - bw / 2).toFixed(1)}" y="${top.toFixed(1)}" width="${bw.toFixed(1)}" height="${hgt.toFixed(1)}" rx="3" class="${cls}"/>`;
      if (i < geo.length - 1) { const nx = L + slot * (i + 1) + slot / 2; s += `<line class="wf-link" x1="${(cx + bw / 2).toFixed(1)}" x2="${(nx - bw / 2).toFixed(1)}" y1="${y(g.b).toFixed(1)}" y2="${y(g.b).toFixed(1)}"/>`; }
      // passo que diminui: valor embaixo da barra, sem colidir com o total anterior; v3.0.186: se embaixo encostaria no
      // nome do passo (barra pequena perto da base), o valor vai para cima da barra
      const desce = g.b < g.a && top + hgt + 15 <= h - Bt + 2;
      s += `<text class="wf-val" x="${cx.toFixed(1)}" y="${(desce ? top + hgt + 15 : top - 8).toFixed(1)}" text-anchor="middle">${esc((g.b < g.a ? MINUS : '') + short(Math.abs(g.b - g.a) || Math.abs(g.x.v), false))}</text>`;
      const words = g.x.l.split(' ');
      s += `<text class="wf-name" x="${cx.toFixed(1)}" y="${h - Bt + 18}" text-anchor="middle">${esc(words[0])}</text>${words[1] ? `<text class="wf-name" x="${cx.toFixed(1)}" y="${h - Bt + 33}" text-anchor="middle">${esc(words.slice(1).join(' '))}</text>` : ''}</g>`;
    });
    el.innerHTML = `<svg viewBox="0 0 ${w} ${h}" width="${w}" height="${h}" role="img" aria-label="Da receita bruta ao resultado">${s}</svg>`;
    el.querySelectorAll('.wf').forEach(g => g.onclick = () => openDrawer({ dre: g.dataset.k }));
  }

  /* ---------------- o que mais mudou ---------------- */
  function renderMovers() {
    const el = $('cMovers'), ps = periods();
    if (!ps.length) { $('moversSub').textContent = ''; el.innerHTML = '<div class="empty-note">As variações mês contra mês vêm do <b>Comparativo de Movimento</b>.</div>'; return; }
    if (S.idx === 0) { $('moversSub').textContent = ''; el.innerHTML = `<div class="empty-note">${esc(mName(cur()))} é o primeiro mês do relatório: escolha outro mês para comparar com o anterior.</div>`; return; }
    $('moversSub').textContent = `${mName(cur())} comparado com ${mName(prevP())}, contas analíticas.`;
    const rows = C().lines.filter(l => l.leaf).map(l => { const a = lineVal(l, S.idx, 'mes'), b = lineVal(l, S.idx - 1, 'mes'); return { l, a, b, d: (a || 0) - (b || 0) }; })
      .filter(x => Math.abs(x.d) >= 0.01).sort((p, q) => Math.abs(q.d) - Math.abs(p.d)).slice(0, 8);
    if (!rows.length) { el.innerHTML = '<div class="empty-note">Nenhuma conta mudou entre os dois meses.</div>'; return; }
    const mx = Math.max(...rows.map(x => Math.abs(x.d)));
    el.innerHTML = `<div class="movers">${rows.map(x => {
      const wpct = (Math.abs(x.d) / mx * 50).toFixed(1), p = x.b ? x.d / Math.abs(x.b) : null;
      return `<div class="mv" data-code="${esc(x.l.code)}" data-tip="${esc(`<b>${money(x.a)}</b> em ${mName(cur())}<br><span>${money(x.b)} em ${mName(prevP())}</span>`)}"><span class="mv-name">${esc(x.l.desc)}<small>${esc(x.l.cls)}</small></span><span class="mv-bar"><i class="${x.d > 0 ? 'up' : 'down'}" style="width:${wpct}%"></i></span><span class="mv-val">${esc((x.d > 0 ? '+' : MINUS) + short(Math.abs(x.d)))}<small>${p === null ? 'novo' : (p > 0 ? '+' : MINUS) + pct(Math.abs(p), 0)}</small></span></div>`;
    }).join('')}</div>`;
    el.querySelectorAll('.mv').forEach(r => r.onclick = () => openDrawer({ code: r.dataset.code }));
  }

  /* ---------------- DRE viva ---------------- */
  /* v3.0.32: a cor diz se o mês foi melhor ou pior que a média da própria linha (verde = melhor para o resultado,
     vermelho = pior); linha sem variação fica sem cor. Cores do tema (claro/escuro). bom: +1 = valor maior é melhor; 0 = neutro */
  function cellBg(v, vals, bom) {
    if (v === null) return '';
    const xs = vals.filter(x => x !== null);
    if (xs.length < 2) return '';
    const m = xs.reduce((a, x) => a + x, 0) / xs.length, md = Math.max(...xs.map(x => Math.abs(x - m)));
    if (!md || md < Math.abs(m) * 0.005) return '';
    const a = Math.abs(v - m) / md;
    if (a < 0.08) return '';
    const cor = !bom ? 'var(--brand)' : (v - m) * bom > 0 ? 'var(--pos)' : 'var(--neg)';
    return `background:color-mix(in srgb,${cor} ${(a * 26).toFixed(1)}%,transparent)`;
  }
  function renderDre() {
    const el = $('cDre'), ps = periods(), seg = $('dreDepth');
    seg.querySelectorAll('button').forEach(b => { b.setAttribute('aria-checked', String(b.dataset.depth === S.depth)); b.onclick = () => { S.depth = b.dataset.depth; renderDre(); }; });
    if (!ps.length) {
      const y = B() && B().dre_ytd;
      el.innerHTML = y ? `<table class="dre"><thead><tr><th>Linha</th><th>Acumulado ${esc(B().start)} a ${esc(B().end)}</th></tr></thead><tbody>${STEPS.filter(([k]) => y[k] !== undefined).map(([k, l, s]) => `<tr class="${s === 0 ? 'calc' : ''}"><td>${esc(l)}</td><td>${esc(money((s < 0 ? -1 : 1) * N(y[k])))}</td></tr>`).join('')}</tbody></table>` : '';
      return;
    }
    const head = `<thead><tr><th>${S.depth === 'dre' ? 'Linha' : 'Conta'}</th>${ps.map((p, i) => `<th data-i="${i}" class="${i === S.idx ? 'sel' : ''}">${mShort(p)}</th>`).join('')}<th>Total</th><th>Tendência</th></tr></thead>`;
    let body = '';
    if (S.depth === 'dre') {
      for (const l of C().dre) {
        const sg = l.sign < 0 ? -1 : 1, vals = ps.map(p => N(l.values[p])), mx = Math.max(...vals.map(v => Math.abs(v || 0)));
        body += `<tr class="${l.kind === 'calc' ? 'calc' : 'row'}${l.key === 'resultado' ? ' total' : ''}" data-dre="${l.key}"><td>${esc(l.label)}</td>${vals.map((v, i) => `<td class="cell${i === S.idx ? ' sel' : ''}" data-i="${i}" style="${l.kind === 'calc' ? '' : cellBg(v === null ? null : sg * v, vals.map(x => x === null ? null : sg * x), 1)}">${v === null ? '—' : esc(short(sg * v, false))}</td>`).join('')}<td class="tot">${esc(short(sg * N(l.total), false))}</td><td>${spark(vals, S.idx)}</td></tr>`;
      }
    } else {
      const hidden = cls => { const parts = cls.split('.'); for (let i = 1; i < parts.length; i++) if (!S.open.has(parts.slice(0, i).join('.'))) return true; return false; };
      for (const l of C().lines) {
        if (l.level > 1 && hidden(l.cls)) continue;
        const vals = ps.map((p, i) => lineVal(l, i, 'mes')), mx = Math.max(...vals.map(v => Math.abs(v || 0))), tot = vals.reduce((s, v) => s + (v || 0), 0);
        const tw = l.leaf ? '' : `<button type="button" class="tw" data-tw="${esc(l.cls)}" aria-label="${S.open.has(l.cls) ? 'Recolher' : 'Abrir'}">${S.open.has(l.cls) ? '▾' : '▸'}</button>`;
        body += `<tr class="row lvl-${Math.min(5, l.level)}${l.leaf ? '' : ' calc'}" data-code="${esc(l.code)}"><td>${tw}<span class="cls">${esc(l.cls)}</span>${esc(l.desc)}</td>${vals.map((v, i) => `<td class="cell${i === S.idx ? ' sel' : ''}" data-i="${i}" style="${l.leaf ? cellBg(v, vals, 0) : ''}">${v === null ? '—' : esc(short(v, false))}</td>`).join('')}<td class="tot">${esc(short(tot, false))}</td><td>${spark(vals, S.idx)}</td></tr>`;
      }
    }
    el.innerHTML = `<table class="dre">${head}<tbody>${body}</tbody></table>` + (S.depth === 'dre'
      ? '<p class="dre-leg"><i class="pos"></i>mês melhor que a média da linha <i class="neg"></i>pior que a média · linha sem variação fica sem cor</p>'
      : '<p class="dre-leg"><i class="neu"></i>quanto mais forte, mais o mês se afasta da média da conta</p>');
    el.querySelectorAll('th[data-i]').forEach(th => th.onclick = () => setIdx(+th.dataset.i));
    el.querySelectorAll('[data-tw]').forEach(b => b.onclick = e => { e.stopPropagation(); const c = b.dataset.tw; S.open.has(c) ? S.open.delete(c) : S.open.add(c); renderDre(); });
    el.querySelectorAll('tr.row').forEach(tr => tr.onclick = e => {
      const td = e.target.closest('td[data-i]'); if (td && +td.dataset.i !== S.idx) S.idx = +td.dataset.i;
      openDrawer(tr.dataset.dre ? { dre: tr.dataset.dre } : { code: tr.dataset.code });
      if (td) render();
    });
  }

  /* ---------------- patrimônio ---------------- */
  function renderStructure() {
    const el = $('cStructure'), b = B();
    if (!b) { $('structSub').textContent = ''; el.innerHTML = '<div class="empty-note">O patrimônio vem do <b>Balancete</b>: saldo no início e no fim do período.</div>'; return; }
    $('structSub').textContent = `Saldos de ${b.start} (início) e ${b.end} (fim), segundo o Balancete.`;
    const groups = [
      ['O que a empresa tem', [['ac', 'Ativo circulante'], ['anc', 'Ativo não circulante']], 'ativo'],
      ['Como está financiada', [['pc', 'Passivo circulante'], ['pnc', 'Passivo não circulante'], ['pl', 'Patrimônio líquido'], ['resultado_periodo', 'Resultado do período']], null],
    ];
    const all = groups.flatMap(g => g[1].flatMap(([k]) => [st(k), st(k, 'prev')])).filter(v => v !== null), mx = Math.max(...all.map(Math.abs), 1);
    const row = (k, name) => {
      const a = st(k, 'prev'), z = st(k); if (a === null && z === null) return '';
      const d = a && Math.sign(a) === Math.sign(z) ? (z - a) / Math.abs(a) : null;
      const virou = a && z && Math.sign(a) !== Math.sign(z) ? (z < 0 ? 'ficou negativo' : 'ficou positivo') : '';
      return `<div class="st-row" data-tip="${esc(`<b>${money(z)}</b> no fim<br><span>${money(a)} no início</span>`)}"><span class="st-name">${esc(name)}</span><span class="st-bars"><i class="ini" style="width:${(Math.abs(a || 0) / mx * 100).toFixed(1)}%"></i><i class="fim${(z || 0) < 0 ? ' neg' : ''}" style="width:${(Math.abs(z || 0) / mx * 100).toFixed(1)}%"></i></span><span class="st-val">${esc(short(z))}<small>${virou || (d === null ? 'novo no período' : (d >= 0 ? '+' : MINUS) + pct(Math.abs(d), 0) + ' no período')}</small></span></div>`;
    };
    const at = st('ativo'), at0 = st('ativo', 'prev'), pl = st('pl'), res = st('resultado_periodo');
    const notes = [];
    if (at !== null && at0) notes.push(`O ativo total ${at < at0 ? 'caiu' : 'cresceu'} de ${short(at0)} para <b>${short(at)}</b> (${(at >= at0 ? '+' : MINUS) + pct(Math.abs((at - at0) / at0), 0)}).`);
    if (pl !== null && pl < 0) notes.push(`O patrimônio líquido está <b>negativo</b> (${short(pl)}): as dívidas superam o que a empresa tem, antes de somar o resultado do período.`);
    if (res) notes.push(`O resultado de ${short(res)} do período ainda não foi levado ao patrimônio líquido.`);
    const pc = st('pc'), pnc = st('pnc');
    if (at !== null && pc !== null && pnc !== null && pl !== null && res !== null) {
      const fecha = Math.abs(at - (pc + pnc + pl + res)) < 0.02;
      notes.push(fecha ? 'Ativo = passivo + patrimônio líquido + resultado: o Balancete fecha.' : '<b>Atenção:</b> ativo e passivo + PL + resultado não fecham; revise o Balancete.');
    }
    el.innerHTML = `<div class="struct">${groups.map(([t, rows, tot]) => `<div class="st-group"><h3>${esc(t)}${tot ? `<span>${esc(short(st(tot)))}</span>` : ''}</h3>${rows.map(([k, n]) => row(k, n)).join('')}</div>`).join('')}
      <div class="legend"><span><i class="ini"></i>Início do período</span><span><i class="fim"></i>Fim do período</span></div>
      ${notes.length ? `<p class="st-note">${notes.join(' ')}</p>` : ''}</div>`;
  }

  /* ---------------- índices financeiros ---------------- */
  /* Faixas de referência gerais (variam por setor): [ruim, atenção, bom]. Para "menor é melhor" a ordem
     é a mesma (ruim é o maior). A cor sai de uma nota de 0 a 1: vermelho → âmbar → verde, contínua. */
  const FAIXA = {
    liquidez_corrente: [0.8, 1.0, 1.5], liquidez_seca: [0.5, 0.8, 1.0], liquidez_imediata: [0.05, 0.2, 0.5], liquidez_geral: [0.6, 1.0, 1.5],
    endividamento: [0.9, 0.7, 0.5], composicao_endividamento: [0.7, 0.5, 0.3], margem_bruta: [0.05, 0.15, 0.3], margem_liquida: [0, 0.05, 0.1],
  };
  function nota(key, v) {
    const f = FAIXA[key]; if (!f || v === null || isNaN(v)) return null;
    const [r, a, g] = f, menor = r > g;
    const t = (x, lo, hi) => Math.max(0, Math.min(1, (x - lo) / (hi - lo)));
    if (menor) return v >= a ? 0.5 * (1 - t(v, a, r)) : 0.5 + 0.5 * (1 - t(v, g, a));
    return v <= a ? 0.5 * t(v, r, a) : 0.5 + 0.5 * t(v, a, g);
  }
  const matiz = q => q < 0.5 ? 4 + (38 - 4) * q * 2 : 38 + (148 - 38) * (q - 0.5) * 2;
  const situacao = q => q === null ? "" : q < 0.35 ? "ruim" : q < 0.75 ? "atenção" : "bom";
  function renderIndicators() {
    const el = $('cIndicators'), b = B();
    if (!b || !b.indicators.length) { $('indSub').textContent = ''; el.innerHTML = '<div class="empty-note" style="grid-column:1/-1">Os índices financeiros são calculados do <b>Balancete</b>.</div>'; return; }
    $('indSub').innerHTML = 'Fim do período comparado com o início. Vermelho (ruim), âmbar (atenção) e verde (bom) por faixas gerais de referência, que variam por setor. Passe o mouse para ver a fórmula.';
    el.innerHTML = b.indicators.map(i => {
      const v = N(i.value), s = N(i.start), isPct = i.unit === '%';
      const max = isPct ? 1 : Math.max(2, v * 1.2, (s || 0) * 1.2), pos = x => Math.max(0, Math.min(100, x / max * 100)).toFixed(1);
      const fmt = x => isPct ? pct(x) : times(x);
      const better = s === null ? null : (i.better === 'maior' ? v > s : v < s);
      let read = '';
      if (i.key.startsWith('liquidez')) read = `Para cada R$ 1,00 de dívida de curto prazo, há <b>R$ ${times(v)}</b>${i.key === 'liquidez_geral' ? ' para pagar o total das dívidas' : ''}.`;
      else read = `<b>${pct(v)}</b> — ${esc(i.reading.charAt(0).toLowerCase() + i.reading.slice(1))}`;
      if (s !== null) read += ` No início do período: ${fmt(s)}${better === null ? '' : better ? ', melhorou.' : ', piorou.'}`;
      const q = nota(i.key, v), f = FAIXA[i.key];
      const ref = f ? (f[0] > f[2] ? `Referência: bom até ${fmt(f[2])}; atenção até ${fmt(f[1])}; ruim acima de ${fmt(f[0])}.` : `Referência: bom a partir de ${fmt(f[2])}; atenção a partir de ${fmt(f[1])}; ruim abaixo de ${fmt(f[0])}.`) : '';
      const sit = situacao(q);
      const tom = sit === 'ruim' ? 'r' : sit === 'atenção' ? 'a' : sit === 'bom' ? 'b' : '';
      return `<div class="ind${q === null ? '' : ' q t-' + tom}" data-tip="${esc(`<b>${i.label}</b><br><span>${i.formula}</span>${ref ? `<br><span>${ref}</span>` : ''}`)}"><div class="ind-top"><span class="ind-name">${esc(i.label)}${sit ? `<em class="ind-sit">${sit}</em>` : ''}</span><span class="ind-val">${esc(fmt(v))}</span></div>
        <div class="ind-scale">${!isPct ? `<u style="left:${pos(1)}%"></u>` : ''}<b data-w="${pos(v)}" style="width:0"></b>${s !== null ? `<i class="was" style="left:${pos(s)}%"></i>` : ''}<i class="now" style="left:${pos(v)}%"></i></div>
        <div class="ind-read">${read}</div></div>`;
    }).join('');
    // a barra cresce e a cor aparece com uma transição suave
    requestAnimationFrame(() => requestAnimationFrame(() => el.querySelectorAll('.ind-scale b[data-w]').forEach(x => { x.style.width = x.dataset.w + '%'; })));
  }

  /* ---------------- pontos para revisar ---------------- */
  const RULE = { NATUREZA_INVERTIDA: 'Saldo com natureza invertida', PREJUIZO_ACUMULADO: 'Prejuízo acumulado (saldo devedor)', SEM_MOVIMENTO: 'Saldo parado no período', COMPOSICAO_SINTETICA: 'Soma das contas não confere', CONCENTRACAO_GRUPO: 'Concentração no grupo', CONTA_FORA_PLANO: 'Conta fora do plano do Saldovera', VARIACAO: 'Variação forte no mês' };
  function renderAlerts() {
    const el = $('cAlerts'), b = B(), ck = S.data.check, list = [];
    if (C() && S.idx > 0) for (const l of C().lines) {
      if (!l.leaf) continue;
      const a = lineVal(l, S.idx, 'mes'), p = lineVal(l, S.idx - 1, 'mes');
      if (p && a !== null && Math.abs(a - p) >= 50000 && Math.abs((a - p) / p) >= 0.5)
        list.push({ code: l.code, rule: 'VARIACAO', title: l.desc, text: `${mName(cur())}: ${short(a)} contra ${short(p)} em ${mName(prevP())} (${(a > p ? '+' : MINUS) + pct(Math.abs((a - p) / p), 0)}).`, warn: true });
    }
    const ORDEM = ['NATUREZA_INVERTIDA', 'PREJUIZO_ACUMULADO', 'VARIACAO', 'COMPOSICAO_SINTETICA', 'CONCENTRACAO_GRUPO', 'SEM_MOVIMENTO', 'CONTA_FORA_PLANO'];
    for (const a of (b ? b.alerts : [])) list.push({ code: a.code, rule: a.rule, title: a.description, text: a.details, warn: a.severity !== 'INFORMATIVO' });
    list.sort((p, q) => ORDEM.indexOf(p.rule) - ORDEM.indexOf(q.rule));
    const head = ck ? (ck.status === 'OK' ? `<div class="check-ok"><span>✓</span><span><b>Comparativo e Balancete conferem.</b> ${ck.items.map(i => `${esc(i.label)}: ${esc(money(N(i.comparativo)))} nos dois relatórios.`).join(' ')}</span></div>`
      : `<div class="check-ok bad"><span>!</span><span><b>Os relatórios não conferem.</b> ${esc(ck.detail || ck.items.map(i => `${i.label}: Comparativo ${money(N(i.comparativo))}, Balancete ${money(N(i.balancete))}.`).join(' '))}</span></div>`) : '';
    const warns = [...(C() ? C().warnings : []), ...(b && b.unmapped ? [`${plur(b.unmapped, 'conta', 'contas')} do Balancete não estão no plano de contas do Saldovera: atualize o plano para que entrem nas análises por conta.`] : [])];
    const viradas = list.filter(a => a.rule === 'NATUREZA_INVERTIDA').length;
    $('alertsSub').innerHTML = list.length ? `${viradas ? `<b class="urg-txt">${plur(viradas, 'conta virada', 'contas viradas')} no Balancete</b> (saldo com natureza invertida) · ` : ''}${plur(list.length, 'ponto', 'pontos')} no total: contas viradas primeiro, depois variações fortes do mês e regras de consistência. Nada aqui é erro por si só.` : 'Nenhum ponto de atenção.';
    const shown = S.showAllAlerts ? list : list.slice(0, 9);
    el.innerHTML = head + (warns.length ? `<p class="st-note" style="margin-bottom:14px">${warns.map(esc).join(' ')}</p>` : '') +
      `<div class="alerts">${shown.map(a => `<div class="al${a.rule === 'NATUREZA_INVERTIDA' ? ' urg' : ''}" data-code="${esc(a.code)}"><div class="al-top"><span>${esc(a.title)}</span><span class="al-kind${a.rule === 'NATUREZA_INVERTIDA' ? ' urg' : a.warn ? '' : ' info'}">${a.rule === 'NATUREZA_INVERTIDA' ? 'Urgente · ' : ''}${esc(RULE[a.rule] || a.rule)}</span></div><p>${esc(a.text)}</p></div>`).join('')}</div>` +
      (list.length > 9 ? `<div style="margin-top:12px"><button type="button" class="btn ghost" id="moreAlerts">${S.showAllAlerts ? 'Mostrar menos' : `Ver todos os ${list.length}`}</button></div>` : '');
    el.querySelectorAll('.al').forEach(a => a.onclick = () => openDrawer({ code: a.dataset.code }));
    const m = $('moreAlerts'); if (m) m.onclick = () => { S.showAllAlerts = !S.showAllAlerts; renderAlerts(); };
  }

  /* ---------------- gaveta da conta ---------------- */
  function openDrawer(target, silent) {
    S.drawer = target;
    const ps = periods(), dr = $('drawer'), body = $('drBody');
    let title = '', cls = '', html = '';
    if (target.dre) {
      const l = dreLine(target.dre) || { label: (STEPS.find(s => s[0] === target.dre) || [, target.dre])[1] };
      title = l.label; cls = 'Linha da demonstração do resultado';
      if (ps.length && l.values) {
        const sg = l.sign < 0 ? -1 : 1;
        html += `<dl class="dr-facts"><div><dt>${esc(mName(cur()))}</dt><dd>${esc(money(sg * dreVal(target.dre, S.idx, 'mes')))}</dd></div><div><dt>Acumulado até ${esc(mShort(cur()))}</dt><dd>${esc(money(sg * dreVal(target.dre, S.idx, 'acum')))}</dd></div></dl><div class="dr-sec"><h3>Mês a mês</h3><div class="chart" id="drChart"></div></div>`;
      } else if (ytd(target.dre) !== null) html += `<dl class="dr-facts"><div><dt>Acumulado no Balancete</dt><dd>${esc(money(ytd(target.dre)))}</dd></div></dl>`;
      const buckets = { receita_liquida: ['receita_bruta', 'deducoes'], lucro_bruto: ['receita_bruta', 'deducoes', 'custos'] }[target.dre] || [target.dre];
      const leaves = leavesOf(new Set(buckets)).map(x => ({ x, v: ps.length ? lineVal(x) : null })).filter(o => o.v);
      if (leaves.length) html += `<div class="dr-sec"><h3>Contas que formam a linha${ps.length ? ` · ${esc(S.view === 'mes' ? mName(cur()) : 'acumulado')}` : ''}</h3><ul class="dr-list">${leaves.sort((a, b) => Math.abs(b.v) - Math.abs(a.v)).map(o => `<li class="click" data-code="${esc(o.x.code)}"><span>${esc(o.x.desc)}</span><span>${esc(money(o.v))}</span></li>`).join('')}</ul></div>`;
    } else {
      const line = C() && C().lines.find(l => l.code === target.code);
      const brow = B() && B().rows.find(r => r.code === target.code);
      const any = line || brow; if (!any) { if (!silent) toast('Conta sem dados nos relatórios importados.', true); return; }
      title = any.desc; cls = `${any.cls} · código ${target.code}`;
      if (line && ps.length) {
        const v = lineVal(line, S.idx, 'mes'), pv = S.idx ? lineVal(line, S.idx - 1, 'mes') : null, ac = lineVal(line, S.idx, 'acum');
        const parent = line.parent && C().lines.find(l => l.cls === line.parent), share = parent ? lineVal(parent, S.idx, 'mes') : null;
        html += `<dl class="dr-facts"><div><dt>${esc(mName(cur()))}</dt><dd>${esc(money(v))}</dd></div><div><dt>Acumulado até ${esc(mShort(cur()))}</dt><dd>${esc(money(ac))}</dd></div>
          <div><dt>Variação vs ${esc(pv !== null ? mName(prevP()) : 'mês anterior')}</dt><dd>${pv ? esc((v >= pv ? '+' : MINUS) + pct(Math.abs((v - pv) / pv))) : '—'}</dd></div><div><dt>Peso em ${esc(parent ? parent.desc.toLowerCase() : 'grupo')}</dt><dd>${share ? esc(pct(v / share)) : '—'}</dd></div></dl>
          <div class="dr-sec"><h3>Movimento mês a mês</h3><div class="chart" id="drChart"></div></div>`;
        const kids = C().lines.filter(l => l.parent === line.cls);
        if (kids.length) html += `<div class="dr-sec"><h3>Contas abaixo · ${esc(mName(cur()))}</h3><ul class="dr-list">${kids.map(k => `<li class="click" data-code="${esc(k.code)}"><span>${esc(k.desc)}</span><span>${esc(money(lineVal(k, S.idx, 'mes')))}</span></li>`).join('')}</ul></div>`;
      }
      if (brow) html += `<div class="dr-sec"><h3>No Balancete (${esc(B().start)} a ${esc(B().end)})</h3><ul class="dr-list"><li><span>Saldo no início</span><span>${esc(dc(N(brow.prev)))}</span></li><li><span>Débitos</span><span>${esc(money(N(brow.debit)))}</span></li><li><span>Créditos</span><span>${esc(money(N(brow.credit)))}</span></li><li><span>Saldo no fim</span><span>${esc(dc(N(brow.curr)))}</span></li></ul></div>`;
      const al = (B() ? B().alerts : []).filter(a => a.code === target.code);
      if (al.length) html += `<div class="dr-sec"><h3>Pontos para revisar</h3><ul class="dr-list">${al.map(a => `<li><span>${esc(RULE[a.rule] || a.rule)}: ${esc(a.details)}</span><span></span></li>`).join('')}</ul></div>`;
    }
    $('drTitle').textContent = title; $('drCls').textContent = cls; body.innerHTML = html;
    dr.setAttribute('aria-hidden', 'false');
    if (window.SVTrap) { if (S._desfazTrap) S._desfazTrap(); S._desfazTrap = window.SVTrap(dr, closeDrawer); }
    else { const f = dr.querySelector('#drClose'); if (f) f.focus(); }
    const ch = $('drChart');
    if (ch) {
      const vals = target.dre ? ps.map((_, i) => { const l = dreLine(target.dre); return (l.sign < 0 ? -1 : 1) * dreVal(target.dre, i, 'mes'); }) : ps.map((_, i) => lineVal(C().lines.find(l => l.code === target.code), i, 'mes'));
      requestAnimationFrame(() => columns(ch, ps.map((p, i) => ({ label: mShort(p), value: vals[i], tip: `<b>${esc(money(vals[i]))}</b><br><span>${esc(mName(p))}</span>` })), { height: 200, isSel: i => i === S.idx, labelSel: true, onPick: setIdx }));
    }
    body.querySelectorAll('li.click').forEach(li => li.onclick = () => openDrawer({ code: li.dataset.code }));
  }
  function closeDrawer() { S.drawer = null; if (S._desfazTrap) { const d = S._desfazTrap; S._desfazTrap = null; d(); } $('drawer').setAttribute('aria-hidden', 'true'); }
  $('drClose').onclick = closeDrawer;

  /* ---------------- dica ---------------- */
  document.addEventListener('mousemove', e => {
    const t = e.target.closest && e.target.closest('[data-tip]'), tip = $('tip');
    if (!t || !t.dataset.tip) { tip.hidden = true; return; }
    tip.innerHTML = t.dataset.tip; tip.hidden = false;
    const x = Math.min(e.clientX + 14, window.innerWidth - tip.offsetWidth - 10), y = e.clientY + 18 + tip.offsetHeight > window.innerHeight ? e.clientY - tip.offsetHeight - 12 : e.clientY + 18;
    tip.style.left = x + 'px'; tip.style.top = y + 'px';
  });

  /* ---------------- importação ---------------- */
  document.addEventListener('click', e => { if (e.target.closest && e.target.closest('#btnSemCmp')) openImport(); });
  // v3.0.138: outras telas mandam para cá com #importar (ex.: Apuração sem Comparativo) e a janela de importação já abre
  if (location.hash === '#importar') setTimeout(() => { try { if (S.cid) openImport(); history.replaceState(null, '', location.pathname + location.search); } catch (_) {} }, 1200);
  function openImport() { const d = $('importDlg'); d.querySelectorAll('[data-status]').forEach(e => { e.textContent = ''; e.className = ''; }); d.showModal(); loadReports(); }
  async function loadReports() {
    try {
      const r = await api('/api/v13/company/' + enc(S.cid) + '/reports');
      const item = (kind, x, i) => `<li><div><b>${esc(kind === 'comparativo' ? `${mName((x.periods || [])[0])} a ${mName((x.periods || []).slice(-1)[0])} de ${mYear((x.periods || []).slice(-1)[0])}` : `${x.start} a ${x.end}`)}</b>${i === 0 ? '<span class="inuse">em uso</span>' : ''}<br><span>${esc(String(x.filename || '').replace(/^[0-9a-f]{8}-/, ''))} · importado em ${esc(String(x.saved_at || '').slice(0, 10).split('-').reverse().join('/'))}</span></div><button type="button" class="btn danger small" data-del="${kind}" data-id="${esc(x.id)}">Excluir</button></li>`;
      $('repCmp').innerHTML = r.comparativos.length ? r.comparativos.map((x, i) => item('comparativo', x, i)).join('') : '<li class="rep-empty">Nenhum Comparativo importado.</li>';
      $('repBal').innerHTML = r.balancetes.length ? r.balancetes.map((x, i) => item('balancete', x, i)).join('') : '<li class="rep-empty">Nenhum Balancete importado.</li>';
      document.querySelectorAll('#importDlg [data-del]').forEach(b => b.onclick = async () => {
        if (b.dataset.armed !== '1') { b.dataset.armed = '1'; b.textContent = 'Confirmar exclusão'; setTimeout(() => { b.dataset.armed = ''; b.textContent = 'Excluir'; }, 4000); return; }
        try { await api(`/api/v13/company/${enc(S.cid)}/reports/${b.dataset.del}/${enc(b.dataset.id)}`, { method: 'DELETE' }); toast('Relatório excluído. O painel passou a usar o anterior, se houver.'); await loadReports(); await load(S.cid); }
        catch (e) { toast(e.message, true); }
      });
    } catch (e) { $('repCmp').innerHTML = `<li class="rep-empty">${esc(e.message)}</li>`; }
  }
  $('btnImport').onclick = openImport;
  async function upload(kind, file) {
    const em = document.querySelector(`[data-status="${kind}"]`);
    em.className = ''; em.textContent = `Lendo "${file.name}"…` + (file.size > 2 * 1048576 ? ' Relatório grande: pode levar até 1 minuto.' : '');
    try {
      const f = new FormData(); f.append('file', file);
      const url = kind === 'cmp' ? `/api/v4/company/${enc(S.cid)}/audit/movement` : `/api/v5/company/${enc(S.cid)}/audit`;
      const r = await api(url, { method: 'POST', body: f });
      em.textContent = kind === 'cmp' ? `Importado: ${(r.periods || []).length} meses.` : `Importado: ${(r.metadata || {}).count || ''} contas, ${(r.metadata || {}).start || ''} a ${(r.metadata || {}).end || ''}.`;
      await load(S.cid); await loadReports();
    } catch (e) {
      // v3.0.154: erro em linguagem de quem usa — o que aconteceu, o que fazer e, se o arquivo já foi registrado para
      // ajuste, o número do pedido. O detalhe técnico fica recolhido. (A dica usava a classe do balão flutuante e
      // cobria o texto.)
      const nome = kind === 'cmp' ? 'Comparativo de Movimento' : 'Balancete';
      let bruto = String(e.message || '').replace(/^Não consegui ler este Comparativo de Movimento\.\s*/, '');
      const ped = /\(pedido ([\w-]+)\)/.exec(bruto);
      bruto = bruto.replace(/\s*·\s*O Saldovera ainda não lê este layout:[\s\S]*$/, '').trim();
      const onde = (/Página (\d+)(?:, conta (\d+))?/.exec(bruto) || []);
      const local = onde[1] ? ` (página ${onde[1]}${onde[2] ? ', conta ' + onde[2] : ''})` : '';
      const casos = [
        [/CNPJ/, 'O CNPJ do relatório não é o desta empresa.', 'Confira se o arquivo é desta empresa e importe de novo.'],
        [/protegido|senha/i, 'O PDF está protegido por senha.', 'Exporte de novo do sistema contábil sem senha.'],
        [/digitalizado|camada de texto/i, 'O PDF é uma imagem (escaneado), sem texto para ler.', 'Exporte o relatório do sistema contábil direto em PDF.'],
        [/soma dos meses/, 'Em uma linha, a soma dos meses não bate com o saldo acumulado' + local + '.', 'Exporte o relatório de novo. Se repetir, o arquivo pode estar cortado.'],
        [/valores lidos para|fora da coluna|não isolado|ilegível/, 'As colunas de valores não estão como o esperado' + local + '.', 'Não precisa fazer nada no arquivo: é um formato que o Saldovera ainda vai aprender.'],
        [/meses fora de sequência|colunas mensais|competências/, 'Os meses do cabeçalho não estão em sequência' + local + '.', 'Exporte o relatório com meses seguidos (ex.: agosto a outubro).'],
        [/paisagem|cabeçalho do Comparativo|Envie Comparativo/, 'Este arquivo não parece ser o ' + nome + ' do sistema contábil em PDF.', 'Confira se escolheu o relatório certo.'],
        [/15 MB/, 'O arquivo passa de 15 MB.', 'Exporte um período menor.'],
        [/plano de contas/i, 'A empresa ainda não tem plano de contas importado.', 'Importe o plano de contas e depois este relatório.'],
      ];
      const c = casos.find(x => x[0].test(bruto));
      const oque = c ? c[1] : bruto, fazer = c ? c[2] : 'Exporte de novo do sistema contábil em PDF, do mesmo período do Balancete.';
      em.className = 'imp-err';
      em.innerHTML = `<b>Não consegui ler este ${esc(nome)}.</b><span>${esc(oque)}</span><span class="imp-dica"><i>O que fazer:</i> ${esc(fazer)}</span>`
        + (ped ? `<span class="imp-ped">O arquivo já ficou registrado para ajuste (pedido ${esc(ped[1])}). Você não precisa enviar de novo: aparece um aviso no topo da tela quando estiver pronto.</span>` : '')
        + (c && bruto ? `<details class="imp-tec"><summary>Detalhe técnico</summary>${esc(bruto)}</details>` : '');
    }
  }
  document.querySelectorAll('.imp-drop').forEach(z => {
    const inp = z.querySelector('input');
    inp.onchange = () => { if (inp.files[0]) upload(z.dataset.kind, inp.files[0]); inp.value = ''; };
    z.addEventListener('dragover', e => { e.preventDefault(); z.classList.add('over'); });
    z.addEventListener('dragleave', () => z.classList.remove('over'));
    z.addEventListener('drop', e => { e.preventDefault(); z.classList.remove('over'); if (e.dataTransfer.files[0]) upload(z.dataset.kind, e.dataTransfer.files[0]); });
  });

  /* ---------------- apresentar e exportar ---------------- */
  const hint = document.createElement('div'); hint.className = 'hint-present'; hint.textContent = '← → troca o mês · Esc encerra a apresentação'; document.body.appendChild(hint);
  function present(on) {
    document.body.classList.toggle('present', on);
    $('btnPresent').textContent = on ? 'Encerrar apresentação' : 'Apresentar';
    if (on && document.documentElement.requestFullscreen) document.documentElement.requestFullscreen().catch(() => {});
    if (!on && document.fullscreenElement) document.exitFullscreen().catch(() => {});
    setTimeout(render, 60); window.scrollTo({ top: 0 });
  }
  $('btnPresent').onclick = () => present(!document.body.classList.contains('present'));
  document.addEventListener('fullscreenchange', () => { if (!document.fullscreenElement && document.body.classList.contains('present')) present(false); });
  $('btnPrint').onclick = () => window.print();
  document.addEventListener('keydown', e => {
    if (e.target.matches && e.target.matches('input,select,textarea')) return;
    if (e.key === 'Escape') { if ($('drawer').getAttribute('aria-hidden') === 'false') closeDrawer(); else if (document.body.classList.contains('present')) present(false); }
    if (!S.data || !periods().length) return;
    if (e.key === 'ArrowLeft') { e.preventDefault(); setIdx(S.idx - 1); }
    if (e.key === 'ArrowRight') { e.preventDefault(); setIdx(S.idx + 1); }
  });
  let rz; window.addEventListener('resize', () => { clearTimeout(rz); rz = setTimeout(() => { if (S.data) render(); }, 150); });
  window.addEventListener('beforeprint', () => { if (S.data) render(); });

  boot().catch(e => showState('O Saldovera não respondeu', esc(e.message) + ' — confira se o Saldovera está aberto (ABRIR_SALDOVERA.bat).', ''));
})();
