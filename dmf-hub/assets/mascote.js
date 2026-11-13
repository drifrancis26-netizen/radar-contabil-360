/* Saldovera v1.9.8 — mascote "Vero", coruja-buraqueira (a coruja que fica de olho no saldo).
   Regra de uso: o Vero aparece só em CONVERSA (Pergunte ao Vero), em ESPERA (agente trabalhando) e em TELA VAZIA.
   Resultado sério (parecer, revisão, investigação, auditoria) nunca leva mascote: leva o selo
   "Escrito por IA · revise" ou "Regras do Saldovera" (SVMascote.selo).
   A pessoa pode desligar o mascote na tela Agentes ("Mostrar mascote"); desligado, nada é desenhado.
   API (compatível com a v1.9.7): SVMascote.svg(papel, estado, tamanho) → SVG ('' se desligado)
     estados: parado · pensando · pronto · atencao (alerta = atencao). O papel é ignorado: é um personagem só.
   SVMascote.cabeca(tamanho) · SVMascote.fala(papel, estado, html, tamanho) · SVMascote.selo('ia'|'regras')
   SVMascote.ativo() / SVMascote.ativar(bool). Movimento desliga com "reduzir movimento" do sistema. */
(function () {
  const CHAVE = 'sv.mascote';
  const ativo = () => { try { return localStorage.getItem(CHAVE) !== 'off'; } catch (_) { return true; } };
  const ativar = on => { try { localStorage.setItem(CHAVE, on ? 'on' : 'off'); } catch (_) {} document.dispatchEvent(new CustomEvent('sv-mascote')); };
  const escuro = () => document.documentElement.dataset.theme === 'dark';
  const cores = () => ({
    corpo: escuro() ? '#2C7F92' : '#0F4C5C', asa: escuro() ? '#1E6474' : '#0A3A47', ventre: '#F3EBDD', pinta: '#D8CBB4', disco: '#F7F1E6',
    olho: '#F2A541', pupila: '#0A2A33', bico: '#E08E2B', sobr: '#FFFFFF', perna: '#B9935F'
  });
  function desenho(estado, tam, titulo) {
    const c = cores(), lx = 46, rx = 74, ey = 50;
    const pup = (x, y, dx = 0, dy = 0) => `<circle cx="${x}" cy="${y}" r="10.5" fill="${c.olho}"/><circle cx="${x + dx}" cy="${y + dy}" r="5.6" fill="${c.pupila}"/><circle cx="${x + dx + 2.2}" cy="${y + dy - 2.4}" r="2" fill="#fff"/>`;
    let olhos, sobr, extra = '';
    if (estado === 'pronto') {
      olhos = `<path d="M${lx - 8} ${ey + 1}q8-9 16 0M${rx - 8} ${ey + 1}q8-9 16 0" stroke="${c.pupila}" stroke-width="4" fill="none" stroke-linecap="round"/>`;
      sobr = `<path d="M${lx - 11} ${ey - 14}q11-7 20-1M${rx - 9} ${ey - 15}q9-6 20 1" stroke="${c.sobr}" stroke-width="4.5" fill="none" stroke-linecap="round"/>`;
    } else if (estado === 'pensando') {
      olhos = `<g class="vero-olhos">${pup(lx, ey, 3.5, -3.5)}${pup(rx, ey, 3.5, -3.5)}</g>`;
      sobr = `<path d="M${lx - 11} ${ey - 13}q10-4 20 0M${rx - 9} ${ey - 17}q10-6 20-2" stroke="${c.sobr}" stroke-width="4.5" fill="none" stroke-linecap="round"/>`;
      extra = `<g class="vero-dots" fill="${c.olho}"><circle cx="100" cy="22" r="4"/><circle cx="109" cy="14" r="4.6"/><circle cx="117" cy="5" r="5.2"/></g>`;
    } else if (estado === 'atencao') {
      olhos = `<circle cx="${lx}" cy="${ey}" r="12" fill="${c.olho}"/><circle cx="${lx}" cy="${ey}" r="5" fill="${c.pupila}"/><circle cx="${lx + 2}" cy="${ey - 2}" r="1.8" fill="#fff"/><circle cx="${rx}" cy="${ey}" r="12" fill="${c.olho}"/><circle cx="${rx}" cy="${ey}" r="5" fill="${c.pupila}"/><circle cx="${rx + 2}" cy="${ey - 2}" r="1.8" fill="#fff"/>`;
      sobr = `<path d="M${lx - 12} ${ey - 19}q11-8 22-2M${rx - 10} ${ey - 21}q11-6 22 2" stroke="${c.sobr}" stroke-width="4.5" fill="none" stroke-linecap="round"/>`;
      extra = `<circle cx="104" cy="18" r="11" fill="${c.olho}"/><rect x="102.2" y="10.5" width="3.6" height="9.5" rx="1.8" fill="${c.pupila}"/><circle cx="104" cy="24.3" r="2.1" fill="${c.pupila}"/>`;
    } else {
      olhos = `<g class="vero-olhos">${pup(lx, ey, 0, 1)}${pup(rx, ey, 0, 1)}</g>`;
      sobr = `<path d="M${lx - 11} ${ey - 14}q10-5 20 0M${rx - 9} ${ey - 14}q10-5 20 0" stroke="${c.sobr}" stroke-width="4.5" fill="none" stroke-linecap="round"/>`;
    }
    const asaE = estado === 'pronto' ? `<path d="M30 70q-16-10-14-30q10 10 18 20z" fill="${c.asa}"/>` : `<path d="M31 64q-12 12-6 34q10-6 12-22z" fill="${c.asa}"/>`;
    const rot = (titulo || (estado === 'pensando' ? 'Vero trabalhando' : 'Vero')).replace(/"/g, '');
    return `<svg class="vero vero-${estado}" viewBox="0 0 124 132" width="${tam}" height="${Math.round(tam * 132 / 124)}" role="img" aria-label="${rot}">
      <ellipse cx="60" cy="126" rx="26" ry="3.5" fill="#0F172A" opacity=".10"/>
      <g stroke="${c.perna}" stroke-width="3.6" stroke-linecap="round" fill="none"><path d="M50 108v15M50 123h-6M50 123h6"/><path d="M70 108v15M70 123h-6M70 123h6"/></g>
      <g class="vero-corpo">
        <path d="M60 14c24 0 40 17 40 42c0 30-14 54-40 54S20 86 20 56c0-25 16-42 40-42z" fill="${c.corpo}"/>
        <path d="M60 64c14 0 24 10 24 24c0 13-10 20-24 20s-24-7-24-20c0-14 10-24 24-24z" fill="${c.ventre}"/>
        <g fill="${c.pinta}"><circle cx="52" cy="80" r="2"/><circle cx="64" cy="76" r="2"/><circle cx="58" cy="90" r="2"/><circle cx="70" cy="88" r="2"/><circle cx="48" cy="94" r="2"/></g>
        ${asaE}<path d="M89 64q12 12 6 34q-10-6-12-22z" fill="${c.asa}"/>
        <ellipse cx="${lx}" cy="${ey}" rx="17" ry="16" fill="${c.disco}"/><ellipse cx="${rx}" cy="${ey}" rx="17" ry="16" fill="${c.disco}"/>
        ${olhos}${sobr}
        <path d="M56 60l4 8 4-8q-4-2-8 0z" fill="${c.bico}"/>
        <g fill="${c.disco}" opacity=".35"><circle cx="44" cy="24" r="1.8"/><circle cx="54" cy="20" r="1.8"/><circle cx="66" cy="20" r="1.8"/><circle cx="76" cy="24" r="1.8"/></g>
      </g>${extra}</svg>`;
  }
  // abaixo de 36 px o corpo inteiro vira borrão: usa só a cabeça
  function cabeca(tam = 28, titulo = 'Vero') {
    if (!ativo()) return '';
    const c = cores();
    return `<svg class="vero vero-cabeca" viewBox="0 0 64 56" width="${tam}" height="${Math.round(tam * 56 / 64)}" role="img" aria-label="${titulo}"><path d="M32 2c18 0 30 11 30 27S50 54 32 54 2 45 2 29 14 2 32 2z" fill="${c.corpo}"/>
      <circle cx="21" cy="27" r="11" fill="${c.disco}"/><circle cx="43" cy="27" r="11" fill="${c.disco}"/><circle cx="21" cy="27" r="7" fill="${c.olho}"/><circle cx="43" cy="27" r="7" fill="${c.olho}"/>
      <circle cx="21" cy="28" r="3.6" fill="${c.pupila}"/><circle cx="43" cy="28" r="3.6" fill="${c.pupila}"/><path d="M12 14q8-4 15 0M37 14q8-4 15 0" stroke="${c.sobr}" stroke-width="3.4" fill="none" stroke-linecap="round"/><path d="M29 36l3 6 3-6q-3-1.5-6 0z" fill="${c.bico}"/></svg>`;
  }
  function svg(_papel, estado = 'parado', tam = 56, titulo) {
    if (!ativo()) return '';
    if (estado === 'alerta') estado = 'atencao';
    return tam < 36 ? cabeca(tam, titulo) : desenho(estado, tam, titulo);
  }
  function el(papel, estado, tam, titulo) { const d = document.createElement('span'); d.className = 'vero-wrap'; d.innerHTML = svg(papel, estado, tam, titulo); return d; }
  // selo de autoria para resultados sérios (no lugar do mascote)
  function selo(tipo) {
    return tipo === 'ia' ? '<span class="sv-selo sv-selo-ia" title="Texto gerado por inteligência artificial a partir dos dados do Saldovera">Escrito por IA · revise</span>'
      : '<span class="sv-selo sv-selo-regras" title="Resultado calculado por regras fixas do Saldovera, sem IA">Regras do Saldovera</span>';
  }
  // conversa / espera: mascote + balão. Sem mascote (desligado), só o balão.
  function fala(papel, estado, html, tam = 52) {
    const m = svg(papel, estado, tam);
    return `<div class="vero-fala${m ? '' : ' sem'}">${m}<div class="vero-balao">${html}</div></div>`;
  }
  if (!document.getElementById('vero-css')) {
    const st = document.createElement('style'); st.id = 'vero-css';
    st.textContent = `.vero{display:inline-block;vertical-align:middle;overflow:visible;flex:none}
      .vero-parado .vero-corpo{animation:veroRespira 4.5s ease-in-out infinite;transform-origin:60px 110px}
      .vero-parado .vero-olhos{animation:veroPisca 6s infinite;transform-origin:60px 50px}
      .vero-pensando .vero-corpo{animation:veroInclina 1.8s ease-in-out infinite;transform-origin:60px 112px}
      .vero-dots circle{animation:veroPonto 1.2s infinite}.vero-dots circle:nth-child(2){animation-delay:.2s}.vero-dots circle:nth-child(3){animation-delay:.4s}
      @keyframes veroRespira{0%,100%{transform:translateY(0)}50%{transform:translateY(-1.5px)}}
      @keyframes veroPisca{0%,95%,100%{transform:scaleY(1)}97%{transform:scaleY(.12)}}
      @keyframes veroInclina{0%,100%{transform:rotate(-4deg)}50%{transform:rotate(4deg)}}
      @keyframes veroPonto{0%,100%{opacity:.25}40%{opacity:1}}
      @media (prefers-reduced-motion:reduce){.vero *{animation:none!important}}
      .vero-fala{display:flex;gap:12px;align-items:flex-start}
      .vero-fala .vero-balao{position:relative;flex:1;min-width:0;padding:10px 12px;border:1px solid var(--line);border-radius:12px;background:var(--surface)}
      .vero-fala:not(.sem) .vero-balao::before{content:"";position:absolute;left:-7px;top:16px;width:12px;height:12px;background:inherit;border-left:1px solid var(--line);border-bottom:1px solid var(--line);transform:rotate(45deg)}
      .sv-selo{display:inline-flex;align-items:center;gap:6px;font:600 var(--fs-xs)/1 var(--font);letter-spacing:.01em;padding:5px 9px;border-radius:999px;white-space:nowrap}
      .sv-selo::before{content:"";width:7px;height:7px;border-radius:50%;background:currentColor}
      .sv-selo-ia{color:var(--warn);background:var(--warn-soft);border:1px solid var(--warn-line)}
      .sv-selo-regras{color:var(--brand-ink);background:var(--brand-soft);border:1px solid var(--brand-line)}
      .sv-res-h{display:flex;gap:10px;align-items:center;flex-wrap:wrap;margin:0 0 8px}`;
    document.head.appendChild(st);
  }
  window.SVMascote = { svg, el, fala, selo, cabeca, ativo, ativar, nome: 'Vero', desenho: (estado = 'pronto', tam = 96) => desenho(estado, tam, 'Vero') };
})();
