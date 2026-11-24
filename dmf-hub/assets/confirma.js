/* Saldovera v3.0.193 — Confirmação com a cara do Saldovera (substitui a caixa cinza do navegador).
   Roteiro "ux-copy" (anthropics/knowledge-work-plugins): a pergunta diz a ação, a consequência vem embaixo e o botão
   leva o nome da ação ("Excluir", "Remover"), não "OK". Ação que apaga fica em vermelho e o foco começa em "Cancelar".
   Uso: if (!(await SVConfirma('Excluir a conta X?\n\nNão dá para desfazer.'))) return;
   Sem <dialog> no navegador, cai na confirmação nativa. Esc e clique fora cancelam. */
(function () {
  if (window.SVConfirma && !window.SVConfirma.provisoria) return;
  const esc = s => String(s == null ? '' : s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const VERBOS = /^(Excluir|Apagar|Remover|Tirar|Desfazer|Limpar|Cancelar|Restaurar|Substituir|Reabrir|Enviar|Importar|Registrar|Aprovar|Gerar|Marcar|Desmarcar|Fechar|Aplicar|Trocar|Voltar|Atualizar|Zerar|Desligar|Ligar|Sair)\b/i;
  const PERIGO = /^(Excluir|Apagar|Remover|Tirar|Limpar|Zerar|Substituir)\b/i;
  window.SVConfirma = function (msg, op) {
    op = op || {};
    const texto = String(msg == null ? '' : msg).trim();
    if (!window.HTMLDialogElement) return Promise.resolve(window.confirm(texto));
    const partes = texto.split(/\n\s*\n/), titulo = partes.shift() || 'Confirmar?', resto = partes;
    const v = VERBOS.exec(titulo);
    const acao = op.acao || (v ? v[1].charAt(0).toUpperCase() + v[1].slice(1).toLowerCase() : 'Confirmar');
    const perigo = op.perigo != null ? !!op.perigo : PERIGO.test(titulo);
    const manter = op.cancelar || (acao === 'Cancelar' ? 'Voltar' : 'Cancelar');
    return new Promise(resolve => {
      const d = document.createElement('dialog');
      d.className = 'sv-conf'; d.setAttribute('aria-labelledby', 'svConfT');
      d.innerHTML = `<form method="dialog" class="sv-conf-f"><h2 id="svConfT">${esc(titulo)}</h2>${resto.map(p => `<p>${esc(p).replace(/\n/g, '<br>')}</p>`).join('')}
        <div class="sv-conf-b"><button type="submit" value="nao" class="btn">${esc(manter)}</button><button type="submit" value="sim" class="btn ${perigo ? 'danger' : 'primary'}">${esc(acao)}</button></div></form>`;
      document.body.appendChild(d);
      d.addEventListener('click', e => { if (e.target === d) d.close('nao'); });
      d.addEventListener('close', () => { const ok = d.returnValue === 'sim'; d.remove(); resolve(ok); });
      d.showModal();
      const b = d.querySelector(perigo ? 'button[value=nao]' : 'button[value=sim]'); if (b) b.focus();
    });
  };
  const st = document.createElement('style');
  st.textContent = `.sv-conf{border:1px solid var(--line,#e6e2d8);border-radius:var(--r-card,16px);padding:0;width:min(460px,calc(100% - 32px));background:var(--surface,#fff);color:var(--ink,#12242b);box-shadow:var(--shadow-pop,0 24px 60px -20px rgba(0,0,0,.35))}
.sv-conf::backdrop{background:rgba(12,20,32,.5);backdrop-filter:none}
.sv-conf-f{padding:24px 24px 20px;margin:0}.sv-conf h2{margin:0 0 8px;font:600 19px/1.3 var(--display,inherit);letter-spacing:-.01em;text-wrap:balance}
.sv-conf p{margin:0 0 8px;font-size:14px;line-height:1.5;color:var(--ink-2,#3b4a50);overflow-wrap:anywhere}
.sv-conf-b{display:flex;justify-content:flex-end;gap:8px;margin-top:18px;flex-wrap:wrap}.sv-conf-b .btn{min-height:38px;padding:8px 16px}
.sv-conf .btn.danger{background:var(--neg,#b42318);border-color:var(--neg,#b42318);color:var(--on-neg,#fff)}
@media (max-width:480px){.sv-conf-b{flex-direction:column-reverse}.sv-conf-b .btn{width:100%}}`;
  document.head.appendChild(st);
})();
