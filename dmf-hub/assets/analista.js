var plur = window.plur || function (n, um, varios) { return n + ' ' + (Number(n) === 1 ? um : varios); }; window.plur = plur;  // v1.9.12: plural de verdade
/* Saldovera v1.9.6 — Analista (Radar 360 e Demonstrativos).
   Uso: <section class="analista" id="analista" data-ferramenta="radar" hidden></section> + este script.
   Mostra a leitura automática (regras, sempre) e o parecer escrito pela IA (quando ligada para a empresa). */
(function () {
  const box = document.getElementById('analista'); if (!box) return;
  const ferramenta = box.dataset.ferramenta || 'radar';
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);
  const enc = encodeURIComponent;
  let csrf = '', dados = null, gerando = false, aberto = true, todos = false;
  const CH = 'sv.analista.aberto.' + ferramenta;
  aberto = false;   // v2.0: o relatório vem primeiro; o Analista abre uma linha com o resumo e mostra os pontos no clique
  try { const v = localStorage.getItem(CH); if (v !== null) aberto = v === '1'; } catch (_) {}
  const cid = () => (window.DMF && window.DMF.cid) || new URLSearchParams(location.search).get('c') || '';
  // A página (Radar/Demonstrativos) abre a sessão no /api/bootstrap e publica o token em window.DMF.token.
  // Aqui NÃO se chama outro bootstrap: ele trocaria a sessão e derrubaria o token da página.
  const espera = ms => new Promise(r => setTimeout(r, ms));
  async function api(path, opts = {}, tent = 0) {
    const headers = { ...(opts.headers || {}) };
    if (opts.method && opts.method !== 'GET') { headers['x-dmf-csrf'] = (window.DMF && window.DMF.token) || csrf; headers['content-type'] = 'application/json'; }
    const r = await fetch(path, { credentials: 'same-origin', cache: 'no-store', ...opts, headers });
    if (r.status === 401 && tent < 12 && (!opts.method || opts.method === 'GET')) { await espera(250); return api(path, opts, tent + 1); }
    const b = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(typeof b.detail === 'string' ? b.detail : 'Não foi possível concluir');
    return b;
  }
  const GRAV = { alta: ['bad', 'Atenção'], media: ['warn', 'Observar'], info: ['info', 'Informativo'] };
  const TIPO = { financeiro: 'Financeiro', tributario: 'Tributário', contabil: 'Contábil' };
  const SIT = { boa: ['ok', 'Situação boa'], atencao: ['warn', 'Pede atenção'], critica: ['bad', 'Situação crítica'] };
  const ponto = p => { const g = GRAV[p.gravidade] || GRAV.info; return `<li class="an-p ${g[0]}"><div class="an-pt"><span class="an-g ${g[0]}">${esc(g[1])}</span><span class="an-t">${esc(TIPO[p.tipo] || p.tipo || '')}</span><b>${esc(p.titulo)}</b></div><p>${esc(p.texto)}</p></li>`; };
  const quando = iso => { try { return new Date(iso).toLocaleString('pt-BR', { dateStyle: 'short', timeStyle: 'short' }); } catch (_) { return iso; } };

  function textoParecer(c) {
    return [c.resumo, '', ...(c.pontos || []).map(p => `- ${p.titulo}: ${p.texto}`),
      ...(c.perguntas_ao_cliente && c.perguntas_ao_cliente.length ? ['', 'Perguntas ao cliente:', ...c.perguntas_ao_cliente.map(x => '- ' + x)] : []),
      ...(c.proximos_passos && c.proximos_passos.length ? ['', 'Próximos passos:', ...c.proximos_passos.map(x => '- ' + x)] : [])].join('\n');
  }
  function render() {
    if (!dados) return;
    const L = dados.leitura || [], P = dados.parecer;
    const altas = L.filter(p => p.gravidade === 'alta').length;
    const resumo = L.length ? `${plur(L.length, 'ponto', 'pontos')} pela leitura automática${altas ? `, ${altas} de atenção` : ''}` : (dados.mensagem || 'Nada a apontar pelas regras.');
    let ia;
    if (P) {
      const c = P.conteudo, s = SIT[c.situacao] || null;
      ia = `<div class="an-ia-head">${s ? `<span class="an-g ${s[0]}">${esc(s[1])}</span>` : ''}<small>Gerado em ${esc(quando(P.quando))} · ${esc(P.modelo || '')}${P.desatualizado ? ' · <b class="an-old">números mudaram desde então</b>' : ''}</small></div>
        <p class="an-resumo">${esc(c.resumo)}</p>
        ${c.pontos && c.pontos.length ? `<ul class="an-list">${c.pontos.map(ponto).join('')}</ul>` : ''}
        ${c.perguntas_ao_cliente && c.perguntas_ao_cliente.length ? `<h4>Perguntas ao cliente</h4><ul class="an-bul">${c.perguntas_ao_cliente.map(x => `<li>${esc(x)}</li>`).join('')}</ul>` : ''}
        ${c.proximos_passos && c.proximos_passos.length ? `<h4>Próximos passos</h4><ul class="an-bul">${c.proximos_passos.map(x => `<li>${esc(x)}</li>`).join('')}</ul>` : ''}
        <p class="an-aviso">Rascunho escrito por IA a partir dos números do Saldovera. Revise antes de usar com o cliente.</p>`;
    } else {
      ia = `<p class="an-vazio">${dados.ia_disponivel ? 'Peça um parecer: a IA lê índices, DRE mês a mês, estrutura patrimonial e alertas e escreve os apontamentos como um analista financeiro e tributário.' : esc(dados.ia_motivo || 'IA indisponível.') + ' <a href="/agentes' + (cid() ? '?c=' + enc(cid()) : '') + '">Configurar agentes</a>'}</p>`;
    }
    // resultado sério: sem mascote; o Vero só aparece enquanto o parecer está sendo escrito (espera)
    const mv = gerando && window.SVMascote ? SVMascote.svg('analista', 'pensando', 44) : '';
    const selo = t => window.SVMascote ? SVMascote.selo(t) : '';
    box.innerHTML = `<header class="an-head"><div class="an-who">${mv}<div><h2>Analista</h2><p>${esc(gerando ? 'Lendo índices, DRE mês a mês, estrutura e alertas para escrever o parecer…' : resumo)}</p></div></div>
        <div class="an-acts">${P ? '<button type="button" class="btn ghost small" data-a="copiar">Copiar parecer</button>' : ''}
        <button type="button" class="btn ${P ? 'ghost' : 'primary'} small" data-a="gerar" ${aberto || gerando ? '' : 'hidden'} ${dados.ia_disponivel && !gerando ? '' : 'disabled'} title="${esc(dados.ia_disponivel ? 'Os números da empresa são enviados ao provedor de IA configurado' : dados.ia_motivo || '')}">${gerando ? 'Escrevendo parecer…' : P ? 'Atualizar parecer' : 'Gerar parecer com IA'}</button>
        <button type="button" class="btn link small" data-a="toggle" aria-expanded="${aberto}">${aberto ? 'Recolher' : 'Ver os pontos'}</button></div></header>
      <div class="an-body" ${aberto ? '' : 'hidden'}>
        <div class="an-col"><h3>Leitura automática ${selo('regras')}</h3>${L.length ? `<ul class="an-list">${(todos ? L : L.slice(0, 5)).map(ponto).join('')}</ul>${L.length > 5 ? `<button type="button" class="btn link small" data-a="todos">${todos ? 'Mostrar menos' : `Ver todos os ${L.length} pontos`}</button>` : ''}` : `<p class="an-vazio">${esc(dados.mensagem || 'Nenhum ponto pelas regras.')}</p>`}</div>
        <div class="an-col"><h3>Parecer do analista ${selo('ia')}</h3>${ia}</div>
      </div><p class="an-err" hidden></p>`;
    box.hidden = false;
    box.querySelector('[data-a=toggle]').onclick = () => { aberto = !aberto; try { localStorage.setItem(CH, aberto ? '1' : '0'); } catch (_) {} render(); };
    const g = box.querySelector('[data-a=gerar]'); if (g) g.onclick = gerar;
    const tt = box.querySelector('[data-a=todos]'); if (tt) tt.onclick = () => { todos = !todos; render(); };
    const cp = box.querySelector('[data-a=copiar]'); if (cp) cp.onclick = async () => { try { await navigator.clipboard.writeText(textoParecer(P.conteudo)); cp.textContent = 'Copiado'; setTimeout(() => { cp.textContent = 'Copiar parecer'; }, 1500); } catch (_) {} };
  }
  async function gerar() {
    if (gerando) return; gerando = true; render();
    try { const r = await api('/api/v19/company/' + enc(cid()) + '/agentes/analista', { method: 'POST', body: JSON.stringify({ ferramenta }) }); dados.parecer = r.parecer; dados.leitura = r.leitura; }
    catch (e) { gerando = false; render(); const er = box.querySelector('.an-err'); er.textContent = e.message; er.hidden = false; return; }
    gerando = false; render();
  }
  async function carregar() {
    if (!cid()) return;
    try { dados = await api('/api/v19/company/' + enc(cid()) + '/agentes/analista?ferramenta=' + enc(ferramenta)); render(); }
    catch (_) { box.hidden = true; }
  }
  window.SVAnalista = { recarregar: carregar };
  carregar();
})();
