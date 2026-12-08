/* Saldovera v3.0.190 — Glosas por motivo: importa o Demonstrativo de Análise de Conta (XML TISS) e mostra onde a glosa pesa.
   Só aponta. Recurso de glosa é trabalho do faturamento. */
(function () {
  'use strict';
  const { $, cid, esc, br, pct, zero, dBr, mesBr, chama, grava, toast, periodo, mesAtual, semEmpresa, api } = window.SV_SAUDE;
  const main = $('main');
  const motivo = m => m.codigo === 'sem_motivo' ? 'Sem motivo informado pela operadora'
    : (m.descricao || `Código ${m.codigo} da tabela de mensagens da TUSS (38)`);

  function desenha(p) {
    main.removeAttribute('aria-busy');
    const t = p.totais;
    if (!t.demonstrativos) {
      main.innerHTML = `<section class="panel cv-vazio"><h2>Nenhuma análise de conta em ${esc(mesBr(p.periodo.inicio.slice(0, 7)))}</h2>
        <p>Baixe no portal da operadora o <b>Demonstrativo de Análise de Conta</b> em XML (Padrão TISS) e importe aqui. O Saldovera confere se o arquivo fecha e separa a glosa por motivo, operadora, procedimento e guia.</p>
        <button type="button" class="btn primary" id="bImp2">Importar análise de conta (XML)</button></section>
        ${tendencia(p)}<p class="cv-rodape">Só mostra. Não guarda nome do paciente, carteirinha nem senha.</p>`;
      $('bImp2').onclick = () => $('arq').click(); return;
    }
    const maior = Number(p.motivos.length ? p.motivos[0].valor : 0) || 1;
    const tile = (r, v, s) => `<div class="cv-tile"><span>${r}</span><b>${v}</b>${s ? `<small>${s}</small>` : ''}</div>`;
    main.innerHTML = `
      <div class="cv-topo">
        <section class="panel cv-heroi${zero(t.glosa) ? ' zero' : ''}"><span class="rot">Glosado no mês</span><b>${br(t.glosa)}</b>
          <span class="sub">${pct(t.glosa_pct)} do apresentado${p.motivos.length ? ` · o motivo que mais pesa responde por ${pct(p.motivos[0].pct)}` : ''}.</span></section>
        <div class="cv-tiles">
          ${tile('Apresentado', br(t.informado), t.demonstrativos + (t.demonstrativos === 1 ? ' análise' : ' análises'))}
          ${tile('Liberado', br(t.liberado))}
          ${tile('Motivos diferentes', p.motivos.length)}
          ${tile('Guias com glosa', p.guias.length)}
        </div>
      </div>
      <section class="panel cv-card"><h2>Motivos que mais pesam</h2><p class="muted">Soma da glosa por motivo informado pela operadora. A soma fecha com o glosado do mês.</p>
        <div class="cv-rol"><table class="cv-tab"><thead><tr><th>Motivo</th><th class="n">Glosado</th><th class="n">% da glosa</th><th class="n">Guias</th><th>Operadoras</th></tr></thead>
        <tbody>${p.motivos.map(m => `<tr><td data-th="Motivo"><span class="sd-cod">${esc(m.codigo === 'sem_motivo' ? '—' : m.codigo)}</span> ${esc(motivo(m))}
            <span class="sd-barra" aria-hidden="true"><i style="width:${Math.max(2, Math.round(Number(m.valor) / maior * 100))}%"></i></span></td>
          <td class="n" data-th="Glosado">${br(m.valor)}</td><td class="n" data-th="% da glosa">${pct(m.pct)}</td><td class="n" data-th="Guias">${m.guias}</td>
          <td data-th="Operadoras">${esc(m.operadoras.join(', '))}</td></tr>`).join('')}</tbody></table></div></section>
      <div class="sd-grade2">
        <section class="panel cv-card"><h2>Por operadora</h2>
          <div class="cv-rol"><table class="cv-tab"><thead><tr><th>Operadora</th><th class="n">Apresentado</th><th class="n">Glosado</th><th>Motivo maior</th></tr></thead>
          <tbody>${p.operadoras.map(o => `<tr><td data-th="Operadora">${esc(o.operadora)}<small>ANS ${esc(o.registro_ans)}</small></td><td class="n" data-th="Apresentado">${br(o.informado)}</td>
            <td class="n" data-th="Glosado">${br(o.glosa)}<small>${pct(o.glosa_pct)}</small></td><td data-th="Motivo maior"><span class="sd-cod">${esc(o.motivo_maior === 'sem_motivo' ? '—' : o.motivo_maior)}</span></td></tr>`).join('')}</tbody></table></div></section>
        <section class="panel cv-card"><h2>Procedimentos mais glosados</h2><p class="muted">Só a glosa informada item a item.</p>
          ${p.procedimentos.length ? `<div class="cv-rol"><table class="cv-tab"><thead><tr><th>Procedimento</th><th class="n">Glosado</th><th class="n">Itens</th></tr></thead>
          <tbody>${p.procedimentos.map(x => `<tr><td data-th="Procedimento"><span class="sd-cod">${esc(x.codigo)}</span> ${esc(x.descricao)}</td><td class="n" data-th="Glosado">${br(x.valor)}</td><td class="n" data-th="Itens">${x.itens}</td></tr>`).join('')}</tbody></table></div>`
          : '<p class="muted">As operadoras deste mês não detalharam a glosa por item.</p>'}</section>
      </div>
      ${tendencia(p)}
      <section class="panel cv-card"><h2>Guias glosadas</h2><p class="muted">Para o faturamento decidir o que recorrer. As maiores primeiro${p.guias.length > 50 ? '; mostrando 50 de ' + p.guias.length : ''}.</p>
        <div class="cv-rol"><table class="cv-tab"><thead><tr><th>Guia</th><th>Operadora</th><th>Protocolo</th><th class="n">Apresentado</th><th class="n">Glosado</th><th>Motivos</th></tr></thead>
        <tbody>${p.guias.slice(0, 50).map(g => `<tr><td data-th="Guia">${esc(g.guia)}</td><td data-th="Operadora">${esc(g.operadora)}</td><td data-th="Protocolo">${esc(g.protocolo)}</td>
          <td class="n" data-th="Apresentado">${br(g.informado)}</td><td class="n" data-th="Glosado">${br(g.glosa)}</td>
          <td data-th="Motivos">${g.motivos.map(c => `<span class="sd-cod">${esc(c === 'sem_motivo' ? '—' : c)}</span>`).join(' ')}</td></tr>`).join('')}</tbody></table></div></section>
      <section class="panel cv-card"><h2>Análises importadas</h2>
        <div class="cv-rol"><table class="cv-tab"><thead><tr><th>Emissão</th><th>Operadora</th><th>Demonstrativo</th><th class="n">Glosado</th><th></th></tr></thead>
        <tbody>${p.demonstrativos.map(d => `<tr><td data-th="Emissão">${dBr(d.data_emissao)}</td><td data-th="Operadora">${esc(d.operadora)}</td><td data-th="Demonstrativo">${esc(d.numero)}<small>${esc(d.arquivo)}</small></td>
          <td class="n" data-th="Glosado">${br(d.glosa)}</td><td data-th=""><button type="button" class="btn link small" data-reg="${esc(d.registro_ans)}" data-num="${esc(d.numero)}">Excluir</button></td></tr>`).join('')}</tbody></table></div></section>
      <p class="cv-rodape">Só mostra. Não guarda nome do paciente, carteirinha nem senha. Recurso de glosa é feito pelo faturamento, no portal da operadora.</p>`;
  }

  function tendencia(p) {
    const vs = p.tendencia.map(x => Number(x.pct || 0)), mx = Math.max(...vs, 1);
    if (!p.tendencia.some(x => x.pct != null)) return '';
    return `<section class="panel cv-card"><h2>Glosa nos últimos 6 meses</h2><p class="muted">Glosado sobre o apresentado, pelas análises importadas.</p>
      <div class="sd-tend" role="img" aria-label="Glosa sobre o apresentado por mês">${p.tendencia.map(x => `<div><small>${x.pct == null ? '—' : pct(x.pct)}</small>
        <b class="${x.pct == null ? 'vazio' : ''}" style="height:${x.pct == null ? 2 : Math.max(3, Math.round(Number(x.pct) / mx * 100))}%"></b><span>${esc(mesBr(x.mes))}</span></div>`).join('')}</div></section>`;
  }

  async function carrega() {
    if (!cid) return semEmpresa(main);
    const p = periodo($('mes').value); if (!p) return;
    main.setAttribute('aria-busy', 'true');
    try { desenha(await chama(api('v3190', `glosas?inicio=${p.inicio}&fim=${p.fim}`))); }
    catch (e) { if (window.SVEstado) window.SVEstado(main, 'erro', { titulo: 'Não foi possível abrir', texto: e.message, tentar: () => carrega() }); else main.innerHTML = `<section class="panel cv-vazio"><h2>Não foi possível abrir</h2><p>${esc(e.message)}</p></section>`; }
  }
  async function importa(fs) {
    const restaura = window.SVBusy ? window.SVBusy($('bImp'), 'Importando…') : null;
    let novos = 0, rep = 0, ultima = ''; const erros = [];
    for (const f of fs) {
      const fd = new FormData(); fd.append('file', f, f.name);
      try { const r = await grava(api('v3190', 'glosas/importar'), 'POST', fd); novos += r.novos; rep += r.repetidos;
        r.demonstrativos.forEach(d => { if (d.data_emissao > ultima) ultima = d.data_emissao; }); }
      catch (e) { erros.push(f.name + ': ' + e.message); }
    }
    if (restaura) restaura();
    if (ultima && novos) $('mes').value = ultima.slice(0, 7);
    await carrega();
    if (erros.length) {
      const box = document.createElement('div');
      box.className = 'sv-erro'; box.setAttribute('role', 'alert');
      box.innerHTML = '<h2>Algumas análises não foram importadas</h2><ul>' + erros.map(e => '<li>' + esc(e) + '</li>').join('') + '</ul>';
      main.prepend(box);
      if (novos) toast(`${novos} análise(s) importada(s)${rep ? `; ${rep} já estava(m) na base` : ''}.`);
    } else toast(`${novos} análise(s) importada(s)${rep ? `; ${rep} já estava(m) na base` : ''}.`);
  }
  main.addEventListener('click', async ev => {
    const b = ev.target.closest('button[data-num]'); if (!b) return;
    if (!(await SVConfirma(`Excluir a análise ${b.dataset.num}? O arquivo original continua guardado.`))) return;
    try { await grava(api('v3190', `glosas/${encodeURIComponent(b.dataset.reg)}/${encodeURIComponent(b.dataset.num)}`), 'DELETE'); await carrega(); }
    catch (e) { toast(e.message, true); }
  });
  $('bImp').onclick = () => $('arq').click();
  $('arq').onchange = () => { const fs = [...$('arq').files]; $('arq').value = ''; if (fs.length) importa(fs); };
  $('mes').value = mesAtual(); $('mes').onchange = carrega;
  carrega();
})();
