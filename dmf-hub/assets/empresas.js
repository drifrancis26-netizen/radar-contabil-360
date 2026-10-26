var plur = window.plur || function (n, um, varios) { return n + ' ' + (Number(n) === 1 ? um : varios); }; window.plur = plur;  // v1.9.12: plural de verdade
/* Saldovera — tela de entrada: escolher a empresa ou cadastrar uma nova. */
(function () {
  'use strict';
  const $ = id => document.getElementById(id);
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const cnpjFmt = c => String(c || '').replace(/^(\d{2})(\d{3})(\d{3})(\d{4})(\d{2})$/, '$1.$2.$3/$4-$5');
  const br = iso => { const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(iso || ''); return m ? `${m[3]}/${m[2]}/${m[1]}` : ''; };
  let csrf = '', all = [], cart = {};
  const enter = id => { try { localStorage.setItem('dmf_company_selected', id); localStorage.setItem('dmf.cid', id); } catch (_) {} location.href = '/empresa?c=' + encodeURIComponent(id); };

  async function boot() {
    csrf = (await fetch('/api/bootstrap', { credentials: 'same-origin', cache: 'no-store' }).then(r => r.json())).csrf;
    all = ((await fetch('/api/v13/companies', { credentials: 'same-origin', cache: 'no-store' }).then(r => r.json())).companies) || [];
    render();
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
  function render() {
    const q = $('q').value.trim().toLowerCase(), qd = q.replace(/\D/g, '');
    const list = all.filter(c => !q || c.name.toLowerCase().includes(q) || (qd && c.cnpj.includes(qd)));
    $('count').textContent = all.length ? `${plur(all.length, 'empresa', 'empresas')}` : '';
    $('list').innerHTML = list.length ? list.map(c => {
      const ini = c.name.replace(/[^A-Za-zÀ-ú ]/g, '').split(/\s+/).filter(Boolean).slice(0, 2).map(w => w[0]).join('').toUpperCase();
      return `<li class="co-row" data-id="${esc(c.id)}" tabindex="0" role="button" aria-label="Entrar em ${esc(c.name)}">
        <span class="co-ini" aria-hidden="true">${esc(ini)}</span>
        <span class="co-name"><b>${esc(c.name)}</b><span>CNPJ ${esc(cnpjFmt(c.cnpj))}</span></span>
        <span class="co-meta">${esc(c.tax_regime || 'Regime não informado')}<br>${c.plan_count ? `Plano com ${c.plan_count} contas` : '<span class="warn">Plano de contas pendente</span>'}</span>
        ${fech(c)}
        <span class="co-acts"><button type="button" class="co-del" data-del="${esc(c.id)}" title="Excluir empresa" aria-label="Excluir ${esc(c.name)}"><svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M4 7h16M10 11v6M14 11v6M6 7l1 13h10l1-13M9 7V4h6v3"/></svg></button><span class="btn ghost">Entrar</span></span></li>`;
    }).join('') : `<li class="empty-start">${all.length ? 'Nenhuma empresa encontrada.' : '<img src="/assets/brand/saldovera-simbolo.svg" width="88" height="88" alt=""><b>Bem-vindo ao Saldovera</b>Cadastre a primeira empresa em <b style="display:inline;font:inherit;color:var(--ink)">Nova empresa</b> para começar.'}</li>`;
    $('list').querySelectorAll('[data-del]').forEach(b => { b.onclick = ev => { ev.stopPropagation(); excluir(all.find(c => c.id === b.dataset.del)); }; b.onkeydown = ev => ev.stopPropagation(); });
    $('list').querySelectorAll('.co-row').forEach(r => { r.onclick = () => enter(r.dataset.id); r.onkeydown = e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); enter(r.dataset.id); } }; });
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
  function openNew() { $('newPanel').hidden = false; $('btnNew').hidden = true; $('nCnpj').focus(); }
  function closeNew() { $('newPanel').hidden = true; $('btnNew').hidden = false; $('fNew').reset(); $('newErr').hidden = true; }
  $('btnNew').onclick = openNew;
  $('btnCancel').onclick = closeNew;
  $('q').oninput = render;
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
      enter(id);
    } catch (x) { err.textContent = x.message; err.hidden = false; }
  };
  boot();
})();
