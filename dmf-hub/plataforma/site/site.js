/* Saldovera — página comercial: contatos e formulário de demonstração (só mostra sucesso quando a solicitação foi gravada). */
(function () {
  'use strict';
  const $ = id => document.getElementById(id);
  const ZAP = 'https://wa.me/5571992517972?text=' + encodeURIComponent('Olá, quero conhecer o Saldovera e solicitar uma demonstração.');
  const EMAIL = 'francis02work@gmail.com';
  ['zapHeroi', 'zapDemo'].forEach(id => { $(id).href = ZAP; });
  $('mail').href = 'mailto:' + EMAIL + '?subject=' + encodeURIComponent('Demonstração do Saldovera') + '&body=' + encodeURIComponent('Olá, quero conhecer o Saldovera e solicitar uma demonstração.\n\nNome:\nEscritório:\nWhatsApp:\n');
  $('mailTxt').textContent = EMAIL;
  $('ano').textContent = new Date().getFullYear();
  const app = 'https://app.' + location.hostname.replace(/^www\./, '') + '/_sv/entrar';
  if (/saldovera\.com\.br$/.test(location.hostname)) { $('entrarTopo').href = app; $('entrarRod').href = app; }
  try { if (window.SVMascote) $('vero').innerHTML = window.SVMascote.svg('leitor', 'pronto', 92); } catch (_) { /* opcional */ }

  // máscara simples de WhatsApp
  $('f-zap').addEventListener('input', e => {
    const d = e.target.value.replace(/\D/g, '').replace(/^55(?=\d{10,11}$)/, '').slice(0, 11);
    e.target.value = d.length > 10 ? `(${d.slice(0, 2)}) ${d.slice(2, 7)}-${d.slice(7)}` : d.length > 6 ? `(${d.slice(0, 2)}) ${d.slice(2, 6)}-${d.slice(6)}` : d.length > 2 ? `(${d.slice(0, 2)}) ${d.slice(2)}` : d;
  });

  let assinatura = null;
  const pegarAssinatura = () => fetch('/api/demonstracao/inicio', { cache: 'no-store' }).then(r => r.json()).then(a => { assinatura = a; }).catch(() => {});
  pegarAssinatura();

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
