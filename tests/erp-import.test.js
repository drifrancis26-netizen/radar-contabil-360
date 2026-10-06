import * as XLSX from 'xlsx';
import { describe, expect, it } from 'vitest';
import { parseMoney, parseReport } from '../src/core/parser/report.js';
import { monthlyResult } from '../src/core/analytics/analysis.js';
import { analyzeNature } from '../src/core/accounting/accounts.js';
import { reconcile } from '../src/core/reconciliation/reconcile.js';
import { buildDashboard } from '../src/core/analytics/dashboard.js';
import { createLocalStore, compareClosing, reviewKey } from '../src/storage/local.js';

// Synthetic layout reproducing the exported workbook structure, never customer data.
const dcFormat = '#,##0.00"d";#,##0.00"c";#,##0.00';
function workbook(rows, kind, formats = {}) {
  const sheet = XLSX.utils.aoa_to_sheet(rows);
  for (const [address, format] of Object.entries(formats)) if (sheet[address]) sheet[address].z = format;
  const book = XLSX.utils.book_new();
  XLSX.utils.book_append_sheet(book, sheet, kind);
  return XLSX.write(book, { type: 'array', bookType: 'xlsx' });
}
const balanceRows = () => [
  ['Empresa:', 'Empresa Sintética'],
  ['Período:', '01/01/2026 - 28/02/2026'],
  ['Código', 'Classificação', '', 'Descrição da conta', '', '', 'Saldo Anterior', '', 'Débito', '', 'Crédito', '', 'Saldo Atual'],
  [1, '1', '', 'ATIVO', '', '', 200, '', 2145603801.97, '', 2145603651.97, '', 350],
  [2, '1.1', '', 'Caixa', '', '', 200, '', 200, '', 50, '', 350],
  [3, '1.2', '', 'Banco', '', '', 0, '', 0, '', 50, '', -50],
  ['RESUMO DO BALANCETE'],
  ['ATIVO', '', '', '', '', '', '', 200, '', 200, 50, '', 350],
  ['CONTAS DEVEDORAS', '', '', '', '', '', '', 200, '', 200, 50, '', 350],
  ['Sistema licenciado para ERP de teste'],
];
const movementRows = () => [
  ['Empresa:', 'Empresa Sintética'],
  ['Período:', '01/01/2026 - 28/02/2026'],
  ['Código', 'Classificação', 'Descrição', '', '', '', new Date(Date.UTC(2026, 0, 31)), new Date(Date.UTC(2026, 1, 28)), 'Saldo acumulado'],
  [1, '1', 'ATIVO', '', '', '', 50, 100, 150],
  [2, '1.1', 'Caixa', '', '', '', 50, 100, 150],
  [3, '3', 'CONTAS DE RESULTADO - RECEITAS', '', '', '', -200, -300, -500],
  [4, '3.1', 'Vendas', '', '', '', -200, -300, -500],
  [5, '4', 'CONTAS DE RESULTADOS - CUSTOS E DESPESAS', '', '', '', 50, 70, 120],
  [6, '4.1', 'Aluguel', '', '', '', 50, 70, 120],
  ['RESUMO DO BALANCETE'],
  ['ATIVO', '', '', '', '', '', 50, 100, 150],
  ['CONTAS DEVEDORAS', '', '', '', '', '', 50, 100, 150],
  ['RESULTADO DO MES', '', '', '', '', '', -150, -230, -380],
  ['RESULTADO DO EXERCÍCIO', '', '', '', '', '', -150, -380, -380],
  ['Sistema licenciado para ERP de teste'],
];
function movementBytes(rows = movementRows()) {
  const formats = {};
  for (let row = 3; row < rows.length; row++) for (const col of ['G', 'H']) formats[`${col}${row + 1}`] = dcFormat;
  return workbook(rows, 'movement', formats);
}

describe('compatibilidade monetária do Excel', () => {
  it.each([[2145603801.97, 214560380197], [10914375.670000002, 1091437567],
    [141643823.26000002, 14164382326], [-65936369.79999999, -6593636980]])(
    'aceita apenas resíduo de ponto flutuante em %s', (value, cents) => {
      expect(parseMoney(value)).toMatchObject({ cents, original: value });
    });
  it.each([1.005, -1.005, 2145603801.971, 100.0001])('ainda rejeita precisão monetária real extra: %s', value => {
    expect(() => parseMoney(value)).toThrow();
  });
});

