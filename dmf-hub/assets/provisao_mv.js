/* Saldovera v3.0.57: a mesma tela trabalha com o relatório do MV (só mercadorias, se quiser) ou com os XML (NFS-e, CT-e, NF-e).
   Saldovera v3.0.53 — Provisões › Notas de entrada (MV). Fornecedores à esquerda; ao clicar, as contas do fornecedor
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
  let XML = false;   // v3.0.57: muda com o botão (relatório do MV ou XML)
  const A = () => '/api/v22/company/' + enc(S.cid) + '/notas-mv';
  const X = () => '/api/v22/company/' + enc(S.cid) + '/notas-xml';
  const AJ = { CSRF: 'a diferença é CSRF retida', IRRF: 'a diferença é IRRF retido', ISS: 'a diferença é ISS retido', INSS: 'a diferença é INSS retido' };
  const nomeConta = c => { if (!c) return ''; const x = S.contas.find(k => k.code === c); return x ? x.description : '⚠ conta não encontrada no plano'; };
  const campo = (id, rot, val, dica) => `<label class="fld">${rot}<input id="${id}" data-conta value="${esc(val || '')}" placeholder="Código ou nome" data-conta><span class="nm">${esc(nomeConta(val) || dica || '')}</span></label>`;
  const ligarNomes = root => root.querySelectorAll('input[data-conta]').forEach(i => i.addEventListener('change', () => { const n = i.parentElement.querySelector('.nm'); if (n) n.textContent = nomeConta(i.value.trim()); }));
  const setorOpts = (lst, val, vazio) => `<option value="">${esc(vazio)}</option>` + (lst || []).map(x => `<option value="${esc(x.code)}"${x.code === val ? ' selected' : ''}>${esc(x.code)} · ${esc(x.nome)}</option>`).join('')
    + (val && !(lst || []).some(x => x.code === val) ? `<option value="${esc(val)}" selected>${esc(val)}</option>` : '') + '<option value="__novo">+ Incluir setor…</option>';
  // v3.0.59: setor (centro de custo) que não está na lista: código como na Domínio + nome; fica guardado para a empresa
  function novoSetor(sl, antes) {
    let d = $('setDlg');
    if (!d) {
      d = document.createElement('dialog'); d.id = 'setDlg'; d.className = 'dialog';
      d.innerHTML = `<form method="dialog" id="setF"><h2>Incluir setor (centro de custo)</h2><p class="small muted">Use o mesmo código do centro de custo na Domínio. O setor fica na lista desta empresa.</p>
        <div class="exp-datas"><label>Código <input id="setC" inputmode="numeric" maxlength="9" required></label><label>Nome <input id="setN" maxlength="60" required></label></div>
        <p id="setE" class="err small" hidden></p><div class="dialog-actions"><button value="cancel" class="btn ghost" formnovalidate>Cancelar</button><button value="ok" class="btn primary">Incluir setor</button></div></form>`;
      document.body.appendChild(d);
    }
    $('setC').value = $('setN').value = ''; $('setE').hidden = true;
    $('setF').onsubmit = async ev => {
      if (ev.submitter && ev.submitter.value === 'cancel') return;
      ev.preventDefault();
      try { const r = await api('/api/v22/company/' + enc(S.cid) + '/notas-setores', { method: 'POST', json: { code: $('setC').value.trim(), nome: $('setN').value } });
        d.close('ok'); const o = document.createElement('option'); o.value = r.setor.code; o.textContent = `${r.setor.code} · ${r.setor.nome}`;
        sl.insertBefore(o, sl.querySelector('option[value="__novo"]')); sl.value = r.setor.code; sl.dispatchEvent(new Event('change', { bubbles: true }));
      } catch (e) { $('setE').textContent = e.message; $('setE').hidden = false; }
    };
    d.onclose = () => { if (d.returnValue !== 'ok') sl.value = antes; };
    d.showModal(); setTimeout(() => $('setC').focus(), 30);
  }
  document.addEventListener('focusin', e => { if (e.target.matches && e.target.matches('#fSetor, select.nset')) e.target.dataset.antes = e.target.value; });
  document.addEventListener('change', e => { const t = e.target; if (t.matches && t.matches('#fSetor, select.nset') && t.value === '__novo') { e.stopImmediatePropagation(); novoSetor(t, t.dataset.antes || ''); } }, true);
  const IMP = { CSRF: 'CSRF retida a recolher (PIS, COFINS e CSLL)', IRRF: 'IRRF retido a recolher', ISS: 'ISS retido a recolher', INSS: 'INSS retido a recolher', OUTROS: 'Outras retenções' };

  // v3.0.56: o que fazer com a nota que o XML não fecha (só por escolha do usuário; nada é presumido)
  function ajSel(n) {
    if (n.cancelada) return '';
    if (n.ignorada && !n.ajuste) return `<select class="naj" data-ch="${esc(n.chave)}" aria-label="Ajuste desta nota"><option value="">Fora da provisão</option><option value="incluir">incluir mesmo assim</option></select>`;
    const op = [['', n.ignorada ? 'Voltar para a provisão' : (n.ajuste ? 'Desfazer a escolha' : 'O que fazer com esta nota?')]];
    if (n.ajustavel === 'falta') Object.entries(AJ).forEach(([k, v]) => op.push([k, v]));
    if (n.ajustavel === 'negativo') op.push(['manter_retencao', 'manter as retenções do XML (fornecedor recebe bruto − retenções)'], ['sem_retencao', 'sem retenção (fornecedor recebe o líquido do XML)']);
    if (!n.ignorada) op.push(['ignorar', 'deixar fora da provisão']);
    if (op.length < 2 && !n.ajuste) return '';
    return `<select class="naj" data-ch="${esc(n.chave)}" aria-label="Ajuste desta nota">${op.map(([k, v]) => `<option value="${k}"${k === (n.ajuste || '') ? ' selected' : ''}>${esc(v)}</option>`).join('')}</select>`;
  }

  // ------------------------------------------------------------ modo (SPED x MV)
  function modo(m) {
    document.querySelectorAll('#pvModo button').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.v === m)));
    const mv = m === 'mv' || m === 'xml';
    document.body.classList.toggle('modo-mv', mv);
    $('mvArea').hidden = !mv;
    try { localStorage.setItem('sv.provisao.modo', m); } catch (_) {}
    if (!mv) return;
    XML = m === 'xml'; rotulos();
    S.sel = ''; S.sha = ''; S.res = null; $('mvDet').innerHTML = ''; $('mvLista').innerHTML = '';
    boot().catch(e => toast(e.message, true));
  }
  $('pvModo').addEventListener('click', ev => { const b = ev.target.closest('button'); if (b) modo(b.dataset.v); });

  async function boot() {
    S.csrf = (await fetch('/api/bootstrap', { credentials: 'same-origin', cache: 'no-store' }).then(r => r.json())).csrf;
    if (window.DMF) window.DMF.token = S.csrf;
    S.cid = window.DMF && window.DMF.cid; if (!S.cid) return;
    try { S.contas = (await api('/api/v22/company/' + enc(S.cid) + '/sped-provisao')).contas || []; } catch (_) { S.contas = []; }
    if (!$('contas').options.length) $('contas').innerHTML = S.contas.map(c => `<option value="${esc(c.code)}">${esc(c.class_code)} · ${esc(c.description)}</option>`).join('');
    if (XML) { await abrir(''); return; }
    const l = await api(A());
    $('mvArq').innerHTML = l.arquivos.map(a => `<option value="${a.sha}">${esc(brData(a.inicio))} a ${esc(brData(a.fim))} · ${esc(a.nome)} · ${a.notas} notas</option>`).join('');
    $('mvArq').hidden = !l.arquivos.length;
    if (l.arquivos.length) await abrir(l.arquivos[0].sha);
    else { $('mvVazio').hidden = false; $('mvKpis').hidden = $('mvWork').hidden = $('mvGerar').hidden = $('mvDel').hidden = true; }
  }

  async function abrir(sha, manterSel) {
    S.sha = sha; if (!XML) $('mvArq').value = sha;
    S.res = await api(XML ? X() : A() + '/' + sha);
    if (XML) { $('mvData').value = S.res.data || 'emissao'; $('mvData').hidden = !S.res.notas; }
    if (XML && !S.res.notas) { $('mvVazio').hidden = false; $('mvKpis').hidden = $('mvWork').hidden = $('mvGerar').hidden = $('mvDel').hidden = true; return; }
    $('mvVazio').hidden = true; $('mvDel').hidden = false; $('mvKpis').hidden = $('mvWork').hidden = $('mvGerar').hidden = false;
    const fs = S.res.fornecedores;
    if (!manterSel || !(S.sel === 'imp' || fs.some(f => f.cod === S.sel))) S.sel = S.res.impostos_tipos.some(t => !S.res.impostos[t]) ? 'imp' : (fs.find(f => f.revisar) || fs[0] || {}).cod || '';
    kpis(); lista(); await detalhe();
  }

  function kpis() {
    const r = S.res;
    $('mvKpis').innerHTML = `<div class="kpi emp"><b>${esc(r.empresa)}</b><span>${XML && r.data === 'competencia' ? 'competência' : 'emissão'} de ${brData(r.inicio)} a ${brData(r.fim)}</span></div>
      <div class="kpi"><b>${r.notas}</b><span>${XML ? esc(Object.entries(r.modelos || {}).map(([m, q]) => q + ' ' + m).join(' · ') || 'notas') + (r.canceladas ? ` · ${r.canceladas} canceladas` : '') + (r.ignoradas - (r.canceladas || 0) ? ` · ${r.ignoradas - (r.canceladas || 0)} fora` : '') : 'notas'}</span></div><div class="kpi"><b>${r.prontas}</b><span>prontas para a Domínio</span></div>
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
    S.det = await api(XML ? X() + '/fornecedor/' + enc(S.sel) : A() + '/' + S.sha + '/fornecedor/' + enc(S.sel));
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
    d.innerHTML = `<div class="card"><h2>${esc(f.nome)}</h2><p class="sub">${XML ? 'CNPJ ' + esc(f.cod.replace(/^(\d{2})(\d{3})(\d{3})(\d{4})(\d{2})$/, '$1.$2.$3/$4-$5')) + ' · classificação guardada pelo CNPJ' : `Código ${esc(f.cod)} no MV · natureza no MV: ${esc(f.natureza_mv.join(' / ') || '—')} (só informativo: a conta do MV não é usada)`}</p>
      <div class="form">${campo('fDeb', 'Conta de débito (despesa, estoque, imobilizado…)', rg.debito, 'Vale para todas as notas deste fornecedor')}
        ${campo('fCred', 'Conta do fornecedor na Domínio (crédito)', rg.credito, 'Crédito pelo valor líquido')}
        <label class="fld">Setor (centro de custo)<select id="fSetor">${setorOpts(f.setores, rg.setor, XML ? 'Sem setor padrão' : 'Do MV: cada nota com o seu setor')}</select><span class="nm">Escolha um setor para levar todas as notas deste fornecedor para ele.</span></label></div>
      ${f.sugestao_credito && f.sugestao_credito.code !== rg.credito ? `<p class="aviso">A natureza do MV tem o mesmo código de uma conta do plano: <b>${esc(f.sugestao_credito.code)} · ${esc(f.sugestao_credito.description)}</b>. <button type="button" class="lnk" id="usaSug">Usar como conta do fornecedor</button></p>` : ''}
      <div class="bar"><button type="button" class="btn primary" id="sForn">Salvar para este fornecedor</button><span class="muted">Guardado: ${XML ? 'nas próximas importações de XML' : 'nos próximos relatórios'}, as notas deste fornecedor já vêm classificadas.</span></div></div>
      <div class="card"><h3>Notas <span class="muted">${ok} de ${f.notas.length} prontas</span></h3>
      <div class="tbl-wrap"><table class="tbl"><thead><tr><th>${XML ? 'Data' : 'Emissão'}</th><th>NF</th><th>Setor (centro de custo)</th><th class="n">Total</th><th class="n">Líquido</th><th>Retenções</th><th>Débito só desta nota</th><th>Situação</th></tr></thead><tbody>
      ${f.notas.map(n => `<tr class="${n.excecao ? 'exc' : ''}"><td>${brData(n.emissao)}</td><td>${esc(n.numero)}<span class="s">${XML ? esc(n.lancamento) + (n.competencia ? ' · compet. ' + esc(brData(n.competencia)) : '') : `${esc(n.tipo)}${n.devolucao ? ' · invertida' : ''} · lanç. ${esc(n.lancamento)}`}</span></td>
        <td><select class="nset" data-ch="${esc(n.chave)}" aria-label="Setor desta nota">${setorOpts(f.setores, n.setor_escolhido, rg.setor ? 'Do fornecedor: ' + rg.setor : (XML ? (n.rateio[0] && n.rateio[0].setor ? 'Sugerido (MV): ' + n.rateio[0].setor : 'Escolha o setor') : 'Do MV'))}</select>
          ${XML ? '' : `<span class="s">MV: ${n.rateio.map(r => `${esc(r.setor || '—')} ${esc(r.setor_nome)}${n.rateio.length > 1 ? ' · ' + esc(r.valor) : ''}`).join(' / ')}</span>`}</td>
        <td class="n">${esc(n.total)}</td><td class="n">${esc(n.liquido)}</td><td>${n.impostos.map(i => `${esc(i.tipo)} ${esc(i.valor)}`).join('<br>') || '—'}</td>
        <td><input class="exc" data-conta data-ch="${esc(n.chave)}" value="${esc(n.excecao)}" placeholder="${esc(rg.debito || '')}" aria-label="Débito só desta nota"></td>
        <td>${n.linhas.length ? `<span class="ok">Pronta</span>${n.exportada ? '<span class="s">já foi para a Domínio</span>' : ''}` : `<span class="no">${esc(n.motivo)}</span>`}
          ${(n.avisos || []).map(a => `<span class="s">${esc(a)}</span>`).join('')}
          ${XML ? ajSel(n) : ''}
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
    d.querySelectorAll('select.naj').forEach(sl => sl.addEventListener('change', async () => {
      try { await api(X() + '/ajuste', { method: 'POST', json: { chave: sl.dataset.ch, ajuste: sl.value } }); toast(sl.value ? 'Escolha guardada para esta nota.' : 'Nota volta como veio no XML.'); await abrir(S.sha, true); }
      catch (e) { toast(e.message, true); }
    }));
    d.querySelectorAll('[data-ver]').forEach(b => b.addEventListener('click', () => { const u = d.querySelector(`[data-l="${CSS.escape(b.dataset.ver)}"]`); u.hidden = !u.hidden; }));
  }

  // ------------------------------------------------------------ importar e gerar
  $('mvFile').addEventListener('change', async ev => {
    if (XML) {
      const fs = [...ev.target.files]; ev.target.value = ''; if (!fs.length) return;
      toast('Lendo os XML…'); const t = { novas: 0, repetidas: 0, nao_tomadora: 0, erros: [] };
      try {
        for (const f of fs) { const fd = new FormData(); fd.append('file', f); const r = await api(X() + '/ler', { method: 'POST', body: fd });
          t.novas += r.novas; t.repetidas += r.repetidas; t.nao_tomadora += r.nao_tomadora; t.erros.push(...r.erros.filter(e => !/não é a tomadora/.test(e.erro))); }
        toast(`${plur(t.novas, 'nota nova', 'notas novas')}${t.repetidas ? `, ${t.repetidas} já estavam no Saldovera` : ''}${t.nao_tomadora ? `, ${t.nao_tomadora} de outro tomador (fora)` : ''}${t.erros.length ? `, ${plur(t.erros.length, 'arquivo não lido', 'arquivos não lidos')}: ${t.erros[0].arquivo} ${t.erros[0].erro}` : ''}.`, !!t.erros.length);
        S.cid = S.cid || window.DMF.cid; await abrir('', true);
      } catch (e) { toast(e.message, true); }
      return;
    }
    const f = ev.target.files[0]; ev.target.value = ''; if (!f) return;
    toast('Lendo o relatório do MV (pode levar alguns segundos)…');
    try { const fd = new FormData(); fd.append('file', f); const r = await api(A() + '/ler?so_nfe=' + ($('mvSoNfe').checked ? 1 : 0), { method: 'POST', body: fd });
      toast(`${plur(r.notas, 'nota lida', 'notas lidas')}${r.servico_fora ? ` (${plur(r.servico_fora, 'nota de serviço ficou fora', 'notas de serviço ficaram fora')}: vêm pelo XML)` : ''}${r.revisar ? `, ${r.revisar} a revisar` : ''}.`); S.sha = r.sha; S.cid = S.cid || window.DMF.cid; await boot(); await abrir(r.sha); }
    catch (e) { toast(e.message, true); }
  });
  $('mvArq').addEventListener('change', () => abrir($('mvArq').value));
  $('mvData').addEventListener('change', async () => {
    try { await api(X() + '/data', { method: 'POST', json: { data: $('mvData').value } }); toast($('mvData').value === 'competencia' ? 'Lançamentos pela data de competência.' : 'Lançamentos pela data de emissão.'); await abrir('', true); }
    catch (e) { toast(e.message, true); }
  });
  const vazioMv = $('mvVazio').innerHTML;
  function rotulos() {
    $('mvFile').accept = XML ? '.zip,.xml' : '.pdf'; $('mvFile').multiple = XML;
    $('mvFileL').firstChild.textContent = XML ? 'Importar XML (.zip ou .xml)' : 'Importar relatório do MV (.pdf)';
    $('mvSoNfeL').hidden = XML; $('mvSoNfeL').style.display = XML ? 'none' : ''; $('mvArq').hidden = true; $('mvData').hidden = true;
    $('mvGerar').textContent = 'Gerar TXT da Domínio'; $('mvDlgOk').textContent = 'Gerar TXT';
    $('mvVazio').innerHTML = XML ? $('mvVazioXml').innerHTML : vazioMv;
    $('mvVazio').hidden = false; $('mvKpis').hidden = $('mvWork').hidden = $('mvGerar').hidden = $('mvDel').hidden = true;
  }
  // v3.0.60: excluir o que foi importado para importar de novo (classificações e o controle do que já foi para a Domínio ficam)
  $('mvDel').addEventListener('click', () => {
    let d = $('delDlg');
    if (!d) { d = document.createElement('dialog'); d.id = 'delDlg'; d.className = 'dialog'; document.body.appendChild(d); }
    const r = S.res, arq = !XML && $('mvArq').selectedOptions[0];
    d.innerHTML = `<form method="dialog" id="delF"><h2>Excluir importação</h2>
      ${XML ? `<label class="fld">Notas com emissão em<select id="delMes">${(r.meses || []).map(m => `<option value="${m}">${m.slice(5)}/${m.slice(0, 4)}</option>`).join('')}<option value="tudo">todos os meses</option></select></label>`
        : `<p>Relatório: <b>${esc(arq ? arq.textContent : '')}</b></p>`}
      <p class="small muted">Ficam guardados: a classificação dos fornecedores, os setores, as contas das retenções, as escolhas feitas nas notas e o controle do que já foi para a Domínio
        (nota reimportada que já foi não sai de novo no TXT, a menos que marque "gerar de novo").</p>
      <p id="delE" class="err small" hidden></p>
      <div class="dialog-actions"><button value="cancel" class="btn ghost" formnovalidate>Cancelar</button><button value="ok" class="btn danger">Excluir</button></div></form>`;
    $('delF').onsubmit = async ev => {
      if (ev.submitter && ev.submitter.value === 'cancel') return;
      ev.preventDefault();
      try {
        if (XML) { const x = await api(X() + '/excluir', { method: 'POST', json: { mes: $('delMes').value } }); toast(`${plur(x.excluidas, 'nota excluída', 'notas excluídas')}. Pode importar de novo.`); }
        else { await api(A() + '/' + S.sha, { method: 'DELETE' }); toast('Relatório excluído. Pode importar de novo.'); }
        d.close(); S.sel = ''; S.sha = ''; await boot();
      } catch (e) { $('delE').textContent = e.message; $('delE').hidden = false; }
    };
    d.showModal();
  });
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
      const r = await fetch((XML ? X() + '/dominio.txt?' : A() + '/' + S.sha + '/dominio.csv?') + `inicio=${ini}&fim=${fim}&repetir=${$('mvRep').checked ? 1 : 0}`, { credentials: 'same-origin', cache: 'no-store' });
      if (!r.ok) { const b = await r.json().catch(() => ({})); $('mvDlgE').textContent = b.detail || 'Não foi possível gerar.'; $('mvDlgE').hidden = false; return; }
      const blob = await r.blob(), name = (/filename="([^"]+)"/.exec(r.headers.get('content-disposition') || '') || [])[1] || 'notas.csv';
      const a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = name; document.body.appendChild(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(a.href), 3000);
      $('mvDlg').close();
      const ja = +r.headers.get('x-dmf-ja-exportados');
      toast(`Arquivo TXT da Domínio gerado: ${plur(r.headers.get('x-dmf-notas'), 'nota', 'notas')}, ${plur(r.headers.get('x-dmf-linhas'), 'linha', 'linhas')}.${ja ? ` ${plur(ja, 'nota que já tinha ido ficou fora', 'notas que já tinham ido ficaram fora')}.` : ''}`);
      await abrir(S.sha, true);
    } catch (e) { $('mvDlgE').textContent = e.message; $('mvDlgE').hidden = false; }
  });

  // v3.0.56: geração pelo relatório do MV desativada (a provisão será pelo XML). Regras e classificações ficam guardadas.
  let m0 = 'sped'; try { m0 = ['#mv', '#xml'].includes(location.hash) ? location.hash.slice(1) : (localStorage.getItem('sv.provisao.modo') || 'sped'); } catch (_) {}
  if (m0 === 'mv' || m0 === 'xml') { if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', () => modo(m0)); else modo(m0); }
})();
