import { describe, expect, it } from 'vitest';
import { renderShell } from '../src/ui/shell.js';

describe('caracterização do scaffold antes da refatoração', () => {
  it('renderiza a identidade e mantém a distinção entre as duas fontes', () => {
    // As mesmas invariantes verificadas no main.js original agora exercitam
    // a função extraída, sem depender da organização dos módulos.
    const html = renderShell();
    expect(html).toContain('RADAR CONTÁBIL 360');
    expect(html).toMatch(/Balancete[\s\S]*análise principal/);
    expect(html).toMatch(/Comparativo[\s\S]*histórico e conciliação/);
  });
});
