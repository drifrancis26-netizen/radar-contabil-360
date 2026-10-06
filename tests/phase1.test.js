import { readFileSync } from 'node:fs';
import * as XLSX from 'xlsx';
import { describe, expect, it } from 'vitest';
import { parseReport, parseMoney, parsePeriod, ReportError } from '../src/core/parser/report.js';
import { buildHierarchy, analyzeNature } from '../src/core/accounting/accounts.js';
import { reconcile, inferMovementConvention } from '../src/core/reconciliation/reconcile.js';
import { monthlyResult, largestBalances } from '../src/core/analytics/analysis.js';
import { loadReportFile } from '../src/ui/upload.js';

const fixture = name => readFileSync(new URL(`../fixtures/${name}.csv`, import.meta.url), 'utf8');
const balances = () => parseReport(fixture('balancete'), { kind: 'balance', filename: 'balancete.csv' });
const movements = () => parseReport(fixture('comparativo'), { kind: 'movement', filename: 'comparativo.csv' });
const account = (report, code) => report.accounts.find(a => a.code === code);
const balanceCsv = row => `Período;01/2026\nConta;Descrição;Grupo;Saldo Anterior;Débitos;Créditos;Saldo Final\n${row}`;

describe('parser de relatórios', () => {
  it.each([['Jan/2026','2026-01'],['Março/2026','2026-03'],['dezembro 2026','2026-12'],['2026-00',null],['janela/2026',null],['13/2026',null]])('competência mensal %s', (value, period) => {
    expect(parsePeriod(value)).toBe(period);
  });
  it.each([
    ['1.234,56 D', 123456], ['1.234,56 C', -123456], ['(1.234,56)', -123456],
    ['-10,50', -1050], ['R$ 20,00', 2000], [12.34, 1234], ['0,00', 0],
  ])('lê %s em centavos sem perder o sinal', (value, cents) => {
    expect(parseMoney(value).cents).toBe(cents);
  });
  it.each(['1,2,3', 'abc', 'Infinity', '', '12.34.56', '1e3'])('rejeita valor inválido %s', value => {
    expect(() => parseMoney(value)).toThrow(ReportError);
  });
  it('descobre cabeçalho após metadados, período e valores originais', () => {
    const report = balances();
    expect(report.period).toBe('2026-01');
    expect(account(report, '1.1').final).toBe(1100000);
    expect(account(report, '1.2').final).toBe(-20000);
    expect(account(report, '1.2').raw.final).toBe('200,00 C');
    expect(report.accounts).toHaveLength(11);
  });
  it.each(['xlsx', 'xls'])('decodifica workbook %s real sem depender da extensão CSV', bookType => {
    const csvBook = XLSX.read(fixture('balancete'), { type: 'string', raw: true });
    const bytes = XLSX.write(csvBook, { type: 'array', bookType });
    const report = parseReport(bytes, { kind: 'balance', filename: `balancete.${bookType}` });
    expect(account(report, '1.2').final).toBe(-20000);
    expect(report.period).toBe('2026-01');
  });
  it('lê meses e captura resultado explícito separado das contas', () => {
    const report = movements();
    expect(report.periods).toEqual(['2025-12', '2026-01']);
    expect(account(report, '3.1').movements['2026-01']).toBe(-300000);
    expect(report.results['2026-01'].cents).toBe(190000);
    expect(report.accounts.some(a => a.name.includes('RESULTADO'))).toBe(false);
  });
  it('lê CSV UTF-8 em bytes, BOM, vírgula, aspas e nome com separador', () => {
    const csv = '\uFEFFPeríodo,01/2026\nConta,Descrição,Grupo,Saldo Anterior,Débitos,Créditos,Saldo Final\n1.1,"Caixa, matriz",Ativo,"1.000,00 D","10,00","0,00","1.010,00 D"';
    const report = parseReport(new TextEncoder().encode(csv), { kind: 'balance', filename: 'b.csv' });
    expect(report.accounts[0].name).toBe('Caixa, matriz');
    expect(report.accounts[0].final).toBe(101000);
  });
  it('infere a convenção credora positiva usando débitos e créditos', () => {
    const report = parseReport(balanceCsv('1.1;Caixa;Ativo;-100,00;20,00;0,00;-120,00'), { kind: 'balance', filename: 'b.csv' });
    expect(report.multiplier).toBe(-1);
    expect(report.accounts[0].final).toBe(12000);
    expect(report.accounts[0].raw.final).toBe('-120,00');
  });
  it('não inventa convenção quando débitos e créditos não dão evidência', () => {
    const report = parseReport(balanceCsv('1.1;Caixa;Ativo;100,00;0,00;0,00;100,00'), { kind: 'balance', filename: 'b.csv' });
    expect(report.accounts[0].signKnown).toBe(false);
    expect(analyzeNature(report.accounts[0]).status).toBe('review');
  });
  it.each([
    ['Conta;Descrição\n1;Caixa', 'Cabeçalho'],
    [balanceCsv('1.1;Caixa;Ativo;0,00;0,00;0,00;texto'), 'linha'],
    [balanceCsv('1.1;Caixa;Ativo;0,00;0,00;0,00;0,00\n1.1;Caixa;Ativo;0,00;0,00;0,00;0,00'), 'duplicada'],
  ])('rejeita dados incompletos ou ambíguos', (csv, message) => {
    expect(() => parseReport(csv, { kind: 'balance', filename: 'b.csv' })).toThrow(message);
  });
  it('não trata campo monetário ausente como zero', () => {
    expect(() => parseReport(balanceCsv('1.1;Caixa;Ativo;0,00;0,00;0,00;'), { kind: 'balance', filename: 'b.csv' })).toThrow(ReportError);
  });
  it('não escolhe silenciosamente entre duas abas compatíveis', () => {
    const workbook = XLSX.read(fixture('balancete'), { type: 'string', raw: true });
    XLSX.utils.book_append_sheet(workbook, workbook.Sheets[workbook.SheetNames[0]], 'Outra');
    const bytes = XLSX.write(workbook, { type: 'array', bookType: 'xlsx' });
    expect(() => parseReport(bytes, { kind: 'balance', filename: 'b.xlsx' })).toThrow('abas');
  });
  it('prioriza classificação estrutural quando o ERP também exporta código reduzido', () => {
    const csv = 'Período;01/2026\nCódigo;Classificação;Descrição;Grupo;Tipo;Saldo Anterior;Débitos;Créditos;Saldo Final\n10;1;ATIVO;Ativo;Sintética;100,00 D;0,00;0,00;100,00 D\n11;1.1;Caixa;Ativo;Analítica;100,00 D;0,00;0,00;100,00 D';
    const report = parseReport(csv, {kind:'balance',filename:'b.csv'});
    expect(report.accounts.map(a => a.code)).toEqual(['1', '1.1']);
    expect(report.accounts[1].raw.code).toBe('11');
    expect(report.accounts[1].parentCode).toBe('1');
  });
  it('respeita tipo sintético explícito mesmo sem filhos no recorte', () => {
    const csv = 'Período;01/2026\nConta;Descrição;Grupo;Tipo;Saldo Anterior;Débitos;Créditos;Saldo Final\n1;ATIVO;Ativo;Sintética;100,00 D;0,00;0,00;100,00 D';
    const report = parseReport(csv, {kind:'balance',filename:'b.csv'});
    expect(report.accounts[0].synthetic).toBe(true);
    expect(largestBalances(report)).toEqual([]);
  });
  it('não perde precisão ao ler números brasileiros próximos do limite', () => {
    expect(parseMoney('90071992547409,90').cents).toBe(9007199254740990);
    expect(() => parseMoney('900719925474099,99')).toThrow(ReportError);
    expect(() => parseMoney(1.005)).toThrow(ReportError);
  });
  it('marcadores D/C de movimento podem normalizar cada conta sem inferência', () => {
    const csv = 'Conta;Descrição;Grupo;01/2026\n3.1;Vendas;Receitas;3.000,00 C\n4.1;Aluguel;Despesas;1.000,00 D\n;RESULTADO DO MES;;2.000,00 C';
    const report = parseReport(csv,{kind:'movement',filename:'m.csv'});
    expect(monthlyResult(report,'2026-01')).toMatchObject({explicit:200000,recomposed:200000,status:'matched'});
    expect(report.results['2026-01'].original).toBe('2.000,00 C');
  });
});

