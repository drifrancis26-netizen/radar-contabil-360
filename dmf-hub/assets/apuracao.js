var plur = window.plur || function (n, um, varios) { return n + ' ' + (Number(n) === 1 ? um : varios); }; window.plur = plur;
/* Saldovera v2.0.0 — Apuração estimada do IRPJ e da CSLL (Lucro Real). Somente leitura dos relatórios;
   grava apenas a configuração da empresa e os ajustes que o contador confirmar. Nada vira guia ou lançamento. */
(function () {
  'use strict';
  const $ = id => document.getElementById(id);
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const enc = encodeURIComponent;
  const BRL = new Intl.NumberFormat('pt-BR', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  const money = v => { if (v === null || v === undefined || v === '') return '—'; const n = Number(v); if (!isFinite(n)) return '—'; return (n < 0 ? '−R$ ' : 'R$ ') + BRL.format(Math.abs(n)); };
  const S = { csrf: '', cid: '', d: null, per: '' };
  const toast = (m, e) => { if (window.SVToast) { window.SVToast(m, e ? 'erro' : 'ok'); return; } const t = $('toast'); if (!t) return; t.textContent = m; t.className = 'toast' + (e ? ' err' : ''); t.setAttribute('role', e ? 'alert' : 'status'); t.hidden = false; t.onclick = () => { t.hidden = true; }; };
  const URL = () => '/api/v20/company/' + enc(S.cid) + '/apuracao';
  async function api(path, opts = {}) {
    const r = await fetch(path, { method: opts.method || 'GET', credentials: 'same-origin', cache: 'no-store',
      headers: Object.assign({ 'x-dmf-csrf': S.csrf }, opts.json ? { 'content-type': 'application/json' } : {}), body: opts.json ? JSON.stringify(opts.json) : undefined });
    const j = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(typeof j.detail === 'string' ? j.detail : 'Não foi possível concluir.');
    return j;
  }

  async function boot() {
    S.csrf = (await fetch('/api/bootstrap', { credentials: 'same-origin', cache: 'no-store' }).then(r => r.json())).csrf;
    S.cid = window.DMF && window.DMF.cid; if (!S.cid) return;
    await load();
  }
  async function load(per) {
    $('vazio').hidden = false; if (window.SVEstado) window.SVEstado($('vazio'), 'carregando', { texto: 'Carregando a apuração…' });
    try { S.d = await api(URL() + (per ? '?periodo=' + enc(per) : '')); } catch (e) {
      // b1: erro em box proprio (#erro), com "Tentar novamente" — nunca mais escrito em #vazio.
      $('vazio').hidden = true; $('conteudo').hidden = true; $('erro').hidden = false;
      if (window.SVEstado) window.SVEstado($('erro'), 'erro', { titulo: 'Não foi possível abrir a apuração', texto: e.message, tentar: () => load(per) }); else $('erro').textContent = e.message;
      $('selPer').closest('label').hidden = true; $('btnPrint').disabled = true; $('btnPrint').title = 'Nada para imprimir ainda'; return; }   // v3.0.155: sem dados, nada de seletor vazio nem impressão em branco
    $('erro').hidden = true; $('erro').innerHTML = '';
    $('selPer').closest('label').hidden = false; $('btnPrint').disabled = false; $('btnPrint').title = '';
    S.per = S.d.periodo || '';
    render();
  }

  function render() {
    const d = S.d;
    $('selPer').innerHTML = d.periodos.length ? d.periodos.map(p => `<option value="${esc(p.key)}"${p.key === d.periodo ? ' selected' : ''}>${esc(p.label)}${p.completo ? '' : ' (incompleto)'}</option>`).join('') : '<option>Sem período</option>';
    $('selPer').disabled = !d.periodos.length;
    const forma = d.formas[d.forma] || d.forma;
    const av = [`<p class="ap-selo"><b>Estimativa para revisão</b> · ${esc(d.config.forma ? forma : forma + ' (padrão: escolha na Configuração)')} · nada aqui vira guia ou lançamento.</p>`]
      .concat((d.avisos || []).map(a => `<p class="ap-aviso${/^Simulação/.test(a) ? ' sim' : ''}">${esc(a)}</p>`));
    $('avisos').innerHTML = av.join('');
    if (d.vazio || !d.calculo) {
      $('vazio').hidden = false; $('vazio').textContent = d.vazio || 'Sem dados para apurar.';
      // v3.0.138: o aviso leva direto à importação (antes não havia botão)
      if (/Comparativo|Balancete/.test($('vazio').textContent)) {
        const p = document.createElement('p'); p.className = 'ap-vazio-acao';
        p.innerHTML = `<a class="btn primary small" href="/radar?c=${enc(S.cid)}#importar">Importar Comparativo ou Balancete</a>`;
        $('vazio').appendChild(p);
      }
      $('conteudo').hidden = true; renderCfg(); return;
    }
    $('vazio').hidden = true; $('conteudo').hidden = false;
    const c = d.calculo;
    $('tTotal').textContent = money(c.total); $('tIrpj').textContent = money(c.irpj.a_pagar); $('tCsll').textContent = money(c.csll.a_pagar); $('tLair').textContent = money(d.lucro_antes);
    $('tFonte').textContent = `${d.rotulo} · ${d.fonte}`;
    const tab = (t, m) => `<div class="ap-col"><h3>${t}</h3><table class="ap-t"><tbody>${m.map(x => `<tr class="${/^=/.test(x.rotulo) ? 'tot' : ''}"><td>${esc(x.rotulo)}</td><td class="num">${money(x.valor)}</td></tr>`).join('')}</tbody></table></div>`;
    $('mem').innerHTML = tab('IRPJ', c.irpj.memoria) + tab('CSLL', c.csll.memoria);
    const e = d.estimativa_mes;
    $('boxEst').hidden = !e;
    if (e) {
      $('estSub').textContent = `${e.mes}: base presumida pela atividade da Configuração. Compare com o acumulado acima (balancete de suspensão ou redução): recolhe-se o menor.`;
      $('est').innerHTML = `<table class="ap-t"><tbody>${e.memoria.map(x => `<tr><td>${esc(x.rotulo)}</td><td class="num">${money(x.valor)}</td></tr>`).join('')}<tr class="tot"><td>= Estimativa do mês pela receita</td><td class="num">${money(e.total)}</td></tr></tbody></table>`;
    }
    renderAjustes(); renderCfg();
  }

  function renderAjustes() {
    const d = S.d, T = d.tipos, TR = d.tributos;
    $('ajTipo').innerHTML = Object.entries(T).map(([k, v]) => `<option value="${k}">${esc(v)}</option>`).join('');
    $('ajTrib').innerHTML = Object.entries(TR).map(([k, v]) => `<option value="${k}">${esc(v)}</option>`).join('');
    const sug = d.sugestoes || [];
    $('sug').innerHTML = sug.length ? `<h3 class="ap-h3">${plur(sug.length, 'sugestão', 'sugestões')} pelo nome das contas</h3><ul class="ap-list">${sug.map((x, i) => `<li>
        <div><b>${esc(x.descricao)}</b> <span class="muted small">conta ${esc(x.conta)} · ${esc(T[x.tipo])}</span><small>${esc(x.motivo)}</small></div>
        <div class="ap-acts"><input aria-label="Valor de ${esc(x.descricao)}" data-sv="${i}" value="${esc(BRL.format(Number(x.valor)))}" inputmode="decimal">
          <button type="button" class="btn ghost small" data-ok="${i}">Confirmar</button><button type="button" class="btn link small" data-no="${i}">Descartar</button></div></li>`).join('')}</ul>` : '';
    const aj = d.ajustes || [];
    const conf = aj.filter(a => a.status === 'confirmada'), desc = aj.filter(a => a.status === 'descartada');
    $('aj').innerHTML = (conf.length ? `<h3 class="ap-h3">No cálculo</h3><ul class="ap-list">${conf.map(a => `<li><div><b>${esc(a.descricao)}</b> <span class="muted small">${esc(T[a.tipo])} · ${esc(TR[a.tributo])}${a.conta ? ' · conta ' + esc(a.conta) : ''}</span></div>
        <div class="ap-acts"><span class="num">${money(a.valor)}</span><button type="button" class="btn link small" data-del="${esc(a.id)}">Desfazer</button></div></li>`).join('')}</ul>` : (sug.length ? '' : '<p class="muted small">Nenhum ajuste neste período.</p>'))
      + (desc.length ? `<details class="ap-desc"><summary>${plur(desc.length, 'sugestão descartada', 'sugestões descartadas')}</summary><ul class="ap-list">${desc.map(a => `<li><div>${esc(a.descricao)}</div><div class="ap-acts"><button type="button" class="btn link small" data-del="${esc(a.id)}">Voltar a sugerir</button></div></li>`).join('')}</ul></details>` : '');
    const envia = async (json, msg) => { try { await api(URL() + '/ajustes', { method: 'POST', json: Object.assign({ periodo: S.per }, json) }); toast(msg); load(S.per); } catch (e) { toast(e.message, true); } };
    $('sug').querySelectorAll('[data-ok]').forEach(b => b.onclick = () => { const x = sug[+b.dataset.ok]; envia({ tipo: x.tipo, tributo: x.tributo, descricao: x.descricao, conta: x.conta, valor: $('sug').querySelector(`[data-sv="${b.dataset.ok}"]`).value, sugerida: true }, 'Ajuste confirmado.'); });
    $('sug').querySelectorAll('[data-no]').forEach(b => b.onclick = () => { const x = sug[+b.dataset.no]; envia({ tipo: x.tipo, tributo: x.tributo, descricao: x.descricao, conta: x.conta, valor: '0', sugerida: true, descartar: true }, 'Sugestão descartada.'); });
    document.querySelectorAll('[data-del]').forEach(b => b.onclick = async () => {
      const a = (d.ajustes || []).find(x => x.id === b.dataset.del);
      const voltar = b.textContent.trim() === 'Voltar a sugerir';
      const desc = a ? a.descricao : '';
      const msg = voltar ? `Voltar a sugerir "${desc}"${a ? ' (' + money(a.valor) + ')' : ''}? A sugestão volta a aparecer na lista.` : `Desfazer o ajuste "${desc}"${a ? ' (' + money(a.valor) + ')' : ''}? Ele sai do cálculo.`;
      if (!(await SVConfirma(msg))) return;
      try { await api(URL() + '/ajustes/' + enc(b.dataset.del) + '/excluir', { method: 'POST' }); toast(voltar ? `“${desc}” voltou a ser sugerida.` : `Ajuste “${desc}” desfeito.`); load(S.per); } catch (e) { toast(e.message, true); } });
    $('fAj').onsubmit = ev => { ev.preventDefault(); envia({ tipo: $('ajTipo').value, tributo: $('ajTrib').value, descricao: $('ajDesc').value, valor: $('ajVal').value }, 'Ajuste incluído.'); };
  }

  function renderCfg() {
    const d = S.d, c = d.config, box = $('cfg');
    const num = v => BRL.format(Number(v || 0));
    box.innerHTML = `<h2 id="cfgT">Configuração da apuração</h2>
      <form id="fCfg" class="ap-form ap-form4">
        <fieldset class="ap-w"><legend>Forma de apuração do Lucro Real</legend>${Object.entries(d.formas).map(([k, v]) => `<label class="ap-rad"><input type="radio" name="forma" value="${k}"${(c.forma || 'trimestral') === k ? ' checked' : ''}> ${esc(v)}</label>`).join('')}</fieldset>
        <label class="fld">Alíquota da CSLL<select id="cAliq">${d.aliquotas_csll.map(a => `<option value="${a}"${a === c.aliq_csll ? ' selected' : ''}>${a}%${a === '9' ? ' (regra geral)' : a === '15' ? ' (seguradoras, corretoras…)' : ' (bancos)'}</option>`).join('')}</select></label>
        <label class="fld">Atividade (estimativa mensal)<select id="cAtiv">${Object.entries(d.atividades).map(([k, v]) => `<option value="${k}"${k === c.atividade ? ' selected' : ''}>${esc(v)}</option>`).join('')}</select></label>
        <label class="fld">Presunção do IRPJ (%)<input id="cPi" inputmode="decimal" value="${esc(String(c.pres_irpj).replace('.', ','))}"></label>
        <label class="fld">Presunção da CSLL (%)<input id="cPc" inputmode="decimal" value="${esc(String(c.pres_csll).replace('.', ','))}"></label>
        <label class="fld">Saldo de prejuízo fiscal (Parte B)<input id="cPj" inputmode="decimal" value="${esc(num(c.prejuizo))}"></label>
        <label class="fld">Saldo de base negativa da CSLL<input id="cBn" inputmode="decimal" value="${esc(num(c.base_negativa))}"></label>
        <p class="muted small ap-w">Percentuais básicos do art. 15 da Lei 9.249/1995; troque se a empresa tiver regra própria. A LC 224/2025 alterou os percentuais para a receita acima de R$ 5 milhões por ano e está em discussão na Justiça: confira antes de usar a estimativa pela receita.</p>
        <div class="ap-w"><button class="btn primary small">Salvar configuração</button> <button type="button" class="btn link small" id="cFechar">Fechar</button></div>
      </form>`;
    $('cAtiv').onchange = () => { $('cPi').value = ''; $('cPc').value = ''; };
    $('cFechar').onclick = () => abrirCfg(false);
    $('fCfg').onsubmit = async ev => {
      ev.preventDefault();
      const f = ev.target;
      try {
        await api(URL() + '/config', { method: 'POST', json: { forma: f.forma.value, aliq_csll: $('cAliq').value, atividade: $('cAtiv').value, pres_irpj: $('cPi').value, pres_csll: $('cPc').value, prejuizo: $('cPj').value, base_negativa: $('cBn').value } });
        toast('Configuração salva.'); abrirCfg(false); load();
      } catch (e) { toast(e.message, true); }
    };
    if (!c.forma && !S.cfgVista) { S.cfgVista = true; abrirCfg(true); }
  }
  function abrirCfg(v) { $('cfg').hidden = !v; $('btnCfg').setAttribute('aria-expanded', String(v)); if (v) $('cfg').scrollIntoView({ block: 'nearest' }); }

  $('btnCfg').onclick = () => abrirCfg($('cfg').hidden);
  $('selPer').onchange = e => load(e.target.value);
  $('btnPrint').onclick = () => window.print();
  boot();
})();
