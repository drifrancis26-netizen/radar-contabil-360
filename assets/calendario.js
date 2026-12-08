var plur = window.plur || function (n, um, varios) { return n + ' ' + (Number(n) === 1 ? um : varios); }; window.plur = plur;
/* Saldovera v2.0.0 — Calendário contábil do escritório. As datas vêm calculadas do servidor (regras federais
   com feriados); aqui o escritório marca entregue / não se aplica por empresa, ajusta a data de uma competência
   e liga, desliga ou cria obrigações (estaduais e municipais entram como obrigação própria). */
(function () {
  'use strict';
  const $ = id => document.getElementById(id);
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const MESES = ['janeiro', 'fevereiro', 'março', 'abril', 'maio', 'junho', 'julho', 'agosto', 'setembro', 'outubro', 'novembro', 'dezembro'];
  const SEM = ['domingo', 'segunda', 'terça', 'quarta', 'quinta', 'sexta', 'sábado'];
  const S = { csrf: '', d: null, ano: 0, mes: 0, dia: '', aberto: new Set(), filtro: '' };
  const toast = (m, e) => { if (window.SVToast) { window.SVToast(m, e ? 'erro' : 'ok'); return; } const t = $('toast'); if (!t) return; t.textContent = m; t.className = 'toast' + (e ? ' err' : ''); t.setAttribute('role', e ? 'alert' : 'status'); t.hidden = false; t.onclick = () => { t.hidden = true; }; };
  const iso = d => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
  const br = s => `${s.slice(8, 10)}/${s.slice(5, 7)}`;
  const cap = t => t.charAt(0).toUpperCase() + t.slice(1);
  const brLongo = s => { const d = new Date(s + 'T12:00'); return cap(`${SEM[d.getDay()]}, ${d.getDate()} de ${MESES[d.getMonth()]}`); };
  async function post(path, json) {
    const r = await fetch(path, { method: 'POST', credentials: 'same-origin', headers: { 'content-type': 'application/json', 'x-dmf-csrf': S.csrf }, body: JSON.stringify(json) });
    const j = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(typeof j.detail === 'string' ? j.detail : 'Não foi possível salvar.');
    return j;
  }

  async function boot() {
    S.csrf = (await fetch('/api/bootstrap', { credentials: 'same-origin', cache: 'no-store' }).then(r => r.json())).csrf;
    const h = new Date(); S.ano = h.getFullYear(); S.mes = h.getMonth();
    await load();
  }
  async function load() {
    $('dias').setAttribute('aria-busy', 'true');
    const ini = new Date(S.ano, S.mes, 1), fim = new Date(S.ano, S.mes + 1, 0);
    const hoje = new Date(); const de = new Date(Math.min(ini.getTime() - 7 * 864e5, hoje.getTime() - 120 * 864e5));
    const ate = new Date(fim.getTime() + 7 * 864e5);
    const r = await fetch(`/api/v20/calendario?de=${iso(de)}&ate=${iso(ate)}`, { credentials: 'same-origin', cache: 'no-store' });
    S.d = r.ok ? await r.json() : null;
    if (!S.d) { $('dias').removeAttribute('aria-busy'); if (window.SVEstado) window.SVEstado($('itens'), 'erro', { titulo: 'Não foi possível abrir o calendário', texto: 'Confira a conexão e tente de novo.', tentar: () => load() }); else $('itens').innerHTML = '<p class="muted">Não foi possível abrir o calendário.</p>'; return; }
    $('aviso').textContent = S.d.aviso;
    const mesAtual = S.d.hoje.slice(0, 7) === `${S.ano}-${String(S.mes + 1).padStart(2, '0')}`;
    if (!S.dia || S.dia.slice(0, 7) !== `${S.ano}-${String(S.mes + 1).padStart(2, '0')}`) {
      const prox = itens().find(i => i.data >= (mesAtual ? S.d.hoje : iso(ini)) && i.data.slice(0, 7) === iso(ini).slice(0, 7));
      S.dia = prox ? prox.data : (mesAtual ? S.d.hoje : iso(ini));
    }
    render();
  }
  // filtro por empresa: o item continua, só com as empresas que batem
  function itens() {
    const f = S.filtro.trim().toUpperCase();
    return (S.d ? S.d.itens : []).map(i => {
      if (!f) return i;
      const e = i.empresas.filter(x => x.nome.toUpperCase().includes(f));
      return e.length ? Object.assign({}, i, { empresas: e, pendentes: e.filter(x => !x.status).length, atrasada: i.data < S.d.hoje && i.data >= S.d.inicio && e.some(x => !x.status) }) : null;
    }).filter(Boolean);
  }
  const estado = i => i.atrasada ? 's-atr' : i.pendentes ? 's-pend' : 's-ok';

  function render() {
    $('dias').removeAttribute('aria-busy');
    $('mTit').textContent = cap(`${MESES[S.mes]} de ${S.ano}`);
    const L = itens(), fer = new Set(S.d.feriados), hoje = S.d.hoje;
    const ini = new Date(S.ano, S.mes, 1), cel = [];
    for (let k = 0; k < ini.getDay(); k++) cel.push('<div class="cal-d fora" aria-hidden="true"></div>');
    const ult = new Date(S.ano, S.mes + 1, 0).getDate();
    for (let d = 1; d <= ult; d++) {
      const dt = iso(new Date(S.ano, S.mes, d)), wd = new Date(S.ano, S.mes, d).getDay();
      const doDia = L.filter(i => i.data === dt);
      const cls = ['cal-d', wd === 0 || wd === 6 || fer.has(dt) ? 'nao-util' : '', dt === hoje ? 'hoje' : '', dt === S.dia ? 'sel' : ''].filter(Boolean).join(' ');
      const rot = `${d} de ${MESES[S.mes]}${fer.has(dt) ? ', feriado' : ''}${doDia.length ? ', ' + plur(doDia.length, 'prazo', 'prazos') : ''}`;
      cel.push(`<button type="button" role="gridcell" class="${cls}" data-dia="${dt}" aria-label="${esc(rot)}" aria-pressed="${dt === S.dia}"><span class="n">${d}</span>${doDia.slice(0, 3).map(i => `<span class="chip ${estado(i)}">${esc(i.nome.split(' — ')[0].replace('Contribuições previdenciárias (DARF da DCTFWeb)', 'INSS'))}</span>`).join('')}${doDia.length > 3 ? `<span class="mais">+${doDia.length - 3}</span>` : ''}<span class="cal-conta">${doDia.length ? plur(doDia.length, 'prazo', 'prazos') : ''}</span></button>`);
    }
    // b4: semanas como role=row (display:contents mantem a grade de 7 colunas).
    const semanas = []; for (let i = 0; i < cel.length; i += 7) semanas.push('<div role="row" class="cal-linha">' + cel.slice(i, i + 7).join('') + '</div>');
    $('dias').innerHTML = semanas.join('');
    const lm = $('listaMes');
    if (lm) { const doMes = L.filter(i => i.data.slice(0, 7) === `${S.ano}-${String(S.mes + 1).padStart(2, '0')}`);
      lm.innerHTML = doMes.length ? `<h3 class="cal-h3">Prazos de ${MESES[S.mes]} de ${S.ano}</h3><ul>${doMes.map(i => `<li><b>${br(i.data)}</b> · ${esc(i.nome)} · ${i.pendentes ? plur(i.pendentes, 'pendente', 'pendentes') : 'concluído'}</li>`).join('')}</ul>` : ''; }
    $('dias').querySelectorAll('[data-dia]').forEach(b => b.onclick = () => { S.dia = b.dataset.dia; render(); });
    const atr = L.filter(i => i.atrasada);
    $('atrasadas').innerHTML = atr.length ? `<details class="cal-atr"><summary>${plur(atr.length, 'prazo vencido', 'prazos vencidos')} sem entrega marcada</summary>${atr.map(card).join('')}</details>` : '';
    const doDia = L.filter(i => i.data === S.dia && !i.atrasada);
    $('diaT').textContent = brLongo(S.dia) + (fer.has(S.dia) ? ' · feriado' : '');
    const seguintes = doDia.length ? [] : L.filter(i => i.data > S.dia && i.pendentes).slice(0, 4);
    $('itens').innerHTML = doDia.length ? doDia.map(card).join('') : `<p class="muted small">Nenhum prazo neste dia.</p>${seguintes.length ? `<h3 class="cal-h3">Próximos com pendência</h3>${seguintes.map(card).join('')}` : ''}`;
    ligar();
  }

  function card(i) {
    const k = `${i.obrig}|${i.competencia}`, aberto = S.aberto.has(k);
    const ent = i.empresas.filter(e => e.status === 'entregue').length, na = i.empresas.filter(e => e.status === 'nao_se_aplica').length;
    return `<article class="cal-it ${estado(i)}" data-k="${esc(k)}">
      <header><span class="dt">${br(i.data)}</span><div><b>${esc(i.nome)}</b><small>${esc(i.rotulo_comp)} · ${esc(i.tipo)}${i.ajustada ? ' · data ajustada pelo escritório' : ''}</small></div>
        <span class="prog">${i.pendentes ? plur(i.pendentes, 'pendente', 'pendentes') : 'concluído'}<small>${ent} de ${i.empresas.length - na} ${i.empresas.length - na === 1 ? 'entregue' : 'entregues'}</small></span></header>
      ${i.nota ? `<p class="nota">${esc(i.nota)}</p>` : ''}
      <button type="button" class="btn link small" data-abre="${esc(k)}" aria-expanded="${aberto}">${aberto ? 'Fechar empresas' : `Ver ${plur(i.empresas.length, 'empresa', 'empresas')}`}</button>
      ${aberto ? `<ul class="cal-emp">${i.empresas.map(e => `<li><span>${esc(e.nome)}</span>
        <span class="acts"><label><input type="checkbox" data-st="entregue" data-c="${esc(e.id)}" ${e.status === 'entregue' ? 'checked' : ''}> entregue</label>
        <label><input type="checkbox" data-st="nao_se_aplica" data-c="${esc(e.id)}" ${e.status === 'nao_se_aplica' ? 'checked' : ''}> não se aplica</label></span></li>`).join('')}</ul>
        <form class="cal-aj" data-aj="${esc(k)}"><label>Data desta competência <input type="date" value="${esc(i.data)}" required></label><button class="btn ghost small">Ajustar</button>${i.ajustada ? '<button type="button" class="btn link small" data-volta>Voltar à regra</button>' : ''}</form>` : ''}
    </article>`;
  }

  function ligar() {
    document.querySelectorAll('[data-abre]').forEach(b => b.onclick = () => { const k = b.dataset.abre; S.aberto.has(k) ? S.aberto.delete(k) : S.aberto.add(k); render(); });
    document.querySelectorAll('.cal-it [data-st]').forEach(cb => cb.onchange = async () => {
      const [obrig, competencia] = cb.closest('.cal-it').dataset.k.split('|');
      try { await post('/api/v20/calendario/marca', { company_id: cb.dataset.c, obrig, competencia, status: cb.checked ? cb.dataset.st : '' }); await load(); }
      catch (e) { cb.checked = !cb.checked; toast(e.message, true); }
    });
    document.querySelectorAll('form.cal-aj').forEach(f => {
      const [obrig, competencia] = f.dataset.aj.split('|');
      f.onsubmit = async ev => { ev.preventDefault(); try { await post('/api/v20/calendario/obrigacao/' + encodeURIComponent(obrig), { competencia, data: f.querySelector('input').value }); toast('Data ajustada para esta competência.'); S.dia = f.querySelector('input').value; await load(); } catch (e) { toast(e.message, true); } };
      const v = f.querySelector('[data-volta]'); if (v) v.onclick = async () => { try { await post('/api/v20/calendario/obrigacao/' + encodeURIComponent(obrig), { competencia, data: '' }); await load(); } catch (e) { toast(e.message, true); } };
    });
  }

  function renderObr() {
    const O = S.d.obrigacoes;
    const REG = ['Lucro Real', 'Lucro Presumido', 'Simples Nacional'];
    const regs = o => o.regimes.map(r => ({ real_anual: 'Real anual', real_trimestral: 'Real trimestral' })[r] || r).filter(Boolean).filter(r => r !== 'Outro / confirmar').join(', ');
    $('obr').innerHTML = `<h2 id="obrT">Obrigações do escritório</h2>
      <p class="muted small">Desligue o que o escritório não acompanha. Obrigações estaduais e municipais (ICMS, EFD ICMS/IPI, ISS) mudam por local: cadastre-as abaixo.</p>
      <ul class="cal-cat">${O.map(o => `<li><label><input type="checkbox" data-on="${esc(o.id)}" ${o.ativo ? 'checked' : ''} ${o.propria ? 'disabled' : ''}> <b>${esc(o.nome)}</b></label><small>${esc(o.tipo)} · ${esc(o.per)}${o.propria ? '' : ' · ' + esc(regs(o))}${o.nota ? ' · ' + esc(o.nota) : ''}</small>${o.propria ? `<button type="button" class="btn link small" data-rm="${esc(o.id)}">Excluir</button>` : ''}</li>`).join('')}</ul>
      <form class="cal-nova" id="fNova"><h3>Nova obrigação mensal</h3>
        <label class="fld">Nome<input id="nNome" maxlength="80" required placeholder="ex.: ISS — Salvador"></label>
        <label class="fld">Tipo<select id="nTipo"><option value="pagamento">pagamento</option><option value="declaração">declaração</option></select></label>
        <label class="fld">Vence no dia<input id="nDia" type="number" min="1" max="28" required value="10"></label>
        <label class="fld">Do<select id="nAlvo"><option value="1">mês seguinte</option><option value="2">segundo mês seguinte</option></select></label>
        <label class="fld">Se não for dia útil<select id="nAj"><option value="antecipa">antecipa</option><option value="prorroga">prorroga</option><option value="nenhum">mantém</option></select></label>
        <fieldset class="fld"><legend>Regimes</legend>${REG.map(r => `<label class="rg"><input type="checkbox" name="nReg" value="${esc(r)}" checked> ${esc(r)}</label>`).join('')}</fieldset>
        <div><button class="btn primary small">Incluir</button></div></form>`;
    $('obr').querySelectorAll('[data-on]').forEach(cb => cb.onchange = async () => { try { await post('/api/v20/calendario/obrigacao/' + cb.dataset.on, { ativo: cb.checked }); await load(); renderObr(); } catch (e) { toast(e.message, true); } });
    $('obr').querySelectorAll('[data-rm]').forEach(b => b.onclick = async () => { if (!(await SVConfirma('Excluir esta obrigação e as marcações dela?'))) return; try { await post('/api/v20/calendario/proprias/' + encodeURIComponent(b.dataset.rm) + '/excluir', {}); await load(); renderObr(); } catch (e) { toast(e.message, true); } });
    $('fNova').onsubmit = async ev => {
      ev.preventDefault();
      const regimes = [...document.querySelectorAll('input[name=nReg]:checked')].map(x => x.value);
      try { await post('/api/v20/calendario/proprias', { nome: $('nNome').value, tipo: $('nTipo').value, dia: $('nDia').value, alvo: $('nAlvo').value, ajuste: $('nAj').value, regimes }); toast('Obrigação incluída.'); await load(); renderObr(); }
      catch (e) { toast(e.message, true); }
    };
  }

  $('mAnt').onclick = () => { S.mes--; if (S.mes < 0) { S.mes = 11; S.ano--; } S.dia = ''; load(); };
  $('mProx').onclick = () => { S.mes++; if (S.mes > 11) { S.mes = 0; S.ano++; } S.dia = ''; load(); };
  $('mHoje').onclick = () => { const h = new Date(); S.ano = h.getFullYear(); S.mes = h.getMonth(); S.dia = ''; load(); };
  $('fEmp').oninput = e => { S.filtro = e.target.value; if (S.d) render(); };
  $('btnObr').onclick = () => { const o = $('obr'); o.hidden = !o.hidden; $('btnObr').setAttribute('aria-expanded', String(!o.hidden)); if (!o.hidden && S.d) renderObr(); };
  boot();
})();
