/* Saldovera v1.9.10 — "Pergunte ao Vero": painel de perguntas sobre os dados da empresa (somente leitura).
   Carregado pela barra (nav.js) nas telas de uma empresa. Usa o mascote (mascote.js). */
(function () {
  if (window.SVPergunte) return;
  const cid = () => (window.DMF && window.DMF.cid) || new URLSearchParams(location.search).get('c') || '';
  if (!cid()) return;
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);
  const enc = encodeURIComponent;
  const M = (e, t) => window.SVMascote ? SVMascote.svg('pergunte', e, t) : '';
  const brl = v => { const n = Number(v); return isFinite(n) ? n.toLocaleString('pt-BR', { style: 'currency', currency: 'BRL' }) : esc(v); };
  const dt = s => /^\d{4}-\d{2}-\d{2}/.test(s || '') ? `${s.slice(8, 10)}/${s.slice(5, 7)}` : esc(s || '');
  const S = { aberto: false, conversa: [], ocupado: false, anterior: '', plano: '' };
  try { S.conversa = JSON.parse(sessionStorage.getItem('sv.vera.' + cid()) || '[]').slice(-12); } catch (_) {}
  const guardar = () => { try { sessionStorage.setItem('sv.vera.' + cid(), JSON.stringify(S.conversa.slice(-12))); } catch (_) {} };

  const btn = document.createElement('button');
  btn.type = 'button'; btn.className = 'vera-btn'; btn.setAttribute('aria-label', 'Pergunte ao Vero'); btn.title = 'Pergunte ao Vero sobre os dados desta empresa';
  // v3.0.188: com a mascote desligada o botão ficava vazio; agora mostra um balão de conversa
  const ICO_PERG = '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M21 12a8 8 0 0 1-11.6 7.1L4 20l1-4.6A8 8 0 1 1 21 12z"/><path d="M9.5 9.5a2.5 2.5 0 0 1 4.8 1c0 1.7-2.3 2-2.3 3.5M12 17h.01"/></svg>';
  btn.innerHTML = `${(window.SVMascote && SVMascote.cabeca(30)) || ICO_PERG}<span>Pergunte ao Vero</span>`;
  const painel = document.createElement('aside');
  painel.className = 'vera'; painel.hidden = true; painel.setAttribute('aria-label', 'Pergunte ao Vero');
  painel.innerHTML = `<header class="vera-h">${M('parado', 44)}<div><b>Vero</b><small>Pergunte sobre lançamentos, contas, notas e indicadores desta empresa. Só leitura.</small></div><button type="button" class="vera-x" aria-label="Fechar">×</button></header>
    <div class="vera-msgs" id="veraMsgs" aria-live="polite"></div>
    <div class="vera-sug" id="veraSug"></div>
    <form class="vera-f" id="veraF"><div class="vera-in"><textarea id="veraQ" rows="1" maxlength="400" placeholder="Ex.: quanto pagamos de frete em agosto?" aria-label="Pergunta" aria-describedby="veraDica"></textarea><small id="veraDica" class="vera-dica">Enter envia · Shift+Enter quebra a linha</small></div><button type="submit" class="btn primary vera-ok" id="veraOk" disabled>Perguntar</button></form>`;
  // v2.0: o botão fica na barra superior, ao lado de Buscar, em vez de flutuar sobre o conteúdo
  const busca = document.getElementById('abFind');
  if (busca) { btn.classList.add('na-barra'); btn.setAttribute('aria-expanded', 'false'); busca.before(btn); window.dispatchEvent(new Event('resize')); }
  else document.body.appendChild(btn);
  document.body.appendChild(painel);
  const $ = id => painel.querySelector('#' + id);

  function tabela(r) {
    if (r.erro) return `<p class="vera-err">${esc(r.erro)}</p>`;
    const T = (cab, linhas) => linhas.length ? `<div class="vera-tab"><table><thead><tr>${cab.map(c => `<th${c.endsWith('$') ? ' class="v"' : ''}>${esc(c.replace(/\$$/, ''))}</th>`).join('')}</tr></thead><tbody>${linhas.join('')}</tbody></table></div>` : '';
    switch (r.consulta) {
      case 'lancamentos': return T(['Data', 'Histórico', 'Conta', 'Valor$'], r.itens.map(x => `<tr><td>${dt(x.data)}</td><td>${esc(x.historico)}<small>${esc(x.conta_bancaria)}</small></td><td>${esc(x.conta_contabil || '—')}</td><td class="v">${brl(x.valor)}</td></tr>`));
      case 'maiores': return T(['Quem', 'Qtde', 'Total$'], r.itens.map(x => `<tr><td>${esc(x.nome)}</td><td>${x.quantidade}</td><td class="v">${brl(x.total)}</td></tr>`));
      case 'contas': return T(['Conta', 'Fecha?', 'Lanç.', 'Aprov.'], r.itens.map(x => `<tr><td>${esc(x.conta)}</td><td>${x.fecha_com_banco ? 'sim' : `<b>não</b>${x.diferenca ? ' (' + brl(x.diferenca) + ')' : ''}`}</td><td>${x.lancamentos ?? '—'}</td><td>${x.aprovados ?? '—'}</td></tr>`));
      case 'notas': return T(['Data', 'NF', 'Pessoa', 'Valor$'], r.itens.map(x => `<tr><td>${dt(x.data)}</td><td>${esc(x.numero)}</td><td>${esc(x.pessoa)}</td><td class="v">${brl(x.valor)}</td></tr>`));
      case 'indicadores': return T(['Indicador', 'Início', 'Atual'], r.indicadores.map(x => `<tr><td>${esc(x.indicador)}</td><td>${x.inicio == null ? '—' : Number(x.inicio).toLocaleString('pt-BR', { maximumFractionDigits: 3 })}</td><td>${x.atual == null ? '—' : Number(x.atual).toLocaleString('pt-BR', { maximumFractionDigits: 3 })}</td></tr>`));
      case 'pendencias': return T(['Conta', 'Sem conta', 'Valor$', 'Sugeridos'], r.por_conta.filter(x => x.sem_contrapartida || x.sugeridos).map(x => `<tr><td>${esc(x.conta)}</td><td>${x.sem_contrapartida}</td><td class="v">${brl(x.valor)}</td><td>${x.sugeridos}</td></tr>`))
        + T(['Data', 'Maiores sem contrapartida', 'Valor$'], r.itens.map(x => `<tr><td>${dt(x.data)}</td><td>${esc(x.historico)}<small>${esc(x.conta_bancaria)}</small></td><td class="v">${brl(x.valor)}</td></tr>`));
      case 'normas': return r.itens.length ? `<div class="vera-tab"><table><thead><tr><th>Trecho</th><th>Documento</th></tr></thead><tbody>${r.itens.map(x => `<tr><td><b>${esc(x.ref)}</b>${x.situacao !== 'vigente' ? ` <small>(${x.situacao})</small>` : ''}<small>${esc(x.trecho.slice(0, 220))}</small></td><td>${esc(x.documento)}<small>versão ${x.versao}</small></td></tr>`).join('')}</tbody></table></div><p><a href="/normas${location.search}#q=${encodeURIComponent(r.q)}">Abrir na tela Normas →</a></p>` : '';
      case 'saldos': return T(['Conta', 'Fonte', 'Saldo$'], r.itens.map(x => `<tr><td>${esc(x.conta)}</td><td>${esc(x.fonte)}</td><td class="v">${x.saldo == null ? '—' : brl(x.saldo)}</td></tr>`));
      case 'resumo': return T(['Conta', 'Entradas$', 'Saídas$', 'Líquido$'], r.por_conta.map(x => `<tr><td>${esc(x.conta)}</td><td class="v">${brl(x.entradas)}</td><td class="v">${brl(x.saidas)}</td><td class="v">${brl(x.liquido)}</td></tr>`));
      case 'comparar': return T(['Mês', 'Qtde', 'Entradas$', 'Saídas$'], r.itens.map(x => `<tr><td>${esc(x.mes.slice(5) + '/' + x.mes.slice(0, 4))}</td><td>${x.com_dados ? x.quantidade : 'sem dados'}</td><td class="v">${brl(x.entradas)}</td><td class="v">${brl(x.saidas)}</td></tr>`));
      case 'ajuda': return '';
      case 'buscar': return T(['Fonte', 'Data', 'Descrição', 'Valor$'], r.itens.map(x => `<tr><td>${esc(x.fonte_nome)}</td><td>${dt(x.data)}</td><td>${esc(x.descricao)}</td><td class="v">${brl(x.valor)}</td></tr>`));
    }
    return '';
  }
  // v3.0.1: a 1ª linha (a resposta em si) em destaque; o resto como lista quando começa com "Maiores", "Por conta"...
  function destaque(t) {
    const L = String(t || '').split('\n').filter(x => x.trim());
    if (L.length < 2 || L[0].length > 160) return L.map(x => `<p>${esc(x)}</p>`).join('');   // resposta longa: sem negrito em bloco
    return `<p class="vera-lead">${esc(L[0])}</p>` + L.slice(1).map(x => `<p>${esc(x)}</p>`).join('');
  }
  function render() {
    const box = $('veraMsgs');
    if (!S.conversa.length) box.innerHTML = window.SVMascote ? SVMascote.fala('pergunte', 'parado', '<b>Oi! Eu sou o Vero, a coruja do Saldovera.</b> Pergunte em português sobre os dados desta empresa: quanto foi pago de tarifas, impostos ou folha, o que falta conciliar, saldos, maiores fornecedores, comparação entre meses, notas de um cliente, indicadores. Depois continue (“e em julho?”, “só no itaú”). Também explico como usar o Saldovera. Eu só leio, não altero nada.', 40) : '';
    else box.innerHTML = S.conversa.map(m => m.de === 'eu' ? `<div class="vera-eu">${esc(m.texto)}</div>`
      : SVMascote.fala('pergunte', m.estado || 'pronto', `<div class="vera-txt">${destaque(m.texto)}</div>${(m.resultados || []).map(r => { const t = tabela(r); return t ? `<details class="vera-dados"><summary>Ver dados${r.quantidade != null ? ` (${r.quantidade})` : ''}</summary>${t}</details>` : ''; }).join('')}<small class="vera-meta">${window.SVMascote ? SVMascote.selo(m.ia ? 'ia' : 'regras') : ''} ${m.ia ? 'a partir das consultas acima' : ''}${m.ia_motivo ? ' · ' + esc(m.ia_motivo) : ''}</small>`, 40)).join('')
      + (S.ocupado ? SVMascote.fala('pergunte', 'pensando', '<span class="vera-txt">Consultando os dados das contas…</span>', 40) : '');
    // v3.0.1: rola depois do desenho (o mascote e as tabelas mudam a altura) para a resposta não ficar cortada
    box.scrollTop = box.scrollHeight; requestAnimationFrame(() => { box.scrollTop = box.scrollHeight; });
    const sug = S.sugestoes || ['O que falta conciliar?', 'Resumo do mês', 'Quanto pagamos de tarifas?', 'O que você sabe fazer?'];
    $('veraSug').innerHTML = S.ocupado ? '' : sug.map(s => `<button type="button" class="vera-chip">${esc(s)}</button>`).join('');
    $('veraSug').querySelectorAll('.vera-chip').forEach(b => b.onclick = () => { $('veraQ').value = b.textContent; enviar(); });
  }
  const ajustar = () => { const q = $('veraQ'); q.style.height = 'auto'; q.style.height = Math.min(q.scrollHeight, 112) + 'px'; $('veraOk').disabled = !q.value.trim() || S.ocupado; };
  async function enviar(ev) {
    if (ev) ev.preventDefault();
    const q = $('veraQ').value.trim(); if (!q || S.ocupado) return;
    $('veraQ').value = ''; S.conversa.push({ de: 'eu', texto: q }); S.ocupado = true; ajustar(); render();
    try {
      const r = await fetch(`/api/v19/company/${enc(cid())}/agentes/perguntar?` + new URLSearchParams({ q, anterior: S.anterior, plano_anterior: S.plano }), { credentials: 'same-origin', cache: 'no-store' });
      const j = await r.json().catch(() => ({}));
      if (!r.ok) throw new Error(typeof j.detail === 'string' ? j.detail : 'Não consegui responder agora');
      S.conversa.push({ de: 'vera', texto: j.resposta, resultados: j.resultados, ia: j.ia, ia_motivo: j.ia ? '' : '', estado: 'pronto' });
      S.sugestoes = j.sugestoes; S.anterior = q; S.plano = JSON.stringify(j.consultas || []);
    } catch (e) { S.conversa.push({ de: 'vera', texto: e.message, estado: 'alerta' }); }
    S.ocupado = false; guardar(); render(); ajustar();
  }
  function abrir(v) { S.aberto = v ?? !S.aberto; painel.hidden = !S.aberto; btn.classList.toggle('on', S.aberto); if (btn.classList.contains('na-barra')) btn.setAttribute('aria-expanded', String(S.aberto)); if (S.aberto) { render(); setTimeout(() => $('veraQ').focus(), 50); } }
  btn.onclick = () => abrir();
  painel.querySelector('.vera-x').onclick = () => abrir(false);
  $('veraF').onsubmit = enviar;
  $('veraQ').addEventListener('input', ajustar);
  $('veraQ').addEventListener('keydown', e => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); enviar(); } if (e.key === 'Escape') abrir(false); });
  window.SVPergunte = { abrir, perguntar: q => { abrir(true); $('veraQ').value = q; enviar(); } };
})();
