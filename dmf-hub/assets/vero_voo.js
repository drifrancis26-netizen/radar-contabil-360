/* Saldovera v3.0.30 — a Vero no modo escuro.
   Ligou o modo escuro: a Vero entra voando, faz uma curva pela tela, pousa num galho no canto e dorme
   (olhos fechados, "z z z", respiração lenta). Clique nela: acorda, olha, diz algo e volta a dormir.
   Voltou ao modo claro: acorda e sai voando. Abrindo uma tela já no modo escuro, ela aparece dormindo no galho.
   Respeita "Mostrar mascote" (tela Agentes) e "reduzir movimento" do sistema (aparece e some sem voo).
   Não cobre a tela: só a coruja recebe clique; sobe acima de rodapés fixos; some na impressão e em tela estreita. */
(function () {
  'use strict';
  if (window.SVVoo) return;
  const ativo = () => { try { return localStorage.getItem('sv.mascote') !== 'off'; } catch (_) { return true; } };
  const escuro = () => document.documentElement.dataset.theme === 'dark';
  const reduz = () => { try { return matchMedia('(prefers-reduced-motion: reduce)').matches; } catch (_) { return false; } };
  const W = 112, H = 92, MARGEM = 26;
  const FRASES = ['Psiu… só um cochilo. Estou de olho no saldo.', 'Tudo conferido por aqui.', 'Débito igual a crédito? Então posso dormir.',
    'Coruja também fecha o mês.', 'Me acorde se o saldo não bater.', 'Boa noite de trabalho!'];
  const c = { corpo: '#2C7F92', asa: '#1E6474', ventre: '#F3EBDD', pinta: '#D8CBB4', disco: '#F7F1E6', olho: '#F2A541', pupila: '#0A2A33',
    bico: '#E08E2B', sobr: '#FFFFFF', perna: '#B9935F', galho: '#6B4F2F', folha: '#3F8F5A' };
  const lx = 46, rx = 74, ey = 50;
  const pup = (x) => `<circle cx="${x}" cy="${ey}" r="10.5" fill="${c.olho}"/><circle cx="${x}" cy="${ey + 1}" r="5.6" fill="${c.pupila}"/><circle cx="${x + 2.2}" cy="${ey - 1.4}" r="2" fill="#fff"/>`;
  const SVG = `<svg viewBox="-34 -6 188 150" width="${W}" height="${H}" aria-hidden="true" focusable="false">
    <g class="vv-galho"><path d="M-30 128 C 20 122, 90 126, 150 120" stroke="${c.galho}" stroke-width="7" stroke-linecap="round" fill="none"/>
      <path d="M118 122 q14 -16 30 -14 q-12 14 -30 14z M-6 126 q-10 -14 -26 -12 q8 13 26 12z" fill="${c.folha}"/></g>
    <ellipse class="vv-sombra" cx="60" cy="124" rx="24" ry="3" fill="#000" opacity=".25"/>
    <g class="vv-pernas" stroke="${c.perna}" stroke-width="3.6" stroke-linecap="round" fill="none"><path d="M50 108v14M50 122h-6M50 122h6"/><path d="M70 108v14M70 122h-6M70 122h6"/></g>
    <g class="vv-ave">
      <g class="vv-asa-e"><path d="M36 62 C 14 40, -14 40, -30 54 C -12 58, 4 70, 32 80 Z" fill="${c.asa}"/></g>
      <g class="vv-asa-d"><path d="M84 62 C 106 40, 134 40, 150 54 C 132 58, 116 70, 88 80 Z" fill="${c.asa}"/></g>
      <g class="vv-corpo">
        <path d="M60 14c24 0 40 17 40 42c0 30-14 54-40 54S20 86 20 56c0-25 16-42 40-42z" fill="${c.corpo}"/>
        <path d="M60 64c14 0 24 10 24 24c0 13-10 20-24 20s-24-7-24-20c0-14 10-24 24-24z" fill="${c.ventre}"/>
        <g fill="${c.pinta}"><circle cx="52" cy="80" r="2"/><circle cx="64" cy="76" r="2"/><circle cx="58" cy="90" r="2"/><circle cx="70" cy="88" r="2"/><circle cx="48" cy="94" r="2"/></g>
        <g class="vv-dobrada"><path d="M31 64q-12 12-6 34q10-6 12-22z" fill="${c.asa}"/><path d="M89 64q12 12 6 34q-10-6-12-22z" fill="${c.asa}"/></g>
        <ellipse cx="${lx}" cy="${ey}" rx="17" ry="16" fill="${c.disco}"/><ellipse cx="${rx}" cy="${ey}" rx="17" ry="16" fill="${c.disco}"/>
        <g class="vv-abertos">${pup(lx)}${pup(rx)}</g>
        <g class="vv-fechados" stroke="${c.pupila}" stroke-width="3.6" fill="none" stroke-linecap="round"><path d="M${lx - 8} ${ey}q8 7 16 0"/><path d="M${rx - 8} ${ey}q8 7 16 0"/></g>
        <path d="M${lx - 11} ${ey - 14}q10-5 20 0M${rx - 9} ${ey - 14}q10-5 20 0" stroke="${c.sobr}" stroke-width="4.5" fill="none" stroke-linecap="round"/>
        <path d="M56 60l4 8 4-8q-4-2-8 0z" fill="${c.bico}"/>
        <g class="vv-contador">
          <path d="M26 30 Q60 4 94 30 L98 36 Q60 20 22 36 Z" fill="#2E9E5B" opacity=".92"/>
          <path d="M22 36 Q60 20 98 36" stroke="#1F6E40" stroke-width="2" fill="none"/>
          <path d="M44 66 L60 74 L76 66 L72 62 L60 68 L48 62 Z" fill="#FFFFFF"/>
          <path d="M57 72 L63 72 L66 78 L62 96 L60 99 L58 96 L54 78 Z" fill="#B23A3A"/>
          <path d="M57 72 L63 72 L61.5 76 L58.5 76 Z" fill="#8C2B2B"/>
          <rect x="68" y="80" width="11" height="12" rx="1.5" fill="#FFFFFF" stroke="#C9BFAE" stroke-width="1"/>
          <rect x="70" y="74" width="2.2" height="9" fill="#2F6FB0"/><rect x="73.5" y="75" width="2.2" height="8" fill="#B23A3A"/><rect x="77" y="76" width="1.8" height="7" fill="#12242B"/>
          <circle cx="${lx}" cy="${ey}" r="14" fill="rgba(255,255,255,.12)" stroke="#12242B" stroke-width="4.2"/>
          <circle cx="${rx}" cy="${ey}" r="14" fill="rgba(255,255,255,.12)" stroke="#12242B" stroke-width="4.2"/>
          <path d="M${lx + 14} ${ey - 2} Q60 ${ey - 8} ${rx - 14} ${ey - 2}" stroke="#12242B" stroke-width="4" fill="none"/>
          <rect x="56.5" y="${ey - 9}" width="7" height="5" rx="1" fill="#FFFFFF" transform="rotate(-8 60 ${ey - 6})"/>
          <path d="M${lx - 14} ${ey - 2} L${lx - 22} ${ey - 6} M${rx + 14} ${ey - 2} L${rx + 22} ${ey - 6}" stroke="#12242B" stroke-width="3.2" stroke-linecap="round"/>
        </g>
      </g>
    </g>
    <g class="vv-z" fill="${c.olho}" font-family="Georgia,serif" font-weight="700"><text x="96" y="22" font-size="15">z</text><text x="108" y="8" font-size="19">z</text><text x="122" y="-6" font-size="23">z</text></g>
  </svg>`;

  const css = `#svVero{position:fixed;left:0;top:0;z-index:60;width:${W}px;height:${H}px;pointer-events:none;will-change:transform;opacity:0;transition:opacity .4s}
    #svVero.on{opacity:1}
    #svVero.on[data-sobre-texto]:not(:hover){opacity:.28}#svVero.on[data-afasta]{opacity:.12}#svVero[data-afasta] button{pointer-events:none}
    #svVero button{all:unset;display:block;cursor:pointer;pointer-events:auto;border-radius:50%}
    #svVero button:focus-visible{outline:2px solid #F2A541;outline-offset:2px}
    #svVero svg{display:block;overflow:visible;filter:drop-shadow(0 6px 10px rgba(0,0,0,.35))}
    #svVero .vv-galho,#svVero .vv-sombra,#svVero .vv-z,#svVero .vv-fechados,#svVero .vv-dobrada{opacity:0;transition:opacity .35s}
    #svVero.pousada .vv-galho,#svVero.pousada .vv-sombra,#svVero.pousada .vv-dobrada{opacity:1}
    #svVero.pousada .vv-asa-e,#svVero.pousada .vv-asa-d{opacity:0;transition:opacity .2s}
    #svVero.voando .vv-pernas{transform:translateY(-8px) scaleY(.5);transform-origin:60px 108px}
    #svVero.voando .vv-asa-e{transform-origin:36px 64px;animation:vvBateE .26s ease-in-out infinite alternate}
    #svVero.voando .vv-asa-d{transform-origin:84px 64px;animation:vvBateD .26s ease-in-out infinite alternate}
    #svVero.dormindo .vv-abertos{opacity:0}#svVero.dormindo .vv-fechados{opacity:1}
    #svVero.dormindo .vv-corpo{animation:vvRespira 3.6s ease-in-out infinite;transform-origin:60px 110px}
    #svVero.dormindo .vv-z{opacity:1}
    #svVero.dormindo .vv-z text{animation:vvZ 3.2s ease-in-out infinite;opacity:0}
    #svVero.dormindo .vv-z text:nth-child(2){animation-delay:.9s}#svVero.dormindo .vv-z text:nth-child(3){animation-delay:1.8s}
    #svVero.acordada .vv-corpo{animation:vvOlha 1.6s ease-in-out}
    #svVero .vv-fala{position:absolute;right:${W - 18}px;bottom:${H - 10}px;width:max-content;max-width:230px;padding:8px 12px;border-radius:12px 12px 2px 12px;
      background:#F7F1E6;color:#0A2A33;font:500 13px/1.35 system-ui,sans-serif;box-shadow:0 6px 18px rgba(0,0,0,.35);opacity:0;transform:translateY(6px);transition:opacity .25s,transform .25s;pointer-events:none}
    #svVero .vv-fala.on{opacity:1;transform:none}
    #svVero .vv-contador{opacity:0;transition:opacity .3s}
    #svVero.contador .vv-contador{opacity:1}
    #svVero.contador .vv-fala{max-width:280px;font-size:14px;padding:10px 14px}
    #svVero.contador .vv-fala b{display:block;font-size:15px;margin-bottom:2px}
    #svVero.contador.saudando .vv-corpo{animation:vvAceno 1.3s ease-in-out 2;transform-origin:60px 110px}
    @keyframes vvAceno{0%,100%{transform:rotate(0)}25%{transform:rotate(-8deg) translateY(-3px)}75%{transform:rotate(7deg)}}
    @keyframes vvBateE{from{transform:rotate(-38deg)}to{transform:rotate(26deg)}}
    @keyframes vvBateD{from{transform:rotate(38deg)}to{transform:rotate(-26deg)}}
    @keyframes vvRespira{0%,100%{transform:scale(1)}50%{transform:scale(1.025,.985)}}
    @keyframes vvZ{0%{opacity:0;transform:translate(0,6px)}30%{opacity:1}100%{opacity:0;transform:translate(6px,-10px)}}
    @keyframes vvOlha{0%,100%{transform:rotate(0)}30%{transform:rotate(-7deg)}65%{transform:rotate(6deg)}}
    @media print{#svVero{display:none!important}}
    @media (max-width:760px){#svVero.pousada{display:none}}`;

  let el, btn, fala, estado = 'fora', anim = 0, timer = 0;

  function montar() {
    if (el) return;
    const st = document.createElement('style'); st.id = 'svVeroCss'; st.textContent = css; document.head.appendChild(st);
    el = document.createElement('div'); el.id = 'svVero';
    el.innerHTML = `<div class="vv-fala" role="status" aria-live="polite"></div><button type="button" aria-label="Vero, a coruja do Saldovera, dormindo. Clique para acordar.">${SVG}</button>`;
    document.body.appendChild(el);
    btn = el.querySelector('button'); fala = el.querySelector('.vv-fala');
    btn.addEventListener('click', acordar);
  }

  // rodapé fixo (barra de seleção, rodapé de conferência…) no canto inferior direito: pousa acima dele
  function baseInferior() {
    let base = MARGEM;
    try {
      for (const x of [window.innerWidth - 70, window.innerWidth - 300]) {
        for (let n of document.elementsFromPoint(x, window.innerHeight - 6)) {
          if (el && el.contains(n)) continue;
          for (; n && n !== document.body; n = n.parentElement) {
            const cs = getComputedStyle(n);
            if (cs.position === 'fixed' && cs.display !== 'none' && cs.visibility !== 'hidden') {
              const r = n.getBoundingClientRect();
              if (r.height < window.innerHeight / 2) base = Math.max(base, window.innerHeight - r.top + 10);
              break;
            }
          }
        }
      }
    } catch (_) { /* navegador sem elementsFromPoint: fica na margem */ }
    return base;
  }
  const poleiro = () => ({ x: window.innerWidth - W - MARGEM, y: window.innerHeight - H - baseInferior() });
  const por = (p, ang) => { el.style.transform = `translate(${p.x}px,${p.y}px) rotate(${ang || 0}deg)`; };

  function voar(p0, p1, p2, p3, ms, fim) {
    cancelAnimationFrame(anim);
    const t0 = performance.now();
    const bez = (a, b, c2, d, t) => (1 - t) ** 3 * a + 3 * (1 - t) ** 2 * t * b + 3 * (1 - t) * t * t * c2 + t ** 3 * d;
    const passo = agora => {
      let t = Math.min(1, (agora - t0) / ms);
      const e = t < .5 ? 2 * t * t : 1 - (-2 * t + 2) ** 2 / 2;              // suave no começo e no pouso
      const x = bez(p0.x, p1.x, p2.x, p3.x, e), y = bez(p0.y, p1.y, p2.y, p3.y, e) + Math.sin(e * Math.PI * 7) * 7 * (1 - e);
      const e2 = Math.min(1, e + .02);
      const dx = bez(p0.x, p1.x, p2.x, p3.x, e2) - x, dy = bez(p0.y, p1.y, p2.y, p3.y, e2) - y;
      const ang = Math.max(-16, Math.min(16, Math.atan2(dy, Math.abs(dx) + .001) * 57.3 * .6));
      por({ x, y }, ang * (1 - e * e));
      if (t < 1) anim = requestAnimationFrame(passo); else fim && fim();
    };
    anim = requestAnimationFrame(passo);
  }

  let emSaudacao = false;
  function pousar(comVoo) {
    if (!ativo() || !escuro() || emSaudacao) return;
    montar(); clearTimeout(timer);
    const alvo = poleiro();
    el.classList.add('on');
    if (!comVoo || reduz()) { el.className = 'on pousada dormindo'; por(alvo); estado = 'dormindo'; return; }
    estado = 'voando'; el.className = 'on voando';
    const w = window.innerWidth, h = window.innerHeight;
    voar({ x: -W - 20, y: h * .22 }, { x: w * .3, y: -h * .08 }, { x: w * .72, y: h * .55 }, alvo, 3000, () => {
      el.className = 'on pousada'; por(alvo); estado = 'pousada';
      timer = setTimeout(() => { el.classList.add('dormindo'); estado = 'dormindo'; }, 900);
    });
  }

  function partir() {
    if (!el || estado === 'fora') return;
    clearTimeout(timer); fala.classList.remove('on');
    const ini = poleiro();
    if (reduz()) { el.className = ''; estado = 'fora'; return; }
    el.className = 'on pousada acordada'; estado = 'acordando';
    timer = setTimeout(() => {
      el.className = 'on voando'; estado = 'voando';
      const w = window.innerWidth;
      voar(ini, { x: ini.x - 140, y: ini.y - 180 }, { x: w * .78, y: 40 }, { x: w + 60, y: -H - 60 }, 1900, () => { el.className = ''; estado = 'fora'; });
    }, 650);
  }

  function acordar() {
    if (estado !== 'dormindo') return;
    clearTimeout(timer);
    el.className = 'on pousada acordada'; estado = 'acordada';
    fala.textContent = FRASES[Math.floor(Math.random() * FRASES.length)]; fala.classList.add('on');
    btn.setAttribute('aria-label', 'Vero, a coruja do Saldovera, acordada.');
    timer = setTimeout(() => {
      fala.classList.remove('on'); el.classList.remove('acordada'); el.classList.add('dormindo'); estado = 'dormindo';
      btn.setAttribute('aria-label', 'Vero, a coruja do Saldovera, dormindo. Clique para acordar.');
    }, 3200);
  }

  function reposicionar() { if (el && (estado === 'dormindo' || estado === 'pousada' || estado === 'acordada')) { por(poleiro()); sobreTexto(); } }
  // v3.0.186: pousada em cima de texto da página (cartão, tabela), a Vero fica translúcida para o texto continuar legível;
  //   com o mouse nela, volta inteira
  function sobreTexto() {
    if (!el) return;
    const r = el.getBoundingClientRect(); let tem = false;
    try {
      for (const [x, y] of [[r.left + r.width * .3, r.top + r.height * .4], [r.left + r.width * .5, r.top + r.height * .6], [r.left + r.width * .7, r.top + r.height * .4]]) {
        tem = document.elementsFromPoint(x, y).some(n => !el.contains(n) && n !== document.body && n !== document.documentElement &&
          [...n.childNodes].some(t => t.nodeType === 3 && t.textContent.trim()));
        if (tem) break;
      }
    } catch (_) {}
    if (tem) el.dataset.sobreTexto = '1'; else delete el.dataset.sobreTexto;
  }
  window.addEventListener('scroll', () => { clearTimeout(sobreTexto.t); sobreTexto.t = setTimeout(sobreTexto, 150); }, { passive: true });

  document.addEventListener('sv-theme', ev => { (ev.detail === 'dark' ? pousar(true) : partir()); });
  document.addEventListener('sv-mascote', () => { if (!ativo()) { if (el) { el.className = ''; estado = 'fora'; } } else if (escuro()) pousar(false); });
  window.addEventListener('resize', reposicionar);
  setInterval(reposicionar, 2500);                     // rodapé fixo que aparece ou some depois
  // v3.0.138: pousada sobre um botão, link ou campo da página, a Vero fica quase transparente e deixa o clique passar
  //   enquanto o mouse estiver ali (em área vazia ela continua clicável)
  let afRaf = 0;
  document.addEventListener('mousemove', ev => {
    if (afRaf || !el) return;
    afRaf = requestAnimationFrame(() => {
      afRaf = 0;
      if (!el || !/pousada/.test(el.className)) { if (el) delete el.dataset.afasta; return; }
      const r = el.getBoundingClientRect(), x = ev.clientX, y = ev.clientY;
      const perto = x >= r.left - 8 && x <= r.right + 8 && y >= r.top - 8 && y <= r.bottom + 8;
      let sob = false;
      if (perto) {
        try { sob = document.elementsFromPoint(x, y).some(n => !el.contains(n) && n.closest && n.closest('a,button,input,select,textarea,label,summary,[role=button],[role=radio],[role=tab],tr[tabindex]')); } catch (_) {}
      }
      if (sob) el.dataset.afasta = '1'; else delete el.dataset.afasta;
    });
  }, { passive: true });
  const iniciar = () => { if (escuro()) setTimeout(() => pousar(false), 500); };
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', iniciar); else iniciar();
  // v3.0.49: saudação ao entrar. Veste a roupa de contador (viseira verde, óculos de aro grosso, gravata, caneta no bolso),
  //   acorda (modo escuro) ou chega voando (modo claro), fala e depois volta a dormir ou vai embora. Devolve false se não puder
  //   aparecer (mascote desligada ou tela estreita): quem chamou mostra outra coisa.
  function saudar(titulo, frase, ms) {
    if (!ativo() || window.innerWidth <= 760) return false;
    montar(); clearTimeout(timer); cancelAnimationFrame(anim); emSaudacao = true;
    const dur = ms || 5200, alvo = poleiro(), claro = !escuro();
    const falar = () => {
      el.className = 'on pousada acordada contador saudando'; estado = 'acordada'; por(alvo);
      fala.innerHTML = ''; const b = document.createElement('b'); b.textContent = titulo; fala.append(b, document.createTextNode(frase)); fala.classList.add('on');
      btn.setAttribute('aria-label', 'Vero, a coruja do Saldovera, de contadora: ' + titulo + ' ' + frase);
      timer = setTimeout(() => {
        fala.classList.remove('on'); el.classList.remove('contador', 'saudando'); emSaudacao = false;
        if (claro || !escuro()) { setTimeout(partir, 300); return; }
        el.classList.remove('acordada'); el.classList.add('dormindo'); estado = 'dormindo';
        btn.setAttribute('aria-label', 'Vero, a coruja do Saldovera, dormindo. Clique para acordar.');
      }, dur);
    };
    if (estado === 'dormindo' || estado === 'pousada' || estado === 'acordada' || reduz()) { el.classList.add('on'); falar(); return true; }
    const w = window.innerWidth, h = window.innerHeight;
    el.className = 'on voando contador'; estado = 'voando';
    voar({ x: -W - 20, y: h * .3 }, { x: w * .35, y: h * .05 }, { x: w * .75, y: h * .5 }, alvo, 2200, falar);
    return true;
  }

  window.SVVoo = { pousar, partir, acordar, saudar, estado: () => estado };
})();
