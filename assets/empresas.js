var plur = window.plur || function (n, um, varios) { return n + ' ' + (Number(n) === 1 ? um : varios); }; window.plur = plur;  // v1.9.12: plural de verdade
/* Saldovera — tela de entrada: escolher a empresa ou cadastrar uma nova. */
(function () {
  'use strict';
  const $ = id => document.getElementById(id);
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const cnpjFmt = c => String(c || '').replace(/^(\d{2})(\d{3})(\d{3})(\d{4})(\d{2})$/, '$1.$2.$3/$4-$5');
  const br = iso => { const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(iso || ''); return m ? `${m[3]}/${m[2]}/${m[1]}` : ''; };
  let csrf = '', all = [], cart = {}, pronto = false;
  // v3.0.165: escritórios (empresas da DMF, de outro escritório…). escSel = '' todas, '_sem' sem escritório, ou o id
  let ES = { escritorios: [], empresas: {}, sem_escritorio: 0 };
  let escSel = (() => { try { return localStorage.getItem('sv.escritorio') || ''; } catch (_) { return ''; } })();
  const escDe = c => ES.empresas[c.id] || '';
  const escNome = id => (ES.escritorios.find(e => e.id === id) || {}).nome || '';
  async function carregarEsc() { ES = await fetch('/api/v3165/escritorios', { credentials: 'same-origin', cache: 'no-store' }).then(r => r.ok ? r.json() : ES).catch(() => ES);
    if (escSel && escSel !== '_sem' && !ES.escritorios.some(e => e.id === escSel)) escSel = ''; }
  function barraEsc() {
    const el = $('escBar'); if (!el) return;
    el.hidden = !ES.escritorios.length;
    if (el.hidden) return;
    const n = id => id === '' ? all.length : id === '_sem' ? all.filter(c => !escDe(c)).length : all.filter(c => escDe(c) === id).length;
    const ops = [['', 'Todos os escritórios'], ...ES.escritorios.map(e => [e.id, e.nome]), ...(n('_sem') ? [['_sem', 'Sem escritório']] : [])];
    el.innerHTML = '<span class="co-esc-l">Escritório</span>' + ops.map(([k, t]) => `<button type="button" class="co-chip${k === escSel ? ' on' : ''}" data-e="${esc(k)}" aria-pressed="${k === escSel}">${esc(t)}<b>${n(k)}</b></button>`).join('');
    el.querySelectorAll('[data-e]').forEach(b => { b.onclick = () => { escSel = b.dataset.e; try { localStorage.setItem('sv.escritorio', escSel); } catch (_) {} render(); }; });
  }
  const noEsc = c => !escSel || (escSel === '_sem' ? !escDe(c) : escDe(c) === escSel);
  const enter = id => { try { localStorage.setItem('dmf_company_selected', id); localStorage.setItem('dmf.cid', id); } catch (_) {}
    // v3.0.189: empresa marcada como "usa o Saldovera Saúde" abre na Saúde; sem resposta em 1,5 s ou com erro, abre a contabilidade como sempre
    const q = '?c=' + encodeURIComponent(id), vai = u => { if (!vai.foi) { vai.foi = true; location.href = u + q; } };
    const t = setTimeout(() => vai('/empresa'), 1500);
    fetch('/api/v3189/company/' + encodeURIComponent(id) + '/saude', { credentials: 'same-origin', cache: 'no-store' })
      .then(r => r.ok ? r.json() : null).then(j => { clearTimeout(t); vai(j && j.ativa === true ? '/saude' : '/empresa'); })
      .catch(() => { clearTimeout(t); vai('/empresa'); }); };

  async function boot() {
    csrf = (await fetch('/api/bootstrap', { credentials: 'same-origin', cache: 'no-store' }).then(r => r.json())).csrf;
    all = ((await fetch('/api/v13/companies', { credentials: 'same-origin', cache: 'no-store' }).then(r => r.json())).companies) || [];
    await carregarEsc();
    pronto = true; render();
    resumoControle(); resumoCalendario();
    if (!all.length && !document.getElementById('ctlCard')) openNew();
    // v1.9: andamento do fechamento de cada empresa (pode demorar um pouco com muitas empresas)
    cart = ((await fetch('/api/v16/carteira', { credentials: 'same-origin', cache: 'no-store' }).then(r => r.ok ? r.json() : {}).catch(() => ({}))).carteira) || {};
    render();
  }
  const ST = { ok: 'ok', feito: 'ok', na: 'na', divergente: 'bad', pendente: '' };
  function fech(c) {
    const f = cart[c.id];
    if (!f) return `<span class="co-when">Última atividade<br>${esc(br(c.last_activity))}</span>`;
    if (f.erro) return `<span class="co-when">Fechamento indisponível<br><small>${esc(f.erro)}</small></span>`;
    const mes = f.mes.replace(' de ', '/');
    return `<span class="co-when co-close" title="${esc(f.itens.map(i => (i.status === 'ok' || i.status === 'feito' ? '✓ ' : i.status === 'na' ? '– ' : i.status === 'divergente' ? '! ' : '○ ') + i.label).join('\n'))}">
      <span class="cc-top"><b>${esc(mes[0].toUpperCase() + mes.slice(1))}</b> · ${f.fechado ? 'fechado' : `${f.feitos} de ${f.total}`}</span>
      <span class="cc-dots" aria-label="${f.feitos} de ${f.total} itens do fechamento concluídos">${f.itens.map(i => `<i class="${ST[i.status] || ''}"></i>`).join('')}</span>
      ${f.divergentes ? `<span class="cc-warn">${f.divergentes} item(ns) com diferença</span>` : ''}</span>`;
  }
  // v3.0.79 — carteira: recorte por situação do fechamento, última empresa aberta em destaque, busca com realce,
  // setas ↑ ↓ + Enter, e a busca/recorte voltam como estavam ao retornar para esta tela (por aba).
  const guardado = (() => { try { return JSON.parse(sessionStorage.getItem('sv.carteira') || '{}') || {}; } catch (_) { return {}; } })();
  let filtro = guardado.f || 'todas';
  const ultima = (() => { try { return localStorage.getItem('dmf_company_selected') || ''; } catch (_) { return ''; } })();
  const situacao = c => { const f = cart[c.id]; if (!c.plan_count) return 'plano'; if (!f || f.erro) return 'sem'; if (f.divergentes) return 'dif'; return f.fechado ? 'fechada' : 'andamento'; };
  const FILTROS = [['todas', 'Todas'], ['dif', 'Com diferença'], ['andamento', 'Em andamento'], ['fechada', 'Fechadas'], ['plano', 'Plano pendente']];
  const realce = (txt, q) => { const t = String(txt || ''); if (!q) return esc(t); const i = t.toLowerCase().indexOf(q); return i < 0 ? esc(t) : esc(t.slice(0, i)) + '<mark class="co-hit">' + esc(t.slice(i, i + q.length)) + '</mark>' + esc(t.slice(i + q.length)); };
  function chips() {
    const el = $('chips'); if (!el) return;
    const temCart = Object.keys(cart).length > 0;
    const base = all.filter(noEsc);
    const n = k => k === 'todas' ? base.length : base.filter(c => situacao(c) === k).length;
    const vis = FILTROS.filter(([k]) => k === 'todas' || (n(k) && (temCart || k === 'plano')));
    if (!vis.some(([k]) => k === filtro)) filtro = 'todas';
    el.hidden = vis.length < 2 || all.length < 2;
    el.innerHTML = vis.map(([k, t]) => `<button type="button" class="co-chip${k === filtro ? ' on' : ''}${k === 'dif' ? ' dif' : ''}" data-f="${k}" aria-pressed="${k === filtro}">${t}<b>${n(k)}</b></button>`).join('');
    el.querySelectorAll('[data-f]').forEach(b => { b.onclick = () => { filtro = b.dataset.f; render(); }; });
  }
  // v3.0.195: abertura da casa (data, cumprimento pela hora e a carteira em números). Só leitura do que a lista já sabe.
  function casa() {
    const el = $('casaN'); if (!el) return;
    const d = new Date(), h = d.getHours();
    $('casaOla').textContent = (h < 5 ? 'Boa madrugada.' : h < 12 ? 'Bom dia.' : h < 18 ? 'Boa tarde.' : 'Boa noite.');
    $('casaData').textContent = d.toLocaleDateString('pt-BR', { weekday: 'long', day: 'numeric', month: 'long' });
    const base = all.filter(noEsc), n = k => base.filter(c => situacao(c) === k).length;
    const qt = base.filter(c => !visoes.visoes[c.id]).length;   // v3.0.196: a visão de uma empresa não conta como outra empresa
    const itens = [[qt, qt === 1 ? 'empresa' : 'empresas', 'todas']];
    if (pronto && base.length) {
      if (n('dif')) itens.push([n('dif'), 'com diferença', 'dif', 'alerta']);
      if (n('andamento')) itens.push([n('andamento'), 'em andamento', 'andamento']);
      if (n('fechada')) itens.push([n('fechada'), n('fechada') === 1 ? 'fechada' : 'fechadas', 'fechada', 'ok']);
      if (n('plano')) itens.push([n('plano'), 'sem plano de contas', 'plano']);
    }
    el.innerHTML = itens.slice(0, 4).map(([v, t, k, c]) => `<button type="button" class="casa-i${c ? ' ' + c : ''}" data-f="${k}"><b class="num">${v}</b><span>${esc(t)}</span></button>`).join('');
    el.querySelectorAll('[data-f]').forEach(b => b.onclick = () => { filtro = b.dataset.f; render(); const l = $('list'); if (l) l.scrollIntoView({ behavior: 'smooth', block: 'start' }); });
    if (base.length) $('casaFrase').textContent = n('dif') ? `${n('dif')} ${n('dif') === 1 ? 'empresa tem' : 'empresas têm'} diferença entre banco e balancete. Comece por ${n('dif') === 1 ? 'ela' : 'elas'}.`
      : n('andamento') ? `${n('andamento')} ${n('andamento') === 1 ? 'fechamento em andamento' : 'fechamentos em andamento'}. Continue de onde parou.`
      : 'Sua carteira, do extrato à prova do saldo.';
  }

  // v3.0.196: visões da empresa — etiqueta com o nome da visão em cada cadastro que faz parte de uma família de visões
  let visoes = { visoes: {}, principais: {} };
  const visTag = c => { const v = visoes.visoes[c.id], p = visoes.principais[c.id]; return v || p ? ` <em class="co-tag co-tag-vis">visão: ${esc(v ? v.nome : p)}</em>` : ''; };
  (function carregarVisoes(n) { if (!window.SVVisoes) { if (n < 40) setTimeout(() => carregarVisoes(n + 1), 150); return; }
    window.SVVisoes.mapa().then(m => { visoes = m; if (Object.keys(m.visoes).length) render(); }); })(0);
  // v3.0.204: empresa com logo mostra o logo no lugar das iniciais
  let LOGOS = new Set();
  fetch('/api/v22/logos', { credentials: 'same-origin', cache: 'no-store' }).then(r => r.ok ? r.json() : null).then(d => { if (d && d.ids && d.ids.length) { LOGOS = new Set(d.ids); render(); } }).catch(() => {});
  function render() {
    const q = $('q').value.trim().toLowerCase(), qd = q.replace(/\D/g, '');
    barraEsc(); chips(); casa();
    try { sessionStorage.setItem('sv.carteira', JSON.stringify({ q: $('q').value, f: filtro })); } catch (_) {}
    let list = all.filter(c => noEsc(c) && (!q || c.name.toLowerCase().includes(q) || (qd && c.cnpj.includes(qd))) && (filtro === 'todas' || situacao(c) === filtro));
    // a última empresa aberta neste computador vem primeiro (só sem busca e sem recorte)
    if (!q && filtro === 'todas' && ultima && list.length > 3) list = [...list.filter(c => c.id === ultima), ...list.filter(c => c.id !== ultima)];
    $('count').textContent = !all.length ? '' : list.length === all.length ? `${plur(all.length, 'empresa', 'empresas')}` : `${list.length} de ${plur(all.length, 'empresa', 'empresas')}`;
    if (!pronto) { $('list').innerHTML = [0, 1, 2, 3].map(() => '<li class="co-row co-esq" aria-hidden="true"><span class="co-ini sv-skel"></span><span class="co-name"><b class="sv-skel" style="width:62%">&nbsp;</b><span class="sv-skel" style="display:block;width:38%;margin-top:6px">&nbsp;</span></span><span class="sv-skel" style="width:70%">&nbsp;</span><span class="sv-skel" style="width:60%">&nbsp;</span><span></span></li>').join(''); return; }
    $('list').innerHTML = list.length ? list.map(c => {
      const ini = c.name.replace(/[^A-Za-zÀ-ú ]/g, '').split(/\s+/).filter(Boolean).slice(0, 2).map(w => w[0]).join('').toUpperCase();
      const u = c.id === ultima && all.length > 1;
      return `<li class="co-row${u ? ' co-ultima' : ''}" data-id="${esc(c.id)}" tabindex="0" role="button" aria-label="Entrar em ${esc(c.name)}">
        ${LOGOS.has(c.id) ? `<span class="co-ini co-logo" aria-hidden="true"><img src="/api/v22/company/${encodeURIComponent(c.id)}/logo" alt="" loading="lazy"></span>` : `<span class="co-ini" aria-hidden="true">${esc(ini)}</span>`}
        <span class="co-name"><b title="${esc(c.name)}">${realce(c.name, qd ? '' : q)}</b><span>CNPJ ${esc(cnpjFmt(c.cnpj))}${u ? ' <em class="co-tag">última aberta</em>' : ''}${visTag(c)}${!escSel && escDe(c) ? ` <em class="co-tag co-tag-esc">${esc(escNome(escDe(c)))}</em>` : ''}</span></span>
        <span class="co-meta">${esc(c.tax_regime || 'Regime não informado')}<br>${c.plan_count ? `Plano com ${c.plan_count} contas` : '<span class="warn">Plano de contas pendente</span>'}</span>
        ${fech(c)}
        <span class="co-acts"><button type="button" class="co-del co-vis" data-vis="${esc(c.id)}" title="Criar outra visão desta empresa (outro conjunto de dados, sem apagar o atual)" aria-label="Criar visão de ${esc(c.name)}"><svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3l9 5-9 5-9-5 9-5z"/><path d="M3 13l9 5 9-5"/></svg></button><button type="button" class="co-del" data-del="${esc(c.id)}" title="Excluir empresa" aria-label="Excluir ${esc(c.name)}"><svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M4 7h16M10 11v6M14 11v6M6 7l1 13h10l1-13M9 7V4h6v3"/></svg></button><span class="btn primary">Entrar</span></span></li>`;
    }).join('') : `<li class="empty-start">${all.length ? `<b>Nenhuma empresa neste recorte</b>${q ? 'Confira o nome ou o CNPJ digitado.' : 'Escolha outro recorte acima.'} <button type="button" class="btn ghost" id="limpar" style="margin-top:14px">Mostrar todas</button>` : '<img src="/assets/brand/saldovera-simbolo.svg" width="88" height="88" alt=""><b>Bem-vindo ao Saldovera</b>Cadastre a primeira empresa em <b style="display:inline;font:inherit;color:var(--ink)">Nova empresa</b> para começar.'}</li>`;
    const lp = $('limpar'); if (lp) lp.onclick = () => { $('q').value = ''; filtro = 'todas'; render(); $('q').focus(); };
    $('list').querySelectorAll('[data-vis]').forEach(b => { b.onclick = ev => { ev.stopPropagation(); if (window.SVVisoes) window.SVVisoes.criar(b.dataset.vis); }; b.onkeydown = ev => ev.stopPropagation(); });
    $('list').querySelectorAll('[data-del]').forEach(b => { b.onclick = ev => { ev.stopPropagation(); excluir(all.find(c => c.id === b.dataset.del)); }; b.onkeydown = ev => ev.stopPropagation(); });
    $('list').querySelectorAll('.co-row').forEach(r => { r.onclick = () => enter(r.dataset.id); r.onkeydown = e => {
      if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); enter(r.dataset.id); }
      else if (e.key === 'ArrowDown' || e.key === 'ArrowUp') { e.preventDefault(); const v = e.key === 'ArrowDown' ? r.nextElementSibling : r.previousElementSibling; if (v && v.focus) v.focus(); else if (e.key === 'ArrowUp') $('q').focus(); } }; });
  }
  // v1.9.8 — resumo do Controle de documentos (competência anterior ao mês atual)
  async function resumoControle() {
    const d = new Date(); d.setDate(1); d.setMonth(d.getMonth() - 1);
    const comp = `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}`;
    const p = await fetch('/api/v20/controle/painel?comp=' + comp, { credentials: 'same-origin', cache: 'no-store' }).then(r => r.ok ? r.json() : null).catch(() => null);
    if (!p || !p.atual.empresas) return;
    const A = p.atual, m = ['jan', 'fev', 'mar', 'abr', 'mai', 'jun', 'jul', 'ago', 'set', 'out', 'nov', 'dez'][d.getMonth()];
    $('ctlResumo').textContent = `${m}/${d.getFullYear()}: ${A.concluidas} de ${A.base} empresas com a documentação completa · ${plur(A.parcial, 'parcial', 'parciais')} · ${A.atrasadas} em atraso`;
    const seg = (k, c) => A[k] ? `<i class="${c}" style="flex:${A[k]}"></i>` : '';
    $('ctlBar').innerHTML = seg('conferida', 'b-conf') + seg('completa', 'b-rec') + seg('parcial', 'b-parc') + seg('nao_recebida', 'b-nao') + seg('sem_registro', 'b-sem');
    $('ctlCard').href = '/controle?comp=' + comp;
  }
  // v2.0.0 — calendário contábil: o próximo prazo com pendência e o que já passou sem entrega
  async function resumoCalendario() {
    const p = await fetch('/api/v20/calendario', { credentials: 'same-origin', cache: 'no-store' }).then(r => r.ok ? r.json() : null).catch(() => null);
    if (!p) return;
    const hoje = p.hoje, br = d => d.slice(8, 10) + '/' + d.slice(5, 7);
    const atras = p.itens.filter(i => i.atrasada), prox = p.itens.filter(i => i.data >= hoje && i.pendentes);
    const n = prox[0];
    $('calResumo').textContent = n ? `Próximo: ${n.nome} (${n.rotulo_comp}) em ${br(n.data)}, ${plur(n.pendentes, 'empresa pendente', 'empresas pendentes')}${atras.length ? ` · ${plur(atras.length, 'prazo vencido', 'prazos vencidos')} sem entrega marcada` : ''}`
      : (atras.length ? `${plur(atras.length, 'prazo vencido', 'prazos vencidos')} sem entrega marcada` : 'Nenhum prazo pendente nos próximos 45 dias.');
    const dias = [...new Set(prox.map(i => i.data))].slice(0, 3);
    $("calProx").innerHTML = dias.map(d => { const n = prox.filter(i => i.data === d).length; return `<i><b>${br(d)}</b>${plur(n, "prazo", "prazos")}</i>`; }).join("");
  }
  // v1.9.8 — excluir empresa: pede o nome digitado; o servidor guarda um backup completo antes de apagar
  function excluir(c) {
    if (!c) return;
    let d = $('dDel');
    if (!d) { d = document.createElement('dialog'); d.id = 'dDel'; d.className = 'dialog'; document.body.appendChild(d); }
    d.innerHTML = `<form method="dialog" id="fDel"><h2>Excluir ${esc(c.name)}?</h2>
      <p>Apaga do Saldovera o cadastro, o plano de contas, os extratos, financeiros, conciliações, decisões e relatórios desta empresa.
      Antes, um backup completo é guardado na pasta de dados (<b>exclusoes</b>), para restaurar se precisar. O Controle de documentos não é afetado.</p>
      <label class="fld">Para confirmar, digite o nome da empresa<input id="delNome" autocomplete="off" placeholder="${esc(c.name)}"></label>
      <p class="err" id="delErr" hidden></p>
      <div class="dialog-actions"><button type="button" class="btn ghost" id="delNao">Cancelar</button><button type="submit" class="btn danger" id="delSim" disabled>Excluir empresa</button></div></form>`;
    const norm = s => s.normalize('NFKD').replace(/[\u0300-\u036f]/g, '').replace(/\s+/g, ' ').trim().toUpperCase();
    $('delNome').oninput = () => { $('delSim').disabled = norm($('delNome').value) !== norm(c.name); };
    $('delNao').onclick = () => d.close();
    $('fDel').onsubmit = async ev => {
      ev.preventDefault(); $('delSim').disabled = true; $('delSim').textContent = 'Guardando backup e excluindo…';
      try {
        const r = await fetch('/api/v13/company/' + encodeURIComponent(c.id) + '/excluir', { method: 'POST', credentials: 'same-origin', headers: { 'content-type': 'application/json', 'x-dmf-csrf': csrf }, body: JSON.stringify({ confirmacao: $('delNome').value }) });
        const b = await r.json().catch(() => ({}));
        if (!r.ok) throw new Error(typeof b.detail === 'string' ? b.detail : (r.status === 524 || r.status === 504)
          ? 'A exclusão demorou mais que o acesso online permite. Recarregue a página: ela pode ter sido concluída mesmo assim.'
          : `Não foi possível excluir (erro ${r.status}). Recarregue a página e tente de novo.`);
        try { if (localStorage.getItem('dmf_company_selected') === c.id) { localStorage.removeItem('dmf_company_selected'); localStorage.removeItem('dmf.cid'); } } catch (_) {}
        d.close(); all = all.filter(x => x.id !== c.id); render();
      } catch (x) { $('delErr').textContent = x.message; $('delErr').hidden = false; $('delSim').disabled = false; $('delSim').textContent = 'Excluir empresa'; }
    };
    d.showModal(); $('delNome').focus();
  }
  // v1.9.9 — Dados do escritório: nome e logotipo que saem nos demonstrativos
  async function escritorio() {
    let d = $('dEsc');
    if (!d) { d = document.createElement('dialog'); d.id = 'dEsc'; d.className = 'dialog'; document.body.appendChild(d); }
    const cur = await fetch('/api/v20/escritorio', { credentials: 'same-origin', cache: 'no-store' }).then(r => r.json()).catch(() => ({}));
    const prev = c => c.logo ? `<img src="/api/v20/escritorio/logo?v=${c.versao}" alt="" style="max-height:64px;max-width:260px">` : '<span class="muted small">Sem logotipo</span>';
    d.innerHTML = `<form method="dialog" id="fEsc"><h2>Dados do escritório</h2>
      <p class="muted">Saem no topo da DRE e do Balanço impressos ou em PDF ("Elaborado por …"). Fica só neste computador.</p>
      <label class="fld">Nome do escritório<input id="escNome" maxlength="120" value="${esc(cur.nome || '')}" placeholder="Ex.: DMF Soluções Empresariais"></label>
      <label class="fld">Linha abaixo do nome<span class="opt">opcional</span><input id="escLinha" maxlength="200" value="${esc(cur.rodape || '')}" placeholder="Ex.: Contabilidade e consultoria · CRC-BA 000000/O"></label>
      <div class="fld">Logotipo<div class="esc-logo" id="escPrev">${prev(cur)}</div>
        <span><label class="btn ghost small">Escolher arquivo (SVG, PNG ou JPG)<input type="file" id="escFile" accept=".svg,.png,.jpg,.jpeg" hidden></label>
        ${cur.logo ? '<button type="button" class="btn link small" id="escRm">Remover</button>' : ''}</span><small>Prefira SVG ou PNG com fundo transparente, pelo menos 600 px de largura.</small></div>
      <label class="esc-chk"><input type="checkbox" id="escOn" ${cur.mostrar !== false ? 'checked' : ''}> Mostrar a marca do escritório nos demonstrativos</label>
      <p class="err" id="escErr" hidden></p>
      <div class="dialog-actions"><button type="button" class="btn ghost" id="escNao">Fechar</button><button type="submit" class="btn primary">Salvar</button></div></form>`;
    const post = (url, body, json = true) => fetch(url, { method: 'POST', credentials: 'same-origin', headers: { 'x-dmf-csrf': csrf, ...(json ? { 'content-type': 'application/json' } : {}) }, body })
      .then(async r => { const b = await r.json().catch(() => ({})); if (!r.ok) throw new Error(typeof b.detail === 'string' ? b.detail : 'Falha'); return b; });
    $('escFile').onchange = async e => { const f = e.target.files[0]; if (!f) return; const fd = new FormData(); fd.append('file', f);
      try { const r = await post('/api/v20/escritorio/logo', fd, false); $('escPrev').innerHTML = prev(r); } catch (x) { $('escErr').textContent = x.message; $('escErr').hidden = false; } };
    if ($('escRm')) $('escRm').onclick = async () => { const r = await post('/api/v20/escritorio/logo/remover', '{}'); $('escPrev').innerHTML = prev(r); };
    $('escNao').onclick = () => d.close();
    $('fEsc').onsubmit = async ev => { ev.preventDefault();
      try { await post('/api/v20/escritorio', JSON.stringify({ nome: $('escNome').value, rodape: $('escLinha').value, mostrar: $('escOn').checked })); d.close(); }
      catch (x) { $('escErr').textContent = x.message; $('escErr').hidden = false; } };
    d.showModal();
  }
  if ($('btnEsc')) $('btnEsc').onclick = escritorio;
  // v3.0.165 — Separar por escritório: criar, renomear, excluir escritórios e dizer de qual é cada empresa
  async function escritorios() {
    let d = $('dEscs');
    if (!d) { d = document.createElement('dialog'); d.id = 'dEscs'; d.className = 'dialog dlg-escs'; document.body.appendChild(d); }
    const post = (url, body) => fetch(url, { method: 'POST', credentials: 'same-origin', headers: { 'x-dmf-csrf': csrf, 'content-type': 'application/json' }, body: JSON.stringify(body) })
      .then(async r => { const b = await r.json().catch(() => ({})); if (!r.ok) throw new Error(typeof b.detail === 'string' ? b.detail : `Erro ${r.status}`); return b; });
    const desenhar = () => {
      const op = sel => '<option value="">Sem escritório</option>' + ES.escritorios.map(e => `<option value="${esc(e.id)}"${e.id === sel ? ' selected' : ''}>${esc(e.nome)}</option>`).join('');
      d.innerHTML = `<form method="dialog" id="fEscs"><h2>Separar por escritório</h2>
        <p class="muted small">Agrupe as empresas da carteira por escritório (por exemplo, as da DMF e as de um escritório parceiro). A lista de Empresas filtra por escritório, em Usuários você libera todas as empresas de um escritório de uma vez e cada escritório pode ter a própria chave do SIEG. Nada é apagado ao mudar.</p>
        <h3 class="escs-h">Escritórios</h3>
        <ul class="escs-l">${ES.escritorios.map(e => `<li><input value="${esc(e.nome)}" data-ren="${esc(e.id)}" aria-label="Nome do escritório" maxlength="80"><span class="muted small">${plur(e.empresas, 'empresa', 'empresas')}</span><button type="button" class="btn link small" data-exc="${esc(e.id)}">Excluir</button></li>`).join('') || '<li class="muted small">Nenhum escritório ainda.</li>'}</ul>
        <div class="escs-novo"><input id="escNovo" maxlength="80" placeholder="Nome do novo escritório (ex.: DMF)" aria-label="Nome do novo escritório"><button type="button" class="btn ghost" id="escAdd">Criar escritório</button></div>
        ${ES.escritorios.length ? `<h3 class="escs-h">Empresas</h3>
        <div class="escs-emp"><label class="search"><input type="search" id="escQ" placeholder="Filtrar empresas" aria-label="Filtrar empresas"></label>
          <ul id="escEmp">${all.map(c => `<li data-n="${esc((c.name + ' ' + c.cnpj).toLowerCase())}"><span><b>${esc(c.name)}</b><small class="muted">${esc(cnpjFmt(c.cnpj))}</small></span>
            <select data-emp="${esc(c.id)}" aria-label="Escritório de ${esc(c.name)}">${op(escDe(c))}</select></li>`).join('')}</ul></div>` : ''}
        <p class="err" id="escsErr" hidden></p>
        <div class="dialog-actions"><button type="button" class="btn primary" id="escsFim">Concluir</button></div></form>`;
      const erro = m => { $('escsErr').textContent = m; $('escsErr').hidden = !m; };
      $('escsFim').onclick = () => { d.close(); render(); };
      $('escAdd').onclick = async () => { try { await post('/api/v3165/escritorios', { nome: $('escNovo').value }); await carregarEsc(); desenhar(); $('escNovo').focus(); } catch (x) { erro(x.message); } };
      $('escNovo').onkeydown = e => { if (e.key === 'Enter') { e.preventDefault(); $('escAdd').click(); } };
      d.querySelectorAll('[data-ren]').forEach(i => { i.onchange = async () => { try { await post('/api/v3165/escritorios/' + encodeURIComponent(i.dataset.ren), { nome: i.value }); await carregarEsc(); erro(''); } catch (x) { erro(x.message); } }; });
      d.querySelectorAll('[data-exc]').forEach(b => { b.onclick = async () => { const e = ES.escritorios.find(x => x.id === b.dataset.exc);
        if (!(await SVConfirma(`Excluir o escritório "${e.nome}"? As ${plur(e.empresas, 'empresa dele volta', 'empresas dele voltam')} para "Sem escritório"; nada é apagado.`))) return;
        try { await post('/api/v3165/escritorios/' + encodeURIComponent(e.id) + '/excluir', {}); await carregarEsc(); desenhar(); } catch (x) { erro(x.message); } }; });
      d.querySelectorAll('[data-emp]').forEach(s => { s.onchange = async () => { try { await post('/api/v3165/company/' + encodeURIComponent(s.dataset.emp) + '/escritorio', { escritorio_id: s.value });
        if (s.value) ES.empresas[s.dataset.emp] = s.value; else delete ES.empresas[s.dataset.emp]; erro(''); } catch (x) { erro(x.message); } }; });
      if ($('escQ')) $('escQ').oninput = () => { const q = $('escQ').value.trim().toLowerCase(); $('escEmp').querySelectorAll('li').forEach(li => { li.hidden = q && !li.dataset.n.includes(q); }); };
    };
    try { csrf = (await fetch('/api/bootstrap', { credentials: 'same-origin', cache: 'no-store' }).then(r => r.json())).csrf || csrf; } catch (_) {}   // sessão em uso nesta aba
    await carregarEsc(); desenhar(); d.onclose = () => render(); d.showModal();
  }
  if ($('btnEscs')) $('btnEscs').onclick = escritorios;
  if ($('btnEscs2')) $('btnEscs2').onclick = escritorios;
  function openNew() { $('newPanel').hidden = false; $('btnNew').hidden = true;
    $('nEscL').hidden = !ES.escritorios.length;
    $('nEsc').innerHTML = '<option value="">Sem escritório</option>' + ES.escritorios.map(e => `<option value="${esc(e.id)}">${esc(e.nome)}</option>`).join('');
    $('nEsc').value = escSel && escSel !== '_sem' ? escSel : '';
    $('nCnpj').focus(); }
  function closeNew() { $('newPanel').hidden = true; $('btnNew').hidden = false; $('fNew').reset(); $('newErr').hidden = true; }
  $('btnNew').onclick = openNew;
  $('btnCancel').onclick = closeNew;
  $('q').oninput = render;
  if (guardado.q) $('q').value = guardado.q;
  $('q').onkeydown = e => {   // ↓ desce para a lista; Enter abre quando sobrou uma só empresa
    const rows = $('list').querySelectorAll('.co-row[data-id]');
    if (e.key === 'ArrowDown' && rows[0]) { e.preventDefault(); rows[0].focus(); }
    else if (e.key === 'Enter' && rows.length === 1) { e.preventDefault(); enter(rows[0].dataset.id); }
    else if (e.key === 'Escape' && $('q').value) { $('q').value = ''; render(); }
  };
  $('nCnpj').oninput = e => { const d = e.target.value.replace(/\D/g, '').slice(0, 14); e.target.value = d.length === 14 ? cnpjFmt(d) : d; };
  $('btnLookup').onclick = async () => {
    const d = $('nCnpj').value.replace(/\D/g, ''), msg = $('lookupMsg');
    if (d.length !== 14) { msg.textContent = 'Digite os 14 dígitos do CNPJ.'; return; }
    msg.textContent = 'Consultando…';
    try {
      const r = await fetch('/api/v4/cnpj/' + d, { credentials: 'same-origin' }); const b = await r.json();
      if (!r.ok) throw new Error(b.detail || 'Consulta indisponível');
      $('nName').value = b.razao_social || ''; msg.textContent = [b.municipio, b.uf, b.situacao_cadastral].filter(Boolean).join(' · ') || 'Dados preenchidos.';
    } catch (e) { msg.textContent = e.message + '. Preencha manualmente.'; }
  };
  $('fNew').onsubmit = async e => {
    e.preventDefault();
    const err = $('newErr'); err.hidden = true;
    const cnpj = $('nCnpj').value.replace(/\D/g, ''), id = 'company_' + cnpj;
    if (all.some(c => c.cnpj === cnpj)) { err.textContent = 'Esta empresa já está cadastrada.'; err.hidden = false; return; }
    try {
      const r = await fetch('/api/v4/company/upsert', { method: 'POST', credentials: 'same-origin', headers: { 'content-type': 'application/json', 'x-dmf-csrf': csrf },
        body: JSON.stringify({ company_id: id, cnpj, name: $('nName').value.trim(), tax_regime: $('nTax').value, dominio_company_code: $('nCode').value.trim() }) });
      const b = await r.json().catch(() => ({}));
      if (!r.ok) throw new Error(typeof b.detail === 'string' ? b.detail : 'Não foi possível cadastrar');
      if ($('nEsc').value) await fetch('/api/v3165/company/' + encodeURIComponent(id) + '/escritorio', { method: 'POST', credentials: 'same-origin',
        headers: { 'content-type': 'application/json', 'x-dmf-csrf': csrf }, body: JSON.stringify({ escritorio_id: $('nEsc').value }) }).catch(() => {});
      enter(id);
    } catch (x) { err.textContent = x.message; err.hidden = false; }
  };
  render();   // esqueleto enquanto a lista chega
  boot().catch(() => { pronto = true; render();
    $('list').innerHTML = '<li class="empty-start"><b>Não foi possível carregar as empresas</b>Confira a conexão com o servidor. <button type="button" class="btn ghost" style="margin-top:14px" onclick="location.reload()">Tentar de novo</button></li>'; });
})();
