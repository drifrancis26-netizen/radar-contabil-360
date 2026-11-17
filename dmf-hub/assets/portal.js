/* Saldovera v3.0.148 — Portal do gestor. Só leitura; valores em centavos inteiros. */
(function (root, factory) {
  const lib = factory();
  if (typeof module === 'object' && module.exports) module.exports = lib;
  if (root) root.Portal = lib;
})(typeof window === 'object' ? window : null, function () {
  'use strict';
  const esc = s => String(s == null ? '' : s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const MES = ['jan', 'fev', 'mar', 'abr', 'mai', 'jun', 'jul', 'ago', 'set', 'out', 'nov', 'dez'];
  const nomeMes = m => MES[+m.slice(5) - 1] + '/' + m.slice(2, 4);
  const num = (c, d) => (Math.abs(c) / 100).toLocaleString('pt-BR', { minimumFractionDigits: d, maximumFractionDigits: d });
  const brl = c => c == null ? '—' : (c < 0 ? '−' : '') + 'R$ ' + num(c, 2);
  const curto = c => { if (c == null) return '—'; const a = Math.abs(c) / 100, s = c < 0 ? '−' : '';
    return s + 'R$ ' + (a >= 1e6 ? (a / 1e6).toLocaleString('pt-BR', { maximumFractionDigits: 2 }) + ' mi' : a >= 1e3 ? (a / 1e3).toLocaleString('pt-BR', { maximumFractionDigits: 0 }) + ' mil' : a.toLocaleString('pt-BR', { maximumFractionDigits: 0 })); };
  const pct = (a, b) => a == null || !b ? null : (a - b) / Math.abs(b) * 100;
  const pctTxt = p => p == null ? '' : (p > 0 ? '+' : '') + p.toLocaleString('pt-BR', { maximumFractionDigits: 1 }) + '%';

  /* ---------- modelo: tudo calculado a partir de {contas, mov, cc, meses} ---------- */
  function modelo(P) {
    const contas = P.contas || {}, mov = P.mov || {}, meses = P.meses || [];
    const nomeCl = {}; for (const k in contas) nomeCl[contas[k].c] = contas[k].n;
    const analit = Object.keys(contas).filter(k => contas[k].a && /^[34]/.test(contas[k].c));
    const val = (m, k) => { const r = (mov[m] || {})[k]; if (!r || r[1] == null || r[2] == null) return null; return contas[k].c[0] === '3' ? r[2] - r[1] : r[1] - r[2]; };
    const agg = {}, filhos = {};   // prefixo de classificação -> {mês: valor}; prefixo -> [prefixos filhos]
    for (const k of analit) { const partes = contas[k].c.split('.');
      for (let i = 1; i <= partes.length; i++) { const p = partes.slice(0, i).join('.');
        for (const m of meses) { const v = val(m, k); if (v == null) continue; (agg[p] = agg[p] || {})[m] = ((agg[p] || {})[m] || 0) + v; }
        if (i > 1) { const pai = partes.slice(0, i - 1).join('.'); (filhos[pai] = filhos[pai] || new Set()).add(p); } } }
    const ord = a => [...a].sort((x, y) => x.localeCompare(y, 'pt-BR', { numeric: true }));
    const filhosDe = p => ord(filhos[p] || []);
    const nome = p => nomeCl[p] || (p === '3' ? 'Receitas' : p === '4' ? 'Custos e despesas' : p);
    const soma = (p, m) => (agg[p] || {})[m] == null ? null : agg[p][m];
    const receita = m => soma('3', m), gasto = m => soma('4', m);
    const resultado = m => receita(m) == null && gasto(m) == null ? null : (receita(m) || 0) - (gasto(m) || 0);
    const saldo = (m, pref) => { const o = mov[m]; if (!o) return null; let t = 0, ok = false;
      for (const k in o) { const c = contas[k]; if (c && c.a && o[k][3] != null && (c.c + '.').startsWith(pref + '.')) { t += o[k][3]; ok = true; } } return ok ? t : null; };
    const anterior = m => { const i = meses.indexOf(m); return i > 0 ? meses[i - 1] : ''; };
    // gastos por centro de custo (contas do grupo 4)
    const cc = P.cc || { meses: [], dados: {}, nomes: {} };
    const gastosCC = (m) => { const o = {}; const d = cc.dados[m] || {};
      for (const k in d) for (const conta in d[k]) if (contas[conta] && contas[conta].c[0] === '4') o[k] = (o[k] || 0) + d[k][conta]; return o; };
    const contasCC = (m, k) => { const d = ((cc.dados[m] || {})[k]) || {}; return Object.entries(d).filter(([c]) => contas[c] && contas[c].c[0] === '4'); };
    return { P, contas, meses, nome, agg, filhosDe, soma, receita, gasto, resultado, saldo, anterior, cc, gastosCC, contasCC, val, nomeCl };
  }

  /* ---------- gráficos ---------- */
  function barras(M, meses, foco) {
    const ms = meses.slice(-12), W = 760, H = 250, y0 = H - 34, L = 8;
    const mx = Math.max(1, ...ms.flatMap(m => [Math.abs(M.receita(m) || 0), Math.abs(M.gasto(m) || 0)])), sc = v => Math.abs(v || 0) / mx * (H - 70), bw = Math.min(26, (W - 20) / ms.length / 2.6);
    const cx = i => L + (i + .5) * (W - L * 2) / ms.length;
    const pts = ms.map((m, i) => M.resultado(m) == null ? null : [cx(i), y0 - (M.resultado(m) / mx) * (H - 70)]);
    return `<svg class="pt-ch" viewBox="0 0 ${W} ${H}" role="img" aria-label="Receita, custos e despesas por mês"><line class="g" x1="0" x2="${W}" y1="${y0}" y2="${y0}"/>
      ${ms.map((m, i) => `<g class="m${m === foco ? ' on' : ''}" data-mes="${m}" tabindex="0" role="button" aria-label="${nomeMes(m)}: receita ${brl(M.receita(m))}, custos e despesas ${brl(M.gasto(m))}">
        <rect class="hl" x="${cx(i) - (W - L * 2) / ms.length / 2}" y="0" width="${(W - L * 2) / ms.length}" height="${H}"/>
        <rect class="r" x="${cx(i) - bw - 1}" y="${y0 - sc(M.receita(m))}" width="${bw}" height="${sc(M.receita(m))}" rx="2"/><rect class="c" x="${cx(i) + 1}" y="${y0 - sc(M.gasto(m))}" width="${bw}" height="${sc(M.gasto(m))}" rx="2"/>
        <text class="ax" x="${cx(i)}" y="${H - 12}">${nomeMes(m)}</text><title>${nomeMes(m)} · Receita ${brl(M.receita(m))} · Custos e despesas ${brl(M.gasto(m))} · Resultado ${brl(M.resultado(m))}</title></g>`).join('')}
      <path class="ln" d="${pts.filter(Boolean).map((p, i) => (i ? 'L' : 'M') + p[0].toFixed(1) + ' ' + p[1].toFixed(1)).join(' ')}"/>${pts.map(p => p ? `<circle class="dt" cx="${p[0].toFixed(1)}" cy="${p[1].toFixed(1)}" r="3"/>` : '').join('')}</svg>
      <p class="pt-leg"><i style="background:var(--brand)"></i>Receita<i style="background:#c9c3b6"></i>Custos e despesas<i style="background:var(--ink);height:3px;vertical-align:3px"></i>Resultado · clique num mês para analisar</p>`;
  }
  function linha(ms, vs, foco) {
    const pts = vs.map((v, i) => v == null ? null : [i, v]).filter(Boolean); if (!pts.length) return '<p class="pt-vazio">Sem valores neste período.</p>';
    const W = 760, H = 230, L = 56, R = 16, T = 18, B = 30, mn = Math.min(0, ...pts.map(p => p[1])), mx = Math.max(0, ...pts.map(p => p[1])), sp = mx - mn || 1;
    const x = i => ms.length === 1 ? (L + W - R) / 2 : L + i * (W - L - R) / (ms.length - 1), y = v => T + (mx - v) / sp * (H - T - B);
    return `<svg class="pt-ch" viewBox="0 0 ${W} ${H}" role="img" aria-label="Evolução mensal"><line class="g" x1="${L}" x2="${W - R}" y1="${y(0)}" y2="${y(0)}"/>
      <text class="ax" x="${L - 6}" y="${y(mx) + 4}" text-anchor="end" style="text-anchor:end">${curto(mx)}</text><text class="ax" x="${L - 6}" y="${y(mn) + 4}" style="text-anchor:end">${curto(mn)}</text>
      <path class="ln" d="${pts.map((p, i) => (i ? 'L' : 'M') + x(p[0]).toFixed(1) + ' ' + y(p[1]).toFixed(1)).join(' ')}"/>
      ${ms.map((m, i) => `<text class="ax" x="${x(i)}" y="${H - 8}">${nomeMes(m)}</text>${vs[i] == null ? '' : `<g class="m${m === foco ? ' on' : ''}" data-mes="${m}"><circle class="dt" cx="${x(i)}" cy="${y(vs[i])}" r="${m === foco ? 6 : 4}"/><title>${nomeMes(m)}: ${brl(vs[i])}</title></g>`}`).join('')}</svg>`;
  }

  /* ---------- telas ---------- */
  const delta = (a, b, bom) => { const p = pct(a, b); if (p == null || a == null || b == null) return ''; const up = a - b >= 0; return `<span class="${(up === bom) ? 'up' : 'down'}">${up ? '▲' : '▼'} ${pctTxt(p)}</span> vs ${''}`; };
  function geral(M, S) {
    const m = S.mes, a = M.anterior(m), r = M.receita(m), g = M.gasto(m), res = M.resultado(m), cx = M.saldo(m, '1.1.1');
    const marg = r ? res / r * 100 : null, margA = a && M.receita(a) ? M.resultado(a) / M.receita(a) * 100 : null;
    const k = (t, v, a2, bom, sub) => `<div class="pt-kpi"><small>${t}</small><b>${v}</b><span>${a ? delta(v === '—' ? null : a2[0], a2[1], bom) + nomeMes(a) : sub || ''}</span></div>`;
    const msg = (M.P.mensagens || {})[m] ? `<div class="pt-msg"><small>Mensagem do escritório · ${nomeMes(m)}</small>${esc(M.P.mensagens[m])}</div>` : '';
    const grupos = M.filhosDe('4').flatMap(p => M.filhosDe(p)).map(p => [p, M.soma(p, m)]).filter(x => x[1] > 0).sort((x, y) => y[1] - x[1]).slice(0, 8), tot = g || 1, mx = grupos[0] ? grupos[0][1] : 1;
    return `${msg}<h2>${nomeMes(m)}: visão geral</h2><p class="sub">Resultado do mês e onde o dinheiro foi aplicado.</p>
      <div class="pt-kpis">${k('Receita', curto(r), [r, a && M.receita(a)], true)}${k('Custos e despesas', curto(g), [g, a && M.gasto(a)], false)}${k('Resultado', curto(res), [res, a && M.resultado(a)], true)}
      <div class="pt-kpi"><small>Margem</small><b>${marg == null ? '—' : marg.toLocaleString('pt-BR', { maximumFractionDigits: 1 }) + '%'}</b><span>${margA == null ? '' : nomeMes(a) + ': ' + margA.toLocaleString('pt-BR', { maximumFractionDigits: 1 }) + '%'}</span></div>
      ${cx == null ? '' : `<div class="pt-kpi"><small>Caixa e bancos</small><b>${curto(cx)}</b><span>saldo no fim do mês</span></div>`}</div>
      <div class="pt-grid"><section class="pt-card"><header><h3>Receita × custos e despesas</h3><small>últimos ${Math.min(12, M.meses.length)} meses</small></header>${barras(M, M.meses, m)}</section>
      <section class="pt-card"><header><h3>Onde está o custo</h3><small>${nomeMes(m)}</small></header><div class="pt-bars">${grupos.length ? grupos.map(([p, v]) => `<button type="button" class="pt-row" data-abre="${p}"><span class="pt-nm">${esc(M.nome(p))}</span><span class="pt-trk"><i style="width:${(v / mx * 100).toFixed(1)}%"></i></span><span class="pt-v">${curto(v)}</span><span class="pt-p">${(v / tot * 100).toFixed(0)}%</span></button>`).join('') : '<p class="pt-vazio">Sem custos neste mês.</p>'}</div></section></div>`;
  }
  function resultado(M, S) {
    const idx = M.meses.indexOf(S.mes), cols = M.meses.slice(Math.max(0, idx - 5), idx + 1), ano = S.mes.slice(0, 4), noAno = M.meses.filter(x => x.slice(0, 4) === ano && x <= S.mes);
    const linhaDe = (p, nivel) => { const fs = M.filhosDe(p), aberto = S.aberto.has(p), temF = fs.length > 0;
      const vs = cols.map(m => M.soma(p, m)), ac = noAno.reduce((t, m) => t + (M.soma(p, m) || 0), 0);
      const td = v => `<td class="${v < 0 ? 'neg' : ''}">${v == null ? '—' : brl(v)}</td>`;
      let h = `<tr class="x n${Math.min(nivel, 2)}${S.foco === p ? ' on' : ''}" data-p="${p}"><th style="padding-left:${10 + nivel * 16}px"><span class="tg">${temF ? (aberto ? '▾' : '▸') : ''}</span>${esc(M.nome(p))}</th>${vs.map(td).join('')}${td(ac)}<td><button type="button" class="pt-chip" data-ev="${p}">Evolução</button></td></tr>`;
      if (aberto) for (const f of fs) h += linhaDe(f, nivel + 1);
      return h; };
    const res = v => `<td class="${v < 0 ? 'neg' : ''}">${v == null ? '—' : brl(v)}</td>`;
    return `<h2>Resultado</h2><p class="sub">Clique numa linha para abrir os detalhes. Valores em reais; receitas e custos do mês.</p><section class="pt-card"><div class="pt-scroll"><table class="pt-t"><thead><tr><th>Conta</th>${cols.map(m => `<th>${nomeMes(m)}</th>`).join('')}<th>Acumulado ${ano}</th><th></th></tr></thead><tbody>
      ${M.agg['3'] ? linhaDe('3', 0) : ''}${M.agg['4'] ? linhaDe('4', 0) : ''}<tr class="n0"><th>Resultado</th>${cols.map(m => res(M.resultado(m))).join('')}${res(noAno.reduce((t, m) => t + (M.resultado(m) || 0), 0))}<td></td></tr></tbody></table></div></section>`;
  }
  function centros(M, S) {
    const cc = M.cc; if (!cc.meses.length) return '<h2>Centros de custo</h2><p class="pt-vazio">Os gastos por centro de custo ainda não estão disponíveis para esta empresa.</p>';
    const ms = cc.meses.filter(m => m <= S.mes); if (!ms.length) return '<h2>Centros de custo</h2><p class="pt-vazio">Sem dados de centro de custo até este mês.</p>';
    const modo = S.ccModo, per = modo === 'ano' ? ms.filter(m => m.slice(0, 4) === S.mes.slice(0, 4)) : (ms.includes(S.mes) ? [S.mes] : [ms[ms.length - 1]]);
    const soma = per.reduce((o, m) => { const g = M.gastosCC(m); for (const k in g) o[k] = (o[k] || 0) + g[k]; return o; }, {});
    const ant = modo === 'mes' ? (() => { const i = ms.indexOf(per[0]); return i > 0 ? M.gastosCC(ms[i - 1]) : null; })() : null;
    const ls = Object.entries(soma).filter(([, v]) => v).sort((a, b) => (a[0] === 'sem') - (b[0] === 'sem') || b[1] - a[1]), tot = ls.reduce((t, [, v]) => t + v, 0) || 1, mx = Math.max(1, ...ls.map(x => Math.abs(x[1])));
    const rec = per.reduce((t, m) => t + (M.receita(m) || 0), 0), nm = k => esc(cc.nomes[k] || k);
    const det = S.centro && soma[S.centro] != null ? (() => { const k = S.centro, mesesCC = ms.slice(-12);
      const cts = {}; for (const m of per) for (const [c, v] of M.contasCC(m, k)) cts[c] = (cts[c] || 0) + v;
      const top = Object.entries(cts).filter(([, v]) => v).sort((a, b) => b[1] - a[1]).slice(0, 15), totC = soma[k] || 1;
      return `<section class="pt-card"><header><h3>${nm(k)}</h3><small>${per.length > 1 ? 'acumulado ' + S.mes.slice(0, 4) : nomeMes(per[0])} · ${brl(soma[k])}</small></header><div class="pt-grid"><div>${linha(mesesCC, mesesCC.map(m => M.gastosCC(m)[k] == null ? null : M.gastosCC(m)[k]), per[per.length - 1])}</div>
        <div class="pt-bars">${top.map(([c, v]) => `<div class="pt-row"><span class="pt-nm">${esc(M.contas[c].n)}</span><span class="pt-trk"><i style="width:${Math.max(2, v / (top[0][1] || 1) * 100).toFixed(1)}%"></i></span><span class="pt-v">${curto(v)}</span><span class="pt-p">${(v / totC * 100).toFixed(0)}%</span></div>`).join('')}</div></div></section>`; })() : '';
    return `<h2>Gastos por centro de custo</h2><p class="sub">Custos e despesas de cada área do negócio. Clique num centro para ver o que compõe o gasto.</p>
      <div class="pt-chips"><button type="button" class="pt-chip${modo === 'mes' ? ' on' : ''}" data-ccmodo="mes">Só ${nomeMes(per[0])}</button><button type="button" class="pt-chip${modo === 'ano' ? ' on' : ''}" data-ccmodo="ano">Acumulado ${S.mes.slice(0, 4)}</button></div>
      <section class="pt-card"><header><h3>${modo === 'ano' ? 'Acumulado do ano' : nomeMes(per[0])}</h3><small>Total ${brl(tot)}${rec ? ' · ' + (tot / rec * 100).toLocaleString('pt-BR', { maximumFractionDigits: 1 }) + '% da receita' : ''}</small></header>
      <div class="pt-bars">${ls.map(([k, v]) => { const a = ant && ant[k] != null ? pct(v, ant[k]) : null; return `<button type="button" class="pt-row${k === 'sem' ? ' sem' : ''}" data-centro="${esc(k)}"><span class="pt-nm">${nm(k)}</span><span class="pt-trk"><i style="width:${(Math.abs(v) / mx * 100).toFixed(1)}%"></i></span><span class="pt-v">${curto(v)}${a == null ? '' : ' <small>' + pctTxt(a) + '</small>'}</span><span class="pt-p">${(v / tot * 100).toFixed(0)}%</span></button>`; }).join('')}</div></section>${det}`;
  }
  function evolucao(M, S) {
    const opts = [['RES', 'Resultado'], ...['3', '4'].flatMap(r => [r, ...M.filhosDe(r), ...M.filhosDe(r).flatMap(p => M.filhosDe(p))]).map(p => [p, p + ' · ' + M.nome(p)])];
    const sel = opts.some(o => o[0] === S.ev) ? S.ev : 'RES', ms = M.meses, vs = ms.map(m => sel === 'RES' ? M.resultado(m) : M.soma(sel, m));
    return `<h2>Evolução</h2><p class="sub">Escolha uma conta, um grupo ou o resultado e veja mês a mês. Clique num ponto para trocar o mês analisado.</p><div class="pt-pick"><select id="ptEv" aria-label="Conta ou grupo">${opts.map(o => `<option value="${esc(o[0])}"${o[0] === sel ? ' selected' : ''}>${esc(o[1])}</option>`).join('')}</select></div>
      <section class="pt-card"><header><h3>${esc(opts.find(o => o[0] === sel)[1])}</h3></header>${linha(ms, vs, S.mes)}<div class="pt-scroll"><table class="pt-t"><thead><tr>${ms.map(m => `<th>${nomeMes(m)}</th>`).join('')}</tr></thead><tbody><tr>${vs.map(v => `<td class="${v < 0 ? 'neg' : ''}">${brl(v)}</td>`).join('')}</tr></tbody></table></div></section>`;
  }
  function posicao(M, S) {
    const m = S.mes, g = [['Ativo circulante', '1.1', 1], ['Ativo não circulante', '1.2', 1], ['Passivo circulante', '2.1', -1], ['Passivo não circulante', '2.2', -1], ['Patrimônio líquido', '2.3', -1]].map(([n, p, s]) => [n, M.saldo(m, p), s]);
    if (g.every(x => x[1] == null)) return '<h2>Posição patrimonial</h2><p class="pt-vazio">A posição patrimonial deste mês ainda não está disponível.</p>';
    const ac = g[0][1], pc = g[2][1] == null ? null : -g[2][1], cx = M.saldo(m, '1.1.1');
    return `<h2>Posição patrimonial</h2><p class="sub">Saldos no fim de ${nomeMes(m)}.</p><div class="pt-kpis">${cx == null ? '' : `<div class="pt-kpi"><small>Caixa e bancos</small><b>${curto(cx)}</b></div>`}${ac != null && pc ? `<div class="pt-kpi"><small>Liquidez corrente</small><b>${(ac / pc).toLocaleString('pt-BR', { maximumFractionDigits: 2 })}</b><span>ativo circulante ÷ passivo circulante</span></div>` : ''}</div>
      <section class="pt-card"><div class="pt-scroll"><table class="pt-t"><tbody>${g.filter(x => x[1] != null && x[1] !== 0).map(([n, v, s]) => `<tr><th>${n}</th><td>${brl(v * s)}</td></tr>`).join('')}</tbody></table></div></section>`;
  }

  /* ---------- aplicação ---------- */
  const VIEWS = { geral, resultado, centros, evolucao, posicao };
  /* v3.0.152: Book de Resultados no portal — mesma apresentação da Controladoria, montada só com os meses publicados */
  function dadosBook(P, mes) {
    const ms = P.meses.filter(m => m <= mes).slice(-12), bal = {};
    for (const m of ms) { const o = P.mov[m] || {}; if (Object.values(o).some(r => r[3] != null)) bal[m] = { id: m, nome: '', linhas: Object.entries(o).map(([k, r]) => [k, r[0] || 0, r[1] || 0, r[2] || 0, r[3] || 0]) }; }
    let cc = null;
    if (P.cc && P.cc.meses && P.cc.meses.length) { const lanc = [];
      for (const m of P.cc.meses) for (const k in (P.cc.dados[m] || {})) for (const conta in P.cc.dados[m][k]) { const v = P.cc.dados[m][k][conta]; if (v) lanc.push([m + '-01', conta, v >= 0 ? 0 : 1, Math.abs(v), '', k]); }
      cc = { meses: P.cc.meses, lanc, centros: Object.entries(P.cc.nomes || {}).filter(([k]) => k !== 'sem').map(([k, nome]) => ({ cc: k, nome })) }; }
    return { base: { contas: P.contas, meses: ms, balancetes: bal, razao: { arquivos: [] }, cc }, mov: P.mov, de: ms[0], ate: mes, cc: null, ccRot: '' };
  }
  const NOMES = { geral: 'Visão geral', resultado: 'Resultado', centros: 'Centros de custo', evolucao: 'Evolução', posicao: 'Posição patrimonial' };
  function iniciar() {
    const $ = id => document.getElementById(id), S = { mes: '', aba: 'geral', aberto: new Set(['3', '4']), foco: '', ccModo: 'mes', centro: '', ev: 'RES' }; let M = null, csrf = '';
    const get = async u => { const r = await fetch(u, { credentials: 'same-origin', cache: 'no-store' }); if (r.status === 401) { location.replace('/entrar?volta=' + encodeURIComponent('/portal')); throw new Error('login'); } const j = await r.json(); if (!r.ok) throw new Error(j.detail || 'Erro'); return j; };
    function desenha() {
      $('ptTabs').innerHTML = M.P.secoes.filter(k => VIEWS[k]).map(k => `<button type="button" data-aba="${k}" class="${k === S.aba ? 'on' : ''}">${NOMES[k]}</button>`).join('');
      $('ptMain').innerHTML = S.aba ? VIEWS[S.aba](M, S) : '<p class="pt-vazio">Use o botão Book de Resultados para ver a apresentação do mês.</p>'; liga();
      $('ptBook').hidden = !(window.CTBook && M.P.secoes.includes('book'));
    }
    function liga() {
      const q = (s, f) => document.querySelectorAll(s).forEach(f);
      q('[data-aba]', b => b.onclick = () => { S.aba = b.dataset.aba; desenha(); });
      q('[data-mes]', b => { const f = () => { S.mes = b.dataset.mes; $('ptMes').value = S.mes; desenha(); }; b.onclick = f; b.onkeydown = e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); f(); } }; });
      q('[data-abre]', b => b.onclick = () => { const p = b.dataset.abre, partes = p.split('.'); for (let i = 1; i <= partes.length; i++) S.aberto.add(partes.slice(0, i).join('.')); S.foco = p; S.aba = M.P.secoes.includes('resultado') ? 'resultado' : S.aba; desenha(); });
      q('tr[data-p]', tr => tr.onclick = e => { if (e.target.closest('button')) return; const p = tr.dataset.p; if (!M.filhosDe(p).length) return; S.aberto.has(p) ? S.aberto.delete(p) : S.aberto.add(p); desenha(); });
      q('[data-ev]', b => b.onclick = () => { S.ev = b.dataset.ev; if (M.P.secoes.includes('evolucao')) { S.aba = 'evolucao'; desenha(); } });
      q('[data-ccmodo]', b => b.onclick = () => { S.ccModo = b.dataset.ccmodo; desenha(); });
      q('[data-centro]', b => b.onclick = () => { S.centro = S.centro === b.dataset.centro ? '' : b.dataset.centro; desenha(); });
      const ev = $('ptEv'); if (ev) ev.onchange = () => { S.ev = ev.value; desenha(); };
    }
    async function carregar(c) {
      $('ptMain').innerHTML = '<p class="pt-load">Carregando…</p>';
      const P = await get('/api/portal/dados?c=' + encodeURIComponent(c)); $('ptEmp').textContent = P.empresa || 'Portal do gestor';
      if (P.vazio) { $('ptTabs').innerHTML = ''; $('ptMes').innerHTML = ''; $('ptMain').innerHTML = '<p class="pt-vazio">Seu escritório ainda não publicou os resultados desta empresa. Assim que publicar, eles aparecem aqui.</p>'; return; }
      M = modelo(P); S.mes = P.meses[P.meses.length - 1]; const vis = P.secoes.filter(k => VIEWS[k]); S.aba = vis.includes(S.aba) ? S.aba : (vis[0] || ''); S.centro = ''; S.ev = 'RES';
      $('ptMes').innerHTML = P.meses.slice().reverse().map(m => `<option value="${m}">${nomeMes(m)}</option>`).join(''); $('ptMes').value = S.mes; desenha();
    }
    (async () => {
      try { const s = await get('/api/portal/sessao'); csrf = s.csrf; const e = await get('/api/portal/empresas'); if (!e.empresas.length) { $('ptMain').innerHTML = '<p class="pt-vazio">Nenhuma empresa liberada para o seu acesso. Fale com o seu escritório.</p>'; return; }
        const url = new URLSearchParams(location.search).get('c'), c = e.empresas.some(x => x.id === url) ? url : e.empresas[0].id, sel = $('ptEmpSel');
        if (e.empresas.length > 1) { sel.hidden = false; sel.innerHTML = e.empresas.map(x => `<option value="${esc(x.id)}">${esc(x.nome)}</option>`).join(''); sel.value = c; sel.onchange = () => carregar(sel.value); }
        $('ptMes').onchange = () => { S.mes = $('ptMes').value; desenha(); }; $('ptPrint').onclick = () => print();
        $('ptBook').onclick = () => { try { window.CTBook.abrir({ D: dadosBook(M.P, S.mes), esc, nomeMes, empresa: M.P.empresa, cnpj: M.P.cnpj || '',
          money: c => (c / 100).toLocaleString('pt-BR', { minimumFractionDigits: 2, maximumFractionDigits: 2 }) }); } catch (err) { alert(err.message); } };
        $('ptSair').onclick = async () => { try { await fetch('/api/auth/sair', { method: 'POST', credentials: 'same-origin', headers: { 'x-dmf-csrf': csrf } }); } catch (_) {} location.replace('/entrar'); };
        await carregar(c);
      } catch (e) { if (e.message !== 'login') $('ptMain').innerHTML = '<p class="pt-vazio">' + esc(e.message) + '</p>'; }
    })();
  }
  if (typeof document !== 'undefined' && document.getElementById('ptMain')) iniciar();
  return { modelo, nomeMes, brl, curto, VIEWS };
});
