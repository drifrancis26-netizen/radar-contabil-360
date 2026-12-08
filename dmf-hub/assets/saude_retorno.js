/* Saldovera v3.0.190 — Contas sem retorno: o que foi enviado à operadora e não teve resposta, e o que foi analisado e não pago.
   Só aponta. Cobrança é feita pelo faturamento. */
(function () {
  'use strict';
  const { $, cid, esc, br, zero, dBr, chama, grava, toast, semEmpresa, api } = window.SV_SAUDE;
  const main = $('main');
  const FX = [['ate_30', 'Até 30 dias'], ['31_60', '31 a 60 dias'], ['61_90', '61 a 90 dias'], ['mais_90', 'Mais de 90 dias']];
  const rotFx = k => (FX.find(f => f[0] === k) || [k, k])[1];

  function desenha(p) {
    main.removeAttribute('aria-busy');
    const t = p.totais, f = p.faixas_sem_retorno, g = p.faixas_sem_pagamento;
    const tile = (r, v, s, alerta) => `<div class="cv-tile"><span>${r}</span><b class="${alerta ? 'sd-neg' : ''}">${v}</b>${s ? `<small>${s}</small>` : ''}</div>`;
    const soma = k => (Number(f[k]) + Number(g[k])).toFixed(2);
    const sem = p.enviados.filter(e => e.situacao === 'sem_retorno'), resp = p.enviados.filter(e => e.situacao === 'respondido');
    main.innerHTML = `
      <div class="cv-topo">
        <section class="panel cv-heroi${zero(t.em_aberto) ? ' zero' : ''}"><span class="rot">Em aberto com as operadoras</span><b>${br(t.em_aberto)}</b>
          <span class="sub">${br(t.sem_retorno)} enviado sem resposta · ${br(t.sem_pagamento)} analisado e não pago.</span></section>
        <div class="cv-tiles">${FX.map(([k, r]) => tile(r, br(soma(k)), '', k === 'mais_90' && !zero(soma(k)))).join('')}</div>
      </div>
      ${p.operadoras.length ? `<section class="panel cv-card"><h2>Por operadora</h2>
        <div class="cv-rol"><table class="cv-tab"><thead><tr><th>Operadora</th><th class="n">Enviado sem resposta</th><th class="n">Analisado e não pago</th><th class="n">Há mais de 90 dias</th></tr></thead>
        <tbody>${p.operadoras.map(o => `<tr><td data-th="Operadora">${esc(o.operadora)}<small>ANS ${esc(o.registro_ans)}</small></td><td class="n" data-th="Sem resposta">${br(o.sem_retorno)}</td>
          <td class="n" data-th="Não pago">${br(o.sem_pagamento)}</td><td class="n${zero(o.mais_90) ? '' : ' sd-neg'}" data-th="Mais de 90 dias">${br(o.mais_90)}</td></tr>`).join('')}</tbody></table></div></section>` : ''}
      <section class="panel cv-card"><h2>Analisado e não pago</h2><p class="muted">A operadora mandou a análise de conta com valor liberado, e nenhum demonstrativo de pagamento cita o protocolo. Vem sozinho das importações.</p>
        ${p.analisados_sem_pagamento.length ? `<div class="cv-rol"><table class="cv-tab"><thead><tr><th>Protocolo</th><th>Operadora</th><th>Desde</th><th class="n">Liberado</th><th>Faixa</th></tr></thead>
        <tbody>${p.analisados_sem_pagamento.map(x => `<tr><td data-th="Protocolo">${esc(x.protocolo)}<small>lote ${esc(x.lote || '—')} · análise ${esc(x.demonstrativo)}</small></td><td data-th="Operadora">${esc(x.operadora)}</td>
          <td data-th="Desde">${dBr(x.data_protocolo)}<small>${x.dias} dias</small></td><td class="n" data-th="Liberado">${br(x.liberado)}</td>
          <td data-th="Faixa"><span class="cv-pill ${x.faixa === 'mais_90' ? 'nao_localizado' : 'conferir'}">${rotFx(x.faixa)}</span></td></tr>`).join('')}</tbody></table></div>`
          : '<p class="muted">Nada pendente: todo protocolo analisado tem demonstrativo de pagamento, ou ainda não há análise importada.</p>'}</section>
      <section class="panel cv-card"><h2>Enviado sem resposta</h2><p class="muted">Lotes que vocês informaram como enviados e que nenhum demonstrativo (de pagamento ou de análise) cita, pelo número do lote ou do protocolo.</p>
        ${sem.length ? tabelaEnv(sem) : `<p class="muted">${p.enviados.length ? 'Todos os lotes informados já tiveram resposta.' : 'Nenhum lote informado ainda. Use o formulário abaixo.'}</p>`}</section>
      ${resp.length ? `<details class="panel cv-card"><summary><b>Já respondidos (${resp.length})</b></summary>${tabelaEnv(resp)}</details>` : ''}
      <section class="panel cv-card" id="novo" tabindex="-1"><h2>Informar lote enviado</h2><p class="muted">Lote ou protocolo, data em que foi enviado à operadora e valor apresentado. A resposta é procurada sozinha nos demonstrativos importados.</p>
        <form class="sd-form" id="fEnv">
          <label>Operadora<select id="fOp">${p.operadoras_conhecidas.map(o => `<option value="${esc(o.registro_ans)}">${esc(o.operadora || o.registro_ans)} · ANS ${esc(o.registro_ans)}</option>`).join('')}<option value="_outra">Outra operadora…</option></select></label>
          <label id="lAns" hidden>Registro ANS (6 dígitos)<input id="fAns" inputmode="numeric" maxlength="6" autocomplete="off"></label>
          <label id="lNome" hidden>Nome da operadora<input id="fNome" maxlength="120" autocomplete="off"></label>
          <label>Lote<input id="fLote" maxlength="40" autocomplete="off"></label>
          <label>Protocolo (opcional)<input id="fProt" maxlength="40" autocomplete="off"></label>
          <label>Data de envio<input id="fData" type="date" required></label>
          <label>Valor apresentado<input id="fValor" inputmode="decimal" placeholder="0,00" autocomplete="off" required></label>
          <div><button type="submit" class="btn primary">Incluir</button></div>
        </form>
        <details class="sd-cola"><summary>Colar várias linhas de uma planilha</summary>
          <p class="muted">Uma linha por lote, nesta ordem: operadora (nome ou registro ANS); lote; protocolo; data de envio; valor. Pode copiar direto do Excel. Se uma linha estiver errada, nada é gravado e o aviso diz qual.</p>
          <textarea id="fCola" aria-label="Linhas da planilha" placeholder="OPERADORA ALFA SAUDE;L80;;01/11/2026;1.500,00"></textarea>
          <div><button type="button" class="btn ghost" id="bCola">Incluir as linhas</button></div></details>
      </section>
      <p class="cv-rodape">Só mostra. A cobrança e o reenvio são feitos pelo faturamento, no portal da operadora.</p>`;
    const op = $('fOp'), outra = () => { const o = op.value === '_outra'; $('lAns').hidden = !o; $('lNome').hidden = !o; };
    if (!p.operadoras_conhecidas.length) op.value = '_outra';
    op.onchange = outra; outra();
    $('fData').max = new Date().toISOString().slice(0, 10);
    $('fEnv').onsubmit = async ev => {
      ev.preventDefault();
      const o = op.value === '_outra' ? { registro_ans: $('fAns').value, operadora: $('fNome').value } : { registro_ans: op.value };
      try { await grava(api('v3190', 'retorno/enviado'), 'POST', Object.assign(o, { lote: $('fLote').value, protocolo: $('fProt').value, data_envio: $('fData').value, valor: $('fValor').value }));
        toast('Lote incluído.'); await carrega(); }
      catch (e) { toast(e.message, true); }
    };
    $('bCola').onclick = async () => {
      try { const r = await grava(api('v3190', 'retorno/planilha'), 'POST', { texto: $('fCola').value }); toast(`${r.novos} linha(s) incluída(s).`); await carrega(); }
      catch (e) { toast(e.message, true); }
    };
  }
  function tabelaEnv(lst) {
    return `<div class="cv-rol"><table class="cv-tab"><thead><tr><th>Lote / protocolo</th><th>Operadora</th><th>Enviado em</th><th class="n">Valor</th><th>Situação</th><th></th></tr></thead>
      <tbody>${lst.map(e => `<tr><td data-th="Lote / protocolo">${esc(e.lote || '—')}<small>${e.protocolo ? 'protocolo ' + esc(e.protocolo) : ''}</small></td><td data-th="Operadora">${esc(e.operadora)}</td>
        <td data-th="Enviado em">${dBr(e.data_envio)}<small>${e.dias} dias</small></td><td class="n" data-th="Valor">${br(e.valor)}</td>
        <td data-th="Situação">${e.situacao === 'respondido' ? `<span class="cv-pill recebido">Respondido</span><small>${e.retorno.fonte === 'pagamento' ? 'pagamento' : 'análise'} ${esc(e.retorno.demonstrativo)} · liberado ${br(e.retorno.liberado)}</small>`
          : `<span class="cv-pill ${e.faixa === 'mais_90' ? 'nao_localizado' : 'conferir'}">${rotFx(e.faixa)}</span>`}</td>
        <td data-th=""><button type="button" class="btn link small" data-id="${e.id}">Excluir</button></td></tr>`).join('')}</tbody></table></div>`;
  }
  async function carrega() {
    if (!cid) return semEmpresa(main);
    main.setAttribute('aria-busy', 'true');
    try { desenha(await chama(api('v3190', 'retorno'))); }
    catch (e) { if (window.SVEstado) window.SVEstado(main, 'erro', { titulo: 'Não foi possível abrir', texto: e.message, tentar: () => carrega() }); else main.innerHTML = `<section class="panel cv-vazio"><h2>Não foi possível abrir</h2><p>${esc(e.message)}</p></section>`; }
  }
  main.addEventListener('click', async ev => {
    const b = ev.target.closest('button[data-id]'); if (!b) return;
    if (!(await SVConfirma('Tirar este lote da lista?'))) return;
    try { await grava(api('v3190', 'retorno/enviado/' + encodeURIComponent(b.dataset.id)), 'DELETE'); await carrega(); } catch (e) { toast(e.message, true); }
  });
  // a8: "Informar lote enviado" rola E move o foco para o formulario (nao so a ancora).
  $('bNovo').addEventListener('click', () => { setTimeout(() => { const s = $('novo'); if (s) s.scrollIntoView({ block: 'start' }); const f = $('fLote') || $('fOp'); if (f) f.focus(); }, 0); });
  carrega();
})();
