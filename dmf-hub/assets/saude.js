/* Saldovera v3.0.189 — entrada do Saldovera Saúde. Sem empresa no endereço: lista de empresas com o interruptor
   "usa o Saldovera Saúde". Com empresa: os módulos da esfera e o número do mês de Convênios. */
(function () {
  'use strict';
  const $ = id => document.getElementById(id);
  const cid = new URLSearchParams(location.search).get('c') || '', q = id => '?c=' + encodeURIComponent(id);
  const esc = s => String(s == null ? '' : s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const api = id => '/api/v3189/company/' + encodeURIComponent(id);
  const le = u => fetch(u, { credentials: 'same-origin', cache: 'no-store' }).then(r => r.ok ? r.json() : null).catch(() => null);
  let csrf = '';
  const toast = (m, e) => { if (window.SVToast) { window.SVToast(m, e ? 'erro' : 'ok'); return; } const t = $('toast'); if (!t) return; t.textContent = m; t.className = 'toast' + (e ? ' err' : ''); t.setAttribute('role', e ? 'alert' : 'status'); t.hidden = false; t.onclick = () => { t.hidden = true; }; };
  async function define(id, ativa, caixa) {
    try {
      const r = await fetch(api(id) + '/saude', { method: 'POST', credentials: 'same-origin', headers: { 'x-dmf-csrf': csrf, 'content-type': 'application/json' }, body: JSON.stringify({ ativa }) });
      if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || 'Não foi possível gravar.');
      toast(ativa ? 'Esta empresa passa a abrir no Saldovera Saúde.' : 'Esta empresa volta a abrir na contabilidade.');
    } catch (e) { caixa.checked = !ativa; toast(e.message, true); }
  }
  const pronto = le('/api/bootstrap').then(b => { csrf = (b && b.csrf) || ''; });

  if (!cid) {                                   // lista de empresas da esfera
    $('main').hidden = true; $('acoes').hidden = true; $('escolha').hidden = false;
    pronto.then(() => le('/api/v4/companies')).then(async d => {
      const cs = (d && d.companies) || [];
      if (!cs.length) { $('emps').innerHTML = '<li class="muted">Nenhuma empresa cadastrada. Cadastre a empresa na tela de empresas e volte aqui.</li>'; return; }
      const est = await Promise.all(cs.map(c => le(api(c.id) + '/saude')));
      $('emps').innerHTML = cs.map((c, i) => `<li><label><input type="checkbox" data-id="${esc(c.id)}"${est[i] && est[i].ativa ? ' checked' : ''}> <span>${esc(c.name)}</span></label>
        <a class="btn ghost small" href="/saude${q(c.id)}">Abrir</a></li>`).join('');
      $('emps').querySelectorAll('input').forEach(x => { x.onchange = () => define(x.dataset.id, x.checked, x); });
    });
    return;
  }
  $('mConv').href = '/convenios' + q(cid);
  [['mGlo', '/saude/glosas'], ['mRet', '/saude/retorno'], ['mCx', '/saude/caixa'], ['mRel', '/saude/relatorio']].forEach(([i, u]) => { $(i).href = u + q(cid); });
  $('lContab').href = '/empresa' + q(cid);
  pronto.then(() => le(api(cid) + '/saude')).then(j => { $('chave').checked = !!(j && j.ativa); });
  $('chave').onchange = () => define(cid, $('chave').checked, $('chave'));
  const h = new Date(), m = h.getFullYear() + '-' + String(h.getMonth() + 1).padStart(2, '0'), fim = new Date(h.getFullYear(), h.getMonth() + 1, 0).getDate();
  const br = v => { const s = String(v || '0.00'), [i, d = '00'] = s.replace('-', '').split('.');
    return 'R$ ' + i.replace(/\B(?=(\d{3})+(?!\d))/g, '.') + ',' + (d + '00').slice(0, 2); };
  le(`${api(cid)}/convenios?inicio=${m}-01&fim=${m}-${String(fim).padStart(2, '0')}`).then(p => {
    if (!p || !p.totais || !p.totais.demonstrativos) return;
    const n = $('nConv'); n.querySelector('b').textContent = br(p.totais.em_aberto); n.hidden = false;
  });
  const mostra = (id, v) => { if (v == null) return; const n = $(id); n.querySelector('b').textContent = (String(v).startsWith('-') ? '−' : '') + br(String(v).replace('-', '')); n.hidden = false; };
  const v3190 = r => '/api/v3190/company/' + encodeURIComponent(cid) + '/' + r;
  le(v3190(`glosas?inicio=${m}-01&fim=${m}-${String(fim).padStart(2, '0')}`)).then(p => { if (p && p.totais && p.totais.demonstrativos) mostra('nGlo', p.totais.glosa); });
  le(v3190('retorno')).then(p => { if (p && p.totais && (p.totais.enviados || p.analisados_sem_pagamento.length)) mostra('nRet', p.totais.em_aberto); });
  le(v3190('caixa')).then(p => { if (p && p.menor) mostra('nCx', p.menor.saldo); });
})();
