var plw = window.plw || function (n, um, varios) { return Number(n) === 1 ? um : varios; }; window.plw = plw;  // só a palavra (número em negrito à parte)
var plur = window.plur || function (n, um, varios) { return n + ' ' + (Number(n) === 1 ? um : varios); }; window.plur = plur;  // v1.9.12: plural de verdade
/* Saldovera v1.9.8 — Controle de documentos da carteira.
   Três visões da mesma competência: Painel (quem cobrar, o que trava, evolução), Empresas (operação rápida, com
   marcação em lote) e Ano (matriz 12 meses). Clique numa empresa abre a gaveta com cada documento esperado. */
(function () {
  'use strict';
  const $ = id => document.getElementById(id);
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const enc = encodeURIComponent;
  const ls = (k, v) => { try { if (v === undefined) return localStorage.getItem(k) || ''; localStorage.setItem(k, v); } catch (_) { return ''; } };
  const MESES = ['jan', 'fev', 'mar', 'abr', 'mai', 'jun', 'jul', 'ago', 'set', 'out', 'nov', 'dez'];
  const MES_LONGO = ['janeiro', 'fevereiro', 'março', 'abril', 'maio', 'junho', 'julho', 'agosto', 'setembro', 'outubro', 'novembro', 'dezembro'];
  const rotMes = c => `${MESES[+c.slice(5, 7) - 1]}/${c.slice(0, 4)}`;
  const dataBr = s => /^\d{4}-\d{2}-\d{2}/.test(s || '') ? `${s.slice(8, 10)}/${s.slice(5, 7)}/${s.slice(0, 4)}` : '';
  const docFmt = d => d.length === 14 ? d.replace(/^(\d{2})(\d{3})(\d{3})(\d{4})(\d{2})$/, '$1.$2.$3/$4-$5') : d.replace(/^(\d{3})(\d{3})(\d{3})(\d{2})$/, '$1.$2.$3-$4');
  const SIT = { conferida: ['Conferida', 'conf'], completa: ['Recebida · conferir', 'rec'], parcial: ['Parcial', 'parc'], nao_recebida: ['Não recebida', 'nao'], sem_registro: ['Sem registro', 'sem'], na: ['Sem obrigação', 'na'] };
  const ST = [['pendente', 'Pendente'], ['parcial', 'Parcial'], ['recebido', 'Recebido'], ['conferido', 'Conferido'], ['na', 'N/A']];
  const TIPO = { extrato: 'Extrato', aplicacao: 'Aplicação', financeiro: 'Financeiro', outro: 'Outro' };
  const ICO = {
    extrato: '<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 10h18M5 10v8M9.5 10v8M14.5 10v8M19 10v8M3 21h18M12 3l9 5H3z"/></svg>',
    aplicacao: '<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 17l6-6 4 4 8-8M15 7h6v6"/></svg>',
    financeiro: '<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M14 3H6a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V9z"/><path d="M14 3v6h6M8 13h8M8 17h5"/></svg>',
    outro: '<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="12" cy="12" r="9"/><path d="M8 12h8"/></svg>'
  };
  const hoje = new Date();
  const compPadrao = (() => { const d = new Date(hoje.getFullYear(), hoje.getMonth() - 1, 1); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}`; })();
  const qs = new URLSearchParams(location.search);
  const S = { csrf: '', comp: qs.get('comp') || ls('sv.ct.comp') || compPadrao, vista: qs.get('v') || ls('sv.ct.vista') || 'painel', dados: null, painel: null, ano: null,
              sel: new Set(), sit: '', aberto: '', foco: -1, ordem: 'nome', por: ls('sv.por') };
  const F = () => ({ q: $('fQ').value.trim(), equipe: $('fEquipe').value, responsavel: $('fResp').value, grupo: $('fGrupo').value, regime: $('fRegime').value });
  const qf = (extra = {}) => { const p = new URLSearchParams(); Object.entries({ ...F(), ...extra }).forEach(([k, v]) => { if (v) p.set(k, v); }); return p.toString(); };

  async function api(url, opt = {}) {
    const r = await fetch(url, { credentials: 'same-origin', cache: 'no-store', ...opt, headers: { ...(opt.body && !(opt.body instanceof FormData) ? { 'content-type': 'application/json' } : {}), 'x-dmf-csrf': S.csrf, ...(opt.headers || {}) } });
    const b = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(typeof b.detail === 'string' ? b.detail : (b.detail && b.detail.mensagem) || 'Falha na operação');
    return b;
  }
  const post = (url, obj) => api(url, { method: 'POST', body: JSON.stringify({ por: S.por, ...obj }) });
  function toast(t, err) { const e = $('toast'); e.textContent = t; e.className = 'toast' + (err ? ' err' : ''); e.hidden = false; clearTimeout(toast.t); toast.t = setTimeout(() => { e.hidden = true; }, 3200); }
  const badge = s => `<span class="ct-sit s-${SIT[s][1]}">${esc(SIT[s][0])}</span>`;

  /* ------------------------------------------------------------ carga */
  async function carregar() {
    ls('sv.ct.comp', S.comp); ls('sv.ct.vista', S.vista);
    $('mComp').value = S.comp;
    document.querySelectorAll('#vista [data-v]').forEach(b => b.setAttribute('aria-checked', String(b.dataset.v === S.vista)));
    history.replaceState(null, '', '/controle?' + new URLSearchParams({ comp: S.comp, v: S.vista }));
    const main = $('main');
    if (!main.firstChild) main.innerHTML = esperaHtml('Carregando a carteira…');
    try {
      if (S.vista === 'painel') S.painel = await api('/api/v20/controle/painel?' + qf({ comp: S.comp }));
      if (S.vista === 'ano') S.ano = await api('/api/v20/controle/ano?' + qf({ ano: S.comp.slice(0, 4) }));
      if (S.vista === 'equipes') S.eq = await api('/api/v20/controle/equipes');
      S.dados = await api('/api/v20/controle?' + qf({ comp: S.comp }));
    } catch (e) { main.innerHTML = `<p class="err">${esc(e.message)}</p>`; return; }
    opcoes();
    render();
  }
  const esperaHtml = t => `<div class="ct-espera">${window.SVMascote ? SVMascote.fala('', 'pensando', esc(t), 56) : esc(t)}</div>`;
  function opcoes() {
    const o = S.dados.opcoes;
    [['fEquipe', 'equipe', 'Todas as equipes'], ['fResp', 'responsavel', 'Todos os responsáveis'], ['fGrupo', 'grupo', 'Todos os grupos'], ['fRegime', 'regime', 'Todos os regimes']].forEach(([id, k, t]) => {
      const el = $(id), v = el.value;
      el.innerHTML = `<option value="">${t}</option>` + (o[k] || []).map(x => `<option${x === v ? ' selected' : ''}>${esc(x)}</option>`).join('');
    });
    $('fLimpar').hidden = !Object.values(F()).some(Boolean);
  }
  function render() {
    const main = $('main');
    if (!S.dados.total_carteira) { main.innerHTML = vazio(); return; }
    if (S.vista === 'painel') main.innerHTML = painelHtml();
    else if (S.vista === 'equipes') main.innerHTML = equipesHtml();
    else if (S.vista === 'ano') main.innerHTML = anoHtml();
    else main.innerHTML = empresasHtml();
    ligar();
  }
  function vazio() {
    return `<section class="ct-vazio">${window.SVMascote ? SVMascote.svg('', 'parado', 96) : ''}<div><h2>Nenhuma empresa na carteira ainda</h2>
      <p>Importe a planilha de controle do escritório (aba <b>Empresas</b>) ou cadastre as empresas uma a uma. Depois, para cada empresa, diga quais documentos chegam todo mês: o extrato de cada conta, de cada aplicação e o financeiro.</p>
      <p><button type="button" class="btn primary" data-a="importar">Importar planilha</button> <button type="button" class="btn ghost" data-a="nova">Nova empresa</button></p></div></section>`;
  }

  /* ------------------------------------------------------------ painel */
  function painelHtml() {
    const P = S.painel, A = P.atual, base = A.base || 1;
    const seg = (k, cls) => A[k] ? `<i class="b-${cls}" style="flex:${A[k]}" title="${esc(SIT[k][0])}: ${A[k]}"></i>` : '';
    const kpi = (k, n, rot, sub, cls, f) => `<button type="button" class="ct-kpi ${cls || ''}" ${f ? `data-filtro="${f}"` : ''}><span class="k-n num">${n}</span><span class="k-r">${rot}</span>${sub ? `<span class="k-s">${sub}</span>` : ''}</button>`;
    const prazo = new Date(+S.comp.slice(0, 4), +S.comp.slice(5, 7), Math.min(P.config.prazo_dia, 28));
    return `<section class="ct-hero">
        <div class="ct-hero-n"><span class="num">${A.pct_concluida}%</span><small>da carteira com a documentação de ${MES_LONGO[+S.comp.slice(5, 7) - 1]} completa</small></div>
        <div class="ct-barra" aria-hidden="true">${seg('conferida', 'conf')}${seg('completa', 'rec')}${seg('parcial', 'parc')}${seg('nao_recebida', 'nao')}${seg('sem_registro', 'sem')}</div>
        <p class="ct-hero-sub">${plur(A.conferida, 'conferida', 'conferidas')} · ${plur(A.completa, 'recebida', 'recebidas')} aguardando conferência · prazo padrão ${String(prazo.getDate()).padStart(2, '0')}/${String(prazo.getMonth() + 1).padStart(2, '0')}${A.pct_no_prazo != null ? ` · ${A.pct_no_prazo}% das recebidas chegaram no prazo` : ''}</p>
      </section>
      <section class="ct-kpis">
        ${kpi('', A.empresas, 'empresas', A.na ? `${A.na} sem obrigação no mês` : 'na carteira filtrada', '', '')}
        ${kpi('', A.atrasadas, 'em atraso', 'passou do prazo e não está completa', A.atrasadas ? 'alerta' : '', 'atrasada')}
        ${kpi('', A.parcial, 'parciais', 'mandaram só parte', A.parcial ? 'parc' : '', 'parcial')}
        ${kpi('', A.nao_recebida, 'não recebidas', 'cobradas ou marcadas como pendentes', '', 'nao_recebida')}
        ${kpi('', A.sem_registro, 'sem registro', 'ninguém marcou nada ainda', '', 'sem_registro')}
        ${kpi('', A.a_conferir, 'a conferir', 'chegaram e ainda não foram conferidas', A.a_conferir ? 'rec' : '', 'a_conferir')}
        ${kpi('', A.regrediram, 'mandaram menos', 'veio no mês passado e não veio agora', A.regrediram ? 'parc' : '', 'regrediu')}
      </section>
      <div class="ct-grid">
        <section class="ct-card ct-cobrar"><header><h2>Precisa de cobrança</h2><span class="muted small">${plur(P.cobrar_total, 'empresa atrasada', 'empresas atrasadas')}, das mais atrasadas para as menos</span></header>
          ${P.cobrar.length ? `<ol class="ct-cob">${P.cobrar.slice(0, 14).map(c => `<li data-emp="${esc(c.id)}" tabindex="0">
            <span class="cc-n"><b>${esc(c.nome)}</b><small>${esc([c.equipe, c.responsavel].filter(Boolean).join(' · '))}</small></span>
            <span class="cc-f">${c.falta.length ? esc(c.falta.slice(0, 3).join(' · ')) + (c.falta.length > 3 ? ` +${c.falta.length - 3}` : '') : `<span class="muted">${c.situacao === 'sem_registro' ? 'nada registrado' : 'documentação do mês'}</span>`}</span>
            <span class="cc-a"><b class="num">${c.atraso_dias}d</b><small>${c.cobranca ? 'cobrado ' + esc(dataBr(c.cobranca.em)) + (c.cobrancas > 1 ? ` (${c.cobrancas}×)` : '') : 'sem cobrança'}</small></span></li>`).join('')}</ol>
            ${P.cobrar_total > 14 ? `<button type="button" class="btn link small" data-filtro="atrasada">Ver as ${P.cobrar_total} na lista</button>` : ''}`
            : `<p class="ct-ok">${window.SVMascote ? SVMascote.cabeca(28) : ''} Ninguém em atraso nesta competência.</p>`}
        </section>
        ${P.regrediram_total ? `<section class="ct-card ct-reg"><header><h2>Mandaram menos que no mês passado</h2><span class="muted small">${plur(P.regrediram_total, 'empresa', 'empresas')} · confirme com o cliente</span></header>
          <ul class="ct-trava">${P.regrediram.slice(0, 8).map(r => `<li data-emp="${esc(r.id)}" tabindex="0"><span class="tr-i tr-alerta">!</span><span><b>${esc(r.nome)}</b><small>falta: ${esc(r.falta.slice(0, 3).join(' · '))}${r.falta.length > 3 ? ` +${r.falta.length - 3}` : ''}</small></span><b class="num">${r.falta.length}</b></li>`).join('')}</ul>
          ${P.regrediram_total > 8 ? `<button type="button" class="btn link small" data-filtro="regrediu">Ver todas as ${P.regrediram_total}</button>` : ''}</section>` : ''}
        <section class="ct-card"><header><h2>O que está travando</h2><span class="muted small">documentos que faltam, por tipo</span></header>
          ${P.travas.length ? `<ul class="ct-trava">${P.travas.map(t => `<li><span class="tr-i">${ICO[t.tipo]}</span><span><b>${esc(t.rotulo)}</b><small>${plur(t.empresas, 'empresa', 'empresas')}</small></span><b class="num">${t.itens}</b></li>`).join('')}</ul>` : '<p class="muted small">Nenhum documento detalhado pendente.</p>'}
          ${P.sem_itens ? `<p class="ct-dica"><b>${P.sem_itens}</b> ${plw(P.sem_itens, 'empresa', 'empresas')} ainda sem os documentos esperados detalhados: para elas o controle é do mês inteiro e não dá para saber o que falta. Abra a empresa e use <b>Documentos esperados</b>.</p>` : ''}
        </section>
      </div>
      <section class="ct-card"><header><h2>Evolução em ${S.comp.slice(0, 4)}</h2><span class="muted small">empresas por situação em cada competência</span></header>${evolucaoSvg(P.evolucao)}</section>
      <section class="ct-card"><header><h2>Por equipe</h2><div class="seg" role="radiogroup" aria-label="Agrupar por" id="grpSeg"><button type="button" role="radio" data-g="equipe" aria-checked="${(S.grp || 'equipe') === 'equipe'}">Equipe</button><button type="button" role="radio" data-g="responsavel" aria-checked="${S.grp === 'responsavel'}">Responsável</button></div></header>
        ${tabelaGrupo(S.grp === 'responsavel' ? P.por_responsavel : P.por_equipe)}</section>`;
  }
  function tabelaGrupo(lista) {
    return `<div class="ct-tab"><table><thead><tr><th>${S.grp === 'responsavel' ? 'Responsável' : 'Equipe'}</th><th class="v">Empresas</th><th>Situação</th><th class="v">Completas</th><th class="v">Atrasadas</th><th class="v">A conferir</th></tr></thead><tbody>
      ${lista.map(g => { const b = g.base || 1; return `<tr data-grp="${esc(g.nome)}"><td><b>${esc(g.nome)}</b></td><td class="v num">${g.empresas}</td>
        <td><span class="ct-mini">${['conferida', 'completa', 'parcial', 'nao_recebida', 'sem_registro'].map(k => g[k] ? `<i class="b-${SIT[k][1]}" style="flex:${g[k]}" title="${SIT[k][0]}: ${g[k]}"></i>` : '').join('')}</span></td>
        <td class="v num">${g.pct_concluida}%</td><td class="v num ${g.atrasadas ? 'neg' : ''}">${g.atrasadas}</td><td class="v num">${g.a_conferir}</td></tr>`; }).join('')}</tbody></table></div>`;
  }
  function evolucaoSvg(ev) {
    const W = 920, H = 240, pl = 36, pb = 28, pt = 24, bw = 44;
    const tot = ev.map(e => e.conferida + e.completa + e.parcial + e.nao_recebida + e.sem_registro);
    const max = Math.max(1, ...tot);
    const passo = (W - pl - 10) / 12;
    const y = v => pt + (H - pt - pb) * (1 - v / max);
    const ks = [['conferida', 'conf'], ['completa', 'rec'], ['parcial', 'parc'], ['nao_recebida', 'nao'], ['sem_registro', 'sem']];
    let barras = '';
    ev.forEach((e, i) => {
      let acc = 0; const x = pl + i * passo + (passo - bw) / 2;
      if (e.fonte === 'vazio') {
        // mês sem nenhum registro: contorno vazio. Barra cheia de "sem registro" daria a entender que ninguém enviou nada.
        barras += `<rect class="ev-vazio" x="${x.toFixed(1)}" y="${y(max).toFixed(1)}" width="${bw}" height="${(y(0) - y(max)).toFixed(1)}"><title>${rotMes(e.competencia)}: nada registrado neste mês</title></rect>`;
      } else {
        ks.forEach(([k, c]) => { const v = e[k] || 0; if (!v) return; const y1 = y(acc + v), y0 = y(acc); barras += `<rect class="b-${c}${e.fonte === 'planilha' ? ' plan' : ''}" x="${x.toFixed(1)}" y="${y1.toFixed(1)}" width="${bw}" height="${Math.max(0, y0 - y1).toFixed(1)}"><title>${rotMes(e.competencia)} · ${SIT[k][0]}: ${v}${e.fonte === 'planilha' ? ' (planilha, só totais)' : ''}</title></rect>`; acc += v; });
      }
      const pct = tot[i] ? Math.round(100 * ((e.conferida || 0) + (e.completa || 0)) / tot[i]) : null;
      barras += `<text class="ev-x${e.competencia === S.comp ? ' on' : ''}" x="${(x + bw / 2).toFixed(1)}" y="${H - 8}">${MESES[i]}</text>`;
      if (e.fonte === 'vazio') barras += `<text class="ev-p ev-sem" x="${(x + bw / 2).toFixed(1)}" y="${(y(max / 2)).toFixed(1)}">sem registro</text>`;
      else if (pct != null) barras += `<text class="ev-p" x="${(x + bw / 2).toFixed(1)}" y="${(y(tot[i]) - 5).toFixed(1)}">${pct}%</text>`;
      barras += `<rect class="ev-hit" data-comp="${e.competencia}" x="${(pl + i * passo).toFixed(1)}" y="0" width="${passo.toFixed(1)}" height="${H}"/>`;
    });
    const grade = [0, .5, 1].map(f => `<line class="ev-g" x1="${pl}" x2="${W - 10}" y1="${y(max * f).toFixed(1)}" y2="${y(max * f).toFixed(1)}"/><text class="ev-y" x="${pl - 6}" y="${(y(max * f) + 4).toFixed(1)}">${Math.round(max * f)}</text>`).join('');
    const temPlan = ev.some(e => e.fonte === 'planilha');
    const vazios = ev.filter(e => e.fonte === 'vazio').length;
    return `<div class="ct-ev"><svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Empresas por situação em cada mês">${grade}${barras}</svg>
      <p class="ct-leg">${ks.map(([k, c]) => `<span><i class="b-${c}"></i>${SIT[k][0]}</span>`).join('')}${temPlan ? '<span><i class="b-rec plan"></i>importado da planilha antiga (só totais; "completa" sem separar conferida)</span>' : ''}${vazios ? `<span><i class="i-vazio"></i>mês sem nenhum registro (${vazios})</span>` : ''}<span class="muted">% = completas sobre o total · clique num mês para abri-lo</span></p></div>`;
  }

  /* ------------------------------------------------------------ empresas */
  function listaFiltrada() {
    let l = S.dados.empresas;
    if (S.sit === 'atrasada') l = l.filter(e => e.meses[S.comp].atraso_dias > 0);
    else if (S.sit === 'a_conferir') l = l.filter(e => e.meses[S.comp].a_conferir);
    else if (S.sit === 'regrediu') l = l.filter(e => (e.meses[S.comp].faltou_vs_anterior || []).length);
    else if (S.sit) l = l.filter(e => e.meses[S.comp].situacao === S.sit);
    const o = S.ordem;
    if (o === 'atraso') l = [...l].sort((a, b) => b.meses[S.comp].atraso_dias - a.meses[S.comp].atraso_dias || a.nome.localeCompare(b.nome));
    else if (o === 'situacao') { const ord = ['nao_recebida', 'parcial', 'sem_registro', 'completa', 'conferida', 'na']; l = [...l].sort((a, b) => ord.indexOf(a.meses[S.comp].situacao) - ord.indexOf(b.meses[S.comp].situacao) || a.nome.localeCompare(b.nome)); }
    return l;
  }
  function chips(m) {
    if (!m.itens.length) return m.mes && m.mes.status ? '<span class="muted small">mês inteiro</span>' : '<span class="muted small">—</span>';
    if (m.itens.length > 8) {          // muitas contas: resumo em barra em vez de um ícone por documento
      const n = k => m.itens.filter(i => i.status === k).length, ok = n('recebido') + n('conferido') + n('na');
      const seg = (k, c) => n(k) ? `<i class="${c}" style="flex:${n(k)}"></i>` : '';
      return `<span class="ct-chips-res" title="${m.itens.length} documentos: ${plur(n('conferido'), 'conferido', 'conferidos')}, ${plur(n('recebido'), 'recebido', 'recebidos')}, ${plur(n('parcial'), 'parcial', 'parciais')}, ${plur(n('pendente'), 'pendente', 'pendentes')}"><span class="ct-mini">${seg('conferido', 'b-conf')}${seg('recebido', 'b-rec')}${seg('parcial', 'b-parc')}${seg('pendente', 'b-sem')}${seg('na', 'b-na')}</span><small>${ok} de ${m.itens.length}</small></span>`;
    }
    return `<span class="ct-chips">${m.itens.map(i => `<span class="ct-chip c-${i.status}" title="${esc(TIPO[i.tipo])}: ${esc(i.descricao)} — ${esc((ST.find(s => s[0] === i.status) || [])[1] || i.status)}${i.origem === 'importacao' ? ' (importado no Saldovera)' : ''}${i.obs ? ' · ' + esc(i.obs) : ''}">${ICO[i.tipo]}</span>`).join('')}</span>`;
  }
  function empresasHtml() {
    const todas = S.dados.empresas, l = listaFiltrada();
    const cont = {}; todas.forEach(e => { const s = e.meses[S.comp].situacao; cont[s] = (cont[s] || 0) + 1; });
    const atr = todas.filter(e => e.meses[S.comp].atraso_dias > 0).length, conf = todas.filter(e => e.meses[S.comp].a_conferir).length;
    const pill = (k, rot, n, cls) => `<button type="button" class="ct-pill ${cls || ''}" data-sit="${k}" aria-pressed="${S.sit === k}">${rot} <b class="num">${n}</b></button>`;
    const vis = l.slice(0, S.limite || 300);
    return `<div class="ct-pills" role="group" aria-label="Situação">
        ${pill('', 'Todas', todas.length)}${pill('atrasada', 'Em atraso', atr, 'p-alerta')}${Object.keys(SIT).filter(k => cont[k]).map(k => pill(k, SIT[k][0], cont[k], 'p-' + SIT[k][1])).join('')}${conf ? pill('a_conferir', 'A conferir', conf, 'p-rec') : ''}${todas.filter(e => (e.meses[S.comp].faltou_vs_anterior || []).length).length ? pill('regrediu', 'Mandaram menos', todas.filter(e => (e.meses[S.comp].faltou_vs_anterior || []).length).length, 'p-parc') : ''}
        <label class="ct-ordem">Ordenar <select id="ordem"><option value="nome"${S.ordem === 'nome' ? ' selected' : ''}>por nome</option><option value="atraso"${S.ordem === 'atraso' ? ' selected' : ''}>por atraso</option><option value="situacao"${S.ordem === 'situacao' ? ' selected' : ''}>por situação</option></select></label></div>
      <div class="ct-tab ct-lista"><table><thead><tr><th class="ck"><input type="checkbox" id="ckAll" aria-label="Selecionar todas as visíveis"></th><th>Empresa</th><th>Equipe · responsável</th><th>Documentos</th><th>Situação em ${esc(rotMes(S.comp))}</th><th class="v">Atraso</th><th>Cobrança</th><th>Observação</th></tr></thead>
      <tbody>${vis.map((e, i) => { const m = e.meses[S.comp]; return `<tr data-emp="${esc(e.id)}" tabindex="-1" class="${S.aberto === e.id ? 'on' : ''}${S.foco === i ? ' foco' : ''}">
        <td class="ck"><input type="checkbox" data-ck="${esc(e.id)}" ${S.sel.has(e.id) ? 'checked' : ''} aria-label="Selecionar ${esc(e.nome)}"></td>
        <td class="emp"><b>${esc(e.nome)}</b><small>${esc(docFmt(e.documento))}${e.codigo_dominio ? ' · Dom. ' + esc(e.codigo_dominio) : ''}${e.grupo ? ` · <span class="ct-grp">${esc(e.grupo)}</span>` : ''}${e.company_id ? ' · <span class="ct-sv" title="Empresa cadastrada no Saldovera">no Saldovera</span>' : ''}</small></td>
        <td class="small">${esc(e.equipe || '—')}<br><span class="muted">${esc(e.responsavel || '')}</span></td>
        <td>${chips(m)}</td><td>${badge(m.situacao)}${m.falta.length ? `<small class="ct-falta">falta ${m.falta.length}</small>` : ''}</td>
        <td class="v num ${m.atraso_dias ? 'neg' : 'muted'}">${m.atraso_dias ? m.atraso_dias + 'd' : '—'}</td>
        <td class="small">${m.cobranca ? esc(dataBr(m.cobranca.em)) + (m.cobrancas > 1 ? ` <span class="muted">(${m.cobrancas}×)</span>` : '') : '<span class="muted">—</span>'}</td>
        <td class="small ct-obs">${esc((m.mes && m.mes.obs) || e.observacao || '')}</td></tr>`; }).join('')}</tbody></table>
      ${l.length > vis.length ? `<p class="ct-mais"><button type="button" class="btn ghost small" data-a="mais">Mostrar mais ${Math.min(300, l.length - vis.length)} de ${l.length - vis.length}</button></p>` : ''}
      ${!l.length ? '<p class="ct-nada">Nenhuma empresa com esse filtro.</p>' : ''}</div>
      <p class="ct-atalhos muted small">Atalhos: <kbd>↑</kbd><kbd>↓</kbd> navegar · <kbd>Enter</kbd> abrir · <kbd>Espaço</kbd> selecionar · <kbd>Esc</kbd> fechar</p>`;
  }

  /* ------------------------------------------------------------ equipes (tela do supervisor) */
  function equipesHtml() {
    const E = S.eq;
    if (!E) return '';
    const card = p => `<li class="eq-p${p.papel === 'supervisor' ? ' sup' : ''}" data-pes="${esc(p.id)}" tabindex="0">
      <span class="eq-av">${esc((p.nome.match(/\p{L}+/gu) || ['?']).slice(0, 2).map(w => w[0]).join('').toUpperCase())}</span>
      <span class="eq-n"><b>${esc(p.nome)}</b><small>${esc(PAPEL[p.papel] || p.papel)}${p.email ? ' · ' + esc(p.email) : ''}</small></span>
      <span class="eq-q" title="Empresas sob responsabilidade"><b class="num">${p.empresas}</b><small>empresas</small></span>
      <span class="eq-go"><button type="button" class="btn link small" data-ver="${esc(p.nome)}">Ver carteira</button></span></li>`;
    return `<p class="ct-ano-dica">Cadastro das pessoas do escritório. Renomear ou mudar alguém de equipe leva junto as empresas dela.
        Para atribuir empresas, use a aba <b>Empresas</b>: selecione e clique em <b>Atribuir responsável</b>.</p>
      <div class="eq-top"><button type="button" class="btn primary" data-a="novaPessoa">Nova pessoa</button>
        <span class="muted small">${plur(E.total_empresas, 'empresa', 'empresas')} na carteira${E.sem_responsavel ? ` · <b class="neg">${E.sem_responsavel} sem responsável</b>` : ''}${E.sem_equipe ? ` · ${E.sem_equipe} sem equipe` : ''}</span></div>
      ${E.sem_responsavel ? `<p class="ct-dica">Há <b>${E.sem_responsavel}</b> ${plw(E.sem_responsavel, 'empresa', 'empresas')} sem responsável. <button type="button" class="btn link small" data-ver="">Ver e atribuir</button></p>` : ''}
      ${E.responsaveis_fora_do_cadastro.length ? `<p class="ct-dica">Nas empresas aparecem responsáveis que não estão no cadastro: ${E.responsaveis_fora_do_cadastro.slice(0, 8).map(o => `<b>${esc(o.nome)}</b> (${o.empresas})`).join(', ')}.
        <button type="button" class="btn link small" data-a="importarPessoas">Trazer para o cadastro</button></p>` : ''}
      <div class="eq-grid">${E.equipes.map(g => `<section class="ct-card eq-card">
          <header><h2>${esc(g.equipe || 'Sem equipe')}</h2><span class="muted small">${plur(g.empresas, 'empresa', 'empresas')} · ${plur(g.pessoas.length, 'pessoa', 'pessoas')}</span>
            ${g.equipe ? `<button type="button" class="btn link small" data-eqnome="${esc(g.equipe)}">Renomear</button>` : ''}</header>
          ${g.pessoas.length ? `<ul class="eq-list">${g.pessoas.map(card).join('')}</ul>` : '<p class="muted small">Nenhuma pessoa cadastrada nesta equipe.</p>'}
          <div class="dw-acoes"><button type="button" class="btn ghost small" data-a="novaPessoa" data-eq="${esc(g.equipe)}">Adicionar pessoa</button>
            <button type="button" class="btn link small" data-vereq="${esc(g.equipe)}">Ver carteira da equipe</button></div>
        </section>`).join('')}</div>`;
  }
  const PAPEL = { supervisor: 'Supervisor', analista: 'Analista' };

  function pessoa(p, equipe) {
    const d = $('dPes'), novo = !p;
    $('pesT').textContent = novo ? 'Nova pessoa' : 'Editar pessoa';
    $('pesNome').value = p ? p.nome : ''; $('pesEq').value = p ? p.equipe : (equipe || '');
    $('pesPapel').value = p ? p.papel : 'analista'; $('pesMail').value = p ? p.email : '';
    $('pesErr').hidden = true;
    $('lEqs').innerHTML = (S.eq ? S.eq.equipes : []).filter(g => g.equipe).map(g => `<option value="${esc(g.equipe)}">`).join('');
    $('pesDel').hidden = novo;
    $('pesDel').onclick = () => excluirPessoa(p);
    $('pesNao').onclick = () => d.close();
    $('fPes').onsubmit = async ev => {
      ev.preventDefault();
      try { await post('/api/v20/controle/pessoa', { id: p ? p.id : '', nome: $('pesNome').value, equipe: $('pesEq').value, papel: $('pesPapel').value, email: $('pesMail').value });
        d.close(); toast('Cadastro salvo.'); await carregar(); }
      catch (e) { $('pesErr').textContent = e.message; $('pesErr').hidden = false; }
    };
    d.showModal(); $('pesNome').focus();
  }
  async function excluirPessoa(p) {
    const outras = (S.eq ? S.eq.equipes.flatMap(g => g.pessoas) : []).filter(x => x.id !== p.id);
    let d = $('dPesDel');
    if (!d) { d = document.createElement('dialog'); d.id = 'dPesDel'; d.className = 'dialog'; document.body.appendChild(d); }
    d.innerHTML = `<form method="dialog" id="fPesDel"><h2>Excluir ${esc(p.nome)} do cadastro?</h2>
      <p>${p.empresas ? `Esta pessoa é responsável por <b>${p.empresas}</b> ${plw(p.empresas, 'empresa', 'empresas')}. Escolha quem assume; o histórico das marcações continua com o nome de quem marcou.` : 'Esta pessoa não é responsável por nenhuma empresa.'}</p>
      ${p.empresas ? `<label class="fld">Passar as empresas para<select id="pdDest"><option value="">— deixar sem responsável —</option>${outras.map(o => `<option value="${esc(o.nome)}">${esc(o.nome)}${o.equipe ? ' · ' + esc(o.equipe) : ''}</option>`).join('')}</select></label>` : ''}
      <p class="err" id="pdErr" hidden></p>
      <div class="dialog-actions"><button type="button" class="btn ghost" id="pdNao">Cancelar</button><button type="submit" class="btn danger">Excluir</button></div></form>`;
    $('pdNao').onclick = () => d.close();
    $('fPesDel').onsubmit = async ev => {
      ev.preventDefault();
      try { const r = await post('/api/v20/controle/pessoa/excluir', { id: p.id, mover_para: $('pdDest') ? $('pdDest').value : '' });
        d.close(); $('dPes').close(); toast(r.empresas_movidas ? `${plur(r.empresas_movidas, 'empresa', 'empresas')} ${r.destino ? 'para ' + r.destino : 'sem responsável'}.` : 'Pessoa excluída.'); await carregar(); }
      catch (e) { $('pdErr').textContent = e.message; $('pdErr').hidden = false; }
    };
    d.showModal();
  }
  function renomearEquipe(de) {
    let d = $('dEq');
    if (!d) { d = document.createElement('dialog'); d.id = 'dEq'; d.className = 'dialog'; document.body.appendChild(d); }
    d.innerHTML = `<form method="dialog" id="fEq"><h2>Renomear equipe</h2>
      <label class="fld">Nome da equipe<input id="eqNome" maxlength="80" value="${esc(de)}"></label>
      <p class="muted small">As empresas e as pessoas da equipe acompanham o novo nome.</p><p class="err" id="eqErr" hidden></p>
      <div class="dialog-actions"><button type="button" class="btn ghost" id="eqNao">Cancelar</button><button type="submit" class="btn primary">Salvar</button></div></form>`;
    $('eqNao').onclick = () => d.close();
    $('fEq').onsubmit = async ev => { ev.preventDefault();
      try { await post('/api/v20/controle/equipe', { de, para: $('eqNome').value }); d.close(); toast('Equipe renomeada.'); await carregar(); }
      catch (e) { $('eqErr').textContent = e.message; $('eqErr').hidden = false; } };
    d.showModal(); $('eqNome').focus();
  }
  function atribuir(ids) {
    const d = $('dAtr'), pessoas = S.eq ? S.eq.equipes.flatMap(g => g.pessoas) : [];
    $('atrQuem').textContent = `${plur(ids.length, 'empresa selecionada', 'empresas selecionadas')}`;
    $('atrResp').innerHTML = '<option value="">— sem responsável —</option>' + pessoas.map(p => `<option value="${esc(p.nome)}">${esc(p.nome)}${p.equipe ? ' · ' + esc(p.equipe) : ''}</option>`).join('');
    $('atrEq').innerHTML = '<option value="">— pela pessoa —</option>' + (S.dados.opcoes.equipe || []).map(x => `<option value="${esc(x)}">${esc(x)}</option>`).join('');
    $('atrErr').hidden = true;
    $('atrNao').onclick = () => d.close();
    $('fAtr').onsubmit = async ev => {
      ev.preventDefault();
      const body = { carteira_ids: ids, responsavel: $('atrResp').value };
      if ($('atrEq').value) body.equipe = $('atrEq').value;
      try { const r = await post('/api/v20/controle/atribuir', body); d.close(); toast(`${plur(r.empresas, 'empresa atribuída', 'empresas atribuídas')}.`); S.sel.clear(); await carregar(); }
      catch (e) { $('atrErr').textContent = e.message; $('atrErr').hidden = false; }
    };
    d.showModal();
  }

  /* ------------------------------------------------------------ ano */
  function anoHtml() {
    const A = S.ano;
    return `<p class="muted small ct-ano-dica">Cada quadradinho é uma competência. Clique para abrir a empresa naquele mês.</p>
      <div class="ct-tab ct-ano"><table><thead><tr><th>Empresa</th>${A.competencias.map(c => `<th class="m${c === S.comp ? ' on' : ''}">${MESES[+c.slice(5, 7) - 1]}</th>`).join('')}</tr></thead>
      <tbody>${A.empresas.slice(0, S.limite || 300).map(e => `<tr><td class="emp"><b>${esc(e.nome)}</b><small>${esc(e.equipe || '')}${e.responsavel ? ' · ' + esc(e.responsavel) : ''}</small></td>
        ${A.competencias.map(c => { const m = e.meses[c]; return `<td class="m"><button type="button" class="ct-cel s-${SIT[m.situacao][1]}${m.atraso_dias && (m.situacao === 'parcial' || m.situacao === 'nao_recebida') ? ' atr' : ''}" data-emp="${esc(e.id)}" data-comp="${c}" title="${esc(rotMes(c))}: ${esc(SIT[m.situacao][0])}${m.falta ? ` · falta ${m.falta}` : ''}${m.atraso_dias ? ` · ${m.atraso_dias} dias de atraso` : ''}"></button></td>`; }).join('')}</tr>`).join('')}</tbody></table>
      ${A.empresas.length > (S.limite || 300) ? `<p class="ct-mais"><button type="button" class="btn ghost small" data-a="mais">Mostrar mais</button></p>` : ''}</div>
      <p class="ct-leg">${Object.entries(SIT).map(([k, [r, c]]) => `<span><i class="b-${c}"></i>${r}</span>`).join('')}<span><i class="b-nao atr"></i>em atraso</span></p>`;
  }

  /* ------------------------------------------------------------ gaveta da empresa */
  async function abrir(id, comp) {
    if (comp && comp !== S.comp) { S.comp = comp; S.aberto = id; await carregar(); }
    S.aberto = id;
    document.querySelectorAll('tr[data-emp]').forEach(r => r.classList.toggle('on', r.dataset.emp === id));
    $('drawer').hidden = false; document.body.classList.add('ct-dw-open');
    $('dw').innerHTML = esperaHtml('Abrindo…');
    try { S.emp = await api(`/api/v20/controle/empresa/${enc(id)}?comp=${S.comp}`); } catch (e) { $('dw').innerHTML = `<p class="err">${esc(e.message)}</p>`; return; }
    gaveta();
  }
  function fechar() { S.aberto = ''; S.editando = false; $('drawer').hidden = true; document.body.classList.remove('ct-dw-open'); document.querySelectorAll('tr.on').forEach(r => r.classList.remove('on')); }
  function segStatus(nome, atual, opts = ST) {
    return `<div class="ct-st" role="radiogroup" aria-label="Situação">${opts.map(([k, r]) => `<button type="button" role="radio" class="st-${k}" data-st="${k}" data-alvo="${esc(nome)}" aria-checked="${atual === k}">${r}</button>`).join('')}</div>`;
  }
  function gaveta() {
    const e = S.emp, m = e.meses[S.comp];
    const prazo = dataBr(m.prazo);
    let corpo;
    if (S.editando) corpo = editorItens(e);
    else if (m.itens.length) {
      corpo = `<ul class="dw-itens">${m.itens.map(i => `<li class="dw-it c-${i.status}">
          <div class="dw-it-h"><span class="dw-ico" title="${esc(TIPO[i.tipo])}">${ICO[i.tipo]}</span><b>${esc(i.descricao)}</b>
            ${i.origem === 'importacao' ? `<span class="tag-auto" title="O Saldovera encontrou o arquivo importado cobrindo este mês">importado no Saldovera ${esc(dataBr(i.importado_em))}</span>` : i.importado_em ? `<span class="tag-auto">importado no Saldovera ${esc(dataBr(i.importado_em))}</span>` : ''}</div>
          ${segStatus(i.id, i.origem === 'padrao' ? '' : i.status)}
          <input class="dw-obs" data-obs="${esc(i.id)}" value="${esc(i.obs)}" maxlength="500" placeholder="Observação (ex.: só até dia 15; conta sem movimento)">
          ${i.por && i.origem === 'manual' ? `<small class="dw-por">${esc(i.por)} · ${esc(dataBr(i.em))}</small>` : ''}</li>`).join('')}</ul>
        <div class="dw-acoes"><button type="button" class="btn ghost small" data-todos="recebido">Tudo recebido</button><button type="button" class="btn ghost small" data-todos="conferido">Tudo conferido</button><button type="button" class="btn link small" data-a="editar">Documentos esperados</button></div>`;
    } else {
      const st = m.mes ? m.mes.status : '';
      corpo = `<div class="dw-mes"><p class="muted small">Esta empresa ainda não tem os documentos esperados detalhados; o controle é do mês inteiro.</p>
          ${segStatus('', st, [['pendente', 'Não recebido'], ['parcial', 'Parcial'], ['recebido', 'Recebido'], ['conferido', 'Conferido'], ['na', 'Sem obrigação']])}
          <button type="button" class="btn ghost small" data-a="editar">Detalhar documentos esperados</button></div>`;
    }
    const msgNota = m.mes ? m.mes.obs : '';
    $('dw').innerHTML = `<header class="dw-h"><div><h2>${esc(e.nome)}</h2><p class="muted small">${esc(docFmt(e.documento))}${e.codigo_dominio ? ' · sistema contábil ' + esc(e.codigo_dominio) : ''} · ${esc(e.regime || 'regime não informado')}${e.regime_do_cadastro ? ' <span class="ct-sv" title="Veio do cadastro da empresa no Saldovera">do cadastro</span>' : ''}${e.contabilizado_ate ? ' · contabilizado até ' + esc(rotMes(e.contabilizado_ate)) : ''}</p>
        <p class="small">${esc(e.equipe || 'sem equipe')}${e.responsavel ? ' · ' + esc(e.responsavel) : ''}${e.grupo ? ` · grupo <b>${esc(e.grupo)}</b>` : ''}</p>${e.observacao ? `<p class="dw-nota-emp">${esc(e.observacao)}</p>` : ''}</div>
        <button type="button" class="icon-btn" data-a="fechar" aria-label="Fechar">×</button></header>
      <div class="dw-sit"><div><span class="muted small">${esc(MES_LONGO[+S.comp.slice(5, 7) - 1])} de ${S.comp.slice(0, 4)}</span>${badge(m.situacao)}</div>
        <div class="dw-prazo"><span class="muted small">prazo</span><b class="num">${esc(prazo)}</b>${m.atraso_dias ? `<span class="neg small">${m.atraso_dias} dias de atraso</span>` : ''}</div></div>
      ${m.faltou_vs_anterior && m.faltou_vs_anterior.length ? `<p class="dw-reg"><b>Veio no mês passado e não veio agora:</b> ${esc(m.faltou_vs_anterior.join(' · '))}. Confirme com o cliente se deixou de existir ou se faltou enviar.</p>` : ''}
      ${corpo}
      <section class="dw-docs"><h3>Arquivos do mês</h3>
        <label class="dw-drop" id="dwDrop"><input type="file" id="dwFiles" multiple hidden>
          <b>Solte aqui o que o cliente mandou</b><span>${e.company_id ? 'Extratos e financeiros que o Saldovera reconhece já entram na base da empresa (prontos para a Conciliação) e marcam o documento como recebido. O resto fica guardado aqui.' : 'Os arquivos ficam guardados neste mês. Cadastre a empresa no Saldovera para que extratos e financeiros entrem direto na Conciliação.'}</span></label>
        <ul class="dw-files" id="dwFila"></ul>
        ${(e.anexos || []).length ? `<ul class="dw-files">${e.anexos.map(a => `<li data-anx="${esc(a.id)}"><span class="dw-f-n"><b>${esc(a.nome)}</b><small>${a.destino === 'importado' ? '<span class="tag-auto">na base da empresa</span> ' : ''}${esc(a.detalhe || '')}${a.detalhe ? ' · ' : ''}${esc(a.por)} · ${esc(dataBr(a.em))}</small></span>
          ${m.itens.length ? `<select data-anxitem="${esc(a.id)}" aria-label="Qual documento é este"><option value="">É qual documento?</option>${m.itens.map(i => `<option value="${esc(i.id)}"${i.id === a.item_id ? ' selected' : ''}>${esc(i.descricao)}</option>`).join('')}</select>` : ''}
          ${a.destino === 'importado' ? '' : `<a class="btn link small" href="/api/v20/controle/anexo/${enc(a.id)}">baixar</a>`}<button type="button" class="btn link small" data-anxdel="${esc(a.id)}">tirar</button></li>`).join('')}</ul>` : ''}
      </section>
      <label class="fld dw-nota">Nota do mês<input id="dwNota" value="${esc(msgNota)}" maxlength="500" placeholder="Ex.: cliente avisou que manda na segunda"></label>
      <section class="dw-cob"><h3>Cobrança</h3>
        <div class="dw-acoes"><button type="button" class="btn ghost small" data-a="msg">Copiar mensagem com o que falta</button><button type="button" class="btn ghost small" data-a="cobrar">Registrar cobrança</button></div>
        ${e.cobrancas_lista.length ? `<ul class="dw-hist">${e.cobrancas_lista.map(c => `<li>${esc(dataBr(c.em))} · ${esc(c.canal)}${c.obs ? ' — ' + esc(c.obs) : ''} <span class="muted">${esc(c.por)}</span></li>`).join('')}</ul>` : '<p class="muted small">Nenhuma cobrança registrada neste mês.</p>'}</section>
      <section class="dw-cad"><h3>Cadastro</h3>
        <div class="dw-acoes">${e.company_id ? `<a class="btn ghost small" href="/empresa?c=${enc(e.company_id)}">Abrir no Saldovera</a>` : ''}<button type="button" class="btn ghost small" data-a="cadastro">Editar cadastro</button></div></section>
      <details class="dw-trilha"><summary>Histórico de alterações</summary><ul>${e.trilha.map(t => `<li><span class="num">${esc(dataBr(t.em))}</span> ${esc(t.por)} · ${esc(t.acao.replace(/^item:.*/, 'documento').replace('mes', 'mês'))}${t.competencia ? ' ' + esc(rotMes(t.competencia)) : ''}</li>`).join('') || '<li class="muted">Sem alterações.</li>'}</ul></details>
      <p class="dw-por-rod muted small">Registrando como <b>${esc(S.por || 'equipe')}</b> · <button type="button" class="btn link small" data-a="nome">alterar</button></p>`;
    ligarArquivos();
  }
  /* arquivos que o cliente mandou: importa o que o Saldovera reconhece e guarda o resto */
  function ligarArquivos() {
    const drop = $('dwDrop'), inp = $('dwFiles');
    if (!drop) return;
    inp.onchange = () => { carregarArquivos([...inp.files]); inp.value = ''; };
    drop.addEventListener('dragover', ev => { ev.preventDefault(); drop.classList.add('over'); });
    drop.addEventListener('dragleave', () => drop.classList.remove('over'));
    drop.addEventListener('drop', ev => { ev.preventDefault(); drop.classList.remove('over'); carregarArquivos([...ev.dataTransfer.files]); });
    $('dw').querySelectorAll('[data-anxitem]').forEach(sel => sel.onchange = async () => {
      try { await post(`/api/v20/controle/anexo/${enc(sel.dataset.anxitem)}/item`, { item_id: sel.value }); toast('Documento marcado como recebido.'); await recarregarParcial(); } catch (x) { toast(x.message, true); } });
    $('dw').querySelectorAll('[data-anxdel]').forEach(b => b.onclick = async () => {
      try { await post(`/api/v20/controle/anexo/${enc(b.dataset.anxdel)}/excluir`, {}); toast('Arquivo retirado do mês.'); await recarregarParcial(); } catch (x) { toast(x.message, true); } });
  }
  async function carregarArquivos(files) {
    if (!files.length) return;
    const e = S.emp, m = e.meses[S.comp], fila = $('dwFila'), cid = e.company_id;
    const linha = (f, st, txt) => { let li = fila.querySelector(`[data-nome="${CSS.escape(f.name)}"]`); if (!li) { li = document.createElement('li'); li.dataset.nome = f.name; fila.appendChild(li); }
      li.className = 'st-' + st; li.innerHTML = `<span class="dw-f-n"><b>${esc(f.name)}</b><small>${esc(txt)}</small></span>`; };
    const formAnexo = (f, extra) => { const fd = new FormData(); fd.append('file', f); fd.append('carteira_id', e.id); fd.append('competencia', S.comp); fd.append('por', S.por || ''); Object.entries(extra).forEach(([k, v]) => fd.append(k, v)); return fd; };
    const V3 = '/api/v3/company/' + enc(cid);
    let ok = 0, guardados = 0, erros = 0;
    for (const f of files) {
      linha(f, 'lendo', 'lendo…');
      try {
        let feito = false;
        if (cid) {
          const fi = new FormData(); fi.append('file', f);
          const idn = await api('/api/v18/company/' + enc(cid) + '/lote/identificar', { method: 'POST', body: fi });
          if ((idn.tipo === 'bank' || idn.tipo === 'finance') && idn.bank_id && !idn.erro) {
            if (idn.tipo === 'finance') {
              const ff = new FormData(); ff.append('file', f); ff.append('confirm_company', 'true'); ff.append('bank_id', idn.bank_id); ff.append('confirm_bank_link', 'true');
              await api('/api/v4/company/' + enc(cid) + '/sources/finance', { method: 'POST', body: ff });
            } else {
              const pf = new FormData(); pf.append('file', f); pf.append('kind', 'bank'); pf.append('bank_id', idn.bank_id); pf.append('action', 'preview');
              const pv = await api(V3 + '/upload', { method: 'POST', body: pf });
              if (pv.requires_bank_link) { const lf = new FormData(); lf.append('file', f); lf.append('confirmed_link', 'true'); lf.append('confirmed_hash', pv.sha256); await api(V3 + '/banks/' + enc(idn.bank_id) + '/link-statement', { method: 'POST', body: lf }); }
              const sf = new FormData(); sf.append('file', f); sf.append('kind', 'bank'); sf.append('bank_id', idn.bank_id); sf.append('confirmed_hash', pv.sha256);
              await api(V3 + '/upload', { method: 'POST', body: sf });
            }
            const item = m.itens.find(i => i.bank_account_id === idn.bank_id && (idn.tipo === 'finance' ? i.tipo === 'financeiro' : i.tipo !== 'financeiro'));
            const per = idn.inicio && idn.fim ? `${dataBr(idn.inicio)} a ${dataBr(idn.fim)}` : '';
            await api('/api/v20/controle/anexo', { method: 'POST', body: formAnexo(f, { destino: 'importado', item_id: item ? item.id : '', detalhe: `${idn.tipo === 'finance' ? 'financeiro' : 'extrato'} ${plur(idn.linhas || 0, 'lançamento', 'lançamentos')} ${per}`.trim() }) });
            linha(f, 'ok', `${idn.tipo === 'finance' ? 'Financeiro' : 'Extrato'} importado na empresa${per ? ' · ' + per : ''}${item ? ' · ' + item.descricao : ''}`); ok++; feito = true;
          } else if (idn.tipo === 'bank' || idn.tipo === 'finance') {
            await api('/api/v20/controle/anexo', { method: 'POST', body: formAnexo(f, { detalhe: idn.erro ? 'não importado: ' + idn.erro : 'conta não cadastrada no Saldovera' }) });
            linha(f, 'aviso', idn.erro ? `Guardado aqui, não importado: ${idn.erro}` : 'Guardado aqui: a conta deste arquivo não está cadastrada na empresa'); guardados++; feito = true;
          }
        }
        if (!feito) { await api('/api/v20/controle/anexo', { method: 'POST', body: formAnexo(f, {}) }); linha(f, 'ok', 'Guardado neste mês — diga abaixo qual documento é'); guardados++; }
      } catch (x) { linha(f, 'erro', x.message); erros++; }
    }
    toast(`${plur(ok, 'importado', 'importados')} na empresa · ${plur(guardados, 'guardado', 'guardados')}${erros ? ` · ${erros} com erro` : ''}.`, !!erros);
    await recarregarParcial();
  }
  function editorItens(e) {
    const it = S.rascunho || e.itens.filter(i => i.ativo).map(i => ({ ...i }));
    S.rascunho = it;
    return `<div class="dw-ed"><h3>Documentos esperados todo mês</h3><p class="muted small">Um por conta bancária, por aplicação e o financeiro. A vigência serve para conta aberta ou encerrada no meio do ano.</p>
      <ul>${it.map((i, k) => `<li data-k="${k}"><select data-f="tipo">${Object.entries(TIPO).map(([v, r]) => `<option value="${v}"${i.tipo === v ? ' selected' : ''}>${r}</option>`).join('')}</select>
        <input data-f="descricao" value="${esc(i.descricao)}" placeholder="Ex.: Itaú ag. 1234 c/c 56789-0" maxlength="160">
        <input data-f="desde" type="month" value="${esc(i.desde || '')}" title="Desde (opcional)"><input data-f="ate" type="month" value="${esc(i.ate || '')}" title="Até (opcional)">
        <button type="button" class="icon-btn" data-rm="${k}" aria-label="Remover">×</button></li>`).join('')}</ul>
      <div class="dw-acoes"><button type="button" class="btn ghost small" data-a="add">Adicionar documento</button>${e.company_id ? '<button type="button" class="btn ghost small" data-a="sugerir">Trazer contas do Saldovera</button>' : ''}</div>
      <div class="dw-acoes"><button type="button" class="btn primary small" data-a="salvarItens">Salvar</button><button type="button" class="btn link small" data-a="cancelarEd">Cancelar</button></div></div>`;
  }
  async function marcar(marcas, msg) {
    try { await post('/api/v20/controle/status', { marcas }); if (msg) toast(msg); }
    catch (e) { toast(e.message, true); return false; }
    await recarregarParcial(); return true;
  }
  async function recarregarParcial() {
    const y = scrollY;
    if (S.aberto) { try { S.emp = await api(`/api/v20/controle/empresa/${enc(S.aberto)}?comp=${S.comp}`); gaveta(); } catch (_) {} }
    try {
      S.dados = await api('/api/v20/controle?' + qf({ comp: S.comp }));
      if (S.vista === 'painel') S.painel = await api('/api/v20/controle/painel?' + qf({ comp: S.comp }));
      if (S.vista === 'ano') S.ano = await api('/api/v20/controle/ano?' + qf({ ano: S.comp.slice(0, 4) }));
    } catch (_) {}
    render(); scrollTo(0, y);
  }

  /* ------------------------------------------------------------ eventos */
  function ligar() {
    const main = $('main');
    main.querySelectorAll('[data-filtro]').forEach(b => b.onclick = () => { S.sit = b.dataset.filtro; S.vista = 'empresas'; S.ordem = S.sit === 'atrasada' ? 'atraso' : S.ordem; carregar(); });
    main.querySelectorAll('[data-sit]').forEach(b => b.onclick = () => { S.sit = S.sit === b.dataset.sit ? '' : b.dataset.sit; S.foco = -1; render(); });
    main.querySelectorAll('[data-comp].ev-hit').forEach(r => r.onclick = () => { S.comp = r.dataset.comp; carregar(); });
    main.querySelectorAll('#grpSeg [data-g]').forEach(b => b.onclick = () => { S.grp = b.dataset.g; render(); });
    main.querySelectorAll('tr[data-grp]').forEach(r => r.onclick = () => { $(S.grp === 'responsavel' ? 'fResp' : 'fEquipe').value = r.dataset.grp; carregar(); });
    main.querySelectorAll('.ct-reg li[data-emp]').forEach(li => { li.onclick = () => abrir(li.dataset.emp); li.onkeydown = ev => { if (ev.key === 'Enter') abrir(li.dataset.emp); }; });
    main.querySelectorAll('.ct-cob li[data-emp]').forEach(li => { li.onclick = () => abrir(li.dataset.emp); li.onkeydown = ev => { if (ev.key === 'Enter') abrir(li.dataset.emp); }; });
    main.querySelectorAll('.ct-cel').forEach(b => b.onclick = () => abrir(b.dataset.emp, b.dataset.comp));
    main.querySelectorAll('.ct-lista tr[data-emp]').forEach(tr => tr.onclick = ev => { if (ev.target.closest('input')) return; abrir(tr.dataset.emp); });
    main.querySelectorAll('[data-ck]').forEach(c => c.onchange = () => { c.checked ? S.sel.add(c.dataset.ck) : S.sel.delete(c.dataset.ck); bulk(); });
    const all = $('ckAll'); if (all) { const vis = listaFiltrada().slice(0, S.limite || 300); all.checked = vis.length && vis.every(e => S.sel.has(e.id)); all.onchange = () => { vis.forEach(e => all.checked ? S.sel.add(e.id) : S.sel.delete(e.id)); render(); bulk(); }; }
    const o = $('ordem'); if (o) o.onchange = () => { S.ordem = o.value; render(); };
    main.querySelectorAll('[data-pes]').forEach(li => { const p = (S.eq.equipes.flatMap(g => g.pessoas)).find(x => x.id === li.dataset.pes);
      li.onclick = ev => { if (ev.target.closest('[data-ver]')) return; pessoa(p); }; li.onkeydown = ev => { if (ev.key === 'Enter') pessoa(p); }; });
    main.querySelectorAll('[data-ver]').forEach(b => b.onclick = ev => { ev.stopPropagation(); $('fResp').value = b.dataset.ver; $('fEquipe').value = ''; S.vista = 'empresas'; carregar(); });
    main.querySelectorAll('[data-vereq]').forEach(b => b.onclick = () => { $('fEquipe').value = b.dataset.vereq; $('fResp').value = ''; S.vista = 'empresas'; carregar(); });
    main.querySelectorAll('[data-eqnome]').forEach(b => b.onclick = ev => { ev.stopPropagation(); renomearEquipe(b.dataset.eqnome); });
    main.querySelectorAll('[data-a="novaPessoa"]').forEach(b => b.onclick = () => pessoa(null, b.dataset.eq || ''));
    main.querySelectorAll('[data-a]').forEach(b => { if (b.dataset.a !== 'novaPessoa') b.onclick = () => acao(b.dataset.a); });
    bulk();
  }
  function bulk() { const n = S.sel.size; $('bulk').hidden = !n || S.vista !== 'empresas'; $('bulkN').textContent = `${plur(n, 'empresa selecionada', 'empresas selecionadas')}`; }
  $('bulk').onclick = async ev => {
    const b = ev.target.closest('[data-bulk]'); if (!b) return;
    const k = b.dataset.bulk, ids = [...S.sel];
    if (k === 'limpar') { S.sel.clear(); render(); return; }
    if (k === 'cobranca') { cobrar(ids); return; }
    if (k === 'atribuir') { if (!S.eq) { try { S.eq = await api('/api/v20/controle/equipes'); } catch (_) {} } atribuir(ids); return; }
    const comItens = ids.filter(id => (S.dados.empresas.find(e => e.id === id) || { meses: {} }).meses[S.comp]?.itens.length);
    const marcas = [];
    ids.forEach(id => { const e = S.dados.empresas.find(x => x.id === id); const its = e ? e.meses[S.comp].itens : [];
      if (its.length && k !== 'na') its.forEach(i => marcas.push({ carteira_id: id, competencia: S.comp, item_id: i.id, status: k }));
      else marcas.push({ carteira_id: id, competencia: S.comp, item_id: '', status: k }); });
    if (await marcar(marcas, `${plur(ids.length, 'empresa marcada', 'empresas marcadas')}${comItens.length && k !== 'na' ? ` (${comItens.length} com todos os documentos)` : ''}.`)) { S.sel.clear(); bulk(); }
  };
  $('dw').addEventListener('click', async ev => {
    const st = ev.target.closest('[data-st]');
    if (st) {
      const alvo = st.dataset.alvo, novo = st.getAttribute('aria-checked') === 'true' ? '' : st.dataset.st;
      if (!alvo && !novo) { await marcar([{ carteira_id: S.aberto, competencia: S.comp, item_id: '', status: '' }]); return; }
      await marcar([{ carteira_id: S.aberto, competencia: S.comp, item_id: alvo, status: novo }]); return;
    }
    const t = ev.target.closest('[data-todos]');
    if (t) { await marcar(S.emp.meses[S.comp].itens.map(i => ({ carteira_id: S.aberto, competencia: S.comp, item_id: i.id, status: t.dataset.todos })), 'Marcado.'); return; }
    const rm = ev.target.closest('[data-rm]');
    if (rm) { lerEditor(); S.rascunho.splice(+rm.dataset.rm, 1); gaveta(); return; }
    const a = ev.target.closest('[data-a]'); if (a) acao(a.dataset.a);
  });
  $('dw').addEventListener('change', async ev => {
    const o = ev.target.closest('[data-obs]');
    if (o) { const it = S.emp.meses[S.comp].itens.find(i => i.id === o.dataset.obs); await marcar([{ carteira_id: S.aberto, competencia: S.comp, item_id: o.dataset.obs, status: it.origem === 'padrao' ? 'pendente' : it.status, obs: o.value.trim() }], 'Observação salva.'); return; }
    if (ev.target.id === 'dwNota') { const m = S.emp.meses[S.comp].mes; await marcar([{ carteira_id: S.aberto, competencia: S.comp, item_id: '', obs: ev.target.value.trim(), ...(m ? {} : {}) }], 'Nota salva.'); }
  });
  function lerEditor() {
    document.querySelectorAll('.dw-ed li[data-k]').forEach(li => { const r = S.rascunho[+li.dataset.k]; li.querySelectorAll('[data-f]').forEach(f => { r[f.dataset.f] = f.value; }); });
  }
  async function acao(a) {
    if (a === 'fechar') return fechar();
    if (a === 'importar') return abrirImport();
    if (a === 'nova') return cadastro(null);
    if (a === 'mais') { S.limite = (S.limite || 300) + 300; render(); return; }
    if (a === 'editar') { S.editando = true; S.rascunho = null; gaveta(); return; }
    if (a === 'cancelarEd') { S.editando = false; S.rascunho = null; gaveta(); return; }
    if (a === 'add') { lerEditor(); S.rascunho.push({ tipo: 'extrato', descricao: '', desde: '', ate: '' }); gaveta(); const ins = document.querySelectorAll('.dw-ed input[data-f=descricao]'); ins[ins.length - 1].focus(); return; }
    if (a === 'sugerir') {
      lerEditor();
      try { const r = await post('/api/v20/controle/itens/sugerir', { carteira_id: S.aberto }); const ja = new Set(S.rascunho.map(i => i.bank_account_id + i.tipo).filter(Boolean));
        r.itens.filter(i => !ja.has(i.bank_account_id + i.tipo)).forEach(i => S.rascunho.push(i)); toast(r.mensagem); gaveta(); } catch (e) { toast(e.message, true); }
      return;
    }
    if (a === 'salvarItens') {
      lerEditor();
      try { await post('/api/v20/controle/itens', { carteira_id: S.aberto, itens: S.rascunho.filter(i => i.descricao.trim()) }); S.editando = false; S.rascunho = null; toast('Documentos esperados salvos.'); await recarregarParcial(); }
      catch (e) { toast(e.message, true); }
      return;
    }
    if (a === 'msg') {
      try { const r = await api(`/api/v20/controle/mensagem/${enc(S.aberto)}?comp=${S.comp}`); if (!r.texto) { toast('Nada pendente para cobrar neste mês.'); return; }
        await navigator.clipboard.writeText(r.texto); toast('Mensagem copiada. Cole no WhatsApp ou e-mail do cliente.'); } catch (e) { toast(e.message || 'Não consegui copiar', true); }
      return;
    }
    if (a === 'cobrar') return cobrar([S.aberto]);
    if (a === 'cadastro') return cadastro(S.emp);
    if (a === 'nome') return abrirConfig();
    if (a === 'importarPessoas') {
      try { for (const o of S.eq.responsaveis_fora_do_cadastro) await post('/api/v20/controle/pessoa', { nome: o.nome, equipe: '', papel: 'analista' });
        toast('Pessoas trazidas para o cadastro.'); await carregar(); } catch (e) { toast(e.message, true); }
      return;
    }
  }
  function cobrar(ids) {
    const d = $('dCob');
    $('cobQuem').textContent = ids.length === 1 ? (S.dados.empresas.find(e => e.id === ids[0]) || {}).nome || '' : `${ids.length} empresas · ${rotMes(S.comp)}`;
    $('cobObs').value = '';
    $('fCob').onsubmit = async ev => { ev.preventDefault();
      try { await post('/api/v20/controle/cobranca', { carteira_ids: ids, competencia: S.comp, canal: $('cobCanal').value, obs: $('cobObs').value.trim() }); d.close(); toast('Cobrança registrada.'); S.sel.clear(); await recarregarParcial(); }
      catch (e) { toast(e.message, true); } };
    $('cobCancel').onclick = () => d.close();
    d.showModal();
  }

  /* ------------------------------------------------------------ cadastro de empresa (diálogo montado na hora) */
  function cadastro(e) {
    let d = $('dCad');
    if (!d) { d = document.createElement('dialog'); d.className = 'dialog wide'; d.id = 'dCad'; document.body.appendChild(d); }
    const v = k => esc(e ? (e[k] ?? '') : '');
    d.innerHTML = `<form method="dialog" id="fCad"><h2>${e ? 'Editar empresa da carteira' : 'Nova empresa na carteira'}</h2>
      <div class="ct-cad">
        <label class="fld">CNPJ ou CPF<input id="kDoc" value="${e ? esc(docFmt(e.documento)) : ''}" required inputmode="numeric" maxlength="18"></label>
        <label class="fld span2">Nome<input id="kNome" value="${v('nome')}" required maxlength="250"></label>
        <label class="fld">Código contábil<input id="kCod" value="${v('codigo_dominio')}" maxlength="10"></label>
        <label class="fld">Equipe<input id="kEq" value="${v('equipe')}" list="lEq" maxlength="80"></label>
        <label class="fld">Responsável<input id="kResp" value="${v('responsavel')}" list="lResp" maxlength="80"></label>
        <label class="fld">Grupo<input id="kGrp" value="${v('grupo')}" list="lGrp" maxlength="80"></label>
        <label class="fld">Regime<input id="kReg" value="${v('regime')}" list="lReg" maxlength="80"></label>
        <label class="fld">Contabilizado até<input id="kCont" type="month" value="${v('contabilizado_ate')}"></label>
        <label class="fld">Prazo próprio<small>dia do mês seguinte (vazio = padrão)</small><input id="kPrazo" type="number" min="1" max="28" value="${e && e.prazo_dia ? e.prazo_dia : ''}"></label>
        <label class="fld span2">Observação<input id="kObs" value="${v('observacao')}" maxlength="250" placeholder="Ex.: temos acesso ao sistema e aos bancos"></label>
        ${e ? `<label class="ct-inativa"><input type="checkbox" id="kInativa"> Tirar da carteira (deixou de ser cliente) — o histórico fica guardado</label>` : ''}
      </div>
      ${['equipe', 'responsavel', 'grupo', 'regime'].map((k, i) => `<datalist id="${['lEq', 'lResp', 'lGrp', 'lReg'][i]}">${(S.dados.opcoes[k] || []).map(x => `<option value="${esc(x)}">`).join('')}</datalist>`).join('')}
      <p class="err" id="kErr" hidden></p>
      <div class="dialog-actions"><button type="button" class="btn ghost" id="kCancel">Cancelar</button><button type="submit" class="btn primary">Salvar</button></div></form>`;
    $('kCancel').onclick = () => d.close();
    $('fCad').onsubmit = async ev => {
      ev.preventDefault();
      const obj = { id: e ? e.id : '', documento: $('kDoc').value, nome: $('kNome').value, codigo_dominio: $('kCod').value, equipe: $('kEq').value, responsavel: $('kResp').value,
        grupo: $('kGrp').value, regime: $('kReg').value, contabilizado_ate: $('kCont').value, prazo_dia: $('kPrazo').value, observacao: $('kObs').value, ativo: !($('kInativa') && $('kInativa').checked) };
      try { const r = await post('/api/v20/controle/empresa', obj); d.close(); toast('Cadastro salvo.'); if (!obj.ativo) fechar(); else if (!e) { S.aberto = r.id; } await recarregarParcial(); if (!e) abrir(r.id); }
      catch (x) { $('kErr').textContent = x.message; $('kErr').hidden = false; }
    };
    d.showModal();
  }

  /* ------------------------------------------------------------ importação e ajustes */
  function abrirImport() {
    const d = $('dImport'); $('iFile').value = ''; $('iPrev').innerHTML = ''; $('iOk').disabled = true;
    const enviar = async aplicar => {
      const f = $('iFile').files[0]; if (!f) return;
      const fd = new FormData(); fd.append('file', f); fd.append('aplicar', aplicar ? '1' : '0'); fd.append('por', S.por || 'importação');
      $('iPrev').innerHTML = esperaHtml(aplicar ? 'Importando…' : 'Lendo a planilha…');
      try {
        const r = await api('/api/v20/controle/importar', { method: 'POST', body: fd }), R = r.resumo;
        $('iPrev').innerHTML = `<div class="ct-imp"><p><b>${R.empresas_na_planilha}</b> ${plw(R.empresas_na_planilha, 'empresa', 'empresas')} na planilha${R.periodo ? ` · competência <b>${esc(rotMes(R.periodo))}</b>` : ''}</p>
          <ul><li>${plur(R.novas, 'nova', 'novas')} na carteira</li><li>${plur(R.atualizadas, 'já existente', 'já existentes')}: cadastro atualizado (campo vazio na planilha não apaga nada)</li>
          <li>${plur(R.situacoes, 'situação mensal', 'situações mensais')}; "Recebido" da planilha entra como <b>Conferida</b>${R.preservadas ? ` · ${plur(R.preservadas, 'preservada', 'preservadas')} porque já foram registradas no Saldovera` : ''}</li>
          <li>${plur(R.meses_historico, 'mês', 'mêses')} de evolução (só totais, para o gráfico)</li>${R.equipes.length ? `<li>Equipes: ${esc(R.equipes.join(', '))}</li>` : ''}</ul>
          ${R.avisos.length ? `<details><summary>${plur(R.avisos.length, 'aviso', 'avisos')}</summary><ul>${R.avisos.map(a => `<li>${esc(a)}</li>`).join('')}</ul></details>` : ''}
          ${r.aplicado ? '<p class="ok"><b>Importado.</b></p>' : ''}</div>`;
        $('iOk').disabled = r.aplicado; $('iOk').textContent = r.aplicado ? 'Importado' : 'Importar';
        if (r.aplicado) { S.dados = null; await carregar(); }
      } catch (e) { $('iPrev').innerHTML = `<p class="err">${esc(e.message)}</p>`; }
    };
    $('iFile').onchange = () => enviar(false);
    $('iOk').onclick = () => enviar(true);
    $('iCancel').onclick = () => d.close();
    d.showModal();
  }
  function abrirConfig() {
    const d = $('dConfig'); $('cPor').value = S.por; $('cPrazo').value = (S.dados && S.dados.config.prazo_dia) || 10; $('cErr').hidden = true;
    $('fConfig').onsubmit = async ev => { ev.preventDefault();
      try { S.por = $('cPor').value.trim(); ls('sv.por', S.por); await post('/api/v20/controle/config', { prazo_dia: +$('cPrazo').value }); d.close(); toast('Ajustes salvos.'); await recarregarParcial(); }
      catch (e) { $('cErr').textContent = e.message; $('cErr').hidden = false; } };
    $('cCancel').onclick = () => d.close();
    d.showModal();
  }

  /* ------------------------------------------------------------ topo, filtros e teclado */
  const mover = n => { S.comp = (() => { const d = new Date(+S.comp.slice(0, 4), +S.comp.slice(5, 7) - 1 + n, 1); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}`; })(); S.sel.clear(); carregar().then(() => { if (S.aberto) abrir(S.aberto); }); };
  $('mPrev').onclick = () => mover(-1); $('mNext').onclick = () => mover(1);
  $('mComp').onchange = () => { if (/^\d{4}-\d{2}$/.test($('mComp').value)) { S.comp = $('mComp').value; S.sel.clear(); carregar(); } };
  document.querySelectorAll('#vista [data-v]').forEach(b => b.onclick = () => { S.vista = b.dataset.v; S.limite = 0; carregar(); });
  let tq; $('fQ').oninput = () => { clearTimeout(tq); tq = setTimeout(carregar, 250); };
  ['fEquipe', 'fResp', 'fGrupo', 'fRegime'].forEach(id => { $(id).onchange = carregar; });
  $('fLimpar').onclick = () => { ['fQ', 'fEquipe', 'fResp', 'fGrupo', 'fRegime'].forEach(id => { $(id).value = ''; }); S.sit = ''; carregar(); };
  $('bImport').onclick = abrirImport; $('bConfig').onclick = abrirConfig; $('bNova').onclick = () => cadastro(null);
  document.addEventListener('keydown', ev => {
    if (ev.target.closest('input,select,textarea,dialog')) { if (ev.key === 'Escape' && !ev.target.closest('dialog') && S.aberto) { ev.target.blur(); fechar(); } return; }
    if (ev.key === 'Escape' && S.aberto) { fechar(); return; }
    if (S.vista !== 'empresas') return;
    const linhas = [...document.querySelectorAll('.ct-lista tr[data-emp]')];
    if (!linhas.length) return;
    if (ev.key === 'ArrowDown' || ev.key === 'ArrowUp') { ev.preventDefault(); S.foco = Math.max(0, Math.min(linhas.length - 1, S.foco + (ev.key === 'ArrowDown' ? 1 : -1)));
      linhas.forEach((l, i) => l.classList.toggle('foco', i === S.foco)); linhas[S.foco].scrollIntoView({ block: 'nearest' }); if (S.aberto) abrir(linhas[S.foco].dataset.emp); }
    else if (ev.key === 'Enter' && S.foco >= 0) abrir(linhas[S.foco].dataset.emp);
    else if (ev.key === ' ' && S.foco >= 0) { ev.preventDefault(); const id = linhas[S.foco].dataset.emp; S.sel.has(id) ? S.sel.delete(id) : S.sel.add(id); linhas[S.foco].querySelector('[data-ck]').checked = S.sel.has(id); bulk(); }
  });
  (async () => {
    try { S.csrf = (await fetch('/api/bootstrap', { credentials: 'same-origin', cache: 'no-store' }).then(r => r.json())).csrf; } catch (_) {}
    await carregar();
    const abre = qs.get('emp'); if (abre) abrir(abre);
  })();
})();
