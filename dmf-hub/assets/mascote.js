/* Saldovera v1.9.7 — mascote "Vera".
   Personagem original: o corpo é o próprio ícone do Saldovera (quadrado arredondado azul), o rosto é uma tela,
   e a faixa amarela do logotipo vira o "cinto". Cada agente tem cor de destaque e um objeto na mão.
   Uso: SVMascote.svg('investigador', 'pensando', 64) → string SVG; SVMascote.el(...) → elemento.
   Estados: parado (pisca), pensando (olhos para cima + pontinhos), pronto (sorri), alerta (exclamação).
   Movimento desliga sozinho com "reduzir movimento" do sistema. */
(function () {
  const PAPEIS = {
    analista:     { cor: '#3B82F6', nome: 'Analista' },
    investigador: { cor: '#F5B700', nome: 'Investigador' },
    revisor:      { cor: '#14B8A6', nome: 'Revisor' },
    classificador:{ cor: '#8B5CF6', nome: 'Classificador' },
    mensagem:     { cor: '#22C55E', nome: 'Mensageiro' },
    leitor:       { cor: '#F97316', nome: 'Leitor' },
    pergunte:     { cor: '#FFCF33', nome: 'Vera' }
  };
  let n = 0;
  // objeto na mão direita (coordenadas do viewBox 0..120)
  function objeto(papel, cor) {
    switch (papel) {
      case 'investigador': return `<g class="mv-obj"><line x1="96" y1="88" x2="106" y2="100" stroke="#24304F" stroke-width="5" stroke-linecap="round"/><circle cx="89" cy="80" r="11" fill="#E9F2FF" fill-opacity=".75" stroke="${cor}" stroke-width="4"/><path d="M84 76a6 6 0 0 1 6-3" stroke="#fff" stroke-width="2" fill="none" stroke-linecap="round"/></g>`;
      case 'analista': return `<g class="mv-obj"><rect x="80" y="66" width="26" height="30" rx="4" fill="#1B2557" stroke="#0F1636" stroke-width="2"/><rect x="85" y="83" width="4" height="8" rx="1" fill="${cor}"/><rect x="91" y="77" width="4" height="14" rx="1" fill="${cor}"/><rect x="97" y="72" width="4" height="19" rx="1" fill="#FFE066"/></g>`;
      case 'revisor': return `<g class="mv-obj"><rect x="80" y="64" width="26" height="32" rx="3" fill="#F8FAFC" stroke="#24304F" stroke-width="2"/><rect x="88" y="61" width="10" height="6" rx="2" fill="#24304F"/><path d="M84 74l3 3 5-6" stroke="${cor}" stroke-width="2.6" fill="none" stroke-linecap="round" stroke-linejoin="round"/><line x1="95" y1="74" x2="102" y2="74" stroke="#CBD5E1" stroke-width="2.4" stroke-linecap="round"/><rect x="84" y="81" width="6" height="6" rx="1" fill="none" stroke="#94A3B8" stroke-width="1.6"/><line x1="95" y1="84" x2="102" y2="84" stroke="#CBD5E1" stroke-width="2.4" stroke-linecap="round"/></g>`;
      case 'classificador': return `<g class="mv-obj"><path d="M80 70h17l9 9-9 9H80z" fill="${cor}" stroke="#4C1D95" stroke-width="1.5" stroke-linejoin="round"/><circle cx="85" cy="79" r="2.4" fill="#fff"/><line x1="90" y1="79" x2="99" y2="79" stroke="#fff" stroke-width="2.2" stroke-linecap="round"/></g>`;
      case 'mensagem': return `<g class="mv-obj"><rect x="78" y="68" width="30" height="21" rx="3" fill="#fff" stroke="#24304F" stroke-width="2"/><path d="M79 70l14 10 14-10" stroke="${cor}" stroke-width="2.4" fill="none" stroke-linejoin="round"/></g>`;
      case 'leitor': return `<g class="mv-obj"><path d="M80 64h18l8 8v24H80z" fill="#fff" stroke="#24304F" stroke-width="2" stroke-linejoin="round"/><path d="M98 64v8h8" fill="none" stroke="#24304F" stroke-width="2" stroke-linejoin="round"/><line x1="84" y1="78" x2="101" y2="78" stroke="${cor}" stroke-width="2.4" stroke-linecap="round"/><line x1="84" y1="84" x2="101" y2="84" stroke="#CBD5E1" stroke-width="2.4" stroke-linecap="round"/><line x1="84" y1="90" x2="95" y2="90" stroke="#CBD5E1" stroke-width="2.4" stroke-linecap="round"/></g>`;
      case 'pergunte': return `<g class="mv-obj"><path d="M80 64h24a4 4 0 0 1 4 4v14a4 4 0 0 1-4 4H92l-7 6v-6h-5a4 4 0 0 1-4-4V68a4 4 0 0 1 4-4z" fill="#fff" stroke="#24304F" stroke-width="2" stroke-linejoin="round"/><circle cx="85" cy="75" r="2" fill="${cor}"/><circle cx="92" cy="75" r="2" fill="${cor}"/><circle cx="99" cy="75" r="2" fill="${cor}"/></g>`;
      default: return '';
    }
  }
  function olhos(estado) {
    if (estado === 'pronto') return `<path d="M41 53q6-8 12 0M67 53q6-8 12 0" stroke="#8FE3FF" stroke-width="4.5" fill="none" stroke-linecap="round"/>`;
    const dy = estado === 'pensando' ? -4 : 0, dx = estado === 'pensando' ? 3 : 0;
    return `<g class="mv-olhos"><ellipse cx="${47 + dx}" cy="${51 + dy}" rx="6" ry="8" fill="#8FE3FF"/><ellipse cx="${73 + dx}" cy="${51 + dy}" rx="6" ry="8" fill="#8FE3FF"/><circle cx="${49 + dx}" cy="${48 + dy}" r="2" fill="#fff"/><circle cx="${75 + dx}" cy="${48 + dy}" r="2" fill="#fff"/></g>`;
  }
  function svg(papel = 'pergunte', estado = 'parado', tam = 56, titulo) {
    const p = PAPEIS[papel] || PAPEIS.pergunte, id = 'mv' + (++n), cor = p.cor;
    const extra = estado === 'pensando' ? `<g class="mv-dots"><circle cx="86" cy="16" r="3.2" fill="${cor}"/><circle cx="96" cy="12" r="3.2" fill="${cor}"/><circle cx="106" cy="8" r="3.2" fill="${cor}"/></g>`
      : estado === 'alerta' ? `<g><circle cx="98" cy="16" r="10" fill="#EF4444"/><rect x="96.6" y="9" width="2.8" height="9" rx="1.4" fill="#fff"/><circle cx="98" cy="21.5" r="1.7" fill="#fff"/></g>`
      : estado === 'pronto' ? `<g><circle cx="98" cy="16" r="10" fill="#22C55E"/><path d="M93.5 16.5l3 3 6-6.5" stroke="#fff" stroke-width="2.8" fill="none" stroke-linecap="round" stroke-linejoin="round"/></g>` : '';
    const anim = estado === 'pensando' ? 'mv-pensa' : estado === 'parado' ? 'mv-parado' : '';
    return `<svg class="mv ${anim}" viewBox="4 -2 112 118" width="${tam}" height="${tam}" role="img" aria-label="${(titulo || p.nome + (estado === 'pensando' ? ' trabalhando' : '')).replace(/"/g, '')}">
      <defs><linearGradient id="${id}c" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#4563F2"/><stop offset="1" stop-color="#2A42C4"/></linearGradient>
      <linearGradient id="${id}t" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#16204D"/><stop offset="1" stop-color="#0D1433"/></linearGradient></defs>
      <ellipse cx="60" cy="112" rx="30" ry="4.5" fill="#0F172A" opacity=".10"/>
      <g class="mv-corpo">
        <line x1="60" y1="20" x2="60" y2="11" stroke="#2A42C4" stroke-width="3.5" stroke-linecap="round"/><circle class="mv-ant" cx="60" cy="9" r="5" fill="${cor}" stroke="#fff" stroke-width="2"/>
        <rect x="22" y="20" width="76" height="82" rx="24" fill="url(#${id}c)"/>
        <rect x="22" y="20" width="76" height="82" rx="24" fill="none" stroke="#1F33A3" stroke-width="2" opacity=".5"/>
        <path d="M30 34q2-9 14-11" stroke="#fff" stroke-opacity=".28" stroke-width="4" fill="none" stroke-linecap="round"/>
        <rect x="29" y="31" width="62" height="40" rx="15" fill="url(#${id}t)"/>
        ${olhos(estado)}
        <rect x="22" y="78" width="76" height="7" fill="#FFE066"/>
        <rect x="13" y="40" width="11" height="24" rx="5.5" fill="${cor}"/><rect x="16" y="45" width="5" height="14" rx="2.5" fill="#fff" opacity=".35"/>
        <rect x="96" y="40" width="11" height="24" rx="5.5" fill="${cor}"/>
        <rect x="38" y="100" width="14" height="9" rx="4.5" fill="#1F33A3"/><rect x="68" y="100" width="14" height="9" rx="4.5" fill="#1F33A3"/>
      </g>
      ${objeto(papel, cor)}${extra}
    </svg>`;
  }
  function el(papel, estado, tam, titulo) { const d = document.createElement('span'); d.className = 'mv-wrap'; d.innerHTML = svg(papel, estado, tam, titulo); return d; }
  // estilos (uma vez)
  if (!document.getElementById('mv-css')) {
    const st = document.createElement('style'); st.id = 'mv-css';
    st.textContent = `.mv{display:inline-block;vertical-align:middle;overflow:visible}
      .mv-parado .mv-olhos{animation:mvPisca 5s infinite;transform-origin:60px 52px}
      .mv-parado .mv-corpo{animation:mvRespira 4s ease-in-out infinite;transform-origin:60px 100px}
      .mv-pensa .mv-corpo{animation:mvBalanca 1.4s ease-in-out infinite;transform-origin:60px 104px}
      .mv-pensa .mv-dots circle{animation:mvPonto 1.2s infinite}
      .mv-pensa .mv-dots circle:nth-child(2){animation-delay:.2s}.mv-pensa .mv-dots circle:nth-child(3){animation-delay:.4s}
      .mv-pensa .mv-ant{animation:mvAnt 1.2s ease-in-out infinite}
      @keyframes mvPisca{0%,94%,100%{transform:scaleY(1)}96%{transform:scaleY(.1)}}
      @keyframes mvRespira{0%,100%{transform:translateY(0)}50%{transform:translateY(-1.5px)}}
      @keyframes mvBalanca{0%,100%{transform:rotate(-3deg)}50%{transform:rotate(3deg)}}
      @keyframes mvPonto{0%,100%{opacity:.25}40%{opacity:1}}
      @keyframes mvAnt{0%,100%{opacity:1}50%{opacity:.4}}
      @media (prefers-reduced-motion:reduce){.mv *{animation:none!important}}
      .mv-fala{display:flex;gap:12px;align-items:flex-start}
      .mv-fala .mv-balao{position:relative;flex:1;min-width:0;padding:10px 12px;border:1px solid var(--line,#E2E8F0);border-radius:12px;background:var(--surface,#fff)}
      .mv-fala .mv-balao::before{content:"";position:absolute;left:-7px;top:16px;width:12px;height:12px;background:inherit;border-left:1px solid var(--line,#E2E8F0);border-bottom:1px solid var(--line,#E2E8F0);transform:rotate(45deg)}`;
    document.head.appendChild(st);
  }
  // "fala" do mascote: mascote + balão com o conteúdo
  function fala(papel, estado, html, tam = 52) { return `<div class="mv-fala">${svg(papel, estado, tam)}<div class="mv-balao">${html}</div></div>`; }
  window.SVMascote = { svg, el, fala, PAPEIS };
})();
