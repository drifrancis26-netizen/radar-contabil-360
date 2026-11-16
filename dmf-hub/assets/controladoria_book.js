/* Saldovera v3.0.147 — Book de Resultados: apresentação gerencial em PDF (16:9) com os números já carregados na
   Controladoria (Balancete = saldo; Balancete/Razão = movimento; Razão por centro de custo = gastos por centro).
   Nada é estimado: sem fonte aparece "—". Os comentários são escritos na prévia e saem no PDF (não ficam salvos). */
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
    const pc = (a, b) => integer(a) && integer(b) && b ? ((a - b) / Math.abs(b) * 100).toLocaleString('pt-BR', { maximumFractionDigits: 1 }) + '%' : '—';
    const dl = (a, b) => integer(a) && integer(b) ? a - b : null;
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
    const margem = m => { const a = rec(m), r = res(m); return a && r !== null ? (r / a * 100).toLocaleString('pt-BR', { maximumFractionDigits: 1 }) + '%' : '—'; };

    // grupos de 3º nível para a DRE
    const grupos = [...new Set(an.map(c => C(c).c.split('.').slice(0, 3).join('.')))].sort((a, b) => a.localeCompare(b, 'pt-BR', { numeric: true }));
    const gval = (m, g) => soma(m, c => c === g || c.startsWith(g + '.'));
    const linhaDre = (rot, f, cls) => { const a = f(M), b = P ? f(P) : null;
      return `<tr class="${cls || ''}"><th>${esc(rot)}</th><td>${Rs(b)}</td><td>${Rs(a)}</td><td class="${(dl(a, b) || 0) < 0 ? 'neg' : ''}">${Rs(dl(a, b))}</td><td>${pc(a, b)}</td><td>${Rs(acc(f))}</td></tr>`; };
    const dreRows = [
      ...grupos.filter(g => g[0] === '3').map(g => linhaDre(nomeGrupo(g), m => gval(m, g))), linhaDre('Receita líquida', rec, 'tot'),
      ...grupos.filter(g => g.startsWith('4.1')).map(g => linhaDre(nomeGrupo(g), m => { const v = gval(m, g); return v === null ? null : -v; })),
      linhaDre('Lucro bruto', m => { const a = rec(m), b = cus(m); return a === null && b === null ? null : (a || 0) - (b || 0); }, 'tot'),
      ...grupos.filter(g => g[0] === '4' && !g.startsWith('4.1')).map(g => linhaDre(nomeGrupo(g), m => { const v = gval(m, g); return v === null ? null : -v; })),
      linhaDre('Resultado do período', res, 'tot fim')].join('');

    // evolução mensal
    const serie = ms.map(m => ({ m, r: rec(m), g: (cus(m) || 0) + (des(m) || 0), s: res(m) }));
    const mx = Math.max(1, ...serie.flatMap(x => [Math.abs(x.r || 0), Math.abs(x.g || 0)])), W = 1100, H = 300, bw = Math.min(34, (W - 80) / serie.length / 2.6);
    const y0 = H - 40, sc = v => (v || 0) / mx * (H - 80);
    const evo = `<svg viewBox="0 0 ${W} ${H}" class="ch">${serie.map((x, i) => { const cx = 60 + (i + .5) * (W - 80) / serie.length;
      return `<rect x="${cx - bw - 2}" y="${y0 - sc(x.r)}" width="${bw}" height="${sc(x.r)}" class="b1"/><rect x="${cx + 2}" y="${y0 - sc(x.g)}" width="${bw}" height="${sc(x.g)}" class="b2"/>
        <text x="${cx}" y="${H - 18}" class="ax">${esc(nomeMes(x.m))}</text><text x="${cx}" y="${y0 - Math.max(sc(x.r), sc(x.g)) - 8}" class="vl ${(x.s || 0) < 0 ? 'neg' : ''}">${x.s === null ? '' : esc(curto(x.s))}</text>`; }).join('')}
      <line x1="40" x2="${W - 10}" y1="${y0}" y2="${y0}" class="base"/></svg>`;
    function curto(v) { const a = Math.abs(v) / 100, s = v < 0 ? '−' : ''; return s + (a >= 1e6 ? (a / 1e6).toLocaleString('pt-BR', { maximumFractionDigits: 2 }) + ' mi' : a >= 1e3 ? (a / 1e3).toLocaleString('pt-BR', { maximumFractionDigits: 0 }) + ' mil' : a.toLocaleString('pt-BR', { maximumFractionDigits: 0 })); }

    // centros de custo: gastos (grupo 4, D−C) por centro no mês, mês anterior e período
    const cc = D.base.cc, nomesCC = Object.fromEntries(((cc && cc.centros) || []).map(x => [x.cc, x.nome]));
    let ccHtml = '<p class="vazio">Sem Razão por centro de custo importado para o período. Importe o Razão da Domínio emitido com quebra por centro de custo.</p>';
    if (cc && cc.lanc && cc.lanc.length) {
      const t = {};
      for (const l of cc.lanc) { const m = l[0].slice(0, 7); if (m < ms[0] || m > M || (C(l[1]).c || '')[0] !== '4') continue;
        const o = t[l[5]] = t[l[5]] || { m: 0, p: 0, a: 0 }, v = l[2] === 0 ? l[3] : -l[3]; o.a += v; if (m === M) o.m += v; if (m === P) o.p += v; }
      const ls = Object.entries(t).sort((a, b) => b[1].a - a[1].a), tot = ls.reduce((s, [, o]) => s + o.a, 0), mxc = Math.max(1, ...ls.map(([, o]) => Math.abs(o.a)));
      const nm = k => k === 'sem' || k === '' ? 'Sem centro de custo' : (nomesCC[k] ? k + ' · ' + nomesCC[k] : k);
      ccHtml = `<table class="t"><thead><tr><th>Centro de custo</th><th>${esc(P ? nomeMes(P) : 'Anterior')}</th><th>${esc(nomeMes(M))}</th><th>Var. %</th><th>Período</th><th>Part.</th><th class="bar"></th></tr></thead><tbody>
        ${ls.slice(0, 14).map(([k, o]) => `<tr class="${k === 'sem' ? 'sem' : ''}"><th>${esc(nm(k))}</th><td>${R(o.p)}</td><td>${R(o.m)}</td><td>${P ? pc(o.m, o.p) : '—'}</td><td>${R(o.a)}</td><td>${tot ? (o.a / tot * 100).toLocaleString('pt-BR', { maximumFractionDigits: 1 }) + '%' : '—'}</td><td class="bar"><i style="width:${(Math.abs(o.a) / mxc * 100).toFixed(1)}%"></i></td></tr>`).join('')}
        <tr class="tot"><th>Total</th><td></td><td>${R(ls.reduce((s, [, o]) => s + o.m, 0))}</td><td></td><td>${R(tot)}</td><td>100%</td><td></td></tr></tbody></table>
        ${ls.length > 14 ? `<p class="nota">${ls.length - 14} centros menores fora do quadro.</p>` : ''}`;
    }
    const maiorCC = cc && cc.lanc && cc.lanc.length ? ccHtml.match(/<th>([^<]+)<\/th><td>/) : null;

    // variações significativas (mesma regra da aba Variações)
    let varRows = [], tops = [];
    if (window.CTEvolucao) {
      const md = window.CTEvolucao.model({ base: D.base, mov: D.mov, de: ms[0], ate: M, cc: D.cc, ccRot: D.ccRot }, { group: 'resultado', focus: M });
      const sig = md.rows.filter(r => r.change.delta !== null && Math.abs(r.change.delta) >= (o.mat || 1000000) && (r.change.state !== 'change' || Math.abs(r.change.pct) >= (o.pct || 10)));
      tops = sig.slice(0, 3); varRows = sig.slice(0, 10);
    }
    const varHtml = varRows.length ? `<table class="t var"><thead><tr><th>Conta</th><th>${esc(P ? nomeMes(P) : 'Anterior')}</th><th>${esc(nomeMes(M))}</th><th>Variação</th><th>%</th><th class="com">Comentário da controladoria</th></tr></thead><tbody>
      ${varRows.map(r => `<tr><th>${esc(r.name)}<small>${esc(r.code + ' · ' + r.classification)}</small></th><td>${R(r.previous)}</td><td>${R(r.current)}</td><td class="${r.change.delta < 0 ? 'neg' : ''}">${Rs(r.change.delta)}</td><td>${pc(r.current, r.previous)}</td><td class="com" contenteditable="true"></td></tr>`).join('')}</tbody></table>`
      : '<p class="vazio">Nenhuma conta de resultado acima da materialidade no mês.</p>';

    const kp = (k, a, b, fmt) => `<div class="kpi"><small>${k}</small><b>${fmt ? fmt(a) : R(a)}</b><span>${P ? 'vs ' + esc(nomeMes(P)) + ': ' + (fmt ? fmt(b) : R(b)) : ''}</span></div>`;
    const frases = tops.map(r => `<li><b>${esc(r.name)}</b>: ${r.change.delta > 0 ? 'aumento' : 'redução'} de R$ ${R(Math.abs(r.change.delta))} contra ${esc(nomeMes(P))} (${pc(r.current, r.previous)}).</li>`).join('');
    const per = nomeMes(ms[0]) + (ms.length > 1 ? ' a ' + nomeMes(M) : '');
    const hoje = new Date().toLocaleDateString('pt-BR');
    const rod = n => `<footer><span>${esc(empresa)} · ${esc(per)}${D.ccRot ? ' · ' + esc(D.ccRot) : ''}</span><span>Fonte: Balancete e Razão da Domínio · emitido em ${hoje}</span><span>${n}</span></footer>`;
    const slide = (n, eyebrow, titulo, corpo, coment) => `<section class="s"><header><small>${eyebrow}</small><h2>${titulo}</h2></header><div class="c">${corpo}</div>${coment ? '<div class="obs" contenteditable="true" data-ph="Comentário da controladoria (opcional)"></div>' : ''}${rod(n)}</section>`;
    const rM = res(M), rP = P ? res(P) : null;
    const tituloSum = rM === null ? 'Resumo do mês' : `Resultado de R$ ${R(rM)} em ${nomeMes(M)}` + (rP !== null && rP !== 0 ? `, ${rM >= rP ? 'acima' : 'abaixo'} de ${nomeMes(P)} (${pc(rM, rP)})` : '');

    const html = `<!doctype html><html lang="pt-BR"><head><meta charset="utf-8"><title>Book de Resultados · ${esc(empresa)} · ${esc(per)}</title><style>
@page{size:338.67mm 190.5mm;margin:0}
*{box-sizing:border-box}body{margin:0;background:#e9e7e2;font:13px/1.45 "Segoe UI",Inter,Arial,sans-serif;color:#1b2a33;-webkit-print-color-adjust:exact;print-color-adjust:exact}
.bar-top{position:sticky;top:0;z-index:5;display:flex;gap:12px;align-items:center;justify-content:space-between;padding:10px 24px;background:#10262f;color:#fff}
.bar-top button{background:#e8b04b;border:0;color:#10262f;font-weight:700;padding:9px 16px;border-radius:6px;cursor:pointer}
.bar-top span{font-size:12px;opacity:.8}
.s{position:relative;width:338.67mm;height:190.5mm;margin:18px auto;background:#fff;padding:16mm 18mm 18mm;overflow:hidden;page-break-after:always;break-after:page;box-shadow:0 4px 18px rgba(0,0,0,.12)}
.s header small{display:block;font-size:10.5px;letter-spacing:.16em;text-transform:uppercase;color:#0f5c63;font-weight:600}
.s header h2{font:400 27px/1.2 Georgia,"Times New Roman",serif;margin:6px 0 14px;max-width:85%;color:#10262f}
.s header{border-bottom:1px solid #d9d5cc;margin-bottom:12px}
footer{position:absolute;left:18mm;right:18mm;bottom:7mm;display:flex;justify-content:space-between;font-size:9.5px;color:#7a8389;border-top:1px solid #ebe8e1;padding-top:5px}
.capa{background:#10262f;color:#fff;display:flex;flex-direction:column;justify-content:flex-end}
.capa small{letter-spacing:.2em;text-transform:uppercase;color:#e8b04b;font-size:12px;font-weight:600}
.capa h1{font:400 50px/1.1 Georgia,serif;margin:10px 0 8px}.capa p{margin:4px 0;font-size:16px;opacity:.85}.capa .linha{width:90px;height:3px;background:#e8b04b;margin:22px 0}
.capa footer{color:#9fb0b8;border-color:#2a4450}
.kpis{display:grid;grid-template-columns:repeat(4,1fr);gap:12px;margin-bottom:16px}
.kpi{border:1px solid #e3dfd6;border-top:3px solid #0f5c63;padding:12px 14px;border-radius:4px}
.kpi small{display:block;font-size:10.5px;letter-spacing:.08em;text-transform:uppercase;color:#6b757b}.kpi b{display:block;font:400 25px/1.2 Georgia,serif;margin:6px 0 3px;font-variant-numeric:tabular-nums}.kpi span{font-size:11px;color:#6b757b}
ul.f{margin:0;padding-left:18px;font-size:14px;line-height:1.7}
.t{width:100%;border-collapse:collapse;font-size:11.5px;font-variant-numeric:tabular-nums}
.t th,.t td{padding:5px 8px;border-bottom:1px solid #eeebe4;text-align:right;white-space:nowrap}
.t th:first-child{text-align:left;font-weight:400;white-space:normal}.t thead th{font-size:9.5px;letter-spacing:.08em;text-transform:uppercase;color:#6b757b;border-bottom:1.5px solid #10262f;font-weight:600}
.t tr.tot th,.t tr.tot td{font-weight:700;background:#f5f3ee}.t tr.fim th,.t tr.fim td{border-top:1.5px solid #10262f;border-bottom:1.5px solid #10262f}
.t small{display:block;color:#8a9298;font-size:9.5px}.t tr.sem th{color:#8a6d2b}
.neg{color:#a3392f}.t td.bar{width:22%}.t td.bar i{display:block;height:9px;background:#0f5c63;border-radius:2px}
.t td.com,.t th.com{width:30%;text-align:left;white-space:normal;color:#10262f}.t td.com{background:#fbfaf7;border-left:1px solid #eeebe4}
.var td,.var th{padding:6px 8px}
.obs{position:absolute;left:18mm;right:18mm;bottom:15mm;min-height:22px;font-size:12px;color:#10262f;border-left:3px solid #e8b04b;padding:4px 10px;background:#fbfaf7}
.obs:empty:before{content:attr(data-ph);color:#a8adb0}
.ch{width:100%;height:auto}.ch .b1{fill:#0f5c63}.ch .b2{fill:#c9c3b6}.ch .ax{font-size:12px;fill:#6b757b;text-anchor:middle}.ch .vl{font-size:12px;fill:#10262f;text-anchor:middle;font-weight:600}.ch .vl.neg{fill:#a3392f}.ch .base{stroke:#10262f}
.leg{font-size:11px;color:#6b757b;margin-top:4px}.leg i{display:inline-block;width:10px;height:10px;margin:0 5px 0 14px;vertical-align:-1px}
.vazio{color:#6b757b;font-size:14px;padding:30px 0}.nota{font-size:10px;color:#8a9298;margin:6px 0 0}
[contenteditable]:focus{outline:1px dashed #0f5c63}
@media print{body{background:#fff}.bar-top{display:none}.s{margin:0;box-shadow:none}.obs:empty,.obs:empty:before{display:none}}
</style></head><body>
<div class="bar-top"><span>Escreva os comentários direto nas páginas (campos tracejados) e clique em Salvar PDF. Na janela de impressão, escolha "Salvar como PDF". Os comentários não ficam salvos.</span><button onclick="print()">Salvar PDF</button></div>
<section class="s capa"><small>Book de Resultados</small><h1>${esc(empresa)}</h1><p>${cnpj ? 'CNPJ ' + esc(cnpj) + ' · ' : ''}${esc(per)}</p><p>${esc(D.ccRot || 'Todos os centros de custo')}</p><div class="linha"></div><p style="font-size:13px">Relatório gerencial elaborado a partir do Balancete e do Razão da Domínio · ${hoje}</p>${rod(1)}</section>
${slide(2, 'Sumário executivo · ' + esc(nomeMes(M)), esc(tituloSum), `<div class="kpis">${kp('Receita líquida', rec(M), P ? rec(P) : null)}${kp('Resultado', rM, rP, Rs)}${kp('Margem', M, P, m => m ? margem(m) : '—')}${kp('Caixa e equivalentes', caixa(M), P ? caixa(P) : null)}</div>
  <p style="margin:0 0 6px;font-weight:600">O que mais mudou no resultado</p>${frases ? `<ul class="f">${frases}</ul>` : '<p class="vazio">Nenhuma variação acima da materialidade.</p>'}`, true)}
${slide(3, 'Demonstração do resultado', 'DRE gerencial · ' + esc(nomeMes(M)), `<table class="t"><thead><tr><th>R$</th><th>${esc(P ? nomeMes(P) : '')}</th><th>${esc(nomeMes(M))}</th><th>Variação</th><th>%</th><th>Acumulado ${esc(per)}</th></tr></thead><tbody>${dreRows}</tbody></table><p class="nota">Valores entre parênteses são negativos. Custos são o grupo 4.1; demais contas do grupo 4 entram como despesas.</p>`, true)}
${slide(4, 'Evolução mensal', 'Receitas, custos e despesas · ' + esc(per), evo + '<div class="leg"><i style="background:#0f5c63"></i>Receita líquida<i style="background:#c9c3b6"></i>Custos e despesas<i style="background:none"></i>valor acima das barras = resultado do mês</div>', true)}
${slide(5, 'Gastos por centro de custo', 'Custos e despesas por centro de custo' + (maiorCC ? ' · maior: ' + maiorCC[1] : ''), ccHtml + '<p class="nota">Contas do grupo 4, débito − crédito, pelo Razão por centro de custo (com os ajustes feitos na Controladoria).</p>', true)}
${slide(6, 'Variações significativas · ' + esc(nomeMes(M)), 'O que explicar', varHtml + `<p class="nota">Critério: variação contra ${esc(P ? nomeMes(P) : 'o mês anterior')} ≥ R$ ${money(o.mat || 1000000)} e ≥ ${o.pct || 10}%. A direção da variação não indica erro.</p>`)}
</body></html>`;
    const w = window.open('', '_blank'); if (!w) throw new Error('O navegador bloqueou a nova janela. Permita pop-ups para o Saldovera.');
    w.document.open(); w.document.write(html); w.document.close();
    return html;
  }
  window.CTBook = { abrir };
})();
