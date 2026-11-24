/* Saldovera — página comercial: contatos e formulário de demonstração (só mostra sucesso quando a solicitação foi gravada). */
(function () {
  'use strict';
  const $ = id => document.getElementById(id);
  const ZAP = 'https://wa.me/5571992517972?text=' + encodeURIComponent('Olá, quero conhecer o Saldovera e solicitar uma demonstração.');
  const EMAIL = 'saldovera.comercial@gmail.com';
  ['zapHeroi', 'zapDemo', 'zapFlutua'].forEach(id => { if ($(id)) $(id).href = ZAP; });
  // v3.0.63: menu do celular (abre e fecha; fecha ao escolher uma seção, com Esc ou clicando fora)
  const menu = $('menu'), menuBt = $('menuBt');
  if (menu && menuBt) {
    const abrir = on => { menu.classList.toggle('aberto', on); menuBt.setAttribute('aria-expanded', String(on)); menuBt.setAttribute('aria-label', on ? 'Fechar o menu' : 'Abrir o menu'); };
    menuBt.addEventListener('click', () => abrir(!menu.classList.contains('aberto')));
    menu.addEventListener('click', e => { if (e.target.closest('a')) abrir(false); });
    document.addEventListener('keydown', e => { if (e.key === 'Escape' && menu.classList.contains('aberto')) { abrir(false); menuBt.focus(); } });
    document.addEventListener('click', e => { if (menu.classList.contains('aberto') && !e.target.closest('#menu, #menuBt')) abrir(false); });
  }
  $('mail').href = 'mailto:' + EMAIL + '?subject=' + encodeURIComponent('Demonstração do Saldovera') + '&body=' + encodeURIComponent('Olá, quero conhecer o Saldovera e solicitar uma demonstração.\n\nNome:\nEscritório:\nWhatsApp:\n');
  $('mailTxt').textContent = EMAIL;
  $('ano').textContent = new Date().getFullYear();
  const app = 'https://app.' + location.hostname.replace(/^www\./, '') + '/_sv/entrar';
  // versão estática (hospedagem gratuita, sem servidor): o formulário vira mensagem pronta no WhatsApp e o Entrar
  // só aponta para a aplicação quando ela estiver no ar (meta sv-app)
  const ESTATICO = !!document.querySelector('meta[name="sv-estatico"]');
  const APP_NO_AR = (document.querySelector('meta[name="sv-app"]') || {}).content;
  if (ESTATICO && !APP_NO_AR) {
    ['entrarTopo', 'entrarRod'].forEach(id => $(id).addEventListener('click', e => { e.preventDefault(); avisoEntrar(); }));
  } else if (APP_NO_AR) { $('entrarTopo').href = APP_NO_AR; $('entrarRod').href = APP_NO_AR; }
  else if (/saldovera\.com\.br$/.test(location.hostname)) { $('entrarTopo').href = app; $('entrarRod').href = app; }
  function avisoEntrar() {
    let d = document.getElementById('dlgEntrar');
    if (!d) {
      d = document.createElement('dialog'); d.id = 'dlgEntrar'; d.className = 'dlg';
      d.innerHTML = `<h3>Área de clientes</h3><p>O acesso ao Saldovera é individual e liberado por convite para os escritórios clientes. Ainda não é cliente? Peça uma demonstração.</p>
        <div class="dlg-acoes"><button type="button" class="bt bt-linha-esc" data-f>Fechar</button><a class="bt bt-ambar" href="#demo" data-f>Solicitar demonstração</a></div>`;
      document.body.appendChild(d);
      d.querySelectorAll('[data-f]').forEach(b => b.addEventListener('click', () => d.close()));
    }
    d.showModal();
  }
  // vídeo: o botão grande dá o play com som; os controles do navegador cuidam do resto
  const vid = $('videoSv'), play = $('videoPlay');
  if (vid && play) {
    play.addEventListener('click', () => { vid.play().catch(() => {}); });
    vid.addEventListener('play', () => { play.hidden = true; });
    vid.addEventListener('ended', () => { play.hidden = false; });
  }
  try { if (window.SVMascote) $('vero').innerHTML = window.SVMascote.svg('leitor', 'pronto', 92); } catch (_) { /* opcional */ }

  // máscara simples de WhatsApp
  $('f-zap').addEventListener('input', e => {
    const d = e.target.value.replace(/\D/g, '').replace(/^55(?=\d{10,11}$)/, '').slice(0, 11);
    e.target.value = d.length > 10 ? `(${d.slice(0, 2)}) ${d.slice(2, 7)}-${d.slice(7)}` : d.length > 6 ? `(${d.slice(0, 2)}) ${d.slice(2, 6)}-${d.slice(6)}` : d.length > 2 ? `(${d.slice(0, 2)}) ${d.slice(2)}` : d;
  });

  let assinatura = null;
  const pegarAssinatura = () => fetch('/api/demonstracao/inicio', { cache: 'no-store' }).then(r => r.json()).then(a => { assinatura = a; }).catch(() => {});
  if (!document.querySelector('meta[name="sv-estatico"]')) pegarAssinatura();

  const form = $('form'), aviso = $('aviso'), botao = $('enviar');
  const erroCampo = (nome, msg) => {
    const el = form.querySelector(`[data-e="${nome}"]`); if (el) el.textContent = msg || '';
    const c = form.querySelector(`[name="${nome}"]`); if (c) { c.closest('.campo')?.classList.toggle('ruim', !!msg); c.setAttribute('aria-invalid', msg ? 'true' : 'false'); }
  };
  const mostrar = (msg, tipo) => { aviso.textContent = msg; aviso.className = 'aviso ' + tipo; aviso.hidden = !msg; };

  function validar(d) {
    const e = {};
    if (d.nome.trim().length < 2) e.nome = 'Informe seu nome.';
    if (d.escritorio.trim().length < 2) e.escritorio = 'Informe a empresa ou o escritório.';
    if (!/^[^@\s]+@[^@\s]+\.[^@\s]{2,}$/.test(d.email.trim())) e.email = 'Informe um e-mail válido.';
    const z = d.whatsapp.replace(/\D/g, '');
    if (z.length < 10 || z.length > 13) e.whatsapp = 'Informe o WhatsApp com DDD.';
    if (!d.aceite) e.aceite = 'É preciso concordar com o uso dos dados para o contato.';
    return e;
  }

  form.addEventListener('submit', async ev => {
    ev.preventDefault();
    const d = { nome: form.nome.value, escritorio: form.escritorio.value, email: form.email.value, whatsapp: form.whatsapp.value,
                mensagem: form.mensagem.value, site: form.site.value, aceite: $('f-aceite').checked };
    ['nome', 'escritorio', 'email', 'whatsapp', 'mensagem', 'aceite'].forEach(n => erroCampo(n, ''));
    mostrar('', 'ok');
    const e = validar(d);
    if (Object.keys(e).length) { Object.entries(e).forEach(([k, v]) => erroCampo(k, v)); form.querySelector('.ruim input, .ruim textarea')?.focus(); return; }
    if (ESTATICO) {
      // sem servidor não há onde gravar: a solicitação vai pronta para o WhatsApp (e o e-mail fica como alternativa)
      const texto = `Olá, quero conhecer o Saldovera e solicitar uma demonstração.\n\nNome: ${d.nome.trim()}\nEscritório: ${d.escritorio.trim()}\nE-mail: ${d.email.trim()}\nWhatsApp: ${d.whatsapp.trim()}` + (d.mensagem.trim() ? `\n\n${d.mensagem.trim()}` : '');
      const zap = 'https://wa.me/5571992517972?text=' + encodeURIComponent(texto);
      const mail = 'mailto:' + EMAIL + '?subject=' + encodeURIComponent('Demonstração do Saldovera — ' + d.escritorio.trim()) + '&body=' + encodeURIComponent(texto);
      window.open(zap, '_blank', 'noopener');
      form.innerHTML = `<div class="ok-grande" role="status"><h3>Falta só enviar</h3><p>Abrimos o WhatsApp com a sua solicitação preenchida. Toque em enviar para eu receber.</p>
        <a class="bt bt-ambar" href="${zap}" target="_blank" rel="noopener">Abrir o WhatsApp de novo</a><a href="${mail}">Prefiro enviar por e-mail</a></div>`;
      return;
    }
    if (!assinatura) await pegarAssinatura();
    botao.disabled = true; botao.textContent = 'Enviando…';
    try {
      const r = await fetch('/api/demonstracao', { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify({ ...d, ...(assinatura || {}) }) });
      const b = await r.json().catch(() => ({}));
      if (!r.ok) {
        if (b.campos) Object.entries(b.campos).forEach(([k, v]) => erroCampo(k, v));
        throw new Error(b.detail || 'Não foi possível enviar agora.');
      }
      form.innerHTML = `<div class="ok-grande" role="status"><svg width="48" height="48" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="10"/><path d="m8 12 3 3 5-6"/></svg>
        <h3>Solicitação recebida</h3><p>Obrigado, ${d.nome.trim().split(' ')[0].replace(/[<>&"]/g, '')}. Vou falar com você pelo WhatsApp ou e-mail informado para combinar a demonstração.</p><p class="fino">Protocolo ${String(b.protocolo).replace(/[^a-z0-9]/gi, '')}</p>
        <a class="bt bt-ambar" href="${ZAP}" target="_blank" rel="noopener">Adiantar pelo WhatsApp</a></div>`;
    } catch (er) {
      mostrar(er.message + ' Se preferir, fale pelo WhatsApp.', 'err');
      if (/expirou/.test(er.message)) pegarAssinatura();
      botao.disabled = false; botao.textContent = 'Solicitar demonstração';
    }
  });
})();

