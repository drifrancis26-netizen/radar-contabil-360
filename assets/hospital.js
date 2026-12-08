/* Saldovera v3.0.30 — Controladoria hospitalar (Rede Longevus · Hospital Casa de Retiro São Francisco).
   Dados: pacote do hospital gravado no banco pelo servidor (hospital_v330.py). Valores em centavos.
   Regras: ausência de dado nunca vira zero; fontes não se somam; nada é lançado no MV ou no sistema contábil. */
(function () {
  'use strict';
  const $ = id => document.getElementById(id);
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const enc = encodeURIComponent;
  const S = { csrf: '', cid: '', D: null, ST: {}, pac: null, view: 'visao', ui: {} };
  const fmt = c => c == null ? '—' : (c < 0 ? '−' : '') + (Math.abs(c) / 100).toLocaleString('pt-BR', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  const brl = c => c == null ? '—' : (c < 0 ? '−' : '') + 'R$ ' + fmt(Math.abs(c));
  const kbrl = c => { if (c == null) return '—'; const a = Math.abs(c) / 100, s = c < 0 ? '−' : ''; return a >= 1e6 ? s + 'R$ ' + (a / 1e6).toLocaleString('pt-BR', { maximumFractionDigits: 2 }) + ' mi' : a >= 1e4 ? s + 'R$ ' + (a / 1e3).toLocaleString('pt-BR', { maximumFractionDigits: 1 }) + ' mil' : s + 'R$ ' + fmt(Math.abs(c)); };
  const sg = c => c == null ? '—' : `<span class="${c < 0 ? 'neg' : c > 0 ? 'pos' : 'muted'}">${c > 0 ? '+' : ''}${fmt(c)}</span>`;
  const dt = s => s ? s.slice(0, 10).split('-').reverse().join('/') : '';
  const sum = (a, f) => a.reduce((s, x) => s + f(x), 0);
  const MES = { '2026-08': 'Agosto/2026', '2026-09': 'Setembro/2026', '2026-10': 'Outubro/2026' };
  const plur = (n, a, b) => `${Number(n).toLocaleString('pt-BR')} ${n === 1 ? a : b}`;
  const toast = (m, e) => { if (window.SVToast) { window.SVToast(m, e ? 'erro' : 'ok'); return; } const t = $('toast'); if (!t) return; t.textContent = m; t.className = 'toast' + (e ? ' err' : ''); t.setAttribute('role', e ? 'alert' : 'status'); t.hidden = false; t.onclick = () => { t.hidden = true; }; };

  async function api(path, opts = {}) {
    const headers = { ...(opts.headers || {}) };
    if (opts.method && opts.method !== 'GET') headers['x-dmf-csrf'] = S.csrf;
    if (opts.json !== undefined) { headers['content-type'] = 'application/json'; opts = { ...opts, body: JSON.stringify(opts.json) }; }
    const r = await fetch(path, { credentials: 'same-origin', cache: 'no-store', ...opts, headers });
    const b = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(typeof b.detail === 'string' ? b.detail : 'Não foi possível concluir a operação');
    return b;
  }
  const est = k => (S.ST[k] || {}).valor;
  async function salvar(k, v) {
    const st = $('saveSt'); if (st) st.textContent = 'Salvando…';
    try { const r = await api('/api/v330/company/' + enc(S.cid) + '/hospital/estado', { method: 'POST', json: { chave: k, valor: v } });
      S.ST[k] = { valor: v, em: r.em, por: r.por };
      if (st) st.textContent = 'Salvo às ' + new Date().toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit' });
      paintTabs(); }
    catch (e) { if (st) st.textContent = 'Não salvo — tente de novo'; toast(e.message, true); }
  }

  /* ------------------------------------------------------------ gráficos (SVG, com dica ao passar o mouse) */
  const tip = $('tip');
  document.addEventListener('mousemove', e => {
    const t = e.target.closest && e.target.closest('[data-tip]');
    if (!t) { tip.hidden = true; return; }
    tip.innerHTML = t.dataset.tip; tip.hidden = false;
    const w = tip.offsetWidth, h = tip.offsetHeight;
    tip.style.left = Math.min(innerWidth - w - 8, e.clientX + 14) + 'px'; tip.style.top = Math.max(8, e.clientY - h - 12) + 'px';
  });
  document.addEventListener('scroll', () => { tip.hidden = true; }, true);
  const nice = v => { if (v <= 0) return 1; const p = Math.pow(10, Math.floor(Math.log10(v))); const n = v / p; return (n <= 1 ? 1 : n <= 2 ? 2 : n <= 2.5 ? 2.5 : n <= 5 ? 5 : 10) * p; };
  const axisK = c => { const a = Math.abs(c) / 100; return a >= 1e6 ? (a / 1e6).toLocaleString('pt-BR', { maximumFractionDigits: 1 }) + ' mi' : a >= 1e3 ? (a / 1e3).toLocaleString('pt-BR', { maximumFractionDigits: 0 }) + ' mil' : a.toLocaleString('pt-BR', { maximumFractionDigits: 0 }); };

  // barras horizontais, uma série: [{label, v, tip, key}]
  function hbars(items, { click, max, w = 560 } = {}) {
    if (!items.length) return '<p class="muted">Sem dados.</p>';
    const rowH = 26, lw = 190, vw = 92, top = 4, H = top + items.length * rowH;
    const mx = max || Math.max(...items.map(i => Math.abs(i.v))) || 1, bw = w - lw - vw - 8;
    const titulo = 'Gráfico de barras: ' + items.map(i => `${i.label}: ${kbrl(i.v)}`).join('; ');
    return `<div class="hp-chart"><svg viewBox="0 0 ${w} ${H}" role="img" aria-label="${esc(titulo)}"><title>${esc(titulo)}</title>${items.map((it, i) => {
      const y = top + i * rowH, len = Math.max(2, Math.abs(it.v) / mx * bw);
      const lab = it.label.length > 25 ? it.label.slice(0, 24) + '…' : it.label;
      return `<g${click ? ` data-k="${esc(it.key ?? i)}" style="cursor:pointer" tabindex="0" role="button" aria-label="${esc(it.label + ': ' + brl(it.v))}"` : ''}><text class="lbl" x="${lw - 8}" y="${y + 16}" text-anchor="end">${esc(lab)}</text>
        <rect class="hit" x="0" y="${y}" width="${w}" height="${rowH}" data-tip="${esc(it.tip || `<b>${esc(it.label)}</b><br>${brl(it.v)}`)}"></rect>
        <rect class="bar" x="${lw}" y="${y + 6}" width="${len}" height="14" rx="4" fill="${it.color || 'var(--hp-s1)'}" pointer-events="none"></rect>
        <text class="val" x="${lw + len + 6}" y="${y + 17}" pointer-events="none">${esc(kbrl(it.v))}</text></g>`; }).join('')}</svg></div>` + tabDados(items.map(it => `<tr><td>${esc(it.label)}</td><td class="n">${esc(brl(it.v))}</td></tr>`).join(''));
  }
  // colunas agrupadas: cats = [{label, vals:[v1,v2|null]}], series=[{name,color}]
  function cols(cats, series, { w = 560, h = 230 } = {}) {
    const L = 52, B = 26, T = 10, R = 6, ph = h - B - T, pw = w - L - R;
    const mx = nice(Math.max(1, ...cats.flatMap(c => c.vals.filter(v => v != null))));
    const gw = pw / cats.length, bw = Math.min(34, (gw - 18) / series.length);
    let g = ''; for (let i = 0; i <= 4; i++) { const v = mx * i / 4, y = T + ph - ph * i / 4; g += `<line class="grid" x1="${L}" x2="${w - R}" y1="${y}" y2="${y}"/><text x="${L - 6}" y="${y + 4}" text-anchor="end">${axisK(v)}</text>`; }
    const bars = cats.map((c, i) => { const x0 = L + gw * i + (gw - bw * series.length - 2 * (series.length - 1)) / 2;
      return c.vals.map((v, j) => { const x = x0 + j * (bw + 2);
        if (v == null) return `<text x="${x + bw / 2}" y="${T + ph - 4}" text-anchor="middle" style="font-size:9px">s/ dado</text>`;
        const bh = Math.max(1, v / mx * ph), y = T + ph - bh;
        return `<path d="M${x},${T + ph}V${y + 4}q0,-4 4,-4h${bw - 8}q4,0 4,4V${T + ph}z" fill="${series[j].color}" data-tip="${esc(`<b>${esc(series[j].name)}</b> · ${esc(c.label)}<br>${brl(v)}`)}"></path>`; }).join('')
        + `<text x="${L + gw * i + gw / 2}" y="${h - 8}" text-anchor="middle" class="lbl">${esc(c.label)}</text>`; }).join('');
    const titulo = 'Gráfico de colunas: ' + cats.map((c, i) => `${c.label}: ${c.vals.map((v, j) => `${series[j].name} ${v == null ? 'sem dado' : brl(v)}`).join(', ')}`).join('; ');
    return legend(series) + `<div class="hp-chart"><svg viewBox="0 0 ${w} ${h}" role="img" aria-label="${esc(titulo)}"><title>${esc(titulo)}</title>${g}${bars}</svg></div>`
      + `<details class="hp-dados"><summary>Ver os valores em tabela</summary><table class="hp-t"><thead><tr><th></th>${series.map(s => `<th class="n">${esc(s.name)}</th>`).join('')}</tr></thead><tbody>${cats.map(c => `<tr><td>${esc(c.label)}</td>${c.vals.map(v => `<td class="n">${v == null ? '—' : esc(brl(v))}</td>`).join('')}</tr>`).join('')}</tbody></table></details>`;
  }
  const legend = series => `<div class="hp-legend">${series.map(s => `<span><i style="background:${s.color}"></i>${esc(s.name)}</span>`).join('')}</div>`;
  const tabDados = (linhas) => `<details class="hp-dados"><summary>Ver os valores em tabela</summary><table class="hp-t"><thead><tr><th>Item</th><th class="n">Valor</th></tr></thead><tbody>${linhas}</tbody></table></details>`;
  // linhas (saldo diário): xs = datas ISO, series=[{name,color,vals}]
  function lines(xs, series, { w = 560, h = 230 } = {}) {
    const L = 52, B = 26, T = 10, R = 8, ph = h - B - T, pw = w - L - R;
    const all = series.flatMap(s => s.vals.filter(v => v != null)); const mn = Math.min(0, ...all), mx0 = Math.max(...all);
    const mx = nice(mx0 - mn) + mn; const X = i => L + (xs.length < 2 ? 0 : pw * i / (xs.length - 1)), Y = v => T + ph - (v - mn) / (mx - mn) * ph;
    let g = ''; for (let i = 0; i <= 4; i++) { const v = mn + (mx - mn) * i / 4; g += `<line class="grid" x1="${L}" x2="${w - R}" y1="${Y(v)}" y2="${Y(v)}"/><text x="${L - 6}" y="${Y(v) + 4}" text-anchor="end">${axisK(v)}</text>`; }
    const ticks = xs.map((d, i) => (d.endsWith('-01') || i === xs.length - 1) ? `<text x="${X(i)}" y="${h - 8}" text-anchor="middle" class="lbl">${dt(d).slice(0, 5)}</text>` : '').join('');
    const paths = series.map(s => { let d = '', on = false; s.vals.forEach((v, i) => { if (v == null) { on = false; return; } d += (on ? 'L' : 'M') + X(i).toFixed(1) + ',' + Y(v).toFixed(1); on = true; });
      return `<path d="${d}" fill="none" stroke="${s.color}" stroke-width="2" stroke-linejoin="round"/>`; }).join('');
    const hits = xs.map((d, i) => `<rect class="hit" x="${X(i) - pw / xs.length / 2}" y="${T}" width="${pw / xs.length}" height="${ph}" data-tip="${esc(`<b>${dt(d)}</b><br>` + series.map(s => `${esc(s.name)}: ${s.vals[i] == null ? '—' : brl(s.vals[i])}`).join('<br>'))}"/>`).join('');
    const titulo = 'Gráfico de linhas: ' + series.map(s => `${s.name} (de ${brl(s.vals.find(v => v != null))} a ${brl([...s.vals].reverse().find(v => v != null))})`).join('; ');
    return legend(series) + `<div class="hp-chart"><svg viewBox="0 0 ${w} ${h}" role="img" aria-label="${esc(titulo)}"><title>${esc(titulo)}</title>${g}${ticks}${paths}${hits}</svg></div>`
      + `<details class="hp-dados"><summary>Ver os valores em tabela</summary><table class="hp-t"><thead><tr><th>Data</th>${series.map(s => `<th class="n">${esc(s.name)}</th>`).join('')}</tr></thead><tbody>${xs.map((d, i) => `<tr><td>${dt(d)}</td>${series.map(s => `<td class="n">${s.vals[i] == null ? '—' : esc(brl(s.vals[i]))}</td>`).join('')}</tr>`).join('')}</tbody></table></details>`;
  }
  const card = (t, sub, body) => `<section class="hp-card"><h3>${esc(t)}</h3><p class="sub">${sub}</p>${body}</section>`;
  const kpi = (l, v, s, go, cls = '') => go ? `<button type="button" class="hp-kpi ${cls}" data-go="${go}"><span class="l">${esc(l)}</span><span class="v">${v}</span><span class="s">${s}</span></button>`
    : `<div class="hp-kpi ${cls}"><span class="l">${esc(l)}</span><span class="v">${v}</span><span class="s">${s}</span></div>`;
  const tag = (t, c = '') => `<span class="hp-tag ${c}">${esc(t)}</span>`;

  /* ------------------------------------------------------------ cálculos */
  function bancos() {
    const out = {}; const D = S.D;
    for (const k of ['2026-08', '2026-09', '2026-10']) {
      const m = D['bank_mv_' + k]?.rows || [], i = D['bank_itau_' + k]?.rows;
      const f = (r, p) => sum(r.filter(x => p(x[3])), x => Math.abs(x[3]));
      out[k] = { mvN: m.length, mvIn: f(m, v => v > 0), mvOut: f(m, v => v < 0), it: !!i, itN: i ? i.length : 0, itIn: i ? f(i, v => v > 0) : null, itOut: i ? f(i, v => v < 0) : null };
    }
    return out;
  }
  const mvSaldo = k => { const s = S.D.bank_mv_saldos?.saldos || {}; const ds = Object.keys(s).filter(d => d.startsWith(k)).sort(); return ds.length ? s[ds[ds.length - 1]] : null; };
  const itSaldo = k => { const s = S.D['bank_itau_' + k]?.saldos || {}; const ds = Object.keys(s).sort(); return ds.length ? s[ds[ds.length - 1]] : null; };

  // posição do contas a pagar numa data de corte, a partir dos títulos (vencimentos 01/08–31/10)
  const T = () => (S.D.ap_titulos?.rows || []).map(r => ({ sup: r[0], forn: r[1], doc: r[2], parc: r[3], em: r[4], venc: r[5], sit: r[6], bruto: r[7], devido: r[8], pago: r[9], dev: r[10], dtp: r[11], baixas: r[12] || [], fonte: r[13] }));
  function aberto(t, D) {
    if (t.em > D || t.sit === 'Prev') return 0;
    const base = t.pago - sum(t.baixas, b => b[1]);
    let depois = 0; [[t.dtp, base], ...t.baixas].forEach(([d, v]) => { if (v && !(d && d <= D)) depois += v; });
    if (t.sit === 'Quit' && depois === 0) return 0;
    return t.devido + depois;
  }
  const dias = (a, b) => Math.round((Date.parse(b) - Date.parse(a)) / 864e5);
  function posicao(D) {
    const ts = T().map(t => ({ ...t, ab: aberto(t, D) })).filter(t => t.ab > 0);
    const contaDe = {}; (S.D['ap_posicao_2026-08']?.rows || []).forEach(r => { contaDe[r[3]] = contaDe[r[3]] || r[1] + ' ' + r[2]; });
    const forn = {};
    ts.forEach(t => { const f = forn[t.sup] = forn[t.sup] || { sup: t.sup, nome: t.forn, ab: 0, venc: 0, avenc: 0, n: 0, ts: [], conta: contaDe[t.sup] || '' };
      f.ab += t.ab; f.n++; f.ts.push(t); if (t.venc <= D) f.venc += t.ab; else f.avenc += t.ab; });
    const fx = { 'A vencer': 0, '1–30 dias': 0, '31–60 dias': 0, 'Mais de 60 dias': 0 };
    ts.forEach(t => { const d = dias(t.venc, D); fx[d <= 0 ? 'A vencer' : d <= 30 ? '1–30 dias' : d <= 60 ? '31–60 dias' : 'Mais de 60 dias'] += t.ab; });
    return { D, ts, forn: Object.values(forn).sort((a, b) => b.ab - a.ab), total: sum(ts, t => t.ab), vencido: sum(ts.filter(t => t.venc <= D), t => t.ab), fx };
  }
  const oficial = () => S.D['ap_posicao_2026-08'];
  const estq = () => (S.D['estoque_2026-08']?.rows || []).map(r => ({ esp: r[0], especie: r[1], classe: r[2], sub: r[3], cod: r[4], desc: r[5], qtd: r[6], vu: r[7], valor: r[8] }));
  const PATRIM = new Set([3, 17, 32, 34]);
  const tratativas = () => (S.D.tratativas?.itens || []).map(t => ({ ...t, ...(est('trat_' + t.id) || {}) }));
  const abertas = () => tratativas().filter(t => !/conclu/i.test(t.status)).length;

  /* ------------------------------------------------------------ visões */
  const VIEWS = [['visao', 'Visão geral'], ['posicao', 'Fornecedores por data de corte'], ['estoque', 'Posição de estoque'], ['bancos', 'Bancos Itaú × MV'],
    ['confronto', 'Confronto de saldos'], ['lote21', 'Lote 21'], ['pagar', 'Contas a pagar'], ['custos', 'Custos e setores'],
    ['docs', 'Documentos e tratativas'], ['fechamento', 'Fechamento'], ['solicitar', 'Dados a solicitar']];

  function vVisao() {
    const D = S.D, l = D.lote21, bs = bancos(), p8 = posicao('2026-08-31'), of = oficial(), e = estq();
    const eTot = sum(e, x => x.valor), balEst = (D['confronto_2026-08'].contas.find(c => c[0] === 'estoq') || [])[3];
    const dS = mvSaldo('2026-09') - itSaldo('2026-09');
    const top = p8.forn.slice(0, 8).map(f => ({ label: f.nome, v: f.ab, key: f.sup, tip: `<b>${esc(f.nome)}</b><br>Em aberto em 31/08: ${brl(f.ab)}<br>Vencido: ${brl(f.venc)} · a vencer: ${brl(f.avenc)}<br>${plur(f.n, 'título', 'títulos')}` }));
    const S1 = { name: 'Itaú (extrato do banco)', color: 'var(--hp-s1)' }, S2 = { name: 'MV (extrato do sistema)', color: 'var(--hp-s2)' };
    return `<div class="hp-aviso">${esc(D.meta.aviso)}</div>
    <div class="hp-kpis">
      ${kpi('Diferença D–C do balancete (ago)', brl(l.diferenca_balancete), '12 movimentos do lote 21 · com a T.I.', 'lote21', 'hl')}
      ${kpi('Fornecedores em aberto em 31/08', kbrl(p8.total), `reconstituído · ${plur(p8.forn.length, 'fornecedor', 'fornecedores')} · oficial (venc. ago) ${kbrl(of.geral[3])}`, 'posicao')}
      ${kpi('Estoque em 31/08 (MV)', kbrl(eTot), `balancete ${kbrl(balEst)} · diferença ${kbrl(eTot - balEst)}`, 'estoque')}
      ${kpi('MV × Itaú · fechamento set.', brl(dS), `agosto ${brl(mvSaldo('2026-08') - itSaldo('2026-08'))} · diferença só nas saídas`, 'bancos')}
      ${kpi('Tratativas abertas', abertas(), `de ${tratativas().length} registradas`, 'docs')}
    </div>
    <div class="hp-grid2">
      ${card('Saídas do banco por mês', 'Mesma conta (ag. 2443 c/c 99483). Setembro: o MV tem R$ 201,7 mil a menos de saídas que o banco.',
        cols(['2026-08', '2026-09', '2026-10'].map(k => ({ label: MES[k].split('/')[0], vals: [bs[k].itOut, bs[k].mvOut] })), [S1, S2]))}
      ${card('Maiores fornecedores em aberto em 31/08', 'Posição reconstituída pelos títulos (vencimentos 01/08–31/10). Clique para abrir.', hbars(top, { click: true }))}
    </div>
    <h2 class="hp-h2">O que os arquivos mostram</h2>
    ${(D.constatacoes?.itens || []).map(c => `<section class="hp-card hp-find"><h3>${esc(c.titulo)}</h3><p>${esc(c.texto)}</p></section>`).join('')}`;
  }

  function vPosicao() {
    const ui = S.ui, D = ui.corte || '2026-08-31', p = posicao(D), of = oficial(), q = (ui.pq || '').toLowerCase();
    const cortes = [['2026-08-31', '31/08/2026'], ['2026-09-30', '30/09/2026'], ['2026-10-21', '21/10/2026']];
    const offic = D === '2026-08-31';
    const ofSup = {}; if (offic) of.rows.forEach(r => { ofSup[r[3]] = (ofSup[r[3]] || 0) + r[11]; });
    const lista = p.forn.filter(f => !q || f.nome.toLowerCase().includes(q) || String(f.sup) === q);
    const fxItems = Object.entries(p.fx).map(([k, v]) => ({ label: k, v, color: k === 'A vencer' ? 'var(--hp-s1)' : 'var(--hp-s2)', tip: `<b>${k}</b><br>${brl(v)}` }));
    const linhas = lista.map(f => {
      const o = offic ? (ofSup[f.sup] || 0) : null, open = ui.posOpen === f.sup;
      return `<tr class="clk" data-sup="${f.sup}" tabindex="0" role="button" aria-label="Ver os títulos de ${esc(f.nome)}"><td>${f.sup} · ${esc(f.nome)}${f.conta ? `<br><span class="muted" style="font-size:12px">${esc(f.conta)}</span>` : ''}</td><td class="n">${f.n}</td><td class="n">${fmt(f.venc)}</td><td class="n">${fmt(f.avenc)}</td><td class="n"><b>${fmt(f.ab)}</b></td>${offic ? `<td class="n">${o ? fmt(o) : '<span class="muted">—</span>'}</td>` : ''}</tr>` +
        (open ? `<tr class="det"><td colspan="${offic ? 6 : 5}"><table class="hp-t"><thead><tr><th>Documento</th><th>Emissão</th><th>Vencimento</th><th>Situação hoje</th><th>Pago em</th><th class="n">Em aberto na data</th><th>Fonte</th></tr></thead><tbody>${f.ts.sort((a, b) => a.venc.localeCompare(b.venc)).map(t => `<tr><td>${esc(t.doc)}/${t.parc}</td><td>${dt(t.em)}</td><td>${dt(t.venc)}${t.venc <= D ? ' ' + tag('vencido', 'warn') : ''}</td><td>${esc(t.sit)}</td><td>${dt(t.dtp) || '—'}</td><td class="n">${fmt(t.ab)}</td><td class="muted">${esc(t.fonte)}</td></tr>`).join('')}</tbody></table></td></tr>` : '');
    }).join('');
    // conferência por conta (só 31/08)
    let conf = '';
    if (offic) {
      const BAL = { 22: 'adiant', 110: 'f005', 111: 'f006', 112: 'f007', 429: 'f009' };
      const cc = S.D['confronto_2026-08'].contas;
      conf = `<h2 class="hp-h2">Posição oficial × balancete em 31/08 <small>por conta contábil · posição oficial só com vencimento em agosto</small></h2>
      <div class="hp-tw sv-scroll-x" tabindex="0" role="region" aria-label="Tabela — role para o lado para ver todas as colunas"><table class="hp-t"><thead><tr><th>Conta (reduzida · classificação)</th><th class="n">Posição oficial (líquido)</th><th class="n">Saldo no balancete</th><th class="n">Diferença</th><th>Leitura</th></tr></thead><tbody>${Object.entries(of.tot_conta).map(([red, t]) => {
        const r0 = of.rows.find(r => String(r[0]) === red), c = cc.find(x => x[0] === BAL[red]); const bal = c ? c[3] : null;
        return `<tr><td>${red} · ${esc(r0[1] || 'sem classificação')} ${esc(r0[2])}</td><td class="n">${fmt(t[3])}</td><td class="n">${bal == null ? '—' : fmt(bal)}</td><td class="n">${bal == null ? '—' : sg(t[3] - bal)}</td><td class="muted">${red === '429' ? 'vínculo com .009 pelo nome, não provado' : red === '22' ? 'adiantamento (ativo): só Medici Center' : bal != null && t[3] > bal ? 'posição maior que o saldo: conferir baixas e lançamentos no razão' : 'faltam títulos com vencimento após 31/08'}</td></tr>`; }).join('')}
      <tr class="tot"><td>Total da posição oficial</td><td class="n">${fmt(of.geral[3])}</td><td colspan="3" class="muted">bruto ${fmt(of.geral[6])} · imposto ${fmt(of.geral[2])} (registro separado no MV)</td></tr></tbody></table></div>`;
    }
    const rec8 = offic ? sum(p.ts.filter(t => t.venc <= '2026-08-31'), t => t.ab) : null;
    return `<p class="hp-intro">Quanto se devia a cada fornecedor na data de corte: títulos emitidos até a data e ainda não pagos nela (pagamento depois da data conta como aberto). Escolha a data de corte.</p>
    <div class="hp-ctl"><div class="hp-seg" role="group" aria-label="Data de corte">${cortes.map(([v, t]) => `<button type="button" data-corte="${v}" aria-pressed="${v === D}">${t}</button>`).join('')}</div>
      <label class="muted">ou <input type="date" id="corteLivre" min="2026-08-01" max="2026-10-27" value="${D}"></label>
      <input type="search" id="posQ" placeholder="Buscar fornecedor" value="${esc(ui.pq || '')}"></div>
    <div class="hp-aviso">Cobertura: títulos com vencimento de 01/08 a 31/10/2026 (contas a pagar e pagas de 21/10 e 27/10). Título vencido antes de agosto ou com vencimento depois de outubro ainda não está na base: peça a posição oficial com período amplo (aba Dados a solicitar).${D > '2026-09-30' ? ' Em outubro a base para em 21–27/10.' : ''}</div>
    <div class="hp-kpis">
      ${kpi('Em aberto na data', brl(p.total), plur(p.forn.length, 'fornecedor', 'fornecedores') + ' · ' + plur(p.ts.length, 'título', 'títulos'), '', 'hl')}
      ${kpi('Vencido na data', brl(p.vencido), 'vencimento até ' + dt(D))}
      ${kpi('A vencer', brl(p.total - p.vencido), 'vencimento depois de ' + dt(D))}
      ${offic ? kpi('Conferência com a posição oficial do MV', sg(rec8 - of.geral[3]), `reconstituído (venc. ago) ${fmt(rec8)} × oficial ${fmt(of.geral[3])}`) : ''}
    </div>
    <div class="hp-grid2">
      ${card('Maiores saldos em aberto', 'Clique num fornecedor para ver os títulos.', hbars(p.forn.slice(0, 12).map(f => ({ label: f.nome, v: f.ab, key: f.sup, tip: `<b>${esc(f.nome)}</b><br>Em aberto: ${brl(f.ab)}<br>Vencido: ${brl(f.venc)} · a vencer: ${brl(f.avenc)}` })), { click: true }))}
      ${card('Idade do saldo em aberto', 'Dias de atraso contados até a data de corte.', hbars(fxItems))}
    </div>
    <h2 class="hp-h2">Por fornecedor <small>${lista.length} de ${p.forn.length}</small></h2>
    <div class="hp-tw sv-scroll-x" tabindex="0" role="region" aria-label="Tabela — role para o lado para ver todas as colunas"><table class="hp-t"><thead><tr><th>Fornecedor (código MV)</th><th class="n">Títulos</th><th class="n">Vencido</th><th class="n">A vencer</th><th class="n">Em aberto</th>${offic ? '<th class="n">Posição oficial</th>' : ''}</tr></thead>
    <tbody>${linhas || `<tr><td colspan="6" class="muted">Nada encontrado.</td></tr>`}<tr class="tot"><td>Total</td><td class="n">${sum(lista, f => f.n)}</td><td class="n">${fmt(sum(lista, f => f.venc))}</td><td class="n">${fmt(sum(lista, f => f.avenc))}</td><td class="n">${fmt(sum(lista, f => f.ab))}</td>${offic ? `<td class="n">${fmt(of.geral[3])}</td>` : ''}</tr></tbody></table></div>${conf}`;
  }

  function vEstoque() {
    const e = estq(), d = S.D['estoque_2026-08'], q = (S.ui.eq || '').toLowerCase(), sel = S.ui.esp || '';
    const tot = sum(e, x => x.valor), bal = (S.D['confronto_2026-08'].contas.find(c => c[0] === 'estoq') || [])[3];
    const esp = {}; e.forEach(x => { const s = esp[x.esp] = esp[x.esp] || { esp: x.esp, nome: x.especie, v: 0, n: 0, z: 0 }; s.v += x.valor; s.n++; if (!x.valor) s.z++; });
    const lst = Object.values(esp).sort((a, b) => b.v - a.v);
    const pat = sum(lst.filter(s => PATRIM.has(s.esp)), s => s.v);
    const itens = e.filter(x => (!sel || String(x.esp) === sel) && (!q || x.desc.toLowerCase().includes(q) || String(x.cod) === q)).sort((a, b) => b.valor - a.valor);
    return `<p class="hp-intro">Posição de estoque consolidada do SoulMV na competência 08/2026 (data de corte 31/08), por espécie e item, conferida com o total impresso.</p>
    <div class="hp-kpis">
      ${kpi('Estoque em 31/08 (MV)', brl(tot), `impresso ${fmt(d.total_impresso)} · arredondamento do relatório ${fmt(d.total_impresso - tot)}`, '', 'hl')}
      ${kpi('Saldo da conta Estoques no balancete', brl(bal), '1.1.5.03.01 · balancete provisório')}
      ${kpi('Diferença balancete − MV', brl(bal - tot), 'a explicar: titularidade, compras, baixas', 'confronto')}
      ${kpi('Espécies com cara de imobilizado', brl(pat), 'espécies 3, 17, 32 e 34 · revisar item a item')}
      ${kpi('Itens', e.length, `${sum(lst, s => s.z)} com valor zero`)}
    </div>
    <div class="hp-grid2">
      ${card('Valor por espécie', 'Clique numa espécie para filtrar os itens. Âmbar: espécies em triagem patrimonial.', hbars(lst.map(s => ({ label: s.esp + ' ' + s.nome, v: s.v, key: s.esp, color: PATRIM.has(s.esp) ? 'var(--hp-s2)' : 'var(--hp-s1)', tip: `<b>${esc(s.nome)}</b><br>${brl(s.v)} · ${s.n} itens${s.z ? ` · ${s.z} com valor zero` : ''}` })), { click: true }))}
      <section class="hp-card"><h3>Conferência por espécie</h3><p class="sub">Soma dos itens × total impresso pelo MV.</p><div class="hp-tw sv-scroll-x" tabindex="0" role="region" aria-label="Tabela — role para o lado para ver todas as colunas"><table class="hp-t"><thead><tr><th>Espécie</th><th class="n">Itens</th><th class="n">Soma</th><th class="n">Impresso</th><th></th></tr></thead><tbody>${lst.map(s => { const imp = d.tot_especie[s.esp]; const df = imp - s.v; return `<tr><td>${s.esp} · ${esc(s.nome)}</td><td class="n">${s.n}</td><td class="n">${fmt(s.v)}</td><td class="n">${fmt(imp)}</td><td>${df === 0 ? tag('confere', 'ok') : Math.abs(df) <= 5 ? tag('arred. ' + fmt(df), 'info') : tag(fmt(df), 'bad')}</td></tr>`; }).join('')}</tbody></table></div></section>
    </div>
    <h2 class="hp-h2">Itens <small>${itens.length} ${sel ? '· espécie ' + esc(sel) + ' <button type="button" class="btn link" data-esp="">limpar</button>' : ''}</small></h2>
    <div class="hp-ctl"><input type="search" id="estQ" placeholder="Buscar produto ou código" value="${esc(S.ui.eq || '')}"></div>
    <div class="hp-tw sv-scroll-x" tabindex="0" role="region" aria-label="Tabela — role para o lado para ver todas as colunas"><table class="hp-t"><thead><tr><th>Código</th><th>Produto · unidade</th><th>Espécie / classe</th><th class="n">Qtd final</th><th class="n">Vl unitário</th><th class="n">Vl final</th></tr></thead><tbody>${itens.slice(0, 250).map(x => `<tr><td>${x.cod}</td><td>${esc(x.desc)}${!x.valor ? ' ' + tag('valor zero', 'warn') : ''}</td><td class="muted">${esc(x.especie)} · ${esc(x.classe)}</td><td class="n">${x.qtd.toLocaleString('pt-BR')}</td><td class="n">${x.vu.toLocaleString('pt-BR', { minimumFractionDigits: 2 })}</td><td class="n">${fmt(x.valor)}</td></tr>`).join('')}
    <tr class="tot"><td colspan="5">${itens.length > 250 ? 'Mostrando 250 de ' + itens.length : itens.length + ' itens'}</td><td class="n">${fmt(sum(itens, x => x.valor))}</td></tr></tbody></table></div>
    <p class="muted">Fonte: ${esc(d.fonte)}. Setembro e outubro: posição ainda não recebida (aba Dados a solicitar).</p>`;
  }

  function vBancos() {
    const bs = bancos(), D = S.D;
    const xs = []; for (let t = Date.parse('2026-08-01'); t <= Date.parse('2026-10-27'); t += 864e5) xs.push(new Date(t).toISOString().slice(0, 10));
    const step = (map, lim) => { let last = null; return xs.map(d => { if (d > lim) return null; if (map[d] != null) last = map[d]; return last; }); };
    const it = { ...(D['bank_itau_2026-08']?.saldos || {}), ...(D['bank_itau_2026-09']?.saldos || {}) };
    const S1 = { name: 'Itaú (extrato do banco)', color: 'var(--hp-s1)' }, S2 = { name: 'MV (extrato do sistema)', color: 'var(--hp-s2)' };
    const rows = ['2026-08', '2026-09', '2026-10'].map(k => { const b = bs[k], ms = mvSaldo(k), is = b.it ? itSaldo(k) : null;
      return `<tr><td>${MES[k]}${k === '2026-10' ? ' <span class="muted">(MV até 27/10)</span>' : ''}</td><td class="n">${b.it ? b.itN : '—'}</td><td class="n">${fmt(b.itIn)}</td><td class="n">${fmt(b.itOut)}</td><td class="n">${fmt(is)}</td><td class="n">${b.mvN}</td><td class="n">${fmt(b.mvIn)}</td><td class="n">${fmt(b.mvOut)}</td><td class="n">${fmt(ms)}</td><td class="n">${is == null ? '<span class="muted">sem extrato</span>' : sg(ms - is)}</td></tr>`; }).join('');
    const src = S.ui.bSrc || 'mv', mo = S.ui.bMon || '2026-08', q = (S.ui.bq || '').toLowerCase();
    const lst = (D[`bank_${src}_${mo}`]?.rows || []).filter(r => !q || (r[1] + ' ' + (r[2] || '')).toLowerCase().includes(q));
    const avail = src === 'itau' ? ['2026-08', '2026-09'] : ['2026-08', '2026-09', '2026-10'];
    return `<div class="hp-aviso">Mesma conta (ag. 2443, c/c 99483-1), usada no MV para pagamentos do assistencial e do administrativo. As fontes não se somam. A conta do P.A. (obras) não foi recebida. Outubro: sem extrato Itaú.</div>
    <div class="hp-grid2">
      ${card('Saldo diário', 'Saldo de fim de dia em cada fonte. A partir de setembro o MV se descola do banco.', lines(xs, [{ ...S1, vals: step(it, '2026-09-30') }, { ...S2, vals: step(D.bank_mv_saldos?.saldos || {}, '2026-10-27') }]))}
      ${card('Entradas por mês', 'Agosto e setembro: entradas iguais nas duas fontes (diferença de agosto é o par Sólides, sem efeito no saldo).', cols(['2026-08', '2026-09', '2026-10'].map(k => ({ label: MES[k].split('/')[0], vals: [bs[k].itIn, bs[k].mvIn] })), [S1, S2]))}
    </div>
    <h2 class="hp-h2">Resumo mensal <small>calculado dos lançamentos</small></h2>
    <div class="hp-tw sv-scroll-x" tabindex="0" role="region" aria-label="Tabela — role para o lado para ver todas as colunas"><table class="hp-t"><thead><tr><th>Competência</th><th class="n">Itaú mov.</th><th class="n">Entradas</th><th class="n">Saídas</th><th class="n">Saldo final</th><th class="n">MV mov.</th><th class="n">Entradas</th><th class="n">Saídas</th><th class="n">Saldo final</th><th class="n">MV − Itaú</th></tr></thead><tbody>${rows}</tbody></table></div>
    <h2 class="hp-h2">Lançamentos</h2>
    <div class="hp-ctl"><div class="hp-seg"><button type="button" data-bsrc="mv" aria-pressed="${src === 'mv'}">MV</button><button type="button" data-bsrc="itau" aria-pressed="${src === 'itau'}">Itaú</button></div>
      <select id="bMon">${avail.map(k => `<option value="${k}"${k === mo ? ' selected' : ''}>${MES[k]}</option>`).join('')}</select>
      <input type="search" id="bQ" placeholder="Filtrar histórico ou documento" value="${esc(S.ui.bq || '')}"></div>
    <div class="hp-tw sv-scroll-x" tabindex="0" role="region" aria-label="Tabela — role para o lado para ver todas as colunas"><table class="hp-t"><thead><tr><th>Data</th><th>Histórico</th><th>${src === 'mv' ? 'Documento' : 'CNPJ/CPF'}</th><th class="n">Valor</th></tr></thead><tbody>${lst.map(r => `<tr><td>${dt(r[0])}</td><td>${esc(r[1])}</td><td class="muted">${esc(r[2] || '')}</td><td class="n">${sg(r[3])}</td></tr>`).join('') || '<tr><td colspan="4" class="muted">Nada encontrado.</td></tr>'}
    <tr class="tot"><td colspan="3">${lst.length} lançamentos · entradas ${fmt(sum(lst.filter(r => r[3] > 0), r => r[3]))} · saídas ${fmt(sum(lst.filter(r => r[3] < 0), r => -r[3]))}</td><td class="n">${sg(sum(lst, r => r[3]))}</td></tr></tbody></table></div>
    <p class="muted">${esc(D[`bank_${src}_${mo}`]?.fonte || '')}</p>`;
  }

  function vConfronto() {
    const comp = S.ui.cc || '2026-08', d = S.D['confronto_' + comp];
    const linhas = d.contas.map(([id, cod, nome, atual, ref, fonte, lim]) => { const dif = ref == null ? null : ref - atual, e = est('esp_' + comp + '_' + id), ev = e && e.v != null ? e.v : null, open = S.ui.cOpen === id;
      return `<tr class="clk" data-conf="${id}" tabindex="0" role="button" aria-label="Ver fonte e limitação desta conta"><td>${cod}<br><span class="muted">${esc(nome)}</span></td><td class="n">${fmt(atual)}</td><td class="n">${ref == null ? '<span class="muted">sem referência</span>' : fmt(ref)}</td>
        <td class="n"><input type="text" inputmode="decimal" data-esp="${id}" style="width:120px;text-align:right" placeholder="em branco" value="${ev == null ? '' : esc(fmt(ev))}"></td><td class="n">${dif == null ? '—' : sg(dif)}</td></tr>` +
        (open ? `<tr class="det"><td colspan="5"><b>Fonte da referência:</b> ${esc(fonte)}<br><b>Limitação:</b> ${esc(lim)}<br><b>Esperado aprovado:</b> ${ev == null ? 'em branco — não validado' : brl(ev) + ' · registrado por ' + esc(S.ST['esp_' + comp + '_' + id].por) + ' em ' + dt(S.ST['esp_' + comp + '_' + id].em)}</td></tr>` : ''); }).join('');
    return `<div class="hp-ctl"><div class="hp-seg">${['2026-08', '2026-09'].map(k => `<button type="button" data-cc="${k}" aria-pressed="${k === comp}">${MES[k]}</button>`).join('')}</div></div>
    <div class="hp-aviso">${esc(d.aviso)}</div>
    <div class="hp-tw sv-scroll-x" tabindex="0" role="region" aria-label="Tabela — role para o lado para ver todas as colunas"><table class="hp-t"><thead><tr><th>Conta MV (literal)</th><th class="n">Atual no balancete</th><th class="n">Referência parcial</th><th class="n">Esperado aprovado</th><th class="n">Diferença preliminar</th></tr></thead><tbody>${linhas}</tbody></table></div>
    <p class="muted">Clique numa linha para ver fonte e limitação. O esperado aprovado só é preenchido por você e fica registrado com seu usuário. As diferenças não se somam.</p>`;
  }

  const LOTE_ST = ['A investigar', 'Em análise com a T.I.', 'Explicado', 'Ajustado no MV'];
  function vLote() {
    const l = S.D.lote21, mv = l.movimentos, Db = sum(mv, x => x[1]), Cr = sum(mv, x => x[2]);
    const items = mv.map(([n, d, c]) => ({ label: 'Movimento ' + n, v: d - c, color: d === 2 * c ? 'var(--hp-s1)' : 'var(--hp-s2)', tip: `<b>Movimento ${n}</b><br>Débito ${brl(d)} · crédito ${brl(c)}<br>D–C ${brl(d - c)}` }));
    return `<div class="hp-aviso"><b>Estado:</b>&nbsp;${esc(l.responsavel_atual)}. O campo "Data Liberação" do log não comprova importação, regularização ou fechamento.</div>
    <div class="hp-kpis">${kpi('Débitos do log', brl(Db), '12 movimentos')}${kpi('Créditos do log', brl(Cr), '')}${kpi('D–C', brl(Db - Cr), Db - Cr === l.diferenca_balancete ? 'igual à diferença do balancete geral' : 'não confere com o balancete', '', 'hl')}</div>
    <div class="hp-grid2">${card('D–C por movimento', 'Âmbar: movimento em que o débito não é o dobro do crédito.', hbars(items))}
    <section class="hp-card"><h3>O que verificar</h3><p class="sub">${esc(l.cabecalho)}</p><ul style="margin:0;padding-left:18px;font-size:var(--fs-sm)"><li>Regra dos processos, NF e movimento de origem (104 = NOXTEC 21680, 105 = 21660, 106 = 216600).</li><li>Razão e contrapartidas por conta, status do lote, reprocessamentos, balancete reemitido.</li><li>Isto delimita a investigação; não prova causa, duplicidade, conta correta ou valor a ajustar.</li><li>Nunca reduzir débitos ou criar contrapartidas só para zerar o log.</li></ul></section></div>
    <h2 class="hp-h2">Fila de diagnóstico</h2>
    <div class="hp-tw sv-scroll-x" tabindex="0" role="region" aria-label="Tabela — role para o lado para ver todas as colunas"><table class="hp-t"><thead><tr><th>Movimento</th><th class="n">Débito</th><th class="n">Crédito</th><th class="n">D–C</th><th>NOXTEC</th><th>Situação</th><th>Nota / evidência</th></tr></thead><tbody>${mv.map(([n, d, c, nx]) => { const s = est('lote_' + n) || {};
      return `<tr><td>${n}</td><td class="n">${fmt(d)}</td><td class="n">${fmt(c)}</td><td class="n">${sg(d - c)}</td><td>${esc(nx)}</td><td><select data-lote="${n}" data-f="status">${LOTE_ST.map(o => `<option${o === (s.status || 'A investigar') ? ' selected' : ''}>${o}</option>`).join('')}</select></td><td><input type="text" data-lote="${n}" data-f="nota" style="width:220px" value="${esc(s.nota || '')}" placeholder="nota / evidência"></td></tr>`; }).join('')}
    <tr class="tot"><td>Total</td><td class="n">${fmt(Db)}</td><td class="n">${fmt(Cr)}</td><td class="n">${sg(Db - Cr)}</td><td colspan="3"></td></tr></tbody></table></div><p class="muted">Fonte: ${esc(l.fonte)}</p>`;
  }

  function vPagar() {
    const mo = S.ui.pMon || '2026-09', rows = S.D['ap_' + mo]?.rows || [], q = (S.ui.apq || '').toLowerCase(), sit = S.ui.pSit || '';
    const f = rows.filter(r => (!q || (r[1] + ' ' + r[2]).toLowerCase().includes(q)) && (!sit || r[7] === sit));
    const t = a => ({ n: a.length, b: sum(a, r => r[8]), d: sum(a, r => r[9]), dv: sum(a, r => r[11]), p: sum(a, r => r[12]) }), T0 = t(rows), Tf = t(f);
    const porSit = {}; rows.forEach(r => { porSit[r[7]] = (porSit[r[7]] || 0) + r[8]; });
    const prev = S.D.ap_prev?.rows || [];
    return `<p class="hp-intro">Títulos por data de vencimento (SoulMV, 27/10/2026). Não é caixa realizado nem previsão aprovada. Para saldo numa data, use "Fornecedores por data de corte".</p>
    <div class="hp-ctl"><div class="hp-seg">${['2026-09', '2026-10'].map(k => `<button type="button" data-pmon="${k}" aria-pressed="${k === mo}">Vencimentos de ${MES[k].split('/')[0].toLowerCase()}</button>`).join('')}</div></div>
    <div class="hp-kpis">${kpi('Valor bruto', brl(T0.b), plur(T0.n, 'linha', 'linhas'))}${kpi('Devido', brl(T0.d), 'em aberto na emissão do relatório', '', 'hl')}${kpi('Pago informado', brl(T0.p), '')}${kpi('Devolução · resíduo', brl(T0.dv) + ' · ' + fmt(T0.b - T0.d - T0.p - T0.dv), '')}</div>
    <div class="hp-grid2">${card('Valor bruto por situação', 'Comp = comprometido · Quit = quitado · Parc = parcial · Prev = previsto', hbars(Object.entries(porSit).sort((a, b) => b[1] - a[1]).map(([k, v]) => ({ label: k, v }))))}
    ${card('Maiores devidos', 'Por fornecedor, neste mês de vencimento.', hbars(Object.entries(rows.reduce((o, r) => { if (r[9]) o[r[1]] = (o[r[1]] || 0) + r[9]; return o; }, {})).sort((a, b) => b[1] - a[1]).slice(0, 8).map(([k, v]) => ({ label: k, v }))))}</div>
    <h2 class="hp-h2">Títulos</h2>
    <div class="hp-ctl"><input type="search" id="apQ" placeholder="Fornecedor ou documento" value="${esc(S.ui.apq || '')}"><select id="pSit"><option value="">Todas as situações</option>${Object.keys(porSit).map(s => `<option${s === sit ? ' selected' : ''}>${s}</option>`).join('')}</select></div>
    <div class="hp-tw sv-scroll-x" tabindex="0" role="region" aria-label="Tabela — role para o lado para ver todas as colunas"><table class="hp-t"><thead><tr><th>Fornecedor</th><th>Documento</th><th>Emissão</th><th>Vencimento</th><th class="n">Atraso</th><th>Sit.</th><th class="n">Bruto</th><th class="n">Devido</th><th class="n">Pago</th></tr></thead><tbody>${f.slice(0, 300).map(r => `<tr><td>${esc(r[1])}</td><td>${esc(r[2])}/${r[3]}</td><td>${dt(r[4])}</td><td>${dt(r[5])}</td><td class="n">${r[6] || ''}</td><td>${tag(r[7], r[7] === 'Quit' ? 'ok' : r[7] === 'Comp' ? 'warn' : '')}</td><td class="n">${fmt(r[8])}</td><td class="n">${fmt(r[9])}</td><td class="n">${fmt(r[12])}</td></tr>`).join('')}
    <tr class="tot"><td colspan="6">${Tf.n} linhas${f.length > 300 ? ' (mostrando 300)' : ''}</td><td class="n">${fmt(Tf.b)}</td><td class="n">${fmt(Tf.d)}</td><td class="n">${fmt(Tf.p)}</td></tr></tbody></table></div>
    <h2 class="hp-h2">Previsões de setembro <small>${prev.length} linhas · ${brl(sum(prev, r => r[5]))}</small></h2>
    <div class="hp-tw sv-scroll-x" tabindex="0" role="region" aria-label="Tabela — role para o lado para ver todas as colunas"><table class="hp-t"><thead><tr><th>Vencimento</th><th>Documento</th><th>Fornecedor</th><th>Emissão</th><th class="n">Valor</th></tr></thead><tbody>${prev.map(r => `<tr><td>${dt(r[0])}</td><td>${esc(r[1])}</td><td>${esc(r[2])}</td><td>${dt(r[4])}</td><td class="n">${fmt(r[5])}</td></tr>`).join('')}</tbody></table></div>`;
  }

  function vCustos() {
    const m = S.D.custos_conta?.meses || {}, ks = Object.keys(m), set = S.D.custos_setor;
    const g = {}; ks.forEach(k => m[k].forEach(r => { const n = r[0] + ' · ' + r[1]; g[n] = g[n] || {}; g[n][k] = (g[n][k] || 0) + r[4]; }));
    const tot = k => sum(m[k], r => r[4]);
    return `<div class="hp-aviso">Pagamento por conta de custo = pagamento realizado no mês. Não é custo por competência e não mede resultado. Não somar com consumo, folha ou balancete.</div>
    <div class="hp-grid2">${card('Pagamentos por mês', 'Critério do MV: pagamento realizado no mês. Outubro parcial.', cols(ks.map(k => ({ label: MES[k].split('/')[0], vals: [tot(k)] })), [{ name: 'Pagamento por conta de custo', color: 'var(--hp-s1)' }]))}
    ${card('Consumo de estoque por setor (08–10)', esc(set.fonte), hbars(set.setores.slice().sort((a, b) => b[5] - a[5]).map(s => ({ label: s[2] + ' · ' + s[3], v: s[5] }))))}</div>
    <h2 class="hp-h2">Pagamento por grupo de custo</h2>
    <div class="hp-tw sv-scroll-x" tabindex="0" role="region" aria-label="Tabela — role para o lado para ver todas as colunas"><table class="hp-t"><thead><tr><th>Grupo</th>${ks.map(k => `<th class="n">${MES[k].split('/')[0]}</th>`).join('')}</tr></thead><tbody>${Object.entries(g).sort((a, b) => parseInt(a[0]) - parseInt(b[0])).map(([n, v]) => `<tr><td>${esc(n)}</td>${ks.map(k => `<td class="n">${v[k] ? fmt(v[k]) : '<span class="muted">—</span>'}</td>`).join('')}</tr>`).join('')}
    <tr class="tot"><td>Total</td>${ks.map(k => `<td class="n">${fmt(tot(k))}</td>`).join('')}</tr></tbody></table></div>
    <p class="muted">DRE setorial (17 centros, resultado parcial de agosto −R$ 528.201,45) depende do balancete por centro de agosto, ainda não recebido.</p>`;
  }

  const TR_ST = ['Aberta', 'Em andamento', 'Com a T.I.', 'Minuta pronta · não enviada', 'Aguardando retorno', 'Concluída'];
  function vDocs() {
    const t = tratativas(), docs = S.D.docs_recebidos?.itens || [];
    return `<h2 class="hp-h2" style="margin-top:4px">Tratativas <small>${abertas()} abertas</small></h2>
    <div class="hp-tw sv-scroll-x" tabindex="0" role="region" aria-label="Tabela — role para o lado para ver todas as colunas"><table class="hp-t"><thead><tr><th>ID</th><th>Demanda</th><th>Situação</th><th>Responsável</th><th>Próxima ação</th><th>Evidência / nota</th></tr></thead><tbody>${t.map(x => `<tr><td>${x.id}</td><td>${esc(x.titulo)}</td>
      <td><select data-trat="${x.id}" data-f="status">${[...new Set([...TR_ST, x.status])].map(o => `<option${o === x.status ? ' selected' : ''}>${esc(o)}</option>`).join('')}</select></td>
      <td><input type="text" data-trat="${x.id}" data-f="resp" style="width:140px" value="${esc(x.resp)}" placeholder="a confirmar"></td>
      <td><textarea rows="2" data-trat="${x.id}" data-f="proxima">${esc(x.proxima)}</textarea></td><td><textarea rows="2" data-trat="${x.id}" data-f="nota">${esc(x.nota)}</textarea></td></tr>`).join('')}</tbody></table></div>
    <p class="muted">Responsáveis são referências para tratativa, sujeitas a confirmação; não dão acesso à Saldovera.</p>
    <h2 class="hp-h2">Documentos recebidos <small>${docs.length} · com hash SHA-256</small></h2>
    <div class="hp-tw sv-scroll-x" tabindex="0" role="region" aria-label="Tabela — role para o lado para ver todas as colunas"><table class="hp-t"><thead><tr><th>Arquivo</th><th>Origem</th><th class="n">Págs.</th><th>SHA-256</th></tr></thead><tbody>${docs.map(d => `<tr><td>${esc(d.nome)}</td><td class="muted">${esc(d.origem)}</td><td class="n">${d.paginas ?? '—'}</td><td class="hp-mono" title="${d.sha256}">${d.sha256.slice(0, 16)}…</td></tr>`).join('')}</tbody></table></div>
    <h2 class="hp-h2">Registro de decisões e mudanças</h2>
    ${(S.D.decisoes?.itens || []).map(d => `<section class="hp-card" style="margin-bottom:8px">${tag(d.tipo, 'info')} <span class="muted" style="font-size:12px">${dt(d.data)} · v${esc(d.versao)}</span><p style="margin:6px 0 0">${esc(d.texto)}</p></section>`).join('')}
    <p class="muted">Pacote de dados: ${esc(S.pac.nome)} · versão ${esc(S.pac.versao)} · gravado no banco em ${dt(S.pac.carregado_em)} · <span class="hp-mono">${esc(S.pac.sha.slice(0, 16))}…</span></p>`;
  }

  const F_ST = ['Pendente', 'Em investigação', 'Conferido', 'Não enviado', 'Enviado', 'Não iniciado', 'Concluído'];
  const MINUTA = `Assunto: Fechamento contábil de agosto/2026 — revisão final antes do corte (31/08/2026)

Prezados Priscila, Jaqueline e Uelber,

Estamos finalizando o fechamento contábil da competência 08/2026 (corte em 31/08/2026). Pedimos a revisão final, até [DATA A DEFINIR], de:
• Priscila (Financeiro): notas, pagamentos, entradas e saídas e baixas de agosto;
• Jaqueline (Farmácia): entradas, saídas, baixas e posição de estoque em 31/08;
• Uelber (Patrimônio): bens, entradas e baixas patrimoniais de agosto.

Após o fechamento haverá bloqueio retroativo de lançamentos na competência. Exceções exigirão procedimento aprovado pela gestão.

Pedimos que respondam por escrito, com as evidências (relatórios/telas), mesmo que não haja ajustes.

Atenciosamente,
[Seu nome]
Contabilidade — Hospital Casa de Retiro São Francisco`;
  function vFech() {
    const it = (S.D.fechamento?.itens || []).map(x => ({ ...x, ...(est('fech_' + x.id) || {}) }));
    const ok = it.filter(x => /^(conferido|enviado|concluído)$/i.test(x.status)).length;
    return `<div class="hp-kpis">${kpi('Itens concluídos', ok + ' de ' + it.length, 'competência 08/2026', '', 'hl')}</div>
    <div class="hp-tw sv-scroll-x" tabindex="0" role="region" aria-label="Tabela — role para o lado para ver todas as colunas"><table class="hp-t"><thead><tr><th>ID</th><th>Item</th><th>Situação</th><th>Nota / evidência</th></tr></thead><tbody>${it.map(x => `<tr><td>${x.id}</td><td>${esc(x.item)}</td><td><select data-fech="${x.id}" data-f="status">${[...new Set([...F_ST, x.status])].map(o => `<option${o === x.status ? ' selected' : ''}>${esc(o)}</option>`).join('')}</select></td><td><textarea rows="2" data-fech="${x.id}" data-f="nota">${esc(x.nota)}</textarea></td></tr>`).join('')}</tbody></table></div>
    <h2 class="hp-h2">Minuta do aviso de corte <small>HOSP-007 · nada é enviado pela Saldovera</small></h2>
    <pre class="hp-min" id="min">${esc(MINUTA)}</pre><button type="button" class="btn ghost" id="btnCopiar">Copiar minuta</button>`;
  }

  function vSolicitar() {
    const R = [
      ['Posição de Contas a Pagar por data de vencimento (R_CON_APAGAR_POSICAO)', 'Data-base 31/08/2026, 30/09/2026 e 31/10/2026 (um PDF por data). <b>Período de vencimento amplo</b>: 01/01/2020 a 31/12/2030. Analítico, Tp.Doc: Todos, Previsão: NÃO.', 'Hoje a posição de 31/08 só tem vencimentos de agosto. Com o período amplo, o saldo por fornecedor fecha com as contas de fornecedores do balancete.'],
      ['Posição de Estoque Consolidado (R_POS_EST_CONSO)', 'Competências 09/2026 e 10/2026, depois da consolidação do mês. Qtd. final zerada: Sim; todos os estoques e espécies.', 'Estoque por data de corte de cada mês, para confrontar com 1.1.5.03.01.'],
      ['Balancete geral PL_001', '08/2026 (reemitido após o lote 21), 09/2026 e 10/2026, em PDF.', 'Saldo atual de cada conta no confronto, por mês.'],
      ['Razão analítico (sistema contábil ou MV)', 'Contas 2.1.1.03.01.005 a .009, 1.1.2.03.08.001, 1.1.5.03.01 e 1.1.1.02.01.001, de 01/08 a 31/10.', 'Explicar título a título a diferença entre posição e balancete.'],
      ['Log e exportação do lote financeiro 21', 'R_LOG_CONTABIL atualizado e exportação por ID dos movimentos 104–115, com status e reprocessamentos (com Rafael Bispo, T.I.).', 'Fechar a diferença D–C de R$ 114.144,65.'],
      ['Extrato Itaú de outubro e da conta do P.A.', 'Ag. 2443 c/c 99483-1 (01/10 a 31/10) e a conta do P.A. (obras), agosto a outubro.', 'Fechar outubro e separar obra de operação.'],
      ['Composição do SISPAG', 'Relação de pagamentos de cada lote SISPAG de setembro (R$ 1.046.152,76 agrupados), com favorecido e título.', 'Explicar os R$ 201.720,42 de saídas que o banco tem e o MV não.'],
    ];
    return `<p class="hp-intro">O que falta para a posição por data de corte e a conciliação fecharem. Os parâmetros são os do SoulMV; coloque os PDFs na pasta do hospital e eu atualizo o pacote.</p>
    <ol class="hp-req">${R.map(([t, p, w]) => `<li><b>${esc(t)}</b><br>${p}<br><span class="muted">Para quê: ${esc(w)}</span></li>`).join('')}</ol>
    <h2 class="hp-h2">Também pendentes</h2>
    <div class="hp-tw sv-scroll-x" tabindex="0" role="region" aria-label="Tabela — role para o lado para ver todas as colunas"><table class="hp-t"><thead><tr><th>Documento</th><th>Situação</th><th>Nota</th></tr></thead><tbody>${(S.D.faltantes?.itens || []).map(d => `<tr><td>${esc(d.nome)}</td><td>${tag(d.status, d.status === 'Falta' ? 'bad' : 'warn')}</td><td class="muted">${esc(d.nota)}</td></tr>`).join('')}</tbody></table></div>`;
  }

  /* ------------------------------------------------------------ montagem e eventos */
  const RENDER = { visao: vVisao, posicao: vPosicao, estoque: vEstoque, bancos: vBancos, confronto: vConfronto, lote21: vLote, pagar: vPagar, custos: vCustos, docs: vDocs, fechamento: vFech, solicitar: vSolicitar };
  function paintTabs() {
    $('tabs').innerHTML = VIEWS.map(([k, l]) => `<button type="button" role="tab" data-view="${k}" aria-selected="${k === S.view}">${esc(l)}${k === 'docs' ? `<b>${abertas()}</b>` : ''}</button>`).join('');
  }
  function render(keepFocus) {
    $('main').removeAttribute('aria-busy');
    paintTabs();
    const f = document.activeElement, fid = keepFocus && f && f.id, pos = fid && f.selectionStart;
    const y = scrollY;
    try { $('main').innerHTML = (RENDER[S.view] || vVisao)(); }
    catch (e) { console.error(e); $('main').innerHTML = `<p class="hp-aviso">Não foi possível montar esta tela: ${esc(e.message)}</p>`; }
    if (keepFocus) scrollTo(0, y);
    if (fid && $(fid)) { $(fid).focus(); try { $(fid).setSelectionRange(pos, pos); } catch (_) { } }
  }
  function go(v) { S.view = v; if (location.hash.slice(1) !== v) history.replaceState(null, '', location.pathname + location.search + '#' + v); render(); scrollTo(0, 0); }
  addEventListener('hashchange', () => { const v = location.hash.slice(1); if (RENDER[v] && v !== S.view) go(v); });
  let deb; const later = fn => { clearTimeout(deb); deb = setTimeout(fn, 220); };

  $('tabs').addEventListener('click', e => { const b = e.target.closest('[data-view]'); if (b) go(b.dataset.view); });
  // v3.0.138: tira o esmaecido da direita quando as abas cabem ou chegaram ao fim
  const fimAbas = () => { const t = $('tabs'); t.classList.toggle('fim', t.scrollLeft + t.clientWidth >= t.scrollWidth - 4); };
  $('tabs').addEventListener('scroll', fimAbas, { passive: true }); window.addEventListener('resize', fimAbas); new MutationObserver(fimAbas).observe($('tabs'), { childList: true });
  $('main').addEventListener('click', e => {
    const t = e.target;
    const k = t.closest('[data-go]'); if (k) return go(k.dataset.go);
    const c = t.closest('[data-corte]'); if (c) { S.ui.corte = c.dataset.corte; S.ui.posOpen = null; return render(); }
    const s = t.closest('tr[data-sup]'); if (s) { const id = +s.dataset.sup; S.ui.posOpen = S.ui.posOpen === id ? null : id; return render(true); }
    const g = t.closest('g[data-k]');
    if (g) { if (S.view === 'estoque') { S.ui.esp = g.dataset.k; return render(true); } S.ui.posOpen = +g.dataset.k; if (S.view !== 'posicao') { S.ui.corte = '2026-08-31'; go('posicao'); } else render(true); return; }
    const es = t.closest('[data-esp]'); if (es && S.view === 'estoque' && es.tagName === 'BUTTON') { S.ui.esp = ''; return render(true); }
    const bs = t.closest('[data-bsrc]'); if (bs) { S.ui.bSrc = bs.dataset.bsrc; if (bs.dataset.bsrc === 'itau' && S.ui.bMon === '2026-10') S.ui.bMon = '2026-09'; return render(true); }
    const cc = t.closest('[data-cc]'); if (cc) { S.ui.cc = cc.dataset.cc; S.ui.cOpen = null; return render(); }
    const pm = t.closest('[data-pmon]'); if (pm) { S.ui.pMon = pm.dataset.pmon; return render(true); }
    if (t.closest('input,select,textarea')) return;
    const cf = t.closest('tr[data-conf]'); if (cf) { S.ui.cOpen = S.ui.cOpen === cf.dataset.conf ? null : cf.dataset.conf; return render(true); }
    if (t.id === 'btnCopiar') navigator.clipboard.writeText(MINUTA).then(() => toast('Minuta copiada')).catch(() => { const r = document.createRange(); r.selectNodeContents($('min')); getSelection().removeAllRanges(); getSelection().addRange(r); toast('Minuta selecionada: use Ctrl+C'); });
  });
  $('main').addEventListener('keydown', e => {
    if (e.key !== 'Enter' && e.key !== ' ') return;
    const alvo = e.target.closest && (e.target.closest('tr.clk') || e.target.closest('g[data-k]'));
    if (alvo) { e.preventDefault(); alvo.click(); }
  });
  $('main').addEventListener('input', e => {
    const t = e.target, m = { posQ: 'pq', estQ: 'eq', bQ: 'bq', apQ: 'apq' }[t.id];
    if (m) { S.ui[m] = t.value; later(() => render(true)); }
  });
  $('main').addEventListener('change', e => {
    const t = e.target, d = t.dataset;
    if (t.id === 'corteLivre' && t.value) { S.ui.corte = t.value; S.ui.posOpen = null; return render(); }
    if (t.id === 'bMon') { S.ui.bMon = t.value; return render(true); }
    if (t.id === 'pSit') { S.ui.pSit = t.value; return render(true); }
    if (d.esp && S.view === 'confronto') {
      const comp = S.ui.cc || '2026-08', txt = t.value.trim(); let v = null;
      if (txt) { const n = Number(txt.replace(/\./g, '').replace(',', '.'));
        if (!isFinite(n)) { const prev = est('esp_' + comp + '_' + d.esp); t.value = prev && prev.v != null ? fmt(prev.v) : ''; const st = $('saveSt'); if (st) st.textContent = 'Valor inválido — nada foi salvo'; toast('Valor inválido — o campo voltou ao valor salvo', true); t.focus(); return; }
        v = Math.round(n * 100); }
      return salvar('esp_' + comp + '_' + d.esp, { v }).then(() => render(true));
    }
    const grp = d.lote ? ['lote_' + d.lote] : d.trat ? ['trat_' + d.trat] : d.fech ? ['fech_' + d.fech] : null;
    if (grp && d.f) { const k = grp[0]; salvar(k, { ...(est(k) || {}), [d.f]: t.value }); }
  });
  $('btnAtualizar').onclick = () => carregar(true);

  async function carregar(manual) {
    const b = $('btnAtualizar'), st = $('saveSt');
    if (b) b.disabled = true;
    if (st) st.textContent = 'Atualizando…';
    $('main').setAttribute('aria-busy', 'true');
    try {
      const r = await api('/api/v330/company/' + enc(S.cid) + '/hospital');
      S.D = r.docs; S.pac = r.pacote; S.ST = r.estado || {};
      $('comp').textContent = 'Competência 08/2026 · corte 31/08 · balancete provisório'; $('comp').title = $('comp').textContent; $('comp').hidden = false;
      $('pac').textContent = 'Dados: ' + (r.pacote.versao || '') + ' · ' + dt(r.pacote.carregado_em);
      if (manual) { if (st) st.textContent = r.pacote.atualizado_agora ? 'Pacote novo gravado no banco' : 'Dados já estavam atualizados'; }
      else if (st) st.textContent = '';
      render();
    } catch (e) {
      if (st) st.textContent = 'Não foi possível atualizar';
      if (window.SVEstado) window.SVEstado($('main'), 'erro', { titulo: 'Não foi possível abrir a controladoria', texto: e.message, tentar: () => carregar(false) });
      else $('main').innerHTML = `<p class="hp-aviso">${esc(e.message)}</p>`;
    } finally { if (b) b.disabled = false; $('main').removeAttribute('aria-busy'); }
  }
  (async function init() {
    S.cid = (window.DMF && window.DMF.cid) || new URLSearchParams(location.search).get('c') || '';
    { const l = document.getElementById('lnkCtrl'); if (l && S.cid) l.href = '/controladoria?c=' + encodeURIComponent(S.cid); }
    const v = location.hash.slice(1); if (RENDER[v]) S.view = v;
    try { S.csrf = (await fetch('/api/bootstrap', { credentials: 'same-origin', cache: 'no-store' }).then(r => r.json())).csrf; if (window.DMF) window.DMF.token = S.csrf; } catch (_) { }
    if (window.SVEstado) window.SVEstado($('main'), 'carregando', { texto: 'Carregando os dados do hospital…' });
    carregar(false);
  })();
})();