describe('layout de exportação contábil com rodapé', () => {
  it('lê valores grandes e ignora resumos, sem duplicar contas', () => {
    const report = parseReport(workbook(balanceRows(), 'balance', { G5: dcFormat, M5: dcFormat, G6: dcFormat, M6: dcFormat }), { kind: 'balance' });
    expect(report.accounts).toHaveLength(3);
    expect(report.accounts[0].debit).toBe(214560380197);
    expect(report.periodRange.periods).toEqual(['2026-01', '2026-02']);
    expect(report.accounts[2].raw.final).toBe(-50);
    expect(analyzeNature(report.accounts[2]).status).toBe('inverted');
  });
  it('separa resultado mensal de acumulado, lendo D/C do formato e preservando o original', () => {
    const report = parseReport(movementBytes(), { kind: 'movement' });
    expect(report.accounts).toHaveLength(6);
    expect(report.periods).toEqual(['2026-01', '2026-02']);
    expect(report.results['2026-02']).toMatchObject({ cents: -23000, marked: true, original: -230 });
    expect(report.exerciseResults['2026-02']).toMatchObject({ cents: -38000, original: -380 });
    expect(monthlyResult(report, '2026-02')).toMatchObject({ value: 23000, recomposed: 23000, difference: 0, status: 'matched' });
    expect(report.accounts.filter(a => !a.synthetic).map(a => a.group)).toEqual(['asset', 'revenue', 'expense']);
  });
  it('data de emissão/hora na linha do período não muda a competência do relatório', () => {
    const rows = movementRows(); rows[1].push('', '', 'Hora:', new Date(Date.UTC(2026, 9, 6)));
    const report = parseReport(movementBytes(rows), { kind: 'movement' });
    expect(report.period).toBe('2026-02');
    expect(report.periodRange.periods).toEqual(['2026-01', '2026-02']);
  });
  it('formato D/C confirma natureza mesmo sem movimento para inferir a convenção', () => {
    const rows = balanceRows().slice(0, 3).concat([[9, '1', '', 'ATIVO', '', '', -10, '', 0, '', 0, '', -10]]);
    const report = parseReport(workbook(rows, 'balance', { G4: dcFormat, M4: dcFormat }), { kind: 'balance' });
    expect(report.accounts[0]).toMatchObject({ openingKnown: true, signKnown: true, final: -1000 });
    expect(analyzeNature(report.accounts[0]).status).toBe('inverted');
  });
  it('normaliza também o formato credor positivo, sem perder o número original', () => {
    const rows = balanceRows().slice(0, 3).concat([[9, '1', '', 'ATIVO', '', '', -10, '', 0, '', 0, '', -10]]);
    const reverse = '#,##0.00"c";#,##0.00"d";#,##0.00';
    const report = parseReport(workbook(rows, 'balance', { G4: reverse, M4: reverse }), { kind: 'balance' });
    expect(report.accounts[0]).toMatchObject({ final: 1000, signKnown: true, raw: { final: -10 } });
    expect(analyzeNature(report.accounts[0]).status).toBe('ok');
  });
  it('não infere natureza por formatos condicionais ou simples cor', () => {
    const rows = balanceRows().slice(0, 3).concat([[9, '1', '', 'ATIVO', '', '', -10, '', 0, '', 0, '', -10]]);
    for (const format of ['[>100]0.00"D";[<=100]0.00"C"', '#,##0.00;[Red](#,##0.00)']) {
      const report = parseReport(workbook(rows, 'balance', { G4: format, M4: format }), { kind: 'balance' });
      expect(report.accounts[0].signKnown).toBe(false);
    }
  });
  it('reconcilia o semestre/intervalo, sem incluir acumulados do rodapé', () => {
    const balance = parseReport(workbook(balanceRows(), 'balance'), { kind: 'balance' });
    const movement = parseReport(movementBytes(), { kind: 'movement' });
    expect(reconcile(balance, movement).find(a => a.code === '1.1')).toMatchObject({ variation: 15000, movement: 15000, difference: 0, status: 'matched' });
  });
  it('linhas de contas incompletas continuam gerando erro, inclusive após o início do resumo', () => {
    const rows = movementRows();
    rows.splice(11, 0, [7, '1.9', '', '', '', '', 10, 10]);
    expect(() => parseReport(movementBytes(rows), { kind: 'movement' })).toThrow('conta e descrição');
  });
  it('totais desconhecidos não são descartados silenciosamente', () => {
    const rows = movementRows(); rows.push(['Linha inesperada', '', '', '', '', '', 10, 10]);
    expect(() => parseReport(movementBytes(rows), { kind: 'movement' })).toThrow('conta e descrição');
  });
  it('uma conta sem classificação não vira resumo só por se chamar ATIVO', () => {
    const rows = movementRows(); rows.splice(4, 0, [7, '', 'ATIVO', '', '', '', 10, 10]);
    expect(() => parseReport(movementBytes(rows), { kind: 'movement' })).toThrow('conta e descrição');
  });
  it('preserva classificações repetidas com códigos reduzidos distintos, inclusive no dashboard', () => {
    const rows = balanceRows();
    rows.splice(6, 0, [8, '1.3', '', 'Conta A', '', '', 0, '', 0, '', 0, '', 0],
      [9, '1.3', '', 'Conta B', '', '', 0, '', 10, '', 0, '', 10]);
    const balance = parseReport(workbook(rows, 'balance'), { kind: 'balance' });
    const moves = movementRows(); moves.splice(5, 0, [9, '1.3', 'Conta B', '', '', '', 0, 10, 10]);
    const movement = parseReport(movementBytes(moves), { kind: 'movement' });
    const model = buildDashboard(balance, movement);
    expect(balance.accounts.filter(a => a.code === '1.3')).toHaveLength(2);
    expect(model.accounts.filter(a => a.code === '1.3')).toHaveLength(2);
    expect(model.accounts.find(a => a.sourceCode === '9').reconciliation.status).toBe('matched');
    expect(model.accounts.find(a => a.sourceCode === '8').reconciliation.status).toBe('missing-movement');
    expect(balance.warnings.join(' ')).toContain('classificação repetida');
  });
  it('não permite repetição da mesma classificação e código reduzido', () => {
    const rows = balanceRows(); rows.splice(5, 0, rows[4]);
    expect(() => parseReport(workbook(rows, 'balance'), { kind: 'balance' })).toThrow('duplicada');
  });
  it('revisões e fechamento preservam contas analíticas com classificação repetida', () => {
    const rows = balanceRows(); rows.splice(6, 0,
      [8, '1.3', '', 'Conta A', '', '', 0, '', 10, '', 0, '', 10],
      [9, '1.3', '', 'Conta B', '', '', 0, '', 20, '', 0, '', 20]);
    const balance = parseReport(workbook(rows, 'balance'), { kind: 'balance' });
    const duplicated = balance.accounts.filter(a => a.code === '1.3');
    const data = new Map();
    const store = createLocalStore({ getItem: key => data.get(key) ?? null, setItem: (key, value) => data.set(key, value) });
    store.saveReview('Empresa Sintética', duplicated[1].id, { status:'Justificado',note:'Teste',exception:true });
    const reviews = store.read().reviews;
    const model = buildDashboard(balance, null, { reviews });
    expect(model.accounts.find(a => a.sourceCode === '8').review.status).toBe('Pendente');
    expect(model.accounts.find(a => a.sourceCode === '9').review.status).toBe('Justificado');
    expect(reviews[reviewKey('Empresa Sintética', duplicated[1].id)].exception).toBe(true);
    const closing = store.saveClosing({ company:'Empresa Sintética',period:'2026-01',balance });
    expect(closing.rows.filter(a => a.code === '1.3')).toHaveLength(2);
    duplicated[0].final += 100;
    const changes = compareClosing(balance, closing);
    expect(changes.changed).toHaveLength(1);
    expect(changes.changed[0]).toMatchObject({ name:'Conta A',difference:100 });
  });
  it('resultado acumulado de vários meses não substitui resultado mensal ausente', () => {
    const rows = movementRows().filter(row => row[0] !== 'RESULTADO DO MES');
    const report = parseReport(movementBytes(rows), { kind:'movement' });
    expect(Object.keys(report.results)).toHaveLength(0);
    expect(monthlyResult(report,'2026-02')).toMatchObject({ explicit:null,value:23000,status:'recomposed' });
  });
  it('ancestral repetido não perde filhos ou escolhe um pai arbitrariamente', () => {
    const rows = balanceRows(); rows.splice(6, 0,
      [8, '1.3', '', 'Grupo A', '', '', 0, '', 0, '', 0, '', 0],
      [9, '1.3', '', 'Grupo B', '', '', 0, '', 10, '', 0, '', 10],
      [10, '1.3.1', '', 'Conta filha', '', '', 0, '', 10, '', 0, '', 10]);
    const report = parseReport(workbook(rows, 'balance'), { kind: 'balance' });
    expect(report.accounts.filter(a => a.code === '1.3').every(a => a.synthetic)).toBe(true);
    expect(report.accounts.find(a => a.code === '1.3.1')).toMatchObject({ group: 'asset', parentCode: '1.3', parentId: null });
  });
  it('não confunde conta de apuração identificada com resultado explícito do rodapé', () => {
    const rows = balanceRows(); rows.splice(6, 0, [8, '5.1', '', 'RESULTADO DO EXERCÍCIO', '', '', 0, '', 100, '', 100, '', 0]);
    const report = parseReport(workbook(rows, 'balance'), { kind: 'balance' });
    expect(report.accounts.find(a => a.code === '5.1')).toBeDefined();
  });
  it('continua rejeitando duas linhas mensais de resultado, mas permite mensal e exercício', () => {
    const rows = movementRows(); rows.push(rows[12]);
    expect(() => parseReport(movementBytes(rows), { kind: 'movement' })).toThrow('resultado duplicada');
  });
});
