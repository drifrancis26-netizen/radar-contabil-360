var plur = window.plur || function (n, um, varios) { return n + ' ' + (Number(n) === 1 ? um : varios); }; window.plur = plur;  // v1.9.12: plural de verdade
/* Saldovera — Conciliador de Razão: débitos × créditos de uma conta, conciliação automática
   (mesma data e valor, sem dúvida), sugestões, combinações e conciliação manual N×M. */
(function () {
  'use strict';
  const $ = id => document.getElementById(id);
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const enc = encodeURIComponent;
  const BRL = new Intl.NumberFormat('pt-BR', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  const brl = v => BRL.format(Number(v || 0));
  const sld = v => { const n = Number(v || 0); return n ? BRL.format(Math.abs(n)) + (n > 0 ? ' D' : ' C') : '0,00'; };
  const cents = v => Math.round(Number(v || 0) * 100);
  const val = x => x.anterior ? x.restante : x.valor;      // saldo anterior vale pelo que ainda não foi abatido
  const antSel = () => ['D', 'C'].map(l => [...S.sel[l]].map(k => S.byK[k]).find(x => x && x.anterior)).find(Boolean);
  const dt = iso => iso ? `${iso.slice(8, 10)}/${iso.slice(5, 7)}/${iso.slice(0, 4)}` : '';
  const SIT = { cliente: 'Aguardando o cliente', analise: 'Em análise', ajuste: 'Ajustar no sistema contábil', justificado: 'Justificado' };
  const MES = ['jan', 'fev', 'mar', 'abr', 'mai', 'jun', 'jul', 'ago', 'set', 'out', 'nov', 'dez'];
  const S = { csrf: '', cid: '', contas: [], conta: '', d: null, byK: {}, matches: {}, show: 'open', mes: '', q: '', sel: { D: new Set(), C: new Set() }, last: { D: null, C: null }, origem: 'manual', focus: null, sugChecked: new Set(), qs: { D: '', C: '' }, sort: { D: { col: '', dir: 1 }, C: { col: '', dir: 1 } }, sit: '' };
  /* v3.0.220 (a3): toast único em window.SVToast (sv_ui.js) — 4,5s ok / 9s erro, role=alert. */
  const pref = (k, v) => { try { if (v === undefined) return localStorage.getItem('dmf.razao.' + k); localStorage.setItem('dmf.razao.' + k, v); } catch (_) { return null; } };

  async function api(path, opts = {}) {
    const headers = { ...(opts.headers || {}) };
    if (opts.method && opts.method !== 'GET') headers['x-dmf-csrf'] = S.csrf;
    if (opts.json !== undefined) { headers['content-type'] = 'application/json'; opts = { ...opts, body: JSON.stringify(opts.json) }; }
    const r = await fetch(path, { credentials: 'same-origin', cache: 'no-store', ...opts, headers });
    const b = await r.json().catch(() => ({}));
    if (!r.ok) {
      const d = b.detail; const e = new Error(typeof d === 'string' ? d : (d && d.mensagem) || 'Não foi possível concluir a operação');
      e.avisos = d && d.avisos; throw e;
    }
    return b;
  }
  const A = () => '/api/v14/company/' + enc(S.cid) + '/razao';
  const C = () => A() + '/' + enc(S.conta);

  async function boot() {
    S.csrf = (await fetch('/api/bootstrap', { credentials: 'same-origin', cache: 'no-store' }).then(r => r.json())).csrf;
    S.cid = window.DMF && window.DMF.cid; if (!S.cid) return;
    await loadList(new URLSearchParams(location.search).get('conta') || pref('conta:' + S.cid));
  }

  async function loadList(prefer) {
    const r = await api(A()).catch(e => { window.SVToast(e.message, 'erro'); return { contas: [] }; });
    S.contas = r.contas || [];
    const has = S.contas.length > 0;
    $('empty').hidden = has; $('work').hidden = !has; $('btnXlsx').hidden = !has; $('btnMore').hidden = !has; $('btnCruz').hidden = !has;
    $('accWrap').hidden = S.contas.length < 2;
    if (!has) { S.conta = ''; return; }
    S.conta = S.contas.some(c => c.conta === prefer) ? prefer : S.contas[0].conta;
    opcoesConta();
    await loadConta(true);
  }

  // v3.0.20: busca de conta (código, classificação ou nome, sem acento); a lista mostra quantos lançamentos estão em aberto
  const semAc = t => String(t || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toUpperCase();
  function contasFiltradas() {
    const q = semAc($('accQ').value).trim().split(/\s+/).filter(Boolean);
    return q.length ? S.contas.filter(c => { const t = semAc(`${c.conta} ${c.classificacao} ${c.nome}`); return q.every(p => t.includes(p)); }) : S.contas;
  }
  function opcoesConta() {
    const lista = contasFiltradas(), atual = S.contas.find(c => c.conta === S.conta);
    const opt = c => { const ab = c.lancamentos - c.conciliados; return `<option value="${esc(c.conta)}">${esc(c.classificacao)} · ${esc(c.nome)} (${esc(c.conta)})${ab ? ` · ${ab} em aberto` : ' · tudo conciliado'}</option>`; };
    const mostra = lista.includes(atual) || !atual ? lista : [atual].concat(lista);
    $('selConta').innerHTML = mostra.map(opt).join('');
    $('selConta').value = S.conta;
    $('accN').textContent = $('accQ').value.trim() ? `${plur(lista.length, 'conta encontrada', 'contas encontradas')} de ${S.contas.length}` : (S.contas.length > 1 ? `${S.contas.length} contas` : '');
  }

  async function loadConta(reset) {
    try { S.d = await api(C()); } catch (e) { window.SVToast(e.message, 'erro'); return; }
    pref('conta:' + S.cid, S.conta);
    const u = new URLSearchParams(location.search); u.set('conta', S.conta); history.replaceState(null, '', location.pathname + '?' + u + location.hash);
    S.byK = {}; S.d.itens.forEach(x => { S.byK[x.k] = x; });
    S.matches = {}; S.d.conciliacoes.forEach(m => { S.matches[m.id] = m; });
    if (reset) { clearSel(); S.mes = ''; }
    else { ['D', 'C'].forEach(l => S.sel[l].forEach(k => { if (!S.byK[k] || S.byK[k].conciliacao) S.sel[l].delete(k); })); }
    S.focus = null;
    if (reset) { const q0 = new URLSearchParams(location.search).get('q'); if (q0 && !S.qUsed) { S.qUsed = true; $('q').value = q0; S.q = q0; } }
    header(); revInfo(); months(); render(); tray();
    $('btnXlsx').href = C() + '/abertos.xlsx';
    $('mXEntre').href = A() + '-entre-contas.xlsx?conta=' + enc(S.conta); $('mXEntreTodas').href = A() + '-entre-contas.xlsx';
    $('cruzXlsx').href = A() + '-entre-contas.xlsx?conta=' + enc(S.conta);
    // v3.0.201: avisa os módulos da tela (ex.: conferência de estoque) qual conta está aberta
    document.dispatchEvent(new CustomEvent('sv:razao-conta', { detail: { conta: S.conta, info: S.d.conta, resumo: S.d.resumo } }));
  }

  function header() {
    const c = S.d.conta, r = S.d.resumo;
    $('hCode').textContent = `Conta ${c.conta} · ${c.classificacao}`;
    $('hName').textContent = c.nome; $('hName').title = c.nome;
    if (window.SVContexto) SVContexto.definir({ conta: `${S.conta} · ${c.nome}` });     // v3.0.75: conta em uso na trilha
    $('hPeriod').textContent = `Razão de ${c.inicio} a ${c.fim} · ${r.itens} lançamentos · importado de ${c.filename}`;
    $('nAnt').textContent = sld(r.saldo_anterior); $('nDeb').textContent = brl(r.total_debito); $('nCre').textContent = brl(r.total_credito);
    $('nFim').textContent = sld(r.saldo_final); $('nOpen').textContent = sld(r.diferenca_aberta);
    const done = r.itens - r.itens_abertos, pct = r.itens ? Math.round(done / r.itens * 1000) / 10 : 0;
    $('pBar').style.width = pct + '%';
    $('nOpen').title = 'Saldo anterior ainda não abatido + débitos em aberto − créditos em aberto' + (Number(r.diferencas_justificadas) ? ' + diferenças justificadas' : '') + (Number(r.entre_contas) ? ' + conciliado com outras contas' : '');
    $('pTxt').innerHTML = `<b>${done.toLocaleString('pt-BR')}</b> de ${r.itens.toLocaleString('pt-BR')} lançamentos conciliados (${pct.toLocaleString('pt-BR')}%)` +
      (Number(r.diferencas_justificadas) ? ` · diferenças justificadas ${sld(r.diferencas_justificadas)}` : '') +
      (Number(r.entre_contas) ? ` · com outras contas ${sld(r.entre_contas)} (reclassificar no sistema contábil)` : '');
    $('sugN').textContent = S.d.sugestoes.length; $('btnSug').disabled = !S.d.sugestoes.length;
    $('btnSug').classList.toggle('tem', S.d.sugestoes.length > 0);   // v3.0.1: com sugestões, é a próxima ação da tela
    // v3.0.83: próximo passo da conta, no mesmo desenho do Painel (a ação principal da tela em uma linha)
    (function proximo() {
      const p = $('rzProx'); if (!p) return;
      const ab = r.itens_abertos, ns = S.d.sugestoes.length, rev = S.d.revisao;
      const seta = '<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M5 12h14M13 6l6 6-6 6"/></svg>';
      let txt, sub, bot;
      if (ns) { txt = `${plur(ns, 'sugestão de par pronta', 'sugestões de pares prontas')} para revisar`; sub = `${plur(ab, 'lançamento ainda em aberto', 'lançamentos ainda em aberto')}`; bot = `<button type="button" class="px-ir" data-rzp="sug">Revisar sugestões${seta}</button>`; }
      else if (ab) { txt = `${plur(ab, 'lançamento em aberto', 'lançamentos em aberto')} · saldo ${esc(sld(r.diferenca_aberta))}`; sub = 'Nenhum par automático sobrou: concilie à mão, anote o que falta ou envie a composição ao cliente.'; bot = `<a class="px-ir" href="${esc($('btnXlsx').href)}">Excel em aberto${seta}</a>`; }
      else if (!rev) { txt = 'Todos os lançamentos conciliados'; sub = 'Falta só registrar a revisão desta conta.'; bot = `<button type="button" class="px-ir" data-rzp="rev">Marcar como revisada${seta}</button>`; }
      else { p.hidden = true; return; }
      p.innerHTML = `<div class="px-txt"><span>Próximo passo</span><b>${esc(txt)}</b><small>${esc(sub)}</small></div>${bot}`;
      p.hidden = false;
      p.querySelectorAll('[data-rzp]').forEach(b => { b.onclick = () => (b.dataset.rzp === 'sug' ? $('btnSug') : $('mReview')).click(); });
    })();
    const o = S.d.orfas || [];
    $('orfas').hidden = !o.length;
    $('orfas').textContent = o.length ? `${plur(o.length, 'conciliação feita antes refere', 'conciliações feitas antes referem')}-se a lançamentos que não estão neste Razão (período menor ou lançamento alterado no sistema contábil). Elas ficam guardadas e voltam se o lançamento reaparecer.` : '';
  }

  function months() {
    const ms = [...new Set(S.d.itens.map(x => x.data.slice(0, 7)))].sort();
    $('selMes').innerHTML = '<option value="">Todo o período</option>' + ms.map(m => `<option value="${m}">${MES[+m.slice(5) - 1]}/${m.slice(0, 4)}</option>`).join('');
    $('selMes').value = S.mes;
  }

  function visible(x) {
    if (S.show === 'open' && x.conciliacao) return false;
    if (S.show === 'done' && !x.conciliacao) return false;
    if (S.show === 'entre' && !(x.conciliacao && (S.matches[x.conciliacao] || {}).tipo === 'entre_contas')) return false;
    if (S.mes && x.data.slice(0, 7) !== S.mes) return false;
    if (S.q && !busca(x, S.q)) return false;
    if (S.qs[x.lado] && !busca(x, S.qs[x.lado])) return false;
    if (S.sit) { const n = (S.d.notas || {})[x.k]; if (S.sit === '*' ? !n : S.sit === '-' ? !!n : !n || n.status !== S.sit) return false; }
    return true;
  }

  /* Busca: cada palavra precisa aparecer (histórico, número, contrapartida ou data), sem
     diferenciar acento nem maiúscula. Um número também procura o valor: "1.500,00" acha o valor exato,
     "1500" de 1.500,00 a 1.500,99, "1.5" os valores que começam assim; ">5000", "<=100" e "1000-2000" são faixas. */
  const norm = t => String(t || '').toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '');
  const numero = t => { t = t.replace(/^r\$/, ''); if (!/^\d[\d.]*(,\d{0,2})?$|^\d+\.\d{1,2}$/.test(t)) return null; return Number(/,/.test(t) || /\.\d{3}(\.|$)/.test(t) ? t.replace(/\./g, '').replace(',', '.') : t); };
  function termo(x, t, hay) {
    const v = cents(val(x)) / 100;
    let m = /^(>=|<=|>|<)(.+)$/.exec(t);
    if (m) { const n = numero(m[2]); if (n === null) return hay.includes(t); return m[1] === '>' ? v > n : m[1] === '<' ? v < n : m[1] === '>=' ? v >= n : v <= n; }
    m = /^([\d.,]+)-([\d.,]+)$/.exec(t);
    if (m && numero(m[1]) !== null && numero(m[2]) !== null) { const a = numero(m[1]), b = numero(m[2]); return v >= Math.min(a, b) && v <= Math.max(a, b); }
    if (hay.includes(t)) return true;
    const n = numero(t);
    if (n === null) return false;
    return Math.round(n * 100) === Math.round(v * 100) || (!/,/.test(t) && Math.trunc(v) === n) || (/[.,]/.test(t) && brl(v).startsWith(t));   // 1500 → 1.500,00 a 1.500,99; 1.5 → começa com 1.5
  }
  function busca(x, q) {
    const hay = norm([x.anterior ? 'saldo anterior' : x.historico, x.numero, x.contrapartida, dt(x.data)].join(' '));
    return norm(q).split(/\s+/).filter(Boolean).every(t => termo(x, t, hay));
  }

  /* Ordenação por coluna, independente em cada lado. O saldo anterior fica sempre no topo. */
  const COMPARA = {
    data: (a, b) => a.data.localeCompare(b.data),
    historico: (a, b) => norm(a.historico).localeCompare(norm(b.historico), 'pt-BR'),
    valor: (a, b) => cents(val(a)) - cents(val(b)),
  };
  function ordena(rows, l) {
    const o = S.sort[l]; if (!o.col || !COMPARA[o.col]) return rows;
    const ix = new Map(rows.map((x, i) => [x.k, i]));
    return rows.slice().sort((a, b) => ((!!b.anterior) - (!!a.anterior)) || (COMPARA[o.col](a, b) * o.dir) || (ix.get(a.k) - ix.get(b.k)));
  }
  function cabecalhos() {
    document.querySelectorAll('.sc-cols[data-side]').forEach(h => {
      const o = S.sort[h.dataset.side];
      h.querySelectorAll('[data-sort]').forEach(b => {
        const on = o.col === b.dataset.sort;
        b.classList.toggle('on', on); b.dataset.dir = on ? (o.dir > 0 ? 'asc' : 'desc') : '';
        b.setAttribute('aria-sort', on ? (o.dir > 0 ? 'ascending' : 'descending') : 'none');
        const nome = b.textContent.trim(), txt = b.dataset.sort === 'valor' ? ['do menor para o maior', 'do maior para o menor'] : b.dataset.sort === 'data' ? ['do mais antigo para o mais recente', 'do mais recente para o mais antigo'] : ['de A a Z', 'de Z a A'];
        b.title = on ? `${nome}: ${o.dir > 0 ? txt[0] : txt[1]}. Clique para inverter.` : `Ordenar por ${nome.toLowerCase()}`;
      });
    });
  }

  function hintSet() {
    // um lado selecionado: destaca no outro lado o valor igual ao total da seleção (ou a um item dela)
    const d = S.sel.D.size, c = S.sel.C.size;
    if ((d && c) || (!d && !c)) return { side: '', vals: new Set() };
    const side = d ? 'C' : 'D', from = d ? S.sel.D : S.sel.C, vals = new Set();
    let tot = 0; from.forEach(k => { const v = cents(val(S.byK[k])); tot += v; vals.add(v); });
    vals.add(tot);
    return { side, vals };
  }

  function rowHtml(x, hint) {
    const m = x.conciliacao && S.matches[x.conciliacao];
    const sel = S.sel[x.lado].has(x.k);
    const focus = S.focus && m && S.focus === m.id;
    const tag = m ? `<span class="tag${Number(m.diferenca) && m.tipo !== 'entre_contas' ? ' dif' : ''}">${m.tipo === 'automatica' ? 'automática' : m.tipo === 'nota' ? 'pela nota' : m.tipo === 'sugestao' ? 'sugestão' : m.tipo === 'combinacao' ? 'combinação' : m.tipo === 'entre_contas' ? 'entre contas' : 'manual'}${m.debitos.length + m.creditos.length > 2 ? ` ${m.debitos.length}×${m.creditos.length}` : ''}</span>` : '';
    const cls = ['row', m ? 'done' : '', x.anterior ? 'ant' : '', !m && hint ? 'hint' : '', focus ? 'focus' : ''].filter(Boolean).join(' ');
    const nt = (S.d.notas || {})[x.k];
    const sit = nt && nt.status ? `<span class="sit sit-${esc(nt.status)}">${esc(SIT[nt.status] || '')}</span>` : '';
    const obs = nt && nt.nota ? `<span class="obs" title="${esc(nt.nota)}">${esc(nt.nota)}</span>` : '';
    const sub = x.anterior ? `${Number(x.abatido) ? `abatido R$ ${brl(x.abatido)} de R$ ${brl(x.valor)}` : 'selecione com lançamentos do outro lado para abater'}${sit}`
      : `nº ${esc(x.numero)}${x.contrapartida ? ' · c/p ' + esc(x.contrapartida) : ''}${tag}${sit}`;
    const ann = m ? '' : `<button type="button" class="ann${nt ? ' on' : ''}" data-ann="${esc(x.k)}" title="${nt ? 'Ver ou mudar a anotação' : 'Anotar (situação, observação)'}" aria-label="Anotar lançamento"><svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4 20h4L19 9l-4-4L4 16v4z"/><path d="M13.5 6.5l4 4"/></svg></button>`;
    return `<li class="${cls}${nt ? ' noted' : ''}" role="option" aria-selected="${sel}" tabindex="-1" data-k="${esc(x.k)}" title="${esc(x.historico)}"><span class="ck" aria-hidden="true"></span><span class="dt">${dt(x.data)}</span><span class="hs"><b>${esc(x.anterior ? 'Saldo anterior' : x.historico || '—')}</b><span>${sub}</span>${obs}</span><span class="vl">${brl(val(x))}${ann}</span></li>`;
  }

  // v3.0.1: lista vazia diz por que está vazia e qual é a próxima ação
  function vazio(l) {
    const lado = l === 'D' ? 'débito' : 'crédito', todos = S.d.itens.filter(x => x.lado === l);
    const busca = S.q || S.qs[l], filtro = S.mes || S.sit;
    let txt, acao = '';
    if (!todos.length) txt = `Este razão não tem lançamentos a ${lado}.`;
    else if (busca) { txt = `Nenhum ${lado} com “${esc(S.qs[l] || S.q)}”.`; acao = `<button type="button" class="btn ghost small" data-vz="busca" data-side="${l}">Limpar busca</button>`; }
    else if (S.show === 'open' && !todos.some(x => !x.conciliacao && (!S.mes || x.data.slice(0, 7) === S.mes))) {
      txt = `<b>Tudo conciliado deste lado.</b> Nenhum ${lado} em aberto${S.mes ? ' neste mês' : ''}.`; acao = `<button type="button" class="btn ghost small" data-vz="done">Ver conciliados</button>`;
    } else if (filtro) { txt = `Nenhum ${lado} com esses filtros.`; acao = `<button type="button" class="btn ghost small" data-vz="filtros">Limpar filtros</button>`; }
    else txt = S.show === 'entre' ? `Nenhum ${lado} conciliado entre contas. Use <b>Cruzar contas</b> para procurar.` : `Nenhum ${lado} ${S.show === 'done' ? 'conciliado ainda' : 'para mostrar'}.`;
    return `<li class="none"><span>${txt}</span>${acao}</li>`;
  }
  function render() {
    const h = hintSet(); cabecalhos();
    ['D', 'C'].forEach(l => {
      const rows = ordena(S.d.itens.filter(x => x.lado === l && visible(x)), l);
      const list = $('list' + l), top = list.scrollTop;
      list.innerHTML = rows.length ? rows.map(x => rowHtml(x, h.side === l && h.vals.has(cents(x.valor)))).join('') : vazio(l);
      list.scrollTop = top;
      const tot = rows.reduce((s, x) => s + cents(val(x)), 0) / 100;
      $('sum' + l).textContent = `${rows.length.toLocaleString('pt-BR')} · R$ ${brl(tot)}`;
    });
  }

  /* v3.0.87: clicar numa linha só muda seleção, destaque de valor igual no outro lado e foco. Em vez de redesenhar
     milhares de linhas (3 s por clique num PC comum com 5 mil lançamentos), ajusta só os atributos nas linhas que já
     estão na tela. O resultado é o mesmo do render(): o teste visual compara os dois. */
  function marcar() {
    const h = hintSet();
    ['D', 'C'].forEach(l => {
      const set = S.sel[l], comHint = h.side === l;
      for (const li of $('list' + l).children) {
        const k = li.dataset.k; if (!k) continue;
        const x = S.byK[k]; if (!x) continue;
        const sel = String(set.has(k));
        if (li.getAttribute('aria-selected') !== sel) li.setAttribute('aria-selected', sel);
        const m = x.conciliacao && S.matches[x.conciliacao];
        const hint = !m && comHint && h.vals.has(cents(x.valor));
        if (li.classList.contains('hint') !== hint) li.classList.toggle('hint', hint);
        const foco = !!(S.focus && m && S.focus === m.id);
        if (li.classList.contains('focus') !== foco) li.classList.toggle('focus', foco);
      }
    });
  }

  function tray() {
    const d = [...S.sel.D].reduce((s, k) => s + cents(val(S.byK[k])), 0), c = [...S.sel.C].reduce((s, k) => s + cents(val(S.byK[k])), 0);
    const any = S.sel.D.size + S.sel.C.size > 0, both = S.sel.D.size && S.sel.C.size, ant = antSel();
    $('tray').hidden = !any; if (any) $('trayInfo').hidden = true;
    $('tD1').textContent = `${S.sel.D.size} · ${brl(d / 100)}`; $('tC1').textContent = `${S.sel.C.size} · ${brl(c / 100)}`;
    const dif = d - c; $('tDif').textContent = brl(dif / 100);
    const outro = ant ? (ant.lado === 'D' ? c : d) : 0, cabe = ant && outro <= cents(ant.restante) && S.sel[ant.lado].size === 1;
    $('tDif').parentElement.className = 't-dif' + (both ? (dif === 0 || cabe ? ' zero' : ' diff') : '');
    $('tDifL').textContent = ant && both ? 'Restará no saldo anterior' : 'Diferença';
    if (ant && both) $('tDif').textContent = brl((cents(ant.restante) - outro) / 100);
    $('btnMatch').disabled = !both || (ant && !cabe);
    $('btnMatch').textContent = ant ? (cabe || !both ? 'Abater do saldo anterior' : 'Excede o saldo anterior') : both && dif !== 0 ? 'Conciliar com diferença' : 'Conciliar';
    $('btnComb').disabled = !((S.sel.D.size > 0) !== (S.sel.C.size > 0)) || !!ant;
  }

  function clearSel() { S.sel.D.clear(); S.sel.C.clear(); S.origem = 'manual'; }

  function clickRow(li, ev) {
    const x = S.byK[li.dataset.k]; if (!x) return;
    if (x.conciliacao) { showMatch(x.conciliacao); return; }
    S.focus = null; $('trayInfo').hidden = true; S.origem = 'manual';
    const set = S.sel[x.lado];
    if (ev.shiftKey && S.last[x.lado]) {
      const keys = [...$('list' + x.lado).querySelectorAll('.row:not(.done)')].map(e => e.dataset.k);
      const a = keys.indexOf(S.last[x.lado]), b = keys.indexOf(x.k);
      if (a >= 0 && b >= 0) keys.slice(Math.min(a, b), Math.max(a, b) + 1).forEach(k => set.add(k));
    } else if (set.has(x.k)) set.delete(x.k); else set.add(x.k);
    S.last[x.lado] = x.k;
    marcar(); tray();
  }

  function showMatch(id) {
    const m = S.matches[id]; if (!m) return;
    S.focus = id; clearSel(); render(); tray();
    const fmt = ks => ks.map(k => S.byK[k]).filter(Boolean).map(x => x.anterior ? 'saldo anterior' : `${dt(x.data)} R$ ${brl(x.valor)}`).join(', ');
    const tipo = { automatica: 'Automática (mesma data e valor)', nota: `Automática pela nota (${m.nota || 'mesmo número'}, mesma soma dos dois lados)`, sugestao: 'Sugestão aceita', combinacao: 'Combinação', manual: 'Manual', saldo_anterior: 'Abatimento do saldo anterior', entre_contas: 'Entre contas' }[m.tipo] || m.tipo;
    // v3.0.20: entre contas, o outro lado está na outra conta (a nota diz qual); desfazer aqui desfaz os dois lados
    $('infoTxt').innerHTML = `<b style="color:#fff">${esc(tipo)}</b> · ${esc(m.criado_em.slice(0, 16).replace('T', ' '))}<br>Débitos: ${esc(fmt(m.debitos) || '—')}<br>Créditos: ${esc(fmt(m.creditos) || '—')}` +
      (m.tipo === 'entre_contas' ? `<br>${esc(m.nota)}` : Number(m.diferenca) ? `<br>Diferença ${brl(m.diferenca)} — ${esc(m.nota)}` : '');
    $('trayInfo').hidden = false;
    // traz para a vista os lançamentos da conciliação nos dois lados
    ['D', 'C'].forEach(l => { const el = $('list' + l).querySelector('.row.focus'); if (el) el.scrollIntoView({ block: 'nearest' }); });
  }

  async function match() {
    const deb = [...S.sel.D], cre = [...S.sel.C];
    const dif = deb.reduce((s, k) => s + cents(val(S.byK[k])), 0) - cre.reduce((s, k) => s + cents(val(S.byK[k])), 0);
    let nota = '';
    if (dif !== 0 && !antSel()) {
      $('noteTxt').textContent = `Débitos e créditos selecionados diferem em R$ ${brl(Math.abs(dif) / 100)} (${dif > 0 ? 'débitos maiores' : 'créditos maiores'}). A conciliação fica registrada com essa diferença e a justificativa.`;
      $('noteIn').value = ''; $('dlgNote').showModal();
      const ok = await new Promise(res => $('dlgNote').addEventListener('close', () => res($('dlgNote').returnValue === 'ok'), { once: true }));
      if (!ok) return; nota = $('noteIn').value.trim();
    }
    try {
      await api(C() + '/conciliar', { method: 'POST', json: { debitos: deb, creditos: cre, nota, origem: S.origem } });
      window.SVToast(antSel() ? 'Abatido do saldo anterior.' : `Conciliado: ${plur(deb.length, 'débito', 'débitos')} × ${plur(cre.length, 'crédito', 'créditos')}.`);
      clearSel(); await loadConta(false);
    } catch (e) { window.SVToast(e.message, 'erro'); }
  }

  async function combine() {
    const side = S.sel.D.size ? 'D' : 'C', keys = [...S.sel[side]];
    const tot = keys.reduce((s, k) => s + cents(S.byK[k].valor), 0) / 100;
    let r; try { r = await api(C() + '/combinar', { method: 'POST', json: { chaves: keys } }); } catch (e) { window.SVToast(e.message, 'erro'); return; }
    const other = side === 'D' ? 'créditos' : 'débitos';
    $('combTxt').innerHTML = r.combinacoes.length
      ? `Conjuntos de ${other} em aberto que somam exatamente <b>R$ ${brl(tot)}</b>, até 180 dias de distância. Os que têm nome em comum no histórico aparecem primeiro. Coincidência de soma não prova que é o mesmo título — confira antes de conciliar.`
      : `Nenhum conjunto de até 5 ${other} em aberto soma exatamente R$ ${brl(tot)} em 180 dias. Selecione os lançamentos manualmente ou concilie com diferença justificada.`;
    $('combList').innerHTML = r.combinacoes.map((ks, i) => `<li><ul>${ks.map(k => { const x = S.byK[k]; return `<li><span>${dt(x.data)}</span><span title="${esc(x.historico)}">${esc(x.historico)}</span><span>${brl(x.valor)}</span></li>`; }).join('')}</ul><button type="button" class="btn ghost small" data-i="${i}">Selecionar</button></li>`).join('');
    $('combList').onclick = ev => {
      const b = ev.target.closest('button[data-i]'); if (!b) return;
      const ks = r.combinacoes[+b.dataset.i], o = side === 'D' ? 'C' : 'D';
      S.sel[o].clear(); ks.forEach(k => S.sel[o].add(k)); S.origem = 'combinacao';
      if (S.show === 'done') setShow('open');
      $('dlgComb').close(); render(); tray();
      const el = $('list' + o).querySelector('.row[aria-selected="true"]'); if (el) el.scrollIntoView({ block: 'center' });
    };
    $('dlgComb').showModal();
  }

  function openSug() {
    const s = S.d.sugestoes;
    // já vêm marcadas só as mais seguras: mesma data, ou nome/CPF/CNPJ em comum no histórico
    S.sugChecked = new Set(s.map((p, i) => (p.afinidade > 0 || p.dias === 0) ? i : -1).filter(i => i >= 0));
    $('sugRows').innerHTML = s.map((p, i) => {
      const d = S.byK[p.debito], c = S.byK[p.credito];
      return `<tr><td><input type="checkbox" data-i="${i}"${S.sugChecked.has(i) ? ' checked' : ''} aria-label="Conciliar este par"></td><td>${dt(d.data)}<small title="${esc(d.historico)}">${esc(d.historico)}</small></td><td>${dt(c.data)}<small title="${esc(c.historico)}">${esc(c.historico)}</small></td><td class="r">${brl(d.valor)}${p.afinidade ? '<br><span class="tagname">mesmo nome</span>' : ''}</td><td class="r">${p.dias}</td></tr>`;
    }).join('');
    sugCount(); $('dlgSug').showModal();
  }
  function sugCount() {
    const n = S.sugChecked.size; $('sugSel').textContent = `${n} de ${plur(S.d.sugestoes.length, 'marcada', 'marcadas')}`; $('sugOk').disabled = !n;
    $('sugAll').checked = n === S.d.sugestoes.length && n > 0;
  }

  function setShow(v) {
    S.show = v; [...$('segShow').children].forEach(b => b.setAttribute('aria-checked', String(b.dataset.v === v)));
    render();
  }

  // v3.0.137: importação em segundo plano com andamento (Razão grande passava do tempo limite do link online).
  // Servidor sem a rota nova (404/405): volta para a importação direta, como antes.
  async function importarArquivo(fd, mostrar) {
    const r0 = await fetch(A() + '/importacoes', { method: 'POST', body: fd, credentials: 'same-origin', cache: 'no-store', headers: { 'x-dmf-csrf': S.csrf } });
    if (r0.status === 404 || r0.status === 405) { mostrar('lendo e conferindo o saldo linha a linha…'); return api(A(), { method: 'POST', body: fd }); }
    const b0 = await r0.json().catch(() => ({}));
    if (!r0.ok) { const d = b0.detail; const e = new Error(typeof d === 'string' ? d : (d && d.mensagem) || 'Não foi possível enviar o arquivo'); e.avisos = d && d.avisos; throw e; }
    const inicio = Date.now(); let falhas = 0;
    for (;;) {
      await new Promise(ok => setTimeout(ok, 1200));
      let j; try { j = await api(A() + '/importacoes/' + enc(b0.id)); falhas = 0; }
      catch (e) { if (++falhas >= 5) throw e; continue; }       // oscilação do link: tenta de novo
      if (j.etapa === 'concluida') return j.resultado;
      if (j.etapa === 'erro') { const d = j.detail; const e = new Error(typeof d === 'string' ? d : (d && d.mensagem) || 'Não foi possível importar'); e.avisos = d && d.avisos; throw e; }
      const seg = Math.round((Date.now() - inicio) / 1000), t = seg >= 60 ? `${Math.floor(seg / 60)} min ${seg % 60} s` : `${seg} s`;
      if (j.etapa === 'lendo' && j.paginas && !j.paginas_lidas) mostrar(`lendo as ${j.paginas} páginas do PDF · ${t}`);
      else if (j.etapa === 'lendo' && j.paginas) {
        const pct = Math.floor(100 * (j.paginas_lidas || 0) / j.paginas), resta = j.paginas_lidas ? Math.round(seg * (j.paginas - j.paginas_lidas) / j.paginas_lidas) : null;
        mostrar(`lendo página ${j.paginas_lidas || 0} de ${j.paginas} (${pct}%) · ${t}` + (resta != null && resta > 5 ? ` · faltam cerca de ${resta >= 60 ? Math.round(resta / 60) + ' min' : resta + ' s'}` : ''));
      } else if (j.etapa === 'gravando') mostrar(`saldo conferido; gravando ${j.contas_gravadas ? j.contas_gravadas + ' de ' : ''}${plur(j.contas || 0, 'conta', 'contas')} e conciliando o automático · ${t}`);
      else mostrar(`lendo… · ${t}`);
    }
  }

  // v3.0.20: um ou mais arquivos (PDF ou Excel), um de cada vez; o que falhar não impede os outros
  async function upload(files) {
    files = [...(files || [])]; if (!files.length) return;
    const st = $('impStatus'); st.className = ''; const linhas = []; let primeira = null, erros = 0;
    /* v3.0.220 (a9/R5): spinner + "arquivo X de N" enquanto lê (antes: só texto parado). */
    const mostra = txt => { st.innerHTML = '<span class="spinner" aria-hidden="true"></span> ' + esc(txt).replace(/\n/g, '<br>'); };
    for (let fi = 0; fi < files.length; fi++) {
      const file = files[fi];
      mostra(linhas.concat(`Lendo arquivo ${fi + 1} de ${files.length} — ${file.name}…`).join('\n'));
      const fd = new FormData(); fd.append('file', file);
      try {
        const r = await importarArquivo(fd, msg => { mostra(linhas.concat(`${file.name}: ${msg}`).join('\n')); });
        if (!primeira && r.contas[0]) primeira = r.contas[0].conta;
        const n = r.contas.length;
        linhas.push(n > 3 ? `${file.name}: ${plur(n, 'conta', 'contas')}, ${r.contas.reduce((a, c) => a + c.lancamentos, 0)} lançamentos, ${r.contas.reduce((a, c) => a + c.automaticas, 0)} conciliados automaticamente.`
          : r.contas.map(c => `Conta ${c.conta} – ${c.nome}: ${c.lancamentos} lançamentos, ${c.automaticas} conciliados automaticamente.`).join('\n'));
        const cc = r.centro_custo;      // v3.0.141: Razão emitido com quebra por centro de custo
        if (cc) linhas.push(cc.erro ? `${file.name}: centros de custo não foram para a Controladoria (${cc.erro}).`
          : `${file.name}: ${cc.linhas.toLocaleString('pt-BR')} lançamentos de resultado em ${cc.centros} centros de custo foram para a Controladoria (filtro por centro de custo).`);
      } catch (e) {
        erros++; linhas.push(`${file.name}: ${e.message}` + (e.avisos && e.avisos.length ? '\n' + e.avisos.slice(0, 4).join('\n') : ''));
      }
    }
    st.className = erros ? 'err' : ''; st.textContent = linhas.join('\n');
    $('file').value = '';
    if (primeira) {
      window.SVToast(erros ? 'Parte dos arquivos importada; veja os avisos.' : (files.length > 1 ? 'Razões importados e conferidos com os saldos dos relatórios.' : 'Razão importado e conferido com os saldos do relatório.'));
      if (!erros) setTimeout(() => $('dlgImport').close(), 900);
      listaArquivos();
      await loadList(primeira);
    }
  }

  /* v3.0.20: cruzamento com outras contas (mesma nota, lados opostos, mesmo fornecedor, mesma soma) */
  async function openCruz() {
    S.cruz = null; $('cruzRows').innerHTML = ''; $('cruzResumo').textContent = 'Procurando nas outras contas importadas…'; $('cruzEsp').hidden = true;
    $('cruzOk').disabled = true; if (!$('dlgCruz').open) $('dlgCruz').showModal();
    try {
      const com = $('cruzCom').value.trim();
      S.cruz = await api(C() + '/cruzamento' + (com ? '?com=' + encodeURIComponent(com) : ''));
    } catch (e) { $('cruzResumo').textContent = e.message; return; }
    const v = S.cruz, s = v.sugestoes;
    S.cruzChecked = new Set(s.map((g, i) => g.confianca === 'nome_diferente' ? -1 : i).filter(i => i >= 0));   // fracas vêm desmarcadas
    const fr = s.filter(g => g.confianca === 'nome_diferente');
    $('cruzResumo').innerHTML = v.contas_cruzadas ? `${plur(s.length, 'par encontrado', 'pares encontrados')} em ${plur(v.contas_cruzadas, 'outra conta', 'outras contas')}, somando <b>R$ ${brl(v.valor_sugerido)}</b>.` +
      (fr.length ? ` ${plur(fr.length, 'deles tem', 'deles têm')} nome diferente (desmarcados).` : '') +
      (v.ambiguas ? ` ${plur(v.ambiguas, 'nota com mais de um candidato ficou', 'notas com mais de um candidato ficaram')} de fora.` : '') +
      (v.cruzamentos.length ? ` Já conciliados entre contas: ${v.cruzamentos.length}.` : '')
      : 'Importe o Razão da outra conta (ex.: Fornecedores) para cruzar.';
    const lado = x => x.lado === 'D' ? 'D' : 'C';
    const cel = xs => xs.map(x => `${dt(x.data)} · ${lado(x)} ${brl(x.valor)}<small title="${esc(x.historico)}">${esc(x.historico)}</small>`).join('');
    $('cruzRows').innerHTML = s.map((g, i) => `<tr class="${g.confianca === 'nome_diferente' ? 'fraca' : ''}"><td><input type="checkbox" data-i="${i}"${S.cruzChecked.has(i) ? ' checked' : ''} aria-label="Conciliar este par"></td><td>${cel(g.a)}</td>` +
      `<td><small class="conta">${esc(g.conta_b)} · ${esc(g.nome_b)}</small>${cel(g.b)}</td><td class="r">${brl(g.valor)}<br><span class="tagname">NF ${esc(g.nota)}</span>` +
      `${g.confianca === 'nome_diferente' ? '<br><span class="tagname fraca">nome diferente</span>' : ''}</td></tr>`).join('');
    const dup = v.duplicidade || [];
    $('cruzDup').hidden = !dup.length;
    if (dup.length) {
      $('cruzDupT').textContent = `${plur(dup.length, 'possível pagamento em duplicidade', 'possíveis pagamentos em duplicidade')}: a nota já está baixada na conta do fornecedor (R$ ${brl(dup.reduce((a, d) => a + Number(d.valor), 0).toFixed(2))})`;
      $('cruzDupList').innerHTML = dup.map(d => `<li>${dt(d.data)} · R$ ${brl(d.valor)} · NF ${esc(d.nota)} — ${esc(d.historico)}<br><small>Já baixada em ${esc(d.conta_b)} ${esc(d.nome_b)} (${dt(d.data_b)}): ${esc(d.historico_b)}</small></li>`).join('');
    }
    const e = v.espelho;
    if (e.conferidos || e.faltando_total) {
      $('cruzEsp').hidden = false;
      $('cruzEspT').textContent = e.faltando_total ? `Conferência entre os Razões: ${e.conferidos} lançamentos batem nos dois; ${plur(e.faltando_total, 'não aparece', 'não aparecem')} na conta de contrapartida`
        : `Conferência entre os Razões: os ${plur(e.conferidos, 'lançamento', 'lançamentos')} com contrapartida numa conta importada aparecem nos dois relatórios.`;
      $('cruzEspList').innerHTML = e.faltando.map(x => `<li>${dt(x.data)} nº ${esc(x.numero)} · ${x.lado} ${brl(x.valor)} · contrapartida ${esc(x.contrapartida)} ${esc(x.nome_contrapartida)} — ${esc(x.historico)}</li>`).join('');
    }
    cruzCount();
  }
  function cruzCount() {
    const n = S.cruzChecked ? S.cruzChecked.size : 0, t = S.cruz ? S.cruz.sugestoes.length : 0;
    $('cruzSel').textContent = t ? `${n} de ${plur(t, 'marcado', 'marcados')}` : ''; $('cruzOk').disabled = !n; $('cruzAll').checked = n === t && n > 0;
  }

  // eventos
  ['listD', 'listC'].forEach(id => $(id).addEventListener('click', ev => {
    const a = ev.target.closest('[data-ann]'); if (a) { ev.stopPropagation(); openAnn(a.dataset.ann); return; }
    const li = ev.target.closest('.row'); if (li) clickRow(li, ev);
  }));
  /* v3.0.220 (a8/R2): setas ↑/↓ andam entre linhas, Espaço seleciona, Enter abre o detalhe (SVListNav). */
  if (window.SVListNav) { window.SVListNav($('listD'), '.row'); window.SVListNav($('listC'), '.row'); }
  $('selSit').addEventListener('change', e => { S.sit = e.target.value; render(); });

  /* anotação de um lançamento em aberto */
  let annK = '';
  function openAnn(k) {
    const x = S.byK[k]; if (!x) return; annK = k;
    const nt = (S.d.notas || {})[k] || {};
    $('annWhat').textContent = `${dt(x.data)} · ${x.anterior ? 'Saldo anterior' : (x.historico || '').slice(0, 90)} · R$ ${brl(val(x))} (${x.lado === 'D' ? 'débito' : 'crédito'})`;
    $('annSit').value = nt.status || ''; $('annTxt').value = nt.nota || ''; $('annDel').hidden = !nt.status && !nt.nota;
    $('dlgAnn').showModal(); setTimeout(() => $('annSit').focus(), 30);
  }
  async function saveAnn(status, nota) {
    try { await api(C() + '/nota', { method: 'POST', json: { k: annK, status, nota } }); $('dlgAnn').close(); await loadConta(false); window.SVToast(status || nota ? 'Anotação salva.' : 'Anotação removida.'); }
    catch (e) { window.SVToast(e.message, 'erro'); }
  }
  $('fAnn').addEventListener('submit', ev => { if (ev.submitter && ev.submitter.value === 'ok') { ev.preventDefault(); saveAnn($('annSit').value, $('annTxt').value.trim()); } });
  $('annDel').addEventListener('click', () => saveAnn('', ''));

  /* revisão da conta */
  function revInfo() {
    const r = S.d.revisao, el = $('revInfo');
    el.hidden = !r; if (!r) { $('mReview').textContent = 'Marcar conta como revisada'; return; }
    const em = new Date(r.em); const quando = isNaN(em) ? r.em : em.toLocaleString('pt-BR', { day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit' });
    el.className = 'rev' + (r.mudou ? ' changed' : '');
    el.innerHTML = r.mudou ? `<b>Revisada por ${esc(r.revisor)}</b> em ${esc(quando)} · <b>houve mudanças depois</b> (na revisão: saldo em aberto ${sld(r.saldo_aberto)}, ${r.itens_abertos} em aberto). <button type="button" class="link" id="revAgain">Revisar de novo</button>`
      : `<b>Revisada por ${esc(r.revisor)}</b> em ${esc(quando)} · saldo em aberto ${sld(r.saldo_aberto)}${r.nota ? ' · ' + esc(r.nota) : ''}`;
    const again = $('revAgain'); if (again) again.onclick = openRev;
    $('mReview').textContent = 'Revisão da conta…';
  }
  function openRev() {
    const r = S.d.resumo; $('menuMore').hidden = true;
    $('revWhat').textContent = `Conta ${S.d.conta.conta} · ${S.d.conta.nome} · saldo em aberto ${sld(r.diferenca_aberta)} · ${plur(r.itens_abertos, 'lançamento', 'lançamentos')} em aberto`;
    $('revName').value = (S.d.revisao && S.d.revisao.revisor) || pref('revisor') || ''; $('revNote').value = '';
    $('revDel').hidden = !S.d.revisao; $('dlgRev').showModal(); setTimeout(() => $('revName').focus(), 30);
  }
  $('mReview').addEventListener('click', openRev);
  $('fRev').addEventListener('submit', async ev => {
    if (!ev.submitter || ev.submitter.value !== 'ok') return; ev.preventDefault();
    const nome = $('revName').value.trim(); if (nome.length < 2) { $('revName').focus(); return; }
    try { await api(C() + '/revisao', { method: 'POST', json: { revisor: nome, nota: $('revNote').value.trim() } }); pref('revisor', nome); $('dlgRev').close(); await loadConta(false); window.SVToast('Conta marcada como revisada.'); }
    catch (e) { window.SVToast(e.message, 'erro'); }
  });
  $('revDel').addEventListener('click', async () => { try { await api(C() + '/revisao', { method: 'DELETE' }); $('dlgRev').close(); await loadConta(false); window.SVToast('Revisão desfeita.'); } catch (e) { window.SVToast(e.message, 'erro'); } });

  /* atalhos: Enter concilia a seleção, Esc limpa, / vai para a busca */
  document.addEventListener('keydown', ev => {
    if (document.querySelector('dialog[open]')) return;
    const t = ev.target, typing = t && (t.tagName === 'INPUT' || t.tagName === 'TEXTAREA' || t.tagName === 'SELECT' || t.isContentEditable);
    if (ev.key === '/' && !typing) { ev.preventDefault(); $('q').focus(); return; }
    if (typing) return;
    if (ev.key === 'Enter' && !$('tray').hidden && !$('btnMatch').disabled) { ev.preventDefault(); $('btnMatch').click(); }
    else if (ev.key === 'Escape' && (S.sel.D.size || S.sel.C.size)) { ev.preventDefault(); clearSel(); marcar(); tray(); }
  });
  $('selConta').addEventListener('change', e => { S.conta = e.target.value; loadConta(true); });
  $('accQ').addEventListener('input', () => opcoesConta());
  $('accQ').addEventListener('keydown', e => {
    if (e.key === 'Enter') { e.preventDefault(); const l = contasFiltradas(); if (l.length) { S.conta = l[0].conta; opcoesConta(); loadConta(true); } }
    if (e.key === 'Escape') { $('accQ').value = ''; opcoesConta(); }
  });
  $('segShow').addEventListener('click', e => { const b = e.target.closest('button[data-v]'); if (b) setShow(b.dataset.v); });
  $('selMes').addEventListener('change', e => { S.mes = e.target.value; render(); });
  // v1.9: saldo em aberto por pessoa (cliente/fornecedor lido do histórico)
  const filtra = termo => { $('q').value = termo; S.q = termo; setShow('open'); $('q').focus(); };
  $('btnPes').addEventListener('click', async () => {
    let d; try { d = await api(C() + '/pessoas'); } catch (e) { window.SVToast(e.message, 'erro'); return; }
    const lado = d.lado_natural === 'D' ? 'débito' : 'crédito';
    $('pesSub').textContent = `${plur(d.pessoas.length, 'pessoa', 'pessoas')} com saldo em aberto. Idade no lado natural da conta (${lado}), em dias até ${dt(d.fim)}. Clique numa linha para ver só os lançamentos dela.`;
    $('pesRows').innerHTML = d.pessoas.map(g => `<tr class="${g.busca ? 'go' : ''}" ${g.busca ? `data-busca="${esc(g.busca)}" tabindex="0"` : ''}>
      <td title="${esc(g.nome)}">${g.anterior ? '<i>' : ''}${esc(g.nome)}${g.anterior ? '</i>' : ''}</td><td class="r">${g.itens}</td>
      <td class="r ${Number(g.saldo) < 0 ? 'neg' : ''}">${brl(g.saldo)}</td><td class="r ${Number(g.faixas.mais90) ? 'old' : ''}">${Number(g.faixas.mais90) ? brl(g.faixas.mais90) : '–'}</td>
      <td class="r">${g.mais_antigo ? dt(g.mais_antigo) : '–'}</td></tr>`).join('') || '<tr><td colspan="5" class="muted">Nada em aberto.</td></tr>';
    $('dlgPes').showModal();
  });
  $('pesRows').addEventListener('click', e => { const tr = e.target.closest('tr[data-busca]'); if (!tr) return; $('dlgPes').close(); filtra(tr.dataset.busca); });
  $('pesRows').addEventListener('keydown', e => { if (e.key !== 'Enter') return; const tr = e.target.closest('tr[data-busca]'); if (tr) { e.preventDefault(); $('dlgPes').close(); filtra(tr.dataset.busca); } });

  let qt; $('q').addEventListener('input', e => { clearTimeout(qt); qt = setTimeout(() => { S.q = e.target.value.trim(); render(); }, 160); });
  ['qD', 'qC'].forEach(id => { let t; $(id).addEventListener('input', e => { clearTimeout(t); t = setTimeout(() => { S.qs[e.target.dataset.side] = e.target.value.trim(); render(); }, 160); }); });
  document.querySelectorAll('.sc-cols[data-side]').forEach(h => h.addEventListener('click', ev => {
    const b = ev.target.closest('[data-sort]'); if (!b || ev.detail > 1) return;     // duplo clique conta como um clique só
    const o = S.sort[h.dataset.side], col = b.dataset.sort;
    if (o.col === col) o.dir = -o.dir; else { o.col = col; o.dir = col === 'valor' ? -1 : 1; }   // valor começa do maior; texto e data, de A a Z / mais antigo
    pref('sort', JSON.stringify(S.sort)); render();
  }));
  try { const o = JSON.parse(pref('sort') || 'null'); if (o && o.D && o.C) S.sort = { D: { col: o.D.col || '', dir: o.D.dir === -1 ? -1 : 1 }, C: { col: o.C.col || '', dir: o.C.dir === -1 ? -1 : 1 } }; } catch (_) {}
  document.querySelectorAll('[data-all]').forEach(b => b.addEventListener('click', () => {
    const l = b.dataset.all; S.origem = 'manual'; S.focus = null;
    $('list' + l).querySelectorAll('.row:not(.done)').forEach(e => S.sel[l].add(e.dataset.k)); marcar(); tray();
  }));
  $('btnClear').addEventListener('click', () => { clearSel(); marcar(); tray(); });
  $('btnMatch').addEventListener('click', match);
  $('btnComb').addEventListener('click', combine);
  $('btnInfoClose').addEventListener('click', () => { S.focus = null; $('trayInfo').hidden = true; render(); });
  $('btnUndo').addEventListener('click', async () => {
    if (!S.focus) return;
    try { await api(C() + '/conciliacao/' + enc(S.focus), { method: 'DELETE' }); window.SVToast('Conciliação desfeita. Os lançamentos voltaram para em aberto.'); $('trayInfo').hidden = true; await loadConta(false); }
    catch (e) { window.SVToast(e.message, 'erro'); }
  });
  $('btnSug').addEventListener('click', openSug);
  // v3.0.1: modo compacto (uma linha por lançamento), lembrado neste navegador
  const dens = on => { document.body.classList.toggle('razao-compacto', on); $('btnDens').setAttribute('aria-pressed', String(on)); try { localStorage.setItem('sv.razao.compacto', on ? '1' : ''); } catch (_) {} };
  try { dens(localStorage.getItem('sv.razao.compacto') === '1'); } catch (_) {}
  $('btnDens').addEventListener('click', () => dens(!document.body.classList.contains('razao-compacto')));
  ['listD', 'listC'].forEach(id => $(id).addEventListener('click', ev => {
    const b = ev.target.closest('[data-vz]'); if (!b) return; ev.stopPropagation();
    if (b.dataset.vz === 'done') setShow('done');
    else if (b.dataset.vz === 'busca') { $('q').value = ''; S.q = ''; const s2 = $('q' + b.dataset.side); if (s2) s2.value = ''; S.qs[b.dataset.side] = ''; render(); }
    else { S.mes = ''; S.sit = ''; $('selMes').value = ''; $('selSit').value = ''; render(); }
  }, true));
  $('sugRows').addEventListener('change', e => { const i = +e.target.dataset.i; if (e.target.checked) S.sugChecked.add(i); else S.sugChecked.delete(i); sugCount(); });
  $('sugAll').addEventListener('change', e => { S.sugChecked = new Set(e.target.checked ? S.d.sugestoes.map((_, i) => i) : []); $('sugRows').querySelectorAll('input').forEach(x => { x.checked = e.target.checked; }); sugCount(); });
  $('sugOk').addEventListener('click', async () => {
    const pares = [...S.sugChecked].map(i => S.d.sugestoes[i]).map(p => ({ debito: p.debito, credito: p.credito }));
    try { const r = await api(C() + '/sugestoes', { method: 'POST', json: { pares } }); $('dlgSug').close(); window.SVToast(`${plur(r.conciliados, 'par conciliado', 'pares conciliados')}.`); await loadConta(false); }
    catch (e) { window.SVToast(e.message, 'erro'); }
  });
  // v3.0.114: arquivos de Razão já importados, com exclusão por arquivo ou de todo o Razão (para trocar por outro)
  const RZA = () => A().replace(/\/razao$/, '/razao-arquivos');
  async function listaArquivos() {
    const box = $('impArqs');
    let r; try { r = await api(RZA()); } catch (_) { box.hidden = true; return; }
    const as = r.arquivos || []; box.hidden = !as.length; if (!as.length) { box.innerHTML = ''; return; }
    const dt = d => d ? String(d).slice(0, 10).split('-').reverse().join('/') : '';
    box.innerHTML = `<header><h3>Razões já importados</h3><button type="button" class="btn ghost small danger" id="rzTudo">Excluir todo o Razão</button></header>
      <ul>${as.map(a => `<li><span><b>${esc(a.nome)}</b><small>${dt(a.inicio)} a ${dt(a.fim)} · ${plur(a.contas, 'conta', 'contas')}</small></span><button type="button" class="btn link small danger" data-rz="${esc(a.sha)}" data-nome="${esc(a.nome)}">Excluir</button></li>`).join('')}</ul>
      <p class="small muted">Para trocar o Razão de um período, exclua o antigo e importe o novo: reimportar por cima substitui só as contas que vierem no arquivo novo. As conciliações ficam guardadas.</p>`;
    box.querySelectorAll('[data-rz]').forEach(b => b.onclick = async () => {
      if (!(await SVConfirma(`Excluir o Razão "${b.dataset.nome}"? Saem todas as contas que vieram deste arquivo.`))) return;
      try { const x = await api(RZA() + '/' + b.dataset.rz, { method: 'DELETE' }); window.SVToast(`Razão excluído (${plur(x.contas, 'conta', 'contas')}).`); await listaArquivos(); await loadList(''); } catch (e) { window.SVToast(e.message, 'erro'); } });
    $('rzTudo').onclick = async () => {
      if (!(await SVConfirma('Excluir TODO o Razão importado desta empresa para importar outro do zero? As conciliações ficam guardadas e voltam se você reimportar.'))) return;
      try { const x = await api(RZA() + '?confirmar=tudo', { method: 'DELETE' }); window.SVToast(`Razão excluído (${plur(x.contas, 'conta', 'contas')}).`); await listaArquivos(); await loadList(''); } catch (e) { window.SVToast(e.message, 'erro'); } };
  }
  const openImport = () => { $('impStatus').textContent = ''; $('dlgImport').showModal(); listaArquivos(); };
  $('btnImport').addEventListener('click', openImport); $('btnImport2').addEventListener('click', openImport);
  $('file').addEventListener('change', e => upload(e.target.files));
  $('btnCruz').addEventListener('click', openCruz);
  $('cruzBusca').addEventListener('click', openCruz);
  $('cruzCom').addEventListener('keydown', e => { if (e.key === 'Enter') { e.preventDefault(); openCruz(); } });
  $('cruzRows').addEventListener('change', e => { const i = +e.target.dataset.i; if (e.target.checked) S.cruzChecked.add(i); else S.cruzChecked.delete(i); cruzCount(); });
  $('cruzAll').addEventListener('change', e => { S.cruzChecked = new Set(e.target.checked && S.cruz ? S.cruz.sugestoes.map((_, i) => i) : []); $('cruzRows').querySelectorAll('input').forEach(x => { x.checked = e.target.checked; }); cruzCount(); });
  $('cruzOk').addEventListener('click', async () => {
    const pares = [...S.cruzChecked].map(i => S.cruz.sugestoes[i]).map(g => ({ a: g.a.map(x => x.k), conta_b: g.conta_b, b: g.b.map(x => x.k), nota: 'NF ' + g.nota }));
    try {
      const r = await api(C() + '/cruzamento', { method: 'POST', json: { pares } });
      $('dlgCruz').close();
      window.SVToast(`${plur(r.conciliados, 'par conciliado', 'pares conciliados')} entre contas` + (r.recusados.length ? ` · ${plur(r.recusados.length, 'recusado (mudou desde a busca)', 'recusados (mudaram desde a busca)')}` : '') + '.');
      await loadConta(false);
    } catch (e) { window.SVToast(e.message, 'erro'); }
  });
  const drop = $('drop');
  ['dragenter', 'dragover'].forEach(t => drop.addEventListener(t, e => { e.preventDefault(); drop.classList.add('over'); }));
  ['dragleave', 'drop'].forEach(t => drop.addEventListener(t, e => { e.preventDefault(); drop.classList.remove('over'); }));
  drop.addEventListener('drop', e => upload(e.dataTransfer.files));
  const menu = $('menuMore');
  $('btnMore').addEventListener('click', e => { e.stopPropagation(); menu.hidden = !menu.hidden; $('btnMore').setAttribute('aria-expanded', String(!menu.hidden)); });
  document.addEventListener('click', e => { if (!menu.hidden && !menu.contains(e.target)) { menu.hidden = true; $('btnMore').setAttribute('aria-expanded', 'false'); } });
  menu.addEventListener('click', e => { if (e.target.closest('#btnCruz,#btnXlsx')) { menu.hidden = true; $('btnMore').setAttribute('aria-expanded', 'false'); } });   // v3.0.138
  $('mAuto').addEventListener('click', async () => { menu.hidden = true; try { const r = await api(C() + '/automatica', { method: 'POST' }); window.SVToast(r.conciliados ? `${plur(r.conciliados, 'conciliação automática nova', 'conciliações automáticas novas')} (pela nota ou por mesma data e valor).` : 'Nada novo para conciliar sozinho: nem mesma nota com a mesma soma, nem mesma data e valor sem ambiguidade.'); await loadConta(false); } catch (e) { window.SVToast(e.message, 'erro'); } });
  $('mUndoAuto').addEventListener('click', async () => {
    menu.hidden = true; if (!(await SVConfirma('Desfazer todas as conciliações automáticas desta conta? As manuais e as sugestões aceitas ficam.'))) return;
    try { const r = await api(C() + '/desfazer-automaticas', { method: 'POST' }); window.SVToast(`${plur(r.desfeitas, 'conciliação automática desfeita', 'conciliações automáticas desfeitas')}.`); await loadConta(false); } catch (e) { window.SVToast(e.message, 'erro'); }
  });
  $('mDelete').addEventListener('click', async () => {
    menu.hidden = true; if (!(await SVConfirma('Excluir o Razão importado desta conta? As conciliações ficam guardadas e voltam se você importar o Razão de novo.'))) return;
    try { await api(C(), { method: 'DELETE' }); window.SVToast('Razão excluído.'); await loadList(''); } catch (e) { window.SVToast(e.message, 'erro'); }
  });
  const ACAO = { importacao: 'Razão importado', automatica: 'Conciliação automática', conciliacao: 'Conciliação', sugestoes_aceitas: 'Sugestões aceitas', desfeita: 'Conciliação desfeita', automaticas_desfeitas: 'Automáticas desfeitas', razao_excluido: 'Razão excluído', entre_contas: 'Conciliação entre contas' };
  $('mTrail').addEventListener('click', () => {
    menu.hidden = true;
    const t = S.d.trilha || [];
    $('trail').innerHTML = t.length ? t.map(h => {
      const d = h.detalhe || {}; let txt = '';
      if (h.acao === 'importacao') txt = `${esc(d.arquivo)} · ${d.lancamentos} lançamentos · ${esc((d.periodo || []).join(' a '))}`;
      else if (h.acao === 'conciliacao') txt = `${esc(d.tipo)} · ${d.debitos} D × ${d.creditos} C${Number(d.diferenca) ? ` · diferença ${brl(d.diferenca)} — ${esc(d.nota)}` : ''}`;
      else if (h.acao === 'entre_contas') txt = `com a conta ${esc(d.com)} · ${esc(d.nota || '')} · R$ ${brl(d.valor)}`;
      else if (h.acao === 'desfeita' && d.cruzamento) txt = `entre contas, desfeita pela conta ${esc(d.por)}`;
      else if (d.pares !== undefined) txt = `${plur(d.pares, 'par', 'pares')}`;
      else if (d.quantidade !== undefined) txt = `${d.quantidade}`;
      return `<li><div><b>${esc(ACAO[h.acao] || h.acao)}</b><br><span>${txt}</span></div><span>${esc(h.em.slice(0, 16).replace('T', ' '))}</span></li>`;
    }).join('') : '<li class="rep-empty">Sem registros.</li>';
    $('dlgTrail').showModal();
  });
  document.addEventListener('keydown', e => {
    if (e.key === 'Escape' && !document.querySelector('dialog[open]')) { clearSel(); S.focus = null; $('trayInfo').hidden = true; render(); tray(); }
    if (e.key === 'Enter' && (e.ctrlKey || e.metaKey) && !$('btnMatch').disabled && !$('tray').hidden) match();
  });
  boot();
})();
