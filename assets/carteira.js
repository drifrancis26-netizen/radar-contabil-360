/* Saldovera — Carteira da equipe (v3.0.106). O controle estratégico de carteira que a líder fazia na planilha:
   cada empresa, cada mês, a situação de cada rotina (fechamento, bancos, fiscal, folha, EFD-Reinf, receita financeira).
   Painel (o que está atrasado e quem está com o quê), Rotinas (a grade da planilha, com lote), Empresas (cadastro) e
   Ajustes (rotinas, situações, prazos e equipe). Toda mudança fica com nome e hora; nada é marcado sozinho. */
(function () {
  'use strict';
  const $ = id => document.getElementById(id), enc = encodeURIComponent;
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const MES = ['jan', 'fev', 'mar', 'abr', 'mai', 'jun', 'jul', 'ago', 'set', 'out', 'nov', 'dez'];
  const API = '/api/v31/carteira';
  const TOM = { ok: 'Concluído', and: 'Em andamento', pend: 'Pendente', cli: 'Aguardando cliente', erro: 'Erro / problema', na: 'Não se aplica' };
  const NA = 'NÃO SE APLICA';
  const S = { ano: new Date().getFullYear(), v: 'painel', d: null, rot: '', sel: new Set(), mesRef: '', abertos: new Set(), csrf: '' };
  const plur = (n, s, p) => `${Number(n).toLocaleString('pt-BR')} ${n === 1 ? s : p}`;
  const pct = (a, b) => b ? Math.round(a / b * 100) : 0;
  const dataBr = t => { const d = new Date(t); return isNaN(d) ? '' : d.toLocaleString('pt-BR', { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' }); };
  const fmtDoc = d => d.length === 14 ? d.replace(/^(\d{2})(\d{3})(\d{3})(\d{4})(\d{2})$/, '$1.$2.$3/$4-$5') : d.length === 11 ? d.replace(/^(\d{3})(\d{3})(\d{3})(\d{2})$/, '$1.$2.$3-$4') : d;
  const cap = s => String(s || '').toLowerCase().replace(/(^|\s|\/|-)(\p{L})/gu, (m, a, b) => a + b.toUpperCase());
  const toast = (m, e) => { if (window.SVToast) { window.SVToast(m, e ? 'erro' : 'ok'); return; } const t = $('toast'); if (!t) return; t.textContent = m; t.className = 'toast' + (e ? ' err' : ''); t.setAttribute('role', e ? 'alert' : 'status'); t.hidden = false; t.onclick = () => { t.hidden = true; }; };
  let desfazTrap = null;

  async function api(path, opts = {}) {
    const headers = { ...(opts.headers || {}) };
    if (opts.method && opts.method !== 'GET') headers['x-dmf-csrf'] = S.csrf;
    if (opts.json !== undefined) { headers['content-type'] = 'application/json'; opts = { ...opts, body: JSON.stringify(opts.json) }; }
    const r = await fetch(path, { credentials: 'same-origin', cache: 'no-store', ...opts, headers });
    if ((r.status === 401 || r.status === 403) && !opts._rep) {
      try { S.csrf = (await fetch('/api/bootstrap', { credentials: 'same-origin', cache: 'no-store' }).then(x => x.json())).csrf; } catch (_) {}
      return api(path, { ...opts, _rep: true });
    }
    const b = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(typeof b.detail === 'string' ? b.detail : 'Não foi possível concluir a operação');
    return b;
  }

  /* ---------- regras ---------- */
  const OBS = () => S.d.config.obrigacoes;
  const obDe = k => OBS().find(o => o.k === k);
  const comps = ob => ob.meses.map(m => `${S.ano}-${String(m).padStart(2, '0')}`);
  const up = s => String(s || '').trim().toUpperCase();
  function aplica(ob, e) {
    if (!e.ativa) return false;
    if (e.so && e.so.length && !e.so.includes(ob.k)) return false;
    if (ob.mf === 'matriz' && up(e.mf) === 'FILIAL') return false;
    return !(ob.regimes || []).length || ob.regimes.map(up).includes(up(e.regime));
  }
  const cel = (e, k, c) => ((S.d.status[e.id] || {})[k] || {})[c];
  const tomDe = (ob, v) => v === NA ? 'na' : ((ob.status.find(s => s.v === v) || {}).t || 'pend');
  const feito = t => t === 'ok' || t === 'na';
  const prazoDe = (ob, c) => { if (!ob.prazo) return null; const [y, m] = c.split('-').map(Number); const p = new Date(y, m, Math.min(ob.prazo, new Date(y, m + 1, 0).getDate())); return p.toISOString().slice(0, 10); };
  const hoje = () => S.d.hoje;
  /* situação de uma célula: {tom, v, atraso, aberto(=ainda não chegou a hora)} */
  const autoDe = (e, k, c) => (((S.d.auto || {})[e.id] || {})[k] || {})[c];
  function sit(ob, e, c) {
    const x = cel(e, ob.k, c), au = autoDe(e, ob.k, c), usaAuto = !x && au && au.modo === 'automatico';
    const v = x ? x[0] : usaAuto ? au.v : '', t = v ? tomDe(ob, v) : '';
    const pz = prazoDe(ob, c), fimMes = c + '-31';
    const vencida = pz ? pz < hoje() : fimMes < hoje().slice(0, 7) + '-01';
    const conta = c >= (S.d.config.inicio || '0000-00');
    return { v, t, x, au, auto: usaAuto, atraso: conta && !feito(t) && vencida && c <= hoje().slice(0, 7), futuro: c > hoje().slice(0, 7), pz, antes: !conta };
  }
  function mesRefPadrao() { const h = hoje(); let y = +h.slice(0, 4), m = +h.slice(5, 7) - 1; if (!m) { y--; m = 12; } return y === S.ano ? `${y}-${String(m).padStart(2, '0')}` : `${S.ano}-12`; }

  /* ---------- filtros ---------- */
  function filtradas() {
    const q = $('fQ').value.trim().toLowerCase(), r = $('fResp').value, g = $('fGrupo').value, rg = $('fRegime').value, at = $('fAtiva').value, pend = $('fPend').checked;
    const dig = q.replace(/\D/g, '');
    return S.d.empresas.filter(e => (!r || e.responsavel === r) && (!g || e.grupo === g) && (!rg || e.regime === rg) && (at === '' || String(+e.ativa) === at)
      && (!q || `${e.nome} ${e.grupo} ${e.cod}`.toLowerCase().includes(q) || (dig.length >= 3 && e.doc.includes(dig)))
      && (!pend || OBS().some(ob => aplica(ob, e) && comps(ob).some(c => c <= hoje().slice(0, 7) && sit(ob, e, c).atraso))));
  }
  function opcoesFiltros() {
    const ls = (k, extra = []) => [...new Set([...S.d.empresas.map(e => e[k]).filter(Boolean), ...extra])].sort();
    const fill = (id, vals, rot) => { const s = $(id), atual = s.value; s.innerHTML = `<option value="">${rot}</option>` + vals.map(v => `<option value="${esc(v)}">${esc(cap(v))}</option>`).join(''); s.value = vals.includes(atual) ? atual : ''; };
    fill('fResp', ls('responsavel', S.d.config.equipe.map(p => p.nome)), 'Toda a equipe');
    fill('fGrupo', ls('grupo'), 'Todos os grupos');
    fill('fRegime', ls('regime'), 'Todos os regimes');
    $('fLimpar').hidden = !($('fQ').value || $('fResp').value || $('fGrupo').value || $('fRegime').value || $('fAtiva').value !== '1' || $('fPend').checked);
  }

  /* ---------- Painel ---------- */
  function painel() {
    const es = filtradas(), ref = S.mesRef, refTxt = `${MES[+ref.slice(5) - 1]}/${ref.slice(2, 4)}`;
    if (!S.d.empresas.length) return vazio();
    // números do mês de referência (só rotinas que valem nesse mês)
    let tot = 0, ok = 0, atr = 0, err = 0, cli = 0;
    const porResp = {}, porRot = {};
    for (const e of es) for (const ob of OBS()) {
      if (!aplica(ob, e)) continue;
      for (const c of comps(ob)) {
        const s = sit(ob, e, c);
        if (c === ref) { tot++; if (feito(s.t)) ok++; if (s.t === 'erro') err++; if (s.t === 'cli') cli++;
          const r = porResp[e.responsavel || '(sem responsável)'] = porResp[e.responsavel || '(sem responsável)'] || { tot: 0, ok: 0, atr: 0, emp: new Set() };
          r.tot++; if (feito(s.t)) r.ok++; r.emp.add(e.id);
          const o = porRot[ob.k] = porRot[ob.k] || { tot: 0, ok: 0 }; o.tot++; if (feito(s.t)) o.ok++; }
        if (s.atraso) { atr++; const r = porResp[e.responsavel || '(sem responsável)'] = porResp[e.responsavel || '(sem responsável)'] || { tot: 0, ok: 0, atr: 0, emp: new Set() }; r.atr++; }
      }
    }
    const ativas = es.filter(e => e.ativa).length;
    const kp = (t, v, s, cls) => `<article class="cw-kpi${cls ? ' ' + cls : ''}"><small>${t}</small><b class="num">${v}</b><span>${s}</span></article>`;
    // heatmap rotina × mês
    const heat = `<section class="cw-card wide"><header><div><h3>Andamento do ano</h3><small>% concluído de cada rotina, mês a mês (empresas filtradas) · clique para abrir a grade</small></div></header>
      <div class="cw-scroll" tabindex="0" role="region" aria-label="Andamento do ano — role para o lado para ver todos os meses"><table class="cw-heat"><thead><tr><th>Rotina</th>${MES.map((m, i) => `<th class="${`${S.ano}-${String(i + 1).padStart(2, '0')}` === ref ? 'ref' : ''}">${m}</th>`).join('')}</tr></thead><tbody>
      ${OBS().map(ob => `<tr><th><button type="button" class="btn link" data-rot="${ob.k}">${esc(ob.nome)}</button><small class="muted"> ${ob.per}${ob.prazo ? ` · prazo dia ${ob.prazo}` : ''}</small></th>${MES.map((_, i) => {
        const c = `${S.ano}-${String(i + 1).padStart(2, '0')}`; if (!ob.meses.includes(i + 1)) return '<td class="fora" aria-label="não se aplica neste mês"></td>';
        let t = 0, f = 0, a = 0; for (const e of es) if (aplica(ob, e)) { const s = sit(ob, e, c); t++; if (feito(s.t)) f++; if (s.atraso) a++; }
        const p = pct(f, t), fut = c > hoje().slice(0, 7);
        return `<td data-rot="${ob.k}" data-comp="${c}" class="h ${fut ? 'fut' : ''}" style="--p:${t ? p : 0}" title="${esc(ob.nome)} · ${MES[i]}: ${f} de ${t} concluídas${a ? ` · ${a} atrasadas` : ''}"><span>${t ? p + '%' : '—'}</span>${a ? `<i>${a}</i>` : ''}</td>`; }).join('')}</tr>`).join('')}
      </tbody></table></div></section>`;
    // equipe
    const pessoas = Object.entries(porResp).sort((a, b) => b[1].atr - a[1].atr || a[0].localeCompare(b[0]));
    const equipe = `<section class="cw-card"><header><div><h3>Equipe</h3><small>${refTxt}: concluído de cada pessoa · atrasos no ano</small></div></header>
      <ul class="cw-pes">${pessoas.map(([n, r]) => `<li data-resp="${esc(n)}" tabindex="0"><span class="cw-av" aria-hidden="true">${esc(n.slice(0, 1))}</span><span class="cw-pn"><b>${esc(cap(n))}</b><small>${plur(r.emp.size, 'empresa', 'empresas')} em ${refTxt}${(S.d.config.equipe.find(p => p.nome === n) || {}).papel ? ' · ' + esc(S.d.config.equipe.find(p => p.nome === n).papel) : ''}</small></span>
        <span class="cw-bar" title="${r.ok} de ${r.tot}"><i style="width:${pct(r.ok, r.tot)}%"></i></span><b class="num">${pct(r.ok, r.tot)}%</b>${r.atr ? `<span class="cw-tag erro">${r.atr} atrasadas</span>` : '<span class="cw-tag ok">em dia</span>'}</li>`).join('')}</ul></section>`;
    // atenção
    const lista = [];
    for (const e of es) for (const ob of OBS()) if (aplica(ob, e)) for (const c of comps(ob)) { const s = sit(ob, e, c); if (s.atraso || s.t === 'erro') lista.push({ e, ob, c, s }); }
    lista.sort((a, b) => (b.s.t === 'erro') - (a.s.t === 'erro') || (a.c < b.c ? -1 : 1));
    const LIM = 40;
    const atencao = `<section class="cw-card"><header><div><h3>Precisa de atenção</h3><small>erros e rotinas passadas do prazo · mais antigas primeiro</small></div>${lista.length ? `<button type="button" class="btn link" id="vPend">Ver na grade →</button>` : ''}</header>
      ${lista.length ? `<ul class="cw-at">${lista.slice(0, LIM).map(x => `<li data-cel="${x.e.id}|${x.ob.k}|${x.c}" tabindex="0"><span class="cw-pill t-${x.s.t || 'vazio'}">${esc(x.s.v || 'sem registro')}</span><span><b>${esc(x.e.nome)}</b><small>${esc(x.ob.nome)} · ${MES[+x.c.slice(5) - 1]}/${x.c.slice(2, 4)} · ${esc(cap(x.e.responsavel))}${x.s.pz ? ` · prazo ${x.s.pz.slice(8)}/${x.s.pz.slice(5, 7)}` : ''}</small></span></li>`).join('')}</ul>${lista.length > LIM ? `<p class="muted small">e mais ${lista.length - LIM}. Use "Só com pendência" para ver todas.</p>` : ''}`
        : '<p class="cw-vaz">Nenhuma rotina atrasada ou com erro. ✓</p>'}</section>`;
    // sugestões do Saldovera
    const sugs = sugestoes(es);
    let nAuto = 0; for (const e of es) for (const ob of OBS()) if (aplica(ob, e)) for (const c of comps(ob)) { const s = sit(ob, e, c); if (s.auto && feito(s.t)) nAuto++; }
    const semCad = es.filter(e => e.ativa && !S.d.vinculos[e.id]).length;
    const sv = (sugs.length ? `<section class="cw-card wide cw-sv"><header><div><h3>O Saldovera sugere concluir</h3><small>${plur(sugs.length, 'célula atende', 'células atendem')} aos critérios automáticos (rotinas em modo sugestão). Confira e confirme.</small></div><button type="button" class="btn primary small" id="aplSv">Confirmar ${plur(sugs.length, 'sugestão', 'sugestões')}</button></header>
      <p class="small muted">${sugs.slice(0, 12).map(s => `${esc(s.e.nome)} · ${esc(s.ob.nome)} (${MES[+s.c.slice(5) - 1]})`).join(' · ')}${sugs.length > 12 ? ' …' : ''}</p></section>` : '')
      + `<p class="cw-elo small"><b>${plur(Object.keys(S.d.vinculos).length, 'empresa ligada', 'empresas ligadas')} ao Saldovera</b> (mesmo CNPJ): bancos e fechamento delas se marcam sozinhos${nAuto ? ` (${plur(nAuto, 'rotina concluída', 'rotinas concluídas')} pelo Saldovera)` : ''}. ${semCad ? `${plur(semCad, 'empresa ativa ainda não está cadastrada', 'empresas ativas ainda não estão cadastradas')} — cadastre pela aba Empresas.` : ''}</p>`;
    return `<div class="cw-barra"><label>Mês de referência <select id="mRef">${MES.map((m, i) => { const c = `${S.ano}-${String(i + 1).padStart(2, '0')}`; return `<option value="${c}"${c === ref ? ' selected' : ''}>${m}/${String(S.ano).slice(2)}</option>`; }).join('')}</select></label><span class="muted small">Concluído = situação marcada como concluída (ou "não se aplica"). Atraso = passou o prazo da rotina e não está concluída.</span></div>
      <div class="cw-kpis">${kp('Empresas ativas', ativas.toLocaleString('pt-BR'), `${plur(es.length - ativas, 'fora da carteira', 'fora da carteira')} no filtro`)}
        ${kp(`Concluído em ${refTxt}`, pct(ok, tot) + '%', `${ok.toLocaleString('pt-BR')} de ${plur(tot, 'rotina', 'rotinas')}`, pct(ok, tot) >= 90 ? 'bom' : '')}
        ${kp('Atrasadas no ano', atr.toLocaleString('pt-BR'), 'passaram do prazo sem concluir', atr ? 'ruim' : 'bom')}
        ${kp(`Com erro em ${refTxt}`, err.toLocaleString('pt-BR'), cli ? `${plur(cli, 'aguardando cliente', 'aguardando cliente')}` : 'nenhuma aguardando cliente', err ? 'ruim' : '')}</div>
      ${sv}<div class="cw-grid">${heat}${equipe}${atencao}</div>`;
  }
  function sugestoes(es) {        // modo "sugestão": o Saldovera indica, a pessoa confirma em lote
    const out = [];
    for (const ob of OBS()) { if (!ob.auto || ob.auto.modo !== 'sugestao') continue;
      for (const e of es) { if (!aplica(ob, e)) continue;
        for (const [c, a] of Object.entries(((S.d.auto || {})[e.id] || {})[ob.k] || {})) if (a.feito && !cel(e, ob.k, c)) out.push({ e, ob, c, v: a.v }); } }
    return out;
  }
  const vazio = () => `<div class="cw-vazio"><h2>Monte a carteira da equipe</h2><p>Importe a planilha <b>Controle de carteira</b> (aba GERAL com o cadastro e uma aba por rotina, com os meses nas colunas) ou cadastre as empresas uma a uma. Quem estava como <b>${esc(Object.keys(S.d.config.substituir || {}).join(', ') || '—')}</b> na planilha entra como <b>${esc(Object.values(S.d.config.substituir || {}).join(', ') || '—')}</b>.</p>
    <p><label class="btn primary cw-up">Importar planilha<input type="file" id="fPlan2" accept=".xlsx" hidden></label> <button type="button" class="btn ghost" data-nova>Cadastrar empresa</button></p></div>`;

  /* ---------- Rotinas (a grade) ---------- */
  function rotinas() {
    if (!S.d.empresas.length) return vazio();
    const ob = obDe(S.rot) || OBS()[0]; S.rot = ob.k;
    const es = filtradas().filter(e => aplica(ob, e) || !e.ativa && $('fAtiva').value !== '1');
    const cs = comps(ob);
    const grupos = new Map(); for (const e of es) { const g = e.grupo || 'SEM GRUPO'; if (!grupos.has(g)) grupos.set(g, []); grupos.get(g).push(e); }
    const tabs = `<div class="cw-rots" role="tablist">${OBS().map(o => { let t = 0, f = 0; for (const e of filtradas()) if (aplica(o, e)) { const s = sit(o, e, S.mesRef); if (o.meses.includes(+S.mesRef.slice(5))) { t++; if (feito(s.t)) f++; } }
      return `<button type="button" role="tab" data-rot="${o.k}" aria-selected="${o.k === ob.k}">${esc(o.nome)}${t ? `<small>${pct(f, t)}%</small>` : ''}</button>`; }).join('')}</div>`;
    const legenda = `<div class="cw-leg">${ob.status.map(s => `<span class="cw-pill t-${s.t}">${esc(s.v)}</span>`).join('')}<span class="cw-pill t-na">${NA}</span><span class="cw-pill t-vazio">sem registro</span><span class="muted small">· ${ob.per}${ob.prazo ? `, prazo dia ${ob.prazo} do mês seguinte` : ''}${ob.regimes.length ? ` · só ${ob.regimes.map(cap).join(', ')}` : ''}${ob.mf === 'matriz' ? ' · só matriz' : ''}</span><span class="cw-leg-txt"><b>!</b> atrasada</span><span class="cw-leg-txt"><b>auto</b> marcado pelo Saldovera</span><span class="cw-leg-txt"><b>obs</b> tem observação</span><span class="cw-leg-txt"><b>sug</b> sugestão do Saldovera</span><span class="cw-leg-txt"><b>RF</b> receita financeira</span></div>`;
    const cab = `<tr><th class="ck"><input type="checkbox" id="selAll" aria-label="Selecionar todas"></th><th class="emp">Empresa</th>${cs.map(c => `<th class="m${c === S.mesRef ? ' ref' : ''}" data-mcol="${c}" title="Selecionar o mês para ação em lote">${MES[+c.slice(5) - 1]}</th>`).join('')}<th class="pg">Ano</th></tr>`;
    const linhas = [...grupos].map(([g, xs]) => {
      let t = 0, f = 0; for (const e of xs) for (const c of cs) if (c <= hoje().slice(0, 7)) { t++; if (feito(sit(ob, e, c).t)) f++; }
      const fechado = S.abertos.has('-' + g);
      return `<tr class="grp" data-g="${esc(g)}"><th colspan="${cs.length + 3}"><button type="button" class="cw-gt" aria-expanded="${!fechado}">${fechado ? '▸' : '▾'} ${esc(cap(g))}</button><small>${plur(xs.length, 'empresa', 'empresas')} · ${pct(f, t)}% concluído até hoje</small></th></tr>` + (fechado ? '' : xs.map(e => {
        let t2 = 0, f2 = 0;
        const tds = cs.map(c => { const s = sit(ob, e, c); if (!aplica(ob, e)) return '<td class="c fora"></td>'; if (c <= hoje().slice(0, 7)) { t2++; if (feito(s.t)) f2++; }
          const sug = !s.x && s.au && s.au.modo === 'sugestao', rf = ob.rf && ((S.d.rf[e.id] || {})[c]);
          const dica = `${s.v || 'sem registro'}${s.auto ? ' · automático pelo Saldovera' : ''}${s.x ? ` · ${s.x[2]} em ${dataBr(s.x[3])}` : ''}${s.x && s.x[1] ? ` · ${s.x[1]}` : ''}${s.atraso ? ' · ATRASADA' : ''}${sug ? ` · o Saldovera sugere ${s.au.v}` : ''}${rf ? ` · ${rf.n} aplicações informadas` : ''}`;
          return `<td class="c" data-cel="${e.id}|${ob.k}|${c}"><button type="button" class="cw-cel t-${s.t || 'vazio'}${s.atraso ? ' atraso' : ''}${s.futuro ? ' fut' : ''}${s.auto ? ' auto' : ''}${s.antes && !s.v ? ' antes' : ''}" title="${esc(dica)}" aria-label="${esc(dica)}">${esc(curto(s.v))}${s.atraso ? '<i class="cw-atr" aria-hidden="true">!</i>' : ''}${s.auto ? '<i class="cw-a" aria-hidden="true">auto</i>' : ''}${s.x && s.x[1] ? '<i class="cw-ob" aria-hidden="true">obs</i>' : ''}${sug ? '<i class="cw-sd" aria-hidden="true">sug</i>' : ''}${rf && !s.v ? '<i class="cw-sd rf" aria-hidden="true">RF</i>' : ''}</button></td>`; }).join('');
        return `<tr data-e="${e.id}"${e.ativa ? '' : ' class="inativa"'}><td class="ck"><input type="checkbox" data-sel="${e.id}"${S.sel.has(e.id) ? ' checked' : ''} aria-label="Selecionar ${esc(e.nome)}"></td>
          <td class="emp"><button type="button" class="cw-en" data-abre="${e.id}">${esc(e.nome)}</button>${elo(e)}<small>${e.cod ? `cód. ${esc(e.cod)} · ` : ''}${esc(cap(e.mf))} · ${esc(cap(e.responsavel))} · ${esc(cap(e.regime))}${e.ativa ? '' : ' · <b>fora da carteira</b>'}</small></td>${tds}<td class="pg"><span class="cw-bar sm"><i style="width:${pct(f2, t2)}%"></i></span></td></tr>`;
      }).join(''));
    }).join('');
    return `${tabs}${legenda}${es.length ? `<div class="cw-scroll cw-grade" tabindex="0" role="region" aria-label="Grade de rotinas — role para o lado para ver todos os meses"><table class="cw-t"><thead>${cab}</thead><tbody>${linhas}</tbody></table></div>
      <p class="muted small cw-info">Clique numa célula para marcar a situação (atalhos no balão: 1, 2, 3…); a marcação manual sempre vale sobre a automática. “auto” no canto da célula = marcado pelo Saldovera (empresa cadastrada lá); “sug” = sugestão do Saldovera; “RF” = receita financeira já preenchida; “obs” = tem observação; “!” em vermelho = atrasada. Selecione empresas e um mês para marcar em lote.</p>`
      : '<p class="cw-vaz">Nenhuma empresa desta rotina no filtro.</p>'}`;
  }
  function elo(e, grande) {     // ligação com o Saldovera (mesmo CNPJ)
    const v = S.d.vinculos[e.id];
    if (v) return v.acesso ? `<a class="cw-elo-t ok" href="/empresa?c=${enc(v.cid)}" title="Abrir ${esc(v.nome)} no Saldovera">${v.pela_matriz ? 'matriz no Saldovera ↗' : 'Saldovera ↗'}</a>` : `<span class="cw-elo-t" title="Cadastrada no Saldovera, mas não liberada para o seu usuário">no Saldovera · sem acesso</span>`;
    if (e.doc.length === 14) return `<button type="button" class="cw-elo-t falta" data-cad="${e.id}" title="Cadastrar esta empresa no Saldovera">${grande ? 'Falta cadastrar · cadastrar agora' : 'falta cadastrar'}</button>`;
    return grande ? '<span class="cw-elo-t">CPF: sem cadastro no Saldovera</span>' : '';
  }
  async function cadastrar(id) {
    const e = S.d.empresas.find(x => x.id === id); if (!e) return;
    const reg = /REAL/.test(e.regime) ? 'Lucro Real' : /PRESUM/.test(e.regime) ? 'Lucro Presumido' : /SIMPLES/.test(e.regime) ? 'Simples Nacional' : 'Outro / confirmar';
    if (!(await SVConfirma(`Cadastrar ${e.nome} (CNPJ ${fmtDoc(e.doc)}) no Saldovera, ${reg}${e.cod && /^\d+$/.test(e.cod) ? `, código contábil ${e.cod}` : ''}?`))) return;
    try { await api('/api/v4/company/upsert', { method: 'POST', json: { company_id: 'company_' + e.doc, cnpj: e.doc, name: e.nome, tax_regime: reg, dominio_company_code: /^\d+$/.test(e.cod) ? e.cod : '' } });
      toast('Empresa cadastrada no Saldovera.'); await carregar(); } catch (x) { toast(x.message, true); }
  }
  const curto = v => !v ? '' : v === NA ? 'N/A' : v.length > 11 ? v.split(' ').map(w => w[0]).join('').slice(0, 4) : v;

  /* ---------- Empresas ---------- */
  function empresas() {
    if (!S.d.empresas.length) return vazio();
    const es = filtradas();
    return `<div class="cw-barra"><span class="muted small">${plur(es.length, 'empresa', 'empresas')} · clique para editar · selecione para trocar o responsável de várias</span></div>
      <div class="cw-scroll cw-emps" tabindex="0" role="region" aria-label="Empresas — role para o lado para ver todas as colunas"><table class="cw-t"><thead><tr><th class="ck"><input type="checkbox" id="selAllE" aria-label="Selecionar todas"></th><th>Empresa</th><th>CNPJ / CPF</th><th>Cód.</th><th>Grupo</th><th>Matriz/Filial</th><th>Responsável</th><th>Regime</th><th>Movimento</th><th>Rotinas</th><th>Saldovera</th></tr></thead><tbody>
      ${es.map(e => { const n = OBS().filter(o => aplica(o, e)).length;
        return `<tr data-abre="${e.id}" tabindex="0"${e.ativa ? '' : ' class="inativa"'}><td class="ck"><input type="checkbox" data-sel="${e.id}"${S.sel.has(e.id) ? ' checked' : ''} aria-label="Selecionar ${esc(e.nome)}"></td><th>${esc(e.nome)}${e.obs ? `<small>${esc(e.obs)}</small>` : ''}</th><td class="num">${esc(fmtDoc(e.doc))}</td><td class="num">${esc(e.cod)}</td><td>${esc(cap(e.grupo))}</td><td>${esc(e.mf)}</td><td>${esc(cap(e.responsavel))}</td><td>${esc(cap(e.regime))}</td><td>${esc(cap(e.situacao))}</td><td class="num">${e.ativa ? n : '—'}</td><td>${elo(e)}</td></tr>`; }).join('')}
      </tbody></table></div>`;
  }
  function gaveta(id) {
    const e = id ? S.d.empresas.find(x => x.id === id) : { id: '', doc: '', cod: '', responsavel: '', grupo: '', nome: '', mf: 'Matriz', situacao: 'COM MOVIMENTO', regime: '', obs: '', ativa: true, so: [] };
    const dl = (k, vals) => `<datalist id="dl${k}">${[...new Set(vals.filter(Boolean))].sort().map(v => `<option value="${esc(v)}">`).join('')}</datalist>`;
    const regs = ['SIMPLES NACIONAL', 'LUCRO PRESUMIDO', 'LUCRO REAL', 'PRODUTOR RURAL', 'MEI', 'IMUNE/ISENTA', ...S.d.empresas.map(x => x.regime)];
    $('dw').innerHTML = `<form id="fEmp"><header><h2>${id ? esc(e.nome) : 'Nova empresa'}${id ? ` <span class="cw-dwelo">${elo(e, true)}</span>` : ''}</h2><button type="button" class="icon-btn" data-fecha aria-label="Fechar">×</button></header>
      <div class="cw-form">
        <label class="w2">Razão social<input name="nome" required maxlength="160" value="${esc(e.nome)}"></label>
        <label>CNPJ / CPF<input name="doc" inputmode="numeric" value="${esc(fmtDoc(e.doc))}"></label>
        <label>Código contábil<input name="cod" value="${esc(e.cod)}"></label>
        <label>Grupo<input name="grupo" list="dlg" value="${esc(e.grupo)}"></label>
        <label>Matriz/Filial<select name="mf"><option${e.mf === 'Matriz' ? ' selected' : ''}>Matriz</option><option${e.mf === 'Filial' ? ' selected' : ''}>Filial</option></select></label>
        <label>Responsável<select name="responsavel">${[...new Set([...S.d.config.equipe.map(p => p.nome), e.responsavel].filter(Boolean))].map(n => `<option value="${esc(n)}"${n === e.responsavel ? ' selected' : ''}>${esc(cap(n))}</option>`).join('')}</select></label>
        <label>Regime<input name="regime" list="dlr" value="${esc(e.regime)}"></label>
        <label>Movimento<input name="situacao" list="dls" value="${esc(e.situacao)}"></label>
        <label class="ck w2"><input type="checkbox" name="ativa"${e.ativa ? ' checked' : ''}> Ativa na carteira (desmarque para baixada, inapta ou ex-cliente: sai das rotinas e dos números)</label>
        <label class="w2">Observações<textarea name="obs" rows="2" maxlength="500">${esc(e.obs)}</textarea></label>
        <fieldset class="w2"><legend>Rotinas desta empresa</legend><p class="muted small">Sem nada marcado, valem as regras de cada rotina (regime e matriz/filial). Marque para limitar a empresa a estas rotinas (ex.: empresa sem empregados fora da Folha).</p>
          ${OBS().map(o => `<label class="ck"><input type="checkbox" name="so" value="${o.k}"${(e.so || []).includes(o.k) ? ' checked' : ''}> ${esc(o.nome)}</label>`).join('')}</fieldset>
      </div>${dl('g', S.d.empresas.map(x => x.grupo))}${dl('r', regs)}${dl('s', ['COM MOVIMENTO', 'SEM MOVIMENTO', 'DCTFWEB SEM MOVIMENTO', 'ATIVA', 'BAIXADA', 'INAPTA', ...S.d.empresas.map(x => x.situacao)])}
      ${id ? `<section class="cw-hist"><h3>Histórico</h3><div id="hist" class="small muted">carregando…</div></section>` : ''}
      <footer>${id ? '<button type="button" class="btn link danger" id="excl">Tirar da carteira</button>' : ''}<span class="esp"></span><button type="button" class="btn ghost" data-fecha>Cancelar</button><button class="btn primary">Salvar</button></footer></form>`;
    $('drawer').hidden = false; if (window.SVTrap) desfazTrap = window.SVTrap($('drawer'), fechaGaveta); $('fEmp').nome.focus();
    $('dw').querySelectorAll('[data-cad]').forEach(b => b.onclick = ev => { ev.preventDefault(); fechaGaveta(); cadastrar(b.dataset.cad); });
    $('dw').querySelectorAll('[data-fecha]').forEach(b => b.onclick = fechaGaveta); $('drawer').classList.remove('largo');
    $('fEmp').onsubmit = async ev => { ev.preventDefault(); const f = ev.target;
      const o = { id: e.id, nome: f.nome.value, doc: f.doc.value, cod: f.cod.value, grupo: f.grupo.value, mf: f.mf.value, responsavel: f.responsavel.value, regime: f.regime.value, situacao: f.situacao.value, ativa: f.ativa.checked, obs: f.obs.value, so: [...f.querySelectorAll('[name=so]:checked')].map(x => x.value) };
      try { await api(API + '/empresa', { method: 'POST', json: o }); fechaGaveta(); toast('Empresa salva.'); await carregar(); } catch (err) { toast(err.message, true); } };
    if ($('excl')) $('excl').onclick = async () => { if (!(await SVConfirma(`Tirar ${e.nome} da carteira? As situações marcadas saem; o histórico fica.`))) return; try { await api(API + '/empresa', { method: 'POST', json: { id: e.id, excluir: true } }); fechaGaveta(); await carregar(); } catch (err) { toast(err.message, true); } };
    if (id) api(API + '/trilha?emp=' + enc(id) + '&limite=60').then(r => { $('hist').innerHTML = r.trilha.length ? `<ul>${r.trilha.map(t => `<li><b>${dataBr(t.em)}</b> · ${esc(t.por)} · ${t.obrig ? `${esc((obDe(t.obrig) || {}).nome || t.obrig)} ${MES[+t.comp.slice(5) - 1]}/${t.comp.slice(2, 4)}: ${esc(t.de || 'sem registro')} → <b>${esc(t.para || 'sem registro')}</b>` : esc(t.para)}${t.obs ? ` <i>“${esc(t.obs)}”</i>` : ''}</li>`).join('')}</ul>` : 'Sem alterações ainda.'; }).catch(() => {});
  }

  /* ---------- Receita financeira: aplicações (rendimento e IRRF) do período, para o fiscal ---------- */
  const brl = v => Number(v || 0).toLocaleString('pt-BR', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  const num = t => { t = String(t || '').trim().replace(/R\$|\s/g, ''); if (t.includes(',')) t = t.replace(/\./g, '').replace(',', '.'); const n = Number(t); return isFinite(n) ? n : 0; };
  async function receita(e, ob, c) {
    let r; try { r = await api(`${API}/rf?emp=${enc(e.id)}&obrig=${enc(ob.k)}&comp=${c}`); } catch (x) { toast(x.message, true); return; }
    const nm = m => `${MES[+m.slice(5) - 1]}/${m.slice(0, 4)}`;
    const per = nm(r.meses[0]) + (r.meses.length > 1 ? ` a ${nm(r.meses[r.meses.length - 1])}` : '');
    const linhasDe = m => ((r.dados[m] || {}).linhas || []);
    const bancos = [...new Set(Object.values(r.dados).flatMap(d => d.linhas.map(l => l.banco)).concat(r.modelo.map(l => l.banco)).filter(Boolean))];
    const cnpjDe = {}; Object.values(r.dados).flatMap(d => d.linhas).concat(r.modelo).forEach(l => { if (l.banco && l.cnpj) cnpjDe[up(l.banco)] = l.cnpj; });   // banco → CNPJ já usado
    const cnpjOk = d => { d = d.replace(/\D/g, ''); if (d.length !== 14 || /^(\d)\1+$/.test(d)) return false;
      for (const n of [12, 13]) { let s = 0, p = n - 7; for (let i = 0; i < n; i++) { s += +d[i] * p; p = p === 2 ? 9 : p - 1; } const r = s % 11; if (+d[n] !== (r < 2 ? 0 : 11 - r)) return false; } return true; };
    const aplics = [...new Set(Object.values(r.dados).flatMap(d => d.linhas.map(l => l.aplicacao)).concat(r.modelo.map(l => l.aplicacao)).filter(Boolean))];
    const lin = l => `<tr><td><input data-f="banco" list="rfB" value="${esc(l.banco || '')}" placeholder="Banco" aria-label="Banco"></td><td><input data-f="cnpj" class="doc" inputmode="numeric" value="${esc(l.cnpj ? fmtDoc(l.cnpj) : '')}" placeholder="00.000.000/0000-00" aria-label="CNPJ da fonte pagadora" maxlength="18"></td><td><input data-f="aplicacao" list="rfA" value="${esc(l.aplicacao || '')}" placeholder="ex.: CDB DI, LCA, fundo" aria-label="Aplicação"></td>
      <td><input data-f="rendimento" class="v" inputmode="decimal" value="${l.rendimento ? brl(l.rendimento) : ''}" placeholder="0,00" aria-label="Rendimento bruto"></td><td><input data-f="irrf" class="v" inputmode="decimal" value="${l.irrf ? brl(l.irrf) : ''}" placeholder="0,00" aria-label="IRRF"></td>
      <td class="v num liq"></td><td><input data-f="obs" value="${esc(l.obs || '')}" aria-label="Observação"></td><td><button type="button" class="icon-btn" data-rm aria-label="Remover linha">×</button></td></tr>`;
    const bloco = m => { const ls = linhasDe(m), d = r.dados[m] || {};
      return `<section class="cw-rfm" data-m="${m}"><header><h3>${nm(m)}</h3><small class="muted">${d.em ? `salvo por ${esc(d.por)} em ${dataBr(d.em)}` : 'ainda não preenchido'}${d.enviado_em ? ` · enviado ao fiscal em ${dataBr(d.enviado_em)}` : ''}</small>
        ${!ls.length && r.modelo.length ? `<button type="button" class="btn link small" data-copia="${m}">Trazer as aplicações do mês anterior (${r.modelo.length})</button>` : ''}</header>
        <table class="cw-t cw-rft"><thead><tr><th>Banco</th><th title="CNPJ de quem pagou o rendimento e reteve o IRRF (banco, corretora ou administradora do fundo)">CNPJ fonte pagadora</th><th>Aplicação</th><th class="v">Rendimento bruto</th><th class="v">IRRF retido</th><th class="v">Líquido</th><th>Observação</th><th></th></tr></thead>
        <tbody>${(ls.length ? ls : [{}]).map(lin).join('')}</tbody><tfoot><tr><td colspan="3"><button type="button" class="btn link small" data-add>+ aplicação</button></td><td class="v num t-r"></td><td class="v num t-i"></td><td class="v num t-l"></td><td colspan="2"></td></tr></tfoot></table></section>`; };
    $('dw').innerHTML = `<form id="fRf" class="cw-rf"><header><h2>Receita financeira · ${esc(e.nome)}</h2><button type="button" class="icon-btn" data-fecha aria-label="Fechar">×</button></header>
      <div class="cw-rfin"><p class="muted small">${esc(ob.nome)} · ${per}. Cadastre cada aplicação de cada banco com o rendimento e o IRRF do mês (como no informe ou no extrato da aplicação). No fim, exporte em Excel ou PDF e envie ao fiscal para a apuração.</p>
        ${r.meses.map(bloco).join('')}
        <div class="cw-rftot" id="rfTot"></div></div>
      <datalist id="rfB">${bancos.map(b => `<option value="${esc(b)}">`).join('')}</datalist><datalist id="rfA">${aplics.map(a => `<option value="${esc(a)}">`).join('')}</datalist>
      <footer><a class="btn ghost" id="rfX" href="#">Excel</a><a class="btn ghost" id="rfP" href="#" target="_blank" rel="noopener">PDF</a><span class="esp"></span><button type="button" class="btn ghost" id="rfEnv">Marcar como enviada ao fiscal</button><button class="btn primary">Salvar</button></footer></form>`;
    $('drawer').hidden = false; $('drawer').classList.add('largo'); if (window.SVTrap) desfazTrap = window.SVTrap($('drawer'), fechaGaveta);
    const f = $('fRf');
    const conta = () => { let gr = 0, gi = 0;
      f.querySelectorAll('.cw-rfm').forEach(sec => { let tr = 0, ti = 0; sec.querySelectorAll('tbody tr').forEach(tr_ => { const rr = num(tr_.querySelector('[data-f=rendimento]').value), ii = num(tr_.querySelector('[data-f=irrf]').value); tr += rr; ti += ii; tr_.querySelector('.liq').textContent = rr || ii ? brl(rr - ii) : ''; tr_.classList.toggle('erro', ii > rr && rr > 0); });
        sec.querySelector('.t-r').textContent = brl(tr); sec.querySelector('.t-i').textContent = brl(ti); sec.querySelector('.t-l').textContent = brl(tr - ti); gr += tr; gi += ti; });
      $('rfTot').innerHTML = r.meses.length > 1 ? `<b>Total do período</b><span>rendimento <b class="num">${brl(gr)}</b></span><span>IRRF <b class="num">${brl(gi)}</b></span><span>líquido <b class="num">${brl(gr - gi)}</b></span>` : ''; };
    const liga2 = () => { f.querySelectorAll('[data-rm]').forEach(b => b.onclick = () => { const tb = b.closest('tbody'); b.closest('tr').remove(); if (!tb.children.length) tb.insertAdjacentHTML('beforeend', lin({})); liga2(); conta(); });
      f.querySelectorAll('[data-add]').forEach(b => b.onclick = () => { b.closest('table').querySelector('tbody').insertAdjacentHTML('beforeend', lin({})); liga2(); });
      f.querySelectorAll('[data-copia]').forEach(b => b.onclick = () => { const tb = f.querySelector(`[data-m="${b.dataset.copia}"] tbody`); tb.innerHTML = r.modelo.map(lin).join(''); b.remove(); liga2(); conta(); });
      f.querySelectorAll('input').forEach(i => i.oninput = conta);
      f.querySelectorAll('[data-f=banco]').forEach(i => i.onchange = () => { const c2 = i.closest('tr').querySelector('[data-f=cnpj]'); if (!c2.value.trim() && cnpjDe[up(i.value)]) { c2.value = fmtDoc(cnpjDe[up(i.value)]); c2.classList.remove('erro'); } });
      f.querySelectorAll('[data-f=cnpj]').forEach(i => i.onblur = () => { const d = i.value.replace(/\D/g, ''); if (d.length === 14) i.value = fmtDoc(d); const bad = !!d && !cnpjOk(d); i.classList.toggle('erro', bad); i.title = bad ? 'CNPJ inválido (confira os dígitos)' : '';
        if (!bad && d) { const b = i.closest('tr').querySelector('[data-f=banco]').value; if (b) cnpjDe[up(b)] = d; } });
      f.querySelectorAll('input.v').forEach(i => i.onblur = () => { if (i.value.trim()) i.value = brl(num(i.value)); conta(); }); };
    liga2(); conta();
    const salvar = async () => { for (const sec of f.querySelectorAll('.cw-rfm')) {
        const linhas = [...sec.querySelectorAll('tbody tr')].map(tr => ({ banco: tr.querySelector('[data-f=banco]').value, aplicacao: tr.querySelector('[data-f=aplicacao]').value,
          cnpj: tr.querySelector('[data-f=cnpj]').value.replace(/\D/g, ''), rendimento: num(tr.querySelector('[data-f=rendimento]').value).toFixed(2), irrf: num(tr.querySelector('[data-f=irrf]').value).toFixed(2), obs: tr.querySelector('[data-f=obs]').value }));
        await api(API + '/rf', { method: 'POST', json: { emp: e.id, comp: sec.dataset.m, linhas } }); } };
    const url = fmt => `${API}/rf/exportar?emp=${enc(e.id)}&obrig=${enc(ob.k)}&comp=${c}&formato=${fmt}`;
    $('rfX').onclick = async ev => { ev.preventDefault(); try { await salvar(); location.href = url('xlsx'); } catch (x) { toast(x.message, true); } };
    $('rfP').onclick = async ev => { ev.preventDefault(); const w = window.open('about:blank', '_blank'); try { await salvar(); w.location = url('html'); } catch (x) { w.close(); toast(x.message, true); } };
    $('rfEnv').onclick = async () => { try { await salvar(); await api(API + '/rf/enviado', { method: 'POST', json: { emp: e.id, obrig: ob.k, comp: c } }); toast('Receita financeira marcada como enviada ao fiscal.'); fechaGaveta(); await carregar(); } catch (x) { toast(x.message, true); } };
    f.onsubmit = async ev => { ev.preventDefault(); try { await salvar(); toast('Receita financeira salva.'); fechaGaveta(); await carregar(); } catch (x) { toast(x.message, true); } };
    f.querySelectorAll('[data-fecha]').forEach(b => b.onclick = fechaGaveta);
    f.querySelector('input').focus();
  }
  const fechaGaveta = () => { if (desfazTrap) { const r = desfazTrap; desfazTrap = null; r(); } $('drawer').hidden = true; $('drawer').classList.remove('largo'); };

  /* ---------- Ajustes ---------- */
  function ajustes() {
    const c = S.d.config;
    const tomSel = (t, i, j) => `<select data-st="${i}|${j}|t" aria-label="Cor">${Object.entries(TOM).filter(([k]) => k !== 'na').map(([k, n]) => `<option value="${k}"${k === t ? ' selected' : ''}>${n}</option>`).join('')}</select>`;
    return `<form id="fAj" class="cw-aj">
      <section class="cw-card"><header><div><h3>Equipe</h3><small>quem aparece como responsável · Marcos não faz mais parte: as empresas dele entram como Cíntia</small></div></header>
        <div id="eq">${c.equipe.map((p, i) => `<div class="cw-lin"><input data-eq="${i}|nome" value="${esc(p.nome)}" aria-label="Nome"><input data-eq="${i}|papel" value="${esc(p.papel)}" placeholder="papel (ex.: líder)" aria-label="Papel"><button type="button" class="icon-btn" data-rmeq="${i}" aria-label="Remover">×</button></div>`).join('')}</div>
        <button type="button" class="btn link" id="addEq">+ pessoa</button>
        <h4>Na importação da planilha, trocar</h4>
        <div id="sub">${Object.entries(c.substituir || {}).map(([a, b], i) => `<div class="cw-lin"><input data-sub="${i}|de" value="${esc(a)}" aria-label="De"> → <input data-sub="${i}|para" value="${esc(b)}" aria-label="Para"><button type="button" class="icon-btn" data-rmsub="${i}" aria-label="Remover">×</button></div>`).join('')}</div>
        <button type="button" class="btn link" id="addSub">+ troca</button>
        <p class="muted small">Para passar empresas de uma pessoa para outra agora, use a aba Empresas: selecione e "Trocar responsável".</p></section>
      <section class="cw-card"><header><div><h3>Início do controle</h3><small>antes deste mês nada conta como atrasado (a planilha veio sem as situações marcadas)</small></div></header>
        <label class="cw-lin">Controlar a partir de <input type="month" data-ini value="${esc(c.inicio || '')}"></label></section>
      ${c.obrigacoes.map((o, i) => `<section class="cw-card cw-ob"><header><div><h3><input data-ob="${i}|nome" value="${esc(o.nome)}" aria-label="Nome da rotina"></h3></div><button type="button" class="btn link danger" data-rmob="${i}">Remover rotina</button></header>
        <div class="cw-form">
          <label>Periodicidade<select data-ob="${i}|per"><option value="mensal"${o.per === 'mensal' ? ' selected' : ''}>Mensal</option><option value="trimestral"${o.per === 'trimestral' ? ' selected' : ''}>Trimestral</option><option value="anual"${o.per === 'anual' ? ' selected' : ''}>Anual</option></select></label>
          <label>Prazo (dia do mês seguinte)<input data-ob="${i}|prazo" inputmode="numeric" value="${o.prazo || ''}" placeholder="sem prazo"></label>
          <label>Vale para<select data-ob="${i}|mf"><option value="todas"${o.mf !== 'matriz' ? ' selected' : ''}>Matriz e filiais</option><option value="matriz"${o.mf === 'matriz' ? ' selected' : ''}>Só matriz</option></select></label>
          <label>Só nos regimes (vazio = todos)<input data-ob="${i}|regimes" value="${esc(o.regimes.join(', '))}" placeholder="ex.: LUCRO REAL"></label>
          <fieldset class="w2"><legend>Meses</legend>${MES.map((m, j) => `<label class="ck"><input type="checkbox" data-mes="${i}|${j + 1}"${o.meses.includes(j + 1) ? ' checked' : ''}> ${m}</label>`).join('')}</fieldset>
          <fieldset class="w2"><legend>Situações (a cor diz se conta como concluída)</legend>
            ${o.status.map((s, j) => `<div class="cw-lin"><input data-st="${i}|${j}|v" value="${esc(s.v)}" aria-label="Situação">${tomSel(s.t, i, j)}<button type="button" class="icon-btn" data-rmst="${i}|${j}" aria-label="Remover">×</button></div>`).join('')}
            <button type="button" class="btn link" data-addst="${i}">+ situação</button><p class="muted small">"${NA}" sempre existe e conta como concluída.</p></fieldset>
          <fieldset class="w2"><legend>Automático pelo Saldovera (empresas cadastradas no Saldovera com o mesmo CNPJ)</legend>
            <label>Fonte<select data-au="${i}|fonte"><option value=""${!(o.auto || {}).fonte ? ' selected' : ''}>Nenhuma (só manual)</option><option value="banco"${(o.auto || {}).fonte === 'banco' ? ' selected' : ''}>Bancos: todas as contas com extrato importado</option><option value="fechamento"${(o.auto || {}).fonte === 'fechamento' ? ' selected' : ''}>Fechamento: critérios abaixo</option></select></label>
            <label>Como<select data-au="${i}|modo"><option value="automatico"${(o.auto || {}).modo !== 'sugestao' ? ' selected' : ''}>Marca sozinho (dá para mudar à mão)</option><option value="sugestao"${(o.auto || {}).modo === 'sugestao' ? ' selected' : ''}>Só sugere (a pessoa confirma)</option></select></label>
            ${(o.auto || {}).fonte === 'fechamento' ? `<p class="muted small">Fechado quando todos os marcados abaixo estiverem cumpridos; com parte deles, fica "${esc((o.status.find(s => s.t === 'and') || o.status.find(s => s.t === 'pend') || {}).v || '')}".</p>${Object.entries(S.d.criterios).map(([k, t]) => `<label class="ck"><input type="checkbox" data-cr="${i}|${k}"${(o.auto.criterios || []).includes(k) ? ' checked' : ''}> ${esc(t)}</label>`).join('')}` : ''}</fieldset>
          <label class="ck w2"><input type="checkbox" data-rf="${i}"${o.rf ? ' checked' : ''}> Rotina de receita financeira (a célula abre a planilha de aplicações com rendimento e IRRF, com exportação em Excel e PDF)</label>
        </div></section>`).join('')}
      <p class="cw-acoes"><button type="button" class="btn ghost" id="addOb">+ rotina</button><span class="esp"></span><button type="button" class="btn link" id="ajPadrao">Voltar ao modelo da planilha</button><button class="btn primary">Salvar ajustes</button></p></form>`;
  }
  function lerAjustes() {
    const c = JSON.parse(JSON.stringify(S.d.config)), f = $('fAj');
    f.querySelectorAll('[data-eq]').forEach(x => { const [i, k] = x.dataset.eq.split('|'); c.equipe[i][k] = x.value; });
    const subs = []; f.querySelectorAll('[data-sub]').forEach(x => { const [i, k] = x.dataset.sub.split('|'); (subs[i] = subs[i] || {})[k] = x.value; });
    c.substituir = Object.fromEntries(subs.filter(s => s && s.de && s.para).map(s => [s.de, s.para]));
    f.querySelectorAll('[data-ob]').forEach(x => { const [i, k] = x.dataset.ob.split('|'); c.obrigacoes[i][k] = k === 'regimes' ? x.value.split(',').map(s => s.trim()).filter(Boolean) : k === 'prazo' ? (x.value.trim() || null) : x.value; });
    c.obrigacoes.forEach((o, i) => { o.meses = [...f.querySelectorAll(`[data-mes^="${i}|"]`)].filter(x => x.checked).map(x => +x.dataset.mes.split('|')[1]); });
    f.querySelectorAll('[data-st]').forEach(x => { const [i, j, k] = x.dataset.st.split('|'); c.obrigacoes[i].status[j][k] = x.value; });
    f.querySelectorAll('[data-au]').forEach(x => { const [i, k] = x.dataset.au.split('|'); const o = c.obrigacoes[i]; o.auto = o.auto || { fonte: '', modo: 'automatico', criterios: [] }; o.auto[k] = x.value; });
    c.obrigacoes.forEach((o, i) => { if (o.auto) { const cr = [...f.querySelectorAll(`[data-cr^="${i}|"]`)]; if (cr.length) o.auto.criterios = cr.filter(x => x.checked).map(x => x.dataset.cr.split('|')[1]);
      else if (o.auto.fonte === 'fechamento' && !(o.auto.criterios || []).length) o.auto.criterios = ['extrato', 'conciliacao', 'arquivo', 'balancete', 'apuracao', 'entrega']; } });
    f.querySelectorAll('[data-rf]').forEach(x => { c.obrigacoes[+x.dataset.rf].rf = x.checked; });
    const ini = f.querySelector('[data-ini]'); if (ini) c.inicio = ini.value;
    return c;
  }

  /* ---------- balão da célula ---------- */
  function balao(td) {
    const [eid, k, c] = td.dataset.cel.split('|'), ob = obDe(k), e = S.d.empresas.find(x => x.id === eid), s = sit(ob, e, c);
    const p = $('pop'), r = td.getBoundingClientRect();
    const opts = [...ob.status, { v: NA, t: 'na' }];
    p.innerHTML = `<header><b>${esc(e.nome)}</b><small>${esc(ob.nome)} · ${MES[+c.slice(5) - 1]}/${c.slice(2, 4)}${s.pz ? ` · prazo ${s.pz.slice(8)}/${s.pz.slice(5, 7)}` : ''}</small></header>
      ${s.au ? `<div class="cw-crit"><b>${s.x ? 'O Saldovera indicaria' : s.auto ? 'Marcado pelo Saldovera' : 'O Saldovera sugere'}: ${esc(s.au.v)}</b><ul>${s.au.itens.map(i => `<li class="${i[1] ? 'ok' : 'nao'}">${i[1] ? '✓' : '○'} ${esc(i[0])} <small>${esc(i[2])}</small></li>`).join('')}</ul>${s.x ? '<small class="muted">A marcação manual vale sobre o automático. Use "limpar" para voltar ao automático.</small>' : ''}</div>` : ''}
      ${S.d.vinculos[e.id] && S.d.vinculos[e.id].acesso ? `<p class="small"><a href="/empresa?c=${enc(S.d.vinculos[e.id].cid)}">Abrir ${esc(e.nome)} no Saldovera ↗</a></p>` : ''}
      ${ob.rf ? `<p><button type="button" class="btn primary small" id="pRf">Abrir a receita financeira${(S.d.rf[e.id] || {})[c] ? ` (${S.d.rf[e.id][c].n} aplicações)` : ''}</button></p>` : ''}
      <div class="cw-ops">${opts.map((o, i) => `<button type="button" class="cw-pill t-${o.t}${o.v === s.v ? ' on' : ''}" data-v="${esc(o.v)}"><kbd>${i + 1}</kbd> ${esc(o.v)}</button>`).join('')}${s.v ? '<button type="button" class="btn link small" data-v="">limpar</button>' : ''}</div>
      <label class="cw-obs">Observação<textarea id="pObs" rows="2" maxlength="500" placeholder="ex.: cliente mandou só o Itaú">${esc(s.x ? s.x[1] : '')}</textarea></label>
      <footer><small class="muted">${s.x ? `${esc(s.x[2])} · ${dataBr(s.x[3])}` : 'sem registro'}</small><button type="button" class="btn ghost small" id="pSalva">Salvar observação</button></footer>`;
    p.hidden = false;
    const w = p.offsetWidth, h = p.offsetHeight;
    p.style.left = Math.max(8, Math.min(window.innerWidth - w - 8, r.left + r.width / 2 - w / 2)) + 'px';
    p.style.top = (r.bottom + h + 8 < window.innerHeight ? r.bottom + 6 : Math.max(8, r.top - h - 6)) + 'px';
    const grava = async (v, obs) => { try { await api(API + '/status', { method: 'POST', json: { itens: [{ emp: eid, obrig: k, comp: c, status: v, obs }] } });
      const st = ((S.d.status[eid] = S.d.status[eid] || {})[k] = S.d.status[eid][k] || {});
      if (v) st[c] = [v, obs, 'você', new Date().toISOString()]; else delete st[c];
      p.hidden = true; redesenha(); } catch (err) { toast(err.message, true); } };
    p.querySelectorAll('[data-v]').forEach(b => b.onclick = () => grava(b.dataset.v, $('pObs').value));
    if ($('pRf')) $('pRf').onclick = () => { p.hidden = true; receita(e, ob, c); };
    $('pSalva').onclick = () => { if (!s.v) { toast('Escolha a situação primeiro.', true); return; } grava(s.v, $('pObs').value); };
    p.onkeydown = ev => { if (ev.target.tagName === 'TEXTAREA') return; const n = +ev.key; if (n >= 1 && n <= opts.length) { ev.preventDefault(); grava(opts[n - 1].v, $('pObs').value); } if (ev.key === 'Escape') { p.hidden = true; td.querySelector('button').focus(); } };
    p.querySelector('.cw-ops button').focus();
  }

  /* ---------- lote ---------- */
  function barraLote() {
    const b = $('bulk'), n = S.sel.size;
    if (!n || (S.v !== 'rotinas' && S.v !== 'empresas')) { b.hidden = true; return; }
    if (S.v === 'empresas') {
      b.innerHTML = `<b>${plur(n, 'empresa selecionada', 'empresas selecionadas')}</b><span class="muted">trocar responsável para</span><select id="bResp">${S.d.config.equipe.map(p => `<option value="${esc(p.nome)}">${esc(cap(p.nome))}</option>`).join('')}</select><button type="button" class="btn primary small" id="bResOk">Trocar</button><button type="button" class="btn link small" id="bLimpa">Limpar seleção</button>`;
      $('bResOk').onclick = async () => { try { await api(API + '/responsavel', { method: 'POST', json: { ids: [...S.sel], responsavel: $('bResp').value } }); S.sel.clear(); toast('Responsável trocado.'); await carregar(); } catch (e) { toast(e.message, true); } };
    } else {
      const ob = obDe(S.rot);
      b.innerHTML = `<b>${plur(n, 'empresa selecionada', 'empresas selecionadas')}</b><span class="muted">em</span><select id="bMes">${comps(ob).map(c => `<option value="${c}"${c === S.mesRef ? ' selected' : ''}>${MES[+c.slice(5) - 1]}/${c.slice(2, 4)}</option>`).join('')}</select><span class="muted">marcar</span>
        ${[...ob.status, { v: NA, t: 'na' }].map(s => `<button type="button" class="cw-pill t-${s.t}" data-bl="${esc(s.v)}">${esc(s.v)}</button>`).join('')}<button type="button" class="btn link small" id="bLimpa">Limpar seleção</button>`;
      b.querySelectorAll('[data-bl]').forEach(x => x.onclick = async () => { const c = $('bMes').value, v = x.dataset.bl;
        const alvo = [...S.sel].map(id => S.d.empresas.find(e => e.id === id)).filter(e => e && aplica(ob, e));
        if (!(await SVConfirma(`Marcar ${plur(alvo.length, 'empresa', 'empresas')} como "${v}" em ${ob.nome}, ${MES[+c.slice(5) - 1]}/${c.slice(2, 4)}?`))) return;
        try { await api(API + '/status', { method: 'POST', json: { itens: alvo.map(e => ({ emp: e.id, obrig: ob.k, comp: c, status: v })) } }); S.sel.clear(); toast('Situações gravadas.'); await carregar(); } catch (e) { toast(e.message, true); } });
    }
    $('bLimpa').onclick = () => { S.sel.clear(); redesenha(); };
    b.hidden = false;
  }

  /* ---------- casca ---------- */
  function redesenha() {
    const m = $('main'); m.removeAttribute('aria-busy'); $('pop').hidden = true; opcoesFiltros();
    document.querySelectorAll('#vista button').forEach(b => b.setAttribute('aria-checked', b.dataset.v === S.v));
    $('filtros').hidden = S.v === 'ajustes';
    m.innerHTML = S.v === 'rotinas' ? rotinas() : S.v === 'empresas' ? empresas() : S.v === 'ajustes' ? ajustes() : painel();
    liga(m); barraLote();
  }
  function liga(m) {
    if (window.SVListNav) { const pes = m.querySelector('.cw-pes'); if (pes) window.SVListNav(pes, 'li'); const at = m.querySelector('.cw-at'); if (at) window.SVListNav(at, 'li'); }
    m.querySelectorAll('[data-rot]').forEach(b => b.onclick = () => { S.rot = b.dataset.rot; if (b.dataset.comp) S.mesRef = b.dataset.comp; S.v = 'rotinas'; redesenha(); });
    m.querySelectorAll('[data-nova]').forEach(b => b.onclick = () => gaveta(''));
    if ($('fPlan2')) $('fPlan2').onchange = e => importar(e.target.files[0]);
    if ($('mRef')) $('mRef').onchange = e => { S.mesRef = e.target.value; redesenha(); };
    if ($('vPend')) $('vPend').onclick = () => { $('fPend').checked = true; S.v = 'rotinas'; redesenha(); };
    if ($('aplSv')) $('aplSv').onclick = async () => { const ss = sugestoes(filtradas()); if (!(await SVConfirma(`Confirmar ${plur(ss.length, 'sugestão', 'sugestões')} do Saldovera?`))) return;
      try { await api(API + '/status', { method: 'POST', json: { itens: ss.map(s => ({ emp: s.e.id, obrig: s.ob.k, comp: s.c, status: s.v, obs: 'confirmado pela sugestão do Saldovera' })) } }); toast('Sugestões confirmadas.'); await carregar(); } catch (e) { toast(e.message, true); } };
    m.querySelectorAll('li[data-resp]').forEach(li => li.onclick = () => { $('fResp').value = li.dataset.resp; S.v = 'rotinas'; redesenha(); });
    m.querySelectorAll('li[data-cel]').forEach(li => li.onclick = () => { const [, k, c] = li.dataset.cel.split('|'); S.rot = k; S.v = 'rotinas'; redesenha(); const td = document.querySelector(`td[data-cel="${li.dataset.cel}"]`); if (td) { td.scrollIntoView({ block: 'center' }); balao(td); } });
    m.querySelectorAll('td[data-cel]').forEach(td => { const b = td.querySelector('button'); if (b) b.onclick = () => balao(td); });
    m.querySelectorAll('[data-abre]').forEach(el => { el.onclick = ev => { if (ev.target.closest('input,a')) return; gaveta(el.dataset.abre); }; el.onkeydown = ev => { if (ev.key === 'Enter' && el.tagName === 'TR') gaveta(el.dataset.abre); }; });
    document.querySelectorAll('[data-cad]').forEach(b => b.onclick = ev => { ev.stopPropagation(); cadastrar(b.dataset.cad); });
    m.querySelectorAll('[data-sel]').forEach(x => x.onchange = () => { x.checked ? S.sel.add(x.dataset.sel) : S.sel.delete(x.dataset.sel); barraLote(); });
    const all = $('selAll') || $('selAllE'); if (all) all.onchange = () => { m.querySelectorAll('[data-sel]').forEach(x => { x.checked = all.checked; all.checked ? S.sel.add(x.dataset.sel) : S.sel.delete(x.dataset.sel); }); barraLote(); };
    m.querySelectorAll('[data-mcol]').forEach(th => th.onclick = () => { S.mesRef = th.dataset.mcol; redesenha(); });
    m.querySelectorAll('.cw-gt').forEach(b => b.onclick = () => { const g = '-' + b.closest('tr').dataset.g; S.abertos.has(g) ? S.abertos.delete(g) : S.abertos.add(g); redesenha(); });
    if ($('fAj')) {
      const f = $('fAj'), refaz = mut => { const c = lerAjustes(); mut(c); S.d.config = c; redesenha(); };
      $('addEq').onclick = () => refaz(c => c.equipe.push({ nome: '', papel: '' }));
      $('addSub').onclick = () => refaz(c => { c.substituir[''] = ''; });
      $('addOb').onclick = () => refaz(c => c.obrigacoes.push({ k: 'r' + Date.now().toString(36), nome: 'Nova rotina', per: 'mensal', meses: [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12], mf: 'todas', regimes: [], prazo: null, status: [{ v: 'CONCLUÍDO', t: 'ok' }, { v: 'PENDENTE', t: 'pend' }] }));
      f.querySelectorAll('[data-rmeq]').forEach(b => b.onclick = () => refaz(c => c.equipe.splice(+b.dataset.rmeq, 1)));
      f.querySelectorAll('[data-rmsub]').forEach(b => b.onclick = () => refaz(c => { const k = Object.keys(c.substituir)[+b.dataset.rmsub]; delete c.substituir[k]; }));
      f.querySelectorAll('[data-rmob]').forEach(b => b.onclick = async () => { if (!(await SVConfirma('Remover esta rotina? As situações já marcadas ficam guardadas, mas somem da tela.'))) return; refaz(c => c.obrigacoes.splice(+b.dataset.rmob, 1)); });
      f.querySelectorAll('[data-addst]').forEach(b => b.onclick = () => refaz(c => c.obrigacoes[+b.dataset.addst].status.push({ v: '', t: 'pend' })));
      f.querySelectorAll('[data-rmst]').forEach(b => b.onclick = () => refaz(c => { const [i, j] = b.dataset.rmst.split('|'); c.obrigacoes[i].status.splice(+j, 1); }));
      f.querySelectorAll('select[data-au$="|fonte"]').forEach(s => s.onchange = () => refaz(() => {}));
      f.querySelectorAll('select[data-ob$="|per"]').forEach(s => s.onchange = () => refaz(c => { const o = c.obrigacoes[+s.dataset.ob.split('|')[0]]; o.meses = o.per === 'trimestral' ? [1, 4, 7, 10] : o.per === 'anual' ? [12] : [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12]; }));
      $('ajPadrao').onclick = async () => { if (!(await SVConfirma('Voltar as rotinas, situações e equipe ao modelo da planilha? As situações já marcadas não mudam.'))) return; try { S.d.config = await api(API + '/config', { method: 'POST', json: { padrao: true } }); toast('Modelo restaurado.'); redesenha(); } catch (e) { toast(e.message, true); } };
      f.onsubmit = async ev => { ev.preventDefault(); try { S.d.config = await api(API + '/config', { method: 'POST', json: lerAjustes() }); toast('Ajustes salvos.'); await carregar(); } catch (e) { toast(e.message, true); } };
    }
  }
  async function importar(file) {
    if (!file) return;
    const ups = document.querySelectorAll('label.cw-up'); ups.forEach(u => { u.classList.add('sv-busy'); u.setAttribute('aria-disabled', 'true'); });
    $('main').setAttribute('aria-busy', 'true');
    const fd = new FormData(); fd.append('file', file);
    try { const r = await api(API + '/importar', { method: 'POST', body: fd }); toast(`Planilha importada: ${plur(r.novas, 'empresa nova', 'empresas novas')}, ${plur(r.atualizadas, 'atualizada', 'atualizadas')}, ${plur(r.situacoes, 'situação', 'situações')}.`); await carregar(); }
    catch (e) { toast(e.message, true); }
    finally { ups.forEach(u => { u.classList.remove('sv-busy'); u.removeAttribute('aria-disabled'); }); $('main').removeAttribute('aria-busy'); }
  }
  async function carregar() {
    S.d = await api(API + '?ano=' + S.ano);
    if (!S.mesRef || !S.mesRef.startsWith(String(S.ano))) S.mesRef = mesRefPadrao();
    if (!S.rot) S.rot = (OBS()[0] || {}).k || '';
    $('aTxt').textContent = S.ano;
    redesenha();
  }
  async function iniciar() {
    try { S.csrf = (await fetch('/api/bootstrap', { credentials: 'same-origin', cache: 'no-store' }).then(r => r.json())).csrf; } catch (_) {}
    const h = location.hash.slice(1); if (['painel', 'rotinas', 'empresas', 'ajustes'].includes(h)) S.v = h;
    if (window.SVEstado) window.SVEstado($('main'), 'carregando', { texto: 'Carregando a carteira…' });
    try { await carregar(); } catch (e) { if (window.SVEstado) window.SVEstado($('main'), 'erro', { titulo: 'Não foi possível abrir a carteira', texto: e.message, tentar: () => iniciar() }); else $('main').innerHTML = `<div class="cw-vazio"><h2>Não foi possível abrir a carteira</h2><p>${esc(e.message)}</p></div>`; }
  }
  document.querySelectorAll('#vista button').forEach(b => b.onclick = () => { S.v = b.dataset.v; S.sel.clear(); history.replaceState(null, '', '#' + S.v); redesenha(); });
  ['fQ', 'fResp', 'fGrupo', 'fRegime', 'fAtiva', 'fPend'].forEach(id => $(id).addEventListener(id === 'fQ' ? 'input' : 'change', () => { clearTimeout(S.tq); S.tq = setTimeout(redesenha, id === 'fQ' ? 220 : 0); }));
  $('fLimpar').onclick = () => { $('fQ').value = ''; $('fResp').value = ''; $('fGrupo').value = ''; $('fRegime').value = ''; $('fAtiva').value = '1'; $('fPend').checked = false; redesenha(); };
  $('aPrev').onclick = () => { S.ano--; carregar(); }; $('aNext').onclick = () => { S.ano++; carregar(); };
  $('bNova').onclick = () => gaveta('');
  $('bXls').onclick = async () => {        // v3.0.107: Excel no padrão Saldovera, com quem exportou e quando
    if (!S.d) return;
    const b = $('bXls'), es = filtradas(), sel = id => { const o = $(id).selectedOptions[0]; return o && o.value !== '' ? o.textContent : ''; };
    const f = [$('fQ').value.trim() && `busca "${$('fQ').value.trim()}"`, sel('fResp') && `responsável ${sel('fResp')}`, sel('fGrupo') && `grupo ${sel('fGrupo')}`,
      sel('fRegime') && `regime ${sel('fRegime')}`, $('fAtiva').value !== '' && $('fAtiva').selectedOptions[0].textContent.toLowerCase(), $('fPend').checked && 'só com pendência'].filter(Boolean).join(' · ');
    b.disabled = true; b.textContent = 'Gerando…';
    try {
      const r = await fetch(API + '/exportar', { method: 'POST', credentials: 'same-origin', headers: { 'content-type': 'application/json', 'x-dmf-csrf': S.csrf },
        body: JSON.stringify({ ano: S.ano, ids: es.map(e => e.id), filtros: f }) });
      if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || 'Não foi possível gerar o Excel');
      const nome = ((r.headers.get('content-disposition') || '').match(/filename="([^"]+)"/) || [])[1] || `Carteira_${S.ano}.xlsx`;
      const u = URL.createObjectURL(await r.blob()), a = document.createElement('a'); a.href = u; a.download = nome; document.body.appendChild(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(u), 4000);
      toast(`Excel gerado com ${plur(es.length, 'empresa', 'empresas')}.`);
    } catch (x) { toast(x.message, true); } finally { b.disabled = false; b.textContent = 'Exportar Excel'; }
  };
  $('fPlan').onchange = e => { importar(e.target.files[0]); e.target.value = ''; };
  document.addEventListener('click', e => { const p = $('pop'); if (!p.hidden && !p.contains(e.target) && !e.target.closest('td[data-cel]')) p.hidden = true; });
  document.addEventListener('keydown', e => { if (e.key === 'Escape') { $('pop').hidden = true; if (!$('drawer').hidden) fechaGaveta(); } });
  iniciar();
})();
