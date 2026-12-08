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
  const pctTxt = p => {
    if (p == null) return '';
    if (p && Math.abs(p) < 0.05) return (p > 0 ? '+' : '−') + '&lt;0,1%';
    return (p > 0 ? '+' : '') + p.toLocaleString('pt-BR', { maximumFractionDigits: 1 }) + '%';
  };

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
  const SERIES = {
    receita: { nome: 'Receita', grupo: '3' },
    custos: { nome: 'Custos e despesas', grupo: '4' },
    resultado: { nome: 'Resultado', grupo: 'RES' },
    conta: { nome: 'Valor da conta' }
  };

  function escalaGrafico(valores) {
    let menor = 0, maior = 0;
    for (const valor of valores) {
      if (valor == null) continue;
      menor = Math.min(menor, valor);
      maior = Math.max(maior, valor);
    }
    const ideal = Math.max((maior - menor) / 4, 1);
    const ordem = 10 ** Math.floor(Math.log10(ideal));
    const passo = [1, 2, 2.5, 5, 10].map(n => n * ordem).find(n => n >= ideal);
    const piso = Math.floor(menor / passo), teto = Math.ceil(maior / passo) || (piso === 0 ? 4 : 0);
    return Array.from({ length: teto - piso + 1 }, (_, i) => (piso + i) * passo);
  }

  function linhaGrafico(valores, x, y) {
    return valores.map((v, i) => v == null ? '' :
      `${valores[i - 1] == null ? 'M' : 'L'}${x(i)} ${y(v)}`).join(' ');
  }

  function grafico({ meses, series, selecionado, rotulo, modo }) {
    if (!series.some(s => s.valores.some(v => v != null))) return '<p class="pt-vazio">Sem valores publicados neste período.</p>';
    const largura = Math.max(610, 90 + meses.length * 58), altura = 272;
    const esquerda = 94, direita = largura - 12, topo = 16, base = altura - 35;
    const marcas = escalaGrafico(series.flatMap(s => s.valores));
    const min = marcas[0], max = marcas.at(-1);
    const y = v => base - (v - min) / (max - min) * (base - topo), zero = y(0);
    const passo = (direita - esquerda) / meses.length;
    const x = i => Math.round(esquerda + (i + .5) * passo);
    const barraW = Math.min(passo / 4, 30);
    const eixo = v => Math.abs(v) >= 100000 ? curto(v) : v === 0 ? 'R$ 0' : brl(v);
    const desenhos = series.map((s, j) => s.barra
      ? s.valores.map((v, i) => v == null ? '' : `<rect class="pt-serie-${s.id}" x="${x(i) + (j === 0 ? -barraW - 2 : 2)}" y="${Math.min(zero, y(v))}" width="${barraW}" height="${Math.abs(y(v) - zero)}" rx="3"/>`).join('')
      : `<path class="pt-traco pt-serie-${s.id}" d="${linhaGrafico(s.valores, x, y)}"/>${s.valores.map((v, i) => v == null ? '' : `<circle class="pt-ponto pt-serie-${s.id}${meses[i] === selecionado ? ' on' : ''}" cx="${x(i)}" cy="${y(v)}" r="${meses[i] === selecionado ? 6 : 4}"/>`).join('')}`).join('');
    const resumo = (i, icones) => series.map(s => {
      const nome = SERIES[s.id].nome, valor = s.valores[i];
      return icones ? `<div><dt><i class="pt-serie-${s.id}" aria-hidden="true"></i>${nome}</dt><dd>${valor == null ? 'Sem valor' : brl(valor)}</dd></div>` : `${nome}, ${valor == null ? 'sem valor' : brl(valor)}`;
    });
    return `<div class="pt-grafico" data-modo-grafico="${modo}">
      <div class="pt-chart-scroll" tabindex="0" role="region" aria-label="Área do gráfico">
        <svg class="pt-grafico-svg" viewBox="0 0 ${largura} ${altura}" style="--pt-grafico-min:${Math.max(400, 80 + meses.length * 47)}px" role="group" aria-label="${esc(rotulo)}">
          <g aria-hidden="true">${marcas.map(v => `<line class="pt-grade${v === 0 ? ' zero' : ''}" x1="${esquerda}" x2="${direita}" y1="${y(v)}" y2="${y(v)}"/><text class="pt-eixo" x="${esquerda - 10}" y="${y(v) + 4}" text-anchor="end">${eixo(v)}</text>`).join('')}
          ${meses.map((m,i) => i % Math.ceil(meses.length / 24) === 0 || m === selecionado ? `<text class="pt-eixo${m === selecionado ? ' on' : ''}" x="${x(i)}" y="${altura - 12}" text-anchor="middle">${nomeMes(m)}</text>` : '').join('')}
          ${desenhos}</g>
          ${meses.map((m,i) => `<g class="pt-coluna-grafico${m === selecionado ? ' on' : ''}" data-mes="${m}" tabindex="${m === selecionado ? 0 : -1}" role="button" aria-pressed="${m === selecionado}" aria-label="${esc([nomeMes(m), ...resumo(i, false)].join('. '))}">
            <rect class="pt-alvo-grafico" x="${esquerda + i * passo}" y="0" width="${passo}" height="${altura}"/>
            <line class="pt-guia-grafico" x1="${x(i)}" x2="${x(i)}" y1="${topo}" y2="${base}"/>
          </g>`).join('')}
        </svg>
      </div>
      <div class="pt-balao" role="tooltip" hidden></div>
      ${meses.map((m,i) => `<template data-resumo-mes="${m}"><b>${nomeMes(m)}</b><dl>${resumo(i, true).join('')}</dl></template>`).join('')}
      <div class="pt-legenda-grafico">${series.map(s => `<span><i class="pt-serie-${s.id}" aria-hidden="true"></i>${SERIES[s.id].nome}</span>`).join('')}</div>
    </div>`;
  }

  function cartaoGrafico(mes, campos) {
    return `<section class="pt-leitura-grafico" aria-label="Mês selecionado"><h4>${nomeMes(mes)} <span>Mês selecionado</span></h4>
      <div class="pt-leitura-valores">${campos.map(({ nome, grupo, valor, anterior, ref, id }) => {
        const mudanca = valor != null && anterior != null ? valor - anterior : null;
        const taxaMudanca = pct(valor, anterior);
        const variacao = mudanca == null ? '' : `<small>${mudanca > 0 ? '+' : ''}${brl(mudanca)}${taxaMudanca == null ? '' : ' · ' + pctTxt(taxaMudanca)} vs ${nomeMes(ref)}</small>`;
        return `<div><span><i class="pt-serie-${id}" aria-hidden="true"></i>${nome}</span>${valor == null ? '<em>Sem valor no mês</em>' : detalhe(grupo, mes, brl(valor), { titulo: 'Composição de ' + nome })}${variacao}</div>`;
      }).join('')}</div></section>`;
  }

  function mesesDoGrafico(meses, selecionado, quantidade, fimFixado) {
    if (!quantidade) return meses;
    const foco = meses.indexOf(selecionado);
    const fimInicial = fimFixado ? meses.indexOf(fimFixado) + 1 : meses.length;
    const fim = foco >= fimInicial || foco < fimInicial - quantidade ? Math.max(foco + 1, quantidade) : fimInicial;
    return meses.slice(Math.max(0, fim - quantidade), fim);
  }

  function botoesPeriodo(opcoes, ativo, atributo) {
    return `<div class="pt-chart-intervalo" role="group" aria-label="Período do gráfico">${opcoes.map(n => `<button type="button" class="pt-chip${ativo === n ? ' on' : ''}" ${atributo}="${n}" aria-pressed="${ativo === n}">${n ? n + ' meses' : 'Todo o histórico'}</button>`).join('')}</div>`;
  }

  const anoAte = (meses, m) => meses.filter(x => x.slice(0, 4) === m.slice(0, 4) && x <= m);
  const somaPeriodo = (meses, valor) => {
    const valores = meses.map(valor).filter(v => v != null);
    return valores.length ? valores.reduce((a, b) => a + b, 0) : null;
  };
  const taxa = (valor, receita) => valor != null && receita > 0 && receita >= Math.abs(valor) / 100
    ? valor / receita * 100 : null;
  const detalhe = (grupo, mes, texto, { acum = false, cc = '', classe = 'pt-val', titulo = '' } = {}) =>
    `<button type="button" class="${classe}" data-det="${esc(grupo)}" data-periodo="${esc(mes)}"${acum ? ' data-acum="1"' : ''}${cc ? ` data-centro-det="${esc(cc)}"` : ''} title="Ver composição${titulo ? ' de ' + esc(titulo) : ''} · ${nomeMes(mes)}">${texto}</button>`;

  function composicao(M, S, grupo, mes, acum, cc) {
    const patr = /^[12]/.test(grupo);
    const porCentro = grupo === 'CC';
    const meses = acum ? anoAte(M.meses, mes) : [mes];
    const valor = (m, k) => {
      if (porCentro) return ((M.cc.dados[m] || {})[cc] || {})[k];
      if (!patr) return M.val(m, k);
      const linha = (M.P.mov[m] || {})[k];
      return linha && linha[3] != null ? linha[3] * (grupo[0] === '2' ? -1 : 1) : null;
    };
    const linhas = Object.entries(M.contas).filter(([, c]) => c.a &&
      (porCentro ? c.c[0] === '4' : ['RES', 'MARG'].includes(grupo) ? /^[34]/.test(c.c) : (c.c + '.').startsWith(grupo + '.')))
      .map(([k, c]) => {
        const v = somaPeriodo(meses, m => valor(m, k));
        return { k, c, v: v == null ? null : ['RES', 'MARG'].includes(grupo) && c.c[0] === '4' ? -v : v };
      }).filter(l => l.v != null).sort((a, b) => Math.abs(b.v) - Math.abs(a.v) || a.c.n.localeCompare(b.c.n, 'pt-BR'));
    const total = somaPeriodo(linhas, l => l.v);
    const nome = porCentro ? M.cc.nomes[cc] || cc : grupo === 'RES' ? 'Resultado' : grupo === 'MARG' ? 'Margem' : M.nomeCl[grupo] || M.nome(grupo);
    const faixa = (acum ? 'Acumulado até ' : '') + nomeMes(mes) + (!patr && cc ? ' · ' + (M.cc.nomes[cc] || cc) : '');
    const receita = somaPeriodo(meses, M.receita), custo = somaPeriodo(meses, M.gasto);
    const resumo = grupo === 'MARG'
      ? `<p class="pt-filtro">Margem = resultado ÷ receita. Receita ${brl(receita)} · Custos e despesas ${brl(custo)} · Resultado ${brl(total)}. A taxa é omitida quando a receita é nula, negativa ou inferior a 1% do valor de referência.</p>`
      : patr ? '<p class="pt-dica">Saldos de fechamento. O Razão mostra os movimentos disponíveis para a conta.</p>' : '';
    return `<header class="pt-dh"><div><small>${esc(faixa)}</small><h3 id="ptDlgTitulo">${esc(nome)}</h3><p>${brl(total)} · ${linhas.length} contas</p></div><button class="pt-x" type="button" data-fecha aria-label="Fechar">×</button></header>
      ${resumo}${linhas.length ? `<div class="pt-chips"><input type="search" id="ptCompQ" aria-label="Filtrar contas" placeholder="Buscar conta, código ou classificação"></div>
      <div class="pt-scroll pt-lc"><table class="pt-t pt-comp"><thead><tr><th scope="col">Conta</th><th scope="col">Valor</th>${S.lanc ? '<th scope="col">Detalhe</th>' : ''}</tr></thead><tbody>
      ${linhas.map(({ k, c, v }) => `<tr><th scope="row">${esc(c.n)} <small class="pt-cl">${esc(k)} · ${esc(c.c)}</small></th><td class="${v < 0 ? 'neg' : ''}">${brl(v)}</td>${S.lanc ? `<td><button type="button" class="pt-chip" data-dlg-lc="${esc(k)}" aria-label="Ver lançamentos de ${esc(c.n)}">Lançamentos</button></td>` : ''}</tr>`).join('')}
      </tbody></table><p class="pt-vazio" id="ptCompEmpty" hidden>Nenhuma conta encontrada.</p></div>` : '<p class="pt-vazio">Sem valores publicados neste recorte.</p>'}`;
  }

  /* ---------- telas ---------- */
  const delta = (a, b, bom) => { const p = pct(a, b); if (p == null || a == null || b == null) return ''; const up = a - b >= 0; return `<span class="${(up === bom) ? 'up' : 'down'}">${up ? '▲' : '▼'} ${pctTxt(p)}</span> vs ${''}`; };
  function minigrafico(valores) {
    const validos = valores.filter(x => x != null);
    if (validos.length < 2) return '';
    const min = Math.min(...validos), max = Math.max(...validos);
    const pontos = valores.map((v, i) => v == null ? '' :
      (valores[i - 1] == null ? 'M' : 'L') + (3 + i * 64 / (valores.length - 1)) + ' ' + (max === min ? 14 : 25 - (v - min) * 22 / (max - min)));
    return `<svg class="pt-spark" viewBox="0 0 70 28" aria-hidden="true"><path d="${pontos.join(' ')}"/></svg>`;
  }
  function cabecalho(titulo, subtitulo, periodo) {
    return `<div class="pt-secao"><span class="pt-secao-icone" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6"><path d="M4 4v16h16M8 16v-4m4 4V8m4 8V5m4 11v-6"/></svg></span><div><div class="pt-secao-titulo"><h2>${titulo}</h2><span class="pt-periodo">${periodo}</span></div><p class="sub">${subtitulo}</p></div></div>`;
  }
  function geral(M, S) {
    const m = S.mes, a = M.anterior(m), r = M.receita(m), g = M.gasto(m), res = M.resultado(m), cx = M.saldo(m, '1.1.1');
    const marg = taxa(res, r);
    const periodo = S.painelMeses || 6;
    const meses = mesesDoGrafico(M.meses, m, periodo, S.fimPainel);
    const campos = [
      { id: 'receita', ler: M.receita, barra: true },
      { id: 'custos', ler: M.gasto, barra: true },
      { id: 'resultado', ler: M.resultado }
    ];
    const series = campos.map(({ id, ler, barra }) => ({ id, barra, valores: meses.map(ler) }));
    const leitura = campos.map(({ id, ler }) => ({ id, ...SERIES[id], valor: ler(m), anterior: a ? ler(a) : null, ref: a }));
    const k = (t, v, ant, bom, grupo, serie) => detalhe(grupo, m,
      `<small>${t}</small><b>${brl(v)}</b><span class="pt-kpi-rodape">${a ? delta(v, ant, bom) + nomeMes(a) : nomeMes(m)}${minigrafico(meses.map(serie))}</span><i aria-hidden="true">↗</i>`,
      { classe: 'pt-kpi pt-drill', titulo: t });
    const msg = (M.P.mensagens || {})[m] ? `<div class="pt-msg"><small>Mensagem do escritório · ${nomeMes(m)}</small>${esc(M.P.mensagens[m])}</div>` : '';
    const grupos = M.filhosDe('4').flatMap(p => M.filhosDe(p).length ? M.filhosDe(p) : [p]).map(p => [p, M.soma(p, m)]).filter(x => x[1] > 0).sort((x, y) => y[1] - x[1]).slice(0, 8), tot = g > 0 ? g : null, mx = grupos[0] ? grupos[0][1] : 1;
    const centros = Object.entries(M.gastosCC(m)).filter(([, v]) => v > 0).sort((a, b) => b[1] - a[1]).slice(0, 5);
    const ranking = centros.length ? `<section class="pt-card pt-centros-resumo"><header><h3>Maiores centros de custo</h3><small>${nomeMes(m)}</small></header><div class="pt-centros-grade">${centros.map(([cc, valor]) => detalhe('CC', m, `<span>${esc(M.cc.nomes[cc] || cc)}</span><b>${brl(valor)}</b>`, { cc, classe: 'pt-centro-mini', titulo: M.cc.nomes[cc] || cc })).join('')}</div></section>` : '';
    return `${cabecalho('Visão geral', 'Indicadores e composição do resultado do mês.', nomeMes(m))}${msg}
      <div class="pt-kpis">${k('Receita', r, a && M.receita(a), true, '3', M.receita)}${k('Custos e despesas', g, a && M.gasto(a), false, '4', M.gasto)}${k('Resultado', res, a && M.resultado(a), true, 'RES', M.resultado)}
      ${detalhe('MARG', m, `<small>Margem</small><b>${marg == null ? '—' : pctTxt(marg).replace(/^\+/, '')}</b><span>${marg == null ? 'Receita insuficiente para a taxa' : 'Resultado ÷ receita'}</span><i aria-hidden="true">↗</i>`, { classe: 'pt-kpi pt-drill', titulo: 'Margem' })}
      ${cx == null ? '' : detalhe('1.1.1', m, `<small>Caixa e bancos</small><b>${brl(cx)}</b><span>Saldo no fim do mês</span><i aria-hidden="true">↗</i>`, { classe: 'pt-kpi pt-drill', titulo: 'Caixa e bancos' })}</div>
      <div class="pt-grid"><section class="pt-card pt-card-grafico"><header><div><h3>Desempenho mensal</h3><small>${nomeMes(meses[0])} a ${nomeMes(meses.at(-1))}</small></div>${botoesPeriodo([3, 6, 12], periodo, 'data-painel-meses')}</header>
      ${grafico({ meses, series, selecionado: m, rotulo: 'Receita, custos e resultado por mês', modo: 'painel' })}
      ${cartaoGrafico(m, leitura)}</section>
      <section class="pt-card"><header><h3>Onde está o custo</h3><small>${nomeMes(m)}</small></header><div class="pt-bars">${grupos.length ? grupos.map(([p, v]) => `<button type="button" class="pt-row" data-det="${esc(p)}" data-periodo="${m}"><span class="pt-nm">${esc(M.nome(p))}</span><span class="pt-trk"><i style="width:${(v / mx * 100).toFixed(1)}%"></i></span><span class="pt-v">${curto(v)}</span><span class="pt-p">${tot ? (v / tot * 100).toFixed(0) + '%' : '—'}</span></button>`).join('') : '<p class="pt-vazio">Sem custos neste mês.</p>'}</div></section></div>${ranking}`;
  }
  function resultado(M, S) {
    const de = M.meses.includes(S.resultadoDe) ? S.resultadoDe : M.meses[0];
    const ate = M.meses.includes(S.resultadoAte) ? S.resultadoAte : M.meses.at(-1);
    const cols = M.meses.filter(m => m >= de && m <= ate);
    const ano = ate.slice(0, 4), noAno = anoAte(M.meses, ate);
    const selecionaMes = (id, rotulo, escolhido, valido) => `<label>${rotulo}<select id="${id}" aria-label="${rotulo} do período do resultado">${M.meses.filter(valido).map(m => `<option value="${m}"${m === escolhido ? ' selected' : ''}>${nomeMes(m)}</option>`).join('')}</select></label>`;
    const periodo = de === ate ? nomeMes(de) : nomeMes(de) + ' a ' + nomeMes(ate);
    const celula = (grupo, v, m, acum = false) => `<td class="${v < 0 ? 'neg ' : ''}${m === S.mes && !acum ? 'pt-atual' : ''}">${v == null ? '—' : detalhe(grupo, m, brl(v), { acum, titulo: grupo === 'RES' ? 'Resultado' : M.nome(grupo) })}</td>`;
    const linhaDe = (p, nivel) => { const fs = M.filhosDe(p), aberto = S.aberto.has(p), temF = fs.length > 0;
      const vs = cols.map(m => M.soma(p, m)), ac = somaPeriodo(noAno, m => M.soma(p, m));
      const td = (v, m, acum = false) => celula(p, v, m, acum);
      let h = `<tr class="x n${Math.min(nivel, 2)} ${temF ? 'pt-sintetica' : 'pt-analitica'}" data-p="${esc(p)}"><th style="padding-left:${10 + nivel * 16}px">${temF ? `<button type="button" class="pt-no" aria-expanded="${aberto}" data-no="${esc(p)}"><span class="tg">${aberto ? '▾' : '▸'}</span>${esc(M.nome(p))}</button>` : `<span class="tg"></span>${esc(M.nome(p))}`}</th>${vs.map((v, i) => td(v, cols[i])).join('')}${td(ac, ate, true)}<td class="pt-acts">${!temF && S.lanc && M.chave[p] ? `<button type="button" class="pt-chip" data-lc="${esc(M.chave[p])}">Lançamentos</button>` : ''}<button type="button" class="pt-chip" data-ev="${esc(p)}">Evolução</button></td></tr>`;
      if (aberto) for (const f of fs) h += linhaDe(f, nivel + 1);
      return h; };
    return `${cabecalho('Resultado', 'Expanda as contas ou clique nos valores para abrir a composição.', periodo)}<section class="pt-card pt-resultado-card"><div class="pt-resultado-barra"><div class="pt-filtros-periodo" role="group" aria-label="Período do resultado">${selecionaMes('ptResultadoDe', 'De', de, m => m <= ate)}${selecionaMes('ptResultadoAte', 'Até', ate, m => m >= de)}<button type="button" class="pt-btn" data-rperiodo>Todos os meses</button></div><div class="pt-chips pt-acoes-resultado" role="group" aria-label="Expansão das contas"><button type="button" class="pt-btn pt-prim" data-rniveis="analiticas">Abrir contas analíticas</button><button type="button" class="pt-btn" data-rniveis="grupos">Recolher grupos</button></div></div><div class="pt-periodo-info">${cols.length} ${cols.length === 1 ? 'mês publicado' : 'meses publicados'} · Acumulado de ${ano} até ${nomeMes(ate)}</div><div class="pt-scroll" id="ptResultadoScroll" tabindex="0" role="region" aria-label="Tabela de resultado por mês"><table class="pt-t pt-resultado"><thead><tr><th scope="col">Conta</th>${cols.map(m => `<th scope="col"${m === S.mes ? ' class="pt-mes-atual"' : ''}>${nomeMes(m)}</th>`).join('')}<th scope="col">Acumulado ${ano}</th><th></th></tr></thead><tbody>
      ${M.agg['3'] ? linhaDe('3', 0) : ''}${M.agg['4'] ? linhaDe('4', 0) : ''}<tr class="n0"><th>Resultado</th>${cols.map(m => celula('RES', M.resultado(m), m)).join('')}${celula('RES', somaPeriodo(noAno, M.resultado), ate, true)}<td></td></tr></tbody></table></div></section>`;
  }
  function centros(M, S) {
    const cc = M.cc; if (!cc.meses.length) return '<h2>Centros de custo</h2><p class="pt-vazio">Os gastos por centro de custo ainda não estão disponíveis para esta empresa.</p>';
    const ms = cc.meses.filter(m => m <= S.mes); if (!ms.length) return '<h2>Centros de custo</h2><p class="pt-vazio">Sem dados de centro de custo até este mês.</p>';
    const modo = S.ccModo, per = modo === 'ano' ? anoAte(ms, S.mes) : ms.includes(S.mes) ? [S.mes] : [];
    const soma = per.reduce((o, m) => { const g = M.gastosCC(m); for (const k in g) o[k] = (o[k] || 0) + g[k]; return o; }, {});
    const ls = Object.entries(soma).filter(([, v]) => v).sort((a, b) => (a[0] === 'sem') - (b[0] === 'sem') || b[1] - a[1]);
    const tot = ls.reduce((t, [, v]) => t + v, 0), mx = Math.max(1, ...ls.map(x => Math.abs(x[1])));
    const rec = somaPeriodo(per, M.receita), peso = taxa(tot, rec);
    return `${cabecalho('Gastos por centro de custo', 'Clique em um centro para abrir a composição do gasto por conta.', modo === 'ano' ? 'Até ' + nomeMes(S.mes) : nomeMes(S.mes))}
      <div class="pt-chips"><button type="button" class="pt-chip${modo === 'mes' ? ' on' : ''}" data-ccmodo="mes" aria-pressed="${modo === 'mes'}">Só ${nomeMes(S.mes)}</button><button type="button" class="pt-chip${modo === 'ano' ? ' on' : ''}" data-ccmodo="ano" aria-pressed="${modo === 'ano'}">Acumulado ${S.mes.slice(0, 4)}</button></div>
      <section class="pt-card"><header><h3>${modo === 'ano' ? 'Acumulado até ' : ''}${nomeMes(S.mes)}</h3><small>Total ${per.length ? brl(tot) : '—'}${peso != null ? ' · ' + pctTxt(peso).replace(/^\+/, '') + ' da receita' : ''}</small></header>
      <div class="pt-bars">${ls.length ? ls.map(([k, v]) => detalhe('CC', S.mes,
        `<span class="pt-nm">${esc(cc.nomes[k] || k)}</span><span class="pt-trk"><i style="width:${Math.abs(v) / mx * 100}%"></i></span><span class="pt-v">${brl(v)}</span><span class="pt-p">${tot ? (v / tot * 100).toFixed(0) + '%' : '—'}</span>`,
        { acum: modo === 'ano', cc: k, classe: 'pt-row', titulo: cc.nomes[k] || k })).join('') : '<p class="pt-vazio">Sem gastos por centro de custo publicados neste recorte.</p>'}</div></section>`;
  }
  function evolucao(M, S) {
    const opts = [['RES', 'Resultado'], ...Object.keys(M.agg).sort((a, b) => a.localeCompare(b, 'pt-BR', { numeric: true })).map(p => [p, p + ' · ' + M.nome(p)])];
    const sel = opts.some(o => o[0] === S.ev) ? S.ev : 'RES';
    const titulo = opts.find(o => o[0] === sel)[1], mes = S.mes, anterior = M.anterior(mes);
    const periodo = S.evolucaoMeses ?? 12, ms = mesesDoGrafico(M.meses, mes, periodo, S.fimEvolucao);
    const ler = m => sel === 'RES' ? M.resultado(m) : M.soma(sel, m);
    const vs = ms.map(ler), id = sel === 'RES' ? 'resultado' : 'conta';
    return `${cabecalho('Evolução', 'Selecione um mês no gráfico e clique no valor para abrir a composição.', nomeMes(ms[0]) + ' a ' + nomeMes(ms.at(-1)))}
      <div class="pt-pick"><select id="ptEv" aria-label="Conta ou grupo">${opts.map(o => `<option value="${esc(o[0])}"${o[0] === sel ? ' selected' : ''}>${esc(o[1])}</option>`).join('')}</select></div>
      <section class="pt-card pt-card-grafico"><header><h3>${esc(titulo)}</h3>${botoesPeriodo([6, 12, 0], periodo, 'data-evolucao-meses')}</header>
        <div class="pt-evolucao-grafico">${grafico({ meses: ms, series: [{ id, valores: vs }], selecionado: mes, rotulo: titulo, modo: 'evolucao' })}
        ${cartaoGrafico(mes, [{ id, nome: SERIES[id].nome, grupo: sel, valor: ler(mes), anterior: anterior ? ler(anterior) : null, ref: anterior }])}</div>
        <details class="pt-dados-grafico"><summary>Ver valores por mês</summary><div class="pt-scroll" tabindex="0" role="region" aria-label="Valores por mês"><table class="pt-t"><thead><tr>${ms.map(m => `<th scope="col">${nomeMes(m)}</th>`).join('')}</tr></thead><tbody><tr>${vs.map((v, i) => `<td class="${v < 0 ? 'neg' : ''}">${v == null ? '—' : detalhe(sel, ms[i], brl(v))}</td>`).join('')}</tr></tbody></table></div></details></section>`;
  }

  function posicao(M, S) {
    const m = S.mes, g = [['Ativo circulante', '1.1', 1], ['Ativo não circulante', '1.2', 1], ['Passivo circulante', '2.1', -1], ['Passivo não circulante', '2.2', -1], ['Patrimônio líquido', '2.3', -1]].map(([n, p, s]) => [n, M.saldo(m, p), s, p]);
    if (g.every(x => x[1] == null)) return '<h2>Posição patrimonial</h2><p class="pt-vazio">A posição patrimonial deste mês ainda não está disponível.</p>';
    const ac = g[0][1], pc = g[2][1] == null ? null : -g[2][1], cx = M.saldo(m, '1.1.1');
    // v3.0.160: composição dos saldos — árvore completa até a conta analítica (ex.: cada conta do imobilizado e da depreciação)
    const T = arvoreSaldos(M), a = M.anterior(m), sg = p => p.charAt(0) === '2' ? -1 : 1;
    const nomeP = p => M.nomeCl[p] || (T.folha[p] ? M.contas[T.folha[p]].n : p);
    const td = (v, p, mes) => `<td class="${v < 0 ? 'neg' : ''}">${v == null ? '—' : mes ? detalhe(p, mes, brl(v), { titulo: nomeP(p) }) : brl(v)}</td>`;
    const linhaDe = (p, n) => { const fs = T.filhos(p), ab = S.abertoP.has(p), v = (T.ag[p] || {})[m], va = a ? (T.ag[p] || {})[a] : null;
      if (v == null && va == null) return ''; if (!v && !va && !S.zerP) return '';
      const k = !fs.length ? T.folha[p] : '', dv = v != null && va != null ? (v - va) * sg(p) : null;
      let h = `<tr class="x n${Math.min(n, 2)}" data-pp="${esc(p)}"><th style="padding-left:${10 + n * 16}px"><span class="tg">${fs.length ? (ab ? '▾' : '▸') : ''}</span>${esc(nomeP(p))}${nomeP(p) !== p ? `<small class="pt-cl">${esc(p)}</small>` : ''}</th>${a ? td(va == null ? null : va * sg(p), p, a) : ''}${td(v == null ? null : v * sg(p), p, m)}${a ? td(dv) : ''}<td class="pt-acts">${k && S.lanc ? `<button type="button" class="pt-chip" data-lc="${esc(k)}" data-lcac="1">Composição</button>` : ''}</td></tr>`;
      if (ab) for (const f of fs) h += linhaDe(f, n + 1); return h; };
    const corpo = ['1', '2'].filter(p => T.ag[p]).map(p => linhaDe(p, 0)).join('');
    return `<h2>Posição patrimonial</h2><p class="sub">Saldos no fim de ${nomeMes(m)}${a ? ', comparados a ' + nomeMes(a) : ''}. Clique num grupo para abrir até as contas${S.lanc ? '; em cada conta, “Composição” mostra os lançamentos que formam o saldo' : ''}.</p><div class="pt-kpis">${cx == null ? '' : `<div class="pt-kpi"><small>Caixa e bancos</small><b>${curto(cx)}</b></div>`}${ac != null && pc ? `<div class="pt-kpi"><small>Liquidez corrente</small><b>${(ac / pc).toLocaleString('pt-BR', { maximumFractionDigits: 2 })}</b><span>ativo circulante ÷ passivo circulante</span></div>` : ''}</div>
      <section class="pt-card"><header><h3>Resumo</h3><small>${nomeMes(m)}</small></header><div class="pt-scroll"><table class="pt-t"><tbody>${g.filter(x => x[1] != null && x[1] !== 0).map(([n, v, s, p]) => `<tr><th>${n}</th><td>${detalhe(p, m, brl(v * s), { titulo: n })}</td></tr>`).join('')}</tbody></table></div></section>
      <section class="pt-card"><header><h3>Composição dos saldos</h3><span><button type="button" class="pt-chip" data-ptudo="1">Abrir tudo</button> <button type="button" class="pt-chip" data-ptudo="0">Recolher</button></span><label class="pt-ck"><input type="checkbox" id="ptZerP"${S.zerP ? ' checked' : ''}> mostrar contas zeradas</label></header><div class="pt-scroll"><table class="pt-t"><thead><tr><th>Conta</th>${a ? `<th>${nomeMes(a)}</th>` : ''}<th>${nomeMes(m)}</th>${a ? '<th>Variação</th>' : ''}<th></th></tr></thead><tbody>${corpo}</tbody></table></div>
      <p class="pt-dica">Passivo e patrimônio líquido aparecem positivos; contas redutoras (ex.: depreciação acumulada) aparecem negativas.</p></section>`;
  }

  /* v3.0.160: composição de uma conta — lançamentos do Razão dos meses publicados (só se o escritório liberou) */
  function dialogoLanc(r, S, acum) {
    const ls = r.lanc;
    const dt = d => d ? d.slice(8, 10) + '/' + d.slice(5, 7) + '/' + d.slice(0, 4) : '', md = r.meses.length > 1 ? nomeMes(r.meses[0]) + ' a ' + nomeMes(r.meses[r.meses.length - 1]) : nomeMes(r.meses[0]);
    const k = (t, v) => `<div class="pt-kpi"><small>${t}</small><b>${v == null ? '—' : brl(v)}</b></div>`;
    return `<header class="pt-dh"><div><small>${esc(r.classificacao)} · ${esc(r.origem)}${S.cc ? ' · ' + esc(S.ccNome) : ''}</small><h3 id="ptDlgTitulo">${esc(r.nome)}</h3><p>${md}</p></div><button type="button" class="pt-x" data-fecha aria-label="Fechar">×</button></header>
      <div class="pt-chips">${S.voltar ? '<button type="button" class="pt-chip" data-voltar>← Composição</button>' : ''}<button type="button" class="pt-chip${acum ? '' : ' on'}" data-lcm="0" aria-pressed="${!acum}">Só ${nomeMes(S.mes)}</button><button type="button" class="pt-chip${acum ? ' on' : ''}" data-lcm="1" aria-pressed="${acum}">Acumulado até ${nomeMes(S.mes)}</button><input type="search" id="ptLcQ" aria-label="Buscar no histórico" placeholder="Buscar no histórico"></div>
      <div class="pt-kpis">${r.saldo_anterior == null ? '' : k('Saldo anterior', r.saldo_anterior)}${k('Débitos', r.debitos)}${k('Créditos', r.creditos)}${r.saldo_final == null ? '' : k('Saldo final', r.saldo_final)}</div>
      <div class="pt-scroll pt-lc"><table class="pt-t"><thead><tr><th>Data</th><th>Histórico</th>${S.cc ? '' : '<th>Contrapartida</th>'}<th>Débito</th><th>Crédito</th></tr></thead><tbody>
      ${ls.length ? ls.map(l => `<tr><td class="pt-dt">${dt(l[0])}</td><th>${esc(l[3])}${l[5] ? ` <button type="button" class="pt-chip pt-nota-btn" data-nota="${esc(l[5])}" data-nota-mes="${esc(l[0].slice(0, 7))}" aria-expanded="false">Produtos e serviços</button>` : ''}</th>${S.cc ? '' : `<td class="pt-cp">${esc(l[4])}</td>`}<td>${l[1] === 'D' ? brl(l[2]) : ''}</td><td>${l[1] === 'C' ? brl(l[2]) : ''}</td></tr>`).join('') : `<tr><td colspan="5" class="pt-vazio">${r.total ? 'Nenhum lançamento com esse texto.' : 'Sem lançamentos do Razão neste período. O saldo pode vir só do Balancete.'}</td></tr>`}</tbody></table><p id="ptLancEmpty" class="pt-vazio" hidden>Nenhum lançamento encontrado.</p></div>
      <p class="pt-dica">${r.total} lançamento${r.total === 1 ? '' : 's'}${r.truncado ? ` · mostrando os ${r.lanc.length} mais recentes` : ''}. Fonte: ${esc(r.origem)} do sistema contábil, só meses publicados pelo escritório.</p>`;
  }

  function detalhesDaNota(nota) {
    if (!nota.achada) return '<p>Documento sem vínculo confirmado nos arquivos fiscais ou nas Entradas de Produtos do MV.</p>';
    const numero = v => v == null || v === '' || !Number.isFinite(Number(v)) ? '—'
      : Number(v).toLocaleString('pt-BR', { maximumFractionDigits: 6 });
    const dinheiro = (v, casas = 2) => v == null || v === '' || !Number.isFinite(Number(v)) ? '—'
      : Number(v).toLocaleString('pt-BR', { style: 'currency', currency: 'BRL', maximumFractionDigits: casas });
    const dia = nota.emissao ? esc(nota.emissao.slice(0, 10).split('-').reverse().join('/')) : '—';
    return `<p><strong>${esc(nota.modelo)} ${esc(nota.numero)}</strong> · ${esc(nota.fornecedor)} · ${dia} · Total ${dinheiro(nota.total)} · ${nota.origem === 'mv' ? 'Entradas de Produtos do MV' : 'XML'}</p>
      ${nota.descricao ? `<p class="pt-servico"><b>Descrição do serviço</b><br>${esc(nota.descricao)}</p>` : ''}
      ${nota.itens.length ? `<div class="pt-nota-scroll"><table class="pt-t"><thead><tr><th scope="col">Produto</th><th scope="col">NCM</th><th scope="col">CFOP</th><th scope="col">Quantidade</th><th scope="col">Unitário</th><th scope="col">Valor</th></tr></thead><tbody>
        ${nota.itens.map(i => `<tr><th scope="row">${esc(i.produto)}</th><td>${esc(i.ncm || '—')}</td><td>${esc(i.cfop || '—')}</td><td>${numero(i.quantidade)} ${esc(i.unidade)}</td><td>${dinheiro(i.unitario, 6)}</td><td>${dinheiro(i.valor)}</td></tr>`).join('')}</tbody></table></div>`
        : nota.descricao ? '' : '<p>O documento vinculado está sem itens ou descrição de serviço na fonte.</p>'}`;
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
    const $ = id => document.getElementById(id), S = { mes: '', aba: 'geral', aberto: new Set(['3', '4']), abertoP: new Set(['1', '2', '1.1', '1.2', '2.1', '2.2', '2.3']), zerP: false, ccModo: 'mes', ev: 'RES', cc: '', ccNome: '', lanc: false }; let M = null, P0 = null, csrf = '', cid = '';
    const get = async u => { const r = await fetch(u, { credentials: 'same-origin', cache: 'no-store' }); if (r.status === 401) { location.replace('/entrar?volta=' + encodeURIComponent('/portal' + location.search)); throw new Error('login'); } const j = await r.json(); if (!r.ok) throw new Error(j.detail || 'Erro'); return j; };
    function desenha() {
      $('ptTabs').innerHTML = M.P.secoes.filter(k => VIEWS[k]).map(k => `<button type="button" data-aba="${k}"${k === S.aba ? ' aria-current="page"' : ''}>${NOMES[k]}</button>`).join('');
      const faixa = S.cc ? `<div class="pt-filtro"><b>Centro de custo: ${esc(S.ccNome)}</b> Receitas e custos lançados neste centro (Razão por centro de custo). Caixa e posição patrimonial são da empresa toda. <button type="button" class="pt-chip" data-semcc>Ver empresa toda</button></div>` : '';
      $('ptMain').innerHTML = faixa + (S.aba ? VIEWS[S.aba](M, S) : '<p class="pt-vazio">Use o botão Book de Resultados para ver a apresentação do mês.</p>'); liga();
      $('ptBook').hidden = !(window.CTBook && M.P.secoes.includes('book'));
    }
    function ligaGrafico() {
      const graf = $('ptMain').querySelector('.pt-grafico');
      if (!graf) return;
      const area = graf.querySelector('.pt-chart-scroll');
      const balao = graf.querySelector('.pt-balao');
      const colunas = [...graf.querySelectorAll('[data-mes]')];
      const selecionada = colunas.find(el => el.classList.contains('on'));
      let ativa;

      function esconder() {
        ativa?.classList.remove('pt-inspecionado');
        ativa = null;
        balao.hidden = true;
      }
      function revelar(coluna) {
        ativa?.classList.remove('pt-inspecionado');
        ativa = coluna;
        coluna.classList.add('pt-inspecionado');
        const conteudo = graf.querySelector(`[data-resumo-mes="${coluna.dataset.mes}"]`);
        balao.replaceChildren(conteudo.content.cloneNode(true));
        balao.hidden = false;
        const quadro = graf.getBoundingClientRect();
        const faixa = coluna.querySelector('.pt-alvo-grafico').getBoundingClientRect();
        const centro = faixa.left + faixa.width / 2 - quadro.left;
        const largura = balao.offsetWidth, limite = graf.clientWidth - largura - 4;
        const perto = centro + 16 <= limite ? centro + 16 : centro - largura - 16;
        balao.style.left = Math.max(4, Math.min(limite, perto)) + 'px';
      }
      function centralizar(coluna) {
        const faixa = coluna.querySelector('.pt-alvo-grafico').getBoundingClientRect();
        const janela = area.getBoundingClientRect();
        if (faixa.left < janela.left || faixa.right > janela.right) {
          area.scrollLeft += faixa.left + faixa.width / 2 - janela.left - janela.width / 2;
        }
      }
      function escolher(coluna) {
        const mes = coluna.dataset.mes;
        const scroll = area.scrollLeft;
        const modo = graf.dataset.modoGrafico;
        S.mes = mes;
        $('ptMes').value = mes;
        if (modo === 'painel') S.fimPainel = colunas.at(-1).dataset.mes;
        if (modo === 'evolucao') S.fimEvolucao = colunas.at(-1).dataset.mes;
        const detalhes = $('ptMain').querySelector('.pt-dados-grafico')?.open;
        desenha();
        const nova = $('ptMain').querySelector('.pt-chart-scroll');
        if (nova) {
          nova.scrollLeft = scroll;
          nova.querySelector(`[data-mes="${mes}"]`)?.focus({ preventScroll: true });
        }
        const tabela = $('ptMain').querySelector('.pt-dados-grafico');
        if (detalhes && tabela) tabela.open = true;
      }
      area.addEventListener('scroll', () => {
        if (ativa && ativa === document.activeElement) {
          const faixa = ativa.querySelector('.pt-alvo-grafico').getBoundingClientRect();
          const janela = area.getBoundingClientRect();
          if (faixa.right > janela.left && faixa.left < janela.right) {
            revelar(ativa);
            return;
          }
        }
        esconder();
      }, { passive: true });
      graf.addEventListener('pointerleave', esconder);
      graf.addEventListener('ocultar-balao', esconder);
      graf.addEventListener('focusout', e => { if (!graf.contains(e.relatedTarget)) esconder(); });
      colunas.forEach((coluna, i) => {
        coluna.addEventListener('pointerenter', e => { if (e.pointerType !== 'touch') revelar(coluna); });
        coluna.addEventListener('focus', () => {
          graf.querySelector('[data-mes][tabindex="0"]')?.setAttribute('tabindex', '-1');
          coluna.setAttribute('tabindex', '0');
          revelar(coluna);
        });
        coluna.addEventListener('click', () => escolher(coluna));
        coluna.addEventListener('keydown', e => {
          if (!['Enter', ' ', 'ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(e.key)) return;
          e.preventDefault();
          if (e.key === 'Enter' || e.key === ' ') { escolher(coluna); return; }
          const destino = e.key === 'Home' ? 0 : e.key === 'End' ? colunas.length - 1 : i + (e.key === 'ArrowLeft' ? -1 : 1);
          const seguinte = colunas[destino];
          if (seguinte) {
            centralizar(seguinte);
            seguinte.focus({ preventScroll: true });
          }
        });
      });
      if (selecionada) centralizar(selecionada);
    }

    function liga() {
      const q = (s, f) => document.querySelectorAll(s).forEach(f);
      q('[data-aba]', b => b.onclick = () => { S.aba = b.dataset.aba; desenha(); });
      ligaGrafico();
      q('[data-det]', b => b.onclick = () => abreComposicao(b.dataset.det, b.dataset.periodo, b.dataset.acum === '1', b.dataset.centroDet));
      for (const [campo, atributo] of [['painelMeses', 'data-painel-meses'], ['evolucaoMeses', 'data-evolucao-meses']]) {
        q(`[${atributo}]`, b => b.onclick = () => {
          S[campo] = Number(b.getAttribute(atributo));
          desenha();
          document.querySelector(`[${atributo}="${S[campo]}"]`)?.focus({ preventScroll: true });
        });
      }
      for (const [id, campo] of [['ptResultadoDe', 'resultadoDe'], ['ptResultadoAte', 'resultadoAte']]) {
        const seletor = $(id);
        if (seletor) seletor.onchange = () => {
          S[campo] = seletor.value;
          desenha();
          $(id).focus({ preventScroll: true });
        };
      }
      q('[data-rperiodo]', b => b.onclick = () => {
        S.resultadoDe = S.resultadoAte = '';
        desenha();
        document.querySelector('[data-rperiodo]')?.focus({ preventScroll: true });
      });
      q('[data-rniveis]', b => b.onclick = () => {
        const modo = b.dataset.rniveis;
        const abertos = new Set();
        const abrir = p => {
          const filhos = M.filhosDe(p);
          if (!filhos.length) return;
          abertos.add(p);
          filhos.forEach(abrir);
        };
        if (modo === 'analiticas') ['3', '4'].filter(p => M.agg[p]).forEach(abrir);
        S.aberto = abertos;
        desenha();
        document.querySelector(`[data-rniveis="${modo}"]`)?.focus({ preventScroll: true });
      });
      q('[data-no]', b => b.onclick = () => {
        const p = b.dataset.no;
        S.aberto.has(p) ? S.aberto.delete(p) : S.aberto.add(p);
        const scroll = $('ptResultadoScroll');
        const { scrollTop, scrollLeft } = scroll;
        desenha();
        const atual = $('ptResultadoScroll');
        atual.scrollTop = scrollTop;
        atual.scrollLeft = scrollLeft;
        document.querySelector(`[data-no="${CSS.escape(p)}"]`)?.focus({ preventScroll: true });
      });
      q('[data-ev]', b => b.onclick = () => { S.ev = b.dataset.ev; if (M.P.secoes.includes('evolucao')) { S.aba = 'evolucao'; desenha(); } });
      q('[data-ccmodo]', b => b.onclick = () => { S.ccModo = b.dataset.ccmodo; desenha(); });
      const ev = $('ptEv'); if (ev) ev.onchange = () => { S.ev = ev.value; desenha(); $('ptEv').focus({ preventScroll: true }); };
      q('tr[data-pp]', tr => tr.onclick = e => { if (e.target.closest('button')) return; const p = tr.dataset.pp; S.abertoP.has(p) ? S.abertoP.delete(p) : S.abertoP.add(p); desenha(); });
      q('[data-ptudo]', b => b.onclick = () => { S.abertoP = new Set(b.dataset.ptudo === '1' ? Object.keys(arvoreSaldos(M).ag) : ['1', '2']); desenha(); });
      const zp = $('ptZerP'); if (zp) zp.onchange = () => { S.zerP = zp.checked; desenha(); };
      q('[data-semcc]', b => b.onclick = () => troca(''));
      q('[data-lc]', b => b.onclick = e => { e.stopPropagation(); abreLanc(b.dataset.lc, b.dataset.lcac === '1', b.dataset.lcac === '1' ? '' : S.cc); });
    }
    function troca(k) { S.cc = k; S.ccNome = k ? ((P0.cc.nomes || {})[k] || k) : ''; M = modelo(filtrado(P0, k)); if ($('ptCC')) $('ptCC').value = k; desenha(); }
    let dlg = null, ultLc = null, volta = null, pedido = 0;
    function janela(html) {
      if (!dlg) {
        dlg = document.createElement('dialog');
        dlg.className = 'pt-dlg';
        dlg.setAttribute('aria-labelledby', 'ptDlgTitulo');
        document.body.appendChild(dlg);
        dlg.addEventListener('close', () => { pedido++; volta = null; });
        dlg.addEventListener('click', e => {
          if (e.target === dlg || e.target.closest('[data-fecha]')) dlg.close();
          const nota = e.target.closest('[data-nota]');
          if (nota) abreNota(nota);
          const b = e.target.closest('[data-lcm]');
          if (b) abreLanc(ultLc.conta, b.dataset.lcm === '1', ultLc.cc, ultLc.mes, ultLc.ano);
          const conta = e.target.closest('[data-dlg-lc]')?.dataset.dlgLc;
          if (conta && S.lanc && volta) abreLanc(conta, volta.acum || volta.patr, volta.cc, volta.mes, !volta.patr);
          if (e.target.closest('[data-voltar]') && volta) abreComposicao(volta.grupo, volta.mes, volta.acum, volta.cc);
        });
      }
      dlg.innerHTML = html;
      if (!dlg.open) dlg.showModal();
      else dlg.querySelector('[data-fecha]')?.focus();
    }
    function abreComposicao(grupo, mes, acum, centro) {
      pedido++;
      const patr = /^[12]/.test(grupo), cc = patr ? '' : centro || S.cc;
      volta = { grupo, mes, acum, cc, patr };
      janela(composicao(M, S, grupo, mes, acum, cc));
      const busca = dlg.querySelector('#ptCompQ');
      if (busca) busca.oninput = () => {
        const q = busca.value.trim().toLocaleLowerCase('pt-BR');
        const rows = [...dlg.querySelectorAll('tbody tr')];
        for (const tr of rows) tr.hidden = !tr.querySelector('th').textContent.toLocaleLowerCase('pt-BR').includes(q);
        dlg.querySelector('#ptCompEmpty').hidden = rows.some(tr => !tr.hidden);
      };
    }
    async function abreNota(botao) {
      const linha = botao.closest('tr'), aberta = linha.nextElementSibling;
      if (aberta?.classList.contains('pt-nota')) {
        aberta.remove();
        botao.setAttribute('aria-expanded', 'false');
        return;
      }
      const detalhe = linha.parentElement.insertRow(linha.sectionRowIndex + 1);
      detalhe.className = 'pt-nota';
      const cel = detalhe.insertCell();
      cel.colSpan = linha.cells.length;
      cel.setAttribute('aria-live', 'polite');
      cel.textContent = 'Buscando documento fiscal…';
      botao.setAttribute('aria-expanded', 'true');
      const { conta, cc } = ultLc;
      const params = new URLSearchParams({ c: cid, conta, mes: botao.dataset.notaMes, ref: botao.dataset.nota });
      if (cc) params.set('cc', cc);
      try {
        const nota = await get('/api/portal/nota-do-lancamento?' + params);
        cel.innerHTML = detalhesDaNota(nota);
      } catch (e) {
        if (e.message !== 'login') cel.textContent = e.message;
      }
    }
    async function abreLanc(conta, acum, cc, mes = S.mes, ano = false) {
      if (!S.lanc) return;
      const id = ++pedido;
      ultLc = { conta, cc, mes, ano };
      janela('<header class="pt-dh"><h3 id="ptDlgTitulo">Lançamentos</h3><button type="button" class="pt-x" data-fecha aria-label="Fechar">×</button></header><p class="pt-load" role="status">Carregando lançamentos…</p>');
      const params = new URLSearchParams({ c: cid, conta, mes });
      if (acum) params.set('acumulado', '1');
      if (cc) params.set('cc', cc);
      if (acum && ano) params.set('de', mes.slice(0, 4) + '-01');
      try {
        const r = await get('/api/portal/lancamentos?' + params);
        if (id !== pedido || !dlg.open) return;
        const S2 = { mes, cc, voltar: !!volta, ccNome: cc ? (M.cc.nomes[cc] || cc) : '' };
        janela(dialogoLanc(r, S2, acum));
        const input = dlg.querySelector('#ptLcQ');
        const normaliza = txt => txt.toLocaleLowerCase('pt-BR');
        input.oninput = () => {
          const q = normaliza(input.value.trim());
          const rows = [...dlg.querySelectorAll('.pt-lc > table > tbody > tr:not(.pt-nota)')];
          if (!r.lanc.length) return;
          for (const [i, tr] of rows.entries()) {
            const l = r.lanc[i];
            tr.hidden = !normaliza(l[3] + ' ' + l[4] + ' ' + l[0]).includes(q);
            if (tr.nextElementSibling?.classList.contains('pt-nota')) tr.nextElementSibling.hidden = tr.hidden;
          }
          dlg.querySelector('#ptLancEmpty').hidden = rows.some(tr => !tr.hidden);
        };
      } catch (e) {
        if (id === pedido && dlg.open && e.message !== 'login') janela(`<header class="pt-dh"><h3 id="ptDlgTitulo">Lançamentos</h3><button type="button" class="pt-x" data-fecha aria-label="Fechar">×</button></header>${volta ? '<button type="button" class="pt-chip" data-voltar>← Composição</button>' : ''}<p class="pt-vazio">${esc(e.message)}</p>`);
      }
    }
    document.addEventListener('keydown', e => {
      if (e.key === 'Escape') $('ptMain').querySelector('.pt-grafico')?.dispatchEvent(new Event('ocultar-balao'));
    });
    let carregamento = 0;
    function mostraLogo(logo) {
      const imagem = $('ptLogo'), marca = $('ptMarca');
      imagem.hidden = !logo;
      marca.hidden = !!logo;
      if (!logo) {
        imagem.removeAttribute('src');
        return;
      }
      imagem.onerror = () => { imagem.hidden = true; marca.hidden = false; };
      imagem.src = logo;
    }
    async function carregar(c) {
      const atual = ++carregamento;
      $('ptBook').hidden = true;
      $('ptTabs').innerHTML = '';
      $('ptMes').innerHTML = '';
      $('ptMes').disabled = true;
      $('ptCC').closest('label').hidden = true;
      if (dlg?.open) dlg.close();
      M = P0 = null;
      mostraLogo('');
      if (window.SVEstado) window.SVEstado($('ptMain'), 'carregando', { texto: 'Carregando…' });
      else $('ptMain').innerHTML = '<div class="sv-esqueleto" role="status">Carregando…</div><p class="pt-load">Carregando…</p>';
      let P;
      try {
        P = await get('/api/portal/dados?c=' + encodeURIComponent(c));
      } catch (e) {
        if (atual === carregamento && e.message !== 'login') { if (window.SVEstado) window.SVEstado($('ptMain'), 'erro', { titulo: 'Não foi possível carregar o Portal', texto: e.message, tentar: () => carregar(c) }); else $('ptMain').innerHTML = '<p class="pt-vazio">' + esc(e.message) + '</p>'; }
        return;
      }
      if (atual !== carregamento) return;
      P.logo = /^data:image\/(png|jpeg);base64,[A-Za-z0-9+/=]+$/.test(P.logo || '') ? P.logo : '';
      $('ptEmp').textContent = P.empresa || 'Portal do gestor';
      mostraLogo(P.logo);
      if (P.vazio) { $('ptMain').innerHTML = '<p class="pt-vazio">Seu escritório ainda não publicou os resultados desta empresa. Assim que publicar, eles aparecem aqui.</p>'; return; }
      S.resultadoDe = S.resultadoAte = '';
      S.fimPainel = S.fimEvolucao = '';
      P0 = P; cid = c; S.lanc = (P.secoes || []).includes('lancamentos');
      const ccs = P.cc && P.cc.meses && P.cc.meses.length ? Object.entries(P.cc.nomes || {}).sort((a, b) => (a[0] === 'sem') - (b[0] === 'sem') || a[1].localeCompare(b[1], 'pt-BR')) : [], sc = $('ptCC');
      if (sc) { sc.closest('label').hidden = !ccs.length; sc.innerHTML = '<option value="">Empresa toda</option>' + ccs.map(([k, n]) => `<option value="${esc(k)}">${esc(n)}</option>`).join(''); sc.value = ''; sc.onchange = () => troca(sc.value); }
      S.cc = ''; S.ccNome = ''; M = modelo(P); S.mes = P.meses[P.meses.length - 1]; const vis = P.secoes.filter(k => VIEWS[k]); S.aba = vis.includes(S.aba) ? S.aba : (vis[0] || ''); S.ev = 'RES';
      $('ptMes').innerHTML = P.meses.slice().reverse().map(m => `<option value="${m}">${nomeMes(m)}</option>`).join(''); $('ptMes').value = S.mes; $('ptMes').disabled = false; desenha();
    }
    (async () => {
      try {
        const s = await get('/api/portal/sessao');
        csrf = s.csrf;
        $('ptSair').onclick = async () => { try { await fetch('/api/auth/sair', { method: 'POST', credentials: 'same-origin', headers: { 'x-dmf-csrf': csrf } }); } catch (_) {} location.replace('/entrar'); };
        const empresa = new URLSearchParams(location.search).get('c');
        const consulta = empresa ? '?' + new URLSearchParams({ c: empresa }) : '';
        const e = await get('/api/portal/empresas' + consulta);
        if (s.papel === 'admin') $('ptSub').textContent = 'Prévia do Portal do Gestor';
        if (!e.empresas.length) {
          $('ptMain').textContent = s.papel === 'admin'
            ? 'Abra a empresa na Controladoria e use “Ver como o cliente vê”.'
            : 'Nenhuma empresa liberada para o seu acesso. Fale com o seu escritório.';
          return;
        }
        const c = e.empresas.some(x => x.id === empresa) ? empresa : e.empresas[0].id, sel = $('ptEmpSel');
        if (e.empresas.length > 1) { sel.hidden = false; sel.innerHTML = e.empresas.map(x => `<option value="${esc(x.id)}">${esc(x.nome)}</option>`).join(''); sel.value = c; sel.onchange = () => carregar(sel.value); }
        $('ptMes').onchange = () => { S.mes = $('ptMes').value; S.fimPainel = S.fimEvolucao = ''; desenha(); }; $('ptPrint').onclick = () => print();
        $('ptBook').onclick = () => { try { const D = dadosBook(M.P, S.mes); D.ccRot = S.cc ? S.ccNome : ''; window.CTBook.abrir({ D, esc, nomeMes, empresa: M.P.empresa, cnpj: M.P.cnpj || '', logo: M.P.logo || '',
          money: c => (c / 100).toLocaleString('pt-BR', { minimumFractionDigits: 2, maximumFractionDigits: 2 }) }); } catch (err) { if (window.SVToast) window.SVToast(err.message, 'erro'); else $('ptMain').innerHTML = '<p class="pt-vazio">' + esc(err.message) + '</p>'; } };
        await carregar(c);
      } catch (e) { if (e.message !== 'login') { if (window.SVEstado) window.SVEstado($('ptMain'), 'erro', { titulo: 'Não foi possível abrir o Portal', texto: e.message, tentar: () => location.reload() }); else $('ptMain').innerHTML = '<p class="pt-vazio">' + esc(e.message) + '</p>'; } }
    })();
  }
  if (typeof document !== 'undefined' && document.getElementById('ptMain')) iniciar();
  return { modelo, filtrado, nomeMes, brl, curto, VIEWS, composicao, dialogoLanc, detalhesDaNota };
});
