/* Saldovera v3.0.150/154 — Normas: busca na base interna e leitura do trecho com fonte, versão e vigência. */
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
  const sit = s => s === 'revogado' ? '<span class="tag neg">Revogado</span>' : s === 'alterado' ? '<span class="tag warn">Com trecho alterado</span>' : '';
  const vig = d => d.vigencia_inicio || d.vigencia_fim ? `vigência ${d.vigencia_inicio ? 'a partir de ' + dBr(d.vigencia_inicio) : ''}${d.vigencia_fim ? ' até ' + dBr(d.vigencia_fim) : ''}` : 'vigência não informada';
  async function documentos() {
    const d = await get(API); const ds = d.documentos;
    $('res').innerHTML = `<div class="nm-vazio nm-intro"><b>Base interna de normas</b><br>Pergunte do seu jeito: o Saldovera corrige erros de digitação, entende sinônimos (“nota” → documento fiscal, “hospital” → serviços de saúde) e procura só nos textos oficiais importados, na versão em vigor na data escolhida. Nada aqui é gerado por IA.</div>
      ${ds.length ? `<h3 class="nm-info"><b>Documentos na base</b></h3>` : ''}${ds.length ? `<ul class="nm-docs">${ds.map(x => `<li class="nm-it"><header><b>${esc(x.titulo)}</b><span class="tag muted">versão ${x.versao}</span></header><p>${esc(x.esfera)}${x.orgao ? ' · ' + esc(x.orgao) : ''} · ${x.trechos} trechos${x.revogados ? ' (' + x.revogados + ' revogados)' : ''} · ${vig(x)} · importado em ${dBr(x.importado_em.slice(0, 10))}</p></li>`).join('')}</ul>` : '<div class="nm-vazio nm-vazia"><b>A base ainda está vazia</b><br>Peça ao administrador para importar o texto oficial (por exemplo, a LC 214/2025 salva da página do Planalto) em <i>Importar norma</i>.</div>'}`;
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
  /* v3.0.153: simulador IBS/CBS (cálculo no servidor, com memória) */
  const fmtR = v => v == null ? '—' : (Number(v) < 0 ? '−' : '') + 'R$ ' + Math.abs(Number(v)).toLocaleString('pt-BR', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  const linhaTrib = (n, a) => `<div class="nm-trib"><input placeholder="Tributo (ex.: PIS)" value="${esc(n || '')}" data-tn><input placeholder="% sobre a receita" inputmode="decimal" value="${esc(a || '')}" data-ta><button type="button" class="btn link small" data-tx aria-label="Remover">×</button></div>`;
  $('simAtuais').innerHTML = [['PIS', ''], ['COFINS', ''], ['ISS ou ICMS', '']].map(x => linhaTrib(...x)).join('');
  $('simMais').onclick = () => $('simAtuais').insertAdjacentHTML('beforeend', linhaTrib());
  $('simAtuais').onclick = e => { const b = e.target.closest('[data-tx]'); if (b) b.parentElement.remove(); };
  const modo = m => { document.querySelectorAll('.nm-modo [data-m]').forEach(x => x.setAttribute('aria-selected', String(x.dataset.m === m)));
    $('sim').hidden = m !== 'sim'; $('tab').hidden = m !== 'tab'; $('consulta').hidden = m !== 'consulta'; $('fBusca').hidden = m !== 'consulta'; if (m === 'tab') tabInfo(); };
  document.querySelectorAll('.nm-modo [data-m]').forEach(b => b.onclick = () => modo(b.dataset.m));
  /* v3.0.154: tabelas oficiais da Receita (CST, cClassTrib, anexos da LC 214/2025, reduções, alíquota de referência) */
  const RT = '/api/v3154/rtc', pct = x => String(x).replace('.', ',') + '%';
  let tInfoOk = false;
  async function tabInfo() { if (tInfoOk) return; try { const v = await get(RT + '/versao' + ($('td').value ? '?data=' + $('td').value : ''));
    tInfoOk = true; const a = v.aliquota_referencia;
    $('tInfo').innerHTML = `Tabela oficial da Receita Federal, base ${esc(v.versao)} de ${dBr(v.data)} · ${v.cclass} cClassTrib · alíquota de referência em ${dBr(v.em)}: CBS ${pct(a.CBS || '—')}, IBS estadual ${pct(a.IBSUF || '—')}, IBS municipal ${pct(a.IBSMun || '0')}`; } catch (e) { $('tInfo').textContent = e.message; } }
  const ccHtml = c => `<li class="nm-it"><header><b>${esc(c.cclass)}</b> <span class="tag muted">CST ${esc(c.cst)}</span>${c.anexo ? ` <span class="tag muted">Anexo ${esc(c.anexo)}</span>` : ''}<small>${esc(c.tipo)}${c.nomenclatura ? ' · por ' + esc(c.nomenclatura) : ''}</small></header>
    <p><b>${esc(c.descricao)}</b></p><p>Redução: ${Object.keys(c.reducao).length ? Object.entries(c.reducao).map(([t, p]) => esc(t) + ' ' + pct(p)).join(' · ') : '—'} · Crédito ao adquirente: CBS ${c.credito_adquirente.cbs ? 'sim' : 'não'}, IBS ${c.credito_adquirente.ibs ? 'sim' : 'não'}${c.documentos.length ? ' · documentos (modelo): ' + c.documentos.join(', ') : ''}</p>
    ${c.fundamentacao ? `<p class="meta">${esc(c.fundamentacao)}${c.texto_legal ? ' — ' + esc(c.texto_legal.slice(0, 260)) + (c.texto_legal.length > 260 ? '…' : '') : ''}</p>` : ''}</li>`;
  async function tabBusca(e) { if (e) e.preventDefault(); tabInfo(); const q = $('tq').value.trim(); if (!q) return; const dig = q.replace(/\D/g, ''); let t = $('tt').value;
    const dt = $('td').value ? '&data=' + $('td').value : '', soDig = dig && dig === q.replace(/[\s.\-]/g, '');
    if (t === 'auto' && soDig && dig.length === 6) { try { const r = await get(`${RT}/cclasstrib?q=${dig}${dt}`); if (r.itens.some(c => c.cclass === dig)) t = 'CC'; } catch (_) {} }
    if (t === 'auto') t = soDig ? (dig.length === 9 && /^1/.test(dig) ? 'NBS' : 'NCM') : 'CC';
    $('tRes').innerHTML = '<p class="nm-info">Consultando…</p>';
    try {
      if (t === 'CC') { const r = await get(`${RT}/cclasstrib?q=${encodeURIComponent(q)}${dt}`);
        $('tRes').innerHTML = r.itens.length ? `<p class="nm-info"><b>${r.total}</b> classificação(ões)</p><ul class="nm-docs">${r.itens.map(ccHtml).join('')}</ul>` : '<div class="nm-vazio">Nenhum cClassTrib com esse código ou texto.</div>'; return; }
      const r = await get(`${RT}/codigo/${dig}?tipo=${t}${dt}`);
      $('tRes').innerHTML = `<p class="nm-info"><b>${t} ${esc(r.codigo)}</b>${r.descricao ? ' · ' + esc(r.descricao) : ''}</p>` + (r.enquadramentos.length
        ? `<ul class="nm-docs">${r.enquadramentos.map(x => `<li class="nm-it"><header><b>${esc(x.cclass)}</b> <span class="tag muted">CST ${esc(x.cst)}</span> <span class="tag muted">${esc(x.anexo)}</span><small>${t} ${esc(x.prefixo)}…</small></header><p>${esc(x.descricao)}${x.reducao_cbs != null ? ' · redução ' + pct(x.reducao_cbs) : ''}</p>${x.fund ? `<p class="meta">${esc(x.fund)}</p>` : ''}<p><button type="button" class="btn link small" data-cc="${esc(x.cclass)}">ver a classificação completa</button></p></li>`).join('')}</ul>
           <p class="small muted">O código aparece no anexo, mas o enquadramento depende também da operação e de quem compra (ex.: venda a órgão público ou entidade imune). Em dúvida, confirme com o contador.</p>`
        : `<div class="nm-vazio">${esc(r.obs)}</div>`);
      $('tRes').querySelectorAll('[data-cc]').forEach(b => b.onclick = () => { $('tq').value = b.dataset.cc; $('tt').value = 'auto'; tabBusca(); });
    } catch (err) { $('tRes').innerHTML = `<div class="nm-vazio">${esc(err.message)}</div>`; } }
  $('fTab').onsubmit = tabBusca;
  $('simRef').onclick = async () => { const ano = await SVPergunta('Ano de referência', 'Ano', String(new Date().getFullYear())); if (!ano || !/^\d{4}$/.test(ano)) return;
    try { const v = await get(`${RT}/versao?data=${ano}-07-01`), a = v.aliquota_referencia;
      if (!a.CBS) { $('simRefI').textContent = `A tabela oficial (base ${v.versao}) ainda não traz alíquota de referência para ${ano}.`; return; }
      const f = $('fSim'); f.aliq_cbs.value = String(a.CBS).replace('.', ','); f.aliq_ibs.value = String(Number(a.IBSUF || 0) + Number(a.IBSMun || 0)).replace('.', ',');
      $('simRefI').textContent = `Referência oficial de ${ano} (Receita, base ${v.versao}). Reduções da atividade você informa.`; } catch (e) { $('simRefI').textContent = e.message; } };
  $('fSim').onsubmit = async e => { e.preventDefault(); const o = Object.fromEntries(new FormData(e.target));
    o.tributos_atuais = [...document.querySelectorAll('.nm-trib')].map(d => ({ nome: d.querySelector('[data-tn]').value, aliq: d.querySelector('[data-ta]').value })).filter(t => t.aliq);
    $('simRes').innerHTML = '<p class="nm-info">Calculando…</p>';
    try { const r = await fetch('/api/v3153/reforma/simular', { method: 'POST', credentials: 'same-origin', headers: { 'x-dmf-csrf': csrf, 'content-type': 'application/json' }, body: JSON.stringify(o) });
      const j = await r.json(); if (!r.ok) throw new Error(j.detail || 'Erro'); const d = Number(j.diferenca);
      $('simRes').innerHTML = `<div class="nm-kpis"><div><small>Hoje</small><b>${fmtR(j.atual.liquido)}</b><span>${j.atual.carga_pct != null ? j.atual.carga_pct.replace('.', ',') + '% da receita' : ''}</span></div>
        <div><small>Cenário IBS/CBS</small><b>${fmtR(j.cenario.liquido)}</b><span>${j.cenario.carga_pct != null ? j.cenario.carga_pct.replace('.', ',') + '% da receita' : ''} · efetiva ${j.cenario.aliquota_efetiva.replace('.', ',')}%</span></div>
        <div class="${d > 0 ? 'pior' : 'melhor'}"><small>Diferença</small><b>${d > 0 ? '+' : ''}${fmtR(j.diferenca)}</b><span>${d > 0 ? 'carga maior no cenário' : d < 0 ? 'carga menor no cenário' : 'igual'}</span></div></div>
        <p class="nm-aviso">${esc(j.aviso)}</p><h3 class="nm-info"><b>Premissas</b></h3><ul class="nm-prem">${j.premissas.map(x => `<li>${esc(x)}</li>`).join('')}</ul>
        <h3 class="nm-info"><b>Memória de cálculo</b></h3><table class="nm-mem"><tbody>${j.memoria.map(m => `<tr><td>${esc(m[0])}</td><td>${esc(m[1])}</td><td class="v">${fmtR(m[2])}</td></tr>`).join('')}</tbody></table>
        <p class="nm-info">Para fundamentar alíquotas, reduções e créditos, pesquise na aba Consulta (ex.: “redução saúde”, “crédito”).</p>`;
    } catch (err) { $('simRes').innerHTML = `<div class="nm-vazio">${esc(err.message)}</div>`; } };
  $('bImp').onclick = () => { $('impMsg').textContent = ''; $('dImp').showModal(); };
  $('impX').onclick = () => $('dImp').close();
  $('fImp').onsubmit = async e => { e.preventDefault(); const fd = new FormData(e.target), url = (fd.get('url_oficial') || '').trim(), arq = fd.get('file');
    if (!url && !(arq && arq.size)) { $('impMsg').textContent = 'Informe o endereço oficial ou escolha o arquivo.'; return; }
    $('impMsg').textContent = url ? 'Baixando a página oficial e dividindo por artigo… (pode levar 1 minuto)' : 'Lendo o texto oficial…';
    try { const corpo = {}; fd.forEach((v, k) => { if (k !== 'file' && k !== 'url_oficial') corpo[k] = v; });
      const r = url ? await fetch(API + '/importar-url', { method: 'POST', body: JSON.stringify({ ...corpo, url }), credentials: 'same-origin', headers: { 'x-dmf-csrf': csrf, 'content-type': 'application/json' } })
        : await fetch(API + '/importar', { method: 'POST', body: fd, credentials: 'same-origin', headers: { 'x-dmf-csrf': csrf } }); const j = await r.json(); if (!r.ok) throw new Error(j.detail || 'Erro');
      $('impMsg').textContent = j.repetido ? 'Este texto já estava na base (mesma versão).' : `Importado: versão ${j.versao}, ${j.trechos} trechos (${j.revogados} revogados, ${j.alterados} com trecho alterado).`; documentos();
    } catch (err) { $('impMsg').textContent = err.message; } };
  (async () => {
    try { const b = await get('/api/bootstrap'); csrf = b.csrf; } catch (_) {}
    try { const eu = await get('/api/auth/eu'); $('bImp').hidden = !(eu.modo === 'local' || eu.papel === 'admin'); } catch (_) {}
    const cc = (location.hash.match(/cc=(\d{6})/) || [])[1]; if (cc) { modo('tab'); $('tq').value = cc; tabBusca(); }
    const h = decodeURIComponent((location.hash.match(/q=([^&]+)/) || [])[1] || ''); if (cc) documentos().catch(() => {}); else if (h) { $('q').value = h; busca(); } else documentos().catch(e => { $('res').innerHTML = `<div class="nm-vazio">${esc(e.message)}</div>`; });
  })();
})();
