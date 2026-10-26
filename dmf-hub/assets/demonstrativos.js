var plur = window.plur || function (n, um, varios) { return n + ' ' + (Number(n) === 1 ? um : varios); }; window.plur = plur;  // v1.9.12: plural de verdade
/* Saldovera — Demonstrativos: DRE a partir do Balancete escolhido, com comparação, análise vertical
   e horizontal, contas por linha, reclassificação, assinaturas, impressão e Excel. */
(function () {
  'use strict';
  const $ = id => document.getElementById(id);
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const enc = encodeURIComponent;
  const S = { csrf: '', cid: '', d: null, base: '', comp: '', compBP: '', open: new Set(), accounts: false, av: true, doc: 'dre', nivel: 3, bp: null };
  const BRL = new Intl.NumberFormat('pt-BR', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  // convenção dos demonstrativos: negativo entre parênteses, zero como traço
  const acc = v => { if (v === null || v === undefined) return ''; const n = Number(v); if (!n) return '–'; return n < 0 ? `(${BRL.format(-n)})` : BRL.format(n); };
  const pc = v => v === null || v === undefined ? '' : Math.abs(Number(v)) < 0.05 ? '0,0%' : (Number(v) < 0 ? `(${Math.abs(Number(v)).toLocaleString('pt-BR', { minimumFractionDigits: 1, maximumFractionDigits: 1 })}%)` : Number(v).toLocaleString('pt-BR', { minimumFractionDigits: 1, maximumFractionDigits: 1 }) + '%');
  const cnpjFmt = c => String(c || '').replace(/^(\d{2})(\d{3})(\d{3})(\d{4})(\d{2})$/, '$1.$2.$3/$4-$5');
  const MES = ['janeiro', 'fevereiro', 'março', 'abril', 'maio', 'junho', 'julho', 'agosto', 'setembro', 'outubro', 'novembro', 'dezembro'];
  let tt; const toast = (m, e) => { const t = $('toast'); t.textContent = m; t.className = 'toast' + (e ? ' err' : ''); t.hidden = false; clearTimeout(tt); tt = setTimeout(() => { t.hidden = true; }, e ? 7000 : 4000); };
  async function api(path, opts = {}) {
    const headers = { ...(opts.headers || {}) };
    if (opts.method && opts.method !== 'GET') headers['x-dmf-csrf'] = S.csrf;
    if (opts.json !== undefined) { headers['content-type'] = 'application/json'; opts = { ...opts, body: JSON.stringify(opts.json) }; }
    const r = await fetch(path, { credentials: 'same-origin', cache: 'no-store', ...opts, headers });
    const b = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(typeof b.detail === 'string' ? b.detail : 'Não foi possível concluir a operação');
    return b;
  }
  const A = () => '/api/v13/company/' + enc(S.cid);
  const pref = (k, v) => { try { if (v === undefined) return localStorage.getItem('dmf.demo.' + k); localStorage.setItem('dmf.demo.' + k, v); } catch (_) { return null; } };

  async function boot() {
    S.csrf = (await fetch('/api/bootstrap', { credentials: 'same-origin', cache: 'no-store' }).then(r => r.json())).csrf;
    if (window.DMF) window.DMF.token = S.csrf;   // v1.9.6: o quadro Analista usa a mesma sessão (um 2º bootstrap derrubaria esta)
    S.cid = window.DMF && window.DMF.cid; if (!S.cid) return;
    S.accounts = pref('accounts') === '1'; S.av = pref('av') !== '0';
    $('optAccounts').checked = S.accounts; $('optAv').checked = S.av;
    S.doc = pref('doc') === 'bp' ? 'bp' : 'dre'; S.nivel = Number(pref('nivel')) || 3; $('selNivel').value = String(S.nivel);
    await load();
  }
  async function load() {
    const q = new URLSearchParams(); if (S.base) q.set('balancete', S.base); if (S.comp) q.set('compare', S.comp);
    try { S.d = await api(A() + '/dre?' + q); }
    catch (e) { showEmpty('Não foi possível montar a DRE', esc(e.message)); return; }
    if (!S.d.statement) {
      showEmpty('Demonstração do Resultado a partir do Balancete', 'Importe o Balancete do período que você quer demonstrar — o mês, o trimestre, o semestre, o ano ou outro intervalo. O Saldovera classifica cada conta de resultado na linha certa da DRE, confere o total com o Balancete e monta o documento pronto para assinar, imprimir ou levar ao Excel.');
      return;
    }
    S.base = S.d.base.id;   // S.comp vazio = regra (mesmo período do ano anterior); 'nenhum' ou um id = escolha sua
    $('empty').hidden = true; $('grid').hidden = false;
    renderSelects(); renderSign();
    await showDoc();
  }
  function showEmpty(t, p) {
    $('grid').hidden = true; $('empty').hidden = false;
    $('empty').innerHTML = `<h2>${esc(t)}</h2><p>${p}</p><button type="button" class="btn primary" id="emptyImport">Importar Balancete</button>`;
    $('emptyImport').onclick = openBal; $('btnXlsx').removeAttribute('href');
  }

  /* ---------- DRE × Balanço patrimonial ---------- */
  async function showDoc() {
    const bp = S.doc === 'bp';
    document.querySelectorAll('#segDoc [data-doc]').forEach(b => b.setAttribute('aria-checked', String(b.dataset.doc === S.doc)));
    document.querySelectorAll('.dre-only').forEach(e => { e.hidden = bp; });
    document.querySelectorAll('.bp-only').forEach(e => { e.hidden = !bp; });
    $('avLbl').textContent = bp ? 'Análise vertical (% do ativo total)' : 'Análise vertical (% da receita líquida)';
    $('basis').textContent = bp ? 'Estrutura conforme a Lei 6.404/76, art. 178, e o CPC 26 (R1): ativo e passivo separados em circulante e não circulante.' : 'Estrutura conforme a Lei 6.404/76, art. 187, e o CPC 26 (R1), item 82, com despesas classificadas por função.';
    $('sheet').setAttribute('aria-label', bp ? 'Balanço patrimonial' : 'Demonstração do Resultado do Exercício');
    if (bp) {
      const qb = { balancete: S.base, nivel: S.nivel }; if (S.compBP) qb.compare = S.compBP;
      try { S.bp = await api(A() + '/balanco?' + new URLSearchParams(qb)); }
      catch (e) { toast(e.message, true); return; }
      renderComp(); renderBP(); renderCheckBP();
      $('btnXlsx').href = A() + '/balanco.xlsx?' + new URLSearchParams(qb); $('btnXlsx').classList.remove('off');
      $('btnPrint').disabled = false;
    } else {
      renderComp(); renderSheet(); renderCheck();
      const x = new URLSearchParams({ balancete: S.base }); x.set('compare', S.d.compare ? S.d.compare.id : 'nenhum');
      if (S.d.complete) { $('btnXlsx').href = A() + '/dre.xlsx?' + x; $('btnXlsx').classList.remove('off'); }
      else { $('btnXlsx').removeAttribute('href'); $('btnXlsx').classList.add('off'); }
      $('btnPrint').disabled = !S.d.complete;
    }
  }
  $('segDoc').addEventListener('click', e => { const b = e.target.closest('[data-doc]'); if (!b || b.dataset.doc === S.doc) return; S.doc = b.dataset.doc; pref('doc', S.doc); if (S.d && S.d.statement) showDoc(); });
  $('selNivel').onchange = e => { S.nivel = Number(e.target.value); pref('nivel', String(S.nivel)); showDoc(); };

  // v1.9.9 — marca do escritório (Dados do escritório, na tela inicial): faixa no topo e "Elaborado por" no rodapé
  let ESC = null;
  fetch('/api/v20/escritorio', { credentials: 'same-origin', cache: 'no-store' }).then(r => r.ok ? r.json() : null).then(d => { ESC = d; if (d && d.mostrar && (d.logo || d.nome) && S.d && S.d.statement) showDoc(); }).catch(() => {});
  function marcaEscritorio() {
    if (!ESC || !ESC.mostrar || !(ESC.logo || ESC.nome)) return '';
    return `<div class="sh-brand">${ESC.logo ? `<img src="/api/v20/escritorio/logo?v=${ESC.versao}" alt="${esc(ESC.nome || 'Logotipo do escritório')}">` : ''}
      <div class="sh-brand-t">${ESC.nome ? `<b>${esc(ESC.nome)}</b>` : ''}${ESC.rodape ? `<span>${esc(ESC.rodape)}</span>` : ''}</div></div>`;
  }
  function elaborado() { return ESC && ESC.mostrar && ESC.nome ? `<p class="sh-by">Elaborado por ${esc(ESC.nome)}</p>` : ''; }
  function footSign() {
    const st = (S.d && S.d.settings) || {};
    const hoje = new Date(), data = `${hoje.getDate()} de ${MES[hoje.getMonth()]} de ${hoje.getFullYear()}`;
    return `<footer class="sh-foot"><p class="sh-date">${esc(st.local ? st.local + ', ' : '')}${data}.</p>
        <div class="signs"><div class="sig"><b>${esc(st.responsavel || ' ')}</b><span>${esc(st.cargo || 'Responsável pela empresa')}</span></div>
        <div class="sig"><b>${esc(st.contador || ' ')}</b><span>Contador${st.crc ? ' · ' + esc(st.crc) : ''}</span></div></div>${elaborado()}</footer>`;
  }
  function renderBP() {
    const d = S.bp, b = d.balanco, av = S.av, colsN = av ? 5 : 3;
    const head = `<tr><th></th><th>${esc(b.end)}</th>${av ? '<th class="av">AV</th>' : ''}<th>${esc(b.start)}</th>${av ? '<th class="av">AV</th>' : ''}</tr>`;
    const cell = (v, a) => `<td>${acc(v)}</td>${av ? `<td class="av">${pc(a)}</td>` : ''}`;
    const pct = (v, t) => v === null || v === undefined || !Number(t) ? null : Number(v) / Number(t) * 100;
    let rows = '';
    const secao = (g, titulo, fechamento) => {
      const top = b.linhas.find(l => l.cls === g);
      rows += `<tr class="title bp-sec"><td colspan="${colsN}">${esc(titulo)}</td></tr>`;
      for (const l of b.linhas.filter(l => l.cls.split('.')[0] === g && l.level > 1)) {
        const cls = l.level === 2 ? 'total bp-g2' : `line bp-l${Math.min(l.level, 5)}`;
        rows += `<tr class="${cls}"><td>${esc(l.desc)}</td>${cell(l.curr, l.av_curr)}${cell(l.prev, l.av_prev)}</tr>`;
      }
      fechamento(top);
    };
    secao('1', 'Ativo', top => { rows += `<tr class="total final"><td>Total do ativo</td>${cell(b.total_ativo.curr, 100)}${cell(b.total_ativo.prev, 100)}</tr>`; });
    secao('2', 'Passivo e patrimônio líquido', top => {
      if (Number(b.resultado.curr) || Number(b.resultado.prev))
        rows += `<tr class="line bp-res"><td>Resultado do período (ainda não levado ao patrimônio líquido)</td>${cell(b.resultado.curr, pct(b.resultado.curr, b.total_ativo.curr))}${cell(b.resultado.prev, pct(b.resultado.prev, b.total_ativo.prev))}</tr>`;
      rows += `<tr class="total final"><td>Total do passivo e patrimônio líquido</td>${cell(b.total_passivo_pl.curr, pct(b.total_passivo_pl.curr, b.total_ativo.curr))}${cell(b.total_passivo_pl.prev, pct(b.total_passivo_pl.prev, b.total_ativo.prev))}</tr>`;
    });
    $('sheet').innerHTML = marcaEscritorio() + `<header class="sh-head"><p class="sh-co">${esc(d.company.name)}</p><p class="sh-cnpj">CNPJ ${esc(cnpjFmt(d.company.cnpj))}</p>
        <h2 class="sh-title">Balanço Patrimonial</h2>
        <p class="sh-period">Posição em ${esc(b.end)}, comparada com ${b.comparacao === 'inicio' ? `o início do período (${esc(b.start)})` : esc(b.start)}</p>
        <p class="sh-unit">Valores expressos em reais (R$)</p></header>
      <table class="st bp"><thead>${head}</thead><tbody>${rows}</tbody></table>` + footSign();
  }
  function renderCheckBP() {
    const b = S.bp.balanco, items = [];
    items.push(b.check.ok ? `<div class="ck"><i>✓</i><span><b>O balanço fecha.</b> Ativo ${acc(b.total_ativo.curr)} = passivo e patrimônio líquido ${acc(b.total_passivo_pl.curr)}${Number(b.resultado.curr) ? `, incluindo o resultado do período ${acc(b.resultado.curr)}` : ''}.</span></div>`
      : `<div class="ck bad"><i>!</i><span><b>O balanço não fecha.</b> Diferença de ${acc(b.check.diferenca)} entre o ativo e o passivo + PL. Confira se o Balancete foi importado completo.</span></div>`);
    if (Number(b.resultado.curr)) items.push(`<div class="ck warn"><i>!</i><span>O Balancete está sem o encerramento do resultado: o lucro ou prejuízo do período aparece numa linha própria, antes do total do passivo e PL.</span></div>`);
    $('checkBox').innerHTML = items.join('');
  }

  /* ---------- seletores ---------- */
  const balLabel = b => `${b.start} a ${b.end} · ${b.label}`;
  function renderSelects() {
    const bs = S.d.balancetes;
    $('selBase').innerHTML = bs.map(b => `<option value="${esc(b.id)}">${esc(balLabel(b))}</option>`).join('');
    $('selBase').value = S.base;
  }
  /* Comparação: por regra, o mesmo período do ano anterior (DRE) ou a mesma data do ano anterior (balanço).
     Você pode escolher outro Balancete ou nenhum; trocar o Balancete do período volta para a regra. */
  const anoMenos = d => String(d || '').replace(/(\d{4})$/, y => String(+y - 1));
  function renderComp() {
    const bp = S.doc === 'bp', d = bp ? S.bp : S.d, bs = (bp ? S.bp.balancetes : S.d.balancetes).filter(b => b.id !== S.base);
    const sug = d.compare_suggest, atual = d.compare ? d.compare.id : (bp ? 'inicio' : 'nenhum');
    const base = d.base, rotulo = b => bp ? `Posição em ${b.end}` : balLabel(b);
    const opts = (bp ? [['inicio', `Início do período (${base.start})`]] : [['nenhum', 'Sem comparação']])
      .concat(bs.map(b => [b.id, rotulo(b) + (b.id === sug ? ' · ano anterior' : '')]));
    $('selComp').innerHTML = opts.map(([v, t]) => `<option value="${esc(v)}">${esc(t)}</option>`).join('');
    $('selComp').value = atual; $('selComp').disabled = !bs.length && !bp;
    const alvo = bp ? `a posição em ${anoMenos(base.end)}` : `${anoMenos(base.start)} a ${anoMenos(base.end)}`;
    let h = '';
    if (d.compare_rule === 'ano_anterior') h = `Pela regra: ${bp ? 'mesma data' : 'mesmo período'} do ano anterior.`;
    else if (d.compare_rule === 'sem_regra') h = `Para comparar com o ano anterior, importe o Balancete de ${esc(alvo)}.`;
    else if (sug && atual !== sug) h = `Escolhido por você. <button type="button" class="lnk" id="compRule">Voltar ao ano anterior</button>`;
    else h = 'Escolhido por você.';
    $('compHint').innerHTML = h;
    const r = $('compRule'); if (r) r.onclick = () => { if (bp) { S.compBP = ''; showDoc(); } else { S.comp = ''; load(); } };
  }
  $('selBase').onchange = e => { S.base = e.target.value; S.comp = ''; S.compBP = ''; load(); };
  $('selComp').onchange = e => { if (S.doc === 'bp') { S.compBP = e.target.value; showDoc(); } else { S.comp = e.target.value; load(); } };
  $('optAccounts').onchange = e => { S.accounts = e.target.checked; pref('accounts', S.accounts ? '1' : '0'); S.open.clear(); renderSheet(); };
  $('optAv').onchange = e => { S.av = e.target.checked; pref('av', S.av ? '1' : '0'); S.doc === 'bp' ? renderBP() : renderSheet(); };

  /* ---------- a folha ---------- */
  function renderSheet() {
    const d = S.d, b = d.base, c = d.compare, cmp = !!c, av = S.av;
    const ln = key => (d.lines.find(l => l.key === key) || {});
    const accs = key => d.accounts.filter(a => a.line === key).sort((x, y) => Math.abs(Number(y.effect)) - Math.abs(Number(x.effect)));
    const cols = 1 + 1 + (av ? 1 : 0) + (cmp ? 1 + (av ? 1 : 0) + 1 : 0);
    let rows = '';
    for (const l of d.statement) {
      if (l.kind === 'title') { rows += `<tr class="title"><td colspan="${cols}">${esc(l.label)}</td></tr>`; continue; }
      const list = l.kind === 'line' ? accs(l.key) : [];
      const open = l.kind === 'line' && (S.accounts || S.open.has(l.key));
      const cls = l.kind === 'line' ? `line${list.length ? ' has-acc' : ''}${open ? ' open' : ''}` : `total${l.final ? ' final' : ''}`;
      rows += `<tr class="${cls}" data-k="${esc(l.key)}"${l.kind === 'line' && list.length && !S.accounts ? ` tabindex="0" aria-expanded="${open}" title="${open ? 'Recolher' : 'Ver'} as contas desta linha"` : ''}><td>${esc(l.label)}</td><td>${acc(l.value)}</td>${av ? `<td class="av">${pc(l.av)}</td>` : ''}` +
        (cmp ? `<td>${acc(l.compare)}</td>${av ? `<td class="av">${pc(l.av_compare)}</td>` : ''}<td class="av">${pc(l.ah)}</td>` : '') + '</tr>';
      if (open) for (const a of list) rows += `<tr class="acc"><td><small>${esc(a.cls)}</small>${esc(a.desc)}${a.custom ? '<span class="cust">reclassificada</span>' : ''}</td><td>${acc(a.effect)}</td>${av ? '<td></td>' : ''}${cmp ? `<td>${acc(a.compare)}</td>${av ? '<td></td>' : ''}<td></td>` : ''}</tr>`;
    }
    const st = d.settings || {};
    const hoje = new Date(), data = `${hoje.getDate()} de ${MES[hoje.getMonth()]} de ${hoje.getFullYear()}`;
    const per = p => `${p.start} a ${p.end}`;
    const incompleta = !d.complete ? `<div class="sh-incomplete"><b>Demonstração incompleta — não emitir.</b> ${esc(d.warnings[0] || 'O Balancete não cobre receitas e custos/despesas do período.')}</div>` : '';
    $('sheet').innerHTML = incompleta + marcaEscritorio() + `<header class="sh-head"><p class="sh-co">${esc(d.company.name)}</p><p class="sh-cnpj">CNPJ ${esc(cnpjFmt(d.company.cnpj))}</p>
        <h2 class="sh-title">Demonstração do Resultado do Exercício</h2>
        <p class="sh-period">${esc(b.label)} · ${esc(per(b))}${cmp ? ` · comparado com ${esc(per(c))}` : ''}</p>
        <p class="sh-unit">Valores expressos em reais (R$)</p></header>
      <table class="st"><thead><tr><th></th><th>${esc(per(b))}</th>${av ? '<th class="av">AV</th>' : ''}${cmp ? `<th>${esc(per(c))}</th>${av ? '<th class="av">AV</th>' : ''}<th class="av">AH</th>` : ''}</tr></thead><tbody>${rows}</tbody></table>
      <footer class="sh-foot"><p class="sh-date">${esc(st.local ? st.local + ', ' : '')}${data}.</p>
        <div class="signs"><div class="sig"><b>${esc(st.responsavel || ' ')}</b><span>${esc(st.cargo || 'Responsável pela empresa')}</span></div>
        <div class="sig"><b>${esc(st.contador || ' ')}</b><span>Contador${st.crc ? ' · ' + esc(st.crc) : ''}</span></div></div></footer>`;
    $('sheet').querySelectorAll('tr.line.has-acc').forEach(tr => {
      const alternar = () => { if (S.accounts) return; const k = tr.dataset.k; S.open.has(k) ? S.open.delete(k) : S.open.add(k); renderSheet(); const n = $('sheet').querySelector(`tr[data-k="${CSS.escape(k)}"]`); if (n) n.focus(); };
      tr.onclick = alternar;
      tr.onkeydown = e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); alternar(); } };   // v3.0.1: abre pelo teclado também
    });
  }

  /* ---------- conferência e avisos ---------- */
  function renderCheck() {
    const d = S.d, ck = d.check, items = [];
    if (!d.complete) items.push(`<div class="ck bad"><i>!</i><span><b>Incompleta.</b> Sem receitas ou sem custos e despesas no período, a DRE não fecha. Excel e impressão ficam bloqueados.</span></div>`);
    else items.push(ck.ok ? `<div class="ck"><i>✓</i><span><b>Confere com o Balancete.</b> O resultado da DRE (${acc(ck.by_accounts)}) é igual ao saldo do período dos grupos de resultado ${esc(ck.groups.join(' e '))}.</span></div>`
      : `<div class="ck bad"><i>!</i><span><b>Não confere com o Balancete.</b> DRE ${acc(ck.by_accounts)}; grupos de resultado ${acc(ck.by_groups)}. Alguma conta analítica não foi lida: revise o Balancete importado.</span></div>`);
    for (const w of d.warnings.slice(d.complete ? 0 : 1)) items.push(`<div class="ck warn"><i>!</i><span>${esc(w)}</span></div>`);
    const custom = d.accounts.filter(a => a.custom).length;
    if (custom) items.push(`<div class="ck"><i>✓</i><span>${plur(custom, 'conta', 'contas')} com classificação escolhida por você.</span></div>`);
    $('checkBox').innerHTML = items.join('');
  }

  /* ---------- assinaturas ---------- */
  function renderSign() {
    const s = S.d.settings || {};
    $('sResp').value = s.responsavel || ''; $('sCargo').value = s.cargo || ''; $('sCont').value = s.contador || ''; $('sCrc').value = s.crc || ''; $('sLocal').value = s.local || '';
  }
  $('fSign').onsubmit = async e => {
    e.preventDefault();
    try {
      const r = await api(A() + '/dre/settings', { method: 'POST', json: { responsavel: $('sResp').value, cargo: $('sCargo').value, contador: $('sCont').value, crc: $('sCrc').value, local: $('sLocal').value } });
      S.d.settings = r.settings; S.doc === 'bp' ? renderBP() : renderSheet(); toast('Assinaturas salvas.');
    } catch (x) { toast(x.message, true); }
  };

  /* ---------- classificação ---------- */
  function renderMap() {
    const d = S.d, q = $('mapQ').value.trim().toLowerCase();
    const opts = d.lines.map(l => `<option value="${l.key}">${esc(l.label)}</option>`).join('');
    const rows = d.accounts.filter(a => !q || `${a.desc} ${a.code} ${a.cls} ${a.parent}`.toLowerCase().includes(q))
      .sort((x, y) => x.cls.localeCompare(y.cls, 'pt-BR', { numeric: true }));
    $('mapRows').innerHTML = rows.map(a => `<tr class="${a.custom ? 'custom' : ''}"><td>${esc(a.desc)}${a.custom ? '<span class="tagc">alterada</span>' : ''}<small>${esc(a.cls)} · código ${esc(a.code)}${a.parent ? ' · ' + esc(a.parent) : ''}</small></td><td class="r">${acc(a.effect)}</td>
      <td><select data-code="${esc(a.code)}" data-default="${a.default}" aria-label="Linha da DRE para ${esc(a.desc)}">${opts}</select></td></tr>`).join('') || '<tr><td colspan="3" class="muted">Nenhuma conta encontrada.</td></tr>';
    $('mapRows').querySelectorAll('select').forEach(s => {
      const a = d.accounts.find(x => x.code === s.dataset.code); s.value = a.line;
      s.onchange = async () => {
        const line = s.value === s.dataset.default ? '' : s.value;     // voltar à regra apaga a escolha
        try { await api(A() + '/dre/map', { method: 'POST', json: { code: s.dataset.code, line } }); await load(); renderMap(); toast(line ? 'Classificação alterada.' : 'Conta voltou para a regra do plano.'); }
        catch (x) { toast(x.message, true); }
      };
    });
  }
  $('btnMap').onclick = () => { $('mapQ').value = ''; renderMap(); $('dlgMap').showModal(); };
  $('mapQ').oninput = renderMap;

  /* ---------- balancetes ---------- */
  async function renderBalList() {
    try {
      const r = await api(A() + '/reports');
      $('balList').innerHTML = r.balancetes.length ? r.balancetes.map(b => `<li><div><b>${esc(b.start)} a ${esc(b.end)} · ${esc(b.label)}</b>${b.id === S.base ? '<span class="inuse">na tela</span>' : ''}<br><span>${esc(String(b.filename || '').replace(/^[0-9a-f]{8}-/, ''))} · ${esc(b.count)} contas · importado em ${esc(String(b.saved_at || '').slice(0, 10).split('-').reverse().join('/'))}</span></div><button type="button" class="btn danger small" data-id="${esc(b.id)}">Excluir</button></li>`).join('') : '<li class="rep-empty">Nenhum Balancete importado.</li>';
      $('balList').querySelectorAll('[data-id]').forEach(btn => btn.onclick = async () => {
        if (btn.dataset.armed !== '1') { btn.dataset.armed = '1'; btn.textContent = 'Confirmar exclusão'; setTimeout(() => { btn.dataset.armed = ''; btn.textContent = 'Excluir'; }, 4000); return; }
        try { await api(A() + '/reports/balancete/' + enc(btn.dataset.id), { method: 'DELETE' }); if (btn.dataset.id === S.base) S.base = ''; if (btn.dataset.id === S.comp) S.comp = ''; toast('Balancete excluído.'); await renderBalList(); await load(); }
        catch (x) { toast(x.message, true); }
      });
    } catch (x) { $('balList').innerHTML = `<li class="rep-empty">${esc(x.message)}</li>`; }
  }
  function openBal() { $('balStatus').textContent = ''; $('balStatus').className = ''; $('dlgBal').showModal(); renderBalList(); }
  $('btnBal').onclick = openBal;
  async function upload(file) {
    const em = $('balStatus'); em.className = ''; em.textContent = `Lendo "${file.name}"…`;
    try {
      const f = new FormData(); f.append('file', file);
      const r = await api('/api/v5/company/' + enc(S.cid) + '/audit', { method: 'POST', body: f });
      const m = r.metadata || {};
      em.textContent = `Importado: ${m.start} a ${m.end}, ${m.count} contas.`;
      S.base = ''; S.comp = ''; await renderBalList(); await load();
    } catch (x) { em.className = 'err'; em.textContent = x.message; }
  }
  $('balFile').onchange = e => { const f = e.target.files[0]; e.target.value = ''; if (f) upload(f); };
  const dz = $('balDrop');
  dz.addEventListener('dragover', e => { e.preventDefault(); dz.classList.add('over'); });
  dz.addEventListener('dragleave', () => dz.classList.remove('over'));
  dz.addEventListener('drop', e => { e.preventDefault(); dz.classList.remove('over'); if (e.dataTransfer.files[0]) upload(e.dataTransfer.files[0]); });
  $('btnPrint').onclick = () => { if (S.doc === 'bp' && S.bp) { window.print(); return; } if (S.d && S.d.statement && S.d.complete) window.print(); else toast(S.d && S.d.statement ? 'DRE incompleta: importe o Balancete com todos os grupos de resultado.' : 'Importe um Balancete primeiro.', true); };
  $('btnXlsx').addEventListener('click', e => { if (S.doc !== 'bp' && !$('btnXlsx').getAttribute('href')) { e.preventDefault(); toast('DRE incompleta: o Excel só é gerado com receitas e custos/despesas do período.', true); } });

  boot().catch(e => showEmpty('O Saldovera não respondeu', esc(e.message)));
})();
