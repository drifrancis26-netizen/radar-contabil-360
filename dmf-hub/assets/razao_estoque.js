/* Saldovera v3.0.201 — Conferência de estoque dentro do Conciliador de Razão.
   Numa conta de estoque, o botão "Conferir estoque" troca os dois lados do Razão pela conferência:
   relatório de estoque do cliente (X) × Razão da conta (Y). Mostra o estoque final avaliado a custo, a diferença com o
   saldo contábil, a ponte do CMV, as entradas que estão só em um dos lados e o ajuste proposto (estoque × CMV).
   O ajuste só vale depois de "Aprovar ajuste"; o arquivo para o sistema contábil sai só do que foi aprovado. */
(function () {
  'use strict';
  const $ = id => document.getElementById(id);
  const cid = () => (window.DMF && window.DMF.cid) || new URLSearchParams(location.search).get('c') || '';
  const enc = encodeURIComponent;
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const BRL = new Intl.NumberFormat('pt-BR', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  const QTD = new Intl.NumberFormat('pt-BR', { minimumFractionDigits: 0, maximumFractionDigits: 3 });
  const CUS = new Intl.NumberFormat('pt-BR', { minimumFractionDigits: 2, maximumFractionDigits: 6 });
  const brl = v => { const n = Number(v || 0); return n < 0 ? '−' + BRL.format(-n) : BRL.format(n); };
  const sld = v => { const n = Number(v || 0); return n ? BRL.format(Math.abs(n)) + (n > 0 ? ' D' : ' C') : '0,00'; };
  const qtd = v => (v === null || v === undefined || v === '') ? '—' : (Number(v) < 0 ? '−' + QTD.format(-Number(v)) : QTD.format(Number(v)));
  const dbr = d => d && d.length >= 10 ? `${d.slice(8, 10)}/${d.slice(5, 7)}/${d.slice(0, 4)}` : (d || '');
  const mes = d => { const m = ['jan', 'fev', 'mar', 'abr', 'mai', 'jun', 'jul', 'ago', 'set', 'out', 'nov', 'dez']; return d ? `${m[+d.slice(5, 7) - 1]}/${d.slice(0, 4)}` : ''; };
  const plur = (n, a, b) => `${n.toLocaleString('pt-BR')} ${n === 1 ? a : b}`;
  const semAc = t => String(t || '').normalize('NFD').replace(/[̀-ͯ]/g, '').toUpperCase();
  const PARECE = /\b(ESTOQUES?|MERCADORIAS?|PRODUTOS? ACABADOS?|PRODUTOS? EM ELABORACAO|MATERIAS?[ -]PRIMAS?|INSUMOS?|ALMOXARIFADO|MATERIAL DE CONSUMO)\b/;
  const METODO = { medio_movel: 'Custo médio móvel', medio_entradas: 'Médio das compras', ultimo_custo: 'Último custo aprovado', informado: 'Informado', relatorio: 'Do relatório', sem_custo: 'Sem custo' };
  const toast = (m, err) => { const t = $('toast'); if (!t) return; t.textContent = m; t.className = 'toast' + (err ? ' err' : ''); t.hidden = false; clearTimeout(toast.t); toast.t = setTimeout(() => { t.hidden = true; }, err ? 8000 : 3500); };
  let csrf = '';
  async function api(url, opt = {}) {
    if (!csrf) csrf = (await (await fetch('/api/bootstrap', { credentials: 'same-origin', cache: 'no-store' })).json()).csrf;
    const h = { 'x-dmf-csrf': csrf }; if (opt.json) h['content-type'] = 'application/json';
    const r = await fetch(url, { method: opt.method || 'GET', credentials: 'same-origin', cache: 'no-store', headers: h, body: opt.json ? JSON.stringify(opt.json) : opt.body });
    const b = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(typeof b.detail === 'string' ? b.detail : (b.detail && b.detail.mensagem) || 'Não foi possível concluir.');
    return b;
  }
  const B = () => '/api/v3201/company/' + enc(cid()) + '/estoque';

  const S = { on: false, conta: '', info: null, d: null, fim: '', filtro: 'desta', sel: new Set(), q: '', mapeadas: new Set() };

  // ------------------------------------------------------------ entrada na tela do Razão
  const btn = document.createElement('button');
  btn.type = 'button'; btn.className = 'btn ghost'; btn.id = 'btnEstq'; btn.hidden = true; btn.textContent = 'Conferir estoque';
  btn.title = 'Cruzar o relatório de estoque do cliente com o Razão desta conta e propor o ajuste do CMV';
    const dica = document.createElement('div');
  dica.className = 'eq-dica'; dica.hidden = true;
  const lh = document.querySelector('.ledger-head'); if (lh) lh.appendChild(dica);
  const view = document.createElement('section');
  view.id = 'estqView'; view.className = 'eq'; view.hidden = true; view.setAttribute('aria-label', 'Conferência de estoque');
  document.querySelector('main.rz').appendChild(view);
  const ESCONDE = ['.toolbar', '.sides', '#orfas', '#tray', '#trayInfo', '#rzProx'];
  let antes = [];

  function ligar(on) {
    S.on = on;
    if (on) { antes = ESCONDE.map(q => [q, document.querySelector(q) && document.querySelector(q).hidden]); ESCONDE.forEach(q => { const e = document.querySelector(q); if (e) e.hidden = true; }); }
    else antes.forEach(([q, h]) => { const e = document.querySelector(q); if (e) e.hidden = h; });
    view.hidden = !on; dica.hidden = on || !btn.dataset.estoque;
    const u = new URL(location.href); if (on) u.searchParams.set('vista', 'estoque'); else u.searchParams.delete('vista'); history.replaceState(null, '', u);
    if (on) { carregar(); view.scrollIntoView({ block: 'start', behavior: 'smooth' }); }
  }
  btn.onclick = () => ligar(true);
  dica.addEventListener('click', e => { if (e.target.closest('[data-eq-abrir]')) ligar(true); });

  async function mapeadas() {
    try { const r = await api(B() + '/relatorios'); S.mapeadas = new Set(r.relatorios.map(x => x.conta).filter(Boolean)); S.temRel = r.relatorios.length > 0; }
    catch (_) { S.mapeadas = new Set(); }
  }

  document.addEventListener('sv:razao-conta', async ev => {
    const { conta, info } = ev.detail || {};
    const trocou = conta !== S.conta;
    S.conta = conta; S.info = info;
    if (!S.mapeadas.size && !S.pediu) { S.pediu = true; await mapeadas(); }
    const e = info && (/^1/.test(info.classificacao || '') && PARECE.test(semAc(info.nome))) || S.mapeadas.has(conta);
    btn.hidden = !e; btn.dataset.estoque = e ? '1' : '';
    dica.innerHTML = e ? `<span>Conta de estoque: confira o saldo com o relatório de estoque do cliente e veja o ajuste do CMV.</span><button type="button" class="btn brand small" data-eq-abrir>Conferir estoque<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M5 12h14M13 6l6 6-6 6"/></svg></button>` : '';
    dica.hidden = !e || S.on;
    if (trocou) { S.sel.clear(); S.fim = ''; }
    if (S.on) { if (e) carregar(); else ligar(false); }
    else if (e && new URLSearchParams(location.search).get('vista') === 'estoque' && !S.abriuUrl) { S.abriuUrl = true; ligar(true); }
  });

  // ------------------------------------------------------------ dados
  async function carregar() {
    if (!S.conta) return;
    if (!S.d || S.d.conta.conta !== S.conta) view.innerHTML = '<div class="eq-carrega sv-esqueleto" aria-busy="true">Conferindo o estoque…</div>';
    try { S.d = await api(B() + '/conferencia/' + enc(S.conta) + (S.fim ? '?fim=' + enc(S.fim) : '')); }
    catch (e) { view.innerHTML = `<p class="eq-erro">${esc(e.message)}</p>`; return; }
    S.fim = S.d.fim;
    const ks = new Set(S.d.produtos.map(p => p.chave)); [...S.sel].forEach(k => { if (!ks.has(k)) S.sel.delete(k); });
    desenhar();
  }

  function visiveis() {
    const q = semAc(S.q).split(/\s+/).filter(Boolean);
    return S.d.produtos.filter(p => (S.filtro === 'todos' || (S.filtro === 'desta' ? p.conta === S.conta : !p.conta))
      && q.every(w => semAc(`${p.produto} ${p.local} ${p.ref} ${p.arquivo}`).includes(w)));
  }

  // ------------------------------------------------------------ desenho
  function desenhar() {
    const d = S.d, r = d.razao, rel = d.relatorio, dif = Number(d.diferenca);
    const temRel = d.periodos.length > 0, desta = d.produtos.filter(p => p.conta === S.conta);
    const semConta = d.produtos.filter(p => !p.conta).length, sug = d.produtos.filter(p => p.sugerida).length;
    if (!temRel) {
      view.innerHTML = `${topo(d)}<div class="eq-vazio"><h3>Importe o relatório de estoque do cliente</h3>
        <p>O relatório de movimentação ou de posição do estoque (PDF, Excel ou CSV), um arquivo por produto ou todos juntos. Pode escolher a pasta inteira: o nome da pasta vira o local (ex.: a pasta <b>BA</b> com os relatórios da Bahia).</p>
        <ol class="how"><li>Cada relatório é conferido pela própria soma: saldo anterior + entradas − saídas tem de dar o estoque final. O que não fecha não entra.</li>
        <li>Ligue os produtos a esta conta de estoque (uma vez; fica guardado).</li><li>O Saldovera avalia o estoque a custo, compara com o Razão e propõe o ajuste do CMV para você aprovar.</li></ol>
        ${botoesImportar(true)}<p class="small muted" id="eqSt" role="status"></p></div>`;
      ligarTopo(); return;
    }
    const zero = desta.length && dif === 0;
    view.innerHTML = `${topo(d)}
      ${d.avisos.length ? `<div class="eq-aviso" role="note">${d.avisos.map(esc).join('<br>')}</div>` : ''}
      <section class="eq-prova" aria-label="Relatório × Razão">
        <div class="eq-lado x"><span class="eq-rot">Relatório do cliente</span><b class="num">${brl(rel.estoque_final)}</b><small>estoque final avaliado a custo · ${plur(rel.produtos, 'produto', 'produtos')}</small></div>
        <div class="eq-meio ${zero ? 'ok' : desta.length ? 'dif' : ''}"><span class="eq-rot">${zero ? 'Confere' : 'Diferença'}</span><b class="num">${desta.length ? (zero ? '<i class="eq-check" aria-hidden="true">✓</i>0,00' : brl(Math.abs(dif))) : '—'}</b>
          <small>${!desta.length ? 'ligue os produtos a esta conta' : zero ? 'o saldo do Razão é o estoque do relatório' : dif > 0 ? 'o Razão tem mais estoque que o relatório' : 'o Razão tem menos estoque que o relatório'}</small></div>
        <div class="eq-lado y"><span class="eq-rot">Razão da conta</span><b class="num">${sld(r.saldo_final)}</b><small>saldo final em ${esc(d.conta.fim)}</small></div>
      </section>
      ${desta.length ? ponte(d) : ''}
      ${ajuste(d)}
      <section class="eq-card" aria-labelledby="eqProdT">
        <header class="eq-ch"><div><h3 id="eqProdT">Produtos do relatório</h3><p class="small muted">${plur(desta.length, 'produto ligado', 'produtos ligados')} a esta conta${semConta ? ` · ${plur(semConta, 'sem conta', 'sem conta')}` : ''}${sug ? ` · <b>${plur(sug, 'sugestão', 'sugestões')}</b> pelo nome` : ''}. Clique no custo para informar outro.</p></div>
          <div class="seg" role="radiogroup" aria-label="Mostrar">${[['desta', 'Desta conta'], ['sem', 'Sem conta'], ['todos', 'Todos']].map(([v, t]) => `<button type="button" role="radio" aria-checked="${S.filtro === v}" data-eqf="${v}">${t}</button>`).join('')}</div></header>
        <div class="eq-ferr"><input type="search" id="eqQ" placeholder="Buscar produto, local ou arquivo" aria-label="Buscar produto" value="${esc(S.q)}">
          <span class="small muted" id="eqSelN"></span><button type="button" class="btn ghost small" id="eqLig" disabled>Ligar a esta conta</button><button type="button" class="btn ghost small" id="eqDes" disabled>Desligar</button></div>
        <div class="eq-tab-wrap"><table class="eq-tab"><thead><tr><th class="ck"><input type="checkbox" id="eqTodos" aria-label="Marcar todos os visíveis"></th><th>Produto</th><th>Local</th><th class="r">Qtd. anterior</th><th class="r">Entradas</th><th class="r">Saídas</th><th class="r">Qtd. final</th><th class="r">Custo unit.</th><th class="r">Valor</th><th>Conta</th></tr></thead>
          <tbody id="eqRows"></tbody><tfoot id="eqFoot"></tfoot></table></div>
      </section>
      ${desta.length ? entradas(d) : ''}`;
    ligarTopo(); linhas(); ligarAjuste(); ligarProdutos();
  }

  function topo(d) {
    const ops = d.periodos.map(p => `<option value="${esc(p.fim)}" ${p.fim === d.fim ? 'selected' : ''}>${esc(mes(p.fim))} · ${plur(p.produtos, 'produto', 'produtos')}</option>`).join('');
    const xl = d.fim ? B() + '/conferencia-xlsx/' + enc(S.conta) + '?fim=' + enc(d.fim) : '';
    return `<header class="eq-topo"><div><h2>Conferência de estoque</h2><p class="small muted">Relatório de estoque do cliente × Razão da conta ${esc(d.conta.conta)} · ${esc(d.conta.nome)}</p></div>
      <div class="eq-acoes">${ops ? `<label><span class="sr-only">Mês do relatório</span><select id="eqMes">${ops}</select></label>` : ''}
        ${xl ? `<a class="btn ghost" href="${esc(xl)}">Excel da conferência</a>` : ''}${d.periodos.length ? botoesImportar(false) : ''}
        <button type="button" class="btn ghost" id="eqVolta">Voltar ao Razão</button></div></header>`;
  }

  function botoesImportar(grande) {
    return `<span class="eq-imp${grande ? ' grande' : ''}"><label class="btn ${grande ? 'brand' : 'ghost'}">Importar relatório<input type="file" id="eqArq" accept=".pdf,.xlsx,.csv,.txt,.zip" multiple hidden></label>
      <label class="btn ghost" title="Escolher a pasta com os relatórios (as subpastas viram o local)">Escolher pasta<input type="file" id="eqPasta" webkitdirectory multiple hidden></label></span>`;
  }

  function ponte(d) {
    const r = d.razao, f = Number(d.cmv_apurado) - Number(d.cmv_lancado);
    return `<section class="eq-ponte" aria-label="Ponte do CMV">
      <div><span>Estoque inicial <small>Razão</small></span><b class="num">${sld(r.saldo_anterior)}</b></div><i aria-hidden="true">+</i>
      <div><span>Entradas <small>débitos do Razão</small></span><b class="num">${brl(r.debitos)}</b></div><i aria-hidden="true">−</i>
      <div><span>Estoque final <small>relatório avaliado</small></span><b class="num">${brl(d.relatorio.estoque_final)}</b></div><i aria-hidden="true">=</i>
      <div class="tot"><span>CMV apurado</span><b class="num">${brl(d.cmv_apurado)}</b></div>
      <div class="sep"><span>CMV já baixado <small>créditos do Razão</small></span><b class="num">${brl(d.cmv_lancado)}</b></div>
      <div class="${f ? 'dif' : 'ok'}"><span>Falta ajustar</span><b class="num">${f ? (f > 0 ? '' : '−') + BRL.format(Math.abs(f)) : '0,00'}</b></div></section>`;
  }

  function ajuste(d) {
    const a = d.ajuste_do_mes, p = d.proposta, cfg = d.config;
    const txt = d.fim ? B() + '/ajustes.txt?fim=' + enc(d.fim) + '&conta=' + enc(S.conta) : '';
    if (a) {
      const lanc = a.debito && Number(a.valor);
      return `<section class="eq-card eq-aj feito" aria-label="Ajuste aprovado"><div class="eq-aj-t"><span class="selo pos">Aprovado</span>
        <h3>${lanc ? `Ajuste de ${brl(a.valor)} aprovado` : 'Avaliação do estoque aprovada, sem ajuste'}</h3>
        <p class="small muted">Por ${esc(a.aprovado_por)} em ${esc(new Date(a.aprovado_em).toLocaleString('pt-BR'))}. ${lanc ? `Débito ${esc(a.debito)} · Crédito ${esc(a.credito)} · ${esc(a.historico)}` : 'A avaliação de cada produto fica como estoque inicial do mês seguinte.'}</p></div>
        <div class="eq-aj-b">${lanc ? `<a class="btn brand" href="${esc(txt)}">Baixar arquivo do ajuste</a>` : ''}<button type="button" class="btn ghost danger" id="eqDesf" data-id="${esc(a.id)}">Desfazer aprovação</button></div></section>`;
    }
    if (!p) {
      const desta = d.produtos.some(x => x.conta === S.conta);
      if (!desta) return '';
      return `<section class="eq-card eq-aj" aria-label="Avaliação"><div class="eq-aj-t"><h3>Sem diferença para ajustar</h3><p class="small muted">Aprove a avaliação para guardar o custo de cada produto: ele vira o estoque inicial avaliado do mês seguinte (custo médio móvel).</p></div>
        <div class="eq-aj-b"><button type="button" class="btn brand" id="eqAprova">Aprovar avaliação</button></div></section>`;
    }
    const nomeC = c => c === S.conta ? `${c} · ${d.conta.nome}` : c ? `${c}${cfg.conta_cmv_nome && c === cfg.conta_cmv ? ' · ' + cfg.conta_cmv_nome : ''}` : 'conta de CMV';
    return `<section class="eq-card eq-aj" aria-labelledby="eqAjT"><div class="eq-aj-t"><span class="selo warn">Proposto</span><h3 id="eqAjT">Ajuste proposto de ${brl(p.valor)}</h3><p class="small muted">${esc(p.explicacao)}. Nada é lançado antes da sua aprovação.</p></div>
      <div class="eq-aj-lanc"><div><span>Data</span><b>${esc(dbr(p.data))}</b></div><div><span>Débito</span><b>${esc(nomeC(p.debito))}</b></div><div><span>Crédito</span><b>${esc(nomeC(p.credito))}</b></div><div class="r"><span>Valor</span><b class="num">${brl(p.valor)}</b></div></div>
      <div class="eq-aj-cfg"><label class="fld">Conta de CMV <small class="muted">(código reduzido)</small><input id="eqCmv" inputmode="numeric" value="${esc(cfg.conta_cmv)}" placeholder="Ex.: 512"></label>
        <label class="fld">Centro de custo <small class="muted">(opcional)</small><input id="eqCc" value="${esc(cfg.cc)}" maxlength="20"></label>
        <label class="fld wide">Histórico<input id="eqHist" maxlength="200" value="${esc(p.historico)}"></label></div>
      ${p.bloqueios.length ? `<ul class="eq-bloq">${p.bloqueios.map(b => `<li>${esc(b)}</li>`).join('')}</ul>` : ''}
      ${d.negativos.length ? `<p class="eq-neg small">Estoque negativo no relatório: ${esc(d.negativos.join(', '))}. Confira com o cliente antes de aprovar.</p>` : ''}
      <div class="eq-aj-b"><button type="button" class="btn ghost" id="eqSalvaCfg">Salvar conta de CMV</button><button type="button" class="btn brand" id="eqAprova" ${p.bloqueios.length ? 'disabled' : ''}>Aprovar ajuste</button></div></section>`;
  }

  function entradas(d) {
    const e = d.entradas;
    const li = (x, rz) => rz
      ? `<li><span class="d">${esc(dbr(x.data))}</span><span class="h">${esc(x.historico)}</span><b class="num">${brl(x.valor)}</b></li>`
      : `<li><span class="d">${esc(dbr(x.data))}</span><span class="h"><b>Doc ${esc(x.doc)}</b> ${esc(x.historico)}<small>${esc(x.produto)}${x.local ? ' · ' + esc(x.local) : ''} · ${qtd(x.qtd)}</small></span><b class="num">${brl(x.valor)}</b></li>`;
    const dv = e.diferencas_valor || [];
    return `<section class="eq-card" aria-labelledby="eqEntT"><header class="eq-ch"><div><h3 id="eqEntT">Entradas: relatório × Razão</h3>
      <p class="small muted">${plur(e.casados, 'nota casada', 'notas casadas')} (${brl(e.valor_casado)}) pelo número da nota no histórico e pelo valor. Abaixo, o que está só em um dos lados.</p></div></header>
      <div class="sides eq-sides">
        <section class="side-col"><header class="sc-head"><h3 class="eq-x">Só no relatório</h3><span class="num">${plur(e.n_so_relatorio, 'entrada', 'entradas')} · ${brl(e.valor_so_relatorio)}</span></header>
          <p class="small muted eq-sub">Compra no estoque do cliente sem nota no Razão: nota não lançada, lançada em outra conta ou com outro número.</p>
          <ul class="eq-list">${e.so_relatorio.map(x => li(x, false)).join('') || '<li class="vazio">Nada sobrando deste lado.</li>'}</ul>${e.n_so_relatorio > e.so_relatorio.length ? `<p class="small muted eq-sub">Mostrando ${e.so_relatorio.length}; o Excel traz todas.</p>` : ''}</section>
        <section class="side-col"><header class="sc-head"><h3 class="eq-y">Só no Razão</h3><span class="num">${plur(e.n_so_razao, 'débito', 'débitos')} · ${brl(e.valor_so_razao)}</span></header>
          <p class="small muted eq-sub">Débito na conta de estoque sem entrada no relatório: produto não ligado, frete/imposto no custo ou lançamento a revisar.</p>
          <ul class="eq-list">${e.so_razao.map(x => li(x, true)).join('') || '<li class="vazio">Nada sobrando deste lado.</li>'}</ul></section>
      </div>
      ${dv.length ? `<details class="eq-dv"><summary>${plur(dv.length, 'nota casada', 'notas casadas')} com diferença de valor</summary><ul class="eq-list">${dv.map(m => `<li><span class="d">${esc(dbr(m.relatorio[0].data))}</span><span class="h"><b>Doc ${esc(m.relatorio[0].doc)}</b> ${esc(m.relatorio[0].historico)}</span><b class="num">${brl(m.diferenca)}</b></li>`).join('')}</ul></details>` : ''}
    </section>`;
  }

  function linhas() {
    const vis = visiveis(), tb = $('eqRows'); if (!tb) return;
    tb.innerHTML = vis.map(p => {
      const al = p.alertas.length ? `<span class="eq-al" title="${esc(p.alertas.join('\n'))}">${esc(p.alertas[0])}</span>` : '';
      const conta = p.conta ? (p.conta === S.conta ? '<span class="selo pos">Esta conta</span>' : `<span class="selo">${esc(p.conta)}${p.conta_nome ? ' · ' + esc(p.conta_nome) : ''}</span>`) : (p.sugerida ? '<span class="selo info" title="O nome do produto aparece no nome desta conta">Sugerida</span>' : '<span class="muted small">—</span>');
      const neg = Number(p.qtd_final) < 0;
      return `<tr data-k="${esc(p.chave)}" class="${S.sel.has(p.chave) ? 'sel' : ''}"><td class="ck"><input type="checkbox" ${S.sel.has(p.chave) ? 'checked' : ''} aria-label="Marcar ${esc(p.produto)}"></td>
        <td><b>${esc(p.produto)}</b><small>${p.ref ? 'Ref. ' + esc(p.ref) + ' · ' : ''}${esc(p.arquivo)}</small>${al}</td><td>${esc(p.local || '—')}</td>
        <td class="r num">${qtd(p.qtd_anterior)}</td><td class="r num">${qtd(p.qtd_entradas)}</td><td class="r num">${qtd(p.qtd_saidas)}</td><td class="r num${neg ? ' neg' : ''}">${qtd(p.qtd_final)}</td>
        <td class="r"><button type="button" class="eq-custo" data-custo title="${esc(p.memoria || 'Informe o custo unitário')}">${p.custo === null ? 'Informar' : CUS.format(Number(p.custo))}</button><small class="eq-met ${p.metodo}">${esc(METODO[p.metodo] || p.metodo)}</small></td>
        <td class="r num">${brl(p.valor)}</td><td>${conta}</td></tr>`;
    }).join('') || `<tr><td colspan="10" class="vazio">${S.filtro === 'desta' ? 'Nenhum produto ligado a esta conta. Veja "Sem conta" e ligue os produtos desta conta.' : 'Nenhum produto neste filtro.'}</td></tr>`;
    const tot = vis.reduce((s, p) => s + Number(p.valor || 0), 0);
    $('eqFoot').innerHTML = vis.length ? `<tr><td></td><td colspan="7">${plur(vis.length, 'produto', 'produtos')}</td><td class="r num">${brl(tot)}</td><td></td></tr>` : '';
    selN();
  }

  function selN() {
    const n = S.sel.size;
    if ($('eqSelN')) $('eqSelN').textContent = n ? plur(n, 'marcado', 'marcados') : '';
    if ($('eqLig')) $('eqLig').disabled = !n; if ($('eqDes')) $('eqDes').disabled = !n;
    const vis = visiveis(), t = $('eqTodos');
    if (t) { const m = vis.filter(p => S.sel.has(p.chave)).length; t.checked = vis.length > 0 && m === vis.length; t.indeterminate = m > 0 && m < vis.length; }
  }

  // ------------------------------------------------------------ ações
  function ligarTopo() {
    if ($('eqVolta')) $('eqVolta').onclick = () => ligar(false);
    if ($('eqMes')) $('eqMes').onchange = e => { S.fim = e.target.value; carregar(); };
    ['eqArq', 'eqPasta'].forEach(id => { if ($(id)) $(id).onchange = e => importar([...e.target.files]); });
  }

  async function importar(files) {
    files = files.filter(f => /\.(pdf|xlsx|csv|txt|zip|rar)$/i.test(f.name));
    if (!files.length) { toast('Nenhum PDF, Excel, CSV ou ZIP na escolha.', true); return; }
    const st = () => $('eqSt') || (view.querySelector('.eq-topo p') || {});
    let ok = 0, prod = 0; const erros = [];
    for (let i = 0; i < files.length; i++) {
      const f = files[i];
      st().textContent = `Lendo ${i + 1} de ${files.length}: ${f.webkitRelativePath || f.name}…`;
      const fd = new FormData(); fd.append('file', f); fd.append('caminho', f.webkitRelativePath || f.name);
      try {
        const r = await api(B() + '/relatorios', { method: 'POST', body: fd });
        r.arquivos.forEach(a => { if (a.ok) { ok++; prod += a.produtos.length; } else erros.push(`${a.arquivo}: ${a.erro}`); });
      } catch (e) { erros.push(`${f.webkitRelativePath || f.name}: ${e.message}`); }
    }
    S.fim = ''; await mapeadas(); await carregar();
    toast(`${plur(ok, 'arquivo lido', 'arquivos lidos')} (${plur(prod, 'produto', 'produtos')})${erros.length ? ` · ${erros.length} com problema` : ''}`, erros.length > 0);
    if (erros.length) {
      const box = document.createElement('div'); box.className = 'eq-aviso err'; box.setAttribute('role', 'alert');
      box.innerHTML = `<b>${plur(erros.length, 'arquivo não entrou', 'arquivos não entraram')}</b> (nada deles foi gravado):<ul>${erros.slice(0, 30).map(x => `<li>${esc(x)}</li>`).join('')}</ul>`;
      view.querySelector('.eq-topo').after(box);
    }
  }

  function ligarProdutos() {
    view.querySelectorAll('[data-eqf]').forEach(b => b.onclick = () => { S.filtro = b.dataset.eqf; view.querySelectorAll('[data-eqf]').forEach(x => x.setAttribute('aria-checked', String(x === b))); linhas(); });
    const q = $('eqQ'); if (q) q.oninput = () => { S.q = q.value; linhas(); };
    $('eqTodos').onchange = e => { visiveis().forEach(p => e.target.checked ? S.sel.add(p.chave) : S.sel.delete(p.chave)); linhas(); };
    $('eqRows').addEventListener('change', e => {
      const tr = e.target.closest('tr[data-k]'); if (!tr || e.target.type !== 'checkbox') return;
      e.target.checked ? S.sel.add(tr.dataset.k) : S.sel.delete(tr.dataset.k); tr.classList.toggle('sel', e.target.checked); selN();
    });
    $('eqRows').addEventListener('click', e => { const b = e.target.closest('[data-custo]'); if (b) custo(b.closest('tr').dataset.k, b); });
    const mapa = async conta => {
      try { await api(B() + '/mapa', { method: 'POST', json: { chaves: [...S.sel], conta } }); S.sel.clear(); await mapeadas(); toast(conta ? 'Produtos ligados a esta conta' : 'Produtos desligados'); carregar(); }
      catch (e) { toast(e.message, true); }
    };
    $('eqLig').onclick = () => mapa(S.conta);
    $('eqDes').onclick = () => mapa('');
  }

  function custo(chave, alvo) {
    const p = S.d.produtos.find(x => x.chave === chave); if (!p) return;
    const td = alvo.closest('td');
    td.innerHTML = `<form class="eq-cform"><input aria-label="Custo unitário de ${esc(p.produto)}" inputmode="decimal" value="${p.metodo === 'informado' && p.custo ? CUS.format(Number(p.custo)) : ''}" placeholder="${p.custo ? CUS.format(Number(p.custo)) : '0,00'}"><button class="btn small brand">Salvar</button>${p.metodo === 'informado' ? '<button type="button" class="btn small ghost" data-limpa>Calcular</button>' : ''}</form><small class="muted">${esc(p.memoria || '')}</small>`;
    const f = td.querySelector('form'), inp = f.querySelector('input'); inp.focus();
    const envia = async v => { try { await api(B() + '/custo', { method: 'POST', json: { chave, fim: S.fim, custo: v } }); carregar(); } catch (e) { toast(e.message, true); } };
    f.onsubmit = ev => { ev.preventDefault(); if (inp.value.trim()) envia(inp.value.trim()); else linhas(); };
    inp.onkeydown = ev => { if (ev.key === 'Escape') linhas(); };
    const l = f.querySelector('[data-limpa]'); if (l) l.onclick = () => envia('');
  }

  function ligarAjuste() {
    const salvaCfg = async silencioso => {
      const cmv = ($('eqCmv') || {}).value, cc = ($('eqCc') || {}).value;
      if (cmv === undefined) return true;
      try { await api(B() + '/conta/' + enc(S.conta), { method: 'POST', json: { conta_cmv: cmv.trim(), cc: (cc || '').trim() } }); if (!silencioso) { toast('Conta de CMV guardada para esta conta de estoque'); carregar(); } return true; }
      catch (e) { toast(e.message, true); return false; }
    };
    if ($('eqSalvaCfg')) $('eqSalvaCfg').onclick = () => salvaCfg(false);
    if ($('eqCmv')) $('eqCmv').onchange = () => salvaCfg(false);
    if ($('eqAprova')) $('eqAprova').onclick = async () => {
      const p = S.d.proposta;
      const msg = p
        ? `Aprovar o ajuste de estoque de R$ ${brl(p.valor)}?\n\nDébito ${p.debito} · Crédito ${p.credito} em ${dbr(p.data)}. O lançamento entra no arquivo do ajuste; a avaliação de cada produto vira o estoque inicial do mês seguinte.`
        : 'Aprovar a avaliação do estoque?\n\nO custo de cada produto fica guardado como estoque inicial avaliado do mês seguinte.';
      if (!(await SVConfirma(msg, { acao: p ? 'Aprovar ajuste' : 'Aprovar avaliação' }))) return;
      try {
        await api(B() + '/conferencia/' + enc(S.conta) + '/aprovar', { method: 'POST', json: { fim: S.fim, valor: p ? p.valor : '0', historico: ($('eqHist') || {}).value || '' } });
        toast(p ? 'Ajuste aprovado. Baixe o arquivo para importar no sistema contábil.' : 'Avaliação aprovada'); carregar();
      } catch (e) { toast(e.message, true); carregar(); }
    };
    if ($('eqDesf')) $('eqDesf').onclick = async e => {
      if (!(await SVConfirma('Desfazer a aprovação deste ajuste?\n\nO lançamento sai do arquivo e a avaliação do mês deixa de valer como estoque inicial do mês seguinte. Se o arquivo já foi importado no sistema contábil, exclua o lançamento lá também.', { acao: 'Desfazer', perigo: true }))) return;
      try { await api(B() + '/ajuste/' + enc(e.target.dataset.id) + '/desfazer', { method: 'POST', json: {} }); toast('Aprovação desfeita'); carregar(); } catch (err) { toast(err.message, true); }
    };
  }
})();
