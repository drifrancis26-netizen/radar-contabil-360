/* Saldovera v1.9.10 — tela Agentes (passo a passo no topo): conexão com a IA, autorização por empresa, catálogo e registro de uso. */
(function () {
  const $ = id => document.getElementById(id);
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);
  const enc = encodeURIComponent;
  const S = { csrf: '', cfg: null, prov: 'desligado' };
  const cid = () => (window.DMF && window.DMF.cid) || new URLSearchParams(location.search).get('c') || '';
  async function api(path, opts = {}) {
    const headers = { ...(opts.headers || {}) };
    if (opts.method && opts.method !== 'GET') { headers['x-dmf-csrf'] = S.csrf; headers['content-type'] = 'application/json'; }
    const r = await fetch(path, { credentials: 'same-origin', cache: 'no-store', ...opts, headers });
    const b = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(typeof b.detail === 'string' ? b.detail : 'Não foi possível concluir');
    return b;
  }
  const PROVS = [['desligado', 'Desligada', 'Os agentes usam só as regras do Saldovera. Nada sai deste computador.'],
                 ['anthropic', 'Claude (Anthropic)', 'IA na nuvem, a mais capaz para contabilidade em português. Precisa de chave da API e internet.'],
                 ['openai', 'OpenAI (GPT)', 'IA na nuvem da OpenAI. Na importação, o GPT sugere as colunas de um layout novo e o Saldovera confere. Precisa de chave da API e internet.'],
                 ['local', 'Modelo local', 'Ollama ou LM Studio rodando nesta máquina ou na rede do escritório. Os dados não saem do escritório; o resultado é mais fraco.']];
  function renderConexao() {
    const c = S.cfg;
    $('provs').innerHTML = PROVS.map(([k, t, d]) => `<label class="ag-prov"><input type="radio" name="prov" value="${k}" ${S.prov === k ? 'checked' : ''}><span><b>${esc(t)}</b><small>${esc(d)}</small></span></label>`).join('');
    $('provs').querySelectorAll('input').forEach(i => i.onchange = () => { S.prov = i.value; renderConexao(); });
    const padrao = (c.modelos_padrao || {})[S.prov] || (S.prov === 'anthropic' ? 'claude-sonnet-5-5' : 'llama3.1');
    const modelo = S.prov === c.provedor ? c.modelo : padrao;
    const temChave = !!(c.chaves || {})[S.prov], doAmbiente = S.prov === c.provedor && c.chave_do_ambiente;
    $('campos').innerHTML = S.prov === 'anthropic' ? `
      <label class="field"><span class="lbl">Modelo</span><input id="fModelo" value="${esc(modelo)}" autocomplete="off"><small>Padrão: claude-sonnet-5-5 (bom e mais barato). Para pareceres mais finos: claude-opus-5-5.</small></label>
      <label class="field"><span class="lbl">Chave da API ${c.chave_configurada ? `<em>configurada ${esc(c.chave_final)}</em>` : ''}</span><input id="fChave" type="password" autocomplete="off" placeholder="${c.chave_configurada ? 'deixe em branco para manter a atual' : 'sk-ant-…'}" ${c.chave_do_ambiente ? 'disabled' : ''}><small>${c.chave_do_ambiente ? 'Chave definida pela variável DMF_IA_CHAVE deste computador.' : 'Fica guardada só neste computador, na pasta de dados do Saldovera. Para apagar, digite APAGAR.'}</small></label>`
      : S.prov === 'openai' ? `
      <label class="field"><span class="lbl">Modelo</span><input id="fModelo" value="${esc(modelo)}" autocomplete="off"><small>Padrão: ${esc(padrao)}. Use um modelo com saída estruturada (Structured Outputs) na Responses API; o Testar conexão confirma se a sua chave tem acesso a ele.</small></label>
      <label class="field"><span class="lbl">Chave da API ${temChave ? '<em>Configurada</em>' : ''}</span><input id="fChave" type="password" autocomplete="new-password" placeholder="${temChave ? 'deixe em branco para manter a atual' : 'sk-…'}" ${doAmbiente ? 'disabled' : ''}><small>${doAmbiente ? 'Chave definida pela variável OPENAI_API_KEY do servidor.' : 'Escrita única: depois de salva, a chave não é mostrada de novo (só "Configurada"). Fica no servidor do Saldovera, fora do navegador. Para apagar, digite APAGAR. No servidor, prefira a variável OPENAI_API_KEY.'}</small></label>`
      : S.prov === 'local' ? `
      <label class="field"><span class="lbl">Endereço do servidor</span><input id="fUrl" value="${esc(c.url_local)}" autocomplete="off"><small>Ollama: http://127.0.0.1:11434 · LM Studio: http://127.0.0.1:1234</small></label>
      <label class="field"><span class="lbl">Modelo</span><input id="fModelo" value="${esc(modelo)}" autocomplete="off"></label>` : '';
    $('notaDados').innerHTML = S.prov === 'anthropic' ? 'Quando um agente com IA é usado, os dados necessários (números, históricos e nomes, com CNPJ/CPF escondidos se você marcar) vão para a Anthropic pela internet. Confira com o cliente e com a política de privacidade do escritório (LGPD). A IA só é usada em empresa autorizada abaixo.'
      : S.prov === 'openai' ? 'Quando um agente com IA é usado, os dados necessários vão para a OpenAI pela internet (com CNPJ/CPF e contas escondidos se você marcar). Na importação, só o cabeçalho e poucas linhas do arquivo são enviados, e a tela mostra o trecho antes. Confira com o cliente e com a política de privacidade do escritório (LGPD). A IA só é usada em empresa autorizada abaixo.'
      : S.prov === 'local' ? 'Os dados vão só para o servidor informado acima.' : '';
    $('btnTestar').disabled = S.prov === 'desligado';
  }
  async function salvar() {
    const body = { provedor: S.prov };
    if ($('fModelo')) body.modelo = $('fModelo').value.trim();
    if ($('fUrl')) body.url_local = $('fUrl').value.trim();
    if ($('fChave') && $('fChave').value.trim()) body.chave = $('fChave').value.trim();
    try { S.cfg = await api('/api/v19/ia/config', { method: 'POST', body: JSON.stringify(body) }); S.prov = S.cfg.provedor; renderConexao(); carregarEmpresa().catch(() => renderPassos(null)); msg('msgConexao', S.cfg.pronta || S.prov === 'desligado' ? 'Salvo.' : 'Salvo. Falta a chave.'); carregarEmpresa(); }
    catch (e) { msg('msgConexao', e.message, true); }
  }
  async function testar() {
    msg('msgConexao', 'Testando…');
    try { const r = await api('/api/v19/ia/teste', { method: 'POST', body: '{}' }); msg('msgConexao', `Conectado: ${r.modelo} respondeu "${r.resposta}".`); carregarUso(); }
    catch (e) { msg('msgConexao', e.message, true); carregarUso(); }
  }
  function msg(id, t, err) { const el = $(id); el.textContent = t; el.className = 'small' + (err ? ' err' : ' ok'); }
  async function carregarEmpresa() {
    if (!cid()) { $('cEmpresa').hidden = true; return; }
    const e = await api('/api/v19/company/' + enc(cid()) + '/ia');
    $('cEmpresa').hidden = false;
    $('tEmpresa').textContent = 'Nesta empresa' + (window.DMF && window.DMF.companyName ? ': ' + window.DMF.companyName : '');
    $('swAtivo').checked = e.ativo; $('swMascarar').checked = e.mascarar;
    msg('msgEmpresa', e.disponivel ? 'IA disponível para esta empresa.' : e.motivo, !e.disponivel && e.ativo);
    renderPassos(e);
  }
  async function salvarEmpresa() {
    try { await api('/api/v19/company/' + enc(cid()) + '/ia', { method: 'POST', body: JSON.stringify({ ativo: $('swAtivo').checked, mascarar: $('swMascarar').checked }) }); await carregarEmpresa(); }
    catch (e) { msg('msgEmpresa', e.message, true); }
  }
  const PAP = { 'Classificador': 'classificador', 'Revisor': 'revisor', 'Investigador de diferenças': 'investigador', 'Mensagem ao cliente': 'mensagem', 'Analista financeiro e tributário': 'analista', 'Leitor de layouts': 'leitor', 'Vero — Pergunte ao Saldovera': 'pergunte' };
  const CAT = [
    ['Vero — Pergunte ao Saldovera', 'Botão "Pergunte ao Vero" no canto de todas as telas da empresa', 'mix', 'Responde perguntas sobre os dados: quanto foi pago de tarifas, impostos, folha ou de um fornecedor, o que falta conciliar, saldos, resumo e comparação entre meses, maiores fornecedores e clientes, notas, indicadores, e explica como usar o Saldovera. Entende continuações ("e em julho?", "só no itaú"). Sem IA responde por regras; com IA entende perguntas livres. Só lê.'],
    ['Leitor de layouts', 'Conciliação → ao importar um arquivo que o Saldovera não conhece → "Ensinar o Saldovera a ler este arquivo"', true, 'A IA escreve a receita de leitura de um extrato ou financeiro novo; o Saldovera lê o arquivo inteiro e só aceita se o saldo fechar. Aprovado, o layout vale nos próximos meses sem IA.'],
    ['Classificador', 'Conciliação → Lançamentos → "Sugerir contas (IA)"', true, 'Sugere a conta dos grupos sem contrapartida, seguindo o plano e as decisões que o escritório já tomou nesta empresa. Aparece como "Sugestão da IA" e só vale depois da sua aprovação.'],
    ['Revisor', 'Conciliação → Lançamentos → "Revisar"', false, 'Antes de exportar: entrada contra despesa, saída contra receita, pagamento na conta de clientes, valor fora do padrão da conta, possível duplicidade.'],
    ['Investigador de diferenças', 'Conciliação → modo só financeiro, quando não fecha com o banco', false, 'Data trocada, sinal invertido, valor digitado com algarismos trocados, lançamento agrupado de um lado e separado do outro, tarifas e rendimentos.'],
    ['Mensagem ao cliente', 'Conciliação → "Mensagem ao cliente"', 'mix', 'Escreve o pedido de explicação dos pendentes para e-mail ou WhatsApp. Com IA, o texto fica mais natural; sem IA, sai de um modelo.'],
    ['Analista financeiro e tributário', 'Radar 360 e Demonstrativos → quadro "Analista"', 'mix', 'Leitura automática por regras (liquidez, endividamento, margens, carga tributária efetiva, regime, consistência) e parecer escrito pela IA com perguntas ao cliente e próximos passos.']];
  function renderCatalogo() {
    $('catalogo').innerHTML = CAT.map(([n, onde, ia, d]) => `<article class="ag-ag"><div class="ag-ag-h"><b>${esc(n)}</b><span class="ag-pill ${ia === true ? 'ia' : ia === 'mix' ? 'mix' : ''}">${ia === true ? 'Usa IA' : ia === 'mix' ? 'Regras + IA' : 'Funciona sem IA'}</span></div><p title="${esc(d)}">${esc(d)}</p><small>${esc(onde)}</small></article>`).join('');
  }
  async function carregarUso() {
    const r = await api('/api/v19/ia/chamadas');
    const F = { pergunte_plano: 'Vero (entender a pergunta)', pergunte_resposta: 'Vero (escrever a resposta)', leitor_layout: 'Leitor de layouts', mapa_colunas: 'Sugestão de colunas (importação)', classificar: 'Classificador', mensagem_cliente: 'Mensagem ao cliente', analista_radar: 'Analista (Radar)', analista_demonstrativos: 'Analista (Demonstrativos)', teste: 'Teste de conexão' };
    $('uso').innerHTML = r.chamadas.length ? `<div class="ag-scroll"><table class="ag-tab"><thead><tr><th>Quando</th><th>Agente</th><th>Empresa</th><th>Modelo</th><th class="v">Enviado</th><th class="v">Tokens</th><th>Resultado</th></tr></thead><tbody>${r.chamadas.map(c => `<tr><td>${esc(new Date(c.quando).toLocaleString('pt-BR', { dateStyle: 'short', timeStyle: 'short' }))}</td><td>${esc(F[c.ferramenta] || c.ferramenta)}</td><td>${esc(c.empresa || '—')}</td><td>${esc(c.modelo)}</td><td class="v">${(c.enviado || 0).toLocaleString('pt-BR')} car.</td><td class="v">${c.tokens_entrada != null ? (c.tokens_entrada + ' / ' + c.tokens_saida) : '—'}</td><td>${c.ok ? '<span class="ag-pill ok">ok</span>' : `<span class="ag-pill bad" title="${esc(c.erro)}">erro</span> <small>${esc(c.erro || '')}</small>`}</td></tr>`).join('')}</tbody></table></div>`
      : '<p class="muted small">Nenhuma chamada à IA ainda.</p>';
  }
  async function carregarLayouts() {
    const r = await api('/api/v19/layouts');
    $('layouts').innerHTML = r.layouts.length ? `<div class="ag-scroll"><table class="ag-tab"><thead><tr><th>Layout</th><th>Tipo</th><th>Origem</th><th></th></tr></thead><tbody>${r.layouts.map(l => `<tr><td>${esc(l.nome)}<small class="muted"> ${esc(l.id)}</small></td><td>${l.tipo === 'finance' ? 'Financeiro' : 'Extrato'}</td><td>${l.origem === 'embutida' ? 'Vem com o Saldovera' : 'Ensinado em ' + esc(String(l.salvo_em || '').slice(0, 10))}</td><td>${l.origem === 'embutida' ? '' : `<button type="button" class="btn link small" data-del="${esc(l.id)}">Apagar</button>`}</td></tr>`).join('')}</tbody></table></div>` : '<p class="muted small">Nenhum layout ainda.</p>';
    $('layouts').querySelectorAll('[data-del]').forEach(b => b.onclick = async () => { try { await api('/api/v19/agentes/layout/' + enc(b.dataset.del), { method: 'DELETE' }); carregarLayouts(); } catch (e) { alert(e.message); } });
  }
  // v1.9.10: passo a passo com o estado real (o que já está feito e o que falta)
  function renderPassos(emp) {
    const c = S.cfg || {}, ligada = c.provedor && c.provedor !== 'desligado', pronta = !!c.pronta;
    const autor = emp ? emp.ativo : false, disp = emp ? emp.disponivel : false;
    const st = (ok, txt) => `<span class="ag-st ${ok ? 'ok' : ''}">${ok ? '✓ ' : ''}${esc(txt)}</span>`;
    const conc = '/conciliar' + (cid() ? '?c=' + enc(cid()) : ''), radar = '/radar' + (cid() ? '?c=' + enc(cid()) : '');
    $('passos').innerHTML = `
      <li><b>Escolha a IA e salve</b> ${st(pronta, pronta ? (c.provedor === 'anthropic' ? 'Claude conectado' : c.provedor === 'openai' ? 'OpenAI (GPT) conectada' : 'Modelo local configurado') : ligada ? 'falta a chave ou o endereço' : 'desligada')}
        <p>No quadro "Conexão com a IA": <b>Claude (Anthropic)</b> ou <b>OpenAI (GPT)</b> com a chave da API (a chave fica só no Saldovera) ou um <b>modelo local</b> (Ollama/LM Studio). Clique em Salvar e depois em <b>Testar conexão</b>.</p></li>
      <li><b>Autorize esta empresa</b> ${st(disp, cid() ? (disp ? 'autorizada' : autor ? 'autorizada, mas a IA não está pronta' : 'não autorizada') : 'abra uma empresa')}
        <p>Cada empresa precisa de autorização própria, porque os dados dela vão para o provedor. Deixe <b>Esconder CNPJ, CPF e números de conta</b> marcado.</p></li>
      <li><b>Use os botões nas telas</b>
        <p><a href="${conc}">Conciliação</a>: <b>Sugerir contas (IA)</b> para o que ficou sem contrapartida, <b>Revisar</b> antes de exportar, <b>Mensagem ao cliente</b> para os pendentes e <b>Ensinar o Saldovera a ler este arquivo</b> quando um extrato novo não for reconhecido.
        <a href="${radar}">Radar 360</a> e Demonstrativos: quadro <b>Analista</b>. Em qualquer tela da empresa: <b>Pergunte ao Vero</b> (o rosto do Vero na barra, ao lado de Buscar). Tudo que a IA sugere aparece marcado e só vale depois que você aprova.</p></li>`;
  }
  async function boot() {
    S.csrf = (await fetch('/api/bootstrap', { credentials: 'same-origin', cache: 'no-store' }).then(r => r.json())).csrf;
    S.cfg = await api('/api/v19/ia/config'); S.prov = S.cfg.provedor;
    renderConexao(); renderCatalogo(); renderPassos(null);
    $('btnSalvar').onclick = salvar; $('btnTestar').onclick = testar;
    $('swAtivo').onchange = salvarEmpresa; $('swMascarar').onchange = salvarEmpresa;
    await Promise.all([carregarEmpresa().catch(() => {}), carregarUso().catch(() => {}), carregarLayouts().catch(() => {})]);
    if (window.SVReveal) window.SVReveal.done();
  }
  boot().catch(e => { document.querySelector('.ag-top p').textContent = e.message; if (window.SVReveal) window.SVReveal.done(); });
  // v1.9.8 — opção "Mostrar mascote"
  (function vero() {
    const fig = document.getElementById('veroFig'), on = document.getElementById('veroOn');
    if (!fig || !on || !window.SVMascote) return;
    const pinta = () => { on.checked = SVMascote.ativo(); fig.innerHTML = SVMascote.ativo() ? SVMascote.svg('', 'pronto', 84) : ''; };
    on.onchange = () => { SVMascote.ativar(on.checked); pinta(); };
    document.addEventListener('sv-theme', pinta); pinta();
  })();
})();
