/* Saldovera plataforma — utilitários das telas do portal */
(function () {
  'use strict';
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  let csrf = '';
  async function api(url, opt = {}) {
    const h = { 'x-sv-csrf': csrf };
    let body = opt.body;
    if (opt.json !== undefined) { h['content-type'] = 'application/json'; body = JSON.stringify(opt.json); }
    const r = await fetch(url, { method: opt.method || (body ? 'POST' : 'GET'), credentials: 'same-origin', cache: 'no-store', headers: h, body });
    const b = await r.json().catch(() => ({}));
    if (!r.ok) { const e = new Error(typeof b.detail === 'string' ? b.detail : 'Não foi possível concluir agora. Tente de novo.'); e.status = r.status; e.campos = b.campos; throw e; }
    return b;
  }
  async function eu() { const r = await api('/_sv/api/eu'); csrf = r.csrf; return r; }
  const token = () => new URLSearchParams(location.hash.slice(1)).get('t') || '';
  const msg = (el, texto, tipo) => { el.textContent = texto || ''; el.className = 'pt-msg ' + (tipo || 'err'); el.hidden = !texto; };
  const data = s => s ? new Date(s).toLocaleString('pt-BR', { dateStyle: 'short', timeStyle: 'short' }) : '—';
  const bytes = n => { n = Number(n || 0); const u = ['B', 'KB', 'MB', 'GB']; let i = 0; while (n >= 1024 && i < 3) { n /= 1024; i++; } return n.toLocaleString('pt-BR', { maximumFractionDigits: i ? 1 : 0 }) + ' ' + u[i]; };
  const linkCopia = link => `<div class="pt-link" role="status"><span>E-mail não configurado: envie este link à pessoa.</span><input readonly value="${esc(link)}" aria-label="Link"><button type="button" class="btn ghost small" onclick="navigator.clipboard.writeText(this.previousElementSibling.value);this.textContent='Copiado'">Copiar</button></div>`;
  async function sair() { try { await api('/_sv/api/sair', { json: {} }); } catch (_) { /* sai mesmo assim */ } location.replace('/_sv/entrar'); }
  if (window.SVReveal) window.SVReveal.done();
  window.SV = { api, eu, token, msg, esc, data, bytes, linkCopia, sair, get csrf() { return csrf; } };
})();