describe('hierarquia e natureza', () => {
  it('encontra o ancestral existente mais próximo sem confundir prefixos', () => {
    const rows = buildHierarchy([{code:'1',name:'ATIVO'}, {code:'1.1.01',name:'Caixa'}, {code:'10.1',name:'Outro'}]);
    expect(rows[0].synthetic).toBe(true);
    expect(rows[1].parentCode).toBe('1');
    expect(rows[1].group).toBe('asset');
    expect(rows[2].parentCode).toBeNull();
  });
  it('usa saldo final do Balancete para sinalizar possível conta virada', () => {
    expect(analyzeNature(account(balances(), '1.2')).status).toBe('inverted');
    expect(analyzeNature(account(balances(), '2.1')).status).toBe('ok');
    expect(analyzeNature(account(balances(), '1.2')).message).toContain('revisar');
  });
  it.each(['Depreciação acumulada', 'Amortização acumulada', 'Perdas estimadas', 'Provisão redutora', 'Deduções da receita', 'Capital a integralizar', 'Ajustes de avaliação patrimonial'])('preserva exceção: %s', name => {
    expect(analyzeNature({kind:'balance', name, group:'asset', final:-100, signKnown:true}).status).toBe('exception');
  });
  it('exceção validada é respeitada e pode ser explícita', () => {
    expect(analyzeNature({kind:'balance', name:'Conta específica', group:'asset', final:-100, signKnown:true, validatedException:true}).status).toBe('exception');
  });
  it('nunca afirma conta virada ou patrimônio com movimento isolado', () => {
    expect(analyzeNature(account(movements(), '1.2')).status).toBe('not-applicable');
    expect(largestBalances(movements())).toEqual([]);
  });
  it('grupo desconhecido ou sinal desconhecido exige revisão; saldo zero não é virado', () => {
    expect(analyzeNature({kind:'balance', name:'Outra', final:-100, signKnown:true}).status).toBe('review');
    expect(analyzeNature({kind:'balance', name:'Caixa', group:'asset', final:-100, signKnown:false}).status).toBe('review');
    expect(analyzeNature({kind:'balance', name:'Caixa', group:'asset', final:0, signKnown:true}).status).toBe('ok');
  });
  it.each([['asset',100],['liability',-100],['equity',-100],['revenue',-100],['cost',100],['expense',100]])('natureza padrão %s', (group, final) => {
    expect(analyzeNature({kind:'balance',name:'Conta',group,final,signKnown:true}).status).toBe('ok');
    expect(analyzeNature({kind:'balance',name:'Conta',group,final:-final,signKnown:true}).status).toBe('inverted');
  });
});

