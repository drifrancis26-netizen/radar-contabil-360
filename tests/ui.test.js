import { readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';
import { parseReport } from '../src/core/parser/report.js';
import { createViewModel } from '../src/ui/view-model.js';
import { renderShell, renderReview } from '../src/ui/shell.js';
import { balanceChartConfig } from '../src/ui/chart.js';

const report = (filename, kind) => parseReport(readFileSync(new URL(`../fixtures/${filename}.csv`,import.meta.url),'utf8'),{kind,filename:`${filename}.csv`});
describe('interface de revisão', () => {
  it('mantém identidade, regras e uploads rotulados', () => {
    const html = renderShell();
    expect(html).toContain('RADAR CONTÁBIL 360');
    expect(html).toMatch(/Balancete[\s\S]*análise principal/);
    expect(html).toMatch(/Comparativo[\s\S]*histórico e conciliação/);
    expect(html).toContain('for="balance-file"');
    expect(html).toContain('for="movement-file"');
    expect(html).toContain('role="alert"');
  });
  it('mostra resultado reconciliado e pendências das fontes corretas', () => {
    const model = createViewModel(report('balancete','balance'),report('comparativo','movement'));
    expect(model.result.value).toBe(190000);
    expect(model.rows.find(a=>a.code==='1.2').nature.status).toBe('inverted');
    expect(model.rows.find(a=>a.code==='1').reconciliation.status).toBe('divergent');
    expect(renderReview(model)).toContain('Possível conta virada');
    expect(renderReview(model)).toContain('Divergência identificada');
  });
  it('Comparativo isolado mostra apenas histórico, sem gráfico patrimonial nem conta virada', () => {
    const model = createViewModel(null,report('comparativo','movement'));
    expect(model.chartItems).toEqual([]);
    expect(model.rows.every(a=>!a.balance && !a.nature)).toBe(true);
    expect(model.pending).toBe(model.rows.length);
    expect(model.result.recomposed).toBeNull();
    const html = renderReview(model);
    expect(html).not.toContain('Possível conta virada');
    expect(html).toContain('Exige Balancete');
  });
  it('escapa nomes de contas não confiáveis em todas as saídas HTML', () => {
    const balance = report('balancete','balance');
    balance.accounts[1].name = '<img src=x onerror=alert(1)>';
    const html = renderReview(createViewModel(balance,null));
    expect(html).not.toContain('<img');
    expect(html).toContain('&lt;img');
  });
  it('eixo categórico do gráfico tem nomes, com valores assinados', () => {
    const config = balanceChartConfig([{label:'Caixa',value:10000},{label:'Fornecedores',value:-5000}]);
    expect(config.data.labels).toEqual(['Caixa','Fornecedores']);
    expect(config.data.datasets[0].data).toEqual([100,-50]);
    expect(config.options.scales.x.type).toBe('category');
  });
});
