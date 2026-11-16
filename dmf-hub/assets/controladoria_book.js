/* Saldovera v3.0.149 — Book de Resultados: apresentação gerencial em PDF (16:9) com os números já carregados na
   Controladoria (Balancete = saldo; Balancete/Razão = movimento; Razão por centro de custo = gastos por centro).
   Nada é estimado: sem fonte aparece "—". Os comentários são escritos na prévia e saem no PDF (não ficam salvos).
   v3.0.149: direção de arte editorial (capa, trilho de seção, tipografia da marca, ponte do resultado, minigráficos). */
(function () {
  'use strict';
  const integer = Number.isSafeInteger;
  function abrir(o) {
    const { D, esc, money, nomeMes, empresa, cnpj } = o;
    const contas = D.base.contas, C = c => contas[c] || { c: '', n: '', a: 1 };
    const ms = D.base.meses.filter(m => m >= D.de && m <= D.ate);
    if (!ms.length) throw new Error('Selecione um período com dados.');
    const M = ms[ms.length - 1], P = ms.length > 1 ? ms[ms.length - 2] : '';
    const R = v => integer(v) ? money(v) : '—';
    const Rs = v => integer(v) ? (v < 0 ? '(' + money(-v) + ')' : money(v)) : '—';
    const pcn = (a, b) => integer(a) && integer(b) && b ? (a - b) / Math.abs(b) * 100 : null;
    const pc = (a, b) => { const p = pcn(a, b); return p === null ? '—' : (p > 0 ? '+' : '') + p.toLocaleString('pt-BR', { maximumFractionDigits: 1 }) + '%'; };
    const dl = (a, b) => integer(a) && integer(b) ? a - b : null;
    function curto(v) { if (!integer(v)) return '—'; const a = Math.abs(v) / 100, s = v < 0 ? '−' : '';
      return s + (a >= 1e6 ? (a / 1e6).toLocaleString('pt-BR', { minimumFractionDigits: 2, maximumFractionDigits: 2 }) + ' mi' : a >= 1e3 ? (a / 1e3).toLocaleString('pt-BR', { maximumFractionDigits: a < 1e5 ? 1 : 0 }) + ' mil' : a.toLocaleString('pt-BR', { maximumFractionDigits: 0 })); }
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

    // DRE por grupos de 3º nível
    const grupos = [...new Set(an.map(c => C(c).c.split('.').slice(0, 3).join('.')))].sort((a, b) => a.localeCompare(b, 'pt-BR', { numeric: true }));
    const gval = (m, g) => soma(m, c => c === g || c.startsWith(g + '.'));
    const neg = f => m => { const v = f(m); return v === null ? null : -v; };
    const linhaDre = (rot, f, cls) => { const a = f(M), b = P ? f(P) : null, d = dl(a, b);
      return `<tr class="${cls || ''}"><th>${esc(rot)}</th><td>${Rs(b)}</td><td class="foco">${Rs(a)}</td><td class="${(d || 0) < 0 ? 'neg' : ''}">${Rs(d)}</td><td>${pc(a, b)}</td><td>${Rs(acc(f))}</td></tr>`; };
    const bruto = m => { const a = rec(m), b = cus(m); return a === null && b === null ? null : (a || 0) - (b || 0); };
    const dreRows = [
      ...grupos.filter(g => g[0] === '3').map(g => linhaDre(nomeGrupo(g), m => gval(m, g))), linhaDre('Receita líquida', rec, 'tot'),
      ...grupos.filter(g => g.startsWith('4.1')).map(g => linhaDre(nomeGrupo(g), neg(m => gval(m, g)))), linhaDre('Lucro bruto', bruto, 'tot'),
      ...grupos.filter(g => g[0] === '4' && !g.startsWith('4.1')).map(g => linhaDre(nomeGrupo(g), neg(m => gval(m, g)))),
      linhaDre('Resultado do período', res, 'tot fim')].join('');
    const dreDenso = grupos.length > 13;

    // minigráfico de tendência (últimos meses do período)
    const spark = (f, cor) => { const vs = ms.slice(-12).map(f).filter(v => v !== null); if (vs.length < 2) return '';
      const mn = Math.min(...vs), mx = Math.max(...vs), sp = mx - mn || 1, W = 120, H = 30, x = i => 2 + i * (W - 4) / (vs.length - 1), y = v => 3 + (mx - v) / sp * (H - 6);
      return `<svg class="spk" viewBox="0 0 ${W} ${H}" aria-hidden="true"><polyline fill="none" stroke="${cor}" stroke-width="1.6" stroke-linejoin="round" stroke-linecap="round" points="${vs.map((v, i) => x(i).toFixed(1) + ',' + y(v).toFixed(1)).join(' ')}"/><circle cx="${x(vs.length - 1).toFixed(1)}" cy="${y(vs[vs.length - 1]).toFixed(1)}" r="2.6" fill="${cor}"/></svg>`; };

    // evolução mensal: barras de receita × custos e despesas, linha do resultado
    const serie = ms.slice(-12).map(m => ({ m, r: rec(m), g: (cus(m) || 0) + (des(m) || 0), s: res(m) }));
    const evo = (() => { const W = 1120, H = 330, L = 64, B = 44, T = 26, y0 = H - B, alt = y0 - T;
      const mx = Math.max(1, ...serie.flatMap(x => [Math.abs(x.r || 0), Math.abs(x.g || 0)])), sc = v => Math.abs(v || 0) / mx * alt, passo = (W - L - 10) / serie.length, bw = Math.min(30, passo / 2.8);
      const cx = i => L + (i + .5) * passo, grade = [0, .25, .5, .75, 1].map(t => `<line class="gr" x1="${L}" x2="${W - 10}" y1="${y0 - t * alt}" y2="${y0 - t * alt}"/><text class="ey" x="${L - 8}" y="${y0 - t * alt + 4}">${t ? esc(curto(Math.round(mx * t))) : '0'}</text>`).join('');
      const pts = serie.map((x, i) => x.s === null ? null : [cx(i), y0 - Math.max(-0.12, Math.min(1, x.s / mx)) * alt]).filter(Boolean);
      return `<svg viewBox="0 0 ${W} ${H}" class="ch">${grade}${serie.map((x, i) => `<rect x="${cx(i) - bw - 2}" y="${y0 - sc(x.r)}" width="${bw}" height="${sc(x.r)}" rx="2.5" class="b1${x.m === M ? ' on' : ''}"/><rect x="${cx(i) + 2}" y="${y0 - sc(x.g)}" width="${bw}" height="${sc(x.g)}" rx="2.5" class="b2${x.m === M ? ' on' : ''}"/>
        <text x="${cx(i)}" y="${H - 20}" class="ax${x.m === M ? ' on' : ''}">${esc(nomeMes(x.m))}</text><text x="${cx(i)}" y="${H - 5}" class="vl ${(x.s || 0) < 0 ? 'neg' : ''}">${x.s === null ? '' : esc(curto(x.s))}</text>`).join('')}
        <polyline class="ln" points="${pts.map(p => p[0].toFixed(1) + ',' + p[1].toFixed(1)).join(' ')}"/>${pts.map(p => `<circle class="pt" cx="${p[0].toFixed(1)}" cy="${p[1].toFixed(1)}" r="3.4"/>`).join('')}</svg>`; })();

    // ponte do resultado: mês anterior → efeito de receita, custos e despesas → mês atual
    const rM = res(M), rP = P ? res(P) : null;
    const ponte = (() => { if (!P || rM === null || rP === null) return '';
      const et = [['Resultado ' + nomeMes(P), rP, 't'], ['Receita', dl(rec(M) || 0, rec(P) || 0), 'd'], ['Custos', -dl(cus(M) || 0, cus(P) || 0), 'd'], ['Despesas', -dl(des(M) || 0, des(P) || 0), 'd'], ['Resultado ' + nomeMes(M), rM, 't']];
      let ac = 0; const bs = et.map(([n, v, t]) => { const de = t === 't' ? 0 : ac, ate = t === 't' ? v : ac + v; ac = ate; return { n, v, t, de, ate }; });
      const lo = Math.min(0, ...bs.flatMap(b => [b.de, b.ate])), hi = Math.max(0, ...bs.flatMap(b => [b.de, b.ate])), sp = hi - lo || 1, W = 1120, H = 300, T = 34, B = 46, y = v => T + (hi - v) / sp * (H - T - B), passo = W / bs.length, bw = Math.min(120, passo * .56);
      return `<svg viewBox="0 0 ${W} ${H}" class="ch wf"><line class="base" x1="0" x2="${W}" y1="${y(0)}" y2="${y(0)}"/>${bs.map((b, i) => { const x = i * passo + (passo - bw) / 2, a = y(Math.max(b.de, b.ate)), h = Math.max(2, Math.abs(y(b.de) - y(b.ate)));
        return `${i < bs.length - 1 ? `<line class="lig" x1="${x + bw}" x2="${(i + 1) * passo + (passo - bw) / 2}" y1="${y(b.ate)}" y2="${y(b.ate)}"/>` : ''}<rect x="${x}" y="${a}" width="${bw}" height="${h}" rx="3" class="${b.t === 't' ? 'tt' : b.v >= 0 ? 'up' : 'dn'}"/>
          <text class="wv${b.v < 0 ? ' neg' : ''}" x="${x + bw / 2}" y="${a - 8}">${b.t === 'd' && b.v > 0 ? '+' : ''}${esc(curto(b.v))}</text><text class="ax" x="${x + bw / 2}" y="${H - 14}">${esc(b.n)}</text>`; }).join('')}</svg>`; })();

    // centros de custo: gastos (grupo 4, D−C) por centro no mês, mês anterior e período
    const cc = D.base.cc, nomesCC = Object.fromEntries(((cc && cc.centros) || []).map(x => [x.cc, x.nome]));
    let ccHtml = '<p class="vazio">Sem Razão por centro de custo importado para o período.<br>Importe o Razão da Domínio emitido com quebra por centro de custo.</p>', maiorCC = '';
    if (cc && cc.lanc && cc.lanc.length) {
      const t = {};
      for (const l of cc.lanc) { const m = l[0].slice(0, 7); if (m < ms[0] || m > M || (C(l[1]).c || '')[0] !== '4') continue;
        const x = t[l[5]] = t[l[5]] || { m: 0, p: 0, a: 0 }, v = l[2] === 0 ? l[3] : -l[3]; x.a += v; if (m === M) x.m += v; if (m === P) x.p += v; }
      const sem = k => k === 'sem' || k === '';
      const ls = Object.entries(t).sort((a, b) => sem(a[0]) - sem(b[0]) || b[1].a - a[1].a), tot = ls.reduce((s, [, x]) => s + x.a, 0), mxc = Math.max(1, ...ls.map(([, x]) => Math.abs(x.a)));
      const nm = k => sem(k) ? 'Sem centro de custo' : (nomesCC[k] ? nomesCC[k] : 'Centro ' + k);
      if (ls.length && !sem(ls[0][0])) maiorCC = nm(ls[0][0]);
      ccHtml = `<table class="t cc"><thead><tr><th>Centro de custo</th><th class="bar"></th><th>${esc(P ? nomeMes(P) : 'Anterior')}</th><th>${esc(nomeMes(M))}</th><th>Var.</th><th>Período</th><th>Part.</th></tr></thead><tbody>
        ${ls.slice(0, 12).map(([k, x]) => `<tr class="${sem(k) ? 'sem' : ''}"><th>${esc(nm(k))}${!sem(k) && nomesCC[k] ? `<small>${esc(k)}</small>` : ''}</th><td class="bar"><i style="width:${(Math.abs(x.a) / mxc * 100).toFixed(1)}%"></i></td><td>${R(x.p)}</td><td class="foco">${R(x.m)}</td><td>${P ? pc(x.m, x.p) : '—'}</td><td>${R(x.a)}</td><td>${tot ? (x.a / tot * 100).toLocaleString('pt-BR', { maximumFractionDigits: 1 }) + '%' : '—'}</td></tr>`).join('')}
        <tr class="tot fim"><th>Total${ls.length > 12 ? ` <small>inclui ${ls.length - 12} centros menores fora do quadro</small>` : ''}</th><td></td><td>${R(ls.reduce((s, [, x]) => s + x.p, 0))}</td><td class="foco">${R(ls.reduce((s, [, x]) => s + x.m, 0))}</td><td></td><td>${R(tot)}</td><td>100%</td></tr></tbody></table>`;
    }

    // variações significativas (mesma regra da aba Variações)
    let varRows = [], tops = [];
    if (window.CTEvolucao) {
      const md = window.CTEvolucao.model({ base: D.base, mov: D.mov, de: ms[0], ate: M, cc: D.cc, ccRot: D.ccRot }, { group: 'resultado', focus: M });
      const sig = md.rows.filter(r => r.change.delta !== null && Math.abs(r.change.delta) >= (o.mat || 1000000) && (r.change.state !== 'change' || Math.abs(r.change.pct) >= (o.pct || 10)));
      tops = sig.slice(0, 3); varRows = sig.slice(0, 9);
    }
    const varHtml = varRows.length ? `<table class="t var"><thead><tr><th>Conta</th><th>${esc(P ? nomeMes(P) : 'Anterior')}</th><th>${esc(nomeMes(M))}</th><th>Variação</th><th>%</th><th class="com">Comentário da controladoria</th></tr></thead><tbody>
      ${varRows.map(r => `<tr><th>${esc(r.name)}<small>${esc(r.code + ' · ' + r.classification)}</small></th><td>${R(r.previous)}</td><td class="foco">${R(r.current)}</td><td class="${r.change.delta < 0 ? 'neg' : ''}">${Rs(r.change.delta)}</td><td>${pc(r.current, r.previous)}</td><td class="com" contenteditable="true"></td></tr>`).join('')}</tbody></table>`
      : '<p class="vazio">Nenhuma conta de resultado acima da materialidade no mês.</p>';

    const chip = (a, b, bom) => { const p = pcn(a, b); if (p === null) return ''; const sobe = a >= b; return `<span class="chip ${sobe === bom ? 'ok' : 'at'}">${sobe ? '▲' : '▼'} ${pc(a, b)}</span>`; };
    const kp = (k, a, b, bom, f, cor) => `<div class="kpi"><small>${k}</small><b class="${integer(a) && a < 0 ? 'neg' : ''}">${integer(a) ? '<i>R$</i> ' + esc(curto(a)) : '—'}</b><div class="kl">${P ? chip(a, b, bom) : ''}<span>${P && integer(b) ? esc(nomeMes(P)) + ': ' + esc(curto(b)) : ''}</span></div>${spark(f, cor)}</div>`;
    const mgM = margemN(M), mgP = P ? margemN(P) : null;
    const kpMargem = `<div class="kpi"><small>Margem</small><b class="${mgM !== null && mgM < 0 ? 'neg' : ''}">${pp(mgM)}</b><div class="kl">${mgM !== null && mgP !== null ? `<span class="chip ${mgM >= mgP ? 'ok' : 'at'}">${mgM >= mgP ? '▲' : '▼'} ${(mgM - mgP).toLocaleString('pt-BR', { maximumFractionDigits: 1 })} p.p.</span>` : ''}<span>${mgP !== null ? esc(nomeMes(P)) + ': ' + pp(mgP) : ''}</span></div>${spark(margemN, '#0F4C5C')}</div>`;
    const frases = tops.map((r, i) => `<li><span class="n">${i + 1}</span><div><b>${esc(r.name)}</b><p>${r.change.delta > 0 ? 'Aumento' : 'Redução'} de R$ ${R(Math.abs(r.change.delta))} contra ${esc(nomeMes(P))} (${pc(r.current, r.previous)}), de ${R(r.previous)} para ${R(r.current)}.</p></div></li>`).join('');
    const per = nomeMes(ms[0]) + (ms.length > 1 ? ' a ' + nomeMes(M) : ''), hoje = new Date().toLocaleDateString('pt-BR'), filtro = D.ccRot && D.ccRot !== 'Todos' ? D.ccRot : '';
    const base = location.origin, secs = [];
    const rod = n => `<footer><span><b>${esc(empresa)}</b> · Book de Resultados · ${esc(per)}${filtro ? ' · ' + esc(filtro) : ''}</span><span>Fonte: Balancete e Razão da Domínio · ${hoje}</span><span class="pg">${String(n).padStart(2, '0')}</span></footer>`;
    const slide = (rot, titulo, sub, corpo, coment) => { const n = secs.push(rot) + 1;
      return `<section class="s"><aside><b>${String(n).padStart(2, '0')}</b><span>${esc(rot)}</span></aside><div class="pg-c"><header><h2>${titulo}</h2>${sub ? `<p>${sub}</p>` : ''}</header><div class="c">${corpo}</div>${coment ? '<div class="obs" contenteditable="true" data-ph="Comentário da controladoria (opcional — clique para escrever)"></div>' : ''}</div>${rod(n)}</section>`; };
    const tituloSum = rM === null ? 'Resumo do mês' : `${rM < 0 ? 'Resultado negativo' : 'Resultado'} de R$ ${esc(curto(rM))} em ${esc(nomeMes(M))}` + (rP !== null && rP !== 0 ? `, ${rM >= rP ? 'acima' : 'abaixo'} de ${esc(nomeMes(P))}` : '');
    const corpo = [
      slide('Sumário executivo', tituloSum, `Receita líquida, resultado, margem e caixa de ${esc(nomeMes(M))}${P ? ', comparados a ' + esc(nomeMes(P)) : ''}.`,
        `<div class="kpis">${kp('Receita líquida', rec(M), P ? rec(P) : null, true, rec, '#0F4C5C')}${kp('Resultado', rM, rP, true, res, '#0F4C5C')}${kpMargem}${kp('Caixa e equivalentes', caixa(M), P ? caixa(P) : null, true, caixa, '#0F4C5C')}</div>
         <div class="dest"><h3>O que mais mudou no resultado</h3>${frases ? `<ol>${frases}</ol>` : '<p class="vazio sm">Nenhuma variação acima da materialidade.</p>'}</div>`, true),
      ponte ? slide('Ponte do resultado', `De ${esc(nomeMes(P))} para ${esc(nomeMes(M))}: o que moveu o resultado`, 'Efeito da variação de receitas, custos e despesas sobre o resultado do mês anterior.', ponte + '<p class="nota">Barras verdes aumentam o resultado; vermelhas reduzem. Custos = grupo 4.1; despesas = demais contas do grupo 4.</p>', true) : '',
      slide('Demonstração do resultado', 'DRE gerencial · ' + esc(nomeMes(M)), 'Mês anterior, mês analisado, variação e acumulado do período.',
        `<table class="t dre${dreDenso ? ' denso' : ''}"><thead><tr><th>R$</th><th>${esc(P ? nomeMes(P) : '')}</th><th>${esc(nomeMes(M))}</th><th>Variação</th><th>%</th><th>Acumulado</th></tr></thead><tbody>${dreRows}</tbody></table><p class="nota">Valores entre parênteses são negativos.</p>`, !dreDenso),
      slide('Evolução mensal', 'Receitas, custos e despesas · ' + esc(per), 'A linha mostra o resultado de cada mês.', evo + '<div class="leg"><i class="q1"></i>Receita líquida<i class="q2"></i>Custos e despesas<i class="q3"></i>Resultado (valor sob o mês)</div>', true),
      slide('Centros de custo', 'Custos e despesas por centro de custo' + (maiorCC ? ' — maior: ' + esc(maiorCC) : ''), 'Contas do grupo 4, pelo Razão por centro de custo, com os ajustes feitos na Controladoria.', ccHtml, false),
      slide('Variações significativas', 'O que explicar em ' + esc(nomeMes(M)), `Variação contra ${esc(P ? nomeMes(P) : 'o mês anterior')} igual ou acima de R$ ${money(o.mat || 1000000)} e de ${o.pct || 10}%. A direção da variação não indica erro.`, varHtml, false)].join('');
    const F = n => `${base}/assets/fonts/${n}.woff`;
    const html = `<!doctype html><html lang="pt-BR"><head><meta charset="utf-8"><title>Book de Resultados · ${esc(empresa)} · ${esc(per)}</title><style>
@font-face{font-family:"Inter";font-weight:400;src:url(${F('Inter-Regular')}) format("woff")}@font-face{font-family:"Inter";font-weight:600;src:url(${F('Inter-SemiBold')}) format("woff")}@font-face{font-family:"Inter";font-weight:700;src:url(${F('Inter-Bold')}) format("woff")}
@font-face{font-family:"BkD";font-weight:500;src:url(${F('SourceSerif4-Display-Medium')}) format("woff")}@font-face{font-family:"BkD";font-weight:600;src:url(${F('SourceSerif4-Display-SemiBold')}) format("woff")}
@page{size:338.67mm 190.5mm;margin:0}
:root{--pet:#0A3440;--pet2:#0F4C5C;--amb:#F2A541;--ink:#12242B;--mut:#6B777D;--ln:#E6E1D7;--pap:#FBFAF7;--neg:#A63A2E;--pos:#1E7A52;--ser:"BkD","Source Serif 4",Georgia,serif}
*{box-sizing:border-box}body{margin:0;background:#DEDAD2;font:12.5px/1.45 "Inter","Segoe UI",Arial,sans-serif;color:var(--ink);-webkit-print-color-adjust:exact;print-color-adjust:exact}
.bar-top{position:sticky;top:0;z-index:5;display:flex;gap:16px;align-items:center;justify-content:space-between;padding:10px 24px;background:var(--pet);color:#fff}
.bar-top button{flex:none;background:var(--amb);border:0;color:var(--pet);font:700 13px Inter,sans-serif;padding:10px 18px;border-radius:8px;cursor:pointer}.bar-top span{font-size:12px;opacity:.85}
.s{position:relative;display:flex;width:338.67mm;height:190.5mm;margin:20px auto;background:#fff;overflow:hidden;page-break-after:always;break-after:page;box-shadow:0 10px 40px -12px rgba(10,52,64,.35)}
.s aside{flex:none;width:30mm;padding:13mm 0 0 9mm;background:var(--pap);border-right:1px solid var(--ln)}
.s aside b{display:block;font:500 40px/1 var(--ser);color:var(--amb);letter-spacing:-.02em}
.s aside span{display:block;margin-top:10px;font-size:8.5px;font-weight:700;letter-spacing:.16em;text-transform:uppercase;color:var(--pet2);line-height:1.5;max-width:17mm}
.pg-c{flex:1;min-width:0;display:flex;flex-direction:column;padding:12mm 16mm 17mm 12mm}
.pg-c header{flex:none;margin-bottom:8mm}.pg-c h2{font:500 28px/1.16 var(--ser);letter-spacing:-.012em;margin:0;color:var(--pet);max-width:92%;text-wrap:balance}
.pg-c header p{margin:6px 0 0;color:var(--mut);font-size:12.5px;max-width:80%}
.c{flex:1;min-height:0}
footer{position:absolute;left:42mm;right:16mm;bottom:6.5mm;display:flex;gap:16px;justify-content:space-between;align-items:baseline;font-size:8.8px;color:var(--mut);border-top:1px solid var(--ln);padding-top:5px}
footer b{color:var(--ink);font-weight:600}footer .pg{font:500 13px var(--ser);color:var(--pet)}
.capa{background:var(--pet);color:#fff;display:block;padding:0}
.capa .arte{position:absolute;inset:0;width:100%;height:100%}
.capa .in{position:absolute;left:22mm;right:22mm;top:18mm;bottom:16mm;display:flex;flex-direction:column}
.capa .selo{display:flex;align-items:center;gap:10px;font-size:10px;font-weight:700;letter-spacing:.22em;text-transform:uppercase;color:var(--amb)}.capa .selo:before{content:"";width:34px;height:2px;background:var(--amb)}
.capa h1{font:500 58px/1.04 var(--ser);letter-spacing:-.02em;margin:auto 0 0;max-width:72%;text-wrap:balance}
.capa .mes{font:500 23px/1.2 var(--ser);color:var(--amb);margin:14px 0 0}
.capa dl{display:flex;gap:14mm;margin:13mm 0 0;padding-top:6mm;border-top:1px solid rgba(255,255,255,.18)}
.capa dt{font-size:8.5px;letter-spacing:.16em;text-transform:uppercase;color:rgba(255,255,255,.55);font-weight:600}.capa dd{margin:4px 0 0;font-size:13px;font-weight:600}
.kpis{display:grid;grid-template-columns:repeat(4,1fr);gap:0;border-top:2px solid var(--pet);border-bottom:1px solid var(--ln);margin-bottom:8mm}
.kpi{position:relative;padding:14px 16px 12px;border-left:1px solid var(--ln)}.kpi:first-child{border-left:0;padding-left:0}
.kpi small{display:block;font-size:9px;font-weight:700;letter-spacing:.14em;text-transform:uppercase;color:var(--mut)}
.kpi b{display:block;font:500 33px/1.1 var(--ser);letter-spacing:-.015em;margin:9px 0 8px;font-variant-numeric:tabular-nums lining-nums;color:var(--pet);white-space:nowrap}
.kpi b i{font:600 12px Inter,sans-serif;color:var(--mut);letter-spacing:0;vertical-align:9px}.kpi b.neg{color:var(--neg)}
.kl{display:flex;gap:8px;align-items:center;min-height:20px;font-size:10.5px;color:var(--mut);white-space:nowrap}
.chip{display:inline-flex;gap:3px;padding:2px 8px;border-radius:99px;font-weight:700;font-size:10px}.chip.ok{background:#E3F2EA;color:var(--pos)}.chip.at{background:#F8E7E4;color:var(--neg)}
.spk{display:block;width:120px;height:30px;margin-top:8px;opacity:.9}
.dest h3{margin:0 0 10px;font-size:9px;font-weight:700;letter-spacing:.14em;text-transform:uppercase;color:var(--mut)}
.dest ol{list-style:none;margin:0;padding:0;display:grid;grid-template-columns:repeat(3,1fr);gap:10mm}
.dest li{display:flex;gap:12px}.dest .n{flex:none;font:500 26px/1 var(--ser);color:var(--amb)}.dest li b{font-size:13.5px;line-height:1.3;display:block}.dest li p{margin:4px 0 0;color:var(--mut);font-size:11.5px;line-height:1.5}
.t{width:100%;border-collapse:collapse;font-size:11.5px;font-variant-numeric:tabular-nums lining-nums}
.t th,.t td{padding:6.5px 10px;border-bottom:1px solid #EFEBE3;text-align:right;white-space:nowrap}
.t th:first-child{text-align:left;font-weight:400;white-space:normal;padding-left:0}
.t thead th{font-size:8.5px;letter-spacing:.14em;text-transform:uppercase;color:var(--mut);border-bottom:2px solid var(--pet);font-weight:700;padding-bottom:8px}
.t td.foco{font-weight:600;color:var(--pet);background:var(--pap)}
.t tr.tot th,.t tr.tot td{font-weight:700;border-top:1px solid var(--pet);border-bottom:1px solid var(--pet)}.t tr.tot td.foco{background:#F1EEE7}
.t tr.fim th,.t tr.fim td{background:var(--pet);color:#fff;border-color:var(--pet)}.t tr.fim td.foco{background:var(--pet2);color:#fff}.t tr.fim .neg{color:#FFB4A8}.t tr.fim small{color:rgba(255,255,255,.7)}
.t tr.fim th{padding-left:10px}
.t small{display:block;color:#8C969B;font-size:9px;margin-top:1px}.t tr.sem th{color:#8A6D2B;font-style:italic}
.t.denso th,.t.denso td{padding:4px 10px;font-size:10.5px}
.neg{color:var(--neg)}
.t td.bar,.t th.bar{width:24%;padding-left:0}.t td.bar i{display:block;height:8px;background:linear-gradient(90deg,var(--pet2),#2B7F92);border-radius:99px;min-width:2px}.t tr.sem td.bar i{background:#CFC8BA}
.t td.com,.t th.com{width:31%;text-align:left;white-space:normal}.t td.com{background:var(--pap);border-left:2px solid var(--amb);font-size:11px;line-height:1.4;min-height:26px}
.obs{flex:none;margin-top:5mm;min-height:24px;font-size:12px;line-height:1.5;border-left:3px solid var(--amb);padding:6px 12px;background:var(--pap);border-radius:0 6px 6px 0}
.obs:empty:before{content:attr(data-ph);color:#A9AFB2}
.ch{width:100%;height:auto;max-height:104mm;display:block}
.ch .b1{fill:#9DB8BF}.ch .b1.on{fill:var(--pet2)}.ch .b2{fill:#E2DCD0}.ch .b2.on{fill:#BFB6A4}
.ch .gr{stroke:#EFEBE3}.ch .ey{font-size:10px;fill:#9AA3A8;text-anchor:end}
.ch .ax{font-size:11.5px;fill:var(--mut);text-anchor:middle}.ch .ax.on{fill:var(--pet);font-weight:700}
.ch .vl{font-size:10.5px;fill:var(--pet);text-anchor:middle;font-weight:600}.ch .vl.neg,.ch .wv.neg{fill:var(--neg)}
.ch .ln{fill:none;stroke:var(--amb);stroke-width:2.4;stroke-linejoin:round}.ch .pt{fill:#fff;stroke:var(--amb);stroke-width:2.2}.ch .base{stroke:var(--pet)}
.wf .tt{fill:var(--pet)}.wf .up{fill:#4E9E7A}.wf .dn{fill:#C9685C}.wf .lig{stroke:#B9C0C3;stroke-dasharray:3 4}.wf .wv{font:500 17px var(--ser);fill:var(--pet);text-anchor:middle}
.leg{font-size:10.5px;color:var(--mut);margin-top:8px}.leg i{display:inline-block;width:10px;height:10px;border-radius:2px;margin:0 6px 0 16px;vertical-align:-1px}.leg i:first-child{margin-left:0}
.leg .q1{background:var(--pet2)}.leg .q2{background:#BFB6A4}.leg .q3{background:var(--amb);height:3px;vertical-align:3px}
.vazio{color:var(--mut);font-size:14px;padding:24mm 0;text-align:center;line-height:1.7}.vazio.sm{padding:0;text-align:left}.nota{font-size:9.5px;color:#8C969B;margin:8px 0 0}
[contenteditable]{cursor:text}[contenteditable]:focus{outline:1.5px dashed var(--pet2);outline-offset:2px}
@media print{body{background:#fff}.bar-top{display:none}.s{margin:0;box-shadow:none}.obs:empty{display:none}.t td.com:empty{background:none;border-left-color:var(--ln)}}
</style></head><body>
<div class="bar-top"><span>Escreva os comentários direto nas páginas e clique em Salvar PDF. Na janela de impressão, escolha “Salvar como PDF”. Os comentários saem no PDF, mas não ficam salvos no Saldovera.</span><button onclick="print()">Salvar PDF</button></div>
<section class="s capa"><svg class="arte" viewBox="0 0 1280 720" preserveAspectRatio="xMidYMid slice" aria-hidden="true"><defs><radialGradient id="g" cx="82%" cy="18%" r="75%"><stop offset="0" stop-color="#17647A"/><stop offset=".55" stop-color="#0A3440"/><stop offset="1" stop-color="#072730"/></radialGradient></defs><rect width="1280" height="720" fill="url(#g)"/>
${Array.from({ length: 9 }, (_, i) => `<circle cx="1090" cy="150" r="${90 + i * 62}" fill="none" stroke="#fff" stroke-opacity="${(0.11 - i * 0.01).toFixed(3)}"/>`).join('')}<circle cx="1090" cy="150" r="90" fill="none" stroke="#F2A541" stroke-opacity=".9" stroke-width="2" stroke-dasharray="141 424" transform="rotate(-90 1090 150)"/><circle cx="1090" cy="150" r="5" fill="#F2A541"/></svg>
<div class="in"><div class="selo">Book de Resultados</div><h1>${esc(empresa)}</h1><p class="mes">${esc(per)}</p>
<dl>${cnpj ? `<div><dt>CNPJ</dt><dd>${esc(cnpj)}</dd></div>` : ''}<div><dt>Recorte</dt><dd>${esc(filtro || 'Todos os centros de custo')}</dd></div><div><dt>Base</dt><dd>Balancete e Razão da Domínio</dd></div><div><dt>Emissão</dt><dd>${hoje}</dd></div></dl></div></section>
${corpo}
</body></html>`;
    const w = window.open('', '_blank'); if (!w) throw new Error('O navegador bloqueou a nova janela. Permita pop-ups para o Saldovera.');
    w.document.open(); w.document.write(html); w.document.close();
    return html;
  }
  window.CTBook = { abrir };
})();