describe('conciliação por conta e mês', () => {
  it('registra variação, movimento, diferença e status sem somar dezembro', () => {
    const result = reconcile(balances(), movements());
    expect(result.find(a => a.code === '1.1')).toMatchObject({variation:100000, movement:100000, difference:0, status:'matched'});
    expect(result.find(a => a.code === '1')).toMatchObject({variation:100000, movement:50000, difference:50000, status:'divergent'});
  });
  it('inferência usa contas analíticas e não os totais duplicados', () => {
    expect(inferMovementConvention(balances(), movements(), '2026-01')).toBe(1);
  });
  it('normaliza comparativo credor positivo preservando originais', () => {
    const m = movements();
    for (const a of m.accounts) a.movements['2026-01'] *= -1;
    expect(inferMovementConvention(balances(), m, '2026-01')).toBe(-1);
    expect(reconcile(balances(), m).find(a => a.code === '1.1').status).toBe('matched');
    expect(account(m, '1.1').movements['2026-01']).toBe(-100000);
  });
  it('não escolhe a convenção que simplesmente minimiza divergências', () => {
    const m = movements();
    account(m, '1.2').movements['2026-01'] *= -1;
    expect(inferMovementConvention(balances(), m, '2026-01')).toBeNull();
    const rows = reconcile(balances(), m);
    expect(rows.find(a => a.code === '1.1').status).toBe('review');
    expect(rows.find(a => a.code === '1.2').status).toBe('review');
    // Movimento zero não depende da direção do sinal e pode conciliar.
    expect(rows.find(a => a.code === '2.1').status).toBe('matched');
  });
  it('ausência de período ou mês não vira conciliação aprovada', () => {
    const b = balances(); b.period = null;
    expect(reconcile(b, movements()).every(a => a.status === 'review')).toBe(true);
    expect(reconcile(balances(), movements(), { period: '2027-01' }).every(a => a.status !== 'matched')).toBe(true);
  });
  it('inclui contas ausentes de qualquer fonte para revisão', () => {
    const m = movements(); m.accounts = m.accounts.filter(a => a.code !== '1.1');
    m.accounts.push({code:'9.9',name:'Conta sem balancete',movements:{'2026-01':100},kind:'movement'});
    const result = reconcile(balances(), m);
    expect(result.find(a => a.code === '1.1').status).toBe('missing-movement');
    expect(result.find(a => a.code === '9.9').status).toBe('missing-balance');
  });
  it('um centavo de diferença é divergência, sem tolerância arbitrária', () => {
    const m = movements(); account(m,'1.1').movements['2026-01'] += 1;
    expect(reconcile(balances(),m).find(a => a.code === '1.1')).toMatchObject({difference:-1,status:'divergent'});
  });
  it('recusa fontes invertidas em vez de reconciliar movimentos como saldos', () => {
    expect(reconcile(movements(),balances())).toEqual([]);
  });
});