/* Rolagem: passo a passo com a tela fixa, entradas suaves e a prova do caso real */
(function () {
  'use strict';
  var calmo = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  var sc = document.getElementById('scrolly');
  if (sc) {
    var passos = [].slice.call(sc.querySelectorAll('.sc-passo'));
    var imgs = [].slice.call(sc.querySelectorAll('.sc-imgs img'));
    var fill = document.getElementById('scFill'), url = document.getElementById('scUrl');
    var urls = ['app.saldovera.com.br/conciliacao', 'app.saldovera.com.br/conciliacao', 'app.saldovera.com.br/conciliacao', 'app.saldovera.com.br/demonstrativos'];
    var atual = -1, pedido = false;
    var medir = function () {
      pedido = false;
      var meio = window.innerHeight / 2, melhor = 0, dist = Infinity;
      passos.forEach(function (li, i) {
        var r = li.getBoundingClientRect(), d = Math.abs((r.top + r.bottom) / 2 - meio);
        if (d < dist) { dist = d; melhor = i; }
      });
      if (melhor !== atual) {
        atual = melhor;
        passos.forEach(function (li, i) { li.classList.toggle('on', i === atual); });
        imgs.forEach(function (im, i) { im.classList.toggle('on', i === atual); });
        if (url) url.textContent = urls[atual] || urls[0];
      }
      if (fill) {
        var r = sc.getBoundingClientRect(), total = r.height - window.innerHeight * 0.5;
        var p = Math.max(0, Math.min(1, (window.innerHeight * 0.5 - r.top) / (total || 1)));
        fill.style.width = (p * 100).toFixed(1) + '%';
      }
    };
    var aoRolar = function () { if (!pedido) { pedido = true; window.requestAnimationFrame(medir); } };
    window.addEventListener('scroll', aoRolar, { passive: true });
    window.addEventListener('resize', aoRolar);
    medir();
  }
  if (calmo || !('IntersectionObserver' in window)) return;
  var alvos = [].slice.call(document.querySelectorAll('.dores-g article, .cards article, .sobre, main h2, .fun-lead, .caso-txt p, .prova-card, .duv-lista details, .seg-lista > *, .demo .form, .contato'));
  if (!alvos.length) return;
  document.documentElement.classList.add('anima');
  var io = new IntersectionObserver(function (es) {
    es.forEach(function (e) { if (e.isIntersecting) { e.target.classList.add('on'); io.unobserve(e.target); } });
  }, { rootMargin: '0px 0px -8% 0px', threshold: 0.08 });
  alvos.forEach(function (el) {
    var irmaos = el.parentNode ? [].slice.call(el.parentNode.children).filter(function (x) { return x.tagName === el.tagName; }) : [];
    var k = irmaos.indexOf(el); if (k > 0 && k < 6) el.style.setProperty('--d', (k * 70) + 'ms');
    el.classList.add('rv'); io.observe(el);
  });
  window.setTimeout(function () { alvos.forEach(function (el) { el.classList.add('on'); }); }, 6000);
})();
