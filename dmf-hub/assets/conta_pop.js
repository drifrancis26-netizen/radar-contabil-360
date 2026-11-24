/* Saldovera v3.0.55 — escolha de conta no padrão da Conciliação (número em destaque, nome e classificação, teclado).
   Vale para qualquer <input data-conta> ou <input list="contas">: as contas vêm do <datalist id="contas"> da página
   (valor = código; texto = "classificação · nome"). A lista nativa do navegador deixa de aparecer. Escolher uma conta
   preenche o código e dispara 'input' e 'change', então o código de cada tela não muda. */
(function () {
  'use strict';
  if (window.SVContaPop) return; window.SVContaPop = 1;
  const css = `.acct-pop{position:fixed;z-index:2147482000;background:var(--surface);border:1px solid var(--line);border-radius:var(--r-lg,14px);box-shadow:var(--shadow-pop,0 12px 32px rgba(0,0,0,.16));max-height:340px;overflow:auto;padding:6px;max-width:520px}
.acct-opt{display:grid;grid-template-columns:64px 1fr;column-gap:12px;padding:8px 10px;border-radius:var(--r-md,8px);cursor:pointer;align-items:baseline}
.acct-opt b{color:var(--ink);font-size:var(--fs-sm,13px);font-weight:600;font-variant-numeric:tabular-nums}
.acct-opt span{font-size:var(--fs-sm,13px);color:var(--ink-2)}
.acct-opt small{grid-column:2;color:var(--muted);font-size:12px;font-variant-numeric:tabular-nums}
.acct-opt.on,.acct-opt:hover{background:var(--brand-soft)}
.acct-opt.on b{color:var(--brand)}
.acct-new{border-top:1px solid var(--line);margin-top:4px;border-radius:0}.acct-new span{color:var(--brand)}
.acct-empty{padding:12px;color:var(--muted);font-size:var(--fs-sm,13px)}`;
  const st = document.createElement('style'); st.textContent = css; document.head.appendChild(st);
  const pop = document.createElement('div'); pop.className = 'acct-pop'; pop.id = 'svContaPop'; pop.setAttribute('role', 'listbox'); pop.hidden = true;
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const norm = s => String(s || '').normalize('NFD').replace(/[̀-ͯ]/g, '').toUpperCase();
  let contas = null, fonte = null;
  const lista = () => {
    const dl = document.getElementById('contas');
    if (!dl) return [];
    if (contas && fonte === dl.options.length) return contas;
    fonte = dl.options.length;
    contas = [...dl.options].map(o => { const t = o.textContent || o.label || ''; const i = t.indexOf(' · ');
      return { code: o.value, class_code: i > 0 ? t.slice(0, i) : '', description: i > 0 ? t.slice(i + 3) : t, k: norm(o.value + ' ' + t) }; });
    return contas;
  };
  const P = { input: null, items: [], idx: -1 };
  const alvo = el => el && el.matches && el.matches('input[data-conta], input[list="contas"]');
  function filtrar(q) {
    const L = lista(); q = norm(q).trim();
    if (!q) return L.slice(0, 40);
    const exato = L.filter(a => a.code === q), ini = L.filter(a => a.code !== q && (a.code.startsWith(q) || a.class_code.startsWith(q)));
    const tk = q.split(/\s+/), nome = L.filter(a => !exato.includes(a) && !ini.includes(a) && tk.every(t => a.k.includes(t)));
    return [...exato, ...ini, ...nome].slice(0, 40);
  }
  function abrir(inp) { if (inp.hasAttribute('list')) { inp.dataset.conta = inp.dataset.conta || '1'; inp.removeAttribute('list'); } inp.autocomplete = 'off';
    P.input = inp; P.items = filtrar(inp.value); P.idx = P.items.length ? 0 : -1; desenhar(); }
  function desenhar() {
    const inp = P.input; if (!inp || !document.body.contains(inp)) return fechar();
    const host = inp.closest('dialog[open]') || document.body; if (pop.parentElement !== host) host.appendChild(pop);
    const r = inp.getBoundingClientRect();
    pop.style.left = Math.max(8, Math.min(r.left, innerWidth - 420)) + 'px';
    const abaixo = innerHeight - r.bottom > 220 || r.top < 260;
    pop.style.top = abaixo ? (r.bottom + 4) + 'px' : ''; pop.style.bottom = abaixo ? '' : (innerHeight - r.top + 4) + 'px';
    pop.style.minWidth = Math.max(r.width, 340) + 'px';
    pop.innerHTML = P.items.length ? P.items.map((a, i) => `<div class="acct-opt${i === P.idx ? ' on' : ''}" role="option" data-i="${i}" aria-selected="${i === P.idx}"><b>${esc(a.code)}</b><span>${esc(a.description)}</span><small>${esc(a.class_code)}</small></div>`).join('')
      : '<div class="acct-empty">Nenhuma conta analítica encontrada</div>';
    if (window.SVContasNovas) pop.insertAdjacentHTML('beforeend', '<div class="acct-opt acct-new" data-new="1"><b>+</b><span>Criar conta nova (ainda não existe no sistema contábil)</span></div>');
    pop.hidden = false;
    pop.querySelectorAll('.acct-opt').forEach(o => o.onmousedown = e => { e.preventDefault();
      if (o.dataset.new) { const inp = P.input, q = inp.value.trim(); fechar(); window.SVContasNovas.abrir({ alvo: inp, descricao: /^\d*$/.test(q) ? '' : q }); return; }
      escolher(+o.dataset.i); });
    const on = pop.querySelector('.acct-opt.on'); if (on) on.scrollIntoView({ block: 'nearest' });
  }
  function escolher(i) {
    const a = P.items[i], inp = P.input; if (!a || !inp) return;
    inp.value = a.code; fechar();
    inp.dispatchEvent(new Event('input', { bubbles: true })); inp.dispatchEvent(new Event('change', { bubbles: true }));
  }
  function fechar() { pop.hidden = true; P.input = null; P.items = []; }
  document.addEventListener('focusin', e => { if (alvo(e.target)) { abrir(e.target); try { e.target.select(); } catch (_) {} } });
  document.addEventListener('input', e => { if (alvo(e.target) && e.isTrusted) abrir(e.target); });
  document.addEventListener('focusout', e => { if (e.target === P.input) setTimeout(() => { if (document.activeElement !== P.input) fechar(); }, 120); });
  document.addEventListener('mousedown', e => { if (alvo(e.target) && e.target.hasAttribute('list')) { e.target.dataset.conta = '1'; e.target.removeAttribute('list'); } }, true);
  document.addEventListener('keydown', e => {
    if (!P.input || e.target !== P.input || pop.hidden) return;
    if (e.key === 'ArrowDown') { e.preventDefault(); P.idx = Math.min(P.items.length - 1, P.idx + 1); desenhar(); }
    else if (e.key === 'ArrowUp') { e.preventDefault(); P.idx = Math.max(0, P.idx - 1); desenhar(); }
    else if (e.key === 'Enter' && P.idx >= 0) { e.preventDefault(); e.stopPropagation(); escolher(P.idx); }
    else if (e.key === 'Escape') fechar();
  }, true);
  addEventListener('scroll', () => { if (P.input) desenhar(); }, true);
  addEventListener('resize', () => { if (P.input) desenhar(); });
})();
