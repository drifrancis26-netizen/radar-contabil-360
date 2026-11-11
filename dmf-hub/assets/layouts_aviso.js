/* v3.0.74 — Avisos da fila de layouts novos (topo das telas).
   Administrador: "layout novo pronto" com Aprovar / Recusar (sem resposta em 30 min o vigia instala sozinho).
   Quem importou: "o layout do arquivo X já é lido: atualize a página e importe de novo". */
(function () {
  'use strict';
  if (window.SVLayoutsAviso) return; window.SVLayoutsAviso = 1;
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const visto = id => { try { return localStorage.getItem('sv.layout.visto.' + id) === '1'; } catch (_) { return false; } };
  const marcar = id => { try { localStorage.setItem('sv.layout.visto.' + id, '1'); } catch (_) {} };
  let csrf = '';
  async function api(path, opt) {
    if (!csrf) csrf = (await (await fetch('/api/bootstrap', { credentials: 'same-origin', cache: 'no-store' })).json()).csrf;
    const r = await fetch(path, Object.assign({ credentials: 'same-origin', cache: 'no-store', headers: { 'x-dmf-csrf': csrf, 'Content-Type': 'application/json' } }, opt || {}));
    const j = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(typeof j.detail === 'string' ? j.detail : 'Não foi possível concluir');
    return j;
  }
  function faixa() {
    let b = document.getElementById('svLayoutsAviso');
    if (!b) {
      b = document.createElement('div'); b.id = 'svLayoutsAviso'; b.className = 'sv-lay'; b.setAttribute('role', 'status');
      const bar = document.getElementById('appbar');
      (bar && bar.parentNode ? bar.parentNode.insertBefore(b, bar.nextSibling) : document.body.prepend(b));
    }
    return b;
  }
  async function carregar() {
    let r;
    try { r = await api('/api/v74/layouts'); } catch (_) { return; }
    const itens = [];
    for (const p of r.pedidos || []) {
      if (r.admin && p.status === 'pronto') {
        const pk = p.pacote || {};
        itens.push(`<div class="sv-lay-i"><div><b>Layout novo pronto para aprovar:</b> ${esc(p.arquivo)}${p.usuario ? ` <span class="s">(${esc(p.usuario)})</span>` : ''}
          <div class="s">${esc(pk.resumo || '')}${pk.versao ? ` · versão ${esc(pk.versao)}` : ''}${p.auto_em_min != null ? ` · sem resposta, instala sozinho em ${p.auto_em_min} min` : ''}</div></div>
          <div class="sv-lay-b"><button type="button" class="btn primary sm" data-ap="${esc(p.id)}">Aprovar e atualizar</button><button type="button" class="btn ghost sm" data-rc="${esc(p.id)}">Recusar</button></div></div>`);
      } else if (r.admin && p.status === 'aprovado') {
        itens.push(`<div class="sv-lay-i"><div><b>Atualização aprovada:</b> ${esc(p.arquivo)} <span class="s">— o sistema reinicia em instantes (cerca de 30 segundos).</span></div></div>`);
      } else if (p.status === 'aplicado' && !visto(p.id)) {
        itens.push(`<div class="sv-lay-i ok"><div><b>O Saldovera já lê o arquivo ${esc(p.arquivo)}.</b> <span class="s">Atualize a página (F5) e importe de novo.</span></div>
          <div class="sv-lay-b"><button type="button" class="btn ghost sm" data-ok="${esc(p.id)}">Entendi</button></div></div>`);
      } else if (!r.admin && (p.status === 'novo' || p.status === 'em_analise') && !visto(p.id + '.a')) {
        itens.push(`<div class="sv-lay-i"><div><b>Layout em adaptação:</b> ${esc(p.arquivo)} <span class="s">— você recebe o aviso aqui quando estiver pronto.</span></div>
          <div class="sv-lay-b"><button type="button" class="btn ghost sm" data-ok="${esc(p.id)}.a">Ok</button></div></div>`);
      }
    }
    const b = faixa();
    b.hidden = !itens.length; b.innerHTML = itens.join('');
    b.querySelectorAll('[data-ok]').forEach(x => x.onclick = () => { marcar(x.dataset.ok); carregar(); });
    b.querySelectorAll('[data-ap]').forEach(x => x.onclick = async () => {
      x.disabled = true;
      try { const j = await api(`/api/v74/layouts/${encodeURIComponent(x.dataset.ap)}/aprovar`, { method: 'POST', body: '{}' }); b.insertAdjacentHTML('afterbegin', `<div class="sv-lay-i ok">${esc(j.mensagem)}</div>`); setTimeout(carregar, 4000); }
      catch (e) { alertaErro(b, e); x.disabled = false; }
    });
    b.querySelectorAll('[data-rc]').forEach(x => x.onclick = async () => {
      const nota = prompt('Motivo da recusa (opcional):') ?? null; if (nota === null) return;
      try { await api(`/api/v74/layouts/${encodeURIComponent(x.dataset.rc)}/recusar`, { method: 'POST', body: JSON.stringify({ nota }) }); carregar(); }
      catch (e) { alertaErro(b, e); }
    });
  }
  const alertaErro = (b, e) => b.insertAdjacentHTML('afterbegin', `<div class="sv-lay-i err">${esc(e.message)}</div>`);
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', carregar); else carregar();
  setInterval(() => { if (!document.hidden) carregar(); }, 120000);
})();
