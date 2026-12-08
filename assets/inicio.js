var plur = window.plur || function (n, um, varios) { return n + ' ' + (Number(n) === 1 ? um : varios); }; window.plur = plur;  // v1.9.12: plural de verdade
/* Saldovera — Painel da empresa: o que a empresa faz (CNAE), as ferramentas e a base de cadastro. */
(function () {
  'use strict';
  const $ = id => document.getElementById(id);
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const enc = encodeURIComponent;
  const MES = ['janeiro', 'fevereiro', 'março', 'abril', 'maio', 'junho', 'julho', 'agosto', 'setembro', 'outubro', 'novembro', 'dezembro'];
  const mes = iso => { const m = /^(\d{4})-(\d{2})/.exec(iso || ''); return m ? `${MES[+m[2] - 1]} de ${m[1]}` : ''; };
  const br = iso => { const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(iso || ''); return m ? `${m[3]}/${m[2]}/${m[1]}` : (iso || ''); };
  const cnpj = c => String(c || '').replace(/^(\d{2})(\d{3})(\d{3})(\d{4})(\d{2})$/, '$1.$2.$3/$4-$5');
  function short(v) {
    if (v === null || v === undefined || isNaN(v)) return '—';
    const a = Math.abs(v), s = v < 0 ? '−' : '';
    return s + 'R$ ' + (a >= 1e6 ? (a / 1e6).toLocaleString('pt-BR', { minimumFractionDigits: 2, maximumFractionDigits: 2 }) + ' mi' : a >= 1e3 ? (a / 1e3).toLocaleString('pt-BR', { maximumFractionDigits: 1 }) + ' mil' : a.toLocaleString('pt-BR', { minimumFractionDigits: 2 }));
  }
  const get = path => fetch(path, { credentials: 'same-origin', cache: 'no-store' }).then(r => r.ok ? r.json() : null).catch(() => null);
  const remember = cid => { try { localStorage.setItem('dmf.cid', cid); localStorage.setItem('dmf.conciliar.cid', cid); localStorage.setItem('dmf_company_selected', cid); } catch (_) {} };
  const recall = () => { try { return localStorage.getItem('dmf_company_selected') || localStorage.getItem('dmf.cid') || ''; } catch (_) { return ''; } };

  let CSRF = '', tt;
  const toast = (m, err) => { if (window.SVToast) { SVToast(m, err ? 'erro' : 'ok'); return; } const t = $('toast'); if (!t) return; t.textContent = m; t.hidden = false; clearTimeout(tt); tt = setTimeout(() => { t.hidden = true; }, 3500); };
  async function boot() {
    CSRF = ((await fetch('/api/bootstrap', { credentials: 'same-origin', cache: 'no-store' }).then(r => r.json()).catch(() => ({}))) || {}).csrf || '';
    if (window.DMF && window.DMF.cid) await load(window.DMF.cid);
  }

  const sessionStorageFlag = (cid, v) => { try { const k = 'sv.perfil.' + cid; if (v === undefined) return sessionStorage.getItem(k); sessionStorage.setItem(k, '1'); } catch (_) { return '1'; } };
  const cap = t => String(t || '').toLowerCase().replace(/(^|[\s-])(\p{L})/gu, (m, a, b) => a + b.toUpperCase()).replace(/\b(De|Da|Do|Das|Dos|E)\b/g, w => w.toLowerCase());
  const minus = t => t ? t[0].toLowerCase() + t.slice(1) : '';

  /* Cabeçalho do painel: CNPJ, regime, cidade e tempo de atividade numa linha; a atividade
     principal (CNAE) como frase; as secundárias resumidas, com a lista completa ao abrir. */
  function perfil(pf, co, semPlano, atualizar) {
    const p = pf && pf.perfil, regime = pf && pf.regime;
    const anos = p && /^\d{4}/.test(p.inicio_atividade || '') ? new Date().getFullYear() - +p.inicio_atividade.slice(0, 4) : null;
    $('coId').innerHTML = ['CNPJ ' + esc(cnpj(co.cnpj)), regime && esc(regime), p && p.municipio && esc(cap(p.municipio) + '/' + p.uf),
      p && anos !== null && (anos >= 1 ? `desde ${esc(p.inicio_atividade.slice(0, 4))} (${anos} ${anos === 1 ? 'ano' : 'anos'})` : `desde ${esc(br(p.inicio_atividade))}`),
      p && p.situacao && p.situacao.toUpperCase() !== 'ATIVA' && `<span class="warn">Situação: ${esc(cap(p.situacao))}</span>`].filter(Boolean).join('<span class="sep">·</span>');
    const nota = semPlano ? ' <span class="next">Para começar, importe o <b>plano de contas do sistema contábil</b>: ele é a base de todas as ferramentas.</span>' : '';
    if (!p) {
      $('lead').innerHTML = nota.trim();   // v2.0: sem frase sobre o que ainda não existe; o link abaixo consulta
      $('pfMeta').innerHTML = `<button type="button" class="link" id="pfAct">Consultar atividade (CNAE)</button><span id="pfMsg" class="pf-msg"></span>`;
    } else {
      const sec = p.secundarias || [];
      // na frase, as secundárias vão pelo núcleo da descrição oficial ("Transporte rodoviário de carga,
      // exceto produtos perigosos…" → "transporte rodoviário de carga"); a lista completa fica ao lado
      const curto = t => minus(String(t).split(/,| - | exceto /)[0].replace(/\s+n[ãa]o especificad[oa]s anteriormente/i, '').trim());
      const tamb = [...new Set(sec.map(x => curto(x.descricao)))].filter(t => t && t.length <= 70).slice(0, 3);
      const lista = tamb.length > 1 ? tamb.slice(0, -1).join(', ') + ' e ' + tamb[tamb.length - 1] : tamb[0];
      $('lead').innerHTML = `${esc(p.atividade)}.${tamb.length ? ` <span class="also">Também ${esc(lista)}.</span>` : ''}${nota}`;
      $('pfMeta').innerHTML = `<span>CNAE principal <b>${esc(p.cnae)}</b></span>` +
        ((p.socios || []).length ? `<details class="pf-sec"><summary>${plur(p.socios.length, 'sócio', 'sócios')}</summary><ul>${p.socios.map(x => `<li>${esc(x.nome)}${x.qualificacao ? ` <span class="muted">· ${esc(x.qualificacao)}</span>` : ''}</li>`).join('')}</ul></details>` : '') +
        (sec.length ? `<details class="pf-sec"><summary>${sec.length} ${sec.length === 1 ? 'atividade secundária' : 'atividades secundárias'}</summary><ul>${sec.map(x => `<li><span class="num">${esc(x.codigo)}</span>${esc(x.descricao)}</li>`).join('')}</ul></details>` : '') +
        `<span class="pf-src">Cadastro na Receita, consultado em ${esc(br(String(pf.consultado_em || '').slice(0, 10)))}</span><button type="button" class="link" id="pfAct">Atualizar</button><span id="pfMsg" class="pf-msg"></span>`;
    }
    $('pfAct').onclick = atualizar;
  }

  /* ---------- v1.9: fechamento do mês (checklist) ---------- */
  const IR = { extrato: 'conciliar', financeiro: 'conciliar', notas: 'conciliar', conciliacao: 'conciliar', saldo_banco: 'conciliar', txt: 'conciliar',
               balancete: 'demonstrativos', entrega: 'demonstrativos', razao: 'razao',
               // v3.0.162: itens novos do roteiro (apuração não tinha destino e o link ia para "/undefined")
               provisoes: 'provisao', contas_novas: 'conciliar', plano: 'empresa', transitorias: 'razao', apuracao: 'apuracao' };
  const ICO = { ok: '✓', feito: '✓', na: '–', divergente: '!', pendente: '' };
  const NOME = { ok: 'Conferido pelo Saldovera', feito: 'Marcado como feito', na: 'Não se aplica', divergente: 'Diferença', pendente: 'Pendente' };
  let FX = null, FCID = '';
  async function fechamento(cid, comp) {
    FCID = cid;
    const d = await get('/api/v16/company/' + enc(cid) + '/fechamento' + (comp ? '?competencia=' + enc(comp) : ''));
    if (!d) return;
    FX = d; pintaFechamento();
  }
  function pintaFechamento() {
    // v3.0.75: "Abrir" leva a competência do fechamento junto (a Conciliação abre no mesmo mês)
    const d = FX, q = '?c=' + enc(FCID) + (d.competencia ? '&mes=' + enc(d.competencia) : '');
    if (window.SVContexto && d.competencia) SVContexto.definir({ competencia: d.competencia });
    $('close').hidden = false;
    $('closeT').textContent = 'Fechamento de ' + d.mes;
    $('closeSub').textContent = d.fechado ? 'Todos os itens concluídos.' : 'O Saldovera confere sozinho o que consegue; o resto você marca.';
    $('closeCount').textContent = `${d.feitos} de ${d.total}`;
    $('closeBar').style.width = Math.round(d.feitos / d.total * 100) + '%';
    $('closeMes').innerHTML = d.competencias.map(c => `<option value="${esc(c.id)}"${c.id === d.competencia ? ' selected' : ''}>${esc(c.mes)}</option>`).join('');
    // v3.0.81: faixa "Próximo passo" — o primeiro item em aberto do fechamento vira a ação principal da tela
    (function proximo() {
      const p = $('prox'); if (!p) return;
      const prox = d.itens.find(i => i.status === 'divergente') || d.itens.find(i => i.status !== 'ok' && i.status !== 'feito' && i.status !== 'na');
      const pc = d.total ? d.feitos / d.total : 0, C = 2 * Math.PI * 26;
      const anel = `<svg class="px-anel" viewBox="0 0 64 64" width="72" height="72" role="img" aria-label="${d.feitos} de ${d.total} itens concluídos">
        <circle cx="32" cy="32" r="26" fill="none" stroke="rgba(255,255,255,.16)" stroke-width="7"/>
        <circle cx="32" cy="32" r="26" fill="none" style="stroke:var(--accent)" stroke-width="7" stroke-linecap="round" stroke-dasharray="${(C * pc).toFixed(1)} ${C.toFixed(1)}" transform="rotate(-90 32 32)"/>
        <text x="32" y="37" text-anchor="middle" font-size="16" font-weight="700" style="fill:var(--night-ink)" font-family="Inter,sans-serif">${d.feitos}/${d.total}</text></svg>`;
      const det = prox && prox.detalhe ? esc(String(prox.detalhe).split('\n')[0]) : '';
      p.innerHTML = anel + `<div class="px-mes"><span>Fechamento</span><b>${esc(d.mes)}</b></div>` + (prox
        ? `<div class="px-txt"><span>${prox.status === 'divergente' ? 'Atenção: há diferença' : 'Próximo passo'}</span><b>${esc(prox.label)}</b>${det ? `<small>${det}</small>` : ''}</div>
           <a class="px-ir" href="/${IR[prox.key]}${q}">Resolver agora<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M5 12h14M13 6l6 6-6 6"/></svg></a>`
        : `<div class="px-txt"><span>Tudo certo</span><b>Mês fechado: todos os itens concluídos.</b></div>`);
      p.classList.toggle('px-dif', !!prox && prox.status === 'divergente');
      p.hidden = false;
    })();
    // v3.0.177: mensagem pronta para pedir ao cliente o que falta do mês (só o que depende dele). Nada é enviado: o texto é copiado.
    (function pedir() {
      const st = k => (d.itens.find(i => i.key === k) || {}).status, falta = k => st(k) === 'pendente' || st(k) === 'divergente';
      const ls = [];
      if (falta('extrato')) ls.push(`Extrato bancário de ${d.mes} de todas as contas, do dia 1º ao último dia (em PDF ou OFX)`);
      if (falta('financeiro')) ls.push(`Relatório financeiro de ${d.mes}: contas pagas e recebidas no mês`);
      if (!falta('extrato') && falta('conciliacao')) ls.push('Identificar os pagamentos e recebimentos da planilha de pendências que enviamos (do que se trata cada um)');
      let b = $('closePedir');
      if (!b) { b = document.createElement('button'); b.type = 'button'; b.id = 'closePedir'; b.className = 'btn ghost small'; b.style.marginTop = '10px'; $('closeSub').insertAdjacentElement('afterend', b); }
      b.hidden = !ls.length; b.textContent = 'Copiar pedido de documentos para o cliente';
      b.title = 'Copia um texto pronto com o que falta do cliente neste mês, para você colar no WhatsApp ou no e-mail';
      b.onclick = async () => { const txt = `Olá! Para fecharmos a contabilidade de ${d.mes}, precisamos de:\n\n` + ls.map(x => '• ' + x).join('\n') + '\n\nAssim que recebermos, concluímos o fechamento. Obrigado!';
        try { await navigator.clipboard.writeText(txt); b.textContent = 'Copiado: cole no WhatsApp ou no e-mail'; }
        catch (_) { if (window.SVPergunta) SVPergunta('Copie o texto abaixo', 'Texto para o cliente', txt); } };
    })();
    $('closeList').innerHTML = d.itens.map(i => {
      const m = i.marcacao, st = i.status;
      const quem = m ? `${NOME[m.status] || ''}${m.responsavel ? ' por ' + esc(m.responsavel) : ''} em ${esc(br(String(m.em).slice(0, 10)))}${m.nota ? ' · ' + esc(m.nota) : ''}` : '';
      const det = [i.detalhe ? esc(i.detalhe).replace(/\n/g, '<br>') : '', quem].filter(Boolean).join('<br>');
      const acao = m ? `<button type="button" class="lnk" data-undo="${i.key}">Desfazer marcação</button>`
        : (st === 'ok' ? '' : `<button type="button" class="lnk" data-mark="${i.key}">${i.tipo === 'manual' ? 'Marcar feito' : 'Marcar'}</button>`);
      return `<li class="st-${st}"><span class="ck" title="${esc(NOME[st] || st)}">${ICO[st] || ''}</span>
        <div><b>${esc(i.label)}</b>${det ? `<span>${det}</span>` : ''}</div>
        <div class="acts">${acao}<a href="/${IR[i.key]}${q}">Abrir</a></div></li>`;
    }).join('');
  }
  async function marca(item, status, responsavel, nota) {
    const r = await fetch('/api/v16/company/' + enc(FCID) + '/fechamento', { method: 'POST', credentials: 'same-origin',
      headers: { 'content-type': 'application/json', 'x-dmf-csrf': CSRF }, body: JSON.stringify({ competencia: FX.competencia, item, status, responsavel, nota }) }).catch(() => null);
    const d = r ? await r.json().catch(() => ({})) : {};
    if (!r || !r.ok) { const msg = d.detail || 'Não foi possível salvar.'; if ($('dlgMark').open) { $('mErr').textContent = msg; $('mErr').hidden = false; } else toast(msg, true); return false; }
    const comps = FX.competencias; FX = d; FX.competencias = comps; pintaFechamento(); return true;
  }
  document.addEventListener('click', e => {
    const u = e.target.closest('[data-undo]'); if (u) { marca(u.dataset.undo, '', '', ''); return; }
    const b = e.target.closest('[data-mark]'); if (!b) return;
    const it = FX.itens.find(x => x.key === b.dataset.mark);
    $('markT').textContent = it.label; $('markSub').textContent = it.detalhe || '';
    $('mStatus').value = 'feito'; $('mNota').value = ''; $('mErr').hidden = true;
    try { $('mResp').value = localStorage.getItem('sv.responsavel') || ''; } catch (_) {}
    $('dlgMark').dataset.item = it.key; $('dlgMark').showModal(); $('mResp').focus();
  });
  if ($('mCancel')) $('mCancel').onclick = () => $('dlgMark').close();
  if ($('fMark')) $('fMark').onsubmit = async e => {
    e.preventDefault();
    const resp = $('mResp').value.trim();
    try { if (resp) localStorage.setItem('sv.responsavel', resp); } catch (_) {}
    if (await marca($('dlgMark').dataset.item, $('mStatus').value, resp, $('mNota').value.trim())) $('dlgMark').close();
  };
  if ($('closeMes')) $('closeMes').onchange = e => fechamento(FCID, e.target.value);

  async function load(cid) {
    remember(cid);
    // v1.9.4: tudo o que não depende de outra resposta sai junto (antes eram 5 esperas em fila)
    const pFech = fechamento(cid);
    const C = '/api/v3/company/' + enc(cid);
    const P = '/api/v15/company/' + enc(cid) + '/perfil';
    const pCfg = get('/api/v11/company/' + enc(cid) + '/motor/config'), pRadar = get('/api/v12/company/' + enc(cid) + '/radar');
    const pRazao = get('/api/v14/company/' + enc(cid) + '/razao'), pPerfil = get(P), pFiscal = get('/api/v16/company/' + enc(cid) + '/fiscal');
    const [info, imports, docs] = await Promise.all([get(C), get('/api/v9/company/' + enc(cid) + '/imports'), get('/api/v5/company/' + enc(cid) + '/documents')]);
    const plan = info && info.plan, banks = (info && info.banks) || [];
    const [cfg, radar] = plan ? await Promise.all([pCfg, pRadar]) : [null, null];
    const razao = await pRazao;
    const co = info ? info.company : { name: '', cnpj: '' };
    $('title').textContent = co.name;
    const intro = document.querySelector('.intro'); if (intro) { const ini = String(co.name || '').replace(/[^A-Za-zÀ-ú ]/g, '').split(/\s+/).filter(Boolean).slice(0, 2).map(w => w[0]).join('').toUpperCase(); if (ini) intro.dataset.ini = ini; }
    $('coId').textContent = 'CNPJ ' + cnpj(co.cnpj);
    document.title = `${co.name} · Saldovera`;

    const src = (imports && imports.sources) || {};
    const last = k => (src[k] || []).slice().sort((a, b) => String(b.end || '').localeCompare(String(a.end || '')))[0];
    const bank = last('bank');
    const bal = radar && radar.balancete, cmp = radar && radar.comparativo;
    let pf = await pPerfil, consultaAuto = false;
    const pinta = () => perfil(pf, co, !plan, async () => {
      $('pfAct').disabled = true; $('pfAct').textContent = 'Consultando…';
      const r = await fetch(P, { method: 'POST', credentials: 'same-origin', headers: { 'x-dmf-csrf': CSRF } });
      const d = await r.json().catch(() => ({}));
      // v2.0: a tentativa automática da primeira visita falha em silêncio (escritório sem internet não
      // precisa de aviso permanente); quando a pessoa clica, a resposta aparece.
      if (r.ok) { pf = d; pinta(); }
      else if (consultaAuto) { $('pfAct').disabled = false; $('pfAct').textContent = 'Consultar atividade (CNAE)'; }
      else { $('pfAct').disabled = false; $('pfAct').textContent = 'Tentar de novo'; $('pfMsg').textContent = d.detail || 'Consulta indisponível.'; }
      consultaAuto = false;
    });
    pinta();
    // primeira visita: busca a atividade na consulta pública uma única vez (fica guardada)
    if (pf && !pf.perfil && !sessionStorageFlag(cid)) { sessionStorageFlag(cid, true); if ($('pfAct')) { consultaAuto = true; $('pfAct').click(); } }

    const state = (k, html) => { const e = document.querySelector(`[data-state="${k}"]`); if (e) e.innerHTML = html; };
    state('conc', bank ? `<span class="dot ok"></span><b>${esc(mes(bank.end))}</b> · ${esc(bank.bank_name || '')}` : `<span class="dot wait"></span>Importar o extrato do mês`);
    const q = '?c=' + enc(cid);
    pFiscal.then(fx => {
      if (!fx) return;
      const u = fx.ultima, rs = (u && u.results) || [], div = rs.filter(x => x.status === 'divergente').length;
      if (u) state('fiscal', `<span class="dot ${div ? 'wait' : 'ok'}"></span>${div ? `<b>${plur(div, 'grupo', 'grupos')} com diferença</b>` : '<b>Tudo conciliado</b>'} · última conferência em ${esc(br(String(u.em || '').slice(0, 10)))}`);
      else state('fiscal', fx.homologado ? '<span class="dot wait"></span>Importar Resumo por Acumulador e Comparativo' : '<span class="dot"></span>Regras desta empresa ainda não configuradas');
    });
    ['tConc', 'tRazao', 'tRadar', 'tDemo', 'tProv', 'tFiscal', 'tApur'].forEach(id => { const a = $(id); if (a) a.href = a.getAttribute('href').split('?')[0] + q; });
    const rz = (razao && razao.contas) || [];
    if (rz.length) {
      const it = rz.reduce((s, c) => s + c.lancamentos, 0), ok = rz.reduce((s, c) => s + c.conciliados, 0);
      state('razao', `<span class="dot ${ok === it ? 'ok' : 'wait'}"></span><b>${rz.length === 1 ? esc(rz[0].nome) : rz.length + ' contas'}</b> · ${it ? Math.round(ok / it * 100) : 0}% conciliado`);
    } else state('razao', `<span class="dot"></span>Importar o Razão de uma conta`);
    state('demo', bal ? `<span class="dot ok"></span>Balancete de <b>${esc(bal.start)}</b> a <b>${esc(bal.end)}</b>` : `<span class="dot wait"></span>Importar um Balancete`);
    state('radar', bal || cmp ? `<span class="dot ok"></span>${cmp ? `<b>${cmp.periods.length} meses</b> de movimento` : ''}${bal && cmp ? ' · ' : ''}${bal ? `balancete até <b>${esc(bal.end)}</b>` : ''}` : `<span class="dot wait"></span>Importar Balancete e Comparativo`);

    const p = cfg && cfg.params, fiscal = (cfg && cfg.fiscal) || [], code = cfg && cfg.export && cfg.export.dominio_company_code;
    const item = (ok, title, text, link, label) => `<li class="${ok ? 'ok' : ''}"><span class="ck">${ok ? '✓' : ''}</span><div><b>${esc(title)}</b><span>${text}</span></div>${link ? `<a href="${link}">${esc(label)}</a>` : '<span></span>'}</li>`;
    const regime = pf && pf.regime, REG = ['Lucro Real', 'Lucro Presumido', 'Simples Nacional', 'Outro / confirmar'];
    const regItem = `<li class="${regime ? 'ok' : ''}"><span class="ck">${regime ? '✓' : ''}</span><div><b>Regime tributário</b><span>${regime ? esc(regime) : 'Aparece na lista de empresas e no cabeçalho.'}</span></div>
      <select id="regSel" aria-label="Regime tributário"><option value="">${regime ? 'Alterar' : 'Escolher'}</option>${REG.map(x => `<option${x === regime ? ' disabled' : ''}>${esc(x)}</option>`).join('')}</select></li>`;
    // v2.0.0: no Lucro Real, a forma de apuração decide o período da Apuração IRPJ/CSLL (trimestre ou acumulado do ano)
    let apCfg = null;
    if (regime === 'Lucro Real') { try { apCfg = (await (await fetch('/api/v20/company/' + enc(cid) + '/apuracao/config', { credentials: 'same-origin', cache: 'no-store' })).json()).config; } catch (_) {} }
    const FORMAS = { trimestral: 'Trimestral', anual: 'Anual com estimativas mensais' };
    state('apur', regime === 'Lucro Real' ? (apCfg && apCfg.forma ? `<span class="dot ok"></span>Lucro Real · ${esc(FORMAS[apCfg.forma].toLowerCase())}` : '<span class="dot wait"></span>Escolha a forma de apuração') : `Simulação: a empresa está como ${esc(regime || 'sem regime')}`);
    const apItem = regime === 'Lucro Real' ? `<li class="${apCfg && apCfg.forma ? 'ok' : ''}"><span class="ck">${apCfg && apCfg.forma ? '✓' : ''}</span><div><b>Apuração do Lucro Real</b><span>${apCfg && apCfg.forma ? esc(FORMAS[apCfg.forma]) + ' · <a href="/apuracao' + q + '">ver a estimativa de IRPJ e CSLL</a>' : 'Trimestral ou anual com estimativas mensais: decide o período da apuração.'}</span></div>
      <select id="apSel" aria-label="Forma de apuração do Lucro Real"><option value="">${apCfg && apCfg.forma ? 'Alterar' : 'Escolher'}</option>${Object.entries(FORMAS).map(([k, v]) => `<option value="${k}"${apCfg && apCfg.forma === k ? ' disabled' : ''}>${esc(v)}</option>`).join('')}</select></li>` : '';
    $('checks').innerHTML = [
      regItem, apItem,
      item(!!plan, 'Plano de contas', plan ? `${plan.count} contas · importado em ${br(String(plan.created_at).slice(0, 10))}` : 'PDF, CSV ou XLSX exportado do sistema contábil.', '/conciliar' + q, plan ? 'Atualizar' : 'Importar'),
      item(banks.length > 0, 'Contas bancárias', banks.length ? banks.map(b => esc(`${b.name} ${b.account_number || ''} → ${b.dominio_code}`)).join('<br>') : 'Banco e conta no plano (código reduzido).', '/conciliar' + q, banks.length ? 'Editar' : 'Cadastrar'),
      item(fiscal.length > 0, 'Notas do sistema contábil', fiscal.length ? `${plur(fiscal.length, 'relatório', 'relatórios')} de Entradas/Saídas` : 'Entradas e Saídas: o motor reconhece clientes e fornecedores.', '/conciliar' + q, 'Importar'),
      item(!!(p && p.saved), 'Contrapartidas padrão', p && p.saved ? `Clientes ${esc(p.client_account || 'por conta')} · fornecedores ${esc(p.supplier_account || 'por conta')}` : 'Contas de clientes, fornecedores e transitória.', '/conciliar' + q, 'Definir'),
      item(!!code, 'Código no sistema contábil', code ? `Empresa ${esc(code)} no arquivo de importação` : 'Necessário para gerar o arquivo TXT.', '/conciliar' + q, code ? 'Alterar' : 'Informar'),
    ].join('');

    $('regSel').onchange = async e => {
      const v = e.target.value; if (!v) return;
      e.target.disabled = true;
      const r = await fetch('/api/v4/company/upsert', { method: 'POST', credentials: 'same-origin', headers: { 'content-type': 'application/json', 'x-dmf-csrf': CSRF },
        body: JSON.stringify({ company_id: cid, cnpj: co.cnpj, name: co.name, tax_regime: v, dominio_company_code: code || '' }) }).catch(() => null);
      if (r && r.ok) { toast('Regime tributário salvo: ' + v); load(cid); }
      else { e.target.disabled = false; e.target.value = ''; toast('Não foi possível salvar o regime.', true); }
    };
    if ($('apSel')) $('apSel').onchange = async e => {
      const v = e.target.value; if (!v) return;
      e.target.disabled = true;
      const r = await fetch('/api/v20/company/' + enc(cid) + '/apuracao/config', { method: 'POST', credentials: 'same-origin', headers: { 'content-type': 'application/json', 'x-dmf-csrf': CSRF }, body: JSON.stringify({ forma: v }) }).catch(() => null);
      if (r && r.ok) { toast('Forma de apuração salva: ' + FORMAS[v]); load(cid); }
      else { e.target.disabled = false; e.target.value = ''; toast('Não foi possível salvar a forma de apuração.', true); }
    };
    S_DOCS.cid = cid; S_DOCS.todos = ((docs && docs.documents) || []).slice().sort((a, b) => String(b.created_at || b.imported_at || '').localeCompare(String(a.created_at || a.imported_at || '')));
    S_DOCS.sel.clear(); desenharDocs();
    await pFech;
    if (window.SVReveal) SVReveal.done();     // cabeçalho, fechamento e ferramentas aparecem juntos
  }

  /* v3.0.137: Documentos guardados — todos (não só os 12 últimos), excluir um ou vários com o impacto antes */
  const KIND = { bank: 'Extrato', finance: 'Financeiro', plano: 'Plano de contas', plan: 'Plano de contas', balancete: 'Balancete', movimento: 'Comparativo', fiscal: 'Fiscal', payroll: 'Folha', support: 'Apoio' };
  const S_DOCS = { cid: '', todos: [], sel: new Set(), tudo: false };
  const chave = d => (d.origem || '') + '|' + d.id;
  const nomeDoc = d => String(d.filename || '').replace(/^[0-9a-f]{8}-/, '');
  function desenharDocs() {
    const todos = S_DOCS.todos, list = S_DOCS.tudo ? todos : todos.slice(0, 12), podeExcluir = d => !!d.origem;
    $('docsBar').hidden = !todos.some(podeExcluir);
    const n = S_DOCS.sel.size; $('docsDel').disabled = !n; $('docsDel').textContent = n ? `Excluir ${plur(n, 'selecionado', 'selecionados')}` : 'Excluir selecionados';
    $('docsSel').textContent = '';
    if (!todos.length) { $('docs').innerHTML = '<div class="empty-docs">Nenhum documento importado para esta empresa.</div>'; return; }
    const marcaveis = list.filter(podeExcluir), todosMarcados = marcaveis.length && marcaveis.every(d => S_DOCS.sel.has(chave(d)));
    $('docs').innerHTML = `<table class="docs"><thead><tr><th class="ck"><input type="checkbox" id="docsAll" aria-label="Marcar todos os documentos listados"${todosMarcados ? ' checked' : ''}></th><th>Arquivo</th><th>Tipo</th><th>Importado</th><th></th></tr></thead><tbody>${list.map(d => {
      const k = chave(d), on = S_DOCS.sel.has(k);
      return `<tr${on ? ' class="sel"' : ''}><td class="ck">${podeExcluir(d) ? `<input type="checkbox" data-k="${esc(k)}" aria-label="Marcar ${esc(nomeDoc(d))}"${on ? ' checked' : ''}>` : ''}</td><td title="${esc(d.filename)}">${esc(nomeDoc(d))}</td><td class="k">${esc(KIND[d.kind] || d.kind)}</td><td class="d">${esc(br(String(d.created_at || d.imported_at || '').slice(0, 10)))}</td><td class="ac">${d.url ? `<a href="${esc(d.url)}">Baixar</a>` : ''}${podeExcluir(d) ? `<button type="button" class="del" data-k="${esc(k)}">Excluir</button>` : ''}</td></tr>`;
    }).join('')}</tbody></table>` + (todos.length > 12 ? `<button type="button" class="btn link docs-mais" id="docsMais">${S_DOCS.tudo ? 'Mostrar só os 12 mais recentes' : `Mostrar todos (${todos.length})`}</button>` : '');
  }
  const porChave = k => S_DOCS.todos.find(d => chave(d) === k);
  async function post(path, body) {
    const r = await fetch(path, { method: 'POST', credentials: 'same-origin', cache: 'no-store', headers: { 'content-type': 'application/json', 'x-dmf-csrf': CSRF }, body: JSON.stringify(body) });
    const b = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(typeof b.detail === 'string' ? b.detail : 'Não foi possível concluir.');
    return b;
  }
  async function pedirExclusao(docs) {
    const itens = docs.map(d => ({ origem: d.origem, id: d.id })), base = '/api/v5/company/' + enc(S_DOCS.cid) + '/documents/';
    $('ddErr').hidden = true; $('ddOk').disabled = true; $('ddList').innerHTML = '<li class="muted">Verificando o que sai junto…</li>';
    $('ddT').textContent = docs.length > 1 ? `Excluir ${docs.length} documentos` : 'Excluir documento';
    if (!$('dlgDocs').open) $('dlgDocs').showModal();
    let imp; try { imp = (await post(base + 'impacto', { itens })).itens; } catch (e) { $('ddErr').textContent = e.message; $('ddErr').hidden = false; $('ddList').innerHTML = ''; return; }
    const ok = imp.filter(x => !x.bloqueado);
    $('ddList').innerHTML = imp.map(x => { const d = porChave((x.origem || '') + '|' + x.id) || {};
      return `<li class="${x.bloqueado ? 'bloq' : ''}">${esc(nomeDoc(d) || x.arquivo)} <span class="muted">· ${esc(KIND[d.kind] || d.kind || '')}</span>${x.bloqueado ? `<small>Fica: ${esc(x.bloqueado)}</small>` : x.sai_junto.length ? `<small class="junto">Sai junto: ${esc(x.sai_junto.join('; '))}</small>` : ''}</li>`; }).join('');
    $('ddOk').textContent = ok.length ? `Excluir ${plur(ok.length, 'documento', 'documentos')}` : 'Excluir';
    $('ddOk').disabled = !ok.length;
    $('ddOk').onclick = async ev => {
      ev.preventDefault(); $('ddOk').disabled = true;
      try {
        const r = await post(base + 'excluir', { itens: ok.map(x => ({ origem: x.origem, id: x.id })), confirmado: true });
        $('dlgDocs').close();
        r.excluidos.forEach(x => S_DOCS.sel.delete((x.origem || '') + '|' + x.id));
        toast(`${plur(r.excluidos.length, 'documento excluído', 'documentos excluídos')}` + (r.mantidos.length ? `; ${r.mantidos.length} não pôde sair: ${r.mantidos[0].motivo}` : '.'));
        load(S_DOCS.cid);
      } catch (e) { $('ddErr').textContent = e.message; $('ddErr').hidden = false; $('ddOk').disabled = false; }
    };
  }
  document.addEventListener('change', e => {
    const t = e.target; if (!t.closest || !t.closest('#docs')) return;
    if (t.id === 'docsAll') { const list = S_DOCS.tudo ? S_DOCS.todos : S_DOCS.todos.slice(0, 12); list.filter(d => d.origem).forEach(d => t.checked ? S_DOCS.sel.add(chave(d)) : S_DOCS.sel.delete(chave(d))); desenharDocs(); return; }
    if (t.dataset.k) { t.checked ? S_DOCS.sel.add(t.dataset.k) : S_DOCS.sel.delete(t.dataset.k); desenharDocs(); }
  });
  document.addEventListener('click', e => {
    const t = e.target;
    if (t.id === 'docsMais') { S_DOCS.tudo = !S_DOCS.tudo; desenharDocs(); return; }
    if (t.id === 'docsDel') { const docs = [...S_DOCS.sel].map(porChave).filter(Boolean); if (docs.length) pedirExclusao(docs); return; }
    if (t.id === 'ddCancel') { $('dlgDocs').close(); return; }
    if (t.classList && t.classList.contains('del') && t.closest('#docs')) { const d = porChave(t.dataset.k); if (d) pedirExclusao([d]); }
  });
  boot();
})();
