/* Saldovera v3.0.192 — número que conta até o valor (Magic UI › number-ticker e AnimateKit › counting-number,
   reescritos sem biblioteca; ver REFERENCIAS_VISUAIS.md).
   Onde: indicadores do Radar e da Controladoria. O número parte de zero e chega ao valor em 0,45 s com desaceleração.
   Garantias: o texto final é exatamente o que a tela escreveu (o valor nunca é recalculado aqui); só roda quando o
   indicador aparece ou muda; com "reduzir movimento" não roda; se algo falhar, o número fica como estava. */
(function () {
  if (window.__svMov) return; window.__svMov = 1;
  const SEL = '.kpi-value, .ct-kpi b.num';
  const calmo = () => { try { return matchMedia('(prefers-reduced-motion: reduce)').matches; } catch (_) { return false; } };
  const rodando = new WeakSet();
  const RE = /^(\D*?)(\d{1,3}(?:\.\d{3})*|\d+)(,\d+)?(\D*)$/;          // "R$ 9,61 mi", "−1.728,51", "3,8%"
  const br = (v, dec) => v.toLocaleString('pt-BR', { minimumFractionDigits: dec, maximumFractionDigits: dec });
  function contar(el) {
    if (rodando.has(el) || calmo() || document.hidden) return;
    const fim = el.textContent, m = RE.exec(fim.trim());
    if (!m || el.children.length || el.dataset.svNum === fim) return;
    el.dataset.svNum = fim;
    const alvo = parseFloat(m[2].replace(/\./g, '') + (m[3] || '').replace(',', '.'));
    if (!isFinite(alvo) || alvo === 0) return;
    const dec = m[3] ? m[3].length - 1 : 0, t0 = performance.now(), DUR = 450;
    rodando.add(el);
    el.style.minWidth = el.getBoundingClientRect().width + 'px';      // a largura não dança enquanto conta
    const passo = t => {
      const p = Math.min(1, (t - t0) / DUR), e = 1 - Math.pow(2, -10 * p);   // desaceleração exponencial
      if (p < 1 && el.isConnected) { el.textContent = m[1] + br(alvo * e, dec) + m[4]; requestAnimationFrame(passo); }
      else { el.textContent = fim; el.style.minWidth = ''; rodando.delete(el); }
    };
    requestAnimationFrame(passo);
  }
  const varrer = raiz => { try { if (raiz.matches && raiz.matches(SEL)) contar(raiz); raiz.querySelectorAll && raiz.querySelectorAll(SEL).forEach(contar); } catch (_) {} };
  const iniciar = () => {
    varrer(document.body);
    new MutationObserver(ms => { for (const mu of ms) for (const n of mu.addedNodes) if (n.nodeType === 1) varrer(n); })
      .observe(document.body, { childList: true, subtree: true });
  };
  // v3.0.193 — Magic UI › magic-card: posição do ponteiro dentro do cartão, para o clarão do hover (padrao.css)
  const CARTOES = '.ctl-card,.al,.kpi,a.tool,.ct-card[role=button],.ct-card[tabindex]';
  let quadro = 0;
  document.addEventListener('pointermove', ev => {
    if (ev.pointerType !== 'mouse' || quadro) return;
    quadro = requestAnimationFrame(() => {
      quadro = 0;
      const c = ev.target && ev.target.closest && ev.target.closest(CARTOES);
      if (!c) return;
      const r = c.getBoundingClientRect();
      c.style.setProperty('--mx', (ev.clientX - r.left) + 'px'); c.style.setProperty('--my', (ev.clientY - r.top) + 'px');
    });
  }, { passive: true });
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', iniciar); else iniciar();
})();
