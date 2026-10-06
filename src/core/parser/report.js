import * as XLSX from 'xlsx';
import { buildHierarchy, classifyGroup, normalizeText } from '../accounting/accounts.js';

export class ReportError extends Error {
  constructor(message) { super(message); this.name = 'ReportError'; }
}

// Excel may express D/C in number-format sections instead of in the cell value.
// Only an explicit, opposite pair is evidence; ordinary colors/formats are not.
function excelSignMultiplier(format) {
  const sections = String(format ?? '').match(/(?:"[^"]*"|\\.|[^;])+/g) ?? [];
  if (sections.slice(0, 2).some(section => /\[(?:<|>|=)/.test(section))) return null;
  const marker = section => {
    const literals = [...String(section ?? '').matchAll(/"([^"]*)"|\\([dDcC])/g)]
      .map(match => match[1] ?? match[2]).join('').trim();
    return /^[dc]$/i.test(literals) ? literals.toUpperCase() : null;
  };
  const positive = marker(sections[0]), negative = marker(sections[1]);
  return positive === 'D' && negative === 'C' ? 1
    : positive === 'C' && negative === 'D' ? -1 : null;
}

export function parseMoney(original, { format } = {}) {
  let value = original;
  let marked = false;
  let polarity = 1;
  if (typeof value === 'string') {
    value = value.trim().replace(/\u00a0/g, ' ');
    const marker = value.match(/\s*([DC])$/i);
    if (marker) { marked = true; polarity = marker[1].toUpperCase() === 'D' ? 1 : -1; value = value.slice(0, marker.index).trim(); }
    value = value.replace(/^R\$\s*/, '');
    if (/^\(.+\)$/.test(value)) value = '-' + value.slice(1, -1);
    // Formato pt-BR ou decimal simples. Não adivinhar separadores malformados.
    if (!/^[+-]?(?:\d{1,3}(?:\.\d{3})+(?:,\d{1,2})?|\d+(?:,\d{1,2})?|\d+\.\d{1,2})$/.test(value)) {
      throw new ReportError('Valor monetário inválido; use números e marcadores D/C quando disponíveis.');
    }
    if (value.includes(',') || /^[+-]?\d{1,3}(?:\.\d{3})+$/.test(value)) value = value.replace(/\./g, '').replace(',', '.');
    const [whole, fraction = ''] = value.replace(/^[+-]/, '').split('.');
    const exact = (BigInt(whole) * 100n + BigInt(fraction.padEnd(2, '0'))) * (value.startsWith('-') ? -1n : 1n);
    if (exact > BigInt(Number.MAX_SAFE_INTEGER) || exact < -BigInt(Number.MAX_SAFE_INTEGER)) {
      throw new ReportError('Valor monetário fora do limite de precisão.');
    }
    const cents = Number(exact);
    return { cents: marked ? Math.abs(cents) * polarity : cents, marked, original };
  }
  if (typeof value !== 'number' || !Number.isFinite(value)) throw new ReportError('Valor monetário ausente ou inválido.');
  const scaled = value * 100;
  const cents = Math.round(scaled);
  // Bound only the binary representation error, proportional to magnitude.
  // This is not a reconciliation tolerance or permission to round real mills.
  const representationError = Math.min(0.01, 4 * Number.EPSILON * Math.max(1, Math.abs(scaled)));
  if (!Number.isSafeInteger(cents) || Math.abs(scaled - cents) > representationError) {
    throw new ReportError('Valor monetário fora do limite ou com mais de duas casas decimais.');
  }
  const multiplier = excelSignMultiplier(format);
  return { cents: cents * (multiplier ?? 1), marked: multiplier !== null, original };
}

const monthNames = ['jan', 'fev', 'mar', 'abr', 'mai', 'jun', 'jul', 'ago', 'set', 'out', 'nov', 'dez'];
const fullMonthNames = ['janeiro', 'fevereiro', 'marco', 'abril', 'maio', 'junho', 'julho', 'agosto', 'setembro', 'outubro', 'novembro', 'dezembro'];
export function parsePeriod(value) {
  if (value instanceof Date && Number.isFinite(value.getTime())) return `${value.getUTCFullYear()}-${String(value.getUTCMonth()+1).padStart(2,'0')}`;
  const text = normalizeText(value);
  let match = text.match(/^(\d{4})[-/](\d{1,2})$/);
  if (match && +match[2] >= 1 && +match[2] <= 12) return `${match[1]}-${match[2].padStart(2, '0')}`;
  match = text.match(/^(\d{1,2})[-/](\d{4})$/);
  if (match && +match[1] >= 1 && +match[1] <= 12) return `${match[2]}-${match[1].padStart(2, '0')}`;
  match = text.match(/^([a-z]+)[\s/-]+(\d{4})$/);
  const month = match ? Math.max(monthNames.indexOf(match[1]), fullMonthNames.indexOf(match[1])) + 1 : 0;
  if (month) return `${match[2]}-${String(month).padStart(2, '0')}`;
  const short = text.match(/^([a-z]+|\d{1,2})[/-](\d{2})$/);
  if (short) return parsePeriod(`${short[1]}/20${short[2]}`);
  return null;
}

export function declaredPeriod(text) {
  const simple = parsePeriod(text);
  if (simple) return { period:simple, range:null };
  const dates = String(text ?? '').match(/\d{1,2}\/\d{1,2}\/\d{4}/g) ?? [];
  if (dates.length !== 2) return {period:null,range:null};
  const parsed=dates.map(value=>{const [d,m,y]=value.split('/').map(Number);const dt=new Date(Date.UTC(y,m-1,d));return dt.getUTCFullYear()===y&&dt.getUTCMonth()===m-1&&dt.getUTCDate()===d?dt:null});
  const [start,end]=parsed;if(!start||!end||start>end)return {period:null,range:null};
  const periods=[];const cursor=new Date(Date.UTC(start.getUTCFullYear(),start.getUTCMonth(),1));
  while(cursor<=end&&periods.length<=120){periods.push(parsePeriod(cursor));cursor.setUTCMonth(cursor.getUTCMonth()+1)}
  if(periods.length>120)return {period:null,range:null};
  const wholeMonths=start.getUTCDate()===1&&end.getUTCDate()===new Date(Date.UTC(end.getUTCFullYear(),end.getUTCMonth()+1,0)).getUTCDate();
  return {period:parsePeriod(end),range:{start:parsePeriod(start),end:parsePeriod(end),periods,wholeMonths}};
}

const aliases = {
  code: ['conta', 'classificacao', 'codigo', 'codigo da conta', 'codigo contabil'],
  name: ['descricao', 'nome', 'nome da conta', 'descricao da conta'],
  group: ['grupo', 'grupo contabil'],
  type: ['tipo', 'tipo de conta'],
  opening: ['saldo anterior', 'saldo inicial'],
  debit: ['debitos', 'debito'], credit: ['creditos', 'credito'],
  final: ['saldo final', 'saldo atual'],
};
function findHeader(rows, kind) {
  for (let index = 0; index < rows.length; index++) {
    const names = rows[index].map(normalizeText);
    const fields = {};
    for (const [field, accepted] of Object.entries(aliases)) {
      let positions = names.flatMap((name, i) => accepted.includes(name) ? [i] : []);
      if (field === 'code' && names.includes('classificacao')) positions = names.flatMap((name, i) => name === 'classificacao' ? [i] : []);
      if (positions.length > 1) throw new ReportError('Cabeçalho com colunas duplicadas; revise o relatório.');
      fields[field] = positions[0] ?? -1;
    }
    const months = rows[index].flatMap((value, i) => parsePeriod(value) ? [{ index: i, period: parsePeriod(value) }] : []);
    const valid = fields.code >= 0 && fields.name >= 0
      && (kind === 'balance' ? fields.opening >= 0 && fields.final >= 0 : months.length > 0);
    if (valid) {
      if (new Set(months.map(m => m.period)).size !== months.length) throw new ReportError('Cabeçalho com meses duplicados; revise o relatório.');
      return { index, fields, months };
    }
  }
  return null;
}

function inferBalanceMultiplier(accounts) {
  const evidence = new Set();
  for (const a of accounts) {
    if (a.synthetic || a.debit === null || a.credit === null) continue;
    const net = a.debit - a.credit;
    if (net === 0) continue;
    const matching = [1, -1].filter(m => {
      const opening = a._opening.marked ? a._opening.cents : a._opening.cents * m;
      const final = a._final.marked ? a._final.cents : a._final.cents * m;
      return final - opening === net;
    });
    if (matching.length === 1) evidence.add(matching[0]);
  }
  return evidence.size === 1 ? [...evidence][0] : null;
}

export function parseReport(input, { kind, filename = '' } = {}) {
  if (!['balance', 'movement'].includes(kind)) throw new ReportError('Tipo de relatório não suportado.');
  let workbook;
  try {
    if (typeof input === 'string' || /\.csv$/i.test(filename)) {
      const csv = typeof input === 'string' ? input : new TextDecoder('utf-8', { fatal: true }).decode(input);
      if (csv.includes('\0')) throw new Error('binary');
      workbook = XLSX.read(csv.replace(/^\uFEFF/, ''), { type: 'string', raw: true });
    } else {
      const bytes = new Uint8Array(input);
      const zip = bytes[0] === 0x50 && bytes[1] === 0x4b;
      const cfb = bytes[0] === 0xd0 && bytes[1] === 0xcf;
      if (!zip && !cfb) throw new Error('signature');
      workbook = XLSX.read(input, { type: 'array', raw: true, cellDates:true, cellNF:true });
    }
  } catch {
    throw new ReportError('Não foi possível abrir o relatório. Use CSV UTF-8, XLS ou XLSX válido, sem senha.');
  }
  const candidates = [];
  for (const name of workbook.SheetNames) {
    const sheet = workbook.Sheets[name];
    if (sheet['!ref']) {
      const range = XLSX.utils.decode_range(sheet['!ref']);
      if (range.e.r > 100000 || range.e.c > 255) throw new ReportError('Relatório muito extenso; limite de 100 mil linhas e 256 colunas.');
    }
    const rows = XLSX.utils.sheet_to_json(sheet, { header: 1, defval: '', raw: true, range: 0 });
    const header = findHeader(rows, kind);
    if (header) candidates.push({ rows, header, sheet });
  }
  if (!candidates.length) throw new ReportError(`Cabeçalho não encontrado. ${kind === 'balance' ? 'O Balancete precisa de conta, descrição, saldo anterior e saldo final.' : 'O Comparativo precisa de conta, descrição e meses com ano (ex.: 01/2026).'}`);
  if (candidates.length > 1) throw new ReportError('Mais de uma das abas contém relatório compatível. Envie um arquivo com uma única aba de dados.');
  const { rows, sheet, header: { index, fields: f, months } } = candidates[0];
  const periods = new Set();
  const meta={};let periodRange=null;
  for (const row of rows.slice(0, index)) {
    for(let c=0;c<row.length-1;c++){
      const key=normalizeText(row[c]).replace(/[^a-z]/g,'');const value=String(row[c+1]??'').trim();if(!value)continue;
      if(key==='empresa'||key==='razaosocial')meta.company=value;
      if(key==='cnpj')meta.cnpj=value;
      if(key==='periodo'||key==='competencia'){
        meta.period=value;const declared=declaredPeriod(value);
        if(declared.period)periods.add(declared.period);
        if(declared.range)periodRange=declared.range;
      }
    }
    const line = row.map(normalizeText).join(' ');
    if (!/periodo|competencia/.test(line)) continue;
    const embedded = line.match(/(?:periodo|competencia)\s*:?\s*(\d{1,2}\/\d{4}|\d{4}-\d{1,2})/);
    if (embedded && parsePeriod(embedded[1])) periods.add(parsePeriod(embedded[1]));
  }
  const period = periods.size === 1 ? [...periods][0] : null;
  if(periods.size!==1)periodRange=null;
  const results = {};
  const exerciseResults = {};
  const balanceResults = {};
  const accounts = [];
  const codes = new Map();
  const duplicateClassifications = new Set();
  const sourceCodeIndex = rows[index].findIndex(cell => ['codigo', 'codigo da conta', 'codigo contabil'].includes(normalizeText(cell)));
  for (let i = index + 1; i < rows.length; i++) {
    const row = rows[i];
    if (row.every(value => value === '' || value === null)) continue;
    const code = String(row[f.code] ?? '').trim();
    const sourceId = sourceCodeIndex >= 0 && sourceCodeIndex !== f.code
      ? String(row[sourceCodeIndex] ?? '').trim() : null;
    const name = String(row[f.name] ?? '').trim();
    const firstLabel = normalizeText(row.find(value => typeof value === 'string' && value.trim()));
    const label = normalizeText(name) || firstLabel;
    // With a separate classification column, a footer has no account code.
    // With a single code column, allow only a recognized textual footer label.
    const hasAccountCode = !!code && !(f.code === 0 && !name && normalizeText(code) === firstLabel);
    const getMoney = column => {
      try { return parseMoney(row[column], { format: sheet[XLSX.utils.encode_cell({ r: i, c: column })]?.z }); }
      catch (error) { throw new ReportError(`Revise a linha ${i + 1} (${name || 'sem descrição'}): ${error.message}`); }
    };
    if (!hasAccountCode && /^resultado do (mes|exercicio)$/.test(label)) {
      const monthly = label === 'resultado do mes';
      if (kind === 'movement') for (const m of months) {
        const target = monthly ? results : exerciseResults;
        if (target[m.period]) throw new ReportError(`Linha de resultado duplicada para ${m.period}; revise o relatório.`);
        target[m.period] = getMoney(m.index);
      } else {
        const key = monthly ? 'monthly' : 'exercise';
        if (balanceResults[key]) throw new ReportError('Linha de resultado duplicada; revise o relatório.');
        balanceResults[key] = getMoney(f.final);
      }
      continue;
    }
    // Recognized summary/footer rows are not accounts. Never skip incomplete
    // real account rows or an unknown nonempty line, even after a summary heading.
    if (!hasAccountCode && !name && (classifyGroup(label) || label === 'contas de apuracao'
      || ['resumo do balancete', 'resumo do comparativo', 'contas devedoras', 'contas credoras'].includes(label)
      || /^sistema licenciado(?:\s|$)/.test(label))) continue;
    if (!code || !name) throw new ReportError(`Revise a linha ${i + 1}: conta e descrição são obrigatórias.`);
    const previousSources = codes.get(code);
    if (previousSources && (!sourceId || previousSources.has(null) || previousSources.has(sourceId))) {
      throw new ReportError(`Conta duplicada na linha ${i + 1}: ${code}.`);
    }
    if (previousSources) duplicateClassifications.add(code);
    codes.set(code, new Set([...(previousSources ?? []), sourceId || null]));
    const groupValue = f.group >= 0 ? row[f.group] : '';
    const base = { kind, code, id: sourceId ? JSON.stringify([code, sourceId]) : code, sourceId, name, group: classifyGroup(groupValue),
      synthetic: ['s', 'sintetica', 'sintetico'].includes(normalizeText(row[f.type])),
      raw: { group: groupValue, code: row[sourceCodeIndex >= 0 ? sourceCodeIndex : f.code], type: row[f.type] },
    };
    if (kind === 'balance') {
      const opening = getMoney(f.opening), final = getMoney(f.final);
      const debit = f.debit >= 0 ? getMoney(f.debit).cents : null;
      const credit = f.credit >= 0 ? getMoney(f.credit).cents : null;
      if (debit < 0 || credit < 0) throw new ReportError(`Revise a linha ${i + 1}: débitos e créditos devem ser totais não negativos.`);
      accounts.push({ ...base, opening: opening.cents, final: final.cents, debit, credit,
        _opening: opening, _final: final,
        raw: { ...base.raw, opening: row[f.opening], final: row[f.final], debit: row[f.debit], credit: row[f.credit],
          formats: { opening: sheet[XLSX.utils.encode_cell({ r: i, c: f.opening })]?.z, final: sheet[XLSX.utils.encode_cell({ r: i, c: f.final })]?.z } },
      });
    } else {
      const movements = {}, rawMovements = {}, markedPeriods = {};
      for (const m of months) {
        const money = getMoney(m.index);
        movements[m.period] = money.cents;
        rawMovements[m.period] = money.original;
        markedPeriods[m.period] = money.marked;
      }
      accounts.push({ ...base, movements, markedPeriods, raw: { ...base.raw, movements: rawMovements } });
    }
  }
  if (!accounts.length) throw new ReportError('Nenhuma conta encontrada no relatório.');
  // A one-column exercise result can stand for that single period. An
  // accumulated multi-month exercise line must never replace monthly results.
  if (kind === 'movement' && months.length === 1 && !results[months[0].period]) {
    const exercise = exerciseResults[months[0].period];
    if (exercise) results[months[0].period] = exercise;
  }
  let structured = buildHierarchy(accounts);
  const multiplier = kind === 'balance' ? inferBalanceMultiplier(structured) : null;
  if (kind === 'balance') structured = structured.map(a => ({
    ...a,
    opening: a._opening.marked ? a.opening : a.opening * (multiplier ?? 1),
    final: a._final.marked ? a.final : a.final * (multiplier ?? 1),
    openingKnown: a._opening.marked || multiplier !== null || a.opening === 0,
    signKnown: a._final.marked || multiplier !== null || a.final === 0,
    _opening: undefined, _final: undefined,
  }));
  const warnings = [];
  if (duplicateClassifications.size) warnings.push('Há classificação repetida com códigos reduzidos distintos; as contas foram preservadas separadamente. Revisar o plano de contas.');
  if (kind === 'balance' && !period) warnings.push('Período do Balancete não identificado; conciliação exige competência mensal única.');
  if (kind === 'balance' && structured.some(a => !a.signKnown || !a.openingKnown)) warnings.push('Convenção de sinal não confirmada para algumas contas; revisar o relatório.');
  if (structured.some(a => !a.group)) warnings.push('Há contas sem grupo reconhecido; revisar classificação.');
  return { kind, period, periodRange, meta, filename, periods: months.map(m => m.period), multiplier, accounts: structured, results, exerciseResults, balanceResults, warnings };
}