describe('resultado e gráfico', () => {
  it('recompõe com sinais, deduções e contas analíticas, reconciliando linha explícita', () => {
    const result = monthlyResult(movements(), '2026-01', { multiplier:1 });
    expect(result).toMatchObject({explicit:190000, recomposed:190000, difference:0, value:190000, status:'matched'});
  });
  it('preserva estornos e prejuízo em vez de usar módulos', () => {
    const m = movements(); account(m,'3.1').movements['2026-01'] = 300000;
    m.results = {};
    expect(monthlyResult(m, '2026-01', {multiplier:1})).toMatchObject({recomposed:-410000, value:-410000, status:'recomposed'});
  });
  it('prioriza resultado explícito e sinaliza divergência', () => {
    const m = movements(); m.results['2026-01'].cents = 200000;
    expect(monthlyResult(m, '2026-01', {multiplier:1})).toMatchObject({value:200000, recomposed:190000, difference:10000, status:'divergent'});
  });
  it('não recompõe se a convenção, classificação ou mês estiverem indefinidos', () => {
    expect(monthlyResult(movements(), '2026-01').recomposed).toBeNull();
    const m = movements(); account(m,'4.1').group = null;
    expect(monthlyResult(m, '2026-01', {multiplier:1}).recomposed).toBeNull();
    expect(monthlyResult(m, '2027-01', {multiplier:1}).value).toBeNull();
  });
  it('não aprova recomposição que exceda a precisão inteira de centavos', () => {
    const m = movements();
    account(m,'3.1').movements['2026-01'] = Number.MAX_SAFE_INTEGER;
    expect(monthlyResult(m,'2026-01',{multiplier:1}).recomposed).toBeNull();
  });
  it('não publica uma diferença arredondada quando a subtração excede o limite', () => {
    const m = {kind:'movement',accounts:[{group:'revenue',movements:{'2026-01':Number.MAX_SAFE_INTEGER}}],results:{'2026-01':{cents:Number.MAX_SAFE_INTEGER}}};
    expect(monthlyResult(m,'2026-01',{multiplier:1})).toMatchObject({recomposed:-Number.MAX_SAFE_INTEGER,difference:null,status:'review'});
  });
  it('gráfico usa nomes, apenas saldos analíticos e ordena por magnitude mantendo o sinal', () => {
    const rows = largestBalances(balances());
    expect(rows[0]).toMatchObject({label:'Caixa', value:1100000});
    expect(rows.some(a => a.label === 'ATIVO')).toBe(false);
    expect(rows.find(a => a.label === 'Fornecedores').value).toBe(-400000);
  });
});

describe('erros amigáveis de upload', () => {
  it('recusa extensão não suportada antes de ler o arquivo', async () => {
    const file = {name:'dados.exe',size:100,arrayBuffer:()=>{throw Error('não deve ler');}};
    await expect(loadReportFile(file,'balance')).rejects.toThrow('CSV, XLS ou XLSX');
  });
  it('recusa arquivos vazios e maiores que o limite', async () => {
    await expect(loadReportFile({name:'b.csv',size:0},'balance')).rejects.toThrow('vazio');
    await expect(loadReportFile({name:'b.csv',size:21*1024*1024},'balance')).rejects.toThrow('20 MB');
  });
  it('traduz falha de leitura sem divulgar detalhes internos', async () => {
    await expect(loadReportFile({name:'b.csv',size:10,arrayBuffer:async()=>{throw Error('detalhe interno');}},'balance')).rejects.toThrow('Não foi possível ler');
  });
  it('carrega dados válidos por File.arrayBuffer', async () => {
    const bytes = new TextEncoder().encode(fixture('balancete'));
    const report = await loadReportFile({name:'b.csv',size:bytes.length,arrayBuffer:async()=>bytes.buffer},'balance');
    expect(report.accounts).toHaveLength(11);
  });
});
