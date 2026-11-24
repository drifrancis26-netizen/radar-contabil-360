/* Saldovera v3.0.1 — "?" ajuda de tela.
   Botão "?" na barra superior (ou F1) abre um painel com: para que serve a tela, o passo a passo e cada botão
   com uma frase. Clicar num item faz o botão piscar na tela. O conteúdo fica em ajuda_conteudo.js
   (window.SV_AJUDA[tela]); telas sem conteúdo não mostram o "?". Na primeira visita a cada tela aparece
   um convite discreto, uma vez só. */
(function () {
  'use strict';
  const bar = document.getElementById('appbar');
  const tela = bar && bar.dataset.active;
  const C = (window.SV_AJUDA || {})[tela];
  if (!C || window.SVAjuda) return;
  window.SVAjuda = 1;
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const md = s => esc(s).replace(/\*\*(.+?)\*\*/g, '<b>$1</b>');   // **negrito** no texto
  const norm = t => String(t || '').toLowerCase().normalize('NFD').replace(/[̀-ͯ]/g, '');
  const store = (k, v) => { try { if (v === undefined) return localStorage.getItem(k); localStorage.setItem(k, v); } catch (_) { return null; } };

  // botão "?" antes do botão claro/escuro
  const btn = document.createElement('button');
  btn.type = 'button'; btn.className = 'ab-ajuda'; btn.id = 'abAjuda';
  btn.setAttribute('aria-label', 'Ajuda desta tela (F1)'); btn.title = 'Ajuda desta tela (F1)';
  btn.setAttribute('aria-expanded', 'false'); btn.setAttribute('aria-controls', 'svAjuda');
  btn.textContent = '?';
  const tema = document.getElementById('abTheme');
  if (tema) tema.before(btn); else bar.appendChild(btn);
  window.dispatchEvent(new Event('resize'));   // a barra recalcula quais abas cabem

  const p = document.createElement('aside');
  p.className = 'sv-ajuda'; p.id = 'svAjuda'; p.hidden = true; p.setAttribute('aria-label', 'Ajuda: ' + C.titulo);
  const itens = [];
  const secoes = (C.secoes || []).map((s, si) => `<section class="aj-sec" data-sec="${si}"><h3>${esc(s.titulo)}</h3>${s.texto ? `<p class="aj-st">${md(s.texto)}</p>` : ''}<ul>${s.itens.map(it => {
    const i = itens.push(it) - 1;
    return `<li data-i="${i}"><button type="button" class="aj-it"${it.sel ? '' : ' data-sem'}><b>${esc(it.nome)}</b><span>${md(it.texto)}</span>${it.sel ? '<i class="aj-ver" aria-hidden="true">mostrar na tela</i>' : ''}</button><p class="aj-onde" hidden></p></li>`;
  }).join('')}</ul></section>`).join('');
  p.innerHTML = `<header class="aj-h"><span class="aj-ic" aria-hidden="true">?</span><div><b>${esc(C.titulo)}</b><small>Ajuda desta tela · F1 abre e fecha</small></div><button type="button" class="aj-x" aria-label="Fechar ajuda">×</button></header>
    <div class="aj-busca"><input type="search" id="ajQ" placeholder="Procurar um botão ou assunto" aria-label="Procurar na ajuda" autocomplete="off"></div>
    <div class="aj-corpo" id="ajCorpo">
      <section class="aj-sec aj-serve"><h3>Para que serve</h3><p>${md(C.serve)}</p></section>
      ${C.passos ? `<section class="aj-sec"><h3>Passo a passo</h3><ol class="aj-passos">${C.passos.map(x => `<li>${md(x)}</li>`).join('')}</ol></section>` : ''}
      ${C.regras ? `<section class="aj-sec aj-regras"><h3>Regras que valem sempre</h3><ul>${C.regras.map(x => `<li>${md(x)}</li>`).join('')}</ul></section>` : ''}
      ${secoes}
      <p class="aj-nada" id="ajNada" hidden>Nada encontrado. Tente outra palavra ou pergunte ao Vero.</p>
    </div>`;
  document.body.appendChild(p);
  const $ = s => p.querySelector(s);

  function abrir(v) {
    const ab = v ?? p.hidden;
    p.hidden = !ab; btn.classList.toggle('on', ab); btn.setAttribute('aria-expanded', String(ab));
    if (ab) { store('sv.ajuda.visto.' + tela, '1'); const c = document.getElementById('svAjudaConvite'); if (c) c.remove(); setTimeout(() => $('#ajQ').focus(), 30); }
    else btn.focus();
  }
  btn.onclick = () => abrir();
  $('.aj-x').onclick = () => abrir(false);
  document.addEventListener('keydown', e => {
    const digitando = /^(INPUT|TEXTAREA|SELECT)$/.test(e.target.tagName) || e.target.isContentEditable;
    if (e.key === 'F1' || (e.key === '?' && !digitando && !e.ctrlKey && !e.metaKey)) { e.preventDefault(); abrir(); }
    else if (e.key === 'Escape' && !p.hidden && !document.querySelector('dialog[open]')) abrir(false);
  });

  // busca: filtra itens (nome + texto) e esconde seções vazias
  $('#ajQ').addEventListener('input', e => {
    const q = norm(e.target.value).trim().split(/\s+/).filter(Boolean); let algum = false;
    p.querySelectorAll('.aj-sec').forEach(sec => {
      const lis = sec.querySelectorAll('li');
      let vis = 0;
      lis.forEach(li => { const ok = !q.length || q.every(w => norm(li.textContent).includes(w)); li.hidden = !ok; if (ok) vis++; });
      const ok = !q.length || vis > 0 || q.every(w => norm(sec.querySelector('h3').textContent + ' ' + (sec.querySelector('p') || {}).textContent).includes(w));
      sec.hidden = !ok; if (ok) algum = true;
    });
    $('#ajNada').hidden = algum;
  });

  // mostrar na tela: rola até o controle e faz piscar; o painel fica transparente por um instante
  const visivel = el => el && el.getClientRects().length > 0 && getComputedStyle(el).visibility !== 'hidden';
  const acha = sel => [...document.querySelectorAll(sel)].find(visivel);
  async function mostrar(li) {
    const it = itens[+li.dataset.i], nota = li.querySelector('.aj-onde');
    nota.hidden = true;
    if (!it.sel) return;
    let el = acha(it.sel);
    if (!el && it.abrir) {
      const a = acha(it.abrir);
      if (a) { if (a.tagName === 'DETAILS') a.open = true; else a.click(); await new Promise(r => setTimeout(r, 450)); el = acha(it.sel); }
    }
    if (!el) { nota.textContent = it.quando ? 'Aparece ' + it.quando + '.' : 'Este controle não está visível agora nesta tela.'; nota.hidden = false; return; }
    const det = el.closest('details:not([open])'); if (det) det.open = true;
    el.scrollIntoView({ behavior: 'smooth', block: 'center', inline: 'nearest' });
    p.classList.add('espiando');
    el.classList.remove('sv-pisca'); void el.offsetWidth; el.classList.add('sv-pisca');
    setTimeout(() => { el.classList.remove('sv-pisca'); p.classList.remove('espiando'); }, 2200);
  }
  p.addEventListener('click', e => { const b = e.target.closest('.aj-it'); if (b) mostrar(b.parentElement); });

  // primeira visita a esta tela: convite discreto, uma vez
  // v3.0.138: uma vez por tela (antes eram 3) e nunca mais em nenhuma tela depois de dispensado; some em 9 s
  const vezes = +(store('sv.ajuda.convite.' + tela) || 0);
  if (!store('sv.ajuda.visto.' + tela) && !store('sv.ajuda.convite.off') && vezes < 1) {
    store('sv.ajuda.convite.' + tela, String(vezes + 1));
    const c = document.createElement('div');
    c.className = 'sv-ajuda-convite'; c.id = 'svAjudaConvite'; c.setAttribute('role', 'status');
    c.innerHTML = `<span>Primeira vez aqui?</span><button type="button" class="aj-c-ok">Ver o que faz cada botão</button><button type="button" class="aj-c-x" aria-label="Dispensar">×</button>`;
    // v3.0.191: o convite mora na barra de cima, à esquerda do "?" (antes flutuava sobre a tabela)
    const bAj = document.getElementById('abAjuda');
    if (bAj && bAj.parentNode && innerWidth > 900) { c.classList.add('na-barra'); bAj.before(c); bAj.classList.add('convida'); }
    else if (bAj) { bAj.classList.add('convida'); setTimeout(() => bAj.classList.remove('convida'), 7000); return; }
    else document.body.appendChild(c);
    c.querySelector('.aj-c-ok').onclick = () => abrir(true);
    c.querySelector('.aj-c-x').onclick = () => { store('sv.ajuda.visto.' + tela, '1'); store('sv.ajuda.convite.off', '1'); c.remove(); };
    setTimeout(() => { if (c.isConnected) c.classList.add('sai'); setTimeout(() => { c.remove(); const b = document.getElementById('abAjuda'); if (b) b.classList.remove('convida'); }, 600); }, 7000);
  }
})();
