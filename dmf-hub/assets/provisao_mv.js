/* Saldovera v3.0.53 — Provisões › Notas de entrada (MV). Fornecedores à esquerda; ao clicar, as contas do fornecedor
   (valem para todas as notas dele e para os próximos meses) e as notas, com exceção de débito por nota. */
(function () {
  'use strict';
  const $ = id => document.getElementById(id);
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const enc = encodeURIComponent;
  const brData = iso => iso ? iso.split('-').reverse().join('/') : '';
  const plur = (n, a, b) => `${Number(n).toLocaleString('pt-BR')} ${Number(n) === 1 ? a : b}`;
  const S = { csrf: '', cid: '', sha: '', res: null, sel: '', contas: [], det: null };
  let tt; const toast = (m, e) => { const t = $('toast'); t.textContent = m; t.className = 'toast' + (e ? ' err' : ''); t.hidden = false; clearTimeout(tt); tt = setTimeout(() => { t.hidden = true; }, e ? 9000 : 3800); };
  async function api(path, opts = {}) {
    const headers = { ...(opts.headers || {}) };
    if (opts.method && opts.method !== 'GET') headers['x-dmf-csrf'] = S.csrf;
    if (opts.json !== undefined) { headers['content-type'] = 'application/json'; opts = { ...opts, body: JSON.stringify(opts.json) }; }
    const r = await fetch(path, { credentials: 'same-origin', cache: 'no-store', ...opts, headers });
    const b = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(typeof b.detail === 'string' ? b.detail : 'Não foi possível concluir a operação');
    return b;
  }
  const A = () => '/api/v22/company/' + enc(S.cid) + '/notas-mv';
  const nomeConta = c => { if (!c) return ''; const x = S.contas.find(k => k.code === c); return x ? x.description : '⚠ conta não encontrada no plano'; };
  const campo = (id, rot, val, dica) => `<label class="fld">${rot}<input id="${id}" data-conta value="${esc(val || '')}" placeholder="Código ou nome" data-conta><span class="nm">${esc(nomeConta(val) || dica || '')}</span></label>`;
  const ligarNomes = root => root.querySelectorAll('input[data-conta]').forEach(i => i.addEventListener('change', () => { const n = i.parentElement.querySelector('.nm'); if (n) n.textContent = nomeConta(i.value.trim()); }));
  const setorOpts = (lst, val, vazio) => `<option value="">${esc(vazio)}</option>` + (lst || []).map(x => `<option value="${esc(x.code)}"${x.code === val ? ' selected' : ''}>${esc(x.code)} · ${esc(x.nome)}</option>`).join('');
  const IMP = { CSRF: 'CSRF retida a recolher (PIS, COFINS e CSLL)', IRRF: 'IRRF retido a recolher', ISS: 'ISS retido a recolher', INSS: 'INSS retido a recolher', OUTROS: 'Outras retenções' };

  // ------------------------------------------------------------ modo (SPED x MV)
  function modo(m) {
    document.querySelectorAll('#pvModo button').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.v === m)));
    const mv = m === 'mv';
    document.body.classList.toggle('modo-mv', mv);
    $('mvArea').hidden = !mv;
    try { localStorage.setItem('sv.provisao.modo', m); } catch (_) {}
    if (mv && !S.cid) boot();
  }
  $('pvModo').addEventListener('click', ev => { const b = ev.target.closest('button'); if (b) modo(b.dataset.v); });

  async function boot() {
    S.csrf = (await fetch('/api/bootstrap', { credentials: 'same-origin', cache: 'no-store' }).then(r => r.json())).csrf;
    if (window.DMF) window.DMF.token = S.csrf;
    S.cid = window.DMF && window.DMF.cid; if (!S.cid) return;
    try { S.contas = (await api('/api/v22/company/' + enc(S.cid) + '/sped-provisao')).contas || []; } catch (_) { S.contas = []; }
    if (!$('contas').options.length) $('contas').innerHTML = S.contas.map(c => `<option value="${esc(c.code)}">${esc(c.class_code)} · ${esc(c.description)}</option>`).join('');
    const l = await api(A());
    $('mvArq').innerHTML = l.arquivos.map(a => `<option value="${a.sha}">${esc(brData(a.inicio))} a ${esc(brData(a.fim))} · ${esc(a.nome)} · ${a.notas} notas</option>`).join('');
    $('mvArq').hidden = !l.arquivos.length;
    if (l.arquivos.length) await abrir(l.arquivos[0].sha);
  }

  async function abrir(sha, manterSel) {
    S.sha = sha; $('mvArq').value = sha;
    S.res = await api(A() + '/' + sha);
    $('mvVazio').hidden = true; $('mvKpis').hidden = $('mvWork').hidden = $('mvGerar').hidden = false;
    const fs = S.res.fornecedores;
    if (!manterSel || !(S.sel === 'imp' || fs.some(f => f.cod === S.sel))) S.sel = S.res.impostos_tipos.some(t => !S.res.impostos[t]) ? 'imp' : (fs.find(f => f.revisar) || fs[0] || {}).cod || '';
    kpis(); lista(); await detalhe();
  }

  function kpis() {
    const r = S.res;
    $('mvKpis').innerHTML = `<div class="kpi emp"><b>${esc(r.empresa)}</b><span>emissão de ${brData(r.inicio)} a ${brData(r.fim)}</span></div>
      <div class="kpi"><b>${r.notas}</b><span>notas</span></div><div class="kpi"><b>${r.prontas}</b><span>prontas para a Domínio</span></div>
      <div class="kpi"><b class="${r.revisar ? 'no' : 'ok'}">${r.revisar}</b><span>faltando conta ou a revisar</span></div>
      <div class="kpi"><b>${r.exportadas}</b><span>já foram para a Domínio</span></div><div class="kpi"><b>R$ ${esc(r.total)}</b><span>total das notas</span></div>`;
  }

  function lista() {
    const r = S.res, falt = r.impostos_tipos.filter(t => !r.impostos[t]).length;
    $('mvLista').innerHTML = `<button type="button" class="item" data-s="imp" aria-current="${S.sel === 'imp'}"><span class="cf">%</span><span class="nm">Contas das retenções</span><span class="vl"></span>
        <span class="ch"><span class="chip ${falt ? 'warn' : 'prov'}">${falt ? plur(falt, 'imposto sem conta', 'impostos sem conta') : 'Configurado'}</span></span></button>
      <div class="grp"><span>Fornecedores</span><span>${r.fornecedores.length}</span></div>
      ${r.fornecedores.map(f => `<button type="button" class="item" data-s="${esc(f.cod)}" aria-current="${S.sel === f.cod}"><span class="cf">${f.notas}</span><span class="nm" title="${esc(f.nome)}">${esc(f.nome)}</span><span class="vl">${esc(f.total)}</span>
        <span class="ch"><span class="chip ${f.revisar ? 'warn' : 'prov'}">${f.revisar ? (f.regra.debito && f.regra.credito ? plur(f.revisar, 'nota a revisar', 'notas a revisar') : 'Falta classificar') : 'Pronto'}</span></span></button>`).join('')}`;
    $('mvLista').querySelectorAll('[data-s]').forEach(b => b.addEventListener('click', () => { S.sel = b.dataset.s; lista(); detalhe(); }));
  }

  async function detalhe() {
    const d = $('mvDet');
    if (S.sel === 'imp') return detImp(d);
    if (!S.sel) { d.innerHTML = ''; return; }
    S.det = await api(A() + '/' + S.sha + '/fornecedor/' + enc(S.sel));
    detForn(d, S.det);
  }

  function detImp(d) {
    const r = S.res;
    const tipos = r.impostos_tipos.length ? r.impostos_tipos : [];
    d.innerHTML = `<div class="card"><h2>Contas das retenções</h2><p class="sub">Crédito dos impostos retidos nas notas. PIS e COFINS retidos entram na CSRF (mesma retenção, Lei 10.833/2003, art. 30). Ficam guardadas para os próximos meses.</p>
      ${tipos.length ? `<div class="form">${tipos.map(t => campo('imp' + t, IMP[t] || t, r.impostos[t])).join('')}</div>
      <div class="bar"><button type="button" class="btn primary" id="sImp">Salvar contas das retenções</button></div>` : '<p class="aviso">Nenhuma nota deste relatório tem retenção.</p>'}</div>`;
    ligarNomes(d);
    const b = $('sImp'); if (b) b.addEventListener('click', async () => {
      const imp = { ...r.impostos }; tipos.forEach(t => { imp[t] = $('imp' + t).value.trim(); });
      try { await api(A() + '/impostos', { method: 'POST', json: { impostos: imp } }); toast('Contas das retenções salvas.'); await abrir(S.sha, true); } catch (e) { toast(e.message, true); }
    });
  }

  function detForn(d, f) {
    const rg = f.regra || {};
    const ok = f.notas.filter(n => n.linhas.length).length;
    d.innerHTML = `<div class="card"><h2>${esc(f.nome)}</h2><p class="sub">Código ${esc(f.cod)} no MV · natureza no MV: ${esc(f.natureza_mv.join(' / ') || '—')} (só informativo: a conta do MV não é usada)</p>
      <div class="form">${campo('fDeb', 'Conta de débito (despesa, estoque, imobilizado…)', rg.debito, 'Vale para todas as notas deste fornecedor')}
        ${campo('fCred', 'Conta do fornecedor na Domínio (crédito)', rg.credito, 'Crédito pelo valor líquido')}
        <label class="fld">Setor (centro de custo)<select id="fSetor">${setorOpts(f.setores, rg.setor, 'Do MV: cada nota com o seu setor')}</select><span class="nm">Escolha um setor para levar todas as notas deste fornecedor para ele.</span></label></div>
      ${f.sugestao_credito && f.sugestao_credito.code !== rg.credito ? `<p class="aviso">A natureza do MV tem o mesmo código de uma conta do plano: <b>${esc(f.sugestao_credito.code)} · ${esc(f.sugestao_credito.description)}</b>. <button type="button" class="lnk" id="usaSug">Usar como conta do fornecedor</button></p>` : ''}
      <div class="bar"><button type="button" class="btn primary" id="sForn">Salvar para este fornecedor</button><span class="muted">Guardado: nos próximos relatórios, as notas deste fornecedor já vêm classificadas.</span></div></div>
      <div class="card"><h3>Notas <span class="muted">${ok} de ${f.notas.length} prontas</span></h3>
      <div class="tbl-wrap"><table class="tbl"><thead><tr><th>Emissão</th><th>NF</th><th>Setor (centro de custo)</th><th class="n">Total</th><th class="n">Líquido</th><th>Retenções</th><th>Débito só desta nota</th><th>Situação</th></tr></thead><tbody>
      ${f.notas.map(n => `<tr class="${n.excecao ? 'exc' : ''}"><td>${brData(n.emissao)}</td><td>${esc(n.numero)}<span class="s">${esc(n.tipo)}${n.devolucao ? ' · invertida' : ''} · lanç. ${esc(n.lancamento)}</span></td>
        <td><select class="nset" data-ch="${esc(n.chave)}" aria-label="Setor desta nota">${setorOpts(f.setores, n.setor_escolhido, rg.setor ? 'Do fornecedor: ' + rg.setor : 'Do MV')}</select>
          <span class="s">MV: ${n.rateio.map(r => `${esc(r.setor || '—')} ${esc(r.setor_nome)}${n.rateio.length > 1 ? ' · ' + esc(r.valor) : ''}`).join(' / ')}</span></td>
        <td class="n">${esc(n.total)}</td><td class="n">${esc(n.liquido)}</td><td>${n.impostos.map(i => `${esc(i.tipo)} ${esc(i.valor)}`).join('<br>') || '—'}</td>
        <td><input class="exc" data-conta data-ch="${esc(n.chave)}" value="${esc(n.excecao)}" placeholder="${esc(rg.debito || '')}" aria-label="Débito só desta nota"></td>
        <td>${n.linhas.length ? `<span class="ok">Pronta</span>${n.exportada ? '<span class="s">já foi para a Domínio</span>' : ''}` : `<span class="no">${esc(n.motivo)}</span>`}
          ${(n.avisos || []).map(a => `<span class="s">${esc(a)}</span>`).join('')}
          ${n.linhas.length ? `<button type="button" class="lnk" data-ver="${esc(n.chave)}">ver lançamento</button><ul class="mv-lin" hidden data-l="${esc(n.chave)}">${n.linhas.map(l => `<li><span>${l.lado}</span> ${esc(l.conta)} · ${esc(l.valor)}${l.cc ? ' · CC ' + esc(l.cc) : ''}</li>`).join('')}<li>${esc(n.linhas[0].hist)}</li></ul>` : ''}</td></tr>`).join('')}
      </tbody></table></div></div>`;
    ligarNomes(d);
    const us = $('usaSug'); if (us) us.addEventListener('click', () => { $('fCred').value = f.sugestao_credito.code; $('fCred').dispatchEvent(new Event('change')); $('fCred').focus(); });
    $('sForn').addEventListener('click', async () => {
      try { await api(A() + '/regra', { method: 'POST', json: { fornecedor_cod: f.cod, debito: $('fDeb').value.trim(), credito: $('fCred').value.trim(), setor: $('fSetor').value } });
        toast('Contas do fornecedor salvas.'); await abrir(S.sha, true);
        const prox = S.res.fornecedores.find(x => x.revisar && x.cod !== f.cod && !(x.regra.debito && x.regra.credito));
        if (prox) { S.sel = prox.cod; lista(); detalhe(); toast(`Salvo. Próximo sem classificação: ${prox.nome}.`); }
      } catch (e) { toast(e.message, true); }
    });
    d.querySelectorAll('input.exc').forEach(i => i.addEventListener('change', async () => {
      try { await api(A() + '/excecao', { method: 'POST', json: { chave: i.dataset.ch, debito: i.value.trim() } }); toast(i.value.trim() ? 'Débito desta nota salvo.' : 'Nota volta a usar a conta do fornecedor.'); await abrir(S.sha, true); }
      catch (e) { toast(e.message, true); }
    }));
    d.querySelectorAll('select.nset').forEach(sl => sl.addEventListener('change', async () => {
      try { await api(A() + '/excecao', { method: 'POST', json: { chave: sl.dataset.ch, setor: sl.value } }); toast(sl.value ? `Setor ${sl.value} só nesta nota.` : 'Nota volta ao setor padrão.'); await abrir(S.sha, true); }
      catch (e) { toast(e.message, true); }
    }));
        d.querySelectorAll('[data-ver]').forEach(b => b.addEventListener('click', () => { const u = d.querySelector(`[data-l="${CSS.escape(b.dataset.ver)}"]`); u.hidden = !u.hidden; }));
  }

  // ------------------------------------------------------------ importar e gerar
  $('mvFile').addEventListener('change', async ev => {
    const f = ev.target.files[0]; ev.target.value = ''; if (!f) return;
    toast('Lendo o relatório do MV (pode levar alguns segundos)…');
    try { const fd = new FormData(); fd.append('file', f); const r = await api(A() + '/ler', { method: 'POST', body: fd });
      toast(`${plur(r.notas, 'nota lida', 'notas lidas')}${r.revisar ? `, ${r.revisar} a revisar` : ''}.`); S.sha = r.sha; S.cid = S.cid || window.DMF.cid; await boot(); await abrir(r.sha); }
    catch (e) { toast(e.message, true); }
  });
  $('mvArq').addEventListener('change', () => abrir($('mvArq').value));
  $('mvGerar').addEventListener('click', () => {
    const r = S.res, m = r.meses[r.meses.length - 1] || r.fim.slice(0, 7);
    $('mvIni').value = m + '-01'; $('mvFim').value = new Date(Date.UTC(+m.slice(0, 4), +m.slice(5), 0)).toISOString().slice(0, 10);
    $('mvRep').checked = false; $('mvDlgE').hidden = true; $('mvDlg').showModal();
  });
  $('mvDlgF').addEventListener('submit', async ev => {
    if (ev.submitter && ev.submitter.value === 'cancel') return;
    ev.preventDefault();
    const ini = $('mvIni').value, fim = $('mvFim').value;
    if (!ini || !fim || fim < ini) { $('mvDlgE').textContent = 'Informe o período.'; $('mvDlgE').hidden = false; return; }
    try {
      const r = await fetch(A() + '/' + S.sha + `/dominio.csv?inicio=${ini}&fim=${fim}&repetir=${$('mvRep').checked ? 1 : 0}`, { credentials: 'same-origin', cache: 'no-store' });
      if (!r.ok) { const b = await r.json().catch(() => ({})); $('mvDlgE').textContent = b.detail || 'Não foi possível gerar.'; $('mvDlgE').hidden = false; return; }
      const blob = await r.blob(), name = (/filename="([^"]+)"/.exec(r.headers.get('content-disposition') || '') || [])[1] || 'notas.csv';
      const a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = name; document.body.appendChild(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(a.href), 3000);
      $('mvDlg').close();
      const ja = +r.headers.get('x-dmf-ja-exportados');
      toast(`Arquivo CSV gerado: ${plur(r.headers.get('x-dmf-notas'), 'nota', 'notas')}, ${plur(r.headers.get('x-dmf-linhas'), 'linha', 'linhas')}.${ja ? ` ${plur(ja, 'nota que já tinha ido ficou fora', 'notas que já tinham ido ficaram fora')}.` : ''}`);
      await abrir(S.sha, true);
    } catch (e) { $('mvDlgE').textContent = e.message; $('mvDlgE').hidden = false; }
  });

  let m0 = 'sped'; try { m0 = location.hash === '#mv' ? 'mv' : (localStorage.getItem('sv.provisao.modo') || 'sped'); } catch (_) {}
  if (m0 === 'mv') { if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', () => modo('mv')); else modo('mv'); }
})();
