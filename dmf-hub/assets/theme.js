/* Saldovera — tema claro/escuro. Carregado no <head>, antes do CSS pintar, para a tela não piscar.
   Guarda a escolha neste computador (localStorage 'sv.theme': 'light' | 'dark'); sem escolha, segue o
   sistema operacional. O botão fica na barra superior (nav.js chama window.SVTheme.toggle). */
(function () {
  'use strict';
  var KEY = 'sv.theme', root = document.documentElement;
  function saved() { try { return localStorage.getItem(KEY) || ''; } catch (e) { return ''; } }
  function system() { try { return window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light'; } catch (e) { return 'light'; } }
  function current() { return saved() || system(); }
  function apply(t) {
    root.setAttribute('data-theme', t);
    root.style.colorScheme = t;
    var m = document.querySelector('meta[name="color-scheme"]'); if (m) m.setAttribute('content', t);
  }
  apply(current());
  // v1.9.4 (opcional, em avaliação): transição animada entre ferramentas. Liga com ?transicao=1 e
  // desliga com ?transicao=0; a escolha fica neste computador.
  try {
    var tq = new URLSearchParams(location.search).get('transicao');
    if (tq === '1') localStorage.setItem('sv.transicao', '1'); else if (tq === '0') localStorage.removeItem('sv.transicao');
    if (localStorage.getItem('sv.transicao') === '1') {
      var vt = document.createElement('style'); vt.textContent = '@view-transition{navigation:auto}'; document.head.appendChild(vt);
    }
  } catch (e) {}
  // v3.0.182: depois da entrada da tela, nada mais anima ao redesenhar (shell.css: html.sv-pronto)
  try {
    var pronto = function () { setTimeout(function () { root.classList.add('sv-pronto'); }, 700); };
    if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', pronto); else pronto();
  } catch (e) {}
  window.SVTheme = {
    get: current,
    set: function (t) { try { localStorage.setItem(KEY, t); } catch (e) {} apply(t); document.dispatchEvent(new CustomEvent('sv-theme', { detail: t })); },
    toggle: function () { this.set(current() === 'dark' ? 'light' : 'dark'); }
  };
  // v1.9.4 — revelação suave: o conteúdo de <main> só aparece quando os dados da primeira carga
  // chegaram (sem "pulos" de layout na frente do usuário). Sinal genérico: nenhuma requisição em
  // andamento por 80 ms depois que a página terminou de ler o HTML; teto de 0,9 a 1,2 s; a página também
  // pode chamar SVReveal.done(). Volta pelo histórico (bfcache) já chega revelada.
  try {
    root.classList.add('sv-wait');
    var pend = 0, timer = 0, ok = false, inicio = Date.now();
    var reveal = function () {
      if (ok) return; ok = true; clearTimeout(timer);
      requestAnimationFrame(function () {
        root.classList.remove('sv-wait'); root.classList.add('sv-in');
        setTimeout(function () { root.classList.remove('sv-in'); }, 400);
      });
    };
    var calmo = function () {
      clearTimeout(timer);
      if (ok) return;
      if (Date.now() - inicio > 900) { reveal(); return; }
      timer = setTimeout(function () { if (!pend && document.readyState !== 'loading') reveal(); else calmo(); }, 80);
    };
    var f0 = window.fetch;
    if (f0) window.fetch = function () {
      pend++; clearTimeout(timer);
      var fim = function () { pend = Math.max(0, pend - 1); calmo(); };
      return f0.apply(this, arguments).then(function (r) { fim(); return r; }, function (e) { fim(); throw e; });
    };
    document.addEventListener('DOMContentLoaded', calmo);
    setTimeout(reveal, 1200);                        // nunca deixa a tela presa
    window.addEventListener('pageshow', function (e) { if (e.persisted) reveal(); });
    window.SVReveal = { done: reveal };
  } catch (e) { root.classList.remove('sv-wait'); }
  // outra aba trocou o tema: acompanha
  window.addEventListener('storage', function (e) { if (e.key === KEY) apply(current()); });
  try { window.matchMedia('(prefers-color-scheme: dark)').addEventListener('change', function () { if (!saved()) apply(system()); }); } catch (e) {}
})();
