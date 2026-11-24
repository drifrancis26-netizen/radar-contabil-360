/* Saldovera v3.0.148 — Portal do gestor. Só leitura; valores em centavos inteiros.
   v3.0.160: filtro por centro de custo, composição dos saldos até a conta e lançamentos ao clicar (se liberados). */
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
    const chave = {}; for (const k of analit) chave[contas[k].c] = k;   // v3.0.160: classificação analítica -> conta (para abrir lançamentos)
    return { P, contas, meses, nome, agg, filhosDe, soma, receita, gasto, resultado, saldo, anterior, cc, gastosCC, contasCC, val, nomeCl, chave };
  }

  /* v3.0.160: recorte por centro de custo — receitas e custos passam a ser os lançados no centro (Razão por centro de custo);
     contas patrimoniais (caixa, posição) continuam as da empresa toda. Meses sem Razão por centro ficam sem resultado ("—"). */
  function filtrado(P, k) {
    if (!k || !P.cc || !P.cc.meses) return P;
    const res = c => P.contas[c] && /^[34]/.test(P.contas[c].c || ''), mov = {};
    for (const m of P.meses) { const o = mov[m] = {};
      for (const c in (P.mov[m] || {})) if (!res(c)) o[c] = P.mov[m][c];
      if (!P.cc.meses.includes(m)) continue;
      const d = ((P.cc.dados[m] || {})[k]) || {};
      for (const c in d) if (res(c) && d[c]) o[c] = [null, d[c] > 0 ? d[c] : 0, d[c] < 0 ? -d[c] : 0, null]; }
    const dados = {}; for (const m in P.cc.dados) if (P.cc.dados[m][k]) dados[m] = { [k]: P.cc.dados[m][k] };
    return Object.assign({}, P, { mov, ccSel: k, ccNome: P.cc.nomes[k] || k, cc: Object.assign({}, P.cc, { dados }) });
  }
  /* árvore de saldos (contas 1 e 2) pela classificação: prefixo -> saldo no mês; folhas = contas analíticas */
  function arvoreSaldos(M) {
    const ag = {}, fil = {}, folha = {};
    for (const k in M.contas) { const c = M.contas[k]; if (!c.a || !/^[12]/.test(c.c || '')) continue; const ps = c.c.split('.');
      for (let i = 1; i <= ps.length; i++) { const p = ps.slice(0, i).join('.');
        for (const m of M.meses) { const r = (M.P.mov[m] || {})[k]; if (!r || r[3] == null) continue; (ag[p] = ag[p] || {})[m] = ((ag[p] || {})[m] || 0) + r[3]; }
        if (i > 1) (fil[ps.slice(0, i - 1).join('.')] = fil[ps.slice(0, i - 1).join('.')] || new Set()).add(p); }
      folha[c.c] = k; }
    const ord = a => [...a].sort((x, y) => x.localeCompare(y, 'pt-BR', { numeric: true }));
    return { ag, filhos: p => ord(fil[p] || []).filter(x => ag[x]), folha };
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
      let h = `<tr class="x n${Math.min(nivel, 2)}${S.foco === p ? ' on' : ''}" data-p="${p}"><th style="padding-left:${10 + nivel * 16}px"><span class="tg">${temF ? (aberto ? '▾' : '▸') : ''}</span>${esc(M.nome(p))}</th>${vs.map(td).join('')}${td(ac)}<td class="pt-acts">${!temF && S.lanc && M.chave[p] ? `<button type="button" class="pt-chip" data-lc="${esc(M.chave[p])}">Lançamentos</button>` : ''}<button type="button" class="pt-chip" data-ev="${p}">Evolução</button></td></tr>`;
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
        <div class="pt-bars">${top.map(([c, v]) => `<${S.lanc && per.length === 1 ? `button type="button" data-lc="${esc(c)}" data-lccc="${esc(k)}"` : 'div'} class="pt-row"><span class="pt-nm">${esc(M.contas[c].n)}</span><span class="pt-trk"><i style="width:${Math.max(2, v / (top[0][1] || 1) * 100).toFixed(1)}%"></i></span><span class="pt-v">${curto(v)}</span><span class="pt-p">${(v / totC * 100).toFixed(0)}%</span></${S.lanc && per.length === 1 ? 'button' : 'div'}>`).join('')}</div>${S.lanc && per.length === 1 ? '<p class="pt-dica">Clique numa conta para ver os lançamentos deste centro.</p>' : ''}</div></section>`; })() : '';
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
    // v3.0.160: composição dos saldos — árvore completa até a conta analítica (ex.: cada conta do imobilizado e da depreciação)
    const T = arvoreSaldos(M), a = M.anterior(m), sg = p => p.charAt(0) === '2' ? -1 : 1;
    const nomeP = p => M.nomeCl[p] || (T.folha[p] ? M.contas[T.folha[p]].n : p);
    const td = v => `<td class="${v < 0 ? 'neg' : ''}">${v == null ? '—' : brl(v)}</td>`;
    const linhaDe = (p, n) => { const fs = T.filhos(p), ab = S.abertoP.has(p), v = (T.ag[p] || {})[m], va = a ? (T.ag[p] || {})[a] : null;
      if (v == null && va == null) return ''; if (!v && !va && !S.zerP) return '';
      const k = !fs.length ? T.folha[p] : '', dv = v != null && va != null ? (v - va) * sg(p) : null;
      let h = `<tr class="x n${Math.min(n, 2)}" data-pp="${esc(p)}"><th style="padding-left:${10 + n * 16}px"><span class="tg">${fs.length ? (ab ? '▾' : '▸') : ''}</span>${esc(nomeP(p))}${nomeP(p) !== p ? `<small class="pt-cl">${esc(p)}</small>` : ''}</th>${a ? td(va == null ? null : va * sg(p)) : ''}${td(v == null ? null : v * sg(p))}${a ? td(dv) : ''}<td class="pt-acts">${k && S.lanc ? `<button type="button" class="pt-chip" data-lc="${esc(k)}" data-lcac="1">Composição</button>` : ''}</td></tr>`;
      if (ab) for (const f of fs) h += linhaDe(f, n + 1); return h; };
    const corpo = ['1', '2'].filter(p => T.ag[p]).map(p => linhaDe(p, 0)).join('');
    return `<h2>Posição patrimonial</h2><p class="sub">Saldos no fim de ${nomeMes(m)}${a ? ', comparados a ' + nomeMes(a) : ''}. Clique num grupo para abrir até as contas${S.lanc ? '; em cada conta, “Composição” mostra os lançamentos que formam o saldo' : ''}.</p><div class="pt-kpis">${cx == null ? '' : `<div class="pt-kpi"><small>Caixa e bancos</small><b>${curto(cx)}</b></div>`}${ac != null && pc ? `<div class="pt-kpi"><small>Liquidez corrente</small><b>${(ac / pc).toLocaleString('pt-BR', { maximumFractionDigits: 2 })}</b><span>ativo circulante ÷ passivo circulante</span></div>` : ''}</div>
      <section class="pt-card"><header><h3>Resumo</h3><small>${nomeMes(m)}</small></header><div class="pt-scroll"><table class="pt-t"><tbody>${g.filter(x => x[1] != null && x[1] !== 0).map(([n, v, s]) => `<tr><th>${n}</th><td>${brl(v * s)}</td></tr>`).join('')}</tbody></table></div></section>
      <section class="pt-card"><header><h3>Composição dos saldos</h3><span><button type="button" class="pt-chip" data-ptudo="1">Abrir tudo</button> <button type="button" class="pt-chip" data-ptudo="0">Recolher</button></span><label class="pt-ck"><input type="checkbox" id="ptZerP"${S.zerP ? ' checked' : ''}> mostrar contas zeradas</label></header><div class="pt-scroll"><table class="pt-t"><thead><tr><th>Conta</th>${a ? `<th>${nomeMes(a)}</th>` : ''}<th>${nomeMes(m)}</th>${a ? '<th>Variação</th>' : ''}<th></th></tr></thead><tbody>${corpo}</tbody></table></div>
      <p class="pt-dica">Passivo e patrimônio líquido aparecem positivos; contas redutoras (ex.: depreciação acumulada) aparecem negativas.</p></section>`;
  }

  /* v3.0.160: composição de uma conta — lançamentos do Razão dos meses publicados (só se o escritório liberou) */
  function dialogoLanc(r, S, acum) {
    const q = (S.lcBusca || '').trim().toUpperCase(), ls = q ? r.lanc.filter(l => (l[3] + ' ' + l[4] + ' ' + l[0]).toUpperCase().includes(q)) : r.lanc;
    const dt = d => d ? d.slice(8, 10) + '/' + d.slice(5, 7) + '/' + d.slice(0, 4) : '', md = r.meses.length > 1 ? nomeMes(r.meses[0]) + ' a ' + nomeMes(r.meses[r.meses.length - 1]) : nomeMes(r.meses[0]);
    const k = (t, v) => `<div class="pt-kpi"><small>${t}</small><b>${v == null ? '—' : brl(v)}</b></div>`;
    return `<header class="pt-dh"><div><small>${esc(r.classificacao)} · ${esc(r.origem)}${S.cc ? ' · ' + esc(S.ccNome) : ''}</small><h3>${esc(r.nome)}</h3><p>${md}</p></div><button type="button" class="pt-x" data-fecha aria-label="Fechar">×</button></header>
      <div class="pt-chips"><button type="button" class="pt-chip${acum ? '' : ' on'}" data-lcm="0">Só ${nomeMes(S.mes)}</button><button type="button" class="pt-chip${acum ? ' on' : ''}" data-lcm="1">Acumulado até ${nomeMes(S.mes)}</button><input type="search" id="ptLcQ" placeholder="Buscar no histórico" value="${esc(S.lcBusca || '')}"></div>
      <div class="pt-kpis">${r.saldo_anterior == null ? '' : k('Saldo anterior', r.saldo_anterior)}${k('Débitos', r.debitos)}${k('Créditos', r.creditos)}${r.saldo_final == null ? '' : k('Saldo final', r.saldo_final)}</div>
      <div class="pt-scroll pt-lc"><table class="pt-t"><thead><tr><th>Data</th><th>Histórico</th>${S.cc ? '' : '<th>Contrapartida</th>'}<th>Débito</th><th>Crédito</th></tr></thead><tbody>
      ${ls.length ? ls.map(l => `<tr><td class="pt-dt">${dt(l[0])}</td><th>${esc(l[3])}</th>${S.cc ? '' : `<td class="pt-cp">${esc(l[4])}</td>`}<td>${l[1] === 'D' ? brl(l[2]) : ''}</td><td>${l[1] === 'C' ? brl(l[2]) : ''}</td></tr>`).join('') : `<tr><td colspan="5" class="pt-vazio">${r.total ? 'Nenhum lançamento com esse texto.' : 'Sem lançamentos do Razão neste período. O saldo pode vir só do Balancete.'}</td></tr>`}</tbody></table></div>
      <p class="pt-dica">${r.total} lançamento${r.total === 1 ? '' : 's'}${r.truncado ? ` · mostrando os ${r.lanc.length} mais recentes` : ''}. Fonte: ${esc(r.origem)} do sistema contábil, só meses publicados pelo escritório.</p>`;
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
    const $ = id => document.getElementById(id), S = { mes: '', aba: 'geral', aberto: new Set(['3', '4']), abertoP: new Set(['1', '2', '1.1', '1.2', '2.1', '2.2', '2.3']), zerP: false, foco: '', ccModo: 'mes', centro: '', ev: 'RES', cc: '', ccNome: '', lanc: false, lcBusca: '' }; let M = null, P0 = null, csrf = '', cid = '';
    const get = async u => { const r = await fetch(u, { credentials: 'same-origin', cache: 'no-store' }); if (r.status === 401) { location.replace('/entrar?volta=' + encodeURIComponent('/portal')); throw new Error('login'); } const j = await r.json(); if (!r.ok) throw new Error(j.detail || 'Erro'); return j; };
    function desenha() {
      $('ptTabs').innerHTML = M.P.secoes.filter(k => VIEWS[k]).map(k => `<button type="button" data-aba="${k}" class="${k === S.aba ? 'on' : ''}">${NOMES[k]}</button>`).join('');
      const faixa = S.cc ? `<div class="pt-filtro"><b>Centro de custo: ${esc(S.ccNome)}</b> Receitas e custos lançados neste centro (Razão por centro de custo). Caixa e posição patrimonial são da empresa toda. <button type="button" class="pt-chip" data-semcc>Ver empresa toda</button></div>` : '';
      $('ptMain').innerHTML = faixa + (S.aba ? VIEWS[S.aba](M, S) : '<p class="pt-vazio">Use o botão Book de Resultados para ver a apresentação do mês.</p>'); liga();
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
      q('tr[data-pp]', tr => tr.onclick = e => { if (e.target.closest('button')) return; const p = tr.dataset.pp; S.abertoP.has(p) ? S.abertoP.delete(p) : S.abertoP.add(p); desenha(); });
      q('[data-ptudo]', b => b.onclick = () => { S.abertoP = new Set(b.dataset.ptudo === '1' ? Object.keys(arvoreSaldos(M).ag) : ['1', '2']); desenha(); });
      const zp = $('ptZerP'); if (zp) zp.onchange = () => { S.zerP = zp.checked; desenha(); };
      q('[data-semcc]', b => b.onclick = () => troca(''));
      q('[data-lc]', b => b.onclick = e => { e.stopPropagation(); abreLanc(b.dataset.lc, b.dataset.lcac === '1', b.dataset.lccc || S.cc); });
    }
    function troca(k) { S.cc = k; S.ccNome = k ? ((P0.cc.nomes || {})[k] || k) : ''; M = modelo(filtrado(P0, k)); S.centro = k; if ($('ptCC')) $('ptCC').value = k; desenha(); }
    let dlg = null, ultLc = null;
    async function abreLanc(conta, acum, cc) {
      if (!dlg) { dlg = document.createElement('dialog'); dlg.className = 'pt-dlg'; document.body.appendChild(dlg);
        dlg.addEventListener('click', e => { if (e.target === dlg || e.target.closest('[data-fecha]')) dlg.close(); const b = e.target.closest('[data-lcm]'); if (b) abreLanc(ultLc.conta, b.dataset.lcm === '1', ultLc.cc); }); }
      ultLc = { conta, cc: cc || '' }; S.lcBusca = '';
      dlg.innerHTML = '<p class="pt-load">Carregando lançamentos…</p>'; if (!dlg.open) dlg.showModal();
      try { const r = await get('/api/portal/lancamentos?c=' + encodeURIComponent(cid) + '&conta=' + encodeURIComponent(conta) + '&mes=' + encodeURIComponent(S.mes) + (acum ? '&acumulado=1' : '') + (cc ? '&cc=' + encodeURIComponent(cc) : ''));
        const S2 = Object.assign({}, S, { cc: cc || '', ccNome: cc ? ((P0.cc.nomes || {})[cc] || cc) : '' });
        const pinta = () => { dlg.innerHTML = dialogoLanc(r, S2, acum); const i = dlg.querySelector('#ptLcQ'); if (i) i.oninput = () => { S2.lcBusca = i.value; const pos = i.selectionStart; pinta(); const j = dlg.querySelector('#ptLcQ'); j.focus(); j.setSelectionRange(pos, pos); }; };
        pinta();
      } catch (e) { if (e.message !== 'login') dlg.innerHTML = `<header class="pt-dh"><h3>Lançamentos</h3><button type="button" class="pt-x" data-fecha aria-label="Fechar">×</button></header><p class="pt-vazio">${esc(e.message)}</p>`; }
    }
    async function carregar(c) {
      $('ptMain').innerHTML = '<p class="pt-load">Carregando…</p>';
      const P = await get('/api/portal/dados?c=' + encodeURIComponent(c)); $('ptEmp').textContent = P.empresa || 'Portal do gestor';
      if (P.vazio) { $('ptTabs').innerHTML = ''; $('ptMes').innerHTML = ''; $('ptMain').innerHTML = '<p class="pt-vazio">Seu escritório ainda não publicou os resultados desta empresa. Assim que publicar, eles aparecem aqui.</p>'; return; }
      P0 = P; cid = c; S.lanc = (P.secoes || []).includes('lancamentos');
      const ccs = P.cc && P.cc.meses && P.cc.meses.length ? Object.entries(P.cc.nomes || {}).sort((a, b) => (a[0] === 'sem') - (b[0] === 'sem') || a[1].localeCompare(b[1], 'pt-BR')) : [], sc = $('ptCC');
      if (sc) { sc.closest('label').hidden = !ccs.length; sc.innerHTML = '<option value="">Empresa toda</option>' + ccs.map(([k, n]) => `<option value="${esc(k)}">${esc(n)}</option>`).join(''); sc.value = ''; sc.onchange = () => troca(sc.value); }
      S.cc = ''; S.ccNome = ''; M = modelo(P); S.mes = P.meses[P.meses.length - 1]; const vis = P.secoes.filter(k => VIEWS[k]); S.aba = vis.includes(S.aba) ? S.aba : (vis[0] || ''); S.centro = ''; S.ev = 'RES';
      $('ptMes').innerHTML = P.meses.slice().reverse().map(m => `<option value="${m}">${nomeMes(m)}</option>`).join(''); $('ptMes').value = S.mes; desenha();
    }
    (async () => {
      try { const s = await get('/api/portal/sessao'); csrf = s.csrf; const e = await get('/api/portal/empresas'); if (!e.empresas.length) { $('ptMain').innerHTML = '<p class="pt-vazio">Nenhuma empresa liberada para o seu acesso. Fale com o seu escritório.</p>'; return; }
        const url = new URLSearchParams(location.search).get('c'), c = e.empresas.some(x => x.id === url) ? url : e.empresas[0].id, sel = $('ptEmpSel');
        if (e.empresas.length > 1) { sel.hidden = false; sel.innerHTML = e.empresas.map(x => `<option value="${esc(x.id)}">${esc(x.nome)}</option>`).join(''); sel.value = c; sel.onchange = () => carregar(sel.value); }
        $('ptMes').onchange = () => { S.mes = $('ptMes').value; desenha(); }; $('ptPrint').onclick = () => print();
        $('ptBook').onclick = () => { try { const D = dadosBook(M.P, S.mes); D.ccRot = S.cc ? S.ccNome : ''; window.CTBook.abrir({ D, esc, nomeMes, empresa: M.P.empresa, cnpj: M.P.cnpj || '',
          money: c => (c / 100).toLocaleString('pt-BR', { minimumFractionDigits: 2, maximumFractionDigits: 2 }) }); } catch (err) { alert(err.message); } };
        $('ptSair').onclick = async () => { try { await fetch('/api/auth/sair', { method: 'POST', credentials: 'same-origin', headers: { 'x-dmf-csrf': csrf } }); } catch (_) {} location.replace('/entrar'); };
        await carregar(c);
      } catch (e) { if (e.message !== 'login') $('ptMain').innerHTML = '<p class="pt-vazio">' + esc(e.message) + '</p>'; }
    })();
  }
  if (typeof document !== 'undefined' && document.getElementById('ptMain')) iniciar();
  return { modelo, filtrado, nomeMes, brl, curto, VIEWS };
});
