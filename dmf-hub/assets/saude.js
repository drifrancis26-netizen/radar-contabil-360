/* Saldovera v3.0.189 — entrada do Saldovera Saúde: leva aos módulos da esfera e mostra o número do mês de Convênios. */
(function () {
  'use strict';
  const cid = new URLSearchParams(location.search).get('c') || '', q = cid ? '?c=' + encodeURIComponent(cid) : '';
  document.getElementById('mConv').href = '/convenios' + q;
  document.getElementById('lContab').href = '/empresa' + q;
  if (!cid) return;
  const h = new Date(), m = h.getFullYear() + '-' + String(h.getMonth() + 1).padStart(2, '0'), fim = new Date(h.getFullYear(), h.getMonth() + 1, 0).getDate();
  const br = v => { const s = String(v || '0.00'), [i, d = '00'] = s.replace('-', '').split('.');
    return 'R$ ' + i.replace(/\B(?=(\d{3})+(?!\d))/g, '.') + ',' + (d + '00').slice(0, 2); };
  fetch(`/api/v3189/company/${encodeURIComponent(cid)}/convenios?inicio=${m}-01&fim=${m}-${String(fim).padStart(2, '0')}`, { credentials: 'same-origin', cache: 'no-store' })
    .then(r => r.ok ? r.json() : null).then(p => {
      if (!p || !p.totais || !p.totais.demonstrativos) return;
      const n = document.getElementById('nConv'); n.querySelector('b').textContent = br(p.totais.em_aberto); n.hidden = false;
    }).catch(() => {});
})();
