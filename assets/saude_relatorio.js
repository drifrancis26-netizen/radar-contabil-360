/* Saldovera v3.0.190 — Relatório do diretor: um resumo do mês para imprimir ou salvar em PDF. */
(function () {
  'use strict';
  const { $, cid, esc, br, pct, zero, neg, dBr, mesBr, chama, periodo, mesAtual, semEmpresa, api } = window.SV_SAUDE;
  const main = $('main');
  let empresa = '';
  const FX = [['ate_30', 'Até 30 dias'], ['31_60', '31 a 60'], ['61_90', '61 a 90'], ['mais_90', 'Mais de 90']];
  const num = (r, v, s, alerta) => `<div class="cv-tile"><span>${r}</span><b class="${alerta ? 'sd-neg' : ''}">${v}</b>${s ? `<small>${s}</small>` : ''}</div>`;

  function desenha(r) {
    main.removeAttribute('aria-busy');
    const c = r.convenios.totais, g = r.glosas.totais, rt = r.retorno.totais, cx = r.caixa;
    const soma = k => (Number(r.retorno.faixas_sem_retorno[k]) + Number(r.retorno.faixas_sem_pagamento[k])).toFixed(2);
    const frases = [];
    if (!zero(c.em_aberto)) frases.push(`${br(c.em_aberto)} que as operadoras informaram como pago não entrou no banco.`);
    if (g.demonstrativos && r.glosas.motivos.length) frases.push(`A glosa do mês foi ${pct(g.glosa_pct)} do apresentado; o motivo ${esc(r.glosas.motivos[0].codigo === 'sem_motivo' ? 'sem código' : r.glosas.motivos[0].codigo)} responde por ${pct(r.glosas.motivos[0].pct)} dela.`);
    if (!zero(rt.mais_90)) frases.push(`${br(rt.mais_90)} está com as operadoras há mais de 90 dias sem pagamento.`);
    if (cx.saldo.valor != null && cx.negativas) frases.push(`A projeção mostra caixa negativo em ${cx.negativas} das próximas 12 semanas; o menor saldo previsto é ${br(cx.menor.saldo)}, na semana de ${dBr(cx.menor.inicio)}.`);
    main.innerHTML = `<div class="sd-rel">
      <section class="panel cv-card sd-rel-cab"><div><span class="muted">Relatório do diretor · Saldovera Saúde</span><br><b>${esc(empresa || 'Empresa')}</b></div>
        <div class="muted">Pagamentos de ${dBr(r.periodo.inicio)} a ${dBr(r.periodo.fim)} · gerado em ${dBr(r.gerado_em)}</div></section>
      <section class="panel cv-card"><h2>Em resumo</h2>${frases.length ? '<ul>' + frases.map(f => `<li>${f}</li>`).join('') + '</ul>' : '<p class="muted">Sem pontos de atenção com os dados importados.</p>'}</section>
      <section class="panel cv-card"><h2>Convênios: o que foi pago e o que entrou</h2>
        ${c.demonstrativos ? `<div class="sd-rel-num">${num('Apresentado', br(c.informado))}${num('Glosado', br(c.glosa), pct(c.glosa_pct))}${num('Recebido no banco', br(c.recebido))}${num('Não entrou no banco', br(c.em_aberto), '', !zero(c.em_aberto))}</div>
        <div class="cv-rol" style="margin-top:12px"><table class="cv-tab"><thead><tr><th>Operadora</th><th class="n">Apresentado</th><th class="n">Glosado</th><th class="n">Recebido</th><th class="n">Não entrou</th></tr></thead>
        <tbody>${r.convenios.operadoras.map(o => `<tr><td data-th="Operadora">${esc(o.operadora)}</td><td class="n" data-th="Apresentado">${br(o.informado)}</td><td class="n" data-th="Glosado">${br(o.glosa)}<small>${pct(o.glosa_pct)}</small></td>
          <td class="n" data-th="Recebido">${br(o.recebido)}</td><td class="n" data-th="Não entrou">${br(o.falta)}</td></tr>`).join('')}</tbody></table></div>` : '<p class="muted">Nenhum demonstrativo de pagamento no mês.</p>'}</section>
      <section class="panel cv-card"><h2>Glosas: onde a conta foi cortada</h2>
        ${g.demonstrativos ? `<div class="cv-rol"><table class="cv-tab"><thead><tr><th>Motivo</th><th class="n">Glosado</th><th class="n">% da glosa</th></tr></thead>
        <tbody>${r.glosas.motivos.map(m => `<tr><td data-th="Motivo"><span class="sd-cod">${esc(m.codigo === 'sem_motivo' ? '—' : m.codigo)}</span> ${esc(m.descricao || (m.codigo === 'sem_motivo' ? 'Sem motivo informado' : 'Tabela 38 da TUSS'))}</td>
          <td class="n" data-th="Glosado">${br(m.valor)}</td><td class="n" data-th="%">${pct(m.pct)}</td></tr>`).join('')}</tbody></table></div>
        <p class="muted" style="margin-top:8px">Últimos 6 meses: ${r.glosas.tendencia.map(t => `${esc(mesBr(t.mes))} ${t.pct == null ? '—' : pct(t.pct)}`).join(' · ')}</p>` : '<p class="muted">Nenhuma análise de conta importada no mês.</p>'}</section>
      <section class="panel cv-card"><h2>Contas sem retorno</h2>
        <div class="sd-rel-num">${FX.map(([k, t]) => num(t, br(soma(k)), '', k === 'mais_90' && !zero(soma(k)))).join('')}</div>
        <p class="muted" style="margin-top:8px">Total em aberto: ${br(rt.em_aberto)} (enviado sem resposta ${br(rt.sem_retorno)}; analisado e não pago ${br(rt.sem_pagamento)}).</p></section>
      <section class="panel cv-card"><h2>Caixa das próximas 12 semanas</h2>
        ${cx.saldo.valor == null ? '<p class="muted">Sem extrato do banco importado: não há saldo para projetar.</p>' : `
        <div class="sd-rel-num">${num('Saldo no banco', br(cx.saldo.valor), 'em ' + dBr(cx.saldo.data))}${num('Menor saldo previsto', br(cx.menor.saldo), 'semana de ' + dBr(cx.menor.inicio), neg(cx.menor.saldo))}
          ${num('Semanas negativas', cx.negativas, '', cx.negativas > 0)}${num('Saídas por semana', br(cx.premissas.saida_semanal), 'premissa')}</div>
        <p class="muted" style="margin-top:8px">Estimativa: saldo do extrato + convênios previstos (prazo histórico ou ${cx.premissas.prazo_padrao} dias) + outras entradas (${br(cx.premissas.outras_entradas_semanal)}/semana) − saídas (média do extrato).</p>`}</section>
      <p class="cv-rodape">Preparado pelo Saldovera Saúde com os demonstrativos das operadoras e os extratos importados. Pontos para revisão; não é parecer nem auditoria.</p></div>`;
  }
  async function carrega() {
    if (!cid) return semEmpresa(main);
    const p = periodo($('mes').value); if (!p) return;
    main.setAttribute('aria-busy', 'true');
    try {
      if (!empresa) { const d = await chama('/api/v4/companies').catch(() => ({})); empresa = ((d.companies || []).find(c => c.id === cid) || {}).name || ''; }
      desenha(await chama(api('v3190', `relatorio?inicio=${p.inicio}&fim=${p.fim}`)));
      document.title = `Relatório ${mesBr($('mes').value)} · ${empresa || 'Saldovera Saúde'}`;
    } catch (e) { if (window.SVEstado) window.SVEstado(main, 'erro', { titulo: 'Não foi possível abrir', texto: e.message, tentar: () => carrega() }); else main.innerHTML = `<section class="panel cv-vazio"><h2>Não foi possível abrir</h2><p>${esc(e.message)}</p></section>`; }
  }
  $('mes').value = mesAtual(); $('mes').onchange = carrega;
  carrega();
})();
