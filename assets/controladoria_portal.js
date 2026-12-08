/* Saldovera v3.0.148 — painel do administrador do Portal do cliente (publicar meses, convidar, limitar). */
(function () {
  'use strict';
  window.CTPortal = { abrir };
  async function abrir({ api, esc, toast, nomeMes, cid }) {
    const U = '/api/v21/portal/' + encodeURIComponent(cid);
    let d; try { d = await api(U); } catch (e) { toast(e.message, true); return; }
    let dlg = document.getElementById('dlgPortal'); if (dlg) dlg.remove();
    dlg = document.createElement('dialog'); dlg.id = 'dlgPortal'; dlg.className = 'ct-portal';
    document.body.appendChild(dlg);
    const desenha = () => {
      dlg.innerHTML = `<style>.ct-portal{width:min(760px,94vw);border:1px solid var(--line-strong);border-radius:14px;padding:22px 24px;background:var(--surface);color:var(--ink)}.ct-portal h2{margin:0 0 4px;font:500 22px var(--display)}.ct-portal h3{margin:18px 0 8px;font-size:14px}
        .ct-portal table{width:100%;border-collapse:collapse;font-size:13px}.ct-portal td,.ct-portal th{padding:6px 8px;border-bottom:1px solid var(--line);text-align:left}.ct-portal input[type=text],.ct-portal input[type=email]{min-height:34px;border:1px solid var(--line-strong);border-radius:8px;padding:4px 8px;background:var(--surface);color:var(--ink);width:100%;box-sizing:border-box}
        .ct-portal .linha{display:flex;gap:8px;align-items:center;flex-wrap:wrap}.ct-portal .ck{display:flex;gap:6px;align-items:center}.ct-portal .muted{color:var(--muted);font-size:12px}</style>
        <h2>Portal do cliente</h2><p class="muted">O cliente entra com e-mail e senha, vê só os meses que você publicar e só as seções marcadas. Para limitar um gestor que já tem outros acessos, use “Manter só esta empresa”.</p>
        <p><a class="btn link" href="/portal?c=${encodeURIComponent(cid)}" target="_blank" rel="noopener">Ver como o cliente vê →</a></p>
        <h3>Meses publicados</h3><div style="max-height:230px;overflow:auto"><table><thead><tr><th>Mês</th><th>Publicado</th><th>Mensagem para o gestor (opcional)</th></tr></thead><tbody>
        ${d.meses.length ? d.meses.map(m => `<tr><td>${esc(nomeMes(m.mes))}${m.tem_dados ? '' : ' <span class="muted">(sem dados)</span>'}</td><td><input type="checkbox" data-pub="${m.mes}" ${m.publicado ? 'checked' : ''} ${m.tem_dados || m.publicado ? '' : 'disabled'} aria-label="Publicar ${esc(nomeMes(m.mes))}"></td>
        <td><input type="text" data-msg="${m.mes}" maxlength="1500" value="${esc(m.mensagem)}" ${m.publicado ? '' : 'disabled'} placeholder="Ex.: Resultado puxado pela reforma do 3º andar"></td></tr>`).join('') : '<tr><td colspan="3" class="muted">Importe o Balancete/Razão do sistema contábil para ter meses.</td></tr>'}</tbody></table></div>
        <h3>O que o cliente enxerga</h3><div class="linha">${d.todas_secoes.map(s => `<label class="ck"><input type="checkbox" data-sec="${s.id}" ${d.secoes.includes(s.id) ? 'checked' : ''}> ${esc(s.nome)}</label>`).join('')}</div>
        <h3>Acessos</h3><table><tbody>${d.clientes.length ? d.clientes.map(c => `<tr><td>${esc(c.nome)}<br><span class="muted">${esc(c.email)} · ${c.pendente ? 'convite pendente' : c.ativo ? 'ativo' : 'bloqueado'}${c.ultimo_acesso ? ' · último acesso ' + esc(c.ultimo_acesso.slice(0, 10)) : ''}</span></td>
        <td style="text-align:right">${c.empresas > 1 ? `<button type="button" class="btn ghost small" data-exclusivo="${esc(c.id)}">Manter só esta empresa</button> ` : ''}<button type="button" class="btn ghost small" data-tirar="${c.id}">Tirar desta empresa</button> <button type="button" class="btn ghost small" data-bloq="${c.id}" data-a="${c.ativo ? 0 : 1}">${c.ativo ? 'Bloquear usuário' : 'Reativar'}</button></td></tr>`).join('') : '<tr><td class="muted">Nenhum cliente com acesso.</td></tr>'}</tbody></table>
        <div class="linha" style="margin-top:10px"><input type="text" id="ptNome" placeholder="Nome do gestor" style="flex:1"><input type="email" id="ptMail" placeholder="E-mail" style="flex:1.4"><button type="button" class="btn primary small" id="ptConv">Convidar</button></div>
        <div id="ptLink" class="muted" style="margin-top:8px"></div><div style="text-align:right;margin-top:14px"><button type="button" class="btn ghost" id="ptFecha">Fechar</button></div>`;
      const q = (s, f) => dlg.querySelectorAll(s).forEach(f), post = (u, j) => api(U + u, { method: 'POST', json: j });
      const salva = async (fn) => { try { await fn(); d = await api(U); desenha(); } catch (e) { toast(e.message, true); } };
      q('[data-pub]', c => c.onchange = () => salva(() => post('/meses', { mes: c.dataset.pub, publicado: c.checked, mensagem: (dlg.querySelector(`[data-msg="${c.dataset.pub}"]`) || {}).value || '' })));
      q('[data-msg]', i => i.onchange = () => salva(() => post('/meses', { mes: i.dataset.msg, publicado: true, mensagem: i.value })));
      q('[data-sec]', c => c.onchange = () => salva(() => post('/secoes', { secoes: [...dlg.querySelectorAll('[data-sec]:checked')].map(x => x.dataset.sec) })));
      q('[data-exclusivo]', b => b.onclick = async () => { if (!(await SVConfirma('Remover o acesso deste gestor a todas as outras empresas?\n\nEle continua com acesso só a esta empresa.'))) return; salva(() => post('/clientes/' + encodeURIComponent(b.dataset.exclusivo), { somente_esta_empresa: true })); });
      q('[data-tirar]', b => b.onclick = async () => { if (!(await SVConfirma('Tirar o acesso deste cliente a esta empresa?\n\nEle deixa de ver os resultados publicados.'))) return; salva(() => post('/clientes/' + b.dataset.tirar, { acesso: false })); });
      q('[data-bloq]', b => b.onclick = () => salva(() => post('/clientes/' + b.dataset.bloq, { ativo: b.dataset.a === '1' })));
      dlg.querySelector('#ptConv').onclick = async () => { try { const r = await post('/clientes', { nome: dlg.querySelector('#ptNome').value, email: dlg.querySelector('#ptMail').value });
        d = await api(U); desenha(); dlg.querySelector('#ptLink').innerHTML = r.email_enviado ? 'Convite enviado por e-mail.' : (r.link ? 'E-mail não enviado (' + esc(r.motivo) + '). Mande este link ao cliente (vale 72 h, uso único): <br><input type="text" readonly value="' + esc(r.link) + '" onclick="this.select()">' : esc(r.motivo)); } catch (e) { toast(e.message, true); } };
      dlg.querySelector('#ptFecha').onclick = () => dlg.close();
    };
    desenha(); dlg.showModal();
  }
})();
