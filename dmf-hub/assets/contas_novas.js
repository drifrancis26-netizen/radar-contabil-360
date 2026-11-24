/* Saldovera v3.0.58 — contas contábeis novas (ainda não existem no sistema contábil).
   SVContasNovas.abrir({ descricao, alvo }) abre a janela: escolha o grupo (conta sintética), o Saldovera sugere o próximo
   código reduzido e a próxima classificação livres; nada repete o plano. A conta analítica criada já pode ser usada.
   Na mesma janela: as contas criadas e o TXT para importar o plano no sistema contábil (antes dos lançamentos). */
(function () {
  'use strict';
  if (window.SVContasNovas) return;
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const norm = s => String(s || '').normalize('NFD').replace(/[̀-ͯ]/g, '').toUpperCase();
  const css = `#cnDlg{width:min(860px,94vw)}#cnDlg .cn-g{display:grid;grid-template-columns:1fr 1fr;gap:12px 16px;margin:12px 0}
#cnDlg label{display:flex;flex-direction:column;gap:4px;font-size:var(--fs-sm,13px);color:var(--ink-2)}#cnDlg .sp{grid-column:1/-1}
#cnDlg input,#cnDlg select{font:inherit;padding:8px 10px;border:1px solid var(--line);border-radius:var(--r-md,8px);background:var(--surface);color:var(--ink)}
#cnDlg .cn-l{max-height:220px;overflow:auto;border:1px solid var(--line);border-radius:var(--r-md,8px);margin-top:8px}
#cnDlg table{width:100%;border-collapse:collapse;font-size:var(--fs-sm,13px)}#cnDlg td,#cnDlg th{padding:6px 10px;border-bottom:1px solid var(--line);text-align:left}
#cnDlg .tag{white-space:nowrap;font-size:11px;padding:2px 8px;border-radius:99px;background:var(--brand-soft);color:var(--brand)}#cnDlg .tag.ok{background:var(--surface-2,#eee);color:var(--muted)}
#cnDlg .cn-bar{display:flex;gap:10px;align-items:center;flex-wrap:wrap;margin-top:10px}#cnDlg .err{color:var(--danger,#b42318)}
#cnConf{border:1px solid var(--warn,#b54708);background:var(--warn-soft,#fffaeb);border-radius:var(--r-md,8px);padding:10px 12px;margin:10px 0}
#cnConf[hidden]{display:none!important}#cnConf .cn-l{max-height:260px;background:var(--surface)}#cnConf td.m{color:var(--muted);font-size:12px}`;
  const st = document.createElement('style'); st.textContent = css; document.head.appendChild(st);
  const d = document.createElement('dialog'); d.id = 'cnDlg'; d.className = 'dialog'; d.setAttribute('aria-labelledby', 'cnT');
  d.innerHTML = `<form method="dialog" id="cnF"><h2 id="cnT">Criar conta contábil nova</h2>
    <p class="small muted">Para conta que ainda não existe no sistema contábil. O código reduzido e a classificação não repetem nenhuma conta do plano.
      A conta já pode ser usada no Saldovera; antes de importar os lançamentos, importe no sistema contábil o arquivo das contas novas.</p>
    <div class="cn-g">
      <label class="sp">Grupo (conta sintética)<input id="cnBusca" placeholder="Filtrar: fornecedores, 2.1.1.03.03…" autocomplete="off"><select id="cnPai" size="5"></select></label>
      <label class="sp">Descrição<input id="cnDesc" maxlength="60" autocomplete="off" placeholder="Ex.: NOME DO FORNECEDOR LTDA"></label>
      <label>Código reduzido<input id="cnCode" inputmode="numeric" maxlength="7" autocomplete="off"></label>
      <label>Classificação<input id="cnCls" autocomplete="off"></label>
      <label>Tipo<select id="cnTipo"><option value="A">Analítica (recebe lançamentos)</option><option value="S">Sintética (grupo)</option></select></label>
    </div>
    <div id="cnConf" hidden></div>
    <p id="cnErr" class="err small" hidden></p>
    <div class="cn-bar"><button value="ok" class="btn primary" id="cnOk">Criar conta</button></div>
    <h3 style="margin-top:18px">Contas novas <span class="muted" id="cnQt"></span></h3>
    <div class="cn-l" id="cnLista"></div>
    <div class="cn-bar"><button type="button" class="btn primary" id="cnTxt">Baixar TXT para o sistema contábil</button>
      <label style="flex-direction:row;align-items:center"><input type="checkbox" id="cnTodas"> incluir as que já foram</label>
      <span class="small muted">Leiaute do plano do sistema contábil: reduzido;classificação;S/A;descrição</span></div>
    <div class="dialog-actions"><button value="cancel" class="btn ghost" formnovalidate>Fechar</button></div></form>`;
  const S = { csrf: '', sint: [], alvo: null };
  const $ = id => document.getElementById(id);
  const cid = () => window.DMF && window.DMF.cid;
  const A = () => '/api/v22/company/' + encodeURIComponent(cid()) + '/contas-novas';
  async function api(p, o = {}) {
    if (!S.csrf || o._repetido) S.csrf = (await fetch('/api/bootstrap', { credentials: 'same-origin', cache: 'no-store' }).then(r => r.json())).csrf;
    const h = { ...(o.json ? { 'content-type': 'application/json' } : {}), ...(o.method && o.method !== 'GET' ? { 'x-dmf-csrf': S.csrf } : {}) };
    const r = await fetch(p, { credentials: 'same-origin', cache: 'no-store', method: o.method || 'GET', headers: h, body: o.json ? JSON.stringify(o.json) : undefined });
    const b = await r.json().catch(() => ({}));
    // v3.0.63: sessão vencida ou token trocado → renova e repete uma vez (o pedido rejeitado não gravou nada)
    if ((r.status === 401 || r.status === 403) && !o._repetido && /sess[aã]o/i.test(String(b.detail || ''))) return api(p, { ...o, _repetido: true });
    if (!r.ok) throw new Error(r.status === 401 || r.status === 403 ? 'A sessão expirou e não foi possível renová-la. Aperte F5 para recarregar a página.' : (typeof b.detail === 'string' ? b.detail : 'Não foi possível concluir'));
    return b;
  }
  const erro = m => { $('cnErr').textContent = m || ''; $('cnErr').hidden = !m; };
  function grupos() {
    const q = norm($('cnBusca').value).trim().split(/\s+/).filter(Boolean), v = $('cnPai').value;
    const L = S.sint.filter(s => q.every(t => norm(s.class_code + ' ' + s.description + ' ' + s.code).includes(t))).slice(0, 300);
    $('cnPai').innerHTML = L.map(s => `<option value="${esc(s.class_code)}"${s.class_code === v ? ' selected' : ''}>${esc(s.class_code)} · ${esc(s.description)}</option>`).join('');
  }
  function lista(cs) {
    const pend = cs.filter(c => !c.exportada_em).length;
    $('cnQt').textContent = cs.length ? `${cs.length} · ${pend} a enviar` : '';
    $('cnLista').innerHTML = cs.length ? `<table><thead><tr><th>Reduzido</th><th>Classificação</th><th>Tipo</th><th>Descrição</th><th></th><th></th></tr></thead><tbody>${cs.map(c => `<tr>
      <td><b>${esc(c.code)}</b></td><td>${esc(c.class_code)}</td><td>${c.tipo}</td><td>${esc(c.descricao)}</td>
      <td>${c.exportada_em ? '<span class="tag ok">já foi para o sistema contábil</span>' : '<span class="tag">a enviar</span>'}</td>
      <td>${c.exportada_em ? '' : `<button type="button" class="lnk" data-del="${esc(c.code)}">excluir</button>`}</td></tr>`).join('')}</tbody></table>`
      : '<p class="small muted" style="padding:10px">Nenhuma conta criada ainda.</p>';
    $('cnLista').querySelectorAll('[data-del]').forEach(b => b.onclick = async () => {
      try { await api(A() + '/' + encodeURIComponent(b.dataset.del), { method: 'DELETE' }); await carregar(); } catch (e) { erro(e.message); }
    });
  }
  // v3.0.98: contas novas que não batem com o plano reimportado do sistema contábil (código ou classificação usados lá por outra conta)
  const ACAO = { criar: 'criar com novo código', usar: 'usar a conta do sistema contábil', reclassificar: 'nova classificação', confirmada: 'já está no sistema contábil', manual: 'corrigir à mão' };
  async function conferir() {
    const box = $('cnConf'); let r;
    try { r = await api(A() + '/conferir-dominio'); } catch (_) { box.hidden = true; return; }
    const L = r.acoes || [];
    if (!L.length) { box.hidden = true; return; }
    box.hidden = false;
    box.innerHTML = `<b>${r.conflitos ? `${r.conflitos} conta(s) nova(s) não batem com o plano importado do sistema contábil` : 'Contas novas já criadas no sistema contábil com outra classificação'}</b>
      <p class="small">${r.conflitos ? 'O sistema contábil usou esses códigos (ou classificações) para outras contas, e os lançamentos que usaram estas contas caíram nas contas do sistema contábil. A correção troca o código em todas as regras do Saldovera; as que precisam ser criadas voltam para o TXT abaixo. Lançamentos já importados no sistema contábil: exclua lá e gere o TXT de novo.' : 'O Saldovera passa a usar a classificação do sistema contábil.'}</p>
      <div class="cn-l"><table><thead><tr><th>Era</th><th>Fica</th><th>O que fazer</th><th>Conta</th></tr></thead><tbody>${L.map(a => `<tr>
      <td>${esc(a.de)}<div class="small muted">${esc(a.classe_de)}</div></td><td><b>${esc(a.para || '—')}</b><div class="small muted">${esc(a.classe_para)}</div></td>
      <td>${esc(ACAO[a.acao] || a.acao)}</td><td>${esc(a.descricao)}<div class="small muted">${esc(a.motivo)}</div></td></tr>`).join('')}</tbody></table></div>
      <div class="cn-bar"><button type="button" class="btn primary" id="cnConfOk">Corrigir agora</button></div>`;
    $('cnConfOk').onclick = async () => {
      if (!(await SVConfirma(`Aplicar as ${L.length} correção(ões)? As regras do Saldovera passam a usar os códigos da coluna "Fica".`))) return;
      try {
        const x = await api(A() + '/realinhar', { method: 'POST', json: { confirmar: true } });
        erro(''); await carregar();
        const t = document.getElementById('toast'); if (t) { t.textContent = `${x.aplicadas} conta(s) corrigida(s). ${x.a_enviar ? `Baixe o TXT e importe no sistema contábil as ${x.a_enviar} conta(s) a enviar antes de gerar os lançamentos de novo.` : ''}`; t.className = 'toast'; t.hidden = false; setTimeout(() => { t.hidden = true; }, 8000); }
      } catch (e) { erro(e.message); }
    };
  }
  async function carregar() { const r = await api(A()); S.sint = r.sinteticas; grupos(); lista(r.contas); await conferir(); }
  async function sugerir() {
    const p = $('cnPai').value; if (!p) return;
    try { const r = await api(A() + '?pai=' + encodeURIComponent(p)); $('cnCode').value = r.sugestao.code; $('cnCls').value = r.sugestao.class_code; erro(''); }
    catch (e) { erro(e.message); }
  }
  function ligar() {
    document.body.appendChild(d);
    $('cnBusca').addEventListener('input', grupos);
    $('cnPai').addEventListener('change', sugerir);
    $('cnF').addEventListener('submit', async ev => {
      if (ev.submitter && ev.submitter.value === 'cancel') return;
      ev.preventDefault();
      try {
        const r = await api(A(), { method: 'POST', json: { code: $('cnCode').value.trim(), class_code: $('cnCls').value.trim(), tipo: $('cnTipo').value, descricao: $('cnDesc').value } });
        const c = r.conta, dl = $('contas') && $('contas').tagName === 'DATALIST' ? $('contas') : null;   // v3.0.139: na Conciliação 'contas' é outra coisa
        if (c.analytical && dl && ![...dl.options].some(o => o.value === c.code)) { const o = document.createElement('option'); o.value = c.code; o.textContent = `${c.class_code} · ${c.description}`; dl.appendChild(o); }
        window.dispatchEvent(new CustomEvent('sv:conta-nova', { detail: c }));
        if (S.alvo && c.analytical) { S.alvo.value = c.code; S.alvo.dispatchEvent(new Event('input', { bubbles: true })); S.alvo.dispatchEvent(new Event('change', { bubbles: true })); S.alvo = null; }
        $('cnDesc').value = ''; erro(''); await carregar(); await sugerir();
        const t = document.getElementById('toast'); if (t) { t.textContent = `Conta ${c.code} · ${c.description} criada. Lembre de importar o TXT das contas novas no sistema contábil.`; t.className = 'toast'; t.hidden = false; setTimeout(() => { t.hidden = true; }, 5000); }
      } catch (e) { erro(e.message); }
    });
    $('cnTxt').addEventListener('click', async () => {
      if (!S.csrf) S.csrf = (await fetch('/api/bootstrap', { credentials: 'same-origin', cache: 'no-store' }).then(x => x.json())).csrf;
      const r = await fetch(A() + '/dominio.txt?todas=' + ($('cnTodas').checked ? 1 : 0), { credentials: 'same-origin', cache: 'no-store', headers: { 'x-dmf-csrf': S.csrf } });
      if (!r.ok) { const b = await r.json().catch(() => ({})); return erro(b.detail || 'Não foi possível gerar'); }
      const blob = await r.blob(), n = (/filename="([^"]+)"/.exec(r.headers.get('content-disposition') || '') || [])[1] || 'contas_novas.txt';
      const a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = n; document.body.appendChild(a); a.click(); a.remove();
      setTimeout(() => URL.revokeObjectURL(a.href), 3000); erro(''); await carregar();
    });
  }
  window.SVContasNovas = {
    async abrir(o = {}) {
      if (!d.isConnected) ligar();
      if (!cid()) return;
      S.alvo = o.alvo || null; erro('');
      $('cnDesc').value = String(o.descricao || '').toUpperCase().slice(0, 60); $('cnCode').value = $('cnCls').value = ''; $('cnTipo').value = 'A';
      try { await carregar(); } catch (e) { erro(e.message); }
      d.showModal(); setTimeout(() => $('cnBusca').focus(), 30);
    },
    async pendentes() { try { return (await api(A())).pendentes; } catch (_) { return 0; } },
    async conflitos() { try { return (await api(A() + '/conferir-dominio')).conflitos; } catch (_) { return 0; } },
  };
})();
