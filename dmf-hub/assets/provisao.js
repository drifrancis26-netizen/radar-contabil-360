/* Saldovera v3.0.27 — Provisões do SPED Fiscal: notas de entrada → débito na conta do CFOP × crédito no fornecedor. */
(function () {
  'use strict';
  const $ = id => document.getElementById(id);
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const enc = encodeURIComponent;
  const S = { csrf: '', cid: '', sha: '', base: null, res: null };
  const brData = iso => iso ? iso.split('-').reverse().join('/') : '';
  const cnpjFmt = c => String(c || '').replace(/^(\d{2})(\d{3})(\d{3})(\d{4})(\d{2})$/, '$1.$2.$3/$4-$5');
  let tt; const toast = (m, e) => { const t = $('toast'); t.textContent = m; t.className = 'toast' + (e ? ' err' : ''); t.hidden = false; clearTimeout(tt); tt = setTimeout(() => { t.hidden = true; }, e ? 9000 : 4000); };
  async function api(path, opts = {}) {
    const headers = { ...(opts.headers || {}) };
    if (opts.method && opts.method !== 'GET') headers['x-dmf-csrf'] = S.csrf;
    if (opts.json !== undefined) { headers['content-type'] = 'application/json'; opts = { ...opts, body: JSON.stringify(opts.json) }; }
    const r = await fetch(path, { credentials: 'same-origin', cache: 'no-store', ...opts, headers });
    const b = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(typeof b.detail === 'string' ? b.detail : 'Não foi possível concluir a operação');
    return b;
  }
  const A = () => '/api/v22/company/' + enc(S.cid) + '/sped-provisao';
  const nomeConta = code => { const c = (S.base?.contas || []).find(x => x.code === code); return c ? c.description : ''; };

  async function boot() {
    S.csrf = (await fetch('/api/bootstrap', { credentials: 'same-origin', cache: 'no-store' }).then(r => r.json())).csrf;
    if (window.DMF) window.DMF.token = S.csrf;
    S.cid = window.DMF && window.DMF.cid; if (!S.cid) return;
    await carregarBase();
    if (S.base.arquivos.length) await abrir(S.base.arquivos[0].sha);
  }

  async function carregarBase() {
    S.base = await api(A());
    $('contas').innerHTML = S.base.contas.map(c => `<option value="${esc(c.code)}">${esc(c.code)} · ${esc(c.class_code)} · ${esc(c.description)}</option>`).join('');
    $('selArq').innerHTML = S.base.arquivos.map(a => `<option value="${a.sha}">${esc(brData(a.inicio))} a ${esc(brData(a.fim))} · ${a.notas} notas · R$ ${esc(a.total)}</option>`).join('');
    $('selArq').hidden = !S.base.arquivos.length;
    const c = S.base.cfg;
    $('cForn').value = c.conta_fornecedor || ''; $('cData').value = c.data || 'entrada'; $('cSep').checked = !!c.separar_impostos;
    $('cIcms').value = c.conta_icms || ''; $('cIpi').value = c.conta_ipi || ''; sepVis();
  }
  function sepVis() { document.querySelectorAll('.sep,.imp').forEach(e => { e.hidden = !$('cSep').checked; }); }

  async function abrir(sha) {
    S.sha = sha; $('selArq').value = sha;
    S.res = await api(A() + '/' + sha);
    $('vazio').hidden = true; $('corpo').hidden = false; $('btnXlsx').hidden = false; $('btnTxt').hidden = false;
    $('btnXlsx').href = A() + '/' + sha + '/conferencia.xlsx';
    const r = S.res;
    $('cab').innerHTML = `<h2>${esc(r.empresa)} <span class="muted">${esc(cnpjFmt(r.cnpj))}</span></h2>
      <div class="kpis"><div><b>${brData(r.inicio)} a ${brData(r.fim)}</b><span>Período do SPED</span></div>
      <div><b>${r.notas}</b><span>Notas de entrada</span></div><div><b>R$ ${esc(r.total)}</b><span>Total das entradas</span></div>
      <div><b>${r.saidas}</b><span>Saídas (não provisionadas)</span></div><div><b>${r.fora.length}</b><span>Canceladas/denegadas fora</span></div></div>`;
    tabelaCfop(); tabelaForn(); await previa();
  }

  function tabelaCfop() {
    const linhas = S.res.cfops.map(c => {
      const rg = c.regra || {}; const acao = rg.acao || '';
      return `<tr data-cfop="${c.cfop}"><td><b>${c.cfop}</b></td><td class="n">${c.notas}</td><td class="n">${esc(c.valor)}</td>
        <td class="sug">${esc(c.sugestao.texto)}</td>
        <td><select class="acao"><option value="">— escolha —</option><option value="provisionar"${acao === 'provisionar' ? ' selected' : ''}>Provisionar</option><option value="ignorar"${acao === 'ignorar' ? ' selected' : ''}>Não lançar</option></select></td>
        <td><input class="deb" list="contas" value="${esc(rg.debito || '')}" placeholder="Conta débito"><div class="sug nm">${esc(nomeConta(rg.debito))}</div></td>
        <td><input class="cred" list="contas" value="${esc(rg.credito || '')}" placeholder="Fornecedores"><div class="sug nm">${esc(nomeConta(rg.credito))}</div></td>
        <td class="imp"><label class="chk"><input type="checkbox" class="ricms"${rg.recupera_icms ? ' checked' : ''}> ICMS ${esc(c.icms)}</label>
          <label class="chk"><input type="checkbox" class="ripi"${rg.recupera_ipi ? ' checked' : ''}> IPI ${esc(c.ipi)}</label></td></tr>`;
    }).join('');
    $('tCfop').innerHTML = `<thead><tr><th>CFOP</th><th class="n">Itens</th><th class="n">Valor</th><th>Sugestão</th><th>Ação</th><th>Débito</th><th>Crédito</th><th class="imp">Recuperar</th></tr></thead><tbody>${linhas}</tbody>`;
    $('tCfop').querySelectorAll('input.deb,input.cred').forEach(i => i.addEventListener('change', () => { i.nextElementSibling.textContent = nomeConta(i.value.trim()) || (i.value ? 'conta não encontrada no plano' : ''); }));
    sepVis();
  }

  function tabelaForn() {
    const mapa = S.base.cfg.fornecedores || {};
    $('tForn').innerHTML = `<table class="tbl"><thead><tr><th>Fornecedor</th><th>CNPJ/CPF</th><th class="n">Notas</th><th class="n">Valor</th><th>Conta</th></tr></thead><tbody>` +
      S.res.fornecedores.map(f => `<tr><td>${esc(f.nome)}</td><td>${esc(cnpjFmt(f.cnpj))}</td><td class="n">${f.notas}</td><td class="n">${esc(f.valor)}</td>
        <td><input class="fcta" data-cnpj="${esc(f.cnpj)}" list="contas" value="${esc(mapa[f.cnpj] || '')}"></td></tr>`).join('') + '</tbody></table>';
  }

  async function salvar() {
    const regras = {};
    $('tCfop').querySelectorAll('tbody tr').forEach(tr => {
      const acao = tr.querySelector('.acao').value;
      regras[tr.dataset.cfop] = acao ? { acao, debito: tr.querySelector('.deb').value.trim(), credito: tr.querySelector('.cred').value.trim(),
        recupera_icms: tr.querySelector('.ricms').checked, recupera_ipi: tr.querySelector('.ripi').checked } : null;
    });
    const fornecedores = {};
    document.querySelectorAll('.fcta').forEach(i => { if (i.value.trim()) fornecedores[i.dataset.cnpj] = i.value.trim(); });
    const cfg = { conta_fornecedor: $('cForn').value.trim(), data: $('cData').value, separar_impostos: $('cSep').checked,
      conta_icms: $('cIcms').value.trim(), conta_ipi: $('cIpi').value.trim(), fornecedores };
    try {
      const r = await api(A() + '/regras', { method: 'POST', json: { regras, cfg } });
      S.base.regras = r.regras; S.base.cfg = r.cfg; $('salvo').textContent = 'Salvo.';
      S.res = await api(A() + '/' + S.sha); await previa();
    } catch (e) { toast(e.message, true); }
  }

  async function previa() {
    const p = await api(A() + '/' + S.sha + '/previa');
    const t = p.totais;
    const pend = p.pendencias.length ? `<div class="pend"><b>Pendências (o TXT só sai sem pendências):</b><ul>${p.pendencias.map(x => `<li>${esc(x)}</li>`).join('')}</ul></div>` : '';
    const linhas = p.lancamentos.slice(0, 200).map(l => `<tr><td>${brData(l.date)}</td><td>${esc(l.debit)} <span class="sug">${esc(l.debit_name)}</span></td>
      <td>${esc(l.credit)} <span class="sug">${esc(l.credit_name)}</span></td><td class="n">${esc(l.value)}</td><td>${esc(l.history)}</td></tr>`).join('');
    $('previa').innerHTML = `<h2>Prévia das provisões</h2>
      <div class="kpis"><div><b>R$ ${esc(t.notas)}</b><span>Notas (soma dos CFOPs)</span></div><div><b>R$ ${esc(t.ignorado)}</b><span>Não lançado</span></div>
      <div><b>R$ ${esc(t.provisionado)}</b><span>Provisionado · ${p.quantidade} lançamentos</span></div>
      <div><b class="${p.confere ? 'ok' : 'no'}">${p.confere ? 'Confere' : 'Não confere'}</b><span>Provisionado + não lançado = notas</span></div></div>${pend}
      ${linhas ? `<div class="tbl-wrap"><table class="tbl"><thead><tr><th>Data</th><th>Débito</th><th>Crédito</th><th class="n">Valor</th><th>Histórico</th></tr></thead><tbody>${linhas}</tbody></table></div>
      ${p.quantidade > 200 ? `<p class="muted">Mostrando 200 de ${p.quantidade}; todos estão no Excel de conferência.</p>` : ''}` : ''}`;
    $('btnTxt').disabled = !p.confere;
  }

  async function gerarTxt() {
    try {
      const r = await fetch(A() + '/' + S.sha + '/dominio.txt', { credentials: 'same-origin', cache: 'no-store' });
      if (!r.ok) { const b = await r.json().catch(() => ({})); throw new Error(b.detail || 'Não foi possível gerar o arquivo'); }
      const blob = await r.blob(); const a = document.createElement('a');
      a.href = URL.createObjectURL(blob); a.download = (r.headers.get('content-disposition') || '').match(/filename="([^"]+)"/)?.[1] || 'provisoes_dominio.txt';
      document.body.appendChild(a); a.click(); a.remove();
      toast(`Arquivo gerado com ${r.headers.get('x-dmf-lancamentos') || ''} lançamentos.`);
    } catch (e) { toast(e.message, true); }
  }

  $('fSped').addEventListener('change', async ev => {
    const f = ev.target.files[0]; ev.target.value = ''; if (!f) return;
    if (/\.rec$/i.test(f.name)) { toast('Este é o recibo de transmissão (.REC). Importe o arquivo .txt do SPED.', true); return; }
    const fd = new FormData(); fd.append('file', f);
    try {
      toast('Lendo e conferindo o SPED…');
      const r = await api(A() + '/ler', { method: 'POST', body: fd });
      await carregarBase(); await abrir(r.hash); toast(`SPED conferido: ${r.notas} notas de entrada.`);
    } catch (e) { toast(e.message, true); }
  });
  $('selArq').addEventListener('change', () => abrir($('selArq').value));
  $('cSep').addEventListener('change', sepVis);
  $('btnSalvar').addEventListener('click', salvar);
  $('btnTxt').addEventListener('click', gerarTxt);
  boot().catch(e => toast(e.message, true));
})();
