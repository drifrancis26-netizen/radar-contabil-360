/* Saldovera v3.0.150 — Normas: busca na base interna e leitura do trecho com fonte, versão e vigência. */
(function () {
  'use strict';
  const $ = id => document.getElementById(id), API = '/api/v3150/normas';
  const esc = s => String(s == null ? '' : s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const dBr = d => d ? d.split('-').reverse().join('/') : '';
  let csrf = '', termos = [], atual = null;
  const get = async u => { const r = await fetch(u, { credentials: 'same-origin', cache: 'no-store' }); const j = await r.json().catch(() => ({})); if (!r.ok) throw new Error(j.detail || 'Erro'); return j; };
  const CL = { a: '[aáàâã]', e: '[eéê]', i: '[ií]', o: '[oóôõ]', u: '[uú]', c: '[cç]' };
  const marca = (t, ts) => { let h = esc(t); const ws = [...new Set(ts.flat())].filter(w => w.length > 3).sort((a, b) => b.length - a.length);
    if (!ws.length) return h;
    const re = new RegExp('(' + ws.map(w => w.split('').map(ch => CL[ch] || ch.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('')).join('|') + ')', 'gi');
    return h.replace(re, '<mark>$1</mark>'); };
  const sit = s => s === 'revogado' ? '<span class="nm-tag rev">Revogado</span>' : s === 'alterado' ? '<span class="nm-tag alt">Com trecho alterado</span>' : '';
  const vig = d => d.vigencia_inicio || d.vigencia_fim ? `vigência ${d.vigencia_inicio ? 'a partir de ' + dBr(d.vigencia_inicio) : ''}${d.vigencia_fim ? ' até ' + dBr(d.vigencia_fim) : ''}` : 'vigência não informada';
  async function documentos() {
    const d = await get(API); const ds = d.documentos;
    $('res').innerHTML = `<div class="nm-vazio"><b>Base interna de normas</b><br>Pergunte do seu jeito: o Saldovera corrige erros de digitação, entende sinônimos (“nota” → documento fiscal, “hospital” → serviços de saúde) e procura só nos textos oficiais importados, na versão em vigor na data escolhida. Nada aqui é gerado por IA.</div>
      <h3 class="nm-info"><b>${ds.length ? 'Documentos na base' : 'A base ainda está vazia'}</b></h3>${ds.length ? `<ul class="nm-docs">${ds.map(x => `<li class="nm-it"><header><b>${esc(x.titulo)}</b><span class="nm-tag">versão ${x.versao}</span></header><p>${esc(x.esfera)}${x.orgao ? ' · ' + esc(x.orgao) : ''} · ${x.trechos} trechos${x.revogados ? ' (' + x.revogados + ' revogados)' : ''} · ${vig(x)} · importado em ${dBr(x.importado_em.slice(0, 10))}</p></li>`).join('')}</ul>` : '<p class="nm-vazio">Peça ao administrador para importar o texto oficial (por exemplo, a LC 214/2025 salva da página do Planalto).</p>'}`;
  }
  async function abre(id, botao) {
    document.querySelectorAll('.nm-it.on').forEach(b => b.classList.remove('on')); if (botao) botao.classList.add('on');
    const t = await get(API + '/trecho/' + id), d = t.doc; atual = id;
    $('lado').innerHTML = `<p class="nm-info">${esc(d.titulo)} · versão ${d.versao}</p><h2>${esc(t.ref)} ${sit(t.situacao)}</h2>
      <p class="meta">${esc(d.esfera)} · ${d.publicacao ? 'publicação ' + dBr(d.publicacao) + ' · ' : ''}${vig(d)} · importado em ${dBr(d.importado_em.slice(0, 10))}${d.fonte ? ` · <a href="${esc(d.fonte)}" target="_blank" rel="noopener noreferrer">fonte oficial</a>` : ''}${t.anotacao ? '<br>Anotações do texto oficial: ' + esc(t.anotacao) : ''}</p>
      <div class="nm-txt">${marca(t.texto, termos)}</div>
      <nav class="nm-nav">${t.anterior ? `<button type="button" class="btn ghost small" data-t="${t.anterior.id}">← ${esc(t.anterior.ref)}</button>` : '<span></span>'}${t.proximo ? `<button type="button" class="btn ghost small" data-t="${t.proximo.id}">${esc(t.proximo.ref)} →</button>` : ''}</nav>`;
    $('lado').querySelectorAll('[data-t]').forEach(b => b.onclick = () => abre(b.dataset.t));
    $('lado').scrollTop = 0; if (innerWidth < 900) $('lado').scrollIntoView({ behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth', block: 'start' });
  }
  async function busca(e) {
    if (e) e.preventDefault(); const q = $('q').value.trim(); if (!q) return documentos();
    $('res').setAttribute('aria-busy', 'true');
    try {
      const r = await get(`${API}/buscar?q=${encodeURIComponent(q)}${$('em').value ? '&em=' + $('em').value : ''}`); termos = r.termos || [];
      history.replaceState(null, '', location.pathname + location.search.replace(/([?&])q=[^&]*&?/, '$1') + '#q=' + encodeURIComponent(q));
      const cor = Object.entries(r.correcoes || {}).map(([a, b]) => `“${esc(a)}” → “${esc(b)}”`).join(', ');
      $('res').innerHTML = `<p class="nm-info">${r.resultados.length ? `<b>${r.resultados.length}</b> ${r.resultados.length === 1 ? 'trecho' : 'trechos'} em vigor em ${dBr(r.vigente_em)}` : ''}${cor ? ' · entendi ' + cor : ''}</p>` +
        (r.resultados.length ? r.resultados.map(x => `<button type="button" class="nm-it" data-id="${x.id}"><header><b>${esc(x.ref)}</b> ${sit(x.situacao)}<small>${esc(x.doc.titulo)} · v${x.doc.versao}</small></header><p>${marca(x.trecho, termos)}</p></button>`).join('')
          : `<div class="nm-vazio"><b>Sem resultado na base.</b><br>${esc(r.lacuna || '')} Isso não significa que a norma não trate do assunto: pode faltar o documento na base, ou a pergunta pode precisar de outras palavras.</div>`);
      $('res').querySelectorAll('[data-id]').forEach(b => b.onclick = () => abre(b.dataset.id, b));
      const p = $('res').querySelector('[data-id]'); if (p && innerWidth >= 900) abre(p.dataset.id, p); else $('lado').innerHTML = '';
    } catch (err) { $('res').innerHTML = `<div class="nm-vazio">${esc(err.message)}</div>`; } finally { $('res').removeAttribute('aria-busy'); }
  }
  $('fBusca').onsubmit = busca;
  $('bImp').onclick = () => { $('impMsg').textContent = ''; $('dImp').showModal(); };
  $('impX').onclick = () => $('dImp').close();
  $('fImp').onsubmit = async e => { e.preventDefault(); const fd = new FormData(e.target); $('impMsg').textContent = 'Lendo o texto oficial…';
    try { const r = await fetch(API + '/importar', { method: 'POST', body: fd, credentials: 'same-origin', headers: { 'x-dmf-csrf': csrf } }); const j = await r.json(); if (!r.ok) throw new Error(j.detail || 'Erro');
      $('impMsg').textContent = j.repetido ? 'Este texto já estava na base (mesma versão).' : `Importado: versão ${j.versao}, ${j.trechos} trechos (${j.revogados} revogados, ${j.alterados} com trecho alterado).`; documentos();
    } catch (err) { $('impMsg').textContent = err.message; } };
  (async () => {
    try { const b = await get('/api/bootstrap'); csrf = b.csrf; } catch (_) {}
    try { const eu = await get('/api/auth/eu'); $('bImp').hidden = !(eu.modo === 'local' || eu.papel === 'admin'); } catch (_) {}
    const h = decodeURIComponent((location.hash.match(/q=([^&]+)/) || [])[1] || ''); if (h) { $('q').value = h; busca(); } else documentos().catch(e => { $('res').innerHTML = `<div class="nm-vazio">${esc(e.message)}</div>`; });
  })();
})();
