/* Saldovera Auditor (v3.0.76) — Trabalhos · Papéis de trabalho · Documentos · Solicitações · Achados · Revisão.
   Endereços: #/  #/t/<trabalho>  #/t/<trabalho>/papeis|documentos|solicitacoes|achados|revisao|fontes|historico
              #/p/<papel>  #/acessos. O trabalho em uso fica nesta aba (sessionStorage). */
(function () {
  'use strict';
  const $ = id => document.getElementById(id);
  const main = $('audMain');
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const brl = v => { if (v === null || v === undefined || v === '') return '—'; const n = Number(v); if (!isFinite(n)) return esc(v);
    const t = Math.abs(n).toLocaleString('pt-BR', { minimumFractionDigits: 2, maximumFractionDigits: 2 }); return n < 0 ? `<span class="neg">(${t})</span>` : t; };
  const pc = v => v === '' || v == null ? '—' : Number(v).toLocaleString('pt-BR', { maximumFractionDigits: 3 }) + '%';
  const dt = s => s ? String(s).slice(0, 10).split('-').reverse().join('/') : '';
  const TOM = { 'CONCLUÍDO': 'ok', 'OK': 'ok', 'confere': 'ok', 'em uso': 'ok', 'EM ANDAMENTO': 'warn', 'A REVISAR': 'warn', 'EM ANÁLISE': 'warn', 'PARC. RECEBIDA': 'warn',
                'PONTO DE REVISÃO': 'neg', 'NÃO CONFORME': 'neg', 'diverge': 'neg', 'sem conta contábil': 'neg', 'PENDENTE': 'warn', 'ABERTO': 'warn' };
  const st = s => `<span class="aud-st ${TOM[s] || ''}">${esc(s || '—')}</span>`;
  let csrf = '';
  async function api(path, opt) {
    opt = opt || {};
    if (!csrf) csrf = (await (await fetch('/api/bootstrap', { credentials: 'same-origin', cache: 'no-store' })).json()).csrf;
    const init = { method: opt.method || 'GET', credentials: 'same-origin', cache: 'no-store', headers: { 'x-dmf-csrf': csrf } };
    if (opt.json !== undefined) { init.headers['Content-Type'] = 'application/json'; init.body = JSON.stringify(opt.json); }
    if (opt.form) init.body = opt.form;
    const r = await fetch(path, init);
    if (r.status === 401) { location.href = '/entrar?volta=' + encodeURIComponent('/auditor' + location.hash); throw new Error('Entre de novo'); }
    const j = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(typeof j.detail === 'string' ? j.detail : 'Não foi possível concluir');
    return j;
  }
  function toast(msg, err) { const t = $('audToast'); t.textContent = msg; t.className = 'aud-toast' + (err ? ' err' : ''); t.hidden = false; clearTimeout(toast.t); toast.t = setTimeout(() => { t.hidden = true; }, 4200); }
  const TRAB = { get: () => { try { return sessionStorage.getItem('aud.trabalho') || ''; } catch (_) { return ''; } }, set: v => { try { sessionStorage.setItem('aud.trabalho', v); } catch (_) {} } };
  const SECOES = [['', 'Trabalhos'], ['papeis', 'Papéis de trabalho'], ['documentos', 'Documentos'], ['solicitacoes', 'Solicitações'], ['achados', 'Achados'], ['revisao', 'Revisão']];
  let ATUAL = null;    // trabalho carregado

  function nav(secao) {
    const t = TRAB.get();
    $('audNav').innerHTML = SECOES.map(([k, l]) => {
      const href = k ? (t ? `#/t/${t}/${k}` : '#/') : '#/';
      const cur = (k || '') === (secao || '') ? ' aria-current="page"' : '';
      return `<a href="${href}"${cur}${k && !t ? ' aria-disabled="true" title="Abra um trabalho primeiro"' : ''}>${l}</a>`;
    }).join('');
  }
  function ctx(t) {
    $('audCtx').innerHTML = t ? `<span>Trabalho</span> <b>${esc(t.cliente)}</b> <span>· data-base</span> <b>${dt(t.data_base)}</b>${t.data_base_anterior ? ` <span>· comparativo</span> <b>${dt(t.data_base_anterior)}</b>` : ''} ${st(t.status)}
      ${(t.novas_versoes || []).length ? `<a href="#/t/${t.id}/fontes" class="aud-st warn">${t.novas_versoes.length} fonte(s) com versão nova no Saldovera</a>` : ''}` : '<span>Nenhum trabalho aberto</span>';
  }
  const titulo = (h, p, acoes) => `<div class="aud-h"><div><h1>${h}</h1>${p ? `<p>${p}</p>` : ''}</div><div>${acoes || ''}</div></div>`;

  /* ---------------- Trabalhos ---------------- */
  async function telaTrabalhos() {
    nav(''); const [j, cl] = await Promise.all([api('/api/auditor/trabalhos'), api('/api/auditor/clientes')]);
    const t = TRAB.get(); ctx(j.trabalhos.find(x => x.id === t));
    main.innerHTML = titulo('Trabalhos de auditoria', 'Cada trabalho guarda cópia das fontes do Saldovera que você escolher, com origem e versão.',
      '<a class="btn ghost small" href="#/acessos">Acessos</a>') +
      `<form class="aud-row" id="fNovo" aria-label="Novo trabalho"><label>Cliente (Saldovera)<select id="nCli" required><option value="">Escolha…</option>${cl.clientes.map(c => `<option value="${esc(c.id)}">${esc(c.nome)}</option>`).join('')}</select></label>
        <label>Data-base<input type="date" id="nDb" required></label><label>Comparativo (exercício anterior)<input type="date" id="nAnt"></label>
        <button class="btn primary" type="submit">Criar trabalho</button></form>` +
      (j.trabalhos.length ? `<div class="aud-grid">${j.trabalhos.map(x => {
        const c = x.papeis['CONCLUÍDO'] || 0;
        return `<a class="aud-card" href="#/t/${esc(x.id)}"><h3>${esc(x.cliente)}</h3><div class="s">Data-base ${dt(x.data_base)} · criado por ${esc(x.criado_por)} em ${dt(x.criado_em)}</div>
          <div class="aud-kpis"><span class="aud-kpi">${c} de ${x.total_papeis} papéis concluídos</span>${x.pontos_abertos ? `<span class="aud-kpi neg">${x.pontos_abertos} ponto(s) de revisão</span>` : ''}
          ${x.solicitacoes_pendentes ? `<span class="aud-kpi warn">${x.solicitacoes_pendentes} solicitação(ões) pendente(s)</span>` : ''}${x.achados ? `<span class="aud-kpi">${x.achados} achado(s)</span>` : ''}
          ${x.novas_versoes ? `<span class="aud-kpi warn">fonte com versão nova</span>` : ''}</div></a>`; }).join('')}</div>`
        : '<div class="aud-vazio">Nenhum trabalho ainda. Escolha o cliente e a data-base acima.</div>');
    $('fNovo').onsubmit = async e => { e.preventDefault();
      try { const r = await api('/api/auditor/trabalhos', { method: 'POST', json: { company_id: $('nCli').value, data_base: $('nDb').value, data_base_anterior: $('nAnt').value } });
        TRAB.set(r.id); location.hash = `#/t/${r.id}/fontes`; toast('Trabalho criado com o programa padrão. Agora escolha as fontes do Saldovera.'); } catch (er) { toast(er.message, true); } };
  }

  /* ---------------- Trabalho: controle de áreas (papéis) ---------------- */
  async function carregar(tid) { TRAB.set(tid); ATUAL = await api('/api/auditor/trabalhos/' + tid); ctx(ATUAL); return ATUAL; }
  async function telaPapeis(tid) {
    nav('papeis'); const t = await carregar(tid);
    let area = '';
    const linhas = t.papeis.map(p => { const h = p.area !== area ? `<tr class="sub"><td colspan="6">${esc(area = p.area)}</td></tr>` : '';
      return h + `<tr><td><a href="#/p/${esc(p.id)}">${esc(p.codigo)}</a></td><td><a href="#/p/${esc(p.id)}">${esc(p.nome)}</a>${p.tipo ? ` <span class="aud-kpi">${{ lead: 'automático: LEAD', bancos: 'automático: bancos', materialidade: 'cálculo', controle: 'gerado do trabalho', solicitacoes: 'gerado das solicitações', sad: 'gerado dos achados', cci: 'gerado dos achados' }[p.tipo] || ''}</span>` : ''}
        ${p.desatualizado ? ' <span class="aud-st warn">fonte mudou</span>' : ''}</td><td>${esc(p.responsavel || '')}</td><td>${st(p.status)}${p.pontos_abertos ? ` <span class="aud-st neg">${p.pontos_abertos} ponto(s)</span>` : ''}</td>
        <td>${p.preparado_por ? esc(p.preparado_por) + ' ' + dt(p.preparado_em) : ''}</td><td>${p.revisado_por ? esc(p.revisado_por) + ' ' + dt(p.revisado_em) : ''}</td></tr>`; }).join('');
    const c = t.papeis.filter(p => p.status === 'CONCLUÍDO').length;
    main.innerHTML = titulo('Papéis de trabalho', `Controle de áreas · ${c} de ${t.papeis.length} concluídos`, `<a class="btn primary small" href="/api/auditor/trabalhos/${tid}/exportar/pasta">Baixar pasta do trabalho (.zip)</a> <a class="btn ghost small" href="#/t/${tid}/fontes">Fontes do Saldovera</a> <a class="btn ghost small" href="#/t/${tid}/historico">Histórico</a>`) +
      `<table class="aud-tab"><thead><tr><th>Código</th><th>Papel</th><th>Responsável</th><th>Status</th><th>Preparado</th><th>Revisado</th></tr></thead><tbody>${linhas}</tbody></table>
      <form class="aud-row" id="fPapel"><label>Fase<select id="pA"><option>3 - Execução</option><option>1- Planejamento</option><option>2 - Plano de auditoria</option><option>4 - Encerramento</option></select></label><label>Código<input id="pC" required size="8"></label><label>Nome<input id="pN" required size="40"></label>
      <label>Tipo<select id="pT"><option value="">Manual</option><option value="lead">LEAD (balancete)</option><option value="bancos">Conciliação bancária</option></select></label><button class="btn ghost" type="submit">Incluir papel</button></form>`;
    $('fPapel').onsubmit = async e => { e.preventDefault(); try { await api(`/api/auditor/trabalhos/${tid}/papeis`, { method: 'POST', json: { area: $('pA').value, codigo: $('pC').value, nome: $('pN').value, tipo: $('pT').value } }); telaPapeis(tid); } catch (er) { toast(er.message, true); } };
  }

  /* ---------------- Fontes do Saldovera ---------------- */
  async function telaFontes(tid) {
    nav('papeis'); const t = await carregar(tid); const d = await api(`/api/auditor/clientes/${encodeURIComponent(t.company_id)}/fontes`);
    const ja = new Set(t.fontes.map(f => f.sha256));
    const NOME = { balancete: 'Balancetes', razao: 'Razões', extrato: 'Extratos', financeiro: 'Financeiros' };
    const grupos = {}; d.fontes.forEach(f => (grupos[f.tipo] = grupos[f.tipo] || []).push(f));
    main.innerHTML = titulo('Fontes do Saldovera', 'Escolha o que aproveitar. O Auditor guarda uma cópia congelada com arquivo, hash e data da versão; o Saldovera não é alterado.') +
      (t.novas_versoes.length ? `<div class="aud-aviso"><b>Versão nova no Saldovera.</b> ${t.novas_versoes.map(n => `${esc(n.rotulo)} (v${n.versao_atual} no trabalho) foi importado de novo em ${dt(n.origem_nova.versao_origem)}. <button class="btn small primary" data-at="${esc(n.fonte_id)}">Atualizar o trabalho</button>`).join('<br>')}
        <br><span class="s">A versão anterior e os papéis já feitos com ela ficam guardados; os papéis que usaram a fonte ficam marcados para gerar de novo.</span></div>` : '') +
      `<h2 class="aud-sec">No trabalho</h2>` + (t.fontes.length ? `<table class="aud-tab"><thead><tr><th>Fonte</th><th>Versão</th><th>Arquivo</th><th>Origem (versão)</th><th>Hash</th><th>Aproveitado</th><th>Situação</th></tr></thead><tbody>${t.fontes.map(f =>
        `<tr><td>${esc(f.rotulo)}</td><td class="num">v${f.versao}</td><td>${esc(f.arquivo)}</td><td>${esc(f.origem_tabela)} · ${dt(f.versao_origem)}</td><td><code title="${esc(f.sha256)}">${esc((f.sha256 || '').slice(0, 12))}…</code></td><td>${esc(f.capturado_por)} ${dt(f.capturado_em)}</td><td>${f.ativa ? st('em uso') : '<span class="aud-st">substituída (guardada)</span>'}</td></tr>`).join('')}</tbody></table>` : '<div class="aud-vazio">Nenhuma fonte aproveitada ainda.</div>') +
      `<h2 class="aud-sec">Disponíveis no Saldovera para ${esc(t.cliente)}</h2><form id="fFontes">` +
      (Object.keys(grupos).length ? Object.entries(grupos).map(([k, ls]) => `<fieldset class="aud-card" style="margin-bottom:10px"><legend><b>${NOME[k] || k}</b></legend>${ls.map(f =>
        `<label class="aud-check"><input type="checkbox" value="${esc(f.origem_tabela + '|' + f.origem_id)}" ${ja.has(f.sha256) ? 'disabled checked' : ''}><span>${esc(f.rotulo)}<br><span class="s">${esc(f.arquivo)} · importado em ${dt(f.versao_origem)}${ja.has(f.sha256) ? ' · já está no trabalho' : ''}</span></span></label>`).join('')}</fieldset>`).join('')
        : '<div class="aud-vazio">Este cliente ainda não tem balancete, razão, extrato ou financeiro importados no Saldovera.</div>') +
      `<button class="btn primary" type="submit">Aproveitar selecionadas</button></form>`;
    $('fFontes').onsubmit = async e => { e.preventDefault();
      const fontes = [...main.querySelectorAll('#fFontes input:checked:not(:disabled)')].map(i => { const [a, ...b] = i.value.split('|'); return { origem_tabela: a, origem_id: b.join('|') }; });
      if (!fontes.length) return toast('Escolha ao menos uma fonte', true);
      try { const r = await api(`/api/auditor/trabalhos/${tid}/fontes`, { method: 'POST', json: { fontes } }); toast(`${r.aproveitadas} fonte(s) aproveitada(s), com origem e versão registradas.`); telaFontes(tid); } catch (er) { toast(er.message, true); } };
    main.querySelectorAll('[data-at]').forEach(b => b.onclick = async () => { try { const r = await api(`/api/auditor/trabalhos/${tid}/fontes/${b.dataset.at}/atualizar`, { method: 'POST', json: {} }); toast(`Fonte atualizada para a v${r.versao}. A anterior ficou guardada.`); telaFontes(tid); } catch (er) { toast(er.message, true); } });
  }

  /* ---------------- Papel ---------------- */
  async function telaPapel(pid) {
    nav('papeis'); const p = await api('/api/auditor/papeis/' + pid); if (!ATUAL || ATUAL.id !== p.trabalho_id) await carregar(p.trabalho_id);
    const t = ATUAL, r = p.resultado || {}, cfg = p.config || {};
    let corpo = '';
    if (p.tipo === 'materialidade') {
      corpo = `<form class="aud-row" id="fCfg"><label>Referencial<select id="cRef">${[['despesas', 'Despesas (sem fins lucrativos)'], ['receita_bruta', 'Receita bruta (sem fins lucrativos)'], ['receita_liquida', 'Receita líquida'], ['lair', 'LAIR'], ['ativo_total', 'Ativo total'], ['pl', 'Patrimônio líquido']].map(([v, l]) => `<option value="${v}"${cfg.referencial === v ? ' selected' : ''}>${l}</option>`).join('')}</select></label>
        <label>Valor do referencial<input id="cVal" inputmode="decimal" value="${esc(cfg.valor || '')}" placeholder="34702998.01"></label><label>Risco<select id="cRis">${['Alto', 'Médio', 'Baixo'].map(x => `<option${cfg.risco === x ? ' selected' : ''}>${x}</option>`).join('')}</select></label>
        <label>% aplicado (vazio = sugerido)<input id="cPct" inputmode="decimal" value="${esc(cfg.percentual || '')}" size="6"></label><label>PM % da MG<input id="cPm" value="${esc(cfg.pm_pct || 70)}" size="4"></label><label>CT % da MG<input id="cCt" value="${esc(cfg.ct_pct || 5)}" size="4"></label>
        <button class="btn primary" type="submit">Calcular</button></form>` + (r.mg ? `<table class="aud-tab" style="max-width:640px"><tbody>
        <tr><td>Referencial</td><td>${esc(r.referencial)} (faixa ${pc(r.faixa[0])} a ${pc(r.faixa[1])})</td></tr><tr><td>Valor</td><td class="num">${brl(r.valor)}</td></tr>
        <tr><td>% aplicado (sugerido para risco ${esc(r.risco)}: ${pc(r.sugerido)})</td><td class="num">${pc(r.percentual)}</td></tr>
        <tr class="sub"><td>Materialidade global (MG)</td><td class="num">${brl(r.mg)}</td></tr><tr><td>Materialidade de execução (PM, ${pc(r.pm_pct)})</td><td class="num">${brl(r.pm)}</td></tr><tr><td>Erro tolerável / CT (${pc(r.ct_pct)})</td><td class="num">${brl(r.ct)}</td></tr></tbody></table>` : '');
    } else if (p.tipo === 'lead') {
      corpo = `<form class="aud-row" id="fCfg"><label>Prefixos de classificação (separe por vírgula)<input id="cPref" size="40" value="${esc((cfg.prefixos || []).join(', '))}" placeholder="4.2.10, 4.2.20"></label><button class="btn primary" type="submit">Gerar LEAD do balancete</button></form>` +
        (r.linhas ? `<p class="s">PM ${brl(r.pm)} · CT ${brl(r.ct)} · ${r.com_alerta} conta(s) com variação acima do CT</p><table class="aud-tab"><thead><tr><th>Classificação</th><th>Descrição</th><th class="num">${dt(t.data_base)}</th><th class="num">${t.data_base_anterior ? dt(t.data_base_anterior) : 'Anterior'}</th><th class="num">Variação</th><th class="num">%</th><th>Alerta</th></tr></thead><tbody>${r.linhas.map(x =>
          `<tr><td>${esc(x.classificacao)}</td><td>${esc(x.descricao)}</td><td class="num">${brl(x.atual)}</td><td class="num">${brl(x.anterior)}</td><td class="num">${brl(x.variacao)}</td><td class="num">${x.pct ? Number(x.pct).toLocaleString('pt-BR', { maximumFractionDigits: 1 }) + '%' : '—'}</td><td>${x.alerta ? `<span class="aud-st ${x.alerta === 'acima da PM' ? 'al-pm' : 'al-ct'}">${esc(x.alerta)}</span>` : ''}</td></tr>`).join('')}
          <tr class="sub"><td></td><td>Total</td><td class="num">${brl(r.total_atual)}</td><td class="num">${brl(r.total_anterior)}</td><td class="num">${brl(r.total_variacao)}</td><td></td><td></td></tr></tbody></table>` : '');
    } else if (p.tipo === 'bancos') {
      corpo = `<div class="aud-row"><button class="btn primary" id="bGerar">Gerar conciliação: balancete × extratos</button></div>` + (r.linhas ? `<p class="s">${r.divergencias ? `${r.divergencias} conta(s) com diferença ou sem conta contábil` : 'Todas as contas conferem'}</p><table class="aud-tab"><thead><tr><th>Conta</th><th>Descrição</th><th>Instituição</th><th class="num">Saldo balancete</th><th class="num">Saldo extrato</th><th class="num">Diferença</th><th>Situação</th></tr></thead><tbody>${r.linhas.map(x =>
        `<tr><td>${esc(x.conta)}<br><span class="s">${esc(x.classificacao)}</span></td><td>${esc(x.descricao)}</td><td>${esc(x.banco)}<br><span class="s">extrato até ${esc(x.extrato_fim || '')}</span></td><td class="num">${brl(x.saldo_balancete)}</td><td class="num">${brl(x.saldo_extrato)}</td><td class="num">${brl(x.diferenca)}</td><td>${st(x.situacao)}</td></tr>`).join('')}</tbody></table>` : '');
    } else {
      corpo = '<p class="s">Papel manual: anexe as evidências em Documentos, registre observações, pontos de revisão e achados.</p>';
    }
    main.innerHTML = titulo(`${esc(p.codigo)} · ${esc(p.nome)}`, `${esc(p.area)} · versão ${p.versao}${p.desatualizado ? ' · <b>a fonte usada foi substituída: gere de novo</b>' : ''}`,
      `<a class="btn ghost small" href="/api/auditor/papeis/${esc(pid)}/xlsx">Baixar no modelo (Excel)</a> <a class="btn ghost small" href="#/t/${esc(p.trabalho_id)}/papeis">Voltar aos papéis</a>`) +
      `<form class="aud-row" id="fSt"><label>Status<select id="sSt">${['NÃO INICIADO', 'EM ANDAMENTO', 'A REVISAR', 'PONTO DE REVISÃO', 'CONCLUÍDO'].map(x => `<option${p.status === x ? ' selected' : ''}>${x}</option>`).join('')}</select></label>
        <label>Responsável<input id="sResp" value="${esc(p.responsavel || '')}"></label><label>Observação<input id="sObs" size="40" value="${esc(p.obs || '')}"></label><button class="btn ghost" type="submit">Salvar</button>
        <button type="button" class="btn ghost" id="bPrep">Assinar como preparado</button><button type="button" class="btn ghost" id="bRev">Assinar como revisado</button></form>
      <p class="s">Preparado: ${p.preparado_por ? esc(p.preparado_por) + ' em ' + dt(p.preparado_em) : '—'} · Revisado: ${p.revisado_por ? esc(p.revisado_por) + ' em ' + dt(p.revisado_em) : '—'}</p>` + corpo +
      (p.fontes_usadas.length ? `<h2 class="aud-sec">Fontes usadas</h2><ul>${p.fontes_usadas.map(f => `<li>${esc(f.rotulo || f.id)} · v${esc(f.versao)} · <code>${esc((f.sha256 || '').slice(0, 12))}</code> · importado no Saldovera em ${dt(f.versao_origem)}${f.ativa ? '' : ' · <b>substituída</b>'}</li>`).join('')}</ul>` : '') +
      (p.versoes.length ? `<p class="s">Versões anteriores guardadas: ${p.versoes.map(v => `v${v.versao} (${dt(v.em)})`).join(', ')}</p>` : '') +
      `<h2 class="aud-sec">Pontos de revisão</h2>${p.pontos.map(x => `<div class="aud-card" style="margin-bottom:8px"><b>${esc(x.autor)}</b> <span class="s">${dt(x.em)}</span><p>${esc(x.texto)}</p>${x.resolvido_em ? `<p class="s">Resolvido por ${esc(x.resolvido_por)} em ${dt(x.resolvido_em)}: ${esc(x.resposta)}</p>` : `<form class="aud-row" data-res="${esc(x.id)}"><input placeholder="Resposta" size="50"><button class="btn ghost small">Resolver</button></form>`}</div>`).join('') || '<p class="s">Nenhum.</p>'}
      <form class="aud-row" id="fPonto"><textarea id="pTxt" placeholder="Novo ponto de revisão" required></textarea><button class="btn ghost">Abrir ponto</button></form>`;
    const salvar = async o => { try { await api('/api/auditor/papeis/' + pid, { method: 'POST', json: o }); toast('Salvo.'); telaPapel(pid); } catch (er) { toast(er.message, true); } };
    $('fSt').onsubmit = e => { e.preventDefault(); salvar({ status: $('sSt').value, responsavel: $('sResp').value, obs: $('sObs').value }); };
    $('bPrep').onclick = () => salvar({ assinar: 'preparado' }); $('bRev').onclick = () => salvar({ assinar: 'revisado' });
    if ($('fCfg')) $('fCfg').onsubmit = e => { e.preventDefault();
      const config = p.tipo === 'lead' ? { prefixos: $('cPref').value.split(',').map(x => x.trim()).filter(Boolean) }
        : { referencial: $('cRef').value, valor: $('cVal').value, risco: $('cRis').value, percentual: $('cPct').value.replace(',', '.'), pm_pct: $('cPm').value, ct_pct: $('cCt').value };
      salvar({ config, gerar: true }); };
    if ($('bGerar')) $('bGerar').onclick = () => salvar({ gerar: true });
    $('fPonto').onsubmit = async e => { e.preventDefault(); try { await api(`/api/auditor/trabalhos/${p.trabalho_id}/revisoes`, { method: 'POST', json: { papel_id: pid, texto: $('pTxt').value } }); await api('/api/auditor/papeis/' + pid, { method: 'POST', json: { status: 'PONTO DE REVISÃO' } }); telaPapel(pid); } catch (er) { toast(er.message, true); } };
    main.querySelectorAll('[data-res]').forEach(f => f.onsubmit = async e => { e.preventDefault(); try { await api(`/api/auditor/revisoes/${f.dataset.res}/resolver`, { method: 'POST', json: { resposta: f.querySelector('input').value } }); telaPapel(pid); } catch (er) { toast(er.message, true); } });
  }

  /* ---------------- Solicitações ---------------- */
  async function telaSolicitacoes(tid) {
    nav('solicitacoes'); await carregar(tid); const j = await api(`/api/auditor/trabalhos/${tid}/solicitacoes`);
    const pend = j.solicitacoes.filter(x => ['PENDENTE', 'PARC. RECEBIDA', 'NÃO CONFORME'].includes(x.status)).length;
    main.innerHTML = titulo('Solicitações ao cliente', `${j.solicitacoes.filter(x => x.status).length} itens · ${pend} em aberto`, j.solicitacoes.length ? '' : '<button class="btn ghost small" id="bModelo">Usar lista padrão</button>') +
      (j.solicitacoes.length ? `<table class="aud-tab"><thead><tr><th>Item</th><th>Solicitação</th><th>Solicitada</th><th>Entregue</th><th>Responsável (cliente)</th><th>Status</th><th>Observação</th></tr></thead><tbody>${j.solicitacoes.map(x => !String(x.item).includes('.') && !x.status ? `<tr class="sub"><td class="num">${esc(x.item)}</td><td colspan="6">${esc(x.descricao)}</td></tr>` :
        `<tr data-id="${esc(x.id)}"><td class="num">${esc(x.item)}</td><td>${esc(x.descricao)}</td><td>${dt(x.solicitada_em)}</td><td><input type="date" value="${esc(x.entregue_em || '')}" data-k="entregue_em" aria-label="Entregue em"></td>
        <td><input value="${esc(x.responsavel || '')}" data-k="responsavel" aria-label="Responsável" size="12"></td><td><select data-k="status" aria-label="Status">${j.status.map(s => `<option${x.status === s ? ' selected' : ''}>${s}</option>`).join('')}</select></td>
        <td><input value="${esc(x.obs || '')}" data-k="obs" aria-label="Observação" size="22"></td></tr>`).join('')}</tbody></table>` : '<div class="aud-vazio">Nenhuma solicitação.</div>') +
      `<form class="aud-row" id="fSol"><label>Item (ex.: 2.3)<input id="sItem" size="6"></label><label>Nova solicitação<input id="sDesc" size="60" required></label><button class="btn ghost">Incluir</button></form>`;
    if ($('bModelo')) $('bModelo').onclick = async () => { await api(`/api/auditor/trabalhos/${tid}/solicitacoes/modelo`, { method: 'POST', json: {} }); telaSolicitacoes(tid); };
    main.querySelectorAll('tr[data-id] [data-k]').forEach(i => i.onchange = async () => { try { await api(`/api/auditor/trabalhos/${tid}/solicitacoes`, { method: 'POST', json: { id: i.closest('tr').dataset.id, [i.dataset.k]: i.value } }); toast('Salvo.'); } catch (er) { toast(er.message, true); } });
    $('fSol').onsubmit = async e => { e.preventDefault(); await api(`/api/auditor/trabalhos/${tid}/solicitacoes`, { method: 'POST', json: { item: $('sItem').value || String(j.solicitacoes.length + 1), descricao: $('sDesc').value, solicitada_em: new Date().toISOString().slice(0, 10), status: 'PENDENTE' } }); telaSolicitacoes(tid); };
  }

  /* ---------------- Achados ---------------- */
  async function telaAchados(tid) {
    nav('achados'); const t = await carregar(tid); const j = await api(`/api/auditor/trabalhos/${tid}/achados`);
    const papel = id => { const p = t.papeis.find(x => x.id === id); return p ? `${p.codigo} ${p.nome}` : ''; };
    const soma = j.achados.filter(a => a.tipo === 'Ajuste proposto').reduce((s, a) => s + (Number(a.valor) || 0), 0);
    main.innerHTML = titulo('Achados', `${j.achados.length} registrados · ajustes propostos somam ${brl(soma)}`) +
      (j.achados.length ? `<table class="aud-tab"><thead><tr><th>Tipo</th><th>Achado</th><th>Papel</th><th>Conta</th><th class="num">Valor</th><th>Recomendação</th><th>Status</th></tr></thead><tbody>${j.achados.map(a =>
        `<tr><td>${esc(a.tipo)}</td><td><b>${esc(a.titulo)}</b><br><span class="s">${esc(a.descricao || '')}</span></td><td>${esc(papel(a.papel_id))}</td><td>${esc(a.conta || '')}</td><td class="num">${brl(a.valor)}</td><td>${esc(a.recomendacao || '')}</td><td>${st(a.status)}</td></tr>`).join('')}</tbody></table>` : '<div class="aud-vazio">Nenhum achado.</div>') +
      `<form class="aud-row" id="fAch"><label>Tipo<select id="aT">${j.tipos.map(x => `<option>${x}</option>`).join('')}</select></label><label>Título<input id="aTit" required size="30"></label>
      <label>Papel<select id="aP"><option value="">—</option>${t.papeis.map(p => `<option value="${esc(p.id)}">${esc(p.codigo)} ${esc(p.nome)}</option>`).join('')}</select></label><label>Conta<input id="aC" size="12"></label>
      <label>Valor (R$)<input id="aV" inputmode="decimal" size="12" placeholder="1234.56"></label><label>Descrição<textarea id="aD"></textarea></label><label>Recomendação<textarea id="aR"></textarea></label><button class="btn primary">Registrar achado</button></form>`;
    $('fAch').onsubmit = async e => { e.preventDefault(); try { await api(`/api/auditor/trabalhos/${tid}/achados`, { method: 'POST', json: { tipo: $('aT').value, titulo: $('aTit').value, papel_id: $('aP').value, conta: $('aC').value, valor: $('aV').value, descricao: $('aD').value, recomendacao: $('aR').value, status: 'ABERTO' } }); telaAchados(tid); } catch (er) { toast(er.message, true); } };
  }

  /* ---------------- Revisão ---------------- */
  async function telaRevisao(tid) {
    nav('revisao'); const t = await carregar(tid); const j = await api(`/api/auditor/trabalhos/${tid}/revisoes`);
    const papel = id => t.papeis.find(x => x.id === id) || {};
    const aRevisar = t.papeis.filter(p => p.status === 'A REVISAR');
    const abertos = j.revisoes.filter(r => !r.resolvido_em);
    main.innerHTML = titulo('Revisão', `${aRevisar.length} papel(éis) aguardando revisão · ${abertos.length} ponto(s) em aberto`) +
      `<h2 class="aud-sec">Aguardando revisão</h2>` + (aRevisar.length ? `<div class="aud-grid">${aRevisar.map(p => `<a class="aud-card" href="#/p/${esc(p.id)}"><h3>${esc(p.codigo)} · ${esc(p.nome)}</h3><div class="s">Preparado por ${esc(p.preparado_por || '')} em ${dt(p.preparado_em)}</div></a>`).join('')}</div>` : '<div class="aud-vazio">Nada aguardando.</div>') +
      `<h2 class="aud-sec">Pontos em aberto</h2>` + (abertos.length ? `<table class="aud-tab"><thead><tr><th>Papel</th><th>Ponto</th><th>Autor</th><th>Aberto em</th></tr></thead><tbody>${abertos.map(r => { const p = papel(r.papel_id);
        return `<tr><td><a href="#/p/${esc(r.papel_id)}">${esc(p.codigo || '')} ${esc(p.nome || '')}</a></td><td>${esc(r.texto)}</td><td>${esc(r.autor)}</td><td>${dt(r.em)}</td></tr>`; }).join('')}</tbody></table>` : '<div class="aud-vazio">Nenhum ponto em aberto.</div>');
  }

  /* ---------------- Documentos ---------------- */
  async function telaDocumentos(tid) {
    nav('documentos'); const t = await carregar(tid); const j = await api(`/api/auditor/trabalhos/${tid}/documentos`);
    const papel = id => { const p = t.papeis.find(x => x.id === id); return p ? `${p.codigo} ${p.nome}` : '—'; };
    main.innerHTML = titulo('Documentos', 'Evidências do trabalho. Cada arquivo guarda o hash SHA-256 de quando foi recebido.') +
      (j.documentos.length ? `<table class="aud-tab"><thead><tr><th>Documento</th><th>Papel</th><th>Enviado por</th><th>Em</th><th>Hash</th></tr></thead><tbody>${j.documentos.map(d =>
        `<tr><td><a href="/api/auditor/documentos/${esc(d.id)}">${esc(d.nome)}</a> <span class="s">${(d.bytes / 1024).toFixed(0)} KB</span></td><td>${esc(papel(d.papel_id))}</td><td>${esc(d.enviado_por)}</td><td>${dt(d.em)}</td><td><code>${esc(d.sha256.slice(0, 12))}…</code></td></tr>`).join('')}</tbody></table>` : '<div class="aud-vazio">Nenhum documento.</div>') +
      `<form class="aud-row" id="fDoc"><label>Arquivo<input type="file" id="dArq" required></label><label>Papel<select id="dP"><option value="">—</option>${t.papeis.map(p => `<option value="${esc(p.id)}">${esc(p.codigo)} ${esc(p.nome)}</option>`).join('')}</select></label><button class="btn primary">Enviar</button></form>`;
    $('fDoc').onsubmit = async e => { e.preventDefault(); const f = new FormData(); f.append('file', $('dArq').files[0]);
      try { await api(`/api/auditor/trabalhos/${tid}/documentos?papel_id=${encodeURIComponent($('dP').value)}`, { method: 'POST', form: f }); toast('Documento guardado.'); telaDocumentos(tid); } catch (er) { toast(er.message, true); } };
  }

  /* ---------------- Histórico e acessos ---------------- */
  async function telaHistorico(tid) {
    nav('papeis'); await carregar(tid); const j = await api(`/api/auditor/trabalhos/${tid}/historico`);
    main.innerHTML = titulo('Histórico do trabalho', 'Tudo que mudou: quem, quando e o quê (não se apaga).') + `<table class="aud-tab"><thead><tr><th>Em</th><th>Quem</th><th>O quê</th><th>Ação</th><th>Detalhe</th></tr></thead><tbody>${j.historico.map(h =>
      `<tr><td>${esc(String(h.em).replace('T', ' ').slice(0, 16))}</td><td>${esc(h.usuario)}</td><td>${esc(h.entidade)}</td><td>${esc(h.acao)}</td><td><span class="s">${esc((h.depois || '').slice(0, 160))}</span></td></tr>`).join('')}</tbody></table>`;
  }
  async function telaAcessos() {
    nav(''); ctx(null); let j;
    try { j = await api('/api/auditor/acessos'); } catch (er) { main.innerHTML = `<div class="aud-vazio">${esc(er.message)}</div>`; return; }
    main.innerHTML = titulo('Acessos ao Auditor', 'Permissão auditor_acesso, concedida usuário por usuário. Quem não tem acesso não vê o Auditor.') +
      `<table class="aud-tab"><thead><tr><th>Usuário</th><th>Papel no Saldovera</th><th>Auditor</th><th></th></tr></thead><tbody>${j.usuarios.map(u =>
        `<tr><td>${esc(u.nome)}<br><span class="s">${esc(u.email)}</span></td><td>${esc(u.papel)}${u.ativo ? '' : ' (inativo)'}</td><td>${u.auditor_acesso ? `${st('OK')} <span class="s">desde ${dt(u.desde)} · ${esc(u.por || '')}</span>` : '—'}</td>
        <td><button class="btn ghost small" data-u="${esc(u.id)}" data-c="${u.auditor_acesso ? '0' : '1'}">${u.auditor_acesso ? 'Retirar acesso' : 'Conceder acesso'}</button></td></tr>`).join('')}</tbody></table>`;
    main.querySelectorAll('[data-u]').forEach(b => b.onclick = async () => { try { await api('/api/auditor/acessos/' + b.dataset.u, { method: 'POST', json: { conceder: b.dataset.c === '1' } }); telaAcessos(); } catch (er) { toast(er.message, true); } });
  }

  async function rota() {
    const h = location.hash.replace(/^#\/?/, '').split('/');
    try {
      if (h[0] === 't' && h[1]) {
        const s = h[2] || 'papeis';
        await ({ papeis: telaPapeis, fontes: telaFontes, solicitacoes: telaSolicitacoes, achados: telaAchados, revisao: telaRevisao, documentos: telaDocumentos, historico: telaHistorico }[s] || telaPapeis)(h[1]);
      } else if (h[0] === 'p' && h[1]) await telaPapel(h[1]);
      else if (h[0] === 'acessos') await telaAcessos();
      else await telaTrabalhos();
    } catch (er) { main.innerHTML = `<div class="aud-vazio">${esc(er.message)}</div>`; }
    main.focus({ preventScroll: true });
  }
  addEventListener('hashchange', rota);
  rota();
})();
