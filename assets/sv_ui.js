/* Saldovera v3.0.220 — UI compartilhada.
   window.SVToast(msg, tipo) — toast único: sucesso 4,5s, erro 9s, role=alert, fecha por clique.
   window.SVPergunta(titulo, rotulo, valor) — substitui prompt(): diálogo com campo, devolve string|null.
   window.SVConfirmaInput — alias de SVPergunta.
   window.SVBusy(btn, texto) — desabilita o botão e mostra spinner + texto ("Gerando…"); devolve restaurar().
   window.SVTrap(container) — foco preso em drawer/dialog, Esc fecha e devolve o foco.
   window.SVListNav(lista, itens) — setas ↑/↓ + Espaço/Enter em listas (role=listbox).
   window.SVEstado(el, {vazio, erro, carregando}) — vazio/erro/carregando únicos (.sv-vazio/.sv-erro/.sv-esqueleto).
   Carregado pelo nav.js, depois de confirma.js. Não mexe em dados, cálculos ou rotas. */
(function () {
  'use strict';
  var esc = function (s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]; }); };
  var D_OK = 4500, D_ERR = 9000;
  function toast(msg, tipo, acao) {
    tipo = tipo === 'erro' || tipo === 'err' ? 'erro' : 'ok';
    var velho = document.querySelector('.toast');
    if (velho) velho.remove();
    var t = document.createElement('div');
    t.className = 'toast ' + (tipo === 'erro' ? 'err' : 'ok');
    t.setAttribute('role', 'alert');
    t.innerHTML = '<span></span>' + (acao ? ' <button type="button" class="btn link" data-toast-act></button>' : '') + '<span data-toast-close aria-hidden="true">×</span>';
    t.querySelector('span').textContent = msg;
    if (acao) { var b = t.querySelector('[data-toast-act]'); b.textContent = acao.rotulo || 'Desfazer'; b.onclick = function (e) { e.stopPropagation(); t.remove(); if (acao.aoClicar) acao.aoClicar(); }; }
    t.addEventListener('click', function () { t.remove(); });
    document.body.appendChild(t);
    setTimeout(function () { if (t.isConnected) t.remove(); }, tipo === 'erro' ? D_ERR : D_OK);
    return t;
  }
  window.SVToast = toast;
  // Compat: telas antigas definiam toast() local com durações diferentes — o global unifica.
  if (!window.toast) window.toast = function (m, e) { toast(m, e ? 'erro' : 'ok'); };

  function pergunta(titulo, rotulo, valorInicial) {
    return new Promise(function (resolve) {
      if (!window.HTMLDialogElement) { resolve(window.prompt(titulo + (rotulo ? '\n' + rotulo : ''), valorInicial || '')); return; }
      var d = document.createElement('dialog');
      d.className = 'dialog sv-conf';
      d.innerHTML = '<form method="dialog"><h2>' + esc(titulo) + '</h2>' +
        (rotulo ? '<label class="fld">' + esc(rotulo) + '<input name="v" value="' + esc(valorInicial || '') + '"></label>' : '') +
        '<div class="dialog-actions"><button type="submit" value="nao" class="btn">Cancelar</button>' +
        '<button type="submit" value="sim" class="btn primary">Confirmar</button></div></form>';
      document.body.appendChild(d);
      d.addEventListener('close', function () {
        var v = d.returnValue === 'sim' ? (d.querySelector('input') ? d.querySelector('input').value : '') : null;
        d.remove(); resolve(v);
      });
      d.showModal();
      var inp = d.querySelector('input'); if (inp) { inp.focus(); inp.select(); }
    });
  }
  window.SVPergunta = pergunta;
  window.SVConfirmaInput = pergunta;

  function busy(btn, texto) {
    if (!btn) return function () {};
    var original = btn.textContent, eraDisabled = btn.disabled;
    btn.disabled = true;
    btn.innerHTML = '<span class="spinner" aria-hidden="true"></span> ' + esc(texto || 'Gerando…');
    return function () { btn.disabled = eraDisabled; btn.textContent = original; };
  }
  window.SVBusy = busy;

  function trap(container, onFechar) {
    if (!container) return function () {};
    var anterior = document.activeElement;
    var sel = 'a[href],button:not([disabled]),input:not([disabled]),select,textarea,[tabindex]:not([tabindex="-1"])';
    function focos() { return Array.prototype.slice.call(container.querySelectorAll(sel)).filter(function (e) { return e.offsetParent !== null; }); }
    function tecla(e) {
      if (e.key === 'Escape') { e.stopPropagation(); if (onFechar) onFechar(); return; }
      if (e.key !== 'Tab') return;
      var f = focos(); if (!f.length) return;
      var primeiro = f[0], ultimo = f[f.length - 1];
      if (e.shiftKey && document.activeElement === primeiro) { e.preventDefault(); ultimo.focus(); }
      else if (!e.shiftKey && document.activeElement === ultimo) { e.preventDefault(); primeiro.focus(); }
    }
    container.addEventListener('keydown', tecla);
    var f = focos(); if (f.length) f[0].focus();
    return function () {
      container.removeEventListener('keydown', tecla);
      if (anterior && anterior.focus) anterior.focus();
    };
  }
  window.SVTrap = trap;

  function listNav(lista, itemSel) {
    if (!lista) return;
    lista.addEventListener('keydown', function (e) {
      if (e.key !== 'ArrowDown' && e.key !== 'ArrowUp' && e.key !== ' ' && e.key !== 'Enter') return;
      var itens = Array.prototype.slice.call(lista.querySelectorAll(itemSel || 'li, [role="option"], button'));
      if (!itens.length) return;
      var i = itens.indexOf(document.activeElement);
      if (e.key === 'ArrowDown') { e.preventDefault(); (itens[i + 1] || itens[0]).focus(); }
      if (e.key === 'ArrowUp') { e.preventDefault(); (itens[i - 1] || itens[itens.length - 1]).focus(); }
      if ((e.key === ' ' || e.key === 'Enter') && document.activeElement && document.activeElement.click) { e.preventDefault(); document.activeElement.click(); }
    });
  }
  window.SVListNav = listNav;

  function estado(el, kind, opts) {
    if (!el) return;
    opts = opts || {};
    if (kind === 'carregando') {
      el.setAttribute('aria-busy', 'true');
      el.innerHTML = '<div class="sv-esqueleto" role="status" style="min-height:120px">' + esc(opts.texto || 'Carregando…') + '</div><p class="muted">' + esc(opts.texto || 'Carregando…') + '</p>';
      return;
    }
    el.removeAttribute('aria-busy');
    if (kind === 'erro') {
      el.innerHTML = '<div class="sv-erro" role="alert"><h2>' + esc(opts.titulo || 'Não foi possível carregar') + '</h2><p>' + esc(opts.texto || 'Tente de novo. Se continuar, confira a conexão.') + '</p>' +
        (opts.tentar ? '<button type="button" class="btn primary" data-sv-tentar>Tentar novamente</button>' : '') +
        (opts.detalhe ? '<details><summary>Detalhe técnico</summary>' + esc(opts.detalhe) + '</details>' : '') + '</div>';
      var b = el.querySelector('[data-sv-tentar]'); if (b && opts.tentar) b.onclick = opts.tentar;
      return;
    }
    if (kind === 'vazio') {
      el.innerHTML = '<div class="sv-vazio"><h2>' + esc(opts.titulo || 'Nada por aqui ainda') + '</h2><p>' + esc(opts.texto || '') + '</p>' +
        (opts.passos ? '<ol>' + opts.passos.map(function (p) { return '<li>' + esc(p) + '</li>'; }).join('') + '</ol>' : '') +
        (opts.acao ? '<button type="button" class="btn primary" data-sv-acao>' + esc(opts.acao.rotulo) + '</button>' : '') + '</div>';
      var a = el.querySelector('[data-sv-acao]'); if (a && opts.acao) a.onclick = opts.acao.aoClicar;
    }
  }
  window.SVEstado = estado;
})();
