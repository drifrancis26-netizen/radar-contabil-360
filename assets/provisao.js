/* Saldovera v3.0.28 — Provisões do SPED Fiscal. Lista de CFOPs (entradas, saídas, ICMS) à esquerda; ao clicar,
   a regra e, embaixo, os documentos e os lançamentos daquele CFOP — como no Conciliador. */
(function () {
  'use strict';
  const $ = id => document.getElementById(id);
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const enc = encodeURIComponent;
  const S = { csrf: '', cid: '', sha: '', base: null, res: null, prev: null, sel: '', aba: 'docs', det: null, edit: '' };
  const brData = iso => iso ? iso.split('-').reverse().join('/') : '';
  const cnpjFmt = c => String(c || '').replace(/^(\d{2})(\d{3})(\d{3})(\d{4})(\d{2})$/, '$1.$2.$3/$4-$5');
  const plur = (n, a, b) => `${Number(n).toLocaleString('pt-BR')} ${Number(n) === 1 ? a : b}`;
  /* v3.0.220 (a3): toast único em window.SVToast (sv_ui.js) — 4,5s ok / 9s erro, role=alert. */
  async function api(path, opts = {}) {
    const headers = { ...(opts.headers || {}) };
    if (opts.method && opts.method !== 'GET') headers['x-dmf-csrf'] = S.csrf;
    if (opts.json !== undefined) { headers['content-type'] = 'application/json'; opts = { ...opts, body: JSON.stringify(opts.json) }; }
    let r = await fetch(path, { credentials: 'same-origin', cache: 'no-store', ...opts, headers });
    // v3.0.63: sessão vencida ou token trocado → renova a sessão e repete uma vez (o pedido rejeitado não gravou nada)
    if ((r.status === 401 || r.status === 403) && !opts._repetido) {
      const b0 = await r.clone().json().catch(() => ({}));
      if (/sess[aã]o/i.test(String(b0.detail || ''))) {
        try { S.csrf = (await fetch('/api/bootstrap', { credentials: 'same-origin', cache: 'no-store' }).then(x => x.json())).csrf; if (window.DMF) window.DMF.token = S.csrf; } catch (_) {}
        return api(path, { ...opts, _repetido: true });
      }
    }
    const b = await r.json().catch(() => ({}));
    if (!r.ok) {
      const e = new Error(r.status === 401 || r.status === 403 ? 'A sessão expirou e não foi possível renová-la. Aperte F5 para recarregar a página (o que já foi salvo continua salvo).'
                                : (typeof b.detail === 'string' ? b.detail : (b.detail && b.detail.mensagem) || 'Não foi possível concluir a operação'));
      if (b.detail && typeof b.detail === 'object') e.detalhe = b.detail;
      throw e;
    }
    return b;
  }
  const A = () => '/api/v22/company/' + enc(S.cid) + '/sped-provisao';
  const conta = code => (S.base?.contas || []).find(x => x.code === code);
  const nomeConta = code => { if (!code) return ''; const c = conta(code); return c ? c.description : '⚠ conta não encontrada no plano'; };
  const campoConta = (id, rot, val, ph) => `<label class="fld">${rot}<input id="${id}" data-conta value="${esc(val || '')}" placeholder="${esc(ph || 'Código ou nome')}" data-conta><span class="nm">${esc(nomeConta(val))}</span></label>`;
  const seg = (id, opts, val) => `<div class="seg" id="${id}" role="group">${opts.map(([v, t]) => `<button type="button" data-v="${v}" aria-pressed="${v === val}">${t}</button>`).join('')}</div>`;
  const segVal = id => ($(id)?.querySelector('[aria-pressed="true"]') || {}).dataset?.v || '';
  function ligarSeg(root) {
    root.querySelectorAll('.seg').forEach(s => s.addEventListener('click', ev => {
      const b = ev.target.closest('button'); if (!b) return;
      s.querySelectorAll('button').forEach(x => x.setAttribute('aria-pressed', String(x === b))); s.dispatchEvent(new Event('change'));
    }));
    root.querySelectorAll('input[data-conta]').forEach(i => i.addEventListener('change', () => { const n = i.parentElement.querySelector('.nm'); if (n) n.textContent = nomeConta(i.value.trim()); }));
  }

  async function boot() {
    S.csrf = (await fetch('/api/bootstrap', { credentials: 'same-origin', cache: 'no-store' }).then(r => r.json())).csrf;
    if (window.DMF) window.DMF.token = S.csrf;
    S.cid = window.DMF && window.DMF.cid; if (!S.cid) return;
    await carregarBase();
    if (S.base.arquivos.length) await abrir(S.base.arquivos[0].sha);
  }

  async function carregarBase() {
    S.base = await api(A());
    $('contas').innerHTML = S.base.contas.map(c => `<option value="${esc(c.code)}">${esc(c.class_code)} · ${esc(c.description)}</option>`).join('');
    $('selArq').innerHTML = S.base.arquivos.map(a => `<option value="${a.sha}">${esc(brData(a.inicio).slice(3))} · ${esc(a.nome)}</option>`).join('');
    $('selArq').hidden = !S.base.arquivos.length;
  }

  // v3.0.116: busca de notas em todos os SPEDs importados (valor, número, participante, CNPJ ou chave)
  let tBusca = 0, ultimaBusca = '';
  async function buscar() {
    const q = $('buscaNota').value.trim(), box = $('buscaRes');
    if (q.length < 2) { box.hidden = true; return; }
    if (q === ultimaBusca && !box.hidden) return;
    ultimaBusca = q; box.hidden = false; box.innerHTML = '<p class="sub">Procurando em todos os meses…</p>';
    let r; try { r = await api('/api/v22/company/' + enc(S.cid) + '/sped-provisao-busca?q=' + enc(q)); } catch (e) { box.innerHTML = `<p class="sub">${esc(e.message)}</p>`; return; }
    if (q !== $('buscaNota').value.trim()) return;
    if (!r.resultados.length) { box.innerHTML = `<p class="sub">Nenhuma nota com "${esc(q)}" nos ${plur(r.arquivos || 0, 'SPED importado', 'SPEDs importados')}.</p>`; return; }
    const mes = p => p ? brData(p + '-01').slice(3) : '';
    box.innerHTML = `<p class="sub">${plur(r.total, 'nota encontrada', 'notas encontradas')}${r.total > r.resultados.length ? ` (mostrando ${r.resultados.length})` : ''} em ${plur(r.arquivos, 'SPED', 'SPEDs')}</p>
      <ul>${r.resultados.map((x, i) => `<li><button type="button" role="option" data-i="${i}">
        <span class="bn-l1"><b>${esc(x.modelo)} ${esc(x.numero)}</b> · ${esc(x.participante || '—')}</span><span class="bn-v">${esc(x.valor)}</span>
        <span class="bn-l2">${x.op === 'S' ? 'Saída' : 'Entrada'} ${brData(x.data)} · CFOP ${esc(x.cfop)} · SPED ${esc(mes(x.periodo))} · achou por ${esc(x.motivo)}</span></button></li>`).join('')}</ul>`;
    box.querySelectorAll('[data-i]').forEach(b => b.onclick = () => irPara(r.resultados[+b.dataset.i]));
  }
  async function irPara(x) {
    $('buscaRes').hidden = true;
    if (S.sha !== x.sha) { S.sel = x.cfop; await abrir(x.sha); }
    S.sel = x.cfop; S.aba = 'docs'; S.edit = ''; lista(); await detalhe();
    const tr = document.querySelector(`#abaCorpo tr[data-linha="${x.linha}"]`);
    if (tr) { tr.classList.add('achado'); tr.scrollIntoView({ block: 'center', behavior: 'smooth' }); setTimeout(() => tr.classList.remove('achado'), 4000); }
    else window.SVToast(`Nota ${x.numero} está no CFOP ${x.cfop} de ${brData(x.data)}.`);
  }
  $('buscaNota').addEventListener('input', () => { clearTimeout(tBusca); tBusca = setTimeout(buscar, 350); });
  $('buscaNota').addEventListener('keydown', e => { if (e.key === 'Enter') { clearTimeout(tBusca); ultimaBusca = ''; buscar(); } if (e.key === 'Escape') $('buscaRes').hidden = true; if (e.key === 'ArrowDown') { const b = $('buscaRes').querySelector('button[role="option"]'); if (b) { e.preventDefault(); b.focus(); } } });
  /* v3.0.220 (a8/P8): setas ↑/↓ + Enter no dropdown de busca (SVListNav); Esc volta ao campo. */
  if (window.SVListNav) window.SVListNav($('buscaRes'), 'button[role="option"]');
  $('buscaRes').addEventListener('keydown', e => { if (e.key === 'Escape') { $('buscaRes').hidden = true; $('buscaNota').focus(); } });
  $('buscaNota').addEventListener('focus', () => { if ($('buscaRes').innerHTML && $('buscaNota').value.trim().length >= 2) $('buscaRes').hidden = false; });
  document.addEventListener('click', e => { if (!e.target.closest('.pv-busca')) $('buscaRes').hidden = true; });

  async function abrir(sha) {
    S.sha = sha; $('selArq').value = sha;
    S.res = await api(A() + '/' + sha);
    ['vazio'].forEach(i => { $(i).hidden = true; });
    ['kpis', 'work', 'foot', 'btnXlsx', 'btnTxt'].forEach(i => { $(i).hidden = false; });
    $('btnXlsx').href = A() + '/' + sha + '/conferencia.xlsx';
    const primeiroPend = S.res.cfops.find(c => c.estado === 'pendente');
    S.sel = S.sel && (S.sel === 'cfg' || S.sel === 'ICMS' || S.res.cfops.some(c => c.cfop === S.sel)) ? S.sel
      : (!S.base.cfg.conta_fornecedor ? 'cfg' : (primeiroPend ? primeiroPend.cfop : 'cfg'));
    await atualizar();
  }

  async function atualizar(soPrevia) {
    if (!soPrevia) S.res = await api(A() + '/' + S.sha);
    S.prev = await api(A() + '/' + S.sha + '/previa');
    kpis(); lista(); rodape(); await detalhe();
  }

  function kpis() {
    const r = S.res, ap = r.apuracao;
    $('kpis').innerHTML = `<div class="kpi emp"><b>${esc(r.empresa)}</b><span>${esc(cnpjFmt(r.cnpj))} · ${brData(r.inicio)} a ${brData(r.fim)}</span></div>
      <div class="kpi"><b>R$ ${esc(r.entradas.total)}</b><span>Entradas · ${plur(r.entradas.docs, 'documento', 'documentos')}</span></div>
      <div class="kpi"><b>R$ ${esc(r.saidas.total)}</b><span>Saídas · ${plur(r.saidas.docs, 'documento', 'documentos')}</span></div>
      <div class="kpi"><b>${ap ? 'R$ ' + esc(ap.icms_recolher) : '—'}</b><span>ICMS a recolher (E110)</span></div>
      <div class="kpi"><b>${r.fora.length}</b><span>Canceladas/denegadas fora</span></div>`;
  }

  function lista() {
    const r = S.res;
    const item = (key, cf, nm, vl, chip) => `<button type="button" class="item" data-k="${key}" aria-current="${S.sel === key}">
      <span class="cf">${cf}</span><span class="nm">${esc(nm)}</span><span class="vl">${esc(vl)}</span><span class="ch">${chip}</span></button>`;
    const chipDe = c => (c.estado === 'provisionar' ? '<span class="chip prov">Provisionar' + (c.regra && c.regra.agrupar && c.regra.agrupar !== 'nota' ? (c.regra.agrupar === 'dia' ? ' · por dia' : ' · no mês') : '') + '</span>'
      : c.estado === 'ignorar' ? '<span class="chip ign">Não lançar</span>' : '<span class="chip warn">Definir regra</span>') + (c.excecoes ? `<span class="chip ex">${plur(c.excecoes, 'exceção', 'exceções')}</span>` : '');
    const grupo = (rot, cs) => cs.length ? `<div class="grp"><span>${rot}</span><span>${cs.filter(c => c.estado === 'pendente').length ? cs.filter(c => c.estado === 'pendente').length + ' a definir' : 'ok'}</span></div>` +
      cs.map(c => item(c.cfop, c.cfop, c.natureza.rotulo, c.valor, chipDe(c))).join('') : '';
    const cfgOk = S.base.cfg.conta_fornecedor && (S.base.cfg.conta_clientes || !r.cfops.some(c => c.natureza.op === 'S'));
    const ic = S.base.cfg.lancar_icms_saidas ? '<span class="chip prov">Lançar</span>' : '<span class="chip ign">Desligado</span>';
    $('lista').innerHTML = `<div class="grp"><span>Empresa</span></div>` + item('cfg', '⚙', 'Contas padrão e participantes', '', cfgOk ? '<span class="chip prov">Configurado</span>' : '<span class="chip warn">Configurar</span>') +
      grupo('Entradas', r.cfops.filter(c => c.natureza.op === 'E')) + grupo('Saídas', r.cfops.filter(c => c.natureza.op === 'S')) +
      (r.apuracao ? `<div class="grp"><span>Apuração</span></div>` + item('ICMS', 'ICMS', 'ICMS das saídas e ajustes (E110/E111)', r.apuracao.icms_recolher, ic) : '');
    $('lista').querySelectorAll('.item').forEach(b => b.addEventListener('click', () => { S.sel = b.dataset.k; S.aba = 'docs'; S.edit = ''; lista(); detalhe(); }));
  }

  function rodape() {
    const p = S.prev, t = p.totais;
    const ok = v => v ? '<span class="ok">✓</span>' : '<span class="no">✗</span>';
    const ic = t.icms.lancado_liquido !== undefined ? ` · ICMS <b>${esc(t.icms.lancado_liquido)}</b> de ${esc(t.icms.e110_recolher)} ${ok(t.icms.lancado_liquido === t.icms.e110_recolher)}` : '';
    $('foot').innerHTML = `<span>Entradas <b>${esc(t.entradas.provisionado)}</b> + não lançado ${esc(t.entradas.ignorado)} = ${esc(t.entradas.notas)} ${ok(t.entradas.confere)}</span>
      <span>Saídas <b>${esc(t.saidas.provisionado)}</b> + não lançado ${esc(t.saidas.ignorado)} = ${esc(t.saidas.notas)} ${ok(t.saidas.confere)}</span><span>${ic}</span>
      <span class="sp">${p.pendencias.length ? `<button type="button" class="lnk" id="vPend">${plur(p.pendencias.length, 'pendência', 'pendências')}</button>` : `<b>${plur(p.quantidade, 'lançamento', 'lançamentos')}</b> prontos`}${p.avisos.length ? ` · <button type="button" class="lnk" id="vAv">${plur(p.avisos.length, 'aviso', 'avisos')}</button>` : ''}</span>`;
    /* v3.0.220 (a8/P6, padrão Fiscal F1): botão sempre visível; travado, diz o que falta. */
    $('btnTxt').disabled = false;
    $('btnTxt').setAttribute('aria-disabled', String(!p.confere));
    $('txtHint').textContent = p.confere ? '' : (p.pendencias.length ? `Falta resolver ${plur(p.pendencias.length, 'pendência', 'pendências')} — o TXT só sai sem pendências.` : 'Confira o SPED antes de gerar o TXT.');
    for (const id of ['vPend', 'vAv']) { const v = $(id); if (v) v.addEventListener('click', () => { S.sel = 'pend'; lista(); detalhe(); }); }
  }

  function avisos() {
    const p = S.prev;
    return (p.pendencias.length ? `<div class="pend"><b>Pendências (o TXT só sai sem pendências)</b><ul>${p.pendencias.map(x => `<li>${esc(x)}</li>`).join('')}</ul></div>` : '') +
      (p.avisos.length ? `<div class="aviso"><b>Avisos</b><ul>${p.avisos.map(x => `<li>${esc(x)}</li>`).join('')}</ul></div>` : '');
  }

  async function detalhe() {
    const d = $('det');
    if (S.sel === 'cfg') return detCfg(d);
    if (S.sel === 'pend') { d.innerHTML = `<div class="card"><h2>Pendências e avisos</h2>${avisos() || '<p class="sub">Nada pendente.</p>'}</div>`; return; }
    S.det = await api(A() + '/' + S.sha + '/cfop/' + enc(S.sel));
    if (S.sel === 'ICMS') return detIcms(d);
    detCfop(d);
  }

  // ---------------------------------------------------------------- contas padrão
  function detCfg(d) {
    const c = S.base.cfg, r = S.res;
    const parts = c.participantes || {};
    d.innerHTML = `<div class="card"><h2>Contas padrão</h2><p class="sub">Valem para todos os CFOPs; ficam guardadas para os próximos meses.</p>
      <div class="form">${campoConta('cForn', 'Fornecedores (crédito das entradas)', c.conta_fornecedor)}
        ${campoConta('cCli', 'Clientes / caixa (débito das saídas)', c.conta_clientes)}
        <label class="fld">Data do lançamento das entradas${seg('cData', [['entrada', 'Data de entrada'], ['emissao', 'Data de emissão']], c.data || 'entrada')}<span class="nm">Saídas usam sempre a data de emissão.</span></label>
        <label class="fld wide chk"><input type="checkbox" id="cSep"${c.separar_impostos ? ' checked' : ''}> Separar ICMS/IPI recuperáveis das entradas em conta própria (marque, por CFOP, o que recupera)</label>
        <div class="fld sep"${c.separar_impostos ? '' : ' hidden'}>${campoConta('cIcms', 'ICMS a recuperar', c.conta_icms)}</div>
        <div class="fld sep"${c.separar_impostos ? '' : ' hidden'}>${campoConta('cIpi', 'IPI a recuperar', c.conta_ipi)}</div></div>
      <div class="bar"><button type="button" class="btn primary" id="sCfg">Salvar contas padrão</button></div></div>
      <div class="card"><h3>Conta por participante <span class="muted">opcional: vazio usa a conta padrão</span></h3>
      <div class="tbl-wrap"><table class="tbl"><thead><tr><th>Participante</th><th>CNPJ/CPF</th><th>Operação</th><th class="n">Docs</th><th class="n">Valor</th><th>Conta</th></tr></thead><tbody>
      ${r.participantes.map(f => `<tr><td>${esc(f.nome)}</td><td>${esc(cnpjFmt(f.cnpj))}</td><td>${f.op === 'E' ? 'Entrada' : f.op === 'S' ? 'Saída' : 'Ambas'}</td><td class="n">${f.docs}</td><td class="n">${esc(f.valor)}</td>
        <td><input class="pcta" data-cnpj="${esc(f.cnpj)}" data-conta value="${esc(parts[f.cnpj] || '')}"></td></tr>`).join('')}</tbody></table></div>
      <div class="bar"><button type="button" class="btn ghost" id="sPart">Salvar contas por participante</button></div></div>`;
    ligarSeg(d);
    $('cSep').addEventListener('change', () => d.querySelectorAll('.sep').forEach(e => { e.hidden = !$('cSep').checked; }));
    const salvarCfg = async extra => {
      try {
        const r2 = await api(A() + '/regras', { method: 'POST', json: { cfg: { conta_fornecedor: $('cForn').value.trim(), conta_clientes: $('cCli').value.trim(), data: segVal('cData'),
          separar_impostos: $('cSep').checked, conta_icms: $('cIcms').value.trim(), conta_ipi: $('cIpi').value.trim(), ...extra } } });
        S.base.cfg = r2.cfg; window.SVToast('Salvo.'); await atualizar();
      } catch (e) { window.SVToast(e.message, 'erro'); }
    };
    $('sCfg').addEventListener('click', () => salvarCfg({}));
    $('sPart').addEventListener('click', () => { const m = {}; d.querySelectorAll('.pcta').forEach(i => { if (i.value.trim()) m[i.dataset.cnpj] = i.value.trim(); }); salvarCfg({ participantes: m, fornecedores: {} }); });
  }

  // ---------------------------------------------------------------- CFOP
  function detCfop(d) {
    const c = S.res.cfops.find(x => x.cfop === S.sel); if (!c) return;
    const rg = c.regra || {}, nat = c.natureza, ent = nat.op === 'E';
    const acao = rg.acao || '';
    const sugAcao = nat.acao === 'provisionar' ? 'Provisionar' : nat.acao === 'ignorar' ? 'Não lançar' : 'decidir caso a caso';
    const padraoPart = ent ? 'Vazio = fornecedor do documento' : 'Vazio = cliente do documento';
    const lanc = S.det.lancamentos.find(l => l.tipo === 'valor');
    d.innerHTML = `<div class="card"><h2>CFOP ${c.cfop} · ${esc(nat.rotulo)}</h2>
      <p class="sub">${ent ? 'Entrada' : 'Saída'} · ${plur(c.docs, 'documento', 'documentos')} · R$ ${esc(c.valor)}${c.icms !== '0,00' ? ' · ICMS ' + esc(c.icms) : ''}${c.ipi !== '0,00' ? ' · IPI ' + esc(c.ipi) : ''} · Sugestão: <b>${sugAcao}</b></p>
      <div class="form">
        <label class="fld">Ação${seg('rAcao', [['provisionar', 'Provisionar'], ['ignorar', 'Não lançar']], acao)}</label>
        <label class="fld">Lançar${seg('rAgr', [['nota', 'Documento a documento'], ['dia', 'Agrupado por dia'], ['mes', 'Agrupado no mês']], rg.agrupar || (ent ? 'nota' : 'dia'))}</label>
      </div>
      <div class="form rp" style="margin-top:12px">
        ${ent ? campoConta('rDeb', 'Débito · conta do CFOP', rg.debito, 'Estoque, despesa, imobilizado…') + campoConta('rCred', 'Crédito', rg.credito, padraoPart)
              : campoConta('rDeb', 'Débito', rg.debito, padraoPart) + campoConta('rCred', 'Crédito · conta do CFOP', rg.credito, 'Receita, devolução…')}
        <label class="fld wide">Histórico <span class="nm">Palavras trocadas na hora: {doc} {participante} {periodo} {cfop} {competencia}</span>
          <input id="rHist" value="${esc(rg.historico || '')}" placeholder="${esc(nat.historico)}"></label>
        ${ent && S.base.cfg.separar_impostos ? `<label class="chk"><input type="checkbox" id="rIcms"${rg.recupera_icms ? ' checked' : ''}> Recupera ICMS</label><label class="chk"><input type="checkbox" id="rIpi"${rg.recupera_ipi ? ' checked' : ''}> Recupera IPI</label>` : ''}
      </div>
      ${lanc ? `<p class="sub" style="margin:10px 0 0">Como fica o primeiro lançamento:</p><div class="prev">D ${esc(lanc.debit)} ${esc(lanc.debit_name)} · C ${esc(lanc.credit)} ${esc(lanc.credit_name)} · ${esc(lanc.value)}<br>${esc(lanc.history)}</div>` : ''}
      <div class="bar"><button type="button" class="btn primary" id="sRegra">Salvar regra</button>${c.regra ? '<button type="button" class="btn ghost" id="lRegra">Limpar regra</button>' : ''}<span class="muted">${!ent && S.base.cfg.lancar_icms_saidas && c.icms !== '0,00' ? 'O ICMS destacado deste CFOP é lançado em "ICMS" mesmo se a receita não for lançada.' : ''}</span></div></div>
      <div class="card"><div class="tabs">${[['docs', `Documentos (${S.det.total_documentos})`], ['lanc', `Lançamentos (${S.det.total_lancamentos})`]].map(([k, t]) => `<button type="button" data-aba="${k}" aria-pressed="${S.aba === k}">${t}</button>`).join('')}</div>
      <div id="abaCorpo"></div></div>`;
    ligarSeg(d);
    const vis = () => { d.querySelector('.rp').style.opacity = segVal('rAcao') === 'ignorar' ? '.45' : '1'; };
    $('rAcao').addEventListener('change', vis); vis();
    d.querySelectorAll('[data-aba]').forEach(b => b.addEventListener('click', () => { S.aba = b.dataset.aba; d.querySelectorAll('[data-aba]').forEach(x => x.setAttribute('aria-pressed', String(x === b))); aba(); }));
    $('sRegra').addEventListener('click', async () => {
      const a = segVal('rAcao'); if (!a) { window.SVToast('Escolha Provisionar ou Não lançar.', 'erro'); return; }
      const regra = { acao: a, debito: $('rDeb').value.trim(), credito: $('rCred').value.trim(), agrupar: segVal('rAgr'), historico: $('rHist').value.trim(),
        recupera_icms: !!($('rIcms') && $('rIcms').checked), recupera_ipi: !!($('rIpi') && $('rIpi').checked) };
      try { await api(A() + '/regras', { method: 'POST', json: { regras: { [c.cfop]: regra } } }); window.SVToast('Regra salva.'); await atualizar(); } catch (e) { window.SVToast(e.message, 'erro'); }
    });
    const l = $('lRegra'); if (l) l.addEventListener('click', async () => { await api(A() + '/regras', { method: 'POST', json: { regras: { [c.cfop]: null } } }); await atualizar(); });
    aba();
  }

  function tabLanc(ls, total) {
    if (!ls.length) return '<p class="sub">Nenhum lançamento: defina a regra e as contas.</p>';
    return `<div class="tbl-wrap"><table class="tbl"><thead><tr><th>Data</th><th>Débito</th><th>Crédito</th><th class="n">Valor</th><th>Histórico</th><th class="n">Docs</th></tr></thead><tbody>
      ${ls.map(l => `<tr><td>${brData(l.date)}</td><td>${esc(l.debit)}<span class="s">${esc(l.debit_name)}</span></td><td>${esc(l.credit)}<span class="s">${esc(l.credit_name)}</span></td>
        <td class="n">${esc(l.value)}</td><td>${esc(l.history)}</td><td class="n">${l.qtd_docs || ''}</td></tr>`).join('')}</tbody></table></div>
      ${total > ls.length ? `<p class="sub">Mostrando ${ls.length} de ${total}; todos estão no Excel de conferência.</p>` : ''}`;
  }

  function aba() {
    const el = $('abaCorpo'), c = S.res.cfops.find(x => x.cfop === S.sel);
    if (S.aba === 'lanc') { el.innerHTML = tabLanc(S.det.lancamentos, S.det.total_lancamentos); return; }
    const ent = c.natureza.op === 'E';
    el.innerHTML = `<p class="sub">"Ajustar" lança o documento sozinho, com outras contas, ou não o lança. O resto segue a regra do CFOP.</p>
      <div class="tbl-wrap"><table class="tbl"><thead><tr><th>${ent ? 'Entrada' : 'Emissão'}</th><th>Documento</th><th>Participante</th><th class="n">Valor</th><th class="n">ICMS</th><th>Exceção</th></tr></thead><tbody>
      ${S.det.documentos.map((x, i) => {
        const ex = x.excecao;
        const exTxt = ex ? (ex.acao === 'ignorar' ? 'Não lançar' : `D ${esc(ex.debito || 'regra')} · C ${esc(ex.credito || 'regra')}`) : '';
        const row = `<tr class="${ex ? 'exc' : ''}" data-linha="${x.linha}"><td>${brData(x.data)}</td><td>${esc(x.modelo)} ${esc(x.numero)}${x.serie && x.serie !== '0' ? '<span class="s">série ' + esc(x.serie) + '</span>' : ''}</td>
          <td>${esc(x.participante)}<span class="s">${esc(cnpjFmt(x.cnpj))}</span></td><td class="n">${esc(x.valor)}${x.diverge ? `<span class="s dv" title="O SPED traz documento de ${esc(x.diverge.documento)}, mas os CFOPs/itens somam ${esc(x.diverge.cfops)}">⚠ doc. ${esc(x.diverge.documento)}</span>` : ''}</td><td class="n">${x.icms !== '0,00' ? esc(x.icms) : ''}</td>
          <td>${exTxt ? `<span class="chip ex">${exTxt}</span> ` : ''}<button type="button" class="lnk" data-i="${i}">${ex ? 'Alterar' : 'Ajustar'}</button></td></tr>`;
        if (S.edit !== x.id) return row;
        return row + `<tr class="edit"><td colspan="6"><div class="form">
          <label class="fld">Este documento${seg('eAcao', [['provisionar', 'Lançar com estas contas'], ['ignorar', 'Não lançar']], ex ? ex.acao : 'provisionar')}</label>
          ${campoConta('eDeb', 'Débito', ex && ex.debito, 'Vazio = regra do CFOP')}${campoConta('eCred', 'Crédito', ex && ex.credito, 'Vazio = regra do CFOP')}
          <label class="fld wide">Histórico<input id="eHist" value="${esc((ex && ex.historico) || '')}" placeholder="Vazio = histórico da regra"></label></div>
          <div class="bar"><button type="button" class="btn primary small" id="eSalvar">Salvar exceção</button>${ex ? '<button type="button" class="btn ghost small" id="eTirar">Voltar à regra</button>' : ''}<button type="button" class="btn ghost small" id="eFechar">Cancelar</button></div></td></tr>`;
      }).join('')}</tbody></table></div>${S.det.total_documentos > S.det.documentos.length ? `<p class="sub">Mostrando ${S.det.documentos.length} de ${S.det.total_documentos}.</p>` : ''}`;
    el.querySelectorAll('[data-i]').forEach(b => b.addEventListener('click', () => { const x = S.det.documentos[+b.dataset.i]; S.edit = S.edit === x.id ? '' : x.id; aba(); }));
    if (!S.edit) return;
    ligarSeg(el);
    const doc = S.det.documentos.find(x => x.id === S.edit);
    const enviar = async corpo => { try { await api(A() + '/excecao', { method: 'POST', json: { nota: doc.id, cfop: S.sel, ...corpo } }); S.edit = ''; window.SVToast('Exceção salva.'); await atualizar(); } catch (e) { window.SVToast(e.message, 'erro'); } };
    $('eSalvar').addEventListener('click', () => enviar({ acao: segVal('eAcao'), debito: $('eDeb').value.trim(), credito: $('eCred').value.trim(), historico: $('eHist').value.trim() }));
    const t = $('eTirar'); if (t) t.addEventListener('click', () => enviar({ acao: null }));
    $('eFechar').addEventListener('click', () => { S.edit = ''; aba(); });
  }

  // ---------------------------------------------------------------- ICMS da apuração
  function detIcms(d) {
    const c = S.base.cfg, ap = S.res.apuracao, t = S.prev.totais.icms;
    const lin = (r, v, s) => `<tr><td>${r}</td><td class="n">${esc(v)}</td><td class="s">${s || ''}</td></tr>`;
    d.innerHTML = `<div class="card"><h2>ICMS das saídas e ajustes da apuração</h2>
      <p class="sub">Lança o ICMS destacado em cada saída (com o mesmo agrupamento do CFOP) e cada ajuste do E111. O total confere com o ICMS a recolher do E110.</p>
      <div class="form"><label class="chk wide"><input type="checkbox" id="iLig"${c.lancar_icms_saidas ? ' checked' : ''}> Lançar o ICMS das saídas e os ajustes da apuração</label>
        ${campoConta('iDeb', 'ICMS s/ vendas (débito, dedução da receita)', c.conta_icms_vendas)}${campoConta('iCred', 'ICMS a recolher (crédito, passivo)', c.conta_icms_recolher)}
        ${campoConta('iAj', 'Contrapartida dos ajustes', c.conta_icms_ajustes, 'Vazio = ICMS s/ vendas')}</div>
      <div class="bar"><button type="button" class="btn primary" id="sIcms">Salvar</button></div></div>
      <div class="card"><h3>Apuração (E110) <span class="muted">conferência</span></h3><table class="tbl"><tbody>
        ${lin('ICMS destacado nas saídas lidas', t.destacado_saidas, '')}${lin('Total de débitos (E110)', ap.tot_debitos, t.destacado_saidas === ap.tot_debitos ? '<span class="ok">confere</span>' : '<span class="no">difere</span>')}
        ${lin('Outros débitos (E111)', ap.tot_aj_debitos)}${lin('Estornos de créditos', ap.estornos_cred)}${lin('Créditos das entradas', ap.tot_creditos, ap.tot_creditos !== '0,00' ? 'compensação não gerada aqui' : '')}
        ${lin('Outros créditos (E111)', ap.tot_aj_creditos)}${lin('Estornos de débitos (E111)', ap.estornos_deb)}${lin('Saldo credor anterior', ap.sld_credor_ant)}
        ${lin('<b>ICMS a recolher</b>', ap.icms_recolher, t.lancado_liquido !== undefined ? `lançado ${esc(t.lancado_liquido)} ${t.lancado_liquido === ap.icms_recolher ? '<span class="ok">confere</span>' : '<span class="no">difere</span>'}` : '')}
      </tbody></table>
      ${S.res.ajustes.length ? `<h3 style="margin-top:14px">Ajustes (E111)</h3><table class="tbl"><tbody>${S.res.ajustes.map(a => `<tr><td>${esc(a.codigo)}</td><td>${esc(a.descricao)}</td><td class="n">${esc(a.valor)}</td></tr>`).join('')}</tbody></table>` : ''}
      ${S.res.obrigacoes.length ? `<p class="sub" style="margin-top:10px">Obrigação (E116): ${S.res.obrigacoes.map(o => `R$ ${esc(o.valor)}, vencimento ${brData(o.vencimento)}`).join('; ')}</p>` : ''}</div>
      <div class="card"><h3>Lançamentos de ICMS (${S.det.total_lancamentos})</h3>${tabLanc(S.det.lancamentos, S.det.total_lancamentos)}</div>`;
    ligarSeg(d);
    $('sIcms').addEventListener('click', async () => {
      try {
        const r = await api(A() + '/regras', { method: 'POST', json: { cfg: { lancar_icms_saidas: $('iLig').checked, conta_icms_vendas: $('iDeb').value.trim(), conta_icms_recolher: $('iCred').value.trim(), conta_icms_ajustes: $('iAj').value.trim() } } });
        S.base.cfg = r.cfg; window.SVToast('Salvo.'); await atualizar();
      } catch (e) { window.SVToast(e.message, 'erro'); }
    });
  }

  async function gerarTxt() {
    if (S.prev && !S.prev.confere) { window.SVToast('O TXT só sai sem pendências. Resolva as pendências acima primeiro.', 'erro'); return; }
    try {
      const r = await fetch(A() + '/' + S.sha + '/dominio.txt', { credentials: 'same-origin', cache: 'no-store' });
      if (!r.ok) { const b = await r.json().catch(() => ({})); throw new Error(b.detail || 'Não foi possível gerar o arquivo'); }
      const blob = await r.blob(); const a = document.createElement('a');
      a.href = URL.createObjectURL(blob); a.download = (r.headers.get('content-disposition') || '').match(/filename="([^"]+)"/)?.[1] || 'provisoes_dominio.txt';
      document.body.appendChild(a); a.click(); a.remove();
      window.SVToast(`Arquivo gerado com ${r.headers.get('x-dmf-lancamentos') || ''} lançamentos.`);
    } catch (e) { window.SVToast(e.message, 'erro'); }
  }

  $('fSped').addEventListener('change', async ev => {
    const f = ev.target.files[0]; ev.target.value = ''; if (!f) return;
    if (/\.rec$/i.test(f.name)) { window.SVToast('Este é o recibo de transmissão (.REC). Importe o arquivo .txt do SPED.', 'erro'); return; }
    const fd = new FormData(); fd.append('file', f);
    try {
      window.SVToast('Lendo e conferindo o SPED…');
      let r;
      try { r = await api(A() + '/ler', { method: 'POST', body: fd }); }
      catch (e) {
        // v3.0.117: notas escrituradas incompletas no SPED não travam: o usuário vê e decide
        const d = e.detalhe;
        if (!d || !d.confirmar) throw e;
        const lista = d.itens.slice(0, 8).map(x => '• ' + x).join('\n') + (d.itens.length > 8 ? `\n… e mais ${d.itens.length - 8}` : '');
        if (!(await SVConfirma(`Atenção: ${d.mensagem}\n\n${lista}\n\nImportar assim mesmo? As notas ficam marcadas para revisão e os lançamentos usam os valores dos CFOPs.`))) { window.SVToast('Importação cancelada: nada foi gravado.'); return; }
        r = await api(A() + '/ler?aceitar=1', { method: 'POST', body: fd });
      }
      await carregarBase(); S.sel = ''; await abrir(r.hash); window.SVToast(`SPED conferido: ${r.entradas.docs} entradas e ${r.saidas.docs} saídas.`);
    } catch (e) { window.SVToast(e.message, 'erro'); }
  });
  $('selArq').addEventListener('change', () => abrir($('selArq').value));
  $('btnTxt').addEventListener('click', gerarTxt);
  boot().catch(e => window.SVToast(e.message, 'erro'));
})();
