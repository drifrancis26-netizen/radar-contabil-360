/* v2.0.2 — "Ensinar a ler este arquivo".
   Abre só depois de uma falha de leitura de layout. Usa o arquivo que já foi enviado (sem novo anexo).
   PDF: a pessoa clica na linha de cabeçalho da tabela, diz o que é cada coluna, marca linhas a ignorar e onde a
   tabela termina. Planilha/CSV/TXT: escolhe a linha de cabeçalho (ou "sem cabeçalho") e o campo de cada coluna.
   Documento e dados lado a lado; a prévia passa pelas mesmas provas do importador. Salvar o modelo só depois de uma
   prévia aprovada; a importação segue a normal (prévia + confirmação), sem duplicar nem perder o original. */
(function () {
  'use strict';
  const CAMPOS = [
    ['ignorar', 'Ignorar esta coluna'], ['data', 'Data'], ['descricao', 'Histórico / descrição'], ['documento', 'Documento / referência'],
    ['valor', 'Valor (com sinal ou D/C)'], ['credito', 'Entradas / créditos'], ['debito', 'Saídas / débitos'], ['saldo', 'Saldo'],
    ['dc', 'Indicador D/C'], ['situacao', 'Situação (pago, cancelado…)'],
  ];
  const NOME = Object.fromEntries(CAMPOS);
  const PROVA = { com_prova: 'Conferido pelo saldo ou pelos totais do próprio documento', sem_prova: 'Sem saldo nem totais no documento: confira com o original' };
  const esc = s => String(s == null ? '' : s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const brl = v => { if (v == null || v === '') return '—'; const n = Number(String(v).replace(/\./g, '').replace(',', '.')); return isNaN(n) ? esc(v) : n.toLocaleString('pt-BR', { style: 'currency', currency: 'BRL' }); };
  const dia = d => d ? d.split('-').reverse().join('/') : '—';

  let D, st;            // diálogo e estado da sessão aberta

  function montarDialogo() {
    if (D) return D;
    D = document.createElement('dialog');
    D.className = 'sv-ens';
    D.setAttribute('aria-labelledby', 'svEnsTit');
    D.innerHTML = `
      <header class="sv-ens-top">
        <div class="sv-ens-tt"><h2 id="svEnsTit">Ensinar a ler este arquivo</h2><p class="sv-ens-arq" id="svEnsArq"></p></div>
        <ol class="sv-ens-passos" aria-label="Etapas">
          <li data-p="1">Marque as colunas</li><li data-p="2">Confira a prévia</li><li data-p="3">Salve o modelo</li>
        </ol>
        <button type="button" class="btn ghost small sv-ens-x" data-x aria-label="Fechar sem salvar">Fechar</button>
      </header>
      <div class="sv-ens-corpo">
        <section class="sv-ens-doc" aria-label="Documento"><div class="sv-ens-doc-bar" id="svEnsDocBar"></div><div class="sv-ens-doc-area" id="svEnsDoc"></div></section>
        <section class="sv-ens-lado" aria-label="Colunas e prévia" id="svEnsLado"></section>
      </div>`;
    document.body.appendChild(D);
    D.querySelector('[data-x]').onclick = () => D.close();
    D.addEventListener('close', () => { fecharMenu(); });
    D.addEventListener('keydown', e => { if (e.key === 'Escape' && document.querySelector('.sv-ens-menu')) { e.preventDefault(); fecharMenu(); } });
    return D;
  }

  function passo(n) { D.querySelectorAll('.sv-ens-passos li').forEach(li => { const p = +li.dataset.p; li.className = p < n ? 'feito' : p === n ? 'atual' : ''; }); }

  async function abrir(o) {
    montarDialogo();
    st = { ...o, sessao: null, est: null, pagina: 1, cab: null, campos: [], ignorar: new Set(), fim: null, multilinha: true, aba: 0,
           previa: null, previaChave: '', semCab: false };
    D.querySelector('#svEnsArq').textContent = o.file.name;
    D.querySelector('#svEnsDocBar').innerHTML = '';
    D.querySelector('#svEnsDoc').innerHTML = '<div class="status-line"><span class="spinner" aria-hidden="true"></span>Abrindo o arquivo…</div>';
    D.querySelector('#svEnsLado').innerHTML = '';
    passo(1);
    if (!D.open) D.showModal();
    try {
      const f = new FormData(); f.append('file', o.file); f.append('tipo', o.kind);
      const r = await o.api(`/api/v21/company/${encodeURIComponent(o.cid)}/ensinar`, { method: 'POST', body: f });
      st.sessao = r.sessao; st.est = r;
      if (r.formato === 'pdf') {
        const s = r.sugestao;
        if (s) { st.cab = s.cabecalho_linha; st.campos = s.campos.slice(); st.multilinha = s.multilinha !== false; st.pagina = paginaDaLinha(s.cabecalho_linha); }
      } else {
        const a = r.abas[0]; aplicarSugestaoAba(a);
      }
      desenhar();
      carregarIA(!!o.ia);
    } catch (e) {
      D.querySelector('#svEnsDoc').innerHTML = `<div class="sv-ens-erro" role="alert"><b>${esc(e.titulo || 'Não foi possível abrir o arquivo')}</b><p>${esc(e.message)}</p></div>`;
    }
  }

  // ------------------------------------------------------------------ PDF
  const linhas = () => st.est.paginas.flatMap(p => p.linhas.map(l => ({ ...l, pagina: p.n })));
  const linha = i => linhas().find(l => l.i === i);
  const paginaDaLinha = i => (st.est.paginas.find(p => p.linhas.some(l => l.i === i)) || { n: 1 }).n;
  const chaveTexto = l => l.texto.replace(/\s+/g, ' ').trim();

  function desenhar() { if (st.est.formato === 'pdf') { docPdf(); ladoPdf(); } else { docTabela(); ladoTabela(); } }

  function docPdf() {
    const pg = st.est.paginas.find(p => p.n === st.pagina) || st.est.paginas[0];
    const total = st.est.paginas.length;
    D.querySelector('#svEnsDocBar').innerHTML = `
      <span class="small muted">Clique numa linha do documento para marcá-la.</span>
      <span class="sv-ens-pag">${total > 1 ? `<button type="button" class="btn ghost small" data-pg="-1" ${st.pagina <= 1 ? 'disabled' : ''} aria-label="Página anterior">‹</button>` : ''}
      <span class="small">Página ${pg.n} de ${st.est.total_paginas}${st.est.total_paginas > total ? ` (mostrando ${total})` : ''}</span>
      ${total > 1 ? `<button type="button" class="btn ghost small" data-pg="1" ${st.pagina >= total ? 'disabled' : ''} aria-label="Próxima página">›</button>` : ''}</span>`;
    D.querySelectorAll('[data-pg]').forEach(b => b.onclick = () => { st.pagina += +b.dataset.pg; docPdf(); });
    const origem = new Map();
    if (st.previa && st.previa.ok) st.previa.leitura.linhas.forEach((x, k) => { if (x.origem && x.origem.pagina === pg.n) origem.set(k, x.origem); });
    const pct = (v, t) => (100 * v / t).toFixed(3) + '%';
    const img = `/api/v21/company/${encodeURIComponent(st.cid)}/ensinar/${st.sessao}/pagina/${pg.n}`;
    D.querySelector('#svEnsDoc').innerHTML = `<div class="sv-ens-folha" style="aspect-ratio:${pg.largura}/${pg.altura}">
      <img src="${img}" alt="Página ${pg.n} do documento" draggable="false">
      ${[...origem.entries()].map(([k, o]) => `<span class="sv-ens-mov" data-k="${k}" style="top:${pct(o.top - 1.5, pg.altura)};height:${pct(o.bottom - o.top + 3, pg.altura)}"></span>`).join('')}
      ${pg.linhas.map(l => {
        const textoCab = st.cab != null ? chaveTexto(linha(st.cab)) : null;
        const ign = st.ignorar.has(chaveTexto(l)), cab = l.i === st.cab || chaveTexto(l) === textoCab, fim = st.fim && st.fim === chaveTexto(l);
        const cls = cab ? 'cab' : ign ? 'ign' : fim ? 'fim' : '';
        const rot = cab ? 'cabeçalho da tabela' : ign ? 'ignorada' : fim ? 'fim da tabela' : '';
        return `<button type="button" class="sv-ens-ln ${cls}" data-i="${l.i}" style="top:${pct(l.top - 1.5, pg.altura)};height:${pct(l.bottom - l.top + 3, pg.altura)};left:${pct(Math.max(0, l.x0 - 3), pg.largura)};width:${pct(l.x1 - l.x0 + 6, pg.largura)}"
          aria-label="${esc(l.texto)}${rot ? ' — ' + rot : ''}">${rot ? `<span class="sv-ens-tag">${rot}</span>` : ''}</button>`;
      }).join('')}</div>`;
    D.querySelectorAll('.sv-ens-ln').forEach(b => b.onclick = ev => menuLinha(+b.dataset.i, b, ev));
  }

  function fecharMenu() { document.querySelectorAll('.sv-ens-menu').forEach(m => m.remove()); }

  function menuLinha(i, alvo) {
    fecharMenu();
    const l = linha(i), k = chaveTexto(l), cab = i === st.cab, ign = st.ignorar.has(k), fim = st.fim === k;
    const m = document.createElement('div');
    m.className = 'sv-ens-menu'; m.setAttribute('role', 'menu');
    m.innerHTML = `<p class="small muted">${esc(l.texto.slice(0, 90))}</p>
      <button type="button" role="menuitem" data-a="cab">${cab ? '✓ ' : ''}Esta é a linha de cabeçalho da tabela</button>
      <button type="button" role="menuitem" data-a="ign">${ign ? 'Não ignorar mais' : 'Ignorar linhas como esta (cabeçalho/rodapé)'}</button>
      <button type="button" role="menuitem" data-a="fim">${fim ? 'Desmarcar fim da tabela' : 'A tabela termina nesta linha'}</button>`;
    D.appendChild(m);
    const r = alvo.getBoundingClientRect(), dr = D.getBoundingClientRect();
    m.style.left = Math.min(Math.max(8, r.left - dr.left), dr.width - 300) + 'px';
    m.style.top = Math.min(r.bottom - dr.top + 4, dr.height - 160) + 'px';
    m.querySelector('button').focus();
    m.onclick = e => {
      const a = e.target.closest('[data-a]'); if (!a) return;
      if (a.dataset.a === 'cab') {
        if (!cab) { st.cab = i; st.campos = sugerirPecas(l.pecas); st.ignorar.delete(k); }
      } else if (a.dataset.a === 'ign') { ign ? st.ignorar.delete(k) : st.ignorar.add(k); if (cab) st.cab = null; }
      else st.fim = fim ? null : k;
      fecharMenu(); invalidar(); docPdf(); ladoPdf(); alvoFoco(i);
    };
    setTimeout(() => document.addEventListener('pointerdown', function fora(ev) { if (!m.contains(ev.target)) { fecharMenu(); document.removeEventListener('pointerdown', fora); } }), 0);
  }
  const alvoFoco = i => { const b = D.querySelector(`.sv-ens-ln[data-i="${i}"]`); if (b) b.focus(); };

  function sugerirPecas(pecas) {
    const rx = [['saldo', /SALDO|BALANCE/], ['dc', /^D ?\/ ?C$|^DC$/], ['debito', /D[EÉ]BITO|SA[IÍ]DA/], ['credito', /CR[EÉ]DITO|ENTRADA/],
      ['descricao', /HIST[OÓ]RICO|DESCRI|LAN[CÇ]AMENTO|NOME|FAVORECIDO|CLIENTE|FORNECEDOR|RAZ[AÃ]O|COMPLEMENTO/], ['data', /^DATA|^DT\b|DATE/],
      ['valor', /VALOR|MOVIMENTO|QUANTIA|AMOUNT|L[IÍ]QUIDO/], ['documento', /DOC|REF|NSU|C[OÓ]DIGO|N[UÚ]MERO|T[IÍ]TULO/], ['situacao', /STATUS|SITUA/]];
    const usados = new Set();
    return pecas.map(p => {
      const t = (p.t || p).toUpperCase(); let c = (rx.find(([, r]) => r.test(t)) || ['ignorar'])[0];
      if (!['descricao', 'documento', 'ignorar'].includes(c) && usados.has(c)) c = 'ignorar';
      usados.add(c); return c;
    });
  }

  function seletor(j, valor, rotulo) {
    return `<select data-col="${j}" aria-label="O que é a coluna ${esc(rotulo)}">${CAMPOS.map(([v, t]) => `<option value="${v}" ${v === valor ? 'selected' : ''}>${t}</option>`).join('')}</select>`;
  }

  function mapaPdf() {
    const l = linha(st.cab);
    return { cabecalho: l.pecas.map(p => p.t), campos: st.campos, multilinha: st.multilinha,
             ignorar_textos: [...st.ignorar], fim: st.fim ? [st.fim] : [] };
  }

  function ladoPdf() {
    const L = D.querySelector('#svEnsLado');
    if (st.cab == null) {
      L.innerHTML = `<div class="sv-ens-guia"><h3>1. Onde começa a tabela?</h3>
        <p>No documento, clique na <b>linha de títulos das colunas</b> (por exemplo “Data · Histórico · Valor · Saldo”) e escolha “Esta é a linha de cabeçalho”.</p>
        <p class="small muted">Linhas de saldo e totais não são movimentos: o Saldovera usa esses números só para conferir a leitura.</p></div>`;
      iaBloco(); return;
    }
    const l = linha(st.cab);
    L.innerHTML = `<div class="sv-ens-bloco"><h3>1. O que é cada coluna</h3>
      <p class="small muted">Linha de cabeçalho na página ${l.pagina}. O modelo guarda estes títulos, não a posição: se o banco mudar o layout, o arquivo volta para revisão.</p>
      <div class="sv-ens-cols">${l.pecas.map((p, j) => `<label class="sv-ens-col"><span class="sv-ens-rot">${esc(p.t)}</span>${seletor(j, st.campos[j], p.t)}</label>`).join('')}</div>
      <label class="sv-ens-chk"><input type="checkbox" id="svEnsMulti" ${st.multilinha ? 'checked' : ''}> O histórico pode continuar na linha de baixo</label>
      ${st.ignorar.size ? `<p class="small">Ignorando ${st.ignorar.size} tipo(s) de linha (cabeçalho/rodapé). Números variam: “Página 1 de 3” também ignora “Página 2 de 3”.</p>` : ''}
      ${st.fim ? `<p class="small">A tabela termina em: “${esc(st.fim.slice(0, 60))}”.</p>` : ''}
      </div>${blocoPrevia()}`;
    L.querySelectorAll('select[data-col]').forEach(s => s.onchange = () => { st.campos[+s.dataset.col] = s.value; invalidar(); ladoPdf(); });
    L.querySelector('#svEnsMulti').onchange = e => { st.multilinha = e.target.checked; invalidar(); ladoPdf(); };
    ligarPrevia(mapaPdf); iaBloco();
  }

  // ------------------------------------------------------------------ planilha / CSV / TXT
  function aplicarSugestaoAba(a) {
    const s = a.sugestao;
    st.semCab = !s; st.cab = s ? s.cabecalho_linha : null;
    st.campos = s ? s.campos.slice() : Array.from({ length: a.colunas }, (_, j) => palpiteSemCab(a, j));
  }
  function palpiteSemCab(a, j) {
    const vals = a.linhas.slice(0, 40).map(l => l[j] || '').filter(Boolean);
    if (vals.length && vals.filter(v => /^\d{1,4}[\/.\-]\d{1,2}[\/.\-]\d{2,4}$/.test(v.trim())).length >= vals.length * 0.6) return 'data';
    return 'ignorar';
  }
  const abaAtual = () => st.est.abas[st.aba];
  const letra = j => { let s = ''; j++; while (j) { const r = (j - 1) % 26; s = String.fromCharCode(65 + r) + s; j = Math.floor((j - 1) / 26); } return s; };

  function docTabela() {
    const a = abaAtual();
    D.querySelector('#svEnsDocBar').innerHTML = `${st.est.abas.length > 1 ? `<label class="small">Aba <select id="svEnsAba">${st.est.abas.map((x, k) => `<option value="${k}" ${k === st.aba ? 'selected' : ''}>${esc(x.nome)}</option>`).join('')}</select></label>` : ''}
      <span class="small muted">Clique no número de uma linha para usá-la como cabeçalho.</span>
      <span class="small">${a.total_linhas} linha(s)${a.total_linhas > a.linhas.length ? ` · mostrando ${a.linhas.length}` : ''}</span>`;
    const sa = D.querySelector('#svEnsAba'); if (sa) sa.onchange = () => { st.aba = +sa.value; aplicarSugestaoAba(abaAtual()); invalidar(); desenhar(); };
    const origem = new Set(st.previa && st.previa.ok ? st.previa.leitura.linhas.map(x => x.origem && x.origem.linha_arquivo) : []);
    D.querySelector('#svEnsDoc').innerHTML = `<div class="sv-ens-grade" role="region" aria-label="Conteúdo do arquivo" tabindex="0"><table>
      <thead><tr><th scope="col" class="n">#</th>${Array.from({ length: a.colunas }, (_, j) => `<th scope="col"><span class="sv-ens-letra">${letra(j)}</span>${st.campos[j] && st.campos[j] !== 'ignorar' ? `<span class="sv-ens-campo">${esc(NOME[st.campos[j]])}</span>` : ''}</th>`).join('')}</tr></thead>
      <tbody>${a.linhas.map((l, i) => `<tr class="${i === st.cab ? 'cab' : origem.has(i + 1) ? 'mov' : ''}" data-r="${i + 1}"><th scope="row" class="n"><button type="button" data-cab="${i}" aria-label="Usar a linha ${i + 1} como cabeçalho">${i + 1}</button></th>${Array.from({ length: a.colunas }, (_, j) => `<td class="${st.campos[j] && st.campos[j] !== 'ignorar' ? 'usa' : ''}">${esc(l[j] || '')}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`;
    D.querySelectorAll('[data-cab]').forEach(b => b.onclick = () => {
      const i = +b.dataset.cab; st.semCab = false; st.cab = i;
      st.campos = sugerirPecas(abaAtual().linhas[i].map(x => x || '')).concat(Array(Math.max(0, a.colunas - abaAtual().linhas[i].length)).fill('ignorar'));
      invalidar(); desenhar();
    });
  }

  function mapaTabela() {
    const a = abaAtual();
    return { cabecalho: st.semCab ? null : Array.from({ length: a.colunas }, (_, j) => a.linhas[st.cab][j] || ''), campos: st.campos,
             aba: a.nome, ncols: a.colunas };
  }

  function ladoTabela() {
    const a = abaAtual(), L = D.querySelector('#svEnsLado');
    const amostra = j => { const ini = st.semCab ? 0 : st.cab + 1; const v = a.linhas.slice(ini, ini + 30).map(l => l[j]).find(x => x); return v ? String(v).slice(0, 28) : ''; };
    const rotulo = j => st.semCab ? 'Coluna ' + letra(j) : (a.linhas[st.cab][j] || 'Coluna ' + letra(j));
    L.innerHTML = `<div class="sv-ens-bloco"><h3>1. O que é cada coluna</h3>
      <div class="sv-ens-seg" role="radiogroup" aria-label="Cabeçalho">
        <label><input type="radio" name="svEnsCab" value="1" ${!st.semCab ? 'checked' : ''} ${st.cab == null ? 'disabled' : ''}> Com cabeçalho${st.cab != null ? ` (linha ${st.cab + 1})` : ''}</label>
        <label><input type="radio" name="svEnsCab" value="0" ${st.semCab ? 'checked' : ''}> Arquivo sem cabeçalho</label></div>
      ${!st.semCab && st.cab == null ? '<p class="small">Clique no número da linha de títulos, à esquerda, ou marque “Arquivo sem cabeçalho”.</p>' : `
      <div class="sv-ens-cols">${Array.from({ length: a.colunas }, (_, j) => `<label class="sv-ens-col"><span class="sv-ens-rot"><b>${letra(j)}</b> ${esc(rotulo(j))}${amostra(j) ? `<span class="muted"> · ex.: ${esc(amostra(j))}</span>` : ''}</span>${seletor(j, st.campos[j] || 'ignorar', rotulo(j))}</label>`).join('')}</div>
      <p class="small muted">${st.semCab ? 'Sem cabeçalho, o modelo guarda o número e a ordem das colunas: se mudar, o arquivo volta para revisão.' : 'O modelo guarda os títulos das colunas: a ordem pode mudar nos próximos meses; título diferente volta para revisão.'}</p>`}
      </div>${!st.semCab && st.cab == null ? '' : blocoPrevia()}`;
    L.querySelectorAll('input[name=svEnsCab]').forEach(r => r.onchange = () => { st.semCab = r.value === '0'; if (st.semCab) st.campos = Array.from({ length: a.colunas }, (_, j) => palpiteSemCab(a, j)); invalidar(); desenhar(); });
    L.querySelectorAll('select[data-col]').forEach(s => s.onchange = () => { st.campos[+s.dataset.col] = s.value; invalidar(); desenhar(); });
    if (st.semCab || st.cab != null) ligarPrevia(mapaTabela);
    iaBloco();
  }

  // ------------------------------------------------------------------ v3.0.72: sugestão das colunas pela IA (GPT, Claude ou local)
  // A IA só sugere o papel de cada coluna; a leitura e as provas continuam sendo as do Saldovera. O que é enviado
  // (cabeçalho e poucas linhas) aparece antes do envio. Se a IA falhar, o mapeamento manual continua como está.
  const NOME_IA = { openai: 'GPT', anthropic: 'Claude', local: 'modelo local' };
  const urlIA = () => `/api/v21/company/${encodeURIComponent(st.cid)}/ensinar/${st.sessao}/ia`;
  async function carregarIA(abrir) {
    const sessao = st.sessao;
    try { const r = await st.api(urlIA()); if (st.sessao !== sessao) return; st.ia = { ...r, aberto: abrir && r.disponivel, msg: abrir && !r.disponivel ? r.motivo : '' }; }
    catch (_) { st.ia = null; }
    iaBloco();
  }
  function iaBloco() {
    const L = D.querySelector('#svEnsLado'); if (!L || !st) return;
    const velho = L.querySelector('.sv-ens-ia'); if (velho) velho.remove();
    const ia = st.ia; if (!ia || ia.provedor === 'desligado') return;
    const nome = NOME_IA[ia.provedor] || 'IA', am = ia.amostra || { linhas: [] };
    const el = document.createElement('div'); el.className = 'sv-ens-bloco sv-ens-ia';
    el.innerHTML = `<div class="sv-ens-h"><h3>Sugestão do ${esc(nome)}</h3>${ia.disponivel ? `<button type="button" class="btn ghost small" id="svEnsIa" ${ia.ocupado ? 'disabled' : ''}>${ia.ocupado ? '<span class="spinner" aria-hidden="true"></span>Consultando…' : ia.aberto ? 'Fechar' : `Sugerir colunas com ${esc(nome)}`}</button>` : ''}</div>
      ${!ia.disponivel ? `<p class="small muted">${esc(ia.motivo)} O mapeamento manual funciona normalmente.</p>` : ''}
      ${ia.msg ? `<p class="small ${ia.erro ? 'sv-ens-falta' : 'sv-ens-ia-ok'}" role="status">${esc(ia.msg)}</p>` : ''}
      ${ia.disponivel && ia.aberto ? `<p class="small">Será enviado ao ${esc(nome)} (${esc(ia.modelo)}) <b>só este trecho</b>: ${am.linhas.length} linha(s) do início do arquivo${ia.mascarado ? ', com CNPJ, CPF e números de conta escondidos' : ''}. Ele devolve apenas o papel de cada coluna; quem lê o arquivo e confere saldo e totais é o Saldovera.</p>
        <div class="sv-ens-ia-am" tabindex="0" role="region" aria-label="Trecho que será enviado"><table><tbody>${am.linhas.map(l => `<tr><th scope="row">${l.n + 1}</th>${l.celulas.map(c => `<td>${esc(c)}</td>`).join('')}</tr>`).join('')}</tbody></table></div>
        <div class="row-actions"><button type="button" class="btn brand small" id="svEnsIaEnviar">Enviar este trecho e sugerir</button></div>` : ''}`;
    L.prepend(el);
    const b = el.querySelector('#svEnsIa'); if (b) b.onclick = () => { ia.aberto = !ia.aberto; iaBloco(); };
    const env = el.querySelector('#svEnsIaEnviar'); if (env) env.onclick = pedirIA;
  }
  async function pedirIA() {
    const ia = st.ia, sessao = st.sessao, nome = NOME_IA[ia.provedor] || 'IA';
    ia.ocupado = true; ia.aberto = false; ia.msg = ''; ia.erro = false; iaBloco();
    let r;
    try { r = await st.api(urlIA(), { method: 'POST', json: {} }); }
    catch (e) { r = { ok: false, erro: e.message }; }
    if (!st || st.sessao !== sessao) return;
    ia.ocupado = false;
    if (!r.ok) { ia.erro = true; ia.msg = `${r.erro} Você pode marcar as colunas manualmente ou tentar de novo.`; iaBloco(); return; }
    const s = r.sugestao;
    if (st.est.formato === 'pdf') { st.cab = s.cabecalho_linha; st.campos = s.campos.slice(); st.multilinha = s.multilinha; st.pagina = paginaDaLinha(s.cabecalho_linha); }
    else { st.semCab = s.cabecalho_linha == null; st.cab = s.cabecalho_linha; const n = abaAtual().colunas; st.campos = s.campos.slice(0, n).concat(Array(Math.max(0, n - s.campos.length)).fill('ignorar')); }
    ia.erro = false; ia.msg = `Sugestão do ${nome} aplicada. Confira cada coluna, ajuste o que for preciso e veja a prévia: nada foi lido nem gravado ainda.`;
    invalidar(); desenhar();
  }

  // ------------------------------------------------------------------ prévia e salvar
  function invalidar() { if (st.previa) { st.previa = null; passo(1); } }

  function faltando() {
    const c = st.campos;
    if (!c.includes('data')) return 'Indique a coluna de data.';
    if (!(c.includes('valor') || (c.includes('credito') && c.includes('debito')))) return 'Indique a coluna de valor (ou as de entradas e de saídas).';
    const rep = ['data', 'valor', 'credito', 'debito', 'saldo', 'dc', 'situacao'].find(x => c.filter(y => y === x).length > 1);
    if (rep) return `“${NOME[rep]}” foi escolhido em duas colunas.`;
    return '';
  }

  function blocoPrevia() {
    const falta = faltando(), p = st.previa;
    let html = `<div class="sv-ens-bloco"><div class="sv-ens-h"><h3>2. Prévia</h3><button type="button" class="btn ${p ? 'ghost' : 'brand'} small" id="svEnsVer" ${falta ? 'disabled' : ''}>${p ? 'Ler de novo' : 'Ver prévia'}</button></div>
      ${falta ? `<p class="small sv-ens-falta">${esc(falta)}</p>` : !p ? '<p class="small muted">A prévia lê o arquivo inteiro com estas colunas e confere saldo e totais. Nada é gravado.</p>' : ''}`;
    if (p && !p.ok) html += `<div class="sv-ens-erro" role="alert"><b>A leitura não fechou</b><p>${esc(p.erro)}</p><p class="small">Confira as colunas escolhidas. O Saldovera não ajusta valores para fechar.</p></div>`;
    if (p && p.ok) {
      const x = p.leitura;
      html += `<dl class="sv-ens-res">
        <div><dt>Movimentos</dt><dd>${x.movimentos}</dd></div><div><dt>Período</dt><dd>${dia(x.inicio)} a ${dia(x.fim)}</dd></div>
        <div><dt>Saldo inicial</dt><dd class="num">${brl(x.saldo_inicial)}</dd></div><div><dt>Saldo final</dt><dd class="num">${brl(x.saldo_final)}</dd></div>
        ${x.conta ? `<div><dt>Conta</dt><dd>${esc(x.conta)}</dd></div>` : ''}<div><dt>Líquido</dt><dd class="num">${brl(x.liquido)}</dd></div></dl>
        <p class="sv-ens-prova ${x.prova === 'com_prova' ? 'ok' : 'alerta'}">${esc(PROVA[x.prova] || x.prova)}</p>
        ${x.avisos.length > 1 ? `<details class="small"><summary>${x.avisos.length - 1} observação(ões)</summary><ul>${x.avisos.slice(1).map(a => `<li>${esc(a)}</li>`).join('')}</ul></details>` : ''}
        <div class="sv-ens-tab"><table><thead><tr><th scope="col">Data</th><th scope="col">Histórico</th><th scope="col">Doc.</th><th scope="col" class="v">Valor</th><th scope="col" class="o">Origem</th></tr></thead>
        <tbody>${x.linhas.map((r, k) => `<tr data-k="${k}" tabindex="0"><td>${dia(r.data)}</td><td>${esc(r.descricao)}</td><td>${esc(/^(UNIV\||LINHA-)/.test(r.referencia || r.documento || '') ? '' : (r.referencia || r.documento || ''))}</td>
          <td class="v num ${String(r.valor).startsWith('-') ? 'neg' : 'pos'}">${brl(r.valor)}</td><td class="o small muted">${r.origem ? (r.origem.pagina ? 'pág. ' + r.origem.pagina : 'linha ' + r.origem.linha_arquivo) : ''}</td></tr>`).join('')}</tbody></table></div></div>
        <div class="sv-ens-bloco sv-ens-salvar"><h3>3. Salvar o modelo</h3>
        <label class="sv-ens-nome">Nome do modelo <input type="text" id="svEnsNome" maxlength="80" placeholder="Ex.: Extrato Cooperativa X — conta corrente" value="${esc(st.nome || '')}"></label>
        <label class="sv-ens-chk"><input type="checkbox" id="svEnsConf"> Conferi os movimentos com o documento original</label>
        <div class="row-actions"><button type="button" class="btn primary" id="svEnsSalvar" disabled>Salvar modelo e ler o arquivo</button></div>
        <p class="small muted">O modelo fica neste computador, vale para as próximas importações deste layout e não usa IA. A importação continua pela tela normal: você confere a prévia e confirma.</p></div>`;
    }
    return html + (p && p.ok ? '' : '</div>');
  }

  function ligarPrevia(mapa) {
    const L = D.querySelector('#svEnsLado');
    const ver = L.querySelector('#svEnsVer');
    if (ver) ver.onclick = async () => {
      ver.disabled = true; ver.innerHTML = '<span class="spinner" aria-hidden="true"></span>Lendo…';
      try {
        st.previa = await st.api(`/api/v21/company/${encodeURIComponent(st.cid)}/ensinar/${st.sessao}/previa`, { method: 'POST', json: { mapa: mapa() } });
      } catch (e) { st.previa = { ok: false, erro: e.message }; }
      passo(st.previa.ok ? 2 : 1);
      desenhar();
      const res = D.querySelector('.sv-ens-res, .sv-ens-erro'); if (res) res.scrollIntoView({ block: 'nearest' });
    };
    L.querySelectorAll('.sv-ens-tab tr[data-k]').forEach(tr => {
      const mostra = () => {
        const r = st.previa.leitura.linhas[+tr.dataset.k], o = r.origem || {};
        if (st.est.formato === 'pdf') { if (o.pagina && o.pagina !== st.pagina) { st.pagina = o.pagina; docPdf(); } }
        D.querySelectorAll('.sv-ens-mov.on, .sv-ens-grade tr.on').forEach(x => x.classList.remove('on'));
        const alvo = st.est.formato === 'pdf' ? D.querySelector(`.sv-ens-mov[data-k="${tr.dataset.k}"]`) : D.querySelector(`.sv-ens-grade tr[data-r="${o.linha_arquivo}"]`);
        if (alvo) { alvo.classList.add('on'); alvo.scrollIntoView({ block: 'center', behavior: 'smooth' }); }
      };
      tr.onclick = mostra; tr.onkeydown = e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); mostra(); } };
    });
    const nome = L.querySelector('#svEnsNome'), conf = L.querySelector('#svEnsConf'), sv = L.querySelector('#svEnsSalvar');
    if (!sv) return;
    const pode = () => { sv.disabled = !(conf.checked && nome.value.trim().length >= 3); };
    nome.oninput = () => { st.nome = nome.value; pode(); }; conf.onchange = () => { passo(conf.checked ? 3 : 2); pode(); };
    sv.onclick = async () => {
      sv.disabled = true; sv.innerHTML = '<span class="spinner" aria-hidden="true"></span>Salvando…';
      try {
        await st.api(`/api/v21/company/${encodeURIComponent(st.cid)}/ensinar/${st.sessao}/salvar`, { method: 'POST', json: { mapa: mapa(), nome: nome.value.trim() } });
        D.close();
        st.aoConcluir && st.aoConcluir(nome.value.trim());
      } catch (e) {
        sv.textContent = 'Salvar modelo e ler o arquivo'; pode();
        L.querySelector('.sv-ens-salvar').insertAdjacentHTML('beforeend', `<div class="sv-ens-erro" role="alert"><p>${esc(e.message)}</p></div>`);
      }
    };
  }

  window.SVEnsinar = { abrir };
})();
