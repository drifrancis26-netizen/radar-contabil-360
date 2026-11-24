/* Saldovera v3.0.49 — saudação ao entrar (sugestão do escritório).
   Aparece uma vez: logo depois do login (modo online) ou na primeira abertura do dia (modo local).
   Pelo horário do computador: bom dia / boa tarde / boa noite, com uma frase curta. Some sozinha em 5 s ou no clique,
   respeita "reduzir movimento" do sistema e não cobre nada importante (canto superior direito, não bloqueia a tela). */
(function () {
  if (window.__svSaud) return; window.__svSaud = 1;
  if (/^\/(entrar|ativar|redefinir)/.test(location.pathname)) return;
  // v3.0.191: só nas telas de entrada (lista de empresas e painel). Nas telas de trabalho ela cobria linhas da tabela;
  //   quem entra direto numa delas recebe o cumprimento quando voltar ao painel.
  if (!/^\/(inicio|empresa|carteira)$/.test(location.pathname)) return;   // v3.0.195: na lista de empresas a faixa de abertura já cumprimenta
  let nome = null, hoje = new Date().toISOString().slice(0, 10);
  try {
    const v = sessionStorage.getItem('sv.saudar');               // gravado pela tela de entrar
    if (v !== null) { nome = v; sessionStorage.removeItem('sv.saudar'); }
    else if (localStorage.getItem('sv.saudacao.dia') !== hoje) nome = '';
    else return;
    localStorage.setItem('sv.saudacao.dia', hoje);
  } catch (_) { return; }
  const h = new Date().getHours();
  const [oi, frases] = h >= 5 && h < 12 ? ['Bom dia', ['bora conciliar!', 'café na mão e extrato na tela.', 'que o saldo feche de primeira hoje.']]
    : h >= 12 && h < 18 ? ['Boa tarde', ['vamos economizar tempo.', 'bora fechar mais um mês.', 'o banco espera, o Saldovera confere.']]
    : ['Boa noite', ['hora extra? A gente acelera.', 'só mais uma conciliação.', 'o saldo confere, você descansa.']];
  const primeiro = String(nome || '').trim().split(/\s+/)[0];
  const quem = primeiro ? primeiro.charAt(0).toUpperCase() + primeiro.slice(1).toLowerCase() : 'contador(a)';
  const frase = frases[Math.floor(Math.random() * frases.length)];
  const esc = s => String(s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);
  const css = document.createElement('style');
  css.textContent = `
  .sv-saud{position:fixed;top:72px;right:24px;z-index:9000;display:flex;align-items:center;gap:12px;max-width:min(380px,calc(100vw - 32px));
    padding:12px 16px 12px 12px;border-radius:14px;background:var(--surface,#fff);color:var(--ink,#1d2b2b);border:1px solid var(--line,#e5e1d8);
    box-shadow:0 12px 32px rgba(0,0,0,.18);cursor:pointer;font:inherit;text-align:left;
    animation:svSaudIn .28s cubic-bezier(.2,.7,.2,1) both}
  .sv-saud.sai{animation:svSaudOut .35s ease-in both}
  @media (max-width:760px){.sv-saud{top:auto;bottom:16px;right:16px;left:16px;max-width:none}}   /* v3.0.150: no celular não cobre o título */
  .sv-saud img{width:38px;height:38px;flex:none}
  .sv-saud b{display:block;font-size:1.02rem;letter-spacing:-.01em}
  .sv-saud span{display:block;font-size:.88rem;color:var(--ink-2,#5b6666);margin-top:2px}
  @keyframes svSaudIn{from{opacity:0;transform:translateY(-8px)}to{opacity:1;transform:none}}
  @keyframes svSaudOut{to{opacity:0;transform:translateY(-10px)}}
  @keyframes svSaudAceno{0%,100%{transform:rotate(0)}25%{transform:rotate(-12deg)}75%{transform:rotate(10deg)}}
  @media (prefers-reduced-motion:reduce){.sv-saud,.sv-saud img,.sv-saud.sai{animation:none}}
  @media print{.sv-saud{display:none}}`;
  const mostrar = () => {
    document.head.appendChild(css);
    const el = document.createElement('button');
    el.type = 'button'; el.className = 'sv-saud'; el.setAttribute('role', 'status'); el.setAttribute('aria-live', 'polite');
    el.title = 'Fechar';
    el.innerHTML = `<img src="/assets/brand/saldovera-simbolo-512.png" alt=""><div><b>${esc(oi)}, ${esc(quem)}!</b><span>${esc(frase.charAt(0).toUpperCase() + frase.slice(1))}</span></div>`;
    let fim = null;
    const fechar = () => { clearTimeout(fim); el.classList.add('sai'); setTimeout(() => el.remove(), 380); };
    el.onclick = fechar; document.body.appendChild(el); fim = setTimeout(fechar, 5000);
  };
  // v3.0.49: quem dá a saudação é a Vero de contadora (vero_voo.js); o cartão só aparece se ela não puder (mascote desligada,
  //   tela estreita ou script ausente)
  const titulo = `${oi}, ${quem}!`, texto = frase.charAt(0).toUpperCase() + frase.slice(1);
  let tent = 0;
  const tentar = () => {
    if (window.SVVoo && window.SVVoo.saudar) { if (!window.SVVoo.saudar(titulo, texto)) mostrar(); return; }
    if (++tent < 20) setTimeout(tentar, 150); else mostrar();
  };
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', () => setTimeout(tentar, 500)); else setTimeout(tentar, 500);
})();
