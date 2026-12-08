var plur = window.plur || function (n, um, varios) { return n + ' ' + (Number(n) === 1 ? um : varios); }; window.plur = plur;  // v1.9.12: plural de verdade
/* Saldovera v1.9.8 — Auditoria da ECD: envia o TXT, mostra erros comprovados, alertas e o que não foi verificado,
   cada um com regra, onde está, evidência, como investigar e onde corrigir. Nada no arquivo é alterado. */
(function () {
  'use strict';
  const $ = id => document.getElementById(id);
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const enc = encodeURIComponent;
  const cid = () => (window.DMF && window.DMF.cid) || new URLSearchParams(location.search).get('c') || '';
  const dt = s => /^\d{4}-\d{2}-\d{2}/.test(s || '') ? `${s.slice(8, 10)}/${s.slice(5, 7)}/${s.slice(0, 4)}` : '';
  const quando = s => { try { return new Date(s).toLocaleString('pt-BR', { dateStyle: 'short', timeStyle: 'short' }); } catch (_) { return s; } };
  const num = n => Number(n || 0).toLocaleString('pt-BR');
  const GRAV = { erro: ['Erro comprovado', 'er'], alerta: ['Alerta para revisão', 'al'], nao_verificado: ['Não verificado aqui', 'nv'] };
  const PLURAL = { erro: ['erro comprovado', 'erros comprovados'], alerta: ['alerta para revisão', 'alertas para revisão'], nao_verificado: ['não verificado aqui', 'não verificados aqui'] };
  const FORMA = { G: 'Diário geral (G)', R: 'Diário resumido (R)', A: 'Diário auxiliar (A)', B: 'Balancetes diários (B)', Z: 'Razão auxiliar (Z)' };
  const S = { csrf: '', atual: null, filtro: 'erro', q: '', abertos: new Set() };

  async function api(url, opt = {}) {
    const r = await fetch(url, { credentials: 'same-origin', cache: 'no-store', ...opt, headers: { 'x-dmf-csrf': S.csrf, ...(opt.headers || {}) } });
    const b = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(typeof b.detail === 'string' ? b.detail : 'Falha na operação');
    return b;
  }
  const toast = (t, err) => { if (window.SVToast) { window.SVToast(t, err ? 'erro' : 'ok'); return; } const e = $('toast'); e.textContent = t; e.className = 'toast' + (err ? ' err' : ''); e.setAttribute('role', err ? 'alert' : 'status'); e.hidden = false; e.onclick = () => { e.hidden = true; }; };

  function inicio(lacunas) {
    $('main').innerHTML = `<section class="ecd-vazio">${window.SVMascote ? SVMascote.svg('', 'parado', 104) : ''}
        <div><h2>Encontre os problemas da ECD antes do programa oficial</h2>
        <p>Envie o TXT da ECD exportado pelo sistema contábil. O Saldovera lê o arquivo inteiro, confere as regras do leiaute 9 que dá para provar com o próprio arquivo e cruza com o Balancete e os extratos que já estão aqui. Nada no arquivo é alterado.</p>
        <ul class="ecd-classes"><li><span class="g g-er">Erro comprovado</span> o arquivo viola uma regra que o PGE trata como erro, e a prova está nele.</li>
          <li><span class="g g-al">Alerta para revisão</span> aviso do PGE ou ponto contábil que costuma virar problema — não é erro certo.</li>
          <li><span class="g g-nv">Não verificado aqui</span> depende de tabela ou serviço externo (plano referencial da Receita, Junta, assinatura).</li></ul>
        <label class="btn primary">Escolher o arquivo .txt<input type="file" accept=".txt" hidden id="fEcd2"></label></div></section>
      ${lacunas ? `<section class="ecd-card ecd-etapas"><h2>Do auditor ao gerador</h2><ol>${lacunas.etapas.map(e => `<li class="${e.situacao === 'pronto' ? 'ok' : ''}"><b>${esc(e.titulo)}</b> <span class="tag">${esc(e.situacao)}</span><p>${esc(e.detalhe)}</p></li>`).join('')}</ol></section>` : ''}`;
    $('fEcd2').onchange = e => enviar(e.target.files[0]);
  }

  async function enviar(f) {
    if (!f) return;
    // a9: nada fica clicavel durante o envio; a espera "Lendo <arquivo>…" e o aria-busy ja existiam e foram preservados.
    const inpTopo = $('fEcd'); if (inpTopo) inpTopo.disabled = true;
    const rotulo = document.querySelector('.ecd-up'); if (rotulo) rotulo.classList.add('sv-busy');
    $('main').setAttribute('aria-busy', 'true');
    $('main').innerHTML = `<div class="ecd-espera" role="status">${window.SVMascote ? SVMascote.fala('', 'pensando', `Lendo <b>${esc(f.name)}</b> (${(f.size / 1048576).toFixed(1)} MB): plano de contas, saldos de cada mês, cada lançamento, encerramento, Balanço, DRE e signatários…`, 64) : 'Lendo…'}</div>`;
    const fd = new FormData(); fd.append('file', f);
    try { S.atual = await api(`/api/v20/company/${enc(cid())}/ecd/auditar`, { method: 'POST', body: fd }); S.atual.arquivo = f.name; S.atual.em = new Date().toISOString(); }
    catch (e) { if (window.SVEstado) window.SVEstado($('main'), 'erro', { titulo: 'Não foi possível auditar este arquivo', texto: e.message, tentar: () => enviar(f) }); else $('main').innerHTML = `<p class="err ecd-err">${esc(e.message)}</p>`; return; }
    finally { if (inpTopo) inpTopo.disabled = false; if (rotulo) rotulo.classList.remove('sv-busy'); $('main').removeAttribute('aria-busy'); }
    S.filtro = S.atual.resumo.erros ? 'erro' : S.atual.resumo.alertas ? 'alerta' : 'todos'; S.abertos.clear();
    render(); historico();
  }

  function render() {
    $('main').removeAttribute('aria-busy');
    const A = S.atual, R = A.resumo;
    const lista = A.achados.filter(a => (S.filtro === 'todos' || a.gravidade === S.filtro) && (!S.q || JSON.stringify(a).toLowerCase().includes(S.q)));
    const porGrupo = {}; lista.forEach(a => { const g = a.codigo.split('-')[0]; (porGrupo[g] = porGrupo[g] || []).push(a); });
    const ok = !R.erros;
    $('main').innerHTML = `
      <section class="ecd-head">
        <div class="ecd-id"><span class="muted small">${esc(A.arquivo || '')} · auditado ${esc(quando(A.em))}</span>
          <h2>${esc(R.empresa)}</h2>
          <p class="muted">${esc(R.cnpj)} · ${esc(dt(R.inicio))} a ${esc(dt(R.fim))} · ${esc(FORMA[R.forma] || R.forma || '—')} · leiaute ${esc(R.leiaute || '—')} · ${esc(R.finalidade || '')}</p>
          <p class="ecd-nums">${num(R.linhas)} linhas · ${num(R.contas)} contas (${num(R.analiticas)} analíticas) · ${num(R.periodos)} períodos de saldo · ${num(R.lancamentos)} lançamentos · ${num(R.partidas)} partidas · ${plur(R.demonstracoes, 'demonstração', 'demonstrações')} · ${plur(R.signatarios, 'signatário', 'signatários')}</p></div>
        <div class="ecd-veredito ${ok ? 'v-ok' : 'v-er'}"><b>${ok ? 'Nenhum erro comprovado' : `${plur(R.erros, 'tipo', 'tipos')} de erro comprovado`}</b>
          <span>${ok ? 'Pode seguir para o PGE. Revise os alertas e rode a validação oficial — esta conferência não substitui o programa.' : 'O PGE deve recusar ou apontar estes pontos. Corrija no sistema contábil e gere o arquivo de novo.'}</span>${window.SVMascote ? SVMascote.selo('regras') : ''}</div>
      </section>
      <section class="ecd-cont" role="group" aria-label="Filtrar por classe">
        ${[['erro', R.erros], ['alerta', R.alertas], ['nao_verificado', R.nao_verificados]].map(([k, n]) => `<button type="button" class="ecd-k k-${GRAV[k][1]}" data-f="${k}" aria-pressed="${S.filtro === k}"><span class="num">${n}</span>${PLURAL[k][n === 1 ? 0 : 1]}</button>`).join('')}
        <button type="button" class="ecd-k k-todos" data-f="todos" aria-pressed="${S.filtro === 'todos'}"><span class="num">${A.achados.length}</span>Tudo</button>
        <label class="ecd-busca"><span class="sr-only">Filtrar</span><input type="search" id="q" value="${esc(S.q)}" placeholder="Conta, lançamento, regra…"></label>
      </section>
      ${R.cruzamentos && R.cruzamentos.length ? `<section class="ecd-card ecd-cruz"><h3>Cruzamento com o Saldovera</h3><ul>${R.cruzamentos.map(c => c.tipo === 'balancete'
        ? `<li><b>Balancete ${esc(c.arquivo)}</b> (${esc(dt(c.data))}): ${plur(c.contas_conferidas, 'conta conferida', 'contas conferidas')} com o I155 · ${c.diferencas ? `<span class="neg">${plur(c.diferencas, 'diferente', 'diferentes')}</span>` : '<span class="pos">todas iguais</span>'}</li>`
        : `<li><b>Extrato ${esc(c.banco)}</b> em ${esc(dt(c.data))}: ${c.status === 'confere' ? '<span class="pos">saldo confere com a ECD</span>' : c.status === 'diferente' ? '<span class="neg">saldo diferente da ECD</span>' : 'conta não encontrada na ECD'}</li>`).join('')}</ul></section>`
        : `<p class="muted small ecd-semcruz">Sem Balancete ou extrato do mesmo período importados no Saldovera: o cruzamento ficou de fora. Importe o Balancete de dezembro para conferir os saldos finais.</p>`}
      <section class="ecd-lista">${Object.keys(porGrupo).length ? A.grupos.filter(([g]) => porGrupo[g]).map(([g, nome]) => `<h3 class="ecd-grp">${esc(nome)} <span class="muted">${porGrupo[g].length}</span></h3>
        ${porGrupo[g].map(a => achado(a)).join('')}`).join('') : `<p class="ecd-nada">${S.filtro === 'erro' ? 'Nenhum erro comprovado.' : 'Nada com esse filtro.'}</p>`}</section>`;
    $('main').querySelectorAll('[data-f]').forEach(b => b.onclick = () => { S.filtro = b.dataset.f; render(); });
    const q = $('q'); q.oninput = () => { clearTimeout(q.t); q.t = setTimeout(() => { S.q = q.value.trim().toLowerCase(); render(); const n = $('q'); n.focus(); n.setSelectionRange(n.value.length, n.value.length); }, 200); };
    $('main').querySelectorAll('.ecd-a > summary').forEach(s => s.parentElement.ontoggle = () => { const k = s.parentElement.dataset.k; s.parentElement.open ? S.abertos.add(k) : S.abertos.delete(k); });
    ['bCopiar', 'bImprimir'].forEach(id => { $(id).hidden = false; });
  }
  function achado(a) {
    const k = a.codigo + a.titulo, ex = a.exemplos || [];
    const cols = ['linha', 'conta', 'lancamento', 'periodo', 'evidencia'].filter(c => ex.some(e => e[c]));
    const rot = { linha: 'Linha', conta: 'Conta', lancamento: 'Lançamento', periodo: 'Período', evidencia: 'Evidência' };
    return `<details class="ecd-a a-${GRAV[a.gravidade][1]}" data-k="${esc(k)}" ${S.abertos.has(k) ? 'open' : ''}>
      <summary><span class="g g-${GRAV[a.gravidade][1]}">${GRAV[a.gravidade][0]}</span><b>${esc(a.titulo)}</b>${a.ocorrencias > 1 ? `<span class="ecd-n">${num(a.ocorrencias)}×</span>` : ''}${a.regra ? `<code>${esc(a.regra)}</code>` : ''}</summary>
      <div class="ecd-a-b">
        ${cols.length ? `<div class="ecd-ex"><table><thead><tr>${cols.map(c => `<th>${rot[c]}</th>`).join('')}</tr></thead><tbody>${ex.map(e => `<tr>${cols.map(c => `<td${c === 'linha' ? ' class="num"' : ''}>${esc(e[c] ?? '')}</td>`).join('')}</tr>`).join('')}</tbody></table>
          ${a.ocorrencias > ex.length ? `<p class="muted small">Mostrando ${ex.length} de ${num(a.ocorrencias)} ocorrências.</p>` : ''}</div>` : ''}
        ${a.investigar ? `<p class="ecd-como"><b>Como investigar</b>${esc(a.investigar)}</p>` : ''}
        ${a.corrigir ? `<p class="ecd-como"><b>Onde corrigir</b>${esc(a.corrigir)}</p>` : ''}
      </div></details>`;
  }
  function texto() {
    const A = S.atual, R = A.resumo, L = [];
    L.push(`AUDITORIA DA ECD — ${R.empresa} (${R.cnpj})`, `Período ${dt(R.inicio)} a ${dt(R.fim)} · ${FORMA[R.forma] || R.forma} · leiaute ${R.leiaute}`, `Arquivo: ${A.arquivo || ''} · ${quando(A.em)}`,
      `Erros comprovados: ${R.erros} · Alertas: ${R.alertas} · Não verificados: ${R.nao_verificados}`, 'Conferência do Saldovera; não substitui a validação do programa oficial (PGE).', '');
    for (const g of ['erro', 'alerta', 'nao_verificado']) {
      const l = A.achados.filter(a => a.gravidade === g); if (!l.length) continue;
      L.push(GRAV[g][0].toUpperCase() + 'S');
      l.forEach(a => { L.push(`- ${a.titulo}${a.ocorrencias > 1 ? ` (${a.ocorrencias}x)` : ''}${a.regra ? ' [' + a.regra + ']' : ''}`);
        (a.exemplos || []).slice(0, 5).forEach(e => L.push('    ' + [e.linha ? 'linha ' + e.linha : '', e.conta, e.lancamento ? 'lanç. ' + e.lancamento : '', e.periodo, e.evidencia].filter(Boolean).join(' · ')));
        if (a.investigar) L.push('    Como investigar: ' + a.investigar); if (a.corrigir) L.push('    Onde corrigir: ' + a.corrigir); });
      L.push('');
    }
    return L.join('\n');
  }
  async function historico() {
    try {
      const r = await api(`/api/v20/company/${enc(cid())}/ecd/auditorias`), h = $('hist');
      h.hidden = !r.auditorias.length;
      h.innerHTML = r.auditorias.map(a => `<option value="${esc(a.id)}"${S.atual && S.atual.id === a.id ? ' selected' : ''}>${esc(quando(a.em))} · ${esc(a.arquivo)} · ${plur(a.resumo.erros, 'erro', 'erros')}</option>`).join('');
      return r.auditorias;
    } catch (_) { return []; }
  }
  $('hist').onchange = async () => { try { S.atual = await api(`/api/v20/company/${enc(cid())}/ecd/auditoria/${enc($('hist').value)}`); S.filtro = S.atual.resumo.erros ? 'erro' : 'alerta'; render(); } catch (e) { toast(e.message, true); } };
  $('fEcd').onchange = e => { enviar(e.target.files[0]); e.target.value = ''; };
  $('bCopiar').onclick = async () => { try { await navigator.clipboard.writeText(texto()); toast('Relatório copiado.'); } catch (_) { toast('Não consegui copiar.', true); } };
  $('bImprimir').onclick = () => { S.filtro = 'todos'; render(); document.querySelectorAll('.ecd-a').forEach(d => { d.open = true; }); print(); };
  (async () => {
    try { S.csrf = (await fetch('/api/bootstrap', { credentials: 'same-origin', cache: 'no-store' }).then(r => r.json())).csrf; } catch (_) {}
    const hs = await historico();
    if (hs.length) { try { S.atual = await api(`/api/v20/company/${enc(cid())}/ecd/auditoria/${enc(hs[0].id)}`); S.filtro = S.atual.resumo.erros ? 'erro' : 'alerta'; render(); return; } catch (_) {} }
    let lac = null; try { lac = await api('/api/v20/ecd/lacunas'); } catch (_) {}
    inicio(lac);
  })();
})();
