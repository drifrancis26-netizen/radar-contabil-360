/* Saldovera v3.0.149 — Book de Resultados: apresentação gerencial em PDF (16:9) com os números já carregados na
   Controladoria (Balancete = saldo; Balancete/Razão = movimento; Razão por centro de custo = gastos por centro).
   Nada é estimado: sem fonte aparece "—". Os comentários são escritos na prévia e saem no PDF (não ficam salvos).
   v3.0.149: direção de arte editorial (capa, trilho de seção, tipografia da marca, ponte do resultado, minigráficos). */
(function () {
  'use strict';
  const integer = Number.isSafeInteger;
  let ult = null;
  function refazer(w, mes, comparar) { if (!ult) throw new Error('Abra o Book de novo pela Controladoria.'); return abrir(Object.assign({}, ult, { mes, comparar, janela: w })); }
  function abrir(o) {
    const { D, esc, money, nomeMes, empresa, cnpj } = o;
    // v3.0.203: logo da empresa (data URL de PNG ou JPEG); sem ele o Book sai como sempre
    const logo = /^data:image\/(png|jpeg);base64,[A-Za-z0-9+/=]+$/.test(o.logo || '') ? o.logo : '';
    const LG = logo ? `<img class="lg" src="${logo}" alt="">` : '';
    const contas = D.base.contas, C = c => contas[c] || { c: '', n: '', a: 1 };
    const msTodos = D.base.meses.filter(m => m >= D.de && m <= D.ate);
    if (!msTodos.length) throw new Error('Selecione um período com dados.');
    // v3.0.160: o usuário escolhe o mês analisado e o mês de comparação (padrão: último mês do período e o anterior a ele)
    const M = msTodos.includes(o.mes) ? o.mes : msTodos[msTodos.length - 1];
    const ms = msTodos.filter(m => m <= M), antes = ms.slice(0, -1);
    const P = o.comparar === '' ? '' : antes.includes(o.comparar) ? o.comparar : (antes[antes.length - 1] || '');
    const R = v => integer(v) ? money(v) : '—';
    const fmtCnpj = c => { const d = String(c || '').replace(/\D/g, ''); return d.length === 14 ? d.replace(/(\d{2})(\d{3})(\d{3})(\d{4})(\d{2})/, '$1.$2.$3/$4-$5') : c; };
    const Rs = v => integer(v) ? (v < 0 ? '(' + money(-v) + ')' : money(v)) : '—';
    const pcn = (a, b) => integer(a) && integer(b) && b ? (a - b) / Math.abs(b) * 100 : null;
    const pc = (a, b) => { const p = pcn(a, b); return p === null ? '—' : (p > 0 ? '+' : '') + p.toLocaleString('pt-BR', { maximumFractionDigits: 1 }) + '%'; };
    const dl = (a, b) => integer(a) && integer(b) ? a - b : null;
    function curto(v) { if (!integer(v)) return '—'; const a = Math.abs(v) / 100, s = v < 0 ? '−' : '';
      return s + (a >= 1e6 ? (a / 1e6).toLocaleString('pt-BR', { minimumFractionDigits: 2, maximumFractionDigits: 2 }) + ' mi' : a >= 1e3 ? (a / 1e3).toLocaleString('pt-BR', { maximumFractionDigits: a < 1e5 ? 1 : 0 }) + ' mil' : a.toLocaleString('pt-BR', { minimumFractionDigits: a % 1 ? 2 : 0, maximumFractionDigits: 2 })); }
    // movimento do mês por conta analítica: receitas C−D (positivo), custos/despesas D−C (positivo)
    function mov(m, c) {
      const r = (D.mov[m] || {})[c]; if (!r || !integer(r[1]) || !integer(r[2])) return null;
      return C(c).c[0] === '3' ? r[2] - r[1] : r[1] - r[2];
    }
    const an = Object.keys(contas).filter(c => contas[c].a && /^[34]/.test(contas[c].c || ''));
    const soma = (m, f) => { let t = 0, ok = false; for (const c of an) if (f(C(c).c)) { const v = mov(m, c); if (v !== null) { t += v; ok = true; } } return ok ? t : null; };
    const nomeGrupo = cl => { const k = Object.keys(contas).find(c => contas[c].c === cl); return k ? contas[k].n : cl; };
    const rec = m => soma(m, c => c[0] === '3'), cus = m => soma(m, c => c.startsWith('4.1')), des = m => soma(m, c => c[0] === '4' && !c.startsWith('4.1'));
    const res = m => { const a = rec(m), b = cus(m), d = des(m); return a === null && b === null && d === null ? null : (a || 0) - (b || 0) - (d || 0); };
    const acc = f => ms.reduce((t, m) => { const v = f(m); return v === null ? t : (t || 0) + v; }, null);
    const caixa = m => { const b = D.base.balancetes[m]; if (!b) return null; let t = 0; for (const l of b.linhas) if (contas[l[0]] && contas[l[0]].a && (C(l[0]).c || '').startsWith('1.1.1')) t += l[4]; return t; };
    const margemN = m => { const a = rec(m), r = res(m); return a && r !== null ? r / a * 100 : null; };
    const pp = v => v === null ? '—' : v.toLocaleString('pt-BR', { minimumFractionDigits: 1, maximumFractionDigits: 1 }) + '%';

    // v3.0.151: dados que viajam para a prévia — valor por conta e mês (para a DRE configurável e a composição ao clicar)
    const CT = {}, NM = {}, X = {};
    for (const c of an) { const vs = ms.map(m => mov(m, c)); if (vs.every(v => v === null || v === 0)) continue; CT[c] = [C(c).c, C(c).n, vs]; }
    for (const k in contas) if (!contas[k].a) NM[contas[k].c] = contas[k].n;
    const bm = D.base.balancetes[M];
    if (bm) X.caixa = { t: 'Caixa e equivalentes · saldo em ' + nomeMes(M), l: bm.linhas.filter(l => contas[l[0]] && contas[l[0]].a && (C(l[0]).c || '').startsWith('1.1.1') && l[4]).map(l => [C(l[0]).c, C(l[0]).n, l[4]]) };

    // minigráfico de tendência (últimos meses do período)
    const spark = (f, cor) => { const vs = ms.slice(-12).map(f).filter(v => v !== null); if (vs.length < 2) return '';
      const mn = Math.min(...vs), mx = Math.max(...vs), sp = mx - mn || 1, W = 120, H = 30, x = i => 2 + i * (W - 4) / (vs.length - 1), y = v => 3 + (mx - v) / sp * (H - 6);
      return `<svg class="spk" viewBox="0 0 ${W} ${H}" aria-hidden="true"><polyline fill="none" stroke="${cor}" stroke-width="1.6" stroke-linejoin="round" stroke-linecap="round" points="${vs.map((v, i) => x(i).toFixed(1) + ',' + y(v).toFixed(1)).join(' ')}"/><circle cx="${x(vs.length - 1).toFixed(1)}" cy="${y(vs[vs.length - 1]).toFixed(1)}" r="2.6" fill="${cor}"/></svg>`; };

    // evolução mensal: barras de receita × custos e despesas, linha do resultado
    const serie = ms.slice(-12).map(m => ({ m, r: rec(m), g: (cus(m) || 0) + (des(m) || 0), s: res(m) }));
    const evo = (() => { const W = 1120, H = 330, L = 70, B = 30, T = 22, y0 = H - B, alt = y0 - T;
      // v3.0.160: eixo com zero real — o resultado negativo fica abaixo da linha zero, sem achatar nem cruzar os meses
      const vals = serie.flatMap(x => [x.r || 0, x.g || 0, x.s || 0]);
      let lo = Math.min(0, ...vals), hi = Math.max(1, ...vals);
      const bruto = (hi - lo) / 4, mag = Math.pow(10, Math.floor(Math.log10(bruto || 1))), passoY = [1, 2, 2.5, 5, 10].map(k => k * mag).find(k => k >= bruto) || bruto;
      lo = Math.floor(lo / passoY) * passoY; hi = Math.ceil(hi / passoY) * passoY;
      const y = v => T + (hi - v) / (hi - lo || 1) * alt, z = y(0), passo = (W - L - 10) / serie.length, bw = Math.min(30, passo / 2.8);
      const cx = i => L + (i + .5) * passo, tk = []; for (let v = lo; v <= hi + passoY / 2; v += passoY) tk.push(Math.round(v));
      const grade = tk.map(v => `<line class="${v === 0 ? 'base' : 'gr'}" x1="${L}" x2="${W - 10}" y1="${y(v).toFixed(1)}" y2="${y(v).toFixed(1)}"/><text class="ey" x="${L - 8}" y="${(y(v) + 4).toFixed(1)}">${v ? esc(curto(v)) : '0'}</text>`).join('');
      const barra = (v, x, cls, dc, t) => { const h = Math.abs(y(v || 0) - z); return `<rect x="${x.toFixed(1)}" y="${((v || 0) >= 0 ? z - h : z).toFixed(1)}" width="${bw}" height="${h.toFixed(1)}" rx="2.5" class="${cls}" data-c="${dc}" data-t="${t}"/>`; };
      const pts = serie.map((x, i) => x.s === null ? null : [cx(i), y(x.s), x.s]).filter(Boolean);
      return `<svg viewBox="0 0 ${W} ${H}" class="ch">${grade}${serie.map((x, i) => barra(x.r, cx(i) - bw - 2, 'b1' + (x.m === M ? ' on' : ''), 'g:3:' + x.m, 'Receitas · ' + esc(nomeMes(x.m))) + barra(x.g, cx(i) + 2, 'b2' + (x.m === M ? ' on' : ''), 'g:4:' + x.m, 'Custos e despesas · ' + esc(nomeMes(x.m))) +
        `<text x="${cx(i)}" y="${H - 8}" class="ax${x.m === M ? ' on' : ''}">${esc(nomeMes(x.m))}</text>`).join('')}
        <polyline class="ln" points="${pts.map(p => p[0].toFixed(1) + ',' + p[1].toFixed(1)).join(' ')}"/>${pts.map(p => `<circle class="pt" cx="${p[0].toFixed(1)}" cy="${p[1].toFixed(1)}" r="3.4"/><text class="vl${p[2] < 0 ? ' neg' : ''}" x="${p[0].toFixed(1)}" y="${(p[2] < 0 ? Math.min(p[1] + 17, y0 - 4) : p[1] - 9).toFixed(1)}">${esc(curto(p[2]))}</text>`).join('')}</svg>`; })();

    // ponte do resultado: mês de comparação → efeito de receita, custos e despesas → mês atual
    const rM = res(M), rP = P ? res(P) : null;
    const ponte = (() => { if (!P || rM === null || rP === null) return '';
      const et = [['Resultado ' + nomeMes(P), rP, 't', 'g:*:' + P], ['Receita', dl(rec(M) || 0, rec(P) || 0), 'd', 'g:3:D'], ['Custos', -dl(cus(M) || 0, cus(P) || 0), 'd', 'g:4.1:D'], ['Despesas', -dl(des(M) || 0, des(P) || 0), 'd', 'g:4,!4.1:D'], ['Resultado ' + nomeMes(M), rM, 't', 'g:*:' + M]];
      let ac = 0; const bs = et.map(([n, v, t, dc]) => { const de = t === 't' ? 0 : ac, ate = t === 't' ? v : ac + v; ac = ate; return { n, v, t, de, ate, dc }; });
      const lo = Math.min(0, ...bs.flatMap(b => [b.de, b.ate])), hi = Math.max(0, ...bs.flatMap(b => [b.de, b.ate])), sp = hi - lo || 1, W = 1120, H = 300, T = 34, B = 46, y = v => T + (hi - v) / sp * (H - T - B), passo = W / bs.length, bw = Math.min(120, passo * .56);
      return `<svg viewBox="0 0 ${W} ${H}" class="ch wf"><line class="base" x1="0" x2="${W}" y1="${y(0)}" y2="${y(0)}"/>${bs.map((b, i) => { const x = i * passo + (passo - bw) / 2, a = y(Math.max(b.de, b.ate)), h = Math.max(2, Math.abs(y(b.de) - y(b.ate)));
        return `${i < bs.length - 1 ? `<line class="lig" x1="${x + bw}" x2="${(i + 1) * passo + (passo - bw) / 2}" y1="${y(b.ate)}" y2="${y(b.ate)}"/>` : ''}<rect x="${x}" y="${a}" width="${bw}" height="${h}" rx="3" class="${b.t === 't' ? 'tt' : b.v >= 0 ? 'up' : 'dn'}" data-c="${b.dc}" data-t="${esc(b.n + (b.t === 'd' ? ' · variação ' + nomeMes(P) + ' → ' + nomeMes(M) : ''))}"/>
          <text class="wv${b.v < 0 ? ' neg' : ''}" x="${x + bw / 2}" y="${a - 8}">${b.t === 'd' && b.v > 0 ? '+' : ''}${esc(curto(b.v))}</text><text class="ax" x="${x + bw / 2}" y="${H - 14}">${esc(b.n)}</text>`; }).join('')}</svg>`; })();

    // centros de custo: gastos (grupo 4, D−C) por centro no mês, mês anterior e período
    const cc = D.base.cc, nomesCC = Object.fromEntries(((cc && cc.centros) || []).map(x => [x.cc, x.nome]));
    let ccHtml = '<p class="vazio">Sem Razão por centro de custo importado para o período.<br>Importe o Razão do sistema contábil emitido com quebra por centro de custo.</p>', maiorCC = '';
    if (cc && cc.lanc && cc.lanc.length) {
      const t = {};
      for (const l of cc.lanc) { const m = l[0].slice(0, 7); if (m < ms[0] || m > M || (C(l[1]).c || '')[0] !== '4') continue;
        const x = t[l[5]] = t[l[5]] || { m: 0, p: 0, a: 0, c: {}, cp: {}, ca: {} }, v = l[2] === 0 ? l[3] : -l[3]; x.a += v; x.ca[l[1]] = (x.ca[l[1]] || 0) + v; if (m === M) { x.m += v; x.c[l[1]] = (x.c[l[1]] || 0) + v; } if (m === P) { x.p += v; x.cp[l[1]] = (x.cp[l[1]] || 0) + v; } }
      const sem = k => k === 'sem' || k === '';
      const ls = Object.entries(t).sort((a, b) => sem(a[0]) - sem(b[0]) || b[1].a - a[1].a), tot = ls.reduce((s, [, x]) => s + x.a, 0);
      const nm = k => k === 'demais' ? 'Demais centros' : sem(k) ? 'Sem centro de custo' : (nomesCC[k] ? nomesCC[k] : 'Centro ' + k);
      if (ls.length && !sem(ls[0][0])) maiorCC = nm(ls[0][0]);
      // v3.0.160: até 24 centros (a tabela continua na página seguinte); o restante soma numa linha, para o Total fechar
      const LIM = 24, lsQ = ls.length > LIM ? ls.slice(0, LIM - 1).concat([['demais', ls.slice(LIM - 1).reduce((s, [, x]) => { s.m += x.m; s.p += x.p; s.a += x.a; for (const q of ['c', 'cp', 'ca']) for (const c in x[q]) s[q][c] = (s[q][c] || 0) + x[q][c]; return s; }, { m: 0, p: 0, a: 0, c: {}, cp: {}, ca: {}, n: ls.length - LIM + 1 })]]) : ls;
      const mxc = Math.max(1, ...lsQ.map(([, x]) => Math.abs(x.a)));
      ccHtml = `<table class="t cc"><thead><tr><th>Centro de custo</th><th class="bar"></th><th>${esc(P ? nomeMes(P) : 'Anterior')}</th><th>${esc(nomeMes(M))}</th><th>Var.</th><th>Período</th><th>Part.</th></tr></thead><tbody>
        ${lsQ.map(([k, x], i) => { const cl = o => Object.entries(o).filter(e => e[1]).map(([c, v]) => [C(c).c, C(c).n, v]);
          // v3.0.175: cada coluna abre a composição do SEU mês (antes, qualquer clique abria o mês analisado)
          X['cc' + i] = { t: nm(k) + ' · ' + nomeMes(M), l: cl(x.c) }; if (P) X['cc' + i + 'p'] = { t: nm(k) + ' · ' + nomeMes(P), l: cl(x.cp) };
          X['cc' + i + 'a'] = { t: nm(k) + ' · ' + nomeMes(ms[0]) + ' a ' + nomeMes(M), l: cl(x.ca) }; return `<tr class="${sem(k) ? 'sem' : ''}" data-c="x:cc${i}" data-t="${esc(nm(k) + ' · ' + nomeMes(M))}"><th>${esc(nm(k))}${!sem(k) && nomesCC[k] ? `<small>${esc(k)}</small>` : ''}</th><td class="bar"><i style="width:${(Math.abs(x.a) / mxc * 100).toFixed(1)}%"></i></td><td${P ? ` data-c="x:cc${i}p"` : ''} class="${x.p ? '' : 'z'}">${R(x.p)}</td><td class="foco${x.m ? '' : ' z'}">${R(x.m)}</td><td class="${P && x.p && x.m !== x.p ? (x.m < x.p ? 'bom' : 'ruim') : ''}">${P ? (x.p && x.m !== x.p ? (x.m < x.p ? '▼ ' : '▲ ') : '') + pc(x.m, x.p) : '—'}</td><td data-c="x:cc${i}a">${R(x.a)}</td><td>${tot ? (x.a / tot * 100).toLocaleString('pt-BR', { maximumFractionDigits: 1 }) + '%' : '—'}</td></tr>`; }).join('')}
        <tr class="tot fim"><th>Total</th><td></td><td>${R(ls.reduce((s, [, x]) => s + x.p, 0))}</td><td class="foco">${R(ls.reduce((s, [, x]) => s + x.m, 0))}</td><td></td><td>${R(tot)}</td><td>100%</td></tr></tbody></table>`;
    }

    // variações significativas (mesma regra da aba Variações)
    let varRows = [], tops = [];
    if (window.CTEvolucao) {
      const md = window.CTEvolucao.model({ base: D.base, mov: D.mov, de: ms[0], ate: M, cc: D.cc, ccRot: D.ccRot }, { group: 'resultado', focus: M, compare: P });
      const sig = !P ? [] : md.rows.filter(r => r.change.delta !== null && Math.abs(r.change.delta) >= (o.mat || 1000000) && (r.change.state !== 'change' || Math.abs(r.change.pct) >= (o.pct || 10)));
      tops = sig.slice(0, 3); varRows = sig.slice(0, 9);
    }
    const varHtml = varRows.length ? `<table class="t var"><thead><tr><th>Conta</th><th>${esc(P ? nomeMes(P) : 'Anterior')}</th><th>${esc(nomeMes(M))}</th><th>Variação</th><th>%</th><th class="com">Comentário da controladoria</th></tr></thead><tbody>
      ${varRows.map(r => `<tr><th>${esc(r.name)}<small>${esc(r.code + ' · ' + r.classification)}</small></th><td>${R(r.previous)}</td><td class="foco">${R(r.current)}</td><td class="${r.change.delta < 0 ? 'neg' : ''}">${Rs(r.change.delta)}</td><td>${pc(r.current, r.previous)}</td><td class="com" contenteditable="true"></td></tr>`).join('')}</tbody></table>`
      : '<p class="vazio">Nenhuma conta de resultado acima da materialidade no mês.</p>';

    const chip = (a, b, bom) => { const p = pcn(a, b); if (p === null) return ''; const sobe = a >= b; return `<span class="chip ${sobe === bom ? 'ok' : 'at'}">${sobe ? '▲' : '▼'} ${pc(a, b)}</span>`; };
    const kp = (k, a, b, bom, f, cor, dc) => `<div class="kpi${integer(a) ? (a < 0 ? ' kn' : '') : ' vz'}"><small>${k}</small><b class="${integer(a) && a < 0 ? 'neg' : ''}"${dc && integer(a) ? ` data-c="${dc}" data-t="${esc(k + ' · ' + nomeMes(M))}"` : ''}>${integer(a) ? '<i>R$</i> ' + esc(curto(a)) : '—'}</b><div class="kl">${P ? chip(a, b, bom) : ''}<span>${integer(a) ? (P && integer(b) ? esc(nomeMes(P)) + ': ' + esc(curto(b)) : '') : 'Sem saldo no Balancete importado'}</span></div>${spark(f, cor)}</div>`;
    const mgM = margemN(M), mgP = P ? margemN(P) : null;
    const kpMargem = `<div class="kpi${mgM === null ? ' vz' : mgM < 0 ? ' kn' : ''}"><small>Margem</small><b class="${mgM !== null && mgM < 0 ? 'neg' : ''}">${pp(mgM)}</b><div class="kl">${mgM !== null && mgP !== null ? `<span class="chip ${mgM >= mgP ? 'ok' : 'at'}">${mgM >= mgP ? '▲' : '▼'} ${(mgM - mgP).toLocaleString('pt-BR', { maximumFractionDigits: 1 })} p.p.</span>` : ''}<span>${mgP !== null ? esc(nomeMes(P)) + ': ' + pp(mgP) : ''}</span></div>${spark(margemN, '#0F4C5C')}</div>`;
    const frases = tops.map((r, i) => `<li><span class="n">${i + 1}</span><div><b>${esc(r.name)}</b><p>${r.change.delta > 0 ? 'Aumento' : 'Redução'} de R$ ${R(Math.abs(r.change.delta))} contra ${esc(nomeMes(P))} (${pc(r.current, r.previous)}), de ${R(r.previous)} para ${R(r.current)}.</p></div></li>`).join('');
    const per = nomeMes(ms[0]) + (ms.length > 1 ? ' a ' + nomeMes(M) : ''), hoje = new Date().toLocaleDateString('pt-BR'), filtro = D.ccRot && D.ccRot !== 'Todos' ? D.ccRot : '';
    const base = location.origin, secs = [];
    const rod = n => `<footer><span><b>${esc(empresa)}</b> · Book de Resultados · ${esc(per)}${filtro ? ' · ' + esc(filtro) : ''}</span><span>Fonte: Balancete e Razão do sistema contábil · ${hoje}</span><span class="pg">${String(n).padStart(2, '0')}</span></footer>`;
    const slide = (rot, titulo, sub, corpo, coment) => { const n = secs.push(rot) + 1;
      return `<section class="s" data-k="${rot === 'Demonstração do resultado' ? 'dre' : 's' + n}"><aside><b>${String(n).padStart(2, '0')}</b><span>${esc(rot)}</span>${LG}</aside><div class="pg-c"><header><h2>${titulo}</h2>${sub ? `<p>${sub}</p>` : ''}</header><div class="c">${corpo}</div>${coment ? '<div class="obs" contenteditable="true" data-ph="Comentário da controladoria (opcional — clique para escrever)"></div>' : ''}</div>${rod(n)}</section>`; };
    const tituloSum = rM === null ? 'Resumo do mês' : `${rM < 0 ? 'Resultado negativo' : 'Resultado'} de R$ ${esc(curto(Math.abs(rM)))} em ${esc(nomeMes(M))}` + (rP !== null && rP !== 0 ? `, ${rM >= rP ? 'acima' : 'abaixo'} de ${esc(nomeMes(P))}` : '');
    const corpo = [
      slide('Sumário executivo', tituloSum, `Receita líquida, resultado, margem e caixa de ${esc(nomeMes(M))}${P ? ', comparados a ' + esc(nomeMes(P)) : ''}.`,
        `<div class="kpis">${kp('Receita líquida', rec(M), P ? rec(P) : null, true, rec, '#0F4C5C', 'g:3:' + M)}${kp('Resultado', rM, rP, true, res, '#0F4C5C', 'g:*:' + M)}${kpMargem}${kp('Caixa e equivalentes', caixa(M), P ? caixa(P) : null, true, caixa, '#0F4C5C', X.caixa ? 'x:caixa' : '')}</div>
         <div class="dest"><h3>O que mais mudou no resultado</h3>${frases ? `<ol>${frases}</ol>` : '<p class="vazio sm">Nenhuma variação acima da materialidade.</p>'}</div>`, true),
      ponte ? slide('Ponte do resultado', `De ${esc(nomeMes(P))} para ${esc(nomeMes(M))}: o que moveu o resultado`, 'Efeito da variação de receitas, custos e despesas sobre o resultado do mês de comparação.', ponte + '<p class="nota">Barras verdes aumentam o resultado; vermelhas reduzem. Custos = grupo 4.1; despesas = demais contas do grupo 4.</p>', true) : '',
      slide('Demonstração do resultado', 'DRE gerencial · ' + esc(nomeMes(M)), `${P ? 'Mês de comparação, mês analisado, variação e' : 'Mês analisado e'} acumulado de ${esc(nomeMes(ms[0]))} a ${esc(nomeMes(M))}. Clique num valor para ver as contas.`,
        `<div class="so-tela dre-ctl" id="dreCtl"></div><table class="t dre" id="dreT"><thead><tr><th>R$</th><th>${esc(P ? nomeMes(P) : '')}</th><th>${esc(nomeMes(M))}</th><th>Variação</th><th>%</th><th>Acumulado</th></tr></thead><tbody id="dreBody"></tbody></table><p class="nota">Valores entre parênteses são negativos. Custos = grupo 4.1; despesas = demais contas do grupo 4.</p>`, true),
      slide('Evolução mensal', 'Receitas, custos e despesas · ' + esc(per), 'A linha mostra o resultado de cada mês.', evo + '<div class="leg"><i class="q1"></i>Receita líquida<i class="q2"></i>Custos e despesas<i class="q3"></i>Resultado do mês (valor junto ao ponto)</div>', true),
      slide('Centros de custo', 'Custos e despesas por centro de custo' + (maiorCC ? ' — maior: ' + esc(maiorCC) : ''), 'Contas do grupo 4, pelo Razão por centro de custo, com os ajustes feitos na Controladoria.', ccHtml, false),
      slide('Variações significativas', 'O que explicar em ' + esc(nomeMes(M)), `Variação contra ${esc(P ? nomeMes(P) : 'o mês de comparação')} igual ou acima de R$ ${money(o.mat || 1000000)} e de ${o.pct || 10}%. A direção da variação não indica erro.`, varHtml, false)].join('');
    const F = n => `${base}/assets/fonts/${n}.woff`;
    const html = `<!doctype html><html lang="pt-BR"><head><meta charset="utf-8"><meta name="format-detection" content="telephone=no,date=no,address=no,email=no"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Book de Resultados · ${esc(empresa)} · ${esc(per)}</title><link rel="stylesheet" href="${base}/assets/dmf_ds.css"><style>
@font-face{font-family:"Inter";font-weight:400;src:url(${F('Inter-Regular')}) format("woff")}@font-face{font-family:"Inter";font-weight:600;src:url(${F('Inter-SemiBold')}) format("woff")}@font-face{font-family:"Inter";font-weight:700;src:url(${F('Inter-Bold')}) format("woff")}
@font-face{font-family:"BkD";font-weight:500;src:url(${F('SourceSerif4-Display-Medium')}) format("woff")}@font-face{font-family:"BkD";font-weight:600;src:url(${F('SourceSerif4-Display-SemiBold')}) format("woff")}
@page{size:338.67mm 190.5mm;margin:0}
:root{--ser:"BkD","Source Serif 4",Georgia,serif}
*{box-sizing:border-box}body{margin:0;background:#DEDAD2;font:12.5px/1.45 "Inter","Segoe UI",Arial,sans-serif;color:var(--ink);-webkit-print-color-adjust:exact;print-color-adjust:exact}
.bar-top{position:sticky;top:0;z-index:5;display:flex;gap:16px;align-items:center;justify-content:space-between;padding:10px 24px;background:var(--brand-hover);color:#fff}
.bar-top .esc{flex:none;display:flex;gap:14px;white-space:nowrap;font-size:12px;font-weight:600}.bar-top .esc label{display:inline-flex;gap:6px;align-items:center}.bar-top select{font:600 12.5px Inter,sans-serif;padding:6px 8px;border-radius:7px;border:0;background:#fff;color:var(--brand-hover)}
.bar-top button{flex:none;background:var(--accent);border:0;color:var(--brand-hover);font:700 13px Inter,sans-serif;padding:10px 18px;border-radius:8px;cursor:pointer}
.bar-top .zoom{display:flex;gap:6px;align-items:center}.bar-top .zoom button{padding:6px 12px}.bar-top .zoom span{min-width:44px;text-align:center;font-size:12px}.bar-top span{font-size:12px;opacity:.85}@media (max-width:760px){.bar-top span{display:none}.bar-top{justify-content:flex-end}}
.s{zoom:var(--z,1);position:relative;display:flex;width:338.67mm;height:190.5mm;margin:20px auto;background:#fff;overflow:hidden;page-break-after:always;break-after:page;box-shadow:0 10px 40px -12px rgba(10,52,64,.35)}
.s aside{flex:none;width:30mm;padding:13mm 0 0 9mm;background:var(--surface-2);border-right:1px solid var(--line)}
.s aside b{display:block;font:500 40px/1 var(--ser);color:var(--accent);letter-spacing:-.02em}
.s aside span{display:block;margin-top:10px;font-size:8.5px;font-weight:700;letter-spacing:.16em;text-transform:uppercase;color:var(--brand);line-height:1.5;max-width:17mm}
.pg-c{flex:1;min-width:0;display:flex;flex-direction:column;padding:12mm 16mm 17mm 12mm}
.pg-c header{flex:none;margin-bottom:8mm}.pg-c h2{font:500 28px/1.16 var(--ser);letter-spacing:-.012em;margin:0;color:var(--brand-hover);max-width:92%;text-wrap:balance}
.pg-c header p{margin:6px 0 0;color:var(--muted);font-size:12.5px;max-width:80%}
.c{flex:1;min-height:0}
footer{position:absolute;left:42mm;right:16mm;bottom:6.5mm;display:flex;gap:16px;justify-content:space-between;align-items:baseline;font-size:8.8px;color:var(--muted);border-top:1px solid var(--line);padding-top:5px}
footer b{color:var(--ink);font-weight:600}footer .pg{font:500 13px var(--ser);color:var(--brand-hover)}
.capa{background:var(--brand-hover);color:#fff;display:block;padding:0}
.capa .arte{position:absolute;inset:0;width:100%;height:100%}
.s aside .lg{position:absolute;left:6.5mm;bottom:7mm;width:17mm;height:17mm;border-radius:50%;object-fit:cover;background:#fff;border:1px solid var(--line)}
.capa .in{position:absolute;left:22mm;right:22mm;top:18mm;bottom:16mm;display:flex;flex-direction:column}
.capa .selo{display:flex;align-items:center;gap:10px;font-size:10px;font-weight:700;letter-spacing:.22em;text-transform:uppercase;color:var(--accent)}.capa .selo:before{content:"";width:34px;height:2px;background:var(--accent)}
.capa h1{font:500 58px/1.04 var(--ser);letter-spacing:-.02em;margin:auto 0 0;max-width:72%;text-wrap:balance}
.capa .mes{font:500 23px/1.2 var(--ser);color:var(--accent);margin:14px 0 0}
.capa dl{display:flex;gap:14mm;margin:13mm 0 0;padding-top:6mm;border-top:1px solid rgba(255,255,255,.18)}
.capa dt{font-size:8.5px;letter-spacing:.16em;text-transform:uppercase;color:rgba(255,255,255,.55);font-weight:600}.capa dd{margin:4px 0 0;font-size:13px;font-weight:600}
.kpis{display:grid;grid-template-columns:repeat(4,1fr);gap:0;border-top:2px solid var(--brand-hover);border-bottom:1px solid var(--line);margin-bottom:8mm}
.kpi{position:relative;padding:14px 16px 12px;border-left:1px solid var(--line)}.kpi:first-child{border-left:0;padding-left:0}
.kpi small{display:block;font-size:9px;font-weight:700;letter-spacing:.14em;text-transform:uppercase;color:var(--muted)}
.kpi b{display:block;font:500 33px/1.1 var(--ser);letter-spacing:-.015em;margin:9px 0 8px;font-variant-numeric:tabular-nums lining-nums;color:var(--brand-hover);white-space:nowrap}
.kpi b i{font:600 12px Inter,sans-serif;color:var(--muted);letter-spacing:0;vertical-align:9px}.kpi b.neg{color:var(--neg)}
.kpis{gap:10px;border:0}.kpi,.kpi:first-child{padding:13px 16px 11px;background:var(--surface-2);border:1px solid var(--line);border-top:3px solid var(--brand);border-radius:0}
.kpi.kn{border-top-color:var(--neg);background:#FDF8F6}.kpi.vz{border-top-color:#CFC8BA}.kpi.vz b{color:#B5BBBE}
.dest ol{gap:6mm}.dest li{padding:12px 14px;border:1px solid var(--line);border-radius:8px;background:#fff}
.t tbody tr:nth-child(even):not(.tot):not(.fim) th,.t tbody tr:nth-child(even):not(.tot):not(.fim) td:not(.foco):not(.com){background:#FCFBF8}
.t td.z{color:#B5BBBE;font-weight:400}.t td.bom{color:var(--pos);font-weight:600}.t td.ruim{color:var(--neg);font-weight:600}
.t td.bar{position:relative}.t td.bar:before{content:"";position:absolute;left:0;right:10px;top:50%;height:8px;margin-top:-4px;border-radius:99px;background:#F1EEE7}.t td.bar i{position:relative}
.kl{display:flex;gap:8px;align-items:center;min-height:20px;font-size:10.5px;color:var(--muted);white-space:nowrap}
.chip{display:inline-flex;gap:3px;padding:2px 8px;border-radius:99px;font-weight:700;font-size:10px}.chip.ok{background:#E3F2EA;color:var(--pos)}.chip.at{background:#F8E7E4;color:var(--neg)}
.spk{display:block;width:120px;height:30px;margin-top:8px;opacity:.9}
.dest h3{margin:0 0 10px;font-size:9px;font-weight:700;letter-spacing:.14em;text-transform:uppercase;color:var(--muted)}
.dest ol{list-style:none;margin:0;padding:0;display:grid;grid-template-columns:repeat(3,1fr);gap:10mm}
.dest li{display:flex;gap:12px}.dest .n{flex:none;font:500 26px/1 var(--ser);color:var(--accent)}.dest li b{font-size:13.5px;line-height:1.3;display:block}.dest li p{margin:4px 0 0;color:var(--muted);font-size:11.5px;line-height:1.5}
.t{width:100%;border-collapse:collapse;font-size:11.5px;font-variant-numeric:tabular-nums lining-nums}
.t th,.t td{padding:6.5px 10px;border-bottom:1px solid #EFEBE3;text-align:right;white-space:nowrap}
.t th:first-child{text-align:left;font-weight:400;white-space:normal;padding-left:0}
.t thead th{font-size:8.5px;letter-spacing:.14em;text-transform:uppercase;color:var(--muted);border-bottom:2px solid var(--brand-hover);font-weight:700;padding-bottom:8px}
.t td.foco{font-weight:600;color:var(--brand-hover);background:var(--surface-2)}
.t tr.tot th,.t tr.tot td{font-weight:700;border-top:1px solid var(--brand-hover);border-bottom:1px solid var(--brand-hover)}.t tr.tot td.foco{background:#F1EEE7}
.t tr.fim th,.t tr.fim td{background:var(--brand-hover);color:#fff;border-color:var(--brand-hover)}.t tr.fim td.foco{background:var(--brand);color:#fff}.t tr.fim .neg{color:#FFB4A8}.t tr.fim small{color:rgba(255,255,255,.7)}
.t tr.fim th{padding-left:10px}
.t small{display:block;color:#8C969B;font-size:9px;margin-top:1px}.t tr.sem th{color:#8A6D2B;font-style:italic}
.t.denso th,.t.denso td{padding:4px 10px;font-size:10.5px}
.neg{color:var(--neg)}
.t td.bar,.t th.bar{width:24%;padding-left:0}.t td.bar i{display:block;height:8px;background:linear-gradient(90deg,var(--brand),#2B7F92);border-radius:99px;min-width:2px}.t tr.sem td.bar i{background:#CFC8BA}
.t td.com,.t th.com{width:31%;text-align:left;white-space:normal}.t td.com{background:var(--surface-2);border-left:2px solid var(--accent);font-size:11px;line-height:1.4;min-height:26px}
.obs{flex:none;margin-top:5mm;min-height:24px;font-size:12px;line-height:1.5;border-left:3px solid var(--accent);padding:6px 12px;background:var(--surface-2);border-radius:0 6px 6px 0}
.obs:empty:before{content:attr(data-ph);color:#A9AFB2}
.ch{width:100%;height:auto;max-height:104mm;display:block}
.ch .b1{fill:#9DB8BF}.ch .b1.on{fill:var(--brand)}.ch .b2{fill:#E2DCD0}.ch .b2.on{fill:#BFB6A4}
.ch .gr{stroke:#EFEBE3}.ch .ey{font-size:10px;fill:#9AA3A8;text-anchor:end}
.ch .ax{font-size:11.5px;fill:var(--muted);text-anchor:middle}.ch .ax.on{fill:var(--brand-hover);font-weight:700}
.ch .vl{font-size:10.5px;fill:var(--brand-hover);text-anchor:middle;font-weight:700;paint-order:stroke;stroke:#fff;stroke-width:3.5px;stroke-linejoin:round}.ch .vl.neg,.ch .wv.neg{fill:var(--neg)}
.ch .ln{fill:none;stroke:var(--accent);stroke-width:2.4;stroke-linejoin:round}.ch .pt{fill:#fff;stroke:var(--accent);stroke-width:2.2}.ch .base{stroke:var(--brand-hover)}
.wf .tt{fill:var(--brand-hover)}.wf .up{fill:#4E9E7A}.wf .dn{fill:#C9685C}.wf .lig{stroke:#B9C0C3;stroke-dasharray:3 4}.wf .wv{font:500 17px var(--ser);fill:var(--brand-hover);text-anchor:middle}
.leg{font-size:10.5px;color:var(--muted);margin-top:8px}.leg i{display:inline-block;width:10px;height:10px;border-radius:2px;margin:0 6px 0 16px;vertical-align:-1px}.leg i:first-child{margin-left:0}
.leg .q1{background:var(--brand)}.leg .q2{background:#BFB6A4}.leg .q3{background:var(--accent);height:3px;vertical-align:3px}
.vazio{color:var(--muted);font-size:14px;padding:24mm 0;text-align:center;line-height:1.7}.vazio.sm{padding:0;text-align:left}.nota{font-size:9.5px;color:#8C969B;margin:8px 0 0}
[contenteditable]{cursor:text}[contenteditable]:focus{outline:1.5px dashed var(--brand);outline-offset:2px}
[data-c]{cursor:pointer}b[data-c]:hover,tr[data-c]:hover th,td[data-c]:hover{text-decoration:underline;text-decoration-color:var(--accent);text-underline-offset:3px}rect[data-c]:hover{opacity:.82}
.so-tela{position:static;margin:0 0 10px;display:flex;gap:6px 14px;flex-wrap:wrap;justify-content:flex-start;align-items:center;font-size:11px;color:var(--muted);padding:6px 10px;background:var(--surface-2);border:1px dashed var(--line);border-radius:8px}
.so-tela select{font:inherit;padding:4px 6px;border:1px solid var(--line);border-radius:6px;background:#fff;color:var(--ink)}.so-tela label{display:inline-flex;gap:6px;align-items:center}
.so-tela .oc{display:inline-flex;gap:4px;align-items:center;padding:2px 4px 2px 8px;border:1px solid var(--line);border-radius:99px;background:#fff;color:var(--ink)}.so-tela .oc button{border:0;background:none;cursor:pointer;color:var(--brand);font-weight:700}
.t.dre th .hx{visibility:hidden;margin-left:6px;border:0;background:none;color:var(--muted);cursor:pointer;font-size:13px;line-height:1}.t.dre tr:hover th .hx{visibility:visible}
.t.dre{table-layout:fixed}.t.dre thead th:first-child{width:40%}.t.dre tr.gp th{font-weight:600}.t.dre tbody th{padding-left:calc(var(--n,0)*14px)!important}.t.dre tr.fim th{padding-left:10px!important}
.cp{position:fixed;inset:0;z-index:20;background:rgba(10,52,64,.32);display:flex;align-items:center;justify-content:center;padding:16px}.cp[hidden]{display:none}
.cp-c{width:min(720px,100%);max-height:86vh;display:flex;flex-direction:column;background:#fff;border-radius:12px;box-shadow:0 24px 60px -12px rgba(10,52,64,.5);overflow:hidden}
.cp-c header{display:flex;justify-content:space-between;gap:12px;align-items:start;padding:16px 20px;border-bottom:2px solid var(--brand-hover)}.cp-c small{font-size:9px;font-weight:700;letter-spacing:.14em;text-transform:uppercase;color:var(--muted)}
.cp-c h3{margin:4px 0 0;font:500 21px/1.2 var(--ser);color:var(--brand-hover)}.cp-c header button{border:0;background:none;font-size:24px;line-height:1;cursor:pointer;color:var(--muted)}
#cpL{overflow:auto;padding:4px 20px 16px}#cpL .t th small{display:inline;margin-left:6px}
@media print{.so-tela,.cp,.hx{display:none!important}}
@media print{.s{zoom:1!important}body{background:#fff}.bar-top{display:none}.s{margin:0;box-shadow:none}.obs:empty{display:none}.t td.com:empty{background:none;border-left-color:var(--line)}}
</style></head><body>
<div class="bar-top"><div class="esc"><label>Mês analisado <select id="bkM">${msTodos.map(m => `<option value="${m}"${m === M ? ' selected' : ''}>${esc(nomeMes(m))}</option>`).join('')}</select></label><label>Comparar com <select id="bkP"><option value=""${P ? '' : ' selected'}>Sem comparação</option>${antes.slice().reverse().map(m => `<option value="${m}"${m === P ? ' selected' : ''}>${esc(nomeMes(m))}</option>`).join('')}</select></label></div><span>Os comentários escritos aqui ficam guardados nesta sessão ao trocar de mês e saem no PDF.</span><span class="zoom" role="group" aria-label="Zoom da prévia"><button type="button" id="bkZm" aria-label="Diminuir zoom">−</button><span id="bkZv" aria-live="polite">100%</span><button type="button" id="bkZp" aria-label="Aumentar zoom">+</button></span><button onclick="print()">Salvar PDF</button></div>
<section class="s capa"><svg class="arte" viewBox="0 0 1280 720" preserveAspectRatio="xMidYMid slice" aria-hidden="true"><defs><radialGradient id="g" cx="82%" cy="18%" r="75%"><stop offset="0" stop-color="#17647A"/><stop offset=".55" stop-color="#0A3440"/><stop offset="1" stop-color="#072730"/></radialGradient></defs><rect width="1280" height="720" fill="url(#g)"/>
${Array.from({ length: 9 }, (_, i) => `<circle cx="1090" cy="150" r="${90 + i * 62}" fill="none" stroke="#fff" stroke-opacity="${(0.11 - i * 0.01).toFixed(3)}"/>`).join('')}<circle cx="1090" cy="150" r="90" fill="none" stroke="#F2A541" stroke-opacity=".9" stroke-width="2" stroke-dasharray="141 424" transform="rotate(-90 1090 150)"/>${logo ? `<clipPath id="lgc"><circle cx="1090" cy="150" r="78"/></clipPath><circle cx="1090" cy="150" r="80" fill="#fff"/><image href="${logo}" x="1012" y="72" width="156" height="156" preserveAspectRatio="xMidYMid slice" clip-path="url(#lgc)"/>` : '<circle cx="1090" cy="150" r="5" fill="#F2A541"/>'}</svg>
<div class="in"><div class="selo">Book de Resultados</div><h1>${esc(empresa)}</h1><p class="mes">${esc(per)}</p>
<dl>${cnpj ? `<div><dt>CNPJ</dt><dd>${esc(fmtCnpj(cnpj))}</dd></div>` : ''}<div><dt>Recorte</dt><dd>${esc(filtro || 'Todos os centros de custo')}</dd></div><div><dt>Base</dt><dd>Balancete e Razão do sistema contábil</dd></div><div><dt>Emissão</dt><dd>${hoje}</dd></div></dl></div></section>
${corpo}
<div class="cp" id="cp" hidden role="dialog" aria-modal="true" aria-labelledby="cpT"><div class="cp-c"><header><div><small>Composição pelas contas</small><h3 id="cpT"></h3></div><button type="button" id="cpX" aria-label="Fechar">×</button></header><div id="cpL"></div></div></div>
<script>(${runtime.toString()})(${JSON.stringify({ ct: CT, nm: NM, x: X, ms, M, P, chave: 'svbook:' + (String(cnpj || '').replace(/\D/g, '') || empresa) }).replace(/</g, '\\u003c')});</script>
</body></html>`;
    const w = o.janela && !o.janela.closed ? o.janela : window.open('', '_blank'); if (!w) throw new Error('O navegador bloqueou a nova janela. Permita pop-ups para o Saldovera.');
    // v3.0.160: a prévia pede para refazer o Book com outros meses (mesmos dados, mesma janela)
    ult = Object.assign({}, o, { janela: null });
    w.document.open(); w.document.write(html); w.document.close();
    return html;
  }
  /* roda dentro da prévia do Book: DRE configurável (nível, linhas ocultas, zeradas), composição ao clicar e ajuste à tela */
  function runtime(B) {
    var d = document, $ = function (i) { return d.getElementById(i); }, MES = ['jan', 'fev', 'mar', 'abr', 'mai', 'jun', 'jul', 'ago', 'set', 'out', 'nov', 'dez'];
    var nm = function (m) { return MES[+m.slice(5) - 1] + '/' + m.slice(2, 4); };
    var e = function (x) { return String(x == null ? '' : x).replace(/[&<>"]/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]; }); };
    var f = function (c) { return (c / 100).toLocaleString('pt-BR', { minimumFractionDigits: 2, maximumFractionDigits: 2 }); };
    var Rs = function (v) { return v == null ? '—' : v < 0 ? '(' + f(-v) + ')' : f(v); };
    var iM = B.ms.indexOf(B.M), iP = B.P ? B.ms.indexOf(B.P) : -1;
    function val(k, col) { var vs = B.ct[k][2], t = null;
      if (col === 'A') { vs.forEach(function (v) { if (v != null) t = (t || 0) + v; }); return t; }
      if (col === 'D') { var m = vs[iM], p = iP < 0 ? null : vs[iP]; return m == null && p == null ? null : (m || 0) - (p || 0); }
      var i = B.ms.indexOf(col); return i < 0 ? null : vs[i]; }
    var sg = function (k) { return B.ct[k][0].charAt(0) === '4' ? -1 : 1; };
    function casa(cl, pr) { var inc = false; for (var i = 0; i < pr.length; i++) { var p = pr[i];
      if (p.charAt(0) === '!') { p = p.slice(1); if (cl === p || cl.indexOf(p + '.') === 0) return false; } else if (p === '*' || cl === p || cl.indexOf(p + '.') === 0) inc = true; } return inc; }
    function soma(pr, col) { var t = null; for (var k in B.ct) if (casa(B.ct[k][0], pr)) { var v = val(k, col); if (v != null) t = (t || 0) + sg(k) * v; } return t; }
    function linhas(pr, col) { var l = []; for (var k in B.ct) if (casa(B.ct[k][0], pr)) { var v = val(k, col); if (v) l.push([B.ct[k][0], B.ct[k][1], sg(k) * v]); } return l; }
    function abre(t, l) {
      l = l.slice().sort(function (a, b) { return Math.abs(b[2]) - Math.abs(a[2]); }); var tot = l.reduce(function (s, x) { return s + x[2]; }, 0);
      $('cpT').textContent = t;
      $('cpL').innerHTML = l.length ? '<table class="t"><thead><tr><th>Conta</th><th>Valor</th><th>%</th></tr></thead><tbody>' + l.map(function (x) {
        return '<tr><th>' + e(x[1]) + '<small>' + e(x[0]) + '</small></th><td class="' + (x[2] < 0 ? 'neg' : '') + '">' + Rs(x[2]) + '</td><td>' + (tot ? (x[2] / tot * 100).toLocaleString('pt-BR', { maximumFractionDigits: 1 }) + '%' : '') + '</td></tr>'; }).join('') +
        '<tr class="tot"><th>Total (' + l.length + (l.length === 1 ? ' conta' : ' contas') + ')</th><td>' + Rs(tot) + '</td><td></td></tr></tbody></table><p class="nota">Receitas positivas; custos e despesas negativos (efeito no resultado). Fonte: Balancete/Razão do sistema contábil.</p>'
        : '<p class="vazio sm" style="padding:16px 0">Nenhuma conta com valor neste recorte. O valor “—” indica que não há informação de origem.</p>';
      $('cp').hidden = false; $('cpX').focus(); }
    d.addEventListener('click', function (ev) {
      if (ev.target.closest('#cpX') || ev.target === $('cp')) { $('cp').hidden = true; return; }
      var el = ev.target.closest('[data-c]'); if (!el) return; var c = el.getAttribute('data-c'), t = el.getAttribute('data-t') || '';
      if (c.indexOf('x:') === 0) { var x = B.x[c.slice(2)]; if (x) abre(x.t, x.l); return; }
      var a = c.split(':'); abre(t, linhas(a[1].split(','), a[2])); });
    d.addEventListener('keydown', function (ev) { if (ev.key === 'Escape') $('cp').hidden = true; });
    // --- DRE configurável
    var CF = { nivel: 3, zeradas: false, ocultas: [] }; try { var sv = JSON.parse(localStorage.getItem(B.chave) || 'null'); if (sv) CF = Object.assign(CF, sv); } catch (_) {}
    var salva = function () { try { localStorage.setItem(B.chave, JSON.stringify(CF)); } catch (_) {} };
    var nos = {}, maxD = 3;
    Object.keys(B.ct).forEach(function (k) { var ps = B.ct[k][0].split('.'); maxD = Math.max(maxD, ps.length);
      for (var i = 1; i <= ps.length; i++) { var p = ps.slice(0, i).join('.'); nos[p] = nos[p] || { f: {}, leaf: i === ps.length ? k : null }; if (i > 1) nos[ps.slice(0, i - 1).join('.')].f[p] = 1; } });
    var ord = function (a) { return a.sort(function (x, y) { return x.localeCompare(y, 'pt-BR', { numeric: true }); }); };
    var nome = function (p) { var n = nos[p]; return n && n.leaf ? B.ct[n.leaf][1] : (B.nm[p] || p); };
    var dep = function (p) { return p.split('.').length; };
    function inicio(raiz, sem) { return ord(Object.keys(nos).filter(function (p) { return (p.indexOf(raiz + '.') === 0) && !(sem && (p === sem || p.indexOf(sem + '.') === 0)) &&
      (dep(p) === 3 || (dep(p) < 3 && nos[p].leaf)); })); }
    var cols = [B.P || '', B.M, 'D', 'P%', 'A'];
    function tr(rot, pr, cls, n, p) { var vs = cols.map(function (c) { return c === 'P%' || !c ? null : soma(pr, c); }); var pm = vs[0], m = vs[1];
      var pct = pm && m != null ? ((pm < 0) === (m < 0) ? (Math.abs(m) - Math.abs(pm)) / Math.abs(pm) * 100 : (m - pm) / Math.abs(pm) * 100) : null, dc = pr.join(',');
      return '<tr class="' + (cls || '') + '" style="--n:' + (n || 0) + '"><th>' + e(rot) + (p ? '<button type="button" class="hx" data-h="' + e(p) + '" title="Ocultar esta linha do Book">×</button>' : '') + '</th>' +
        '<td' + (B.P ? ' data-c="g:' + dc + ':' + B.P + '" data-t="' + e(rot + ' · ' + nm(B.P)) + '"' : '') + '>' + (B.P ? Rs(pm) : '') + '</td>' +
        '<td class="foco" data-c="g:' + dc + ':' + B.M + '" data-t="' + e(rot + ' · ' + nm(B.M)) + '">' + Rs(m) + '</td>' +
        '<td class="' + ((vs[2] || 0) < 0 ? 'neg' : '') + '"' + (B.P ? ' data-c="g:' + dc + ':D" data-t="' + e(rot + ' · variação ' + nm(B.P) + ' → ' + nm(B.M)) + '"' : '') + '>' + (B.P ? Rs(vs[2]) : '') + '</td>' +
        '<td class="' + (pct != null && (vs[2] || 0) < 0 ? 'neg' : '') + '">' + (pct == null ? '—' : (pct > 0 ? '+' : '') + pct.toLocaleString('pt-BR', { maximumFractionDigits: 1 }) + '%') + '</td>' +
        '<td data-c="g:' + dc + ':A" data-t="' + e(rot + ' · acumulado') + '">' + Rs(vs[4]) + '</td></tr>'; }
    function igual(a, b) { var n = function (x) { return String(x || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/\s+/g, ' ').trim().toUpperCase(); }; return n(a) === n(b); }
    function vazio(p) { return ['A', B.M, B.P].every(function (c) { return !c || !soma([p], c); }); }
    function ramo(p, n) { if (CF.ocultas.indexOf(p) >= 0 || (!CF.zeradas && vazio(p))) return '';
      var fs = ord(Object.keys(nos[p].f));
      if (fs.length === 1 && !nos[p].leaf && igual(nome(fs[0]), nome(p))) return ramo(fs[0], n);   // grupo com um filho de mesmo nome: uma linha só
      if (dep(p) < CF.nivel && fs.length) return tr(nome(p), [p], 'gp', n, p) + fs.map(function (x) { return ramo(x, n + 1); }).join('');
      return tr(nome(p), [p], '', n, p); }
    function dre() {
      var h = inicio('3').map(function (p) { return ramo(p, 0); }).join('') + tr('Receita líquida', ['3'], 'tot') +
        inicio('4', '').filter(function (p) { return p === '4.1' || p.indexOf('4.1.') === 0; }).map(function (p) { return ramo(p, 0); }).join('') + tr('Lucro bruto', ['3', '4.1'], 'tot') +
        inicio('4', '4.1').map(function (p) { return ramo(p, 0); }).join('') + tr('Resultado do período', ['*'], 'tot fim');
      d.querySelectorAll('section.s.cont[data-de="dre"]').forEach(function (x) { x.remove(); });   // as linhas antigas saem com a continuação
      $('dreBody').innerHTML = h;
      var op = ''; for (var i = 3; i <= maxD; i++) op += '<option value="' + i + '"' + (i === CF.nivel ? ' selected' : '') + '>' + (i === 3 ? 'Sintético (grupos)' : i === maxD ? 'Analítico (todas as contas)' : 'Nível ' + i) + '</option>';
      $('dreCtl').innerHTML = '<label>Detalhe da DRE <select id="dreNv">' + op + '</select></label><label><input type="checkbox" id="dreZ"' + (CF.zeradas ? ' checked' : '') + '> Mostrar linhas zeradas</label>' +
        (CF.ocultas.length ? '<span>Ocultas:</span>' + CF.ocultas.map(function (p) { return '<span class="oc">' + e(nome(p)) + '<button type="button" data-r="' + e(p) + '" title="Mostrar de novo">↺</button></span>'; }).join('') : '<span>Passe o mouse numa linha e use × para tirá-la do Book.</span>') +
        '<span>Nada aqui vai para o PDF.</span>';
      $('dreNv').onchange = function () { CF.nivel = +this.value; salva(); dre(); };
      $('dreZ').onchange = function () { CF.zeradas = this.checked; salva(); dre(); };
      d.querySelectorAll('[data-h]').forEach(function (b) { b.onclick = function (ev) { ev.stopPropagation(); CF.ocultas.push(b.getAttribute('data-h')); salva(); dre(); }; });
      d.querySelectorAll('[data-r]').forEach(function (b) { b.onclick = function () { CF.ocultas = CF.ocultas.filter(function (x) { return x !== b.getAttribute('data-r'); }); salva(); dre(); }; });
      pagina('dre'); }
    // v3.0.160: qualquer tabela longa (DRE, centros de custo, variações) continua na página seguinte, com o cabeçalho repetido;
    // a página tem altura fixa de slide e o rodapé nunca cobre linhas
    function quebra(sec) {
      var tit = sec.querySelector('h2').textContent.replace(/ \(continuação\)$/, ''), n = 0;
      while (n++ < 80) { var ob0 = sec.querySelector('.obs'), lim = (ob0 ? ob0.getBoundingClientRect().top : sec.querySelector('footer').getBoundingClientRect().top) - (sec.querySelector('.nota') ? 30 : 10);
        var rows = [].slice.call(sec.querySelectorAll('table.t > tbody > tr')); var corte = rows.findIndex(function (r) { return r.getBoundingClientRect().bottom > lim; });
        if (corte < 1) break;
        if (rows.length - corte < 3 && corte > 3) corte = rows.length - 3;   // não deixa o total sozinho na última página
        var nova = sec.cloneNode(true); nova.classList.add('cont'); nova.setAttribute('data-de', sec.getAttribute('data-k') || sec.getAttribute('data-de'));
        nova.querySelector('h2').textContent = tit + ' (continuação)'; var hp = nova.querySelector('header p'); if (hp) hp.remove();
        ['.so-tela', '.obs', '.nota', '.leg'].forEach(function (q) { nova.querySelectorAll(q).forEach(function (x) { x.remove(); }); });
        nova.querySelectorAll('[id]').forEach(function (x) { x.removeAttribute('id'); }); var tb = nova.querySelector('table.t > tbody'); tb.className = 'cont'; tb.innerHTML = '';
        rows.slice(corte).forEach(function (r) { tb.appendChild(r); }); sec.after(nova); sec = nova; } }
    function numera() { var i = 1; d.querySelectorAll('section.s:not(.capa)').forEach(function (x) { i++; var t = String(i).padStart(2, '0'); x.querySelector('aside b').textContent = t; x.querySelector('footer .pg').textContent = t; }); }
    function pagina(k) {
      d.querySelectorAll('section.s.cont' + (k ? '[data-de="' + k + '"]' : '')).forEach(function (x) { var o = d.querySelector('section.s[data-k="' + x.getAttribute('data-de') + '"] table.t > tbody');
        if (o) x.querySelectorAll('table.t > tbody > tr').forEach(function (r) { o.appendChild(r); }); x.remove(); });
      d.querySelectorAll('section.s[data-k]').forEach(function (sec) { if ((!k || sec.getAttribute('data-k') === k) && sec.querySelector('table.t > tbody')) quebra(sec); });
      numera(); }
    // B3: comentários preservados ao trocar de mês — guardados na janela-mãe (e no localStorage como reserva)
    var chaveCom = B.chave + ':com';
    function lerComentarios() { var o = { obs: {}, com: {} };
      d.querySelectorAll('.obs[contenteditable]').forEach(function (el) { var h = el.closest('section.s'); var t = h ? h.querySelector('h2').textContent : ''; if (el.textContent.trim()) o.obs[t] = el.innerHTML; });
      d.querySelectorAll('td.com[contenteditable]').forEach(function (el) { var tr = el.closest('tr'); var t = tr ? tr.querySelector('th').textContent : ''; if (el.textContent.trim()) o.com[t] = el.innerHTML; });
      return o; }
    function guardarComentarios() { try { var o = lerComentarios(); if (window.opener && !window.opener.closed) window.opener.__svBookComentarios = o; try { localStorage.setItem(chaveCom, JSON.stringify(o)); } catch (_) {} } catch (_) {} }
    function restaurarComentarios() { var o = null; try { if (window.opener && !window.opener.closed && window.opener.__svBookComentarios) o = window.opener.__svBookComentarios; else o = JSON.parse(localStorage.getItem(chaveCom) || 'null'); } catch (_) {} if (!o) return;
      d.querySelectorAll('.obs[contenteditable]').forEach(function (el) { var h = el.closest('section.s'); var t = h ? h.querySelector('h2').textContent : ''; if (o.obs[t]) el.innerHTML = o.obs[t]; });
      d.querySelectorAll('td.com[contenteditable]').forEach(function (el) { var tr = el.closest('tr'); var t = tr ? tr.querySelector('th').textContent : ''; if (o.com[t]) el.innerHTML = o.com[t]; }); }
    d.addEventListener('input', function (ev) { if (ev.target && ev.target.closest && ev.target.closest('[contenteditable]')) guardarComentarios(); });
    // troca dos meses: refaz o Book na mesma janela com os dados que a Controladoria já carregou
    var troca = function (mes, comp) { guardarComentarios(); try { if (!opener || opener.closed || !opener.CTBook || !opener.CTBook.refazer) throw new Error('A tela da Controladoria foi fechada. Abra o Book de novo por ela.'); opener.CTBook.refazer(window, mes, comp); }
      catch (er) { var bt = d.querySelector('.bar-top span'); if (bt) bt.textContent = er.message; } };
    if ($('bkM')) $('bkM').onchange = function () { troca(this.value); };
    if ($('bkP')) $('bkP').onchange = function () { troca(B.M, this.value); };
    // páginas de slide cabem na largura da tela (celular); o PDF sai no tamanho real
    var zAtual = 1, zManual = null;
    function ajusta() { var w = innerWidth - 16, pg = 1280; zAtual = zManual == null ? Math.max(.3, Math.min(1, w / pg)) : zManual; d.documentElement.style.setProperty('--z', zAtual); var zv = $('bkZv'); if (zv) zv.textContent = Math.round(zAtual * 100) + '%'; }
    addEventListener('resize', ajusta); ajusta();
    if ($('bkZm')) $('bkZm').onclick = function () { zManual = Math.max(.3, zAtual - .1); ajusta(); };
    if ($('bkZp')) $('bkZp').onclick = function () { zManual = Math.min(1.5, zAtual + .1); ajusta(); };
    var tudo = function () { dre(); pagina(); restaurarComentarios(); };
    if (d.fonts && d.fonts.ready) d.fonts.ready.then(tudo); else tudo();
    if (!d.getElementById('dreBody').children.length) tudo();
  }
  window.CTBook = { abrir, refazer };
})();
