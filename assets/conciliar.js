var plw = window.plw || function (n, um, varios) { return Number(n) === 1 ? um : varios; }; window.plw = plw;  // só a palavra (número em negrito à parte)
var plur = window.plur || function (n, um, varios) { return n + ' ' + (Number(n) === 1 ? um : varios); }; window.plur = plur;  // v1.9.12: plural de verdade
/* Saldovera — Conciliação e lançamentos (v1.0.9). Ferramenta única.
   Configuração (empresa → plano → bancos → notas Domínio → contrapartidas) →
   extrato + financeiro do mês → contrapartida sugerida para cada movimento →
   aprovação (com edição livre da conta) → arquivo Domínio.
   Sugestor: ao escolher uma conta, oferece a mesma conta para os lançamentos parecidos
   e uma regra para os próximos meses. Nada é aprovado sem um clique do operador. */
(function () {
  'use strict';
  const $ = id => document.getElementById(id);
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const S = { csrf: '', companies: [], cid: '', detail: null, cfg: null, bankId: '', newCompany: false,
              sources: { bank: [], finance: [] }, sel: { bank: '', finance: '' }, review: null, motor: null, motorErr: '',
              tab: 'lanc', lfilter: 'todos', view: (() => { try { return localStorage.getItem('dmf.conciliar.view') || 'grupos'; } catch (_) { return 'grupos'; } })(), gopen: new Set(), kf: '', undo: null, bankEdit: null, search: '', lpicked: new Set(), lado: (() => { try { return localStorage.getItem('dmf.conciliar.lado') || ''; } catch (_) { return ''; } })(), busy: {}, setupOpen: null, accNames: {}, editing: null, draft: {} };

  /* ---------------- formatos ---------------- */
  const DARF_ATIVO = false;   // v3.0.1: importação de DARF guardada; liga junto com darf_v301.ATIVO
  function toNum(v) {
    if (v === null || v === undefined || v === '') return null;
    let s = String(v).trim().replace(/\s/g, '');
    if (s.includes(',')) s = s.replace(/\./g, '').replace(',', '.');
    const n = Number(s); return Number.isFinite(n) ? n : null;
  }
  const BRL = new Intl.NumberFormat('pt-BR', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  // sinal de menos tipográfico (−): alinha com os algarismos tabulares e não parece hífen
  const money = v => { const n = toNum(v); return n === null ? '—' : BRL.format(n).replace(/^-/, '−'); };
  const cents = v => Math.round((toNum(v) || 0) * 100);
  const date = s => { const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(s || ''); return m ? `${m[3]}/${m[2]}` : (s || ''); };
  const dateFull = s => { const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(s || ''); return m ? `${m[3]}/${m[2]}/${m[1]}` : (s || ''); };
  const sign = v => (toNum(v) || 0) < 0 ? 'neg' : 'pos';
  const fmtCnpj = c => String(c || '').replace(/^(\d{2})(\d{3})(\d{3})(\d{4})(\d{2})$/, '$1.$2.$3/$4-$5');
  const enc = encodeURIComponent;
  const normTxt = t => String(t || '').toUpperCase().normalize('NFD').replace(/[̀-ͯ]/g, '').replace(/[^A-Z0-9 ]/g, ' ').replace(/\s+/g, ' ').trim();

  /* ---------------- API ---------------- */
  async function api(path, opts = {}) {
    const headers = { ...(opts.headers || {}) };
    if (opts.method && opts.method !== 'GET') headers['x-dmf-csrf'] = S.csrf;
    if (opts.json !== undefined) { headers['content-type'] = 'application/json'; opts = { ...opts, body: JSON.stringify(opts.json) }; }
    const r = await fetch(path, { credentials: 'same-origin', cache: 'no-store', ...opts, headers });
    const body = await r.json().catch(() => ({ detail: 'Resposta inválida do servidor' }));
    if (r.status === 403 && /sess/i.test(String(body.detail))) await bootstrap();
    if (!r.ok) { const d = body.detail; const e = new Error(typeof d === 'string' ? d : (d && d.mensagem) || 'Não foi possível concluir a operação'); e.status = r.status;
      if (d && typeof d === 'object') { e.detail = d; e.codigo = d.codigo; e.pode_ensinar = !!d.pode_ensinar; e.titulo = d.titulo; e.detectado = d.detectado; } throw e; }
    return body;
  }
  /* v3.0.220 (a3): toast único em window.SVToast (sv_ui.js) — 4,5s ok / 9s erro, role=alert. */
  function notice(html) { const n = $('notice'); n.innerHTML = html || ''; n.hidden = !html; }
  const remember = (k, v) => { try { localStorage.setItem('dmf.conciliar.' + k, v); if (k === 'cid') { localStorage.setItem('dmf.cid', v); localStorage.setItem('dmf_company_selected', v); } } catch (_) {} };
  const recall = k => { try { return (k === 'cid' && localStorage.getItem('dmf_company_selected')) || localStorage.getItem('dmf.conciliar.' + k) || ''; } catch (_) { return ''; } };
  const C = () => '/api/v3/company/' + enc(S.cid);
  const M = () => '/api/v11/company/' + enc(S.cid) + '/motor';

  /* ---------------- início ---------------- */
  async function bootstrap() { S.csrf = (await fetch('/api/bootstrap', { credentials: 'same-origin', cache: 'no-store' }).then(r => r.json())).csrf; }
  async function boot() { await bootstrap(); await loadCompanies((window.DMF && window.DMF.cid) || recall('cid')); }
  async function loadCompanies(want) {
    S.companies = (await api('/api/v4/companies')).companies || [];
    const sel = $('company');
    sel.innerHTML = S.companies.map(x => `<option value="${esc(x.id)}">${esc(x.name)} · ${esc(fmtCnpj(x.cnpj))}</option>`).join('');
    if (!S.companies.length) { location.replace('/'); return; }   // empresas são cadastradas na tela de entrada
    sel.value = S.companies.some(x => x.id === want) ? want : S.companies[0].id;
    await loadCompany(sel.value);
  }
  function startNewCompany() {
    Object.assign(S, { newCompany: true, cid: '', detail: null, cfg: null, review: null, motor: null, setupOpen: true });
    $('bankAccount').innerHTML = '<option>—</option>'; hideResults(); disableSlots(true); notice(''); renderSetup();
  }
  async function loadCompany(cid) {
    if (cid !== S.cid) S.ctMes = '';                 // v3.0.75: outra empresa = competência dela, não a da anterior
    ++runSeq; ++sourceSeq; S.ct = null;
    Object.assign(S, { newCompany: false, cid, review: null, motor: null }); remember('cid', cid); hideResults();
    await refreshConfig();
    if (cid !== S.cid) return;
    const banks = S.detail.banks || [];
    renderBankSelect();
    const ready = !!(S.detail.plan && banks.length && S.cfg && S.cfg.ready);
    if (S.setupOpen === null || !ready) S.setupOpen = !ready;
    renderSetup(); disableSlots(!(S.detail.plan && banks.length));
    if (!banks.length) { S.bankId = ''; S.busy.bank = S.busy.finance = false; S.sources = { bank: [], finance: [] }; S.sel = { bank: '', finance: '' }; renderSaved('bank'); renderSaved('finance'); return; }
    const want = recall('bank:' + cid);
    $('bankAccount').value = banks.some(b => b.id === want) ? want : banks[0].id;
    loadContas();
    await loadBank($('bankAccount').value);
  }
  function renderBankSelect() {
    const banks = (S.detail && S.detail.banks) || [], sel = $('bankAccount'), cur = S.bankId;
    sel.innerHTML = banks.length ? banks.map(b => `<option value="${esc(b.id)}">${esc(b.name)} · ${esc(b.account_number || 'sem número')}</option>`).join('') : '<option value="">Nenhuma conta</option>';
    if (banks.some(b => b.id === cur)) sel.value = cur;
  }
  async function refreshConfig() {
    const cid = S.cid;
    const [detail, config] = await Promise.all([api(C()), api(M() + '/config').catch(error => ({ error }))]);
    if (cid !== S.cid) return;
    S.detail = detail;
    if (detail.plan && config.error) throw config.error;
    S.cfg = detail.plan ? config : null;
    if (!S.cfg) return;
    const n = S.cfg.params_names || {};
    for (const k of Object.keys(n)) if (S.cfg.params[k]) S.accNames[S.cfg.params[k]] = n[k];
    for (const p of S.cfg.parties) { if (p.account_in) S.accNames[p.account_in] = p.account_in_name; if (p.account_out) S.accNames[p.account_out] = p.account_out_name; }
    for (const r of S.cfg.rules) S.accNames[r.account] = r.account_name;
    for (const b of S.cfg.banks) if (b.dominio_code && b.dominio_name) S.accNames[b.dominio_code] = b.dominio_name;
  }
  async function loadBank(bankId, prefer) {
    if (bankId !== S.bankId) { S.busy.bank = false; S.busy.finance = false; }   // prévia era de outra conta
    ++runSeq;
    S.review = S.motor = null;
    S.draft = {};
    S.editing = null;
    S.sources = { bank: [], finance: [] };
    S.sel = { bank: '', finance: '' };
    renderSaved('bank'); renderSaved('finance');
    $('empty').hidden = true;
    hideResults();
    S.bankId = bankId;
    S.paired = false;
    remember('bank:' + S.cid, bankId);
    marcarContaAtual();
    if (await refreshSources(prefer)) autoRun();
  }

  /* ---------------- v1.9.5 — Contas do mês: todas as contas da empresa numa tela ---------------- */
  const CT = { ok: ['ok', 'Fecha com o banco'], centavos: ['warn', 'Centavos'], divergente: ['bad', 'Diferença'], sem_dado: ['', 'Sem saldo do banco'] };
  let contasSeq = 0;
  async function loadContas() {
    const seq = ++contasSeq, cid = S.cid;
    const box = $('contas');
    const banks = (S.detail && S.detail.banks) || [];
    // v3.0.23: botão sempre à vista no topo (empresa com plano e pelo menos uma conta bancária)
    const podeLote = !!(S.detail && S.detail.plan && banks.length);
    /* v3.0.220 (a8/C4, padrão Fiscal F1): botão sempre visível; sem plano/conta, aria-disabled + motivo. */
    $('btnLote').hidden = false;
    $('btnLote').setAttribute('aria-disabled', String(!podeLote));
    $('btnLote').classList.toggle('sv-bloq', !podeLote);
    $('loteHint').textContent = podeLote ? '' : 'Cadastre o plano de contas e uma conta bancária para importar arquivos do mês.';
    if (!$('topFiles').dataset.on) { $('topFiles').dataset.on = '1'; $('topFiles').onclick = e => { if ($('btnLote').getAttribute('aria-disabled') === 'true') { e.preventDefault(); window.SVToast('Cadastre o plano de contas e uma conta bancária para importar arquivos do mês.', 'erro'); } }; $('topFiles').onchange = e => { const fs = [...e.target.files]; e.target.value = ''; if (fs.length) importarLote(fs); }; }
    if (banks.length < 2) {
      // v3.0.23: com uma conta só não há "Contas do mês", mas importar vários arquivos de uma vez (ex.: relatório do
      // financeiro com várias contas, extratos de vários meses) continua precisando do botão: fica sempre à vista
      if (!banks.length || !(S.detail && S.detail.plan)) { box.hidden = true; return; }
      box.innerHTML = `<header class="ct-head"><div><h2>Importar arquivos</h2><p class="small muted">Extratos e financeiros de várias contas ou meses, relatórios de notas, lançamentos anteriores e zip, de uma vez. Cada arquivo diz o que é e para onde vai. Também dá para arrastar os arquivos para qualquer ponto da tela.</p></div>
        <div class="ct-tools"><label class="btn primary small">Importar arquivos do mês<input type="file" id="ctFiles" multiple accept=".pdf,.ofx,.csv,.txt,.xlsx,.xls,.htm,.html,.zip" hidden></label></div></header>`;
      box.hidden = false;
      $('ctFiles').onchange = e => { const fs = [...e.target.files]; e.target.value = ''; if (fs.length) importarLote(fs); };
      return;
    }
    // v3.0.75: competência que veio no endereço (?mes=) ou que esta aba já usava nesta empresa
    if (!S.ctMes && S.ctMesCid !== S.cid) {
      S.ctMesCid = S.cid;
      const u = new URLSearchParams(location.search).get('mes'), ctx = window.SVContexto ? SVContexto.ler() : {};
      S.ctMes = /^\d{4}-\d{2}$/.test(u || '') ? u : /^\d{4}-\d{2}$/.test(ctx.competencia || '') ? ctx.competencia : '';
    }
    let j; try { j = await api('/api/v18/company/' + enc(cid) + '/contas' + (S.ctMes ? '?mes=' + enc(S.ctMes) : '')); }
    catch (e) { if (seq === contasSeq && cid === S.cid) box.hidden = true; return; }
    if (seq !== contasSeq || cid !== S.cid) return;
    S.ctMes = j.mes;
    S.ct = { lista: j.contas, res: {}, mes: j.mes, cid };
    const disponiveis = j.contas.filter(c => c.extrato || c.financeiro || c.so_financeiro).length;
    if (window.SVContexto && j.mes) SVContexto.definir({ competencia: j.mes });
    const meses = j.meses.length > 1 ? `<label class="picker small"><span>Mês</span><select id="ctMes">${j.meses.map(m => `<option value="${m}" ${m === j.mes ? 'selected' : ''}>${esc(monthName(m + '-01').replace(/^de /, ''))}</option>`).join('')}</select></label>` : `<span class="muted small">${esc(monthName((j.mes || '') + '-01').replace(/^de /, ''))}</span>`;
    box.innerHTML = `<header class="ct-head"><div><h2>Contas do mês</h2><p class="small muted" id="ctResumo">${disponiveis} de ${j.contas.length} contas com arquivos neste mês</p></div>
        <div class="ct-tools">${meses}${disponiveis ? '<button type="button" class="btn ghost small" id="ctConferir">Calcular resumos</button>' : ''}<label class="btn ghost small" title="Extratos e financeiros de várias contas e meses de uma vez, inclusive relatório do financeiro com várias contas">Importar arquivos do mês<input type="file" id="ctFiles" multiple accept=".pdf,.ofx,.csv,.txt,.xlsx,.xls,.htm,.html,.zip" hidden></label><button type="button" class="btn ghost small" id="ctToggle" aria-expanded="${!S.ctFechado}">${S.ctFechado ? 'Mostrar' : 'Recolher'}</button></div></header>
      <div class="ct-grid" id="ctGrid" ${S.ctFechado ? 'hidden' : ''}>${j.contas.map(cardConta).join('')}</div>`;
    box.hidden = false;
    $('ctToggle').onclick = () => { S.ctFechado = !S.ctFechado; $('ctGrid').hidden = S.ctFechado; $('ctToggle').textContent = S.ctFechado ? 'Mostrar' : 'Recolher'; $('ctToggle').setAttribute('aria-expanded', String(!S.ctFechado)); };
    if ($('ctMes')) $('ctMes').onchange = e => { S.ctMes = e.target.value; loadContas(); };
    $('ctFiles').onchange = e => { const fs = [...e.target.files]; e.target.value = ''; if (fs.length) importarLote(fs); };
    box.querySelectorAll('[data-ct]').forEach(el => el.onclick = () => abrirConta(el.dataset.ct));
    marcarContaAtual();
    const botao = $('ctConferir'), contexto = S.ct;
    if (botao) botao.onclick = async () => {
      botao.disabled = true;
      botao.textContent = 'Calculando…';
      contexto.detalhado = true;
      const fila = j.contas.filter(c => c.extrato || c.financeiro || c.so_financeiro);
      resumoContas();
      try {
        for (const conta of fila) {
          if (contexto !== S.ct) return;
          await atualizarResumoConta(conta.bank_id, contexto, true);
        }
      } finally {
        botao.disabled = false;
        botao.textContent = 'Recalcular resumos';
      }
    };
  }
  async function atualizarResumoConta(id, ct = S.ct, forcar = false) {
    if (!ct?.detalhado || !ct.lista.some(c => c.bank_id === id)) return;
    ct.pedidos ||= {};
    if (ct.pedidos[id] && !forcar) return ct.pedidos[id];
    const pedido = api('/api/v18/company/' + enc(ct.cid) + '/contas/' + enc(id) + '/resumo?mes=' + enc(ct.mes))
      .catch(e => ({ erro: e.message }));
    ct.pedidos[id] = pedido;
    const r = await pedido;
    if (ct !== S.ct || ct.pedidos[id] !== pedido) return;
    delete ct.pedidos[id];
    ct.res[id] = r;
    preencherConta(id);
    resumoContas();
  }
  function cardConta(c) {
    const b = { compe: c.compe, name: c.nome };
    const fontes = [c.financeiro ? '<span class="ct-f on">Financeiro</span>' : '<span class="ct-f">Financeiro</span>',
                    c.extrato ? `<span class="ct-f on" title="${esc(c.extrato.arquivo)}">Extrato</span>` : '<span class="ct-f">Extrato</span>'].join('');
    return `<button type="button" class="ct-card" data-ct="${esc(c.bank_id)}"><span class="ct-top">${seloBanco(b)}<span class="ct-nome"><b>${esc(c.nome)}</b><small>${esc([c.agencia, c.conta].filter(Boolean).join(' · '))}${c.codigo ? ' · cód. ' + esc(c.codigo) : ''}</small></span></span>
      <span class="ct-fontes">${fontes}</span><span class="ct-st" data-st>${c.so_extrato ? '<span class="tag info">Só extrato</span>' : c.extrato || c.financeiro ? '<span class="tag">Arquivos importados</span>' : '<span class="tag">Nada importado</span>'}</span><span class="ct-bar" data-bar></span><span class="ct-num small muted" data-num></span></button>`;
  }
  function preencherConta(id) {
    const el = document.querySelector(`.ct-card[data-ct="${CSS.escape(id)}"]`), r = S.ct.res[id]; if (!el || !r) return;
    let st;
    if (r.erro) st = `<span class="tag bad">Erro</span><small>${esc(r.erro)}</small>`;
    else if (!r.lancamentos) st = `<span class="tag">${r.modo === 'vazio' ? 'Nada importado' : 'Incompleta'}</span><small>${esc(r.situacao || '')}</small>`;
    else {
      const c = r.conferencia, p = r.prova;
      const fecha = p && p.diferenca_com_tudo_aprovado != null && Math.abs(toNum(p.diferenca_com_tudo_aprovado)) < 0.005;
      const [cls, lab] = r.modo === 'so_extrato' ? ['info', 'Só extrato'] : fecha ? ['ok', 'Fecha com o banco'] : c ? CT[c.status] || ['', ''] : ['info', 'Extrato + financeiro'];
      const det = fecha && c && c.status !== 'ok' ? 'centavos ajustados pelo extrato' : c && c.diferenca != null && c.status !== 'ok' ? 'diferença ' + money(c.diferenca) + (c.extrato_real ? '' : ' · importe o extrato para achar') : '';
      st = `<span class="tag ${cls}">${esc(lab)}</span>${det ? `<small>${esc(det)}</small>` : ''}${r.lancamentos.alertas ? `<small class="err">${plur(r.lancamentos.alertas, 'aprovação', 'aprovações')} a revisar</small>` : ''}`;
      const L = r.lancamentos, tot = L.total || 1;
      el.querySelector('[data-bar]').innerHTML = `<i class="b-apr" style="width:${(L.aprovados / tot * 100).toFixed(2)}%"></i><i class="b-rec" style="width:${(Math.max(L.reconhecidos - L.aprovados, 0) / tot * 100).toFixed(2)}%"></i>`;
      // v3.0.1: números em destaque, rótulo pequeno embaixo (não quebra no meio da frase)
      el.querySelector('[data-num]').innerHTML = [[L.total, 'total', 'total', 'lançamentos no mês'], [L.reconhecidos, 'com conta', 'com conta', 'reconhecidos pelo motor (têm contrapartida sugerida)'], [L.aprovados, 'aprovado', 'aprovados', 'aprovados para exportar']]
        .map(([n, um, v, t]) => `<span class="ct-k" title="${n} ${t}"><b>${esc(n)}</b><small>${n === 1 ? um : v}</small></span>`).join('');
    }
    el.querySelector('[data-st]').innerHTML = st;
  }
  function resumoContas() {
    const rs = Object.values(S.ct.res).filter(r => r && r.lancamentos), n = S.ct.lista.length, prontos = Object.keys(S.ct.res).length;
    const comArquivos = S.ct.lista.filter(c => c.extrato || c.financeiro || c.so_financeiro).length;
    const fecha = rs.filter(r => r.prova && r.prova.diferenca_com_tudo_aprovado != null && Math.abs(toNum(r.prova.diferenca_com_tudo_aprovado)) < 0.005).length;
    const soma = k => rs.reduce((a, r) => a + (r.lancamentos[k] || 0), 0);
    $('ctResumo').textContent = (prontos < comArquivos ? `Conferindo… ${prontos} de ${comArquivos} · ` : '') +
      `${fecha} de ${n} contas fecham com o banco · ${soma('total').toLocaleString('pt-BR')} lançamentos · ${soma('reconhecidos').toLocaleString('pt-BR')} reconhecidos · ${soma('aprovados').toLocaleString('pt-BR')} aprovados`;
  }
  async function abrirConta(id) {
    const r = S.ct && S.ct.res[id];
    $('bankAccount').value = id;
    const c = S.ct?.lista.find(conta => conta.bank_id === id);
    if (r?.ids) await loadBank(id, { bank: r.ids.bank_upload_id, finance: r.ids.finance_source_id });
    else if (c) await loadBank(id, { bank: (c.so_financeiro || c.extrato)?.id || '', finance: (c.financeiro || c.so_extrato)?.id || '' });
    else await loadBank(id);
    const alvo = document.querySelector('.sources'); if (alvo) alvo.scrollIntoView({ behavior: 'smooth', block: 'start' });
  }
  function marcarContaAtual() {
    document.querySelectorAll('.ct-card').forEach(el => el.classList.toggle('cur', el.dataset.ct === S.bankId));
    const c = ((S.ct && S.ct.lista) || []).find(x => x.bank_id === S.bankId);      // v3.0.75: conta em uso na trilha
    if (window.SVContexto && c) SVContexto.definir({ conta: [c.nome, c.conta].filter(Boolean).join(' · ') });
  }

  /* v1.9.4 — selo do banco: sigla curta nas cores do Saldovera (não reproduz a marca do banco).
     Reconhece pelo COMPE ou pelo nome; banco desconhecido usa as iniciais do nome cadastrado. */
  const SIGLAS = [[/^341$|ITA[UÚ]/i, 'IT'], [/^033$|SANTANDER/i, 'SA'], [/^237$|BRADESCO/i, 'BR'], [/^001$|BANCO DO BRASIL|^BB\b/i, 'BB'],
    [/^104$|CAIXA ECON/i, 'CX'], [/^208$|BTG/i, 'BTG'], [/^748$|SICREDI/i, 'SIC'], [/^756$|SICOOB/i, 'SCB'], [/^707$|DAYCOVAL/i, 'DAY'],
    [/^077$|\bINTER\b/i, 'IN'], [/^260$|NUBANK|NU PAGAMENTOS/i, 'NU'], [/^422$|SAFRA/i, 'SF'], [/^041$|BANRISUL/i, 'BRS'], [/^004$|NORDESTE|\bBNB\b/i, 'BNB']];
  function seloBanco(b) {
    const alvo = [String(b.compe || '').padStart(3, '0'), b.name || ''];
    const hit = SIGLAS.find(([re]) => alvo.some(a => re.test(a)));
    const sigla = hit ? hit[1] : (String(b.name || '?').normalize('NFD').replace(/[^A-Za-z ]/g, '').trim().split(/\s+/).map(w => w[0]).join('').slice(0, 2).toUpperCase() || '?');
    return `<span class="bank-seal" aria-hidden="true" data-n="${sigla.length}">${esc(sigla)}</span>`;
  }

  /* ---------------- campo de conta com lista própria ---------------- */
  function acct(id, value, label, opts = {}) {
    const v = value || '';
    const dados = Object.entries(opts.dados || {}).map(([k, val]) => ` data-${esc(k)}="${esc(val)}"`).join('');
    const input = `<input id="${id}" data-acct value="${esc(v)}" autocomplete="off" spellcheck="false" placeholder="${esc(opts.placeholder || 'Código ou nome da conta')}"${opts.aria ? ` aria-label="${esc(opts.aria)}"` : ''} aria-autocomplete="list" aria-controls="acctPop"${dados}${opts.disabled ? ' disabled' : ''}>`;
    return label ? `<label class="field acct">${esc(label)}${input}<small data-acct-for="${id}">${inteiro(S.accNames[v] || '')}</small></label>`
                 : `<span class="acct-inline">${input}<small data-acct-for="${id}">${inteiro(S.accNames[v] || '')}</small></span>`;
  }
  const Pop = { input: null, items: [], idx: -1, timer: null, seq: 0 };
  function popOpen(inp) {
    Pop.input = inp; const q = inp.value.trim();
    const seq = ++Pop.seq;
    Pop.navegou = false;
    $('acctPop').hidden = true;
    clearTimeout(Pop.timer);
    Pop.timer = setTimeout(async () => {
      try {
        const r = await api(C() + '/plan/search?q=' + enc(q));
        if (seq !== Pop.seq || Pop.input !== inp || document.activeElement !== inp) return;
        const analiticas = (r.accounts || []).filter(a => a.analytical);
        const revisao909 = inp.hasAttribute('data-acct-909');
        Pop.items = (revisao909 ? pendencias909.opcoes(inp, q, analiticas) : analiticas).slice(0, 12);
        Pop.modo = r.modo || 'texto';
        for (const a of Pop.items) S.accNames[a.code] = a.description;
        Pop.idx = Pop.items.length ? 0 : -1; popRender(); showAccName(inp);
      } catch (_) {}
    }, q ? 140 : 0);
  }
  function popRender() {
    const pop = $('acctPop'), inp = Pop.input;
    if (!inp || !document.body.contains(inp)) { popClose(); return; }
    const r = inp.getBoundingClientRect();
    const larguraMax = Math.min(520, window.innerWidth - 16);
    pop.style.minWidth = Math.min(Math.max(r.width, 340), larguraMax) + 'px';
    pop.style.maxWidth = larguraMax + 'px';
    pop.innerHTML = Pop.items.length ? Pop.items.map((a, i) => `<div class="acct-opt${i === Pop.idx ? ' on' : ''}${(a.gemeas || []).length ? ' gemea' : ''}" role="option" data-i="${i}" aria-selected="${i === Pop.idx}">
        <b class="num">${esc(a.code)}</b><span>${esc(a.description)}</span><small>${esc(a.class_code)}</small>${usoConta(a)}</div>`).join('')
      : `<div class="acct-empty">${Pop.modo === 'nenhuma' ? 'Nenhuma conta parecida no plano.' : 'Nenhuma conta analítica encontrada'}</div>`;
    const q = inp.value.trim();
    // v3.0.139: nada com o texto inteiro → mostra as parecidas (pelas palavras que distinguem o nome) e avisa
    if (Pop.modo === 'parecidas' && Pop.items.length)
      pop.insertAdjacentHTML('afterbegin', `<div class="acct-aviso">Nenhuma conta com “${esc(q)}”. Parecidas pelo nome:</div>`);
    // v3.0.139: campo vazio numa linha do extrato → atalho para procurar pelo nome de quem pagou/recebeu
    const linha = /^ct(\d+)$/.exec(inp.id || ''), xr = linha && S.motor && S.motor.items.find(i => i.bank_row === +linha[1]);
    if (!q && xr && xr.party) { const pn = pessoaDe(xr); pop.insertAdjacentHTML('afterbegin', `<button type="button" class="acct-busca" data-busca="${esc(pn)}">Procurar pelo nome: <b>${esc(pn)}</b></button>`); }
    if (!inp.hasAttribute('data-acct-909') && /^\d{1,7}$/.test(q) && !Pop.items.some(a => a.code === q))
      pop.insertAdjacentHTML('beforeend', `<button type="button" class="acct-add" data-add="${esc(q)}">+ Incluir a conta ${esc(q)} no plano (já criada no sistema contábil)</button>`);
    // v3.0.139: criar conta nova direto daqui, como nas Provisões; em destaque quando nada parecido existe
    if (!inp.hasAttribute('data-acct-909') && window.SVContasNovas && !/^\d+$/.test(q) && (q.length >= 3 || xr))
      pop.insertAdjacentHTML('beforeend', `<button type="button" class="acct-add acct-nova${Pop.modo === 'nenhuma' || (Pop.modo === 'parecidas') ? ' forte' : ''}" data-nova="1">+ Criar conta nova${q ? ` “${esc(q.slice(0, 60))}”` : ''} <small>ainda não existe no sistema contábil</small></button>`);
    pop.hidden = false;
    const abaixo = Math.max(0, window.innerHeight - r.bottom - 12), acima = Math.max(0, r.top - 12);
    const altura = Math.min(340, pop.scrollHeight);
    const subir = altura > abaixo && acima > abaixo;
    pop.style.maxHeight = Math.min(340, subir ? acima : abaixo) + 'px';
    pop.style.left = Math.max(8, Math.min(r.left, window.innerWidth - pop.offsetWidth - 8)) + 'px';
    pop.style.top = (subir ? r.top - pop.offsetHeight - 4 : r.bottom + 4) + 'px';
    const busca = pop.querySelector('[data-busca]');
    if (busca) busca.onmousedown = e => { e.preventDefault(); inp.value = busca.dataset.busca; popOpen(inp); };
    const nova = pop.querySelector('[data-nova]');
    if (nova) nova.onmousedown = e => {
      e.preventDefault(); const target = inp, desc = (q || (xr && pessoaDe(xr)) || '').slice(0, 60); popClose();
      window.SVContasNovas.abrir({ alvo: target, descricao: desc });
    };
    pop.querySelectorAll('.acct-opt').forEach(o => o.onmousedown = e => { e.preventDefault(); popPick(+o.dataset.i); });
    const add = pop.querySelector('[data-add]');
    if (add) add.onmousedown = async e => {
      e.preventDefault(); const target = inp; popClose();
      if (await askAddAccount(add.dataset.add)) { target.value = add.dataset.add; setDraft(target); showAccName(target); target.focus(); }
    };
  }
  /* v3.0.103: qual conta já tem lançamento e aviso de conta com a mesma descrição (sem excluir/reimportar o plano) */
  function usoConta(a) {
    const u = a.uso || {}, partes = [];
    if (u.saldo) partes.push(`saldo ${money(Number(u.saldo))}`);
    if (u.razao) partes.push(plur(u.razao, 'lançamento no Razão', 'lançamentos no Razão'));
    if (u.aprovados) partes.push(plur(u.aprovados, 'aprovação', 'aprovações'));
    if (u.provisoes) partes.push(plur(u.provisoes, 'regra das Provisões', 'regras das Provisões'));
    const g = a.gemeas || [], gu = g.filter(x => x.em_uso);
    let aviso = '';
    if (g.length) aviso = a.em_uso
      ? `<i class="acct-gem ok">✓ esta é a usada · mesma descrição da ${g.map(x => esc(x.code)).join(', ')}</i>`
      : `<i class="acct-gem warn">⚠ mesma descrição da ${g.map(x => esc(x.code)).join(', ')}${gu.length ? ` — use a ${gu.map(x => esc(x.code)).join(', ')}, que já tem lançamento` : ''}</i>`;
    if (!partes.length && !aviso) return '';
    return `<em class="acct-uso${a.em_uso ? ' on' : ''}">${partes.length ? '● em uso: ' + esc(partes.join(' · ')) : 'sem lançamento'}</em>${aviso}`;
  }
  function popPick(i) {
    const a = Pop.items[i], inp = Pop.input; if (!a || !inp) return;
    inp.value = a.code; S.accNames[a.code] = a.description; setDraft(inp); showAccName(inp); popClose();
    if (inp.hasAttribute('data-acct-909')) inp.dispatchEvent(new Event('acct:pick', { bubbles: true }));
  }
  // conta digitada numa linha de lançamento: guardada até aprovar (sobrevive a filtros e re-render)
  function setDraft(inp) { const m = /^ct(\d+)$/.exec(inp.id || ''); if (m) { const v = inp.value.trim(); if (v) S.draft[+m[1]] = v; else delete S.draft[+m[1]]; } }
  function popClose() { clearTimeout(Pop.timer); ++Pop.seq; $('acctPop').hidden = true; Pop.input = null; Pop.items = []; }
  // v2.0: número de conta não quebra no meio ("c/c 7890-1"); o texto copiado continua o mesmo
  const inteiro = t => esc(t).replace(/(c\/c )?\S*\d-\d\S*/g, m => `<span class="nowrap">${m}</span>`);
  function showAccName(inp) { const s = document.querySelector(`[data-acct-for="${inp.id}"]`); if (s) s.innerHTML = inteiro(S.accNames[inp.value.trim()] || ''); }
  document.addEventListener('focusin', e => { if (e.target.matches && e.target.matches('input[data-acct]') && S.cid) popOpen(e.target); });
  document.addEventListener('input', e => { if (e.target.matches && e.target.matches('input[data-acct]')) {
    setDraft(e.target); showAccName(e.target);
    if (!e.isTrusted) {                                   // v3.0.139: conta acabou de ser criada (Contas novas): só busca o nome
      const inp = e.target, code = inp.value.trim();
      if (S.cid && code) api(C() + '/plan/search?q=' + enc(code)).then(r => { const a = (r.accounts || []).find(a => a.code === code); if (a) { S.accNames[code] = a.description; showAccName(inp); } }).catch(() => {});
      return;
    }
    if (S.cid) popOpen(e.target); } });
  document.addEventListener('focusout', e => { if (e.target === Pop.input) setTimeout(() => { if (Pop.input === e.target && document.activeElement !== e.target) popClose(); }, 120); });
  document.addEventListener('keydown', e => {
    if (!Pop.input || e.target !== Pop.input || $('acctPop').hidden) return;
    if (e.key === 'ArrowDown') { e.preventDefault(); Pop.navegou = true; Pop.idx = Math.min(Pop.items.length - 1, Pop.idx + 1); popRender(); }
    else if (e.key === 'ArrowUp') { e.preventDefault(); Pop.navegou = true; Pop.idx = Math.max(0, Pop.idx - 1); popRender(); }
    else if (e.key === 'Enter' && Pop.idx >= 0) {
      if (e.target.hasAttribute('data-acct-909') && !Pop.navegou && /^\d+$/.test(e.target.value.trim())) { popClose(); return; }
      e.preventDefault(); e.stopPropagation(); popPick(Pop.idx);
    }
    else if (e.key === 'Escape') popClose();
  }, true);
  window.addEventListener('scroll', () => { if (Pop.input) popRender(); }, true);
  window.addEventListener('resize', () => { if (Pop.input) popRender(); });

  /* ---------------- conta que existe no sistema contábil mas não no plano do Saldovera ---------------- */
  const FALTA_CONTA = /conta (\d{1,7}) não existe no Plano de Contas/;
  function askAddAccount(code) {
    return new Promise(resolve => {
      const d = $('acctDialog'), f = $('acctForm'); let ok = false;
      $('adCode').value = code || ''; $('adClass').value = ''; $('adDesc').value = ''; $('adErr').hidden = true;
      $('acctText').textContent = code ? `A conta ${code} não está no plano de contas do Saldovera. Se ela já foi criada no sistema contábil, inclua aqui e o trabalho continua desta tela.`
        : 'Inclua uma conta que já existe no sistema contábil mas ainda não está no plano do Saldovera.';
      f.onsubmit = async e => {
        if (e.submitter && e.submitter.value === 'cancel') return;
        e.preventDefault();
        try {
          const r = await api(M() + '/plan/accounts', { method: 'POST', json: { code: $('adCode').value.trim(), class_code: $('adClass').value.trim(), description: $('adDesc').value.trim() } });
          S.accNames[r.account.code] = r.account.description; ok = true; d.close('ok');
          window.SVToast(`Conta ${r.account.code} · ${r.account.description} incluída no plano.`);
          if (S.cfg) S.cfg.plan_count = (S.cfg.plan_count || 0) + 1;
        } catch (x) { $('adErr').textContent = x.message; $('adErr').hidden = false; }
      };
      d.onclose = () => resolve(ok);
      d.showModal(); setTimeout(() => $(code ? 'adDesc' : 'adCode').focus(), 30);
    });
  }
  // executa fn; se a conta não existir no plano, pergunta se inclui e tenta de novo
  async function comConta(fn) {
    for (let i = 0; ; i++) {
      try { return await fn(); }
      catch (e) { const m = FALTA_CONTA.exec(e.message || ''); if (!m || i > 5 || !(await askAddAccount(m[1]))) throw e; }
    }
  }

  /* ---------------- configuração da empresa ---------------- */
  function stepState() {
    const d = S.detail, c = S.cfg;
    return { empresa: !!S.cid, plano: !!(d && d.plan), bancos: !!(d && (d.banks || []).length),
             notas: !!(c && c.fiscal.length), contas: !!(c && c.params && c.params.saved) };
  }
  function renderSetup() {
    const st = stepState(), d = S.detail || {}, c = S.cfg || { params: {}, parties: [], rules: [], fiscal: [] }, p = c.params || {};
    const resumo = [];
    if (S.cid) {
      resumo.push(d.plan ? `plano com ${S.cfg ? S.cfg.plan_count : ''} contas` : 'sem plano de contas');
      resumo.push(`${plur((d.banks || []).length, 'conta bancária', 'contas bancárias')}`);
      resumo.push(`${plur(c.fiscal.length, 'relatório', 'relatórios')} de notas`);
      if (p.saved) resumo.push(`clientes ${p.client_mode === 'analitica' ? 'por conta analítica' : (p.client_account || 'sem conta')} · fornecedores ${p.supplier_mode === 'analitica' ? 'por conta analítica' : (p.supplier_account || 'sem conta')} · transitória ${p.transit_account || 'não usada'}`);
    }
    $('setupSummary').textContent = S.newCompany ? 'Cadastre a empresa para começar.' : resumo.join(' · ');
    $('setupBody').hidden = !S.setupOpen;
    $('setupToggle').textContent = S.setupOpen ? 'Recolher' : 'Editar configuração';
    $('setupToggle').setAttribute('aria-expanded', String(!!S.setupOpen));
    // v2.0: configurada, a empresa não ocupa a tela com o quadro de configuração: ele abre no botão "Configuração"
    $('setup').classList.toggle('so-botao', !S.setupOpen && !S.newCompany && !!S.cid);
    const cfgB = $('btnCfg'); if (cfgB) { const semCfg = !S.cid || S.newCompany; cfgB.hidden = false; cfgB.setAttribute('aria-disabled', String(semCfg)); cfgB.setAttribute('aria-expanded', String(!!S.setupOpen)); cfgB.title = semCfg ? 'Cadastre a empresa para abrir a configuração.' : $('setupSummary').textContent; }
    const fiscalEl = $('slot-fiscal'); $('holder').appendChild(fiscalEl);     // preserva a prévia em andamento
    if (!S.setupOpen) return;
    const step = (key, n, title, done, body, lock) => `<li class="step${done ? ' done' : ''}${lock ? ' locked' : ''}" data-step="${key}">
        <div class="step-num" aria-hidden="true">${done ? '✓' : n}</div>
        <div class="step-main"><h3>${esc(title)}</h3>${lock ? `<p class="muted small">${esc(lock)}</p>` : body}</div></li>`;
    const banks = d.banks || [];
    $('steps').innerHTML = [
      step('empresa', 1, 'Empresa', st.empresa && !S.newCompany, S.newCompany || !S.cid ? `
        <form class="grid3" id="fCompany">
          <label class="field">CNPJ<input id="nCnpj" inputmode="numeric" maxlength="18" required placeholder="00.000.000/0000-00"></label>
          <label class="field">Razão social<input id="nName" required maxlength="250"></label>
          <label class="field">Regime<select id="nTax"><option>Lucro Real</option><option>Lucro Presumido</option><option>Simples Nacional</option><option>Outro / confirmar</option></select></label>
          <div class="row-actions"><button class="btn primary">Cadastrar empresa</button>${S.companies.length ? '<button type="button" class="btn ghost" id="cancelNew">Cancelar</button>' : ''}</div>
        </form>` : `<p class="small">${esc(d.company?.name || '')} · CNPJ ${esc(fmtCnpj(d.company?.cnpj))}</p>${exportForm()}`),
      step('plano', 2, 'Plano de contas', st.plano, `
        ${st.plano ? `<p class="small">Ativo: ${esc(S.cfg?.plan_count || '')} contas. Importe de novo só se o plano mudar.</p>` : '<p class="small muted">PDF "Plano de Contas" do sistema contábil ou do MV (SOULMV), CSV ou XLSX. As contas analíticas viram as opções de contrapartida.</p>'}
        <div class="row-actions"><label class="btn ghost">Escolher arquivo<input type="file" id="planFile" accept=".pdf,.csv,.xlsx" hidden></label><span id="planStatus" class="small muted"></span></div>`,
        S.cid ? '' : 'Cadastre a empresa primeiro.'),
      step('bancos', 3, 'Contas bancárias', st.bancos, `
        ${banks.length ? `<table class="mini banks"><thead><tr><th>Banco</th><th>COMPE</th><th>Agência</th><th>Conta</th><th>Conta no plano</th><th></th></tr></thead><tbody>${banks.map(b => `<tr class="${S.bankEdit === b.id ? 'editing' : ''}"><td><span class="bank-id">${seloBanco(b)}<span>${esc(b.name)}</span></span></td><td>${esc(b.compe || '—')}</td><td>${esc(b.branch || '—')}</td><td>${b.account_number ? esc(b.account_number) : '<span class="muted">vincula no 1º extrato</span>'}</td><td>${esc(b.dominio_code)} · ${esc(S.accNames[b.dominio_code] || '')}</td>
            <td class="act"><button type="button" class="btn link edit-link" data-bank-edit="${esc(b.id)}">Editar</button><button type="button" class="btn link" data-bank-del="${esc(b.id)}">Excluir</button></td></tr>`).join('')}</tbody></table>
          <p class="small muted">Com mais de uma conta, o motor reconhece transferências: o mesmo valor saindo de uma e entrando na outra no mesmo dia.</p>` : ''}
        ${bankForm(banks.find(b => b.id === S.bankEdit))}`, st.plano ? '' : 'Importe o plano de contas primeiro.'),
      step('notas', 4, 'Notas do sistema contábil (Entradas, Saídas e Serviços)', st.notas, `
        <p class="small muted">Saídas e serviços prestados trazem os clientes; Entradas e serviços tomados, os fornecedores. Importe antes das contrapartidas: é com elas que o motor reconhece quem é cliente e quem é fornecedor no extrato. Pode ser o ano todo de uma vez.</p>
        <details class="emitir-dom">
          <summary>Como emitir no sistema contábil: confira antes de gerar o PDF</summary>
          <ol class="small">
            <li><b>Relatório:</b> Acompanhamento de <b>Entradas</b> (fornecedores), de <b>Saídas</b> (clientes) e de <b>Serviços</b> (prestados e tomados). Um PDF para cada; pode juntar todos num .zip.</li>
            <li><b>Período:</b> o mês ou o ano inteiro.</li>
            <li><b>Agrupado por fornecedor ou cliente, com o total de cada um.</b> O Saldovera confere a soma de cada bloco.</li>
            <li><b>Com o Total Geral no fim:</b> emita todas as páginas, sem cortar o relatório.</li>
            <li>Se o sistema contábil oferecer, inclua a <b>coluna CNPJ/CPF</b> do fornecedor (modelo paisagem): ajuda a reconhecer a pessoa no extrato.</li>
            <li><b>Salve em PDF</b> direto do sistema contábil (não imprima nem escaneie) e confira o <b>CNPJ</b>: tem de ser o desta empresa ou de uma filial dela.</li>
          </ol>
          <p class="small muted">Plano de contas, Balancete, Razão e extratos não entram aqui: cada um tem o seu passo.</p>
        </details>
        <div data-fiscal-host></div>`, st.bancos ? '' : 'Cadastre a conta bancária primeiro.'),
      step('contas', 5, 'Contrapartidas padrão', st.contas, `
        <p class="small muted">Entrada no banco de quem é cliente → conta de clientes. Saída para quem é fornecedor → conta de fornecedores. Valor que sai de uma conta da empresa e entra em outra no mesmo dia → transitória. Com uma conta por cliente ou fornecedor, você define a conta de cada um na aba Lançamentos, uma vez só.</p>
        <form class="grid3" id="fParams">
          <div class="field">Clientes
            <div class="seg" role="radiogroup"><label><input type="radio" name="cm" value="unica" ${p.client_mode !== 'analitica' ? 'checked' : ''}> Conta única</label><label><input type="radio" name="cm" value="analitica" ${p.client_mode === 'analitica' ? 'checked' : ''}> Uma conta por cliente</label></div>
            ${acct('pClient', p.client_account, 'Conta de clientes')}</div>
          <div class="field">Fornecedores
            <div class="seg" role="radiogroup"><label><input type="radio" name="sm" value="unica" ${p.supplier_mode !== 'analitica' ? 'checked' : ''}> Conta única</label><label><input type="radio" name="sm" value="analitica" ${p.supplier_mode === 'analitica' ? 'checked' : ''}> Uma conta por fornecedor</label></div>
            ${acct('pSupplier', p.supplier_account, 'Conta de fornecedores')}</div>
          <div class="field"${banks.length < 2 ? ' hidden' : ''}>Transferência entre contas da empresa
            ${acct('pTransit', p.transit_account, 'Conta transitória (só com 2 ou mais bancos)')}</div>
          <div class="row-actions"><button class="btn primary">Salvar contrapartidas</button></div>
        </form>`, st.bancos ? '' : 'Cadastre a conta bancária primeiro.'),
      step('folha', 6, 'Documentos adicionais (opcional)', false, `
        <p class="small muted">Relatório de líquidos da sistema de folha (salário, férias, rescisão, 13º, adiantamento) em PDF, CSV ou XLSX. Com ele, a saída do banco que bate com o líquido de um funcionário, ou com o total da folha paga em lote, recebe a sugestão “Folha”. Nada é aprovado sozinho, e o relatório pode ser excluído quando quiser.</p>
        <div id="folhaHost" class="folha-host"><p class="small muted">Carregando…</p></div>
${DARF_ATIVO ? `
        <h4 class="sub-h">DARF e Comprovante de Arrecadação</h4>
        <p class="small muted">Guia de impostos paga numa só saída do banco (ex.: DCTFWeb com INSS e IRRF). Importe o DARF do mês ou o Comprovante de Arrecadação do e-CAC e defina a conta de cada código de receita: a saída do banco com o mesmo valor recebe a sugestão “DARF” já desmembrada, uma linha por conta, sempre contra o banco. Nada é aprovado sozinho. Sem o documento, use “Desmembrar” no próprio lançamento.</p>
        <div id="darfHost" class="folha-host"><p class="small muted">Carregando…</p></div>` : ''}`, st.bancos ? '' : 'Cadastre a conta bancária primeiro.'),
      step('socios', 7, 'Sócios (opcional)', false, `
        <p class="small muted">PIX ou TED entre a empresa e um sócio aparece como “Sócio” nos lançamentos, reconhecido pelo nome ou pelo documento no extrato. Pode ser aporte, empréstimo, retirada ou distribuição de lucros: defina a conta de cada sentido e confirme com o comprovante antes de aprovar. Nada é aprovado sozinho.</p>
        <div id="sociosHost" class="folha-host"><p class="small muted">Carregando…</p></div>`, st.bancos ? '' : 'Cadastre a conta bancária primeiro.'),
      step('grupo', 8, 'Empresas do grupo e partes relacionadas (opcional)', false, `
        <p class="small muted">Dinheiro que entra ou sai para outra empresa do grupo não é cliente nem fornecedor: costuma ser empréstimo (mútuo) entre as empresas. O Saldovera procura no plano de contas, nos extratos e nas outras empresas cadastradas e sugere; você confere as contas e cadastra. Nada é aprovado sozinho.</p>
        <div id="grupoHost" class="folha-host"><p class="small muted">Carregando…</p></div>`, st.plano ? '' : 'Importe o plano de contas primeiro.'),
    ].join('');
    if (st.bancos) { loadFolha(); if (DARF_ATIVO) loadDarf(); loadSocios(); }
    if (st.plano) loadGrupo();
    const host = document.querySelector('[data-fiscal-host]');
    if (host) { host.appendChild(fiscalEl); renderFiscal(); }
    syncAnalytic();
    wireSetup();
  }
  /* v3.0.131: empresas do grupo / partes relacionadas — sugestões com o porquê; o contador cadastra */
  async function loadGrupo() {
    const host = $('grupoHost'); if (!host || !S.cid) return;
    let j; try { j = await api(M() + '/partes-relacionadas'); } catch (e) { host.innerHTML = `<p class="err small">${esc(e.message)}</p>`; return; }
    const cad = j.cadastradas || [], sug = j.sugestoes || [];
    for (const x of [...cad, ...sug]) { if (x.account_in) S.accNames[x.account_in] = x.account_in_name; if (x.account_out) S.accNames[x.account_out] = x.account_out_name; }
    const cnpjF = d => d && d.length === 14 ? d.replace(/^(\d{2})(\d{3})(\d{3})(\d{4})(\d{2})$/, '$1.$2.$3/$4-$5') : (d || '—');
    const contaTxt = (c, n) => c ? `${esc(c)}${n ? ' · ' + esc(n) : ''}` : '<span class="muted">—</span>';
    host.innerHTML = `${cad.length ? `<table class="mini"><thead><tr><th>Empresa do grupo</th><th>CNPJ</th><th>Conta para o que entra</th><th>Conta para o que sai</th><th></th></tr></thead><tbody>${cad.map(x => `<tr>
        <td><b>${esc(x.name)}</b></td><td class="num">${esc(cnpjF(x.cnpj))}</td><td>${contaTxt(x.account_in, x.account_in_name)}</td><td>${contaTxt(x.account_out, x.account_out_name)}</td>
        <td class="act"><button type="button" class="btn link" data-grupo-del="${esc(x.id)}">Excluir</button></td></tr>`).join('')}</tbody></table>` : '<p class="small muted">Nenhuma empresa do grupo cadastrada.</p>'}
      ${sug.length ? `<h4 class="grupo-sug-t">Sugestões para conferir</h4><div class="grupo-sug">${sug.map((x, i) => `<form class="grupo-card" data-gs="${i}">
          <div class="grupo-card-h"><b>${esc(x.nome)}</b>${x.cnpj ? `<span class="small muted">CNPJ ${esc(cnpjF(x.cnpj))}</span>` : ''}</div>
          <ul class="small muted">${x.motivos.map(m => `<li>${esc(m)}</li>`).join('')}</ul>
          <div class="grid2">${acct('gsi_' + i, x.account_in || '', 'Conta quando entra no banco', { placeholder: 'Ex.: empréstimo a pagar' })}${acct('gso_' + i, x.account_out || '', 'Conta quando sai do banco', { placeholder: 'Ex.: empréstimo a receber' })}</div>
          <label class="field"><span class="lbl">Nome como aparece no extrato</span><input id="gsn_${i}" value="${esc(x.nome)}" maxlength="120" autocomplete="off"></label>
          <div class="row-actions"><button class="btn ghost small">Cadastrar como empresa do grupo</button></div></form>`).join('')}</div>`
        : '<p class="small muted">Nenhuma sugestão nova: o plano de contas não tem conta de empréstimo com outra empresa e os extratos recentes não mostram empresa da mesma marca.</p>'}
      <details class="folha-contas"><summary>Cadastrar empresa do grupo à mão</summary>
        <form class="grupo-card" data-gs="novo"><div class="grid2"><label class="field"><span class="lbl">Nome como aparece no extrato</span><input id="gsn_novo" maxlength="120" autocomplete="off" required></label>
          <label class="field"><span class="lbl">CNPJ <span class="opt">opcional</span></span><input id="gsc_novo" inputmode="numeric" maxlength="18" autocomplete="off"></label></div>
          <div class="grid2">${acct('gsi_novo', '', 'Conta quando entra no banco', { placeholder: 'Ex.: empréstimo a pagar' })}${acct('gso_novo', '', 'Conta quando sai do banco', { placeholder: 'Ex.: empréstimo a receber' })}</div>
          <div class="row-actions"><button class="btn ghost small">Cadastrar</button></div></form></details>`;
    host.querySelectorAll('form[data-gs]').forEach(f => f.onsubmit = async ev => {
      ev.preventDefault();
      const i = f.dataset.gs, x = i === 'novo' ? {} : sug[+i];
      const body = { role: 'grupo', name: ($('gsn_' + i).value || '').trim(), cnpj: i === 'novo' ? ($('gsc_novo').value || '') : (x.cnpj || ''),
        account_in: ($('gsi_' + i).value || '').trim(), account_out: ($('gso_' + i).value || '').trim() };
      try { await api(M() + '/parties', { method: 'POST', json: body }); window.SVToast(`${body.name} cadastrada como empresa do grupo.`); await reloadAll(); }
      catch (e) { window.SVToast(e.message, 'erro'); }
    });
    host.querySelectorAll('[data-grupo-del]').forEach(b => b.onclick = async () => {
      try { await api(M() + '/parties/' + enc(b.dataset.grupoDel), { method: 'DELETE' }); window.SVToast('Empresa do grupo excluída.'); await reloadAll(); }
      catch (e) { window.SVToast(e.message, 'erro'); }
    });
  }
  /* v1.9.9: relatório de líquidos da folha (opcional) */
  async function loadFolha() {
    const host = $('folhaHost'); if (!host || !S.cid) return;
    let j; try { j = await api('/api/v20/company/' + enc(S.cid) + '/folha'); } catch (e) { host.innerHTML = `<p class="err small">${esc(e.message)}</p>`; return; }
    const tipos = j.tipos || {}, contas = j.contas || {};
    const hoje = new Date(); hoje.setMonth(hoje.getMonth() - 1);
    const compPadrao = hoje.toISOString().slice(0, 7);
    host.innerHTML = `
      ${j.relatorios.length ? `<table class="mini"><thead><tr><th>Competência</th><th>Tipo</th><th>Arquivo</th><th class="num">Funcionários</th><th class="num">Total líquido</th><th></th></tr></thead><tbody>${j.relatorios.map(r => `<tr>
        <td>${esc(r.competencia.slice(5) + '/' + r.competencia.slice(0, 4))}</td><td>${esc(r.tipo_nome)}</td><td title="${esc(r.arquivo)}">${esc(r.arquivo)}${r.prova === 'total' ? '' : ' <span class="muted small" title="O relatório não trazia total impresso">· sem total</span>'}</td>
        <td class="num">${r.funcionarios}</td><td class="num">${esc(money(r.total))}</td>
        <td class="act"><button type="button" class="btn link" data-folha-del="${esc(r.id)}">Excluir</button></td></tr>`).join('')}</tbody></table>` : ''}
      <form class="grid5" id="fFolha">
        <label class="field"><span class="lbl">Tipo</span><select id="flTipo">${Object.entries(tipos).map(([k, v]) => `<option value="${esc(k)}">${esc(v)}</option>`).join('')}</select></label>
        <label class="field"><span class="lbl">Competência</span><input id="flComp" type="month" required value="${esc(compPadrao)}"></label>
        <div class="row-actions"><label class="btn ghost">Importar relatório de líquidos<input type="file" id="flFile" accept=".pdf,.csv,.xlsx,.txt" hidden></label><span id="flStatus" class="small muted"></span></div>
      </form>
      <details class="folha-contas"${Object.keys(contas).length ? '' : ' open'}><summary>Conta da folha por tipo (contrapartida da saída do banco)</summary>
        <form class="grid3" id="fFolhaContas">${Object.entries(tipos).map(([k, v]) => acct('flc_' + k, contas[k] || '', v + ' a pagar')).join('')}
          <div class="row-actions"><button class="btn ghost">Salvar contas da folha</button></div></form></details>`;
    host.querySelectorAll('[data-folha-del]').forEach(b => b.onclick = async () => {
      if (!(await SVConfirma('Excluir este relatório da folha? As sugestões “Folha” que dependem dele deixam de aparecer.'))) return;
      try { await api('/api/v20/company/' + enc(S.cid) + '/folha/' + enc(b.dataset.folhaDel) + '/excluir', { method: 'POST' }); window.SVToast('Relatório da folha excluído.'); loadFolha(); if (S.motor) autoRun(); } catch (e) { window.SVToast(e.message, 'erro'); }
    });
    $('flFile').onchange = async ev => {
      const file = ev.target.files[0]; ev.target.value = ''; if (!file) return;
      const st = $('flStatus'); st.textContent = 'Lendo ' + file.name + '…';
      const f = new FormData(); f.append('file', file); f.append('tipo', $('flTipo').value); f.append('competencia', $('flComp').value);
      try {
        const r = await api('/api/v20/company/' + enc(S.cid) + '/folha', { method: 'POST', body: f });
        window.SVToast(`Folha importada: ${plur(r.funcionarios, 'funcionário', 'funcionários')}, total ${money(r.total)}.` + (r.aviso ? ' ' + r.aviso : ''), (!!r.aviso) ? 'erro' : 'ok');
        loadFolha(); if (S.motor) autoRun();
      } catch (e) { st.textContent = ''; window.SVToast(e.message, 'erro'); }
    };
    $('fFolhaContas').onsubmit = async ev => {
      ev.preventDefault(); const contas = {};
      Object.keys(tipos).forEach(k => { contas[k] = ($('flc_' + k).value || '').trim(); });
      try { await api('/api/v20/company/' + enc(S.cid) + '/folha/contas', { method: 'POST', json: { contas } }); window.SVToast('Contas da folha salvas.'); if (S.motor) autoRun(); } catch (e) { window.SVToast(e.message, 'erro'); }
    };
  }
  /* v3.0.1: DARF / Comprovante de Arrecadação: guia unificada desmembrada por código de receita.
     Guardado (desligado) a pedido do usuário; liga junto com darf_v301.ATIVO. */
  async function loadDarf() {
    const host = $('darfHost'); if (!host || !S.cid) return;
    const U = '/api/v20/company/' + enc(S.cid) + '/darf';
    let j; try { j = await api(U); } catch (e) { host.innerHTML = `<p class="err small">${esc(e.message)}</p>`; return; }
    const contas = j.contas || {}, docs = j.documentos || [], cods = j.codigos || [];
    const faltam = cods.filter(c => !contas[c.codigo]).length;
    host.innerHTML = `
      ${docs.length ? `<table class="mini"><thead><tr><th>Data</th><th>Documento</th><th>Receitas</th><th class="num">Total</th><th></th></tr></thead><tbody>${docs.map(d => `<tr>
        <td>${esc(dateFull(d.arrecadacao || d.vencimento))}<small>${d.arrecadacao ? 'pago' : 'vencimento'}</small></td>
        <td>${d.origem === 'comprovante' ? 'Comprovante' : 'DARF'}<small title="${esc(d.arquivo)}">${esc(d.numero || d.arquivo)}</small></td>
        <td>${d.composicao.map(i => `<span class="num" title="${esc(i.denominacao)}">${esc(i.codigo)}</span> ${esc(money(i.total))}`).join('<br>')}</td>
        <td class="num">${esc(money(d.total))}</td>
        <td class="act"><button type="button" class="btn link" data-darf-del="${esc(d.id)}">Excluir</button></td></tr>`).join('')}</tbody></table>` : ''}
      <div class="row-actions"><label class="btn ghost">Importar DARF ou comprovante (PDF)<input type="file" id="dfFile" accept=".pdf" multiple hidden></label><span id="dfStatus" class="small muted"></span></div>
      ${cods.length ? `<details class="folha-contas"${faltam ? ' open' : ''}><summary>Conta de cada código de receita${faltam ? ` · ${plur(faltam, 'código sem conta', 'códigos sem conta')}` : ''}</summary>
        <form class="grid3" id="fDarfContas">${cods.map(c => acct('dc_' + c.codigo, contas[c.codigo] || '', c.codigo + ' · ' + (c.denominacao || '').slice(0, 60))).join('')}
          ${acct('dc__MULTA', contas._MULTA || '', 'Multa (todas as receitas)')}${acct('dc__JUROS', contas._JUROS || '', 'Juros (todas as receitas)')}
          <div class="row-actions"><button class="btn ghost">Salvar contas dos impostos</button></div></form></details>` : ''}`;
    host.querySelectorAll('[data-darf-del]').forEach(b => b.onclick = async () => {
      if (!(await SVConfirma('Excluir este documento? A sugestão “DARF” que depende dele deixa de aparecer. Lançamentos já aprovados não mudam.'))) return;
      try { await api(U + '/' + enc(b.dataset.darfDel) + '/excluir', { method: 'POST' }); window.SVToast('Documento excluído.'); loadDarf(); if (S.motor) autoRun(); } catch (e) { window.SVToast(e.message, 'erro'); }
    });
    $('dfFile').onchange = async ev => {
      const files = [...ev.target.files]; ev.target.value = ''; if (!files.length) return;
      const st = $('dfStatus'); let n = 0, rep = 0; const sem = new Set(), erros = [];
      for (const file of files) {
        st.textContent = 'Lendo ' + file.name + '…';
        const f = new FormData(); f.append('file', file);
        try { const r = await api(U, { method: 'POST', body: f }); n += r.novos; rep += r.repetidos; (r.sem_conta || []).forEach(c => sem.add(c)); }
        catch (e) { erros.push(file.name + ': ' + e.message); }
      }
      st.textContent = '';
      if (n || rep) window.SVToast(`${plur(n, 'documento importado', 'documentos importados')}` + (rep ? ` · ${plur(rep, 'já estava', 'já estavam')} importado${rep > 1 ? 's' : ''}` : '') +
        (sem.size ? `. Defina a conta de: ${[...sem].join(', ')}.` : '.'), (!!sem.size) ? 'erro' : 'ok');
      if (erros.length) window.SVToast(erros.join(' · '), 'erro');
      loadDarf(); if (S.motor) autoRun();
    };
    const fc = $('fDarfContas'); if (fc) fc.onsubmit = async ev => {
      ev.preventDefault(); const out = {};
      [...cods.map(c => c.codigo), '_MULTA', '_JUROS'].forEach(k => { out[k] = ($('dc_' + k).value || '').trim(); });
      try { await api(U + '/contas', { method: 'POST', json: { contas: out } }); window.SVToast('Contas dos impostos salvas.'); loadDarf(); if (S.motor) autoRun(); } catch (e) { window.SVToast(e.message, 'erro'); }
    };
  }
  /* v2.0.0: sócios (QSA da Receita ou cadastrados aqui) e as contas da movimentação de sócio */
  async function loadSocios() {
    const host = $('sociosHost'); if (!host || !S.cid) return;
    const U = '/api/v20/company/' + enc(S.cid) + '/socios';
    let j; try { j = await api(U); } catch (e) { host.innerHTML = `<p class="err small">${esc(e.message)}</p>`; return; }
    const L = j.socios || [];
    const doc = d => !d ? '—' : d.includes('*') ? 'CPF ' + d.replace(/^\*{3}(\d{3})(\d{3})\*{2}$/, '***.$1.$2-**') : d.length === 14 ? 'CNPJ ' + d.replace(/^(\d{2})(\d{3})(\d{3})(\d{4})(\d{2})$/, '$1.$2.$3/$4-$5') : 'CPF ' + d.replace(/^(\d{3})(\d{3})(\d{3})(\d{2})$/, '$1.$2.$3-$4');
    host.innerHTML = `${L.length ? `<form id="fSocios"><table class="mini socios"><thead><tr><th>Sócio</th><th>Documento</th><th>Conta para o que entra</th><th>Conta para o que sai</th><th>Reconhecer</th><th></th></tr></thead><tbody>${L.map(x => `<tr data-socio="${esc(x.id)}"${x.na_receita || x.origem === 'manual' ? '' : ' class="muted"'}>
        <td><b>${esc(x.nome)}</b><small>${esc(x.qualificacao || (x.origem === 'manual' ? 'cadastrado aqui' : ''))}${x.origem === 'receita' && !x.na_receita ? ' · não consta mais na Receita' : ''}</small></td>
        <td class="num">${esc(doc(x.documento))}</td>
        <td>${acct('sce_' + x.id, x.conta_entrada || '', '', { aria: 'Conta para o que entra de ' + x.nome, placeholder: 'Código ou nome' })}</td><td>${acct('scs_' + x.id, x.conta_saida || '', '', { aria: 'Conta para o que sai para ' + x.nome, placeholder: 'Código ou nome' })}</td>
        <td><input type="checkbox" data-socio-on ${x.ativo ? 'checked' : ''} aria-label="Reconhecer ${esc(x.nome)} no extrato"></td>
        <td class="act">${x.origem === 'manual' ? `<button type="button" class="btn link" data-socio-del="${esc(x.id)}">Excluir</button>` : ''}</td></tr>`).join('')}</tbody></table>
        <div class="row-actions"><button class="btn ghost">Salvar contas dos sócios</button></div></form>` : '<p class="small muted">Nenhum sócio ainda. Busque na Receita ou cadastre abaixo.</p>'}
      <div class="row-actions"><button type="button" class="btn ghost small" id="socReceita">Buscar sócios na Receita</button><span class="small muted" id="socMsg"></span></div>
      <details class="folha-contas"><summary>Cadastrar sócio à mão (sem internet, QSA desatualizado, procurador)</summary>
        <form class="grid3" id="fSocioNovo"><label class="field"><span class="lbl">Nome completo</span><input id="snNome" required maxlength="160" autocomplete="off"></label>
          <label class="field"><span class="lbl">CPF ou CNPJ <span class="opt">opcional</span></span><input id="snDoc" inputmode="numeric" maxlength="18" autocomplete="off"></label>
          <div class="row-actions"><button class="btn ghost">Incluir sócio</button></div></form></details>`;
    const depois = r => { if (S.motor) autoRun(); return r; };
    $('socReceita').onclick = async () => {
      const b = $('socReceita'); b.disabled = true; $('socMsg').textContent = 'Consultando o CNPJ…';
      try { await api('/api/v15/company/' + enc(S.cid) + '/perfil', { method: 'POST' }); window.SVToast('Sócios atualizados com o cadastro da Receita.'); loadSocios(); depois(); }
      catch (e) { b.disabled = false; $('socMsg').textContent = e.message; }
    };
    const fs = $('fSocios');
    if (fs) fs.onsubmit = async ev => {
      ev.preventDefault();
      try {
        for (const tr of fs.querySelectorAll('[data-socio]')) {
          const id = tr.dataset.socio;
          await api(U + '/' + enc(id), { method: 'POST', json: { conta_entrada: ($('sce_' + id).value || '').trim(), conta_saida: ($('scs_' + id).value || '').trim(), ativo: tr.querySelector('[data-socio-on]').checked } });
        }
        window.SVToast('Contas dos sócios salvas.'); loadSocios(); depois();
      } catch (e) { window.SVToast(e.message, 'erro'); }
    };
    host.querySelectorAll('[data-socio-del]').forEach(b => b.onclick = async () => {
      if (!(await SVConfirma('Excluir este sócio cadastrado à mão? Os movimentos dele deixam de ser marcados como “Sócio”.'))) return;
      try { await api(U + '/' + enc(b.dataset.socioDel) + '/excluir', { method: 'POST' }); window.SVToast('Sócio excluído.'); loadSocios(); depois(); } catch (e) { window.SVToast(e.message, 'erro'); }
    });
    $('fSocioNovo').onsubmit = async ev => {
      ev.preventDefault();
      try { await api(U, { method: 'POST', json: { nome: $('snNome').value, documento: $('snDoc').value } }); window.SVToast('Sócio incluído.'); loadSocios(); depois(); } catch (e) { window.SVToast(e.message, 'erro'); }
    };
  }
  function exportForm() {
    if (!S.cfg) return '';
    const e = S.cfg.export || {};
    return `<form class="grid3" id="fExport">
      <label class="field"><span class="lbl">Código da empresa no sistema contábil <span class="req">obrigatório para o arquivo</span></span><input id="eCode" inputmode="numeric" maxlength="7" value="${esc(e.dominio_company_code || '')}" placeholder="ex.: 546"></label>
      <details class="export-adv"><summary>Leiaute do arquivo de importação (reproduz o modelo validado no sistema contábil)</summary>
        <div class="grid3">
          <label class="field"><span class="lbl">Usuário padrão no arquivo (registro 02) <span class="opt">GERENTE no modelo validado</span></span><input id="eUser" maxlength="30" value="${esc(e.usuario || 'GERENTE')}" title="Na hora de gerar o arquivo, cada pessoa pode trocar pelo próprio usuário do sistema contábil"></label>
          <label class="field"><span class="lbl">Controle do cabeçalho (pos. 44–54) <span class="opt">11 caracteres</span></span><input id="eCtrl" maxlength="11" value="${esc(e.controle_cabecalho ?? 'N0500000117')}" placeholder="N0500000117"></label>
          <label class="field"><span class="lbl">Numeração dos registros 02/03</span><select id="eSeq"><option value="continua" ${e.sequencia !== 'pareada' ? 'selected' : ''}>Um número por registro: 1,2 · 3,4 (modelo validado)</option><option value="pareada" ${e.sequencia === 'pareada' ? 'selected' : ''}>02 e 03 com o mesmo número: 1,1 · 2,2</option></select></label>
          <label class="field"><span class="lbl">Codificação</span><select id="eBom"><option value="" ${e.bom ? '' : 'selected'}>Sem BOM (modelo validado)</option><option value="1" ${e.bom ? 'selected' : ''}>UTF-8 com BOM</option></select></label>
          <label class="field span"><span class="lbl">Complemento do registro 02 (pos. 51–150) <span class="opt">até 100 caracteres</span></span><input id="eComp" maxlength="100" value="${esc(e.complemento_02 || '')}" placeholder="em branco"></label>
        </div></details>
      <div class="row-actions"><button class="btn ${e.dominio_company_code ? 'ghost' : 'primary'}">Salvar dados do sistema contábil</button></div>
    </form>`;
  }
  function bankForm(b) {
    const v = k => esc(b ? (b[k] || '') : '');
    return `<form class="grid5 bank-form${b ? ' is-edit' : ''}" id="fBank">
      ${b ? `<p class="form-title">Editando ${esc(b.name)} · ${esc(b.account_number || 'sem número')}</p>` : ''}
      <label class="field"><span class="lbl">Banco <span class="req">obrigatório</span></span><input id="bName" required value="${v('name')}" placeholder="Santander"></label>
      <label class="field"><span class="lbl">COMPE <span class="opt">opcional</span></span><input id="bCompe" maxlength="3" inputmode="numeric" value="${v('compe')}" placeholder="033"></label>
      <label class="field"><span class="lbl">Agência <span class="opt">opcional</span></span><input id="bBranch" value="${v('branch')}" placeholder="1788"></label>
      <label class="field"><span class="lbl">Conta com dígito <span class="opt">opcional</span></span><input id="bNumber" value="${v('account_number')}" placeholder="130024260"></label>
      <label class="field acct"><span class="lbl">Conta no plano <span class="req">obrigatório</span></span><input id="bCode" data-acct required value="${v('dominio_code')}" autocomplete="off" placeholder="Código reduzido ou nome"><small data-acct-for="bCode">${esc(b ? (S.accNames[b.dominio_code] || '') : '')}</small></label>
      <p class="small muted span">Sem o número da conta, ele é preenchido pelo primeiro extrato importado: você confere na prévia antes de salvar.</p>
      <div class="row-actions">${b ? '<button class="btn primary">Salvar alterações</button><button type="button" class="btn ghost" id="bankCancel">Cancelar</button>'
        : `<button class="btn ${(S.detail && (S.detail.banks || []).length) ? 'ghost' : 'primary'}">Adicionar conta bancária</button>`}</div>
    </form>`;
  }
  function syncAnalytic() {
    const f = $('fParams'); if (!f) return;
    const set = (name, id) => { const an = f[name].value === 'analitica'; const inp = $(id); inp.disabled = an; inp.placeholder = an ? 'definida por cliente/fornecedor' : 'Código ou nome da conta'; if (an) inp.value = ''; showAccName(inp); };
    set('cm', 'pClient'); set('sm', 'pSupplier');
  }
  function wireSetup() {
    const on = (id, fn) => { const f = $(id); if (f) f.onsubmit = async e => { e.preventDefault(); const btn = f.querySelector('button:not([type=button])'); if (btn.disabled) return; btn.disabled = true; try { await comConta(() => fn(f)); } catch (x) { window.SVToast(x.message, 'erro'); } finally { btn.disabled = false; } }; };
    on('fCompany', async () => {
      const cn = $('nCnpj').value.replace(/\D/g, ''), id = 'company_' + cn;
      await api('/api/v4/company/upsert', { method: 'POST', json: { company_id: id, cnpj: cn, name: $('nName').value.trim(), tax_regime: $('nTax').value } });
      window.SVToast('Empresa cadastrada. Agora importe o plano de contas.'); S.setupOpen = true; await loadCompanies(id);
    });
    on('fExport', async () => {
      await api(M() + '/export-settings', { method: 'POST', json: { dominio_company_code: $('eCode').value.trim(), usuario: $('eUser').value, controle_cabecalho: $('eCtrl').value, complemento_02: $('eComp').value, sequencia: $('eSeq').value, bom: !!$('eBom').value } });
      window.SVToast('Dados do sistema contábil salvos.'); await refreshConfig(); renderSetup(); if (S.motor) renderPanel();
    });
    const cancel = $('cancelNew'); if (cancel) cancel.onclick = () => loadCompanies(recall('cid'));
    const pf = $('planFile'); if (pf) pf.onchange = () => planImport(pf.files[0]);
    on('fBank', async () => {
      const data = { name: $('bName').value.trim(), compe: $('bCompe').value.trim(), branch: $('bBranch').value.trim(), account_number: $('bNumber').value.trim(), dominio_code: $('bCode').value.trim() };
      if (S.bankEdit) { await api(M() + '/banks/' + enc(S.bankEdit), { method: 'POST', json: data }); window.SVToast('Conta bancária atualizada.'); }
      else { await api(C() + '/banks', { method: 'POST', json: data }); window.SVToast('Conta bancária cadastrada.'); }
      S.bankEdit = null; await loadCompany(S.cid);
    });
    document.querySelectorAll('[data-bank-edit]').forEach(b => b.onclick = () => { S.bankEdit = b.dataset.bankEdit; renderSetup(); const n = $('bNumber'); if (n) n.focus(); });
    const bc = $('bankCancel'); if (bc) bc.onclick = () => { S.bankEdit = null; renderSetup(); };
    document.querySelectorAll('[data-bank-del]').forEach(b => b.onclick = async () => {
      try { await api(M() + '/banks/' + enc(b.dataset.bankDel), { method: 'DELETE' }); window.SVToast('Conta bancária excluída.'); S.bankEdit = null; await loadCompany(S.cid); }
      catch (e) { window.SVToast(e.message, 'erro'); }
    });
    const fp = $('fParams');
    if (fp) fp.querySelectorAll('input[type=radio]').forEach(r => r.onchange = syncAnalytic);
    on('fParams', async f => {
      await api(M() + '/params', { method: 'POST', json: { client_mode: f.cm.value, supplier_mode: f.sm.value, client_account: $('pClient').value.trim(), supplier_account: $('pSupplier').value.trim(), transit_account: $('pTransit').value.trim() } });
      window.SVToast('Contrapartidas salvas.'); S.setupOpen = false; await reloadAll();
    });
  }
  async function reloadAll() { await refreshConfig(); renderSetup(); if (S.sel.bank && S.sel.finance) await autoRun(true); }
  async function planImport(file) {
    if (!file) return;
    const st = $('planStatus'); st.innerHTML = '<span class="spinner"></span> Lendo plano…';
    try {
      const f = new FormData(); f.append('file', file);
      const m = (await api(C() + '/plan/inspect', { method: 'POST', body: f })).metadata || {};
      const rep = ((m.classificacoes_repetidas || []).length || (m.tipo_corrigido || []).length) ? `<span class="plan-warn">${esc(m.warning.replace(/^.*?aprovar\. /, ''))}</span>` : '';
      st.innerHTML = `${esc(m.count)} contas · ${esc(m.analytics)} analíticas. ${rep}<label class="check inline"><input type="checkbox" id="planOk"> Conferi o plano</label> <button type="button" class="btn primary small" id="planSave" disabled>Salvar plano</button>`;
      $('planOk').onchange = e => { $('planSave').disabled = !e.target.checked; };
      $('planSave').onclick = async () => {
        $('planSave').disabled = true;
        try { const f2 = new FormData(); f2.append('file', file); f2.append('confirm_all', 'true'); const s = await api(C() + '/plan/save', { method: 'POST', body: f2 }); window.SVToast(`Plano salvo: ${s.count || ''} contas.`); await loadCompany(S.cid); }
        catch (e) { window.SVToast(e.message, 'erro'); $('planSave').disabled = false; }
      };
    } catch (e) { st.innerHTML = `<span class="err">${esc(e.message)}</span>`; }
  }

  /* ---------------- arquivos ---------------- */
  const slot = kind => $('slot-' + kind);
  const part = (kind, role) => slot(kind).querySelector(`[data-role="${role}"]`);
  function disableSlots(off) { for (const k of ['bank', 'finance', 'fiscal']) { slot(k).classList.toggle('off', off); part(k, 'file').disabled = off; } }
  /* extrato e financeiro precisam ser do mesmo período: dias em comum entre os dois */
  const dias = iso => iso ? Date.parse(String(iso).slice(0, 10) + 'T00:00:00Z') / 864e5 : NaN;
  const overlap = (a, b) => a && b ? Math.max(0, Math.min(dias(a.end), dias(b.end)) - Math.max(dias(a.start), dias(b.start)) + 1) || 0 : 0;
  // v1.9.2 — "extrato" que na verdade é o próprio financeiro (modo só financeiro)
  // v3.0.45: extrato e financeiro só formam par se forem do mesmo mês: os dias em comum cobrem ao menos metade do
  //   período mais curto (o financeiro de janeiro que vai até 02/02 não casa com o de fevereiro)
  const casaExtrato = (b, f) => f.origem === 'extrato' ? f.bank_upload_id === b.id : casa(b, f);
  const tam = x => dias(x.end) - dias(x.start) + 1;
  const casa = (a, b) => { const o = overlap(a, b); return o > 0 && o * 2 >= Math.min(tam(a), tam(b)); };
  const mesDe = x => x && x.start ? new Date(Date.parse(String(x.start).slice(0, 10) + 'T12:00:00Z') + 864e5 * Math.floor(tam(x) / 2)).toISOString().slice(0, 7) : '';
  const mesNome = ym => ym ? ['janeiro', 'fevereiro', 'março', 'abril', 'maio', 'junho', 'julho', 'agosto', 'setembro', 'outubro', 'novembro', 'dezembro'][+ym.slice(5) - 1] + '/' + ym.slice(0, 4) : '';
  function pairBank() {
    // escolheu o financeiro: o extrato tem de ser do mesmo mês (ou o modo só financeiro dele); sem isso, nada é mostrado
    const f = S.sources.finance.find(x => x.id === S.sel.finance); if (!f) return;
    const virt = S.sources.bank.find(b => b.origem === 'financeiro' && b.finance_source_id === f.id);
    const cur = S.sources.bank.find(x => x.id === S.sel.bank);
    const alvo = virt || (cur && cur.origem !== 'financeiro' && casaExtrato(cur, f) ? cur : null)
      || S.sources.bank.filter(b => b.origem !== 'financeiro' && casaExtrato(b, f)).sort((p, q) => overlap(q, f) - overlap(p, f))[0];
    S.sel.bank = alvo ? alvo.id : ''; renderSaved('bank');
  }
  const virtual = () => { const b = S.sources.bank.find(x => x.id === S.sel.bank); return b && b.origem === 'financeiro' ? b : null; };
  function pairFinance() {
    // escolhe o financeiro que mais cobre o período do extrato escolhido (se o atual não cobre nada)
    const b = S.sources.bank.find(x => x.id === S.sel.bank); if (!b) return;
    if (b.origem === 'financeiro' && b.finance_source_id && S.sources.finance.some(f => f.id === b.finance_source_id)) {
      if (S.sel.finance !== b.finance_source_id) { S.sel.finance = b.finance_source_id; renderSaved('finance'); }
      return;
    }
    const cur = S.sources.finance.find(x => x.id === S.sel.finance);
    if (cur && cur.origem !== 'extrato' && casa(b, cur)) return;
    const best = S.sources.finance.filter(x => x.origem !== 'extrato' && casa(b, x))
      .sort((p, q) => overlap(b, q) - overlap(b, p))[0]
      || S.sources.finance.find(x => x.origem === 'extrato' && x.bank_upload_id === b.id);
    S.sel.finance = best?.id || ''; renderSaved('finance');      // v3.0.45: sem financeiro do mês, nada fica escolhido
  }
  let sourceSeq = 0;
  async function refreshSources(prefer) {
    const cid = S.cid, bank = S.bankId, seq = ++sourceSeq;
    const all = (await api('/api/v9/company/' + enc(cid) + '/imports?conta=' + enc(bank))).sources || {};
    if (seq !== sourceSeq || cid !== S.cid || bank !== S.bankId) return false;
    for (const kind of ['bank', 'finance']) {
      S.sources[kind] = (all[kind] || []).filter(x => x.bank_id === S.bankId || (kind === 'finance' && (x.bank_ids || []).includes(S.bankId)))
        .sort((a, b) => String(b.end || '').localeCompare(String(a.end || '')) || String(b.created_at).localeCompare(String(a.created_at)));
      // v3.0.45: vindo de "Contas do mês", vale exatamente o arquivo do mês (vazio = nada escolhido)
      const fixo = prefer && kind in prefer, list = S.sources[kind], keep = fixo ? prefer[kind] : S.sel[kind];
      S.sel[kind] = list.some(x => x.id === keep) ? keep : (fixo ? '' : (list[0] ? list[0].id : ''));
      renderSaved(kind);
    }
    // Ao abrir a conta, prioriza o extrato real mais recente.
    const primeira = !prefer && !S.paired;
    if (primeira) {
      S.paired = true;
      const par = S.sources.bank.find(b => b.origem !== 'financeiro' || S.sources.finance.some(f => f.id === b.finance_source_id));
      if (par && par.id !== S.sel.bank) { S.sel.bank = par.id; renderSaved('bank'); }
    }
    if (!prefer || !('finance' in prefer)) pairFinance();
    else if (!('bank' in prefer)) pairBank();          // importou um financeiro: o extrato tem de ser do mesmo mês
    return true;
  }
  const shortName = f => { const s = String(f || '').replace(/^[0-9a-f]{8}-/, ''); return s.length > 34 ? s.slice(0, 31) + '…' : s; };
  const periodLabel = x => x.start && x.end ? `${dateFull(x.start)} a ${dateFull(x.end)}` : 'período não informado';
  function renderSaved(kind) {
    const list = S.sources[kind], sel = part(kind, 'saved');
    sel.innerHTML = list.length ? list.map(x => `<option value="${esc(x.id)}">${esc(periodLabel(x))} · ${esc(x.count)} mov. · ${x.origem === 'financeiro' ? 'sem extrato (só financeiro)' : x.origem === 'extrato' ? 'sem financeiro (só extrato)' : esc(shortName(x.filename))}</option>`).join('') : '<option value="">Nenhum arquivo salvo nesta conta</option>';
    sel.value = S.sel[kind] || ''; sel.disabled = !list.length;
    if (!S.busy[kind]) renderSummary(kind);
    updateSoFin();                              // o link do modo só financeiro depende dos dois quadros
    const del = part(kind, 'del'); if (del) del.hidden = !S.sel[kind];
  }
  function renderSummary(kind) {
    const body = part(kind, 'body'), cur = S.sources[kind].find(x => x.id === S.sel[kind]);
    if (kind === 'bank') updateSoFin();
    if (!cur) { body.innerHTML = '<p class="muted small">Importe o arquivo do mês.</p>'; return; }
    const warn = (cur.warnings || []).filter(w => !/^Identificador GMX|^Gerente MAX: movimenta|^Sem extrato do banco/.test(w));
    const semExtrato = cur.origem === 'financeiro' ? '<span class="slot-tag">Sem extrato: movimentos do financeiro</span>' : '';
    // v3.0.68: relatório sem banco usado em várias contas
    const ids = cur.bank_ids && cur.bank_ids.length ? cur.bank_ids : [cur.bank_id];
    const nomeConta = id => { const b = (S.detail.banks || []).find(x => x.id === id); return b ? b.name + (b.account_number ? ' · ' + b.account_number : '') : 'conta removida'; };
    const contasFin = kind === 'finance' && cur.origem !== 'financeiro' && cur.origem !== 'extrato' && (S.detail.banks || []).length > 1
      ? `<div class="fin-contas"><span>${ids.length > 1 ? `Usado em ${ids.length} contas: ${ids.map(nomeConta).map(esc).join(', ')}` : 'Usado só nesta conta'}</span><button type="button" class="btn link" id="finContas">${ids.length > 1 ? 'Alterar contas' : 'Usar em várias contas'}</button></div>` : '';
    body.innerHTML = `${semExtrato}${contasFin}<dl class="facts"><div><dt>Período</dt><dd>${esc(periodLabel(cur))}</dd></div><div><dt>Movimentos</dt><dd>${esc(cur.count)}</dd></div><div><dt>Salvo em</dt><dd>${esc(dateFull(String(cur.created_at || '').slice(0, 10)))}</dd></div></dl>
      ${warn.length ? `<details class="more"><summary>${plur(warn.length, 'aviso', 'avisos')} do leitor</summary><ul class="alerts">${warn.map(w => `<li>${esc(w)}</li>`).join('')}</ul></details>` : ''}`;
    const fc = body.querySelector('#finContas'); if (fc) fc.onclick = () => escolherContasFin(cur);
  }
  /* v3.0.68 — um financeiro (sem banco no relatório) para várias contas */
  function escolherContasFin(cur) {
    let dlg = $('finContasDlg');
    if (!dlg) { dlg = document.createElement('dialog'); dlg.id = 'finContasDlg'; dlg.className = 'dialog'; document.body.appendChild(dlg); }
    const atuais = new Set(cur.bank_ids && cur.bank_ids.length ? cur.bank_ids : [cur.bank_id]);
    dlg.innerHTML = `<form method="dialog"><h2>Contas deste relatório financeiro</h2>
      <p class="small muted">Marque as contas bancárias de onde saem os pagamentos deste relatório. Ao conciliar cada conta, o Saldovera deixa nela só o que casar com o extrato dela; o que casou com o extrato de outra conta sai da lista, e o que não casou com nenhuma fica pendente.</p>
      <div class="fc-lista">${(S.detail.banks || []).map(b => `<label><input type="checkbox" value="${esc(b.id)}" ${atuais.has(b.id) ? 'checked' : ''}> <b>${esc(b.name)}</b> <small>${esc([b.branch, b.account_number].filter(Boolean).join(' · ') || 'sem número')}</small></label>`).join('')}</div>
      <label class="fc-conf"><input type="checkbox" id="fcConf"> Confirmo que este relatório traz pagamentos das contas marcadas.</label>
      <p class="err small" id="fcErr" hidden></p>
      <div class="dialog-actions"><button value="cancel" class="btn ghost">Cancelar</button><button type="button" class="btn primary" id="fcOk">Salvar</button></div></form>`;
    dlg.querySelector('#fcOk').onclick = async () => {
      const ids = [...dlg.querySelectorAll('.fc-lista input:checked')].map(i => i.value), err = dlg.querySelector('#fcErr');
      if (!ids.length) { err.textContent = 'Marque ao menos uma conta.'; err.hidden = false; return; }
      if (!dlg.querySelector('#fcConf').checked) { err.textContent = 'Confirme que o relatório traz pagamentos dessas contas.'; err.hidden = false; return; }
      try {
        await api('/api/v22/company/' + enc(S.cid) + '/financeiro/' + enc(cur.id) + '/contas', { method: 'POST', json: { bank_ids: ids, confirmed: true } });
        dlg.close(); await refreshSources(); autoRun(true);
      } catch (e) { err.textContent = e.message; err.hidden = false; }
    };
    dlg.showModal();
  }
  function wireSlot(kind) {
    const s = slot(kind), input = part(kind, 'file'), saved = part(kind, 'saved');
    // v3.0.45: o Diário de Títulos solto (ou escolhido) no quadro do extrato/financeiro é guardado como complemento,
    //   não lido como financeiro (antes dava "Layout ainda não conhecido")
    const go = async f => {
      if (kind !== 'fiscal' && /\.zip$/i.test(f.name)) return importarLote([f]);   // v3.0.69: zip abre na importação em lote
      if (kind !== 'fiscal' && /\.xlsx$/i.test(f.name)) {
        // v3.0.121: o Contas a Pagar/Receber do Omie (títulos em aberto) não é financeiro de baixas: vai para as Notas,
        //   onde identifica o fornecedor do boleto pelo valor e vencimento
        try {
          const fd = new FormData(); fd.append('file', f);
          const r = await api('/api/v4/company/' + enc(S.cid) + '/source-identify', { method: 'POST', body: fd });
          if (r.omie_titulos) {
            window.SVToast('Este é o Contas a Pagar/Receber do Omie (títulos em aberto, sem data de baixa). Ele entra em "Notas do sistema contábil" e identifica o fornecedor do boleto pelo valor e vencimento.');
            S.setupOpen = true; renderSetup();
            const alvo = slot('fiscal'); if (alvo) alvo.scrollIntoView({ behavior: 'smooth', block: 'center' });
            return previewFiscal('fiscal', f);
          }
        } catch (_) { /* sem identificação: segue a leitura normal do quadro */ }
      }
      if (/\.pdf$/i.test(f.name)) {
        try {
          const fd = new FormData(); fd.append('file', f);
          const r = await api('/api/v4/company/' + enc(S.cid) + '/source-identify', { method: 'POST', body: fd });
          if (r.kind === 'diario_titulos' && kind !== 'fiscal') return salvarDiario(f);
          if (r.kind === 'lanc_anteriores') return previewAnteriores(f);   // v3.0.122
        } catch (_) { /* sem identificação: segue a leitura normal do quadro */ }
      }
      return (kind === 'fiscal' ? (/\.zip$/i.test(f.name) ? previewFiscalLote : previewFiscal) : preview)(kind, f);
    };
    if (saved) saved.addEventListener('change', e => { S.sel[kind] = e.target.value; renderSummary(kind); if (kind === 'bank') pairFinance(); else pairBank(); autoRun(); });
    const del = part(kind, 'del'); if (del) del.addEventListener('click', () => excluirArquivo(kind));
    input.addEventListener('change', () => { if (input.files[0]) go(input.files[0]); input.value = ''; });
    s.addEventListener('dragover', e => { e.preventDefault(); if (!s.classList.contains('off')) s.classList.add('dragover'); });
    s.addEventListener('dragleave', () => s.classList.remove('dragover'));
    s.addEventListener('drop', e => { e.preventDefault(); s.classList.remove('dragover'); if (!s.classList.contains('off') && e.dataTransfer.files[0]) go(e.dataTransfer.files[0]); });
  }
  const busyBody = (kind, text) => { part(kind, 'body').innerHTML = `<div class="status-line"><span class="spinner" aria-hidden="true"></span>${esc(text)}</div>`; };
  const ACAO_ERRO = {
    fiscal: 'Confira se o PDF é o relatório completo do sistema contábil (Acompanhamento de Entradas, Saídas ou Serviços) e importe de novo. Se continuar, mande o arquivo ao suporte: nada foi gravado.',
    bank: 'Confira se o extrato é desta conta e deste período e importe de novo. Nada foi gravado.',
    finance: 'Confira se é o relatório financeiro desta conta e importe de novo. Nada foi gravado.' };
  function humanizarErro(kind, msg) {
    let resumo = String(msg || '').trim(), detalhe = '';
    const ex = resumo.search(/\.\s*Exemplo:|;\s*importa[çc][ãa]o bloqueada/i);
    if (ex > 0) { detalhe = resumo.slice(ex).replace(/^[.;]\s*/, '').replace(/^importa[çc][ãa]o bloqueada\.?\s*/i, ''); resumo = resumo.slice(0, ex); }
    const rot = /^(Relatório (?:fiscal|de serviços)|DARF|Extrato|Financeiro)\s*:\s*/i.exec(resumo);
    if (rot) resumo = resumo.slice(rot[0].length);
    resumo = resumo.charAt(0).toUpperCase() + resumo.slice(1);
    if (!/[.!?]$/.test(resumo)) resumo += '.';
    const bloqueada = /bloquead|não fecha|não bate|ambígu|nenhuma nota/i.test(msg);
    return { titulo: bloqueada ? 'Importação bloqueada para não gravar valor errado' : 'Não foi possível importar este arquivo',
             resumo, detalhe: detalhe.replace(/^Exemplo:\s*/i, 'Exemplo: '), acao: ACAO_ERRO[kind] || '' };
  }
  function failBody(kind, e, back, file) {
    // v2.0.2: a resposta diz se é falha de layout (dá para ensinar), arquivo com senha/corrompido ou erro interno
    const antigo = e.pode_ensinar === undefined && /não reconhecido|não homologad|sem leitor|layout|Formato aceito|não possui leitor/i.test(e.message);
    const ensinar = file && (kind === 'bank' || kind === 'finance') && (e.pode_ensinar || antigo) && window.SVEnsinar;
    // v3.0.1: título curto + o que fazer; o detalhe técnico (página, lançamento) fica recolhido
    const h = humanizarErro(kind, e.message || '');
    const titulo = e.titulo || (e.codigo === 'interno' ? 'Erro interno' : h.titulo);
    part(kind, 'body').innerHTML = `<div class="fail-box${ensinar ? ' pode' : ''}" role="alert"><span class="fail-ic" aria-hidden="true">!</span><div class="fail-tx">
      <b>${esc(titulo)}</b><p>${esc(h.resumo)}</p>
      ${ensinar ? '<p class="small muted">Mostre ao Saldovera onde estão as colunas neste mesmo arquivo. Ele confere saldo e totais antes de aceitar e guarda o modelo para os próximos meses.</p>' : h.acao ? `<p class="small fail-acao">${esc(h.acao)}</p>` : ''}
      ${h.detalhe ? `<details class="fail-det"><summary>Ver detalhes</summary><p class="small">${esc(h.detalhe)}</p></details>` : ''}</div></div>
      <div class="row-actions">${ensinar ? '<button type="button" class="btn brand small" data-act="ensinar">Ensinar a ler este arquivo</button>' : `<button type="button" class="btn primary small" data-act="outro">Escolher outro arquivo</button>`}
      ${ensinar ? '<button type="button" class="btn ghost small" data-act="ia" title="Usa a IA configurada em Agentes">Tentar com IA</button>' : ''}<button type="button" class="btn link muted-link" data-act="back">Voltar</button></div>`;
    part(kind, 'body').querySelector('[data-act=back]').onclick = () => { S.busy[kind] = false; back(); };
    const outro = part(kind, 'body').querySelector('[data-act=outro]');
    if (outro) outro.onclick = () => { S.busy[kind] = false; part(kind, 'file').click(); };
    const en = part(kind, 'body').querySelector('[data-act=ensinar]');
    if (en) en.onclick = () => window.SVEnsinar.abrir({ cid: S.cid, kind, file, api,
      aoConcluir: nome => { window.SVToast(`Modelo "${nome}" salvo. Lendo o arquivo…`); preview(kind, file); } });
    const ia = part(kind, 'body').querySelector('[data-act=ia]'); if (ia) ia.onclick = () => ensinarLayout(kind, file);
    S.busy[kind] = false;
  }
  async function ensinarLayout(kind, file) {
    const b = agDialog('Ensinar um layout novo', fala('leitor', 'pensando', `Estou olhando "${esc(file.name)}" para escrever a receita de leitura. Depois leio o arquivo inteiro e só aceito se o saldo fechar.`));
    try {
      const f = new FormData(); f.append('file', file); f.append('tipo', kind);
      const r = await api(AG() + '/layout/propor', { method: 'POST', body: f });
      if (!r.ok) { b.innerHTML = fala('leitor', 'alerta', `<p><b>Não consegui um layout que feche.</b></p><p class="small">${esc(r.erro)}</p>`) + (r.receita ? `<details><summary class="small">Receita tentada</summary><pre class="ag-pre">${esc(JSON.stringify(r.receita, null, 1))}</pre></details>` : ''); return; }
      const L = r.leitura, PROVA = { saldo_por_linha: 'saldo conferido linha a linha', saldo_final: 'saldo final confere', totais: 'totais conferem', sem_prova: 'SEM PROVA: confira com o original' };
      b.innerHTML = fala('leitor', L.prova === 'sem_prova' ? 'alerta' : 'pronto', `<p><b>${esc(r.receita.nome || 'Layout novo')}</b></p><p class="small">${plur(L.movimentos, 'movimento', 'movimentos')} · ${esc(dateFull(L.inicio))} a ${esc(dateFull(L.fim))}${L.conta ? ' · conta ' + esc(L.conta) : ''}${L.saldo_final ? ' · saldo final ' + money(L.saldo_final.replace(',', '.')) : ''} · <b>${esc(PROVA[L.prova] || L.prova)}</b></p>`)
        + `<div class="sf-scroll ag-rev"><table><thead><tr><th>Data</th><th>Histórico</th><th class="v">Valor</th></tr></thead><tbody>${L.amostra.map(x => `<tr><td>${esc(dateFull(x.data))}</td><td>${esc(x.descricao)}</td><td class="v num">${money(String(x.valor).replace('.', '').replace(',', '.'))}</td></tr>`).join('')}</tbody></table></div>
        <details><summary class="small">Receita (técnico)</summary><pre class="ag-pre">${esc(JSON.stringify(r.receita, null, 1))}</pre></details>
        <div class="row-actions"><button type="button" class="btn primary" id="lyOk">Aprovar layout e ler o arquivo</button><span class="small muted">O layout fica guardado neste computador e vale para os próximos meses, sem IA.</span></div>`;
      $('lyOk').onclick = async () => {
        try { await api('/api/v19/agentes/layout/salvar', { method: 'POST', json: { receita: r.receita } }); }
        catch (e) { window.SVToast(e.message, 'erro'); return; }
        $('agDialog').close(); window.SVToast('Layout aprovado. Lendo o arquivo…'); preview(kind, file);
      };
    } catch (e) { b.innerHTML = fala('leitor', 'alerta', `<p class="err">${esc(e.message)}</p>${/Agentes/.test(e.message) ? `<p><a class="btn ghost small" href="/agentes?c=${enc(S.cid)}">Abrir Agentes</a></p>` : ''}`); }
  }
  const ocupado = kind => S.busy[kind] === 'lendo' || S.busy[kind] === 'salvando';
  async function preview(kind, file) {
    if (ocupado(kind)) return; S.busy[kind] = 'lendo';      // prévia aberta é substituída pelo novo arquivo
    busyBody(kind, `Lendo "${file.name}"…`);
    try {
      let meta, count, sha = '';
      const f = new FormData(); f.append('file', file);
      if (kind === 'bank') { f.append('kind', 'bank'); f.append('bank_id', S.bankId); f.append('action', 'preview');
        const r = await api(C() + '/upload', { method: 'POST', body: f }); meta = r.metadata || {}; count = (r.rows || []).length; sha = r.sha256; meta._link = !!r.requires_bank_link; }
      else { const r = await api('/api/v7/company/' + enc(S.cid) + '/finance/inspect', { method: 'POST', body: f });
        if (r.metadata && r.metadata.multi_contas) {
          // v3.0.20: relatório com várias contas não cabe no quadro de uma conta: vai para a importação em lote
          S.busy[kind] = false; renderSummary(kind);
          window.SVToast('Este relatório traz várias contas: abrindo a importação de vários arquivos para você escolher a conta de cada uma.');
          return importarLote([file]);
        }
        if (!r.valid) { const e = new Error(r.reason || 'Leitura não homologada para este arquivo.'); if (r.codigo) { e.codigo = r.codigo; e.pode_ensinar = !!r.pode_ensinar; e.titulo = r.titulo; e.detectado = r.detectado; } throw e; }
        meta = r.metadata || {}; count = r.rows_count || 0; }
      renderPreview(kind, file, meta, count, sha);
    } catch (e) {
      // v3.0.71: arquivo de outro tipo — leva direto para o quadro certo (o leitor do outro tipo confere tudo de novo)
      if (e.codigo === 'tipo_errado' && (e.detectado === 'bank' || e.detectado === 'finance') && e.detectado !== kind && !file._trocado) {
        S.busy[kind] = false; renderSummary(kind); file._trocado = true;
        window.SVToast(`Este arquivo é ${e.detectado === 'bank' ? 'um extrato bancário' : 'um relatório financeiro'}: levei para o quadro ${e.detectado === 'bank' ? '"Extrato"' : '"Financeiro"'}.`);
        return preview(e.detectado, file);
      }
      failBody(kind, e, () => renderSummary(kind), file);
      if (e.codigo === 'tipo_errado' && /folha por centro de custo/i.test(e.message)) {
        part(kind, 'body').querySelector('.row-actions').insertAdjacentHTML('afterbegin', `<a class="btn primary small" href="/controladoria?c=${enc(S.cid)}#fontes">Abrir Controladoria › Fontes</a>`);
      }
      // cadastro com número errado: oferece corrigir pelo número que o extrato mostra
      const m = /o (?:PDF|extrato) identifica ([\w.\/-]+), mas o cadastro selecionado é ([\w.\/-]+)/.exec(e.message || '');
      const b = (S.detail.banks || []).find(x => x.id === S.bankId);
      if (kind === 'bank' && m && b) {
        const box = part(kind, 'body').querySelector('.row-actions');
        box.insertAdjacentHTML('afterbegin', `<button type="button" class="btn primary small" data-act="fix">Corrigir cadastro para ${esc(m[1])}</button>`);
        box.querySelector('[data-act=fix]').onclick = async () => {
          try {
            await api(M() + '/banks/' + enc(b.id), { method: 'POST', json: { name: b.name, compe: b.compe || '', branch: b.branch || '', account_number: m[1], dominio_code: b.dominio_code } });
            window.SVToast(`Cadastro corrigido para a conta ${m[1]}.`); S.detail = await api(C()); renderBankSelect(); renderSetup(); preview(kind, file);
          } catch (x) { window.SVToast(x.message, 'erro'); }
        };
      }
    }
  }
  function renderPreview(kind, file, meta, count, sha) {
    const net = kind === 'bank' ? meta.netMovement : (meta.liquido_movimento ?? meta.netMovement);
    const period = meta.start && meta.end ? `${dateFull(meta.start)} a ${dateFull(meta.end)}` : '—';
    const who = [meta.company_detected, meta.bank, meta.account || meta.account_printed].filter(Boolean).join(' · ');
    const warns = (meta.warnings || []).filter(w => !/^Identificador GMX|^Gerente MAX: movimenta/.test(w));
    const link = kind === 'bank' && meta._link;
    const okText = link ? `Conferi o extrato e autorizo gravar a conta ${meta.account || ''}${meta.branch ? ' (ag. ' + meta.branch + ')' : ''} no cadastro desta conta bancária.`
      : kind === 'bank' ? 'Conferi titular, conta e período no extrato original.' : 'Conferi banco, agência e conta no relatório e autorizo o vínculo com a conta selecionada.';
    // v3.0.90: relatório emitido por outra empresa do grupo (outro CNPJ): confirma uma vez e o Saldovera lembra
    const go = kind === 'finance' ? meta.cnpj_outro : null;
    // v3.0.95: extrato cujo titular (CNPJ/nome) não confere: aviso claro + confirmação; conta e agência já conferiram
    const tit = kind === 'bank' ? meta.titular_aviso : '';
    // v3.0.113: conta/agência/banco que não conferem também viram atenção + confirmação (o extrato já fechou pelos saldos)
    const titHtml = !tit ? '' : `<p class="link-note warn"><b>${meta.conta_aviso ? 'Atenção: a identificação da conta não confere.' : 'Titular não conferido automaticamente.'}</b> ${esc(tit)}. ${meta.conta_aviso ? 'O extrato foi lido e fecha pelos saldos impressos pelo banco; confira se é desta conta.' : 'Banco, agência e conta conferem com o cadastro.'}</p>
         <label class="check"><input type="checkbox" data-role="titular"> <span>Conferi o extrato original: ele é desta empresa e desta conta. Importar mesmo assim (fica registrado quem confirmou).</span></label>`;
    const grupoHtml = !go ? '' : go.outra_empresa
      ? `<p class="link-note warn">Este relatório foi emitido com o CNPJ de <b>${esc(go.outra_empresa)}</b> (${esc(go.cnpj)}), outra empresa cadastrada no Saldovera. Confira se é mesmo desta conta: o sistema financeiro costuma imprimir o CNPJ do grupo.</p>
         <label class="check"><input type="checkbox" data-role="grupo"> <span>Conferi: o relatório é desta conta. Importar nesta empresa mesmo assim (fica registrado quem confirmou).</span></label>`
      : go.aceito
      ? `<p class="link-note">Emitido por <b>${esc(go.nome || 'outra empresa')}</b> (CNPJ ${esc(go.cnpj)}), empresa do mesmo grupo já aceita nesta empresa.</p>`
      : `<p class="link-note warn">Este relatório foi emitido por <b>${esc(go.nome || 'outra empresa')}</b>, CNPJ <b>${esc(go.cnpj)}</b>, diferente do cadastro desta empresa.</p>
         <label class="check"><input type="checkbox" data-role="grupo"> <span>${esc(`É empresa do mesmo grupo e o relatório é desta conta. Aceitar o CNPJ ${go.cnpj} para esta empresa (vale para os próximos relatórios).`)}</span></label>`;
    const body = part(kind, 'body'); S.busy[kind] = 'previa';
    body.innerHTML = `<div class="preview"><h3>Prévia de "${esc(file.name)}" (ainda não salva)</h3>
      <dl class="facts"><div><dt>Período</dt><dd>${esc(period)}</dd></div><div><dt>Movimentos</dt><dd>${esc(count)}</dd></div><div><dt>Líquido</dt><dd class="num">${esc(money(net))}</dd></div></dl>
      ${who ? `<p class="small muted">${esc(who)}</p>` : ''}${warns.length ? `<ul class="alerts">${warns.map(w => `<li>${esc(w)}</li>`).join('')}</ul>` : ''}
      ${link ? `<p class="link-note">A conta bancária foi cadastrada sem número. O extrato identifica a conta <b>${esc(meta.account || '')}</b>${meta.branch ? `, agência <b>${esc(meta.branch)}</b>` : ''}: ao salvar, esse número fica gravado no cadastro.</p>` : ''}
      ${grupoHtml}${titHtml}
      <label class="check"><input type="checkbox" data-role="ok"> <span>${esc(okText)}</span></label>
      <div class="row-actions"><button type="button" class="btn primary" data-act="save" disabled>Salvar ${kind === 'bank' ? 'extrato' : 'financeiro'}</button><button type="button" class="btn ghost" data-act="cancel">Descartar prévia</button></div></div>`;
    const ok = body.querySelector('[data-role=ok]'), save = body.querySelector('[data-act=save]'), okg = body.querySelector('[data-role=grupo]'),
      okt = body.querySelector('[data-role=titular]'), outraEmp = !!(go && go.outra_empresa);
    ok.onchange = () => { save.disabled = !ok.checked || (okg && !okg.checked) || (okt && !okt.checked); };
    if (okg) okg.onchange = ok.onchange;
    if (okt) okt.onchange = ok.onchange;
    body.querySelector('[data-act=cancel]').onclick = () => { S.busy[kind] = false; renderSummary(kind); };
    save.onclick = async () => {
      if (save.disabled) return; save.disabled = true; ok.disabled = true;
      S.busy[kind] = 'salvando'; busyBody(kind, 'Salvando…');
      try {
        const f = new FormData(); f.append('file', file); let r, newId;
        if (kind === 'bank') {
          if (link) {   // grava o número da conta a partir do extrato conferido (rota de vínculo existente)
            const lf = new FormData(); lf.append('file', file); lf.append('confirmed_link', 'true'); lf.append('confirmed_hash', sha);
            if (okt && okt.checked) lf.append('confirmar_titular', 'true');
            await api(C() + '/banks/' + enc(S.bankId) + '/link-statement', { method: 'POST', body: lf });
            S.detail = await api(C()); renderBankSelect(); renderSetup();
          }
          f.append('kind', 'bank'); f.append('bank_id', S.bankId); f.append('confirmed_hash', sha); if (okt && okt.checked) f.append('confirmar_titular', 'true');
          r = await api(C() + '/upload', { method: 'POST', body: f }); newId = r.upload_id; }
        else { f.append('confirm_company', 'true'); f.append('bank_id', S.bankId); f.append('confirm_bank_link', 'true');
          if (go && !go.aceito && okg && okg.checked) f.append(outraEmp ? 'confirmar_divergencia' : 'aceitar_cnpj_grupo', outraEmp ? 'true' : go.cnpj);
          r = await postFinanceiro(f, file.name); newId = r.source_id; }
        S.busy[kind] = false; await refreshSources({ [kind]: newId });
        window.SVToast(r.duplicate ? 'Este arquivo já estava salvo. Ele foi selecionado.' : (kind === 'bank' ? 'Extrato salvo.' : 'Financeiro salvo.'));
        autoRun();
      } catch (e) { failBody(kind, e, () => renderSummary(kind)); window.SVToast(e.message, 'erro'); }
    };
  }
  /* v3.0.100: conta, banco, agência ou CNPJ que não conferem (ou capa sem conta) pedem confirmação do operador em vez de
     recusar o arquivo; o relatório continua tendo de fechar linha a linha e no saldo final */
  async function postFinanceiro(f, nome) {
    const url = '/api/v4/company/' + enc(S.cid) + '/sources/finance';
    try { return await api(url, { method: 'POST', body: f }); }
    catch (e) {
      const msg = String(e.message || '');
      if (!msg.startsWith('CONFIRMAR: ') || f.has('confirmar_divergencia')) throw e;
      if (!(await SVConfirma(`"${nome}"\n\n${msg.slice(11)}\n\nO relatório fecha linha a linha e no saldo final. Importar nesta conta mesmo assim? (fica registrado quem confirmou)`))) throw new Error('Importação não confirmada: nada foi gravado.');
      f.append('confirmar_divergencia', 'true');
      return await api(url, { method: 'POST', body: f });
    }
  }
  function renderFiscal() {
    if (S.busy.fiscal) return;
    const body = part('fiscal', 'body'), list = (S.cfg && S.cfg.fiscal) || [];
    // v3.0.1: notas de serviço (prestados = clientes, tomados = fornecedores) ao lado das de mercadorias
    const ultimo = (t, rel) => list.find(x => x.tipo === t && (x.relatorio || 'mercadorias') === rel);
    const row = (t, label, papel, rel = 'mercadorias') => { const x = ultimo(t, rel); return `<div class="fiscal-row"><span class="tag ${x ? 'ok' : 'warn'}">${label}</span><span>${x
      ? `${esc(dateFull(x.start))} a ${esc(dateFull(x.end))} · ${esc(x.count)} notas · ${esc(x.parties)} ${papel}`
      : `<span class="muted">não importado: ${papel} não serão reconhecidos</span>`}</span></div>`; };
    const tem = rel => list.some(x => x.relatorio === rel);
    const so = t => tem(t === 'saidas' ? 'servicos_prestados' : 'servicos_tomados') && !ultimo(t, 'mercadorias');
    // v3.0.118: relatórios de mais de um estabelecimento (zip da matriz e das filiais): uma linha por CNPJ e tipo
    const ests = [...new Set(list.map(x => x.cnpj || ''))].filter(Boolean);
    if (ests.length > 1) {
      const est = c => { const d = String(c).replace(/\D/g, ''); return d.slice(8, 12) === '0001' ? 'Matriz' : 'Filial ' + d.slice(8, 12); };
      body.innerHTML = anterioresRows() + omieRows(list) + ests.sort().map(c => ['saidas', 'entradas'].map(t => { const x = list.find(y => y.cnpj === c && y.tipo === t && y.relatorio !== 'omie_titulos'); return x
        ? `<div class="fiscal-row"><span class="tag ok">${est(c)} · ${t === 'saidas' ? 'Saídas' : 'Entradas'}</span><span>${esc(dateFull(x.start))} a ${esc(dateFull(x.end))} · ${esc(x.count)} notas · ${esc(x.parties)} ${t === 'saidas' ? 'clientes' : 'fornecedores'}</span></div>` : ''; }).join('')).join('');
      wireAnteriores(body); return;
    }
    body.innerHTML = (so('saidas') ? '' : row('saidas', 'Saídas', 'clientes')) + (so('entradas') ? '' : row('entradas', 'Entradas', 'fornecedores'))
      + (tem('servicos_prestados') ? row('saidas', 'Serviços prestados', 'clientes', 'servicos_prestados') : '')
      + (tem('servicos_tomados') ? row('entradas', 'Serviços tomados', 'fornecedores', 'servicos_tomados') : '')
      + omieRows(list) + anterioresRows();
    wireAnteriores(body);
  }
  // v3.0.122: Lançamentos do sistema contábil de um período que será refeito — dão a natureza; o extrato manda no valor
  function anterioresRows() {
    const L = (S.cfg && S.cfg.anteriores) || [];
    return L.map(x => `<div class="fiscal-row"><span class="tag ok">Lançamentos anteriores</span><span>${esc(dateFull(x.start))} a ${esc(dateFull(x.end))} · ${esc(x.count)} lançamentos do sistema contábil · dão a natureza (conta e histórico) a cada movimento do extrato com o mesmo valor e data <button type="button" class="btn ghost small" data-del-anterior="${esc(x.id)}">Excluir</button></span></div>`).join('');
  }
  function wireAnteriores(body) {
    body.querySelectorAll('[data-del-anterior]').forEach(b => b.onclick = async () => {
      if (!(await SVConfirma('Excluir estes lançamentos anteriores? As sugestões deixam de usá-los (nada é apagado no sistema contábil).'))) return;
      try { await api('/api/v3122/company/' + enc(S.cid) + '/lancamentos-anteriores/' + enc(b.dataset.delAnterior), { method: 'DELETE' }); window.SVToast('Lançamentos anteriores excluídos.'); await reloadAll(); }
      catch (e) { window.SVToast(e.message, 'erro'); }
    });
  }
  async function previewAnteriores(file) {
    if (ocupado('fiscal')) return; S.busy.fiscal = 'lendo';
    S.setupOpen = true; renderSetup();
    const alvo = slot('fiscal'); if (alvo) alvo.scrollIntoView({ behavior: 'smooth', block: 'center' });
    busyBody('fiscal', `Lendo "${file.name}" (Lançamentos do sistema contábil) e conferindo os totais impressos…`);
    try {
      const f = new FormData(); f.append('file', file);
      const r = await api('/api/v3122/company/' + enc(S.cid) + '/lancamentos-anteriores', { method: 'POST', body: f });
      const m = r.metadata || {}, body = part('fiscal', 'body'); S.busy.fiscal = 'previa';
      body.innerHTML = `<div class="preview"><h3>Lançamentos anteriores do sistema contábil: prévia (ainda não salva)</h3>
        <dl class="facts"><div><dt>Período</dt><dd>${esc(dateFull(m.start))} a ${esc(dateFull(m.end))}</dd></div><div><dt>Lançamentos</dt><dd>${esc(m.count)}</dd></div><div><dt>Débitos = créditos</dt><dd class="num">${esc(money(m.total_debitos))}</dd></div></dl>
        <p class="small muted">Conferido com os totais impressos. Para cada movimento do extrato, o lançamento antigo da mesma conta do banco, com o mesmo valor e data (até 3 dias), dá a conta e o histórico. O valor, a data e a quantidade vêm sempre do extrato; cada lançamento antigo serve a um só movimento (duplicados antigos não se repetem); transferência entre contas próprias vai pela conta transitória e zera. Nada é aprovado sozinho.</p>
        ${(m.warnings || []).map(w => `<p class="small warn">${esc(w)}</p>`).join('')}
        <label class="check"><input type="checkbox" data-role="ok"> <span>Conferi empresa, período e totais.</span></label>
        <div class="row-actions"><button type="button" class="btn primary" data-act="save" disabled>Usar como fonte</button><button type="button" class="btn ghost" data-act="cancel">Descartar prévia</button></div></div>`;
      const ok = body.querySelector('[data-role=ok]'), save = body.querySelector('[data-act=save]');
      ok.onchange = () => { save.disabled = !ok.checked; };
      body.querySelector('[data-act=cancel]').onclick = () => { S.busy.fiscal = false; renderFiscal(); };
      save.onclick = async () => {
        if (save.disabled) return; save.disabled = true; S.busy.fiscal = 'salvando'; busyBody('fiscal', 'Salvando…');
        try { const f2 = new FormData(); f2.append('file', file); f2.append('salvar', '1');
              const s2 = await api('/api/v3122/company/' + enc(S.cid) + '/lancamentos-anteriores', { method: 'POST', body: f2 });
              S.busy.fiscal = false; window.SVToast(s2.duplicate ? 'Estes lançamentos já estavam salvos.' : 'Lançamentos anteriores salvos: as sugestões passam a usar a natureza deles.'); await reloadAll(); }
        catch (e) { failBody('fiscal', e, renderFiscal); window.SVToast(e.message, 'erro'); }
      };
    } catch (e) { failBody('fiscal', e, renderFiscal); }
  }
  // v3.0.119: títulos em aberto do Omie (Contas a Pagar/Receber) — identificam quem recebeu o boleto pelo valor e vencimento
  function omieRows(list) {
    return ['entradas', 'saidas'].map(t => { const x = list.find(y => y.tipo === t && y.relatorio === 'omie_titulos'); return x
      ? `<div class="fiscal-row"><span class="tag ok">Omie · ${t === 'entradas' ? 'A pagar' : 'A receber'}</span><span>vencimentos ${esc(dateFull(x.start))} a ${esc(dateFull(x.end))} · ${esc(x.count)} títulos em aberto · ${esc(x.parties)} ${t === 'entradas' ? 'fornecedores' : 'clientes'}</span></div>` : ''; }).join('');
  }
  // v3.0.118: .zip com os Acompanhamentos da matriz e das filiais — prévia de cada relatório, depois salva tudo de uma vez
  async function previewFiscalLote(kind, file) {
    if (ocupado('fiscal')) return; S.busy.fiscal = 'lendo';
    busyBody('fiscal', `Lendo os relatórios de "${file.name}" e conferindo cada um com os totais impressos… Relatórios grandes podem levar alguns minutos.`);
    try {
      const f = new FormData(); f.append('file', file);
      const r = await api(M() + '/fiscal/lote/inspect', { method: 'POST', body: f });
      const ok = r.itens.filter(i => i.ok), ruins = r.itens.filter(i => !i.ok);
      const body = part('fiscal', 'body'); S.busy.fiscal = 'previa';
      body.innerHTML = `<div class="preview"><h3>${esc(r.itens.length)} ${plw(r.itens.length, 'relatório', 'relatórios')} no .zip: prévia (ainda não salva)</h3>
        <div class="tbl-wrap"><table class="tbl small"><thead><tr><th>Relatório</th><th>Estabelecimento</th><th>Tipo</th><th>Período</th><th class="num">Notas</th><th class="num">Total</th><th>Vai para</th></tr></thead><tbody>
        ${r.itens.map(i => i.ok ? `<tr><td>${esc(i.arquivo)}</td><td>${esc(i.estabelecimento)}<br><span class="muted">${esc(i.cnpj)}</span></td><td>${i.tipo === 'saidas' ? 'Saídas' : 'Entradas'}</td>
          <td>${esc(dateFull(i.start))} a ${esc(dateFull(i.end))}</td><td class="num">${esc(i.count)}</td><td class="num">${esc(money(i.total_geral))}</td>
          <td>${esc(i.destino_nome)}${i.destino_obs ? `<br><span class="muted">${esc(i.destino_obs)}</span>` : ''}</td></tr>`
          : `<tr><td>${esc(i.arquivo)}</td><td colspan="6" class="bad">Não importado: ${esc(i.erro)}</td></tr>`).join('')}
        </tbody></table></div>
        <p class="small muted">Cada relatório fecha com o Total Geral e os subtotais impressos. As notas identificam fornecedores e clientes na conciliação e o lançamento cita a nota (NF nº) quando o valor bate. Nada é lançado nem baixado.</p>
        <label class="check"><input type="checkbox" data-role="ok"> <span>Conferi os estabelecimentos, períodos e totais.</span></label>
        <div class="row-actions"><button type="button" class="btn primary" data-act="save" disabled>Salvar ${esc(ok.length)} ${plw(ok.length, 'relatório', 'relatórios')}</button><button type="button" class="btn ghost" data-act="cancel">Descartar prévia</button></div></div>`;
      const chk = body.querySelector('[data-role=ok]'), save = body.querySelector('[data-act=save]');
      chk.onchange = () => { save.disabled = !chk.checked || !ok.length; };
      body.querySelector('[data-act=cancel]').onclick = () => { S.busy.fiscal = false; renderFiscal(); };
      save.onclick = async () => {
        if (save.disabled) return; save.disabled = true; S.busy.fiscal = 'salvando'; busyBody('fiscal', 'Salvando notas…');
        try { const f2 = new FormData(); f2.append('file', file); f2.append('confirmed_hash', r.sha256);
              const s = await api(M() + '/fiscal/lote/save', { method: 'POST', body: f2 });
              const novos = s.itens.filter(i => i.salvo && !i.duplicado).length, dup = s.itens.filter(i => i.duplicado).length;
              S.busy.fiscal = false; window.SVToast(`${novos} ${plw(novos, 'relatório salvo', 'relatórios salvos')}` + (dup ? `, ${dup} ${plw(dup, 'já estava salvo', 'já estavam salvos')}` : '') + (ruins.length ? `; ${ruins.length} ${plw(ruins.length, 'não lido', 'não lidos')}` : '') + '.'); await reloadAll(); }
        catch (e) { failBody('fiscal', e, renderFiscal); window.SVToast(e.message, 'erro'); }
      };
    } catch (e) { failBody('fiscal', e, renderFiscal); }
  }
  async function previewFiscal(kind, file) {
    if (ocupado('fiscal')) return; S.busy.fiscal = 'lendo';
    const grande = file.size > 15 * 1024 * 1024;
    busyBody('fiscal', `Lendo "${file.name}" e conferindo os totais impressos…` + (grande ? ` Arquivo grande (${Math.round(file.size / 1048576)} MB): pode levar de 2 a 4 minutos. Pode continuar usando as outras telas.` : ''));
    try {
      const f = new FormData(); f.append('file', file);
      const r = await api(M() + '/fiscal/inspect', { method: 'POST', body: f });
      const m = r.metadata || {}, label = m.relatorio === 'omie_titulos' ? (r.tipo === 'saidas' ? 'Omie · Contas a Receber em aberto (clientes)' : 'Omie · Contas a Pagar em aberto (fornecedores)') : m.relatorio === 'servicos_prestados' ? 'Serviços prestados (clientes)' : m.relatorio === 'servicos_tomados' ? 'Serviços tomados (fornecedores)' : r.tipo === 'saidas' ? 'Saídas (clientes)' : 'Entradas (fornecedores)';
      const body = part('fiscal', 'body'); S.busy.fiscal = 'previa';
      body.innerHTML = `<div class="preview"><h3>${label}: prévia (ainda não salva)</h3>
        ${m.relatorio === 'omie_titulos' ? `<dl class="facts"><div><dt>Vencimentos</dt><dd>${esc(dateFull(m.start))} a ${esc(dateFull(m.end))}</dd></div><div><dt>Títulos em aberto</dt><dd>${esc(m.count)}</dd></div><div><dt>Total em aberto</dt><dd class="num">${esc(money(m.total_geral))}</dd></div></dl>
        <p class="small muted">${esc(m.parties)} ${r.tipo === 'saidas' ? 'clientes' : 'fornecedores'} · CNPJ ${esc(m.cnpj)} · a soma dos títulos confere com o total da planilha. Os títulos não comprovam pagamento: servem para achar o fornecedor do boleto pelo valor e vencimento (até 5 dias).</p>
        <label class="check"><input type="checkbox" data-role="ok"> <span>Conferi empresa e total no Omie.</span></label>`
        : `<dl class="facts"><div><dt>Período</dt><dd>${esc(dateFull(m.start))} a ${esc(dateFull(m.end))}</dd></div><div><dt>Notas</dt><dd>${esc(m.count)}</dd></div><div><dt>Total geral</dt><dd class="num">${esc(money(m.total_geral))}</dd></div></dl>
        <p class="small muted">${esc(m.parties)} ${r.tipo === 'saidas' ? 'clientes' : 'fornecedores'} · a soma das notas confere com o total impresso e com ${esc(m.blocos_conferidos)} subtotais.</p>
        <label class="check"><input type="checkbox" data-role="ok"> <span>Conferi empresa, período e total no relatório do sistema contábil.</span></label>`}
        <div class="row-actions"><button type="button" class="btn primary" data-act="save" disabled>${m.relatorio === 'omie_titulos' ? 'Salvar títulos' : 'Salvar notas'}</button><button type="button" class="btn ghost" data-act="cancel">Descartar prévia</button></div></div>`;
      const ok = body.querySelector('[data-role=ok]'), save = body.querySelector('[data-act=save]');
      ok.onchange = () => { save.disabled = !ok.checked; };
      body.querySelector('[data-act=cancel]').onclick = () => { S.busy.fiscal = false; renderFiscal(); };
      save.onclick = async () => {
        if (save.disabled) return; save.disabled = true; S.busy.fiscal = 'salvando'; busyBody('fiscal', 'Salvando notas…');
        try { const f2 = new FormData(); f2.append('file', file); f2.append('confirmed_hash', r.sha256); const s = await api(M() + '/fiscal/save', { method: 'POST', body: f2 });
              S.busy.fiscal = false; window.SVToast(s.duplicate ? 'Este relatório já estava salvo.' : 'Notas salvas.'); await reloadAll(); }
        catch (e) { failBody('fiscal', e, renderFiscal); window.SVToast(e.message, 'erro'); }
      };
    } catch (e) { failBody('fiscal', e, renderFiscal); }
  }

  /* ---------------- v1.9.4 — excluir extrato ou financeiro importado ---------------- */
  async function excluirArquivo(kind) {
    const id = S.sel[kind]; if (!id) return;
    const cur = S.sources[kind].find(x => x.id === id) || {};
    const tipo = kind === 'bank' ? 'extrato' : 'financeiro';
    const base = '/api/v18/company/' + enc(S.cid) + '/arquivos/' + tipo + '/' + enc(id);
    let imp;
    try { imp = await api(base + '/impacto'); } catch (e) { window.SVToast(e.message, 'erro'); return; }
    const nome = imp.virtual ? 'o modo só financeiro' : tipo === 'extrato' ? 'o extrato' : 'o relatório financeiro';
    $('delTitle').textContent = `Excluir ${nome} de ${imp.periodo}?`;
    const itens = [`<li><b>${esc(imp.movimentos)}</b> ${plw(imp.movimentos, 'movimento sai', 'movimentos saem')} da Conciliação.</li>`];
    if (imp.aprovados) itens.push(`<li><b>${esc(imp.aprovados)}</b> ${plw(imp.aprovados, 'lançamento aprovado sai', 'lançamentos aprovados saem')} do arquivo do sistema contábil. Se você já importou esse arquivo no sistema contábil, os lançamentos continuam lá.</li>`);
    if (imp.respostas_cliente) itens.push(`<li><b>${esc(imp.respostas_cliente)}</b> ${plw(imp.respostas_cliente, 'resposta do cliente ligada a este extrato também sai', 'respostas do cliente ligadas a este extrato também saem')}.</li>`);
    if (imp.modo_so_financeiro && imp.modo_so_financeiro.length) itens.push(`<li>O <b>modo só financeiro</b> feito com este relatório também sai.</li>`);
    if (!imp.virtual) itens.push('<li>O arquivo original continua guardado na pasta da empresa: dá para importar de novo depois.</li>');
    $('delInfo').innerHTML = `<p class="del-file">${esc(imp.virtual ? 'Sem extrato · saldos informados por você' : imp.arquivo)}</p><ul class="del-list">${itens.join('')}</ul>
      ${tipo === 'extrato' && !imp.virtual ? '<p class="small muted">Depois de excluir, use "Não tenho o extrato: usar só o financeiro" para trabalhar só com o financeiro.</p>' : ''}`;
    $('delOk').textContent = imp.virtual ? 'Excluir modo só financeiro' : tipo === 'extrato' ? 'Excluir extrato' : 'Excluir financeiro';
    $('delErr').hidden = true;
    const d = $('delDialog');
    $('delForm').onsubmit = async e => {
      if (e.submitter && e.submitter.value === 'cancel') return;
      e.preventDefault(); $('delOk').disabled = true;
      try {
        await api(base + '/excluir', { method: 'POST', json: { confirmado: true } });
        d.close('ok');
        S.sel[kind] = ''; S.review = null; S.motor = null;
        await refreshSources();
        window.SVToast(`${imp.virtual ? 'Modo só financeiro' : tipo === 'extrato' ? 'Extrato' : 'Relatório financeiro'} de ${imp.periodo} excluído.` + (tipo === 'extrato' && !imp.virtual && !S.sources.bank.length ? ' Agora você pode usar só o financeiro.' : ''));
        autoRun();
      } catch (x) { $('delErr').textContent = x.message; $('delErr').hidden = false; }
      finally { $('delOk').disabled = false; }
    };
    d.showModal();
  }

  /* ---------------- modo só financeiro (v1.9.2) ---------------- */
  function updateSoFin() {
    const b = $('btnSoFin'), fin = S.sources.finance.find(x => x.id === S.sel.finance), v = virtual();
    const ext = S.sources.bank.find(x => x.id === S.sel.bank && x.origem !== 'financeiro'), se = $('btnSoExt');
    se.hidden = !ext || fin?.origem === 'extrato';
    $('soExtAtivo').hidden = fin?.origem !== 'extrato';
    b.hidden = !(v || (fin && fin.origem !== 'extrato'));
    b.textContent = v ? 'Editar saldos do modo só financeiro' : 'Não tenho o extrato: usar só o financeiro';
  }
  const numBR = v => { const n = toNum(v); return n === null ? '' : BRL.format(n); };
  function openSoFin() {
    const v = virtual(), fin = S.sources.finance.find(x => x.id === (v ? v.finance_source_id : S.sel.finance));
    if (!fin) { window.SVToast('Escolha primeiro o relatório financeiro do mês.', 'erro'); return; }
    $('sfFin').innerHTML = `Financeiro: <b>${esc(periodLabel(fin))}</b> · ${esc(fin.count)} movimentos`;
    $('sfSaldo').value = v && v.saldo_final ? numBR(v.saldo_final.valor) : '';
    $('sfData').value = (v && v.saldo_final && v.saldo_final.data) || fin.end || '';
    $('sfIni').value = S.conf && v && S.conf.saldo_inicial_origem === 'informado' ? numBR(S.conf.saldo_inicial) : '';
    $('sfErr').hidden = true;
    const d = $('sfDialog');
    $('sfForm').onsubmit = async e => {
      if (e.submitter && e.submitter.value === 'cancel') return;
      e.preventDefault();
      const saldo = $('sfSaldo').value.trim();
      if (saldo && toNum(saldo) === null) { $('sfErr').textContent = 'O saldo final precisa ser um valor, por exemplo 12.345,67 (ou deixe em branco).'; $('sfErr').hidden = false; return; }
      const ini = $('sfIni').value.trim();
      if (ini && toNum(ini) === null) { $('sfErr').textContent = 'O saldo inicial precisa ser um valor, por exemplo 10.000,00.'; $('sfErr').hidden = false; return; }
      $('sfOk').disabled = true;
      try {
        const r = await api('/api/v17/company/' + enc(S.cid) + '/financeiro-unico', { method: 'POST', json: { finance_source_id: fin.id, saldo_final: { valor: saldo, data: saldo ? $('sfData').value : '' }, saldo_inicial: ini } });
        d.close('ok'); await refreshSources({ bank: r.upload_id, finance: fin.id });
        window.SVToast(saldo ? 'Modo só financeiro ativado para este mês. Nada foi aprovado.' : 'Modo só financeiro ativado sem saldo do banco: os lançamentos saem, sem a conferência de saldo. Nada foi aprovado.'); autoRun();
      } catch (x) { $('sfErr').textContent = x.message; $('sfErr').hidden = false; }
      finally { $('sfOk').disabled = false; }
    };
    d.showModal(); setTimeout(() => $('sfSaldo').focus(), 30);
  }
  $('btnSoFin').addEventListener('click', openSoFin);
  $('btnSoExt').addEventListener('click', async e => {
    const botao = e.currentTarget, cid = S.cid, conta = S.bankId, bid = S.sel.bank;
    if (!bid || botao.disabled) return;
    botao.disabled = true;
    try {
      const r = await api('/api/v17/company/' + enc(cid) + '/so-extrato', { method: 'POST', json: { bank_upload_id: bid } });
      if (cid !== S.cid || conta !== S.bankId || bid !== S.sel.bank) return;
      if (await refreshSources({ bank: bid, finance: r.finance_source_id })) {
        window.SVToast(`Modo só extrato ativado: ${plur(r.linhas, 'movimento', 'movimentos')} para revisar.`);
        autoRun();
      }
    } catch (e) { window.SVToast(e.message, 'erro'); }
    finally { botao.disabled = false; }
  });

  /* ---------------- conciliação + lançamentos ---------------- */
  let runSeq = 0;
  // v3.0.47: soMotor = depois de aprovar/reabrir, só os lançamentos mudam; o confronto extrato × financeiro e a conferência
  //   de saldo são os mesmos e não são baixados de novo (no modo online isso era a maior parte da espera)
  async function autoRun(keepTab, soMotor) {
    const seq = ++runSeq;
    if (!S.sel.bank || !S.sel.finance) {
      S.review = S.motor = null;
      hideResults(); $('empty').hidden = !S.cid || !(S.detail && S.detail.plan && (S.detail.banks || []).length);
      $('empty').textContent = !S.sel.bank && !S.sel.finance ? 'Importe o extrato e o relatório financeiro do mesmo mês para ver o fechamento e os lançamentos.'
        : !S.sel.bank ? `Falta o extrato bancário${mesDe(S.sources.finance.find(x => x.id === S.sel.finance)) ? ' de ' + mesNome(mesDe(S.sources.finance.find(x => x.id === S.sel.finance))) : ''} desta conta. Importe o extrato do mês ou use o modo só financeiro. Nada do mês anterior aparece aqui; só as regras e contas guardadas valem para o mês novo.`
        : `Falta o relatório financeiro${mesDe(S.sources.bank.find(x => x.id === S.sel.bank)) ? ' de ' + mesNome(mesDe(S.sources.bank.find(x => x.id === S.sel.bank))) : ''} desta conta. Para gerar os lançamentos com os movimentos já importados, clique em “Usar só o extrato”.`;
      return;
    }
    if (!S.review) { $('empty').hidden = false; $('empty').innerHTML = '<span class="status-line center"><span class="spinner"></span>Conciliando…</span>'; }
    try {
      const v = virtual();
      if (v && v.finance_source_id && S.sel.finance !== v.finance_source_id) { S.sel.finance = v.finance_source_id; renderSaved('finance'); }
      const q = `bank_upload_id=${enc(S.sel.bank)}&finance_source_id=${enc(S.sel.finance)}`;
      let r, conf = null;
      if (S.q !== q) {
        S.review = S.motor = null;
        S.draft = {};
        S.editing = null;
        hideResults();
        $('empty').hidden = false;
        $('empty').innerHTML = '<span class="status-line center"><span class="spinner"></span>Preparando lançamentos…</span>';
      }
      if (soMotor && S.review && S.q === q && S.cfg) {
        let m = null, merr = '';
        try { m = await api(M() + '/lancamentos?' + q); } catch (e) { merr = e.message; }
        if (seq !== runSeq) return;
        if (m) {
          Object.assign(S, { motor: m, motorErr: merr });
          S.lpicked.clear();
          for (const it of m.items) for (const ln of it.lines || []) { if (ln.debit_name) S.accNames[ln.debit] = ln.debit_name; if (ln.credit_name) S.accNames[ln.credit] = ln.credit_name; }
          renderClosing(); renderTabs(); renderPanel();
          atualizarResumoConta(S.bankId, S.ct, true);
          return;
        }
      }
      const soExtrato = S.sources.finance.some(f => f.id === S.sel.finance && f.origem === 'extrato');
      if (soExtrato) {
        const b = S.sources.bank.find(x => x.id === S.sel.bank);
        r = { soExtrato: true, bank_upload_id: b.id, finance_source_id: S.sel.finance, count_bank: b.count,
          only_bank: [], only_finance: [], groups: [], residual: [], ambiguous: [],
          sources: { banks: [{ id: b.id, metadata: b }], financial: [] } };
      }
      if (v) {   // sem confronto com banco: a prova é a conferência de saldo
        conf = await api('/api/v17/company/' + enc(S.cid) + '/financeiro-unico/' + enc(v.id));
        r = { virtual: true, bank_upload_id: v.id, finance_source_id: v.finance_source_id, count_bank: v.count, only_bank: [], only_finance: [], groups: [], residual: [], ambiguous: [],
              sources: { banks: [{ id: v.id, metadata: { start: v.start, end: v.end } }], financial: [] } };
      }
      // v3.0.47: confronto e lançamentos em paralelo (antes um esperava o outro)
      let m = null, merr = '';
      const pm = S.cfg ? api(M() + '/lancamentos?' + q).catch(e => { merr = e.message; return null; }) : Promise.resolve(null);
      if (!v && !soExtrato) r = await api(`/api/v10/company/${enc(S.cid)}/review?${q}`);
      m = await pm;
      if (seq !== runSeq) return;
      Object.assign(S, { review: r, motor: m, motorErr: merr, q, conf });
      S.lpicked.clear();
      for (const it of (m ? m.items : [])) for (const ln of it.lines || []) { if (ln.debit_name) S.accNames[ln.debit] = ln.debit_name; if (ln.credit_name) S.accNames[ln.credit] = ln.credit_name; }
      $('empty').hidden = true;
      if (!keepTab) S.tab = m ? 'lanc' : 'pend';
      renderClosing(); renderTabs(); renderPanel();
      atualizarResumoConta(S.bankId, S.ct, true);
    } catch (e) { if (seq !== runSeq) return; hideResults(); $('empty').hidden = false; $('empty').textContent = e.message; }
  }
  function hideResults() { $('closing').hidden = true; $('work').hidden = true; }
  function derived() {
    const r = S.review;
    const gB = new Set([...(r.groups || []).map(g => g.bank_row), ...(r.residual || []).flatMap(x => x.bank_rows)]);
    const gF = new Set([...(r.groups || []).flatMap(g => g.finance_rows || []), ...(r.residual || []).flatMap(x => x.finance_rows)]);
    return { onlyBank: (r.only_bank || []).filter(x => !gB.has(x.row)), onlyFin: (r.only_finance || []).filter(x => !gF.has(x.row)) };
  }
  const SF_TXT = { ok: 'Fecha com o banco.', centavos: 'Diferença só de centavos.', divergente: 'Não fecha com o banco.', sem_dado: 'Falta um dado para conferir.' };
  function renderClosingSF() {
    const c = S.conf, r = S.review; if (!c) return;
    $('closingTitle').textContent = 'Fechamento ' + monthName(c.inicio);
    $('closingPeriod').textContent = `Sem extrato · financeiro ${dateFull(c.inicio)} a ${dateFull(c.fim)} · ${c.movimentos} movimentos`;
    document.querySelector('#closing .ledger:not(.sf)').hidden = true;
    const mm = $('closingMismatch'); if (mm) mm.hidden = true;
    const sal = $('closingSaldo'); if (sal) sal.hidden = true;
    const dif = toNum(c.diferenca), cls = c.status === 'ok' ? 'zero' : c.status === 'divergente' ? 'off' : c.status === 'centavos' ? 'near' : '';
    const origem = { informado: 'informado por você', balancete: 'do Balancete', financeiro: 'do próprio financeiro' }[c.saldo_inicial_origem] || '';
    const cell = (rot, val, nota, extra) => `<div class="ledger-cell${extra ? ' ' + extra : ''}"><span class="ledger-label">${rot}</span><strong class="num ${extra === 'ledger-diff' ? cls : ''}">${val}</strong>${nota ? `<span class="ledger-note">${esc(nota)}</span>` : ''}</div>`;
    $('ledgerSF').innerHTML = cell('Saldo inicial', c.saldo_inicial === null ? '—' : money(c.saldo_inicial), origem)
      + cell('+ Movimento do financeiro', money(c.movimento), `${c.movimentos} lançamentos`)
      + cell('= Saldo esperado', c.saldo_esperado === null ? '—' : money(c.saldo_esperado), '')
      + cell('Saldo no banco', c.saldo_banco === null ? '—' : money(c.saldo_banco), c.saldo_banco === null ? 'não informado' : 'em ' + dateFull(c.data_saldo_banco))
      + cell('Diferença', dif === null ? '—' : money(dif), SF_TXT[c.status] || '', 'ledger-diff');
    $('ledgerSF').hidden = false;
    const falt = (c.faltam || []);
    const tbl = falt.length ? `<div class="sf-scroll"><table><thead><tr><th>Data</th><th>No extrato do banco, sem lançamento no financeiro</th><th class="v">Valor</th></tr></thead><tbody>${falt.map(x => `<tr><td>${esc(dateFull(x.data))}</td><td>${esc(x.descricao)}</td><td class="v num">${money(x.valor)}</td></tr>`).join('')}</tbody></table></div>
      <span class="small muted">Soma ${money(c.faltam_total)} · ${plur(c.faltam_qtd, 'movimento', 'movimentos')} só no banco. Eles não entram no arquivo do sistema contábil enquanto o financeiro não os registrar.</span>` : '';
    const cent = c.explicado_centavos && Math.abs(toNum(c.explicado_centavos)) > 0 ? `<span class="small muted">${money(c.explicado_centavos)} da diferença vêm de lançamentos do financeiro com centavos diferentes do banco.</span>` : '';
    const arr = c.explicado_arredondamento && Math.abs(toNum(c.explicado_arredondamento)) > 0 && c.status !== 'ok'
      ? `<span class="small muted">${money(c.explicado_arredondamento)} vêm do próprio financeiro: ${plur(c.arredondamento_linhas, 'lançamento impresso', 'lançamentos impressos')} com 1 centavo diferente do que o saldo dele andou.</span>` : '';
    const dias = c.dias_diferentes || [];
    const tabDias = c.extrato_real && c.status !== 'ok' ? (dias.length ? `<div class="sf-scroll"><table><thead><tr><th>Dia</th><th class="v">Banco</th><th class="v">Financeiro</th><th class="v">Diferença</th></tr></thead><tbody>${dias.map(x => `<tr><td>${esc(dateFull(x.data))}</td><td class="v num">${money(x.banco)}</td><td class="v num">${money(x.financeiro)}</td><td class="v num ${Math.abs(toNum(x.diferenca)) >= 1 ? 'bad' : ''}">${money(x.diferenca)}</td></tr>`).join('')}</tbody></table></div>
      <span class="small muted">Conferência dia a dia com o extrato importado: ${c.dias_total - dias.length} de ${c.dias_total} dias fecham exatos.</span>` : `<span class="small muted">Todos os ${c.dias_total} dias fecham com o extrato importado.</span>`) : '';
    const dica = c.status !== 'ok' && c.status !== 'sem_dado' && !c.extrato_real ? '<span class="small muted">Para a ferramenta achar onde está a diferença, importe também o extrato deste mês (ele aparece aqui sem substituir o financeiro).</span>' : '';
    // v1.9.5 — onde está a diferença, parte por parte (saldo inicial, só no banco, só no financeiro, centavos)
    const comp = c.composicao || [];
    const naoExp = toNum(c.nao_explicado);
    const blocoComp = comp.length || (c.nao_explicado != null && naoExp) ? `<div class="sf-scroll"><table><thead><tr><th>Onde está a diferença</th><th class="v">Valor</th></tr></thead><tbody>${comp.map(p => `<tr><td>${esc(p.motivo)}</td><td class="v num">${money(p.valor)}</td></tr>`).join('')}${naoExp ? `<tr><td><b>Não explicado</b> — confira movimentos fora do período ou valores repetidos no mesmo dia</td><td class="v num bad">${money(c.nao_explicado)}</td></tr>` : ''}<tr><td><b>Total</b></td><td class="v num"><b>${money(c.diferenca)}</b></td></tr></tbody></table></div>`
      + (naoExp ? '' : '<span class="small muted">A diferença inteira está explicada pelas linhas acima.</span>') : '';
    const sobr = c.sobram || [];
    const tblSobra = sobr.length ? `<div class="sf-scroll"><table><thead><tr><th>Data</th><th>No financeiro, sem movimento no banco</th><th class="v">Valor</th></tr></thead><tbody>${sobr.map(x => `<tr><td>${esc(dateFull(x.data))}</td><td>${esc(x.descricao)}</td><td class="v num">${money(x.valor)}</td></tr>`).join('')}</tbody></table></div>
      <span class="small muted">${plur(c.sobram_qtd, 'lançamento', 'lançamentos')} do financeiro que não saíram nem entraram no banco nesse período (lançado em duplicidade, data errada ou ainda não compensado).</span>` : '';
    const parcial = c.extrato_parcial ? `<span class="small err">${esc(c.extrato_parcial)}</span>` : '';
    $('sfInfo').className = 'sf-info ' + (c.status === 'ok' ? 'ok' : c.status === 'divergente' ? 'bad' : c.status === 'centavos' ? 'warn' : '');
    const investigar = c.extrato_real && c.status !== 'ok' ? '<div class="ag-inv" id="agInv"><button type="button" class="btn ghost small" id="btnInvestigar">Investigar a diferença</button><span class="small muted">O agente compara financeiro e extrato e aponta data trocada, sinal invertido, valor digitado errado e lançamentos agrupados.</span></div>' : '';
    $('sfInfo').innerHTML = `<div class="sf-head"><b>${esc(SF_TXT[c.status] || '')}</b><span>${esc(c.detalhe)}</span></div>${c.aviso ? `<span class="small">${esc(c.aviso)}</span>` : ''}${parcial}${blocoComp}${investigar}${tbl}${tblSobra}${tabDias}${arr}${comp.length ? '' : cent}${dica}`;
    if ($('btnInvestigar')) $('btnInvestigar').onclick = investigarDiferenca;
    $('sfInfo').hidden = false;
    // saldo do banco × Balancete (a mesma conferência do fechamento do mês)
    if (c.saldo_banco !== null) {
      const comp = String(c.data_saldo_banco || c.fim || '').slice(0, 7);
      fetch('/api/v16/company/' + enc(S.cid) + '/fechamento?competencia=' + enc(comp), { credentials: 'same-origin', cache: 'no-store' })
        .then(x => x.ok ? x.json() : null).then(f => {
          if (!f || S.review !== r) return;
          const k = (f.saldos || []).find(x => x.extrato_id === r.bank_upload_id); if (!k || k.status === 'sem_dado') return;
          $('sfInfo').insertAdjacentHTML('beforeend', `<span class="small ${k.status === 'ok' ? '' : 'err'}"><b>${k.status === 'ok' ? 'Saldo do banco confere com o Balancete.' : 'Saldo do banco diferente do Balancete.'}</b> ${esc(k.detalhe)}</span>`);
        }).catch(() => {});
    }
    renderMeter(r, derived());
    $('closing').hidden = false;
  }
  function renderClosing() {
    const r = S.review, d = derived();
    document.querySelector('#closing .ledger:not(.sf)').hidden = !!r.virtual;
    $('ledgerSF').hidden = !r.virtual; $('sfInfo').hidden = !r.virtual;
    if (r.virtual) { renderClosingSF(); return; }
    const bsrc = (r.sources.banks || []).find(x => x.id === r.bank_upload_id) || {}, fsrc = (r.sources.financial || []).find(x => x.id === r.finance_source_id) || {};
    const bm = bsrc.metadata || {}, fm = fsrc.metadata || {};
    const nb = toNum(bm.netMovement), nf = toNum(fm.liquido_movimento ?? fm.netMovement);
    $('closingTitle').textContent = 'Fechamento ' + monthName(bm.start || fm.start);
    const periodo = `Extrato ${dateFull(bm.start)} a ${dateFull(bm.end)}`;
    $('closingPeriod').textContent = r.soExtrato ? periodo + ' · Modo só extrato' : periodo + ` · financeiro ${dateFull(fm.start)} a ${dateFull(fm.end)}`;
    const semComum = bm.start && fm.start && !overlap(bm, fm);
    let aviso = $('closingMismatch');
    if (!aviso) { aviso = document.createElement('p'); aviso.id = 'closingMismatch'; aviso.className = 'mismatch'; $('closingPeriod').after(aviso); }
    aviso.hidden = !semComum;
    aviso.textContent = semComum ? `O extrato (${monthName(bm.start).replace(/^de /, '')}) e o financeiro (${monthName(fm.start).replace(/^de /, '')}) não têm nenhum dia em comum: a diferença abaixo compara meses diferentes. Escolha o financeiro do mesmo mês ou importe-o.` : '';
    // v1.9: saldo final do extrato × saldo da conta no Balancete (o Balancete é a fonte do saldo)
    let sal = $('closingSaldo');
    if (!sal) { sal = document.createElement('p'); sal.id = 'closingSaldo'; sal.className = 'saldo-check'; aviso.after(sal); }
    sal.hidden = true;
    const comp = String(bm.end || bm.start || '').slice(0, 7), bid = r.bank_upload_id;
    if (comp) fetch('/api/v16/company/' + enc(S.cid) + '/fechamento?competencia=' + enc(comp), { credentials: 'same-origin', cache: 'no-store' })
      .then(x => x.ok ? x.json() : null).then(f => {
        if (!f || S.review !== r) return;
        const c = (f.saldos || []).find(x => x.extrato_id === bid); if (!c) return;
        const T = { ok: ['ok', 'Saldo do banco confere com o Balancete.'], divergente: ['bad', 'Saldo do banco diferente do Balancete.'], sem_dado: ['', 'Saldo do banco × Balancete:'] }[c.status] || ['', ''];
        sal.className = 'saldo-check ' + T[0]; sal.hidden = false;
        sal.innerHTML = `<b>${esc(T[1])}</b> ${esc(c.detalhe)}`;
      }).catch(() => {});
    if (r.soExtrato) {
      $('netBank').closest('.ledger').hidden = true;
      renderMeter(r, d);
      $('closing').hidden = false;
      return;
    }
    $('netBank').textContent = money(nb); $('netFin').textContent = money(nf);
    // v2.0: sem líquido em nenhum dos dois arquivos, a linha de três "—" não informa nada
    $('netBank').closest('.ledger').hidden = nb === null && nf === null;
    const diffEl = $('netDiff'), note = $('netDiffNote');
    if (nb === null || nf === null) { diffEl.textContent = '—'; diffEl.className = 'num'; note.textContent = 'Um dos arquivos não informa o líquido do período.'; }
    else {
      const dc = Math.round(nb * 100) - Math.round(nf * 100);
      diffEl.textContent = money(dc / 100); diffEl.className = 'num ' + (dc === 0 ? 'zero' : Math.abs(dc) <= 100 ? 'near' : 'off');
      const resid = (r.residual || []).reduce((n, x) => n + cents(x.diferenca), 0);
      const pend = d.onlyBank.reduce((n, x) => n + cents(x.amount), 0) - d.onlyFin.reduce((n, x) => n + cents(x.amount), 0);
      note.textContent = dc === 0 ? 'Banco e financeiro fecham no período.'
        : resid + pend === dc ? (resid ? `Explicada: ${money(resid / 100)} em diferenças já sugeridas no confronto (centavos, tarifas, sinal ou digitação)` + (pend ? ` e ${money(pend / 100)} em pendências do confronto.` : '.')
          : `Explicada pelos movimentos que estão só no banco ou só no financeiro (pendências do confronto): ${money(pend / 100)}.`)
        : 'Não é explicada só por centavos e pendências: confira saldo inicial e movimentos fora do período.';
    }
    renderMeter(r, d);
    $('closing').hidden = false;
  }
  function renderMeter(r, d) {
    const total = r.count_bank || 0;
    let seg, info;
    if (S.motor) {
      const L = S.motor.items, cnt = (...l) => L.filter(x => l.includes(x.layer) && x.status !== 'PENDENTE').length;
      const appr = L.filter(x => x.decision.status === 'APROVADO').length;
      const pend = L.filter(x => x.status === 'PENDENTE' && x.decision.status !== 'APROVADO').length;
      seg = [['c-strong', 'Cliente / fornecedor', cnt('CLIENTE', 'FORNECEDOR')], ['c-review', 'Transferência entre contas', cnt('TRANSFERENCIA', 'GRUPO')],
             ['c-group', 'Regra, memória ou anterior', cnt('REGRA', 'MEMORIA', 'ANTERIOR')], ['c-amb', 'Sócio, folha ou IA', cnt('SOCIO', 'FOLHA', 'IA')], ['c-appr', 'Escolhida por você', L.filter(x => x.status === 'PENDENTE' && x.decision.status === 'APROVADO').length], ['c-due', 'Sem contrapartida', pend]];
      info = `${L.length - pend} de ${L.length} movimentos com contrapartida (${pct(L.length - pend, L.length)}) · ${appr} aprovados para exportar`;
    } else if (r.soExtrato) {
      seg = [];
      info = S.motorErr || plur(total, 'movimento do extrato', 'movimentos do extrato');
    } else {
      const covered = total - d.onlyBank.length;
      seg = [['c-strong', 'Com par no financeiro', covered], ['c-due', 'Sem par', d.onlyBank.length]];
      info = `${covered} de ${total} movimentos do banco com par no financeiro (${pct(covered, total)})` + (S.motorErr ? ` · ${S.motorErr}` : '');
    }
    const tot = seg.reduce((n, s) => n + s[2], 0) || 1;
    $('meter').innerHTML = seg.filter(s => s[2]).map(s => `<span class="${s[0]}" style="width:${(s[2] / tot * 100).toFixed(3)}%" title="${esc(s[1])}: ${s[2]}"></span>`).join('');
    $('meter').setAttribute('aria-label', info);
    $('meterLegend').innerHTML = seg.filter(s => s[2] || s[0] === 'c-due').map(s => `<li><i class="${s[0]}"></i>${esc(s[1])} <b>${s[2]}</b></li>`).join('') + `<li class="muted">${esc(info)}</li>`;
  }
  const pct = (a, b) => b ? (a / b * 100).toLocaleString('pt-BR', { maximumFractionDigits: 1 }) + '%' : '—';
  function monthName(iso) {
    const m = /^(\d{4})-(\d{2})/.exec(iso || ''); if (!m) return 'do período';
    return `de ${['janeiro', 'fevereiro', 'março', 'abril', 'maio', 'junho', 'julho', 'agosto', 'setembro', 'outubro', 'novembro', 'dezembro'][+m[2] - 1]} de ${m[1]}`;
  }

  /* ---------------- abas ---------------- */
  function renderTabs() {
    const d = derived(), pend = S.motor ? S.motor.items.filter(x => x.status === 'PENDENTE' && x.decision.status !== 'APROVADO').length : 0;
    const tabs = [['lanc', 'Lançamentos', pend], ['pend', 'Pendências do confronto', d.onlyBank.length + d.onlyFin.length]].filter(t => !(S.review && (S.review.virtual || S.review.soExtrato) && t[0] === 'pend'));
    if (S.review && (S.review.virtual || S.review.soExtrato) && S.tab === 'pend') S.tab = 'lanc';
    $('tabs').innerHTML = tabs.map(([k, label, n]) => `<button type="button" role="tab" class="tab${n ? ' due' : ''}" data-tab="${k}" aria-selected="${S.tab === k}">${esc(label)} <span class="count">${n}</span></button>`).join('');
    $('tabs').querySelectorAll('.tab').forEach(b => b.onclick = () => { S.tab = b.dataset.tab; renderTabs(); renderPanel(); });
    $('work').hidden = false;
  }
  const matches = (...vals) => { const q = S.search.trim().toLowerCase(); if (!q) return true; const qn = q.replace(/\./g, '').replace(',', '.');
    return vals.some(v => String(v ?? '').toLowerCase().includes(q) || String(toNum(v) ?? '').includes(qn) || money(v).toLowerCase().includes(q)); };
  function renderPanel() { $('panel').innerHTML = S.tab === 'lanc' ? panelLanc() : panelPending(derived()); wirePanel(); }

  /* ---------- Lançamentos ---------- */
  const LAYER = { DARF: ['DARF', 'ok'], SOCIO: ['Sócio', 'warn'], FOLHA: ['Folha', 'ok'], IA: ['Sugestão da IA', 'group'], CLIENTE: ['Cliente', 'ok'], FORNECEDOR: ['Fornecedor', 'ok'], TRANSFERENCIA: ['Transferência', 'info'], GRUPO: ['Grupo', 'info'], REGRA: ['Regra', 'group'], MEMORIA: ['Memória', 'group'], LOTE: ['Desmembrado pelo financeiro', 'ok'], ANTERIOR: ['Lançamento anterior', 'ok'], PENDENTE: ['Sem contrapartida', 'due'] };
  // v3.0.72.2: só é lote se as partes do financeiro somarem exatamente o valor do banco (centavos)
  const somaCent = ps => ps.reduce((t, p) => t + Math.round(Math.abs(toNum(p.valor) || 0) * 100), 0);
  const ehLote = x => !isDone(x) && (x.lote_fin || []).length > 1 && somaCent(x.lote_fin) === Math.round(Math.abs(toNum(x.amount) || 0) * 100);
  const loteFalta = x => ehLote(x) ? x.lote_fin.filter(p => !p.conta).length : 0;
  const isDone = x => x.decision.status === 'APROVADO';
  const sgnOf = x => toNum(x.amount) > 0 ? '+' : '-';
  // ainda sem contrapartida: nem sugerida pelo motor, nem digitada, nem aprovada
  const semConta = x => !isDone(x) && !x.contra && !S.draft[x.bank_row];
  const contaEfetiva = x => S.draft[x.bank_row] || x.contra || '';
  const contraOf = x => { if (isDone(x)) { const ln = x.lines[0] || {}; return toNum(x.amount) < 0 ? ln.debit : ln.credit; } return x.contra; };
  const rowWords = x => new Set(normTxt([x.description, x.party, x.fin_description, x.client_note && x.client_note.descricao].join(' ')).split(' '));
  const PREFIXO_BANCO = /^(PIX|TED|DOC|TEF|TRANSF(ERENCIA)?|PAGAMENTO|PAG|PGTO|BOLETO|DEPOSITO|DEP)( (ENVIAD[OA]|RECEBID[OA]|PAGO|PAGA|EFETUAD[OA]|AGENDAD[OA]|EMITID[OA]))?( (DE|PARA|A))?\s+/;
  const LIGA = new Set(['DE', 'DA', 'DO', 'DOS', 'DAS', 'E', 'A', 'O', 'REF', 'N', 'NO', 'NA', 'P', 'PARA', 'COM']);
  function patternOf(x) {
    // trecho que descreve a natureza do movimento: histórico do financeiro; sem ele, o do banco
    // financeiro genérico ("TRANSF. ENTRE CONTAS") não diz a natureza: usa o nome que o banco mostra
    const doBanco = normTxt(x.description).replace(PREFIXO_BANCO, ''), fin = normTxt(x.fin_description);
    const base = fin && !(/^TRANS?F/.test(fin) && /[A-Z]{3}/.test(doBanco)) ? fin : doBanco;
    const words = base.split(' ').filter(w => w && !/\d/.test(w) && w.length > 1);
    const k = [];
    for (const w of words) { if (k.length >= 4) break; k.push(w); if (k.length >= 2 && !LIGA.has(w)) break; }
    return k.filter(w => !LIGA.has(w)).join(' ');
  }
  const ruleHits = (pattern, sgn, except) => {
    const need = normTxt(pattern).split(' ').filter(Boolean); if (!need.length) return [];
    return S.motor.items.filter(x => x !== except && semConta(x) && sgnOf(x) === sgn && need.every(w => rowWords(x).has(w)));
  };
  function partesOf(x) {
    const out = toNum(x.amount) < 0;
    if (isDone(x)) return x.lines.length > 1 ? x.lines.map(l => ({ conta: out ? l.debit : l.credit, valor: l.value, historico: l.history })) : null;
    return x.partes && x.partes.length > 1 && !S.draft[x.bank_row] ? x.partes : null;
  }
  function accCell(x, out) {
    const ln = (x.lines || [])[0] || {}, bank = S.motor.bank_code;
    const contra = contraOf(x), bankSide = out ? (ln.credit || bank) : (ln.debit || bank);
    const accTxt = c => c ? `<b class="num">${esc(c)}</b><small>${esc(S.accNames[c] || '')}</small>` : '';
    const draft = S.draft[x.bank_row];
    // v3.0.1: lançamento desmembrado (aprovado em várias contas ou sugerido pelo DARF)
    const partes = partesOf(x);
    if (ehLote(x) && !partes && S.editing !== x.bank_row && !draft) {     // v3.0.66: SISPAG = uma conta por linha do financeiro
      const f = loteFalta(x), n = x.lote_fin.length;
      const html = `<button type="button" class="acc-split${f ? ' falta' : ''}" data-split="${x.bank_row}" title="Uma conta para cada lançamento do financeiro"><b>${n} lançamentos</b><small>${f ? `${f} sem conta` : 'todos com conta'}</small></button>`;
      return out ? [html, accTxt(bankSide)] : [accTxt(bankSide), html];
    }
    if (partes && S.editing !== x.bank_row) {
      const html = `<button type="button" class="acc-split" data-split="${x.bank_row}" title="${esc(partes.map(p => p.conta + ' ' + (S.accNames[p.conta] || '') + ': ' + money(p.valor)).join('\n'))}"><b>${partes.length} contas</b><small>${esc(partes.map(p => p.conta).join(' · '))}</small></button>`;
      return out ? [html, accTxt(bankSide)] : [accTxt(bankSide), html];
    }
    const editable = S.editing === x.bank_row || !contra || (!isDone(x) && draft);
    const contraHtml = editable ? acct('ct' + x.bank_row, draft || (S.editing === x.bank_row ? contra : ''), '', { placeholder: 'Conta' })
      : `<button type="button" class="acc-btn" data-edit="${x.bank_row}" title="Alterar conta">${accTxt(contra)}<span class="pencil" aria-hidden="true">✎</span></button>`;
    return out ? [contraHtml, accTxt(bankSide)] : [accTxt(bankSide), contraHtml];
  }
  function panelLanc() {
    if (!S.motor) return `<section class="block"><p class="empty-state">${esc(S.motorErr || 'Não foi possível montar os lançamentos.')}</p></section>`;
    const L = S.motor.items;
    const semParam = !(S.motor.params && S.motor.params.saved);
    const fn = S.motor.fiscal_notes || {};
    const semNotas = !fn.clientes && !fn.fornecedores ? 'Nenhum relatório de notas do sistema contábil importado (passo 4).'
      : !fn.clientes ? 'Falta o relatório de Saídas do sistema contábil (clientes).' : !fn.fornecedores ? 'Falta o relatório de Entradas do sistema contábil (fornecedores).' : '';
    const sp = fn.do_sped || {};
    const temMv = L.some(x => (x.lote_fin || []).length);
    const comp = S.review && S.review.compartilhado;
    const compTxt = comp ? `Financeiro usado em ${comp.contas.length} contas. ${plur(comp.outra_conta.length, 'lançamento casou', 'lançamentos casaram')} com o extrato de outra conta (${money(comp.outra_conta_total)}) e ${comp.outra_conta.length === 1 ? 'saiu' : 'saíram'} desta lista; ${plur(comp.nenhum_banco, 'ficou', 'ficaram')} sem par em nenhuma conta (aba Pendências).`
      + (comp.em_duvida ? ` ${plur(comp.em_duvida, 'lançamento tem', 'lançamentos têm')} movimento igual em duas contas: confira.` : '')
      + (comp.faltam_extratos.length ? ` Falta o extrato do período de: ${comp.faltam_extratos.join(', ')} — até importar, os pagamentos dela aparecem aqui como pendência.` : '') : '';
    const doProv = fn.das_provisoes ? `Fornecedores também identificados pelas Provisões (${fn.das_provisoes} nota${fn.das_provisoes === 1 ? '' : 's'} de XML e do MV).` : '';
    const doSped = sp.arquivos ? `Clientes e fornecedores também identificados pelo SPED das Provisões (${sp.arquivos} arquivo${sp.arquivos > 1 ? 's' : ''}: ${sp.clientes} nota${sp.clientes === 1 ? '' : 's'} de saída, ${sp.fornecedores} de entrada).` : '';
    const F = { todos: ['Todos', () => true], pend: ['Sem contrapartida', x => x.status === 'PENDENTE' && !isDone(x)], alta: ['Confiança alta', x => x.confidence === 'ALTA' && !isDone(x)],
                sug: ['Sugeridos a aprovar', x => x.status === 'SUGERIDO' && !isDone(x)], apr: ['Aprovados', isDone] };
    // v3.0.107: só recebimentos (entradas no banco) ou só pagamentos (saídas)
    const ladoOk = x => !S.lado || (S.lado === 'ent' ? (toNum(x.amount) || 0) > 0 : (toNum(x.amount) || 0) < 0);
    const vis = L.filter(ladoOk).filter(F[S.lfilter][1]).filter(x => matches(x.description, x.natureza, x.party, x.history, x.amount, x.contra, x.client_note && x.client_note.descricao, x.client_note && x.client_note.tipo, (x.lote_fin || []).map(p => p.pessoa).join(' ')));
    const appr = L.filter(isDone).length;
    const selectable = S.lfilter === 'apr' ? vis.filter(isDone) : vis.filter(x => !isDone(x));
    const pickedOpen = [...S.lpicked].filter(r => { const x = L.find(i => i.bank_row === r); return x && !isDone(x); });
    const pickedDone = [...S.lpicked].filter(r => { const x = L.find(i => i.bank_row === r); return x && isDone(x); });
    const prontos = vis.filter(x => !isDone(x) && contaEfetiva(x) && !x.fora_do_banco);
    S._vis = vis;
    const semCodigo = !(S.cfg && S.cfg.export && S.cfg.export.dominio_company_code);
    const semContra = L.filter(x => !isDone(x) && !x.contra).length, respondidos = L.filter(x => x.client_note).length;
    const groups = S.lfilter === 'pend' && S.view !== 'grupos' ? groupPending(L.filter(ladoOk).filter(F.pend[1])) : [];
    return `<section class="block">${provaArquivo()}<div class="batch">
        <div class="chips">${Object.entries(F).map(([k, [lab, fn]]) => `<button type="button" class="chip${S.lfilter === k ? ' on' : ''}" data-lf="${k}">${esc(lab)} <span class="num">${L.filter(ladoOk).filter(fn).length}</span></button>`).join('')}</div>
        <div class="seg lado-seg" role="radiogroup" aria-label="Lado no banco">${[['', 'Entradas e saídas', L.length], ['ent', 'Recebimentos', L.filter(x => (toNum(x.amount) || 0) > 0).length], ['sai', 'Pagamentos', L.filter(x => (toNum(x.amount) || 0) < 0).length]].map(([k, t, n]) => `<button type="button" role="radio" data-lado="${k}" aria-checked="${(S.lado || '') === k}" title="${k === 'ent' ? 'Só os créditos no banco (dinheiro que entrou)' : k === 'sai' ? 'Só os débitos no banco (dinheiro que saiu)' : 'Todos os movimentos'}">${t} <span class="num">${n}</span></button>`).join('')}</div>
        <div class="seg view-seg" role="radiogroup" aria-label="Visão"><button type="button" role="radio" data-view="grupos" aria-checked="${S.view === 'grupos'}">Agrupado</button><button type="button" role="radio" data-view="linhas" aria-checked="${S.view === 'linhas'}">Linha a linha</button></div>
        <div class="row-actions">
          <button type="button" class="btn primary" id="approveReady" ${prontos.length ? '' : 'disabled'} title="Aprova de uma vez todos os lançamentos deste filtro que já têm conta (sugerida ou preenchida)">Aprovar todos com conta (${prontos.length})</button>
          <button type="button" class="btn ghost" data-export="dominio" ${appr ? '' : 'disabled'}>Arquivo contábil (${appr})</button>
          <button type="button" class="btn ghost" data-ag="revisar" title="Revisor: aponta o que parece errado nos lançamentos com conta antes de exportar">Revisar</button>
          <details class="mais-acoes"><summary class="btn ghost" aria-label="Mais ações">Mais</summary><div class="ma-menu">
            <button type="button" class="btn ghost small" data-export="csv" ${appr ? '' : 'disabled'}>Planilha dos aprovados (CSV)</button>
            <button type="button" class="btn ghost small" data-ag="classificar" ${L.some(x => x.layer === 'PENDENTE' && !isDone(x)) ? '' : 'disabled'} title="Agente classificador: a IA sugere a conta dos grupos sem contrapartida (você aprova)">Sugerir contas (IA)</button>
          </div></details>
        </div></div>
      ${semCodigo && appr ? `<div class="hint-bar"><span>Para gerar o arquivo do sistema contábil, informe o código da empresa no sistema contábil (passo 1).</span><button type="button" class="btn ghost small" data-go="empresa">Informar código</button></div>` : ''}
      ${semContra || respondidos ? `<div class="client-bar" title="O cliente descreve cada operação na planilha e você importa a resposta: a descrição aparece no lançamento e entra no histórico. A conta continua sendo sua."><div><b>${semContra ? `${plur(semContra, 'lançamento', 'lançamentos')} sem contrapartida:` : 'Respostas do cliente:'}</b> <span>peça a descrição ao cliente.${respondidos ? ` <b>${plur(respondidos, 'já respondido', 'já respondidos')}.</b>` : ''}</span></div>
        <div class="row-actions"><button type="button" class="btn ghost small" data-ag="mensagem" ${semContra ? '' : 'disabled'}>Mensagem ao cliente</button><button type="button" class="btn ghost small" data-export="pendencias" ${semContra ? '' : 'disabled'}>Planilha para o cliente (${semContra})</button><label class="btn ghost small">Importar resposta<input type="file" id="clientReply" accept=".xlsx" hidden></label></div></div>` : ''}
      ${semNotas ? `<div class="hint-bar"><span>${esc(semNotas)} Sem elas o motor não reconhece clientes e fornecedores no extrato.</span><button type="button" class="btn ghost small" data-go="notas">Importar notas</button></div>` : ''}
      ${doSped ? `<div class="hint-bar"><span>${esc(doSped)}</span></div>` : ''}
      ${compTxt ? `<div class="hint-bar${comp.faltam_extratos.length ? ' warn' : ''}"><span>${esc(compTxt)}</span></div>` : ''}
      ${S.motor && S.motor.centro_custo && S.motor.centro_custo.pendentes ? `<div class="hint-bar warn"><span>${plur(S.motor.centro_custo.pendentes, 'lançamento aprovado em conta de resultado está', 'lançamentos aprovados em conta de resultado estão')} sem centro de custo. O arquivo do sistema contábil só sai com o centro de custo de cada um (mesmo leiaute das provisões e da folha).</span><button type="button" class="btn primary small" id="ccAprov">Informar centro de custo</button></div>` : ''}
      ${temMv || doProv ? `<div class="hint-bar"><span>${esc(doProv || 'Financeiro do MV com favorecido em cada pagamento.')} Veja o que foi pago e o que fica em aberto em Fornecedores.</span><button type="button" class="btn ghost small" id="fornPago">Pago × em aberto</button></div>` : ''}
      ${semParam ? `<div class="hint-bar"><span>Contrapartidas padrão ainda não definidas: clientes e fornecedores reconhecidos pelas notas ficam sem conta. Você pode escolher as contas aqui mesmo ou definir o padrão uma vez.</span><button type="button" class="btn ghost small" data-go="contas">Definir contrapartidas</button></div>` : ''}
      ${groups.length ? `<div class="rules-hint"><h3>Naturezas que se repetem</h3><p class="small muted">O motor agrupou os movimentos sem contrapartida pelo histórico. Defina a conta de um grupo: ele mostra os lançamentos que vão receber a mesma conta e oferece uma regra para os próximos meses.</p>
        <div class="nat-grid">${groups.slice(0, 9).map((g, i) => `<div class="nat"><div class="nat-txt"><b>${esc(g.key)}</b><small>${g.items.length} movimentos · ${money(g.total / 100)} · ${g.sign === '+' ? 'entradas' : 'saídas'}</small><small class="muted">ex.: ${esc(g.items[0].description)}</small></div>
          <div class="nat-act">${acct('nat' + i, '', '', { placeholder: 'Conta' })}<button type="button" class="btn ghost small" data-nat="${i}">Definir</button></div></div>`).join('')}</div></div>` : ''}
      ${!vis.length ? '<p class="empty-state">Nada neste filtro.</p>' : S.view === 'grupos' ? tabelaGrupos(vis)
        : `<table class="lanc"><thead><tr><th><input type="checkbox" id="lpAll" aria-label="Selecionar todos deste filtro" ${selectable.length && selectable.every(x => S.lpicked.has(x.bank_row)) ? 'checked' : ''}></th><th>Data</th><th>Movimento</th><th>Débito</th><th>Crédito</th><th class="v">Valor</th><th>Por quê</th><th></th></tr></thead><tbody>${vis.map(lancRow).join('')}</tbody></table>`}
      ${barraAcao(pickedOpen, pickedDone)}
      ${rulesBox()}
      <details class="flow-note"><summary>Como funciona a exportação para o sistema contábil</summary><b>Só os aprovados vão para o arquivo.</b> O que não for aprovado continua aqui: com a sugestão do motor em “Sugeridos a aprovar” ou em “Sem contrapartida”, e entra na próxima vez que você abrir este extrato. <b>Desaprovar</b> tira o lançamento do arquivo e o devolve para a sugestão do motor (ou para “Sem contrapartida”, se o motor não tinha conta). Arquivo TXT de largura fixa, registros 01/02/03, no mesmo formato de um arquivo já importado com sucesso no sistema contábil (histórico em maiúsculas, sem acento). O Saldovera confere tamanho de cada registro, sequência, período, contas e débito = crédito antes de gerar.</details>
    </section>`;
  }
  /* ---------- v1.9.4 (protótipo) — visão agrupada ----------
     Lançamentos parecidos viram um grupo: mesma pessoa (cliente/fornecedor/grupo) ou mesmo trecho de
     histórico, no mesmo sentido. O grupo mostra quantos, total, quantos já aprovados e a conta; "Aprovar"
     aprova o grupo inteiro (com a conta digitada, ou a sugerida em cada linha). Abrir mostra as linhas. */
  S._vg = [];
  const palavrasHistorico = x => {
    const doBanco = normTxt(x.description).replace(PREFIXO_BANCO, ''), fin = normTxt(x.fin_description);
    const base = fin && !(/^TRANS?F/.test(fin) && /[A-Z]{3}/.test(doBanco)) ? fin : doBanco;
    return base.split(' ').filter(w => w && !/\d/.test(w) && w.length > 1);
  };
  const histChave = x => palavrasHistorico(x).slice(0, 3).join(' ');
  /* v3.0.139: histórico que é só o CANAL do pagamento ("SISPAG DIVERSOS PAG TIT", "PIX ENVIADO", "PAG BOLETO") e não a
     natureza: o mesmo começo de histórico com muitas pessoas diferentes. Nesses, quem recebe é que define a conta, então
     o agrupamento e a sugestão de "mesma conta nos parecidos" vão pela pessoa, nunca pelo canal. Decide pelos próprios
     dados do extrato (nenhum banco ou palavra fixa): pelo menos 3 pessoas diferentes e uma pessoa a cada 3 lançamentos. */
  let canalCache = { ref: null, set: new Set() };
  function canais() {
    const items = (S.motor && S.motor.items) || [];
    if (canalCache.ref === items) return canalCache.set;
    const by = new Map();
    for (const x of items) {
      const t = canalChave(x); if (t.length < 3) continue;
      const k = t + sgnOf(x); if (!by.has(k)) by.set(k, { n: 0, p: new Set() });
      const g = by.get(k); g.n++; if (x.party) g.p.add(normTxt(x.party));
    }
    const set = new Set([...by].filter(([, g]) => g.p.size >= 3 && g.p.size * 3 >= g.n).map(([k]) => k));
    canalCache = { ref: items, set };
    return set;
  }
  // canal = as 2 primeiras palavras (sem números): "SISPAG DIVERSOS - FULANO" e "SISPAG DIVERSOS PAG TIT ... - BELTRANO" são o mesmo canal
  const canalChave = x => histChave(x).split(' ').slice(0, 2).join(' ');
  const ehCanal = x => !!x.party && canais().has(canalChave(x) + sgnOf(x));
  // nome de quem recebe/paga num histórico de canal: o banco põe depois do " - " ("SISPAG ... BANCO 237 - FULANO LTDA");
  // tira CPF/CNPJ do começo ("65.700.564 RONE SILVA" → "RONE SILVA")
  function pessoaDe(x) {
    const d = String(x.description || ''), i = d.lastIndexOf(' - ');
    let n = i >= 0 ? d.slice(i + 3) : String(x.party || '');
    n = n.replace(/^[\d.\/\-\s]{6,}/, '').trim();
    return n.length >= 3 ? n : String(x.party || '');
  }
  function chaveGrupo(x) {
    const sg = sgnOf(x);
    if (ehLote(x)) return ['L|' + x.bank_row, x.description];          // v3.0.66: lote do financeiro não recebe conta de grupo
    if (['CLIENTE', 'FORNECEDOR', 'GRUPO'].includes(x.layer) && x.party) return ['P|' + normTxt(x.party) + sg, x.party];
    if (ehCanal(x)) return ['P|' + normTxt(pessoaDe(x)) + sg, pessoaDe(x)];   // v3.0.139: canal de pagamento: agrupa por quem recebe
    // mesma natureza = mesmas 3 primeiras palavras do histórico (sem números); "DEB AUTOR SEM PARAR" não se
    // mistura com "DEB AUTOR SEGURO". A chave curta (patternOf) continua sendo a sugestão de regra.
    const txt = histChave(x);
    if (txt.length >= 3) return ['H|' + txt + sg, txt];
    return ['D|' + normTxt(x.description) + sg, x.description];
  }
  function gruposPorChave(itens, obterChave) {
    const grupos = new Map();
    for (const item of itens) {
      const [chave, label] = obterChave(item);
      if (!grupos.has(chave)) grupos.set(chave, { key: chave, label, items: [] });
      grupos.get(chave).items.push(item);
    }
    return [...grupos.values()];
  }
  function montarGrupos(vis) {
    const grupos = gruposPorChave(vis, chaveGrupo);
    // nome do grupo: o começo que todas as descrições têm em comum ("DEB AUTOR SEM PARAR"), não só a chave curta
    const comum = g => {
      const ws = g.items.map(x => normTxt(x.fin_description || x.description).replace(PREFIXO_BANCO, '').split(' ').filter(w => !/\d/.test(w) && w.length > 1));
      const pre = []; for (let i = 0; i < Math.min(...ws.map(w => w.length)); i++) { if (ws.every(w => w[i] === ws[0][i])) pre.push(ws[0][i]); else break; }
      return pre.length >= 2 && pre.join(' ').length > g.label.length ? pre.slice(0, 7).join(' ') : g.label;
    };
    const out = grupos.map(g => {
      g.sign = sgnOf(g.items[0]);
      if (!g.key.startsWith('P|')) g.label = comum(g);
      const abertos = g.items.filter(x => !isDone(x));
      const contas = new Set(abertos.map(contaEfetiva).filter(Boolean));
      const camadas = {}; for (const x of g.items) camadas[x.layer] = (camadas[x.layer] || 0) + 1;
      const camada = Object.entries(camadas).sort((a, b) => b[1] - a[1])[0][0];
      const datas = g.items.map(x => x.date).sort();
      return Object.assign(g, { abertos, total: g.items.reduce((n, x) => n + cents(x.amount), 0), feitos: g.items.length - abertos.length,
        comConta: abertos.filter(contaEfetiva).length, conta: contas.size === 1 ? [...contas][0] : '', variasContas: contas.size > 1, camada, de: datas[0], ate: datas[datas.length - 1] });
    });
    // o que falta decidir primeiro; dentro disso, os maiores grupos
    out.sort((a, b) => (!a.abertos.length) - (!b.abertos.length) || b.items.length - a.items.length || Math.abs(b.total) - Math.abs(a.total));
    S._vg = out;
    return out;
  }
  function tabelaGrupos(vis) {
    const gs = montarGrupos(vis);
    const linhas = gs.map((g, i) => {
      const aberto = S.gopen.has(g.key) || g.items.length === 1;
      const [lab, cls] = LAYER[g.camada] || [g.camada, 'info'];
      const tudo = !g.abertos.length;
      const marcado = g.abertos.length && g.abertos.every(x => S.lpicked.has(x.bank_row));
      const contaHtml = tudo ? `<span class="tag ok">Aprovado</span>`
        : g.conta && !g.variasContas ? `<span class="g-acc"><b class="num">${esc(g.conta)}</b><small>${esc(S.accNames[g.conta] || '')}</small></span>${g.comConta < g.abertos.length ? `<small class="muted">${g.abertos.length - g.comConta} sem conta</small>` : ''}`
        : acct('gacc' + i, '', '', { placeholder: g.variasContas ? 'Várias: escolha uma' : 'Conta do grupo' });
      const head = g.items.length === 1 ? '' : `<tr class="g-row${tudo ? ' is-done' : ''}${S.kf === 'g:' + i ? ' kf' : ''}" data-g="${i}" data-kf="g:${i}">
        <td class="sel">${tudo ? '' : `<input type="checkbox" data-gpick="${i}" ${marcado ? 'checked' : ''} aria-label="Selecionar o grupo">`}</td>
        <td class="g-tog"><button type="button" class="tog" data-gtog="${i}" aria-expanded="${aberto}" aria-label="${aberto ? 'Fechar' : 'Abrir'} o grupo">${aberto ? '▾' : '▸'}</button></td>
        <td class="desc"><b>${esc(g.label)}</b><small>${g.items.length} lançamentos · ${g.sign === '+' ? 'entradas' : 'saídas'} · ${esc(date(g.de))}${g.ate !== g.de ? ' a ' + esc(date(g.ate)) : ''}</small></td>
        <td class="acc" colspan="2">${contaHtml}</td>
        <td class="v ${g.total < 0 ? 'neg' : 'pos'}">${money(g.total / 100)}</td>
        <td class="g-st"><span class="tag ${cls}">${esc(lab)}</span><span class="g-prog" title="${g.feitos} de ${g.items.length} aprovados"><i style="width:${(g.feitos / g.items.length * 100).toFixed(1)}%"></i></span><small>${g.feitos} de ${g.items.length} aprovados</small></td>
        <td class="act">${tudo ? '' : `<button type="button" class="btn ${g.conta || g.comConta ? 'primary' : 'ghost'} small" data-gok="${i}">Aprovar ${g.abertos.length}</button>`}</td></tr>`;
      const filhos = aberto ? g.items.map(x => lancRow(x).replace('<tr class="', `<tr class="g-child${g.items.length === 1 ? ' solo' : ''} `)).join('') : '';
      return head + filhos;
    }).join('');
    const n = gs.filter(g => g.items.length > 1).length, soltos = gs.filter(g => g.items.length === 1).length;
    return `<p class="small muted g-sum">${vis.length} lançamentos em ${plur(n, 'grupo', 'grupos')} de parecidos${soltos ? ` e ${plur(soltos, 'sozinho', 'sozinhos')}` : ''}. Abra um grupo para ver as linhas.</p>
      <table class="lanc grp"><thead><tr><th>${(() => { const ab = gs.flatMap(g => g.abertos);   // v3.0.167: selecionar tudo também no Agrupado
        return ab.length ? `<input type="checkbox" id="gAll" aria-label="Selecionar todos os ${ab.length} em aberto deste filtro" title="Selecionar todos os ${ab.length} em aberto deste filtro" ${ab.every(x => S.lpicked.has(x.bank_row)) ? 'checked' : ''}>` : ''; })()}</th><th></th><th>Movimento</th><th>Débito</th><th>Crédito</th><th class="v">Valor</th><th>Situação</th><th></th></tr></thead><tbody>${linhas}</tbody></table>`;
  }
  async function aprovarGrupo(i) {
    const g = S._vg[i]; if (!g) return;
    const inp = $('gacc' + i), digitada = (inp && inp.value || '').trim();
    const itens = g.abertos.map(x => ({ x, contra: digitada || contaEfetiva(x) })).filter(o => o.contra);
    if (!itens.length) { window.SVToast('Escolha a conta do grupo (C) e aprove de novo.', 'erro'); if (inp) inp.focus(); return; }
    const sem = g.abertos.length - itens.length;
    if (!(await approve(itens.map(o => ({ bank_row: o.x.bank_row, contra: o.contra })), true))) return;
    const extra = [];
    if (digitada && g.key.startsWith('H|')) extra.push(['Usar sempre (regra)', async () => {
      try { await comConta(() => api(M() + '/rules', { method: 'POST', json: { pattern: normTxt(g.key.slice(2, -1)), sign: g.sign, account: digitada, label: '' } })); window.SVToast('Regra salva: nos próximos meses esse histórico já vem com a conta ' + digitada + '.'); await reloadAll(); } catch (e) { window.SVToast(e.message, 'erro'); }
    }]);
    if (digitada && g.key.startsWith('P|')) extra.push(['Usar sempre para ' + g.label, async () => {
      const papel = g.sign === '+' ? 'cliente' : 'fornecedor';
      try { await comConta(() => api(M() + '/parties', { method: 'POST', json: { role: papel, name: g.label, account_in: digitada, account_out: digitada } })); window.SVToast('Conta guardada para ' + g.label + '.'); await reloadAll(); } catch (e) { window.SVToast(e.message, 'erro'); }
    }]);
    toastUndo(`${plur(itens.length, 'lançamento', 'lançamentos')} de "${g.label}" ${plw(itens.length, 'aprovado', 'aprovados')}` + (sem ? ` · ${sem} sem conta ficaram de fora.` : '.'), extra);
  }

  /* ---------- v1.9.4 (protótipo) — barra de ação fixa, atalhos e desfazer ---------- */
  function barraAcao(pickedOpen, pickedDone) {
    const L = S.motor.items, soma = rows => money(rows.reduce((n, r) => { const x = L.find(i => i.bank_row === r); return n + (x ? cents(x.amount) : 0); }, 0) / 100);
    if (pickedOpen.length) return `<div class="actbar on"><b>${plur(pickedOpen.length, 'selecionado', 'selecionados')}</b><span class="num">${soma(pickedOpen)}</span><span class="ab-sep"></span><span>Conta</span>${acct('bulkAcc', '', '', { placeholder: 'Conta' })}<button type="button" class="btn ghost small" id="bulkFill">Preencher</button><button type="button" class="btn primary small" id="approvePicked">Aprovar ${pickedOpen.length}</button><button type="button" class="btn link muted-link" id="pickClear">Limpar (Esc)</button></div>`;
    if (pickedDone.length) return `<div class="actbar on"><b>${plur(pickedDone.length, 'aprovado selecionado', 'aprovados selecionados')}</b><span class="num">${soma(pickedDone)}</span><button type="button" class="btn ghost small" id="unapprovePicked">Desaprovar</button><button type="button" class="btn link muted-link" id="pickClear">Limpar (Esc)</button></div>`;
    return `<div class="actbar"><span class="kbd-hint"><kbd>↑</kbd><kbd>↓</kbd> andar · <kbd>Espaço</kbd> selecionar · <kbd>A</kbd> aprovar · <kbd>C</kbd> conta · <kbd>Enter</kbd> abrir grupo · <kbd>Ctrl</kbd>+<kbd>Z</kbd> desfazer</span>${S.undo ? `<button type="button" class="btn link" id="undoLast">Desfazer última aprovação (${S.undo.length})</button>` : ''}</div>`;
  }
  /* v3.0.220 (a3): toastUndo preservado como ação do SVToast (Desfazer + ações extras). */
  function toastUndo(msg, extra = []) {
    const rows = S.undo || [];
    const t = window.SVToast(msg, 'ok', rows.length ? { rotulo: 'Desfazer', aoClicar: desfazer } : null);
    if (t && extra.length) {
      const fim = t.querySelector('[data-toast-close]');
      extra.forEach(e => { const b = document.createElement('button'); b.type = 'button'; b.className = 'btn link'; b.textContent = e[0];
        b.onclick = ev => { ev.stopPropagation(); t.remove(); e[1](); }; t.insertBefore(b, fim); });
    }
  }
  async function desfazer() {
    const rows = S.undo; if (!rows || !rows.length) return;
    S.undo = null;
    if (await unapproveRows(rows, true)) window.SVToast(`Desfeito: ${plur(rows.length, 'lançamento voltou', 'lançamentos voltaram')} para a sugestão do motor.`);
  }
  function moverFoco(passo) {
    const els = [...$('panel').querySelectorAll('[data-kf]')]; if (!els.length) return;
    let i = els.findIndex(e => e.dataset.kf === S.kf); i = i < 0 ? 0 : Math.max(0, Math.min(els.length - 1, i + passo));
    els.forEach(e => e.classList.remove('kf')); els[i].classList.add('kf'); S.kf = els[i].dataset.kf;
    els[i].scrollIntoView({ block: 'nearest' });
  }
  document.addEventListener('keydown', e => {
    if (S.tab !== 'lanc' || !S.motor || $('work').hidden) return;
    if (document.querySelector('dialog[open]') || (window.SVSelect && document.querySelector('.svs-pop')) || !document.querySelector('.sv-find[hidden]') && document.querySelector('.sv-find')) return;
    const t = e.target, digitando = t && (t.matches('input:not([type=checkbox]),textarea,select') || t.isContentEditable);
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'z' && !digitando) { if (S.undo) { e.preventDefault(); desfazer(); } return; }
    if (digitando || e.ctrlKey || e.metaKey || e.altKey) { if (e.key === 'Escape' && digitando) t.blur(); return; }
    const [tipo, id] = (S.kf || ':').split(':'), el = S.kf && $('panel').querySelector(`[data-kf="${S.kf}"]`);
    const k = e.key;
    if (k === 'ArrowDown' || k === 'j') { e.preventDefault(); moverFoco(1); }
    else if (k === 'ArrowUp' || k === 'k') { e.preventDefault(); moverFoco(-1); }
    else if (k === 'Escape') { if (S.lpicked.size) { S.lpicked.clear(); renderPanel(); } }
    else if (!el) return;
    else if (k === ' ') { e.preventDefault(); const cb = el.querySelector('input[type=checkbox]'); if (cb) cb.click(); }
    else if (k === 'Enter' || k === 'ArrowRight' || k === 'ArrowLeft') { if (tipo === 'g') { e.preventDefault(); const b = el.querySelector('[data-gtog]'); if (b) b.click(); } }
    else if (k === 'a' || k === 'A') {
      e.preventDefault();
      if (tipo === 'g') aprovarGrupo(+id);
      else { const x = byRow(+id); if (x && !isDone(x)) { if (contaEfetiva(x)) approve([{ bank_row: x.bank_row, contra: S.draft[x.bank_row] || undefined }]); else { S.editing = x.bank_row; renderPanel(); const i = $('ct' + x.bank_row); if (i) i.focus(); } } }
    }
    else if (k === 'c' || k === 'C') {
      e.preventDefault();
      if (tipo === 'g') { const i = $('gacc' + id); if (i) i.focus(); else window.SVToast('O grupo já tem conta. Abra (Enter) para trocar em uma linha.'); }
      else { S.editing = +id; renderPanel(); const i = $('ct' + id); if (i) { i.focus(); i.select(); } }
    }
  });

  S._groups = [];
  function groupPending(items) {
    const by = new Map();
    for (const x of items) {
      if (ehCanal(x)) continue;                                        // v3.0.139: canal de pagamento não é natureza
      const key = patternOf(x); if (key.length < 3) continue;
      const sg = toNum(x.amount) > 0 ? '+' : '-', k = key + '|' + sg;
      if (!by.has(k)) by.set(k, { key, sign: sg, items: [], total: 0 });
      const g = by.get(k); g.items.push(x); g.total += Math.abs(cents(x.amount));
    }
    S._groups = [...by.values()].filter(g => g.items.length > 1).sort((a, b) => b.items.length - a.items.length || b.total - a.total);
    return S._groups;
  }
  function rulesBox() {
    const rules = (S.cfg && S.cfg.rules) || [];
    if (!rules.length) return '';
    return `<details class="rules-box"><summary>Regras da empresa (${rules.length})</summary><table class="mini"><thead><tr><th>Histórico contém</th><th>Sentido</th><th>Conta</th><th></th></tr></thead><tbody>${rules.map(r =>
      `<tr><td>${esc(r.pattern)}</td><td>${r.sign === '+' ? 'Entradas' : r.sign === '-' ? 'Saídas' : 'Ambos'}</td><td>${esc(r.account)} · ${esc(r.account_name || '')}</td><td><button type="button" class="btn link" data-del-rule="${esc(r.id)}">Remover</button></td></tr>`).join('')}</tbody></table></details>`;
  }
  /* v3.0.64 — saída do banco que é um lote do financeiro do MV (SISPAG DIVERSOS): quem recebeu, quanto e se tem nota */
  const SIT_CLS = t => /^nota/.test(t) ? 'ok' : /^adiantamento/.test(t) ? 'adj' : t ? 'bad' : '';
  function loteFin(x) {
    const ps = x.lote_fin || [];
    if (!ps.length || (ps.length > 1 && !ehLote(x) && !isDone(x))) return '';
    if (ps.length === 1) return ps[0].situacao ? `<span class="mks"><span class="mk ${SIT_CLS(ps[0].situacao)}">${esc(ps[0].situacao)}</span></span>` : '';
    const conta = p => p.conta ? `<span class="lf-ct"><b class="num">${esc(p.conta)}</b> ${esc(S.accNames[p.conta] || '')}</span>` : '<span class="lf-ct sem">sem conta</span>';
    const lin = ps.map(p => `<li><div class="lf-l1"><span class="lf-nome" title="${esc(p.pessoa || p.descricao)}">${esc(p.pessoa || p.descricao)}</span><span class="lf-v num">${money(p.valor)}</span></div>
      <div class="lf-l2"><span class="lf-op">${esc(p.operacao || '')}${p.referencia ? ' ' + esc(p.referencia) : ''}</span>${p.situacao ? `<span class="lf-sit ${SIT_CLS(p.situacao)}">${esc(p.situacao)}</span>` : ''}${conta(p)}</div></li>`).join('');
    return `<details class="lote-fin"${ps.length <= 6 ? ' open' : ''}><summary>${ps.length} lançamentos do financeiro</summary><ul>${lin}</ul></details>`;
  }
  // v1.9.5 — o que mudou por causa do extrato do banco (modo só financeiro conferido com o extrato)
  function marcasBanco(x) {
    const m = [];
    if (x.ajuste_banco) m.push(`<span class="mk adj" title="O financeiro dizia ${esc(money(x.ajuste_banco.financeiro))}; vai para o sistema contábil o valor do banco">Valor do banco (financeiro ${esc(money(x.ajuste_banco.financeiro))})</span>`);
    if (x.confronto) m.push(`<span class="mk ${x.confronto.tipo === 'SINAL_INVERTIDO' || x.confronto.tipo === 'DIGITACAO' ? 'bad' : 'adj'}" title="${esc(x.confronto.texto)}">${esc(x.confronto.rotulo)}</span>`);
    if (x.origem === 'extrato') m.push('<span class="mk bank">Só no extrato</span>');
    if (x.fora_do_banco) m.push('<span class="mk bad">Não aparece no extrato</span>');
    if (x.alerta) m.push(`<span class="mk bad" title="${esc(x.alerta)}">Revisar aprovação</span>`);
    return m.length ? `<span class="mks">${m.join('')}</span>` : '';
  }
  function provaArquivo() {
    const f = S.motor && S.motor.fechamento; if (!f) return '';
    const ce = S.motor.conferido_com_extrato;
    const ok = f.diferenca_com_tudo_aprovado != null && Math.abs(toNum(f.diferenca_com_tudo_aprovado)) < 0.005;
    const orig = { extrato: 'saldo anterior do extrato', balancete: 'Balancete', financeiro: 'saldo anterior do financeiro', informado: 'informado por você' }[f.saldo_inicial_origem] || '';
    const conta = f.saldo_inicial == null ? '' : `<span class="pa-eq"><span>${money(f.saldo_inicial)}<small>saldo inicial · ${esc(orig)}</small></span><b>+</b><span>${money(f.movimento_total)}<small>todos os lançamentos</small></span><b>=</b><span class="${ok ? 'ok' : 'bad'}">${money(f.saldo_com_tudo_aprovado)}<small>saldo no sistema contábil</small></span><b>${ok ? '=' : '≠'}</b><span>${f.saldo_banco == null ? '—' : money(f.saldo_banco)}<small>saldo do banco</small></span></span>`;
    const txt = ok ? 'Exportando todos os lançamentos, a conta fica no sistema contábil com o mesmo saldo do extrato.'
      : f.diferenca_com_tudo_aprovado != null ? `Exportando tudo, a conta fica ${money(f.diferenca_com_tudo_aprovado)} diferente do banco.` + (ce ? '' : ' Importe o extrato do mês para a ferramenta ajustar os centavos e incluir o que só o banco tem.')
      : 'Informe o saldo do banco para conferir o arquivo.';
    const det = ce ? `<small>Conferido com <b>${esc(ce.extrato)}</b>: ${plur(ce.ajustes_centavos, 'valor ajustado', 'valores ajustados')} ao banco · ${plur(ce.so_no_banco, 'movimento', 'movimentos')} só do banco ${plw(ce.so_no_banco, 'incluído', 'incluídos')} · ${plur(ce.fora_do_banco, 'lançamento', 'lançamentos')} do financeiro fora do banco (não exportados).</small>` : '';
    const falta = f.lancamentos_faltando ? `<small>${plur(f.lancamentos_faltando, 'lançamento', 'lançamentos')} ainda não ${plw(f.lancamentos_faltando, 'aprovado', 'aprovados')} (${money(f.valor_faltando)}): com só os aprovados, a conta fica em ${money(f.saldo_com_aprovados)}.</small>` : '<small>Todos os lançamentos estão aprovados.</small>';
    return `<div class="prova ${ok ? 'ok' : 'warn'}"><div class="pa-head"><b>Prova do arquivo</b><span>${esc(txt)}</span></div>${conta}${det}${falta}</div>`;
  }
  function lancRow(x) {
    const done = isDone(x), out = toNum(x.amount) < 0;
    const manual = done && (x.status === 'PENDENTE' || contraOf(x) !== x.contra);
    const split = done && x.lines.length > 1;
    const [lab, cls] = manual ? [split ? 'Desmembrado por você' : x.status === 'PENDENTE' ? 'Escolhida por você' : 'Alterada por você', 'ok'] : (LAYER[x.layer] || [x.layer, 'info']);
    const [deb, cred] = accCell(x, out);
    const editing = S.editing === x.bank_row || (!done && (!x.contra || S.draft[x.bank_row]));
    return `<tr class="${done ? 'is-done' : ''}${S.kf === 'r:' + x.bank_row ? ' kf' : ''}" data-row="${x.bank_row}" data-kf="r:${x.bank_row}">
      <td class="sel">${(S.lfilter === 'apr') === done ? `<input type="checkbox" data-lpick="${x.bank_row}" ${S.lpicked.has(x.bank_row) ? 'checked' : ''} aria-label="Selecionar">` : ''}</td>
      <td class="d">${date(x.date)}</td>
      <td class="desc">${esc(x.description)}${x.natureza ? `<span class="natureza" title="Observação do título no Diário de Títulos">${esc(x.natureza)}</span>` : ''}<small>${esc(x.party)}${x.origem === 'extrato' ? ' · veio do extrato do banco' : x.finance_rows.length ? ` · ${x.finance_rows.length} lanç. no financeiro` : ' · sem par no financeiro'}</small>${loteFin(x)}${marcasBanco(x)}${x.client_note ? `<span class="client-note" title="Resposta do cliente">${esc([x.client_note.tipo, x.client_note.descricao, x.client_note.documento && 'doc. ' + x.client_note.documento, x.client_note.obs].filter(Boolean).join(' · '))}</span>` : ''}</td>
      <td class="acc">${deb}</td><td class="acc">${cred}</td>
      <td class="v ${sign(x.amount)}">${money(x.amount)}</td>
      <td class="why"><span class="tag ${cls}">${esc(lab)}${!manual && x.confidence && x.confidence !== 'REGRA' ? ' · ' + esc(({ ALTA: 'alta', MEDIA: 'média', BAIXA: 'baixa' })[x.confidence] || x.confidence.toLowerCase()) : ''}</span>${(t => `<small title="${esc(t)}">${esc(t)}</small>`)(manual ? (split ? `${x.lines.length} contas, todas contra o banco.` : x.contra ? `Sugestão do motor era ${x.contra}.` : 'Conta definida na aprovação.') : x.reason)}</td>
      <td class="act">${x.fora_do_banco && !done ? `<span class="tag bad" title="${esc(x.reason)}">Fora do banco</span>` : editing ? `<button type="button" class="btn ghost small" data-save="${x.bank_row}">Aprovar</button>${S.editing === x.bank_row ? `<button type="button" class="btn link muted-link" data-cancel="1">Cancelar</button>` : ''}`
        : done ? `<span class="done-cell"><span class="tag ok">Aprovado</span><button type="button" class="btn link muted-link" data-unapprove="${x.bank_row}">Desaprovar</button></span>`
        : loteFalta(x) ? `<button type="button" class="btn ghost small" data-split="${x.bank_row}">Completar contas</button>`
        : `<button type="button" class="btn ghost small" data-one="${x.bank_row}">Aprovar</button>`}${!done && !x.fora_do_banco ? `<button type="button" class="btn link muted-link" data-split="${x.bank_row}" title="${ehLote(x) ? 'Ver e alterar a conta de cada lançamento do financeiro' : 'Dividir este valor em várias contas (ex.: guia com INSS e IRRF)'}">${ehLote(x) ? 'Ver partes' : 'Desmembrar'}</button>` : ''}</td></tr>`;
  }

  /* ---------- v3.0.64 — Fornecedores: pago × em aberto (provisões × financeiro do MV) ---------- */
  const SIT_N = { paga: ['Paga', 'ok'], parcial: ['Paga em parte', 'info'], aberta: ['Em aberto', 'warn'] };
  async function abrirPagoAberto() {
    const ds = S.motor.items.map(x => String(x.date).slice(0, 10)).sort();
    const ini = ds[0].slice(0, 8) + '01', ult = ds[ds.length - 1];
    const fim = ult.slice(0, 8) + String(new Date(+ult.slice(0, 4), +ult.slice(5, 7), 0).getDate()).padStart(2, '0');
    const fid = (virtual() || {}).finance_source_id || S.sel.finance;
    const q = `inicio=${ini}&fim=${fim}&finance_source_id=${enc(fid)}`;
    const base = '/api/v22/company/' + enc(S.cid) + '/fornecedores/pagos-abertos';
    const dlg = $('fpDialog'), body = $('fpBody');
    $('fpTitle').textContent = `Fornecedores: pago × em aberto · ${date(ini)} a ${date(fim)}`;
    body.innerHTML = '<p class="muted small">Cruzando provisões e pagamentos…</p>';
    $('fpXlsx').onclick = () => { location.href = base + '.xlsx?' + q; };
    dlg.showModal();
    let c;
    try { c = await api(base + '?' + q); } catch (e) { body.innerHTML = `<p class="err">${esc(e.message || 'Não foi possível cruzar')}</p>`; return; }
    const r = c.resumo, f = S.fpFiltro || 'aberta';
    const notas = c.notas.filter(n => f === 'todas' || (f === 'aberta' ? n.situacao !== 'paga' : n.situacao === 'paga')).filter(n => n.do_periodo || f !== 'aberta');
    const semNota = c.pagamentos.filter(p => p.situacao === 'sem_nota');
    body.innerHTML = `<div class="fp-res">
        <div><small>Provisionado no período</small><b class="num">${money(r.provisionado)}</b><small>${plur(r.notas_periodo, 'nota', 'notas')} (XML ${c.provisoes.xml} · MV ${c.provisoes.mv})</small></div>
        <div><small>Pago dessas notas</small><b class="num">${money(r.pago_das_notas)}</b><small>${plur(r.pagas, 'nota paga', 'notas pagas')}</small></div>
        <div class="fp-ab"><small>Fica em aberto em Fornecedores</small><b class="num">${money(r.em_aberto)}</b><small>${plur(r.notas_abertas, 'nota', 'notas')}${r.vencidas ? ` · <span class="neg">${r.vencidas} vencida${r.vencidas > 1 ? 's' : ''}</span>` : ''}</small></div>
        <div class="fp-sn"><small>Pago sem nota provisionada</small><b class="num">${money(r.pago_sem_nota)}</b><small>${plur(semNota.length, 'pagamento', 'pagamentos')} · adiant. ${money(r.adiantamentos_sem_nota)}</small></div></div>
      <p class="small muted">Casamento por fornecedor e valor (líquido da nota, parcela ou soma do fornecedor). É conferência: nada é baixado nem lançado.${c.estornos_ignorados ? ` ${plur(c.estornos_ignorados, 'estorno do MV ignorado', 'estornos do MV ignorados')}.` : ''}</p>
      <h3 class="fp-h">Pagamentos sem nota provisionada <span class="num">${semNota.length}</span></h3>
      ${semNota.length ? `<div class="fp-scroll"><table class="mini fp-t"><thead><tr><th>Data</th><th>Favorecido</th><th>Operação</th><th class="v">Valor</th><th>O que conferir</th></tr></thead><tbody>${semNota.map(p => `<tr><td>${date(p.data)}</td><td>${esc(p.pessoa)}</td><td>${esc(p.operacao)}${p.referencia ? ' · ' + esc(p.referencia) : ''}</td><td class="v num">${money(p.valor)}</td><td class="small">${esc(p.motivo || '')}</td></tr>`).join('')}</tbody></table></div>` : '<p class="small muted">Todos os pagamentos do financeiro têm nota provisionada.</p>'}
      <div class="fp-hd"><h3 class="fp-h">Notas</h3><div class="seg" role="radiogroup">${[['aberta', 'Em aberto'], ['paga', 'Pagas'], ['todas', 'Todas']].map(([k, l]) => `<button type="button" role="radio" aria-checked="${f === k}" data-fpf="${k}">${l}</button>`).join('')}</div></div>
      ${notas.length ? `<div class="fp-scroll"><table class="mini fp-t"><thead><tr><th>Situação</th><th>Fornecedor</th><th>Nota</th><th>Emissão</th><th class="v">Líquido</th><th class="v">Em aberto</th><th>Vencimento</th></tr></thead><tbody>${notas.map(n => `<tr><td><span class="tag ${SIT_N[n.situacao][1]}">${SIT_N[n.situacao][0]}</span></td><td>${esc(n.fornecedor)}<small class="muted"> · ${esc(n.origem)}</small></td><td>${esc(n.numero)}</td><td>${date(n.emissao)}</td><td class="v num">${money(n.valor)}</td><td class="v num">${+n.aberto ? money(n.aberto) : '—'}</td><td class="small${/^venceu/.test(n.aviso) ? ' neg' : ''}">${esc(n.aviso || (n.vencimento ? date(n.vencimento) : ''))}</td></tr>`).join('')}</tbody></table></div>` : '<p class="small muted">Nenhuma nota neste filtro.</p>'}`;
    body.querySelectorAll('[data-fpf]').forEach(b => b.onclick = () => { S.fpFiltro = b.dataset.fpf; abrirPagoAberto(); });
  }

  /* ---------- Pendências do confronto ---------- */
  function category(desc, amount) {
    const s = String(desc || '').toUpperCase();
    if (/TARIFA|TAXA|IOF|JUROS|ENCARGO|PACOTE DE SERV|MANUT/.test(s)) return 'Tarifas, juros e encargos';
    if (/TRANSF.*ENTRE|ENTRE CONTAS|APLICA|RESGATE|INVEST/.test(s)) return 'Transferências e aplicações';
    return (toNum(amount) || 0) > 0 ? 'Entradas' : 'Saídas';
  }
  function sideTable(rows, descOf, extraOf) {
    const vis = rows.filter(x => matches(descOf(x), x.amount, x.document));
    if (!vis.length) return `<p class="empty-state">${rows.length ? 'Nada encontrado na busca.' : 'Nenhuma pendência deste lado.'}</p>`;
    const by = new Map(); for (const x of vis) { const c = category(descOf(x), x.amount); if (!by.has(c)) by.set(c, []); by.get(c).push(x); }
    const order = ['Entradas', 'Saídas', 'Transferências e aplicações', 'Tarifas, juros e encargos'];
    return `<table><thead><tr><th>Data</th><th>Descrição</th><th class="v">Valor</th></tr></thead><tbody>${[...by.entries()].sort((a, b) => order.indexOf(a[0]) - order.indexOf(b[0])).map(([cat, list]) =>
      `<tr class="cat"><td colspan="2">${esc(cat)} · ${list.length}</td><td class="v">${money(list.reduce((n, x) => n + cents(x.amount), 0) / 100)}</td></tr>` +
      list.map(x => `<tr><td class="d">${date(x.date)}</td><td class="desc">${esc(descOf(x))}${extraOf ? `<small>${esc(extraOf(x))}</small>` : ''}</td><td class="v ${sign(x.amount)}">${money(x.amount)}</td></tr>`).join('')).join('')}</tbody></table>`;
  }
  function panelPending(d) {
    const sum = l => money(l.reduce((n, x) => n + cents(x.amount), 0) / 100);
    const lotes = ((S.review && S.review.residual) || []).filter(x => x.tipo === 'LOTE_DO_DIA');
    const blocoLotes = lotes.length ? `<section class="block lotes"><div class="block-head"><h3>Lotes do dia que fecham no total (${lotes.length})</h3><span class="small muted">pagamentos em lote (SISPAG, folha) juntam vários títulos num só débito</span></div>
      <div class="lotes-list">${lotes.map(x => `<div><b>${esc(date(x.date))}</b><span>${x.bank_rows.length} do banco = ${x.finance_rows.length} do financeiro</span><span class="num">${money(x.bank_total)}</span>${cents(x.diferenca) ? `<span class="num near">dif. ${money(x.diferenca)}</span>` : '<span class="muted">exato</span>'}</div>`).join('')}</div></section>` : '';
    return `<p class="small muted">O que o confronto extrato × financeiro não conseguiu parear. Mesma data e valor, somas no mesmo dia, lotes do dia e diferenças de centavos já são pareados automaticamente.</p>${blocoLotes}<div class="split">
      <section class="block"><div class="block-head"><h3>No banco, sem lançamento no financeiro (${d.onlyBank.length})</h3><span class="num">${sum(d.onlyBank)}</span></div>${sideTable(d.onlyBank, x => x.description, x => x.document ? 'Doc. ' + x.document : '')}</section>
      <section class="block"><div class="block-head"><h3>No financeiro, sem movimento no banco (${d.onlyFin.length})</h3><span class="num">${sum(d.onlyFin)}</span></div>${sideTable(d.onlyFin, x => x.description, x => [x.document && 'Doc. ' + x.document, x.origin].filter(Boolean).join(' · '))}</section></div>`;
  }

  /* ---------- ações ---------- */
  function wirePanel() {
    const p = $('panel');
    wireBarra(p);
    p.querySelectorAll('[data-lf]').forEach(b => b.onclick = () => { S.lfilter = b.dataset.lf; S.lpicked.clear(); S.editing = null; renderPanel(); });
    p.querySelectorAll('[data-lado]').forEach(b => b.onclick = () => { S.lado = b.dataset.lado; S.lpicked.clear(); try { localStorage.setItem('dmf.conciliar.lado', S.lado); } catch (_) {} renderPanel(); });
    p.querySelectorAll('[data-view]').forEach(b => b.onclick = () => { S.view = b.dataset.view; S.kf = ''; try { localStorage.setItem('dmf.conciliar.view', S.view); } catch (_) {} renderPanel(); });
    p.querySelectorAll('[data-gtog]').forEach(b => b.onclick = () => { const g = S._vg[+b.dataset.gtog]; if (!g) return; S.gopen.has(g.key) ? S.gopen.delete(g.key) : S.gopen.add(g.key); S.kf = 'g:' + b.dataset.gtog; renderPanel(); });
    p.querySelectorAll('[data-gpick]').forEach(cb => cb.onchange = () => { const g = S._vg[+cb.dataset.gpick]; if (!g) return; for (const x of g.abertos) cb.checked ? S.lpicked.add(x.bank_row) : S.lpicked.delete(x.bank_row); renderPanel(); });
    p.querySelectorAll('[data-gok]').forEach(b => b.onclick = () => aprovarGrupo(+b.dataset.gok));
    p.querySelectorAll('input[id^=gacc]').forEach(i => i.addEventListener('keydown', e => { if (e.key === 'Enter' && $('acctPop').hidden) aprovarGrupo(+i.id.slice(4)); }));
    p.querySelectorAll('[data-kf]').forEach(r => r.addEventListener('mousedown', () => { if (S.kf !== r.dataset.kf) { p.querySelectorAll('.kf').forEach(e => e.classList.remove('kf')); r.classList.add('kf'); S.kf = r.dataset.kf; } }));
    p.querySelectorAll('[data-ag]').forEach(b => b.onclick = () => agente(b.dataset.ag));
    p.querySelectorAll('[data-lpick]').forEach(cb => cb.onchange = () => { const k = +cb.dataset.lpick; cb.checked ? S.lpicked.add(k) : S.lpicked.delete(k); syncBtn(); });
    const ga = $('gAll'); if (ga) ga.onchange = () => { for (const g of S._vg || []) for (const x of g.abertos) ga.checked ? S.lpicked.add(x.bank_row) : S.lpicked.delete(x.bank_row); renderPanel(); };
    const la = $('lpAll'); if (la) la.onchange = () => { p.querySelectorAll('[data-lpick]').forEach(cb => { cb.checked = la.checked; const k = +cb.dataset.lpick; la.checked ? S.lpicked.add(k) : S.lpicked.delete(k); }); syncBtn(); };
    const ar = $('approveReady'); if (ar) ar.onclick = () => {
      approveRows((S._vis || []).filter(x => !isDone(x) && contaEfetiva(x)).map(x => x.bank_row));   // também o que está dentro de grupos fechados
    };
    p.querySelectorAll('[data-unapprove]').forEach(b => b.onclick = () => unapproveOne(+b.dataset.unapprove));
    p.querySelectorAll('[data-split]').forEach(b => b.onclick = () => openSplit(+b.dataset.split));
    p.querySelectorAll('[data-export]').forEach(b => b.onclick = () => download(b.dataset.export, b));
    const fpb = p.querySelector('#fornPago'); if (fpb) fpb.onclick = () => abrirPagoAberto();
    const ccb = p.querySelector('#ccAprov'); if (ccb) ccb.onclick = () => ccAprovados();
    const cr = $('clientReply'); if (cr) cr.onchange = async () => {
      const file = cr.files[0]; cr.value = ''; if (!file) return;
      try {
        const f = new FormData(); f.append('file', file);
        const r = await api(M() + '/pendencias/import', { method: 'POST', body: f });
        window.SVToast(`${plur(r.saved, 'resposta', 'respostas')} do cliente ${plw(r.saved, 'importada', 'importadas')}` + (r.rejected ? ` · ${plur(r.rejected, 'linha ignorada', 'linhas ignoradas')}: data ou valor não conferem com o extrato.` : '.'));
        await autoRun(true);
      } catch (e) { window.SVToast(e.message, 'erro'); }
    };
    p.querySelectorAll('[data-one]').forEach(b => b.onclick = () => approve([{ bank_row: +b.dataset.one, contra: S.draft[+b.dataset.one] || undefined }]));
    p.querySelectorAll('[data-edit]').forEach(b => b.onclick = () => { S.editing = +b.dataset.edit; renderPanel(); const i = $('ct' + S.editing); if (i) { i.focus(); i.select(); } });
    p.querySelectorAll('[data-cancel]').forEach(b => b.onclick = () => { S.editing = null; renderPanel(); });
    p.querySelectorAll('[data-save]').forEach(b => b.onclick = () => saveManual(+b.dataset.save));
    p.querySelectorAll('input[id^=ct]').forEach(i => i.addEventListener('keydown', e => { if (e.key === 'Enter' && $('acctPop').hidden) saveManual(+i.id.slice(2)); }));
    p.querySelectorAll('[data-nat]').forEach(b => b.onclick = () => natDefine(+b.dataset.nat));
    p.querySelectorAll('[data-go]').forEach(b => b.onclick = () => { S.setupOpen = true; renderSetup(); const st = document.querySelector(`[data-step=${b.dataset.go}]`); if (st) st.scrollIntoView({ behavior: 'smooth', block: 'start' }); });
    p.querySelectorAll('[data-del-rule]').forEach(b => b.onclick = async () => { try { await api(M() + '/rules/' + enc(b.dataset.delRule), { method: 'DELETE' }); window.SVToast('Regra removida.'); await reloadAll(); } catch (e) { window.SVToast(e.message, 'erro'); } });
  }
  const byRow = r => S.motor.items.find(i => i.bank_row === r);
  // v3.0.87: botões da barra de seleção (religados também quando só a barra é redesenhada)
  function wireBarra(p) {
    const ul = $('undoLast'); if (ul) ul.onclick = desfazer;
    const ap = $('approvePicked'); if (ap) ap.onclick = () => approveRows([...S.lpicked].filter(r => !isDone(byRow(r))));
    p.querySelectorAll('#pickClear').forEach(b => b.onclick = () => { S.lpicked.clear(); renderPanel(); });
    const up = $('unapprovePicked'); if (up) up.onclick = () => unapproveRows([...S.lpicked].filter(r => isDone(byRow(r))));
    const bf = $('bulkFill'); if (bf) bf.onclick = () => {
      const v = ($('bulkAcc').value || '').trim(); if (!v) { window.SVToast('Escolha a conta para preencher.', 'erro'); $('bulkAcc').focus(); return; }
      let n = 0; for (const r of S.lpicked) { const x = byRow(r); if (x && !isDone(x)) { S.draft[r] = v; n++; } }
      renderPanel(); window.SVToast(`Conta ${v} preenchida em ${plur(n, 'lançamento', 'lançamentos')}. Confira e aprove.`);
    };
  }
  /* v3.0.87: marcar uma linha só muda o "selecionar todos" e a barra de seleção. Redesenhar a tabela inteira custava
     1,5 s por clique num extrato de 900 linhas num PC comum. Na visão agrupada a marca do grupo também depende da
     seleção: lá continua o redesenho completo. */
  function syncBtn() {
    const p = $('panel'), bar = p.querySelector('.actbar');
    if (S.tab !== 'lanc' || S.view === 'grupos' || !bar || !S.motor || !S._vis) { renderPanel(); return; }
    const L = S.motor.items, vis = S._vis;
    const selectable = S.lfilter === 'apr' ? vis.filter(isDone) : vis.filter(x => !isDone(x));
    const pickedOpen = [...S.lpicked].filter(r => { const x = L.find(i => i.bank_row === r); return x && !isDone(x); });
    const pickedDone = [...S.lpicked].filter(r => { const x = L.find(i => i.bank_row === r); return x && isDone(x); });
    const la = $('lpAll'); if (la) la.checked = !!(selectable.length && selectable.every(x => S.lpicked.has(x.bank_row)));
    const t = document.createElement('div'); t.innerHTML = barraAcao(pickedOpen, pickedDone);
    const nova = t.firstElementChild, foco = document.activeElement && bar.contains(document.activeElement);
    const digitada = $('bulkAcc') ? $('bulkAcc').value : '';
    bar.replaceWith(nova); wireBarra(p);
    if (digitada && $('bulkAcc')) $('bulkAcc').value = digitada;   // a conta já digitada não some ao marcar outra linha
    if (foco && $('bulkAcc')) $('bulkAcc').focus();
  }
  async function decide(action, items) {
    for (let i = 0; i < items.length; i += 5000) {
      let lote = items.slice(i, i + 5000);
      const envia = () => api(M() + '/decision', { method: 'POST', json: { bank_upload_id: S.review.bank_upload_id, finance_source_id: S.review.finance_source_id, action, items: lote } });
      try { await envia(); }
      catch (e) {
        // v3.0.104: conta de resultado pede centro de custo (empresas que usam CC, como nas provisões e na folha)
        if (e.codigo !== 'CENTRO_CUSTO' || action !== 'APROVAR') throw e;
        const ccs = await ccDialog(e.detail.faltam, e.detail.centros, 'Aprovar');
        if (!ccs) throw new Error('Aprovação cancelada: as contas de resultado precisam do centro de custo.');
        lote = lote.map(it => ccs[it.bank_row] ? { ...it, ccs: { ...(it.ccs || {}), ...ccs[it.bank_row] } } : it);
        await envia();
      }
    }
  }
  /* v3.0.104: centro de custo por lançamento (conta de resultado). faltam: [{bank_row, linha, conta, nome, valor, data, historico, sugestao}] */
  function ccDialog(faltam, centros, rotulo) {
    return new Promise(resolve => {
      let d = $('ccDialog');
      if (!d) { d = document.createElement('dialog'); d.id = 'ccDialog'; d.className = 'dialog wide cc-dlg'; d.setAttribute('aria-labelledby', 'ccTitle'); document.body.appendChild(d); }
      const lista = `<datalist id="ccList">${(centros || []).map(c => `<option value="${esc(c.code)}">${esc(c.code)} ${esc(c.nome || '')}</option>`).join('')}</datalist>`;
      const nomeCc = c => { const x = (centros || []).find(k => k.code === String(c).trim()); return x ? x.nome : ''; };
      d.innerHTML = `<form method="dialog"><h2 id="ccTitle">Centro de custo dos lançamentos</h2>
        <p class="small muted">${plur(faltam.length, 'lançamento usa', 'lançamentos usam')} conta de resultado. Informe o centro de custo, como nas provisões e na folha. Ao preencher um, os outros da mesma conta ainda vazios recebem o mesmo.</p>
        <div class="cc-todos"><label>Mesmo centro para todos os vazios <input id="ccTodos" list="ccList" inputmode="numeric" maxlength="9" autocomplete="off" placeholder="código"></label><button type="button" class="btn ghost small" id="ccAplica">Aplicar</button></div>
        <div class="cc-scroll"><table class="cc-t"><thead><tr><th>Data</th><th>Conta</th><th>Histórico</th><th class="v">Valor</th><th>Centro de custo</th></tr></thead><tbody>
        ${faltam.map((f, i) => `<tr><td>${esc(String(f.data || '').split('-').reverse().join('/'))}</td><td><b class="num">${esc(f.conta)}</b> <small>${esc(f.nome || '')}</small></td><td class="small">${esc(String(f.historico || '').slice(0, 90))}</td><td class="v num">${money(f.valor)}</td>
          <td><input class="cc-in" data-i="${i}" data-conta="${esc(f.conta)}" list="ccList" inputmode="numeric" maxlength="9" autocomplete="off" value="${esc(f.sugestao || '')}" aria-label="Centro de custo do lançamento de ${esc(f.data)}"><small class="cc-nome">${esc(nomeCc(f.sugestao || ''))}</small></td></tr>`).join('')}
        </tbody></table></div>${lista}
        <p class="err small" id="ccErr" hidden></p>
        <div class="dialog-actions"><button value="cancel" class="btn ghost" formnovalidate>Cancelar</button><button value="ok" class="btn primary" id="ccOk">${esc(rotulo)} com os centros de custo</button></div></form>`;
      const ins = [...d.querySelectorAll('.cc-in')];
      const mostra = inp => { inp.nextElementSibling.textContent = nomeCc(inp.value); };
      ins.forEach(inp => inp.addEventListener('change', () => { const v = inp.value.trim(); mostra(inp);
        if (v) ins.forEach(o => { if (o !== inp && !o.value.trim() && o.dataset.conta === inp.dataset.conta) { o.value = v; mostra(o); } }); }));
      d.querySelector('#ccAplica').onclick = () => { const v = $('ccTodos').value.trim(); if (!v) return; ins.forEach(o => { if (!o.value.trim()) { o.value = v; mostra(o); } }); };
      let ok = false;
      d.querySelector('#ccOk').onclick = ev => {
        const vazio = ins.find(o => !/^\d{1,9}$/.test(o.value.trim()));
        if (vazio) { ev.preventDefault(); $('ccErr').hidden = false; $('ccErr').textContent = 'Preencha o código numérico do centro de custo em todos os lançamentos.'; vazio.focus(); return; }
        ok = true;
      };
      d.onclose = () => {
        if (!ok || d.returnValue === 'cancel') { resolve(null); return; }
        const out = {};
        faltam.forEach((f, i) => { (out[f.bank_row] = out[f.bank_row] || {})[f.linha] = ins[i].value.trim(); });
        resolve(out);
      };
      d.showModal(); (ins.find(o => !o.value) || ins[0] || d).focus();
    });
  }
  async function ccAprovados() {
    try {
      const r = await api(M() + '/centros-custo?' + S.q);
      if (!r.pendentes.length) { window.SVToast('Todos os lançamentos aprovados já têm centro de custo.'); return; }
      const faltam = r.pendentes.map(p => ({ ...p, sugestao: r.sugestao[p.conta] || '' }));
      const ccs = await ccDialog(faltam, r.centros, 'Salvar');
      if (!ccs) return;
      await api(M() + '/centro-custo', { method: 'POST', json: { bank_upload_id: r.bank_upload_id, itens: Object.entries(ccs).map(([row, m]) => ({ bank_row: +row, ccs: m })) } });
      window.SVToast(`Centro de custo gravado em ${plur(faltam.length, 'lançamento', 'lançamentos')}.`); await autoRun(true, true);
    } catch (e) { window.SVToast(e.message, 'erro'); }
  }
  async function approve(items, quiet) {
    try {
      await comConta(() => decide('APROVAR', items));
      S.undo = items.map(it => it.bank_row);
      if (!quiet) toastUndo(`${plur(items.length, 'lançamento aprovado', 'lançamentos aprovados')}.`);
      for (const it of items) delete S.draft[it.bank_row];
      S.lpicked.clear(); S.editing = null; await autoRun(true, true); return true;
    } catch (e) { window.SVToast(e.message, 'erro'); await autoRun(true, true); return false; }
  }
  async function approveRows(rows) {
    const com = rows.filter(r => contaEfetiva(byRow(r))), sem = rows.length - com.length;
    if (!com.length) { window.SVToast('Nenhum dos selecionados tem conta. Use "Preencher com a conta" primeiro.', 'erro'); return; }
    if (await approve(com.map(r => ({ bank_row: r, contra: S.draft[r] || undefined })), true))
      toastUndo(`${plur(com.length, 'lançamento aprovado', 'lançamentos aprovados')}` + (sem ? ` · ${sem} sem conta ficaram de fora.` : '.'));
  }
  async function unapproveRows(rows, quiet) {
    if (!rows.length) return false;
    try { await decide('REABRIR', rows.map(r => ({ bank_row: r }))); }
    catch (e) { window.SVToast(e.message, 'erro'); return false; }
    if (!quiet) window.SVToast(`${plur(rows.length, 'lançamento desaprovado', 'lançamentos desaprovados')}: saíram do arquivo e voltaram para a sugestão do motor.`);
    S.lpicked.clear(); S.editing = null; await autoRun(true); return true;
  }
  async function unapproveOne(row) {
    const x = byRow(row); if (!x) return;
    const pat = patternOf(x), sg = sgnOf(x), contra = contraOf(x), party = normTxt(x.party);
    if (!(await unapproveRows([row], true))) return;
    window.SVToast('Lançamento desaprovado: saiu do arquivo e voltou para a sugestão do motor.');
    const parecidos = S.motor.items.filter(i => isDone(i) && i.bank_row !== row && sgnOf(i) === sg && contraOf(i) === contra
      // cliente/fornecedor: parecido = mesma pessoa; demais: mesmo trecho de histórico
      && (['CLIENTE', 'FORNECEDOR'].includes(x.layer) && party ? normTxt(i.party) === party : (pat.length >= 3 && patternOf(i) === pat)));
    if (!parecidos.length) return;
    const escolhidos = await listDialog(`Desaprovar também ${plur(parecidos.length, 'lançamento parecido', 'lançamentos parecidos')}?`,
      `Aprovados com a mesma conta <b>${esc(contra)} · ${esc(S.accNames[contra] || '')}</b> e histórico parecido com "${esc(x.description)}".`, parecidos, 'Desaprovar selecionados');
    if (escolhidos.length) await unapproveRows(escolhidos);
  }
  // lista com caixas de seleção no diálogo do sugestor; devolve as linhas marcadas
  /* v3.0.1: desmembrar o movimento do banco em várias contas; a contrapartida é sempre o banco */
  function openSplit(row) {
    const x = byRow(row); if (!x) return;
    const done = isDone(x), alvo = Math.abs(cents(x.amount));
    const rot = p => [p.pessoa || p.descricao, p.operacao, p.situacao].filter(Boolean).join(' · ') + (p.conta ? '' : (p.motivo ? ' — ' + p.motivo : ''));
    const base = (ehLote(x) && !S.draft[x.bank_row] ? x.lote_fin.map((p, i) => ({ conta: (x.partes && x.partes[i] && x.partes[i].conta) || p.conta, valor: (x.partes && x.partes[i] && x.partes[i].valor) || p.valor, historico: p.historico, rotulo: rot(p) })) : null)
      || partesOf(x) || [{ conta: contaEfetiva(x), valor: (alvo / 100).toFixed(2), historico: '' }, { conta: '', valor: '', historico: '' }];
    editarPartes({
      done, alvo, base, titulo: done ? 'Lançamento desmembrado' : ehLote(x) ? `Desmembrar pelo financeiro (${x.lote_fin.length} lançamentos)` : 'Desmembrar lançamento',
      resumo: `${esc(dateFull(x.date))} · ${esc(x.description)} · <b class="num">${esc(money(x.amount))}</b>` +
        (x.darf ? `<br>${esc(x.reason || '')}` : '') +
        (done ? '<br>Para alterar, desaprove o lançamento primeiro.' : '<br>Cada parte vai para uma conta e tem o banco como contrapartida. A soma precisa fechar com o valor do banco.'),
      salvar: partes => comConta(() => decide('APROVAR', [{ bank_row: row, partes }])),
      depois: async partes => {
        delete S.draft[row];
        toastUndo(`Lançamento desmembrado em ${partes.length} contas e aprovado.`); S.undo = [row];
        S.editing = null; await autoRun(true);
      }
    });
  }
  function centavosPartes909(v) {
    const texto = String(v ?? '').trim();
    if (!/^(?:(?:\d+|\d{1,3}(?:\.\d{3})+)(?:,\d{1,2})?|\d+\.\d{1,2})$/.test(texto)) return 0;
    const normal = /^\d{1,3}(?:\.\d{3})+$/.test(texto) ? texto.replace(/\./g, '') : texto;
    const n = cents(normal);
    return Number.isSafeInteger(n) ? n : 0;
  }
  function editarPartes({ done = false, alvo, base, titulo, resumo, salvar, depois, fixa = '' }) {
    const dlg = $('splitDialog'), em909 = !!fixa, emCentavos = em909 ? centavosPartes909 : cents;
    const origem = em909 ? 'lançamento original' : 'banco';
    let salvando = false;
    $('splitTitle').textContent = titulo;
    $('splitMov').innerHTML = resumo;
    $('splitOk').textContent = em909 ? 'Salvar desmembramento' : 'Aprovar desmembrado';
    const fmt = v => v === '' || v == null ? '' : BRL.format(toNum(v));
    const linha = (p, i) => done
      ? `<div class="split-row split-ro"><span><b class="num">${esc(p.conta)}</b> ${esc(S.accNames[p.conta] || '')}</span><span class="v-in num">${esc(money(p.valor))}</span><span class="muted">${esc(p.historico || '')}</span><span></span></div>`
      : `<div class="split-row" data-sp="${i}">${acct('sp' + i, p.conta, '', { placeholder: 'Conta', aria: 'Conta da parte ' + (i + 1), dados: em909 ? { 'acct-909': '', 'acct-909-fixa': fixa } : {} })}
          <input class="v-in" inputmode="decimal" autocomplete="off" placeholder="0,00" aria-label="Valor da parte ${i + 1}" value="${esc(fmt(p.valor))}">
          <input class="h-in" maxlength="200" autocomplete="off" placeholder="Histórico (opcional)" aria-label="Histórico da parte ${i + 1}" value="${esc(p.historico || '')}">
          <button type="button" class="rm" aria-label="Remover parte ${i + 1}" title="Remover">×</button>${p.rotulo ? `<small class="sp-rot">${esc(p.rotulo)}</small>` : ''}</div>`;
    const ler = () => [...$('splitRows').querySelectorAll('[data-sp]')].map(r => ({ conta: (r.querySelector('[data-acct]').value || '').trim(),
      valor: r.querySelector('.v-in').value.trim(), historico: r.querySelector('.h-in').value.trim(), rotulo: (r.querySelector('.sp-rot') || {}).textContent || '' }));
    const desenhar = partes => {
      $('splitRows').innerHTML = (done ? '' : '<div class="split-head"><span>Conta</span><span>Valor</span><span>Histórico</span><span></span></div>') + partes.map(linha).join('');
      $('splitRows').querySelectorAll('.rm').forEach((b, i) => b.onclick = () => { const l = ler(); if (l.length <= 2) { window.SVToast('São pelo menos 2 partes. Para uma conta só, use Aprovar.', 'erro'); return; } l.splice(i, 1); desenhar(l); saldo(); });
      $('splitRows').querySelectorAll('.v-in, [data-acct]').forEach(i => { i.addEventListener('input', saldo); i.addEventListener('blur', () => setTimeout(saldo, 0)); });
      $('splitRows').querySelectorAll('.v-in').forEach(i => i.addEventListener('blur', () => {
        if (em909) { const valor = emCentavos(i.value); if (valor > 0) i.value = BRL.format(valor / 100); }
        else if (toNum(i.value) !== null) i.value = BRL.format(toNum(i.value));
      }));
    };
    const saldo = () => {
      if (done) { $('splitSaldo').textContent = ''; return true; }
      const l = ler(), soma = l.reduce((n, p) => n + emCentavos(p.valor), 0), falta = alvo - soma, el = $('splitSaldo');
      const ok = falta === 0 && l.every(p => p.conta && emCentavos(p.valor) > 0);
      el.className = 'split-saldo ' + (falta === 0 ? 'ok' : 'falta');
      el.textContent = falta === 0 ? (ok ? `Fecha com o ${origem}.` : `Fecha com o ${origem}. Falta escolher conta ou valor em alguma parte.`)
        : falta > 0 ? `Falta distribuir ${money(falta / 100)}` : `Passou ${money(-falta / 100)} do valor do ${origem}`;
      $('splitOk').disabled = salvando || (em909 ? !ok : falta !== 0);
      return ok;
    };
    desenhar(base);
    $('splitRows').addEventListener('acct:pick', saldo);
    $('splitAdd').hidden = done; $('splitOk').hidden = done; $('splitErr').hidden = true;
    $('splitAdd').onclick = () => {
      const l = ler(), soma = l.reduce((n, p) => n + emCentavos(p.valor), 0), falta = alvo - soma;
      l.push({ conta: '', valor: falta > 0 ? (falta / 100).toFixed(2) : '', historico: '' }); desenhar(l); saldo();
      const ult = $('splitRows').querySelector('[data-sp]:last-child [data-acct]'); if (ult) ult.focus();
    };
    saldo();
    const pop = $('acctPop'); dlg.appendChild(pop);           // a lista de contas precisa ficar acima do diálogo
    dlg.oncancel = e => { if (salvando) e.preventDefault(); };
    dlg.onclose = () => { $('splitRows').removeEventListener('acct:pick', saldo); popClose(); document.body.appendChild(pop); };
    // Enter num campo não fecha o diálogo (o primeiro botão do formulário é Cancelar): vai para o próximo campo
    $('splitForm').onkeydown = ev => {
      if (ev.key !== 'Enter' || ev.target.tagName !== 'INPUT' || !$('acctPop').hidden) return;
      ev.preventDefault();
      const campos = [...$('splitRows').querySelectorAll('input')], i = campos.indexOf(ev.target);
      if (i >= 0 && i < campos.length - 1) campos[i + 1].focus(); else if (!$('splitOk').disabled) $('splitOk').click();
    };
    $('splitForm').onsubmit = async ev => {
      if (ev.submitter && ev.submitter.value === 'cancel' && !salvando) return;
      ev.preventDefault();
      if (salvando) return;
      if (!saldo()) { $('splitErr').textContent = 'Escolha a conta e o valor de cada parte.'; $('splitErr').hidden = false; return; }
      $('splitErr').hidden = true;
      const partes = ler().map(p => ({ conta: p.conta, valor: (emCentavos(p.valor) / 100).toFixed(2), historico: p.historico || '' }));
      salvando = true;
      $('splitOk').disabled = true;
      try {
        await salvar(partes);
        dlg.close();
      } catch (e) {
        $('splitErr').textContent = e.message;
        $('splitErr').hidden = false;
        return;
      } finally {
        salvando = false;
        saldo();
      }
      await depois?.(partes);
    };
    dlg.showModal();
    // o diálogo foca o primeiro campo sozinho e isso abriria a lista de contas: foca onde falta preencher, ou o botão
    const f = done ? null : [...$('splitRows').querySelectorAll('[data-acct]')].find(i => !i.value);
    if (f) f.focus(); else { (done ? dlg.querySelector('[value=cancel]') : $('splitOk')).focus(); clearTimeout(Pop.timer); Pop.seq++; popClose(); }
  }
  function listDialog(title, text, rows, okLabel) {
    return new Promise(resolve => {
      const dlg = $('smartDialog');
      $('smartTitle').textContent = title; $('smartText').innerHTML = text; $('smartRule').innerHTML = '';
      $('smartList').innerHTML = `<label class="check all"><input type="checkbox" id="smAll" checked> <span>Selecionar todos</span></label><table class="mini smart"><tbody>${rows.map(h => `<tr><td><input type="checkbox" data-sm="${h.bank_row}" checked aria-label="Incluir"></td><td class="d">${date(h.date)}</td><td>${esc(h.description)}<small> ${esc(h.party)}</small></td><td class="v ${sign(h.amount)}">${money(h.amount)}</td><td class="muted small">${esc(contraOf(h))}</td></tr>`).join('')}</tbody></table>`;
      $('smAll').onchange = () => $('smartList').querySelectorAll('[data-sm]').forEach(c => { c.checked = $('smAll').checked; });
      $('smartOk').textContent = okLabel;
      dlg.returnValue = ''; dlg.showModal();
      dlg.onclose = () => resolve(dlg.returnValue === 'ok' ? [...$('smartList').querySelectorAll('[data-sm]:checked')].map(c => +c.dataset.sm) : []);
    });
  }
  // v3.0.1: na hora de gerar o TXT, escolhe o usuário gravado nos lotes (padrão da empresa ou o próprio usuário do sistema contábil)
  async function escolherUsuario() {
    const dlg = $('usrDialog'), padrao = ((S.cfg && S.cfg.export) || {}).usuario || 'GERENTE';
    let meu = '';
    try { meu = (await api('/api/v11/meu-usuario-dominio')).usuario || ''; } catch (_) {}
    let modo = 'padrao'; try { modo = localStorage.getItem('sv.dominio.usuario.modo') || (meu ? 'meu' : 'padrao'); } catch (_) {}
    $('usrPadrao').textContent = padrao; $('usrMeu').value = meu; $('usrErr').hidden = true;
    // v3.0.49: período do arquivo = mês principal do extrato (o usuário pode mudar)
    { const ds = (S.motor && S.motor.items || []).map(x => String(x.date).slice(0, 10)).filter(Boolean).sort();
      if (ds.length) { const cont = {}; ds.forEach(d => { cont[d.slice(0, 7)] = (cont[d.slice(0, 7)] || 0) + 1; });
        const m = Object.keys(cont).sort((a, b) => cont[b] - cont[a] || (a < b ? -1 : 1))[0], fimM = new Date(Date.UTC(+m.slice(0, 4), +m.slice(5), 0)).toISOString().slice(0, 10);
        $('expIni').value = m + '-01'; $('expFim').value = fimM; }
      $('expRepetir').checked = false; $('expTodas').checked = false; }
    dlg.querySelectorAll('[name=usrModo]').forEach(r => { r.checked = r.value === modo; });
    const sync = () => { const m = dlg.querySelector('[name=usrModo]:checked').value === 'meu', v = $('usrMeu').value.trim();
      $('usrMeu').disabled = !m; $('usrGuardar').disabled = !m; $('usrAviso').hidden = !(m && v.length > 7); };
    dlg.querySelectorAll('[name=usrModo]').forEach(r => r.onchange = () => { sync(); if (r.checked && r.value === 'meu') $('usrMeu').focus(); });
    $('usrMeu').oninput = () => { $('usrMeu').value = $('usrMeu').value.toUpperCase(); sync(); };
    sync();
    $('usrPrevia').onclick = () => {
      if (!$('expIni').value || !$('expFim').value || $('expFim').value < $('expIni').value) { $('usrErr').textContent = 'Informe o período para ver a prévia.'; $('usrErr').hidden = false; return; }
      abrirPrevia($('expIni').value, $('expFim').value);
    };
    return new Promise(resolve => {
      $('usrForm').onsubmit = async ev => {
        if (ev.submitter && ev.submitter.value === 'cancel') { resolve(null); return; }
        ev.preventDefault();
        const m = dlg.querySelector('[name=usrModo]:checked').value, v = $('usrMeu').value.trim().toUpperCase();
        if (m === 'meu' && !/^[A-Z0-9][A-Z0-9 ._-]{0,29}$/.test(v)) { $('usrErr').textContent = 'Informe seu usuário do sistema contábil: até 30 caracteres, letras e números.'; $('usrErr').hidden = false; $('usrMeu').focus(); return; }
        try { localStorage.setItem('sv.dominio.usuario.modo', m); } catch (_) {}
        if (m === 'meu' && $('usrGuardar').checked && v !== meu) { try { await api('/api/v11/meu-usuario-dominio', { method: 'POST', json: { usuario: v } }); } catch (_) {} }
        if (!$('expIni').value || !$('expFim').value || $('expFim').value < $('expIni').value) { $('usrErr').textContent = 'Informe o período: a data final não pode ser antes da inicial.'; $('usrErr').hidden = false; $('expIni').focus(); return; }
        S.expPer = { inicio: $('expIni').value, fim: $('expFim').value, repetir: $('expRepetir').checked ? 1 : 0, todas: $('expTodas').checked };
        dlg.close(); resolve(m === 'meu' ? v : padrao);
      };
      dlg.onclose = () => resolve(null);
      dlg.showModal(); (dlg.querySelector('[name=usrModo]:checked').value === 'meu' ? $('usrMeu') : $('usrOk')).focus();
    });
  }
  // v3.0.127: prévia do balancete — como ficam as contas se este arquivo for importado (só leitura)
  const SIT = { banco: 'Banco × extrato', deveria_zerar: 'Deveria zerar', invertida_nova: 'Fica contra a natureza',
    participante_invertido: 'Fornecedor/cliente invertido', invertida_ja: 'Já estava invertida' };
  const dc = v => { const n = toNum(v); if (n === null) return '—'; const t = BRL.format(Math.abs(n)).replace('R$', '').trim(); return n > 0 ? t + ' D' : n < 0 ? t + ' C' : '0,00'; };
  async function abrirPrevia(ini, fim) {
    const dlg = $('previaDialog'), corpo = $('previaCorpo');
    corpo.innerHTML = '<p class="muted">Calculando…</p>'; $('previaBase').textContent = '';
    if (!dlg.open) dlg.showModal();
    let r;
    try { r = await api(M() + '/previa-balancete?' + S.q + `&inicio=${ini}&fim=${fim}`); }
    catch (e) { corpo.innerHTML = `<p class="err">${esc(e.message)}</p>`; return; }
    const d = s => String(s || '').slice(0, 10).split('-').reverse().join('/');
    $('previaBase').textContent = r.base
      ? `Base: Balancete do sistema contábil até ${d(r.base.fim)} (${r.base.arquivo}) + ${plur(r.lancamentos_deste_arquivo, 'lançamento aprovado deste arquivo', 'lançamentos aprovados deste arquivo')}` +
        (r.lancamentos_outras_contas ? ` + ${plur(r.lancamentos_outras_contas, 'aprovado', 'aprovados')} das outras contas desde o balancete` : '') + ` · período ${d(r.periodo.inicio)} a ${d(r.periodo.fim)}.`
      : `Período ${d(r.periodo.inicio)} a ${d(r.periodo.fim)} · ${plur(r.lancamentos_deste_arquivo, 'lançamento aprovado', 'lançamentos aprovados')}.`;
    const render = () => {
      const so = $('previaSoAlerta').checked, rs = r.resumo || {};
      const contas = (r.contas || []).filter(x => !so || x.situacao);
      const chips = Object.entries({ deveria_zerar: rs.deveria_zerar, invertida_nova: rs.invertidas_novas, participante_invertido: rs.participantes_invertidos, invertida_ja: rs.invertidas_ja })
        .filter(([, n]) => n).map(([k, n]) => `<span class="previa-chip ${k}">${SIT[k]}: ${n}</span>`).join('');
      const banco = r.banco && r.banco.valido ? `<p class="previa-banco ${Math.abs(toNum(r.banco.diferenca)) >= 0.01 ? 'diverge' : 'ok'}">Conta ${esc(r.banco.conta)} do banco: projetado ${dc(r.banco.projetado)} · extrato ${dc(r.banco.extrato)}${Math.abs(toNum(r.banco.diferenca)) >= 0.01 ? ' · diferença ' + money(r.banco.diferenca) : ' · confere'}</p>` : '';
      const alertas = (r.alertas || []).slice(0, 8).map(a => `<li class="${a.tipo}">${esc(a.texto)}</li>`).join('');
      corpo.innerHTML = (r.aviso ? `<p class="previa-aviso">${esc(r.aviso)}</p>` : '') + banco +
        (chips ? `<div class="previa-chips">${chips}</div>` : (r.base ? '<p class="previa-banco ok">Nenhuma conta movimentada fica fora do esperado.</p>' : '')) +
        (alertas ? `<ul class="previa-alertas">${alertas}${(r.alertas || []).length > 8 ? `<li class="mais">e mais ${(r.alertas.length - 8)} na tabela abaixo</li>` : ''}</ul>` : '') +
        `<div class="previa-tab"><table><thead><tr><th>Conta</th><th>Nome</th>${r.base ? '<th class="n">Antes</th>' : ''}<th class="n">Débitos</th><th class="n">Créditos</th>${r.base ? '<th class="n">Depois</th>' : ''}<th>Ponto de revisão</th></tr></thead><tbody>` +
        (contas.length ? contas.slice(0, 400).map(x => `<tr class="${x.situacao}"><td>${esc(x.conta)}</td><td>${esc(x.nome)}</td>${r.base ? `<td class="n">${dc(x.saldo_antes)}</td>` : ''}<td class="n">${money(x.debitos)}</td><td class="n">${money(x.creditos)}</td>${r.base ? `<td class="n"><b>${dc(x.saldo_depois)}</b></td>` : ''}<td>${SIT[x.situacao] || ''}</td></tr>`).join('')
          : `<tr><td colspan="7" class="muted">${so ? 'Nenhuma conta com ponto de revisão.' : 'Nenhum lançamento aprovado no período.'}</td></tr>`) +
        '</tbody></table></div><p class="small muted">Pontos de revisão, não prova de erro. Nada foi gravado.</p>';
    };
    $('previaSoAlerta').onchange = render;
    render();
  }
  async function download(fmt, btn) {
    let usuario = '';
    if (fmt === 'dominio') { usuario = await escolherUsuario(); if (!usuario) return; }
    btn.disabled = true;
    try {
      const todas = fmt === 'dominio' && S.expPer && S.expPer.todas;     // v3.0.130: todas as contas, um arquivo só
      const url = fmt === 'pendencias' ? M() + '/pendencias.xlsx?' + S.q
        : todas ? M() + `/export-consolidado?usuario=${enc(usuario)}&inicio=${S.expPer.inicio}&fim=${S.expPer.fim}&repetir=${S.expPer.repetir}`
        : M() + '/export?' + S.q + (fmt === 'csv' ? '&formato=csv' : '&usuario=' + enc(usuario) + (S.expPer ? `&inicio=${S.expPer.inicio}&fim=${S.expPer.fim}&repetir=${S.expPer.repetir}` : ''));
      const r = await fetch(url, { credentials: 'same-origin', cache: 'no-store', headers: { 'x-dmf-csrf': S.csrf } });
      if (!r.ok) {
        const b = await r.json().catch(() => ({})); const msg = typeof b.detail === 'string' ? b.detail : 'Não foi possível gerar o arquivo';
        if (/código da empresa/i.test(msg)) { S.setupOpen = true; renderSetup(); const st = document.querySelector('[data-step=empresa]'); if (st) st.scrollIntoView({ behavior: 'smooth' }); const i = $('eCode'); if (i) i.focus(); }
        if (/sem centro de custo/i.test(msg)) { window.SVToast(msg, 'erro'); ccAprovados(); return; }
        window.SVToast(msg, 'erro'); return;
      }
      const blob = await r.blob(), name = (/filename="([^"]+)"/.exec(r.headers.get('content-disposition') || '') || [])[1] || 'lancamentos.txt';
      const a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = name; document.body.appendChild(a); a.click(); a.remove();
      setTimeout(() => URL.revokeObjectURL(a.href), 3000);
      window.SVToast(fmt === 'pendencias' ? `Planilha com ${plur(r.headers.get('x-dmf-linhas') || '', 'lançamento', 'lançamentos')} gerada. O cliente preenche as colunas em amarelo e devolve o mesmo arquivo.` : fmt === 'csv' ? 'Planilha gerada.' : r.headers.get('x-dmf-leiaute') === 'lote_cc' ? `Arquivo do sistema contábil gerado no leiaute de lote com centro de custo (o mesmo das provisões e da folha): ${plur(r.headers.get('x-dmf-lancamentos') || '', 'lançamento', 'lançamentos')}.` : `Arquivo do sistema contábil gerado${todas ? ` com ${plur(r.headers.get('x-dmf-contas') || '', 'conta bancária', 'contas bancárias')}${+r.headers.get('x-dmf-fora') ? ` (${plur(r.headers.get('x-dmf-fora'), 'conta/mês sem extrato ou financeiro ficou', 'contas/meses sem extrato ou financeiro ficaram')} de fora)` : ''}` : ''}: ${plur(r.headers.get('x-dmf-lancamentos') || '', 'lançamento', 'lançamentos')} de ${(r.headers.get('x-dmf-periodo') || '|').split('|').map(d => d.split('-').reverse().join('/')).join(' a ')}, usuário ${r.headers.get('x-dmf-usuario-dominio') || usuario}.${+r.headers.get('x-dmf-ja-exportados') ? ' ' + plur(r.headers.get('x-dmf-ja-exportados'), 'lançamento que já tinha ido para o sistema contábil ficou fora', 'lançamentos que já tinham ido para o sistema contábil ficaram fora') + ' (sem duplicar).' : ''}`);
    } catch (e) { window.SVToast(e.message, 'erro'); } finally { btn.disabled = false; }
  }
  async function saveManual(row) {
    const inp = $('ct' + row), x = S.motor.items.find(i => i.bank_row === row);
    const contra = (inp && inp.value || S.draft[row] || '').trim();
    if (!contra) { window.SVToast('Escolha a conta de contrapartida.', 'erro'); if (inp) inp.focus(); return; }
    const changed = contra !== (x.contra || '');
    if (!(await approve([{ bank_row: row, contra }], true))) return;
    toastUndo('Lançamento aprovado.');
    if (changed) smartSuggest(S.motor.items.find(i => i.bank_row === row) || x, contra);
  }
  function natDefine(i) {
    const g = S._groups[i], inp = $('nat' + i), contra = (inp && inp.value || '').trim();
    if (!g || !contra) { window.SVToast('Escolha a conta para este grupo.', 'erro'); return; }
    smartSuggest(g.items[0], contra, g.key, true);
  }

  /* ---------- sugestor: mesma conta para os parecidos + regra ---------- */
  function smartSuggest(x, contra, pattern, includeSelf) {
    const sgn = toNum(x.amount) > 0 ? '+' : '-';
    // v3.0.139: canal de pagamento (SISPAG, PIX…) com pessoas diferentes: a sugestão vai pela pessoa, nunca pelo canal
    const canal = !pattern && ehCanal(x);
    const analytic = ['CLIENTE', 'FORNECEDOR'].includes(x.layer) || canal;
    const papel = x.layer === 'CLIENTE' || (canal && sgn === '+') ? 'cliente' : 'fornecedor';
    let pat = pattern || patternOf(x);
    const dlg = $('smartDialog');
    $('smartText').innerHTML = `Conta <b>${esc(contra)} · ${esc(S.accNames[contra] || '')}</b> para "${esc(x.description)}".`;
    $('smartRule').innerHTML = analytic
      ? `<label class="check"><input type="checkbox" id="smRule" checked> <span>Usar sempre esta conta para <b>${esc(canal ? pessoaDe(x) : x.party)}</b> (${papel}) nos próximos meses</span></label>`
      : `<div class="smart-rule"><label class="check"><input type="checkbox" id="smRule" checked> <span>Criar regra para os próximos meses: ${sgn === '+' ? 'entradas' : 'saídas'} com histórico contendo</span></label>
         <input id="smPattern" value="${esc(pat)}" aria-label="Palavras da regra"></div>`;
    const draw = () => {
      const hits = analytic ? S.motor.items.filter(i => i !== x && semConta(i) && sgnOf(i) === sgn && (canal ? ehCanal(i) && normTxt(pessoaDe(i)) === normTxt(pessoaDe(x)) : normTxt(i.party) === normTxt(x.party)))
                            : ruleHits(pat, sgn, includeSelf ? null : x);
      $('smartTitle').textContent = hits.length ? `Usar a mesma conta em ${plur(hits.length, 'lançamento parecido', 'lançamentos parecidos')}?` : 'Guardar para os próximos meses?';
      $('smartList').innerHTML = hits.length ? `<label class="check all"><input type="checkbox" id="smAll" checked> <span>Selecionar todos</span></label><table class="mini smart"><tbody>${hits.map(h => `<tr><td><input type="checkbox" data-sm="${h.bank_row}" checked aria-label="Incluir"></td><td class="d">${date(h.date)}</td><td>${esc(h.description)}<small> ${esc(h.party)}</small></td><td class="v ${sign(h.amount)}">${money(h.amount)}</td><td class="muted small">sem conta</td></tr>`).join('')}</tbody></table>`
        : '<p class="small muted">Nenhum outro lançamento sem contrapartida com esse histórico neste extrato.</p>';
      const all = $('smAll'); if (all) all.onchange = () => $('smartList').querySelectorAll('[data-sm]').forEach(c => { c.checked = all.checked; });
      $('smartOk').textContent = hits.length ? 'Aplicar e aprovar' : 'Salvar';
    };
    draw();
    const pi = $('smPattern'); if (pi) pi.oninput = () => { pat = pi.value; draw(); };
    dlg.returnValue = ''; dlg.showModal();
    dlg.onclose = async () => {
      if (dlg.returnValue !== 'ok') { if (includeSelf) window.SVToast('Nada foi alterado.'); return; }
      const rows = [...$('smartList').querySelectorAll('[data-sm]:checked')].map(c => ({ bank_row: +c.dataset.sm, contra }));
      const ruleOn = $('smRule') && $('smRule').checked;
      try {
        if (ruleOn) await comConta(async () => {
          if (analytic) await api(M() + '/parties', { method: 'POST', json: { role: papel, name: canal ? pessoaDe(x) : x.party, account_in: contra, account_out: contra } });
          else if (normTxt(pat).length >= 3) await api(M() + '/rules', { method: 'POST', json: { pattern: normTxt(pat), sign: sgn, account: contra, label: '' } });
        });
        if (rows.length) await approve(rows, true);
        (rows.length ? toastUndo : toast)(`${rows.length ? plur(rows.length, 'lançamento aprovado', 'lançamentos aprovados') : 'Nenhum lançamento alterado'}${ruleOn ? ' e regra salva para os próximos meses' : ''}.`);
        // v3.0.40: approve() já refez a conciliação; refazer de novo aqui dobrava a espera
        if (rows.length) { await refreshConfig(); renderSetup(); } else await reloadAll();
      } catch (e) { window.SVToast(e.message, 'erro'); }
    };
  }

  /* ---------------- eventos ---------------- */
  $('company').addEventListener('change', e => (e.target.value === '__new' ? Promise.resolve(startNewCompany()) : loadCompany(e.target.value)).catch(err => window.SVToast(err.message, 'erro')));
  $('bankAccount').addEventListener('change', e => loadBank(e.target.value).catch(err => window.SVToast(err.message, 'erro')));
  $('setupToggle').addEventListener('click', () => { S.setupOpen = !S.setupOpen; renderSetup(); });
  $('btnCfg').addEventListener('click', () => { if ($('btnCfg').getAttribute('aria-disabled') === 'true') { window.SVToast('Cadastre a empresa para abrir a configuração.', 'erro'); return; } S.setupOpen = !S.setupOpen; renderSetup(); if (S.setupOpen) $('setup').scrollIntoView({ behavior: 'smooth', block: 'start' }); });
  // v1.9: vindo da busca geral (?q=), já abre filtrado
  { const q0 = new URLSearchParams(location.search).get('q'); if (q0) { $('search').value = q0; S.search = q0; } }
  let st; $('search').addEventListener('input', e => { clearTimeout(st); st = setTimeout(() => { S.search = e.target.value; if (S.review) renderPanel(); }, 120); });
  wireSlot('bank'); wireSlot('finance'); wireSlot('fiscal');

  /* ---------------- v1.9.4 (protótipo) — soltar arquivos em qualquer lugar da tela ----------------
     O Saldovera lê o cabeçalho de cada arquivo (sem gravar nada) e abre a prévia no quadro certo:
     extrato, financeiro ou notas do sistema contábil. Outros relatórios dizem em que ferramenta entram. */
  const dropAll = document.createElement('div');
  dropAll.className = 'drop-all'; dropAll.hidden = true;
  dropAll.innerHTML = '<div class="da-box"><b>Solte para importar</b><span>Extrato (PDF ou OFX), financeiro e notas de Entradas/Saídas do sistema contábil. Pode soltar vários de uma vez: cada um vai para o quadro certo, sempre com prévia.</span></div>';
  document.body.appendChild(dropAll);
  let dragN = 0;
  const temArquivo = e => e.dataTransfer && [...(e.dataTransfer.types || [])].includes('Files');
  window.addEventListener('dragenter', e => { if (!temArquivo(e) || !S.cid) return; dragN++; dropAll.hidden = false; });
  window.addEventListener('dragleave', e => { if (!temArquivo(e)) return; dragN = Math.max(0, dragN - 1); if (!dragN) dropAll.hidden = true; });
  window.addEventListener('dragover', e => { if (temArquivo(e)) e.preventDefault(); });
  window.addEventListener('drop', e => {
    if (!temArquivo(e)) return;
    e.preventDefault(); dragN = 0; dropAll.hidden = true;
    if (e.target.closest && e.target.closest('.slot')) return;            // soltou em cima de um quadro: o quadro cuida
    importarVarios([...e.dataTransfer.files]);
  });
  const OUTRA_TELA = { razao: ['Razão do sistema contábil', 'Razão', '/razao'], balancete: ['Balancete', 'Demonstrativos (botão Relatórios)', '/demonstrativos'],
    movement: ['Comparativo de Movimento', 'Radar 360 (botão Relatórios)', '/radar'], fiscal: ['Resumo por Acumulador', 'Fiscal × Contábil', '/fiscal'],
    plan: ['Plano de contas', 'Configuração da empresa, passo 2', ''], payroll: ['Relação de líquidos da folha', 'Configuração da empresa, passo 6 (Documentos adicionais)', ''],
    sped: ['SPED EFD ICMS/IPI', 'Provisões', '/provisao'], folha_cc: ['Folha por centro de custo', 'Controladoria › Fontes', '/controladoria'] };
  // v3.0.132: .zip sem compressão (método "store") montado no navegador — junta vários relatórios de notas num lote
  const CRC = (() => { const t = new Uint32Array(256); for (let n = 0; n < 256; n++) { let c = n; for (let k = 0; k < 8; k++) c = c & 1 ? 0xEDB88320 ^ (c >>> 1) : c >>> 1; t[n] = c >>> 0; } return t; })();
  const crc32 = b => { let c = 0xFFFFFFFF; for (let i = 0; i < b.length; i++) c = CRC[(c ^ b[i]) & 0xFF] ^ (c >>> 8); return (c ^ 0xFFFFFFFF) >>> 0; };
  async function zipStore(files) {
    const enc8 = new TextEncoder(), partes = [], central = []; let pos = 0;
    for (const f of files) {
      const dados = new Uint8Array(await f.arrayBuffer()), nome = enc8.encode(f.name.replace(/[\\/]/g, '_')), crc = crc32(dados);
      const h = new DataView(new ArrayBuffer(30));
      h.setUint32(0, 0x04034b50, true); h.setUint16(4, 20, true); h.setUint16(6, 0x0800, true);
      h.setUint32(14, crc, true); h.setUint32(18, dados.length, true); h.setUint32(22, dados.length, true); h.setUint16(26, nome.length, true);
      const c = new DataView(new ArrayBuffer(46));
      c.setUint32(0, 0x02014b50, true); c.setUint16(4, 20, true); c.setUint16(6, 20, true); c.setUint16(8, 0x0800, true);
      c.setUint32(16, crc, true); c.setUint32(20, dados.length, true); c.setUint32(24, dados.length, true); c.setUint16(28, nome.length, true); c.setUint32(42, pos, true);
      partes.push(new Uint8Array(h.buffer), nome, dados); central.push(new Uint8Array(c.buffer), nome);
      pos += 30 + nome.length + dados.length;
    }
    const tam = central.reduce((a, b) => a + b.length, 0), fim = new DataView(new ArrayBuffer(22));
    fim.setUint32(0, 0x06054b50, true); fim.setUint16(8, files.length, true); fim.setUint16(10, files.length, true); fim.setUint32(12, tam, true); fim.setUint32(16, pos, true);
    return new Blob([...partes, ...central, new Uint8Array(fim.buffer)], { type: 'application/zip' });
  }
  // v3.0.132: o que não é extrato nem financeiro, mas o Saldovera também lê, vai para o quadro certo depois do lote
  async function encaminhar(itens) {
    const notas = itens.filter(x => x.encaminhar === 'notas').map(x => x.file), ant = itens.filter(x => x.encaminhar === 'lanc_anteriores').map(x => x.file);
    if (!notas.length && !ant.length) return;
    S.setupOpen = true; renderSetup();
    const pdfs = notas.filter(f => /\.pdf$/i.test(f.name)), resto = notas.filter(f => !/\.pdf$/i.test(f.name)), avisos = [];
    let sobra = [];
    if (pdfs.length > 1) { await previewFiscalLote('fiscal', new File([await zipStore(pdfs)], 'relatorios_de_notas.zip', { type: 'application/zip' })); sobra = resto; }
    else if (pdfs.length) { await previewFiscal('fiscal', pdfs[0]); sobra = resto; }
    else if (resto.length) { await previewFiscal('fiscal', resto[0]); sobra = resto.slice(1); }
    if (sobra.length) avisos.push(`${plur(sobra.length, 'relatório', 'relatórios')} de notas para soltar depois de salvar a prévia aberta: ${sobra.map(f => f.name).join(', ')}.`);
    if (ant.length) { await previewAnteriores(ant[0]); if (ant.length > 1) avisos.push(`Lançamentos anteriores: um arquivo por vez (${ant.slice(1).map(f => f.name).join(', ')} fica para depois).`); }
    if (notas.length) slot('fiscal').scrollIntoView({ behavior: 'smooth', block: 'center' });
    if (avisos.length) window.SVToast(avisos.join(' '));
  }
  async function importarVarios(files) {
    if (!S.cid || !S.detail || !S.detail.plan || !(S.detail.banks || []).length) { window.SVToast('Configure a empresa (plano e conta bancária) antes de importar arquivos do mês.', 'erro'); return; }
    // v1.9.5: vários arquivos de uma vez (empresa com muitas contas): cada um vai para a conta impressa nele
    if (files.length > 2) return importarLote(files);
    // 1º reconhece todos (rápido); depois abre as prévias, cada quadro lendo o seu
    const avisos = [], abrir = [];
    for (const file of files) {
      let kind = null, nome = '';
      try {
        const f = new FormData(); f.append('file', file);
        const r = await api('/api/v4/company/' + enc(S.cid) + '/source-identify', { method: 'POST', body: f });
        kind = r.kind; nome = r.name || '';
        if (r.multi_contas || r.dividir) return importarLote(files);   // v3.0.20: relatório com várias contas vai sempre pelo lote (v3.0.155: extrato com várias contas também)
      } catch (err) { avisos.push(`${file.name}: ${err.message}`); continue; }
      if (kind === 'diario_titulos') { salvarDiario(file); continue; }   // v3.0.39: só complementa os históricos
      if (kind === 'lanc_anteriores') { previewAnteriores(file); continue; }   // v3.0.122: natureza do período anterior
      const dest = { bank: 'bank', finance: 'finance', notas: 'fiscal' }[kind];
      if (!dest && !kind && /\.(csv|xlsx)$/i.test(file.name)) { abrir.push([null, file]); continue; }
      if (!dest) {
        const o = OUTRA_TELA[kind];
        avisos.push(o ? `${file.name} é ${o[0]}: importe em ${o[1]}.` : `${file.name}: não reconheci este arquivo (${nome || 'formato desconhecido'}).`);
        continue;
      }
      if (abrir.some(a => a[0] === dest) || ocupado(dest) || S.busy[dest] === 'previa') { avisos.push(`${file.name}: já há uma prévia no quadro de ${dest === 'bank' ? 'extrato' : dest === 'finance' ? 'financeiro' : 'notas'}. Salve ou descarte e solte de novo.`); continue; }
      abrir.push([dest, file]);
    }
    if (avisos.length) window.SVToast(avisos.join(' '), (avisos.some(a => /não reconheci/i.test(a))) ? 'erro' : 'ok');
    let primeiro = true;
    for (const [dest, file] of abrir) {
      if (!dest) { escolherDestino(file); continue; }
      if (dest === 'fiscal') { S.setupOpen = true; renderSetup(); }
      const alvo = slot(dest); alvo.classList.remove('got'); void alvo.offsetWidth; alvo.classList.add('got');
      if (primeiro) { alvo.scrollIntoView({ behavior: 'smooth', block: 'center' }); primeiro = false; }
      (dest === 'fiscal' ? previewFiscal : preview)(dest, file);
    }
  }
  // v3.0.39: Diário de Títulos do Raffinato: guarda e refaz as sugestões com a Observação de cada título no histórico
  async function salvarDiario(file) {
    try {
      const f = new FormData(); f.append('file', file);
      const r = await api('/api/v339/company/' + enc(S.cid) + '/diario-titulos', { method: 'POST', body: f });
      window.SVToast(`Diário de Títulos guardado: ${r.titulos} títulos (${r.com_observacao} com observação), total ${r.total} conferido. Os históricos passam a trazer a observação de cada título.`);
      if (S.motor) autoRun();
    } catch (err) { window.SVToast(`${file.name}: ${err.message}`, 'erro'); }
  }
  /* ---------------- v1.9.6 — agentes da Conciliação ---------------- */
  const AG = () => '/api/v19/company/' + enc(S.cid) + '/agentes';
  const idsAtuais = () => ({ bank_upload_id: S.sel.bank, finance_source_id: (virtual() || {}).finance_source_id || S.sel.finance });
  // v1.9.8: o Vero aparece só na espera; o resultado leva o selo de autoria (IA ou regras), nunca o mascote
  const AUTOR = { classificador: 'ia', leitor: 'ia', revisor: 'regras', investigador: 'regras' };
  const fala = (papel, estado, html, autor) => {
    if (!window.SVMascote) return html;
    if (estado === 'pensando') return SVMascote.fala(papel, estado, html, 48);
    const a = autor || AUTOR[papel];
    return `<div class="sv-res">${a ? `<div class="sv-res-h">${SVMascote.selo(a)}</div>` : ''}${html}</div>`;
  };
  function agDialog(titulo, html) {
    const d = $('agDialog'); $('agTitle').textContent = titulo; $('agBody').innerHTML = html; if (!d.open) d.showModal(); return $('agBody');
  }
  async function agente(tipo) {
    const ids = idsAtuais();
    if (tipo === 'classificar') {
      const b = agDialog('Sugerir contas com IA', fala('classificador', 'pensando', 'Estou lendo os grupos sem contrapartida, o plano de contas e as decisões que vocês já tomaram nesta empresa…'));
      try {
        const r = await api(AG() + '/classificar', { method: 'POST', json: ids });
        b.innerHTML = fala('classificador', 'pronto', `<p>${esc(r.mensagem)}</p><p class="small muted">Use o filtro "Sugeridos a aprovar" para conferir. Cada sugestão traz o motivo; aprovar um grupo também oferece criar regra para os próximos meses.</p>`);
        S.lfilter = 'sug'; await autoRun(true);
      } catch (e) { b.innerHTML = fala('classificador', 'alerta', `<p class="err">${esc(e.message)}</p>${/Agentes/.test(e.message) ? `<p><a class="btn ghost small" href="/agentes?c=${enc(S.cid)}">Abrir Agentes</a></p>` : ''}`); }
    } else if (tipo === 'revisar') {
      const b = agDialog('Revisor', fala('revisor', 'pensando', 'Revisando os lançamentos com conta…'));
      try {
        const r = await api(AG() + '/revisar?' + new URLSearchParams(ids));
        const T = { natureza: 'Natureza da conta', papel: 'Cliente × fornecedor', valor: 'Valor fora do padrão', duplicidade: 'Possível duplicidade' };
        b.innerHTML = fala('revisor', r.achados.length ? 'alerta' : 'pronto', `<p>${esc(r.resumo)}</p>`) + (r.achados.length ? `<div class="sf-scroll ag-rev"><table><thead><tr><th>Data</th><th>Movimento</th><th>Conta</th><th class="v">Valor</th><th>Por quê</th></tr></thead><tbody>${r.achados.map(a => `<tr><td>${esc(dateFull(a.data))}</td><td>${esc(a.historico)}${a.aprovado ? ' <span class="tag ok">aprovado</span>' : ''}</td><td><b class="num">${esc(a.conta)}</b><small>${esc(a.conta_nome)}</small></td><td class="v num">${money(a.valor)}</td><td><span class="tag ${a.gravidade === 'atencao' ? 'warn' : 'info'}">${esc(T[a.tipo] || a.tipo)}</span><small>${esc(a.texto)}</small></td></tr>`).join('')}</tbody></table></div><p class="small muted">São pontos para conferir, não erros certos. O revisor usa só regras do Saldovera (sem IA).</p>` : '');
      } catch (e) { b.innerHTML = `<p class="err">${esc(e.message)}</p>`; }
    } else if (tipo === 'mensagem') {
      const pedir = async canal => {
        const b = agDialog('Mensagem ao cliente', fala('mensagem', 'pensando', 'Escrevendo a mensagem com os pendentes…'));
        try {
          const r = await api(AG() + '/mensagem-cliente', { method: 'POST', json: { ...ids, canal } });
          b.innerHTML = fala('mensagem', 'pronto', r.ia ? 'Pronto! Escrevi a mensagem a partir dos pendentes. Revise antes de enviar.' : 'Pronto! Montei a mensagem com os pendentes agrupados.', r.ia ? 'ia' : 'regras') + `<div class="seg ag-canal" role="radiogroup" aria-label="Canal"><button type="button" role="radio" data-c="whatsapp" aria-checked="${canal === 'whatsapp'}">WhatsApp</button><button type="button" role="radio" data-c="email" aria-checked="${canal === 'email'}">E-mail</button></div>
            <textarea class="ag-msg" id="agMsg" rows="16">${esc(r.texto)}</textarea>
            <div class="row-actions"><button type="button" class="btn primary small" id="agCopy">Copiar</button><span class="small muted">${r.ia ? 'Texto escrito pela IA a partir dos pendentes. Revise antes de enviar.' : 'Texto do modelo do Saldovera' + (r.motivo ? ` (${esc(r.motivo)})` : '') + '.'} ${plur(r.pendentes, 'lançamento pendente', 'lançamentos pendentes')}.</span></div>`;
          b.querySelectorAll('[data-c]').forEach(x => x.onclick = () => pedir(x.dataset.c));
          $('agCopy').onclick = async () => { try { await navigator.clipboard.writeText($('agMsg').value); window.SVToast('Mensagem copiada.'); } catch (_) { $('agMsg').select(); } };
        } catch (e) { b.innerHTML = `<p class="err">${esc(e.message)}</p>`; }
      };
      pedir('whatsapp');
    }
  }
  async function investigarDiferenca() {
    const box = $('agInv'), v = virtual(); if (!box || !v) return;
    box.innerHTML = fala('investigador', 'pensando', 'Comparando o financeiro com o extrato…');
    try {
      const r = await api(AG() + '/diferencas?upload_id=' + enc(v.id));
      const ex = h => { const fin = h.financeiro, ban = h.banco, um = x => x && !Array.isArray(x) ? [x] : (x || []);
        return [...um(fin).slice(0, 3).map(x => `Financeiro ${dateFull(x.data)} ${money(x.valor)} · ${x.descricao}`), ...um(ban).slice(0, 3).map(x => `Banco ${dateFull(x.data)} ${money(x.valor)} · ${x.descricao}`)]; };
      box.innerHTML = fala('investigador', r.hipoteses.length ? 'alerta' : 'pronto', `<b>Investigação</b><br><span class="small">${esc(r.mensagem)}</span>`) + (r.hipoteses.length ? `<ul class="ag-hip">${r.hipoteses.map(h => `<li><span>${esc(h.texto)}</span>${ex(h).length ? `<small>${ex(h).map(esc).join('<br>')}</small>` : ''}</li>`).join('')}</ul>` : '');
    } catch (e) { box.innerHTML = `<span class="err small">${esc(e.message)}</span>`; }
  }

  /* ---------------- v1.9.5 — importação em lote: financeiros e extratos de todas as contas ---------------- */
  /* v3.0.69 — zip: o Saldovera abre e devolve os arquivos soltos (contas a pagar juntos; partes do extrato da mesma conta juntas) */
  async function abrirZips(files) {
    const out = [], avisos = [];
    for (const f of files) {
      if (!/\.zip$/i.test(f.name)) { out.push(f); continue; }
      const fd = new FormData(); fd.append('file', f);
      const r = await api('/api/v22/company/' + enc(S.cid) + '/lote/desempacotar', { method: 'POST', body: fd });
      for (const a of r.arquivos) {
        const bin = atob(a.b64), u8 = new Uint8Array(bin.length);
        for (let i = 0; i < bin.length; i++) u8[i] = bin.charCodeAt(i);
        out.push(new File([u8], a.nome));
      }
      avisos.push(...(r.avisos || []));
    }
    return { files: out, avisos };
  }
  async function importarLote(files) {
    const dlg = $('loteDialog'), banks = S.detail.banks || [];
    if (files.some(f => /\.zip$/i.test(f.name))) {
      try { const z = await abrirZips(files); files = z.files; S.loteAvisosZip = z.avisos; }
      catch (e) { notice(esc(e.message || 'Não foi possível abrir o zip')); return; }
    } else S.loteAvisosZip = [];
    const L = files.map(f => ({ file: f, st: 'lendo' }));
    S.lote = L; $('loteErr').hidden = true; $('loteOk').disabled = true; $('loteOk').textContent = 'Importar';
    const optBanks = sel => `<option value="">— escolha a conta —</option>` + banks.map(b => `<option value="${esc(b.id)}" ${b.id === sel ? 'selected' : ''}>${esc(b.name)} · ${esc(b.account_number || 'sem número')}</option>`).join('');
    const TIPO = { finance: 'Financeiro', bank: 'Extrato', notas: 'Notas', lanc_anteriores: 'Lançamentos anteriores', diario_titulos: 'Diário de títulos',
      ...Object.fromEntries(Object.entries(OUTRA_TELA).map(([k, v]) => [k, v[0]])) };
    const desenhar = () => {
      const lidos = L.filter(x => x.st !== 'lendo').length;
      const usar = L.filter(x => x.usar);
      $('loteStatus').textContent = (S.loteAvisosZip && S.loteAvisosZip.length ? S.loteAvisosZip.join(' ') + ' ' : '') + (lidos < L.length ? `Lendo ${lidos + 1} de ${L.length}… (cada arquivo é conferido antes de ir para a lista; PDFs grandes podem levar até 1 ou 2 minutos — não feche esta janela)`
        : `${usar.length} de ${plur(L.length, 'arquivo', 'arquivos')} serão importados${L.some(x => x.encaminhar) ? ` e ${plur(L.filter(x => x.encaminhar).length, 'vai', 'vão')} para o quadro certo (notas ou lançamentos anteriores) com prévia` : ''}. Confira a conta de cada um.`);
      const temFin = usar.some(x => x.r.tipo === 'finance');
      $('loteModo').innerHTML = temFin ? `<fieldset class="seg-radio"><legend class="small">Como trabalhar estas contas</legend>
        <label><input type="radio" name="loteModo" value="sofin" ${S.loteModo !== 'ambos' ? 'checked' : ''}> <b>Só o financeiro</b><small>Os lançamentos vêm do financeiro; o extrato, quando vier junto, serve para conferir o saldo e acertar o arquivo do sistema contábil.</small></label>
        <label><input type="radio" name="loteModo" value="ambos" ${S.loteModo === 'ambos' ? 'checked' : ''}> <b>Extrato + financeiro</b><small>Os lançamentos vêm do extrato, com a pessoa do financeiro.</small></label></fieldset>` : '';
      $('loteModo').querySelectorAll('input').forEach(i => i.onchange = () => { S.loteModo = i.value; });
      $('loteTab').innerHTML = `<table class="mini"><thead><tr><th>Arquivo</th><th>Tipo</th><th>Conta</th><th>Período</th><th>Situação</th></tr></thead><tbody>${L.map((x, i) => {
        if (x.expandido) return '';                 // v3.0.20: relatório de várias contas aparece pelas suas partes
        const r = x.r || {};
        const conta = x.st === 'lendo' ? '' : (r.tipo === 'finance' || r.tipo === 'bank') && !r.erro ? `<select data-lb="${i}">${optBanks(x.bank)}${r.tipo === 'finance' && banks.length > 1 ? `<option value="*" ${x.bank === '*' ? 'selected' : ''}>Todas as contas (relatório sem banco)</option>` : ''}</select>` : '';
        const sit = x.st === 'lendo' ? '<span class="spinner" aria-hidden="true"></span>' : x.st === 'feito' ? `<span class="tag ok">${esc(x.msg || 'Importado')}</span>` : x.st === 'falhou' ? `<span class="tag bad">Erro</span><small>${esc(x.msg)}</small>`
          : x.usar ? `<span class="tag ok">Pronto</span><small>${esc(r.motivo || '')}</small>` : x.encaminhar ? `<span class="tag ok">Encaminhado</span><small>${esc(x.motivo)}</small>`
          : `<span class="tag">Fica de fora</span><small>${esc(x.motivo || r.erro || r.nome_tipo || '')}</small>`;
        return `<tr class="${x.usar ? '' : 'off'}"><td title="${esc(x.file.name)}">${esc(x.file.name)}${x.secao ? `<small>${esc(x.secao)}</small>` : ''}</td><td>${esc(TIPO[r.tipo] || '—')}</td><td>${conta}</td><td class="num">${r.inicio ? esc(dateFull(r.inicio)) + ' a ' + esc(dateFull(r.fim)) : ''}${r.linhas ? `<small>${r.linhas} mov.</small>` : ''}</td><td class="sit">${sit}</td></tr>`; }).join('')}</tbody></table>`;
      $('loteTab').querySelectorAll('[data-lb]').forEach(el => el.onchange = () => { L[+el.dataset.lb].bank = el.value; decidir(); desenhar(); });
      const enc2 = L.filter(x => x.encaminhar).length;
      if (!S.loteFeito) { $('loteOk').disabled = lidos < L.length || !(usar.length || enc2) || S.loteRodando; $('loteOk').textContent = `Importar ${plur(usar.length + enc2, 'arquivo', 'arquivos')}`; }
    };
    // quem entra: um financeiro e um extrato por conta e período; PDF do banco tem preferência sobre OFX (traz o saldo para conferir)
    const decidir = () => {
      const visto = {};
      for (const x of L) {
        const r = x.r; x.usar = false; x.motivo = ''; x.encaminhar = '';
        if (!r || x.st !== 'pronto') continue;
        if (!r.erro && (r.tipo === 'notas' || r.tipo === 'lanc_anteriores')) {    // v3.0.132: entrada única
          x.encaminhar = r.tipo; x.motivo = r.tipo === 'notas' ? 'vai para Notas: a prévia abre ao importar' : 'vai para Lançamentos anteriores: a prévia abre ao importar'; continue; }
        if (!r.erro && OUTRA_TELA[r.tipo]) { const o = OUTRA_TELA[r.tipo]; x.motivo = `${o[0]}: importe em ${o[1]}`; continue; }
        if (!(r.tipo === 'finance' || r.tipo === 'bank') || r.erro) { x.motivo = r.erro || (/^CSV\/XLSX/.test(r.nome_tipo || '') ? (/\.(csv|xlsx?)$/i.test(x.file.name) ? 'planilha sem cabeçalho conhecido: solte-a sozinha para dizer se é extrato ou financeiro' : 'não reconheci este arquivo')
          : r.nome_tipo ? 'não reconheci: ' + r.nome_tipo : 'não reconheci este arquivo'); continue; }
        if (!x.bank) { x.motivo = r.fora || r.motivo || 'escolha a conta'; continue; }
        const k = x.bank + '|' + r.tipo + '|' + (r.fim || r.inicio || '').slice(0, 7);   // OFX do Itaú começa no último dia do mês anterior
        const ofx = /\.ofx$/i.test(x.file.name);
        const outro = visto[k];
        if (outro) {
          const outroOfx = /\.ofx$/i.test(outro.file.name);
          if (outroOfx && !ofx) { outro.usar = false; outro.motivo = 'já há o PDF desta conta e mês'; visto[k] = x; x.usar = true; }
          else x.motivo = r.tipo === 'bank' ? (ofx ? 'já há o PDF desta conta e mês' : 'já há outro extrato desta conta e mês') : 'já há outro financeiro desta conta e mês';
          continue;
        }
        visto[k] = x; x.usar = true;
      }
    };
    const lendo = new Set();                 // v3.0.71: leituras em andamento (Cancelar interrompe; prazo evita espera sem fim)
    $('loteCancel').onclick = () => { S.loteCancelado = true; lendo.forEach(c => c.abort('cancelado')); };
    S.loteCancelado = false; S.loteRodando = false; S.loteFeito = false; $('loteCancel').textContent = 'Cancelar';
    desenhar(); if (!dlg.open) dlg.showModal();
    const fila = L.map((x, i) => i);
    const worker = async () => { while (fila.length && !S.loteCancelado) { const i = fila.shift(), x = L[i];
      const ctl = new AbortController(); lendo.add(ctl);
      const prazo = setTimeout(() => ctl.abort('prazo'), 240000);
      try { const f = new FormData(); f.append('file', x.file); x.r = await api('/api/v18/company/' + enc(S.cid) + '/lote/identificar', { method: 'POST', body: f, signal: ctl.signal }); x.bank = x.r.bank_id || ''; }
      catch (e) { x.r = { erro: ctl.signal.aborted ? (ctl.signal.reason === 'prazo' ? 'A leitura passou de 4 minutos e foi interrompida. Tente este arquivo sozinho; se for um PDF muito grande, emita em períodos menores.' : 'Leitura cancelada.') : e.message }; }
      finally { clearTimeout(prazo); lendo.delete(ctl); }
      if (x.r && x.r.tipo === 'diario_titulos') {   // v3.0.39: guarda o Diário de Títulos à parte (não é movimento)
        x.st = 'pronto'; x.usar = false; x.r.fora = 'Diário de Títulos: guardado para complementar os históricos'; salvarDiario(x.file); desenhar(); continue;
      }
      if (x.r && x.r.dividir) {
        // v3.0.155: extrato em PDF com várias contas (BNB Extrato Consolidado): o Saldovera devolve uma cópia por conta
        try {
          const fd = new FormData(); fd.append('file', x.file);
          const z = await api('/api/v22/company/' + enc(S.cid) + '/lote/desempacotar', { method: 'POST', body: fd });
          x.expandido = true; x.st = 'pronto';
          for (const a of z.arquivos) {
            const bin = atob(a.b64), u8 = new Uint8Array(bin.length);
            for (let k = 0; k < bin.length; k++) u8[k] = bin.charCodeAt(k);
            L.push({ file: new File([u8], a.nome, { type: 'application/pdf' }), st: 'lendo' }); fila.push(L.length - 1);
          }
        } catch (e) { x.r = { erro: e.message }; x.st = 'pronto'; }
        decidir(); desenhar(); continue;
      }
      if (x.r && x.r.multi_contas) {
        // v3.0.20: um PDF com várias contas (e meses) → uma linha por conta e mês; caixa e conta sem movimento ficam de fora
        x.expandido = true; x.st = 'pronto';
        for (const p of x.r.partes || []) {
          const fora = p.caixa ? 'caixa sem extrato de banco (escolha uma conta para incluir)' : p.sem_movimento ? 'sem movimento no período' : '';
          L.push({ file: x.file, st: 'pronto', parte: p.parte, secao: `${p.secao} · ${p.mes.slice(5)}/${p.mes.slice(0, 4)}`, bank: p.bank_id || '',
                   r: { tipo: 'finance', nome_tipo: x.r.nome_tipo, inicio: p.inicio, fim: p.fim, linhas: p.linhas, motivo: p.motivo, fora,
                        erro: p.conferido ? '' : 'saldo não fecha no relatório: ' + (p.avisos || []).join(' '),
                        avisos: p.centavos ? [`arredondamento de 1 centavo do relatório em ${plur(p.centavos, 'linha', 'linhas')}`] : [] } });
        }
      } else x.st = 'pronto';
      decidir(); desenhar(); } };
    await Promise.all([worker(), worker(), worker()]);
    $('loteOk').onclick = async ev => {
      ev.preventDefault(); if (S.loteFeito) { dlg.close(); return; } if (S.loteRodando) return; S.loteRodando = true; $('loteOk').disabled = true;
      const modo = S.loteModo === 'ambos' ? 'ambos' : 'sofin', feitos = { fin: {}, ext: {} }; let ok = 0, erro = 0;
      for (const x of L.filter(y => y.usar)) {
        x.st = 'lendo'; desenhar();
        try {
          const f = new FormData(); f.append('file', x.file);
          if (x.r.tipo === 'finance') {
            const todas = x.bank === '*';           // v3.0.68: um relatório para todas as contas
            f.append('confirm_company', 'true'); f.append('bank_id', todas ? banks[0].id : x.bank); f.append('confirm_bank_link', 'true');
            if (todas) f.append('bank_ids', banks.map(b => b.id).join(','));
            if (x.parte) f.append('parte', x.parte);
            let r;
            try { r = await postFinanceiro(f, x.file.name); }
            catch (e) {
              // v3.0.90: relatório emitido por outra empresa do grupo (outro CNPJ): pergunta uma vez e o Saldovera lembra
              const m = /CNPJ do arquivo \(([\d./-]+)\) difere do cadastro/.exec(e.message || '');
              if (!m || !(await SVConfirma(`"${x.file.name}" foi emitido pelo CNPJ ${m[1]}, diferente do cadastro desta empresa.\n\nÉ empresa do mesmo grupo e o relatório é desta conta? Aceitar o CNPJ ${m[1]} para esta empresa (vale para os próximos relatórios).`))) throw e;
              f.append('aceitar_cnpj_grupo', m[1]);
              r = await postFinanceiro(f, x.file.name);
            }
            if (!todas) feitos.fin[x.bank] = { id: r.source_id, fim: x.r.fim };   // compartilhado não vira "só financeiro"
            x.msg = (r.duplicate ? 'Já estava salvo' : 'Financeiro salvo') + (todas ? ` · ${banks.length} contas` : '');
          } else {
            x.saldoDia = x.r.saldo_por_dia || {};
            f.append('kind', 'bank'); f.append('bank_id', x.bank); f.append('action', 'preview');
            const pv = await api(C() + '/upload', { method: 'POST', body: f });
            // v3.0.95: titular não conferido → pergunta (conta e agência já conferiram)
            const tav = pv.metadata && pv.metadata.titular_aviso;
            if (tav && !(await SVConfirma(`"${x.file.name}": ${pv.metadata.conta_aviso ? 'ATENÇÃO — a identificação da conta não confere' : 'titular não conferido automaticamente'}.\n${tav}.\n${pv.metadata.conta_aviso ? 'O extrato fecha pelos saldos impressos pelo banco.' : 'Banco, agência e conta conferem com o cadastro.'}\n\nConferiu o extrato original e ele é desta empresa? Importar mesmo assim (fica registrado quem confirmou).`))) throw new Error('Titular não confirmado: nada foi gravado.');
            if (pv.requires_bank_link) { const lf = new FormData(); lf.append('file', x.file); lf.append('confirmed_link', 'true'); lf.append('confirmed_hash', pv.sha256); if (tav) lf.append('confirmar_titular', 'true'); await api(C() + '/banks/' + enc(x.bank) + '/link-statement', { method: 'POST', body: lf }); }
            const sf = new FormData(); sf.append('file', x.file); sf.append('kind', 'bank'); sf.append('bank_id', x.bank); sf.append('confirmed_hash', pv.sha256); if (tav) sf.append('confirmar_titular', 'true');
            const r = await api(C() + '/upload', { method: 'POST', body: sf });
            feitos.ext[x.bank] = { id: r.upload_id, saldo: x.r.saldo_final, porDia: x.saldoDia, fim: x.r.fim }; x.msg = r.duplicate ? 'Já estava salvo' : 'Extrato salvo';
          }
          x.st = 'feito'; ok++;
        } catch (e) { x.st = 'falhou'; x.msg = e.message; erro++; }
        desenhar();
      }
      let sofin = 0;
      if (modo === 'sofin') for (const [bank, fin] of Object.entries(feitos.fin)) {
        const e = feitos.ext[bank], body = { finance_source_id: fin.id };
        // saldo do banco no ÚLTIMO dia do financeiro (extrato de outro período não serve)
        const v = e && ((e.porDia && e.porDia[fin.fim]) || (e.fim === fin.fim && e.saldo && e.saldo.valor));
        if (v) body.saldo_final = { valor: v, data: fin.fim };
        try { await api('/api/v17/company/' + enc(S.cid) + '/financeiro-unico', { method: 'POST', json: body }); sofin++; } catch (err) { erro++; }
      }
      S.loteRodando = false;
      $('loteStatus').textContent = `${plur(ok, 'arquivo importado', 'arquivos importados')}` + (sofin ? ` · ${plur(sofin, 'conta', 'contas')} em modo só financeiro` : '') + (erro ? ` · ${erro} com erro (veja a lista)` : '') + '. Feche para ver as contas.';
      S.loteFeito = true; $('loteOk').disabled = false; $('loteOk').textContent = 'Ver as contas'; $('loteCancel').textContent = 'Fechar';
      S.detail = await api(C()); renderBankSelect(); await refreshSources(); loadContas(); autoRun();
      const outros = L.filter(y => y.encaminhar);
      if (outros.length) { dlg.close(); await encaminhar(outros); }
    };
  }
  function escolherDestino(file) {
    const t = $('toast'); t.className = 'toast with-act'; t.hidden = false;
    t.innerHTML = `<span>${esc(file.name)}: planilha sem cabeçalho de banco. É o extrato ou o financeiro?</span><button type="button" class="t-act" data-k="bank">Extrato</button><button type="button" class="t-act" data-k="finance">Financeiro</button>`;
    t.querySelectorAll('.t-act').forEach(b => b.onclick = () => { t.hidden = true; slot(b.dataset.k).scrollIntoView({ behavior: 'smooth', block: 'center' }); preview(b.dataset.k, file); });
  }
  const pendencias909 = window.SVPendencias909.ligar({ getEmpresa: () => S.cid, api, toast: (m, e) => window.SVToast(m, e ? 'erro' : 'ok'), palavrasHistorico, gruposPorChave, acct, popClose, editarPartes });
  /* v3.0.220 (a8/C4): "Baixar TXT e lista" diz o que falta — o disabled vem de pendencias_909.js (fora do escopo),
     então o motivo é sincronizado observando o atributo disabled do botão. */
  { const exBtn = $('pend909Exportar'), exHint = $('pend909Hint');
    if (exBtn && exHint && window.MutationObserver) { const exSync = () => { exHint.textContent = exBtn.disabled ? 'Classifique ao menos um lançamento para baixar o TXT e a lista.' : ''; };
      new MutationObserver(exSync).observe(exBtn, { attributes: true, attributeFilter: ['disabled'] }); exSync(); } }
  boot().catch(e => notice(esc(e.message) + ' — confira se o Saldovera está aberto (ABRIR_SALDOVERA.bat).'));
})();
