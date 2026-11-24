/* Saldovera v3.0.1 — Contas do balancete: quais contas já estão conciliadas no mês.
   Fica na tela do Razão (botão "Contas do balancete"). Lista as contas analíticas do balancete escolhido com o saldo
   final; a equipe marca a situação de cada uma. A evidência do Razão (quanto está conciliado, se o saldo confere)
   aparece ao lado, mas nada é marcado sozinho. */
(function () {
  'use strict';
  const cid = () => (window.DMF && window.DMF.cid) || new URLSearchParams(location.search).get('c') || '';
  const $ = id => document.getElementById(id);
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const BRL = new Intl.NumberFormat('pt-BR', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  const brl = v => { const n = Number(v); return n < 0 ? '−' + BRL.format(-n) : BRL.format(n); };
  const norm = t => String(t || '').toLowerCase().normalize('NFD').replace(/[̀-ͯ]/g, '');
  const SIT = { pendente: 'Pendente', analise: 'Em análise', conciliada: 'Conciliada', nao_aplica: 'Não se aplica' };
  const store = (k, v) => { try { if (v === undefined) return localStorage.getItem(k); localStorage.setItem(k, v); } catch (_) { return null; } };
  let csrf = '';
  async function api(url, opt = {}) {
    if (!csrf) csrf = (await (await fetch('/api/bootstrap', { credentials: 'same-origin', cache: 'no-store' })).json()).csrf;
    const h = { 'x-dmf-csrf': csrf }; if (opt.json) h['content-type'] = 'application/json';
    const r = await fetch(url, { method: opt.method || 'GET', credentials: 'same-origin', cache: 'no-store', headers: h, body: opt.json ? JSON.stringify(opt.json) : opt.body });
    const b = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(typeof b.detail === 'string' ? b.detail : (b.detail && b.detail.mensagem) || 'Não foi possível concluir.');
    return b;
  }
  const toast = (m, err) => { const t = $('toast'); if (!t) return; t.textContent = m; t.className = 'toast' + (err ? ' err' : ''); t.hidden = false; clearTimeout(toast.t); toast.t = setTimeout(() => { t.hidden = true; }, err ? 8000 : 3500); };

  const S = { on: false, d: null, bal: '', grupo: store('sv.cb.grupo') || 'patr', sit: '', q: '', comSaldo: store('sv.cb.saldo') !== '0', sel: new Set(), antes: [] };

  // botão no topo da tela do Razão
  const acoes = document.querySelector('.top-actions');
  const btn = document.createElement('button');
  btn.type = 'button'; btn.className = 'btn ghost'; btn.id = 'btnBalContas'; btn.textContent = 'Contas do balancete';
  btn.title = 'Quais contas do balancete já estão conciliadas neste mês';
  acoes.prepend(btn);
  const view = document.createElement('section');
  view.id = 'balView'; view.className = 'cb'; view.hidden = true; view.setAttribute('aria-label', 'Contas do balancete');
  document.querySelector('main.rz').appendChild(view);
  const ESCONDE = ['work', 'empty', 'accWrap', 'btnXlsx', 'btnMore', 'btnImport'];

  function ligar(on) {
    S.on = on;
    if (on) { S.antes = ESCONDE.map(id => [id, $(id) && $(id).hidden]); ESCONDE.forEach(id => { if ($(id)) $(id).hidden = true; }); }
    else S.antes.forEach(([id, h]) => { if ($(id)) $(id).hidden = h; });
    view.hidden = !on; btn.textContent = on ? 'Voltar ao Razão' : 'Contas do balancete';
    btn.classList.toggle('on', on);
    const u = new URL(location.href); if (on) u.searchParams.set('vista', 'balancete'); else u.searchParams.delete('vista'); history.replaceState(null, '', u);
    if (on) carregar();
  }
  btn.onclick = () => ligar(!S.on);

  async function carregar() {
    view.innerHTML = '<p class="cb-carrega">Carregando o balancete…</p>';
    try { S.d = await api('/api/v14/company/' + encodeURIComponent(cid()) + '/contas-balancete' + (S.bal ? '?balancete=' + encodeURIComponent(S.bal) : '')); }
    catch (e) { view.innerHTML = `<p class="cb-erro">${esc(e.message)}</p>`; return; }
    S.sel.clear(); desenhar();
  }

  const patrimonial = c => /^[12](\.|$)/.test(c.classificacao);
  function visiveis() {
    const q = norm(S.q).split(/\s+/).filter(Boolean);
    return S.d.contas.filter(c => (S.grupo === 'todas' || patrimonial(c)) && (!S.comSaldo || Number(c.saldo) !== 0 || Number(c.debito) || Number(c.credito))
      && (!S.sit || c.situacao === S.sit) && q.every(w => norm(`${c.classificacao} ${c.codigo} ${c.descricao} ${c.obs || ''}`).includes(w)));
  }

  function desenhar() {
    const d = S.d;
    if (!d.base) {
      view.innerHTML = `<div class="cb-vazio"><h2>Nenhum balancete importado</h2><p>Importe o Balancete do sistema contábil (PDF, CSV ou XLSX) do mês que você está fechando. As contas analíticas aparecem aqui para marcar uma a uma.</p>
        <label class="btn primary">Importar balancete<input type="file" id="cbFile" accept=".pdf,.csv,.xlsx,.xls" hidden></label><p class="small muted" id="cbSt"></p></div>`;
      ligarImport(); return;
    }
    const base = (S.grupo === 'todas' ? d.contas : d.contas.filter(patrimonial)).filter(c => !S.comSaldo || Number(c.saldo) !== 0 || Number(c.debito) || Number(c.credito));
    const n = k => base.filter(c => c.situacao === k).length, tot = base.length || 1;
    const vis = visiveis();
    const excelQ = new URLSearchParams({balancete:d.base.id, grupo:S.grupo, situacao:S.sit, q:S.q, com_saldo:String(S.comSaldo)});
    const excelUrl = '/api/v14/company/' + encodeURIComponent(cid()) + '/contas-balancete.xlsx?' + excelQ;
    view.innerHTML = `
      <div class="cb-top">
        <div><h2>Contas do balancete</h2><p class="small muted">Marque a situação de cada conta no mês. A marcação fica guardada para este balancete (data final ${esc(d.base.end)}) e mostra quem marcou e quando.</p></div>
        <div class="cb-acoes"><a class="btn ghost" id="cbExcel" href="${esc(excelUrl)}" title="Exportar as contas com os filtros atuais e as observações completas">Exportar Excel</a><label class="cb-bal"><span class="sr-only">Balancete</span><select id="cbBal">${d.balancetes.map(b => `<option value="${esc(b.id)}" ${b.id === d.base.id ? 'selected' : ''}>${esc(b.start)} a ${esc(b.end)}${b.label ? ' · ' + esc(b.label) : ''}</option>`).join('')}</select></label>
          <label class="btn ghost">Importar balancete<input type="file" id="cbFile" accept=".pdf,.csv,.xlsx,.xls" hidden></label></div>
      </div>
      <p class="small muted" id="cbSt" hidden></p>
      <div class="cb-prog" aria-label="Andamento"><div class="cb-bar"><i class="b-ok" style="width:${n('conciliada') / tot * 100}%"></i><i class="b-na" style="width:${n('nao_aplica') / tot * 100}%"></i><i class="b-an" style="width:${n('analise') / tot * 100}%"></i></div>
        <p><b>${n('conciliada') + n('nao_aplica')} de ${base.length}</b> contas resolvidas · ${n('conciliada')} conciliadas · ${n('nao_aplica')} não se aplica · ${n('analise')} em análise · <b>${n('pendente')} pendentes</b></p></div>
      <div class="cb-filtros">
        <div class="seg" role="radiogroup" aria-label="Contas">${[['patr', 'Patrimoniais'], ['todas', 'Todas']].map(([k, l]) => `<button type="button" role="radio" aria-checked="${S.grupo === k}" data-g="${k}">${l}</button>`).join('')}</div>
        <select id="cbSit" aria-label="Situação"><option value="">Todas as situações</option>${Object.entries(SIT).map(([k, l]) => `<option value="${k}" ${S.sit === k ? 'selected' : ''}>${l}</option>`).join('')}</select>
        <input type="search" id="cbQ" placeholder="Buscar conta ou observação" value="${esc(S.q)}" aria-label="Buscar conta">
        <label class="check small"><input type="checkbox" id="cbSaldo" ${S.comSaldo ? 'checked' : ''}> <span>Só com saldo ou movimento</span></label>
      </div>
      <div class="cb-lote" id="cbLote" hidden><span id="cbLoteN"></span><button type="button" class="btn primary small" data-lote="conciliada">Marcar como conciliadas</button><button type="button" class="btn ghost small" data-lote="analise">Em análise</button><button type="button" class="btn ghost small" data-lote="nao_aplica">Não se aplica</button><button type="button" class="btn link" data-lote="limpar">Limpar seleção</button></div>
      <div class="cb-tab"><table><thead><tr><th class="ck"><input type="checkbox" id="cbAll" aria-label="Selecionar todas as visíveis"></th><th>Conta</th><th class="r">Saldo final</th><th>Evidência</th><th>Situação</th><th>Observação</th></tr></thead>
        <tbody>${vis.length ? vis.map(linha).join('') : `<tr><td colspan="6" class="cb-nada">${S.d.contas.length ? 'Nenhuma conta com esses filtros.' : 'O balancete não tem contas analíticas.'}</td></tr>`}</tbody></table></div>`;
    ligarTela();
  }
  function linha(c) {
    const ev = c.evidencia;
    const evh = ev ? `<a class="cb-ev ${ev.ok ? 'ok' : ''}" href="${esc(ev.link)}">${ev.ok ? '<b>Razão confere</b> · ' : ''}${esc(ev.texto)}</a>${ev.ok && c.situacao !== 'conciliada' ? `<button type="button" class="btn link cb-usar" data-usar="${esc(c.codigo)}">Marcar conciliada</button>` : ''}` : '<span class="muted small">—</span>';
    return `<tr class="sit-${c.situacao}${S.sel.has(c.codigo) ? ' sel' : ''}" data-c="${esc(c.codigo)}">
      <td class="ck"><input type="checkbox" data-pick="${esc(c.codigo)}" ${S.sel.has(c.codigo) ? 'checked' : ''} aria-label="Selecionar ${esc(c.descricao)}"></td>
      <td><b>${esc(c.descricao)}</b><small>${esc(c.classificacao)} · cód. ${esc(c.codigo)}</small></td>
      <td class="r num">${brl(c.saldo)}</td>
      <td class="ev">${evh}</td>
      <td><select class="cb-sit" data-sit="${esc(c.codigo)}" aria-label="Situação de ${esc(c.descricao)}">${Object.entries(SIT).map(([k, l]) => `<option value="${k}" ${c.situacao === k ? 'selected' : ''}>${l}</option>`).join('')}</select>
        ${c.por ? `<small class="cb-por">${esc(c.por)} · ${esc(new Date(c.em).toLocaleString('pt-BR', { dateStyle: 'short', timeStyle: 'short' }))}</small>` : ''}</td>
      <td class="cb-obs-cell"><button type="button" class="cb-obs${c.obs ? ' tem' : ''}" data-obs="${esc(c.codigo)}" aria-label="${esc('Ler ou editar observação de ' + c.descricao)}" title="Ler ou editar observação">${c.obs ? esc(c.obs) : 'Anotar'}</button></td></tr>`;
  }
  async function marcar(contas, situacao, obs) {
    const corpo = { fim: S.d.base.end, contas, situacao }; if (obs !== undefined) corpo.obs = obs;
    try {
      const r = await api('/api/v14/company/' + encodeURIComponent(cid()) + '/contas-balancete/marca', { method: 'POST', json: corpo });
      for (const c of S.d.contas) if (contas.includes(c.codigo)) {
        c.situacao = situacao; if (obs !== undefined) c.obs = obs;
        if (situacao === 'pendente' && !c.obs) { c.por = ''; c.em = ''; } else { c.por = r.por; c.em = r.em; }
      }
      S.sel.clear(); desenhar(); return true;
    } catch (e) { toast(e.message, true); return false; }
  }
  // Uma janela própria permite ler, selecionar e editar o texto inteiro no celular e no desktop.
  const obsDialog = document.createElement('dialog');
  obsDialog.className = 'dialog cb-obs-dialog'; obsDialog.id = 'cbObsDialog';
  obsDialog.setAttribute('aria-labelledby','cbObsTitle');
  obsDialog.innerHTML = `<form id="cbObsForm"><h2 id="cbObsTitle">Observação da conta</h2>
    <p class="muted small" id="cbObsAccount"></p><p class="muted small" id="cbObsAudit"></p>
    <label class="cb-obs-label" for="cbObsText">Observação completa</label>
    <textarea id="cbObsText" rows="8" maxlength="500" aria-describedby="cbObsCount"></textarea>
    <p class="small muted" id="cbObsCount" aria-live="polite"></p><p id="cbObsError" role="alert"></p>
    <div class="dialog-actions"><button type="button" class="btn ghost" id="cbObsCancel">Cancelar</button><button class="btn primary" id="cbObsSave">Salvar observação</button></div></form>`;
  document.body.appendChild(obsDialog);
  let obsAccount = null;
  const countObs = () => { $('cbObsCount').textContent = `${$('cbObsText').value.length}/500 caracteres · a observação não altera a situação da conta`; };
  function editarObservacao(c) {
    obsAccount = c;
    $('cbObsAccount').textContent = `${c.descricao} · código ${c.codigo} · competência até ${S.d.base.end}`;
    $('cbObsAudit').textContent = c.por ? `Última alteração: ${c.por} · ${new Date(c.em).toLocaleString('pt-BR')}` : 'Ainda sem anotação.';
    $('cbObsText').value = c.obs || ''; $('cbObsError').textContent = ''; countObs();
    obsDialog.showModal(); $('cbObsText').focus();
  }
  $('cbObsText').oninput = countObs;
  $('cbObsCancel').onclick = () => obsDialog.close();
  obsDialog.addEventListener('close', () => {
    if (obsAccount) { const b = view.querySelector(`[data-obs="${CSS.escape(obsAccount.codigo)}"]`); if (b) b.focus(); }
  });
  $('cbObsForm').onsubmit = async e => {
    e.preventDefault(); if (!obsAccount || $('cbObsSave').disabled) return;
    const text = $('cbObsText').value.trim();
    if (text.length > 500) { $('cbObsError').textContent = 'Use até 500 caracteres. O texto foi mantido para revisão.'; return; }
    $('cbObsSave').disabled = true; $('cbObsError').textContent = '';
    const ok = await marcar([obsAccount.codigo], obsAccount.situacao, text);
    $('cbObsSave').disabled = false;
    if (ok) { obsDialog.close(); toast('Observação salva por inteiro.'); }
    else $('cbObsError').textContent = 'Não foi possível salvar. O texto continua aqui; confira a mensagem e tente novamente.';
  };
  function ligarImport() {
    const f = $('cbFile'); if (!f) return;
    f.onchange = async () => {
      const file = f.files[0]; f.value = ''; if (!file) return;
      const st = $('cbSt'); st.hidden = false; st.textContent = `Lendo "${file.name}"…`;
      try {
        const fd = new FormData(); fd.append('file', file);
        const r = await api('/api/v5/company/' + encodeURIComponent(cid()) + '/audit', { method: 'POST', body: fd });
        const m = r.metadata || {}; toast(`Balancete importado: ${m.start} a ${m.end}, ${m.count} contas.`); S.bal = ''; carregar();
      } catch (e) { st.textContent = e.message; st.className = 'small cb-erro'; }
    };
  }
  function ligarTela() {
    ligarImport();
    $('cbBal').onchange = e => { S.bal = e.target.value; carregar(); };
    view.querySelectorAll('[data-g]').forEach(b => b.onclick = () => { S.grupo = b.dataset.g; store('sv.cb.grupo', S.grupo); desenhar(); });
    $('cbSit').onchange = e => { S.sit = e.target.value; desenhar(); };
    let t; $('cbQ').oninput = e => { clearTimeout(t); t = setTimeout(() => { S.q = e.target.value; const pos = e.target.selectionStart; desenhar(); const q = $('cbQ'); q.focus(); q.setSelectionRange(pos, pos); }, 180); };
    $('cbSaldo').onchange = e => { S.comSaldo = e.target.checked; store('sv.cb.saldo', S.comSaldo ? '1' : '0'); desenhar(); };
    view.querySelectorAll('[data-sit]').forEach(s => s.onchange = () => marcar([s.dataset.sit], s.value));
    view.querySelectorAll('[data-usar]').forEach(b => b.onclick = () => marcar([b.dataset.usar], 'conciliada'));
    view.querySelectorAll('[data-obs]').forEach(b => b.onclick = () => {
      const c = S.d.contas.find(x => x.codigo === b.dataset.obs); if (c) editarObservacao(c);
    });
    const lote = () => { $('cbLote').hidden = !S.sel.size; $('cbLoteN').textContent = `${S.sel.size} conta${S.sel.size === 1 ? '' : 's'} selecionada${S.sel.size === 1 ? '' : 's'}`; };
    view.querySelectorAll('[data-pick]').forEach(cb => cb.onchange = () => { cb.checked ? S.sel.add(cb.dataset.pick) : S.sel.delete(cb.dataset.pick); cb.closest('tr').classList.toggle('sel', cb.checked); lote(); });
    $('cbAll').onchange = e => { visiveis().forEach(c => e.target.checked ? S.sel.add(c.codigo) : S.sel.delete(c.codigo)); view.querySelectorAll('[data-pick]').forEach(cb => { cb.checked = e.target.checked; cb.closest('tr').classList.toggle('sel', cb.checked); }); lote(); };
    view.querySelectorAll('[data-lote]').forEach(b => b.onclick = () => { if (b.dataset.lote === 'limpar') { S.sel.clear(); desenhar(); return; } marcar([...S.sel], b.dataset.lote); });
    lote();
  }
  if (new URLSearchParams(location.search).get('vista') === 'balancete') setTimeout(() => ligar(true), 0);
})();
