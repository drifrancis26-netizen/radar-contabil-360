/* Saldovera v3.0.190 — Caixa projetado: saldo do banco + o que os convênios devem pagar − saídas estimadas, 12 semanas.
   É estimativa. As premissas ficam à vista e podem ser trocadas; nada é gravado. */
(function () {
  'use strict';
  const { $, cid, esc, br, zero, neg, dBr, chama, semEmpresa, api } = window.SV_SAUDE;
  const main = $('main');
  const edit = { saida: '', outras: '', prazo: '' };

  function desenha(c) {
    main.removeAttribute('aria-busy');
    const s = c.saldo, pr = c.premissas;
    const semSaldo = s.valor == null;
    const heroi = semSaldo
      ? `<section class="panel cv-heroi zero"><span class="rot">Sem saldo de banco</span><b>—</b><span class="sub">Importe o extrato na Conciliação: a projeção usa o saldo final dele.</span></section>`
      : `<section class="panel cv-heroi${c.negativas ? '' : ' zero'}"><span class="rot">Menor saldo previsto nas próximas 12 semanas</span><b>${br(c.menor.saldo)}</b>
          <span class="sub">${c.negativas ? `Na semana de ${dBr(c.menor.inicio)}. ${c.negativas} semana(s) ficam negativas.` : `Na semana de ${dBr(c.menor.inicio)}. Nenhuma semana fica negativa.`}</span></section>`;
    const tile = (r, v, sub) => `<div class="cv-tile"><span>${r}</span><b>${v}</b>${sub ? `<small>${sub}</small>` : ''}</div>`;
    main.innerHTML = `
      ${s.defasagem_dias > 7 ? `<p class="cv-aviso falta">O saldo é do extrato de ${dBr(s.data)} (${s.defasagem_dias} dias atrás). Importe o extrato mais recente para a projeção partir do saldo de hoje.</p>` : ''}
      <div class="cv-topo">${heroi}
        <div class="cv-tiles">
          ${tile('Saldo no banco', br(s.valor), s.data ? 'em ' + dBr(s.data) + (s.contas.length > 1 ? ` · ${s.contas.length} contas` : '') : '')}
          ${tile('Convênios a receber', br(c.total_entradas), zero(c.atrasado) ? c.entradas.length + ' previsão(ões)' : br(c.atrasado) + ' já atrasado, fora da projeção')}
          ${tile('Saídas por semana', br(pr.saida_semanal), pr.saida_editada ? 'informado por você' : `média de ${pr.dias_de_historico} dias do extrato`)}
          ${tile('Outras entradas por semana', br(pr.outras_entradas_semanal), pr.outras_editada ? 'informado por você' : 'fora dos convênios')}
        </div></div>
      <section class="panel cv-card"><h2>Semana a semana</h2><p class="muted">Saldo do banco + convênios previstos + outras entradas − saídas. Estimativa, não compromisso.</p>
        <div class="cv-rol"><table class="cv-tab"><thead><tr><th>Semana</th><th class="n">Convênios</th><th class="n">Outras entradas</th><th class="n">Saídas</th><th class="n">Saldo previsto</th></tr></thead>
        <tbody>${c.semanas.map(w => `<tr class="${neg(w.saldo) ? 'sd-linha-neg' : ''}"><td data-th="Semana">${dBr(w.inicio)} a ${dBr(w.fim).slice(0, 5)}</td>
          <td class="n" data-th="Convênios">${br(w.convenios)}</td><td class="n" data-th="Outras entradas">${br(w.outras_entradas)}</td><td class="n" data-th="Saídas">${br(w.saidas)}</td>
          <td class="n${neg(w.saldo) ? ' sd-neg' : ''}" data-th="Saldo previsto">${w.saldo == null ? '—' : br(w.saldo)}</td></tr>`).join('')}</tbody></table></div></section>
      <section class="panel cv-card sd-nao-imprime"><h2>Premissas</h2><p class="muted">Troque e recalcule para testar cenários. Nada é gravado.</p>
        <div class="sd-prem">
          <label>Saídas por semana<input id="pSaida" inputmode="decimal" placeholder="${esc(String(pr.saida_calculada).replace('.', ','))}" value="${esc(edit.saida)}"><small>calculado: ${br(pr.saida_calculada)}</small></label>
          <label>Outras entradas por semana<input id="pOutras" inputmode="decimal" placeholder="${esc(String(pr.outras_calculada).replace('.', ','))}" value="${esc(edit.outras)}"><small>calculado: ${br(pr.outras_calculada)}; créditos que podem ser de convênio ficam fora</small></label>
          <label>Prazo de pagamento sem histórico (dias)<input id="pPrazo" inputmode="numeric" placeholder="${pr.prazo_padrao}" value="${esc(edit.prazo)}"><small>${pr.prazo_padrao_editado ? 'informado por você' : 'referência: média de recebimento dos hospitais da Anahp no 1º tri/2026'}</small></label>
        </div>
        ${pr.prazos.length ? `<p class="muted" style="margin-top:10px">Prazo medido no histórico desta empresa: ${pr.prazos.map(x => `ANS ${esc(x.registro_ans)} ${x.dias} dias (${x.amostras} protocolos)`).join(' · ')}.</p>` : ''}
        <div class="sd-acoes"><button type="button" class="btn primary" id="bCalc">Recalcular</button><button type="button" class="btn ghost" id="bVolta">Descartar alterações</button></div></section>
      <section class="panel cv-card"><h2>O que entra dos convênios</h2><p class="muted">${c.entradas_atrasadas ? `<b>${br(c.atrasado)}</b> em ${c.entradas_atrasadas} previsão(ões) já passou da data e não entrou: fica fora da projeção até cair no banco (veja "Sem retorno"). ` : ''}Valor e data estimados; a base de cada um está na linha.</p>
        ${c.entradas.length ? `<div class="cv-rol"><table class="cv-tab"><thead><tr><th>Data prevista</th><th>Operadora</th><th>Origem</th><th class="n">Valor</th></tr></thead>
        <tbody>${c.entradas.map(e => `<tr><td data-th="Data prevista">${dBr(e.data)}${e.data < c.hoje ? '<small class="sd-neg">atrasado · fora da projeção</small>' : ''}</td><td data-th="Operadora">${esc(e.operadora)}<small>${esc(e.ref || '')}</small></td>
          <td data-th="Origem">${esc(e.origem)}<small>${esc(e.base)}</small></td><td class="n" data-th="Valor">${br(e.valor)}</td></tr>`).join('')}</tbody></table></div>`
          : '<p class="muted">Nada previsto: importe demonstrativos e informe os lotes enviados em "Sem retorno".</p>'}</section>
      <p class="cv-rodape">Estimativa para planejar o caixa. Não paga, não cobra e não lança nada.</p>`;
    $('bCalc').onclick = () => { edit.saida = $('pSaida').value.trim(); edit.outras = $('pOutras').value.trim(); edit.prazo = $('pPrazo').value.trim(); carrega(); };
    $('bVolta').onclick = () => { edit.saida = edit.outras = edit.prazo = ''; carrega(); };
  }
  async function carrega() {
    if (!cid) return semEmpresa(main);
    const n = v => String(v || '').replace(/\./g, '').replace(',', '.');
    const q = new URLSearchParams(); if (edit.saida) q.set('saida', n(edit.saida)); if (edit.outras) q.set('outras', n(edit.outras)); if (edit.prazo) q.set('prazo', edit.prazo);
    main.setAttribute('aria-busy', 'true');
    try { desenha(await chama(api('v3190', 'caixa' + (q.toString() ? '?' + q : '')))); }
    catch (e) { const t = window.SV_SAUDE.toast; t(e.message, true); if (!main.querySelector('.cv-topo')) { if (window.SVEstado) window.SVEstado(main, 'erro', { titulo: 'Não foi possível abrir', texto: e.message, tentar: () => carrega() }); else main.innerHTML = `<section class="panel cv-vazio"><h2>Não foi possível abrir</h2><p>${esc(e.message)}</p></section>`; } }
  }
  carrega();
})();
