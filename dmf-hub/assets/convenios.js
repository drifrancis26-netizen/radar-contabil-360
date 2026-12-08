/* Saldovera v3.0.189 — Convênios: importa o Demonstrativo de Pagamento (XML TISS) e confere com o extrato do banco.
   A tela só mostra e registra a confirmação da pessoa. Nada é lançado nem baixado. */
(function () {
  'use strict';
  const $ = id => document.getElementById(id);
  const cid = new URLSearchParams(location.search).get('c') || '';
  const API = '/api/v3189/company/' + encodeURIComponent(cid) + '/convenios';
  const esc = s => String(s == null ? '' : s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const dBr = d => d ? d.split('-').reverse().join('/') : '';
  const fmt = new Intl.NumberFormat('pt-BR', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  // os valores chegam como texto com duas casas ("1234.56"); formata sem passar por conta em ponto flutuante
  const br = v => { const s = String(v == null ? '0.00' : v), neg = s.startsWith('-'), [i, d = '00'] = s.replace('-', '').split('.');
    return (neg ? '−' : '') + 'R$ ' + i.replace(/\B(?=(\d{3})+(?!\d))/g, '.') + ',' + (d + '00').slice(0, 2); };
  const pct = v => fmt.format(Number(v || 0)) + '%';
  const zero = v => !v || /^-?0+(\.0+)?$/.test(String(v));
  const ROT = { recebido: 'Recebido', nao_localizado: 'Não localizado no banco', conferir: 'Conferir', valor_diferente: 'Valor diferente', sem_extrato: 'Sem extrato do período',
                cobrar: 'Para cobrar', sem_valor: 'Sem valor a receber' };
  let csrf = '', dados = null;

  const toast = (m, e) => { if (window.SVToast) { window.SVToast(m, e ? 'erro' : 'ok'); return; } const t = $('toast'); if (!t) return; t.textContent = m; t.className = 'toast' + (e ? ' err' : ''); t.setAttribute('role', e ? 'alert' : 'status'); t.hidden = false; t.onclick = () => { t.hidden = true; }; };
  async function chama(url, opt) {
    const r = await fetch(url, Object.assign({ credentials: 'same-origin', cache: 'no-store' }, opt || {}));
    const j = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(typeof j.detail === 'string' ? j.detail : 'Não foi possível concluir.');
    return j;
  }
  const grava = (url, metodo, corpo) => chama(url, { method: metodo, headers: Object.assign({ 'x-dmf-csrf': csrf }, corpo instanceof FormData ? {} : { 'content-type': 'application/json' }),
    body: corpo instanceof FormData ? corpo : (corpo ? JSON.stringify(corpo) : undefined) });

  function periodo() { const m = $('mes').value; if (!/^\d{4}-\d{2}$/.test(m)) return null;
    const [a, me] = m.split('-').map(Number), fim = new Date(a, me, 0).getDate();
    return { inicio: m + '-01', fim: m + '-' + String(fim).padStart(2, '0') }; }

  function linhaAcoes(l) {
    const chave = `data-reg="${esc(l.registro_ans)}" data-num="${esc(l.numero)}"`;
    if (l.confirmado) return `<div class="cv-acoes"><button type="button" class="btn ghost small" data-acao="desfazer" ${chave}>Desfazer</button></div>`;
    if (l.situacao === 'sem_valor') return '';
    let h = '';
    if (l.situacao === 'conferir') h += `<div class="cv-cands" role="radiogroup" aria-label="Créditos de mesmo valor">${l.candidatos.map((c, i) =>
      `<label><input type="radio" name="c-${esc(l.registro_ans)}-${esc(l.numero)}" value="${esc(c.id)}"${i ? '' : ' checked'}> ${dBr(c.data)} · ${esc(c.historico || 'sem histórico')}</label>`).join('')}</div>`;
    h += '<div class="cv-acoes">';
    if (l.situacao === 'recebido' || l.situacao === 'conferir') h += `<button type="button" class="btn primary small" data-acao="recebido" ${chave}>${l.agrupado ? `Confirmar os ${l.grupo.length + 1} recebidos` : 'Confirmar recebido'}</button>`;
    if (l.situacao === 'valor_diferente') h += `<button type="button" class="btn primary small" data-acao="cobrar-dif" ${chave}>Cobrar a diferença</button><button type="button" class="btn ghost small" data-acao="recebido" ${chave}>Aceitar como recebido</button>`;
    else if (l.situacao !== 'recebido') h += `<button type="button" class="btn ghost small" data-acao="cobrar" ${chave}>Marcar para cobrar</button>`;
    if (l.situacao === 'nao_localizado' || l.situacao === 'sem_extrato') h += `<button type="button" class="btn ghost small" data-acao="recebido-sem" ${chave}>Recebi por outro meio</button>`;
    return h + '</div>';
  }

  function desenha(p) {
    dados = p; const t = p.totais, m = $('main'); m.removeAttribute('aria-busy');
    if (!t.demonstrativos) {
      m.innerHTML = `<section class="panel cv-vazio"><h2>Nenhum demonstrativo com pagamento em ${esc(dBr(p.periodo.inicio).slice(3))}</h2>
        <p>Baixe no portal da operadora o <b>Demonstrativo de Pagamento</b> em XML (Padrão TISS) e importe aqui. O Saldovera confere se o arquivo fecha ao centavo e procura o crédito no extrato do banco.</p>
        <button type="button" class="btn primary" id="bImp2">Importar demonstrativo (XML)</button></section>
        <p class="cv-rodape">A tela aponta e registra a sua conferência. Nada é lançado nem baixado.</p>`;
      $('bImp2').onclick = () => $('arq').click(); return;
    }
    const aberto = t.em_aberto, semEx = !zero(t.sem_extrato);
    const aviso = p.extrato.tem
      ? `<p class="cv-aviso${semEx ? ' falta' : ''}">Extrato do banco importado de ${dBr(p.extrato.de)} a ${dBr(p.extrato.ate)}.${semEx ? ' Há pagamentos fora desse intervalo: importe o extrato na Conciliação para localizá-los.' : ''}</p>`
      : '<p class="cv-aviso falta">Nenhum extrato do banco importado para esta empresa. Importe o extrato na Conciliação para o Saldovera procurar os créditos.</p>';
    const tile = (r, v, s) => `<div class="cv-tile"><span>${r}</span><b>${v}</b>${s ? `<small>${s}</small>` : ''}</div>`;
    m.innerHTML = aviso + `
      <div class="cv-topo">
        <section class="panel cv-heroi${zero(aberto) ? ' zero' : ''}"><span class="rot">A receber que não entrou no banco</span><b>${br(aberto)}</b>
          <span class="sub">${zero(aberto) ? 'Tudo o que o extrato cobre foi localizado ou está em conferência.' : 'Soma do que não foi localizado no extrato com o que falta nos pagamentos a menor e nos marcados para cobrar.'}</span></section>
        <div class="cv-tiles">
          ${tile('Apresentado', br(t.informado), t.demonstrativos + (t.demonstrativos === 1 ? ' demonstrativo' : ' demonstrativos'))}
          ${tile('Glosado', br(t.glosa), pct(t.glosa_pct) + ' do apresentado')}
          ${tile('A receber', br(t.a_receber), 'liberado menos retenções e acertos')}
          ${tile('Recebido no banco', br(t.recebido), 'valor igual ao do demonstrativo')}
          ${tile('Valor diferente', br(t.valor_diferente), 'crédito a menor ou a maior')}
          ${tile('A conferir', br(t.conferir), 'mais de um crédito igual')}
          ${tile('Sem extrato', br(t.sem_extrato))}
          ${tile('Para cobrar', br(t.cobrar))}
        </div>
      </div>
      <section class="panel cv-card"><h2>Por operadora</h2><p class="muted">Pagamentos de ${dBr(p.periodo.inicio)} a ${dBr(p.periodo.fim)}.</p>
        <div class="cv-rol"><table class="cv-tab cv-ops"><thead><tr><th>Operadora</th><th class="n">Apresentado</th><th class="n">Glosado</th><th class="n">A receber</th><th class="n">Recebido</th><th class="n">Não entrou</th><th class="n">A conferir</th></tr></thead>
        <tbody>${p.operadoras.map(o => `<tr><td data-th="Operadora">${esc(o.operadora || o.registro_ans)}<small>ANS ${esc(o.registro_ans)} · ${o.demonstrativos} demonstrativo(s)</small></td>
          <td class="n" data-th="Apresentado">${br(o.informado)}</td><td class="n" data-th="Glosado">${br(o.glosa)}<small>${pct(o.glosa_pct)}</small></td><td class="n" data-th="A receber">${br(o.a_receber)}</td>
          <td class="n" data-th="Recebido">${br(o.recebido)}</td><td class="n" data-th="Não entrou">${br(o.falta)}</td><td class="n" data-th="A conferir">${br(o.conferir)}</td></tr>`).join('')}</tbody></table></div></section>
      <section class="panel cv-card"><h2>Pontos para revisão</h2><p class="muted">"Recebido" sem confirmação é indício: um único crédito de mesmo valor perto da data. Quem confirma é você.</p>
        <div class="cv-rol"><table class="cv-tab cv-rev"><thead><tr><th>Pagamento</th><th>Operadora</th><th>Demonstrativo</th><th class="n">A receber</th><th>Situação</th><th>No banco</th></tr></thead>
        <tbody>${p.linhas.map(l => `<tr><td data-th="Pagamento">${dBr(l.data_pagamento)}</td><td data-th="Operadora">${esc(l.operadora)}</td>
          <td data-th="Demonstrativo">${esc(l.numero)}<small>${l.protocolos} protocolo(s)${zero(l.glosa) ? '' : ' · glosa ' + br(l.glosa)}${zero(l.debitos) ? '' : ' · retenções ' + br(l.debitos)}</small>
            <div class="cv-acoes"><button type="button" class="btn link small" data-acao="excluir" data-reg="${esc(l.registro_ans)}" data-num="${esc(l.numero)}">Excluir</button></div></td>
          <td class="n" data-th="A receber">${br(l.a_receber)}</td>
          <td data-th="Situação"><span class="cv-pill ${esc(l.situacao)}">${ROT[l.situacao] || esc(l.situacao)}</span>${zero(l.falta) ? '' : `<small>falta ${br(l.falta)}</small>`}${l.confirmado ? `<small>confirmado por ${esc(l.por || 'você')}</small>` : ''}${l.obs ? `<small>${esc(l.obs)}</small>` : ''}</td>
          <td data-th="No banco">${l.credito ? `${dBr(l.credito.data)} · ${br(l.credito.valor)}<small>${esc(l.credito.historico || '')}</small>${l.agrupado ? `<small>um crédito só, junto com ${esc(l.grupo.join(', '))}</small>` : ''}` : (l.situacao === 'recebido' && l.confirmado ? '<small>sem crédito apontado</small>' : '')}${linhaAcoes(l)}</td></tr>`).join('')}</tbody></table></div></section>
      ${p.retencoes.length ? `<section class="panel cv-card"><h2>Retenções e descontos informados pelas operadoras</h2><p class="muted">Valores descontados do pagamento. Confira com o contador o que é compensável.</p>
        <ul class="cv-ret">${p.retencoes.map(r => `<li><span>${esc(r.descricao)}</span><b>${br(r.valor)}</b></li>`).join('')}</ul></section>` : ''}
      <p class="cv-rodape">A tela aponta e registra a sua conferência. Nada é lançado nem baixado.</p>`;
  }

  async function carrega() {
    const p = periodo(); if (!p) return;
    if (!cid) { $('main').innerHTML = '<section class="panel cv-vazio"><h2>Escolha uma empresa</h2><p>Abra esta tela a partir de uma empresa.</p></section>'; return; }
    $('main').setAttribute('aria-busy', 'true');
    try { desenha(await chama(`${API}?inicio=${p.inicio}&fim=${p.fim}`)); }
    catch (e) { if (window.SVEstado) window.SVEstado($('main'), 'erro', { titulo: 'Não foi possível abrir', texto: e.message, tentar: () => carrega() }); else $('main').innerHTML = `<section class="panel cv-vazio"><h2>Não foi possível abrir</h2><p>${esc(e.message)}</p></section>`; }
  }

  async function importa(arquivos) {
    const restaura = window.SVBusy ? window.SVBusy($('bImp'), 'Importando…') : null;
    let novos = 0, rep = 0; const erros = []; let ultima = '';
    for (const f of arquivos) {
      const fd = new FormData(); fd.append('file', f, f.name);
      try { const r = await grava(API + '/importar', 'POST', fd); novos += r.novos; rep += r.repetidos;
        if (r.demonstrativos.length) ultima = r.demonstrativos[r.demonstrativos.length - 1].data_pagamento; }
      catch (e) { erros.push(f.name + ': ' + e.message); }
    }
    if (restaura) restaura();
    if (ultima && novos) $('mes').value = ultima.slice(0, 7);
    await carrega();
    if (erros.length) {
      const box = document.createElement('div');
      box.className = 'sv-erro'; box.setAttribute('role', 'alert');
      box.innerHTML = '<h2>Alguns arquivos não foram importados</h2><ul>' + erros.map(e => '<li>' + esc(e) + '</li>').join('') + '</ul>';
      $('main').prepend(box);
      if (novos) toast(`${novos} demonstrativo(s) importado(s)${rep ? `; ${rep} já estava(m) na base` : ''}.`);
    } else toast(`${novos} demonstrativo(s) importado(s)${rep ? `; ${rep} já estava(m) na base` : ''}.`);
  }

  $('main').addEventListener('click', async ev => {
    const b = ev.target.closest('[data-acao]'); if (!b) return;
    const reg = b.dataset.reg, num = b.dataset.num, acao = b.dataset.acao;
    const l = dados && dados.linhas.find(x => x.registro_ans === reg && x.numero === num); if (!l) return;
    try {
      b.disabled = true;
      if (acao === 'excluir') {
        if (!(await SVConfirma(`Excluir o demonstrativo ${num} desta empresa? O arquivo original continua guardado.`))) { b.disabled = false; return; }
        await grava(`${API}/${encodeURIComponent(reg)}/${encodeURIComponent(num)}`, 'DELETE');
      } else {
        let situacao = (acao === 'cobrar' || acao === 'cobrar-dif') ? 'cobrar' : acao === 'desfazer' ? '' : 'recebido', ref = '', obs = '';
        if (acao === 'cobrar-dif') { ref = l.credito ? l.credito.id : ''; obs = `Entrou ${br(l.credito ? l.credito.valor : 0)}; falta ${br(l.falta)}`; }
        if (acao === 'recebido') { const r = $('main').querySelector(`input[name="c-${CSS.escape(reg)}-${CSS.escape(num)}"]:checked`); ref = r ? r.value : (l.credito ? l.credito.id : ''); }
        if (acao === 'cobrar' || acao === 'recebido-sem') { obs = await SVPergunta(acao === 'cobrar' ? 'Observação para a cobrança' : 'Como foi recebido?', acao === 'cobrar' ? 'Observação (opcional)' : 'Como foi recebido? (opcional)', ''); if (obs === null) { b.disabled = false; return; } }
        // pagamento agrupado: o mesmo crédito confirma todos os demonstrativos do grupo, um registro por demonstrativo
        const numeros = (acao === 'recebido' && l.agrupado && !l.confirmado) ? [num, ...l.grupo] : [num];
        for (const n of numeros) await grava(API + '/decisao', 'POST', { registro_ans: reg, numero: n, situacao, credito_ref: ref, obs });
      }
      await carrega();
    } catch (e) { b.disabled = false; toast(e.message, true); }
  });
  $('bImp').onclick = () => $('arq').click();
  $('arq').onchange = () => { const fs = [...$('arq').files]; $('arq').value = ''; if (fs.length) importa(fs); };
  $('mes').onchange = carrega;

  (async function () {
    const h = new Date(); $('mes').value = h.getFullYear() + '-' + String(h.getMonth() + 1).padStart(2, '0');
    try { csrf = (await chama('/api/bootstrap')).csrf || ''; } catch (_) {}
    carrega();
  })();
})();
