/* Saldovera v3.0.63: XML com CFOP/NCM (NF-e), código do serviço (NFS-e), contas por NCM, sugestões e classificação em lote.
   Saldovera v3.0.57: a mesma tela trabalha com o relatório do MV (só mercadorias, se quiser) ou com os XML (NFS-e, CT-e, NF-e).
   Saldovera v3.0.53 — Provisões › Notas de entrada (MV). Fornecedores à esquerda; ao clicar, as contas do fornecedor
   (valem para todas as notas dele e para os próximos meses) e as notas, com exceção de débito por nota. */
(function () {
  'use strict';
  const $ = id => document.getElementById(id);
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const enc = encodeURIComponent;
  const brData = iso => iso ? iso.split('-').reverse().join('/') : '';
  const plur = (n, a, b) => `${Number(n).toLocaleString('pt-BR')} ${Number(n) === 1 ? a : b}`;
  const S = { csrf: '', cid: '', sha: '', res: null, sel: '', contas: [], det: null, q: '', so: false, mes: '', tipo: '' };
  // v3.0.63: filtro da visão do MV — só mercadoria e/ou um mês (lista, números, fornecedor e TXT seguem o que está na tela)
  const MESES = ['janeiro', 'fevereiro', 'março', 'abril', 'maio', 'junho', 'julho', 'agosto', 'setembro', 'outubro', 'novembro', 'dezembro'];
  const nomeMes = m => `${MESES[+m.slice(5, 7) - 1]}/${m.slice(0, 4)}`;
  // v3.0.72: no XML também — mês e tipo (mercadoria, serviço, frete); números, lista e fornecedor seguem o filtro
  const filtroQs = () => XML ? `mes=${encodeURIComponent(S.mes || '')}&tipo=${encodeURIComponent(S.tipo || '')}` : `so_nfe=${$('mvSoNfe').checked ? 1 : 0}&mes=${encodeURIComponent(S.mes || '')}`;
  const chaveMes = () => 'sv.' + (XML ? 'xml' : 'mv') + '.mes.' + S.cid;
  /* v3.0.220 (a3): toast único em window.SVToast (sv_ui.js) — 4,5s ok / 9s erro, role=alert. */
  async function api(path, opts = {}) {
    const headers = { ...(opts.headers || {}) };
    if (opts.method && opts.method !== 'GET') headers['x-dmf-csrf'] = S.csrf;
    if (opts.json !== undefined) { headers['content-type'] = 'application/json'; opts = { ...opts, body: JSON.stringify(opts.json) }; }
    let r = await fetch(path, { credentials: 'same-origin', cache: 'no-store', ...opts, headers });
    // v3.0.63: sessão vencida ou token trocado → renova a sessão e repete uma vez (o pedido rejeitado não gravou nada)
    if ((r.status === 401 || r.status === 403) && !opts._repetido) {
      const b0 = await r.clone().json().catch(() => ({}));
      if (/sess[aã]o/i.test(String(b0.detail || ''))) {
        try { S.csrf = (await fetch('/api/bootstrap', { credentials: 'same-origin', cache: 'no-store' }).then(x => x.json())).csrf; if (window.DMF) window.DMF.token = S.csrf; } catch (_) {}
        return api(path, { ...opts, _repetido: true });
      }
    }
    const b = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(r.status === 401 || r.status === 403 ? 'A sessão expirou e não foi possível renová-la. Aperte F5 para recarregar a página (o que já foi salvo continua salvo).'
                                : (typeof b.detail === 'string' ? b.detail : 'Não foi possível concluir a operação'));
    return b;
  }
  let XML = false;   // v3.0.57: muda com o botão (relatório do MV ou XML)
  const A = () => '/api/v22/company/' + enc(S.cid) + '/notas-mv';
  const X = () => '/api/v22/company/' + enc(S.cid) + '/notas-xml';
  const AJ = { CSRF: 'a diferença é CSRF retida', IRRF: 'a diferença é IRRF retido', ISS: 'a diferença é ISS retido', INSS: 'a diferença é INSS retido',
    caucao: 'a diferença é retenção contratual / caução (fica no fornecedor)',   // v3.0.92
    desconto: 'a diferença é desconto do fornecedor (a nota entra pelo valor menor)',   // v3.0.173
    valor_cheio: 'não há retenção pelo tomador: fornecedor recebe o valor cheio' };   // v3.0.93
  const nomeConta = c => { if (!c) return ''; const x = S.contas.find(k => k.code === c); return x ? x.description : '⚠ conta não encontrada no plano'; };
  const campo = (id, rot, val, dica) => `<label class="fld">${rot}<input id="${id}" data-conta value="${esc(val || '')}" placeholder="Código ou nome" data-conta><span class="nm">${esc(nomeConta(val) || dica || '')}</span></label>`;
  const ligarNomes = root => root.querySelectorAll('input[data-conta]').forEach(i => i.addEventListener('change', () => { const n = i.parentElement.querySelector('.nm'); if (n) n.textContent = nomeConta(i.value.trim()); }));
  const setorOpts = (lst, val, vazio) => `<option value="">${esc(vazio)}</option>` + (lst || []).map(x => `<option value="${esc(x.code)}"${x.code === val ? ' selected' : ''}>${esc(x.code)} · ${esc(x.nome)}</option>`).join('')
    + (val && !(lst || []).some(x => x.code === val) ? `<option value="${esc(val)}" selected>${esc(val)}</option>` : '') + '<option value="__novo">+ Incluir setor…</option>';
  // v3.0.59: setor (centro de custo) que não está na lista: código como no sistema contábil + nome; fica guardado para a empresa
  function novoSetor(sl, antes) {
    let d = $('setDlg');
    if (!d) {
      d = document.createElement('dialog'); d.id = 'setDlg'; d.className = 'dialog';
      d.innerHTML = `<form method="dialog" id="setF"><h2>Incluir setor (centro de custo)</h2><p class="small muted">Use o mesmo código do centro de custo no sistema contábil. O setor fica na lista desta empresa.</p>
        <div class="exp-datas"><label>Código <input id="setC" inputmode="numeric" maxlength="9" required></label><label>Nome <input id="setN" maxlength="60" required></label></div>
        <p id="setE" class="err small" hidden></p><div class="dialog-actions"><button value="cancel" class="btn ghost" formnovalidate>Cancelar</button><button value="ok" class="btn primary">Incluir setor</button></div></form>`;
      document.body.appendChild(d);
    }
    $('setC').value = $('setN').value = ''; $('setE').hidden = true;
    $('setF').onsubmit = async ev => {
      if (ev.submitter && ev.submitter.value === 'cancel') return;
      ev.preventDefault();
      try { const r = await api('/api/v22/company/' + enc(S.cid) + '/notas-setores', { method: 'POST', json: { code: $('setC').value.trim(), nome: $('setN').value } });
        d.close('ok'); const o = document.createElement('option'); o.value = r.setor.code; o.textContent = `${r.setor.code} · ${r.setor.nome}`;
        sl.insertBefore(o, sl.querySelector('option[value="__novo"]')); sl.value = r.setor.code; sl.dispatchEvent(new Event('change', { bubbles: true }));
      } catch (e) { $('setE').textContent = e.message; $('setE').hidden = false; }
    };
    d.onclose = () => { if (d.returnValue !== 'ok') sl.value = antes; };
    d.showModal(); setTimeout(() => $('setC').focus(), 30);
  }
  document.addEventListener('focusin', e => { if (e.target.matches && e.target.matches('#fSetor, select.nset')) e.target.dataset.antes = e.target.value; });
  document.addEventListener('change', e => { const t = e.target; if (t.matches && t.matches('#fSetor, select.nset') && t.value === '__novo') { e.stopImmediatePropagation(); novoSetor(t, t.dataset.antes || ''); } }, true);
  const IMP = { CSRF: 'CSRF retida a recolher (PIS, COFINS e CSLL)', IRRF: 'IRRF retido a recolher', ISS: 'ISS retido a recolher', INSS: 'INSS retido a recolher', OUTROS: 'Outras retenções' };

  // v3.0.56: o que fazer com a nota que o XML não fecha (só por escolha do usuário; nada é presumido)
  function ajSel(n) {
    if (n.cancelada) return '';
    if (n.ignorada && !n.ajuste) return `<select class="naj" data-ch="${esc(n.chave)}" aria-label="Ajuste desta nota"><option value="">Fora da provisão</option><option value="incluir">incluir mesmo assim</option></select>`;
    const op = [['', n.ignorada ? 'Voltar para a provisão' : (n.ajuste ? 'Desfazer a escolha' : 'O que fazer com esta nota?')]];
    if (n.ajustavel === 'falta') Object.entries(AJ).forEach(([k, v]) => op.push([k, v]));
    if (n.ajustavel === 'negativo') op.push(['manter_retencao', 'manter as retenções do XML (fornecedor recebe bruto − retenções)'], ['sem_retencao', 'sem retenção pelo tomador (fornecedor recebe o valor cheio do XML)']);
    if ((n.ajustavel === 'mista' || n.ajustavel === 'outras') && n.ajuste !== 'incluir') op.push(['incluir', 'provisionar a nota inteira (há cobrança)']);
    if (n.ajustavel === 'tomador' && n.ajuste !== 'incluir') op.push(['incluir', 'a nota é desta empresa (incluir)']);
    if (n.ajuste === 'incluir' && !op.some(o => o[0] === 'incluir')) op.push(['incluir', 'nota inteira na provisão']);
    if (!n.ignorada) op.push(['ignorar', 'deixar fora da provisão']);
    if (op.length < 2 && !n.ajuste) return '';
    return `<select class="naj" data-ch="${esc(n.chave)}" aria-label="Ajuste desta nota">${op.map(([k, v]) => `<option value="${k}"${k === (n.ajuste || '') ? ' selected' : ''}>${esc(v)}</option>`).join('')}</select>`;
  }

  // v3.0.63: conta por NCM (vale para o NCM em todas as NF-e, de qualquer fornecedor)
  const DEST = { '': 'Destino (opcional)', estoque: 'Estoque', consumo: 'Material de consumo', imobilizado: 'Imobilizado', despesa: 'Despesa' };
  function dlgNcm(it) {
    let d = $('ncmDlg');
    if (!d) {
      d = document.createElement('dialog'); d.id = 'ncmDlg'; d.className = 'dialog';
      d.innerHTML = `<form method="dialog" id="ncmF"><h2>Conta por NCM</h2><p class="small muted" id="ncmP"></p>
        <label class="fld">Vale para<select id="ncmA"></select></label>
        <label class="fld">Destino na empresa<select id="ncmD">${Object.entries(DEST).map(([k, v]) => `<option value="${k}">${esc(v)}</option>`).join('')}</select></label>
        <label class="fld">Conta de débito<input id="ncmC" data-conta placeholder="Código ou nome" required><span class="nm" id="ncmN"></span></label>
        <p class="small muted">O CFOP do fornecedor não diz se é estoque, consumo ou imobilizado: isso depende do uso aqui. A conta escolhida vale para os itens deste NCM em todas as notas; a conta do fornecedor fica para os outros itens, e o "Débito só desta nota" continua valendo acima de tudo.</p>
        <p id="ncmE" class="err small" hidden></p><div class="dialog-actions"><button value="cancel" class="btn ghost" formnovalidate>Cancelar</button><button value="ok" class="btn primary">Salvar conta do NCM</button></div></form>`;
      document.body.appendChild(d);
      $('ncmC').addEventListener('change', () => { $('ncmN').textContent = nomeConta($('ncmC').value.trim()); });
    }
    const ncm = String(it.ncm || '').replace(/\D/g, '');
    $('ncmP').textContent = `${it.produto} · NCM ${it.ncm_fmt}${it.capitulo ? ' (' + it.capitulo + ')' : ''}`;
    $('ncmA').innerHTML = [[8, `só este NCM (${it.ncm_fmt})`], [4, `todos os NCM ${ncm.slice(0, 4)}… (a posição)`], [2, `todo o capítulo ${ncm.slice(0, 2)}${it.capitulo ? ' · ' + it.capitulo : ''}`]]
      .filter(([k]) => ncm.length >= k).map(([k, t]) => `<option value="${ncm.slice(0, k)}">${esc(t)}</option>`).join('');
    if (it.regra_ncm) $('ncmA').value = it.regra_ncm;
    $('ncmC').value = it.conta || ''; $('ncmN').textContent = nomeConta(it.conta || ''); $('ncmD').value = it.imobilizado ? 'imobilizado' : ''; $('ncmE').hidden = true;
    $('ncmF').onsubmit = async ev => {
      if (ev.submitter && ev.submitter.value === 'cancel') return;
      ev.preventDefault();
      try { await api(X() + '/ncm', { method: 'POST', json: { prefixo: $('ncmA').value, debito: $('ncmC').value.trim(), destino: $('ncmD').value } });
        d.close('ok'); window.SVToast(`Conta do NCM ${$('ncmA').value} salva: vale para todas as notas.`); await abrir(S.sha, true);
      } catch (e) { $('ncmE').textContent = e.message; $('ncmE').hidden = false; }
    };
    d.showModal(); setTimeout(() => $('ncmC').focus(), 30);
  }
  // v3.0.72.3: de onde veio a conta do item
  function origemConta(it) {
    const r = it.regra_ncm || '';
    return r === 'ITEM' ? 'escolhida só nesta nota' : r === 'PROD' ? 'lembrada para este produto do fornecedor' : r === 'IMOB' ? 'grupo Imobilizado (conta geral)' : r.startsWith('IMOB:') ? 'grupo ' + (({ 'IMOB:INFO': 'Imobilizado · Computadores', 'IMOB:MED': 'Imobilizado · Equip. médico-hospitalares', 'IMOB:MOV': 'Imobilizado · Móveis', 'IMOB:ELE': 'Imobilizado · Eletrodomésticos', 'IMOB:VEI': 'Imobilizado · Veículos', 'IMOB:MAQ': 'Imobilizado · Máquinas (demais)' })[r] || 'Imobilizado') : r === 'SOFT' ? 'grupo Software e licenças'
      : r === 'OEM' ? 'grupo Licença OEM' : r === 'OEM_EQUIP' ? 'licença OEM do equipamento desta nota: integra o custo (CPC 04)' : `regra do NCM ${r}`;
  }
  // v3.0.72.3: conta de UM item só nesta nota (não cria regra para as próximas)
  function dlgItem(n, it) {
    let d = $('itcDlg');
    if (!d) {
      d = document.createElement('dialog'); d.id = 'itcDlg'; d.className = 'dialog';
      d.innerHTML = `<form method="dialog" id="itcF"><h2>Conta só nesta nota</h2><p class="small muted" id="itcP"></p>
        <label class="fld">Conta de débito<input id="itcC" data-conta list="contas" placeholder="Código ou nome"><span class="nm" id="itcN"></span></label>
        <label class="chk small"><input type="checkbox" id="itcS"> Usar também nas próximas notas deste produto deste fornecedor</label>
        <p class="small muted">Vale só para este item desta nota, acima das regras de NCM e de grupo. Para as próximas notas, use as contas por grupo ou "conta por NCM". Deixe vazio para voltar à regra.</p>
        <p id="itcE" class="err small" hidden></p><div class="dialog-actions"><button value="cancel" class="btn ghost" formnovalidate>Cancelar</button><button value="ok" class="btn primary">Salvar</button></div></form>`;
      document.body.appendChild(d);
      $('itcC').addEventListener('change', () => { $('itcN').textContent = nomeConta($('itcC').value.trim()); });
    }
    $('itcP').textContent = `${it.produto} · R$ ${it.valor} · NF ${n.numero || ''}`;
    $('itcS').checked = it.regra_ncm === 'PROD';
    $('itcC').value = it.regra_ncm === 'ITEM' || it.regra_ncm === 'PROD' ? it.conta : ''; $('itcN').textContent = nomeConta($('itcC').value); $('itcE').hidden = true;
    $('itcF').onsubmit = async ev => {
      if (ev.submitter && ev.submitter.value === 'cancel') return;
      ev.preventDefault();
      try { await api(X() + '/item', { method: 'POST', json: { chave: n.chave, item: it.n, debito: $('itcC').value.trim(), sempre: $('itcS').checked } });
        d.close('ok'); window.SVToast($('itcC').value.trim() ? 'Conta do item salva só nesta nota.' : 'O item voltou para a regra.'); await abrir(S.sha, true);
      } catch (e) { $('itcE').textContent = e.message; $('itcE').hidden = false; }
    };
    d.showModal(); setTimeout(() => $('itcC').focus(), 30);
  }
  const fmtCnpj = c => String(c || '').replace(/^(\d{2})(\d{3})(\d{3})(\d{4})(\d{2})$/, '$1.$2.$3/$4-$5');
  function natNota(n) {
    if (!XML) return '';
    const sv = n.servico || {}, op = n.operacao || {};
    if (sv.item) return `<span class="s" title="${esc(sv.descricao || sv.grupo || '')}">Serviço ${esc(sv.item)}${n.regime === 'MEI' ? ' · MEI' : ''}</span>`;
    if (op.cfops && op.cfops.length) return `<span class="s" title="${esc(n.natureza_op)}">CFOP ${esc(op.texto)}</span>`;
    return '';
  }
  function itensHtml(n) {
    if (!XML || !(n.itens || []).length) return '';
    return `<button type="button" class="lnk" data-it="${esc(n.chave)}">ver ${plur(n.itens.length, 'item', 'itens')}</button>`;
  }
  // v3.0.63: os itens abrem numa linha inteira abaixo da nota (não apertam as colunas da tabela)
  function itensLinha(n) {
    if (!XML || !(n.itens || []).length) return '';
    return `<tr class="mv-itens-tr" hidden data-iv="${esc(n.chave)}"><td colspan="8"><div class="mv-itens"><table class="tbl"><thead><tr><th>Produto</th><th>NCM</th><th>CFOP</th><th class="n">Qtde</th><th class="n">Unitário</th><th class="n">Valor</th><th>Conta</th></tr></thead><tbody>
      ${n.itens.map((it, k) => `<tr><td>${esc(it.produto)}${it.imobilizado ? '<span class="chip warn" title="Acima de R$ 1.200 em capítulo de bens duráveis: confira se é imobilizado">possível imobilizado</span>' : ''}${it.consumo_peca ? '<span class="chip" title="Descartável, acessório ou peça de reposição: mesmo caro, não é imobilizado (CPC 27, itens 7 e 8). Se for um bem, use só nesta nota.">consumo ou peça</span>' : ''}${it.grupo && !it.imobilizado ? `<span class="s">${esc(it.grupo)}</span>` : ''}</td>
        <td>${esc(it.ncm_fmt)}${it.capitulo ? `<span class="s">${esc(it.capitulo)}</span>` : ''}</td><td title="${esc(it.cfop_nome)}">${esc(it.cfop)}${it.cfop_tipo !== 'compra' ? `<span class="s">${esc(it.cfop_nome || it.cfop_tipo)}</span>` : ''}</td>
        <td class="n">${esc(it.quantidade)} ${esc(it.unidade)}</td><td class="n">${esc(it.unitario)}</td><td class="n">${esc(it.valor)}</td>
        <td>${it.conta ? `${esc(it.conta)} · ${esc(nomeConta(it.conta))}<span class="s">${esc(origemConta(it))}</span>` : `<span class="s">conta do fornecedor${it.software ? ' · defina a conta do grupo Software' : ''}</span>`}
          <span class="mv-it-acoes">${it.regra_ncm === 'ITEM' ? '' : `<button type="button" class="lnk" data-ncm="${esc(n.chave)}|${k}">${it.conta && /^\d/.test(it.regra_ncm || '') ? 'trocar' : 'conta por NCM'}</button>`}<button type="button" class="lnk" data-itc="${esc(n.chave)}|${k}">${it.regra_ncm === 'ITEM' ? 'trocar só nesta nota' : 'só nesta nota'}</button></span></td></tr>`).join('')}
      </tbody></table></div></td></tr>`;
  }

  // ------------------------------------------------------------ modo (SPED x MV)
  function modo(m) {
    document.querySelectorAll('#pvModo button').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.v === m)));
    const mv = m === 'mv' || m === 'xml';
    document.body.classList.toggle('modo-mv', mv);
    $('mvArea').hidden = !mv;
    try { localStorage.setItem('sv.provisao.modo', m); } catch (_) {}
    if (!mv) return;
    XML = m === 'xml'; rotulos();
    S.sel = ''; S.sha = ''; S.res = null; $('mvDet').innerHTML = ''; $('mvLista').innerHTML = '';
    boot().catch(e => window.SVToast(e.message, 'erro'));
  }
  $('pvModo').addEventListener('click', ev => { const b = ev.target.closest('button'); if (b) modo(b.dataset.v); });

  async function boot() {
    S.csrf = (await fetch('/api/bootstrap', { credentials: 'same-origin', cache: 'no-store' }).then(r => r.json())).csrf;
    if (window.DMF) window.DMF.token = S.csrf;
    S.cid = window.DMF && window.DMF.cid; if (!S.cid) return;
    try { S.contas = (await api('/api/v22/company/' + enc(S.cid) + '/sped-provisao')).contas || []; } catch (_) { S.contas = []; }
    if (!$('contas').options.length) $('contas').innerHTML = S.contas.map(c => `<option value="${esc(c.code)}">${esc(c.class_code)} · ${esc(c.description)}</option>`).join('');
    if (XML) { await abrir(''); return; }
    const l = await api(A());
    $('mvArq').innerHTML = l.arquivos.map(a => `<option value="${a.sha}">${esc(brData(a.inicio))} a ${esc(brData(a.fim))} · ${esc(a.nome)} · ${a.notas} notas</option>`).join('');
    $('mvArq').hidden = !l.arquivos.length;
    if (l.arquivos.length) await abrir(l.arquivos[0].sha);
    else { $('mvVazio').hidden = false; $('mvKpis').hidden = $('mvWork').hidden = $('mvDel').hidden = true; $('mvGerar').hidden = false; $('mvGerar').setAttribute('aria-disabled', 'true'); $('mvGerarHint').textContent = 'Importe um relatório do MV para gerar o arquivo.'; }
  }

  async function abrir(sha, manterSel) {
    S.sha = sha; if (!XML) $('mvArq').value = sha;
    if (!S.mes) { try { S.mes = localStorage.getItem(chaveMes()) || ''; } catch (_) {} }
    const url = () => (XML ? X() + '?' : A() + '/' + sha + '?') + filtroQs();
    S.res = await api(url());
    {
      const ms = (S.res.meses_todos || []).slice().reverse();
      if (S.mes && !ms.includes(S.mes)) { S.mes = ''; S.res = await api(url()); }
      $('mvMes').innerHTML = '<option value="">Todos os meses</option>' + ms.map(m => `<option value="${m}">${nomeMes(m)}</option>`).join('');
      $('mvMes').value = S.mes; $('mvMes').hidden = false; $('mvMes').disabled = ms.length < 2; $('mvMes').title = ms.length < 2 ? 'Só há um mês nas notas importadas.' : 'Mostrar e gerar só as notas deste mês';
      $('mvTipo').hidden = !XML; $('mvTipo').value = S.tipo;
    }
    if (XML) { $('mvData').value = S.res.data || 'emissao'; $('mvData').hidden = false; $('mvData').disabled = !S.res.notas;
      $('mvSoMv').value = S.res.so_mv ? '1' : '0'; $('mvSoMv').hidden = false; $('mvSoMv').disabled = !(S.res.notas || S.res.ignoradas); }
    if (XML && !S.res.notas && (S.mes || S.tipo)) {           // filtro sem notas: mostra o painel vazio do filtro, não a tela inicial
      $('mvVazio').hidden = true; $('mvDel').hidden = false; $('mvKpis').hidden = false; $('mvWork').hidden = true; $('mvGerar').hidden = true;
      $('mvKpis').innerHTML = `<div class="kpi emp"><b>Nenhuma nota</b><span>${S.tipo ? esc($('mvTipo').selectedOptions[0].textContent.toLowerCase()) : 'notas'}${S.mes ? ' de ' + nomeMes(S.mes) : ''} na provisão</span></div>`;
      return;
    }
    if (XML && !S.res.notas) { $('mvVazio').hidden = false; $('mvKpis').hidden = $('mvWork').hidden = $('mvDel').hidden = true; $('mvGerar').hidden = false; $('mvGerar').setAttribute('aria-disabled', 'true'); $('mvGerarHint').textContent = 'Importe os XML das notas para gerar o arquivo.'; return; }
    $('mvVazio').hidden = true; $('mvDel').hidden = false; $('mvKpis').hidden = $('mvWork').hidden = $('mvGerar').hidden = false; $('mvGerar').setAttribute('aria-disabled', 'false'); $('mvGerarHint').textContent = '';
    const fs = S.res.fornecedores;
    if (!manterSel || !(S.sel === 'imp' || S.sel === 'ncm' || S.sel === 'cmv' || S.sel === 'conf' || S.sel === 'grp' || S.sel === 'rtc' || fs.some(f => f.cod === S.sel))) S.sel = S.res.impostos_tipos.some(t => !S.res.impostos[t]) ? 'imp' : (fs.find(f => f.revisar) || fs[0] || {}).cod || '';
    kpis(); lista(); await detalhe();
  }

  function kpis() {
    const r = S.res;
    $('mvKpis').innerHTML = `<div class="kpi emp"><b>${esc(r.empresa)}</b><span>${XML && r.data === 'competencia' ? 'competência' : 'emissão'} de ${brData(r.inicio)} a ${brData(r.fim)}</span></div>
      <div class="kpi"><b>${r.notas}</b><span>${!XML && r.filtro && (r.filtro.so_nfe || r.filtro.mes) ? `notas${r.filtro.so_nfe ? ' de mercadoria' : ''}${r.filtro.mes ? ' de ' + nomeMes(r.filtro.mes) : ''}${r.servico_ocultas ? ` · ${r.servico_ocultas} de serviço ocultas` : ''}` : ''}${XML ? (S.mes ? nomeMes(S.mes) + ': ' : '') + esc(Object.entries(r.modelos || {}).map(([m, q]) => q + ' ' + m).join(' · ') || 'notas') + (r.devolucoes ? ` · ${plur(r.devolucoes, 'devolução', 'devoluções')}` : '') + (r.canceladas ? ` · ${r.canceladas} canceladas` : '') + (r.ignoradas - (r.canceladas || 0) ? ` · ${r.ignoradas - (r.canceladas || 0)} fora` : '') : (r.filtro && (r.filtro.so_nfe || r.filtro.mes) ? '' : 'notas')}</span></div><div class="kpi"><b>${r.prontas}</b><span>prontas para o sistema contábil</span></div>
      <div class="kpi"><b class="${r.revisar ? 'no' : 'ok'}">${r.revisar}</b><span>faltando conta ou a revisar</span></div>
      <div class="kpi"><b>${r.exportadas}</b><span>já foram para o sistema contábil</span></div><div class="kpi"><b>R$ ${esc(r.total)}</b><span>total das notas${XML && (S.mes || S.tipo) ? ' do filtro' : ''}${XML ? ' na provisão' : ''}</span></div>`;
    // v3.0.84: próximo passo das provisões (o mesmo desenho do Painel e do Razão)
    const seta = '<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M5 12h14M13 6l6 6-6 6"/></svg>';
    const f1 = (r.fornecedores || []).filter(f => f.revisar).sort((a, b) => b.revisar - a.revisar)[0];
    let px = '';
    if (r.revisar && f1) px = `<div class="px-txt"><span>Próximo passo</span><b>${plur(r.revisar, 'nota falta', 'notas faltam')} conta ou revisão</b><small>Comece por ${esc(f1.nome)} (${plur(f1.revisar, 'nota', 'notas')}): a conta escolhida vale para as próximas.</small></div><button type="button" class="px-ir" data-pxs="${esc(f1.cod)}">Classificar${seta}</button>`;
    else if (r.prontas) px = `<div class="px-txt"><span>Próximo passo</span><b>${plur(r.prontas, 'nota pronta', 'notas prontas')} para o sistema contábil</b><small>Tudo classificado: gere o arquivo e importe no sistema contábil.</small></div><button type="button" class="px-ir" data-pxg="1">${esc($('mvGerar').textContent)}${seta}</button>`;
    if (px) {
      $('mvKpis').insertAdjacentHTML('beforeend', `<div class="sv-prox">${px}</div>`);
      const b = $('mvKpis').querySelector('.sv-prox .px-ir');
      b.onclick = () => { if (b.dataset.pxg) { $('mvGerar').click(); return; }
        const it = document.querySelector(`#mvLista .item[data-s="${CSS.escape(b.dataset.pxs)}"]`); if (it) { it.click(); it.scrollIntoView({ block: 'nearest' }); } };
    }
  }

  function lista() {
    const r = S.res, falt = r.impostos_tipos.filter(t => !r.impostos[t]).length;
    $('mvLista').innerHTML = `<button type="button" class="item" data-s="imp" aria-current="${S.sel === 'imp'}"><span class="cf">%</span><span class="nm">Contas das retenções</span><span class="vl"></span>
        <span class="ch"><span class="chip ${falt ? 'warn' : 'prov'}">${falt ? plur(falt, 'imposto sem conta', 'impostos sem conta') : 'Configurado'}</span></span></button>
      ${!XML ? `<button type="button" class="item" data-s="cmv" aria-current="${S.sel === 'cmv'}"><span class="cf">#</span><span class="nm">Estoques do MV no sistema contábil</span><span class="vl"></span>
        <span class="ch"><span class="chip">${r.contas_mv ? plur(r.contas_mv, 'regra', 'regras') : 'opcional'}</span></span></button>` : ''}
      ${XML ? `<button type="button" class="item" data-s="conf" aria-current="${S.sel === 'conf'}"><span class="cf">✓</span><span class="nm">Conferência com o SIEG</span><span class="vl"></span>
        <span class="ch"><span class="chip">${plur(r.notas + r.ignoradas, 'nota lida', 'notas lidas')}</span></span></button>
        <button type="button" class="item" data-s="rtc" aria-current="${S.sel === 'rtc'}"><span class="cf">§</span><span class="nm">IBS/CBS: conferência com a tabela oficial</span><span class="vl"></span>
        <span class="ch"><span class="chip">Reforma Tributária</span></span></button>
        <button type="button" class="item" data-s="grp" aria-current="${S.sel === 'grp'}"><span class="cf">≡</span><span class="nm">Contas por grupo de itens (mercadorias)</span><span class="vl"></span>
        <span class="ch"><span class="chip">medicamento, material, imobilizado…</span></span></button>` : ''}
      ${XML ? `<button type="button" class="item" data-s="ncm" aria-current="${S.sel === 'ncm'}"><span class="cf">#</span><span class="nm">Contas por NCM (mercadorias)</span><span class="vl"></span>
        <span class="ch"><span class="chip">${r.ncm_regras ? plur(r.ncm_regras, 'regra', 'regras') : 'opcional'}</span></span></button>` : ''}
      <div class="grp"><span>Fornecedores</span><span>${r.fornecedores.length}</span></div>
      <div class="mv-busca"><input type="search" id="mvQ" placeholder="Buscar fornecedor, CNPJ ou serviço" value="${esc(S.q)}" aria-label="Buscar fornecedor">
        <label><input type="checkbox" id="mvSo"${S.so ? ' checked' : ''}> só a classificar</label></div>
      ${r.fornecedores.map(f => `<button type="button" class="item" data-s="${esc(f.cod)}" data-k="${esc((f.nome + ' ' + f.cod + ' ' + (f.natureza || '')).toUpperCase())}" data-falta="${f.revisar ? 1 : 0}" aria-current="${S.sel === f.cod}"><span class="cf">${f.notas}</span><span class="nm" title="${esc(f.nome)}">${esc(f.nome)}</span><span class="vl">${esc(f.total)}</span>
        <span class="ch"><span class="chip ${f.revisar ? 'warn' : 'prov'}">${f.revisar ? (f.regra.debito && f.regra.credito ? plur(f.revisar, 'nota a revisar', 'notas a revisar') : 'Falta classificar') : 'Pronto'}</span>${XML && f.natureza ? `<span class="chip ex">${esc(f.natureza)}</span>` : ''}</span></button>`).join('')}`;
    $('mvLista').querySelectorAll('[data-s]').forEach(b => b.addEventListener('click', () => { S.sel = b.dataset.s; lista(); detalhe(); }));
    const filtra = () => {
      const q = S.q.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toUpperCase().trim(), qd = q.replace(/\D/g, '');
      $('mvLista').querySelectorAll('[data-k]').forEach(b => { const k = b.dataset.k.normalize('NFD').replace(/[\u0300-\u036f]/g, '');
        b.hidden = (S.so && b.dataset.falta !== '1') || !!(q && !k.includes(q) && !(qd.length >= 3 && k.includes(qd))); });
    };
    $('mvQ').addEventListener('input', () => { S.q = $('mvQ').value; filtra(); });
    $('mvSo').addEventListener('change', () => { S.so = $('mvSo').checked; filtra(); });
    filtra();
  }

  // v3.0.72: os números do XML separados por mês e tipo — o mesmo recorte do painel do SIEG — e o que ficou fora, com o motivo
  function detConf(d) {
    const r = S.res, num = s => +String(s).replace(/\./g, '').replace(',', '.'), br = v => v.toLocaleString('pt-BR', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
    const chave = x => x.mes + '|' + x.modelo, linhas = {};
    [['prov', r.totais], ['fora', r.totais_fora], ['canc', r.totais_canceladas]].forEach(([k, l]) => (l || []).forEach(x => {
      const o = linhas[chave(x)] = linhas[chave(x)] || { mes: x.mes, modelo: x.modelo }; o[k] = x; }));
    const ls = Object.values(linhas).filter(o => !S.mes || o.mes === S.mes).sort((a, b) => a.mes < b.mes ? -1 : a.mes > b.mes ? 1 : a.modelo < b.modelo ? -1 : 1);
    const c = (o, k) => o[k] ? `${o[k].notas}<span class="s">R$ ${esc(o[k].valor)}${k === 'prov' && o[k].liquido !== o[k].valor ? `<br>provisão: R$ ${esc(o[k].liquido)}${o[k].devolucoes !== '0,00' ? ` (devoluções ${esc(o[k].devolucoes)})` : ' (menos desconto)'}` : ''}</span>` : '—';
    const tot = o => ['prov', 'fora', 'canc'].reduce((s, k) => s + (o[k] ? o[k].notas : 0), 0), totv = o => ['prov', 'fora', 'canc'].reduce((s, k) => s + (o[k] ? num(o[k].valor) : 0), 0);
    d.innerHTML = `<div class="card"><h2>Conferência com o SIEG</h2><p class="sub">Compare a coluna <b>Lidas</b> com o painel "Visão geral dos XMLs" do SIEG no mesmo mês. Os valores são o bruto de cada XML, somado como no SIEG. Na provisão, o desconto incondicionado sai e a devolução entra negativa (linha de baixo). CT-e só entra quando a empresa é a tomadora do frete (quem paga).</p>
      <div class="tbl-wrap"><table class="tbl"><thead><tr><th>Mês</th><th>Tipo</th><th class="n">Lidas</th><th class="n">Na provisão</th><th class="n">Fora (nada a pagar)</th><th class="n">Canceladas</th></tr></thead><tbody>
      ${ls.map(o => `<tr><td>${nomeMes(o.mes)}</td><td>${esc(o.modelo)}</td><td class="n"><b>${tot(o)}</b><span class="s">R$ ${br(totv(o))}</span></td><td class="n">${c(o, 'prov')}</td><td class="n">${c(o, 'fora')}</td><td class="n">${c(o, 'canc')}</td></tr>`).join('')}
      </tbody></table></div>
      ${(r.fora_motivos || []).length ? `<h3 class="mv-sub">Por que ficaram fora${S.mes || S.tipo ? ' (no filtro)' : ''}</h3><div class="tbl-wrap"><table class="tbl"><thead><tr><th>Motivo</th><th class="n">Notas</th><th class="n">Valor</th></tr></thead><tbody>
        ${r.fora_motivos.map(m => `<tr><td>${esc(m.motivo)}</td><td class="n">${m.notas}</td><td class="n">${esc(m.valor)}</td></tr>`).join('')}</tbody></table></div>
        <p class="small muted">Nota fora por CFOP pode ser incluída na provisão pelo fornecedor (botão da nota), se houver cobrança.</p>` : ''}
      <p class="small muted">CT-e em que a empresa é remetente ou destinatária, mas não paga o frete, não entra (aparece na importação como "outro tomador").</p></div>`;
  }

  // v3.0.154: grupo IBS/CBS das notas conferido com as tabelas oficiais da Receita (CST, cClassTrib, anexos, reduções)
  async function detRtc(d) {
    d.innerHTML = '<div class="card"><p class="sub">Conferindo com a tabela oficial…</p></div>';
    let r; try { r = await api(X() + '/rtc?mes=' + enc(S.mes || '')); } catch (e) { d.innerHTML = `<p class="aviso">${esc(e.message)}</p>`; return; }
    const v = r.valores, br = x => Number(x).toLocaleString('pt-BR', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
    d.innerHTML = `<div class="card"><h2>IBS/CBS: conferência com a tabela oficial</h2>
      <p class="sub">Cada nota${S.mes ? ' de ' + nomeMes(S.mes) : ''} é conferida com as tabelas da Receita Federal (base ${esc(r.base.versao)} de ${esc(r.base.data.split('-').reverse().join('/'))}): CST e cClassTrib vigentes na emissão, cClassTrib compatível com o CST e o documento, NCM dentro do anexo da LC 214/2025, redução, alíquota de referência e a conta base × alíquota. São <b>pontos para revisão</b>, não prova de erro: quem decide o enquadramento é o contador. Nada é lançado.</p>
      <div class="pv-kpis" style="padding:12px 0 4px"><div class="kpi"><b>${r.com_grupo}</b><span>com o grupo IBS/CBS</span></div><div class="kpi"><b>${r.sem_grupo}</b><span>sem o grupo</span></div>
        <div class="kpi ${r.pontos.length ? 'warn' : ''}"><b>${r.pontos.length}</b><span>pontos para revisar</span></div>
        <div class="kpi"><b>R$ ${br(v.cbs)}</b><span>CBS destacada${v.cbs === v.cbs_credito ? (Number(v.cbs) ? ' · toda com crédito pela tabela' : '') : ` · R$ ${br(v.cbs_credito)} com crédito pela tabela`}</span></div>
        <div class="kpi"><b>R$ ${br(v.ibs)}</b><span>IBS destacado${v.ibs === v.ibs_credito ? (Number(v.ibs) ? ' · todo com crédito pela tabela' : '') : ` · R$ ${br(v.ibs_credito)} com crédito pela tabela`}</span></div></div>
      ${r.sem_leitura ? `<p class="aviso">${plur(r.sem_leitura, 'nota foi importada', 'notas foram importadas')} antes desta versão: importe os XML do mês de novo para que ${r.sem_leitura === 1 ? 'ela entre' : 'entrem'} na conferência (nada do que já foi classificado se perde).</p>` : ''}
      ${r.pontos.length ? `<h3 class="mv-sub">Pontos para revisar</h3><div class="tbl-wrap"><table class="tbl"><thead><tr><th>Nota</th><th>Ponto</th></tr></thead><tbody>
        ${r.pontos.map(p => `<tr><td><b>${esc(p.modelo)} ${esc(p.numero)}</b><span class="s">${esc(p.fornecedor)} · ${esc((p.emissao || '').split('-').reverse().join('/'))}</span></td><td>${esc(p.msg)}${p.itens.length ? `<span class="s">${p.itens.length === 1 ? 'item ' : 'itens '}${esc(p.itens.slice(0, 12).join(', '))}${p.itens.length > 12 ? '…' : ''}</span>` : ''}</td></tr>`).join('')}</tbody></table></div>` : (r.com_grupo ? '<p class="small">Nenhuma divergência com a tabela oficial.</p>' : '')}
      ${r.por_cclass.length ? `<h3 class="mv-sub">Classificações usadas pelos fornecedores</h3><div class="tbl-wrap"><table class="tbl"><thead><tr><th>CST · cClassTrib</th><th>Descrição oficial</th><th class="n">Itens</th></tr></thead><tbody>
        ${r.por_cclass.map(c => `<tr><td>${esc(c.cst)} · <a href="/normas#cc=${esc(c.cclass)}" target="_blank" rel="noopener">${esc(c.cclass)}</a></td><td>${esc(c.descricao)}</td><td class="n">${c.itens}</td></tr>`).join('')}</tbody></table></div>` : ''}
      ${r.sem_grupo_fornecedores.length ? `<h3 class="mv-sub">Fornecedores que emitiram sem o grupo IBS/CBS</h3><p class="small muted">Em 2026 o destaque é informativo; vale avisar o fornecedor para que as notas venham completas quando o crédito valer.</p>
        <div class="tbl-wrap"><table class="tbl"><tbody>${r.sem_grupo_fornecedores.map(f => `<tr><td>${esc(f.fornecedor)}</td><td class="n">${f.notas}</td></tr>`).join('')}</tbody></table></div>` : ''}
      ${r.municipais ? `<p class="small muted">${plur(r.municipais, 'NFS-e municipal (ABRASF)', 'NFS-e municipais (ABRASF)')}: o leiaute não tem o grupo IBS/CBS.</p>` : ''}
      <p class="small muted">Fonte: ${esc(r.base.fonte)}. Consulte qualquer cClassTrib, NCM ou NBS em Normas › Tabelas IBS/CBS.</p></div>`;
  }

  async function detGrupos(d) {
    let g; try { g = await api(X() + '/grupos?mes=' + enc(S.mes || '')); } catch (e) { d.innerHTML = `<p class="aviso">${esc(e.message)}</p>`; return; }
    d.innerHTML = `<div class="card"><h2>Contas por grupo de itens</h2><p class="sub">Os itens de cada NF-e são separados pelo NCM: numa mesma nota, o medicamento vai para a conta de medicamentos e o material hospitalar para a de material, cada um com o seu valor (o total da nota é rateado pelos itens). <b>${plur(g.notas_com_mais_de_um_grupo, 'nota tem', 'notas têm')} itens de mais de um grupo</b>${S.mes ? ' em ' + nomeMes(S.mes) : ''}.</p>
      <p class="small muted">O CFOP do XML é o do fornecedor (venda, remessa…): diz se há o que pagar, não se o item é estoque, consumo ou imobilizado. Por isso a separação é pelo NCM; o imobilizado é pelo valor da unidade (bem durável acima de R$ 1.200) e vale antes do NCM, com uma conta para cada tipo (computadores, equipamentos médico-hospitalares, móveis, eletrodomésticos, veículos, demais máquinas); tipo sem conta usa a conta geral do Imobilizado. A licença OEM do Windows segue o computador da mesma nota. Item sem grupo fica com a conta do fornecedor.</p>
      <div class="tbl-wrap"><table class="tbl mv-grp"><thead><tr><th>Grupo</th><th class="n">Itens</th><th class="n">Notas</th><th class="n">Valor</th><th>Conta de débito</th></tr></thead><tbody>
      ${g.grupos.map(x => `<tr><td><b>${esc(x.nome)}</b><span class="s" title="${esc(x.exemplos.join(' · '))}">${esc(x.exemplos.slice(0, 2).join(' · '))}</span></td><td class="n">${x.itens}</td><td class="n">${x.notas}</td><td class="n">${esc(x.valor)}</td>
        <td>${x.grupo ? `<div class="mv-grp-c"><input list="contas" data-grp="${esc(x.grupo)}" value="${esc(x.conta)}" placeholder="${x.contas_diferentes ? 'contas diferentes por NCM' : 'código da conta'}" aria-label="Conta de ${esc(x.nome)}"><button type="button" class="btn ghost sm" data-gs="${esc(x.grupo)}">Salvar</button></div><span class="s nm">${esc(x.conta_nome || '')}</span>` : '<span class="s">conta do fornecedor</span>'}</td></tr>`).join('')}
      </tbody></table></div><p class="small muted">Salvar cria as regras por NCM do grupo (veja e ajuste uma a uma em "Contas por NCM"). Campo vazio e Salvar remove.</p></div>`;
    d.querySelectorAll('[data-gs]').forEach(b => b.addEventListener('click', async () => {
      const inp = d.querySelector(`[data-grp="${b.dataset.gs}"]`);
      try { const r = await api(X() + '/grupos', { method: 'POST', json: { grupo: b.dataset.gs, debito: inp.value.trim() } });
        window.SVToast(r.debito ? `Conta ${r.debito} para o grupo (${plur(r.prefixos, 'regra de NCM', 'regras de NCM')}).` : 'Regras do grupo removidas.'); await abrir(S.sha, true); }
      catch (e) { window.SVToast(e.message, 'erro'); }
    }));
    d.querySelectorAll('[data-grp]').forEach(i => i.addEventListener('change', () => { const s = i.closest('td').querySelector('.nm'); if (s) s.textContent = nomeConta(i.value.trim()); }));
  }

  async function detNcm(d) {
    let r; try { r = await api(X() + '/ncm'); } catch (e) { d.innerHTML = `<p class="aviso">${esc(e.message)}</p>`; return; }
    d.innerHTML = `<div class="card"><h2>Contas por NCM</h2><p class="sub">Para mercadorias (NF-e). O CFOP do fornecedor diz se há o que pagar (venda, bonificação, comodato, conserto); se o item é <b>estoque, material de consumo ou imobilizado</b> depende do uso na empresa, e o NCM é o que identifica o item. A conta do NCM vale em todas as notas, de qualquer fornecedor; o que não tiver regra usa a conta do fornecedor.</p>
      ${r.regras.length ? `<div class="tbl-wrap"><table class="tbl"><thead><tr><th>NCM</th><th>Abrangência</th><th>Destino</th><th>Conta de débito</th><th></th></tr></thead><tbody>
      ${r.regras.map(g => `<tr><td>${esc(g.ncm_fmt)}</td><td>${g.prefixo.length === 8 ? 'só este NCM' : g.prefixo.length === 2 ? 'capítulo' : 'posição (' + g.prefixo.length + ' dígitos)'}</td><td>${esc(g.destino_nome || '—')}</td>
        <td>${esc(g.debito)}<span class="s">${esc(nomeConta(g.debito))}</span></td><td><button type="button" class="lnk" data-del="${esc(g.prefixo)}">remover</button></td></tr>`).join('')}</tbody></table></div>`
      : '<p class="aviso">Nenhuma regra ainda. Abra um fornecedor de mercadorias, clique em "ver itens" numa nota e use "conta por NCM" no item: a conta passa a valer para aquele NCM em todas as notas.</p>'}</div>`;
    d.querySelectorAll('[data-del]').forEach(b => b.addEventListener('click', async () => {
      try { await api(X() + '/ncm', { method: 'POST', json: { prefixo: b.dataset.del, debito: '' } }); window.SVToast('Regra do NCM removida.'); await abrir(S.sha, true); } catch (e) { window.SVToast(e.message, 'erro'); }
    }));
  }

  async function detalhe() {
    const d = $('mvDet');
    if (S.sel === 'imp') return detImp(d);
    if (S.sel === 'ncm') return detNcm(d);
    if (S.sel === 'conf') return detConf(d);
    if (S.sel === 'grp') return detGrupos(d);
    if (S.sel === 'rtc') return detRtc(d);
    if (S.sel === 'cmv') return detCmv(d);
    if (!S.sel) { d.innerHTML = ''; return; }
    try {
      S.det = await api(XML ? X() + '/fornecedor/' + enc(S.sel) + '?' + filtroQs() : A() + '/' + S.sha + '/fornecedor/' + enc(S.sel) + '?' + filtroQs());
      detForn(d, S.det);
    } catch (e) {      // v3.0.63: nunca deixar o painel em branco — dizer o que houve e oferecer tentar de novo
      d.innerHTML = `<div class="card"><h2>Não foi possível abrir este fornecedor</h2><p class="aviso">${esc(e.message || 'Erro ao carregar')}</p>
        <div class="bar"><button type="button" class="btn ghost" id="detDeNovo">Tentar de novo</button></div></div>`;
      $('detDeNovo').addEventListener('click', () => detalhe());
    }
  }

  function detImp(d) {
    const r = S.res;
    const tipos = r.impostos_tipos.length ? r.impostos_tipos : [];
    d.innerHTML = `<div class="card"><h2>Contas das retenções</h2><p class="sub">Crédito dos impostos retidos nas notas. PIS e COFINS retidos entram na CSRF (mesma retenção, Lei 10.833/2003, art. 30). Ficam guardadas para os próximos meses.</p>
      ${tipos.length ? `<div class="form">${tipos.map(t => campo('imp' + t, IMP[t] || t, r.impostos[t])).join('')}</div>
      <div class="bar"><button type="button" class="btn primary" id="sImp">Salvar contas das retenções</button></div>` : '<p class="aviso">Nenhuma nota deste relatório tem retenção.</p>'}</div>`;
    ligarNomes(d);
    const b = $('sImp'); if (b) b.addEventListener('click', async () => {
      const imp = { ...r.impostos }; tipos.forEach(t => { imp[t] = $('imp' + t).value.trim(); });
      try { await api(A() + '/impostos', { method: 'POST', json: { impostos: imp } }); window.SVToast('Contas das retenções salvas.'); await abrir(S.sha, true); } catch (e) { window.SVToast(e.message, 'erro'); }
    });
  }

  // v3.0.63: o que o fornecedor prestou, tirado do XML (descrição da nota + código e nome oficial do serviço), para classificar sem abrir o PDF
  const descNota = n => String(n.descricao || '').trim();
  function prestadoHtml(f) {
    if (!XML) return '';
    const sv = (f.notas.find(n => (n.servico || {}).item) || {}).servico || {};
    const cont = new Map();
    f.notas.forEach(n => { const d = descNota(n); if (d && !n.desc_generica) cont.set(d, (cont.get(d) || 0) + 1); });
    const descs = [...cont.entries()].sort((a, b) => b[1] - a[1]), mais = descs.length - 3;
    const genericas = f.notas.filter(n => n.desc_generica), so_generica = !descs.length && genericas.length;
    const pag = (f.notas.find(n => n.pagamento) || {}).pagamento || '';
    const ops = [...new Set(f.notas.map(n => n.natureza_op).filter(Boolean))];
    const nfse = f.notas.some(n => n.lancamento === 'NFS-e');
    return `<section class="mv-prestado${so_generica ? ' fraco' : ''}" aria-label="O que foi prestado">
      <h3>O que foi prestado <span>segundo as notas deste fornecedor</span></h3>
      ${sv.item ? `<p class="mv-servico${so_generica ? ' destaque' : ''}"><b>Serviço ${esc(sv.item)}</b> ${esc(sv.descricao || sv.grupo)}${sv.descricao && sv.grupo && !sv.generico ? ` <span class="muted">· ${esc(sv.grupo)}</span>` : ''}</p>`
        : (nfse ? '<p class="mv-alerta">O código e o nome oficial do serviço aparecem quando você importa de novo o zip do SIEG (as notas guardadas são atualizadas, sem duplicar).</p>' : '')}
      ${ops.length ? `<p class="mv-servico"><b>Natureza da operação</b> ${esc(ops.join(' · '))}</p>` : ''}
      ${descs.length ? `<ul>${descs.slice(0, 3).map(([d, q]) => `<li><p class="mv-desc" title="Clique para ver tudo">${esc(d)}</p>${q > 1 ? `<span class="mv-q">${q} notas</span>` : ''}</li>`).join('')}</ul>` : ''}
      ${so_generica ? `<p class="mv-alerta">A descrição da nota não diz o serviço${descNota(genericas[0]) ? ` (só “${esc(descNota(genericas[0]).slice(0, 40))}”)` : ''}${sv.item ? ': use o serviço oficial acima.' : '.'}</p>` : ''}
      ${mais > 0 ? `<p class="muted small">e mais ${plur(mais, 'descrição diferente', 'descrições diferentes')} nas notas abaixo</p>` : ''}
      ${pag ? `<p class="mv-pag" title="${esc(pag)}"><b>Dados de pagamento na nota</b> (não é o serviço e não vai para o histórico): ${esc(pag)}</p>` : ''}
    </section>`;
  }

  // v3.0.63: rateio do MV — para qual estoque (conta contábil + conta de custo) vai cada parte da nota
  const nomeMv = (c, n) => c ? `${c} · ${n}` : '';
  async function salvarCmv(conta_mv, custo, debito) {
    await api(A() + '/contas', { method: 'POST', json: { conta_mv, custo, debito } });
  }
  function estoquesHtml(f) {
    const es = f.estoques || [];
    if (XML) return '';
    if (!es.length) return f.notas.some(n => (n.rateio || []).length) ? '<p class="mv-alerta">Para ver para qual estoque o MV mandou cada parte da nota, importe de novo o relatório do MV (substitui o anterior; classificações e o que já foi para o sistema contábil ficam).</p>' : '';
    return `<section class="mv-estoques" aria-label="Para onde o MV mandou">
      <h3>Para onde o MV mandou <span>conta contábil e conta de custo do rateio das notas deste fornecedor</span></h3>
      <div class="mv-est-tbl"><table><thead><tr><th>Estoque / conta no MV</th><th>Conta de custo</th><th class="n">Notas</th><th class="n">Valor (R$)</th><th>Conta no sistema contábil</th><th>Vale para</th><th></th></tr></thead><tbody>
      ${es.map((e, k) => `<tr data-e="${k}"><td>${esc(nomeMv(e.conta_mv, e.conta_mv_nome))}</td><td>${esc(nomeMv(e.custo, e.custo_nome)) || '—'}</td><td class="n">${e.notas}</td><td class="n">${esc(e.valor)}</td>
        <td><input data-conta class="e-conta" value="${esc(e.conta_dominio || '')}" placeholder="${e.sugestao ? 'Sugestão: ' + esc(e.sugestao) : 'Código ou nome'}" aria-label="Conta no sistema contábil para ${esc(e.conta_mv_nome)}">
          <span class="nm">${e.conta_dominio ? esc(nomeConta(e.conta_dominio)) : (e.sugestao ? `<button type="button" class="lnk e-sug">usar ${esc(e.sugestao)} · ${esc(e.sugestao_nome)} (código do MV)</button>` : '')}</span></td>
        <td><select class="e-esc" aria-label="Abrangência"><option value="">toda a conta ${esc(e.conta_mv)} do MV</option>${e.custo ? `<option value="${esc(e.custo)}"${e.regra.startsWith('K:') ? ' selected' : ''}>só o custo ${esc(e.custo)}</option>` : ''}</select></td>
        <td><button type="button" class="btn ghost e-ok">Salvar</button></td></tr>`).join('')}
      </tbody></table></div>
      <p class="muted small">A conta vale para esse estoque do MV em todas as notas, de qualquer fornecedor; cada parte do rateio sai com o seu setor. O que não tiver conta aqui usa a conta de débito do fornecedor; o "débito só desta nota" continua valendo acima de tudo.</p>
    </section>`;
  }
  function rateioNota(n) {
    if (XML || !(n.rateio || []).some(r => r.conta_mv)) return '';
    return `<ul class="mv-rat">${n.rateio.map(r => `<li title="${esc(`Estoque no MV: ${nomeMv(r.conta_mv, r.conta_mv_nome)}${r.custo ? ' · custo ' + nomeMv(r.custo, r.custo_nome) : ''}${r.conta_dominio ? ' → sistema contábil ' + r.conta_dominio + ' ' + nomeConta(r.conta_dominio) : ''}`)}"><b>${esc(r.perc)}%</b> ${esc(r.valor)} · MV ${esc(r.conta_mv)}${r.custo ? '/' + esc(r.custo) : ''}${r.conta_dominio ? ` <span class="mv-rat-d">→ ${esc(r.conta_dominio)}</span>` : ' <span class="muted">→ conta do fornecedor</span>'}</li>`).join('')}</ul>`;
  }
  async function detCmv(d) {
    let r; try { r = await api(A() + '/contas'); } catch (e) { d.innerHTML = `<p class="aviso">${esc(e.message)}</p>`; return; }
    d.innerHTML = `<div class="card"><h2>Estoques do MV no sistema contábil</h2><p class="sub">No rateio de cada nota, o MV diz para qual conta contábil (estoque) e conta de custo vai cada parte. Aqui fica a conta do sistema contábil de cada uma; a nota sai com um débito por parte do rateio, cada um com o seu setor.</p>
      ${r.regras.length ? `<div class="tbl-wrap"><table class="tbl"><thead><tr><th>Conta no MV</th><th>Abrangência</th><th>Conta no sistema contábil</th><th></th></tr></thead><tbody>
      ${r.regras.map(g => `<tr><td>${esc(g.conta_mv)}</td><td>${g.custo ? 'só o custo ' + esc(g.custo) : 'toda a conta'}</td><td>${esc(g.debito)}<span class="s">${esc(nomeConta(g.debito))}</span></td>
        <td><button type="button" class="lnk" data-del="${esc(g.conta_mv)}|${esc(g.custo)}">remover</button></td></tr>`).join('')}</tbody></table></div>`
      : '<p class="aviso">Nenhuma regra ainda. Abra um fornecedor: o quadro "Para onde o MV mandou" lista os estoques do rateio, com a sugestão quando o código do MV existe no plano.</p>'}</div>`;
    d.querySelectorAll('[data-del]').forEach(b => b.addEventListener('click', async () => {
      const [c, k] = b.dataset.del.split('|');
      try { await salvarCmv(c, k, ''); window.SVToast('Regra removida.'); await abrir(S.sha, true); } catch (e) { window.SVToast(e.message, 'erro'); }
    }));
  }

  // v3.0.63: fornecedores do mesmo tipo sem classificação, em tabela alinhada; nada vem marcado (o usuário escolhe)
  function loteHtml(lst) {
    const tipos = [...new Set(lst.map(x => x.por))], um = tipos.length === 1;
    return `<section class="mv-lote" aria-label="Aplicar as mesmas contas a outros fornecedores">
      <header class="mv-lote-cab"><div><b>${plur(lst.length, 'fornecedor', 'fornecedores')} do mesmo tipo ainda sem classificação</b>
        <span>${um ? 'Todos com ' + esc(tipos[0]) + '. ' : ''}Marque os que levam as mesmas contas. Campo vazio mantém o que cada um já tem.</span></div></header>
      <div class="mv-lote-tbl"><table><colgroup><col class="c-ck"><col><col class="c-cnpj">${um ? '' : '<col class="c-tipo">'}<col class="c-q"><col class="c-v"></colgroup>
        <thead><tr><th><input type="checkbox" id="ltAll" aria-label="Marcar todos"></th><th>Fornecedor</th><th>CNPJ</th>${um ? '' : '<th>Tipo</th>'}<th class="n">Notas</th><th class="n">Total (R$)</th></tr></thead>
        <tbody>${lst.map(x => `<tr data-lt="${esc(x.cod)}"><td><input type="checkbox" class="lt" value="${esc(x.cod)}" aria-label="Marcar ${esc(x.nome)}"></td>
          <td class="nm" title="${esc(x.nome)}">${esc(x.nome)}</td><td class="cnpj">${esc(fmtCnpj(x.cod))}</td>${um ? '' : `<td class="tp" title="${esc(x.por)}">${esc(x.por)}</td>`}
          <td class="n">${x.notas}</td><td class="n">${esc(x.total)}</td></tr>`).join('')}</tbody></table></div>
      <footer class="mv-lote-pe"><span id="ltN">Nenhum marcado</span><button type="button" class="btn primary" id="sLote" disabled>Salvar e aplicar aos marcados</button></footer></section>`;
  }

  function detForn(d, f) {
    const rg = f.regra || {};
    const ok = f.notas.filter(n => n.linhas.length).length;
    const sd = XML && f.sugestao_debito && f.sugestao_debito.code !== rg.debito ? f.sugestao_debito : null;
    d.innerHTML = `<div class="card"><h2>${esc(f.nome)}</h2><p class="sub">${XML ? 'CNPJ ' + esc(fmtCnpj(f.cod)) + (f.natureza ? ' · ' + esc(f.natureza) : '') + ' · classificação guardada pelo CNPJ' : `Código ${esc(f.cod)} no MV · natureza no MV: ${esc(f.natureza_mv.join(' / ') || '—')} (só informativo: a conta do MV não é usada)`}</p>
      ${estoquesHtml(f)}${prestadoHtml(f)}
      <div class="form">${campo('fDeb', 'Conta de débito (despesa, estoque, imobilizado…)', rg.debito, 'Vale para todas as notas deste fornecedor')}
        ${campo('fCred', 'Conta do fornecedor no sistema contábil (crédito)', rg.credito, 'Crédito pelo valor líquido')}
        <label class="fld">Setor (centro de custo)<select id="fSetor">${setorOpts(f.setores, rg.setor, XML ? 'Sem setor padrão' : 'Do MV: cada nota com o seu setor')}</select><span class="nm">Escolha um setor para levar todas as notas deste fornecedor para ele.</span></label></div>
      ${sd ? `<p class="aviso">Sugestão de débito: <b>${esc(sd.code)} · ${esc(sd.description || nomeConta(sd.code))}</b>. ${esc(sd.motivo)} <button type="button" class="lnk" id="usaDeb">Usar</button></p>` : ''}
      ${f.sugestao_credito && f.sugestao_credito.code !== rg.credito ? `<p class="aviso">${XML ? 'Sugestão para a conta do fornecedor' : 'A natureza do MV tem o mesmo código de uma conta do plano'}: <b>${esc(f.sugestao_credito.code)} · ${esc(f.sugestao_credito.description || nomeConta(f.sugestao_credito.code))}</b>.${f.sugestao_credito.motivo ? ' ' + esc(f.sugestao_credito.motivo) : ''} <button type="button" class="lnk" id="usaSug">Usar como conta do fornecedor</button></p>` : ''}
      <div class="bar"><button type="button" class="btn primary" id="sForn">Salvar para este fornecedor</button><span class="muted">Guardado: ${XML ? 'nas próximas importações de XML' : 'nos próximos relatórios'}, as notas deste fornecedor já vêm classificadas.</span></div>
      ${XML && (f.semelhantes || []).length ? loteHtml(f.semelhantes) : ''}</div>
      <div class="card"><h3>Notas <span class="muted">${ok} de ${f.notas.length} prontas</span></h3>
      <div class="tbl-wrap"><table class="tbl"><thead><tr><th>${XML ? 'Data' : 'Emissão'}</th><th>NF</th><th>Setor (centro de custo)</th><th class="n">Total</th><th class="n">Líquido</th><th>Retenções</th><th>Débito só desta nota</th><th>Situação</th></tr></thead><tbody>
      ${f.notas.map(n => `<tr class="${n.excecao ? 'exc' : ''}"><td>${brData(n.emissao)}</td><td>${esc(n.numero)}<span class="s">${XML ? esc(n.lancamento) + (n.competencia ? ' · compet. ' + esc(brData(n.competencia)) : '') + (n.mv ? ' · MV lanç. ' + esc(n.mv.lancamento) : '') : `${esc(n.tipo)}${n.devolucao ? ' · invertida' : ''} · lanç. ${esc(n.lancamento)}`}</span>${rateioNota(n)}${natNota(n)}${XML && descNota(n) && !n.desc_generica ? `<p class="mv-desc mv-desc-nota" title="Clique para ver tudo">${esc(descNota(n))}</p>` : (XML && n.desc_generica ? '<span class="s">descrição genérica</span>' : '')}${itensHtml(n)}</td>
        <td><select class="nset" data-ch="${esc(n.chave)}" aria-label="Setor desta nota">${setorOpts(f.setores, n.setor_escolhido, rg.setor ? 'Do fornecedor: ' + rg.setor : (XML ? (n.rateio[0] && n.rateio[0].setor ? 'Sugerido (MV): ' + n.rateio[0].setor : 'Escolha o setor') : 'Do MV'))}</select>
          ${XML ? '' : `<span class="s">MV: ${n.rateio.map(r => `${esc(r.setor || '—')} ${esc(r.setor_nome)}${n.rateio.length > 1 ? ' · ' + esc(r.valor) : ''}`).join(' / ')}</span>`}</td>
        <td class="n">${esc(n.total)}</td><td class="n">${esc(n.liquido)}</td><td>${n.impostos.map(i => `${esc(i.tipo)} ${esc(i.valor)}`).join('<br>') || '—'}</td>
        <td><input class="exc" data-conta data-ch="${esc(n.chave)}" value="${esc(n.excecao)}" placeholder="${esc(rg.debito || '')}" aria-label="Débito só desta nota"></td>
        <td>${n.linhas.length ? `<span class="ok">Pronta</span>${n.exportada ? '<span class="s">já foi para o sistema contábil</span>' : ''}` : `<span class="no">${esc(n.motivo)}</span>`}
          ${(n.avisos || []).map(a => `<span class="s">${esc(a)}</span>`).join('')}
          ${XML ? ajSel(n) : ''}
          ${n.linhas.length ? `<button type="button" class="lnk" data-ver="${esc(n.chave)}">ver lançamento</button><ul class="mv-lin" hidden data-l="${esc(n.chave)}">${n.linhas.map(l => `<li><span>${l.lado}</span> ${esc(l.conta)} · ${esc(l.valor)}${l.cc ? ' · CC ' + esc(l.cc) : ''}</li>`).join('')}<li>${esc(n.linhas[0].hist)}</li></ul>` : ''}</td></tr>${itensLinha(n)}`).join('')}
      </tbody></table></div></div>`;
    ligarNomes(d);
    const us = $('usaSug'); if (us) us.addEventListener('click', () => { $('fCred').value = f.sugestao_credito.code; $('fCred').dispatchEvent(new Event('change')); $('fCred').focus(); });
    const ud = $('usaDeb'); if (ud) ud.addEventListener('click', () => { $('fDeb').value = sd.code; $('fDeb').dispatchEvent(new Event('change')); $('fDeb').focus(); });
    d.querySelectorAll('tr[data-e]').forEach(tr => {
      const e = f.estoques[+tr.dataset.e], inp = tr.querySelector('.e-conta');
      const sug = tr.querySelector('.e-sug'); if (sug) sug.addEventListener('click', () => { inp.value = e.sugestao; inp.focus(); });
      tr.querySelector('.e-ok').addEventListener('click', async () => {
        const custo = tr.querySelector('.e-esc').value;
        try { await salvarCmv(e.conta_mv, custo, inp.value.trim()); window.SVToast(`Conta salva para ${custo ? 'o custo ' + custo : 'a conta ' + e.conta_mv} do MV: vale para todas as notas.`); await abrir(S.sha, true); }
        catch (er) { window.SVToast(er.message, 'erro'); }
      });
    });
    d.querySelectorAll('.mv-desc').forEach(p => p.addEventListener('click', () => p.classList.toggle('aberta')));
    d.querySelectorAll('[data-it]').forEach(b => b.addEventListener('click', () => { const v = d.querySelector(`[data-iv="${CSS.escape(b.dataset.it)}"]`); v.hidden = !v.hidden; }));
    d.querySelectorAll('[data-ncm]').forEach(b => b.addEventListener('click', () => { const [ch, k] = b.dataset.ncm.split('|'); const n = f.notas.find(x => x.chave === ch); if (n) dlgNcm(n.itens[+k]); }));
    d.querySelectorAll('[data-itc]').forEach(b => b.addEventListener('click', () => { const [ch, k] = b.dataset.itc.split('|'); const n = f.notas.find(x => x.chave === ch); if (n) dlgItem(n, n.itens[+k]); }));
    const ltAll = $('ltAll');
    if (ltAll) {
      const cs = [...d.querySelectorAll('input.lt')];
      const conta = () => { const q = cs.filter(c => c.checked).length;
        ltAll.checked = q === cs.length; ltAll.indeterminate = q > 0 && q < cs.length;
        cs.forEach(c => c.closest('tr').classList.toggle('on', c.checked));
        $('ltN').textContent = q ? `${plur(q, 'fornecedor marcado', 'fornecedores marcados')} de ${cs.length}` : 'Nenhum marcado';
        $('sLote').disabled = !q; $('sLote').textContent = q ? `Salvar e aplicar a ${plur(q, 'fornecedor', 'fornecedores')}` : 'Salvar e aplicar aos marcados'; };
      ltAll.addEventListener('change', () => { cs.forEach(c => { c.checked = ltAll.checked; }); conta(); });
      cs.forEach(c => c.addEventListener('change', conta));
      d.querySelectorAll('tr[data-lt]').forEach(tr => tr.addEventListener('click', ev => { if (ev.target.matches('input')) return; const c = tr.querySelector('input.lt'); c.checked = !c.checked; conta(); }));
      conta();
    }
    const sl = $('sLote'); if (sl) sl.addEventListener('click', async () => {
      const cods = [...d.querySelectorAll('input.lt:checked')].map(i => i.value), deb = $('fDeb').value.trim(), cre = $('fCred').value.trim();
      if (!deb && !cre) { window.SVToast('Informe a conta de débito ou a do fornecedor.', 'erro'); return; }
      try { await api(A() + '/regra', { method: 'POST', json: { fornecedor_cod: f.cod, debito: deb, credito: cre, setor: $('fSetor').value } });
        if (cods.length) await api(X() + '/regra-lote', { method: 'POST', json: { fornecedores: cods, debito: deb, credito: cre } });
        window.SVToast(`Contas salvas para ${plur(cods.length + 1, 'fornecedor', 'fornecedores')}.`); await abrir(S.sha, true);
      } catch (e) { window.SVToast(e.message, 'erro'); }
    });
    $('sForn').addEventListener('click', async () => {
      try { await api(A() + '/regra', { method: 'POST', json: { fornecedor_cod: f.cod, debito: $('fDeb').value.trim(), credito: $('fCred').value.trim(), setor: $('fSetor').value } });
        window.SVToast('Contas do fornecedor salvas.'); await abrir(S.sha, true);
        const prox = S.res.fornecedores.find(x => x.revisar && x.cod !== f.cod && !(x.regra.debito && x.regra.credito));
        if (prox) { S.sel = prox.cod; lista(); detalhe(); window.SVToast(`Salvo. Próximo sem classificação: ${prox.nome}.`); }
      } catch (e) { window.SVToast(e.message, 'erro'); }
    });
    d.querySelectorAll('input.exc').forEach(i => i.addEventListener('change', async () => {
      try { await api(A() + '/excecao', { method: 'POST', json: { chave: i.dataset.ch, debito: i.value.trim() } }); window.SVToast(i.value.trim() ? 'Débito desta nota salvo.' : 'Nota volta a usar a conta do fornecedor.'); await abrir(S.sha, true); }
      catch (e) { window.SVToast(e.message, 'erro'); }
    }));
    d.querySelectorAll('select.nset').forEach(sl => sl.addEventListener('change', async () => {
      try { await api(A() + '/excecao', { method: 'POST', json: { chave: sl.dataset.ch, setor: sl.value } }); window.SVToast(sl.value ? `Setor ${sl.value} só nesta nota.` : 'Nota volta ao setor padrão.'); await abrir(S.sha, true); }
      catch (e) { window.SVToast(e.message, 'erro'); }
    }));
    d.querySelectorAll('select.naj').forEach(sl => sl.addEventListener('change', async () => {
      try { await api(X() + '/ajuste', { method: 'POST', json: { chave: sl.dataset.ch, ajuste: sl.value } }); window.SVToast(sl.value ? 'Escolha guardada para esta nota.' : 'Nota volta como veio no XML.'); await abrir(S.sha, true); }
      catch (e) { window.SVToast(e.message, 'erro'); }
    }));
    d.querySelectorAll('[data-ver]').forEach(b => b.addEventListener('click', () => { const u = d.querySelector(`[data-l="${CSS.escape(b.dataset.ver)}"]`); u.hidden = !u.hidden; }));
  }

  // ------------------------------------------------------------ importar e gerar
  $('mvFile').addEventListener('change', async ev => {
    if (XML) {
      const fs = [...ev.target.files]; ev.target.value = ''; if (!fs.length) return;
      window.SVToast('Lendo os XML…'); const t = { novas: 0, repetidas: 0, atualizadas: 0, nao_tomadora: 0, erros: [] };
      try {
        for (const f of fs) { const fd = new FormData(); fd.append('file', f); const r = await api(X() + '/ler', { method: 'POST', body: fd });
          t.novas += r.novas; t.repetidas += r.repetidas; t.atualizadas += r.atualizadas || 0; t.nao_tomadora += r.nao_tomadora; t.erros.push(...r.erros.filter(e => !/não é a tomadora/.test(e.erro))); }
        window.SVToast(`${plur(t.novas, 'nota nova', 'notas novas')}${t.atualizadas ? `, ${t.atualizadas} atualizadas com CFOP, NCM e serviço` : ''}${t.repetidas ? `, ${t.repetidas} já estavam no Saldovera` : ''}${t.nao_tomadora ? `, ${t.nao_tomadora} de outro tomador (fora)` : ''}${t.erros.length ? `, ${plur(t.erros.length, 'arquivo não lido', 'arquivos não lidos')}: ${t.erros[0].arquivo} ${t.erros[0].erro}` : ''}.`, (!!t.erros.length) ? 'erro' : 'ok');
        S.cid = S.cid || window.DMF.cid; await abrir('', true);
      } catch (e) { window.SVToast(e.message, 'erro'); }
      return;
    }
    const f = ev.target.files[0]; ev.target.value = ''; if (!f) return;
    window.SVToast('Lendo o relatório do MV (pode levar alguns segundos)…');
    try { const fd = new FormData(); fd.append('file', f); const r = await api(A() + '/ler?so_nfe=' + ($('mvSoNfe').checked ? 1 : 0), { method: 'POST', body: fd });
      window.SVToast(`${plur(r.notas, 'nota lida', 'notas lidas')}${r.servico_fora ? ` (${plur(r.servico_fora, 'nota de serviço ficou fora', 'notas de serviço ficaram fora')}: vêm pelo XML)` : ''}${r.revisar ? `, ${r.revisar} a revisar` : ''}.`); S.sha = r.sha; S.cid = S.cid || window.DMF.cid; await boot(); await abrir(r.sha); }
    catch (e) { window.SVToast(e.message, 'erro'); }
  });
  // v3.0.164: buscar os XML do mês direto no SIEG (chave guardada só neste computador; a busca só roda quando pedida)
  const SG = '/api/v3164/sieg'; let sgT = 0, sgEsc = '';
  // v3.0.165: a chave vale por escritório (cada escritório tem a sua conta no SIEG); empresa sem escritório usa a chave geral
  const sgTela = c => { $('sgCfg').hidden = c.configurada; $('sgBusca').hidden = !c.configurada; $('sgApagar').hidden = !c.configurada || c.do_ambiente || (sgEsc && !c.propria_do_escritorio);
    $('sgEscI').hidden = !sgEsc; $('sgEscI').innerHTML = sgEsc ? `Escritório desta empresa: <b>${esc(c.escritorio_nome || '')}</b>. A chave salva aqui vale para todas as empresas dele.` : '';
    $('sgEstado').textContent = c.configurada ? `Chave guardada (termina em ${c.final}).` : (sgEsc ? 'Este escritório ainda não tem chave do SIEG. Só as empresas dele usam a chave salva aqui.' : 'Nenhuma chave guardada.');
    $('sgGeral').hidden = !c.geral_disponivel; $('sgCfg').querySelector('#sgMover')?.remove();
    if (c.geral_disponivel) { const b = document.createElement('button'); b.type = 'button'; b.className = 'btn ghost'; b.id = 'sgMover';
      b.textContent = `Usar a chave já salva (…${(c.final_geral || '').slice(-4)}) só neste escritório`; $('sgCfg').querySelector('.row-actions').prepend(b);
      b.onclick = async () => { try { await api(SG + '/mover-geral', { method: 'POST', json: { escritorio: sgEsc } }); sgTela(await api(`${SG}/company/${enc(S.cid || window.DMF.cid)}/config`)); window.SVToast('A chave agora vale só para as empresas deste escritório.'); } catch (e) { window.SVToast(e.message, 'erro'); } }; } };
  const sgData = d => d ? `${d.slice(8, 10)}/${d.slice(5, 7)}/${d.slice(0, 4)}` : '';
  const sgPer = j => j.inicio_per ? `${sgData(j.inicio_per)} a ${sgData(j.fim_per)}` : nomeMes(j.mes);
  const sgMostra = j => { const r = j.resultado || {}; const e = r.emitidas;
    const filtro = { CnpjDest: 'destinatária', CnpjTom: 'tomadora', CnpjEmit: 'emitente' };
    const conta = (r.diagnostico || []).length ? '<ul class="small sg-conta">' + r.diagnostico.map(d => `<li>${esc(d.busca)} (empresa ${filtro[d.filtro] || d.filtro}): ${d.arquivos} ${d.arquivos === 1 ? 'arquivo' : 'arquivos'}${d.arquivos ? ` = ${d.notas} notas + ${d.eventos} eventos${d.outros ? ` + ${d.outros} outros` : ''}` : ''}${d.repetidos ? ` (${d.repetidos} já vindos na busca anterior)` : ''}${!d.arquivos && d.sieg ? ` · ${esc(d.sieg)}` : ''}</li>`).join('') + '</ul>'
      : r.contagem ? '<ul class="small sg-conta">' + Object.entries(r.contagem).map(([k, v]) => `<li>${esc(k)}: ${v}</li>`).join('') + '</ul>' : '';
    const txt = j.situacao === 'rodando' ? `Buscando ${sgPer(j)}: ${j.etapa}…`
      : j.situacao === 'erro' ? j.erro
      : j.situacao === 'pronto' ? (r.baixados ? `${sgPer(j)}: ${plur(r.baixados, 'arquivo baixado', 'arquivos baixados')}; recebidas: ${r.lidas != null ? `${plur(r.lidas, 'nota lida', 'notas lidas')} (${r.eventos || 0} eventos à parte), ` : ''}${plur(r.novas, 'nota nova', 'notas novas')}${r.repetidas ? `, ${r.repetidas} já estavam aqui` : ''}${r.atualizadas ? `, ${r.atualizadas} atualizadas` : ''}${r.nao_tomadora ? `, ${r.nao_tomadora} de outra tomadora` : ''}${r.erros ? `, ${r.erros} não lidos` : ''}${e ? `; emitidas: ${e.novas} novas${e.repetidas ? `, ${e.repetidas} já estavam aqui` : ''}${e.canceladas ? `, ${e.canceladas} canceladas` : ''} (vão para a Conciliação)` : ''}.${r.aviso ? ' ' + r.aviso : ''}` : `O SIEG não tem notas de ${sgPer(j)} para o CNPJ desta empresa.`)
      : '';
    /* v3.0.220 (a9/P7): spinner enquanto busca; o SIEG não devolve total estimado, então o progresso é indeterminado + contagem ao fim. */
    $('sgAnd').innerHTML = (j.situacao === 'rodando' ? '<span class="spinner" aria-hidden="true"></span> ' : '') + esc(txt) + (j.situacao === 'pronto' ? conta : '');
    $('sgAnd').className = 'small' + (j.situacao === 'erro' ? ' aviso' : ''); $('sgIr').disabled = j.situacao === 'rodando'; };
  async function sgAcompanha() { clearTimeout(sgT);
    try { const j = await api(`${SG}/company/${enc(S.cid || window.DMF.cid)}/status`); sgMostra(j);
      if (j.situacao === 'rodando') sgT = setTimeout(sgAcompanha, 4000);
      else if (j.situacao === 'pronto' && j.resultado.novas + (j.resultado.atualizadas || 0) && !sgAcompanha.visto) { sgAcompanha.visto = true; S.cid = S.cid || window.DMF.cid; await abrir('', true); }
    } catch (e) { $('sgAnd').textContent = e.message; } }
  // v3.0.176: bens do imobilizado (PMBEM do Patrimônio do sistema contábil)
  const BN = () => '/api/v3176/company/' + enc(S.cid || window.DMF.cid) + '/bens';
  const bnQs = () => `inicio=${$('bnIni').value}&fim=${$('bnFim').value}`;
  const bnLinha = (c, p) => `<div class="bn-l"><input data-c inputmode="numeric" placeholder="Conta contábil (código reduzido)" value="${esc(c || '')}" aria-label="Conta contábil"><span>→</span><input data-p inputmode="numeric" placeholder="Conta patrimonial no sistema contábil" value="${esc(p || '')}" aria-label="Conta patrimonial"></div>`;
  const bnCfg = c => { $('bnEmp').value = c.empresa || ''; $('bnProx').value = c.proximo || 1;
    const es = Object.entries(c.contas || {}); $('bnContas').innerHTML = (es.length ? es : [['', '']]).map(([k, v]) => bnLinha(k, v)).join('');
    $('bnCfg').open = !c.empresa || !es.length; };
  const bnOk = () => { for (const k of ['bnIni', 'bnFim']) if (!$(k).value) { $(k).focus(); return false; } return true; };
  const bnBaixa = async (url, csrf) => { const r = await fetch(url, { credentials: 'same-origin', cache: 'no-store', headers: csrf ? { 'x-dmf-csrf': S.csrf } : {} });
    if (!r.ok) { const b = await r.json().catch(() => ({})); throw new Error(b.detail || 'Não foi possível gerar.'); }
    const blob = await r.blob(), name = (/filename="([^"]+)"/.exec(r.headers.get('content-disposition') || '') || [])[1] || 'bens.txt';
    const a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = name; document.body.appendChild(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(a.href), 3000); return r; };
  async function bnVer() { if (!bnOk()) return; $('bnRes').textContent = 'Lendo as notas do período…';
    try { const j = await api(BN() + '?' + bnQs());
      $('bnRes').innerHTML = (j.total ? `<p><b>${plur(j.total, 'bem', 'bens')}</b> no período, R$ ${esc(j.valor)}; ${j.novos} ${j.novos === 1 ? 'novo' : 'novos'} (ainda não saíram em arquivo).</p>
        <table><thead><tr><th>Conta</th><th>Conta patrimonial</th><th class="n">Bens</th><th class="n">Novos</th><th class="n">Valor</th></tr></thead><tbody>${j.por_conta.map(p => `<tr><td>${esc(p.conta)} ${esc(p.nome || '')}</td><td>${esc(p.patrimonial)}</td><td class="n">${p.bens}</td><td class="n">${p.novos}</td><td class="n">${esc(p.valor)}</td></tr>`).join('')}</tbody></table>`
        : `<p>${Object.keys(j.config.contas).length ? 'Nenhum item das notas deste período está em conta do imobilizado.' : 'Informe na configuração quais contas são do imobilizado.'}</p>`)
        + (j.avisos.length ? '<ul>' + j.avisos.slice(0, 8).map(a => `<li>${esc(a)}</li>`).join('') + '</ul>' : '');
    } catch (e) { $('bnRes').textContent = e.message; } }
  $('mvBens').addEventListener('click', async () => { const m = S.mes || new Date().toISOString().slice(0, 7), ult = new Date(+m.slice(0, 4), +m.slice(5, 7), 0).getDate();
    $('bnIni').value = m + '-01'; $('bnFim').value = m + '-' + String(ult).padStart(2, '0'); $('bnRes').textContent = ''; $('bnRep').checked = false; $('bnDlg').showModal();
    try { bnCfg(await api(BN() + '/config')); } catch (e) { window.SVToast(e.message, 'erro'); } });
  $('bnMais').addEventListener('click', () => $('bnContas').insertAdjacentHTML('beforeend', bnLinha('', '')));
  $('bnSalvar').addEventListener('click', async () => { const contas = {}; $('bnContas').querySelectorAll('.bn-l').forEach(l => { const c = l.querySelector('[data-c]').value.trim(), p = l.querySelector('[data-p]').value.trim(); if (c && p) contas[c] = p; });
    try { bnCfg(await api(BN() + '/config', { method: 'POST', json: { empresa: $('bnEmp').value, proximo: $('bnProx').value, contas } })); window.SVToast('Configuração dos bens salva.'); } catch (e) { window.SVToast(e.message, 'erro'); } });
  $('bnVer').addEventListener('click', bnVer);
  $('bnXlsx').addEventListener('click', async () => { if (!bnOk()) return; try { await bnBaixa(BN() + '/conferencia.xlsx?' + bnQs()); } catch (e) { window.SVToast(e.message, 'erro'); } });
  $('bnTxt').addEventListener('click', async () => { if (!bnOk()) return;
    try { const r = await bnBaixa(BN() + '/pmbem.txt?' + bnQs() + '&repetir=' + ($('bnRep').checked ? 1 : 0), true); const ja = +r.headers.get('x-dmf-ja-gerados');
      window.SVToast(`${r.headers.get('x-dmf-bens')} bens no arquivo.` + (ja ? ` ${ja} já tinham saído antes e ficaram de fora.` : '')); bnCfg(await api(BN() + '/config')); bnVer(); } catch (e) { window.SVToast(e.message, 'erro'); } });
  $('bnFechar').addEventListener('click', () => $('bnDlg').close());
  $('mvSieg').addEventListener('click', async () => { $('sgChave').value = ''; { const m = S.mes || new Date(Date.now() - 20 * 864e5).toISOString().slice(0, 7); const hoje = new Date().toISOString().slice(0, 10);
      const ult = new Date(+m.slice(0, 4), +m.slice(5, 7), 0).getDate(); $('sgIni').value = m + '-01'; $('sgFim').value = [m + '-' + String(ult).padStart(2, '0'), hoje].sort()[0]; }
    try { const c = await api(`${SG}/company/${enc(S.cid || window.DMF.cid)}/config`); sgEsc = c.escritorio || ''; sgTela(c); } catch (e) { window.SVToast(e.message, 'erro'); return; }
    $('sgDlg').showModal(); sgAcompanha.visto = true; sgAcompanha(); saCarrega(); });
  // v3.0.180: busca automática diária no SIEG
  const SA = () => '/api/v3180/sieg-auto/company/' + enc(S.cid || window.DMF.cid);
  const dBr = d => d ? `${d.slice(8, 10)}/${d.slice(5, 7)}/${d.slice(0, 4)}` : '';
  function saTela(o) {
    const est = $('sgAutoEst'); est.className = 'small';
    if (!o.ativo) { est.textContent = 'Desligada nesta empresa.'; }
    else { const r = o.resumo || {};
      const pos = o.coberto_ate ? `Notas buscadas até ${dBr(o.coberto_ate)}` : `Começa por ${dBr(o.desde)}`;
      const falta = o.falta_dias > 3 ? ` · faltam ${o.falta_dias} dias para chegar a hoje (um mês a cada poucos minutos)` : '';
      const ult = o.ultima_em ? ` · última busca ${dBr(o.ultima_em.slice(0, 10))} ${o.ultima_em.slice(11, 16)}` + (r.novas != null ? `, ${plur(r.novas, 'nota nova', 'notas novas')}` : '') : '';
      est.textContent = (o.situacao === 'erro' ? 'Atenção: ' + o.mensagem + '. ' : o.situacao === 'buscando' ? o.mensagem + '… ' : '') + pos + falta + ult + '.';
      est.className = 'small ' + (o.situacao === 'erro' ? 'aviso' : 'ok'); }
    $('sgAutoDesde').value = o.desde || new Date().getFullYear() + '-01-01'; $('sgAutoEmi').checked = !!o.emitidas;
    $('sgAutoLigar').textContent = o.ativo ? 'Salvar' : 'Ligar nesta empresa'; $('sgAutoDesl').hidden = !o.ativo; $('sgAutoEsc').hidden = !sgEsc;
  }
  async function saCarrega() { try { saTela(await api(SA())); } catch (e) { $('sgAutoEst').textContent = e.message; } }
  $('sgAutoLigar').addEventListener('click', async () => { if (!$('sgAutoDesde').value) { $('sgAutoDesde').focus(); return; }
    try { saTela(await api(SA(), { method: 'POST', json: { desde: $('sgAutoDesde').value, emitidas: $('sgAutoEmi').checked } })); window.SVToast('Busca automática ligada: começa em até 1 minuto.'); } catch (e) { window.SVToast(e.message, 'erro'); } });
  $('sgAutoDesl').addEventListener('click', async () => { try { saTela(await api(SA(), { method: 'POST', json: { ativo: false } })); window.SVToast('Busca automática desligada nesta empresa.'); } catch (e) { window.SVToast(e.message, 'erro'); } });
  $('sgAutoEsc').addEventListener('click', async () => { if (!$('sgAutoDesde').value) { $('sgAutoDesde').focus(); return; }
    if (!(await SVConfirma('Ligar a busca automática em todas as empresas deste escritório, desde ' + dBr($('sgAutoDesde').value) + '?'))) return;
    try { const r = await api('/api/v3180/sieg-auto/escritorio', { method: 'POST', json: { escritorio: sgEsc, desde: $('sgAutoDesde').value, emitidas: $('sgAutoEmi').checked } });
      window.SVToast(`Busca automática ligada em ${plur(r.empresas, 'empresa', 'empresas')}.`); saCarrega(); } catch (e) { window.SVToast(e.message, 'erro'); } });
  $('sgFechar').addEventListener('click', () => { clearTimeout(sgT); $('sgDlg').close(); });
  $('sgTrocar').addEventListener('click', () => { $('sgCfg').hidden = false; $('sgBusca').hidden = true; $('sgChave').focus(); });
  $('sgSalvar').addEventListener('click', async () => { const k = $('sgChave').value.trim(); if (!k) { $('sgChave').focus(); return; }
    $('sgEstado').textContent = 'Salvando e testando com o SIEG…';
    try { await api(SG + '/config', { method: 'POST', json: { chave: k, escritorio: sgEsc } }); $('sgChave').value = '';
      const c = await api(`${SG}/company/${enc(S.cid || window.DMF.cid)}/config`);
      try { await api(SG + '/testar', { method: 'POST', json: { escritorio: sgEsc } }); sgTela(c); window.SVToast('Chave do SIEG salva e aceita.'); }
      catch (e) { $('sgEstado').textContent = 'Chave salva, mas o teste falhou: ' + e.message; } }
    catch (e) { $('sgEstado').textContent = e.message; } });
  $('sgApagar').addEventListener('click', async () => { if (!(await SVConfirma('Apagar a chave do SIEG deste computador?'))) return;
    try { await api(SG + '/config', { method: 'POST', json: { chave: 'APAGAR', escritorio: sgEsc } }); sgTela(await api(`${SG}/company/${enc(S.cid || window.DMF.cid)}/config`)); } catch (e) { window.SVToast(e.message, 'erro'); } });
  $('sgIr').addEventListener('click', async () => { for (const k of ['sgIni', 'sgFim']) if (!$(k).value) { $(k).focus(); return; }
    const restaurar = window.SVBusy ? window.SVBusy($('sgIr'), 'Buscando…') : (() => {})();
    try { sgAcompanha.visto = false; sgMostra(await api(`${SG}/company/${enc(S.cid || window.DMF.cid)}/buscar`, { method: 'POST', json: { inicio: $('sgIni').value, fim: $('sgFim').value, emitidas: $('sgEmi').checked } })); sgT = setTimeout(sgAcompanha, 4000); }
    catch (e) { $('sgAnd').textContent = e.message; $('sgAnd').className = 'small aviso'; }
    finally { restaurar(); } });
  $('mvArq').addEventListener('change', () => abrir($('mvArq').value));
  $('mvMes').addEventListener('change', () => { S.mes = $('mvMes').value; try { localStorage.setItem(chaveMes(), S.mes); } catch (_) {} if (XML || S.sha) abrir(S.sha, true); });
  $('mvTipo').addEventListener('change', () => { S.tipo = $('mvTipo').value; if (XML) abrir('', true); });
  $('mvSoNfe').addEventListener('change', () => { if (S.sha && !XML) abrir(S.sha, true); });
  $('mvData').addEventListener('change', async () => {
    try { await api(X() + '/data', { method: 'POST', json: { data: $('mvData').value } }); window.SVToast($('mvData').value === 'competencia' ? 'Lançamentos pela data de competência.' : 'Lançamentos pela data de emissão.'); await abrir('', true); }
    catch (e) { window.SVToast(e.message, 'erro'); }
  });
  // v3.0.218: provisionar pelo XML só as notas que também estão no relatório do MV
  $('mvSoMv').addEventListener('change', async () => {
    try { await api(X() + '/so-mv', { method: 'POST', json: { ativo: $('mvSoMv').value === '1' } });
      window.SVToast($('mvSoMv').value === '1' ? 'Só as notas que também estão no MV entram; as demais ficam fora.' : 'Todas as notas do XML entram.'); await abrir('', true); }
    catch (e) { window.SVToast(e.message, 'erro'); }
  });
  const vazioMv = $('mvVazio').innerHTML;
  function rotulos() {
    $('mvFile').accept = XML ? '.zip,.xml' : '.pdf'; $('mvFile').multiple = XML;
    $('mvSieg').hidden = !XML; $('mvBens').hidden = !XML;
    $('mvFileL').firstChild.textContent = XML ? 'Importar XML (.zip ou .xml)' : 'Importar relatório do MV (.pdf)';
    $('mvSoNfeL').hidden = XML; $('mvSoNfeL').style.display = XML ? 'none' : ''; $('mvMes').hidden = false; $('mvMes').disabled = true; $('mvTipo').hidden = true; S.mes = ''; S.tipo = ''; $('mvArq').hidden = true; $('mvData').hidden = !XML; $('mvData').disabled = true; $('mvSoMv').hidden = !XML; $('mvSoMv').disabled = true;
    $('mvGerar').textContent = 'Gerar TXT do sistema contábil'; $('mvDlgOk').textContent = 'Gerar TXT';
    $('mvVazio').innerHTML = XML ? $('mvVazioXml').innerHTML : vazioMv;
    $('mvVazio').hidden = false; $('mvKpis').hidden = $('mvWork').hidden = $('mvGerar').hidden = $('mvDel').hidden = true;
  }
  // v3.0.60: excluir o que foi importado para importar de novo (classificações e o controle do que já foi para o sistema contábil ficam)
  $('mvDel').addEventListener('click', () => {
    let d = $('delDlg');
    if (!d) { d = document.createElement('dialog'); d.id = 'delDlg'; d.className = 'dialog'; document.body.appendChild(d); }
    const r = S.res, arq = !XML && $('mvArq').selectedOptions[0];
    d.innerHTML = `<form method="dialog" id="delF"><h2>Excluir importação</h2>
      ${XML ? `<label class="fld">Notas com emissão em<select id="delMes">${(r.meses || []).map(m => `<option value="${m}">${m.slice(5)}/${m.slice(0, 4)}</option>`).join('')}<option value="tudo">todos os meses</option></select></label>`
        : `<p>Relatório: <b>${esc(arq ? arq.textContent : '')}</b></p>`}
      <p class="small muted">Ficam guardados: a classificação dos fornecedores, os setores, as contas das retenções, as escolhas feitas nas notas e o controle do que já foi para o sistema contábil
        (nota reimportada que já foi não sai de novo no TXT, a menos que marque "gerar de novo").</p>
      <p id="delE" class="err small" hidden></p>
      <div class="dialog-actions"><button value="cancel" class="btn ghost" formnovalidate>Cancelar</button><button value="ok" class="btn danger">Excluir</button></div></form>`;
    $('delF').onsubmit = async ev => {
      if (ev.submitter && ev.submitter.value === 'cancel') return;
      ev.preventDefault();
      try {
        if (XML) { const x = await api(X() + '/excluir', { method: 'POST', json: { mes: $('delMes').value } }); window.SVToast(`${plur(x.excluidas, 'nota excluída', 'notas excluídas')}. Pode importar de novo.`); }
        else { await api(A() + '/' + S.sha, { method: 'DELETE' }); window.SVToast('Relatório excluído. Pode importar de novo.'); }
        d.close(); S.sel = ''; S.sha = ''; await boot();
      } catch (e) { $('delE').textContent = e.message; $('delE').hidden = false; }
    };
    d.showModal();
  });
  $('mvGerar').addEventListener('click', () => { if ($('mvGerar').getAttribute('aria-disabled') === 'true') { window.SVToast($('mvGerarHint').textContent || 'Importe as notas para gerar o arquivo.', 'erro'); return; }
    const r = S.res, m = S.mes || r.meses[r.meses.length - 1] || r.fim.slice(0, 7);
    $('mvIni').value = m + '-01'; $('mvFim').value = new Date(Date.UTC(+m.slice(0, 4), +m.slice(5), 0)).toISOString().slice(0, 10);
    $('mvRep').checked = false; $('mvDlgE').hidden = true;
    api(A()).then(l => { if (l.cc) $('mvCc').value = l.cc; $('mvSemCc').value = l.sem_cc || ''; }).catch(() => {});
    // v3.0.98: conta nova cujo código o sistema contábil deu a outra conta → o lançamento cairia na conta errada
    $('mvConf').hidden = true;
    if (window.SVContasNovas && SVContasNovas.conflitos) SVContasNovas.conflitos().then(n => {
      if (!n) return;
      $('mvConf').innerHTML = `${n} conta(s) nova(s) do Saldovera têm código ou classificação que o sistema contábil usa para outra conta: os lançamentos cairiam na conta errada. Corrija antes em <button type="button" class="lnk" id="mvConfAbre">Contas novas</button>.`;
      $('mvConf').hidden = false;
      $('mvConfAbre').onclick = () => { $('mvDlg').close(); SVContasNovas.abrir({}); };
    });
    $('mvDlg').showModal();
  });
  $('mvDlgF').addEventListener('submit', async ev => {
    if (ev.submitter && ev.submitter.value === 'cancel') return;
    ev.preventDefault();
    const ini = $('mvIni').value, fim = $('mvFim').value;
    if (!ini || !fim || fim < ini) { $('mvDlgE').textContent = 'Informe o período.'; $('mvDlgE').hidden = false; return; }
    try {
      const r = await fetch((XML ? X() + '/dominio.txt?' + (S.tipo ? 'tipo=' + enc(S.tipo) + '&' : '') : A() + '/' + S.sha + '/dominio.csv?' + filtroQs().replace(/&mes=[^&]*/, '') + '&') + `inicio=${ini}&fim=${fim}&repetir=${$('mvRep').checked ? 1 : 0}&cc=${$('mvCc').value}&sem_cc=${enc($('mvSemCc').value)}`, { credentials: 'same-origin', cache: 'no-store', headers: { 'x-dmf-csrf': S.csrf } });
      if (!r.ok) { const b = await r.json().catch(() => ({})); $('mvDlgE').textContent = b.detail || 'Não foi possível gerar.'; $('mvDlgE').hidden = false; return; }
      const blob = await r.blob(), name = (/filename="([^"]+)"/.exec(r.headers.get('content-disposition') || '') || [])[1] || 'notas.csv';
      const a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = name; document.body.appendChild(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(a.href), 3000);
      $('mvDlg').close();
      const ja = +r.headers.get('x-dmf-ja-exportados');
      window.SVToast(`Arquivo TXT do sistema contábil gerado: ${plur(r.headers.get('x-dmf-notas'), 'nota', 'notas')}, ${plur(r.headers.get('x-dmf-linhas'), 'linha', 'linhas')}.${ja ? ` ${plur(ja, 'nota que já tinha ido ficou fora', 'notas que já tinham ido ficaram fora')}.` : ''}`);
      await abrir(S.sha, true);
    } catch (e) { $('mvDlgE').textContent = e.message; $('mvDlgE').hidden = false; }
  });

  // v3.0.56: geração pelo relatório do MV desativada (a provisão será pelo XML). Regras e classificações ficam guardadas.
  let m0 = 'sped'; try { m0 = ['#mv', '#xml', '#folha'].includes(location.hash) ? location.hash.slice(1) : (localStorage.getItem('sv.provisao.modo') || 'sped'); } catch (_) {}   // v3.0.200: #folha fica com provisao_folha.js
  if (m0 === 'mv' || m0 === 'xml') { if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', () => modo(m0)); else modo(m0); }
})();
