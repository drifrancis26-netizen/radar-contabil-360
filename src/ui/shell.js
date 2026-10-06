const currency = new Intl.NumberFormat('pt-BR', { style: 'currency', currency: 'BRL' });
export const money = cents => Number.isSafeInteger(cents) ? currency.format(cents / 100) : '—';
export const escapeHtml = value => String(value ?? '').replace(/[&<>"']/g, char => ({
  '&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;', "'":'&#39;',
})[char]);
export const periodLabel = value => value ? `${value.slice(5)}/${value.slice(0,4)}` : 'período a revisar';

export function renderShell() {
  return `<main class="workspace">
    <header class="page-header"><span class="eyebrow">RADAR CONTÁBIL 360</span>
      <h1>Revisão contábil</h1><p>Carregue o Balancete e, quando disponível, o Comparativo de Movimento.</p>
      <div class="rules"><span><strong>Balancete</strong> = análise principal</span><span><strong>Comparativo</strong> = histórico e conciliação</span></div>
    </header>
    <section class="uploads" aria-label="Carregar relatórios">
      <div class="card"><label for="balance-file"><strong>1. Balancete</strong></label>
        <p>Saldo anterior e final. Informe a competência no relatório.</p>
        <input id="balance-file" type="file" accept=".csv,.xls,.xlsx" aria-describedby="file-help balance-info balance-error">
        <p id="balance-info" class="file-info" role="status">Nenhum arquivo carregado.</p>
        <p id="balance-error" class="error" role="alert"></p>
      </div>
      <div class="card"><label for="movement-file"><strong>2. Comparativo de Movimento</strong></label>
        <p>Histórico mensal com ano, para apoiar a revisão.</p>
        <input id="movement-file" type="file" accept=".csv,.xls,.xlsx" aria-describedby="file-help movement-info movement-error">
        <p id="movement-info" class="file-info" role="status">Opcional. Nenhum arquivo carregado.</p>
        <p id="movement-error" class="error" role="alert"></p>
      </div>
    </section>
    <p id="file-help" class="help">CSV UTF-8, XLS ou XLSX, até 20 MB. Dados processados neste navegador.</p>
    <div id="review" aria-live="polite"></div>
    <section class="card" id="chart-section" hidden><h2>Maiores saldos analíticos</h2>
      <p>Fonte: Balancete. Débitos positivos e créditos negativos; redutoras podem ter sinal diferente da natureza do grupo.</p>
      <div class="chart"><canvas id="balances-chart" role="img" aria-label="Maiores saldos por nome de conta; valores disponíveis na tabela de revisão"></canvas></div>
    </section>
    <footer>Alertas são indicadores para revisão, não prova de irregularidade. Esta etapa não salva fechamentos nem inclui login ou banco central.</footer>
  </main>`;
}

const statuses = {
  matched: 'Conciliada', divergent: 'Divergência identificada; revisar', review: 'Revisar período ou sinal',
  'missing-balance': 'Sem conta no Balancete; revisar', 'missing-movement': 'Sem conta no Comparativo; revisar',
};

export function renderReview(model) {
  if (!model.rows.length) return '<section class="card empty"><h2>Comece pelo Balancete</h2><p>Após carregar, as contas e os indicadores para revisão aparecem aqui.</p></section>';
  const r = model.result;
  const resultStatus = r.status === 'matched' ? 'Linha explícita e recomposição conciliadas.'
    : r.status === 'divergent' ? `Divergência identificada: ${money(r.difference)}; revisar resultado informado e recomposição.`
    : r.status === 'recomposed' ? 'Recomposição assinada, sem linha explícita para conciliar.'
    : 'Revisar: recomposição não confirmada. O valor informado, se disponível, é preservado.';
  const warnings = model.warnings.map(text => `<li>${escapeHtml(text)}</li>`).join('');
  const rows = model.rows.map(row => {
    const b = row.balance, m = row.movement, c = row.reconciliation;
    const balance = !b ? '—' : b.signKnown ? `${money(Math.abs(b.final))} ${b.final < 0 ? 'C' : 'D'}` : `${escapeHtml(b.raw.final)} (sinal a revisar)`;
    const movement = c?.movement !== null && c?.movement !== undefined ? money(c.movement)
      : m?.movements[model.period] !== undefined ? `${money(m.movements[model.period])} (original)` : '—';
    return `<tr${b?.synthetic ? ' class="synthetic"' : ''}>
      <td>${escapeHtml(row.code)}</td><td>${escapeHtml(row.name)}${b?.synthetic ? ' <small>(sintética)</small>' : ''}</td>
      <td>${balance}</td><td>${money(c?.variation)}</td><td>${movement}</td><td>${money(c?.difference)}</td>
      <td class="${row.nature?.status === 'inverted' ? 'attention' : ''}">${escapeHtml(row.nature?.message ?? 'Exige Balancete')}</td>
      <td>${escapeHtml(c ? statuses[c.status] : model.balance ? 'Carregue o Comparativo para conciliar.' : 'Exige Balancete')}</td>
    </tr>`;
  }).join('');
  return `${warnings ? `<aside class="notice"><strong>Antes de concluir a revisão</strong><ul>${warnings}</ul></aside>` : ''}
    ${!model.balance ? '<p class="notice">Comparativo carregado: somente histórico. Saldos e natureza exigem Balancete.</p>' : ''}
    <section class="summary" aria-label="Resumo da revisão">
      <div class="card"><h2>Contas para revisar</h2><strong class="metric">${model.pending}</strong><p>Indicadores de saldo, classificação ou conciliação.</p></div>
      <div class="card"><h2>Contas conciliadas</h2><strong class="metric">${model.matched}</strong><p>Saldo anterior + movimento = saldo final.</p></div>
      <div class="card result"><h2>Resultado · ${escapeHtml(periodLabel(model.period))}</h2><strong class="metric">${money(r.value)}</strong>
        <p>${escapeHtml(resultStatus)}</p><small>Informado: ${money(r.explicit)} · Recomposto: ${money(r.recomposed)}</small></div>
    </section>
    <section class="card"><h2>Contas e pendências · ${escapeHtml(periodLabel(model.period))}</h2>
      <p>Os valores originais são mantidos no relatório. Saldos D/C vêm do Balancete; movimentos só são normalizados quando há evidência do sinal.</p>
      <div class="table-scroll" tabindex="0" role="region" aria-label="Tabela de revisão contábil">
      <table><caption>Revisão por conta, com origem e status</caption><thead><tr>
        <th scope="col">Conta</th><th scope="col">Descrição</th><th scope="col">Saldo final · Balancete</th><th scope="col">Variação do saldo</th>
        <th scope="col">Movimento · mês</th><th scope="col">Diferença</th><th scope="col">Natureza · Balancete</th><th scope="col">Conciliação</th>
      </tr></thead><tbody>${rows}</tbody></table></div>
    </section>`;
}
