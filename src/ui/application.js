import { Chart, registerables } from 'chart.js';
import { ReportError } from '../core/parser/report.js';
import { loadReportFile } from './upload.js';
import { createViewModel } from './view-model.js';
import { balanceChartConfig } from './chart.js';
import { renderShell, renderReview, periodLabel } from './shell.js';

Chart.register(...registerables);

export function mountApplication(root) {
  root.innerHTML = renderShell();
  const state = { balance: null, movement: null };
  let chart = null;
  let disposed = false;
  const bindings = [];
  const render = () => {
    const model = createViewModel(state.balance, state.movement);
    root.querySelector('#review').innerHTML = renderReview(model);
    chart?.destroy();
    chart = null;
    root.querySelector('#chart-section').hidden = model.chartItems.length === 0;
    if (model.chartItems.length) chart = new Chart(root.querySelector('#balances-chart'), balanceChartConfig(model.chartItems));
  };
  for (const kind of ['balance', 'movement']) {
    const input = root.querySelector(`#${kind}-file`);
    const info = root.querySelector(`#${kind}-info`);
    const error = root.querySelector(`#${kind}-error`);
    const onChange = async () => {
      const file = input.files?.[0];
      if (!file) return;
      input.disabled = true;
      error.textContent = '';
      info.textContent = 'Lendo relatório…';
      input.setAttribute('aria-busy', 'true');
      try {
        const report = await loadReportFile(file, kind);
        if (disposed) return;
        state[kind] = report;
        info.textContent = `${file.name} · ${report.accounts.length} contas · ${kind === 'balance' ? periodLabel(report.period) : `${report.periods.length} meses`}`;
        render();
      } catch (failure) {
        if (disposed) return;
        error.textContent = failure instanceof ReportError ? failure.message : 'Não foi possível processar o relatório. Revise o arquivo e tente novamente.';
        info.textContent = state[kind] ? 'O relatório anterior foi mantido.' : 'Nenhum relatório válido carregado.';
      } finally {
        input.disabled = false;
        input.removeAttribute('aria-busy');
        input.value = '';
      }
    };
    input.addEventListener('change', onChange);
    bindings.push(() => input.removeEventListener('change', onChange));
  }
  render();
  return () => { disposed = true; chart?.destroy(); bindings.forEach(remove => remove()); };
}
