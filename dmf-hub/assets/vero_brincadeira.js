/* Saldovera v3.0.108 — "Vero voando" (brincadeira do administrador; não confundir com vero_voo.js, a Vero do modo escuro). Enquanto o administrador deixar ligado (Usuários e acessos), o Vero voa pela tela
   desta pessoa — para cima, para baixo e para os lados — chamando-a pelo nome. Desligado, ele vai embora. É só uma
   brincadeira: não mexe em nada. A mesma consulta leve avisa ao administrador que a pessoa está online. */
(function () {
  'use strict';
  if (window.__veroVoo) return; window.__veroVoo = true;
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const rnd = (a, b) => a + Math.random() * (b - a);
  const T = 104;
  let voo = null, falhas = 0;

  const precisaMascote = () => window.SVMascote ? Promise.resolve() : new Promise(ok => {
    const s = document.createElement('script'); s.src = '/assets/mascote.js'; s.onload = ok; s.onerror = ok; document.head.appendChild(s); });

  function css() {
    if (document.getElementById('vv-css')) return;
    const st = document.createElement('style'); st.id = 'vv-css';
    st.textContent = `.vv-box{position:fixed;left:0;top:0;width:${T}px;height:${T}px;z-index:2147483000;will-change:transform;pointer-events:none;filter:drop-shadow(0 10px 14px rgba(10,42,51,.28))}
      .vv-asas{animation:vvBate .16s ease-in-out infinite alternate;transform-origin:50% 60%}
      @keyframes vvBate{from{transform:scaleX(1) translateY(0)}to{transform:scaleX(.84) translateY(-7px)}}
      .vv-fala{position:absolute;left:50%;bottom:calc(100% + 4px);transform:translateX(-50%);white-space:nowrap;background:#fff;color:#B03A26;border:2px solid #F2A541;border-radius:14px;padding:6px 12px;
        font:800 17px/1.1 Inter,"Segoe UI",system-ui,sans-serif;letter-spacing:.02em;box-shadow:0 8px 20px rgba(10,42,51,.18);animation:vvGrita .5s ease-in-out infinite alternate}
      @keyframes vvGrita{from{transform:translateX(-50%) scale(1)}to{transform:translateX(-50%) scale(1.12)}}
      .vv-rastro{position:fixed;z-index:2147482999;width:10px;height:10px;border-radius:50%;pointer-events:none}`;
    document.head.appendChild(st);
  }

  async function comeca(frase) {
    await precisaMascote(); const M = window.SVMascote; if (!M || voo) return;
    css();
    const box = document.createElement('div'); box.className = 'vv-box'; box.setAttribute('aria-hidden', 'true');
    box.innerHTML = `<div class="vv-fala">${esc(frase)}</div><div class="vv-asas">${M.desenho('pronto', T)}</div>`;
    document.body.appendChild(box);
    voo = { box, pos: [-T - 20, rnd(.2, .6) * innerHeight], anim: null, parar: false };
    const cores = ['#F2A541', '#2C7F92', '#1C7B51', '#E08E2B', '#5D4BB8'];
    voo.rastro = setInterval(() => {
      const b = box.getBoundingClientRect(), d = document.createElement('i');
      d.className = 'vv-rastro'; d.style.left = (b.left + T / 2) + 'px'; d.style.top = (b.top + T * .75) + 'px'; d.style.background = cores[Math.floor(Math.random() * cores.length)];
      document.body.appendChild(d);
      d.animate([{ transform: 'translate(0,0) scale(1)', opacity: .9 }, { transform: `translate(${rnd(-30, 30)}px,${rnd(20, 60)}px) scale(.2)`, opacity: 0 }], { duration: 900, easing: 'ease-out' }).onfinish = () => d.remove();
    }, 80);
    proximo();
  }

  // um trecho de voo por vez: subida, mergulho, rasante de lado ou looping — e emenda no próximo enquanto estiver ligado
  function proximo() {
    if (!voo || voo.parar) return;
    const W = innerWidth - T, H = innerHeight - T, [x0, y0] = voo.pos, pts = [[x0, y0]];
    const tipo = ['sobe', 'desce', 'lado', 'loop', 'zigue'][Math.floor(Math.random() * 5)];
    if (tipo === 'sobe') pts.push([rnd(0, W), rnd(0, H * .15)]);
    else if (tipo === 'desce') pts.push([rnd(0, W), rnd(H * .8, H)]);
    else if (tipo === 'lado') pts.push([x0 < W / 2 ? rnd(W * .8, W) : rnd(0, W * .2), rnd(H * .2, H * .8)]);
    else if (tipo === 'zigue') { let x = x0; const dir = x0 < W / 2 ? 1 : -1; for (let i = 0; i < 4; i++) { x = Math.max(0, Math.min(W, x + dir * W * .2)); pts.push([x, i % 2 ? rnd(0, H * .25) : rnd(H * .75, H)]); } }
    else { const cx = Math.max(120, Math.min(W - 120, x0)), cy = Math.max(120, Math.min(H - 120, y0)), r = Math.min(W, H) * .16;
      for (let a = 30; a <= 360; a += 30) pts.push([cx + r * Math.sin(a * Math.PI / 180), cy + r - r * Math.cos(a * Math.PI / 180)]); }
    const frames = pts.map((p, i) => { const q = pts[i + 1] || p, prev = pts[i - 1] || p, dx = (q[0] - prev[0]) || 1, dy = q[1] - prev[1];
      const ang = Math.max(-40, Math.min(40, Math.atan2(dy, Math.abs(dx)) * 180 / Math.PI * .6));
      return { transform: `translate(${p[0]}px,${p[1]}px) rotate(${ang}deg)`, offset: i / (pts.length - 1) }; });
    let dist = 0; for (let i = 1; i < pts.length; i++) dist += Math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1]);
    voo.anim = voo.box.animate(frames, { duration: Math.max(900, dist / .75), easing: 'ease-in-out', fill: 'forwards' });
    voo.pos = pts[pts.length - 1];
    voo.anim.onfinish = proximo;
  }

  function termina() {
    if (!voo) return;
    const v = voo; voo = null; v.parar = true; clearInterval(v.rastro);
    if (v.anim) v.anim.cancel();
    const [x, y] = v.pos;
    v.box.querySelector('.vv-fala').textContent = 'Tchau!';
    v.box.animate([{ transform: `translate(${x}px,${y}px)` }, { transform: `translate(${innerWidth + 80}px,${-T - 80}px) rotate(-20deg)` }], { duration: 1200, easing: 'ease-in', fill: 'forwards' })
      .onfinish = () => v.box.remove();
  }

  async function pergunta() {
    try {
      const r = await fetch(`/api/v31/vero/meu?p=${encodeURIComponent(location.pathname)}&v=${document.hidden ? 0 : 1}`, { credentials: 'same-origin', cache: 'no-store' });
      if (!r.ok) { if (++falhas > 8) clearInterval(timer); return; }
      falhas = 0;
      const j = await r.json();
      if (j.voar && !voo && !document.hidden) comeca(j.frase || `${j.nome}! ${j.nome}!`);
      else if (!j.voar && voo) termina();
    } catch (_) {}
  }
  const timer = setInterval(pergunta, 4000);
  setTimeout(pergunta, 1200);
  document.addEventListener('visibilitychange', () => { if (!document.hidden) pergunta(); });
  window.SVVeroBrincadeira = { comeca, termina };     // teste na própria tela: SVVeroBrincadeira.comeca('ADRIANO')
})();
