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
  window.SVTheme = {
    get: current,
    set: function (t) { try { localStorage.setItem(KEY, t); } catch (e) {} apply(t); document.dispatchEvent(new CustomEvent('sv-theme', { detail: t })); },
    toggle: function () { this.set(current() === 'dark' ? 'light' : 'dark'); }
  };
  // outra aba trocou o tema: acompanha
  window.addEventListener('storage', function (e) { if (e.key === KEY) apply(current()); });
  try { window.matchMedia('(prefers-color-scheme: dark)').addEventListener('change', function () { if (!saved()) apply(system()); }); } catch (e) {}
})();
