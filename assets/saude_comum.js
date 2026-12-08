/* Saldovera v3.0.190 — utilidades comuns das telas do Saldovera Saúde. Nada é lançado, baixado, cobrado nem pago. */
(function () {
  'use strict';
  const $ = id => document.getElementById(id);
  const cid = new URLSearchParams(location.search).get('c') || '';
  const esc = s => String(s == null ? '' : s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  // os valores chegam como texto com duas casas ("1234.56"); formata sem conta em ponto flutuante
  const br = v => { if (v == null || v === '') return '—'; const s = String(v), neg = s.startsWith('-'), [i, d = '00'] = s.replace('-', '').split('.');
    return (neg ? '−' : '') + 'R$ ' + i.replace(/\B(?=(\d{3})+(?!\d))/g, '.') + ',' + (d + '00').slice(0, 2); };
  const pct = v => v == null ? '—' : String(v).replace('.', ',') + '%';
  const zero = v => !v || /^-?0+(\.0+)?$/.test(String(v));
  const neg = v => String(v || '').startsWith('-') && !zero(v);
  const dBr = d => d ? String(d).slice(0, 10).split('-').reverse().join('/') : '';
  const mesBr = m => { const n = ['jan', 'fev', 'mar', 'abr', 'mai', 'jun', 'jul', 'ago', 'set', 'out', 'nov', 'dez']; const [a, me] = String(m).split('-'); return n[+me - 1] + '/' + a.slice(2); };
  let csrf = '';
  const pronto = fetch('/api/bootstrap', { credentials: 'same-origin', cache: 'no-store' }).then(r => r.ok ? r.json() : {}).then(j => { csrf = j.csrf || ''; }).catch(() => {});
  async function chama(url, opt) {
    const r = await fetch(url, Object.assign({ credentials: 'same-origin', cache: 'no-store' }, opt || {}));
    const j = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(typeof j.detail === 'string' ? j.detail : 'Não foi possível concluir.');
    return j;
  }
  async function grava(url, metodo, corpo) {
    await pronto;
    const form = corpo instanceof FormData;
    return chama(url, { method: metodo, headers: Object.assign({ 'x-dmf-csrf': csrf }, form ? {} : { 'content-type': 'application/json' }),
      body: form ? corpo : (corpo ? JSON.stringify(corpo) : undefined) });
  }
  const toast = (m, e) => { if (window.SVToast) { window.SVToast(m, e ? 'erro' : 'ok'); return; } const t = $('toast'); if (!t) return; t.textContent = m; t.className = 'toast' + (e ? ' err' : ''); t.setAttribute('role', e ? 'alert' : 'status'); t.hidden = false; t.onclick = () => { t.hidden = true; }; };
  function periodo(m) { if (!/^\d{4}-\d{2}$/.test(m || '')) return null; const [a, me] = m.split('-').map(Number), f = new Date(a, me, 0).getDate();
    return { inicio: m + '-01', fim: m + '-' + String(f).padStart(2, '0') }; }
  function mesAtual() { const h = new Date(); return h.getFullYear() + '-' + String(h.getMonth() + 1).padStart(2, '0'); }
  function semEmpresa(main) { main.innerHTML = '<section class="panel cv-vazio"><h2>Escolha uma empresa</h2><p>Abra o Saldovera Saúde pela lista de empresas.</p><a class="btn primary" href="/saude">Ver empresas</a></section>'; }
  const api = (versao, resto) => `/api/${versao}/company/${encodeURIComponent(cid)}/${resto}`;
  window.SV_SAUDE = { $, cid, esc, br, pct, zero, neg, dBr, mesBr, chama, grava, toast, periodo, mesAtual, semEmpresa, api, pronto };
})();
