/* Saldovera v3.0.135 — Revisão do fechamento. Só leitura: mostra o que já está importado (Razão, Balancete, extratos,
   notas). Marcar conta como revisada e anotar lançamento continuam no Conciliador de Razão. Nada é lançado aqui. */
(function () {
  'use strict';
  const $ = id => document.getElementById(id);
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const enc = encodeURIComponent;
  const BRL = new Intl.NumberFormat('pt-BR', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  const num = v => (v === null || v === undefined || v === '') ? '—' : BRL.format(Math.abs(Number(v)));
  // saldo contábil: valor e lado (D/C), como no sistema contábil
  const saldo = v => { if (v === null || v === undefined || v === '') return '—'; const n = Number(v); return n === 0 ? '0,00' : BRL.format(Math.abs(n)) + (n > 0 ? ' D' : ' C'); };
  const dataBR = iso => iso && iso.length >= 10 ? iso.slice(8, 10) + '/' + iso.slice(5, 7) + '/' + iso.slice(0, 4) : (iso || '');
  const S = { csrf: '', cid: '', d: null, tab: 'contas', grupo: '', pend: 'abertas' };
  let tt; const toast = (m, e) => { const t = $('toast'); t.textContent = m; t.className = 'toast' + (e ? ' err' : ''); t.hidden = false; clearTimeout(tt); tt = setTimeout(() => { t.hidden = true; }, e ? 8000 : 4000); };
  const BASE = () => '/api/v14/company/' + enc(S.cid) + '/razao-revisao';
  async function api(path) {
    const r = await fetch(path, { credentials: 'same-origin', cache: 'no-store', headers: { 'x-dmf-csrf': S.csrf } });
    const j = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(typeof j.detail === 'string' ? j.detail : 'Não foi possível concluir.');
    return j;
  }
  const razaoUrl = (conta, q) => '/razao?c=' + enc(S.cid) + '&conta=' + enc(conta) + (q ? '&q=' + enc(BRL.format(Math.abs(Number(q)))) : '');

  async function boot() {
    S.csrf = (await fetch('/api/bootstrap', { credentials: 'same-origin', cache: 'no-store' }).then(r => r.json())).csrf;
    S.cid = window.DMF && window.DMF.cid; if (!S.cid) return;
    $('lnkRazao').href = '/razao?c=' + enc(S.cid);
    await load(new URLSearchParams(location.search).get('competencia') || '');
  }
  async function load(comp) {
    $('conteudo').setAttribute('aria-busy', 'true');
    try { S.d = await api(BASE() + (comp ? '?competencia=' + enc(comp) : '')); }
    catch (e) { $('vazio').hidden = false; $('vazio').textContent = e.message; $('conteudo').hidden = true; return; }
    finally { $('conteudo').removeAttribute('aria-busy'); }
    render();
  }

  function render() {
    const d = S.d;
    $('selComp').innerHTML = d.competencias.length ? d.competencias.map(c => `<option value="${esc(c.id)}"${c.id === d.competencia ? ' selected' : ''}>${esc(c.mes)}</option>`).join('') : '<option>Sem competência</option>';
    $('selComp').disabled = !d.competencias.length;
    if (d.vazio) { $('vazio').hidden = false; $('vazio').textContent = d.vazio; $('conteudo').hidden = true; return; }
    $('vazio').hidden = true; $('conteudo').hidden = false;
    const r = d.resumo;
    $('tResumo').textContent = r.texto; $('tCrit').textContent = r.criterio;
    $('tContr').textContent = r.contrarias; $('tDiv').textContent = r.divergentes; $('tDeNovo').textContent = r.revisar_de_novo;
    const f = d.fontes, partes = [];
    partes.push(f.balancete ? `Balancete: ${esc(f.balancete.arquivo)} (até ${dataBR(f.balancete.fim)})` : 'Balancete do mês: não importado');
    partes.push(f.razao && f.razao.contas ? `Razão: ${f.razao.contas} ${f.razao.contas === 1 ? 'conta' : 'contas'} até ${dataBR(f.razao.ate)}` : 'Razão: não importado');
    partes.push(f.fiscal && f.fiscal.length ? `Notas e títulos: ${f.fiscal.length} ${f.fiscal.length === 1 ? 'arquivo' : 'arquivos'}` : 'Notas: nenhum relatório importado');
    $('fontes').innerHTML = '<b>Fontes desta revisão</b> · ' + partes.join(' · ');
    $('avisos').innerHTML = (d.avisos || []).map(a => `<p class="rv-aviso">${esc(a)}</p>`).join('');
    const cf = d.conferencia ? d.conferencia.resumo : null;
    const bancosDiv = (d.bancos || []).filter(b => b.status === 'divergente').length;
    $('nContas').textContent = d.contas.filter(c => c.atencao).length;
    $('nConf').textContent = cf ? cf.duplicidades_sem_banco + cf.transitorias_abertas + cf.pendencias + bancosDiv : 0;
    $('nMud').textContent = d.variacoes ? d.variacoes.totais.mudou_de_lado + d.variacoes.totais.variacoes : '–';
    const grupos = [['', 'Todos']].concat(Object.entries(d.grupos).filter(([k]) => d.contas.some(c => c.grupo === k)));
    if (!grupos.some(([k]) => k === S.grupo)) S.grupo = '';
    $('segGrupo').innerHTML = grupos.map(([k, n]) => `<button type="button" role="radio" aria-checked="${k === S.grupo}" data-v="${esc(k)}">${esc(n)}</button>`).join('');
    $('lnkDossie').href = BASE() + '/dossie?competencia=' + enc(d.competencia);
    $('nPend').textContent = (d.pendencias && d.pendencias.resumo && d.pendencias.resumo.abertas) || 0;
    renderContas(); renderConf(); renderMud(); renderPend(); showTab();
  }

  function situacao(c) {
    const rv = c.revisao;
    if (!rv) return '<span class="rv-st pend">A revisar</span>';
    if (rv.mudou === false) return `<span class="rv-st ok" title="${esc(rv.nota || '')}">Revisada por ${esc(rv.revisor)}</span>`;
    return `<span class="rv-st warn" title="${esc((rv.motivo || 'A base mudou depois da revisão') + ' Revisão de ' + rv.revisor + '.')}">Revisar de novo</span><small>${esc(rv.motivo || '')}</small>`;
  }
  function renderContas() {
    const lista = S.d.contas.filter(c => !S.grupo || c.grupo === S.grupo);
    $('semContas').hidden = lista.length > 0; $('tblContas').hidden = !lista.length;
    $('tblContas').tBodies[0].innerHTML = lista.map(c => {
      const marcas = [];
      if (c.contrario) marcas.push('<span class="rv-tag neg">Saldo do lado contrário</span>');
      if (c.status_saldo === 'divergente') marcas.push('<span class="rv-tag neg">Balancete ≠ Razão</span>');
      if (c.pontos) marcas.push(`<span class="rv-tag">${esc(c.principal)}${c.pontos > 1 ? ' +' + (c.pontos - 1) : ''}</span>`);
      if (!marcas.length && c.pontos_leves) marcas.push('<span class="muted small">só pontos leves</span>');
      return `<tr data-conta="${esc(c.conta)}" tabindex="0">
        <td><span class="num muted">${esc(c.conta)}</span> <b>${esc(c.nome)}</b><small>${esc(S.d.grupos[c.grupo] || '')}${c.anotacoes ? ' · ' + c.anotacoes + (c.anotacoes === 1 ? ' anotação' : ' anotações') : ''}</small></td>
        <td class="num">${saldo(c.saldo_balancete)}</td><td class="num">${saldo(c.saldo_razao)}</td>
        <td class="num${c.status_saldo === 'divergente' ? ' neg' : ''}">${c.diferenca === null ? '—' : num(c.diferenca)}</td>
        <td>${marcas.join(' ')}${c.pontos && Number(c.valor_pontos) ? `<small>R$ ${num(c.valor_pontos)} em pontos de atenção</small>` : ''}</td>
        <td>${situacao(c)}</td></tr>`;
    }).join('');
  }

  const tabela = (cab, linhas) => linhas.length ? `<table class="rv-t mini"><thead><tr>${cab.map(c => `<th${c[1] ? ' class="num"' : ''}>${esc(c[0])}</th>`).join('')}</tr></thead><tbody>${linhas.join('')}</tbody></table>` : '';
  const nada = t => `<p class="rv-nada">${esc(t)}</p>`;

  function renderConf() {
    const d = S.d, c = d.conferencia;
    $('cfBancos').innerHTML = (d.bancos || []).length ? tabela([['Conta bancária'], ['Situação'], ['Detalhe']], d.bancos.map(b =>
      `<tr><td>${esc(b.banco)}</td><td><span class="rv-st ${b.status === 'ok' ? 'ok' : b.status === 'divergente' ? 'neg' : 'pend'}">${b.status === 'ok' ? 'Confere' : b.status === 'divergente' ? 'Diferença' : 'Sem dado'}</span></td><td>${esc(b.detalhe || '')}</td></tr>`))
      : nada('Nenhum extrato importado para este mês (a conferência do banco vem da Conciliação).');
    if (!c) { ['cfDup', 'cfTra', 'cfPen'].forEach(i => { $(i).innerHTML = nada('Sem Razão importado para este mês.'); }); return; }
    $('cfDup').innerHTML = c.duplicidades.length ? tabela([['Data'], ['Conta'], ['Histórico'], ['Valor', 1], ['Lançamentos'], ['O que conferir']], c.duplicidades.map(x =>
      `<tr><td>${dataBR(x.data)}</td><td><a href="${razaoUrl(x.conta, x.valor)}">${esc(x.conta)}</a> ${esc(x.conta_nome)}</td><td>${esc(x.historico)}</td><td class="num">${num(x.valor)}</td><td class="num">${esc(x.numeros.join(', '))}</td><td>${x.com_banco ? '<span class="muted">' + esc(x.texto) + '</span>' : '<span class="rv-tag neg">Possível duplicidade</span>'}</td></tr>`))
      : nada('Nenhum lançamento repetido no mês.');
    $('cfTra').innerHTML = c.transitorias.length ? tabela([['Conta'], ['Saldo no fim do mês', 1], ['Dias que não fecham']], c.transitorias.map(t =>
      `<tr><td><a href="${razaoUrl(t.conta)}">${esc(t.conta)}</a> ${esc(t.nome)}</td><td class="num${Number(t.saldo) ? ' neg' : ''}">${saldo(t.saldo)}</td><td>${t.dias_abertos.length ? t.dias_abertos.slice(0, 12).map(x => `${dataBR(x.data)} (${num(x.diferenca)})`).join(', ') + (t.dias_abertos.length > 12 ? ` e mais ${t.dias_abertos.length - 12}` : '') : '<span class="rv-st ok">Fecha todos os dias</span>'}</td></tr>`))
      : nada('Nenhuma conta transitória no Razão importado (reconhecida pelo nome: transferência entre contas, transitória).');
    $('cfPen').innerHTML = c.pendencias.length ? c.pendencias.map(p => `<details class="rv-pen"><summary><a href="${razaoUrl(p.conta)}">${esc(p.conta)}</a> ${esc(p.nome)} <b class="num">${saldo(p.saldo)}</b> <span class="muted small">${esc(p.texto)}</span></summary>${tabela([['Data'], ['Histórico'], ['Valor', 1]], p.lancamentos.map(l =>
      `<tr><td>${dataBR(l.data)}</td><td>${esc(l.historico)}</td><td class="num">${num(l.valor)}</td></tr>`))}</details>`).join('')
      : nada('Nenhuma conta de pendência com saldo.');
  }

  function renderMud() {
    const v = S.d.variacoes;
    if (!v) { $('mudCrit').textContent = 'Para comparar, importe o Balancete deste mês e o do mês anterior.'; ['mdLado', 'mdVar', 'mdNovas', 'mdZer'].forEach(i => { $(i).innerHTML = ''; }); return; }
    $('mudCrit').textContent = `De ${dataBR(v.de)} para ${dataBR(v.ate)}. ${v.criterio.texto} Variação não é erro: é onde olhar primeiro.`;
    const cab = [['Conta'], ['Mês anterior', 1], ['Este mês', 1], ['Variação', 1]];
    const lin = (x, extra) => `<tr><td><span class="num muted">${esc(x.codigo)}</span> ${esc(x.descricao)}${extra || ''}</td><td class="num">${saldo(x.anterior)}</td><td class="num">${saldo(x.atual)}</td><td class="num">${num(x.variacao)}${x.percentual ? ` <small>${Math.abs(Number(x.percentual)).toLocaleString('pt-BR', { maximumFractionDigits: 0 })}%</small>` : ''}</td></tr>`;
    $('mdLado').innerHTML = v.mudou_de_lado.length ? tabela(cab, v.mudou_de_lado.map(x => lin(x, ` <span class="rv-tag ${x.agora_contraria ? 'neg' : ''}">${esc(x.texto)}</span>`))) : nada('Nenhuma conta mudou de lado.');
    $('mdVar').innerHTML = v.variacoes.length ? tabela(cab, v.variacoes.map(x => lin(x))) : nada('Nenhuma variação acima do critério.');
    $('mdNovas').innerHTML = v.novas.length ? tabela(cab, v.novas.map(x => lin(x))) : nada('Nenhuma conta nova.');
    $('mdZer').innerHTML = v.zeradas.length ? tabela(cab, v.zeradas.map(x => lin(x))) : nada('Nenhuma conta zerada.');
  }

  // ---------------------------------------------------------------- pendências anotadas no Conciliador de Razão
  const FILTROS = [['abertas', 'Em aberto'], ['cliente', 'Aguardando o cliente'], ['ajuste', 'Ajustar no sistema contábil'], ['analise', 'Em análise'], ['justificado', 'Justificadas'], ['todas', 'Todas']];
  function renderPend() {
    const p = S.d.pendencias || { itens: [], resumo: {} }, r = p.resumo || {};
    $('pendResumo').textContent = p.itens.length
      ? `${r.abertas} em aberto (${r.com_cliente} com o cliente)${r.mais_antiga_dias ? `, a mais antiga anotada há ${r.mais_antiga_dias} dias` : ''}; ${r.justificadas} ${r.justificadas === 1 ? 'justificada' : 'justificadas'}.`
        + (r.fora_do_razao ? ` ${r.fora_do_razao} ${r.fora_do_razao === 1 ? 'anotação ficou' : 'anotações ficaram'} sem o lançamento no Razão atual (reimportação).` : '')
        + ' As anotações são feitas no Razão, em cada lançamento.'
      : 'Nenhuma anotação ainda. No Razão, anote o lançamento (aguardando o cliente, ajustar no sistema contábil, em análise ou justificado) e ele aparece aqui.';
    $('segPend').innerHTML = FILTROS.map(([k, n]) => `<button type="button" role="radio" aria-checked="${k === S.pend}" data-v="${k}">${esc(n)}</button>`).join('');
    $('segPend').hidden = !p.itens.length;
    const lista = p.itens.filter(x => S.pend === 'todas' || (S.pend === 'abertas' ? x.situacao !== 'justificado' : x.situacao === S.pend));
    $('tblPend').hidden = !lista.length; $('semPend').hidden = !!lista.length || !p.itens.length;
    $('semPend').textContent = 'Nenhuma anotação nesta situação.';
    $('tblPend').tBodies[0].innerHTML = lista.map(x => `<tr>
      <td><span class="rv-st ${x.situacao === 'justificado' ? 'ok' : x.situacao === 'cliente' ? 'warn' : 'pend'}">${esc(x.situacao_rotulo)}</span></td>
      <td>${esc(x.com_quem)}</td>
      <td><a href="${razaoUrl(x.conta, x.valor || '')}">${esc(x.conta)}</a> ${esc(x.nome)}</td>
      <td>${x.no_razao ? `${dataBR(x.data)} · ${esc(x.historico)}` : '<span class="rv-tag neg">Lançamento não está mais no Razão importado</span>'}</td>
      <td class="num">${x.valor ? num(x.valor) + ' ' + esc(x.lado) : '—'}</td>
      <td>${esc(x.nota)}</td>
      <td class="num">${x.dias_anotado ?? '—'}</td></tr>`).join('');
  }

  function showTab() {
    $('tabContas').hidden = S.tab !== 'contas'; $('tabConf').hidden = S.tab !== 'conf'; $('tabMud').hidden = S.tab !== 'mud'; $('tabPend').hidden = S.tab !== 'pend';
    $('segGrupo').hidden = S.tab !== 'contas';
    $('segTab').querySelectorAll('button').forEach(b => b.setAttribute('aria-checked', String(b.dataset.v === S.tab)));
  }

  // ---------------------------------------------------------------- composição de uma conta
  async function abrir(conta) {
    let a;
    try { a = await api(BASE() + '/conta/' + enc(conta) + '?competencia=' + enc(S.d.competencia)); } catch (e) { toast(e.message, true); return; }
    $('dcCod').textContent = a.conta; $('dcT').textContent = a.nome; $('dcSub').textContent = `${a.classificacao} · ${a.mes}`;
    $('dcRazao').href = razaoUrl(a.conta);
    const rev = a.revisao;
    const h = [];
    h.push(`<dl class="rv-nums">
      <div><dt>Saldo anterior</dt><dd class="num">${saldo(a.saldo_anterior)}</dd>${a.saldo_anterior_sem_composicao ? '<small>sem composição detalhada</small>' : ''}</div>
      <div><dt>Saldo no Razão</dt><dd class="num">${saldo(a.saldo_razao)}</dd></div>
      <div><dt>Saldo no Balancete</dt><dd class="num">${saldo(a.saldo_balancete)}</dd></div>
      <div class="${a.status_saldo === 'divergente' ? 'neg' : ''}"><dt>Diferença</dt><dd class="num">${a.diferenca_balancete === null ? '—' : num(a.diferenca_balancete)}</dd></div></dl>`);
    if (a.contrario) h.push('<p class="rv-aviso neg">Saldo do lado contrário à natureza da conta no Razão. Confirme no Balancete antes de tratar como conta virada.</p>');
    if (rev) h.push(`<p class="rv-aviso ${rev.mudou === false ? 'ok' : ''}">${rev.mudou === false ? 'Revisada' : 'Revisar de novo: ' + esc(rev.motivo || 'a base mudou depois da revisão')} · ${esc(rev.revisor)} · ${dataBR(String(rev.em).slice(0, 10))}${rev.nota ? ' · ' + esc(rev.nota) : ''}</p>`);
    const pontos = a.pontos || [];
    h.push(`<h3>Pontos de atenção <small>${pontos.length ? pontos.length : 'nenhum'}</small></h3>`);
    h.push(pontos.length ? '<ul class="rv-pontos">' + pontos.map(p => `<li class="${p.peso}">
      <div class="rv-ph"><span class="rv-tag ${p.peso === 'forte' ? 'neg' : ''}">${esc(p.rotulo)}</span>${p.antes_da_competencia ? '<span class="rv-tag">vem de antes do mês</span>' : ''}<b class="num">${Number(p.valor) ? 'R$ ' + num(p.valor) : ''}</b></div>
      <p>${esc(p.texto)}</p>
      <p class="rv-acao"><b>Próxima ação:</b> ${esc(p.proxima_acao)}${p.reclassificar ? ` Reclassificação a conferir: da conta ${esc(p.reclassificar.de)} para a conta ${esc(p.reclassificar.para)}, R$ ${num(p.reclassificar.valor)}.` : ''}</p>
      <details><summary>Evidência${p.lancamentos.length ? ` e ${p.lancamentos.length} ${p.lancamentos.length === 1 ? 'lançamento' : 'lançamentos'}` : ''}</summary>
        <ul class="rv-ev">${p.evidencias.map(e => `<li>${esc(e)}</li>`).join('')}</ul>
        ${tabela([['Data'], ['Nº'], ['Histórico'], ['D/C'], ['Valor', 1]], p.lancamentos.map(l => `<tr><td>${dataBR(l.data)}</td><td class="num">${esc(l.numero)}</td><td>${esc(l.historico)}${l.candidato ? ' <span class="rv-tag">candidato: mesmo valor</span>' : ''}</td><td>${l.lado}</td><td class="num"><a href="${razaoUrl(a.conta, l.valor)}" title="Ver no Razão">${num(l.valor)}</a></td></tr>`))}
      </details></li>`).join('') + '</ul>' : nada('Nenhum ponto de atenção nas fontes importadas.'));
    const docs = a.documentos || [], abertos = docs.filter(x => Math.abs(Number(x.aberto)) > 0.02);
    h.push(`<h3>Composição por documento <small>${abertos.length} em aberto de ${a.documentos_total}</small></h3>`);
    h.push(abertos.length ? tabela([['Documento'], ['Primeiro lançamento'], ['Lançado', 1], ['Baixado', 1], ['Em aberto', 1], ['Vínculo da baixa']], abertos.slice(0, 200).map(x =>
      `<tr><td>${x.doc ? esc(x.doc) : '<span class="muted">sem número</span>'}</td><td>${dataBR(x.primeira)}</td><td class="num">${num(x.lancado)}</td><td class="num">${num(x.baixado)}</td><td class="num">${num(x.aberto)}${Number(x.aberto) < 0 ? ' <small>baixa a maior</small>' : ''}</td><td>${x.vinculo === 'candidato' ? '<span class="rv-tag">candidato: mesmo valor</span>' : x.vinculo === 'numero' ? 'pelo número' : ''}</td></tr>`))
      + (abertos.length > 200 ? `<p class="muted small">Mostrando os 200 maiores de ${abertos.length}.</p>` : '') : nada('Nenhum documento em aberto.'));
    if ((a.baixas_sem_documento || []).length) {
      h.push(`<h3>Baixas sem documento <small>${a.baixas_sem_documento.length}</small></h3>`);
      h.push(tabela([['Data'], ['Histórico'], ['Valor', 1]], a.baixas_sem_documento.slice(0, 100).map(l => `<tr><td>${dataBR(l.data)}</td><td>${esc(l.historico)}</td><td class="num"><a href="${razaoUrl(a.conta, l.valor)}">${num(l.valor)}</a></td></tr>`)));
    }
    const f = a.fontes;
    h.push('<h3>Fontes e limitações</h3><ul class="rv-ev">'
      + `<li>Razão: ${esc(f.razao.arquivo)}, de ${dataBR(f.razao.periodo[0])} a ${dataBR(f.razao.periodo[1])}, importado em ${dataBR(String(f.razao.importado_em).slice(0, 10))} (${esc(f.razao.sha256)})</li>`
      + (f.balancete ? `<li>Balancete: ${esc(f.balancete.arquivo)}, até ${dataBR(f.balancete.fim)}</li>` : '')
      + (f.fiscal || []).map(x => `<li>Notas (${esc(x.tipo)}): ${esc(x.arquivo)}, ${x.notas} documentos</li>`).join('')
      + (a.limitacoes || []).map(l => `<li class="lim">${esc(l)}</li>`).join('') + '</ul>');
    $('dcBody').innerHTML = h.join('');
    $('dlgConta').showModal();
  }

  $('selComp').addEventListener('change', e => load(e.target.value));
  $('segTab').addEventListener('click', e => { const b = e.target.closest('button'); if (!b) return; S.tab = b.dataset.v; showTab(); });
  $('segGrupo').addEventListener('click', e => { const b = e.target.closest('button'); if (!b) return; S.grupo = b.dataset.v; $('segGrupo').querySelectorAll('button').forEach(x => x.setAttribute('aria-checked', String(x === b))); renderContas(); });
  $('segPend').addEventListener('click', e => { const b = e.target.closest('button'); if (!b) return; S.pend = b.dataset.v; renderPend(); });
  $('tblContas').addEventListener('click', e => { const tr = e.target.closest('tr[data-conta]'); if (tr) abrir(tr.dataset.conta); });
  $('tblContas').addEventListener('keydown', e => { if (e.key === 'Enter') { const tr = e.target.closest('tr[data-conta]'); if (tr) abrir(tr.dataset.conta); } });
  boot();
})();
