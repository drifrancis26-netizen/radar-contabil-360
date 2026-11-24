/* Saldovera — Controladoria com base só no sistema contábil (v3.0.105): Balancete (saldos) + Razão (lançamentos).
   Painel, Resultado, Lançamentos, Conferência e Fontes saem daqui; a aba Balancete continua em controladoria.js.
   Nada de MV, XML, extratos ou folha: só o que está no Razão e nos balancetes importados. Só leitura. */
(function () {
  'use strict';
  window.CTDom = function (x) {
    const { api, A, esc, money, curto, nomeMes, dataBr, baixar, toast, $ } = x;
    const D = { base: null, cc: '', de: '', ate: '', nivel: 3, busca: '', lq: { busca: '', grupo: '', lado: '', por: 'conta' }, fechados: new Set() };
    const pct = (v, t) => t ? (v / t * 100).toLocaleString('pt-BR', { maximumFractionDigits: 1 }) + '%' : '';
    const plur = (n, s, p) => `${Number(n).toLocaleString('pt-BR')} ${n === 1 ? s : p}`;
    const quando = t => { const d = new Date(t); return isNaN(d) ? '' : d.toLocaleString('pt-BR', { day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit' }); };

    /* ---------- base ---------- */
    async function carregar() {
      D.base = await api(A() + '/dominio');
      const b = D.base; if (!b.ativo) return b;
      if (!b.meses.includes(D.de)) D.de = b.meses[0] || '';
      if (!b.meses.includes(D.ate)) D.ate = b.meses[b.meses.length - 1] || '';
      prepara(); return b;
    }
    const C = c => D.base.contas[c] || { c: '', n: '', a: 1 };
    const tipo = c => (C(c).c || '')[0];
    function prepara() {
      const b = D.base;
      D.mov = {};                       // mes -> conta -> [anterior, débito, crédito, atual] (balancete; sem balancete, soma do Razão)
      for (const m of b.meses) {
        const o = D.mov[m] = {};
        if (b.balancetes[m]) for (const l of b.balancetes[m].linhas) o[l[0]] = [l[1], l[2], l[3], l[4]];
        else for (const l of b.razao.lanc) if (l[0].slice(0, 7) === m) { const a = o[l[1]] = o[l[1]] || [null, 0, 0, null]; a[1 + l[2]] += l[3]; }
      }
      D.classeDe = {}; for (const [k, v] of Object.entries(b.contas)) if (!v.a && v.c) D.classeDe[v.c] = k;
      // v3.0.114/v3.0.140: com filtro de centro de custo (só estes / todos exceto estes), as contas de resultado vêm dos
      // lançamentos com CC. O que o Balancete tem e o arquivo de CC não tem (resíduo) conta como "sem centro de custo".
      D.ccLanc = null;
      const passa = ccPassa();
      if (passa && b.cc) {
        const res = c => /^[34]/.test(C(c).c || ''), all = {}, sel = {}, semOk = passa('sem');
        D.ccLanc = [];
        for (const l of b.cc.lanc) {
          const m = l[0].slice(0, 7), am = all[m] = all[m] || {}, a = am[l[1]] = am[l[1]] || [0, 0]; a[l[2]] += l[3];
          if (!passa(l[5])) continue;
          const sm = sel[m] = sel[m] || {}, x = sm[l[1]] = sm[l[1]] || [0, 0]; x[l[2]] += l[3];
          D.ccLanc.push([l[0], l[1], l[2], l[3], l[4], 'CC ' + l[5]]);
        }
        for (const m of b.meses) {
          const o = D.mov[m];
          for (const c of Object.keys(o)) if (res(c)) {
            const bal = o[c], a = (all[m] || {})[c] || [0, 0], x = (sel[m] || {})[c] || [0, 0];
            o[c] = [null, x[0] + (semOk ? bal[1] - a[0] : 0), x[1] + (semOk ? bal[2] - a[1] : 0), null];
          }
          for (const [c, x] of Object.entries(sel[m] || {})) if (!o[c]) o[c] = [null, x[0], x[1], null];
        }
      }
    }
    function ccPassa() { const f = D.cc; if (!f || !f.centros || !f.centros.length) return null; const s = new Set(f.centros); return f.modo === 'exceto' ? k => !s.has(k) : k => s.has(k); }
    function setCC(f, rotulo) { D.cc = f && f.centros && f.centros.length ? f : null; D.ccRot = D.cc ? (rotulo || '') : ''; prepara(); }
    const meses = () => D.base.meses.filter(m => m >= D.de && m <= D.ate);
    const lancs = () => (D.ccLanc ? D.base.razao.lanc.filter(l => !/^[34]/.test(C(l[1]).c || '')).concat(D.ccLanc) : D.base.razao.lanc)
      .filter(l => l[0].slice(0, 7) >= D.de && l[0].slice(0, 7) <= D.ate);
    const dc = (c, m) => { const a = (D.mov[m] || {})[c]; return a ? a[1] - a[2] : 0; };
    const resultadoDe = (c, m) => tipo(c) === '3' ? -dc(c, m) : dc(c, m);      // receita: crédito − débito; despesa: débito − crédito
    const contasTipo = t => Object.keys(D.base.contas).filter(c => C(c).a && tipo(c) === t);
    const totalTipo = (t, ms) => contasTipo(t).reduce((s, c) => s + ms.reduce((q, m) => q + resultadoDe(c, m), 0), 0);
    const grupoDe = (c, nivel) => { const p = (C(c).c || '').split('.'); for (let i = Math.min(nivel, p.length - 1); i >= 1; i--) { const k = p.slice(0, i).join('.'); if (D.classeDe[k]) return k; } return p[0]; };
    const nomeClasse = k => D.classeDe[k] ? C(D.classeDe[k]).n : k;
    /* natureza gerencial (CAPEX × OPEX…): no Razão não há centro de custo, então valem as regras por conta */
    const casa = (v, c) => { const k = C(c).c; return v && (c === v || k === v || k.startsWith(v + '.')); };
    function natureza(c) {
      const n = D.base.natureza; if (!n || !n.naturezas) return null;
      const dentro = (n.escopo || []).some(e => casa(e, c)) || (n.regras || []).some(r => r.tipo === 'conta' && casa(r.valor, c));
      if (!dentro) return null;
      const r = (n.regras || []).find(r => r.tipo === 'conta' && casa(r.valor, c));
      return r ? r.natureza : n.padrao;
    }
    function alertas() {
      const cf = D.base.conferencia; let n = 0;
      for (const m of meses()) { const x = cf.meses[m] || {};
        if (x.balancete && !x.balancete.fecha) n++;
        if (x.razao_x_balancete && x.razao_x_balancete.quantidade) n++;
        if (x.repetidos && x.repetidos.quantidade) n++;
        if (x.sem_outro_lado && x.sem_outro_lado.quantidade) n++; }
      if (cf.soltas.length) n++;
      return n;
    }
    const semBase = () => `<div class="ct-vazio"><h2>Importe o Balancete e o Razão do sistema contábil</h2><p>A Controladoria usa só o <b>Balancete</b> (saldos) e o <b>Razão</b> (lançamentos) do sistema contábil. Importe o balancete em <b>Radar 360 › Balancete</b> e o Razão na tela <b>Razão</b>.</p><a class="btn primary" href="/radar?c=${encodeURIComponent(x.cid())}">Ir para o Radar 360</a> <a class="btn ghost" href="/razao?c=${encodeURIComponent(x.cid())}">Ir para o Razão</a></div>`;

    /* ---------- lançamentos de um recorte (diálogo) ---------- */
    function abrirLancs(titulo, sub, ls) {
      const ord = [...ls].sort((a, b) => a[0] < b[0] ? -1 : a[0] > b[0] ? 1 : b[3] - a[3]), LIM = 500;
      const td = ls.reduce((s, l) => s + (l[2] === 0 ? l[3] : 0), 0), tc = ls.reduce((s, l) => s + (l[2] === 1 ? l[3] : 0), 0);
      const vez = {}; for (const l of ls) { const k = l.slice(0, 5).join('|'); vez[k] = (vez[k] || 0) + 1; }
      const temNf = h => /\b(NFS-?e|NF-?e|NFe|NF|CT-?e)\s*\d/i.test(h);
      $('detTit').textContent = titulo; $('detSub').textContent = sub || '';
      $('detCorpo').innerHTML = ls.length ? `<table class="ct-t ct-det"><thead><tr><th>Data</th><th>Conta</th><th>Histórico</th><th>Contrapartida</th><th class="v">Débito</th><th class="v">Crédito</th></tr></thead><tbody>
        ${ord.slice(0, LIM).map((l, i) => { const rep = vez[l.slice(0, 5).join('|')] > 1; return `<tr${rep ? ' class="bd-rep"' : ''}><td>${dataBr(l[0])}</td><td><b class="num">${esc(l[1])}</b> <small class="muted">${esc(C(l[1]).n)}</small></td>
          <td class="small">${rep ? '<b class="bd-reptag">repetido</b> ' : ''}${esc(l[4])}${temNf(l[4]) ? ` <button type="button" class="btn link bd-nf" data-nf="${i}" aria-expanded="false">produtos</button>` : ''}</td>
          <td class="small">${l[5] ? `<span class="num">${esc(l[5])}</span> <span class="muted">${esc(C(l[5]).n)}</span>` : '<span class="muted">vários (lote)</span>'}</td>
          <td class="v num">${l[2] === 0 ? money(l[3]) : ''}</td><td class="v num">${l[2] === 1 ? money(l[3]) : ''}</td></tr>`; }).join('')}</tbody></table>`
        : '<p class="muted">Nenhum lançamento do Razão neste recorte. Se a conta tem movimento no balancete, o Razão importado não cobre esta conta ou este período.</p>';
      $('detTot').textContent = `${plur(ls.length, 'lançamento', 'lançamentos')} · débitos ${money(td)} · créditos ${money(tc)} · líquido ${money(td - tc)}` + (ls.length > LIM ? ` · mostrando os ${LIM} primeiros (o CSV traz todos)` : '');
      $('detCsv').onclick = () => baixar(titulo.replace(/[^\w À-ÿ-]+/g, ' ').trim().slice(0, 60) + '.csv', [['Data', 'Conta', 'Nome da conta', 'Histórico', 'Contrapartida', 'Débito', 'Crédito'],
        ...ord.map(l => [dataBr(l[0]), l[1], C(l[1]).n, l[4], l[5], l[2] === 0 ? (l[3] / 100).toFixed(2).replace('.', ',') : '', l[2] === 1 ? (l[3] / 100).toFixed(2).replace('.', ',') : ''])]);
      $('detCorpo').querySelectorAll('[data-nf]').forEach(b => b.onclick = () => produtos(b, ord[+b.dataset.nf]));
      $('dlgDet').showModal();
    }
    async function produtos(b, l) {
      const tr = b.closest('tr'), prox = tr.nextElementSibling;
      if (prox && prox.classList.contains('bd-nfrow')) { prox.remove(); b.setAttribute('aria-expanded', 'false'); return; }
      const nova = document.createElement('tr'); nova.className = 'bd-nfrow'; nova.innerHTML = '<td colspan="6" class="small muted">buscando a nota…</td>'; tr.after(nova); b.setAttribute('aria-expanded', 'true');
      try {
        const n = await api(A() + '/nota-do-lancamento?historico=' + encodeURIComponent(l[4]) + '&valor=' + (l[3] / 100).toFixed(2) + '&data=' + l[0]);
        const td = nova.firstElementChild; td.classList.remove('muted');
        td.innerHTML = !n.achada ? `Nota ${esc(n.numero)} não encontrada nos XML nem nas Entradas de Produtos do MV importadas${n.ambigua ? ` (${n.ambigua} notas com esse número)` : ''}.`
          : `<div class="bd-nf"><b>${esc(n.modelo)} ${esc(n.numero)}</b> · ${esc(n.fornecedor)} · ${dataBr(n.emissao)}${n.origem === 'mv' ? ' (entrada no MV)' : ''} · total ${money(Math.round(Number(n.total) * 100))}${n.origem === 'mv' ? ' <span class="ct-selo">itens do MV</span>' : ''}${n.da_principal ? ' <span class="ct-selo" title="Documento importado na visão principal da empresa">da visão principal</span>' : ''}
            ${n.itens.length ? `<table class="ct-t ct-det"><thead><tr><th>Produto</th><th>NCM</th><th class="v">Qtd.</th><th class="v">Unitário</th><th class="v">Valor</th></tr></thead><tbody>${n.itens.map(i => `<tr><td>${esc(i.produto)}</td><td>${esc(i.ncm)}</td><td class="v num">${Number(i.quantidade || 0).toLocaleString('pt-BR')} ${esc(i.unidade)}</td><td class="v num">${money(Math.round(Number(i.unitario || 0) * 100))}</td><td class="v num">${money(Math.round(Number(i.valor || 0) * 100))}</td></tr>`).join('')}</tbody></table>` : `<p>${esc(n.descricao || 'Nota de serviço: sem itens de produto.')}</p>`}</div>`;
      } catch (e) { nova.firstElementChild.textContent = e.message; }
    }
    const lancsDe = pred => lancs().filter(pred);
    const sobClasse = k => l => { const c = C(l[1]).c; return c === k || c.startsWith(k + '.'); };

    /* ---------- Painel ---------- */
    function barras(titulo, sub, itens, attr, vazio) {
      itens = itens.filter(i => i[1]).sort((a, b) => Math.abs(b[1]) - Math.abs(a[1]));
      if (!itens.length) return `<section class="ct-card"><header><div><h3>${esc(titulo)}</h3><small>${esc(vazio || 'sem valores no período')}</small></div></header></section>`;
      const total = itens.reduce((s, i) => s + i[1], 0), TOP = 9, resto = itens.slice(TOP), max = Math.max(1, ...itens.map(i => Math.abs(i[1])));
      const lin = (i, outros) => `<li ${outros ? '' : `data-${attr}="${esc(i[0])}"`} tabindex="${outros ? -1 : 0}" title="${esc(i[2])}: ${money(i[1])} · ${pct(i[1], total)} do total">
        <span class="b-n">${esc(outros ? `Outros (${resto.length})` : i[2])}</span><span class="b-t"><i style="width:${Math.max(1, Math.abs(i[1]) / max * 100)}%"${outros ? ' class="o"' : ''}></i></span><span class="b-v num">${curto(i[1])}</span><span class="b-p num">${pct(i[1], total).replace(/,\d%/, '%')}</span></li>`;
      return `<section class="ct-card"><header><div><h3>${esc(titulo)}</h3><small>${esc(sub)} · total ${money(total)}</small></div></header>
        <ul class="ct-bars cd-bars">${itens.slice(0, TOP).map(i => lin(i)).join('')}${resto.length ? lin(['', resto.reduce((s, i) => s + i[1], 0), ''], true) : ''}</ul></section>`;
    }
    function variacao(atual, antes, inverso) {
      if (antes == null) return '<span class="ct-dl nd">primeiro mês da base</span>';
      const d = atual - antes; if (!d) return '<span class="ct-dl nd">= igual ao mês anterior</span>';
      const p = antes ? Math.abs(d / antes * 100) : null, sobe = d > 0;
      return `<span class="ct-dl ${sobe === !!inverso ? 'ruim' : 'bom'}" title="mês anterior: ${money(antes)}">${sobe ? '▲' : '▼'} ${curto(Math.abs(d))}${p != null ? ` (${p.toLocaleString('pt-BR', { maximumFractionDigits: 1 })}%)` : ''}</span>`;
    }
    function painel() {
      const b = D.base; if (!b.meses.length) return semBase();
      const ms = meses(), ult = ms[ms.length - 1], ant = b.meses[b.meses.indexOf(ult) - 1] || null, per = ms.length > 1 ? `${nomeMes(ms[0])} a ${nomeMes(ult)}` : nomeMes(ult);
      const rec = m => totalTipo('3', [m]), desp = m => totalTipo('4', [m]);
      const nat = {}; for (const c of Object.keys(b.contas)) { if (!C(c).a) continue; const n = natureza(c); if (!n) continue; const v = ms.reduce((s, m) => s + dc(c, m), 0); if (v) nat[n] = (nat[n] || 0) + v; }
      const saldoFim = pred => Object.keys(b.contas).filter(c => C(c).a && pred(C(c))).reduce((s, c) => s + (((D.mov[ult] || {})[c] || [])[3] || 0), 0);
      const saldoAnt = (pred, m) => m && b.balancetes[m] ? Object.keys(b.contas).filter(c => C(c).a && pred(C(c))).reduce((s, c) => s + (((D.mov[m] || {})[c] || [])[3] || 0), 0) : null;
      const temBal = !!b.balancetes[ult];
      const kp = (nome, v, d, sub, ir) => `<article class="ct-kpi"><small>${esc(nome)}</small><b class="num${v < 0 ? ' neg' : ''}">${money(v)}</b><div class="k-l">${d}</div><footer><span>${sub}</span>${ir ? `<button type="button" class="btn link" data-ir="${ir}">Abrir</button>` : ''}</footer></article>`;
      const tr = totalTipo('3', ms), tdp = totalTipo('4', ms), n = alertas();
      const outras = (b.natureza.naturezas || []).filter(k => k !== b.natureza.padrao);
      const cards = [
        kp('Receitas', tr, variacao(rec(ult), ant ? rec(ant) : null), `${per} · ${nomeMes(ult)}: ${curto(rec(ult))}`, 'resultado'),
        kp('Custos e despesas', tdp, variacao(desp(ult), ant ? desp(ant) : null, true), `${per} · ${nomeMes(ult)}: ${curto(desp(ult))}`, 'resultado'),
        kp('Resultado', tr - tdp, variacao(rec(ult) - desp(ult), ant ? rec(ant) - desp(ant) : null), 'receitas − custos e despesas', 'resultado'),
        ...outras.map(k => kp(k, nat[k] || 0, `<span class="ct-dl nd">${pct(nat[k] || 0, Object.values(nat).reduce((s, v) => s + v, 0)) || '0%'} do gasto classificado</span>`, `${esc(b.natureza.padrao)}: ${curto(nat[b.natureza.padrao] || 0)}`, 'balancete')),
        temBal ? kp('Caixa, bancos e aplicações', saldoFim(v => v.d), variacao(saldoFim(v => v.d), saldoAnt(v => v.d, ant)), `saldo em ${dataBr(b.balancetes[ult].fim)}`, '') : '',
        temBal ? kp('Fornecedores a pagar', -saldoFim(v => v.f), variacao(-saldoFim(v => v.f), saldoAnt(v => v.f, ant) == null ? null : -saldoAnt(v => v.f, ant), true), `saldo em ${dataBr(b.balancetes[ult].fim)}`, '') : '',
      ].join('');
      /* evolução por grupo de resultado (2º nível do plano) */
      const grupos = {}; for (const t of ['3', '4']) for (const c of contasTipo(t)) { const g = grupoDe(c, 2); const o = grupos[g] = grupos[g] || { t, m: {} }; for (const m of ms) o.m[m] = (o.m[m] || 0) + resultadoDe(c, m); }
      const gs = Object.entries(grupos).filter(([, o]) => ms.some(m => o.m[m])).sort((a, b) => a[0] < b[0] ? -1 : 1);
      const linhaG = ([k, o]) => { const tot = ms.reduce((s, m) => s + (o.m[m] || 0), 0); return `<tr data-grp="${esc(k)}" tabindex="0"><th><span class="num muted">${esc(k)}</span> ${esc(nomeClasse(k))}</th>${ms.map(m => `<td class="v num">${o.m[m] ? money(o.m[m]) : '<span class="z">—</span>'}</td>`).join('')}<td class="v num tot">${money(tot)}</td><td class="v num muted">${pct(tot, o.t === '3' ? tr : tdp)}</td></tr>`; };
      const evol = `<section class="ct-card wide"><header><div><h3>Resultado por grupo</h3><small>movimento do balancete em cada mês · clique num grupo para ver os lançamentos</small></div><button type="button" class="btn link" data-ir="resultado">Resultado completo →</button></header>
        <div class="ct-scroll"><table class="ct-t cd-evol"><thead><tr><th>Grupo</th>${ms.map(m => `<th class="v">${nomeMes(m)}</th>`).join('')}<th class="v">Período</th><th class="v">%</th></tr></thead><tbody>
        ${gs.filter(g => g[1].t === '3').map(linhaG).join('')}<tr class="grp"><th>Receitas</th>${ms.map(m => `<td class="v num">${money(rec(m))}</td>`).join('')}<td class="v num">${money(tr)}</td><td></td></tr>
        ${gs.filter(g => g[1].t === '4').map(linhaG).join('')}<tr class="grp"><th>Custos e despesas</th>${ms.map(m => `<td class="v num">${money(desp(m))}</td>`).join('')}<td class="v num">${money(tdp)}</td><td></td></tr>
        </tbody><tfoot><tr><th>Resultado</th>${ms.map(m => `<td class="v num${rec(m) - desp(m) < 0 ? ' neg' : ''}">${money(rec(m) - desp(m))}</td>`).join('')}<td class="v num${tr - tdp < 0 ? ' neg' : ''}">${money(tr - tdp)}</td><td></td></tr></tfoot></table></div></section>`;
      const despesas = contasTipo('4').map(c => [c, ms.reduce((s, m) => s + resultadoDe(c, m), 0), `${C(c).n}`]);
      const ls = lancs(), forn = {}; for (const l of ls) if (l[2] === 1 && C(l[1]).f) forn[l[1]] = (forn[l[1]] || 0) + l[3];
      const natB = Object.entries(nat).map(([k, v]) => [k, v, k]);
      const disp = Object.keys(b.contas).filter(c => C(c).a && C(c).d && ms.some(m => (D.mov[m] || {})[c]));
      const caixa = disp.length ? `<section class="ct-card"><header><div><h3>Caixa, bancos e aplicações</h3><small>${per} · saldos do balancete</small></div></header>
        <div class="ct-scroll"><table class="ct-t cd-cx"><thead><tr><th>Conta</th><th class="v">Saldo inicial</th><th class="v">Entradas</th><th class="v">Saídas</th><th class="v">Saldo final</th></tr></thead><tbody>
        ${disp.map(c => { const a = (D.mov[ms[0]] || {})[c] || [0, 0, 0, 0], f = (D.mov[ult] || {})[c] || [0, 0, 0, 0], e = ms.reduce((s, m) => s + (((D.mov[m] || {})[c] || [])[1] || 0), 0), sd = ms.reduce((s, m) => s + (((D.mov[m] || {})[c] || [])[2] || 0), 0);
          return `<tr data-conta="${esc(c)}" tabindex="0"><th>${esc(C(c).n)} <small class="muted num">${esc(c)}</small></th><td class="v num">${money(a[0] || 0)}</td><td class="v num">${money(e)}</td><td class="v num">${money(sd)}</td><td class="v num tot">${money(f[3] || 0)}</td></tr>`; }).join('')}</tbody></table></div></section>` : '';
      const maior = gs.filter(g => g[1].t === '4').map(([k, o]) => [k, ms.reduce((s, m) => s + (o.m[m] || 0), 0)]).sort((a, b) => b[1] - a[1])[0];
      const leitura = `<section class="ct-leitura" aria-label="Leitura do período"><span class="ct-l-k">${esc(per)} · Balancete e Razão do sistema contábil</span>
        <p class="ct-l-t">Custos e despesas de <b>${money(tdp)}</b>${tr ? ` para receitas de <b>${money(tr)}</b>` : ', ainda sem receita lançada'}${maior ? `; o maior grupo é <b>${esc(nomeClasse(maior[0]))}</b>, com ${pct(maior[1], tdp)}` : ''}.</p>
        ${n ? `<button type="button" class="cd-pill warn" data-ir="conferencia">⚠ ${plur(n, 'ponto de conferência', 'pontos de conferência')} nos dados — ver</button>` : '<span class="cd-pill ok">✓ Balancete e Razão conferem</span>'}</section>`;
      return `${leitura}${evolucao ? '<p><button type="button" class="btn ghost small" data-ir="evolucao">Análise de variações →</button></p>' : ''}<div class="ct-kpis">${cards}</div><div class="ct-grid">${evol}
        ${barras('Maiores despesas', `contas de custo e despesa · ${per}`, despesas, 'conta')}
        ${barras('Maiores fornecedores', `notas lançadas a crédito do fornecedor · ${per}`, Object.entries(forn).map(([c, v]) => [c, v, C(c).n.replace(/\s*\[MV \d+\]/, '')]), 'forn', 'sem lançamentos em contas de fornecedor no Razão')}
        ${natB.length ? barras(`Natureza do gasto: ${(b.natureza.naturezas || []).join(' × ')}`, `regras por conta (ajuste na aba Balancete › Regras) · ${per}`, natB, 'nat') : ''}
        ${caixa}</div>`;
    }

    /* ---------- Resultado (DRE gerencial pela estrutura do plano) ---------- */
    function arvore() {
      const ms = meses(), nos = {};
      const no = k => nos[k] = nos[k] || { k, nome: nomeClasse(k), nivel: k.split('.').length, m: {}, filhos: new Set(), an: false };
      for (const t of ['3', '4']) for (const c of contasTipo(t)) {
        const vals = ms.map(m => resultadoDe(c, m)); if (!vals.some(v => v)) continue;
        const cl = C(c).c, folha = nos['#' + c] = { k: cl, conta: c, nome: C(c).n, nivel: cl.split('.').length, m: {}, an: true };
        ms.forEach((m, i) => { folha.m[m] = vals[i]; });
        const p = cl.split('.'); let filho = '#' + c;
        for (let i = p.length - 1; i >= 1; i--) { const k = p.slice(0, i).join('.'); if (!D.classeDe[k] && i > 1) continue; const g = no(k); g.filhos.add(filho); ms.forEach((m, j) => { g.m[m] = (g.m[m] || 0) + vals[j]; }); filho = k; }
      }
      return nos;
    }
    function resultado() {
      const b = D.base; if (!b.meses.length) return semBase();
      const ms = meses(), nos = arvore(), q = D.busca.trim().toLowerCase();
      const tr = totalTipo('3', ms), tdp = totalTipo('4', ms);
      const linhas = [];
      const anda = (k, visivel) => { const n = nos[k]; if (!n) return;
        const bate = !q || `${n.conta || ''} ${n.k} ${n.nome}`.toLowerCase().includes(q);
        const fechado = !n.an && (D.fechados.has(k) || (n.nivel >= D.nivel && !D.fechados.has('+' + k)));
        if (visivel && (n.an ? bate : true)) linhas.push([n, fechado]);
        if (!n.an) [...n.filhos].sort((a, c) => (nos[a].k + (nos[a].an ? '~' : '')) < (nos[c].k + (nos[c].an ? '~' : '')) ? -1 : 1).forEach(f => anda(f, visivel && (!fechado || !!q))); };
      ['3', '4'].forEach(r => anda(r, true));
      const vis = q ? linhas.filter(([n]) => n.an || [...linhas].some(([o]) => o.an && o.k.startsWith(n.k + '.'))) : linhas;
      const min = 1;
      const corpo = vis.map(([n, fechado]) => { const tot = ms.reduce((s, m) => s + (n.m[m] || 0), 0), base = n.k[0] === '3' ? tr : tdp;
        return `<tr class="${n.an ? 'an' : 'sint n' + Math.min(n.nivel, 4)}" ${n.an ? `data-conta="${esc(n.conta)}"` : `data-no="${esc(n.k)}"`} tabindex="0">
          <td style="padding-left:${10 + (n.nivel - min) * 16}px">${n.an ? '' : `<span class="cd-seta" aria-hidden="true">${fechado ? '▸' : '▾'}</span>`}<span class="num muted">${esc(n.k)}</span> ${esc(n.nome)}${n.an ? ` <small class="muted num">${esc(n.conta)}</small>` : ''}</td>
          ${ms.map(m => `<td class="v num${(n.m[m] || 0) < 0 ? ' neg' : ''}">${n.m[m] ? money(n.m[m]) : '<span class="z">—</span>'}</td>`).join('')}<td class="v num tot${tot < 0 ? ' neg' : ''}">${money(tot)}</td><td class="v num muted">${pct(tot, base)}</td></tr>`; }).join('');
      return `<div class="ct-barra"><input type="search" id="cdBusca" placeholder="Buscar conta, classificação ou nome" value="${esc(D.busca)}" aria-label="Buscar conta">
          <div class="bd-seg" role="group" aria-label="Nível de detalhe">${[[2, 'Grupos'], [3, 'Subgrupos'], [4, 'Detalhe'], [9, 'Contas']].map(([v, t]) => `<button type="button" data-nivel="${v}" aria-pressed="${D.nivel === v}">${t}</button>`).join('')}</div>
          <span class="esp"></span><button type="button" class="btn ghost small" id="cdCsv">Baixar CSV</button></div>
        <div class="bd-kpis"><div><small>Receitas</small><b class="num">${money(tr)}</b></div><div><small>Custos e despesas</small><b class="num">${money(tdp)}</b></div><div><small>Resultado</small><b class="num${tr - tdp < 0 ? ' neg' : ''}">${money(tr - tdp)}</b></div>
          <div><small>Base</small><b class="cd-base">${D.cc ? `Centro de custo: ${esc(D.ccRot)}` : `Balancete${ms.some(m => !b.balancetes[m]) ? ' / Razão' : ''}`}</b><span class="muted small">${ms.map(nomeMes).join(' · ')}</span></div></div>
        <div class="ct-scroll cd-dre"><table class="ct-t"><thead><tr><th>Conta</th>${ms.map(m => `<th class="v">${nomeMes(m)}</th>`).join('')}<th class="v">Período</th><th class="v" title="Participação no total de receitas ou de custos e despesas">%</th></tr></thead>
        <tbody>${corpo || `<tr><td colspan="${ms.length + 3}" class="muted">Nenhuma conta de resultado com movimento${q ? ' para esta busca' : ''}.</td></tr>`}</tbody>
        <tfoot><tr><th>Resultado do período</th>${ms.map(m => { const v = totalTipo('3', [m]) - totalTipo('4', [m]); return `<td class="v num${v < 0 ? ' neg' : ''}">${money(v)}</td>`; }).join('')}<td class="v num${tr - tdp < 0 ? ' neg' : ''}">${money(tr - tdp)}</td><td></td></tr></tfoot></table></div>
        <p class="muted small ct-info">Receitas: créditos − débitos; custos e despesas: débitos − créditos, pelo movimento do balancete de cada mês. Clique num grupo para abrir ou fechar, e numa conta para ver os lançamentos do Razão.</p>`;
    }

    /* ---------- Lançamentos (o Razão cruzado) ---------- */
    const POR = { conta: 'Conta', grupo2: 'Grupo', grupo3: 'Subgrupo', contra: 'Contrapartida', dia: 'Dia', mes: 'Mês', lista: 'Lista (sem agrupar)' };
    function filtrados() {
      const f = D.lq, q = f.busca.trim().toLowerCase();
      return lancs().filter(l => (!f.grupo || C(l[1]).c === f.grupo || C(l[1]).c.startsWith(f.grupo + '.')) && (!f.lado || 'DC'[l[2]] === f.lado)
        && (!q || `${l[1]} ${C(l[1]).n} ${l[4]} ${l[5]} ${C(l[5]).n}`.toLowerCase().includes(q)));
    }
    const chaveDe = (l, por) => por === 'conta' ? l[1] : por === 'grupo2' ? grupoDe(l[1], 2) : por === 'grupo3' ? grupoDe(l[1], 3) : por === 'contra' ? (l[5] || '(lote)') : por === 'dia' ? l[0] : l[0].slice(0, 7);
    const rotChave = (k, por) => por === 'conta' ? `${k} · ${C(k).n}` : por === 'grupo2' || por === 'grupo3' ? `${k} · ${nomeClasse(k)}` : por === 'contra' ? (k === '(lote)' ? 'Vários (lançamento em lote)' : `${k} · ${C(k).n}`) : por === 'dia' ? dataBr(k) : nomeMes(k);
    function lancamentos() {
      const b = D.base; if (!b.razao.lanc.length) return `<div class="ct-vazio"><h2>Importe o Razão do sistema contábil</h2><p>Esta aba cruza os lançamentos do <b>Razão</b>. Há balancete importado, mas ainda não há Razão para o período.</p><a class="btn primary" href="/razao?c=${encodeURIComponent(x.cid())}">Ir para o Razão</a></div>`;
      const f = D.lq, ls = filtrados(), td = ls.reduce((s, l) => s + (l[2] === 0 ? l[3] : 0), 0), tc = ls.reduce((s, l) => s + (l[2] === 1 ? l[3] : 0), 0);
      const gs = [...new Set(Object.values(b.contas).filter(v => !v.a && v.c && v.c.split('.').length <= 2).map(v => v.c))].sort();
      let corpo;
      if (f.por === 'lista') {
        const ord = [...ls].sort((a, c) => a[0] < c[0] ? -1 : a[0] > c[0] ? 1 : 0), LIM = 400;
        corpo = `<table class="ct-t"><thead><tr><th>Data</th><th>Conta</th><th>Histórico</th><th>Contrapartida</th><th class="v">Débito</th><th class="v">Crédito</th></tr></thead><tbody>
          ${ord.slice(0, LIM).map(l => `<tr><td>${dataBr(l[0])}</td><td><b class="num">${esc(l[1])}</b> <small class="muted">${esc(C(l[1]).n)}</small></td><td class="small">${esc(l[4])}</td><td class="small num">${esc(l[5])}</td><td class="v num">${l[2] === 0 ? money(l[3]) : ''}</td><td class="v num">${l[2] === 1 ? money(l[3]) : ''}</td></tr>`).join('')}</tbody></table>
          ${ord.length > LIM ? `<p class="muted small ct-info">Mostrando os ${LIM} primeiros de ${ord.length.toLocaleString('pt-BR')}; o CSV traz todos.</p>` : ''}`;
      } else {
        const m = new Map(); for (const l of ls) { const k = chaveDe(l, f.por), o = m.get(k) || [0, 0, 0]; o[l[2]] += l[3]; o[2]++; m.set(k, o); }
        const ord = [...m].sort((a, c) => f.por === 'dia' || f.por === 'mes' ? (a[0] < c[0] ? -1 : 1) : Math.abs(c[1][0] - c[1][1]) - Math.abs(a[1][0] - a[1][1]));
        corpo = `<table class="ct-t cd-agr"><thead><tr><th>${POR[f.por]}</th><th class="v">Lançamentos</th><th class="v">Débitos</th><th class="v">Créditos</th><th class="v">Líquido (D − C)</th></tr></thead><tbody>
          ${ord.map(([k, o]) => `<tr data-chave="${esc(k)}" tabindex="0"><th>${esc(rotChave(k, f.por))}</th><td class="v num">${o[2].toLocaleString('pt-BR')}</td><td class="v num">${o[0] ? money(o[0]) : '<span class="z">—</span>'}</td><td class="v num">${o[1] ? money(o[1]) : '<span class="z">—</span>'}</td><td class="v num tot${o[0] - o[1] < 0 ? ' neg' : ''}">${money(o[0] - o[1])}</td></tr>`).join('')}</tbody>
          <tfoot><tr><th>Total</th><td class="v num">${ls.length.toLocaleString('pt-BR')}</td><td class="v num">${money(td)}</td><td class="v num">${money(tc)}</td><td class="v num">${money(td - tc)}</td></tr></tfoot></table>`;
      }
      return `<div class="ct-barra cd-filtros"><input type="search" id="lqBusca" placeholder="Buscar histórico, conta, fornecedor ou nº da nota" value="${esc(f.busca)}" aria-label="Buscar lançamento">
          <label>Grupo <select id="lqGrupo"><option value="">Todos</option>${gs.map(k => `<option value="${esc(k)}"${f.grupo === k ? ' selected' : ''}>${esc(k)} ${esc(nomeClasse(k))}</option>`).join('')}</select></label>
          <label>Lado <select id="lqLado"><option value="">Débito e crédito</option><option value="D"${f.lado === 'D' ? ' selected' : ''}>Só débitos</option><option value="C"${f.lado === 'C' ? ' selected' : ''}>Só créditos</option></select></label>
          <label>Agrupar por <select id="lqPor">${Object.entries(POR).map(([k, t]) => `<option value="${k}"${f.por === k ? ' selected' : ''}>${t}</option>`).join('')}</select></label>
          <span class="esp"></span><button type="button" class="btn ghost small" id="lqCsv">Baixar CSV</button></div>
        <p class="muted small ct-info">${plur(ls.length, 'lançamento', 'lançamentos')} do Razão · débitos ${money(td)} · créditos ${money(tc)}${f.por !== 'lista' ? ' · clique numa linha para ver os lançamentos' : ''}</p>
        <div class="ct-scroll cd-lanc">${corpo}</div>`;
    }

    /* ---------- Conferência ---------- */
    function conferencia() {
      const b = D.base, cf = b.conferencia, ms = meses();
      const item = (ok, titulo, texto, det) => `<details class="cd-chk ${ok ? 'ok' : 'warn'}"${det ? '' : ' data-vazio'}><summary><span class="cd-st">${ok ? '✓' : '⚠'}</span><span class="cd-ti"><b>${titulo}</b><small>${texto}</small></span>${det ? '<span class="cd-ver">ver</span>' : ''}</summary>${det || ''}</details>`;
      // v3.0.115: balancete de vários meses (ex.: 01/08 a 30/09) × Razão do mesmo período, conta a conta
      const per = (cf.periodos || []).map(p => { const its = [];
        its.push(item(p.fecha, 'Balancete do período: débitos = créditos', `débitos ${money(p.debitos)} · créditos ${money(p.creditos)}${p.fecha ? '' : ` · diferença ${money(Math.abs(p.debitos - p.creditos))}. Um balancete emitido com filtro de centros de custo deixa de fora o lado de resultado dos lançamentos sem centro de custo.`}`));
        if (p.com_razao) its.push(item(!p.quantidade, 'Razão confere com o balancete do período, conta a conta', p.quantidade ? `${plur(p.quantidade, 'conta com movimento diferente', 'contas com movimento diferente')} entre o Razão e o balancete de ${dataBr(p.inicio)} a ${dataBr(p.fim)}.` : `todas as contas batem de ${dataBr(p.inicio)} a ${dataBr(p.fim)}.`,
          p.quantidade ? `<div class="ct-scroll"><table class="ct-t"><thead><tr><th>Conta</th><th class="v">Débito no balancete</th><th class="v">Débito no Razão</th><th class="v">Crédito no balancete</th><th class="v">Crédito no Razão</th></tr></thead><tbody>${p.itens.map(i => `<tr><td>${esc(i.conta)} · ${esc(i.n)}</td><td class="v num">${money(i.bd)}</td><td class="v num">${money(i.rd)}</td><td class="v num">${money(i.bc)}</td><td class="v num">${money(i.rc)}</td></tr>`).join('')}</tbody></table></div>` : ''));
        const n = its.filter(i => i.includes('cd-chk warn')).length;
        return `<section class="ct-card wide cd-conf"><header><div><h3>${dataBr(p.inicio)} a ${dataBr(p.fim)} · ${esc(p.nome)}</h3><small>${n ? plur(n, 'ponto para conferir', 'pontos para conferir') : 'tudo confere'}</small></div></header>${its.join('')}</section>`; });
      const blocos = ms.map(m => { const x = cf.meses[m] || {}, its = [];
        if (x.balancete) its.push(item(x.balancete.fecha, 'Balancete: débitos = créditos', `débitos ${money(x.balancete.debitos)} · créditos ${money(x.balancete.creditos)}${x.balancete.fecha ? '' : ` · diferença ${money(Math.abs(x.balancete.debitos - x.balancete.creditos))}. Um balancete emitido com filtro de centros de custo deixa de fora o lado de resultado dos lançamentos sem centro de custo.`}`));
        else { const pp = (cf.periodos || []).find(p => (p.inicio || '').slice(0, 7) <= m && m <= (p.fim || '').slice(0, 7));
          its.push(pp ? item(true, 'Mês coberto pelo balancete do período', `o balancete de ${dataBr(pp.inicio)} a ${dataBr(pp.fim)} (${esc(pp.nome)}) é conferido acima; os valores do mês vêm do Razão.`)
                      : item(false, 'Sem balancete deste mês', 'os valores do mês vêm só do Razão; importe o balancete em Radar 360 › Balancete.')); }
        if (x.razao) its.push(item(x.razao.fecha, 'Razão: débitos = créditos', `${plur(x.razao.lancamentos, 'lançamento', 'lançamentos')} · débitos ${money(x.razao.debitos)} · créditos ${money(x.razao.creditos)}${x.razao.fecha ? '' : ` · diferença ${money(Math.abs(x.razao.debitos - x.razao.creditos))}`}`));
        else its.push(item(false, 'Sem Razão deste mês', 'sem lançamentos para abrir a composição das contas; importe o Razão.'));
        if (x.razao_x_balancete) { const r = x.razao_x_balancete; its.push(item(!r.quantidade, 'Razão confere com o balancete, conta a conta', r.quantidade ? `${plur(r.quantidade, 'conta com movimento diferente', 'contas com movimento diferente')} entre os dois relatórios (emitidos em momentos diferentes, ou com filtros diferentes).` : 'todas as contas com o mesmo débito e crédito nos dois relatórios.',
          r.quantidade ? `<div class="ct-scroll"><table class="ct-t"><thead><tr><th>Conta</th><th class="v">Débito no balancete</th><th class="v">Débito no Razão</th><th class="v">Crédito no balancete</th><th class="v">Crédito no Razão</th></tr></thead><tbody>${r.itens.map(i => `<tr data-conta="${esc(i.conta)}" data-mes="${m}" tabindex="0"><th><span class="num muted">${esc(i.classe)}</span> ${esc(i.nome)} <small class="muted num">${esc(i.conta)}</small></th><td class="v num">${money(i.bal_debito)}</td><td class="v num${i.bal_debito !== i.raz_debito ? ' neg' : ''}">${money(i.raz_debito)}</td><td class="v num">${money(i.bal_credito)}</td><td class="v num${i.bal_credito !== i.raz_credito ? ' neg' : ''}">${money(i.raz_credito)}</td></tr>`).join('')}</tbody></table></div>` : '')); }
        if (x.sem_outro_lado) { const r = x.sem_outro_lado; its.push(item(!r.quantidade, 'Lançamentos de resultado sem centro de custo', r.quantidade ? `${plur(r.quantidade, 'lançamento aparece', 'lançamentos aparecem')} no Razão só de um lado: faltam ${money(r.debitos_faltando)} de débitos${r.creditos_faltando ? ` e ${money(r.creditos_faltando)} de créditos` : ''}. No Razão emitido com filtro de centros de custo, o lado que falta é a conta de resultado sem centro de custo.` : 'todo lançamento do Razão tem os dois lados: nenhuma conta de resultado ficou fora do filtro de centros de custo.',
          r.quantidade ? `<p><button type="button" class="btn ghost small" data-csvsem="${m}">Baixar a lista (CSV)</button></p><div class="ct-scroll"><table class="ct-t"><thead><tr><th>Data</th><th>Histórico</th><th>Contas que aparecem</th><th>Falta o lado</th><th class="v">Valor que falta</th></tr></thead><tbody>${r.itens.map(i => `<tr><td>${dataBr(i.data)}</td><td class="small">${esc(i.historico)}</td><td class="small">${i.contas.map(c => `<span class="num">${esc(c)}</span> ${esc(C(c).n.replace(/\s*\[MV \d+\]/, ''))}`).join('; ')}</td><td>${i.falta_lado === 'D' ? 'débito' : 'crédito'}${i.contrapartidas.length ? ` <small class="muted">(contrapartida ${esc(i.contrapartidas.join(', '))})</small>` : ''}</td><td class="v num">${money(i.valor)}</td></tr>`).join('')}</tbody></table></div>` : '')); }
        if (x.repetidos) { const r = x.repetidos; its.push(item(!r.quantidade, 'Lançamentos repetidos no Razão', r.quantidade ? `${plur(r.quantidade, 'lançamento a mais', 'lançamentos a mais')} com o mesmo dia, conta, valor e histórico, somando ${money(r.valor)}: possível duplicidade no sistema contábil (ou Razão emitido antes de excluir um lote).` : 'nenhum lançamento com o mesmo dia, conta, valor e histórico.',
          r.quantidade ? `<div class="ct-scroll"><table class="ct-t"><thead><tr><th>Data</th><th>Conta</th><th>Histórico</th><th class="v">Vezes</th><th class="v">Valor de cada</th></tr></thead><tbody>${r.itens.map(i => `<tr><td>${dataBr(i.data)}</td><td><b class="num">${esc(i.conta)}</b> <small class="muted">${esc(C(i.conta).n)}</small></td><td class="small">${esc(i.historico)}</td><td class="v num">${i.vezes}</td><td class="v num">${money(i.valor)} ${i.lado}</td></tr>`).join('')}</tbody></table></div>` : '')); }
        return `<section class="ct-card wide cd-conf"><header><div><h3>${nomeMes(m)}</h3><small>${its.filter(i => i.includes('cd-chk warn')).length ? plur(its.filter(i => i.includes('cd-chk warn')).length, 'ponto para conferir', 'pontos para conferir') : 'tudo confere'}</small></div></header>${its.join('')}</section>`; }).join('');
      const soltas = `<section class="ct-card wide cd-conf"><header><div><h3>Plano de contas</h3><small>estrutura usada para somar os grupos</small></div></header>
        ${item(!cf.soltas.length, 'Contas com grupo (sintética) acima', cf.soltas.length ? `${plur(cf.soltas.length, 'conta com movimento não tem', 'contas com movimento não têm')} conta sintética imediatamente acima: o sistema contábil não soma essas contas no grupo. Crie o grupo que falta no plano.` : 'toda conta com movimento tem o grupo acima dela.',
          cf.soltas.length ? `<div class="ct-scroll"><table class="ct-t"><thead><tr><th>Código</th><th>Classificação</th><th>Conta</th></tr></thead><tbody>${cf.soltas.map(s => `<tr><td class="num">${esc(s.conta)}</td><td class="num">${esc(s.classe)}</td><td>${esc(s.nome)}</td></tr>`).join('')}</tbody></table></div>` : '')}</section>`;
      return `<p class="muted ct-info">A conferência só aponta: nada é corrigido aqui. Corrija no sistema contábil, emita de novo o Balancete e o Razão e importe.</p><div class="ct-grid">${per.join("")}${blocos}${soltas}</div>`;
    }

    /* ---------- Fontes ---------- */
    function fontes() {
      const b = D.base;
      return `<div class="ct-grid"><section class="ct-card wide"><header><div><h3>Balancetes do sistema contábil</h3><small>fonte dos saldos e do movimento por conta · um por mês (vale o importado por último)</small></div><a class="btn ghost small" href="/radar?c=${encodeURIComponent(x.cid())}">Importar no Radar 360</a></header>
          ${b.balancetes_lista.length ? `<table class="ct-t"><thead><tr><th>Mês</th><th>Arquivo</th><th>Período</th><th class="v">Contas</th><th>Importado em</th><th>Situação</th></tr></thead><tbody>${b.balancetes_lista.map(l => `<tr><th>${nomeMes(l.mes)}</th><td>${esc(l.nome)}</td><td>${dataBr(l.inicio)} a ${dataBr(l.fim)}</td><td class="v num">${l.contas}</td><td>${esc(quando(l.em))}</td><td>${l.usado ? '<span class="cd-pill ok">em uso</span>' : l.substituido_por ? `<span class="muted">substituído por ${esc(l.substituido_por)} (importado depois)</span>` : l.periodo_conferencia ? '<span class="cd-pill ok">em uso na conferência do período</span>' : l.um_mes ? '<span class="muted">substituído por um mais recente</span>' : '<span class="muted">cobre mais de um mês (não usado)</span>'}</td></tr>`).join('')}</tbody></table>` : '<p class="muted">Nenhum balancete importado.</p>'}</section>
        <section class="ct-card wide"><header><div><h3>Razão do sistema contábil</h3><small>fonte dos lançamentos: composição de cada conta, fornecedores, conferência</small></div><span class="cd-acoes">${b.razao.arquivos.length ? '<button type="button" class="btn ghost small danger" id="cdRzTudo" title="Apaga todo o Razão importado desta empresa para importar outro do zero">Excluir todo o Razão</button>' : ''}<a class="btn ghost small" href="/razao?c=${encodeURIComponent(x.cid())}">Importar o Razão</a></span></header>
          ${b.razao.arquivos.length ? `<table class="ct-t"><thead><tr><th>Arquivo</th><th>Período</th><th class="v">Contas</th><th class="v">Lançamentos</th><th>Importado em</th><th></th></tr></thead><tbody>${b.razao.arquivos.map(a => `<tr><th>${esc(a.nome)}</th><td>${dataBr(a.inicio)} a ${dataBr(a.fim)}</td><td class="v num">${a.contas}</td><td class="v num">${a.lancamentos.toLocaleString('pt-BR')}</td><td>${esc(quando(a.em))}</td><td>${a.sha ? `<button type="button" class="btn link small danger" data-rzdel="${esc(a.sha)}" data-rznome="${esc(a.nome)}">Excluir</button>` : ''}</td></tr>`).join('')}</tbody></table>
          <p class="small muted">Para trocar o Razão de um período: exclua o arquivo antigo e importe o novo. Reimportar por cima substitui só as contas que vierem no arquivo novo; as que não vierem continuam com os lançamentos antigos. As conciliações ficam guardadas.</p>` : '<p class="muted">Nenhum Razão importado.</p>'}</section>
        <section class="ct-card wide"><header><div><h3>O que entra na Controladoria</h3><small>hoje: só Balancete e Razão do sistema contábil, nos meses que eles cobrem (${b.meses.map(nomeMes).join(', ') || 'nenhum'})</small></div></header>
          <p class="small">Relatórios do MV, XML, extratos, financeiro e folha <b>não entram</b> nesta visão. Para emitir os relatórios sem perder lançamentos, tire o filtro de centros de custo (ou confira na aba Conferência o que ficou de fora).</p>
          <label class="ck small"><input type="checkbox" id="cdSaldovera"> Voltar para a visão antiga, que soma o que o Saldovera classificou (provisões do MV/XML, conciliação, folha)</label></section></div>`;
    }

    /* v3.0.145: evolução mensal com a base e o filtro CC já preparados. */
    const evolucao = window.CTEvolucao ? window.CTEvolucao.create({
      ...x, context: () => ({ base: D.base, mov: D.mov, de: D.de, ate: D.ate, cc: D.cc, ccRot: D.ccRot }),
      detail: (c, m) => abrirLancs(c + ' · ' + C(c).n, nomeMes(m) + (D.ccRot ? ' · ' + D.ccRot : ''),
        lancsDe(l => l[1] === c && l[0].slice(0, 7) === m))
    }) : null;

    /* ---------- ligações ---------- */
    function liga(tab, root, redesenhar) {
      if (tab === 'evolucao' && evolucao) { evolucao.bind(root, redesenhar); return; }
      const abreConta = (c, m) => abrirLancs(`${c} · ${C(c).n}`, `${C(c).c} · ${m ? nomeMes(m) : meses().map(nomeMes).join(' · ')}`, lancsDe(l => l[1] === c && (!m || l[0].slice(0, 7) === m)));
      const clique = (sel, fn) => root.querySelectorAll(sel).forEach(el => { el.onclick = e => { if (e.target.closest('button,a,input,select,summary')) return; fn(el); }; el.onkeydown = e => { if (e.key === 'Enter') fn(el); }; });
      clique('[data-conta]', el => abreConta(el.dataset.conta, el.dataset.mes));
      clique('[data-grp]', el => abrirLancs(`${el.dataset.grp} · ${nomeClasse(el.dataset.grp)}`, meses().map(nomeMes).join(' · '), lancsDe(sobClasse(el.dataset.grp))));
      clique('li[data-forn]', el => abreConta(el.dataset.forn));
      clique('li[data-nat]', el => abrirLancs(`Natureza: ${el.dataset.nat}`, meses().map(nomeMes).join(' · '), lancsDe(l => natureza(l[1]) === el.dataset.nat)));
      if (tab === 'resultado') {
        clique('[data-no]', el => { const k = el.dataset.no, n = k.split('.').length; if (n >= D.nivel) { D.fechados.has('+' + k) ? D.fechados.delete('+' + k) : D.fechados.add('+' + k); } else { D.fechados.has(k) ? D.fechados.delete(k) : D.fechados.add(k); } redesenhar(); });
        root.querySelectorAll('[data-nivel]').forEach(b => b.onclick = () => { D.nivel = +b.dataset.nivel; D.fechados.clear(); redesenhar(); });
        const bq = $('cdBusca'); if (bq) bq.oninput = () => { D.busca = bq.value; clearTimeout(liga.t); liga.t = setTimeout(() => { redesenhar(); const n = $('cdBusca'); if (n) { n.focus(); n.setSelectionRange(n.value.length, n.value.length); } }, 250); };
        if ($('cdCsv')) $('cdCsv').onclick = () => { const ms = meses(), nos = arvore(); baixar('resultado.csv', [['Classificação', 'Código', 'Conta', ...ms.map(nomeMes), 'Período'],
          ...Object.values(nos).sort((a, c) => (a.k + (a.an ? '~' : '')) < (c.k + (c.an ? '~' : '')) ? -1 : 1).map(n => [n.k, n.conta || '', n.nome, ...ms.map(m => ((n.m[m] || 0) / 100).toFixed(2).replace('.', ',')), (ms.reduce((s, m) => s + (n.m[m] || 0), 0) / 100).toFixed(2).replace('.', ',')])]); };
      }
      if (tab === 'lancamentos' && $('lqPor')) {
        const f = D.lq;
        $('lqGrupo').onchange = e => { f.grupo = e.target.value; redesenhar(); }; $('lqLado').onchange = e => { f.lado = e.target.value; redesenhar(); }; $('lqPor').onchange = e => { f.por = e.target.value; redesenhar(); };
        const bq = $('lqBusca'); bq.oninput = () => { f.busca = bq.value; clearTimeout(liga.t); liga.t = setTimeout(() => { redesenhar(); const n = $('lqBusca'); if (n) { n.focus(); n.setSelectionRange(n.value.length, n.value.length); } }, 250); };
        clique('[data-chave]', el => { const k = el.dataset.chave; abrirLancs(rotChave(k, f.por), `${POR[f.por]} · ${meses().map(nomeMes).join(' · ')}`, filtrados().filter(l => chaveDe(l, f.por) === k)); });
        $('lqCsv').onclick = () => baixar('lancamentos_razao.csv', [['Data', 'Conta', 'Classificação', 'Nome da conta', 'Histórico', 'Contrapartida', 'Débito', 'Crédito'],
          ...filtrados().map(l => [dataBr(l[0]), l[1], C(l[1]).c, C(l[1]).n, l[4], l[5], l[2] === 0 ? (l[3] / 100).toFixed(2).replace('.', ',') : '', l[2] === 1 ? (l[3] / 100).toFixed(2).replace('.', ',') : ''])]);
      }
      if (tab === 'conferencia') root.querySelectorAll('[data-csvsem]').forEach(b => b.onclick = () => { const m = b.dataset.csvsem, r = D.base.conferencia.meses[m].sem_outro_lado;
        baixar(`sem_centro_de_custo_${m}.csv`, [['Data', 'Histórico', 'Contas que aparecem', 'Lado que falta', 'Contrapartida impressa', 'Valor que falta'], ...r.itens.map(i => [dataBr(i.data), i.historico, i.contas.join(', '), i.falta_lado === 'D' ? 'débito' : 'crédito', i.contrapartidas.join(', '), (i.valor / 100).toFixed(2).replace('.', ',')])]); });
      if (tab === 'fontes') {        // v3.0.114: excluir o Razão por arquivo ou inteiro
        const RZ = '/api/v14/company/' + encodeURIComponent(x.cid()) + '/razao-arquivos';
        root.querySelectorAll('[data-rzdel]').forEach(b => b.onclick = async () => {
          if (!(await SVConfirma(`Excluir o Razão "${b.dataset.rznome}"? Saem todas as contas que vieram deste arquivo. As conciliações ficam guardadas.`))) return;
          try { const r = await api(RZ + '/' + b.dataset.rzdel, { method: 'DELETE' }); toast(`Razão excluído (${plur(r.contas, 'conta', 'contas')}).`); setTimeout(() => location.reload(), 700); } catch (e) { toast(e.message, true); } });
        if ($('cdRzTudo')) $('cdRzTudo').onclick = async () => {
          if (!(await SVConfirma('Excluir TODO o Razão importado desta empresa? Use para importar outro do zero. As conciliações ficam guardadas e voltam se você reimportar.'))) return;
          try { const r = await api(RZ + '?confirmar=tudo', { method: 'DELETE' }); toast(`Razão excluído (${plur(r.contas, 'conta', 'contas')}).`); setTimeout(() => location.reload(), 700); } catch (e) { toast(e.message, true); } };
      }
      if (tab === 'fontes' && $('cdSaldovera')) $('cdSaldovera').onchange = async e => { if (!(await SVConfirma('Voltar para a visão antiga da Controladoria, com provisões do MV/XML, conciliação e folha?'))) { e.target.checked = false; return; }
        try { await api(A() + '/natureza', { method: 'POST', json: { saldovera: true } }); location.reload(); } catch (err) { toast(err.message, true); } };
    }
    return { carregar, D, setCC, meses, render: tab => tab === 'evolucao' && evolucao ? evolucao.render() : tab === 'resultado' ? resultado() : tab === 'lancamentos' ? lancamentos() : tab === 'conferencia' ? conferencia() : tab === 'fontes' ? fontes() : painel(), liga, alertas,
             TABS: [['painel', 'Painel'], ...(evolucao ? [['evolucao', 'Variações']] : []), ['resultado', 'Resultado'], ['balancete', 'Balancete'], ['lancamentos', 'Lançamentos'], ['conferencia', 'Conferência'], ['fontes', 'Fontes']] };
  };
})();
