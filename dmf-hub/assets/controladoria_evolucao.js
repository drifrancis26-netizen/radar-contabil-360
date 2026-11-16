/* Saldovera v3.0.145 — evolução das contas. Centavos inteiros; somente leitura. */
(function (root, factory) {
  'use strict';
  const lib = factory();
  if (typeof module === 'object' && module.exports) module.exports = lib;
  if (root) root.CTEvolucao = lib;
})(typeof window === 'object' ? window : null, function () {
  'use strict';
  const own = (o, k) => Object.prototype.hasOwnProperty.call(o || {}, k);
  const validMonth = s => /^\d{4}-(0[1-9]|1[0-2])$/.test(String(s || ''));
  const normalize = s => String(s || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
  const integer = v => Number.isSafeInteger(v);
  function months(from, to) {
    if (!validMonth(from) || !validMonth(to) || from > to) return [];
    const out = []; let y = +from.slice(0, 4), m = +from.slice(5);
    while (out.length < 240) {
      const key = String(y).padStart(4, '0') + '-' + String(m).padStart(2, '0');
      if (key > to) return out;
      out.push(key); m++; if (m === 13) { m = 1; y++; }
    }
    throw new Error('Selecione um intervalo de até 20 anos.');
  }
  function change(current, previous) {
    if (!integer(current) || !integer(previous)) return { delta: null, pct: null, state: 'missing' };
    const delta = current - previous;
    if (!integer(delta)) throw new Error('Variação fora da precisão monetária suportada.');
    if (current * previous < 0) return { delta, pct: null, state: 'reversal' };
    if (!previous) return { delta, pct: current === 0 ? 0 : null, state: current === 0 ? 'same' : 'zero' };
    return { delta, pct: delta / Math.abs(previous) * 100, state: delta ? 'change' : 'same' };
  }
  function checked(v) {
    if (v === null || v === undefined) return null;
    if (!integer(v)) throw new Error('Valor fora da precisão monetária suportada.');
    return v;
  }
  function value(context, code, month, metric) {
    const base = context.base || {}, account = (base.contas || {})[code] || {};
    if (context.cc && context.cc.centros && context.cc.centros.length && /^[34]/.test(account.c || '') &&
        !(base.cc && (base.cc.meses || []).includes(month))) return null;
    const row = ((context.mov || {})[month] || {})[code];
    if (!row) return null;
    if (metric === 'saldo') return (base.balancetes || {})[month] ? checked(row[3]) : null;
    const debit = checked(row[1]), credit = checked(row[2]);
    if (debit === null || credit === null) return null;
    const v = debit - credit, signed = (account.c || '')[0] === '3' ? -v : v;
    if (!integer(signed)) throw new Error('Movimento fora da precisão monetária suportada.');
    return signed;
  }
  function model(context, options) {
    const opts = options || {}, base = context.base || {};
    const ms = months(context.de, context.ate), metric = opts.metric === 'saldo' ? 'saldo' : 'movimento';
    const focus = ms.includes(opts.focus) ? opts.focus : ms[ms.length - 1] || '';
    const pos = ms.indexOf(focus), previous = pos > 0 ? ms[pos - 1] : '';
    const q = normalize(opts.query), group = opts.group === undefined ? 'resultado' : opts.group;
    const rows = Object.entries(base.contas || {}).filter(([, a]) => a.a).filter(([c, a]) =>
      (!group || (group === 'resultado' ? /^[34]/.test(a.c || '') : (a.c || '')[0] === group)) &&
      (!q || normalize(c + ' ' + a.c + ' ' + a.n).includes(q))).map(([code, account]) => {
      const values = ms.map(m => value(context, code, m, metric));
      const current = pos < 0 ? null : values[pos], prev = pos > 0 ? values[pos - 1] : null;
      return { code, name: account.n || code, classification: account.c || '', values, current,
        previous: prev, change: change(current, prev), available: values.filter(integer).length };
    }).filter(r => r.available);
    rows.sort((a, b) => (Math.abs(b.change.delta || 0) - Math.abs(a.change.delta || 0)) ||
      (Math.abs(b.current || 0) - Math.abs(a.current || 0)) || a.code.localeCompare(b.code, 'pt-BR', { numeric: true }));
    const selected = rows.find(r => r.code === opts.account) || rows[0] || null;
    const sources = ms.map(m => {
      const b = (base.balancetes || {})[m];
      if (b) return { month: m, kind: 'Balancete', name: b.nome || 'Balancete mensal', from: b.inicio || '', to: b.fim || '' };
      const files = ((base.razao || {}).arquivos || []).filter(f => (f.inicio || '').slice(0, 7) <= m && (f.fim || '').slice(0, 7) >= m);
      return { month: m, kind: files.length ? 'Razão' : 'Sem fonte', name: files.map(f => f.nome).join(' · '), from: '', to: '' };
    });
    return { months: ms, metric, focus, previous, rows, selected, sources, group,
      comparable: rows.filter(r => r.change.delta !== null).length,
      cc: context.ccRot || 'Todos os centros de custo', filtered: !!(context.cc && context.cc.centros && context.cc.centros.length) };
  }
  const svgNumber = n => Number(n).toFixed(2);
  function chart(values, labels, format, monthName, focus, esc) {
    const W = Math.max(880, labels.length * 64 + 106), H = 260, L = 82, R = 24, T = 20, B = 42;
    const points = values.filter(integer);
    if (!points.length) return '<p class="ce-empty">Sem valores documentados para esta conta e medida.</p>';
    const min = Math.min(0, ...points), max = Math.max(0, ...points), span = max - min || 1;
    const x = i => labels.length === 1 ? (L + W - R) / 2 : L + i * (W - L - R) / (labels.length - 1);
    const y = v => max === min ? (T + H - B) / 2 : T + (max - v) / span * (H - T - B);
    let path = '', open = false;
    values.forEach((v, i) => {
      if (!integer(v)) { open = false; return; }
      path += (open ? ' L ' : ' M ') + svgNumber(x(i)) + ' ' + svgNumber(y(v)); open = true;
    });
    const ticks = [...new Set([min, 0, max])];
    const grid = ticks.map(v => '<line class="' + (v === 0 ? 'ce-zero' : 'ce-gridline') + '" x1="' + L +
      '" x2="' + (W - R) + '" y1="' + svgNumber(y(v)) + '" y2="' + svgNumber(y(v)) + '"/><text class="ce-axis" x="' +
      (L - 10) + '" y="' + svgNumber(y(v) + 4) + '" text-anchor="end">' + esc(format(v)) + '</text>').join('');
    const dots = values.map((v, i) => {
      const label = monthName(labels[i]), tx = svgNumber(x(i));
      const axis = '<text class="ce-axis" x="' + tx + '" y="' + (H - 15) + '" text-anchor="middle">' +
        esc(label) + '</text>';
      if (!integer(v)) return axis + '<text class="ce-gap" x="' + tx + '" y="' + (H - B - 9) + '" text-anchor="middle">—</text>';
      return axis + '<g class="ce-point' + (focus === labels[i] ? ' is-focus' : '') + '" tabindex="0" role="button" data-ev-month="' +
        labels[i] + '" aria-label="' + esc(label + ': ' + format(v) + '. Comparar este mês.') + '"><title>' +
        esc(label + ': ' + format(v)) + '</title><circle class="ce-hit" cx="' + tx + '" cy="' + svgNumber(y(v)) +
        '" r="13"/><circle class="ce-dot" cx="' + tx + '" cy="' + svgNumber(y(v)) + '" r="' +
        (focus === labels[i] ? '6' : '4') + '"/></g>';
    }).join('');
    return '<svg class="ce-chart" style="min-width:' + Math.min(W, Math.max(560, labels.length * 64 + 106)) + 'px" viewBox="0 0 ' + W + ' ' + H +
      '" role="img" aria-label="Evolução mensal da conta selecionada. Valores exatos na tabela abaixo.">' +
      grid + '<path class="ce-line" d="' + path + '"/>' + dots + '</svg>';
  }
  function csvText(v) { return /^[=+\-@\t\r]/.test(String(v || '')) ? "'" + v : String(v || ''); }
  function csvRows(m, nameMonth) {
    const amount = v => integer(v) ? (v / 100).toFixed(2).replace('.', ',') : '';
    return [['Medida', m.metric === 'saldo' ? 'Saldo final do balancete (D positivo / C negativo)' : 'Movimento (receitas C-D; demais D-C)'],
      ['Centro de custo', csvText(m.cc)], ['Comparação', m.previous, m.focus],
      ['Código', 'Classificação', 'Conta', ...m.months.map(nameMonth), 'Variação R$', 'Variação %', 'Leitura'],
      ...m.rows.map(r => [csvText(r.code), csvText(r.classification), csvText(r.name), ...r.values.map(amount),
        amount(r.change.delta), r.change.pct === null ? '' : r.change.pct.toFixed(2).replace('.', ','), r.change.state])];
  }
  function create(x) {
    const { esc, money, curto, nomeMes, baixar } = x;
    const state = { metric: 'movimento', group: 'resultado', query: '', account: '', focus: '' };
    let current;
    const cash = v => integer(v) ? 'R$ ' + money(v) : '—';
    const percent = ch => ch.state === 'missing' ? 'Sem base comparável' : ch.state === 'reversal' ? 'Troca de sinal' :
      ch.state === 'zero' ? 'Base anterior zero' : (ch.pct > 0 ? '+' : '') +
      ch.pct.toLocaleString('pt-BR', { maximumFractionDigits: 1 }) + '%';
    const deltaText = ch => ch.delta === null ? '—' : (ch.delta > 0 ? '+' : '') + cash(ch.delta);
    function render() {
      const m = current = model(x.context(), state), r = m.selected;
      if (!m.months.length) return '<div class="ct-vazio"><h2>Selecione um período com dados</h2></div>';
      state.account = r ? r.code : ''; state.focus = m.focus;
      const option = (v, label, on) => '<option value="' + v + '"' + (on === v ? ' selected' : '') + '>' + esc(label) + '</option>';
      const controls = '<div class="ce-controls"><label>Medida<select data-ev-metric>' +
        option('movimento', 'Movimento do mês', state.metric) + option('saldo', 'Saldo final do balancete', state.metric) +
        '</select></label><label>Contas<select data-ev-group>' + [['resultado','Resultado'],['4','Custos e despesas'],['3','Receitas'],['1','Ativo'],['2','Passivo e patrimônio'],['','Todas']].map(a =>
        option(a[0], a[1], state.group)).join('') + '</select></label><label>Mês em foco<select data-ev-focus>' +
        m.months.map(k => option(k, nomeMes(k), m.focus)).join('') + '</select></label><label class="ce-search">Buscar conta<input data-ev-query type="search" placeholder="Código ou nome da conta" value="' +
        esc(state.query) + '"></label><button type="button" class="btn ghost small" data-ev-csv>Baixar análise CSV</button></div>';
      const header = '<header class="ce-header"><div><span class="ce-eyebrow">EVOLUÇÃO DAS CONTAS</span><h2>O que mudou, mês a mês</h2><p>' +
        esc(nomeMes(m.months[0]) + ' a ' + nomeMes(m.months[m.months.length - 1])) + ' · ' + esc(m.cc) +
        '</p></div><span class="ce-tag">Somente leitura</span></header>';
      const note = '<p class="ce-method">' + (m.metric === 'saldo' ?
        'Saldo final vem somente do balancete mensal. Valores devedores são positivos; credores, negativos. Saldos de meses diferentes não são somados.' :
        'Movimento líquido do mês: débito menos crédito; nas receitas, crédito menos débito. Não representa saldo final nem fluxo de caixa.') +
        (m.filtered ? ' O filtro de centro de custo recorta as contas de resultado; saldos patrimoniais permanecem consolidados.' : '') +
        ' Ausência de valor fica como “—”; zero significa zero documentado.</p>';
      if (!r) return '<div class="ce-root">' + header + controls + note +
        '<section class="ct-card ce-empty"><h3>Nenhuma conta com valores neste recorte</h3><p>Experimente outra medida, grupo ou busca. Saldo final exige balancete mensal; o Razão sozinho fornece movimentos.</p></section></div>';
      const vals = r.values.filter(integer), peak = vals.reduce((a, b) => Math.abs(a) >= Math.abs(b) ? a : b, vals[0]);
      const stats = '<div class="ce-kpis"><article><small>Conta selecionada</small><strong class="ce-account">' + esc(r.name) +
        '</strong><span>' + esc(r.code + ' · ' + r.classification) + '</span></article><article><small>' +
        esc(nomeMes(m.focus)) + '</small><strong>' + cash(r.current) + '</strong><span>' +
        (m.metric === 'saldo' ? 'saldo final documentado' : 'movimento do mês') + '</span></article><article><small>Variação contra ' +
        esc(m.previous ? nomeMes(m.previous) : 'mês anterior') + '</small><strong>' + deltaText(r.change) + '</strong><span>' +
        esc(percent(r.change)) + '</span></article><article><small>Maior magnitude no intervalo</small><strong>' +
        cash(peak) + '</strong><span>' + r.available + ' de ' + m.months.length + ' meses com valor</span></article></div>';
      const series = '<section class="ct-card ce-series"><header><div><h3>' + esc(r.name) +
        '</h3><small>Selecione um ponto para comparar o mês · valores em reais</small></div><button type="button" class="btn link small" data-ev-detail>Ver lançamentos →</button></header>' +
        '<div class="ce-chart-scroll">' + chart(r.values, m.months, v => 'R$ ' + curto(v), nomeMes, m.focus, esc) +
        '</div><div class="ct-scroll"><table class="ct-t ce-values"><caption class="ce-sr">Valores exatos da conta selecionada</caption><thead><tr>' +
        m.months.map(k => '<th scope="col">' + esc(nomeMes(k)) + '</th>').join('') + '</tr></thead><tbody><tr>' +
        r.values.map((v,i) => '<td class="num' + (m.months[i] === m.focus ? ' ce-focus' : '') + '">' + cash(v) + '</td>').join('') +
        '</tr></tbody></table></div></section>';
      const comparable = m.rows.filter(a => a.change.delta !== null && a.change.delta !== 0), top = comparable.slice(0,8);
      const max = Math.max(1, ...top.map(a => Math.abs(a.change.delta)));
      const movers = '<section class="ct-card ce-movers"><header><div><h3>Maiores variações em reais</h3><small>' +
        esc(m.previous ? nomeMes(m.previous) + ' → ' + nomeMes(m.focus) : 'Inclua o mês anterior no período para comparar') +
        ' · contas analíticas</small></div></header>' + (top.length ? '<ul>' + top.map(a =>
        '<li><button type="button" data-ev-select="' + esc(a.code) + '" aria-label="' + esc('Analisar ' + a.name) + '">' +
        '<span class="ce-mover-name">' + esc(a.name) + '<small>' + esc(a.code) + '</small></span><span class="ce-diverging ' +
        (a.change.delta > 0 ? 'increase' : 'decrease') + '"><i style="width:' + svgNumber(Math.abs(a.change.delta)/max*48) +
        '%"></i></span><span class="num">' + deltaText(a.change) + '</span></button></li>').join('') + '</ul>' :
        '<p class="ce-empty">Sem variação documentada entre dois meses consecutivos neste recorte.</p>') +
        '<p class="ce-legend">Petróleo: aumento · terracota: redução. A direção, isoladamente, não indica erro ou melhora.</p></section>';
      const shown = m.rows.slice(0,20);
      const heatmap = '<section class="ct-card ce-map"><header><div><h3>Mapa de variações mensais</h3><small>' +
        shown.length + ' de ' + m.rows.length + ' contas · ordenadas pela variação em reais do mês em foco · CSV traz todas</small></div></header><div class="ct-scroll"><table class="ct-t"><thead><tr><th scope="col">Conta</th>' +
        m.months.map(k => '<th scope="col" class="v">' + esc(nomeMes(k)) + '</th>').join('') + '<th scope="col" class="v">Δ em reais</th></tr></thead><tbody>' +
        shown.map(a => '<tr' + (a.code === r.code ? ' class="ce-selected"' : '') + '><th scope="row"><button type="button" class="ce-account-btn" data-ev-select="' +
          esc(a.code) + '">' + esc(a.name) + '<small>' + esc(a.code + ' · ' + a.classification) + '</small></button></th>' +
          a.values.map((v,i) => {
            const ch = change(v, i ? a.values[i-1] : null), dir = ch.delta > 0 ? 'increase' : ch.delta < 0 ? 'decrease' : '';
            return '<td class="v"><button type="button" class="ce-cell ' + dir + '" data-ev-select="' + esc(a.code) +
              '" data-ev-at="' + m.months[i] + '" title="' + esc(cash(v) + ' · ' + percent(ch) + ' · Δ ' + deltaText(ch)) + '">' +
              esc(percent(ch)) + '</button></td>';
          }).join('') + '<td class="v num">' + deltaText(a.change) + '</td></tr>').join('') + '</tbody></table></div>' +
        '<p class="ce-legend">Percentual = (atual − anterior) ÷ |anterior|. Base zero e troca de sinal têm indicação própria. A comparação usa o mês calendário anterior.</p></section>';
      const sources = '<details class="ce-sources"><summary>Fontes e cobertura · ' + m.comparable + ' contas comparáveis em ' +
        esc(nomeMes(m.focus)) + '</summary><ul>' + m.sources.map(s => '<li><b>' + esc(nomeMes(s.month)) + '</b> · ' +
        esc(s.kind) + (s.name ? ': ' + esc(s.name) : '') + (s.from ? ' · ' + esc(s.from + ' a ' + s.to) : '') +
        (m.filtered && !((x.context().base.cc || {}).meses || []).includes(s.month) ? ' · sem cobertura de centro de custo para resultado' : '') +
        '</li>').join('') + '</ul><p>O mesmo mês usa a fonte já escolhida pela Controladoria; Balancete e Razão não são somados entre si. Somente contas analíticas entram nesta análise.</p></details>';
      return '<div class="ce-root">' + header + controls + note + stats + '<div class="ce-layout">' + series + movers + '</div>' + heatmap + sources + '</div>';
    }
    function bind(root, redraw) {
      const one = s => root.querySelector(s);
      const changeControl = (sel, key) => { const el = one(sel); if (el) el.onchange = () => { state[key] = el.value; redraw(); }; };
      changeControl('[data-ev-metric]', 'metric'); changeControl('[data-ev-group]', 'group'); changeControl('[data-ev-focus]', 'focus');
      const query = one('[data-ev-query]');
      if (query) query.oninput = () => { state.query = query.value; clearTimeout(bind.timer); bind.timer = setTimeout(() => {
        redraw(); const fresh = one('[data-ev-query]'); if (fresh) { fresh.focus(); const n=fresh.value.length; try { fresh.setSelectionRange(n,n); } catch (_) {} }
      }, 180); };
      root.querySelectorAll('[data-ev-select]').forEach(b => b.onclick = () => {
        state.account = b.dataset.evSelect; if (b.dataset.evAt) state.focus = b.dataset.evAt; redraw();
      });
      root.querySelectorAll('[data-ev-month]').forEach(b => {
        const select = () => { state.focus = b.dataset.evMonth; redraw(); };
        b.onclick = select; b.onkeydown = e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); select(); } };
      });
      const detail = one('[data-ev-detail]'); if (detail) detail.onclick = () => {
        if (current.selected) x.detail(current.selected.code, current.focus);
      };
      const csv = one('[data-ev-csv]'); if (csv) csv.onclick = () => baixar('evolucao_contas_' + current.metric + '_' +
        current.focus + '.csv', csvRows(current, nomeMes));
    }
    return { render, bind, state };
  }
  return { months, change, value, model, chart, csvRows, create };
});
