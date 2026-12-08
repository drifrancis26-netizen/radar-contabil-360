var plur = window.plur || function (n, um, varios) { return n + ' ' + (Number(n) === 1 ? um : varios); }; window.plur = plur;  // v1.9.12: plural de verdade
/* Saldovera — Demonstrativos: DRE a partir do Balancete escolhido, com comparação, análise vertical
   e horizontal, contas por linha, reclassificação, assinaturas, impressão e Excel. */
(function () {
  'use strict';
  const $ = id => document.getElementById(id);
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const enc = encodeURIComponent;
  const S = { csrf: '', cid: '', d: null, base: '', comp: '', compBP: '', open: new Set(), accounts: false, av: true, doc: 'dre', nivel: 3, bp: null, modelo: 'classico', perfil: 'geral', cc: '', ccd: null };
  const BRL = new Intl.NumberFormat('pt-BR', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  // convenção dos demonstrativos: negativo entre parênteses, zero como traço
  const acc = v => { if (v === null || v === undefined) return ''; const n = Number(v); if (!n) return '–'; return n < 0 ? `(${BRL.format(-n)})` : BRL.format(n); };
  const pc = v => v === null || v === undefined ? '' : Math.abs(Number(v)) < 0.05 ? '0,0%' : (Number(v) < 0 ? `(${Math.abs(Number(v)).toLocaleString('pt-BR', { minimumFractionDigits: 1, maximumFractionDigits: 1 })}%)` : Number(v).toLocaleString('pt-BR', { minimumFractionDigits: 1, maximumFractionDigits: 1 }) + '%');
  const cnpjFmt = c => String(c || '').replace(/^(\d{2})(\d{3})(\d{3})(\d{4})(\d{2})$/, '$1.$2.$3/$4-$5');
  const MES = ['janeiro', 'fevereiro', 'março', 'abril', 'maio', 'junho', 'julho', 'agosto', 'setembro', 'outubro', 'novembro', 'dezembro'];
  const toast = (m, e) => { if (window.SVToast) { window.SVToast(m, e ? 'erro' : 'ok'); return; } const t = $('toast'); if (!t) return; t.textContent = m; t.className = 'toast' + (e ? ' err' : ''); t.hidden = false; t.onclick = () => { t.hidden = true; }; clearTimeout(toast._tt); toast._tt = setTimeout(() => { t.hidden = true; }, e ? 9000 : 4500); };
  async function api(path, opts = {}) {
    const headers = { ...(opts.headers || {}) };
    if (opts.method && opts.method !== 'GET') headers['x-dmf-csrf'] = S.csrf;
    if (opts.json !== undefined) { headers['content-type'] = 'application/json'; opts = { ...opts, body: JSON.stringify(opts.json) }; }
    const r = await fetch(path, { credentials: 'same-origin', cache: 'no-store', ...opts, headers });
    const b = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(typeof b.detail === 'string' ? b.detail : 'Não foi possível concluir a operação');
    return b;
  }
  const A = () => '/api/v13/company/' + enc(S.cid);
  const pref = (k, v) => { try { if (v === undefined) return localStorage.getItem('dmf.demo.' + k); localStorage.setItem('dmf.demo.' + k, v); } catch (_) { return null; } };

  async function boot() {
    S.csrf = (await fetch('/api/bootstrap', { credentials: 'same-origin', cache: 'no-store' }).then(r => r.json())).csrf;
    if (window.DMF) window.DMF.token = S.csrf;   // v1.9.6: o quadro Analista usa a mesma sessão (um 2º bootstrap derrubaria esta)
    S.cid = window.DMF && window.DMF.cid; if (!S.cid) return;
    S.modelo = pref('modelo.' + S.cid) === 'cpc51' ? 'cpc51' : 'classico';
    S.perfil = pref('perfil.' + S.cid) === 'item73' ? 'item73' : 'geral';
    $('selModelo').value = S.modelo; $('selPerfil').value = S.perfil;
    S.accounts = pref('accounts') === '1'; S.av = pref('av') !== '0';
    $('optAccounts').checked = S.accounts; $('optAv').checked = S.av;
    S.doc = pref('doc') === 'bp' ? 'bp' : 'dre'; S.nivel = Number(pref('nivel')) || 3; $('selNivel').value = String(S.nivel);
    await load();
  }
  async function load() {
    $('grid').hidden = true; $('empty').hidden = false;
    if (window.SVEstado) window.SVEstado($('empty'), 'carregando', { texto: 'Montando a DRE…' });
    else $('empty').innerHTML = '<div class="sv-esqueleto" role="status">Montando a DRE…</div>';
    const q = new URLSearchParams({modelo:S.modelo, perfil:S.perfil}); if (S.base) q.set('balancete', S.base); if (S.comp) q.set('compare', S.comp);
    if (S.cc) q.set('cc', S.cc);
    try { S.d = await api(A() + '/dre?' + q); }
    catch (e) { if (window.SVEstado) window.SVEstado($('empty'), 'erro', { titulo: 'Não foi possível montar a DRE', texto: e.message, tentar: load }); else showEmpty('Não foi possível montar a DRE', esc(e.message)); return; }
    if (!S.d.statement) {
      showEmpty('Demonstração do Resultado a partir do Balancete', 'Importe o Balancete do período que você quer demonstrar — o mês, o trimestre, o semestre, o ano ou outro intervalo. O Saldovera classifica cada conta de resultado na linha certa da DRE, confere o total com o Balancete e monta o documento pronto para assinar, imprimir ou levar ao Excel.');
      return;
    }
    S.base = S.d.base.id;   // S.comp vazio = regra (mesmo período do ano anterior); 'nenhum' ou um id = escolha sua
    $('empty').hidden = true; $('grid').hidden = false;
    renderSelects(); renderSign();
    await showDoc();
    carregaCC();
  }
  function showEmpty(t, p) {
    $('grid').hidden = true; $('empty').hidden = false;
    $('empty').innerHTML = `<h2>${esc(t)}</h2><p>${p}</p><button type="button" class="btn primary" id="emptyImport">Importar Balancete</button>`;
    $('emptyImport').onclick = openBal; xlsxEstado(false, '', 'Importe um Balancete primeiro.');
  }
  /* D3: o botão Excel é um <button disabled> com o motivo visível — nunca um link sem href focável */
  function xlsxEstado(ok, href, motivo) {
    const bx = $('btnXlsx'), mo = $('xlsxMotivo');
    bx.disabled = !ok; bx.setAttribute('aria-disabled', String(!ok));
    bx.title = ok ? 'Baixar planilha Excel' : (motivo || '');
    if (ok) bx.dataset.href = href; else delete bx.dataset.href;
    if (mo) { mo.hidden = ok; mo.textContent = ok ? '' : (motivo || ''); }
  }

  /* ---------- DRE × Balanço patrimonial ---------- */
  async function showDoc() {
    const bp = S.doc === 'bp';
    $('cpcOptions').hidden = bp || S.modelo !== 'cpc51';
    document.querySelectorAll('#segDoc [data-doc]').forEach(b => b.setAttribute('aria-checked', String(b.dataset.doc === S.doc)));
    document.querySelectorAll('.dre-only').forEach(e => { e.hidden = bp; });
    $('ccBox').hidden = bp || !(S.ccd && S.ccd.usa_cc);
    document.querySelectorAll('.bp-only').forEach(e => { e.hidden = !bp; });
    $('avLbl').textContent = bp ? 'Análise vertical (% do ativo total)' : 'Análise vertical (% da receita líquida)';
    $('basis').textContent = bp ? 'Estrutura conforme a Lei 6.404/76, art. 178, e o CPC 26 (R1): ativo e passivo separados em circulante e não circulante.' : S.modelo === 'cpc51' ? 'Apresentação baseada no CPC 51, itens 47 e 69 a 75. Não substitui a avaliação de conformidade e das divulgações aplicáveis à entidade.' : 'Estrutura conforme a Lei 6.404/76, art. 187, e o CPC 26 (R1), item 82, com despesas classificadas por função.';
    $('sheet').setAttribute('aria-label', bp ? 'Balanço patrimonial' : 'Demonstração do Resultado do Exercício');
    if (bp) {
      const qb = { balancete: S.base, nivel: S.nivel }; if (S.compBP) qb.compare = S.compBP;
      try { S.bp = await api(A() + '/balanco?' + new URLSearchParams(qb)); }
      catch (e) { toast(e.message, true); return; }
      renderComp(); renderBP(); renderCheckBP();
      xlsxEstado(true, A() + '/balanco.xlsx?' + new URLSearchParams(qb), '');
      $('btnPrint').disabled = false;
    } else {
      renderComp(); renderSheet(); renderCheck();
      const x = new URLSearchParams({ balancete: S.base, modelo:S.modelo, perfil:S.perfil }); x.set('compare', S.d.compare ? S.d.compare.id : 'nenhum'); if (S.cc) x.set('cc', S.cc);
      if (S.d.complete) xlsxEstado(true, A() + '/dre.xlsx?' + x, '');
      else xlsxEstado(false, '', 'Revise os avisos da DRE e as classificações pendentes antes de exportar.');
      $('btnPrint').disabled = !S.d.complete;
    }
  }
  $('segDoc').addEventListener('click', e => { const b = e.target.closest('[data-doc]'); if (!b || b.dataset.doc === S.doc) return; S.doc = b.dataset.doc; pref('doc', S.doc); if (S.d && S.d.statement) showDoc(); });
  $('selModelo').onchange = e => { S.modelo = e.target.value; pref('modelo.' + S.cid, S.modelo); S.open.clear(); load(); };
  $('selPerfil').onchange = e => { S.perfil = e.target.value; pref('perfil.' + S.cid, S.perfil); S.open.clear(); load(); };
  $('selNivel').onchange = e => { S.nivel = Number(e.target.value); pref('nivel', String(S.nivel)); showDoc(); };

  // v1.9.9 — marca do escritório (Dados do escritório, na tela inicial): faixa no topo e "Elaborado por" no rodapé
  let ESC = null;
  fetch('/api/v20/escritorio', { credentials: 'same-origin', cache: 'no-store' }).then(r => r.ok ? r.json() : null).then(d => { ESC = d; if (d && d.mostrar && (d.logo || d.nome) && S.d && S.d.statement) showDoc(); }).catch(() => {});
  function marcaEscritorio() {
    if (!ESC || !ESC.mostrar || !(ESC.logo || ESC.nome)) return '';
    return `<div class="sh-brand">${ESC.logo ? `<img src="/api/v20/escritorio/logo?v=${ESC.versao}" alt="${esc(ESC.nome || 'Logotipo do escritório')}">` : ''}
      <div class="sh-brand-t">${ESC.nome ? `<b>${esc(ESC.nome)}</b>` : ''}${ESC.rodape ? `<span>${esc(ESC.rodape)}</span>` : ''}</div></div>`;
  }
  function elaborado() { return ESC && ESC.mostrar && ESC.nome ? `<p class="sh-by">Elaborado por ${esc(ESC.nome)}</p>` : ''; }
  function footSign() {
    const st = (S.d && S.d.settings) || {};
    const hoje = new Date(), data = `${hoje.getDate()} de ${MES[hoje.getMonth()]} de ${hoje.getFullYear()}`;
    return `<footer class="sh-foot"><p class="sh-date">${esc(st.local ? st.local + ', ' : '')}${data}.</p>
        <div class="signs"><div class="sig"><b>${esc(st.responsavel || ' ')}</b><span>${esc(st.cargo || 'Responsável pela empresa')}</span></div>
        <div class="sig"><b>${esc(st.contador || ' ')}</b><span>Contador${st.crc ? ' · ' + esc(st.crc) : ''}</span></div></div>${elaborado()}</footer>`;
  }
  function renderBP() {
    const d = S.bp, b = d.balanco, av = S.av, colsN = av ? 5 : 3;
    const head = `<tr><th></th><th>${esc(b.end)}</th>${av ? '<th class="av">AV</th>' : ''}<th>${esc(b.start)}</th>${av ? '<th class="av">AV</th>' : ''}</tr>`;
    const cell = (v, a) => `<td>${acc(v)}</td>${av ? `<td class="av">${pc(a)}</td>` : ''}`;
    const pct = (v, t) => v === null || v === undefined || !Number(t) ? null : Number(v) / Number(t) * 100;
    let rows = '';
    const secao = (g, titulo, fechamento) => {
      const top = b.linhas.find(l => l.cls === g);
      rows += `<tr class="title bp-sec"><td colspan="${colsN}">${esc(titulo)}</td></tr>`;
      for (const l of b.linhas.filter(l => l.cls.split('.')[0] === g && l.level > 1)) {
        const cls = l.level === 2 ? 'total bp-g2' : `line bp-l${Math.min(l.level, 5)}`;
        rows += `<tr class="${cls}"><td>${esc(l.desc)}</td>${cell(l.curr, l.av_curr)}${cell(l.prev, l.av_prev)}</tr>`;
      }
      fechamento(top);
    };
    secao('1', 'Ativo', top => { rows += `<tr class="total final"><td>Total do ativo</td>${cell(b.total_ativo.curr, 100)}${cell(b.total_ativo.prev, 100)}</tr>`; });
    secao('2', 'Passivo e patrimônio líquido', top => {
      if (Number(b.resultado.curr) || Number(b.resultado.prev))
        rows += `<tr class="line bp-res"><td>Resultado do período (ainda não levado ao patrimônio líquido)</td>${cell(b.resultado.curr, pct(b.resultado.curr, b.total_ativo.curr))}${cell(b.resultado.prev, pct(b.resultado.prev, b.total_ativo.prev))}</tr>`;
      rows += `<tr class="total final"><td>Total do passivo e patrimônio líquido</td>${cell(b.total_passivo_pl.curr, pct(b.total_passivo_pl.curr, b.total_ativo.curr))}${cell(b.total_passivo_pl.prev, pct(b.total_passivo_pl.prev, b.total_ativo.prev))}</tr>`;
    });
    $('sheet').innerHTML = marcaEscritorio() + `<header class="sh-head"><p class="sh-co">${esc(d.company.name)}</p><p class="sh-cnpj">CNPJ ${esc(cnpjFmt(d.company.cnpj))}</p>
        <h2 class="sh-title">Balanço Patrimonial</h2>
        <p class="sh-period">Posição em ${esc(b.end)}, comparada com ${b.comparacao === 'inicio' ? `o início do período (${esc(b.start)})` : esc(b.start)}</p>
        <p class="sh-unit">Valores expressos em reais (R$)</p></header>
      <table class="st bp"><thead>${head}</thead><tbody>${rows}</tbody></table>` + footSign();
  }
  function renderCheckBP() {
    const b = S.bp.balanco, items = [];
    items.push(b.check.ok ? `<div class="ck"><i>✓</i><span><b>O balanço fecha.</b> Ativo ${acc(b.total_ativo.curr)} = passivo e patrimônio líquido ${acc(b.total_passivo_pl.curr)}${Number(b.resultado.curr) ? `, incluindo o resultado do período ${acc(b.resultado.curr)}` : ''}.</span></div>`
      : `<div class="ck bad"><i>!</i><span><b>O balanço não fecha.</b> Diferença de ${acc(b.check.diferenca)} entre o ativo e o passivo + PL. Confira se o Balancete foi importado completo.</span></div>`);
    if (Number(b.resultado.curr)) items.push(`<div class="ck warn"><i>!</i><span>O Balancete está sem o encerramento do resultado: o lucro ou prejuízo do período aparece numa linha própria, antes do total do passivo e PL.</span></div>`);
    $('checkBox').innerHTML = items.join('');
  }

  /* ---------- seletores ---------- */
  const balLabel = b => `${b.start} a ${b.end} · ${b.label}`;
  function renderSelects() {
    const bs = S.d.balancetes;
    $('selBase').innerHTML = bs.map(b => `<option value="${esc(b.id)}">${esc(balLabel(b))}</option>`).join('');
    $('selBase').value = S.base;
  }
  /* Comparação: por regra, o mesmo período do ano anterior (DRE) ou a mesma data do ano anterior (balanço).
     Você pode escolher outro Balancete ou nenhum; trocar o Balancete do período volta para a regra. */
  const anoMenos = d => String(d || '').replace(/(\d{4})$/, y => String(+y - 1));
  function renderComp() {
    const bp = S.doc === 'bp', d = bp ? S.bp : S.d, bs = (bp ? S.bp.balancetes : S.d.balancetes).filter(b => b.id !== S.base);
    const sug = d.compare_suggest, atual = d.compare ? d.compare.id : (bp ? 'inicio' : 'nenhum');
    const base = d.base, rotulo = b => bp ? `Posição em ${b.end}` : balLabel(b);
    const opts = (bp ? [['inicio', `Início do período (${base.start})`]] : [['nenhum', 'Sem comparação']])
      .concat(bs.map(b => [b.id, rotulo(b) + (b.id === sug ? ' · ano anterior' : '')]));
    $('selComp').innerHTML = opts.map(([v, t]) => `<option value="${esc(v)}">${esc(t)}</option>`).join('');
    $('selComp').value = atual; $('selComp').disabled = !bs.length && !bp;
    const alvo = bp ? `a posição em ${anoMenos(base.end)}` : `${anoMenos(base.start)} a ${anoMenos(base.end)}`;
    let h = '';
    if (d.compare_rule === 'ano_anterior') h = `Pela regra: ${bp ? 'mesma data' : 'mesmo período'} do ano anterior.`;
    else if (d.compare_rule === 'sem_regra') h = `Para comparar com o ano anterior, importe o Balancete de ${esc(alvo)}.`;
    else if (sug && atual !== sug) h = `Escolhido por você. <button type="button" class="lnk" id="compRule">Voltar ao ano anterior</button>`;
    else h = 'Escolhido por você.';
    $('compHint').innerHTML = h;
    const r = $('compRule'); if (r) r.onclick = () => { if (bp) { S.compBP = ''; showDoc(); } else { S.comp = ''; load(); } };
  }
  $('selBase').onchange = e => { S.base = e.target.value; S.comp = ''; S.compBP = ''; load(); };
  $('selComp').onchange = e => { if (S.doc === 'bp') { S.compBP = e.target.value; showDoc(); } else { S.comp = e.target.value; load(); } };
  $('optAccounts').onchange = e => { S.accounts = e.target.checked; pref('accounts', S.accounts ? '1' : '0'); S.open.clear(); renderSheet(); };
  $('optAv').onchange = e => { S.av = e.target.checked; pref('av', S.av ? '1' : '0'); S.doc === 'bp' ? renderBP() : renderSheet(); };

  /* ---------- a folha ---------- */
  function renderSheet() {
    const d = S.d, b = d.base, c = d.compare, cmp = !!c, av = S.av;
    const ln = key => (d.lines.find(l => l.key === key) || {});
    const accs = key => d.accounts.filter(a => a.line === key).sort((x, y) => Math.abs(Number(y.effect)) - Math.abs(Number(x.effect)));
    const cols = 1 + 1 + (av ? 1 : 0) + (cmp ? 1 + (av ? 1 : 0) + 1 : 0);
    let rows = '';
    for (const l of d.statement) {
      if (l.kind === 'title') { rows += `<tr class="title"><td colspan="${cols}">${esc(l.label)}</td></tr>`; continue; }
      const list = l.kind === 'line' ? accs(l.key) : [];
      const open = l.kind === 'line' && (S.accounts || S.open.has(l.key));
      const cls = l.kind === 'line' ? `line${list.length ? ' has-acc' : ''}${open ? ' open' : ''}` : `total${l.final ? ' final' : ''}`;
      rows += `<tr class="${cls}" data-k="${esc(l.key)}"${l.kind === 'line' && list.length && !S.accounts ? ` tabindex="0" aria-expanded="${open}" title="${open ? 'Recolher' : 'Ver'} as contas desta linha"` : ''}><td>${esc(l.label)}</td><td>${acc(l.value)}</td>${av ? `<td class="av">${pc(l.av)}</td>` : ''}` +
        (cmp ? `<td>${acc(l.compare)}</td>${av ? `<td class="av">${pc(l.av_compare)}</td>` : ''}<td class="av">${pc(l.ah)}</td>` : '') + '</tr>';
      if (open) for (const a of list) rows += `<tr class="acc"><td><small>${esc(a.cls)}</small>${esc(a.desc)}${a.custom ? '<span class="cust">reclassificada</span>' : ''}</td><td>${acc(a.effect)}</td>${av ? '<td></td>' : ''}${cmp ? `<td>${acc(a.compare)}</td>${av ? '<td></td>' : ''}<td></td>` : ''}</tr>`;
    }
    const st = d.settings || {};
    const hoje = new Date(), data = `${hoje.getDate()} de ${MES[hoje.getMonth()]} de ${hoje.getFullYear()}`;
    const per = p => `${p.start} a ${p.end}`;
    const preliminar = d.preliminary ? '<div class="sh-incomplete"><b>DRE PRELIMINAR — SOULMV.</b> A conferência do resultado não comprova o fechamento patrimonial. Revise as diferenças e contas antes de emitir.</div>' : '';
    const incompleta = !d.complete ? `<div class="sh-incomplete"><b>Demonstração incompleta — não emitir.</b> ${esc(d.warnings[0] || 'O Balancete não cobre receitas e custos/despesas do período.')}</div>` : '';
    $('sheet').innerHTML = incompleta + preliminar + marcaEscritorio() + `<header class="sh-head"><p class="sh-co">${esc(d.company.name)}</p><p class="sh-cnpj">CNPJ ${esc(cnpjFmt(d.company.cnpj))}</p>
        <h2 class="sh-title">Demonstração do Resultado do Exercício</h2>
        <p class="sh-period">${esc(b.label)} · ${esc(per(b))}${cmp ? ` · comparado com ${esc(per(c))}` : ''}</p>
        <p class="sh-unit">Valores expressos em reais (R$)${d.modelo === 'cpc51' ? ' · Modelo CPC 51' + (d.perfil === 'item73' ? ' · Exceção do item 73' : '') : ''}</p></header>
      <table class="st"><thead><tr><th></th><th>${esc(per(b))}</th>${av ? '<th class="av">AV</th>' : ''}${cmp ? `<th>${esc(per(c))}</th>${av ? '<th class="av">AV</th>' : ''}<th class="av">AH</th>` : ''}</tr></thead><tbody>${rows}</tbody></table>
      ${d.modelo === 'cpc51' ? `<p class="sh-model-note">${esc(d.model_note)}</p>` : ''}
      <footer class="sh-foot"><p class="sh-date">${esc(st.local ? st.local + ', ' : '')}${data}.</p>
        <div class="signs"><div class="sig"><b>${esc(st.responsavel || ' ')}</b><span>${esc(st.cargo || 'Responsável pela empresa')}</span></div>
        <div class="sig"><b>${esc(st.contador || ' ')}</b><span>Contador${st.crc ? ' · ' + esc(st.crc) : ''}</span></div></div></footer>`;
    $('sheet').querySelectorAll('tr.line.has-acc').forEach(tr => {
      const alternar = () => { if (S.accounts) return; const k = tr.dataset.k; S.open.has(k) ? S.open.delete(k) : S.open.add(k); renderSheet(); const n = $('sheet').querySelector(`tr[data-k="${CSS.escape(k)}"]`); if (n) n.focus(); };
      tr.onclick = alternar;
      tr.onkeydown = e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); alternar(); } };   // v3.0.1: abre pelo teclado também
    });
  }

  /* ---------- v3.0.114: DRE por centro de custo ---------- */
  async function carregaCC() {
    const box = $('ccBox');
    try { S.ccd = await api(A() + '/dre-cc?' + new URLSearchParams({ balancete: S.base })); } catch (_) { box.hidden = true; return; }
    const d = S.ccd; box.hidden = !d.usa_cc || S.doc === 'bp';
    $('selComp').disabled = !!S.cc;
    if (!d.usa_cc) return;
    const r = d.resumo, cs = (r && r.centros) || [];
    const nomeCC = c => c.cc === 'sem' ? 'Sem centro de custo' : `${c.cc}${c.nome ? ' · ' + c.nome : ''}`;
    const dt = s => s ? s.split('-').reverse().join('/') : '';
    const conf = r && r.conferencia;
    box.innerHTML = `<h2>Centro de custo</h2>
      ${cs.length ? `<label class="fld">Ver a DRE de<select id="selCC"><option value="">Todos · empresa inteira (Balancete)</option>${cs.map(c => `<option value="${esc(c.cc)}"${S.cc === c.cc ? ' selected' : ''}>${esc(nomeCC(c))}</option>`).join('')}</select></label>
      <table class="cc-t"><thead><tr><th>Centro de custo</th><th>Resultado</th></tr></thead><tbody>${cs.map(c => `<tr data-cc="${esc(c.cc)}" class="${S.cc === c.cc ? 'on' : ''}" tabindex="0" title="Receitas ${acc(c.receitas)} · custos e despesas ${acc(c.custos_despesas)}"><td>${esc(nomeCC(c))}</td><td>${acc(c.resultado)}</td></tr>`).join('')}</tbody></table>
      ${conf ? (conf.ok ? `<div class="ck"><i>✓</i><span><b>Confere com o Balancete.</b> A soma dos centros de custo é igual ao movimento de cada conta de resultado.</span></div>`
        : `<div class="ck warn"><i>!</i><span><b>${plur(conf.contas_com_diferenca, 'conta não confere', 'contas não conferem')} com o Balancete.</b> Centros ${acc(conf.resultado_centros)} × Balancete ${acc(conf.resultado_balancete)}. Importe os lançamentos de todo o período (ou o Balancete do mesmo período).${conf.itens.length ? `<details><summary>Ver as contas</summary><ul class="cc-dif">${conf.itens.slice(0, 15).map(i => `<li>${esc(i.conta)} ${esc(i.desc)}: diferença ${acc(i.diferenca)}</li>`).join('')}</ul></details>` : ''}</span></div>`) : ''}`
      : `<p class="muted small">Nenhum lançamento com centro de custo no período ${esc(d.periodo ? `${d.periodo.inicio} a ${d.periodo.fim}` : '')}.</p>`}
      <p class="muted small">Fonte: o Razão do sistema contábil emitido com quebra por centro de custo (PDF, com o relatório Centros de Custos para os códigos) ou o arquivo de lote 11758. O saldo continua vindo do Balancete.</p>
      <label class="btn ghost small cc-up">Importar Razão por CC (PDF) ou lote (.txt)<input type="file" id="ccFile" accept=".pdf,.txt,.csv" hidden></label>
      ${d.arquivos.length ? `<ul class="cc-arqs">${d.arquivos.map(a => `<li><span>${esc(a.nome)}<small>${dt(a.inicio)} a ${dt(a.fim)} · ${a.linhas.toLocaleString('pt-BR')} linhas</small></span><button type="button" class="btn link small" data-ccdel="${esc(a.sha)}" data-nome="${esc(a.nome)}">Excluir</button></li>`).join('')}</ul>` : ''}`;
    const escolhe = v => { S.cc = v; S.open.clear(); load(); };
    if ($('selCC')) $('selCC').onchange = e => escolhe(e.target.value);
    box.querySelectorAll('tr[data-cc]').forEach(tr => { tr.onclick = () => escolhe(S.cc === tr.dataset.cc ? '' : tr.dataset.cc); tr.onkeydown = e => { if (e.key === 'Enter') tr.onclick(); }; });
    $('ccFile').onchange = async e => {
      const f = e.target.files[0]; if (!f) return; const fd = new FormData(); fd.append('file', f);
      try { const x = await api(A() + '/dre-cc/importar', { method: 'POST', body: fd }); toast(x.tipo === 'cadastro' ? `Cadastro de centros de custos: ${x.centros} centros.` : `Lançamentos importados: ${x.linhas.toLocaleString('pt-BR')} linhas de ${dt(x.inicio)} a ${dt(x.fim)}${x.resultado_sem_cc ? ` · ${x.resultado_sem_cc} linhas de resultado sem centro de custo` : ''}.`); carregaCC(); }
      catch (err) { toast(err.message, true); } e.target.value = ''; };
    box.querySelectorAll('[data-ccdel]').forEach(b => b.onclick = async () => {
      if (!(await SVConfirma(`Excluir o arquivo "${b.dataset.nome}" dos lançamentos com centro de custo?`))) return;
      try { await api(A() + '/dre-cc/arquivos/' + b.dataset.ccdel, { method: 'DELETE' }); toast('Arquivo excluído.'); if (S.cc) escolhe(''); else carregaCC(); } catch (err) { toast(err.message, true); } });
  }

  /* ---------- conferência e avisos ---------- */
  function renderCheck() {
    const d = S.d, ck = d.check, items = [];
    if (d.mapping_pending_count) items.push(`<div class="ck warn"><i>!</i><span><b>Revisão CPC 51.</b> ${plur(d.mapping_pending_count, 'conta aguarda', 'contas aguardam')} confirmação. Abra Revisar classificação; a soma contábil foi preservada.</span></div>`);
    if (!(d.data_complete ?? d.complete)) items.push(`<div class="ck bad"><i>!</i><span><b>Incompleta.</b> Sem receitas ou sem custos e despesas no período, a DRE não fecha. Excel e impressão ficam bloqueados.</span></div>`);
    else items.push(ck.ok ? `<div class="ck"><i>✓</i><span><b>Confere com o Balancete.</b> O resultado da DRE (${acc(ck.by_accounts)}) é igual ao saldo do período dos grupos de resultado ${esc(ck.groups.join(' e '))}.</span></div>`
      : `<div class="ck bad"><i>!</i><span><b>Não confere com o Balancete.</b> DRE ${acc(ck.by_accounts)}; grupos de resultado ${acc(ck.by_groups)}. Alguma conta analítica não foi lida: revise o Balancete importado.</span></div>`);
    for (const w of d.warnings.slice(d.complete ? 0 : 1)) items.push(`<div class="ck warn"><i>!</i><span>${esc(w)}</span></div>`);
    const custom = d.accounts.filter(a => a.custom).length;
    if (custom) items.push(`<div class="ck"><i>✓</i><span>${plur(custom, 'conta', 'contas')} com classificação escolhida por você.</span></div>`);
    $('checkBox').innerHTML = items.join('');
  }

  /* ---------- assinaturas ---------- */
  function renderSign() {
    const s = S.d.settings || {};
    $('sResp').value = s.responsavel || ''; $('sCargo').value = s.cargo || ''; $('sCont').value = s.contador || ''; $('sCrc').value = s.crc || ''; $('sLocal').value = s.local || '';
  }
  const btnSign = $('fSign').querySelector('button');
  $('fSign').addEventListener('input', () => { btnSign.classList.remove('ghost'); btnSign.classList.add('primary'); });
  $('fSign').onsubmit = async e => {
    e.preventDefault();
    try {
      const r = await api(A() + '/dre/settings', { method: 'POST', json: { responsavel: $('sResp').value, cargo: $('sCargo').value, contador: $('sCont').value, crc: $('sCrc').value, local: $('sLocal').value } });
      S.d.settings = r.settings; S.doc === 'bp' ? renderBP() : renderSheet(); toast('Assinaturas salvas.');
      btnSign.classList.add('ghost'); btnSign.classList.remove('primary');
    } catch (x) { toast(x.message, true); }
  };

  /* ---------- classificação ---------- */
  function mapAccounts() {
    const q = $('mapQ').value.trim().toLowerCase();
    return S.d.accounts.filter(a => !q || `${a.desc} ${a.code} ${a.cls} ${a.parent}`.toLowerCase().includes(q))
      .sort((x,y) => x.cls.localeCompare(y.cls,'pt-BR',{numeric:true}));
  }
  async function saveMapping(items) {
    await api(A() + '/dre/map', {method:'POST', json:{modelo:S.modelo, perfil:S.perfil,
      balancete:S.base, compare:S.d.compare ? S.d.compare.id : 'nenhum', items}});
    await load(); renderMap();
  }
  function renderMap() {
    const d = S.d, novo = S.modelo === 'cpc51', rows = mapAccounts();
    $('mapReview').hidden = !novo;
    $('mapHelp').textContent = novo ? 'Revise conforme a natureza das contas e a atividade principal. Financeiras, outras receitas/despesas e participações exigem escolha explícita. A confirmação inclui contas do comparativo e fica separada do modelo atual.' : 'Contas com movimento no período escolhido. As marcadas alterada seguem a sua escolha; as demais, a regra pela hierarquia do plano.';
    $('mapPending').textContent = novo ? `${plur(d.mapping_pending_count, 'conta aguardando confirmação', 'contas aguardando confirmação')}` : '';
    const suggestions = rows.filter(a => !a.confirmed && a.line !== 'pendente');
    $('confirmSuggestions').disabled = !suggestions.length;
    $('confirmSuggestions').textContent = `Confirmar ${plur(suggestions.length, 'sugestão exibida', 'sugestões exibidas')}`;
    const opts = d.lines.map(l => `<option value="${l.key}">${esc((novo && l.category ? l.category + ' · ' : '') + l.label)}</option>`).join('');
    $('mapRows').innerHTML = rows.map(a => `<tr class="${a.custom ? 'custom' : ''}"><td>${esc(a.desc)}${novo ? `<span class="tagc">${a.confirmed ? 'confirmada' : 'revisar'}</span>` : a.custom ? '<span class="tagc">alterada</span>' : ''}<small>${esc(a.cls)} · código ${esc(a.code)}${a.only_compare ? ' · só no comparativo' : ''}${a.parent ? ' · ' + esc(a.parent) : ''}</small></td><td class="r">${acc(a.effect)}${a.only_compare ? `<small>Comparativo: ${acc(a.compare)}</small>` : ''}</td>
      <td><select data-code="${esc(a.code)}" data-default="${esc(a.default)}" aria-label="Linha da DRE para ${esc(a.desc)}">${opts}</select>${novo ? `<button type="button" class="btn ghost small" data-confirm="${esc(a.code)}" ${a.line === 'pendente' ? 'disabled' : ''}>${a.confirmed ? 'Reabrir revisão' : 'Confirmar'}</button>` : ''}</td></tr>`).join('') || '<tr><td colspan="3" class="muted">Nenhuma conta encontrada.</td></tr>';
    $('mapRows').querySelectorAll('select').forEach(el => {
      const a = d.accounts.find(x => x.code === el.dataset.code); el.value = a.line;
      el.onchange = async () => {
        const line = novo ? (el.value === 'pendente' ? '' : el.value) : (el.value === el.dataset.default ? '' : el.value);
        el.disabled = true;
        try { await saveMapping([{code:a.code,line}]); toast(novo ? 'Classificação CPC 51 salva.' : 'Classificação atualizada.'); }
        catch (x) { el.value = a.line; el.disabled = false; toast(x.message,true); }
      };
    });
    $('mapRows').querySelectorAll('[data-confirm]').forEach(btn => btn.onclick = async () => {
      const a = d.accounts.find(x => x.code === btn.dataset.confirm); btn.disabled = true;
      try { await saveMapping([{code:a.code,line:a.confirmed ? '' : a.line}]); toast(a.confirmed ? 'Revisão reaberta.' : 'Classificação confirmada.'); }
      catch(x) { btn.disabled = false; toast(x.message,true); }
    });
  }
  $('confirmSuggestions').onclick = async () => {
    const items = mapAccounts().filter(a => !a.confirmed && a.line !== 'pendente').map(a => ({code:a.code,line:a.line}));
    if (!items.length) return;
    $('confirmSuggestions').disabled = true;
    try { for (let i=0;i<items.length;i+=500) await saveMapping(items.slice(i,i+500)); toast('Sugestões exibidas confirmadas. Contas sem categoria continuam pendentes.'); }
    catch(x) { renderMap(); toast(x.message,true); }
  };
  $('btnMap').onclick = () => { $('mapQ').value = ''; renderMap(); $('dlgMap').showModal(); };
  $('mapQ').oninput = renderMap;

  /* ---------- balancetes ---------- */
  async function renderBalList() {
    try {
      const r = await api(A() + '/reports');
      $('balList').innerHTML = r.balancetes.length ? r.balancetes.map(b => `<li><div><b>${esc(b.start)} a ${esc(b.end)} · ${esc(b.label)}</b>${b.id === S.base ? '<span class="inuse">na tela</span>' : ''}<br><span>${esc(String(b.filename || '').replace(/^[0-9a-f]{8}-/, ''))} · ${esc(b.count)} contas · importado em ${esc(String(b.saved_at || '').slice(0, 10).split('-').reverse().join('/'))}</span></div><button type="button" class="btn danger small" data-id="${esc(b.id)}">Excluir</button></li>`).join('') : '<li class="rep-empty">Nenhum Balancete importado.</li>';
      $('balList').querySelectorAll('[data-id]').forEach(btn => btn.onclick = async () => {
        if (btn.dataset.armed !== '1') { btn.dataset.armed = '1'; btn.textContent = 'Confirmar exclusão'; setTimeout(() => { btn.dataset.armed = ''; btn.textContent = 'Excluir'; }, 4000); return; }
        try { await api(A() + '/reports/balancete/' + enc(btn.dataset.id), { method: 'DELETE' }); if (btn.dataset.id === S.base) S.base = ''; if (btn.dataset.id === S.comp) S.comp = ''; toast('Balancete excluído.'); await renderBalList(); await load(); }
        catch (x) { toast(x.message, true); }
      });
    } catch (x) { $('balList').innerHTML = `<li class="rep-empty">${esc(x.message)}</li>`; }
  }
  function openBal() { $('balStatus').textContent = ''; $('balStatus').className = ''; $('dlgBal').showModal(); renderBalList(); }
  $('btnBal').onclick = openBal;
  function soulConfirmar(meta, expected) {
    return new Promise(resolve => {
      const dialog = $('dlgSoulMV');
      $('soulResumo').textContent = `No PDF: ${meta.company_detected || 'não identificado'}\nNo cadastro: ${expected.name} · CNPJ ${expected.cnpj}\nOrigem: ${meta.source_system} · Plano ${meta.source_plan || 'não informado'}\nPeríodo: ${meta.start} a ${meta.end} · Escopo: ${meta.scope}\nContas: ${meta.count} (analíticas: ${meta.analytic})\nResultado do relatório: R$ ${meta.result_report}\nDébitos totais: R$ ${meta.groups_debit} · Créditos totais: R$ ${meta.groups_credit}`;
      $('soulAviso').textContent = (meta.warnings || []).join('\n');
      $('soulCnpj').value = '';
      $('soulEscopo').checked = false;
      let settled = false;
      const finish = value => { if (settled) return; settled = true; dialog.close(); resolve(value); };
      const done = e => { e.preventDefault(); const c = $('soulCnpj').value.replace(/\D/g, '');
        if (c !== String(expected.cnpj).replace(/\D/g,'')) { $('soulAviso').textContent = 'O CNPJ digitado não corresponde à empresa cadastrada. Verifique antes de importar.'; return; }
        if (!$('soulEscopo').checked) { $('soulAviso').textContent = 'Confirme expressamente a empresa e a origem consolidada.'; return; }
        finish(c);
      };
      const cancel = () => finish(null);
      $('soulSalvar').onclick = done;
      $('soulCancelar').onclick = cancel;
      dialog.oncancel = e => { e.preventDefault(); cancel(); };
      dialog.showModal();
    });
  }
  async function upload(file) {
    const em = $('balStatus'); em.className = ''; em.textContent = `Lendo "${file.name}"…`;
    try {
      const endpoint = '/api/v5/company/' + enc(S.cid) + '/audit';
      const preview = new FormData(); preview.append('file',file); preview.append('action','preview');
      // Domínio conserva o comportamento anterior; SoulMV exige prévia e confirmação.
      let r = await api(endpoint, {method:'POST',body:preview});
      if (r.preview && r.metadata && r.metadata.source_system === 'SOULMV') {
        const cnpj = await soulConfirmar(r.metadata, r.company);
        if (!cnpj) { em.textContent = 'Importação cancelada. Nada foi salvo.'; return; }
        em.textContent = 'Salvando Balancete SOULMV confirmado…';
        const form = new FormData(); form.append('file',file); form.append('confirmed_hash',r.sha256);
        form.append('confirmed_cnpj',cnpj); form.append('confirm_scope','true');
        r = await api(endpoint,{method:'POST',body:form});
      }
      const m = r.metadata || {};
      em.textContent = `${r.duplicate ? 'Já importado' : 'Importado'}: ${m.start} a ${m.end}, ${m.count} contas${m.source_system === 'SOULMV' ? ' · SOULMV' : ''}.`;
      S.base = ''; S.comp = ''; await renderBalList(); await load();
    } catch (x) { em.className = 'err'; em.textContent = x.message; }
  }
  $('balFile').onchange = e => { const f = e.target.files[0]; e.target.value = ''; if (f) upload(f); };
  const dz = $('balDrop');
  dz.addEventListener('dragover', e => { e.preventDefault(); dz.classList.add('over'); });
  dz.addEventListener('dragleave', () => dz.classList.remove('over'));
  dz.addEventListener('drop', e => { e.preventDefault(); dz.classList.remove('over'); if (e.dataTransfer.files[0]) upload(e.dataTransfer.files[0]); });
  $('btnPrint').onclick = () => { if (S.doc === 'bp' && S.bp) { window.print(); return; } if (S.d && S.d.statement && S.d.complete) window.print(); else toast(S.d && S.d.statement ? 'Revise os avisos da DRE e as classificações pendentes antes de emitir.' : 'Importe um Balancete primeiro.', true); };
  $('btnXlsx').addEventListener('click', () => { const h = $('btnXlsx').dataset.href; if (h) location.href = h; });

  boot().catch(e => showEmpty('O Saldovera não respondeu', esc(e.message)));
})();
