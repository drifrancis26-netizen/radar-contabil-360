/* Saldovera — lista suspensa no padrão visual do app.
   O <select> original continua na tela (com o estilo de cada página) e continua sendo a fonte do valor:
   só a lista que abre — a parte desenhada pelo Windows — é trocada por uma lista do Saldovera. Escolher
   um item muda select.value e dispara 'input' e 'change', então o código de cada tela não muda.
   Funciona com selects criados depois (escuta no documento), dentro de janelas (<dialog>), no tema
   escuro e pelo teclado (Enter/Espaço/Alt+↓ abrem; ↑ ↓ Home End navegam; letras pulam; Esc fecha). */
(function () {
  'use strict';
  if (window.SVSelect) return;
  const css = `
.svs-pop{position:fixed;margin:0;inset:auto;z-index:2147483000;min-width:160px;max-width:min(560px,calc(100vw - 24px));max-height:320px;overflow:auto;
  padding:6px;border:1px solid var(--line-strong,#D2CCBF);border-radius:var(--r-md,10px);background:var(--surface,#fff);color:var(--ink,#12242B);
  box-shadow:var(--shadow-pop,0 2px 6px rgba(18,26,43,.08),0 20px 48px -12px rgba(18,26,43,.24));font:400 var(--fs-md,14px)/1.35 var(--font,system-ui,sans-serif);
  overscroll-behavior:contain;scrollbar-width:thin}
.svs-pop:popover-open{display:block}
.svs-opt{display:grid;grid-template-columns:18px minmax(0,1fr);align-items:center;gap:8px;padding:8px 10px;border-radius:6px;cursor:pointer;white-space:nowrap}
.svs-opt span{overflow:hidden;text-overflow:ellipsis}
.svs-opt.act{background:var(--brand-soft,#EBEEFC)}
.svs-opt[aria-selected="true"]{font-weight:600;color:var(--brand-ink,#1A2C8C)}
.svs-opt[aria-selected="true"]::before{content:"";width:10px;height:6px;margin-left:3px;border-left:2px solid var(--brand,#0F4C5C);border-bottom:2px solid var(--brand,#0F4C5C);transform:translateY(-2px) rotate(-45deg)}
.svs-opt:not([aria-selected="true"])::before{content:""}
.svs-opt.dis{color:var(--faint,#9AA1B1);cursor:default}
.svs-opt.dis.act{background:transparent}
.svs-grp{padding:8px 10px 4px;color:var(--muted,#636C80);font-size:var(--fs-xs,12px);font-weight:600;text-transform:uppercase;letter-spacing:.04em}
.svs-grp:not(:first-child){margin-top:4px;border-top:1px solid var(--line,#E2E5EB);padding-top:10px}
select.svs-on{cursor:pointer}
:where(select:not([multiple]):not([size])){-webkit-appearance:none;appearance:none;cursor:pointer;padding-right:32px;
  background-image:url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='12' height='12' viewBox='0 0 24 24' fill='none' stroke='%238A93A6' stroke-width='2.4' stroke-linecap='round' stroke-linejoin='round'%3E%3Cpath d='m6 9 6 6 6-6'/%3E%3C/svg%3E");
  background-repeat:no-repeat;background-position:right 11px center;background-size:12px}
@media print{.svs-pop{display:none!important}}`;
  const st = document.createElement('style'); st.textContent = css; document.head.appendChild(st);

  const pode = s => s instanceof HTMLSelectElement && !s.multiple && !(s.size > 1) && !s.disabled && !s.hasAttribute('data-nativo');
  let pop = null, alvo = null, itens = [], ativo = -1, busca = '', tBusca = 0;
  const temPopover = typeof HTMLElement.prototype.showPopover === 'function';

  function fechar(foco) {
    if (!pop) return;
    try { if (temPopover && pop.matches(':popover-open')) pop.hidePopover(); } catch (_) {}
    pop.remove(); pop = null;
    const s = alvo; alvo = null; itens = []; ativo = -1;
    if (s) { s.removeAttribute('aria-expanded'); if (foco) s.focus({ preventScroll: true }); }
  }

  function escolher(i) {
    const it = itens[i]; if (!it || it.disabled) return;
    const s = alvo;
    fechar(true);
    if (s.selectedIndex !== it.index) {
      s.selectedIndex = it.index;
      s.dispatchEvent(new Event('input', { bubbles: true }));
      s.dispatchEvent(new Event('change', { bubbles: true }));
    }
  }

  function marcar(i, rolar) {
    if (!pop) return;
    const els = pop.querySelectorAll('.svs-opt');
    els.forEach(e => e.classList.remove('act'));
    ativo = i;
    const e = els[i]; if (!e) return;
    e.classList.add('act');
    if (rolar) e.scrollIntoView({ block: 'nearest' });
  }

  function mover(passo) {
    let i = ativo;
    for (let n = 0; n < itens.length; n++) {
      i = i + passo;
      if (i < 0 || i >= itens.length) return;
      if (!itens[i].disabled) { marcar(i, true); return; }
    }
  }

  function posicionar(s) {
    const r = s.getBoundingClientRect(), vh = window.innerHeight, vw = window.innerWidth;
    pop.style.minWidth = Math.max(160, r.width) + 'px';
    const h = Math.min(pop.scrollHeight, 320);
    const baixo = vh - r.bottom - 8, cima = r.top - 8;
    const emCima = baixo < Math.min(h, 200) && cima > baixo;
    pop.style.maxHeight = Math.max(120, Math.min(320, emCima ? cima - 4 : baixo - 4)) + 'px';
    const top = emCima ? Math.max(8, r.top - 4 - Math.min(h, cima - 4)) : r.bottom + 4;
    const w = pop.offsetWidth;
    pop.style.top = top + 'px';
    pop.style.left = Math.max(8, Math.min(r.left, vw - w - 8)) + 'px';
  }

  function abrir(s) {
    fechar(false);
    alvo = s; itens = [];
    pop = document.createElement('div');
    pop.className = 'svs-pop'; pop.setAttribute('role', 'listbox');
    if (s.getAttribute('aria-label')) pop.setAttribute('aria-label', s.getAttribute('aria-label'));
    if (temPopover) pop.setAttribute('popover', 'manual');
    const html = [];
    let grupo = null;
    [...s.options].forEach((o, index) => {
      if (o.hidden) return;
      const g = o.parentElement && o.parentElement.tagName === 'OPTGROUP' ? o.parentElement : null;
      if (g && g !== grupo) { grupo = g; html.push(`<div class="svs-grp" role="presentation"></div>`); itens.push({ grp: g.label }); }
      itens.push({ index, disabled: o.disabled || (g && g.disabled), text: o.textContent });
      html.push('<div class="svs-opt" role="option"><span></span></div>');
    });
    pop.innerHTML = html.join('');
    // textos por textContent (nada de HTML vindo das opções)
    const nodes = pop.children;
    itens.forEach((it, k) => {
      const n = nodes[k];
      if (it.grp !== undefined) { n.textContent = it.grp; return; }
      n.firstChild.textContent = it.text;
      n.title = it.text;
      n.setAttribute('aria-selected', String(it.index === s.selectedIndex));
      if (it.disabled) { n.classList.add('dis'); n.setAttribute('aria-disabled', 'true'); }
      n.dataset.k = k;
    });
    // grupos ficam fora da navegação
    const opts = itens.map((it, k) => ({ it, k })).filter(x => x.it.grp === undefined);
    const map = opts.map(x => x.k);
    itens = opts.map(x => x.it);
    pop.querySelectorAll('.svs-opt').forEach((n, i) => { n.dataset.i = i; });
    void map;
    // dentro de um <dialog> aberto a lista precisa ir para a camada de cima também
    (s.closest('dialog[open]') || document.body).appendChild(pop);
    try { if (temPopover) pop.showPopover(); } catch (_) {}
    s.setAttribute('aria-expanded', 'true');
    posicionar(s);
    const sel = itens.findIndex(it => it.index === s.selectedIndex);
    marcar(sel >= 0 ? sel : itens.findIndex(it => !it.disabled), true);
    pop.addEventListener('mousedown', e => e.preventDefault());       // não tira o foco do select
    pop.addEventListener('click', e => { const o = e.target.closest('.svs-opt'); if (o) escolher(+o.dataset.i); });
    pop.addEventListener('mousemove', e => { const o = e.target.closest('.svs-opt'); if (o && +o.dataset.i !== ativo) marcar(+o.dataset.i, false); });
  }

  document.addEventListener('mousedown', e => {
    if (pop && !pop.contains(e.target) && e.target !== alvo) fechar(false);
    const s = e.target.closest && e.target.closest('select');
    if (!s || e.button !== 0 || !pode(s)) return;
    e.preventDefault();                                            // não abre a lista nativa
    s.classList.add('svs-on');
    if (alvo === s) { fechar(true); return; }
    s.focus({ preventScroll: true });
    abrir(s);
  }, true);

  document.addEventListener('keydown', e => {
    const s = e.target;
    if (pop && alvo) {
      const k = e.key;
      if (k === 'Escape' || k === 'Tab') { if (k === 'Escape') { e.preventDefault(); e.stopPropagation(); } fechar(k === 'Escape'); return; }
      if (k === 'ArrowDown') { e.preventDefault(); mover(1); return; }
      if (k === 'ArrowUp') { e.preventDefault(); if (e.altKey) { escolher(ativo); return; } mover(-1); return; }
      if (k === 'Home') { e.preventDefault(); ativo = -1; mover(1); return; }
      if (k === 'End') { e.preventDefault(); ativo = itens.length; mover(-1); return; }
      if (k === 'PageDown') { e.preventDefault(); for (let n = 0; n < 8; n++) mover(1); return; }
      if (k === 'PageUp') { e.preventDefault(); for (let n = 0; n < 8; n++) mover(-1); return; }
      if (k === 'Enter' || k === ' ') { e.preventDefault(); escolher(ativo); return; }
      if (k.length === 1 && !e.ctrlKey && !e.metaKey) {
        e.preventDefault();
        clearTimeout(tBusca); busca += k.toLowerCase(); tBusca = setTimeout(() => { busca = ''; }, 700);
        const norm = t => t.normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase();
        const b = norm(busca);
        const i = itens.findIndex((it, j) => !it.disabled && j !== ativo && norm(it.text.trim()).startsWith(b));
        const j = itens.findIndex(it => !it.disabled && norm(it.text.trim()).startsWith(b));
        if (i >= 0 || j >= 0) marcar(busca.length > 1 && j >= 0 ? j : (i >= 0 ? i : j), true);
      }
      return;
    }
    if (!pode(s)) return;
    if (e.key === 'Enter' || e.key === ' ' || e.key === 'F4' || (e.altKey && (e.key === 'ArrowDown' || e.key === 'ArrowUp'))) {
      e.preventDefault(); s.classList.add('svs-on'); abrir(s);
    }
  }, true);

  const fora = e => { if (pop && !(e.target instanceof Node && pop.contains(e.target))) fechar(false); };
  window.addEventListener('resize', () => fechar(false));
  document.addEventListener('scroll', fora, true);
  window.addEventListener('blur', () => fechar(false));
  document.addEventListener('focusin', e => { if (pop && e.target !== alvo && !pop.contains(e.target)) fechar(false); });

  window.SVSelect = { fechar: () => fechar(false) };
})();
