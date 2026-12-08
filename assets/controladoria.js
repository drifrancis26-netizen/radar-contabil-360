/* Saldovera — Controladoria (v3.0.71: + orçamento e encargos/contas da folha). Lê os "fatos" gerenciais do servidor (centavos inteiros) e cruza tudo no navegador:
   Painel (indicadores e variações), Explorar (tabela móvel: arraste os campos), Balancete gerencial e Fontes. Só leitura. */
(function () {
  'use strict';
  const $ = id => document.getElementById(id), enc = encodeURIComponent;
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const S = { cid: (window.DMF || {}).cid || new URLSearchParams(location.search).get('c') || '', csrf: '', F: {}, meses: [], mes: '', tab: 'painel',
              visoes: [], pv: null, abertos: new Set(), bal: null, fontes: null };
  const IX = { mes: 0, data: 1, centro: 2, pessoa: 3, categoria: 4, tipo: 5, natureza: 6, conta: 7, doc: 8, detalhe: 9, valor: 10 };
  const FIXOS = { mes: 'Mês', data: 'Dia', doc: 'Documento', conta: 'Conta contábil' };
  const CUSTO = 'Entra no custo';
  const NF = new Intl.NumberFormat('pt-BR', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  const money = c => (c < 0 ? '−' : '') + NF.format(Math.abs(c) / 100);
  const curto = c => { const a = Math.abs(c) / 100, s = c < 0 ? '−' : ''; return a >= 1e6 ? s + (a / 1e6).toLocaleString('pt-BR', { maximumFractionDigits: 2 }) + ' mi' : a >= 1e4 ? s + (a / 1e3).toLocaleString('pt-BR', { maximumFractionDigits: 1 }) + ' mil' : s + NF.format(a); };
  const MESES = ['', 'jan', 'fev', 'mar', 'abr', 'mai', 'jun', 'jul', 'ago', 'set', 'out', 'nov', 'dez'];
  const nomeMes = m => /^\d{4}-\d{2}$/.test(m) ? `${MESES[+m.slice(5)]}/${m.slice(2, 4)}` : m;
  const dataBr = d => /^\d{4}-\d{2}-\d{2}$/.test(d) ? `${d.slice(8)}/${d.slice(5, 7)}/${d.slice(0, 4)}` : d;
  const rot = (dim, v) => dim === 'mes' ? nomeMes(v) : dim === 'data' ? dataBr(v) : (v || '(sem informação)');
  const A = () => '/api/v22/company/' + enc(S.cid) + '/controladoria';
  let tt; const toast = (m, e) => { if (window.SVToast) { window.SVToast(m, e ? 'erro' : 'ok'); return; } const t = $('toast'); if (!t) return; t.textContent = m; t.className = 'toast' + (e ? ' err' : ''); t.hidden = false; t.onclick = () => { t.hidden = true; }; clearTimeout(tt); tt = setTimeout(() => { t.hidden = true; }, e ? 9000 : 4500); };
  /* a2: pergunta/confirmação únicas (SVPergunta/SVConfirma, carregados pelo nav.js).
     Se ainda não carregaram, a ação é cancelada em segurança — nunca cai no prompt()/confirm() nativo. */
  const pergunta = (t, r, v) => window.SVPergunta ? window.SVPergunta(t, r, v) : Promise.resolve(null);
  const confirma = m => window.SVConfirma ? window.SVConfirma(m) : Promise.resolve(false);

  async function api(path, opts = {}) {
    const headers = { ...(opts.headers || {}) };
    if (opts.method && opts.method !== 'GET') headers['x-dmf-csrf'] = S.csrf;
    if (opts.json !== undefined) { headers['content-type'] = 'application/json'; opts = { ...opts, body: JSON.stringify(opts.json) }; }
    const r = await fetch(path, { credentials: 'same-origin', cache: 'no-store', ...opts, headers });
    if ((r.status === 401 || r.status === 403) && !opts._rep) {
      try { S.csrf = (await fetch('/api/bootstrap', { credentials: 'same-origin', cache: 'no-store' }).then(x => x.json())).csrf; } catch (_) {}
      return api(path, { ...opts, _rep: true });
    }
    const b = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(typeof b.detail === 'string' ? b.detail : 'Não foi possível concluir a operação');
    return b;
  }

  /* ---------- dados ---------- */
  const val = (f, row, dim) => S.F[f].dic[row[IX[dim]]];
  const dimsDe = f => { const d = S.F[f].dims; return ['mes', ...Object.keys(d), ...(f === 'compras' || f === 'contabil' ? ['conta'] : []), 'doc', 'data'].filter((x, i, a) => a.indexOf(x) === i); };
  const rotDim = (f, d) => FIXOS[d] || (S.F[f].dims[d]) || d;
  const temFonte = f => S.F[f] && S.F[f].rows.length;
  function soma(f, filtro, dim) {              // Map chave -> centavos
    const m = new Map(); if (!temFonte(f)) return m;
    for (const r of S.F[f].rows) { if (filtro && !filtro(r)) continue; const k = dim ? val(f, r, dim) : ''; m.set(k, (m.get(k) || 0) + r[IX.valor]); }
    return m;
  }

  async function carregar() {
    if (window.SVEstado) window.SVEstado($('main'), 'carregando', { texto: 'Juntando o que já está importado…' });
    else $('main').innerHTML = '<div class="sv-esqueleto" role="status">Juntando o que já está importado…</div><p class="muted">Juntando o que já está importado…</p>';
    const de = $('pDe').value, ate = $('pAte').value;
    const d = await api(A() + '/fatos' + (de || ate ? `?de=${enc(de)}&ate=${enc(ate)}` : ''));
    S.F = d.fontes; S.pend = d.pendentes_contabil;
    S.meses = [...new Set(Object.values(S.F).flatMap(x => x.meses))].sort();
    if (!S.mes || !S.meses.includes(S.mes)) S.mes = S.meses[S.meses.length - 1] || '';
    S.bal = null; S.bd = null;
  }
  async function periodoInicial() {
    const f = await api(A() + '/fontes'); S.fontes = f;
    const ms = f.meses, opts = ms.map(m => `<option value="${m}">${nomeMes(m)}</option>`).join('');
    $('pDe').innerHTML = opts; $('pAte').innerHTML = opts;
    if (ms.length) { $('pDe').value = ms[Math.max(0, ms.length - 12)]; $('pAte').value = ms[ms.length - 1]; $('periodo').hidden = false; }
  }

  /* ---------- composição (diálogo de detalhe) ---------- */
  function detalhe(titulo, sub, f, rows) {
    const d = S.F[f].dims, cols = ['data', 'centro', 'pessoa', 'categoria', 'tipo', 'natureza', 'doc', 'detalhe'].filter(c => rows.some(r => val(f, r, c)));
    const ord = [...rows].sort((a, b) => Math.abs(b[IX.valor]) - Math.abs(a[IX.valor]));
    const tot = rows.reduce((s, r) => s + r[IX.valor], 0), LIM = 400;
    $('detTit').textContent = titulo; $('detSub').textContent = sub || '';
    $('detCorpo').innerHTML = `<table class="ct-t ct-det"><thead><tr>${cols.map(c => `<th>${esc(rotDim(f, c) === c ? (c === 'detalhe' ? 'Detalhe' : c) : rotDim(f, c))}</th>`).join('')}<th class="v">Valor</th></tr></thead>
      <tbody>${ord.slice(0, LIM).map(r => `<tr>${cols.map(c => `<td${c === 'detalhe' || c === 'natureza' ? ' class="small"' : ''}>${esc(c === 'data' ? dataBr(val(f, r, c)) : val(f, r, c))}</td>`).join('')}<td class="v num${r[IX.valor] < 0 ? ' neg' : ''}">${money(r[IX.valor])}</td></tr>`).join('')}</tbody></table>`;
    $('detTot').textContent = `${rows.length.toLocaleString('pt-BR')} linha${rows.length === 1 ? '' : 's'} · total ${money(tot)}` + (rows.length > LIM ? ` · mostrando as ${LIM} maiores (o CSV traz todas)` : '');
    $('detCsv').onclick = () => baixar(titulo.replace(/[^\w À-ÿ-]+/g, ' ').trim().slice(0, 60) + '.csv',
      [[...cols.map(c => rotDim(f, c)), 'Valor'], ...ord.map(r => [...cols.map(c => val(f, r, c)), (r[IX.valor] / 100).toFixed(2).replace('.', ',')])]);
    $('dlgDet').showModal();
  }
  function baixar(nome, linhas) {
    const csv = '﻿' + linhas.map(l => l.map(c => `"${String(c ?? '').replace(/"/g, '""')}"`).join(';')).join('\r\n');
    const a = document.createElement('a'); a.href = URL.createObjectURL(new Blob([csv], { type: 'text/csv;charset=utf-8' })); a.download = nome; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 2000);
  }

  /* ---------- variação ---------- */
  function delta(atual, antes, inverso) {       // inverso: subir é ruim (gasto)
    if (antes == null) return '<span class="ct-dl nd">sem mês anterior</span>';
    const d = atual - antes; if (!d) return '<span class="ct-dl nd">= igual</span>';
    const pct = antes ? Math.abs(d / antes * 100) : null, sobe = d > 0;
    return `<span class="ct-dl ${sobe === !!inverso ? 'ruim' : 'bom'}" title="mês anterior: ${money(antes)}">${sobe ? '▲' : '▼'} ${curto(Math.abs(d))}${pct != null ? ` (${pct.toLocaleString('pt-BR', { maximumFractionDigits: 1 })}%)` : ''}</span>`;
  }
  function spark(serie, mesAtual) {             // colunas finas, uma cor; o mês em foco fica cheio
    const max = Math.max(1, ...serie.map(([, v]) => Math.abs(v))), w = 9, g = 3, H = 34;
    return `<svg class="ct-spark" width="${serie.length * (w + g)}" height="${H}" role="img" aria-label="Evolução mensal">${serie.map(([m, v], i) => {
      const h = Math.max(2, Math.round(Math.abs(v) / max * (H - 2)));
      return `<rect x="${i * (w + g)}" y="${H - h}" width="${w}" height="${h}" rx="2" class="${m === mesAtual ? 'on' : ''}"><title>${nomeMes(m)}: ${money(v)}</title></rect>`;
    }).join('')}</svg>`;
  }

  /* ---------- Painel ---------- */
  const KPIS = [
    ['folha', 'Custo da folha', 'proventos + FGTS (+ encargos estimados, se configurados)', m => soma('folha', r => val('folha', r, 'detalhe') === CUSTO && val('folha', r, 'mes') === m).get('') || 0, true, 'folha_cc'],
    ['compras', 'Compras e serviços', 'notas provisionadas (MV + XML)', m => (soma('compras', r => val('compras', r, 'mes') === m).get('') || 0) + (soma('notas_xml', r => val('notas_xml', r, 'mes') === m).get('') || 0), true, 'compras_setor'],
    ['financeiro', 'Pago no financeiro', 'saídas do relatório financeiro', m => -(soma('financeiro', r => r[IX.valor] < 0 && val('financeiro', r, 'mes') === m).get('') || 0), true, 'fin_fav'],
    ['extratos', 'Saídas nos bancos', 'débitos dos extratos', m => -(soma('extratos', r => r[IX.valor] < 0 && val('extratos', r, 'mes') === m).get('') || 0), true, 'ext_hist'],
    ['extratos', 'Entradas nos bancos', 'créditos dos extratos', m => soma('extratos', r => r[IX.valor] > 0 && val('extratos', r, 'mes') === m).get('') || 0, false, 'ext_ent'],
  ];
  const temMes = (f, m) => temFonte(f) && S.F[f].meses.includes(m);
  const fontesDoKpi = k => k === 'compras' ? ['compras', 'notas_xml'] : [k];
  function barras(titulo, sub, f, filtro, dim, preset, abs) {
    const m = soma(f, filtro, dim); if (!m.size) return '';
    let itens = [...m].map(([k, v]) => [k, abs ? Math.abs(v) : v]).filter(([, v]) => v).sort((a, b) => Math.abs(b[1]) - Math.abs(a[1]));
    const total = itens.reduce((s, [, v]) => s + v, 0), TOP = 8, resto = itens.slice(TOP);
    const max = Math.max(1, ...itens.map(([, v]) => Math.abs(v)));
    const lin = ([k, v], outros) => `<li ${outros ? '' : `data-bar="${esc(k)}"`} tabindex="${outros ? -1 : 0}" title="${esc(rot(dim, k))}: ${money(v)}${total ? ` · ${(v / total * 100).toFixed(1).replace('.', ',')}% do total` : ''}">
        <span class="b-n${!outros && /^\(.*\)$/.test(String(k)) ? ' sem-nome' : ''}">${esc(outros ? `Outros (${resto.length})` : rot(dim, k))}</span><span class="b-t"><i style="width:${Math.max(1, Math.abs(v) / max * 100)}%"${outros ? ' class="o"' : ''}></i></span><span class="b-v num">${curto(v)}</span><span class="b-p num">${total ? (v / total * 100).toFixed(0) + '%' : ''}</span></li>`;
    return `<section class="ct-card" data-f="${f}" data-dim="${dim}"><header><div><h3>${esc(titulo)}</h3><small>${esc(sub)} · total ${money(total)}</small></div>${preset ? `<button type="button" class="btn link" data-preset="${preset}">Explorar →</button>` : ''}</header>
      <ul class="ct-bars">${itens.slice(0, TOP).map(x => lin(x)).join('')}${resto.length ? lin(['', resto.reduce((s, [, v]) => s + v, 0)], true) : ''}</ul></section>`;
  }
  // v3.0.83: leitura do mês em uma frase (o indicador que mais variou), no mesmo desenho do Radar
  function leitura(m, ant) {
    if (!ant) return '';
    let melhor = null;
    for (const [f, nome, , fn, inv] of KPIS) {
      if (!fontesDoKpi(f).some(x => temMes(x, m)) || !fontesDoKpi(f).some(x => temMes(x, ant))) continue;
      const v = fn(m), va = fn(ant); if (!va) continue;
      const p = (v - va) / Math.abs(va);
      if (!melhor || Math.abs(p) > Math.abs(melhor.p)) melhor = { nome, v, va, p, inv };
    }
    if (!melhor || !melhor.p) return '';
    const sobe = melhor.p > 0, pct = Math.abs(melhor.p * 100).toLocaleString('pt-BR', { maximumFractionDigits: 1 });
    const bom = sobe !== !!melhor.inv;
    return `<section class="ct-leitura" aria-label="Leitura do mês"><span class="ct-l-k">O que mais mudou em ${esc(nomeMes(m))}</span>
      <p><b>${esc(melhor.nome)}</b>: ${sobe ? 'alta' : 'queda'} de <span class="mark">${pct}%</span> — ${esc(money(melhor.v))} contra ${esc(money(melhor.va))} em ${esc(nomeMes(ant))}.</p>
      <span class="ct-l-s ${bom ? 'bom' : 'ruim'}">${bom ? 'variação favorável' : 'merece atenção'}</span></section>`;
  }
  function painel() {
    if (!S.meses.length) return vazio();
    const m = S.mes, i = S.meses.indexOf(m), ant = i > 0 ? S.meses[i - 1] : null, noMes = f => r => val(f, r, 'mes') === m;
    const cards = KPIS.map(([f, nome, sub, fn, inv, preset]) => {
      const tem = fontesDoKpi(f).some(x => temMes(x, m)); if (!fontesDoKpi(f).some(temFonte)) return '';
      const v = fn(m), va = ant && fontesDoKpi(f).some(x => temMes(x, ant)) ? fn(ant) : null;
      return `<article class="ct-kpi${tem ? '' : ' sem'}"><small>${esc(nome)}</small><b class="num">${tem ? money(v) : '—'}</b>
        <div class="k-l">${tem ? delta(v, va, inv) : '<span class="ct-dl nd">sem dados em ' + nomeMes(m) + '</span>'}${spark(S.meses.map(x => [x, fn(x)]), m)}</div>
        <footer><span>${esc(sub)}</span><button type="button" class="btn link" data-preset="${preset}">Abrir</button></footer></article>`;
    }).join('');
    const evol = `<section class="ct-card wide"><header><div><h3>Evolução mensal</h3><small>os mesmos indicadores, mês a mês; a última coluna compara ${nomeMes(m)} com o mês anterior</small></div></header>
      <div class="ct-scroll"><table class="ct-t"><thead><tr><th>Indicador</th>${S.meses.map(x => `<th class="v${x === m ? ' foco' : ''}">${nomeMes(x)}</th>`).join('')}<th class="v">Variação</th></tr></thead><tbody>
      ${KPIS.filter(([f]) => fontesDoKpi(f).some(temFonte)).map(([f, nome, , fn, inv]) => `<tr><th>${esc(nome)}</th>${S.meses.map(x => `<td class="v num${x === m ? ' foco' : ''}">${fontesDoKpi(f).some(y => temMes(y, x)) ? money(fn(x)) : '—'}</td>`).join('')}<td class="v">${ant && fontesDoKpi(f).some(y => temMes(y, m)) && fontesDoKpi(f).some(y => temMes(y, ant)) ? delta(fn(m), fn(ant), inv) : ''}</td></tr>`).join('')}
      </tbody></table></div></section>`;
    const blocos = [
      barras('Folha por centro de custo', `custo de ${nomeMes(m)}`, 'folha', r => noMes('folha')(r) && val('folha', r, 'detalhe') === CUSTO, 'centro', 'folha_cc'),
      barras('Custo da folha por natureza', `salários, adicionais, férias, rescisões e FGTS de ${nomeMes(m)}`, 'folha', r => noMes('folha')(r) && val('folha', r, 'detalhe') === CUSTO, 'natureza', 'folha_nat'),
      barras('Compras e serviços por setor', `notas do MV de ${nomeMes(m)}`, 'compras', noMes('compras'), 'centro', 'compras_setor'),
      barras('Compras por conta / estoque do MV', `para onde o MV mandou em ${nomeMes(m)}`, 'compras', noMes('compras'), 'categoria', 'compras_conta'),
      barras('Maiores fornecedores', `notas do MV de ${nomeMes(m)}`, 'compras', noMes('compras'), 'pessoa', 'compras_forn'),
      barras('Serviços e notas dos XML', `por fornecedor em ${nomeMes(m)}`, 'notas_xml', noMes('notas_xml'), 'pessoa', 'xml_forn'),
      barras('Pagamentos por favorecido', `saídas do financeiro em ${nomeMes(m)}`, 'financeiro', r => noMes('financeiro')(r) && r[IX.valor] < 0, 'pessoa', 'fin_fav', true),
      barras('Saídas dos bancos por histórico', `extratos de ${nomeMes(m)}`, 'extratos', r => noMes('extratos')(r) && r[IX.valor] < 0, 'categoria', 'ext_hist', true),
    ].join('');
    return `<div class="ct-barra"><label>Mês em foco <select id="mesFoco">${S.meses.map(x => `<option value="${x}"${x === m ? ' selected' : ''}>${nomeMes(x)}</option>`).join('')}</select></label>
        <span class="muted small">${ant ? `Variações contra ${nomeMes(ant)}.` : 'Importe mais de um mês para ver variações.'} Clique numa barra para ver a composição.</span></div>
      ${leitura(m, ant)}<div class="ct-kpis">${cards}</div><div class="ct-grid">${evol}${blocos}</div>`;
  }
  const vazio = () => `<div class="ct-vazio"><h2>Ainda não há dados para a controladoria</h2><p>A controladoria usa o que já está importado nesta empresa: notas do MV e dos XML (Provisões), relatório financeiro e extratos (Conciliação), e a folha por centro de custo, que entra pela aba <b>Fontes</b>.</p><button type="button" class="btn primary" data-ir="fontes">Ir para Fontes</button></div>`;

  /* ---------- Explorar: tabela móvel ---------- */
  const PRESETS = {
    folha_cc: ['Folha: custo por centro de custo', { fonte: 'folha', linhas: ['centro', 'pessoa'], coluna: 'mes', filtros: { detalhe: [CUSTO] } }],
    folha_nat: ['Folha: natureza × centro de custo', { fonte: 'folha', linhas: ['natureza', 'categoria'], coluna: 'centro', filtros: { detalhe: [CUSTO] } }],
    folha_emp: ['Folha: por empregado e rubrica', { fonte: 'folha', linhas: ['pessoa', 'categoria'], coluna: 'tipo', filtros: {} }],
    compras_setor: ['Compras: setor × conta do MV', { fonte: 'compras', linhas: ['centro', 'categoria', 'pessoa'], coluna: 'mes', filtros: {} }],
    compras_conta: ['Compras: conta do MV × fornecedor', { fonte: 'compras', linhas: ['categoria', 'pessoa'], coluna: 'mes', filtros: {} }],
    compras_forn: ['Compras: maiores fornecedores', { fonte: 'compras', linhas: ['pessoa', 'doc'], coluna: 'mes', filtros: {} }],
    xml_forn: ['XML: fornecedor × serviço', { fonte: 'notas_xml', linhas: ['pessoa', 'categoria'], coluna: 'mes', filtros: {} }],
    fin_fav: ['Financeiro: pago por favorecido', { fonte: 'financeiro', linhas: ['pessoa', 'categoria'], coluna: 'mes', filtros: { tipo: ['Saída'] } }],
    ext_hist: ['Extratos: saídas por histórico', { fonte: 'extratos', linhas: ['categoria', 'centro'], coluna: 'mes', filtros: { tipo: ['Saída'] } }],
    ext_ent: ['Extratos: entradas por histórico', { fonte: 'extratos', linhas: ['categoria', 'centro'], coluna: 'mes', filtros: { tipo: ['Entrada'] } }],
    cont_grupo: ['Contábil: grupo › conta (débito − crédito)', { fonte: 'contabil', linhas: ['natureza', 'categoria'], coluna: 'mes', filtros: {} }],
    cont_cc: ['Contábil: centro de custo × conta', { fonte: 'contabil', linhas: ['centro', 'categoria'], coluna: 'mes', filtros: { tipo: ['Débito'] } }],
  };
  const padrao = c => ({ fonte: 'folha', linhas: [], coluna: 'mes', medida: 'soma', filtros: {}, busca: '', pct: false, vari: true, ordem: null, ...JSON.parse(JSON.stringify(c || {})) });
  const chavePv = () => 'sv.ctrl.pv.' + S.cid;
  function abrirPreset(k) { S.pv = padrao(PRESETS[k][1]); S.pv.nome = PRESETS[k][0]; if (!temFonte(S.pv.fonte)) { const f = Object.keys(S.F).find(temFonte); if (f) S.pv = padrao({ fonte: f, linhas: [dimsDe(f)[1]] }); } S.abertos = new Set(); ir('explorar'); }
  const guardarPv = () => { try { localStorage.setItem(chavePv(), JSON.stringify(S.pv)); } catch (_) {} };
  function pvInicial() {
    try { const g = JSON.parse(localStorage.getItem(chavePv()) || 'null'); if (g && temFonte(g.fonte)) return padrao(g); } catch (_) {}
    const f = ['folha', 'compras', 'notas_xml', 'financeiro', 'extratos', 'contabil'].find(temFonte);
    const k = Object.keys(PRESETS).find(x => PRESETS[x][1].fonte === f);
    return padrao(k ? PRESETS[k][1] : { fonte: f || 'folha' });
  }
  function linhasFiltradas(pv, semDim) {
    const f = pv.fonte, fs = Object.entries(pv.filtros || {}).filter(([d, vs]) => d !== semDim && vs && vs.length).map(([d, vs]) => [IX[d], new Set(vs.map(v => S.F[f].dic.indexOf(v)))]);
    const q = (pv.busca || '').trim().toLowerCase(), dic = S.F[f].dic;
    return S.F[f].rows.filter(r => fs.every(([i, set]) => set.has(r[i])) && (!q || [2, 3, 4, 6, 8, 9].some(i => (dic[r[i]] || '').toLowerCase().includes(q))));
  }
  function cubo(pv) {
    const f = pv.fonte, rows = linhasFiltradas(pv), col = pv.coluna, niveis = pv.linhas;
    const raiz = { k: '', kids: new Map(), c: new Map(), s: 0, n: 0 }, colTot = new Map();
    for (const r of rows) {
      const ck = col ? val(f, r, col) : '', v = r[IX.valor];
      colTot.set(ck, (colTot.get(ck) || 0) + v);
      let no = raiz;
      for (let i = 0; i <= niveis.length; i++) {
        no.s += v; no.n++;
        const c = no.c.get(ck) || [0, 0]; c[0] += v; c[1]++; no.c.set(ck, c);
        if (i === niveis.length) break;
        const k = val(f, r, niveis[i]); let fi = no.kids.get(k);
        if (!fi) { fi = { k, kids: new Map(), c: new Map(), s: 0, n: 0 }; no.kids.set(k, fi); }
        no = fi;
      }
    }
    let cols = [...colTot.keys()];
    if (col === 'mes' || col === 'data') cols.sort(); else cols.sort((a, b) => Math.abs(colTot.get(b)) - Math.abs(colTot.get(a)));
    const LIM = 14; let outros = null;
    if (col && cols.length > LIM && col !== 'mes') { outros = new Set(cols.slice(LIM)); cols = cols.slice(0, LIM); }
    return { raiz, cols, outros, rows };
  }
  const med = (pv, c) => !c ? 0 : pv.medida === 'qtd' ? c[1] : pv.medida === 'media' ? (c[1] ? Math.round(c[0] / c[1]) : 0) : c[0];
  const fmt = (pv, v) => pv.medida === 'qtd' ? v.toLocaleString('pt-BR') : money(v);
  function celOutros(no, outros) { let s = 0, n = 0; for (const k of outros) { const c = no.c.get(k); if (c) { s += c[0]; n += c[1]; } } return [s, n]; }
  function explorar() {
    if (!Object.keys(S.F).some(temFonte)) return vazio();
    const pv = S.pv = S.pv || pvInicial(), f = pv.fonte, dims = dimsDe(f);
    pv.linhas = pv.linhas.filter(d => dims.includes(d)); if (pv.coluna && !dims.includes(pv.coluna)) pv.coluna = '';
    const livres = dims.filter(d => !pv.linhas.includes(d) && d !== pv.coluna);
    const chip = (d, zona) => `<span class="ct-chip${(pv.filtros[d] || []).length ? ' filt' : ''}" draggable="true" data-dim="${d}" data-zona="${zona}" tabindex="0" title="Arraste para Linhas ou Colunas — ou pressione Enter para pôr em Linhas">
        <b data-add="${d}">${esc(rotDim(f, d))}</b><button type="button" data-filtro="${d}" title="Filtrar ${esc(rotDim(f, d))}" aria-label="Filtrar ${esc(rotDim(f, d))}">▾${(pv.filtros[d] || []).length ? `<i>${pv.filtros[d].length}</i>` : ''}</button>${zona !== 'livre' ? `<button type="button" data-tira="${d}" aria-label="Tirar ${esc(rotDim(f, d))}">×</button>` : ''}</span>`;
    const { raiz, cols, outros, rows } = cubo(pv);
    const colsR = [...cols, ...(outros ? ['\u0000outros'] : [])];
    const cel = (no, ck) => ck === '\u0000outros' ? celOutros(no, outros) : no.c.get(ck);
    const totCol = ck => med(pv, cel(raiz, ck)), totGeral = med(pv, [raiz.s, raiz.n]);
    const ordCol = pv.ordem;
    const filhos = (no, nivel) => {
      const dim = pv.linhas[nivel]; let ks = [...no.kids.values()];
      const chave = n => ordCol && ordCol.col !== '\u0000tot' ? med(pv, cel(n, ordCol.col)) : med(pv, [n.s, n.n]);
      if (ordCol && ordCol.col === '\u0000rot' || (!ordCol && (dim === 'mes' || dim === 'data'))) ks.sort((a, b) => String(a.k).localeCompare(String(b.k), 'pt-BR', { numeric: true }) * ((ordCol || {}).dir || 1));
      else ks.sort((a, b) => (Math.abs(chave(b)) - Math.abs(chave(a))) * ((ordCol || {}).dir === 1 ? -1 : 1));
      return ks;
    };
    const linhasHtml = [], achat = [];
    const desenha = (no, nivel, caminho) => {
      for (const fi of filhos(no, nivel)) {
        const cam = [...caminho, fi.k], id = cam.join('\u0001'), temFilho = nivel < pv.linhas.length - 1, aberto = S.abertos.has(id) || S.tudoAberto;
        const tot = med(pv, [fi.s, fi.n]);
        let antes = null;
        const tds = colsR.map((ck, i) => {
          const v = med(pv, cel(fi, ck)), tc = totCol(ck);
          let extra = '';
          if (pv.pct && pv.medida === 'soma' && tc) extra += `<small>${(v / tc * 100).toFixed(1).replace('.', ',')}%</small>`;
          if (pv.vari && pv.coluna === 'mes' && i > 0 && pv.medida !== 'qtd' && (v || antes)) { const d = v - antes; if (d) extra += `<small class="${d > 0 ? 'up' : 'dn'}">${d > 0 ? '▲' : '▼'} ${antes ? Math.abs(d / antes * 100).toFixed(0) + '%' : 'novo'}</small>`; }
          antes = v;
          return `<td class="v num${v < 0 ? ' neg' : ''}" data-cel="${esc(id)}" data-col="${esc(ck)}">${v ? fmt(pv, v) : '<span class="z">—</span>'}${extra}</td>`;
        }).join('');
        linhasHtml.push(`<tr class="n${nivel}" data-id="${esc(id)}"><th style="--n:${nivel}">${temFilho ? `<button type="button" class="tg" data-tg="${esc(id)}" aria-expanded="${aberto}">${aberto ? '▾' : '▸'}</button>` : '<i class="tg0"></i>'}<span title="${esc(rot(pv.linhas[nivel], fi.k))}">${esc(rot(pv.linhas[nivel], fi.k))}</span></th>${tds}${pv.coluna ? `<td class="v num tot${tot < 0 ? ' neg' : ''}" data-cel="${esc(id)}" data-col="\u0000tot">${fmt(pv, tot)}</td>` : ''}</tr>`);
        achat.push([nivel, cam, colsR.map(ck => med(pv, cel(fi, ck))), tot]);
        if (temFilho && aberto) desenha(fi, nivel + 1, cam);
      }
    };
    if (pv.linhas.length) desenha(raiz, 0, []);
    S._achat = achat; S._colsR = colsR;
    const th = (ck, r) => `<th class="v ord${ordCol && ordCol.col === ck ? ' on' : ''}" data-ord="${esc(ck)}" title="Ordenar por esta coluna">${esc(r)}${ordCol && ordCol.col === ck ? (ordCol.dir === 1 ? ' ↑' : ' ↓') : ''}</th>`;
    const cab = `<tr><th class="ord${ordCol && ordCol.col === '\u0000rot' ? ' on' : ''}" data-ord="\u0000rot">${pv.linhas.map(d => esc(rotDim(f, d))).join(' › ') || '—'}</th>${colsR.map(ck => th(ck, ck === '\u0000outros' ? `Outros (${outros.size})` : pv.coluna ? rot(pv.coluna, ck) : (pv.medida === 'qtd' ? 'Quantidade' : pv.medida === 'media' ? 'Média' : 'Valor'))).join('')}${pv.coluna ? th('\u0000tot', 'Total') : ''}</tr>`;
    const pe = `<tr class="pe"><th>Total${pv.medida === 'media' ? ' (média geral)' : ''}</th>${colsR.map(ck => `<td class="v num">${fmt(pv, totCol(ck))}</td>`).join('')}${pv.coluna ? `<td class="v num tot">${fmt(pv, totGeral)}</td>` : ''}</tr>`;
    const filtrosAtivos = Object.entries(pv.filtros).filter(([, v]) => v && v.length);
    const visOpts = `<option value="">Visões…</option><optgroup label="Prontas">${Object.entries(PRESETS).filter(([, [, c]]) => temFonte(c.fonte)).map(([k, [n]]) => `<option value="p:${k}">${esc(n)}</option>`).join('')}</optgroup>${S.visoes.length ? `<optgroup label="Salvas por você">${S.visoes.map(v => `<option value="s:${esc(v.id)}">${esc(v.nome)}</option>`).join('')}</optgroup>` : ''}`;
    return `<div class="ct-ex">
      <aside class="ct-lado">
        <label class="fld">Fonte<select id="pvFonte">${Object.keys(S.F).filter(temFonte).map(k => `<option value="${k}"${k === f ? ' selected' : ''}>${esc(S.F[k].nome)}</option>`).join('')}</select></label>
        <label class="fld">Visões<select id="pvVis">${visOpts}</select></label>
        <div class="ct-zona" data-zona="livre"><h4>Campos <small>arraste, ou clique para pôr em Linhas</small></h4><div class="chips">${livres.map(d => chip(d, 'livre')).join('') || '<span class="muted small">todos os campos estão em uso</span>'}</div></div>
        <div class="ct-zona alvo" data-zona="linhas"><h4>Linhas <small>a ordem é a hierarquia</small></h4><div class="chips">${pv.linhas.map(d => chip(d, 'linhas')).join('') || '<span class="muted small">solte um campo aqui</span>'}</div></div>
        <div class="ct-zona alvo" data-zona="coluna"><h4>Colunas <small>um campo</small></h4><div class="chips">${pv.coluna ? chip(pv.coluna, 'coluna') : '<span class="muted small">sem colunas: só o total</span>'}</div></div>
        <label class="fld">Medida<select id="pvMed"><option value="soma"${pv.medida === 'soma' ? ' selected' : ''}>Soma do valor</option><option value="qtd"${pv.medida === 'qtd' ? ' selected' : ''}>Quantidade de linhas</option><option value="media"${pv.medida === 'media' ? ' selected' : ''}>Média por linha</option></select></label>
        <label class="chk"><input type="checkbox" id="pvVar"${pv.vari ? ' checked' : ''}> Variação contra o mês anterior</label>
        <label class="chk"><input type="checkbox" id="pvPct"${pv.pct ? ' checked' : ''}> % do total da coluna</label>
        <div class="ct-salvar"><input id="pvNome" placeholder="Nome da visão" maxlength="80" value="${esc(pv.nome && !Object.values(PRESETS).some(([n]) => n === pv.nome) ? pv.nome : '')}"><button type="button" class="btn ghost small" id="pvSalvar">Salvar visão</button>${pv.id ? `<button type="button" class="btn link" id="pvExcluir">Excluir</button>` : ''}</div>
      </aside>
      <section class="ct-tab">
        <div class="ct-barra"><input type="search" id="pvBusca" placeholder="Buscar nome, rubrica, fornecedor, documento…" value="${esc(pv.busca)}">
          ${filtrosAtivos.map(([d, vs]) => `<span class="ct-f">${esc(rotDim(f, d))}: ${vs.length === 1 ? esc(rot(d, vs[0])) : vs.length + ' valores'}<button type="button" data-limpa="${d}" aria-label="Tirar filtro">×</button></span>`).join('')}
          <span class="esp"></span><button type="button" class="btn link" id="pvAbrir">${S.tudoAberto ? 'Recolher tudo' : 'Expandir tudo'}</button><button type="button" class="btn ghost small" id="pvCsv">Baixar CSV</button></div>
        <p class="muted small ct-info">${rows.length.toLocaleString('pt-BR')} linha${rows.length === 1 ? '' : 's'} de ${esc(S.F[f].nome)}${pv.linhas.length ? '' : ' — arraste um campo para <b>Linhas</b> para começar'}. Clique num valor para ver do que ele é feito.</p>
        <div class="ct-scroll"><table class="ct-t ct-pv"><thead>${cab}</thead><tbody>${linhasHtml.join('') || ''}</tbody><tfoot>${pe}</tfoot></table></div>
      </section></div>`;
  }
  function popFiltro(dim, btn) {
    const pv = S.pv, f = pv.fonte, base = linhasFiltradas(pv, dim), m = new Map();
    for (const r of base) { const k = val(f, r, dim); m.set(k, (m.get(k) || 0) + r[IX.valor]); }
    const sel = new Set(pv.filtros[dim] || []), ord = [...m].sort((a, b) => dim === 'mes' ? a[0].localeCompare(b[0]) : Math.abs(b[1]) - Math.abs(a[1]));
    const p = $('pop');
    p.innerHTML = `<header><b>${esc(rotDim(f, dim))}</b><input type="search" placeholder="buscar" id="popQ"></header><div class="pop-ac"><button type="button" class="btn link" id="popTodos">Todos</button><button type="button" class="btn link" id="popNada">Nenhum</button></div>
      <ul>${ord.slice(0, 500).map(([k, v]) => `<li><label><input type="checkbox" value="${esc(k)}"${!sel.size || sel.has(k) ? ' checked' : ''}> <span>${esc(rot(dim, k))}</span><small class="num">${curto(v)}</small></label></li>`).join('')}</ul>
      <footer><button type="button" class="btn ghost small" id="popFechar">Cancelar</button><button type="button" class="btn primary small" id="popOk">Aplicar</button></footer>`;
    const r = btn.getBoundingClientRect(); p.hidden = false;
    p.style.left = Math.min(window.innerWidth - p.offsetWidth - 12, Math.max(8, r.left)) + 'px'; p.style.top = Math.min(window.innerHeight - p.offsetHeight - 12, r.bottom + 6) + 'px';
    const cbs = () => [...p.querySelectorAll('li input')];
    p.querySelector('#popQ').oninput = e => { const q = e.target.value.toLowerCase(); p.querySelectorAll('li').forEach(li => { li.hidden = !!q && !li.textContent.toLowerCase().includes(q); }); };
    p.querySelector('#popTodos').onclick = () => cbs().forEach(c => { if (!c.closest('li').hidden) c.checked = true; });
    p.querySelector('#popNada').onclick = () => cbs().forEach(c => { if (!c.closest('li').hidden) c.checked = false; });
    p.querySelector('#popFechar').onclick = () => { p.hidden = true; };
    p.querySelector('#popOk').onclick = () => { const on = cbs().filter(c => c.checked).map(c => c.value); if (!on.length || on.length === cbs().length) delete pv.filtros[dim]; else pv.filtros[dim] = on; p.hidden = true; desenhar(); };
    p.querySelector('#popQ').focus();
  }
  function moverDim(dim, zona, antesDe) {
    const pv = S.pv; pv.linhas = pv.linhas.filter(d => d !== dim); if (pv.coluna === dim) pv.coluna = '';
    if (zona === 'linhas') { if (pv.linhas.length >= 4) { toast('No máximo 4 níveis nas linhas', true); return; } const i = antesDe ? pv.linhas.indexOf(antesDe) : -1; if (i >= 0) pv.linhas.splice(i, 0, dim); else pv.linhas.push(dim); }
    if (zona === 'coluna') pv.coluna = dim;
    pv.ordem = null; pv.nome = ''; pv.id = ''; S.abertos = new Set(); desenhar();
  }
  function ligaExplorar(root) {
    const pv = S.pv, f = pv.fonte;
    $('pvFonte').onchange = e => { const k = Object.keys(PRESETS).find(x => PRESETS[x][1].fonte === e.target.value); S.pv = padrao(k ? PRESETS[k][1] : { fonte: e.target.value }); S.abertos = new Set(); desenhar(); };
    $('pvVis').onchange = e => { const v = e.target.value; if (v.startsWith('p:')) abrirPreset(v.slice(2)); else if (v.startsWith('s:')) { const x = S.visoes.find(y => y.id === v.slice(2)); if (x) { S.pv = padrao(x.config); S.pv.id = x.id; S.pv.nome = x.nome; S.abertos = new Set(); if (!temFonte(S.pv.fonte)) toast('Esta visão usa uma fonte sem dados no período', true); else desenhar(); } } };
    $('pvMed').onchange = e => { pv.medida = e.target.value; desenhar(); };
    $('pvVar').onchange = e => { pv.vari = e.target.checked; desenhar(); };
    $('pvPct').onchange = e => { pv.pct = e.target.checked; desenhar(); };
    let tb; $('pvBusca').oninput = e => { clearTimeout(tb); tb = setTimeout(() => { pv.busca = e.target.value; desenhar(); const b = $('pvBusca'); b.focus(); b.setSelectionRange(b.value.length, b.value.length); }, 260); };
    $('pvAbrir').onclick = () => { S.tudoAberto = !S.tudoAberto; if (!S.tudoAberto) S.abertos = new Set(); desenhar(); };
    $('pvCsv').onclick = () => {
      const cab = [...pv.linhas.map(d => rotDim(f, d)), ...S._colsR.map(ck => ck === '\u0000outros' ? 'Outros' : pv.coluna ? rot(pv.coluna, ck) : 'Valor'), ...(pv.coluna ? ['Total'] : [])];
      const todas = []; const guard = S.tudoAberto; S.tudoAberto = true; explorar(); S.tudoAberto = guard;
      const n = v => pv.medida === 'qtd' ? v : (v / 100).toFixed(2).replace('.', ',');
      for (const [nivel, cam, vs, tot] of S._achat) todas.push([...pv.linhas.map((d, i) => i < cam.length ? rot(d, cam[i]) : ''), ...vs.map(n), ...(pv.coluna ? [n(tot)] : [])]);
      baixar(`controladoria_${f}.csv`, [cab, ...todas]); explorar();
    };
    $('pvSalvar').onclick = async () => {
      const nome = $('pvNome').value.trim(); if (!nome) { toast('Dê um nome à visão', true); $('pvNome').focus(); return; }
      const { id, nome: _n, ...cfg } = pv;
      try { const r = await api(A() + '/visoes', { method: 'POST', json: { id: pv.id || '', nome, config: cfg } }); pv.id = r.id; pv.nome = r.nome; S.visoes = (await api(A() + '/visoes')).visoes; toast('Visão salva'); desenhar(); } catch (e) { toast(e.message, true); }
    };
    if ($('pvExcluir')) $('pvExcluir').onclick = async () => { try { await api(A() + '/visoes/' + enc(pv.id), { method: 'DELETE' }); S.visoes = S.visoes.filter(v => v.id !== pv.id); pv.id = ''; pv.nome = ''; toast('Visão excluída'); desenhar(); } catch (e) { toast(e.message, true); } };
    root.querySelectorAll('[data-add]').forEach(b => b.onclick = () => { const z = b.closest('[data-zona]').dataset.zona; if (z === 'livre') moverDim(b.dataset.add, 'linhas'); });
    root.querySelectorAll('[data-tira]').forEach(b => b.onclick = () => moverDim(b.dataset.tira, 'livre'));
    root.querySelectorAll('[data-filtro]').forEach(b => b.onclick = e => { e.stopPropagation(); popFiltro(b.dataset.filtro, b); });
    root.querySelectorAll('[data-limpa]').forEach(b => b.onclick = () => { delete pv.filtros[b.dataset.limpa]; desenhar(); });
    root.querySelectorAll('[data-tg]').forEach(b => b.onclick = () => { const id = b.dataset.tg; if (S.tudoAberto) { S.tudoAberto = false; S.abertos = new Set(S._achat.map(a => a[1].join('\u0001'))); } S.abertos.has(id) ? S.abertos.delete(id) : S.abertos.add(id); desenhar(); });
    root.querySelectorAll('[data-ord]').forEach(h => h.onclick = () => { const c = h.dataset.ord; pv.ordem = pv.ordem && pv.ordem.col === c ? (pv.ordem.dir === -1 ? { col: c, dir: 1 } : null) : { col: c, dir: c === '\u0000rot' ? 1 : -1 }; desenhar(); });
    root.querySelectorAll('.ct-chip').forEach(c => { c.ondragstart = e => { e.dataTransfer.setData('text/plain', c.dataset.dim); e.dataTransfer.effectAllowed = 'move'; c.classList.add('arr'); }; c.ondragend = () => c.classList.remove('arr'); c.onkeydown = e => { if (e.target !== c) return; if ((e.key === 'Enter' || e.key === ' ') && c.dataset.zona === 'livre') { e.preventDefault(); moverDim(c.dataset.dim, 'linhas'); } }; });
    root.querySelectorAll('.ct-zona').forEach(z => {
      z.ondragover = e => { e.preventDefault(); z.classList.add('sobre'); }; z.ondragleave = () => z.classList.remove('sobre');
      z.ondrop = e => { e.preventDefault(); z.classList.remove('sobre'); const d = e.dataTransfer.getData('text/plain'); if (!d) return; const alvo = e.target.closest('.ct-chip'); moverDim(d, z.dataset.zona, alvo && alvo.dataset.dim !== d ? alvo.dataset.dim : null); };
    });
    root.querySelectorAll('td[data-cel]').forEach(td => td.onclick = () => {
      const cam = td.dataset.cel.split('\u0001'), ck = td.dataset.col;
      const { outros } = cubo(pv);
      const rs = linhasFiltradas(pv).filter(r => cam.every((k, i) => val(f, r, pv.linhas[i]) === k) && (ck === '\u0000tot' || !pv.coluna ? true : ck === '\u0000outros' ? outros.has(val(f, r, pv.coluna)) : val(f, r, pv.coluna) === ck));
      if (rs.length) detalhe(cam.map((k, i) => rot(pv.linhas[i], k)).join(' › '), `${S.F[f].nome}${pv.coluna && ck !== '\u0000tot' ? ' · ' + rotDim(f, pv.coluna) + ': ' + (ck === '\u0000outros' ? 'outros' : rot(pv.coluna, ck)) : ''}`, f, rs);
    });
    guardarPv();
  }

  /* ---------- Balancete gerencial ---------- */
  const D = s => Math.round(parseFloat(s) * 100);
  async function balancetePrevia() {
    const m = S.balMes && S.meses.includes(S.balMes) ? S.balMes : (S.balMes = S.mes);
    if (!m) return vazio();
    if (!S.bal || S.bal.mes !== m) S.bal = await api(A() + '/balancete?mes=' + enc(m));
    const b = S.bal, q = (S.balBusca || '').toLowerCase();
    const ls = b.linhas.filter(l => !q || (l.conta + ' ' + l.nome).toLowerCase().includes(q));
    const grupos = new Map(); for (const l of ls) { if (!grupos.has(l.grupo)) grupos.set(l.grupo, []); grupos.get(l.grupo).push(l); }
    const sm = (xs, k) => xs.reduce((s, l) => s + D(l[k]), 0);
    const lin = l => { const mov = D(l.movimento), ant = D(l.mov_mes_anterior);
      return `<tr data-conta="${esc(l.conta)}" tabindex="0" title="Origem: ${esc(Object.entries(l.origens).map(([k, v]) => `${k} ${money(D(v))}`).join(' · ') || 'sem movimento no mês')}"><td class="num">${esc(l.conta)}</td><td>${esc(l.nome || '⚠ conta fora do plano')}<small class="muted"> ${esc(l.classe)}</small></td>
        <td class="v num">${D(l.abertura) ? money(D(l.abertura)) : '<span class="z">—</span>'}</td><td class="v num">${D(l.debito) ? money(D(l.debito)) : '<span class="z">—</span>'}</td><td class="v num">${D(l.credito) ? money(D(l.credito)) : '<span class="z">—</span>'}</td>
        <td class="v num${mov < 0 ? ' neg' : ''}">${money(mov)}</td><td class="v num tot${D(l.saldo) < 0 ? ' neg' : ''}">${money(D(l.saldo))}</td><td class="v">${ant || mov ? delta(mov, ant || null, false).replace('ruim', 'neu').replace('bom', 'neu') : ''}</td></tr>`; };
    const corpo = [...grupos].map(([g, xs]) => `<tr class="grp"><th colspan="2">${esc(g)}</th><td class="v num">${money(sm(xs, 'abertura'))}</td><td class="v num">${money(sm(xs, 'debito'))}</td><td class="v num">${money(sm(xs, 'credito'))}</td><td class="v num">${money(sm(xs, 'movimento'))}</td><td class="v num tot">${money(sm(xs, 'saldo'))}</td><td></td></tr>${xs.map(lin).join('')}`).join('');
    return `<div class="ct-barra"><label>Mês <select id="balMes">${S.meses.map(x => `<option value="${x}"${x === m ? ' selected' : ''}>${nomeMes(x)}</option>`).join('')}</select></label>
        <input type="search" id="balBusca" placeholder="Buscar conta" value="${esc(S.balBusca || '')}"><span class="esp"></span>
        <span class="ct-selo ${b.fecha ? 'ok' : 'bad'}">${b.fecha ? '✓ débitos = créditos' : '⚠ débitos ≠ créditos'} · ${money(D(b.debitos))}</span><button type="button" class="btn ghost small" id="balCsv">Baixar CSV</button></div>
      <div class="ct-avisos">${b.avisos.map(a => `<p>${esc(a)}</p>`).join('')}
        ${b.pendentes && b.pendentes.notas ? `<p class="warn">Fora do balancete: ${b.pendentes.notas} nota${b.pendentes.notas === 1 ? '' : 's'} ainda sem classificação completa (${money(D(b.pendentes.valor))}, todos os meses) — classifique em Provisões.</p>` : ''}
        ${D(b.folha_fora) ? `<p class="warn">Fora do balancete: ${money(D(b.folha_fora))} da folha de ${nomeMes(m)} em naturezas sem conta configurada — defina débito e crédito em <a href="#fontes" data-ir="fontes">Fontes › Encargos e contas da folha</a> (ou deixe de fora, se a folha já chega pela integração do sistema contábil).</p>` : ''}</div>
      ${ls.length ? `<div class="ct-scroll"><table class="ct-t ct-bal"><thead><tr><th>Conta</th><th>Nome</th><th class="v">Abertura</th><th class="v">Débitos</th><th class="v">Créditos</th><th class="v">Movimento</th><th class="v">Saldo</th><th class="v">Mov. × mês ant.</th></tr></thead><tbody>${corpo}</tbody>
        <tfoot><tr class="pe"><th colspan="2">Total</th><td class="v num">${money(sm(ls, 'abertura'))}</td><td class="v num">${money(sm(ls, 'debito'))}</td><td class="v num">${money(sm(ls, 'credito'))}</td><td class="v num">${money(sm(ls, 'movimento'))}</td><td class="v num tot">${money(sm(ls, 'saldo'))}</td><td></td></tr></tfoot></table></div>
        <p class="muted small ct-info">Saldo positivo = devedor; negativo = credor. Clique numa conta para ver a composição do movimento do mês.</p>`
        : '<p class="muted ct-info">Nada classificado neste mês ainda. O balancete gerencial se forma com as provisões (MV e XML) com conta definida e a conciliação aprovada.</p>'}`;
  }

  /* ---------- Balancete do sistema contábil (v3.0.72): saldos do sistema contábil, composição pelo Saldovera, centro de custo, grupos arrastáveis ---------- */
  const SEMCC = '(sem centro de custo)', OUTROS = 'Outros lançamentos no sistema contábil';
  const cobre = (item, l) => item.includes('.') || l.classe === item ? (l.classe === item || l.classe.startsWith(item + '.')) : (l.conta === item || l.classe === item || l.classe.startsWith(item + '.'));
  function atribuir(bd) {        // cada conta analítica vai para o grupo do item MAIS específico que a cobre (sem contar duas vezes)
    const an = bd.linhas.filter(l => l.analitica), dono = new Map();
    bd.grupos.forEach((g, gi) => g.itens.forEach(it => an.forEach(l => { if (cobre(it, l)) { const e = dono.get(l.classe), esp = it.length;
      if (!e || esp > e.esp) dono.set(l.classe, { gi, it, esp }); } })));
    return dono;
  }
  const somaL = (ls, k) => ls.reduce((s, l) => s + D(l[k]), 0);
  function somaCc(ls) { const o = {}; ls.forEach(l => Object.entries(l.cc || {}).forEach(([k, v]) => { o[k] = (o[k] || 0) + D(v); })); return o; }
  function barraCc(cc, centros, total) {
    const it = centros.filter(c => cc[c]).map(c => [c, cc[c]]); if (!it.length) return '';
    const den = it.reduce((s, [, v]) => s + Math.abs(v), 0) || 1;
    return `<div class="bd-ccbar" role="img" aria-label="Movimento por centro de custo">${it.map(([c, v], i) => `<i class="c${c === SEMCC ? 'x' : (centros.indexOf(c) % 8)}" style="width:${Math.max(1.5, Math.abs(v) / den * 100)}%" title="${esc(c)}: ${money(v)}"></i>`).join('')}</div>`;
  }
  /* v3.0.99: natureza gerencial (CAPEX × OPEX…): mostra só o movimento do período que cai na natureza escolhida */
  function vistaNat(bd) {
    const sel = S.bdNat; if (!sel) return bd;
    const an = bd.linhas.map(l => { if (!l.analitica) return l; const m = D((l.nat || {})[sel] || 0) / 100;
      return { ...l, anterior: '0', movimento: String(m), atual: String(m), debito: String(m > 0 ? m : 0), credito: String(m < 0 ? -m : 0), explicado: '0', cc: (l.nat_cc || {})[sel] || {}, origens: {} }; });
    const folhas = an.filter(l => l.analitica);
    const linhas = an.map(l => { if (l.analitica) return l; const fs = folhas.filter(f => f.classe.startsWith(l.classe + '.'));
      const sm = k => String(fs.reduce((t, f) => t + D(f[k]), 0) / 100); const cc = {}; fs.forEach(f => Object.entries(f.cc).forEach(([k, v]) => { cc[k] = String((D(cc[k] || 0) + D(v)) / 100); }));
      return { ...l, anterior: '0', movimento: sm('movimento'), atual: sm('atual'), debito: sm('debito'), credito: sm('credito'), explicado: '0', cc, origens: {} }; });
    return { ...bd, linhas };
  }
  function natBarra(bd) {
    const n = bd.natureza; if (!n) return '';
    const tot = n.totais || {}, all = Object.values(tot).reduce((t, v) => t + D(v), 0);
    return `<div class="bd-nat" role="group" aria-label="Natureza gerencial"><span class="small muted">Natureza</span>
      <button type="button" data-nat="" aria-pressed="${!S.bdNat}">Tudo</button>${n.naturezas.map(k => `<button type="button" data-nat="${esc(k)}" aria-pressed="${S.bdNat === k}">${esc(k)} <b class="num">${money(D(tot[k] || 0))}</b>${all ? `<small> ${Math.round(D(tot[k] || 0) / all * 100)}%</small>` : ''}</button>`).join('')}
      <button type="button" class="btn link" id="bdNatCfg">Regras${n.sugerido ? ' (sugeridas)' : ''}</button></div>
      ${S.bdNat ? `<p class="small muted bd-natinfo">Mostrando só o movimento do período classificado como <b>${esc(S.bdNat)}</b> (contas de gasto: ${esc((n.escopo || []).join(', '))} e as citadas nas regras). Saldos de balanço não se dividem por natureza.</p>` : ''}`;
  }
  async function balancete() {
    if (S.bdPrevia) return balancetePrevia();
    const chave = (S.bdBal || '') + '|' + ccKey();     // v3.0.140: o balancete também respeita o filtro de centro de custo
    if (!S.bd || S.bd._bal !== chave) { const qs = new URLSearchParams(); if (S.bdBal) qs.set('bal', S.bdBal); if (ccKey()) { qs.set('cc', S.cc.centros.join(',')); qs.set('cc_modo', S.cc.modo); }
      S.bd = await api(A() + '/balancete-dominio' + (qs.toString() ? '?' + qs : '')); S.bd._bal = chave; }
    const fcc = S.bd.filtro_cc && S.bd.filtro_cc.aplicado;
    const bd = vistaNat(S.bd);
    if (!bd.balancetes.length) return `<div class="ct-vazio"><h2>Importe o balancete do sistema contábil</h2><p>Esta visão parte do <b>balancete do sistema contábil</b> (Excel ou PDF), que é a fonte dos saldos. O Saldovera explica o movimento de cada conta pelo que já classificou (provisões, conciliação, folha) e separa por centro de custo. Importe o balancete no <b>Radar 360 › Balancete</b>.</p>
      <p><a class="btn primary" href="/radar?c=${enc(S.cid)}">Ir para o Radar 360</a> <button type="button" class="btn ghost" id="bdPrevia">Ver a prévia do que o Saldovera já classificou</button></p></div>`;
    const b = bd.balancete, q = (S.bdBusca || '').toLowerCase().trim(), cc = !!S.bdCc, visao = S.bdVisao || 'grupos';
    const an = bd.linhas.filter(l => l.analitica), mov = an.reduce((s, l) => s + Math.abs(D(l.movimento)), 0), exp = an.reduce((s, l) => s + Math.min(Math.abs(D(l.explicado)), Math.abs(D(l.movimento))), 0);
    const pct = mov ? Math.round(exp / mov * 100) : 0;
    const per = `${dataBr(b.inicio)} a ${dataBr(b.fim)}`;
    const topo = `<div class="ct-barra"><label>Balancete <select id="bdBal">${bd.balancetes.map(x => `<option value="${esc(x.id)}"${x.id === b.id ? ' selected' : ''}>${dataBr(x.inicio)} a ${dataBr(x.fim)}${x.nome ? ' · ' + esc(x.nome.slice(0, 40)) : ''}</option>`).join('')}</select></label>
        <div class="seg bd-seg" role="group" aria-label="Visão"><button type="button" data-bdv="grupos" aria-pressed="${visao === 'grupos'}">Grupos gerenciais</button><button type="button" data-bdv="plano" aria-pressed="${visao === 'plano'}">Plano de contas</button><button type="button" data-bdv="imob" aria-pressed="${visao === 'imob'}">Imobilizado</button></div>
        ${bd.usa_saldovera || fcc ? `<label class="ck"><input type="checkbox" id="bdCc"${cc ? ' checked' : ''}> Por centro de custo</label>` : ''}
        <input type="search" id="bdBusca" placeholder="Buscar conta ou grupo" value="${esc(S.bdBusca || '')}"><span class="esp"></span>
        ${fcc ? `<span class="ct-selo cc" title="Com filtro de centro de custo só as contas de resultado são recortadas; débitos e créditos deixam de fechar nesta visão">Filtro: ${esc(ccRotulo(S.cc))}</span>`
          : `<span class="ct-selo ${bd.fecha ? 'ok' : 'bad'}">${bd.fecha ? '✓ débitos = créditos' : '⚠ débitos ≠ créditos'}</span>`}
        <button type="button" class="btn ghost small" id="bdCsv">Baixar CSV</button>${bd.usa_saldovera ? '<button type="button" class="btn link" id="bdPrevia">Prévia do Saldovera</button>' : ''}</div>
      <div class="bd-kpis"><div><small>Período (sistema contábil)</small><b>${per}</b></div><div><small>Débitos</small><b class="num">${money(D(bd.debitos))}</b></div><div><small>Créditos</small><b class="num">${money(D(bd.creditos))}</b></div>
        ${bd.usa_saldovera ? `<div title="Quanto do movimento das contas analíticas o Saldovera já explica com lançamentos próprios (provisões, conciliação, folha)"><small>Explicado pelo Saldovera</small><b class="num">${pct}%</b><span class="bd-meter"><i style="width:${pct}%"></i></span></div>`
          : (() => { const cm = an.filter(l => D(l.debito) || D(l.credito)), cr = cm.filter(l => l.razao).length, p2 = cm.length ? Math.round(cr / cm.length * 100) : 0;
              return `<div title="Contas com movimento no período que têm o Razão do sistema contábil importado"><small>Contas com Razão</small><b class="num">${cr} de ${cm.length}</b><span class="bd-meter"><i style="width:${p2}%"></i></span></div>`; })()}</div>
      <label class="ck small bd-fonte"${bd.usa_saldovera ? '' : ' hidden'}><input type="checkbox" id="bdFonte"${bd.usa_saldovera ? ' checked' : ''}> Usar também o que o Saldovera classificou (provisões do MV/XML, conciliação, folha)${bd.fonte_auto ? ' <span class="muted">· automático: desligado quando há Razão importado</span>' : ''}</label>
      ${natBarra(bd)}
      <div class="ct-avisos">${bd.avisos.map(a => `<p>${esc(a)}</p>`).join('')}${bd.razao_contas ? '' : '<p>Importe o <b>Razão</b> do sistema contábil do mesmo período (tela Razão) para ver, ao clicar numa conta, os lançamentos que formam o saldo.</p>'}</div>`;
    return topo + (visao === 'plano' ? bdPlano(bd, q, cc) : visao === 'imob' ? bdImob(bd, q) : bdGrupos(bd, q, cc));
  }
  function bdGrupos(bd, q, cc) {
    const dono = atribuir(bd), an = bd.linhas.filter(l => l.analitica), porClasse = Object.fromEntries(bd.linhas.map(l => [l.classe, l]));
    const doItem = (gi, it) => an.filter(l => { const d = dono.get(l.classe); return d && d.gi === gi && d.it === it; });
    const sem = an.filter(l => !dono.has(l.classe) && (D(l.atual) || D(l.debito) || D(l.credito)));
    const chip = (it, ls, gi) => { const l = porClasse[it] || bd.linhas.find(x => x.conta === it) || { nome: it, classe: it, conta: '' };
      const sal = somaL(ls, 'atual'), mv = somaL(ls, 'movimento');
      if (q && !(`${l.conta} ${l.classe} ${l.nome}`.toLowerCase().includes(q))) return '';
      return `<li class="bd-chip" draggable="true" data-it="${esc(it)}" data-gi="${gi}" tabindex="0" title="${esc(l.classe)} ${esc(l.nome)} — clique para a composição; arraste para outro grupo">
        <span class="n"><b>${esc(l.nome || it)}</b><small>${esc(l.classe)}${l.conta && l.analitica ? ' · cód. ' + esc(l.conta) : ''}${!l.analitica && l.nome ? ` · ${ls.length} conta${ls.length === 1 ? '' : 's'}` : ''}</small></span>
        <span class="v num${sal < 0 ? ' neg' : ''}">${money(sal)}<small class="${mv < 0 ? 'neg' : ''}">mov. ${money(mv)}</small></span>${cc ? barraCc(somaCc(ls), bd.centros) : ''}
        <span class="bd-pe">${!l.analitica && l.nome && gi >= 0 ? `<button type="button" class="bd-abre" data-abre="${esc(it)}" data-gi="${gi}" title="Separar em contas menores dentro deste grupo">abrir contas</button>` : ''}<select class="bd-mv" aria-label="Mover ${esc(l.nome || it)} para outro grupo"><option value="">mover para…</option>${bd.grupos.map((g, k) => k === gi ? '' : `<option value="${k}">${esc(g.nome)}</option>`).join('')}${gi >= 0 ? '<option value="-1">Sem grupo</option>' : ''}</select></span></li>`; };
    const card = (g, gi) => { const ls = an.filter(l => (dono.get(l.classe) || {}).gi === gi);
      const ant = somaL(ls, 'anterior'), mv = somaL(ls, 'movimento'), at = somaL(ls, 'atual');
      const chips = g.itens.map(it => chip(it, doItem(gi, it), gi)).join('');
      if (q && !chips && !g.nome.toLowerCase().includes(q)) return '';
      return `<section class="bd-g" data-gi="${gi}"><header><h3><button type="button" class="bd-nome" data-ren="${gi}" title="Renomear">${esc(g.nome)}</button></h3><button type="button" class="bd-x" data-delg="${gi}" aria-label="Excluir o grupo ${esc(g.nome)}" title="Excluir o grupo (as contas voltam para Sem grupo)">×</button></header>
        <div class="bd-tot"><span><small>anterior</small>${money(ant)}</span><span class="${mv < 0 ? 'neg' : ''}"><small>movimento</small>${money(mv)}</span><span class="tot${at < 0 ? ' neg' : ''}"><small>saldo atual</small>${money(at)}</span></div>
        ${cc ? barraCc(somaCc(ls), bd.centros) : ''}<ul class="bd-lista">${chips || '<li class="bd-vazio">Solte contas aqui</li>'}</ul>
        <button type="button" class="btn link bd-comp" data-compg="${gi}">Composição do grupo →</button></section>`; };
    const legenda = cc ? `<div class="bd-leg">${bd.centros.map(c => `<span><i class="c${c === SEMCC ? 'x' : (bd.centros.indexOf(c) % 8)}"></i>${esc(c)}</span>`).join('')}</div>` : '';
    return `<div class="bd-acoes"><button type="button" class="btn ghost small" id="bdNovo">+ Novo grupo</button>${bd.grupos_padrao ? '<span class="muted small">Grupos sugeridos pelo plano (2º nível). Arraste contas para montar a sua visão: fica guardado para a empresa.</span>' : '<button type="button" class="btn link" id="bdPadrao">Voltar aos grupos sugeridos</button>'}</div>${legenda}
      <div class="bd-board">${bd.grupos.map(card).join('')}
        <section class="bd-g sem" data-gi="-1"><header><h3>Sem grupo</h3></header><div class="bd-tot"><span class="tot"><small>saldo atual</small>${money(somaL(sem, 'atual'))}</span></div>
        <ul class="bd-lista">${sem.map(l => chip(l.classe, [l], -1)).join('') || '<li class="bd-vazio">Todas as contas estão em algum grupo</li>'}</ul></section></div>
      <p class="muted small ct-info">Arraste uma conta (ou uma conta sintética inteira, com as filhas) para outro grupo, ou use "mover…". Os números são os do sistema contábil; o grupo só muda a apresentação.</p>`;
  }
  /* v3.0.100: imobilizado (classe 1.3 / "IMOBILIZADO" no plano): saldo, adições e baixas; clique abre o Razão e os produtos da nota */
  function bdImob(bd, q) {
    const raiz = bd.linhas.filter(l => !l.analitica && /IMOBILIZADO/i.test(l.nome)).map(l => l.classe);
    const base = raiz.length ? raiz : ['1.3'];
    const dentro = l => base.some(r => l.classe === r || l.classe.startsWith(r + '.'));
    const ls = bd.linhas.filter(l => dentro(l) && (D(l.anterior) || D(l.debito) || D(l.credito) || D(l.atual) || !l.analitica))
      .filter(l => !q || `${l.conta} ${l.classe} ${l.nome}`.toLowerCase().includes(q));
    const an = ls.filter(l => l.analitica);
    if (!an.length) return '<div class="ct-vazio"><h2>Sem imobilizado neste balancete</h2><p>Nenhuma conta do grupo Imobilizado (1.3) tem saldo ou movimento no período.</p></div>';
    const t = k => somaL(an, k);
    const min = Math.min(...ls.map(l => l.nivel));
    return `<div class="bd-kpis bd-imobk"><div><small>Saldo anterior</small><b class="num">${money(t('anterior'))}</b></div><div><small>Adições (débitos)</small><b class="num">${money(t('debito'))}</b></div>
        <div><small>Baixas / depreciação (créditos)</small><b class="num">${money(t('credito'))}</b></div><div><small>Saldo atual</small><b class="num">${money(t('atual'))}</b></div></div>
      <div class="ct-scroll bd-plano bd-imob"><table class="ct-t ct-bal"><thead><tr><th>Conta</th><th class="v">Saldo anterior</th><th class="v">Adições</th><th class="v">Baixas</th><th class="v">Saldo atual</th><th></th></tr></thead><tbody>
      ${ls.map(l => `<tr data-cls="${esc(l.classe)}" class="${l.analitica ? '' : 'sint'}" tabindex="0"><td style="padding-left:${8 + (l.nivel - min) * 14}px"><span class="num muted">${esc(l.classe)}</span> ${esc(l.nome)}${l.analitica ? `<small class="muted"> · ${esc(l.conta)}</small>` : ''}</td>
        <td class="v num">${money(D(l.anterior))}</td><td class="v num">${D(l.debito) ? money(D(l.debito)) : '<span class="z">—</span>'}</td><td class="v num">${D(l.credito) ? money(D(l.credito)) : '<span class="z">—</span>'}</td>
        <td class="v num tot${D(l.atual) < 0 ? ' neg' : ''}">${money(D(l.atual))}</td><td class="v small">${l.analitica ? (l.razao ? 'ver bens →' : '<span class="muted">sem Razão</span>') : ''}</td></tr>`).join('')}</tbody></table></div>
      <p class="muted small ct-info">Clique numa conta para ver os lançamentos do Razão; em cada lançamento com nota fiscal, "produtos" abre os itens da nota: do XML (descrição, NCM, quantidade e valor) ou, sem o XML, do relatório <b>Entradas de Produtos</b> do MV.</p>
      <p class="small bd-mvent"><label class="btn ghost small">Importar Entradas de Produtos do MV (PDF)<input type="file" id="bdMvEnt" accept=".pdf,.txt" multiple hidden></label> <span id="bdMvEntMsg" class="muted"></span></p>`;
  }
  function bdPlano(bd, q, cc) {
    const ab = S.bdAbertos = S.bdAbertos || new Set(bd.linhas.filter(l => l.nivel <= 1).map(l => l.classe));
    const cs = cc ? bd.centros : [];
    const vis = l => { if (q) return (`${l.conta} ${l.classe} ${l.nome}`).toLowerCase().includes(q); let p = l.pai; while (p) { if (!ab.has(p)) return false; p = (bd.linhas.find(x => x.classe === p) || {}).pai; } return true; };
    const temFilho = new Set(bd.linhas.map(l => l.pai).filter(Boolean));
    const rows = bd.linhas.filter(vis).filter(l => D(l.anterior) || D(l.debito) || D(l.credito) || D(l.atual) || !l.analitica).map(l => {
      const mv = D(l.movimento), ex = D(l.explicado), p = mv ? Math.min(100, Math.round(Math.abs(ex) / Math.abs(mv) * 100)) : 0;
      return `<tr data-cls="${esc(l.classe)}" class="${l.analitica ? '' : 'sint'}" tabindex="0"><td style="padding-left:${8 + (l.nivel - 1) * 14}px">${temFilho.has(l.classe) && !q ? `<button type="button" class="bd-tg" data-tg="${esc(l.classe)}" aria-expanded="${ab.has(l.classe)}" aria-label="${ab.has(l.classe) ? 'Recolher' : 'Expandir'}">${ab.has(l.classe) ? '▾' : '▸'}</button>` : '<span class="bd-tg0"></span>'}<span class="num muted">${esc(l.classe)}</span> ${esc(l.nome)}${l.analitica ? `<small class="muted"> · ${esc(l.conta)}</small>` : ''}</td>
        <td class="v num">${money(D(l.anterior))}</td><td class="v num">${D(l.debito) ? money(D(l.debito)) : '<span class="z">—</span>'}</td><td class="v num">${D(l.credito) ? money(D(l.credito)) : '<span class="z">—</span>'}</td><td class="v num tot${D(l.atual) < 0 ? ' neg' : ''}">${money(D(l.atual))}</td>
        <td class="v bd-exp">${mv ? `<span class="bd-meter s" title="${money(ex)} de ${money(mv)} explicados pelo Saldovera"><i style="width:${p}%"></i></span><small class="muted"> ${p}%</small>` : ''}</td>
        ${cs.map(c => `<td class="v num">${(l.cc || {})[c] ? money(D(l.cc[c])) : '<span class="z">—</span>'}</td>`).join('')}</tr>`; }).join('');
    return `<div class="ct-scroll bd-plano"><table class="ct-t ct-bal"><thead><tr><th>Conta</th><th class="v">Saldo anterior</th><th class="v">Débitos</th><th class="v">Créditos</th><th class="v">Saldo atual</th><th class="v">Explicado</th>${cs.map(c => `<th class="v bd-cch" title="${esc(ccTxt(c) || c)}">${esc(ccTxt(c) || c)}</th>`).join('')}</tr></thead><tbody>${rows}</tbody></table></div>
      <p class="muted small ct-info">Saldo positivo = devedor; negativo = credor. ${cc ? 'Colunas de centro de custo: movimento do período; o que o sistema contábil tem e o Saldovera não identificou fica em "sem centro de custo". ' : ''}Clique numa conta para a composição.</p>`;
  }
  async function bdComposicao(titulo, ls) {
    const bd = S.bd, mv = somaL(ls, 'movimento'), org = {}, cc = somaCc(ls);
    ls.forEach(l => Object.entries(l.origens || {}).forEach(([k, v]) => { org[k] = (org[k] || 0) + D(v); }));
    const barras = (o, cls) => { const it = Object.entries(o).filter(([, v]) => v).sort((a, b) => Math.abs(b[1]) - Math.abs(a[1])), mx = Math.max(1, ...it.map(([, v]) => Math.abs(v)));
      return it.length ? `<ul class="ct-bars bd-bars">${it.map(([k, v]) => `<li${cls ? ` data-cc="${esc(k)}"` : ''}><span class="b-n">${esc(cls ? ccTxt(k) || k : k)}</span><span class="b-t"><i class="${k === OUTROS || k === SEMCC ? 'outro' : ''}" style="width:${Math.max(1, Math.abs(v) / mx * 100)}%"></i></span><span class="b-v num${v < 0 ? ' neg' : ''}">${money(v)}</span></li>`).join('')}</ul>` : '<p class="muted small">Sem movimento no período.</p>'; };
    $('detTit').textContent = titulo; $('detSub').textContent = `Balancete do sistema contábil de ${dataBr(bd.balancete.inicio)} a ${dataBr(bd.balancete.fim)}`;
    $('detCorpo').innerHTML = `<div class="bd-ponte"><span><small>Saldo anterior</small><b class="num">${money(somaL(ls, 'anterior'))}</b></span><span class="op">+</span><span><small>Débitos</small><b class="num">${money(somaL(ls, 'debito'))}</b></span><span class="op">−</span><span><small>Créditos</small><b class="num">${money(somaL(ls, 'credito'))}</b></span><span class="op">=</span><span class="tot"><small>Saldo atual</small><b class="num">${money(somaL(ls, 'atual'))}</b></span></div>
      <div class="bd-cols"><section><h4>De onde vem o movimento (${money(mv)})</h4>${barras(org)}</section><section><h4>Por centro de custo</h4>${barras(cc, true)}</section></div>
      <h4>Lançamentos do sistema contábil (Razão)</h4><div id="bdRazao" class="small muted">carregando…</div>
      ${bd.usa_saldovera ? '<h4>Lançamentos do Saldovera nesta composição</h4><div id="bdLanc" class="small muted">carregando…</div>' : '<div id="bdLanc" hidden></div>'}`;
    $('dlgDet').showModal();
    try {
      const contas = [...new Set(ls.map(l => l.conta))].join(','), r = await api(A() + '/balancete-dominio/composicao?bal=' + enc(bd.balancete.id) + '&conta=' + enc(contas));
      razaoHtml(r.razao, ls, r);
      $('bdLanc').className = '';
      $('bdLanc').innerHTML = r.quantidade ? `<table class="ct-t ct-det"><thead><tr><th>Data</th><th>Origem</th><th>Conta</th><th>Centro de custo</th><th>Natureza</th><th>Doc.</th><th>Histórico</th><th class="v">Valor</th></tr></thead><tbody>${r.lancamentos.map(x => `<tr><td>${dataBr(x.data)}</td><td>${esc(x.origem)}</td><td>${esc(x.conta)}</td><td>${esc(x.centro)}</td><td>${esc(x.natureza || '')}</td><td>${esc(x.doc)}</td><td class="small">${esc(x.historico)}</td><td class="v num${D(x.valor) < 0 ? ' neg' : ''}">${money(D(x.valor))}</td></tr>`).join('')}</tbody></table>`
        : '<p class="muted small">O Saldovera não tem lançamentos nestas contas no período: todo o movimento veio de lançamentos feitos direto no sistema contábil.</p>';
      $('detTot').textContent = bd.usa_saldovera ? `${r.quantidade.toLocaleString('pt-BR')} lançamento(s) do Saldovera · ${money(D(r.total))} · diferença para o sistema contábil: ${money(mv - D(r.total))}`
        : `${(r.razao && r.razao.lancamentos.length || 0).toLocaleString('pt-BR')} lançamento(s) do Razão do sistema contábil`;
      $('detCsv').onclick = () => baixar(`composicao_${titulo.replace(/[^\w À-ÿ-]+/g, ' ').trim().slice(0, 40)}.csv`, [['Data', 'Origem', 'Conta', 'Centro de custo', 'Documento', 'Histórico', 'Valor'], ...r.lancamentos.map(x => [dataBr(x.data), x.origem, x.conta, x.centro, x.doc, x.historico, x.valor.replace('.', ',')])]);
    } catch (e) { $('bdLanc').textContent = e.message; }
  }
  /* v3.0.142: centro de custo de cada lançamento, com troca na própria Controladoria (o sistema contábil é corrigido à mão) */
  const ccDe = x => x.centro === undefined ? null : (x.centro || 'sem');
  function ccPassaJs() { const f = S.dom && S.cc; if (!f) return null; const st = new Set(f.centros); return f.modo === 'exceto' ? k => !st.has(k) : k => st.has(k); }
  function ccSel(x, i, nomes) {
    const cs = Object.keys(nomes).sort((a, b) => (+a || 0) - (+b || 0)), atual = ccDe(x);
    if (atual !== 'sem' && !cs.includes(atual)) cs.push(atual);
    const aj = x.ajuste, tag = !aj ? '' : aj.estado === 'pendente' ? `<small class="bd-ajtag" title="Trocado aqui em ${esc((aj.em || '').slice(0, 10))}${aj.por ? ' por ' + esc(aj.por) : ''}. No sistema contábil ainda está ${esc(aj.de || 'sem centro')}.">alterado aqui · falta no sistema contábil</small>`
      : aj.estado === 'feito' ? '<small class="bd-ajtag ok">já corrigido no sistema contábil</small>' : aj.estado === 'diferente' ? `<small class="bd-ajtag" title="O sistema contábil tem outro centro; vale o sistema contábil">Domínio tem outro centro</small>` : '';
    return `<select class="bd-ccsel" data-cci="${i}" aria-label="Centro de custo do lançamento"><option value="sem"${atual === 'sem' ? ' selected' : ''}>Sem centro de custo</option>${cs.map(c => `<option value="${esc(c)}"${c === atual ? ' selected' : ''}>${esc(c + (nomes[c] ? ' · ' + nomes[c] : ''))}</option>`).join('')}</select>${tag}`;
  }
  function razaoHtml(rz, ls, comp) {
    const el = $('bdRazao'); if (!el) return;
    if (!rz || !rz.lancamentos) { el.innerHTML = '<p class="muted small">Razão do sistema contábil não importado para estas contas. Importe o Razão do período na tela <a href="/razao?c=' + enc(S.cid) + '">Razão</a> para ver aqui os lançamentos que formam o saldo.</p>'; return; }
    const nomes = (comp && comp.cc_nomes) || {}, temCc = rz.lancamentos.some(x => x.centro !== undefined), passa = temCc ? ccPassaJs() : null;
    const dentro = x => !passa || passa(ccDe(x) || 'sem');
    const bal = Object.fromEntries(S.bd.linhas.filter(l => l.analitica).map(l => [l.conta, l]));
    // com filtro de centro de custo, a conferência é só do que passa no filtro (o balancete também está filtrado)
    const somaRz = {}; if (passa) rz.lancamentos.forEach(x => { if (!dentro(x)) return; const o = somaRz[x.conta] = somaRz[x.conta] || { debito: 0, credito: 0 }; o[x.lado === 'D' ? 'debito' : 'credito'] += D(x.valor); });
    const conf = Object.entries(rz.contas).map(([c, x0]) => { const x = passa ? { ...x0, debito: String((somaRz[c] || {}).debito / 100 || 0), credito: String((somaRz[c] || {}).credito / 100 || 0) } : x0, b = bal[c] || {};
      const ok = D(x.debito) === D(b.debito || 0) && D(x.credito) === D(b.credito || 0); return { c, ok, x, b }; });
    const todos = conf.every(k => k.ok), faltam = ls.filter(l => !rz.contas[l.conta]).length;
    const meses = {}; rz.lancamentos.forEach(x => { if (!dentro(x)) return; const m = x.data.slice(0, 7); meses[m] = (meses[m] || 0) + (x.lado === 'D' ? 1 : -1) * D(x.valor); });
    let sd = passa ? 0 : conf.reduce((t, k) => t + D(k.x.saldo_anterior), 0);
    el.className = '';
    const temNf = x => /\b(NFS-?e|NF-?e|NFe|NF|CT-?e)\s*\d/i.test(x.historico);
    const fora = passa ? rz.lancamentos.filter(x => !dentro(x)).length : 0;
    el.innerHTML = `${rz.fonte === 'centro_custo' ? '<p class="small muted">Lançamentos do Razão por centro de custo (o Razão desta conta não foi importado na tela Razão).</p>' : ''}${rz.repetidos ? `<p class="warn small">⚠ ${rz.repetidos} lançamento(s) a mais aparecem repetidos no Razão (mesmo dia, conta, valor e histórico), somando ${money(D(rz.repetidos_valor))} em excesso: possível duplicidade no sistema contábil (ou Razão emitido antes de excluir um lote). Estão marcados abaixo.</p>` : ''}<p class="${todos ? 'bd-ok' : 'warn'} small">${todos ? `✓ O Razão confere com o balancete (débitos e créditos do período${passa ? ', só os centros do filtro' : ''}).` : '⚠ O Razão não bate com o balancete em: ' + conf.filter(k => !k.ok).map(k => `${esc(k.c)} (Razão D ${money(D(k.x.debito))} C ${money(D(k.x.credito))} × balancete D ${money(D(k.b.debito || 0))} C ${money(D(k.b.credito || 0))})`).join('; ') + '. Confira se o Razão é do mesmo período.'}${faltam ? ` ${faltam} conta(s) sem Razão importado.` : ''}</p>
      ${fora ? `<p class="small muted">${fora} lançamento(s) de outros centros aparecem apagados e fora do saldo: o filtro de centro de custo está ligado. Troque o centro na coluna se ele estiver errado.</p>` : ''}
      ${temCc ? '<p class="small muted">Centro de custo errado? Troque na coluna: muda aqui na hora (filtros, painel e balancete). Depois corrija no sistema contábil; a lista fica em <b>Centro de custo › Ajustes para o sistema contábil</b>.</p>' : ''}
      <div class="bd-meses small">${Object.entries(meses).sort().map(([m, v]) => `<span>${nomeMes(m)} <b class="num${v < 0 ? ' neg' : ''}">${money(v)}</b></span>`).join('')}</div>
      <table class="ct-t ct-det"><thead><tr><th>Data</th><th>Conta</th><th>Histórico</th>${temCc ? '<th>Centro de custo</th>' : ''}<th>C. part.</th><th class="v">Débito</th><th class="v">Crédito</th><th class="v">Saldo</th></tr></thead><tbody>
      <tr class="muted"><td></td><td></td><td>Saldo anterior</td>${temCc ? '<td></td>' : ''}<td></td><td></td><td></td><td class="v num">${money(sd)}</td></tr>
      ${rz.lancamentos.map((x, i) => { const ok = dentro(x); if (ok) sd += (x.lado === 'D' ? 1 : -1) * D(x.valor); return `<tr class="${x.repetido ? 'bd-rep' : ''}${ok ? '' : ' bd-fora'}"${x.repetido ? ' title="Repetido: mesmo dia, conta, valor e histórico"' : !ok ? ' title="Fora do filtro de centro de custo"' : ''}><td>${dataBr(x.data)}</td><td>${esc(x.conta)}</td><td class="small">${x.repetido ? '<b class="bd-reptag">repetido</b> ' : ''}${esc(x.historico)}${temNf(x) ? ` <button type="button" class="btn link bd-nf" data-nf="${i}" aria-expanded="false">produtos</button>` : ''}</td>${temCc ? `<td class="bd-cccel">${x.chave ? ccSel(x, i, nomes) : '<small class="muted">—</small>'}</td>` : ''}<td>${esc(x.contrapartida)}</td><td class="v num">${x.lado === 'D' ? money(D(x.valor)) : ''}</td><td class="v num">${x.lado === 'C' ? money(D(x.valor)) : ''}</td><td class="v num${sd < 0 ? ' neg' : ''}">${ok ? money(sd) : ''}</td></tr>`; }).join('')}</tbody></table>
      ${rz.cortado ? '<p class="small muted">Mostrando os 3.000 primeiros lançamentos.</p>' : ''}
      <p><button type="button" class="btn ghost small" id="bdRzCsv">Baixar o Razão desta composição (CSV)</button></p>`;
    el.querySelectorAll('[data-nf]').forEach(b => b.onclick = async () => {
      const tr = b.closest('tr'), prox = tr.nextElementSibling;
      if (prox && prox.classList.contains('bd-nfrow')) { prox.remove(); b.setAttribute('aria-expanded', 'false'); return; }
      const x = rz.lancamentos[+b.dataset.nf], nova = document.createElement('tr'); nova.className = 'bd-nfrow'; nova.innerHTML = `<td colspan="${temCc ? 8 : 7}" class="small muted">buscando a nota…</td>`; tr.after(nova); b.setAttribute('aria-expanded', 'true');
      try {
        const n = await api(A() + '/nota-do-lancamento?historico=' + enc(x.historico) + '&valor=' + enc(x.valor) + '&data=' + enc(x.data));
        nova.firstElementChild.innerHTML = !n.achada ? `Nota ${esc(n.numero)} não encontrada nos XML nem nas Entradas de Produtos do MV importadas${n.ambigua ? ` (${n.ambigua} notas com esse número; o histórico não diz o fornecedor)` : ''}. Importe o XML em Provisões › XML ou o relatório Entradas de Produtos do MV (aba Imobilizado).`
          : `<div class="bd-nf"><b>${esc(n.modelo)} ${esc(n.numero)}</b> · ${esc(n.fornecedor)} · ${dataBr(n.emissao)}${n.origem === 'mv' ? ` (entrada no MV${n.entradas_mv > 1 ? `, ${n.entradas_mv} entradas` : ''})` : ''} · total ${money(D(n.total))}${n.origem === 'mv' ? ' <span class="ct-selo">itens do MV</span>' : ''}${n.da_principal ? ' <span class="ct-selo" title="Documento importado na visão principal da empresa">da visão principal</span>' : ''}
            ${n.itens.length ? `<table class="ct-t ct-det"><thead><tr><th>Produto</th><th>NCM</th><th>CFOP</th><th class="v">Qtd.</th><th class="v">Unitário</th><th class="v">Valor</th></tr></thead><tbody>${n.itens.map(i => `<tr><td>${esc(i.produto)}</td><td>${esc(i.ncm)}</td><td>${esc(i.cfop)}</td><td class="v num">${Number(i.quantidade || 0).toLocaleString('pt-BR')} ${esc(i.unidade)}</td><td class="v num">${money(D(i.unitario || 0))}</td><td class="v num">${money(D(i.valor || 0))}</td></tr>`).join('')}</tbody></table>`
              : `<p>${esc(n.descricao || 'Nota de serviço: sem itens de produto.')}</p>`}</div>`;
        nova.firstElementChild.classList.remove('muted');
      } catch (e) { nova.firstElementChild.textContent = e.message; }
    });
    $('bdRzCsv').onclick = () => baixar('razao_composicao.csv', [['Data', 'Conta', 'Histórico', ...(temCc ? ['Centro de custo', 'Centro no sistema contábil'] : []), 'Contrapartida', 'Débito', 'Crédito'], ...rz.lancamentos.map(x => [dataBr(x.data), x.conta, x.historico, ...(temCc ? [ccTxt(ccDe(x) || ''), ccTxt(x.centro_fonte === undefined ? '' : (x.centro_fonte || 'sem'))] : []), x.contrapartida, x.lado === 'D' ? x.valor.replace('.', ',') : '', x.lado === 'C' ? x.valor.replace('.', ',') : ''])]);
    el.querySelectorAll('[data-cci]').forEach(sel => sel.onchange = async () => {
      const x = rz.lancamentos[+sel.dataset.cci], antes = ccDe(x), novo = sel.value; sel.disabled = true;
      try {
        const r = await api('/api/v13/company/' + enc(S.cid) + '/dre-cc/ajustes', { method: 'POST', json: { chave: x.chave, centro: novo } });
        x.centro = novo === 'sem' ? '' : novo;
        if (r.removido) delete x.ajuste; else x.ajuste = { de: r.de, para: r.para, estado: 'pendente', em: new Date().toISOString(), por: '' };
        S.ccSujo = true;
        toast(r.removido ? 'Ajuste desfeito: voltou ao centro que está no sistema contábil.' : `Centro de custo trocado na Controladoria: ${ccTxt(novo)}. Corrija também no sistema contábil (Centro de custo › Ajustes para o sistema contábil).`);
        razaoHtml(rz, ls, comp);
      } catch (e) { toast(e.message, true); sel.value = antes; sel.disabled = false; }
    });
  }
  const ccTxt = k => k === 'sem' || k === SEMCC ? 'Sem centro de custo' : !k ? '' : k + ((S.bd && S.bd.cc_nomes || {})[k] ? ' · ' + S.bd.cc_nomes[k] : '');
  /* v3.0.142: lista do que foi trocado aqui e falta fazer no sistema contábil */
  async function abrirAjustes() {
    let r; try { r = await api('/api/v13/company/' + enc(S.cid) + '/dre-cc/ajustes'); } catch (e) { toast(e.message, true); return; }
    const nm = k => !k ? 'Sem centro de custo' : k + (r.nomes[k] ? ' · ' + r.nomes[k] : '');
    const EST = { pendente: 'Falta fazer no sistema contábil', feito: 'Já corrigido no sistema contábil', diferente: 'O sistema contábil tem outro centro (vale o dele)', sumiu: 'Lançamento não está mais no Razão' };
    const desenha = () => {
      $('detTit').textContent = 'Ajustes de centro de custo para o sistema contábil';
      $('detSub').textContent = r.ajustes.length ? `${r.pendentes} para fazer no sistema contábil. Depois de corrigir lá e importar o Razão de novo, o Saldovera marca como corrigido sozinho.` : '';
      $('detCorpo').innerHTML = r.ajustes.length ? `<table class="ct-t ct-det"><thead><tr><th>Data</th><th>Conta</th><th>Histórico</th><th class="v">Valor</th><th>No sistema contábil</th><th>Trocar para</th><th>Situação</th><th></th></tr></thead><tbody>
        ${r.ajustes.map((a, i) => `<tr class="${a.estado === 'pendente' ? '' : 'bd-fora'}"><td>${dataBr(a.data)}</td><td>${esc(a.conta)}</td><td class="small">${esc(a.historico)}${a.motivo ? `<br><small class="muted">${esc(a.motivo)}</small>` : ''}</td><td class="v num">${money(D(a.valor))} ${a.lado}</td><td>${esc(nm(a.de))}</td><td><b>${esc(nm(a.para))}</b></td><td class="small">${EST[a.estado] || a.estado}${a.por ? `<br><small class="muted">${esc(a.por)} · ${esc(a.em.slice(0, 10))}</small>` : ''}</td><td><button type="button" class="btn link small" data-desf="${i}">${a.estado === 'pendente' ? 'Desfazer' : 'Tirar da lista'}</button></td></tr>`).join('')}</tbody></table>
        ${r.ajustes.some(a => a.estado !== 'pendente') ? '<p><button type="button" class="btn ghost small" id="ajLimpa">Tirar da lista os que o sistema contábil já tem</button></p>' : ''}`
        : '<p class="muted">Nenhum centro de custo trocado na Controladoria. Para trocar: Balancete › clique numa conta › coluna Centro de custo.</p>';
      $('detTot').textContent = '';
      $('detCsv').onclick = () => baixar('ajustes_centro_de_custo_para_dominio.csv', [['Data', 'Conta', 'Histórico', 'Valor', 'D/C', 'Centro no sistema contábil', 'Trocar para', 'Situação', 'Motivo'],
        ...r.ajustes.map(a => [dataBr(a.data), a.conta, a.historico, a.valor.replace('.', ','), a.lado, nm(a.de), nm(a.para), EST[a.estado] || a.estado, a.motivo])]);
      const limpa = async body => { try { await api('/api/v13/company/' + enc(S.cid) + '/dre-cc/ajustes/limpar', { method: 'POST', json: body }); S.ccSujo = true;
        r = await api('/api/v13/company/' + enc(S.cid) + '/dre-cc/ajustes'); desenha(); } catch (e) { toast(e.message, true); } };
      $('detCorpo').querySelectorAll('[data-desf]').forEach(b => b.onclick = () => limpa({ chaves: [r.ajustes[+b.dataset.desf].chave] }));
      if ($('ajLimpa')) $('ajLimpa').onclick = () => limpa({ feitos: true });
    };
    desenha(); if (!$('dlgDet').open) $('dlgDet').showModal();
  }
  /* v3.0.99: regras da natureza gerencial (ordem importa: a primeira que casa vence) */
  function natRegras() {
    const n = JSON.parse(JSON.stringify(S.bd.natureza)); let d = $('dlgNat');
    if (!d) { d = document.createElement('dialog'); d.id = 'dlgNat'; d.className = 'ct-dlg'; document.body.appendChild(d); }
    const desenha = () => {
      d.innerHTML = `<form method="dialog"><header><h2>Natureza gerencial (CAPEX × OPEX)</h2><button class="ct-x" value="cancel" aria-label="Fechar">×</button></header>
        <p class="small muted">Cada lançamento de gasto ganha uma natureza pela <b>primeira regra que casar</b> (de cima para baixo). Centro de custo vem do Saldovera (setor das notas, folha); conta pode ser o código reduzido (1099) ou o começo da classificação (1.3, 4.2.1.01.02). O que não casar vai para a natureza padrão.</p>
        <div class="nat-g"><label>Naturezas (separe por vírgula)<input id="natL" value="${esc(n.naturezas.join(', '))}"></label>
          <label>Padrão<select id="natP">${n.naturezas.map(k => `<option${k === n.padrao ? ' selected' : ''}>${esc(k)}</option>`).join('')}</select></label>
          <label>Contas de gasto (começo da classificação)<input id="natE" value="${esc((n.escopo || []).join(', '))}"></label></div>
        <table class="ct-t nat-t"><thead><tr><th>#</th><th>Quando</th><th>Valor</th><th>Natureza</th><th></th></tr></thead><tbody>${n.regras.map((r, i) => `<tr data-i="${i}"><td>${i + 1}</td>
          <td><select data-k="tipo"><option value="centro"${r.tipo === 'centro' ? ' selected' : ''}>Centro de custo é</option><option value="conta"${r.tipo === 'conta' ? ' selected' : ''}>Conta é / começa com</option></select></td>
          <td><input data-k="valor" value="${esc(r.valor)}" size="14"></td><td><select data-k="natureza">${n.naturezas.map(k => `<option${k === r.natureza ? ' selected' : ''}>${esc(k)}</option>`).join('')}</select></td>
          <td class="nat-ac"><button type="button" data-up="${i}" aria-label="Subir">↑</button><button type="button" data-del="${i}" aria-label="Excluir">×</button></td></tr>`).join('')}</tbody></table>
        <p><button type="button" class="btn ghost small" id="natAdd">+ Regra</button> <button type="button" class="btn link" id="natPad">Voltar ao sugerido</button></p>
        <p id="natErr" class="err small" hidden></p>
        <footer><button class="btn ghost" value="cancel">Cancelar</button><button type="button" class="btn primary" id="natOk">Salvar</button></footer></form>`;
      const ler = () => { n.naturezas = $('natL').value.split(',').map(x => x.trim()).filter(Boolean); n.padrao = $('natP').value; n.escopo = $('natE').value.split(/[,\s]+/).filter(Boolean);
        d.querySelectorAll('tr[data-i]').forEach(tr => { const r = n.regras[+tr.dataset.i]; tr.querySelectorAll('[data-k]').forEach(x => { r[x.dataset.k] = x.value.trim(); }); }); };
      $('natL').onchange = () => { ler(); desenha(); };
      $('natAdd').onclick = () => { ler(); n.regras.push({ tipo: 'centro', valor: '', natureza: n.naturezas[n.naturezas.length - 1] || n.padrao }); desenha(); };
      d.querySelectorAll('[data-del]').forEach(b => b.onclick = () => { ler(); n.regras.splice(+b.dataset.del, 1); desenha(); });
      d.querySelectorAll('[data-up]').forEach(b => b.onclick = () => { ler(); const i = +b.dataset.up; if (i > 0) [n.regras[i - 1], n.regras[i]] = [n.regras[i], n.regras[i - 1]]; desenha(); });
      $('natPad').onclick = async () => { await api(A() + '/natureza', { method: 'POST', json: { padrao: true } }); d.close(); S.bd = null; S.bdNat = ''; desenhar(); };
      $('natOk').onclick = async () => { ler(); try { await api(A() + '/natureza', { method: 'POST', json: { naturezas: n.naturezas, padrao: n.padrao, escopo: n.escopo, regras: n.regras.filter(r => r.valor) } });
        d.close(); S.bd = null; if (!n.naturezas.includes(S.bdNat)) S.bdNat = ''; desenhar(); toast('Regras salvas'); } catch (e) { $('natErr').textContent = e.message; $('natErr').hidden = false; } };
    };
    desenha(); d.showModal();
  }
  let bdT;
  function bdSalvar() {
    clearTimeout(bdT);
    bdT = setTimeout(async () => { try { await api(A() + '/balancete-dominio/grupos', { method: 'POST', json: { grupos: S.bd.grupos.map(g => ({ nome: g.nome, itens: g.itens })) } }); S.bd.grupos_padrao = false; }
      catch (e) { toast(e.message, true); S.bd = null; desenhar(); } }, 350);
  }
  function bdMover(it, de, para) {
    const gs = S.bd.grupos;
    if (de >= 0) gs[de].itens = gs[de].itens.filter(x => x !== it);
    gs.forEach(g => { g.itens = g.itens.filter(x => !(x === it || x.startsWith(it + '.'))); });     // a sintética leva as filhas junto
    if (para >= 0) gs[para].itens.push(it);
    bdSalvar(); desenhar();
  }
  function ligaBalancete(root) {
    if (S.bdPrevia) { ligaPrevia(root); if ($('balMes')) root.querySelector('.ct-barra').insertAdjacentHTML('beforeend', '<button type="button" class="btn link" id="bdVoltar">Balancete do sistema contábil →</button>');
      if ($('bdVoltar')) $('bdVoltar').onclick = () => { S.bdPrevia = false; desenhar(); }; return; }
    if ($('bdPrevia')) $('bdPrevia').onclick = () => { S.bdPrevia = true; desenhar(); };
    if (!S.bd || !S.bd.balancetes.length) return;
    const bd = vistaNat(S.bd);
    root.querySelectorAll('[data-nat]').forEach(b => b.onclick = () => { S.bdNat = b.dataset.nat; desenhar(); });
    if ($('bdNatCfg')) $('bdNatCfg').onclick = natRegras;
    $('bdBal').onchange = e => { S.bdBal = e.target.value; S.bdAbertos = null; desenhar(); };
    root.querySelectorAll('[data-bdv]').forEach(b => b.onclick = () => { S.bdVisao = b.dataset.bdv; desenhar(); });
    if ($('bdFonte')) $('bdFonte').onchange = async e => { try { await api(A() + '/natureza', { method: 'POST', json: { saldovera: e.target.checked } }); S.bd = null; desenhar(); } catch (err) { toast(err.message, true); } };
    if ($('bdCc')) $('bdCc').onchange = e => { S.bdCc = e.target.checked; desenhar(); };
    let tb; $('bdBusca').oninput = e => { clearTimeout(tb); tb = setTimeout(() => { S.bdBusca = e.target.value; desenhar().then(() => { const b = $('bdBusca'); if (b) { b.focus(); b.setSelectionRange(b.value.length, b.value.length); } }); }, 250); };
    if ($('bdMvEnt')) {     // v3.0.161: produtos das notas sem XML, pelo relatório Entradas de Produtos do MV
      const msg = $('bdMvEntMsg');
      api(A() + '/mv-entradas').then(r => { if (r.documentos && msg) msg.textContent = `${r.documentos} documentos do MV guardados (entradas de ${dataBr(r.de)} a ${dataBr(r.ate)}).`; }).catch(() => {});
      $('bdMvEnt').onchange = async ev => {
        for (const f of ev.target.files) {
          const fd = new FormData(); fd.append('file', f); msg.textContent = `lendo ${f.name}…`;
          try { const r = await api(A() + '/mv-entradas', { method: 'POST', body: fd }); msg.textContent = `✓ ${f.name}: ${r.lidos} documentos, ${r.itens} produtos. Guardados: ${r.documentos} documentos (entradas de ${dataBr(r.de)} a ${dataBr(r.ate)}).`; }
          catch (e) { msg.textContent = `✕ ${f.name}: ${e.message}`; }
        }
        ev.target.value = '';
      };
    }
    $('bdCsv').onclick = () => { const cs = bd.centros; baixar(`balancete_${bd.balancete.fim}${ccKey() ? '_cc_' + ccKey().replace(/[^\w]+/g, '-') : ''}.csv`, [['Classificação', 'Código', 'Conta', 'Analítica', 'Saldo anterior', 'Débitos', 'Créditos', 'Saldo atual', 'Explicado pelo Saldovera', ...cs],
      ...bd.linhas.map(l => [l.classe, l.conta, l.nome, l.analitica ? 'S' : 'N', ...['anterior', 'debito', 'credito', 'atual', 'explicado'].map(k => l[k].replace('.', ',')), ...cs.map(c => ((l.cc || {})[c] || '').replace('.', ','))])]); };
    const linhaDe = cls => bd.linhas.find(l => l.classe === cls) || bd.linhas.find(l => l.conta === cls);
    const anDe = it => bd.linhas.filter(l => l.analitica && (l.classe === it || l.classe.startsWith(it + '.') || l.conta === it));
    root.querySelectorAll('[data-tg]').forEach(b => b.onclick = ev => { ev.stopPropagation(); const k = b.dataset.tg; S.bdAbertos.has(k) ? S.bdAbertos.delete(k) : S.bdAbertos.add(k); desenhar(); });
    root.querySelectorAll('.bd-plano tr[data-cls]').forEach(tr => { const abre = () => { const l = linhaDe(tr.dataset.cls); bdComposicao(`${l.classe} ${l.nome}`, l.analitica ? [l] : anDe(l.classe)); };
      tr.onclick = abre; tr.onkeydown = e => { if (e.key === 'Enter') abre(); }; });
    // grupos: clique, mover, arrastar e soltar
    const dono = atribuir(bd);
    root.querySelectorAll('.bd-chip').forEach(li => {
      const it = li.dataset.it, gi = +li.dataset.gi;
      const ls = gi < 0 ? anDe(it) : anDe(it).filter(l => { const d = dono.get(l.classe); return d && d.gi === gi && d.it === it; });
      const abre = () => { const l = linhaDe(it) || {}; bdComposicao(`${l.classe || it} ${l.nome || ''}`.trim(), ls); };
      li.onclick = e => { if (e.target.closest('select, button')) return; abre(); };
      li.onkeydown = e => { if (e.key === 'Enter' && !e.target.closest('select')) abre(); };
      li.querySelector('.bd-mv').onchange = e => { if (e.target.value !== '') bdMover(it, gi, +e.target.value); };
      li.ondragstart = e => { e.dataTransfer.setData('text/plain', JSON.stringify({ it, gi })); e.dataTransfer.effectAllowed = 'move'; li.classList.add('arr'); };
      li.ondragend = () => li.classList.remove('arr');
    });
    root.querySelectorAll('.bd-g').forEach(sec => {
      sec.ondragover = e => { e.preventDefault(); sec.classList.add('alvo'); };
      sec.ondragleave = e => { if (!sec.contains(e.relatedTarget)) sec.classList.remove('alvo'); };
      sec.ondrop = e => { e.preventDefault(); sec.classList.remove('alvo'); try { const d = JSON.parse(e.dataTransfer.getData('text/plain')); if (d.gi !== +sec.dataset.gi) bdMover(d.it, d.gi, +sec.dataset.gi); } catch (_) {} };
    });
    root.querySelectorAll('[data-abre]').forEach(b => b.onclick = ev => { ev.stopPropagation(); const it = b.dataset.abre, g = bd.grupos[+b.dataset.gi];
      const filhas = bd.linhas.filter(l => l.pai === it).map(l => l.classe); if (!filhas.length) return;
      g.itens.splice(g.itens.indexOf(it), 1, ...filhas.filter(f => !g.itens.includes(f))); bdSalvar(); desenhar(); });
    root.querySelectorAll('[data-compg]').forEach(b => b.onclick = () => { const gi = +b.dataset.compg; bdComposicao(bd.grupos[gi].nome, bd.linhas.filter(l => l.analitica && (dono.get(l.classe) || {}).gi === gi)); });
    root.querySelectorAll('[data-ren]').forEach(b => b.onclick = async () => { const g = bd.grupos[+b.dataset.ren], n = ((await pergunta('Renomear grupo', 'Nome', g.nome)) || '').trim(); if (n && n !== g.nome) { g.nome = n; bdSalvar(); desenhar(); } });
    root.querySelectorAll('[data-delg]').forEach(b => b.onclick = async () => { const gi = +b.dataset.delg; if (!(await confirma(`Excluir o grupo "${bd.grupos[gi].nome}"?\n\nAs contas dele vão para "Sem grupo".`))) return; bd.grupos.splice(gi, 1); bdSalvar(); desenhar(); });
    if ($('bdNovo')) $('bdNovo').onclick = async () => { const n = ((await pergunta('Novo grupo', 'Nome', '')) || '').trim(); if (!n) return;
      if (bd.grupos.some(g => g.nome.toUpperCase() === n.toUpperCase())) { toast('Já existe um grupo com esse nome', true); return; } bd.grupos.push({ nome: n, itens: [] }); bdSalvar(); desenhar(); };
    if ($('bdPadrao')) $('bdPadrao').onclick = async () => { if (!(await SVConfirma('Voltar aos grupos sugeridos pelo plano de contas? Os grupos que você montou serão descartados.'))) return;
      await api(A() + '/balancete-dominio/grupos', { method: 'POST', json: { padrao: true } }); S.bd = null; desenhar(); };
  }
  function ligaPrevia(root) {
    if ($('balMes')) $('balMes').onchange = e => { S.balMes = e.target.value; desenhar(); };
    let tb; if ($('balBusca')) $('balBusca').oninput = e => { clearTimeout(tb); tb = setTimeout(() => { S.balBusca = e.target.value; desenhar().then(() => { const b = $('balBusca'); if (b) { b.focus(); b.setSelectionRange(b.value.length, b.value.length); } }); }, 260); };
    if ($('balCsv')) $('balCsv').onclick = () => baixar(`balancete_gerencial_${S.balMes}.csv`, [['Conta', 'Nome', 'Classificação', 'Grupo', 'Abertura', 'Débitos', 'Créditos', 'Movimento', 'Saldo'], ...S.bal.linhas.map(l => [l.conta, l.nome, l.classe, l.grupo, ...['abertura', 'debito', 'credito', 'movimento', 'saldo'].map(k => l[k].replace('.', ','))])]);
    root.querySelectorAll('tr[data-conta]').forEach(tr => tr.onclick = () => {
      if (!temFonte('contabil')) return;
      const rs = S.F.contabil.rows.filter(r => val('contabil', r, 'conta') === tr.dataset.conta && val('contabil', r, 'mes') === S.balMes);
      if (rs.length) detalhe(`${tr.dataset.conta} ${tr.children[1].firstChild.textContent}`, `Composição do movimento de ${nomeMes(S.balMes)} (débito +, crédito −)`, 'contabil', rs); else toast('Sem movimento classificado nesta conta no mês');
    });
  }

  /* ---------- Fontes ---------- */
  async function fontes() {
    const f = S.fontes = await api(A() + '/fontes'), ms = f.meses;
    const ONDE = { folha: 'importe aqui embaixo', compras: 'Provisões › Notas do MV', notas_xml: 'Provisões › XML', financeiro: 'Conciliação › Importar financeiro', extratos: 'Conciliação › Importar extrato', contabil: 'vem das provisões com conta e da conciliação aprovada' };
    return `<div class="ct-fontes">
      <section class="ct-card wide"><header><div><h3>O que já está disponível</h3><small>linhas por fonte e mês — a controladoria só enxerga o que foi importado</small></div></header>
        <div class="ct-scroll"><table class="ct-t"><thead><tr><th>Fonte</th>${ms.map(m => `<th class="v">${nomeMes(m)}</th>`).join('')}<th>De onde vem</th></tr></thead><tbody>
        ${f.fontes.map(x => `<tr><th>${esc(x.nome)}</th>${ms.map(m => `<td class="v num">${x.por_mes[m] ? x.por_mes[m].toLocaleString('pt-BR') : '<span class="z">—</span>'}</td>`).join('')}<td class="small muted">${esc(ONDE[x.chave] || '')}</td></tr>`).join('')}</tbody></table></div></section>
      <section class="ct-card"><header><div><h3>Folha por centro de custo</h3><small>sistema de folha › Relatórios › Movimentos, com quebra por centro de custo (PDF). Um arquivo por competência; reimportar substitui.</small></div></header>
        <label class="ct-drop" id="folhaDrop"><input type="file" id="folhaArq" accept=".pdf" multiple hidden><b>Escolher ou soltar o PDF da folha</b><span>o arquivo só entra se os totais de cada empregado, centro de custo e da empresa fecharem</span></label>
        <div id="folhaMsg" class="small"></div>
        ${f.folhas.length ? `<table class="ct-t"><thead><tr><th>Competência</th><th class="v">Pessoas</th><th class="v">Centros</th><th class="v">Proventos</th><th class="v">FGTS</th><th class="v">Custo gerencial</th><th></th></tr></thead><tbody>
          ${f.folhas.map(x => `<tr><th>${nomeMes(x.competencia)}</th><td class="v num">${x.empregados}</td><td class="v num">${x.centros}</td><td class="v num">${money(D(x.proventos))}</td><td class="v num">${money(D(x.fgts))}</td><td class="v num tot">${money(D(x.custo))}</td><td class="v"><button type="button" class="btn link" data-exfolha="${x.competencia}">Excluir</button></td></tr>`).join('')}</tbody></table>` : '<p class="muted small">Nenhuma folha importada ainda.</p>'}
      </section>${await cfgCard()}</div>`;
  }
  async function cfgCard() {
    let c; try { c = S.cfg = await api(A() + '/config'); } catch (e) { return ''; }
    const contas = `<datalist id="ctContas">${c.plano.map(p => `<option value="${esc(p.conta)}">${esc(p.classe + ' ' + p.nome)}</option>`).join('')}</datalist>`;
    const nomeConta = k => { const p = c.plano.find(x => x.conta === k); return p ? p.nome : (k ? '⚠ fora do plano' : ''); };
    return `<section class="ct-card wide" id="cfgFolha"><header><div><h3>Encargos e contas da folha</h3><small>o relatório de movimentos não traz INSS patronal, RAT, terceiros nem provisões — informe os percentuais da empresa e eles entram no custo como <b>estimados</b>. Em branco ou zero, nada é estimado.</small></div></header>
      <div class="ct-cfg-pct">${Object.entries(c.encargos_nomes).map(([k, n]) => `<label>${esc(n.replace(/ \(estimad[oa]\)/, ''))}<span><input type="text" inputmode="decimal" data-pct="${k}" value="${D(c.encargos[k]) ? esc(String(c.encargos[k]).replace('.', ',')) : ''}" placeholder="0"> %</span></label>`).join('')}
        <label class="ck"><input type="checkbox" id="cfgSobreProv"${c.encargos_sobre_provisoes ? ' checked' : ''}> Encargos (INSS + RAT + terceiros + FGTS 8%) também sobre as provisões</label></div>
      <details${Object.keys(c.contas_folha).length ? ' open' : ''}><summary>Levar a folha ao balancete gerencial (contas por natureza)</summary>
        <p class="muted small">Só as naturezas com débito <b>e</b> crédito entram no balancete gerencial. Se a folha já chega pela integração do sistema contábil, deixe em branco para não contar duas vezes.</p>
        ${contas}<div class="ct-scroll"><table class="ct-t ct-cfg"><thead><tr><th>Natureza</th><th>Débito</th><th>Crédito</th></tr></thead><tbody>
        ${c.naturezas.map(n => { const m = c.contas_folha[n] || {}; return `<tr data-nat="${esc(n)}"><th>${esc(n)}</th>${['debito', 'credito'].map(l => `<td><input list="ctContas" data-lado="${l}" value="${esc(m[l] || '')}" placeholder="conta" aria-label="${esc(n)} — ${l}"><small class="muted">${esc(nomeConta(m[l] || ''))}</small></td>`).join('')}</tr>`; }).join('')}
        </tbody></table></div></details>
      <footer class="ct-cfg-pe"><span id="cfgMsg" class="small"></span><button type="button" class="btn primary" id="cfgSalvar">Salvar</button></footer></section>`;
  }
  async function salvarCfg() {
    const enc_ = {}; document.querySelectorAll('[data-pct]').forEach(i => { enc_[i.dataset.pct] = (i.value || '0').replace(',', '.'); });
    const cf = {}; document.querySelectorAll('#cfgFolha tr[data-nat]').forEach(tr => { const d = tr.querySelector('[data-lado=debito]').value.trim(), c = tr.querySelector('[data-lado=credito]').value.trim(); if (d || c) cf[tr.dataset.nat] = { debito: d, credito: c }; });
    const inc = Object.entries(cf).filter(([, m]) => !m.debito || !m.credito).map(([n]) => n);
    try {
      await api(A() + '/config', { method: 'POST', json: { encargos: enc_, encargos_sobre_provisoes: $('cfgSobreProv').checked, contas_folha: cf } });
      await carregar(); await desenhar(); toast('Configuração salva' + (inc.length ? ` — ${inc.join(', ')} sem débito ou crédito: fica fora do balancete` : ''));
    } catch (e) { const m = $('cfgMsg'); if (m) { m.className = 'small err'; m.textContent = e.message; } }
  }

  /* ---------- Orçamento ---------- */
  async function orcamentoTab() {
    const m = S.orcMes && S.meses.includes(S.orcMes) ? S.orcMes : (S.orcMes = S.mes);
    if (!m) return vazio();
    const o = S.orc = await api(A() + '/orcamento?mes=' + enc(m));
    const outros = o.meses_com_orcamento.filter(x => x !== m);
    const bloco = ind => { const ls = o.linhas.filter(l => l.indicador === ind);
      const tr = ls.reduce((s, l) => s + D(l.realizado), 0), to = ls.reduce((s, l) => s + (l.orcado == null ? 0 : D(l.orcado)), 0);
      return `<section class="ct-card wide"><header><div><h3>${esc(o.indicadores[ind])}</h3><small>${ind === 'folha' ? 'custo gerencial da folha (proventos + FGTS + encargos estimados)' : 'notas do MV pelo setor do rateio'} · realizado ${money(tr)}${to ? ` · orçado ${money(to)}` : ''}</small></div></header>
        ${ls.length ? `<div class="ct-scroll"><table class="ct-t ct-orc"><thead><tr><th>Centro / setor</th><th class="v">Orçado</th><th class="v">Realizado</th><th class="v">Diferença</th><th class="v">% usado</th></tr></thead><tbody>
        ${ls.map(l => { const dif = l.diferenca == null ? null : D(l.diferenca), p = l.pct == null ? null : +l.pct;
          return `<tr><th>${esc(l.centro)}</th><td class="v"><input class="num" inputmode="decimal" data-orc="${ind}" data-cc="${esc(l.centro)}" value="${l.orcado == null ? '' : esc(NF.format(D(l.orcado) / 100))}" placeholder="—" aria-label="Orçado ${esc(l.centro)}"></td>
            <td class="v num">${money(D(l.realizado))}</td><td class="v num${dif > 0 ? ' neg' : ''}">${dif == null ? '' : money(dif)}</td>
            <td class="v">${p == null ? '' : `<span class="ct-dl ${p > 100 ? 'ruim' : p >= 90 ? 'neu' : 'bom'}">${String(p).replace('.', ',')}%</span>`}</td></tr>`; }).join('')}
        </tbody></table></div>` : '<p class="muted small ct-info">Sem realizado neste mês.</p>'}
        <p class="muted small ct-info"><button type="button" class="btn link" data-novocc="${ind}">+ centro sem realizado</button></p></section>`; };
    return `<div class="ct-barra"><label>Mês <select id="orcMes">${S.meses.map(x => `<option value="${x}"${x === m ? ' selected' : ''}>${nomeMes(x)}</option>`).join('')}</select></label>
        ${outros.length ? `<label>Copiar de <select id="orcCopia"><option value="">—</option>${outros.map(x => `<option value="${x}">${nomeMes(x)}</option>`).join('')}</select></label>` : ''}
        <span class="esp"></span><span class="muted small">Acima de 100% = gastou mais que o orçado.</span><button type="button" class="btn primary small" id="orcSalvar">Salvar orçamento</button></div>
      <div class="ct-grid">${bloco('folha')}${bloco('compras')}</div>`;
  }
  const numBr = v => { v = String(v || '').trim().replace(/\s/g, ''); if (!v) return ''; if (v.includes(',')) return v.replace(/\./g, '').replace(',', '.'); return /^\d{1,3}(\.\d{3})+$/.test(v) ? v.replace(/\./g, '') : v; };   // "25.000" = vinte e cinco mil
  function ligaOrcamento(root) {
    $('orcMes').onchange = e => { S.orcMes = e.target.value; desenhar(); };
    if ($('orcCopia')) $('orcCopia').onchange = async e => { if (!e.target.value) return; if (!(await SVConfirma(`Substituir o orçamento de ${nomeMes(S.orcMes)} pelo de ${nomeMes(e.target.value)}?`))) { e.target.value = ''; return; }
      try { await api(A() + '/orcamento', { method: 'POST', json: { mes: S.orcMes, copiar_de: e.target.value } }); toast('Orçamento copiado'); desenhar(); } catch (er) { toast(er.message, true); } };
    root.querySelectorAll('[data-novocc]').forEach(b => b.onclick = async () => { const n = ((await pergunta('Novo centro de custo', 'Nome', '')) || '').trim(); if (!n) return;
      const tb = b.closest('section').querySelector('tbody') || (() => { b.closest('section').querySelector('.ct-info').insertAdjacentHTML('beforebegin', '<div class="ct-scroll"><table class="ct-t ct-orc"><tbody></tbody></table></div>'); return b.closest('section').querySelector('tbody'); })();
      tb.insertAdjacentHTML('beforeend', `<tr><th>${esc(n)}</th><td class="v"><input class="num" inputmode="decimal" data-orc="${b.dataset.novocc}" data-cc="${esc(n)}" placeholder="0,00"></td><td class="v num">${money(0)}</td><td></td><td></td></tr>`); tb.lastElementChild.querySelector('input').focus(); });
    $('orcSalvar').onclick = async () => {
      const linhas = [...root.querySelectorAll('[data-orc]')].filter(i => i.value.trim()).map(i => ({ indicador: i.dataset.orc, centro: i.dataset.cc, valor: numBr(i.value) }));
      try { const r = await api(A() + '/orcamento', { method: 'POST', json: { mes: S.orcMes, linhas } }); toast(`Orçamento de ${nomeMes(S.orcMes)} salvo (${r.gravadas} linha${r.gravadas === 1 ? '' : 's'})`); desenhar(); } catch (e) { toast(e.message, true); }
    };
  }
  async function cardOrcPainel() {
    const g = document.querySelector('.t-painel .ct-grid'); if (!g || !S.mes) return;
    let o; try { o = await api(A() + '/orcamento?mes=' + enc(S.mes)); } catch (_) { return; }
    const ls = o.linhas.filter(l => l.orcado != null); if (!ls.length || !document.querySelector('.t-painel .ct-grid')) return;
    const top = ls.filter(l => l.pct != null).sort((a, b) => +b.pct - +a.pct).slice(0, 8);
    g.insertAdjacentHTML('afterbegin', `<section class="ct-card"><header><div><h3>Orçado × realizado</h3><small>${nomeMes(S.mes)} · centros que mais consumiram o orçamento</small></div><button type="button" class="btn link" data-ir="orcamento">Abrir →</button></header>
      <ul class="ct-bars">${top.map(l => `<li title="${esc(l.centro)}: realizado ${money(D(l.realizado))} de ${money(D(l.orcado))}"><span class="b-n">${esc(l.centro)} <small class="muted">${l.indicador === 'folha' ? 'folha' : 'compras'}</small></span><span class="b-t"><i style="width:${Math.min(100, Math.max(1, +l.pct))}%"${+l.pct > 100 ? ' class="acima"' : ''}></i></span><span class="b-v num">${curto(D(l.realizado))}</span><span class="b-p num">${String(l.pct).replace('.', ',')}%</span></li>`).join('')}</ul></section>`);
    g.querySelector('[data-ir="orcamento"]').onclick = () => ir('orcamento');
  }
  function ligaFontes(root) {
    if ($('cfgSalvar')) $('cfgSalvar').onclick = salvarCfg;
    const inp = $('folhaArq'), drop = $('folhaDrop'); if (!inp) return;
    const sobe = async files => {
      const msg = $('folhaMsg'); msg.innerHTML = '';
      for (const file of files) {
        const fd = new FormData(); fd.append('file', file);
        try { const r = await api(A() + '/folha', { method: 'POST', body: fd });
          msg.innerHTML += `<p class="ok">✓ ${esc(file.name)}: folha de ${nomeMes(r.competencia)} ${r.mesmo_arquivo ? 'já estava importada' : r.substituiu ? 'substituída' : 'importada'} — ${esc(r.avisos[0])}</p>`;
        } catch (e) { msg.innerHTML += `<p class="err">✕ ${esc(file.name)}: ${esc(e.message)}</p>`; }
      }
      const guarda = msg.innerHTML; await periodoInicial(); await carregar(); await desenhar(); if ($('folhaMsg')) $('folhaMsg').innerHTML = guarda;
    };
    inp.onchange = () => inp.files.length && sobe([...inp.files]);
    drop.ondragover = e => { e.preventDefault(); drop.classList.add('sobre'); }; drop.ondragleave = () => drop.classList.remove('sobre');
    drop.ondrop = e => { e.preventDefault(); drop.classList.remove('sobre'); const fs = [...e.dataTransfer.files].filter(f => /\.pdf$/i.test(f.name)); if (fs.length) sobe(fs); };
    root.querySelectorAll('[data-exfolha]').forEach(b => b.onclick = async () => { if (!(await SVConfirma(`Excluir a folha de ${nomeMes(b.dataset.exfolha)} da controladoria?`))) return; try { await api(A() + '/folha/' + enc(b.dataset.exfolha), { method: 'DELETE' }); await periodoInicial(); await carregar(); desenhar(); } catch (e) { toast(e.message, true); } });
  }

  /* ---------- casca ---------- */
  function ir(tab) { S.tab = tab; history.replaceState(null, '', location.pathname + location.search + '#' + tab); desenhar(); }
  /* v3.0.149: redesenhar a mesma aba (filtro, período, abrir/fechar linha) mantém a rolagem da página e das tabelas;
     trocar de aba volta ao começo do conteúdo (ou à posição em que a aba foi deixada), sem pular para o topo da página. */
  const rolagem = {}; let abaNaTela = '';
  const ja = y => { try { scrollTo({ top: y, behavior: 'instant' }); } catch (_) { scrollTo(0, y); } };
  function ctxAtualiza() {
    const de = $('pDe'), ate = $('pAte'), t = x => x.selectedOptions && x.selectedOptions[0] ? x.selectedOptions[0].textContent : '';
    const per = $('periodo').hidden || !ate.value ? '' : (de.value === ate.value ? t(ate) : t(de) + ' a ' + t(ate)), emp = (window.DMF && window.DMF.companyName) || '';
    $('ctOnde').innerHTML = (emp ? `<span class="emp" title="Empresa">${esc(emp)}</span>` : '') + (per ? `<span title="Período analisado">${esc(per)}</span>` : '') +
      (S.cc ? `<span class="f" title="Filtro ativo: vale para as contas de resultado">Centro de custo: ${esc(ccRotulo(S.cc))}</span>` : '');
    $('pCCx').hidden = !S.cc;
  }
  async function desenhar() {
    const main = $('main'), mesma = abaNaTela === S.tab, y = scrollY;
    const dentro = mesma ? [...main.querySelectorAll('.ct-scroll')].map(e => [e.scrollTop, e.scrollLeft]) : [];
    if (abaNaTela) rolagem[abaNaTela] = y;
    main.style.minHeight = main.offsetHeight + 'px'; main.setAttribute('aria-busy', 'true');
    if (!mesma && window.SVEstado) window.SVEstado(main, 'carregando', { texto: 'Juntando o que já está importado…' });
    try { await desenharJa(); } finally { main.removeAttribute('aria-busy'); }
    ctxAtualiza();
    if (mesma) { main.querySelectorAll('.ct-scroll').forEach((e, i) => { if (dentro[i]) { e.scrollTop = dentro[i][0]; e.scrollLeft = dentro[i][1]; } }); main.style.minHeight = ''; ja(y); }
    else { main.style.minHeight = ''; const h = document.querySelector('.ct-head'), preso = h ? h.getBoundingClientRect().bottom + scrollY - 56 : 0;
      const base = Math.min(y, Math.max(0, preso)); ja(abaNaTela && rolagem[S.tab] > base ? rolagem[S.tab] : base);   // as abas não saem de baixo do cursor
      main.classList.remove('ct-in'); void main.offsetWidth; main.classList.add('ct-in'); }
    abaNaTela = S.tab;
  }
  async function desenharJa() {
    const main = $('main'); $('pop').hidden = true;
    document.querySelectorAll('#tabs button').forEach(b => b.setAttribute('aria-current', b.dataset.tab === S.tab ? 'page' : 'false'));
    try {
      main.className = 'ct-main t-' + S.tab;
      if (S.dom && S.tab !== 'balancete') {          // v3.0.105: base só Balancete + Razão do sistema contábil
        main.innerHTML = S.dom.render(S.tab); S.dom.liga(S.tab, main, desenhar);
        main.querySelectorAll('[data-ir]').forEach(b => b.onclick = () => ir(b.dataset.ir));
        return;
      }
      main.innerHTML = S.tab === 'explorar' ? explorar() : S.tab === 'balancete' ? await balancete() : S.tab === 'fontes' ? await fontes() : S.tab === 'orcamento' ? await orcamentoTab() : painel();
    } catch (e) { if (window.SVEstado) window.SVEstado(main, 'erro', { titulo: 'Não foi possível montar esta visão', texto: e.message, tentar: desenhar }); else { main.innerHTML = `<div class="ct-vazio"><h2>Não foi possível montar esta visão</h2><p>${esc(e.message)}</p><button type="button" class="btn ghost" id="denovo">Tentar de novo</button></div>`; $('denovo').onclick = desenhar; } return; }
    if (S.tab === 'explorar' && $('pvFonte')) ligaExplorar(main);
    if (S.tab === 'balancete') ligaBalancete(main);
    if (S.tab === 'fontes') ligaFontes(main);
    if (S.tab === 'orcamento' && $('orcMes')) ligaOrcamento(main);
    if (S.tab === 'painel') cardOrcPainel();
    if ($('mesFoco')) $('mesFoco').onchange = e => { S.mes = e.target.value; desenhar(); };
    main.querySelectorAll('[data-preset]').forEach(b => b.onclick = () => abrirPreset(b.dataset.preset));
    main.querySelectorAll('[data-ir]').forEach(b => b.onclick = () => ir(b.dataset.ir));
    main.querySelectorAll('li[data-bar]').forEach(li => { const abre = () => { const c = li.closest('[data-f]'), f = c.dataset.f, dim = c.dataset.dim, k = li.dataset.bar, t = c.querySelector('h3').textContent;
      let rs = S.F[f].rows.filter(r => val(f, r, 'mes') === S.mes && val(f, r, dim) === k);
      if (/custo|centro de custo/i.test(t) && f === 'folha') rs = rs.filter(r => val(f, r, 'detalhe') === CUSTO);
      if (f === 'financeiro' || f === 'extratos') rs = rs.filter(r => r[IX.valor] < 0);
      detalhe(rot(dim, k), `${t} · ${nomeMes(S.mes)}`, f, rs); }; li.onclick = abre; li.onkeydown = e => { if (e.key === 'Enter') abre(); }; });
  }
  /* v3.0.105: com Razão/Balancete do sistema contábil importado (e sem pedir a visão antiga), a Controladoria inteira usa só essa base */
  async function modoDominio() {
    if (!window.CTDom) return false;
    const dom = window.CTDom({ api, A, esc, money, curto, nomeMes, dataBr, baixar, toast, $, cid: () => S.cid });
    let b; try { b = await dom.carregar(); } catch (_) { return false; }
    if (!b.ativo) { S.dom = null; return false; }
    S.dom = dom; S.F = {}; S.meses = b.meses;
    $('tabs').innerHTML = dom.TABS.map(([k, t]) => `<button type="button" data-tab="${k}">${t}</button>`).join('');
    document.querySelectorAll('#tabs button').forEach(bt => bt.onclick = () => ir(bt.dataset.tab));
    const opts = b.meses.map(m => `<option value="${m}">${nomeMes(m)}</option>`).join('');
    $('pDe').innerHTML = opts; $('pAte').innerHTML = opts; $('pDe').value = dom.D.de; $('pAte').value = dom.D.ate; $('periodo').hidden = !b.meses.length;
    // v3.0.114: filtro por centro de custo (lançamentos com CC importados em Demonstrativos)
    const ccs = (b.cc && b.cc.centros) || [];
    $('pCCw').hidden = !ccs.length; $('pCCimp').hidden = false;   // v3.0.149: a importação fica no menu Mais, sempre à mão
    // v3.0.147: Book de Resultados — apresentação gerencial em PDF com os dados da tela (período e filtro de CC)
    if ($('pPortal')) { $('pPortal').hidden = !window.CTPortal; $('pPortal').onclick = () => window.CTPortal.abrir({ api, esc, toast, nomeMes, cid: S.cid }); }   // v3.0.148
    if ($('pBook')) { $('pBook').disabled = !window.CTBook; $('pBook').title = window.CTBook ? 'Apresentação gerencial em PDF do período e do filtro escolhidos' : 'Importe o Balancete ou o Razão do sistema contábil para gerar o Book de Resultados'; $('pBook').onclick = () => {
      const e = ((window.DMF && window.DMF.empresas) || []).find(x => x.id === S.cid) || {};
      try { window.CTBook.abrir({ D: dom.D, esc, money, nomeMes, empresa: e.name || S.cid, cnpj: e.cnpj || '', logo: S.logo || '' }); } catch (err) { toast(err.message, true); } }; }
    // v3.0.203: logo da empresa no Book (capa e trilho das páginas). Fica guardado por empresa; o Book o recebe já carregado.
    const L = '/api/v22/company/' + enc(S.cid) + '/logo';
    const logoCarrega = async () => { S.logo = ''; try { const r = await fetch(L, { credentials: 'same-origin', cache: 'no-store' }); if (r.ok) { const b = await r.blob();
      S.logo = await new Promise((ok, no) => { const fr = new FileReader(); fr.onload = () => ok(String(fr.result)); fr.onerror = no; fr.readAsDataURL(b); }); } } catch (_) {}
      if ($('pLogoTira')) $('pLogoTira').hidden = !S.logo; if ($('pLogoTxt')) $('pLogoTxt').textContent = S.logo ? 'Trocar o logo do Book' : 'Logo da empresa no Book'; };
    if ($('pLogo')) { $('pLogo').hidden = !window.CTBook; logoCarrega();
      $('pLogoArq').onchange = async ev => { const f = ev.target.files[0]; ev.target.value = ''; if (!f) return;
        try { const fd = new FormData(); fd.append('file', f); await api(L, { method: 'POST', body: fd }); await logoCarrega(); toast('Logo gravado. Ele entra na capa e no trilho das páginas do Book desta empresa.'); } catch (err) { toast(err.message, true); } };
      $('pLogoTira').onclick = async () => { try { await api(L, { method: 'DELETE' }); await logoCarrega(); toast('Logo removido. O Book volta ao padrão.'); } catch (err) { toast(err.message, true); } }; }
    // v3.0.141: aceita o Razão do sistema contábil com quebra por centro de custo (PDF), o cadastro "Centros de Custos" (PDF) e o TXT
    // de lote; vários de uma vez (o cadastro entra primeiro e o Razão recusado por falta dele é tentado de novo)
    $('pCCfile').onchange = async e => {
      const fs = [...e.target.files]; e.target.value = ''; if (!fs.length) return;
      const envia = f => { const fd = new FormData(); fd.append('file', f); return api('/api/v13/company/' + enc(S.cid) + '/dre-cc/importar', { method: 'POST', body: fd }); };
      const msg = r => r.tipo === 'cadastro' ? `Cadastro de centros de custos: ${r.centros} centros.`
        : r.tipo === 'razao' ? `Razão por centro de custo: ${r.linhas.toLocaleString('pt-BR')} lançamentos de resultado em ${r.centros} centros (${dataBr(r.inicio)} a ${dataBr(r.fim)})${r.resultado_sem_cc ? ` · ${r.resultado_sem_cc} sem centro de custo` : ''}.${r.razao_contas ? ` O Razão do período também ficou guardado (${r.razao_contas} contas).` : ''}`
        : `Lançamentos com centro de custo importados: ${r.linhas.toLocaleString('pt-BR')} linhas.`;
      toast(fs.some(f => /\.pdf$/i.test(f.name)) ? 'Lendo o PDF…' : 'Importando…');
      const ok = [], erros = [];
      let fila = fs;
      for (let volta = 0; volta < 2 && fila.length; volta++) {
        const falhou = [];
        for (const f of fila) { try { ok.push(msg(await envia(f))); } catch (err) { falhou.push([f, err.message]); } }
        if (!ok.length || falhou.length === fila.length) { erros.push(...falhou.map(x => x[1])); break; }
        fila = falhou.map(x => x[0]); if (volta === 1) erros.push(...falhou.map(x => x[1]));
      }
      if (ok.length) { toast(ok.join(' ') + (erros.length ? ' ' + erros.join(' ') : ''), !!erros.length); await modoDominio(); S.bd = null; desenhar(); }
      else toast(erros.join(' '), true);
    };
    if (ccs.length) {
      // v3.0.140: vários centros, "só estes" ou "todos exceto estes"; vale para Painel, Resultado, Lançamentos e Balancete
      const ok = new Set(ccs.map(c => c.cc));
      if (S.cc) { S.cc.centros = S.cc.centros.filter(c => ok.has(c)); if (!S.cc.centros.length) S.cc = null; }
      S.ccLista = ccs; S.ccAjPend = (b.cc && b.cc.ajustes_pendentes) || 0; aplicaCC(false);
      $('pCC').onclick = e => { e.stopPropagation(); $('ccPop').hidden ? abreCC() : fechaCC(); };
    }
    balDoPeriodo();
    if (!dom.TABS.some(t => t[0] === S.tab)) S.tab = 'painel';
    return true;
  }
  const ccNome = c => c.cc === 'sem' ? 'Sem centro de custo' : c.cc + (c.nome ? ' · ' + c.nome : '');
  function ccRotulo(f) {
    if (!f) return 'Todos';
    const nm = k => ccNome((S.ccLista || []).find(c => c.cc === k) || { cc: k }), n = f.centros.length;
    const lista = n === 1 ? nm(f.centros[0]) : n === 2 ? f.centros.map(nm).join(' e ') : `${n} centros`;
    return (f.modo === 'exceto' ? 'Todos exceto ' : 'Só ') + lista;
  }
  const ccKey = () => S.dom && S.cc ? S.cc.modo + ':' + S.cc.centros.join(',') : '';
  function aplicaCC(redesenha) {
    const r = ccRotulo(S.cc), b = $('pCC');
    b.textContent = r; b.title = S.cc ? r : 'Todos os centros de custo'; b.classList.toggle('on', !!S.cc);
    if (S.dom) S.dom.setCC(S.cc, r);
    if (redesenha) desenhar();
  }
  function fechaCC() { $('ccPop').hidden = true; $('pCC').setAttribute('aria-expanded', 'false'); }
  function abreCC() {
    const p = $('ccPop'), ccs = S.ccLista || [];
    let modo = S.cc ? S.cc.modo : '', marc = new Set(S.cc ? S.cc.centros : []);
    const lista = q => ccs.filter(c => !q || ccNome(c).toLowerCase().includes(q)).map(c => `<li><label><input type="checkbox" value="${esc(c.cc)}"${marc.has(c.cc) ? ' checked' : ''}><span>${esc(ccNome(c))}</span></label></li>`).join('') || '<li class="muted small">Nenhum centro com esse nome</li>';
    const desenha = () => {
      p.innerHTML = `<header><div class="seg ct-ccmodo" role="radiogroup" aria-label="Como filtrar">
          <button type="button" data-m="" aria-pressed="${!modo}">Todos</button><button type="button" data-m="so" aria-pressed="${modo === 'so'}">Só os marcados</button><button type="button" data-m="exceto" aria-pressed="${modo === 'exceto'}">Todos exceto</button></div>
          <input type="search" id="ccBusca" placeholder="Buscar centro de custo" aria-label="Buscar centro de custo"></header>
        <div class="pop-ac"><button type="button" class="btn link" data-ac="todos">Marcar todos</button><button type="button" class="btn link" data-ac="nenhum">Limpar</button><button type="button" class="btn link" data-ac="inv">Inverter</button></div>
        <ul id="ccUl">${lista('')}</ul>
        <p class="small muted ct-ccinfo" id="ccInfo"></p>
        <p class="small muted ct-ccinfo" id="ccEntrada"></p>
        <footer class="ct-ccfoot"><button type="button" class="btn link" data-ac="ajustes" title="Centros trocados aqui que faltam corrigir no sistema contábil">Ajustes${S.ccAjPend ? ` (${S.ccAjPend})` : ''}</button><label class="btn link" title="Razão do sistema contábil com quebra por centro de custo (PDF), relatório Centros de Custos (PDF) ou arquivo de lote (.txt)">Importar Razão por CC<input type="file" accept=".pdf,.txt,.csv" multiple hidden data-ccimp></label><span class="esp"></span><button type="button" class="btn ghost small" data-ac="cancela">Cancelar</button><button type="button" class="btn primary small" data-ac="aplica">Aplicar</button></footer>`;
      info(); liga();
    };
    const info = () => { const n = marc.size; $('ccInfo').textContent = !modo ? 'Mostrando todos os centros de custo (sem filtro).'
      : !n ? 'Marque ao menos um centro.' : modo === 'so' ? `Mostra só ${n === 1 ? 'o centro marcado' : `os ${n} centros marcados`}.` : `Mostra tudo, menos ${n === 1 ? 'o centro marcado' : `os ${n} centros marcados`}. Ex.: tudo menos obras.`; };
    const liga = () => {
      p.querySelectorAll('[data-m]').forEach(b => b.onclick = () => { modo = b.dataset.m; p.querySelectorAll('[data-m]').forEach(x => x.setAttribute('aria-pressed', x === b)); info(); });
      const ul = $('ccUl');
      const ligaCk = () => ul.querySelectorAll('input').forEach(i => i.onchange = () => { i.checked ? marc.add(i.value) : marc.delete(i.value); if (i.checked && !modo) { modo = 'so'; p.querySelectorAll('[data-m]').forEach(x => x.setAttribute('aria-pressed', x.dataset.m === 'so')); } info(); });
      ligaCk();
      $('ccBusca').oninput = e => { ul.innerHTML = lista(e.target.value.toLowerCase().trim()); ligaCk(); };
      p.querySelectorAll('[data-ac]').forEach(b => b.onclick = () => { const a = b.dataset.ac, vis = [...ul.querySelectorAll('input')].map(i => i.value);
        if (a === 'todos') vis.forEach(v => marc.add(v)); else if (a === 'nenhum') marc.clear(); else if (a === 'inv') vis.forEach(v => marc.has(v) ? marc.delete(v) : marc.add(v));
        if (a === 'cancela') return fechaCC();
        if (a === 'ajustes') { fechaCC(); return abrirAjustes(); }
        if (a === 'aplica') { if (modo && !marc.size) { toast('Marque ao menos um centro de custo', true); return; }
          S.cc = modo ? { modo, centros: ccs.map(c => c.cc).filter(c => marc.has(c)) } : null; fechaCC(); aplicaCC(true); return; }
        ul.querySelectorAll('input').forEach(i => { i.checked = marc.has(i.value); }); info(); });
      p.querySelector('[data-ccimp]').onchange = e => { fechaCC(); $('pCCfile').onchange(e); };
    };
    desenha();
    api('/api/v21/entrada').then(e => { const el = $('ccEntrada'); if (!el) return; const u = (e.eventos || [])[0];
      el.innerHTML = `<b>Pasta de entrada</b>: salve ali o PDF do Razão, Balancete ou Centros de Custos do sistema contábil e o Saldovera importa sozinho.<br><code>${esc(e.pasta)}</code>${u ? `<br>Último: ${esc(u.arquivo)} · ${u.ok ? 'importado' : 'recusado: ' + esc(u.mensagem)}` : ''}`; }).catch(() => {});
    const r = $('pCC').getBoundingClientRect();
    p.style.top = (r.bottom + 6) + 'px'; p.style.left = Math.max(8, Math.min(r.left, innerWidth - 380)) + 'px';
    p.hidden = false; $('pCC').setAttribute('aria-expanded', 'true'); $('ccBusca').focus();
  }
  /* v3.0.143: pasta de entrada — quando o Saldovera importa sozinho um relatório, a tela avisa e se atualiza */
  let entVisto = null;
  async function olhaEntrada() {
    try {
      const e = await api('/api/v21/entrada'), novos = (e.eventos || []).filter(x => entVisto !== null && x.em > entVisto);
      if (entVisto === null || novos.length) entVisto = (e.eventos[0] || {}).em || '';
      if (!novos.length) return;
      toast(novos.map(x => `${x.ok ? 'Importado da pasta de entrada' : 'Pasta de entrada recusou'}: ${x.arquivo} — ${x.mensagem}`).join(' · '), novos.some(x => !x.ok));
      if (novos.some(x => x.ok) && S.dom) { S.bd = null; await modoDominio(); desenhar(); }
    } catch (_) {}
  }
  setInterval(olhaEntrada, 20000);
  function balDoPeriodo() { const bm = S.dom.D.base.balancetes[S.dom.D.ate]; const id = bm ? bm.id : ''; if (id !== (S.bdBal || '')) { S.bdBal = id; S.bd = null; } }
  async function iniciar() {
    try {
      S.csrf = (await fetch('/api/bootstrap', { credentials: 'same-origin', cache: 'no-store' }).then(r => r.json())).csrf;
      if (await modoDominio()) {
        const h = location.hash.slice(1); if (S.dom.TABS.some(t => t[0] === h)) S.tab = h;
        await desenhar(); return;
      }
      await periodoInicial(); await carregar();
      fetch('/api/v330/hospital/ativo?c=' + enc(S.cid), { credentials: 'same-origin' }).then(r => r.json()).then(h => { if (h && h.ativo) { const l = $('hospLink'); l.querySelector('a').href = '/hospital?c=' + enc(S.cid); l.hidden = false; } }).catch(() => {});
      try { S.visoes = (await api(A() + '/visoes')).visoes; } catch (_) {}
      const h = location.hash.slice(1); if (['painel', 'explorar', 'balancete', 'orcamento', 'fontes'].includes(h)) S.tab = h;
      await desenhar();
    } catch (e) { $('main').innerHTML = `<div class="ct-vazio"><h2>Não foi possível abrir a controladoria</h2><p>${esc(e.message)}</p></div>`; }
  }
  document.querySelectorAll('#tabs button').forEach(b => b.onclick = () => ir(b.dataset.tab));
  $('btnAtualizar').onclick = async () => { if (S.dom) { S.bd = null; await modoDominio(); desenhar(); toast('Dados atualizados'); return; } await periodoInicial(); await carregar(); desenhar(); toast('Dados atualizados'); };
  const mudaPeriodo = async () => { if ($('pDe').value > $('pAte').value) $('pAte').value = $('pDe').value;
    if (S.dom) { S.dom.D.de = $('pDe').value; S.dom.D.ate = $('pAte').value; balDoPeriodo(); desenhar(); return; }
    await carregar(); desenhar(); };
  $('pDe').onchange = mudaPeriodo; $('pAte').onchange = mudaPeriodo;
  /* v3.0.149: menu "Mais" (ações secundárias) — teclado: setas, Home/End, Esc; fecha ao clicar fora ou escolher */
  (function () {
    const bt = $('btnMais'), mn = $('mnMais'), itens = () => [...mn.querySelectorAll('[role=menuitem]')].filter(x => !x.hidden);
    const fecha = foco => { if (mn.hidden) return; mn.hidden = true; bt.setAttribute('aria-expanded', 'false'); if (foco) bt.focus(); };
    const abre = () => { mn.hidden = false; bt.setAttribute('aria-expanded', 'true'); const i = itens()[0]; if (i) i.focus(); };
    bt.onclick = e => { e.stopPropagation(); mn.hidden ? abre() : fecha(); };
    mn.addEventListener('click', e => { if (e.target.closest('[role=menuitem]')) fecha(); });
    mn.addEventListener('keydown', e => { const is = itens(), i = is.indexOf(document.activeElement);
      if (e.key === 'ArrowDown') { e.preventDefault(); is[(i + 1) % is.length].focus(); } else if (e.key === 'ArrowUp') { e.preventDefault(); is[(i - 1 + is.length) % is.length].focus(); }
      else if (e.key === 'Home') { e.preventDefault(); is[0].focus(); } else if (e.key === 'End') { e.preventDefault(); is[is.length - 1].focus(); }
      else if (e.key === 'Escape') { e.stopPropagation(); fecha(true); }
      else if ((e.key === 'Enter' || e.key === ' ') && document.activeElement.tagName === 'LABEL') { e.preventDefault(); document.activeElement.click(); } });
    document.addEventListener('click', e => { if (!e.target.closest('#ctMais')) fecha(); });
    new MutationObserver(() => { $('ctMais').hidden = !itens().length; }).observe(mn, { attributes: true, subtree: true, attributeFilter: ['hidden'] });
    $('pCCx').onclick = () => { S.cc = null; aplicaCC(true); $('pCC').focus(); };
  })();
  document.addEventListener('click', e => { const p = $('pop'); if (!p.hidden && !p.contains(e.target) && !e.target.closest('[data-filtro]')) p.hidden = true; });
  $('dlgDet').addEventListener('close', async () => { if (!S.ccSujo) return; S.ccSujo = false; S.bd = null; if (S.dom) await modoDominio(); desenhar(); });
  document.addEventListener('keydown', e => { if (e.key === 'Escape') { $('pop').hidden = true; if (!$('ccPop').hidden) { fechaCC(); $('pCC').focus(); } } });
  document.addEventListener('click', e => { const p = $('ccPop'); if (!p.hidden && !p.contains(e.target) && e.target.id !== 'pCC') fechaCC(); });
  iniciar();
})();
