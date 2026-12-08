var plur = window.plur || function (n, um, varios) { return n + ' ' + (Number(n) === 1 ? um : varios); }; window.plur = plur;  // v1.9.12: plural de verdade
/* Saldovera — Fiscal × Contábil: Resumo por Acumulador (fiscal) × Comparativo de Movimento (contábil),
   por total do período, com as regras da empresa. O cálculo e o ZIP de evidências são os mesmos da
   versão anterior (/api/v4/.../fiscal/reconcile); esta tela só mudou o layout. */
(function () {
  'use strict';
  const $ = id => document.getElementById(id);
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const enc = encodeURIComponent;
  const BRL = new Intl.NumberFormat('pt-BR', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  const money = v => { const n = Number(v); if (!isFinite(n)) return '–'; return n < 0 ? '−' + BRL.format(-n) : BRL.format(n); };
  const S = { csrf: '', cid: '', ctx: null, files: { f: null, c: null } };
  /* v3.0.220 (a3): toast único em window.SVToast (sv_ui.js) — 4,5s ok / 9s erro, role=alert. */
  /* v3.0.220: 'Ausente' é neutro (um lado não tem movimento) — selo .tag.muted, não âmbar. */
  const STATUS = { conciliado: ['st ok', 'Conciliado'], divergente: ['st bad', 'Divergente'], ausente: ['tag muted', 'Ausente'] };

  async function boot() {
    S.csrf = (await fetch('/api/bootstrap', { credentials: 'same-origin', cache: 'no-store' }).then(r => r.json())).csrf;
    S.cid = window.DMF && window.DMF.cid; if (!S.cid) return;
    const r = await fetch('/api/v16/company/' + enc(S.cid) + '/fiscal', { credentials: 'same-origin', cache: 'no-store' });
    S.ctx = r.ok ? await r.json() : null;
    if (!S.ctx) { if (window.SVEstado) window.SVEstado($('result'), 'erro', { titulo: 'Não foi possível abrir a conferência desta empresa.', texto: 'Tente de novo. Se continuar, confira a conexão.' }); else $('result').innerHTML = '<p class="fx-empty">Não foi possível abrir a conferência desta empresa.</p>'; return; }
    renderRules();
    if (S.ctx.ultima) renderResult(S.ctx.ultima, true);
    state();
  }

  /* v1.9.9 — regras por empresa: montar, salvar rascunho e aprovar */
  S.ed = null; S.lidos = null;
  function editor() {
    const c = S.ctx;
    if (!S.ed) S.ed = (c.rascunho && c.rascunho.regras) ? c.rascunho.regras.map(r => ({ ...r, acumuladores: r.acumuladores.join(';'), contas: r.contas.join(';') }))
      : c.regras.length ? c.regras.map(r => ({ grupo: r.grupo, acumuladores: r.acumuladores.join(';'), secao: r.secao || 'SAÍDAS', contas: r.contas.map(x => x.codigo).join(';'), natureza: (r.contas[0] || {}).natureza || 'C', operacional: r.operacional }))
      : [{ grupo: 'VENDAS', acumuladores: '', secao: 'SAÍDAS', contas: '', natureza: 'C', operacional: true }];
    const L = S.lidos;
    $('rulesSub').innerHTML = 'Monte os grupos: quais <b>acumuladores</b> da Escrita Fiscal correspondem a quais <b>contas</b> do Comparativo. Só depois de aprovar a comparação roda.';
    $('rules').innerHTML = `<div class="fx-ed">${S.ed.map((r, i) => `<div class="fx-ed-r" data-i="${i}">
        <input data-f="grupo" value="${esc(r.grupo)}" placeholder="Grupo (ex.: VENDAS)" maxlength="60" aria-label="Nome do grupo">
        <label>Acumuladores<input data-f="acumuladores" value="${esc(r.acumuladores)}" placeholder="5101;5102;6101"></label>
        <label>Seção<select data-f="secao"><option${r.secao !== 'ENTRADAS' ? ' selected' : ''}>SAÍDAS</option><option${r.secao === 'ENTRADAS' ? ' selected' : ''}>ENTRADAS</option></select></label>
        <label>Contas (código reduzido)<input data-f="contas" value="${esc(r.contas)}" placeholder="408;411"></label>
        <label>Natureza<select data-f="natureza"><option value="C"${r.natureza !== 'D' ? ' selected' : ''}>credora (receita)</option><option value="D"${r.natureza === 'D' ? ' selected' : ''}>devedora (custo/devolução)</option></select></label>
        <label class="fx-chk"><input type="checkbox" data-f="operacional"${r.operacional !== false ? ' checked' : ''}> entra no total operacional</label>
        <button type="button" class="btn link small" data-rm="${i}">tirar grupo</button></div>`).join('')}
      <div class="fx-ed-a"><button type="button" class="btn ghost small" id="edAdd">Adicionar grupo</button>
        <button type="button" class="btn ghost small" id="edLer" ${S.fiscais.length || S.files.c ? '' : 'disabled title="Escolha os PDFs ao lado primeiro"'}>Listar acumuladores e contas dos PDFs</button></div>
      ${L ? `<details class="fx-lidos" open><summary>Encontrado nos PDFs: ${plur(L.acumuladores.length, 'acumulador', 'acumuladores')}, ${plur(L.contas.length, 'conta', 'contas')} com movimento</summary>
        <div class="fx-lidos-g"><div><b>Acumuladores</b><ul>${L.acumuladores.map(a => `<li><code>${esc(a.codigo)}</code> ${esc(a.secao.toLowerCase())} <span>${money(a.valor)}</span></li>`).join('')}</ul></div>
        <div><b>Contas do Comparativo</b><ul>${L.contas.slice(0, 60).map(a => `<li><code>${esc(a.codigo)}</code> ${esc(a.nome)} <span>${money(a.movimento)}${a.natureza ? ' ' + esc(a.natureza) : ''}</span></li>`).join('')}</ul></div></div></details>` : ''}
      ${c.aprovacao ? `<p class="muted small">Em vigor: versão ${c.aprovacao.versao}, aprovada por ${esc(c.aprovacao.por)} em ${esc(String(c.aprovacao.em).slice(0, 10).split('-').reverse().join('/'))}.</p>` : ''}
      <label class="confirm small"><input type="checkbox" id="edOk"> Conferi acumuladores, contas e natureza de cada grupo.</label>
      <div class="fx-ed-a"><button type="button" class="btn ghost small" id="edSalvar">Salvar rascunho</button><button type="button" class="btn primary small" id="edAprovar" disabled>Aprovar regras</button>
        ${c.homologado ? '<button type="button" class="btn link small" id="edFechar">Cancelar</button>' : ''}</div></div>`;
    const ler = () => { $('rules').querySelectorAll('.fx-ed-r').forEach(row => { const r = S.ed[+row.dataset.i]; row.querySelectorAll('[data-f]').forEach(f => { r[f.dataset.f] = f.type === 'checkbox' ? f.checked : f.value; }); }); };
    $('rules').querySelectorAll('[data-rm]').forEach(b => b.onclick = async () => { const g = S.ed[+b.dataset.rm]; if (!(await SVConfirma(`Tirar o grupo "${g.grupo || 'sem nome'}"?\n\nOs acumuladores e as contas dele saem das regras desta empresa.`))) return; ler(); S.ed.splice(+b.dataset.rm, 1); editor(); });
    $('edAdd').onclick = () => { ler(); S.ed.push({ grupo: '', acumuladores: '', secao: 'SAÍDAS', contas: '', natureza: 'C', operacional: true }); editor(); };
    $('edOk').onchange = () => { $('edAprovar').disabled = !$('edOk').checked; };
    if ($('edFechar')) $('edFechar').onclick = () => { S.editando = false; S.ed = null; renderRules(); };
    $('edLer').onclick = async () => {
      ler(); const b = $('edLer'); const restaurar = window.SVBusy ? window.SVBusy(b, 'Lendo os PDFs…') : (() => { b.disabled = true; b.textContent = 'Lendo os PDFs…'; return () => { b.disabled = false; b.textContent = 'Listar acumuladores e contas dos PDFs'; }; })();
      const fd = new FormData(); S.fiscais.forEach(f => fd.append('fiscal', f)); if (S.files.c) fd.append('contabil', S.files.c);
      try { const r = await fetch('/api/v20/company/' + enc(S.cid) + '/fiscal/ler', { method: 'POST', credentials: 'same-origin', headers: { 'x-dmf-csrf': S.csrf }, body: fd });
        const d = await r.json().catch(() => ({})); if (!r.ok) throw new Error(typeof d.detail === 'string' ? d.detail : 'Não foi possível ler os PDFs');
        S.lidos = d; restaurar(); editor(); } catch (e) { window.SVToast(e.message, 'erro'); restaurar(); }
    };
    const salvar = async aprovar => {
      ler();
      try { const r = await fetch('/api/v20/company/' + enc(S.cid) + '/fiscal/regras', { method: 'POST', credentials: 'same-origin', headers: { 'x-dmf-csrf': S.csrf, 'content-type': 'application/json' },
          body: JSON.stringify({ regras: S.ed, aprovar, por: (() => { try { return localStorage.getItem('sv.por') || ''; } catch (_) { return ''; } })() }) });
        const d = await r.json().catch(() => ({})); if (!r.ok) throw new Error(typeof d.detail === 'string' ? d.detail : 'Não foi possível salvar');
        window.SVToast(aprovar ? `Regras aprovadas (versão ${d.versao}).` : 'Rascunho salvo.');
        S.ctx = await fetch('/api/v16/company/' + enc(S.cid) + '/fiscal', { credentials: 'same-origin', cache: 'no-store' }).then(x => x.json());
        if (aprovar) { S.editando = false; S.ed = null; } renderRules(); state();
      } catch (e) { window.SVToast(e.message, 'erro'); }
    };
    $('edSalvar').onclick = () => salvar(false);
    $('edAprovar').onclick = () => salvar(true);
  }
  function renderRules() {
    const c = S.ctx;
    if (!c.homologado || S.editando) { editor(); return; }
    $('rulesSub').innerHTML = (c.regras_da_empresa ? `Regras aprovadas desta empresa (versão ${c.aprovacao.versao}). ` : 'Regras homologadas desta empresa. ')
      + 'Acumuladores da Escrita Fiscal confrontados com cada conta contábil. Confira antes de comparar.'
      + (c.pre_homologada ? '' : ' <button type="button" class="btn link small" id="edAbrir">Editar regras</button>');
    $('rules').innerHTML = c.regras.map(r => `<div class="rule${r.operacional ? '' : ' fora'}"><div class="rule-h"><b>${esc(r.grupo.replace(' — SEGREGADO', ''))}</b>${r.operacional ? '' : '<span class="tag">fora do operacional</span>'}</div>
      <div class="rule-b"><span class="lbl">Acumuladores</span><span class="codes">${r.acumuladores.map(a => `<code>${esc(a)}</code>`).join('')}${r.secao ? ` <small>${esc(r.secao.toLowerCase())}</small>` : ''}</span></div>
      <div class="rule-b"><span class="lbl">Conta</span><span>${r.contas.map(x => `<code>${esc(x.codigo)}</code> ${esc(x.nome || '')}${x.natureza ? ` <small>(${x.natureza === 'C' ? 'credora' : 'devedora'})</small>` : ''}`).join('<br>')}</span></div></div>`).join('')
      + '<label class="confirm small"><input type="checkbox" id="okRules"> Conferi as regras acima.</label>';
    $('okRules').onchange = state;
    if ($('edAbrir')) $('edAbrir').onclick = () => { S.editando = true; S.ed = null; renderRules(); };
  }

  // v3.0.1: o botão Comparar fica sempre visível e diz o que falta; ao clicar sem tudo pronto, leva até o que falta
  function falta() {
    if (!S.ctx || !S.ctx.homologado) return ['Configure as regras desta empresa', $('rules')];
    if (!S.files.f) return ['Falta o Resumo por Acumulador', $('dropF')];
    if (!S.files.c) return ['Falta o relatório contábil', $('dropC')];
    if (!$('okScope').checked) return ['Confirme o escopo', $('okScope')];
    if (!$('okRules') || !$('okRules').checked) return ['Marque “Conferi as regras”', $('okRules') || $('rules')];
    return null;
  }
  function state() {
    const f = falta();
    $('btnRun').classList.toggle('pending', !!f);
    $('btnRun').setAttribute('aria-disabled', String(!!f));
    $('runHint').textContent = f ? f[0] : '';
  }

  // v1.9.9 — o lado fiscal aceita vários arquivos (um Resumo por Acumulador por estabelecimento)
  S.fiscais = [];
  function listaFiscal() {
    const ul = $('listaF');
    ul.hidden = S.fiscais.length < 2;
    ul.innerHTML = S.fiscais.map((f, i) => `<li><span>${esc(f.name)}</span><button type="button" class="btn link small" data-rm="${i}">tirar</button></li>`).join('');
    ul.querySelectorAll('[data-rm]').forEach(b => b.onclick = () => { S.fiscais.splice(Number(b.dataset.rm), 1); S.files.f = S.fiscais[0] || null; marcarF(); });
  }
  function marcarF() {
    const st = $('stF');
    st.textContent = !S.fiscais.length ? 'Solte um ou mais PDFs aqui ou clique para escolher'
      : S.fiscais.length === 1 ? S.fiscais[0].name : `${S.fiscais.length} arquivos — os acumuladores serão somados`;
    st.className = S.fiscais.length ? 'ok' : '';
    $('dropF').classList.toggle('has', !!S.fiscais.length);
    listaFiscal(); state(); if (S.ctx && (!S.ctx.homologado || S.editando)) editor();
  }
  function pick(lado, file, lista) {
    const st = lado === 'f' ? $('stF') : $('stC');
    const arquivos = lista && lista.length ? [...lista] : (file ? [file] : []);
    if (!arquivos.length) return;
    if (arquivos.some(f => !/\.pdf$/i.test(f.name))) { st.textContent = 'Escolha PDFs exportados do sistema contábil.'; st.className = 'err'; if (lado === 'c') S.files.c = null; state(); return; }
    if (lado === 'f') {
      for (const f of arquivos) if (!S.fiscais.some(x => x.name === f.name && x.size === f.size)) S.fiscais.push(f);
      S.files.f = S.fiscais[0] || null; marcarF(); return;
    }
    S.files.c = arquivos[0]; st.textContent = arquivos[0].name; st.className = 'ok';
    $('dropC').classList.add('has');
    state(); if (S.ctx && (!S.ctx.homologado || S.editando)) editor();
  }
  [['f', 'fFiscal', 'dropF'], ['c', 'fContabil', 'dropC']].forEach(([lado, inp, drop]) => {
    $(inp).onchange = e => pick(lado, null, e.target.files);
    const d = $(drop);
    d.addEventListener('dragover', e => { e.preventDefault(); d.classList.add('over'); });
    d.addEventListener('dragleave', () => d.classList.remove('over'));
    d.addEventListener('drop', e => { e.preventDefault(); d.classList.remove('over'); pick(lado, null, e.dataTransfer.files); });
  });
  $('okScope').onchange = state;

  $('btnRun').onclick = async () => {
    const f = falta();
    if (f) { const el = f[1]; if (el) { el.scrollIntoView({ behavior: 'smooth', block: 'center' }); el.classList.add('chama'); setTimeout(() => el.classList.remove('chama'), 1600); if (el.focus) el.focus({ preventScroll: true }); } window.SVToast(f[0] + '.', 'erro'); return; }
    const b = $('btnRun'); const restaurar = window.SVBusy ? window.SVBusy(b, 'Comparando…') : (() => { b.disabled = true; b.textContent = 'Comparando…'; return () => { b.disabled = false; b.textContent = 'Comparar'; }; })();
    const fd = new FormData();
    S.fiscais.forEach(f => fd.append('fiscal', f)); fd.append('contabil', S.files.c); fd.append('confirmed_scope', 'true'); fd.append('confirmed_rules', 'true');
    try {
      const r = await fetch('/api/v4/company/' + enc(S.cid) + '/fiscal/reconcile', { method: 'POST', credentials: 'same-origin', headers: { 'x-dmf-csrf': S.csrf }, body: fd });
      const d = await r.json().catch(() => ({}));
      if (!r.ok) throw new Error(typeof d.detail === 'string' ? d.detail : 'Não foi possível comparar.');
      d.em = new Date().toISOString(); renderResult(d, false); window.SVToast('Comparação concluída.');
    } catch (e) { window.SVToast(e.message, 'erro'); }
    finally { restaurar(); state(); }
  };

  function renderResult(r, antiga) {
    const rows = r.results || [];
    const quando = r.em ? String(r.em).slice(0, 10).split('-').reverse().join('/') : '';
    const MES = ['janeiro', 'fevereiro', 'março', 'abril', 'maio', 'junho', 'julho', 'agosto', 'setembro', 'outubro', 'novembro', 'dezembro'];
    const per = String(r.period || '').replace(/^(\d{4})-(\d{2}) a (\d{4})-(\d{2})$/, (m, a1, m1, a2, m2) => a1 === a2 ? `${MES[+m1 - 1]} a ${MES[+m2 - 1]} de ${a2}` : `${MES[+m1 - 1]} de ${a1} a ${MES[+m2 - 1]} de ${a2}`);
    $('resSub').textContent = `${antiga ? 'Última conferência' : 'Conferência'} de ${per || 'período'}${quando ? ` · feita em ${quando}` : ''} · ${plur(r.ignored_count || 0, 'acumulador', 'acumuladores')} fora das regras.`;
    const op = rows.filter(x => x.operational !== false);
    const tot = k => op.reduce((n, x) => n + Number(x[k] || 0), 0);
    const div = rows.filter(x => x.status === 'divergente').length;
    $('kpis').hidden = false;
    $('kpis').innerHTML = `<div><span>Fiscal (operacional)</span><b>${money(tot('fiscal'))}</b></div><div><span>Contábil (operacional)</span><b>${money(tot('accounting'))}</b></div>
      <div class="${Math.abs(tot('difference')) < 0.005 ? 'ok' : Math.abs(tot('difference')) <= Math.abs(tot('fiscal')) * 0.01 ? 'warn' : 'bad'}"><span>Diferença</span><b>${money(tot('difference'))}</b></div>
      <div><span>Situação</span><b class="small-b">${div ? `${plur(div, 'grupo', 'grupos')} com diferença` : 'Tudo conciliado'}</b></div>`;
    $('result').innerHTML = rows.length ? `<table class="fx-t"><thead><tr><th>Grupo</th><th class="r">Fiscal</th><th class="r">Contábil</th><th class="r">Diferença</th><th>Situação</th></tr></thead><tbody>${rows.map(x => {
      const st = STATUS[x.status] || ['', x.status];
      return `<tr${x.operational === false ? ' class="fora"' : ''}><td><b>${esc(String(x.category).replace(' — SEGREGADO', ''))}</b><small>Acumuladores ${esc(x.fiscalCode)} · conta ${esc(x.accountCode)}${x.operational === false ? ' · fora do total operacional' : ''}</small></td>
        <td class="r">${money(x.fiscal)}</td><td class="r">${money(x.accounting)}</td><td class="r ${Math.abs(Number(x.difference)) >= 0.005 ? 'neg' : ''}">${money(x.difference)}</td>
        <td><span class="${st[0]}">${esc(st[1])}</span></td></tr>`; }).join('')}</tbody></table>` : '<p class="fx-empty">Nenhum grupo comparado.</p>';
    const warns = (r.warnings || []).map(w => typeof w === 'string' ? w : w.detalhe).filter(Boolean);
    // v3.0.1: avisos por gravidade (atenção antes de informação), no máximo 2 à vista
    const todos = warns.concat(r.limitations ? [r.limitations] : []);
    const ATENCAO = /fora das? regras|n[ãa]o comprovad|parcial|diverg|n[ãa]o (?:foi|é) calculad|aten[çc][ãa]o|confira/i;
    const lista = todos.map(w => ({ w, at: ATENCAO.test(w) })).sort((a, b) => b.at - a.at);
    const li = x => `<li class="${x.at ? 'at' : 'in'}"><span class="wi" aria-hidden="true">${x.at ? '!' : 'i'}</span><span><b class="sr-only">${x.at ? 'Atenção: ' : 'Informação: '}</b>${esc(x.w)}</span></li>`;
    if (lista.length) $('result').insertAdjacentHTML('beforeend', `<ul class="fx-warns">${lista.slice(0, 2).map(li).join('')}</ul>`
      + (lista.length > 2 ? `<details class="fx-warns-mais"><summary>Ver mais ${plur(lista.length - 2, 'aviso', 'avisos')}</summary><ul class="fx-warns">${lista.slice(2).map(li).join('')}</ul></details>` : ''));
    if (r.evidence_id) { const z = $('btnZip'); z.hidden = false; z.href = '/api/v4/company/' + enc(S.cid) + '/fiscal/evidence/' + r.evidence_id; }
  }
  boot();
})();
