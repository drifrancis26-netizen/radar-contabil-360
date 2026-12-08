/* Saldovera v3.0.199 — Provisões › Folha de pagamento. Relatórios do sistema de folha (Movimentos, Resumo por centro de custo,
   Provisão de férias e de 13º) viram os lotes de lançamento com centro de custo. A parametrização (rubrica → conta, centro de
   custo da folha → contábil, contas fixas) fica guardada por empresa. Rubrica nova ou conta fora do plano impedem o arquivo. */
(function () {
  'use strict';
  const $ = id => document.getElementById(id);
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const enc = encodeURIComponent;
  const MESES = ['janeiro', 'fevereiro', 'março', 'abril', 'maio', 'junho', 'julho', 'agosto', 'setembro', 'outubro', 'novembro', 'dezembro'];
  const nomeMes = c => `${MESES[+c.slice(5, 7) - 1]}/${c.slice(0, 4)}`;
  const S = { csrf: '', cid: '', est: null, comp: '', prev: null, contas: [], ativo: false };
  const ACAO = { debito: 'Débito numa conta', credito: 'Crédito numa conta', par: 'Débito e crédito', ignorar: 'Ignorar' };
  const TIPO = { P: 'Provento', D: 'Desconto', I: 'Informativa' };
  /* v3.0.220 (a3): toast único em window.SVToast (sv_ui.js) — 4,5s ok / 9s erro, role=alert. */
  const B = () => '/api/v22/company/' + enc(S.cid) + '/folha-lanc';

  async function api(path, opts = {}) {
    const headers = { ...(opts.headers || {}) };
    if (opts.method && opts.method !== 'GET') headers['x-dmf-csrf'] = S.csrf;
    if (opts.json !== undefined) { headers['content-type'] = 'application/json'; opts = { ...opts, body: JSON.stringify(opts.json) }; }
    const r = await fetch(path, { credentials: 'same-origin', cache: 'no-store', ...opts, headers });
    const b = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(r.status === 401 || r.status === 403 ? 'A sessão expirou. Aperte F5 para recarregar a página (o que já foi salvo continua salvo).'
      : (typeof b.detail === 'string' ? b.detail : 'Não foi possível concluir a operação'));
    return b;
  }
  const nomeConta = c => { if (!c) return ''; const x = S.contas.find(k => k.code === String(c)); return x ? x.description : '⚠ não está no plano'; };

  function modo(m) {
    const on = m === 'folha';
    document.body.classList.toggle('modo-folha', on);
    $('flArea').hidden = !on;
    if (on) { try { localStorage.setItem('sv.provisao.modo', 'folha'); } catch (_) {} boot().catch(e => window.SVToast(e.message, 'erro')); }
  }
  $('pvModo').addEventListener('click', ev => { const b = ev.target.closest('button'); if (b) { modo(b.dataset.v); if (b.dataset.v === 'folha') document.querySelectorAll('#pvModo button').forEach(x => x.setAttribute('aria-pressed', String(x === b))); } });

  async function boot() {
    S.csrf = (await fetch('/api/bootstrap', { credentials: 'same-origin', cache: 'no-store' }).then(r => r.json())).csrf;
    S.cid = window.DMF && window.DMF.cid; if (!S.cid) return;
    try { S.contas = (await api('/api/v22/company/' + enc(S.cid) + '/sped-provisao')).contas || []; } catch (_) { S.contas = []; }
    if (!$('contas').options.length) $('contas').innerHTML = S.contas.map(c => `<option value="${esc(c.code)}">${esc(c.class_code)} · ${esc(c.description)}</option>`).join('');
    await carregar();
  }

  async function carregar(comp) {
    S.est = await api(B());
    const cs = S.est.competencias;
    $('flVazio').hidden = cs.length > 0;
    $('flComp').hidden = !cs.length;
    $('flComp').innerHTML = cs.map(c => `<option value="${c.competencia}">Folha de ${nomeMes(c.competencia)}</option>`).join('');
    S.comp = comp && cs.some(c => c.competencia === comp) ? comp : (cs[0] || {}).competencia || '';
    $('flComp').value = S.comp;
    if (!S.comp) { $('flDocs').hidden = $('flKpis').hidden = $('flCorpo').hidden = true; $('flTxt').hidden = true; $('flDestinoBox').hidden = $('flMvCcBox').hidden = true; return; }
    await previa();
  }
  $('flComp').addEventListener('change', () => { S.comp = $('flComp').value; previa().catch(e => window.SVToast(e.message, 'erro')); });

  function docs() {
    const c = S.est.competencias.find(x => x.competencia === S.comp) || { docs: {} };
    const arqs = S.est.arquivos;
    $('flDocs').innerHTML = Object.entries(S.est.tipos).map(([t, nome]) => {
      const a = arqs.find(x => x.tipo === t && x.competencias.includes(S.comp));
      return a ? `<div class="fl-doc"><span class="chip prov">ok</span><b>${esc(nome)}</b><span class="muted">${esc(a.nome)}</span>
          <button type="button" class="btn link small" data-del="${a.sha}" title="Excluir esta importação">excluir</button></div>`
        : `<div class="fl-doc falta"><span class="chip">falta</span><b>${esc(nome)}</b></div>`;
    }).join('');
    $('flDocs').hidden = false;
    $('flDocs').querySelectorAll('[data-del]').forEach(b => b.addEventListener('click', async () => {
      if (!(await SVConfirma('Excluir esta importação?\n\nO PDF original sai do Saldovera; a parametrização continua.'))) return;
      try { await api(B() + '/' + b.dataset.del, { method: 'DELETE' }); window.SVToast('Importação excluída'); await carregar(S.comp); } catch (e) { window.SVToast(e.message, 'erro'); }
    }));
    return c;
  }

  async function previa() {
    docs();
    const p = S.prev = await api(B() + '/previa?comp=' + enc(S.comp));
    const t = p.totais;
    const k = (v, r) => v ? `<div class="kpi"><b>${esc(v)}</b><span>${r}</span></div>` : '';
    $('flKpis').innerHTML = k(t.proventos, 'proventos') + k(t.descontos, 'descontos') + k(t.liquido, 'líquido a pagar') + k(t.informativas, 'FGTS e informativas')
      + k(t.encargos, 'INSS da empresa, RAT e terceiros') + k(t.ferias, 'provisão de férias + encargos') + k(t.decimo, 'provisão de 13º + encargos')
      + `<div class="kpi"><b>${esc(p.debitos)} = ${esc(p.creditos)}</b><span>débitos = créditos · ${p.lotes.length} lote(s) em ${esc(p.data)}</span></div>`;
    $('flKpis').hidden = false;
    const pend = p.pendencias;
    let h = '';
    if (pend.length) h += `<section class="fl-box pend"><h3>Antes do arquivo: ${pend.length} pendência(s)</h3><ul>${pend.map(x => `<li>${esc(x.texto)}</li>`).join('')}</ul>
      <p class="small muted">Rubricas: escolha a ação e a conta na tabela abaixo. Centros de custo e contas fixas: botão "Contas e centros de custo".</p></section>`;
    if (p.avisos.length || p.conferencias.length) h += `<section class="fl-box"><h3>Conferência</h3><ul>${p.conferencias.map(x => `<li>✓ ${esc(x)}</li>`).join('')}${p.avisos.map(x => `<li>⚠ ${esc(x)}</li>`).join('')}</ul></section>`;
    if (p.rubricas.length) h += `<section class="fl-box"><h3>Rubricas de ${nomeMes(S.comp)}</h3>
      <p class="small muted">A conta vale para todos os meses. Proventos vão a débito, descontos a crédito; informativas (como o FGTS) com débito e crédito, ou ignoradas.
        O líquido de cada centro de custo vai para a conta de líquido a pagar e fecha o lote.</p>
      <div class="tbl-wrap"><table class="tbl fl-rub"><thead><tr><th>Rubrica</th><th>Tipo</th><th class="n">Valor no mês</th><th>O que fazer</th><th>Débito</th><th>Crédito</th><th>Histórico</th><th></th></tr></thead><tbody>
      ${[...p.rubricas].sort((a, b) => (b.problema ? 1 : 0) - (a.problema ? 1 : 0)).map(r => {
        const a = r.acao || r.sugestao;
        return `<tr class="${r.problema ? 'novo' : ''}" data-r="${esc(r.rubrica)}"><td>${esc(r.rubrica)} · ${esc(r.nome)}${r.problema ? `<span class="s dv">${esc(r.problema)}</span>` : ''}</td>
          <td>${TIPO[r.tipo] || r.tipo}</td><td class="n">${esc(r.valor)}</td>
          <td><select data-c="acao">${Object.entries(ACAO).map(([v, n]) => `<option value="${v}"${v === a ? ' selected' : ''}>${n}</option>`).join('')}</select></td>
          <td><input data-c="debito" list="contas" value="${esc(r.debito)}" ${a === 'debito' || a === 'par' ? '' : 'disabled'} aria-label="Conta de débito"><span class="nm">${esc(nomeConta(r.debito))}</span></td>
          <td><input data-c="credito" list="contas" value="${esc(r.credito)}" ${a === 'credito' || a === 'par' ? '' : 'disabled'} aria-label="Conta de crédito"><span class="nm">${esc(nomeConta(r.credito))}</span></td>
          <td><input class="h" data-c="historico" value="${esc(r.historico)}" placeholder="${esc(r.nome)}" maxlength="80" aria-label="Histórico (opcional)"></td>
          <td><button type="button" class="btn ghost small" data-salvar>Salvar</button></td></tr>`;
      }).join('')}</tbody></table></div>
      <div class="fl-rub-pe"><span class="small muted" id="flAlt">Nenhuma alteração por salvar.</span><button type="button" class="btn primary small" id="flSalvarTodas" disabled>Salvar alterações</button></div></section>`;
    if (p.lotes.length) h += `<section class="fl-box"><h3>Lotes do arquivo</h3>${p.lotes.map(lt => `<details class="fl-lote"><summary><span>${esc(lt.nome)}</span><span>CC contábil ${esc(lt.cc_contabil)}</span><span>${esc(lt.total)}</span></summary>
      <div class="tbl-wrap"><table class="tbl"><thead><tr><th></th><th>Conta</th><th class="n">Valor</th><th>CC</th><th>Histórico</th></tr></thead><tbody>
      ${lt.linhas.map(l => `<tr><td>${l.lado}</td><td>${esc(l.conta)} · ${esc(nomeConta(l.conta))}</td><td class="n">${esc(l.valor)}</td><td>${esc(l.cc)}</td><td>${esc(l.hist)}</td></tr>`).join('')}</tbody></table></div></details>`).join('')}</section>`;
    $('flCorpo').innerHTML = h; $('flCorpo').hidden = false;
    /* v3.0.220 (a8/P6, padrão Fiscal F1): botão sempre visível; travado, diz o que falta. */
    $('flTxt').hidden = false; $('flTxt').disabled = false; $('flTxt').setAttribute('aria-disabled', String(!p.pode_gerar));
    $('flDestinoBox').hidden = false; flDestinoVer();
    $('flTxt').title = p.pode_gerar ? '' : 'Resolva as pendências acima';
    $('flTxtHint').textContent = p.pode_gerar ? '' : `Resolva ${plur(p.pendencias.length, 'a pendência', 'as pendências')} acima para gerar o TXT.`;
    $('flCorpo').querySelectorAll('tr[data-r]').forEach(tr => {
      const sel = tr.querySelector('[data-c="acao"]');
      sel.addEventListener('change', () => { const a = sel.value; tr.querySelector('[data-c="debito"]').disabled = !(a === 'debito' || a === 'par'); tr.querySelector('[data-c="credito"]').disabled = !(a === 'credito' || a === 'par'); });
      tr.querySelectorAll('input[list]').forEach(i => i.addEventListener('change', () => { i.nextElementSibling.textContent = nomeConta(i.value.trim()); }));
      tr.querySelector('[data-salvar]').addEventListener('click', () => salvarRubrica(tr));
      tr.querySelectorAll('select,input').forEach(el => el.addEventListener('input', () => { tr.dataset.alt = '1'; alteradas(); }));
    });
    const st = $('flSalvarTodas'); if (st) st.addEventListener('click', salvarTodas);
  }

  const linhaRub = tr => { const v = c => (tr.querySelector(`[data-c="${c}"]`).value || '').trim(); return { acao: v('acao'), debito: v('debito'), credito: v('credito'), historico: v('historico') }; };
  function alteradas() {
    const n = $('flCorpo').querySelectorAll('tr[data-alt]').length;
    if ($('flAlt')) $('flAlt').textContent = n ? `${n} rubrica(s) alterada(s) por salvar.` : 'Nenhuma alteração por salvar.';
    if ($('flSalvarTodas')) $('flSalvarTodas').disabled = !n;
  }
  // v3.0.200: salva de uma vez as rubricas alteradas (mês com várias rubricas novas)
  async function salvarTodas() {
    const rub = {}; $('flCorpo').querySelectorAll('tr[data-alt]').forEach(tr => { rub[tr.dataset.r] = linhaRub(tr); });
    const n = Object.keys(rub).length; if (!n) return;
    try { await api(B() + '/cfg', { method: 'POST', json: { rubricas: rub } }); window.SVToast(`${n} rubrica(s) salva(s) para os próximos meses`); await carregar(S.comp); }
    catch (e) { window.SVToast(e.message, 'erro'); }
  }
  async function salvarRubrica(tr) {
    const r = linhaRub(tr);
    try { await api(B() + '/cfg', { method: 'POST', json: { rubricas: { [tr.dataset.r]: r } } }); window.SVToast(`Rubrica ${tr.dataset.r} salva para os próximos meses`); await carregar(S.comp); }
    catch (e) { window.SVToast(e.message, 'erro'); }
  }

  $('flFile').addEventListener('change', async ev => {
    const fs = [...ev.target.files]; ev.target.value = '';
    if (!fs.length) return;
    // v3.0.200: mostra o andamento (cada PDF leva de segundos a um minuto) e, no fim, o resultado de todos
    const rot = ev.target.closest('label'), txt0 = rot.firstChild.textContent;
    const ok = [], erros = []; let ult = '';
    rot.classList.add('ocupado'); ev.target.disabled = true;
    for (let i = 0; i < fs.length; i++) {
      const f = fs[i];
      rot.firstChild.textContent = `Lendo ${i + 1} de ${fs.length}: ${f.name.slice(0, 28)}…`;
      const fd = new FormData(); fd.append('file', f);
      try { const r = await api(B() + '/ler', { method: 'POST', body: fd }); ult = r.competencias[r.competencias.length - 1]; ok.push(`${r.tipo_nome} ${r.competencias.map(nomeMes).join(', ')}`); }
      catch (e) { erros.push(`${f.name}: ${e.message}`); }
    }
    rot.firstChild.textContent = txt0; rot.classList.remove('ocupado'); ev.target.disabled = false;
    try { await carregar(ult || S.comp); } catch (e) { erros.push(e.message); }
    if (erros.length) window.SVToast((ok.length ? `${ok.length} importado(s). ` : '') + `Não importado(s): ${erros.join(' · ')}`, 'erro');
    else window.SVToast(`${ok.length} relatório(s) conferido(s): ${ok.join(' · ')}`);
  });

  // v3.0.202: o mesmo conteúdo sai no leiaute da Domínio ou do MV; a escolha fica guardada neste navegador
  function flDestinoVer() {
    const mv = $('flDestino').value === 'mv', dep = (S.est && S.est.cfg && S.est.cfg.mv_cc) || {};
    $('flMvCcBox').hidden = !mv || $('flTxt').hidden;
    if (document.activeElement !== $('flMvCc')) $('flMvCc').value = Object.keys(dep).map(k => k + '=' + dep[k]).join(', ');
    $('flTxt').textContent = mv ? 'Gerar TXT do MV' : 'Gerar TXT do sistema contábil';
  }
  try { const g = localStorage.getItem('dmf.folha.destino'); if (g === 'mv' || g === 'dominio') $('flDestino').value = g; } catch (e) { /* sem armazenamento */ }
  $('flDestino').addEventListener('change', () => { try { localStorage.setItem('dmf.folha.destino', $('flDestino').value); } catch (e) { /* idem */ } flDestinoVer(); });
  async function flMvCcGravar() {
    const novo = {}, txt = $('flMvCc').value.trim();
    for (const par of txt.split(/[,;\s]+/).filter(Boolean)) {
      const m = /^(\d{1,9})=(\d{1,4})$/.exec(par);
      if (!m) throw new Error('Setor do MV: escreva como 11=12, separando por vírgula');
      novo[m[1]] = m[2];
    }
    const atual = (S.est && S.est.cfg && S.est.cfg.mv_cc) || {}, envio = {};
    Object.keys(atual).forEach(k => { if (!(k in novo)) envio[k] = ''; });
    Object.keys(novo).forEach(k => { if (atual[k] !== novo[k]) envio[k] = novo[k]; });
    if (!Object.keys(envio).length) return;
    const r = await fetch(B() + '/cfg', { method: 'POST', credentials: 'same-origin', headers: { 'content-type': 'application/json', 'x-dmf-csrf': S.csrf }, body: JSON.stringify({ mv_cc: envio }) });
    const b = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(b.detail || 'Não foi possível gravar o setor do MV');
    if (S.est) S.est.cfg = b.cfg;
  }

  $('flTxt').addEventListener('click', async () => {
    if ($('flTxt').getAttribute('aria-disabled') === 'true') { window.SVToast($('flTxtHint').textContent || 'Resolva as pendências acima para gerar o TXT.', 'erro'); return; }
    try {
      const destino = $('flDestino').value;
      if (destino === 'mv') await flMvCcGravar();
      const r = await fetch(B() + '/txt?comp=' + enc(S.comp) + '&destino=' + destino, { credentials: 'same-origin', headers: { 'x-dmf-csrf': S.csrf } });
      if (!r.ok) { const b = await r.json().catch(() => ({})); throw new Error(b.detail || 'Não foi possível gerar o arquivo'); }
      const blob = await r.blob();
      const nome = (/filename="([^"]+)"/.exec(r.headers.get('content-disposition') || '') || [])[1] || 'FOLHA_LOTE_CC.txt';
      const a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = nome; document.body.appendChild(a); a.click(); a.remove();
      window.SVToast(destino === 'mv'
        ? `Arquivo do MV gerado: ${r.headers.get('x-dmf-lotes')} movimento(s), total ${r.headers.get('x-dmf-total')}. No MV: Contabilidade › Liberação de Movimentações › Geral, tipo "Geral".`
        : `Arquivo gerado: ${r.headers.get('x-dmf-lotes')} lote(s), total ${r.headers.get('x-dmf-total')}. Importe no sistema contábil e confira.`);
    } catch (e) { window.SVToast(e.message, 'erro'); }
  });

  // contas fixas e centros de custo
  $('flCfgBtn').addEventListener('click', () => {
    const cfg = S.est.cfg, ccs = (S.prev && S.prev.centros) || [];
    $('flFixas').innerHTML = S.est.fixas.map(f => `<div class="fl-fixa" data-f="${f.chave}"><span>${esc(f.rotulo)}</span>
      ${['debito', 'credito'].map(l => f.lados.includes(l) ? `<input data-l="${l}" list="contas" placeholder="${l === 'debito' ? 'débito' : 'crédito'}" value="${esc(((cfg.contas || {})[f.chave] || {})[l] || '')}" aria-label="${esc(f.rotulo)} ${l}">` : '<span></span>').join('')}</div>`).join('');
    const todos = [...new Map([...ccs.map(c => [c.cc, c.nome]), ...Object.keys(cfg.cc || {}).map(c => [c, (ccs.find(x => x.cc === c) || {}).nome || ''])]).entries()]
      .sort((a, b) => +a[0] - +b[0]);
    $('flCcs').innerHTML = todos.length ? todos.map(([c, n]) => `<div class="fl-cc" data-cc="${esc(c)}"><span>${esc(c)} · ${esc(n)}</span><input inputmode="numeric" value="${esc((cfg.cc || {})[c] || '')}" placeholder="CC contábil" aria-label="Centro de custo contábil de ${esc(c)}"></div>`).join('')
      : '<p class="small muted">Importe o Movimentos para listar os centros de custo da folha.</p>';
    $('flDlgE').hidden = true; $('flDlg').showModal();
  });
  $('flDlgOk').addEventListener('click', async () => {
    const contas = {}, cc = {};
    $('flFixas').querySelectorAll('[data-f]').forEach(d => { const o = {}; let tem = false; d.querySelectorAll('input').forEach(i => { o[i.dataset.l] = i.value.trim(); if (o[i.dataset.l]) tem = true; }); if (tem) contas[d.dataset.f] = o; });
    $('flCcs').querySelectorAll('[data-cc]').forEach(d => { cc[d.dataset.cc] = d.querySelector('input').value.trim(); });
    try { await api(B() + '/cfg', { method: 'POST', json: { contas, cc } }); $('flDlg').close(); window.SVToast('Contas e centros de custo salvos'); await carregar(S.comp); }
    catch (e) { $('flDlgE').textContent = e.message; $('flDlgE').hidden = false; }
  });

  let m0 = ''; try { m0 = location.hash === '#folha' ? 'folha' : (localStorage.getItem('sv.provisao.modo') || ''); } catch (_) {}
  if (m0 === 'folha') {
    const ir = () => { document.querySelectorAll('#pvModo button').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.v === 'folha'))); modo('folha'); };
    if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', ir); else ir();
  }
})();
