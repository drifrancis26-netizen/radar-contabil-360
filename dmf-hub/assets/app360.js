const { useEffect, useState, useMemo, useContext, createContext, useRef } = React;
const STORAGE = 'app_accounting_data_v1';
const NOW = () => new Date().toISOString();
const uuid = () => typeof crypto !== 'undefined' && crypto.randomUUID ? crypto.randomUUID() : `id_${Date.now()}_${Math.random().toString(36).slice(2)}`;
const MONEY = new Intl.NumberFormat('pt-BR', { style: 'currency', currency: 'BRL' });
const NUM = new Intl.NumberFormat('pt-BR');
const money = v => MONEY.format((Number(v) || 0) / 100);
const num = v => NUM.format(Number(v) || 0);
const dateFmt = v => { if (!v)
    return 'Não disponível'; const x = new Date(v); return Number.isNaN(x.getTime()) ? v : x.toLocaleString('pt-BR', { dateStyle: 'short', timeStyle: 'short' }); };
const validCnpj = s => { const d = (s || '').replace(/\D/g, ''); if (!/^\d{14}$/.test(d) || /^(\d)\1{13}$/.test(d))
    return false; const digit = n => { let sum = 0, weight = n - 7; for (let i = 0; i < n; i++) {
    sum += +d[i] * weight;
    weight = weight === 2 ? 9 : weight - 1;
} const r = sum % 11; return r < 2 ? 0 : 11 - r; }; return digit(12) === +d[12] && digit(13) === +d[13]; };
const maskCnpj = s => { const v = (s || '').replace(/\D/g, '').slice(0, 14); return v.length === 14 ? v.replace(/^(\d{2})(\d{3})(\d{3})(\d{4})(\d{2})$/, '$1.$2.$3/$4-$5') : v; };
function parseBRL(input) { let s = String(input ?? '').trim().replace(/\s|R\$/g, ''); if (!s)
    throw Error('Valor vazio'); let neg = false; if (/^\(.*\)$/.test(s)) {
    neg = true;
    s = s.slice(1, -1);
} if (s.startsWith('-')) {
    neg = !neg;
    s = s.slice(1);
} if (s.startsWith('+'))
    s = s.slice(1); if (!/^(?:\d+|\d{1,3}(?:\.\d{3})+)(?:,\d{1,2})?$/.test(s))
    throw Error('Valor monetário BR inválido: ' + input); let [whole, dec = ''] = s.split(','); const cents = Number(whole.replaceAll('.', '')) * 100 + Number(dec.padEnd(2, '0')); if (!Number.isSafeInteger(cents))
    throw Error('Valor ultrapassa precisão segura.'); return neg ? -cents : cents; }
const csvEsc = v => { const value = String(v ?? ''); const safe = /^[\s]*[=+@-]/.test(value) && !/^\s*-?\d+(?:[.,]\d+)?\s*$/.test(value) ? "'" + value : value; return '"' + safe.replaceAll('"', '""') + '"'; };
function download(name, text, mime = 'text/csv;charset=utf-8') { const url = URL.createObjectURL(new Blob(['\ufeff', text], { type: mime })); const a = document.createElement('a'); a.href = url; a.download = name; a.click(); setTimeout(() => URL.revokeObjectURL(url), 800); }
function csvParse(text) { const raw = String(text).replace(/^\ufeff/, ''); const first = raw.split(/\r?\n/).find(s => s.trim()) || ''; const delimiter = [';', ',', '\t'].sort((a, b) => first.split(b).length - first.split(a).length)[0]; let rows = [], row = [], field = '', quoted = false; for (let i = 0; i < raw.length; i++) {
    const ch = raw[i];
    if (ch === '"') {
        if (quoted && raw[i + 1] === '"') {
            field += '"';
            i++;
        }
        else
            quoted = !quoted;
    }
    else if (ch === delimiter && !quoted) {
        row.push(field);
        field = '';
    }
    else if ((ch === '\n' || ch === '\r') && !quoted) {
        if (ch === '\r' && raw[i + 1] === '\n')
            i++;
        row.push(field);
        if (row.some(x => x.trim()))
            rows.push(row);
        row = [];
        field = '';
    }
    else {
        field += ch;
    }
} if (quoted)
    throw Error('CSV com aspas não fechadas.'); row.push(field); if (row.some(x => x.trim()))
    rows.push(row); return rows; }
function rowsToObjects(rows) { const header = rows[0]?.map(h => String(h ?? '').trim()) || []; if (!header.length)
    throw Error('Arquivo sem cabeçalho.'); return (rows.slice(1).filter(r => r.some(v => String(v ?? '').trim())).map(r => Object.fromEntries(header.map((h, i) => [h, r[i] ?? ''])))); }
let _hubCsrf = null;
async function hubToken() { const response = await fetch('/api/bootstrap', { credentials: 'same-origin', cache: 'no-store' }); if (!response.ok)
    throw Error('Servidor Python indisponível: abra pelo iniciar_windows.bat'); const data = await response.json(); _hubCsrf = data.csrf; return _hubCsrf; }
async function hubParse(file, kind) {
    const token = await hubToken();
    const fd = new FormData();
    fd.append('kind', kind);
    fd.append('file', file);
    const response = await fetch('/api/v2/parse', { method: 'POST', body: fd, credentials: 'same-origin', headers: { 'x-dmf-csrf': token } });
    const body = await response.json().catch(() => ({ detail: 'Servidor não respondeu com JSON' }));
    if (!response.ok)
        throw Error(typeof body.detail === 'string' ? body.detail : 'Falha de leitura do documento');
    return body;
}
async function hubArchive(file, kind, company, confirmed) {
    const token = await hubToken();
    const fd = new FormData();
    fd.append('file', file);
    fd.append('kind', kind);
    fd.append('company_id', company.id);
    fd.append('company_name', company.razao || '');
    fd.append('company_cnpj', company.cnpj || '');
    fd.append('confirm_scope', confirmed ? 'true' : 'false');
    const response = await fetch('/api/v2/archive', { method: 'POST', body: fd, credentials: 'same-origin', headers: { 'x-dmf-csrf': token } });
    const body = await response.json().catch(() => ({ detail: 'Resposta inválida' }));
    if (!response.ok)
        throw Error(typeof body.detail === 'string' ? body.detail : 'Falha de arquivo');
    return body;
}
async function fileToRows(file, kind = 'generic') {
    if (file.size > 15 * 1024 * 1024)
        throw Error('Limite: 15 MB por arquivo.');
    const name = file.name.toLowerCase();
    if (name.endsWith('.pdf') || kind === 'balancete' && name.endsWith('.xlsx')) {
        try {
            const result = await hubParse(file, kind === 'generic' ? 'support' : kind);
            const rows = result.rows || [];
            Object.defineProperty(rows, '_dmfMeta', { value: result.metadata || {}, configurable: true });
            return rows;
        }
        catch (e) {
            if (!(kind === 'balancete' && name.endsWith('.xlsx') && /Layout Balancete Domínio não identificado/.test(e.message)))
                throw e;
        }
    }
    if (name.endsWith('.json')) {
        const d = JSON.parse(await file.text());
        if (!Array.isArray(d))
            throw Error('O JSON deve conter lista.');
        return d;
    }
    if (name.endsWith('.xlsx') || name.endsWith('.xls')) {
        if (!window.XLSX)
            throw Error('Biblioteca XLSX não carregada.');
        const wb = window.XLSX.read(await file.arrayBuffer(), { type: 'array', cellDates: false });
        return window.XLSX.utils.sheet_to_json(wb.Sheets[wb.SheetNames[0]], { defval: '', raw: false });
    }
    return rowsToObjects(csvParse(await file.text()));
}
function findField(row, candidates) { const keys = Object.keys(row || {}); const norm = s => s.toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/[^a-z0-9]/g, ''); const wanted = candidates.map(norm); const k = keys.find(k => wanted.includes(norm(k))); return k ? row[k] : undefined; }
function toDate(s) { if (!s)
    return ''; const x = String(s).trim(); if (/^\d{2}\/\d{2}\/\d{4}$/.test(x))
    return x.split('/').reverse().join('-'); return x.slice(0, 10); }
const icNames = { grid: ['rect|3,3,7,7', 'rect|14,3,7,7', 'rect|14,14,7,7', 'rect|3,14,7,7'], building: ['rect|4,3,16,18', 'path|M9 21v-5h6v5', 'path|M9 7h.01M15 7h.01M9 11h.01M15 11h.01'], file: ['path|M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z', 'path|M14 2v6h6', 'path|M8 13h8M8 17h8'], shield: ['path|M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z', 'path|m9 12 2 2 4-4'], bank: ['rect|3,10,18,11', 'path|M12 2 2 8v2h20V8L12 2z', 'path|M7 14v3M12 14v3M17 14v3'], settings: ['circle|12,12,3', 'path|M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06-2 2-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-.99 1.51V21h-4v-.08a1.65 1.65 0 0 0-1.07-1.57 1.65 1.65 0 0 0-1.82.33l-.06.06-2-2 .06-.06a1.65 1.65 0 0 0 .33-1.82A1.65 1.65 0 0 0 4.85 15H4v-4h.85a1.65 1.65 0 0 0 1.51-1 1.65 1.65 0 0 0-.33-1.82l-.06-.06 2-2 .06.06a1.65 1.65 0 0 0 1.82.33A1.65 1.65 0 0 0 11 4.85V4h4v.85a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06 2 2-.06.06a1.65 1.65 0 0 0-.33 1.82A1.65 1.65 0 0 0 21 11h.08v4H21a1.65 1.65 0 0 0-1.6 1z'], plus: ['path|M12 5v14M5 12h14'], chevron: ['path|m6 9 6 6 6-6'], arrow: ['path|M5 12h14m-7-7 7 7-7 7'], exchange: ['path|M16 3l4 4-4 4M4 7h16M8 21l-4-4 4-4M20 17H4'], upload: ['path|M12 16V3m-5 5 5-5 5 5', 'path|M4 16v4a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-4'], download: ['path|M12 3v13m-5-5 5 5 5-5', 'path|M4 17v3a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-3'], search: ['circle|11,11,7', 'path|m20 20-4-4'], trend: ['path|M3 17l6-6 4 4 8-8', 'path|M15 7h6v6'], alert: ['path|M10.3 3.8 1.8 18.4A2 2 0 0 0 3.5 21h17a2 2 0 0 0 1.7-2.6L13.7 3.8a2 2 0 0 0-3.4 0z', 'path|M12 9v4M12 17h.01'], check: ['circle|12,12,9', 'path|m8 12 3 3 5-6'], clock: ['circle|12,12,9', 'path|M12 7v5l3 2'], database: ['ellipse|12,5,9,3', 'path|M3 5v14c0 4 18 4 18 0V5M3 12c0 4 18 4 18 0'], cloud: ['path|M20 17a4 4 0 0 0-1-7.87A7 7 0 0 0 5.6 11 3 3 0 0 0 6 17h14z'], filter: ['path|M4 7h16M7 12h10M10 17h4'], close: ['path|M18 6 6 18M6 6l12 12'], info: ['circle|12,12,10', 'path|M12 11v6M12 7h.01'], refresh: ['path|M20 11a8 8 0 0 0-14-5l-3 3M3 4v5h5M4 13a8 8 0 0 0 14 5l3-3M21 20v-5h-5'], eye: ['path|M2 12s4-7 10-7 10 7 10 7-4 7-10 7-10-7-10-7z', 'circle|12,12,3'], dots: ['circle|5,12,1', 'circle|12,12,1', 'circle|19,12,1'], log: ['path|M4 4h16v16H4zM8 9h8M8 13h8M8 17h5'], lock: ['rect|5,10,14,11', 'path|M8 10V7a4 4 0 0 1 8 0v3'], receipt: ['path|M4 3v18l4-2 4 2 4-2 4 2V3l-4 2-4-2-4 2z', 'path|M8 10h8M8 14h6'], spark: ['path|M12 2l2.3 7.7L22 12l-7.7 2.3L12 22l-2.3-7.7L2 12l7.7-2.3z'], calendar: ['rect|3,5,18,16', 'path|M16 3v4M8 3v4M3 10h18'], trash: ['path|M3 6h18M8 6V4h8v2M6 6l1 15h10l1-15M10 10v7M14 10v7'], menu: ['path|M4 6h16M4 12h16M4 18h16'] };
function I({ name = 'grid', size = 18, className = '' }) { return React.createElement("svg", { className: className, width: size, height: size, fill: "none", stroke: "currentColor", strokeWidth: "1.8", strokeLinecap: "round", strokeLinejoin: "round", viewBox: "0 0 24 24", "aria-hidden": "true" }, (icNames[name] || icNames.grid).map((x, i) => { let [k, v] = x.split('|'), a = v.split(',').map(Number); return k === 'path' ? React.createElement("path", { key: i, d: v }) : k === 'circle' ? React.createElement("circle", { key: i, cx: a[0], cy: a[1], r: a[2] }) : k === 'rect' ? React.createElement("rect", { key: i, x: a[0], y: a[1], width: a[2], height: a[3], rx: "1.6" }) : React.createElement("ellipse", { key: i, cx: a[0], cy: a[1], rx: a[2], ry: a[3] }); })); }
/* All persistent domain records have companyId. The demonstration dataset is synthetic. */
function seedData() {
    const id = 'company_demo';
    const iso = '2026-10-19T12:00:00.000Z';
    const mk = (type, extra) => ({ id: uuid(), companyId: id, type, createdAt: iso, source: 'DEMO FICTÍCIA', demo: true, ...extra });
    return { version: 1, activeCompanyId: id, companies: [{ id, razao: 'Empresa Demonstração · Dados fictícios', cnpj: '00.000.000/0000-00', taxRegime: 'Lucro Real', ie: 'NÃO SE APLICA', contact: 'Ambiente de exemplo', demo: true, createdAt: iso }], notes: [
            { ...mk('NFE', {}), accessKey: 'DEMO-NFE-0001', number: '10001', issuer: 'Fornecedor Exemplo A', recipient: 'Empresa Demonstração', direction: 'RECEBIDA', amount: 12850000, issuedAt: '2026-08-05', status: 'Autorizada', reference: 'DOC-101', xmlStored: false },
            { ...mk('NFE', {}), accessKey: 'DEMO-NFE-0002', number: '10002', issuer: 'Empresa Demonstração', recipient: 'Cliente Exemplo B', direction: 'EMITIDA', amount: 20990000, issuedAt: '2026-08-11', status: 'Autorizada', reference: 'DOC-102', xmlStored: false },
            { ...mk('NFSE', {}), accessKey: 'DEMO-NFSE-0003', number: '3002', issuer: 'Empresa Demonstração', recipient: 'Cliente Exemplo C', direction: 'EMITIDA', amount: 880000, issuedAt: '2026-08-14', status: 'Autorizada', reference: 'DOC-103', xmlStored: false },
            { ...mk('CTE', {}), accessKey: 'DEMO-CTE-0004', number: '4001', issuer: 'Transportadora Exemplo', recipient: 'Empresa Demonstração', direction: 'RECEBIDA', amount: 430000, issuedAt: '2026-08-16', status: 'Autorizada', reference: 'DOC-104', xmlStored: false },
            { ...mk('NFE', {}), accessKey: 'DEMO-NFE-0005', number: '10005', issuer: 'Empresa Demonstração', recipient: 'Cliente Exemplo D', direction: 'EMITIDA', amount: 6580000, issuedAt: '2026-08-20', status: 'Autorizada', reference: 'DOC-105', xmlStored: false }
        ],
        balances: [
            { ...mk('BALANCETE', {}), code: '1.1.1.01', description: 'Caixa geral', group: 'ATIVO', analytical: true, contra: false, current: 1200000, previous: 1150000, movement: 62000, period: '2026-08' },
            { ...mk('BALANCETE', {}), code: '1.1.1.02', description: 'Banco conta movimento', group: 'ATIVO', analytical: true, contra: false, current: 18460000, previous: 14120000, movement: 4210000, period: '2026-08' },
            { ...mk('BALANCETE', {}), code: '1.1.2.01', description: 'Clientes a receber (exemplo invertido)', group: 'ATIVO', analytical: true, contra: false, current: -286000, previous: 1850000, movement: 2136000, period: '2026-08' },
            { ...mk('BALANCETE', {}), code: '2.1.3.01', description: 'Fornecedores diversos', group: 'PASSIVO', analytical: true, contra: false, current: -14200000, previous: -13100000, movement: 1350000, period: '2026-08' },
            { ...mk('BALANCETE', {}), code: '3.1.1.01', description: 'Capital social', group: 'PL', analytical: true, contra: false, current: -25000000, previous: -25000000, movement: 0, period: '2026-08' },
            { ...mk('BALANCETE', {}), code: '4.1.1.01', description: 'Receitas de vendas', group: 'RECEITA', analytical: true, contra: false, current: -30850000, previous: -25000000, movement: 5400000, period: '2026-08' },
            { ...mk('BALANCETE', {}), code: '5.1.1.01', description: 'Custo das mercadorias vendidas', group: 'DESPESA', analytical: true, contra: false, current: 17800000, previous: 14200000, movement: 3200000, period: '2026-08' },
            { ...mk('BALANCETE', {}), code: '5.1.2.08', description: 'Despesas de manutenção', group: 'DESPESA', analytical: true, contra: false, current: 0, previous: 0, movement: 0, period: '2026-08' }
        ],
        banks: [{ ...mk('BANCO', {}), reference: 'DOC-101', date: '2026-08-08', amount: -12850000, description: 'Pagamento fornecedor A' }, { ...mk('BANCO', {}), reference: 'DOC-102', date: '2026-08-15', amount: 20990000, description: 'Recebimento cliente B' }, { ...mk('BANCO', {}), reference: 'DOC-103', date: '2026-08-18', amount: 875000, description: 'Recebimento parcial ilustrativo' }],
        ledgers: [{ ...mk('RAZAO', {}), reference: 'DOC-101', date: '2026-08-08', amount: 12850000, account: '2.1.3.01', description: 'Baixa fornecedor' }, { ...mk('RAZAO', {}), reference: 'DOC-102', date: '2026-08-15', amount: 20990000, account: '1.1.1.02', description: 'Recebimento de cliente' }, { ...mk('RAZAO', {}), reference: 'DOC-103', date: '2026-08-18', amount: 880000, account: '1.1.1.02', description: 'Recebimento divergente' }],
        imports: [{ ...mk('IMPORTACAO', {}), kind: 'BALANCETE', filename: 'balancete_demo.csv', periodStart: '2026-08', periodEnd: '2026-08', records: 8, simulated: true }, { ...mk('IMPORTACAO', {}), kind: 'FISCAL_DEMO', filename: 'nfe_demo.xml', periodStart: '2026-08', periodEnd: '2026-08', records: 5, simulated: true }, { ...mk('IMPORTACAO', {}), kind: 'BANCO', filename: 'extrato_demo.csv', periodStart: '2026-08', periodEnd: '2026-08', records: 3, simulated: true }],
        activity: [{ ...mk('LOG', {}), text: 'Ambiente fictício preparado para testar a navegação', event: 'SEED', at: iso }], connections: [], finance: [], supports: [], viewMode: 'demo' };
}
const emptyState = () => ({ version: 1, activeCompanyId: null, companies: [], notes: [], balances: [], banks: [], ledgers: [], imports: [], activity: [], connections: [], finance: [], supports: [], viewMode: 'real' });
function normalizeState(state) { let base = emptyState(); const obj = { ...base, ...state }; for (const name of ['companies', 'notes', 'balances', 'banks', 'ledgers', 'imports', 'activity', 'connections', 'finance', 'supports'])
    if (!Array.isArray(obj[name]))
        obj[name] = []; if (obj.activeCompanyId && !obj.companies.some(c => c.id === obj.activeCompanyId))
    obj.activeCompanyId = obj.companies[0]?.id || null; return obj; }
const CompanyContext = createContext(null);
const AccountingDataContext = createContext(null);
function RootProviders({ children }) {
    const [db, setDb] = useState(null);
    const [hydrated, setHydrated] = useState(false);
    const [storageError, setStorageError] = useState('');
    useEffect(() => { try {
        const saved = localStorage.getItem(STORAGE);
        setDb(saved ? normalizeState(JSON.parse(saved)) : seedData());
    }
    catch (err) {
        setDb(seedData());
        setStorageError('Não foi possível ler os dados salvos; modo demonstração ativado.');
    }
    finally {
        setHydrated(true);
    } }, []);
    useEffect(() => { if (!hydrated || !db)
        return; try {
        localStorage.setItem(STORAGE, JSON.stringify(db));
        setStorageError('');
    }
    catch (err) {
        setStorageError('Armazenamento local indisponível ou cheio: alterações podem não persistir. Exporte os dados agora.');
    } }, [db, hydrated]);
    const patch = (fn) => setDb(s => fn(s));
    const selectCompany = id => patch(s => ({ ...s, activeCompanyId: id }));
    const addCompany = info => { const id = uuid(); patch(s => ({ ...s, companies: [...s.companies, { ...info, id, createdAt: NOW(), demo: false }], activeCompanyId: id, viewMode: 'real' })); return id; };
    const removeCompany = id => patch(s => { const companies = s.companies.filter(c => c.id !== id); return { ...s, companies, activeCompanyId: s.activeCompanyId === id ? (companies[0]?.id || null) : s.activeCompanyId, ...Object.fromEntries(['notes', 'balances', 'banks', 'ledgers', 'imports', 'activity', 'connections', 'finance', 'supports'].map(k => [k, s[k].filter(v => v.companyId !== id)])) }; });
    const addRecords = (type, records, log) => { if (!['notes', 'balances', 'banks', 'ledgers', 'imports', 'connections', 'finance', 'supports'].includes(type))
        throw Error('Tipo inválido'); patch(s => { const ids = new Set(s.companies.map(c => c.id)); if (records.some(r => !r.companyId || !ids.has(r.companyId)))
        throw Error('Registros sem empresa válida'); const companyId = records[0]?.companyId; if (records.some(r => r.companyId !== companyId))
        throw Error('Lote misturou empresas'); return { ...s, [type]: [...s[type], ...records], activity: [{ id: uuid(), companyId, event: type, text: log || `Importados ${records.length} registros`, at: NOW() }, ...s.activity].slice(0, 400) }; }); };
    const replaceCompanyRecords = (type, companyId, records) => patch(s => ({ ...s, [type]: [...s[type].filter(x => x.companyId !== companyId), ...records] }));
    const loadDemo = () => patch(s => { const demo = seedData(); const others = s.companies.filter(c => !c.demo); return { ...s, companies: [...others, ...demo.companies], ...Object.fromEntries(['notes', 'balances', 'banks', 'ledgers', 'imports', 'activity', 'connections', 'finance', 'supports'].map(k => [k, [...s[k].filter(x => x.companyId !== 'company_demo'), ...demo[k]]])), activeCompanyId: 'company_demo' }; });
    const clearDemo = () => removeCompany('company_demo');
    if (!db)
        return React.createElement("div", { className: "min-h-screen flex items-center justify-center text-slate-500 text-sm" }, "Preparando dados locais\u2026");
    const current = db.companies.find(c => c.id === db.activeCompanyId) || null;
    const selection = { db, current, companies: db.companies, activeCompanyId: db.activeCompanyId, selectCompany, addCompany, removeCompany, loadDemo, clearDemo, storageError };
    const accounting = { db, patch, addRecords, replaceCompanyRecords };
    return React.createElement(CompanyContext.Provider, { value: selection },
        React.createElement(AccountingDataContext.Provider, { value: accounting }, children));
}
const useCompanies = () => useContext(CompanyContext), useAccounting = () => useContext(AccountingDataContext);
function auditAccounts(balances, fiscalOutCents) {
    const issues = [];
    for (const a of balances) {
        if (!a.analytical)
            continue;
        const group = (a.group || '').toUpperCase();
        const expected = ['ATIVO', 'DESPESA'].includes(group) ? 'D' : ['PASSIVO', 'PL', 'RECEITA'].includes(group) ? 'C' : null;
        const nature = Number(a.current) > 0 ? 'D' : Number(a.current) < 0 ? 'C' : 'ZERO';
        if (expected && nature !== 'ZERO' && nature !== expected && !a.contra)
            issues.push({ id: `INV:${a.id}`, companyId: a.companyId, code: a.code, description: a.description, group: a.group, type: 'Conta invertida', severity: 'CRITICAL', period: a.period, amount: a.current, detail: `Saldo ${nature === 'D' ? 'devedor' : 'credor'} em conta de natureza presumida ${expected === 'D' ? 'devedora' : 'credora'}. Verifique lançamentos e eventuais contas redutoras; não é erro confirmado.` });
        const cur = Math.abs(Number(a.current) || 0), prev = Math.abs(Number(a.previous) || 0);
        if (a.previous != null && prev === 0 && cur !== 0)
            issues.push({ id: `BASE:${a.id}`, companyId: a.companyId, code: a.code, description: a.description, group: a.group, type: 'Base anterior zero', severity: 'WARNING', period: a.period, amount: a.current, detail: 'Não há base percentual no período anterior; revisar movimentações e abertura.' });
        else if (a.previous != null && prev > 0 && Math.abs(cur - prev) / prev > 0.3)
            issues.push({ id: `VAR:${a.id}`, companyId: a.companyId, code: a.code, description: a.description, group: a.group, type: 'Variação acima de 30%', severity: 'WARNING', period: a.period, amount: a.current, detail: `Variação absoluta de ${((cur - prev) / prev * 100).toFixed(1)}% em relação ao período anterior (comparação de módulo dos saldos). Revisar razão.` });
        if (fiscalOutCents > 10000000 && a.movement != null && Number(a.movement) === 0 && ['RECEITA', 'DESPESA'].includes(group))
            issues.push({ id: `ZERO:${a.id}`, companyId: a.companyId, code: a.code, description: a.description, group: a.group, type: 'Sem movimento na competência', severity: 'WARNING', period: a.period, amount: a.current, detail: 'Conta analítica sem movimento em período com emissão fiscal expressiva. Pode ser normal; verificar o razão e a competência.' });
    }
    return issues.sort((a, b) => (a.severity === 'CRITICAL' ? 0 : 1) - (b.severity === 'CRITICAL' ? 0 : 1));
}
function reconcile(notes, banks, ledgers) {
    const grouped = (items) => { const m = new Map(); for (const x of items) {
        const key = String(x.reference || '').trim().toUpperCase();
        if (!key)
            continue;
        if (!m.has(key))
            m.set(key, []);
        m.get(key).push(x);
    } return m; };
    const bm = grouped(banks), lm = grouped(ledgers);
    return notes.map(note => {
        const key = String(note.reference || '').trim().toUpperCase();
        const b = key ? (bm.get(key) || []) : [], l = key ? (lm.get(key) || []) : [];
        const goal = Number(note.amount);
        const expectedBank = note.direction === 'RECEBIDA' ? -Math.abs(goal) : Math.abs(goal);
        const bmExact = b.some(v => Number(v.amount) === expectedBank);
        const lmExact = l.some(v => Math.abs(Number(v.amount)) === Math.abs(goal));
        const bankPresent = b.length > 0, ledgerPresent = l.length > 0;
        let status = 'PENDENTE';
        if (bmExact && lmExact)
            status = 'CONCILIADO';
        else if (bankPresent && !bmExact || ledgerPresent && !lmExact)
            status = 'DIVERGENTE';
        else if (!bankPresent)
            status = 'PENDENTE_BANCO';
        else if (!ledgerPresent)
            status = 'PENDENTE_RAZAO';
        return { ...note, status, bankPresent, ledgerPresent, bmExact, lmExact, bankAmount: b[0]?.amount, ledgerAmount: l[0]?.amount };
    });
}
function noteMetrics(notes) { const sum = (direction) => notes.filter(x => x.direction === direction).reduce((s, x) => s + Number(x.amount), 0); return { received: sum('RECEBIDA'), issued: sum('EMITIDA'), nfe: notes.filter(x => x.type === 'NFE').length, nfse: notes.filter(x => x.type === 'NFSE').length, cte: notes.filter(x => x.type === 'CTE').length, withoutXml: notes.filter(x => !x.xmlStored).length }; }
function periodCoverage(imports) { const ps = imports.flatMap(x => [x.periodStart, x.periodEnd]).filter(x => /^\d{4}-\d{2}$/.test(x)).sort(); return ps.length ? `${ps[0]} → ${ps[ps.length - 1]}` : 'Não informado'; }
function demoBatch(companyId) { const f = uuid; const mk = (type, num, direction, amount, reference) => ({ id: f(), companyId, type, accessKey: `DEMO-SIEG-${type}-${num}`, number: String(num), issuer: direction === 'EMITIDA' ? 'Empresa Demonstração' : 'Fornecedor Fictício', recipient: direction === 'RECEBIDA' ? 'Empresa Demonstração' : 'Cliente Fictício', direction, amount, issuedAt: '2026-08-24', status: 'Autorizada', reference, xmlStored: false, demo: true, createdAt: NOW(), source: 'SIMULAÇÃO SIEG' }); return [mk('NFE', 10109, 'RECEBIDA', 719000, 'DOC-106'), mk('NFE', 10110, 'EMITIDA', 1840000, 'DOC-107'), mk('NFSE', 8801, 'EMITIDA', 160000, 'DOC-108'), mk('CTE', 5901, 'RECEBIDA', 80000, 'DOC-109')]; }
const idbName = 'DMF_HUB_LOCAL_FILES_V1';
function openVault() { return new Promise((resolve, reject) => { if (!window.indexedDB)
    return reject(Error('IndexedDB indisponível')); const req = indexedDB.open(idbName, 1); req.onupgradeneeded = () => { if (!req.result.objectStoreNames.contains('files'))
    req.result.createObjectStore('files', { keyPath: 'id' }); }; req.onsuccess = () => resolve(req.result); req.onerror = () => reject(req.error); }); }
async function storeFile(companyId, file, recordId) { const db = await openVault(); try {
    return await new Promise((resolve, reject) => { const tx = db.transaction('files', 'readwrite'); tx.objectStore('files').put({ id: recordId, companyId, name: file.name, size: file.size, type: file.type, blob: file, storedAt: NOW() }); tx.oncomplete = () => resolve(true); tx.onerror = () => reject(tx.error); });
}
finally {
    db.close();
} }
async function loadFile(id) { const db = await openVault(); try {
    return await new Promise((resolve, reject) => { const req = db.transaction('files', 'readonly').objectStore('files').get(id); req.onsuccess = () => resolve(req.result || null); req.onerror = () => reject(req.error); });
}
finally {
    db.close();
} }
async function removeCompanyFiles(companyId) { const db = await openVault(); try {
    return await new Promise((resolve, reject) => { const t = db.transaction('files', 'readwrite'), store = t.objectStore('files'); store.openCursor().onsuccess = e => { const c = e.target.result; if (c) {
        if (c.value.companyId === companyId)
            c.delete();
        c.continue();
    } }; t.oncomplete = () => resolve(); t.onerror = () => reject(t.error); });
}
finally {
    db.close();
} }
function useScoped() { const { db, current } = useCompanies(); return useMemo(() => { const id = current?.id; const scope = k => db[k].filter(x => x.companyId === id); const notes = scope('notes'), balances = scope('balances'), banks = scope('banks'), ledgers = scope('ledgers'), imports = scope('imports'), activity = scope('activity'); const metrics = noteMetrics(notes), issues = auditAccounts(balances, metrics.issued), rec = reconcile(notes, banks, ledgers); const latest = [...imports].sort((a, b) => String(b.createdAt).localeCompare(String(a.createdAt)))[0]; return { notes, balances, banks, ledgers, imports, activity, metrics, issues, rec, latest, coverage: periodCoverage(imports), sync: latest?.createdAt || null }; }, [db, current?.id]); }
const Badge = ({ type = 'muted', children }) => React.createElement("span", { className: 'tag tag-' + type }, children);
const Label = ({ children }) => React.createElement("label", { className: "block text-xs font-semibold text-slate-600 mb-2" }, children);
const Kpi = ({ icon, label, value, hint, tone = 'indigo', state }) => React.createElement("div", { className: "surface p-5 flex flex-col min-h-[156px]" },
    React.createElement("div", { className: "flex justify-between items-center mb-5" },
        React.createElement("span", { className: "text-[12px] font-semibold text-slate-500" }, label),
        React.createElement("span", { className: 'p-2 rounded-[10px] ' + (tone === 'rose' ? 'bg-rose-50 text-rose-600' : tone === 'emerald' ? 'bg-emerald-50 text-emerald-600' : 'bg-indigo-50 text-indigo-600') },
            React.createElement(I, { name: icon, size: 18 }))),
    React.createElement("div", { className: "metric-value text-[27px] leading-tight whitespace-nowrap" }, value),
    React.createElement("div", { className: "mt-3 text-[11px] text-slate-500" }, hint));
const SectionHead = ({ eyebrow, title, description, action }) => React.createElement("div", { className: "flex flex-mobile sm:items-end justify-between gap-4 mb-7" },
    React.createElement("div", null,
        React.createElement("div", { className: "text-[11px] font-extrabold tracking-[.14em] uppercase text-indigo-600 mb-2" }, eyebrow),
        React.createElement("h1", { className: "page-title text-[30px] tracking-[-.055em] font-bold text-slate-900 leading-tight" }, title),
        description && React.createElement("p", { className: "text-[13px] text-slate-500 mt-2 max-w-[700px] leading-relaxed" }, description)),
    action);
const Empty = ({ icon = 'database', title, description, action }) => React.createElement("div", { className: "surface min-h-[250px] flex flex-col justify-center items-center text-center p-10" },
    React.createElement("span", { className: "p-3 rounded-2xl bg-indigo-50 text-indigo-500 mb-4" },
        React.createElement(I, { name: icon, size: 23 })),
    React.createElement("h3", { className: "font-semibold text-slate-900" }, title),
    React.createElement("p", { className: "text-[12px] text-slate-500 max-w-[430px] mt-2 mb-4 leading-relaxed" }, description),
    action);
function ActivityTable({ imports, downloadOriginal, onViewAll }) { return React.createElement("div", { className: "surface overflow-hidden" },
    React.createElement("div", { className: "px-5 py-4 flex justify-between items-center border-b border-slate-100" },
        React.createElement("div", null,
            React.createElement("h3", { className: "text-sm font-semibold" }, "Hist\u00F3rico de fontes"),
            React.createElement("p", { className: "text-[11px] text-slate-500 mt-1" }, "\u00DAltima importa\u00E7\u00E3o \u2260 compet\u00EAncia cont\u00E1bil coberta")),
        onViewAll && React.createElement("button", { className: "text-indigo-600 text-xs font-semibold", onClick: onViewAll }, "Ver todas \u2192")),
    imports.length ? React.createElement("div", { className: "overflow-x-auto" },
        React.createElement("table", { className: "data-table" },
            React.createElement("thead", null,
                React.createElement("tr", null,
                    React.createElement("th", null, "Arquivo"),
                    React.createElement("th", null, "Origem"),
                    React.createElement("th", null, "Compet\u00EAncia"),
                    React.createElement("th", null, "Importado em"),
                    React.createElement("th", { className: "num" }, "Registros"),
                    React.createElement("th", null))),
            React.createElement("tbody", null, [...imports].sort((a, b) => String(b.createdAt).localeCompare(String(a.createdAt))).slice(0, onViewAll ? 5 : 50).map(x => React.createElement("tr", { key: x.id },
                React.createElement("td", null,
                    React.createElement("div", { className: "flex gap-2 items-center" },
                        React.createElement(I, { name: "file", size: 15, className: "text-slate-400" }),
                        React.createElement("span", { className: "font-medium text-slate-700 max-w-[220px] truncate", title: x.filename }, x.filename))),
                React.createElement("td", null,
                    React.createElement(Badge, { type: "muted" }, x.kind)),
                React.createElement("td", { className: "text-slate-500 tabular-nums whitespace-nowrap" },
                    x.periodStart || '—',
                    x.periodEnd && x.periodEnd !== x.periodStart ? ' – ' + x.periodEnd : ''),
                React.createElement("td", { className: "text-slate-500 whitespace-nowrap" }, dateFmt(x.createdAt)),
                React.createElement("td", { className: "num" }, num(x.records)),
                React.createElement("td", null, downloadOriginal ? React.createElement("button", { title: "Baixar arquivo original, se preservado no navegador", className: "text-indigo-600 hover:text-indigo-800", onClick: () => downloadOriginal(x) },
                    React.createElement(I, { name: "download", size: 17 })) : null)))))) : React.createElement("div", { className: "p-8 text-center text-sm text-slate-500" }, "Nenhum arquivo associado a esta empresa.")); }
function Dashboard({ go, onDownload }) {
    const { current } = useCompanies(), s = useScoped();
    if (!current)
        return React.createElement(Empty, { icon: "building", title: "Cadastre sua primeira empresa", description: "O painel 360\u00B0 depende de uma empresa ativa. Nenhuma informa\u00E7\u00E3o \u00E9 misturada entre empresas.", action: React.createElement("button", { className: "btn-primary", onClick: () => go('companies') },
                React.createElement(I, { name: "plus" }),
                " Cadastrar empresa") });
    const serious = s.issues.filter(x => x.severity === 'CRITICAL').length, warnings = s.issues.length - serious;
    const hasEvidence = s.balances.length > 0 || s.notes.length > 0;
    const health = hasEvidence ? Math.max(0, 100 - serious * 22 - warnings * 5 - s.rec.filter(r => r.status !== 'CONCILIADO').length * 6) : null;
    const allMonths = [...new Set([...s.notes.map(x => x.issuedAt?.slice(0, 7)), ...s.imports.flatMap(x => [x.periodStart, x.periodEnd])].filter(Boolean))].sort().slice(-6);
    const months = allMonths.length ? allMonths : ['—'];
    const chart = months.map(m => ({ month: m, issued: s.notes.filter(n => n.issuedAt?.startsWith(m) && n.direction === 'EMITIDA').reduce((a, n) => a + n.amount, 0), received: s.notes.filter(n => n.issuedAt?.startsWith(m) && n.direction === 'RECEBIDA').reduce((a, n) => a + n.amount, 0) }));
    const max = Math.max(...chart.flatMap(x => [x.issued, x.received]), 1);
    return React.createElement("div", { className: "stagger" },
        React.createElement(SectionHead, { eyebrow: "CENTRO DE CONTROLE \u00B7 VIS\u00C3O 360\u00B0", title: "Intelig\u00EAncia para decidir com precis\u00E3o", description: "Indicadores calculados exclusivamente com os documentos e registros da empresa ativa. Os dados de demonstra\u00E7\u00E3o s\u00E3o fict\u00EDcios.", action: React.createElement("button", { className: "btn-primary", onClick: () => go('audit') },
                React.createElement(I, { name: "shield", size: 16 }),
                " Executar auditoria") }),
        React.createElement("div", { className: "surface overflow-hidden mb-6", style: { background: 'linear-gradient(110deg,#151c3c 0%,#232b57 65%,#09123e 115%)', borderColor: '#2a3258' } },
            React.createElement("div", { className: "p-6 md:p-7 grid grid-cols-1 lg:grid-cols-[1fr_auto] gap-6 items-center text-white" },
                React.createElement("div", null,
                    React.createElement("div", { className: "text-[10px] uppercase tracking-[.16em] text-indigo-200 font-bold mb-2" }, current.demo ? 'AMBIENTE FICTÍCIO · SEM DADOS REAIS' : 'EMPRESA ATIVA · AMBIENTE LOCAL'),
                    React.createElement("h2", { className: "font-semibold text-[22px] md:text-[25px] tracking-tight" }, current.razao),
                    React.createElement("div", { className: "flex gap-2 flex-wrap mt-4" },
                        React.createElement("span", { className: "rounded-lg bg-white/10 text-white/80 text-xs px-3 py-2" }, current.cnpj),
                        React.createElement("span", { className: "rounded-lg bg-white/10 text-white/80 text-xs px-3 py-2" }, current.taxRegime),
                        React.createElement("span", { className: "rounded-lg bg-white/10 text-white/80 text-xs px-3 py-2" }, s.coverage))),
                React.createElement("div", { className: "flex items-center gap-4" },
                    React.createElement("div", { className: "relative w-20 h-20 flex items-center justify-center rounded-full", style: { background: health === null ? 'rgba(255,255,255,.14)' : `conic-gradient(#7f8fe1 ${health}%,rgba(255,255,255,.14) 0)` } },
                        React.createElement("div", { className: "w-[66px] h-[66px] bg-[#212950] rounded-full flex justify-center items-center flex-col" },
                            React.createElement("span", { className: "font-bold text-[23px] tabular-nums" }, health === null ? '—' : health),
                            React.createElement("span", { className: "text-[9px] text-indigo-200" }, "/ 100"))),
                    React.createElement("div", null,
                        React.createElement("div", { className: "font-semibold text-sm" }, "Indicador de revis\u00E3o"),
                        React.createElement("div", { className: "text-xs text-indigo-200 mt-1 max-w-[180px]" }, health === null ? 'Aguardando importações.' : 'Heurística de pendências — não é índice de solvência.'))))),
        React.createElement("div", { className: "grid-cards grid grid-cols-2 xl:grid-cols-4 gap-4 mb-6" },
            React.createElement(Kpi, { icon: "receipt", label: "Notas fiscais recebidas", value: s.notes.length ? money(s.metrics.received) : '—', hint: s.notes.length ? `${num(s.notes.filter(x => x.direction === 'RECEBIDA').length)} documentos cadastrados` : 'Aguardando notas fiscais' }),
            React.createElement(Kpi, { icon: "trend", label: "Notas fiscais emitidas", value: s.notes.length ? money(s.metrics.issued) : '—', hint: s.notes.length ? `${num(s.notes.filter(x => x.direction === 'EMITIDA').length)} documentos cadastrados` : 'Aguardando notas fiscais', tone: "emerald" }),
            React.createElement(Kpi, { icon: "alert", label: "Alertas de auditoria", value: s.balances.length ? String(s.issues.length) : '—', hint: `${serious} críticos · ${warnings} para revisar`, tone: "rose" }),
            React.createElement(Kpi, { icon: "exchange", label: "Concilia\u00E7\u00F5es em 3 fontes", value: s.notes.length ? `${s.rec.filter(x => x.status === 'CONCILIADO').length}/${s.rec.length}` : '—', hint: "Chave/refer\u00EAncia e valores exatos", tone: "emerald" })),
        React.createElement("div", { className: "grid grid-cols-1 xl:grid-cols-[1.5fr_1fr] gap-5 mb-6" },
            React.createElement("div", { className: "surface p-6" },
                React.createElement("div", { className: "flex justify-between items-start gap-3" },
                    React.createElement("div", null,
                        React.createElement("h3", { className: "font-semibold text-sm" }, "Fluxo de documentos fiscais"),
                        React.createElement("p", { className: "text-xs text-slate-500 mt-1" }, "Valores por emiss\u00E3o (n\u00E3o equivalem a caixa realizado)")),
                    React.createElement("span", { className: "flex items-center gap-3 text-[11px] text-slate-500" },
                        React.createElement("span", null,
                            React.createElement("b", { className: "inline-block w-2 h-2 rounded-full bg-indigo-500 mr-1" }),
                            "Emitidas"),
                        React.createElement("span", null,
                            React.createElement("b", { className: "inline-block w-2 h-2 rounded-full bg-sky-300 mr-1" }),
                            "Recebidas"))),
                React.createElement("div", { className: "h-[205px] mt-6 flex items-end gap-3 border-b border-slate-100 pb-1" }, chart.map((c, i) => React.createElement("div", { key: i, className: "flex-1 flex flex-col justify-end gap-1 h-full group", title: `${c.month}\nEmitidas ${money(c.issued)}\nRecebidas ${money(c.received)}` },
                    React.createElement("div", { className: "flex items-end justify-center h-full gap-1" },
                        React.createElement("div", { className: "w-[32%] rounded-t-md bg-indigo-500 transition-all", style: { height: `${c.issued === 0 ? 1 : Math.max(4, c.issued / max * 100)}%` } }),
                        React.createElement("div", { className: "w-[32%] rounded-t-md bg-sky-300", style: { height: `${c.received === 0 ? 1 : Math.max(4, c.received / max * 100)}%` } })),
                    React.createElement("span", { className: "text-[10px] font-medium text-center text-slate-500 whitespace-nowrap" }, c.month === '—' ? '—' : c.month.slice(5) + '/' + c.month.slice(2, 4))))),
                React.createElement("p", { className: "text-[11px] mt-4 text-slate-400" }, "Per\u00EDodos sem notas importadas aparecem com volume zero; n\u00E3o significa aus\u00EAncia de opera\u00E7\u00F5es.")),
            React.createElement("div", { className: "surface p-6" },
                React.createElement("h3", { className: "font-semibold text-sm mb-1" }, "Pontos de aten\u00E7\u00E3o"),
                React.createElement("p", { className: "text-xs text-slate-500 mb-5" }, "Auditoria determin\u00EDstica por conta anal\u00EDtica"),
                s.issues.length ? React.createElement("div", { className: "space-y-3" }, s.issues.slice(0, 4).map(a => React.createElement("button", { key: a.id, onClick: () => go('audit'), className: "w-full text-left border border-slate-100 rounded-xl p-3 hover:bg-slate-50 transition-colors" },
                    React.createElement("div", { className: "flex justify-between gap-2" },
                        React.createElement("div", { className: "text-xs font-semibold text-slate-800 truncate" }, a.description),
                        React.createElement(Badge, { type: a.severity === 'CRITICAL' ? 'bad' : 'warn' }, a.severity === 'CRITICAL' ? 'Crítico' : 'Atenção')),
                    React.createElement("div", { className: "text-[11px] text-slate-500 mt-2" },
                        a.type,
                        " \u00B7 Conta ",
                        a.code)))) : React.createElement("div", { className: "text-[12px] text-slate-500 py-10 text-center" }, s.balances.length ? 'Nenhum alerta gerado nas regras atuais.' : 'Importe um balancete para analisar saldos.'),
                React.createElement("button", { onClick: () => go('audit'), className: "text-xs font-semibold text-indigo-600 mt-5 flex items-center gap-2" },
                    "Ver diagn\u00F3stico completo ",
                    React.createElement(I, { name: "arrow", size: 14 })))),
        React.createElement("div", { className: "grid grid-cols-1 lg:grid-cols-[1fr_1fr] gap-5 mb-6" },
            React.createElement("div", { className: "surface p-5" },
                React.createElement("div", { className: "text-sm font-semibold mb-4" }, "Situa\u00E7\u00E3o das fontes"),
                React.createElement("div", { className: "grid grid-cols-2 gap-3" }, [{ title: 'Última importação', value: dateFmt(s.latest?.createdAt), icon: 'calendar' }, { title: 'Período abrangido', value: s.coverage, icon: 'clock' }, { title: 'Balancetes', value: String(s.imports.filter(x => x.kind === 'BALANCETE').length), icon: 'file' }, { title: 'XMLs originais acessíveis', value: `${s.imports.filter(x => x.originalSaved).length} arquivo(s)`, icon: 'database' }].map(x => React.createElement("div", { key: x.title, className: "rounded-xl bg-slate-50 p-3" },
                    React.createElement("span", { className: "text-[11px] text-slate-500 flex items-center gap-2" },
                        React.createElement(I, { name: x.icon, size: 13 }),
                        x.title),
                    React.createElement("div", { className: "text-[12px] font-semibold mt-2 text-slate-800 tabular-nums" }, x.value))))),
            React.createElement("div", { className: "surface p-5" },
                React.createElement("div", { className: "text-sm font-semibold mb-4" }, "Pr\u00F3ximas etapas"),
                React.createElement("div", { className: "space-y-3" }, [{ title: 'Conectar fontes fiscais', subtitle: 'Leitura de XML local e camada SIEG simulada', tab: 'sieg', icon: 'cloud' }, { title: 'Auditar contas analíticas', subtitle: 'Natureza, variações e ausência de movimento', tab: 'audit', icon: 'shield' }, { title: 'Cruzar notas, banco e razão', subtitle: 'Conciliar por referência e valores', tab: 'reconcile', icon: 'exchange' }].map(x => React.createElement("button", { key: x.tab, className: "w-full flex items-center text-left gap-3 group", onClick: () => go(x.tab) },
                    React.createElement("span", { className: "p-2.5 rounded-lg bg-slate-100 text-slate-500 group-hover:bg-indigo-50 group-hover:text-indigo-600" },
                        React.createElement(I, { name: x.icon, size: 16 })),
                    React.createElement("span", { className: "flex-1" },
                        React.createElement("div", { className: "font-semibold text-xs text-slate-800" }, x.title),
                        React.createElement("div", { className: "text-[11px] text-slate-500 mt-1" }, x.subtitle)),
                    React.createElement(I, { name: "arrow", size: 15, className: "text-slate-300 group-hover:text-indigo-500" })))))),
        React.createElement(ActivityTable, { imports: s.imports, downloadOriginal: onDownload, onViewAll: () => go('companies') }));
}
function Companies({ openCreate, onDelete, onDownload }) {
    const { companies, current, selectCompany, loadDemo } = useCompanies();
    const { db } = useAccounting();
    const s = useScoped();
    return React.createElement("div", { className: "stagger" },
        React.createElement(SectionHead, { eyebrow: "CADASTRO \u00B7 SEPARA\u00C7\u00C3O DE DADOS", title: "Gest\u00E3o de empresas", description: "Cada empresa tem importa\u00E7\u00F5es, notas, balancetes, movimentos banc\u00E1rios e alertas independentes. Selecione uma para atualizar todas as telas instantaneamente.", action: React.createElement("button", { className: "btn-primary", onClick: openCreate },
                React.createElement(I, { name: "plus", size: 16 }),
                " Cadastrar empresa") }),
        React.createElement("div", { className: "grid lg:grid-cols-[.9fr_1.1fr] gap-5 mb-6" },
            React.createElement("div", { className: "surface overflow-hidden" },
                React.createElement("div", { className: "py-4 px-5 border-b border-slate-100 flex justify-between items-center" },
                    React.createElement("h2", { className: "font-semibold text-sm" }, "Empresas cadastradas"),
                    React.createElement("span", { className: "text-xs text-slate-500 tabular-nums" }, companies.length)),
                companies.map(c => React.createElement("div", { key: c.id, className: 'border-b border-slate-100 last:border-none p-4 ' + (current?.id === c.id ? 'bg-indigo-50/50' : '') },
                    React.createElement("div", { className: "flex items-start gap-3" },
                        React.createElement("span", { className: "w-10 h-10 rounded-xl bg-indigo-50 text-indigo-600 flex items-center justify-center shrink-0" },
                            React.createElement(I, { name: "building", size: 19 })),
                        React.createElement("div", { className: "min-w-0 flex-1" },
                            React.createElement("div", { className: "font-semibold text-[13px] text-slate-800 truncate", title: c.razao }, c.razao),
                            React.createElement("div", { className: "text-[11px] text-slate-500 mt-1 tabular-nums" },
                                c.cnpj,
                                " \u00B7 ",
                                c.taxRegime),
                            React.createElement("div", { className: "mt-2 flex flex-wrap gap-2" },
                                c.demo && React.createElement(Badge, { type: "info" }, "Dados fict\u00EDcios"),
                                current?.id === c.id && React.createElement(Badge, { type: "ok" }, "Empresa ativa")))),
                    React.createElement("div", { className: "mt-3 flex gap-2" },
                        React.createElement("button", { className: "btn-outline !py-2 !text-xs flex-1", onClick: () => selectCompany(c.id), disabled: current?.id === c.id }, current?.id === c.id ? 'Selecionada' : 'Selecionar empresa'),
                        React.createElement("button", { className: "btn-outline !py-2 text-rose-600", onClick: () => onDelete(c), title: "Excluir empresa e dados associados" },
                            React.createElement(I, { name: "trash", size: 15 }))))),
                companies.length === 0 && React.createElement("div", { className: "p-7 text-xs text-slate-500" }, "Nenhuma empresa cadastrada."),
                React.createElement("div", { className: "p-4 border-t border-slate-100" },
                    React.createElement("button", { onClick: loadDemo, className: "text-xs text-indigo-600 font-semibold flex gap-2 items-center" },
                        React.createElement(I, { name: "spark", size: 15 }),
                        " ",
                        companies.some(c => c.demo) ? 'Recarregar dados fictícios' : 'Criar ambiente fictício de treinamento'))),
            React.createElement("div", { className: "surface p-6" },
                React.createElement("h3", { className: "font-semibold text-sm" }, current ? 'Dados da empresa selecionada' : 'Nenhuma empresa selecionada'),
                current ? React.createElement(React.Fragment, null,
                    React.createElement("div", { className: "grid grid-cols-2 gap-4 mt-6 text-xs" }, [['Razão social', current.razao], ['CNPJ', current.cnpj], ['Regime tributário', current.taxRegime], ['Inscrição estadual', current.ie || 'Não informada'], ['Contato', current.contact || 'Não informado'], ['Cadastrada em', dateFmt(current.createdAt)], ['Última importação', dateFmt(s.latest?.createdAt)], ['Competências importadas', s.coverage]].map(([k, v]) => React.createElement("div", { key: k, className: "border-b border-slate-100 pb-3" },
                        React.createElement("div", { className: "text-slate-500 mb-2" }, k),
                        React.createElement("div", { className: "font-semibold text-slate-800 tabular-nums break-words" }, v)))),
                    React.createElement("div", { className: "mt-6 p-4 rounded-xl bg-amber-50 text-amber-800 text-[12px] leading-relaxed flex gap-2" },
                        React.createElement(I, { name: "info", className: "shrink-0" }),
                        " Os dados ficam neste navegador, n\u00E3o em um banco corporativo. Salve c\u00F3pias e n\u00E3o use dados sens\u00EDveis em m\u00E1quinas compartilhadas.")) : React.createElement("p", { className: "text-xs text-slate-500 mt-4" }, "Cadastre uma empresa para iniciar."))),
        React.createElement(ActivityTable, { imports: s.imports, downloadOriginal: onDownload }));
}
function CompanyModal({ onClose, notify }) { const { addCompany, companies } = useCompanies(); const [form, setForm] = useState({ razao: '', cnpj: '', taxRegime: 'Lucro Real', ie: '', contact: '' }); const [error, setError] = useState(''); const change = (key, value) => setForm(s => ({ ...s, [key]: value })); const submit = e => { e.preventDefault(); if (!form.razao.trim())
    return setError('Informe a razão social.'); if (!validCnpj(form.cnpj))
    return setError('CNPJ inválido: confira os 14 dígitos verificadores.'); const d = form.cnpj.replace(/\D/g, ''); if (companies.some(c => c.cnpj.replace(/\D/g, '') === d))
    return setError('Este CNPJ já está cadastrado.'); addCompany({ ...form, razao: form.razao.trim(), cnpj: maskCnpj(form.cnpj) }); notify('Empresa cadastrada e selecionada.'); onClose(); }; return React.createElement("div", { className: "modal-mask", role: "dialog", "aria-modal": "true", "aria-label": "Cadastrar nova empresa" },
    React.createElement("form", { className: "modal-card", onSubmit: submit },
        React.createElement("div", { className: "flex justify-between gap-4 items-center p-6 border-b border-slate-100" },
            React.createElement("div", null,
                React.createElement("div", { className: "text-[11px] font-bold text-indigo-600 mb-1" }, "NOVO WORKSPACE"),
                React.createElement("h2", { className: "font-semibold text-lg" }, "Cadastrar nova empresa")),
            React.createElement("button", { type: "button", className: "btn-outline !p-2", onClick: onClose, "aria-label": "Fechar" },
                React.createElement(I, { name: "close" }))),
        React.createElement("div", { className: "p-6 space-y-4" },
            React.createElement("div", null,
                React.createElement(Label, null, "Raz\u00E3o social *"),
                React.createElement("input", { className: "field", required: true, placeholder: "Raz\u00E3o social conforme cadastro", value: form.razao, onChange: e => change('razao', e.target.value) })),
            React.createElement("div", { className: "grid grid-cols-1 sm:grid-cols-2 gap-4" },
                React.createElement("div", null,
                    React.createElement(Label, null, "CNPJ *"),
                    React.createElement("input", { className: "field tabular-nums", required: true, inputMode: "numeric", placeholder: "00.000.000/0000-00", value: maskCnpj(form.cnpj), onChange: e => change('cnpj', e.target.value) })),
                React.createElement("div", null,
                    React.createElement(Label, null, "Regime tribut\u00E1rio *"),
                    React.createElement("select", { className: "field", value: form.taxRegime, onChange: e => change('taxRegime', e.target.value) },
                        React.createElement("option", null, "Simples Nacional"),
                        React.createElement("option", null, "Lucro Presumido"),
                        React.createElement("option", null, "Lucro Real")))),
            React.createElement("div", { className: "grid grid-cols-1 sm:grid-cols-2 gap-4" },
                React.createElement("div", null,
                    React.createElement(Label, null, "Inscri\u00E7\u00E3o estadual"),
                    React.createElement("input", { className: "field", value: form.ie, onChange: e => change('ie', e.target.value), placeholder: "Opcional" })),
                React.createElement("div", null,
                    React.createElement(Label, null, "Pessoa de contato"),
                    React.createElement("input", { className: "field", value: form.contact, onChange: e => change('contact', e.target.value), placeholder: "Opcional" }))),
            error && React.createElement("div", { className: "text-rose-700 text-xs bg-rose-50 rounded-lg p-3" }, error),
            React.createElement("div", { className: "bg-indigo-50 text-indigo-700 rounded-lg p-3 text-[12px]" }, "A nova empresa come\u00E7a sem registros. Dados da empresa anterior n\u00E3o s\u00E3o copiados.")),
        React.createElement("div", { className: "flex justify-end gap-3 px-6 py-4 border-t border-slate-100" },
            React.createElement("button", { type: "button", className: "btn-outline", onClick: onClose }, "Cancelar"),
            React.createElement("button", { type: "submit", className: "btn-primary" },
                React.createElement(I, { name: "check", size: 16 }),
                " Criar empresa")))); }
function safeCompanyXml(node, company) { const tags = node.getElementsByTagName('*'); const find = key => Array.from(tags).find(el => el.localName === key)?.textContent?.trim() || ''; const issuerNode = Array.from(tags).find(el => el.localName === 'emit' || el.localName === 'prest'); const destNode = Array.from(tags).find(el => el.localName === 'dest' || el.localName === 'toma'); const inside = (parent, name) => parent ? Array.from(parent.getElementsByTagName('*')).find(el => el.localName === name)?.textContent?.trim() || '' : ''; const issuerCnpj = inside(issuerNode, 'CNPJ'), recipientCnpj = inside(destNode, 'CNPJ'); const idCompany = company.cnpj.replace(/\D/g, ''); if (!company.demo && issuerCnpj !== idCompany && recipientCnpj !== idCompany)
    throw Error('CNPJ do XML não corresponde à empresa selecionada (nem como emitente nem destinatário).'); return { find, inside, issuerNode, destNode, issuerCnpj, recipientCnpj }; }
function parseFiscalXml(text, file, company, selectedDirection) { const xml = new DOMParser().parseFromString(text, 'text/xml'); if (xml.querySelector('parsererror'))
    throw Error('XML inválido.'); const t = Array.from(xml.getElementsByTagName('*')); const rootNames = t.map(x => x.localName); const type = rootNames.includes('infNFe') ? 'NFE' : rootNames.includes('infCte') ? 'CTE' : rootNames.some(x => /nfse|infNfse|compNfse/i.test(x)) ? 'NFSE' : null; if (!type)
    throw Error('Layout XML não reconhecido como NFe, NFSe ou CTe.'); const c = safeCompanyXml(xml, company); const { find, inside, issuerNode, destNode, issuerCnpj, recipientCnpj } = c; const amountRaw = type === 'CTE' ? (find('vTPrest') || find('vRec')) : type === 'NFSE' ? (find('ValorServicos') || find('vLiq') || find('vServ') || find('ValorLiquidoNfse')) : find('vNF'); if (!amountRaw || !/^-?\d+(?:\.\d{1,2})?$/.test(amountRaw))
    throw Error('Valor total não localizado ou não é exato com 2 casas; PDF/XML fora do layout previsto.'); const amount = parseBRL(amountRaw.replace('.', ',')); if (amount <= 0)
    throw Error('Valor da nota deve ser positivo.'); const inf = t.find(x => x.localName === 'infNFe' || x.localName === 'infCte' || x.localName === 'infNFSe'); const accessKey = (inf?.getAttribute('Id') || find('chNFe') || find('chCTe') || find('CodigoVerificacao') || '').replace(/^NFe|^CTe/i, ''); if (!accessKey)
    throw Error('Identificador fiscal não localizado; não será inventado.'); const number = find('nNF') || find('nCT') || find('Numero') || find('nNFSe') || accessKey.slice(-9); const issuer = inside(issuerNode, 'xNome') || inside(issuerNode, 'RazaoSocial') || 'Não identificado', recipient = inside(destNode, 'xNome') || inside(destNode, 'RazaoSocial') || 'Não identificado'; const issuedAt = toDate(find('dhEmi') || find('dEmi') || find('DataEmissao')); if (!/^\d{4}-\d{2}-\d{2}$/.test(issuedAt))
    throw Error('Data de emissão não identificada.'); const direction = company.demo ? selectedDirection : issuerCnpj === company.cnpj.replace(/\D/g, '') ? 'EMITIDA' : recipientCnpj === company.cnpj.replace(/\D/g, '') ? 'RECEBIDA' : selectedDirection; return { companyId: company.id, id: uuid(), type, accessKey, number, issuer, recipient, direction, amount, issuedAt, status: 'Importada · situação fiscal não verificada', reference: accessKey, xmlStored: true, demo: false, createdAt: NOW(), source: file.name }; }
function SIEG({ notify, onViewXml, go }) {
    const { current } = useCompanies(), { db, patch, addRecords } = useAccounting();
    const s = useScoped();
    const [apiKey, setApiKey] = useState(''), [simulation, setSimulation] = useState(true), [apiResult, setApiResult] = useState(''), [busy, setBusy] = useState(false), [xmlBusy, setXmlBusy] = useState(false), [query, setQuery] = useState(''), [kind, setKind] = useState('TODAS'), [direction, setDirection] = useState('RECEBIDA'), [xmlFiles, setXmlFiles] = useState([]);
    const known = ['/api/v1/nfe/received', '/api/v1/nfe/issued', '/api/v1/nfse', '/api/v1/cte'];
    const connection = ([...db.connections].filter(x => x.companyId === current?.id).sort((a, b) => String(b.createdAt).localeCompare(String(a.createdAt)))[0]);
    if (!current)
        return React.createElement(Empty, { title: "Cadastre ou selecione uma empresa", description: "O hub fiscal s\u00F3 pode receber documentos vinculados a uma empresa ativa.", icon: "building" });
    const testConnection = async (e) => { e.preventDefault(); try {
        await hubToken();
        const resp = await fetch('/api/v2/sieg/status', { cache: 'no-store', credentials: 'same-origin' });
        const data = await resp.json();
        if (!resp.ok)
            throw Error(data.detail || 'API indisponível');
        setApiResult(data.configured ? 'Credencial no servidor: presente. A consulta real permanece DESABILITADA até homologação dos endpoints e permissões.' : 'Credencial ausente no servidor. A conexão real permanece DESABILITADA; configure nova chave pelo ambiente seguro do Windows.');
        notify('Estado da configuração consultado; nenhum documento SIEG foi sincronizado.');
    }
    catch (err) {
        setApiResult('Falha de consulta local: ' + err.message);
        notify(err.message, 'warn');
    } };
    const sync = () => { if (!simulation || !current.demo)
        return notify('Sincronização simulada permitida apenas na empresa fictícia.', 'warn'); setBusy(true); const incoming = demoBatch(current.id).filter(n => !s.notes.some(x => x.accessKey === n.accessKey)); const log = { id: uuid(), companyId: current.id, type: 'SIEG_DEMO', createdAt: NOW(), status: 'SIMULADO', fetched: incoming.length }; const imp = { id: uuid(), companyId: current.id, kind: 'SIEG_SIMULADO', filename: 'resposta_simulada_sieg.json', periodStart: '2026-08', periodEnd: '2026-08', records: incoming.length, simulated: true, createdAt: NOW() }; patch(prev => ({ ...prev, notes: [...prev.notes, ...incoming], connections: [...prev.connections, log], imports: [...prev.imports, imp], activity: [{ id: uuid(), companyId: current.id, text: `Simulação SIEG: ${incoming.length} notas adicionadas`, at: NOW(), event: 'SIEG' }, ...prev.activity] })); setApiResult('Sincronização SIMULADA finalizada; a API SIEG real não foi consultada.'); setBusy(false); notify(`${incoming.length} nota(s) fictícia(s) adicionada(s).`); };
    const importXml = async (e) => { e.preventDefault(); if (!xmlFiles.length)
        return notify('Selecione ao menos um XML.', 'warn'); setXmlBusy(true); try {
        const newNotes = [], newImports = [], errors = [];
        for (const f of xmlFiles) {
            try {
                if (f.size > 10 * 1024 * 1024)
                    throw Error('Arquivo excedeu 10 MB.');
                const n = parseFiscalXml(await f.text(), f, current, direction);
                if (s.notes.some(v => v.accessKey === n.accessKey) || newNotes.some(v => v.accessKey === n.accessKey))
                    throw Error('Nota já cadastrada (mesma chave).');
                const fileId = uuid();
                let originalSaved = false;
                try {
                    await storeFile(current.id, f, fileId);
                    originalSaved = true;
                }
                catch (err) {
                    notify('Armazenamento de arquivo original indisponível: metadados continuam salvos.', 'warn');
                }
                newNotes.push({ ...n, sourceFileId: originalSaved ? fileId : null, xmlStored: originalSaved });
                newImports.push({ id: fileId, companyId: current.id, kind: 'XML_' + n.type, filename: f.name, periodStart: n.issuedAt.slice(0, 7), periodEnd: n.issuedAt.slice(0, 7), records: 1, createdAt: NOW(), originalSaved, source: 'XML LOCAL' });
            }
            catch (err) {
                errors.push(`${f.name}: ${err.message}`);
            }
        }
        if (newNotes.length) {
            addRecords('notes', newNotes, `${newNotes.length} XML(s) fiscal(is) importado(s)`);
            addRecords('imports', newImports, `${newImports.length} fonte(s) XML preservada(s)`);
            notify(`${newNotes.length} nota(s) XML importada(s).`);
        }
        if (errors.length)
            notify(errors.slice(0, 2).join(' | '), 'warn');
        if (!newNotes.length && !errors.length)
            notify('Nada importado.', 'warn');
        setXmlFiles([]);
    }
    finally {
        setXmlBusy(false);
    } };
    const filtered = s.notes.filter(n => (kind === 'TODAS' || n.type === kind) && `${n.accessKey} ${n.issuer} ${n.recipient} ${n.number}`.toLowerCase().includes(query.toLowerCase())).sort((a, b) => String(b.issuedAt).localeCompare(String(a.issuedAt)));
    const exportNotes = () => download(`notas_${current.id}.csv`, [['Tipo', 'Chave', 'Emitente', 'Destinatário', 'Data', 'Direção', 'Valor (R$)', 'Situação'].join(';'), ...filtered.map(n => [n.type, n.accessKey, n.issuer, n.recipient, n.issuedAt, n.direction, (n.amount / 100).toFixed(2).replace('.', ','), n.status].map(csvEsc).join(';'))].join('\n'));
    return React.createElement("div", { className: "stagger" },
        React.createElement(SectionHead, { eyebrow: "SIEG \u00B7 CAPTURA E INTELIG\u00CANCIA FISCAL", title: "Central de documentos fiscais", description: "Integra\u00E7\u00E3o SIEG preparada para backend. Nesta vers\u00E3o, apenas a simula\u00E7\u00E3o e a importa\u00E7\u00E3o local de XML s\u00E3o execut\u00E1veis \u2014 nunca enviamos a chave diretamente do navegador.", action: React.createElement(Badge, { type: current.demo ? 'info' : 'warn' }, current.demo ? 'AMBIENTE DE DEMONSTRAÇÃO' : 'INTEGRAÇÃO REAL PENDENTE') }),
        React.createElement("div", { className: "grid-cards grid grid-cols-2 xl:grid-cols-4 gap-4 mb-6" },
            React.createElement(Kpi, { icon: "receipt", label: "NFe / NFSe / CTe", value: s.notes.length ? `${s.metrics.nfe} / ${s.metrics.nfse} / ${s.metrics.cte}` : '—', hint: "Documentos da empresa selecionada" }),
            React.createElement(Kpi, { icon: "download", label: "Total recebido em notas", value: s.notes.length ? money(s.metrics.received) : '—', hint: "N\u00E3o representa sa\u00EDda de caixa" }),
            React.createElement(Kpi, { icon: "upload", label: "Total emitido em notas", value: s.notes.length ? money(s.metrics.issued) : '—', hint: "N\u00E3o representa receita reconhecida", tone: "emerald" }),
            React.createElement(Kpi, { icon: "alert", label: "XML original n\u00E3o dispon\u00EDvel", value: s.notes.length ? String(s.metrics.withoutXml) : '—', hint: "Sem XML local recuper\u00E1vel \u00B7 categoriza\u00E7\u00E3o autom\u00E1tica: \u2014", tone: "rose" })),
        React.createElement("div", { className: "grid lg:grid-cols-2 gap-5 mb-6" },
            React.createElement("div", { className: "surface p-6" },
                React.createElement("div", { className: "flex items-center gap-3 mb-5" },
                    React.createElement("span", { className: "bg-indigo-50 text-indigo-600 p-2 rounded-xl" },
                        React.createElement(I, { name: "cloud" })),
                    React.createElement("div", null,
                        React.createElement("h3", { className: "font-semibold text-sm" }, "Configura\u00E7\u00E3o da SIEG"),
                        React.createElement("p", { className: "text-xs text-slate-500 mt-1" }, "Somente estrutura de integra\u00E7\u00E3o \u2014 sem tr\u00E1fego externo"))),
                React.createElement("form", { onSubmit: testConnection },
                    React.createElement("div", { className: "rounded-lg border border-indigo-100 bg-indigo-50 text-indigo-900 text-xs p-3" }, "A credencial SIEG n\u00E3o pode ser digitada nem exibida no navegador. Configure uma NOVA chave exclusivamente no backend local. O bot\u00E3o abaixo verifica somente se h\u00E1 configura\u00E7\u00E3o; n\u00E3o envia chamadas \u00E0 SIEG."),
                    React.createElement("div", { className: "text-[11px] text-amber-700 bg-amber-50 p-3 rounded-xl my-4 flex gap-2" },
                        React.createElement(I, { name: "lock", className: "shrink-0", size: 15 }),
                        " Revogue a chave previamente compartilhada e gere uma nova. O acesso real permanece desabilitado at\u00E9 valida\u00E7\u00E3o da API oficial SIEG."),
                    React.createElement("label", { className: "flex gap-2 items-center text-xs text-slate-600 my-4" },
                        React.createElement("input", { type: "checkbox", checked: simulation, onChange: e => setSimulation(e.target.checked), className: "accent-indigo-600" }),
                        " Usar simula\u00E7\u00E3o local, sem acesso \u00E0 SIEG"),
                    React.createElement("div", { className: "flex flex-wrap gap-2" },
                        React.createElement("button", { type: "submit", className: "btn-outline" },
                            React.createElement(I, { name: "shield", size: 16 }),
                            " Verificar configura\u00E7\u00E3o segura"),
                        React.createElement("button", { type: "button", className: "btn-primary", disabled: !current.demo || !simulation || busy, onClick: sync },
                            React.createElement(I, { name: "refresh", size: 16 }),
                            " Simular sincroniza\u00E7\u00E3o")),
                    apiResult && React.createElement("div", { className: "mt-4 rounded-xl bg-slate-50 p-3 text-xs text-slate-700" }, apiResult)),
                React.createElement("div", { className: "mt-5 text-[11px] text-slate-500" },
                    "\u00DAltima tentativa: ",
                    React.createElement("span", { className: "font-semibold" }, connection ? dateFmt(connection.createdAt) + ' (simulada)' : 'nenhuma'))),
            React.createElement("div", { className: "surface p-6" },
                React.createElement("h3", { className: "font-semibold text-sm" }, "Importar XMLs autorizados"),
                React.createElement("p", { className: "text-xs text-slate-500 mt-2 mb-5" }, "Para uso sem conex\u00E3o SIEG. XMLs s\u00E3o analisados localmente, sem verificar a situa\u00E7\u00E3o na SEFAZ."),
                React.createElement("form", { onSubmit: importXml },
                    React.createElement("div", { className: "file-zone" },
                        React.createElement("label", { className: "cursor-pointer text-xs text-indigo-600 font-semibold flex items-center gap-2" },
                            React.createElement(I, { name: "upload", size: 17 }),
                            " Selecionar arquivos XML",
                            React.createElement("input", { type: "file", multiple: true, accept: ".xml,text/xml,application/xml", className: "hidden", onChange: e => setXmlFiles([...e.target.files]) })),
                        React.createElement("p", { className: "text-xs text-slate-500 mt-3" }, xmlFiles.length ? `${xmlFiles.length} arquivo(s) selecionado(s)` : 'NFe, CTe e layouts comuns NFSe (dependem de campos reconhecidos).')),
                    current.demo ? React.createElement("div", { className: "mt-4" },
                        React.createElement(Label, null, "Natureza dos documentos na simula\u00E7\u00E3o"),
                        React.createElement("select", { className: "field", value: direction, onChange: e => setDirection(e.target.value) },
                            React.createElement("option", { value: "RECEBIDA" }, "Recebida"),
                            React.createElement("option", { value: "EMITIDA" }, "Emitida"))) : null,
                    React.createElement("button", { className: "btn-primary mt-4", type: "submit", disabled: xmlBusy || !xmlFiles.length },
                        React.createElement(I, { name: "upload", size: 16 }),
                        " ",
                        xmlBusy ? 'Processando…' : 'Importar XMLs')),
                React.createElement("div", { className: "text-[11px] text-slate-500 mt-5" },
                    "Endpoints planejados para proxy autenticado: ",
                    known.join(' · '),
                    ". Estes caminhos s\u00E3o contratos simulados, n\u00E3o endpoints p\u00FAblicos verificados."))),
        React.createElement("div", { className: "surface overflow-hidden" },
            React.createElement("div", { className: "flex flex-mobile sm:items-center justify-between gap-4 p-5 border-b border-slate-100" },
                React.createElement("div", null,
                    React.createElement("h3", { className: "text-sm font-semibold" }, "Monitor fiscal"),
                    React.createElement("p", { className: "text-[11px] text-slate-500 mt-1" }, "Sem confirma\u00E7\u00E3o externa de autoriza\u00E7\u00E3o e sem categoriza\u00E7\u00E3o autom\u00E1tica.")),
                React.createElement("div", { className: "flex flex-wrap items-center gap-2" },
                    React.createElement("input", { className: "field !w-[210px]", placeholder: "Buscar documento\u2026", value: query, onChange: e => setQuery(e.target.value) }),
                    React.createElement("select", { className: "field !w-[100px]", value: kind, onChange: e => setKind(e.target.value) },
                        React.createElement("option", null, "TODAS"),
                        React.createElement("option", null, "NFE"),
                        React.createElement("option", null, "NFSE"),
                        React.createElement("option", null, "CTE")),
                    React.createElement("button", { className: "btn-outline", onClick: exportNotes, disabled: !filtered.length },
                        React.createElement(I, { name: "download", size: 15 }),
                        " Exportar"))),
            filtered.length ? React.createElement("div", { className: "overflow-x-auto" },
                React.createElement("table", { className: "data-table" },
                    React.createElement("thead", null,
                        React.createElement("tr", null,
                            React.createElement("th", null, "Documento / Chave"),
                            React.createElement("th", null, "Emitente"),
                            React.createElement("th", null, "Destinat\u00E1rio"),
                            React.createElement("th", null, "Emiss\u00E3o"),
                            React.createElement("th", null, "Fluxo"),
                            React.createElement("th", { className: "num" }, "Valor"),
                            React.createElement("th", null, "Situa\u00E7\u00E3o"),
                            React.createElement("th", null))),
                    React.createElement("tbody", null, filtered.map(n => React.createElement("tr", { key: n.id },
                        React.createElement("td", null,
                            React.createElement("div", { className: "text-xs font-semibold" },
                                n.type,
                                " \u00B7 ",
                                n.number),
                            React.createElement("div", { className: "text-[10px] text-slate-500 mt-1 max-w-[145px] truncate", title: n.accessKey }, n.accessKey)),
                        React.createElement("td", { className: "max-w-[200px] truncate", title: n.issuer }, n.issuer),
                        React.createElement("td", { className: "max-w-[180px] truncate", title: n.recipient }, n.recipient),
                        React.createElement("td", { className: "tabular-nums text-slate-500 whitespace-nowrap" }, n.issuedAt),
                        React.createElement("td", null,
                            React.createElement(Badge, { type: n.direction === 'EMITIDA' ? 'info' : 'muted' }, n.direction)),
                        React.createElement("td", { className: "num font-semibold" }, money(n.amount)),
                        React.createElement("td", null,
                            React.createElement(Badge, { type: "warn" }, n.demo ? 'Exemplo fictício' : 'Não validada na SEFAZ')),
                        React.createElement("td", null,
                            React.createElement("button", { className: "text-indigo-600 font-semibold text-[11px] whitespace-nowrap hover:underline", onClick: () => onViewXml(n) }, n.xmlStored ? 'Ver XML' : 'Ver detalhes'),
                            React.createElement("button", { className: "block text-indigo-600 font-semibold text-[11px] whitespace-nowrap hover:underline mt-2", onClick: () => go('reconcile') }, "Conciliar \u2192"))))))) : React.createElement("div", { className: "p-9 text-center text-xs text-slate-500" }, "Nenhuma nota fiscal neste filtro.")));
}
function balanceMoney(v) { const s = String(v ?? '').trim(); if (!s)
    throw Error('Saldo vazio'); if (/[DC]$/i.test(s)) {
    const nature = s.slice(-1).toUpperCase();
    const abs = Math.abs(parseBRL(s.slice(0, -1)));
    return nature === 'C' ? -abs : abs;
} return parseBRL(s); }
function fmtBalance(v) { if (v == null)
    return '—'; return money(Math.abs(v)) + ' ' + (v < 0 ? 'C' : v > 0 ? 'D' : '—'); }
function Audit({ notify }) {
    const { current } = useCompanies(), { addRecords, replaceCompanyRecords } = useAccounting(), s = useScoped();
    const [auditFilter, setAuditFilter] = useState('TODOS'), [term, setTerm] = useState(''), [file, setFile] = useState(null), [rows, setRows] = useState(null), [period, setPeriod] = useState('2026-08'), [certify, setCertify] = useState(false), [isBusy, setBusy] = useState(false);
    const [loadError, setLoadError] = useState('');
    const [sourceMeta, setSourceMeta] = useState(null);
    if (!current)
        return React.createElement(Empty, { title: "Cadastre uma empresa antes da auditoria", description: "Todas as an\u00E1lises e alertas ser\u00E3o mantidos exclusivamente na empresa selecionada.", icon: "shield" });
    const read = async (f) => { if (!f)
        return; setFile(f); setLoadError(''); setRows(null); setCertify(false); setSourceMeta(null); try {
        const raw = await fileToRows(f, 'balancete');
        setSourceMeta(raw._dmfMeta || null);
        if (!raw.length)
            throw Error('Arquivo sem registros.');
        if (raw.length > 25000)
            throw Error('Limite de 25 mil linhas nesta demonstração.');
        setRows(raw);
    }
    catch (err) {
        setLoadError(err.message);
    } };
    const doImport = async (e) => { e.preventDefault(); if (!file || !rows || !certify)
        return notify('Carregue o arquivo e confirme os critérios de saldo.', 'warn'); if (sourceMeta?.cnpj && sourceMeta.cnpj.replace(/\D/g, '') !== String(current.cnpj).replace(/\D/g, ''))
        return notify('CNPJ do balancete diverge da empresa ativa.', 'warn'); setBusy(true); try {
        if (!/^\d{4}-(0[1-9]|1[0-2])$/.test(period))
            throw Error('Competência inválida. Use AAAA-MM.');
        const records = rows.map((r, i) => { const code = findField(r, ['codigo', 'conta', 'codigo_conta', 'conta_contabil']); const description = findField(r, ['descricao', 'nome', 'descricao_conta']); let group = String(findField(r, ['grupo', 'grupo_contabil', 'natureza_grupo']) || '').toUpperCase().trim(); group = group === 'PATRIMONIO LIQUIDO' ? 'PL' : group === 'RESULTADO/RECEITA' ? 'RECEITA' : group; const analyticField = findField(r, ['analitica', 'analitico', 'tipo_conta']); if (!code || !description || !['ATIVO', 'PASSIVO', 'PL', 'RECEITA', 'DESPESA'].includes(group))
            throw Error(`Linha ${i + 2}: informe código, descrição e grupo (ATIVO, PASSIVO, PL, RECEITA ou DESPESA).`); if (analyticField === undefined || analyticField === '')
            throw Error(`Linha ${i + 2}: é obrigatório indicar se a conta é analítica.`); const analytic = /^(1|s|sim|true|a|analitica|analitico)$/i.test(String(analyticField).trim()); const cur = findField(r, ['saldo_atual', 'saldo_final', 'atual']); const prev = findField(r, ['saldo_anterior', 'anterior']); const mov = findField(r, ['movimento', 'movimentacao', 'atividade']); const contra = /^(1|s|sim|true)$/i.test(String(findField(r, ['redutora', 'conta_redutora', 'contra']) || 'nao')); return { id: uuid(), companyId: current.id, type: 'BALANCETE', code: String(code).trim(), description: String(description).trim(), group, analytical: analytic, contra, current: balanceMoney(cur), previous: prev == null || prev === '' ? null : balanceMoney(prev), movement: mov == null || mov === '' ? null : Math.abs(balanceMoney(mov)), period: String(findField(r, ['competencia', 'periodo']) || period).trim(), sourceScope: sourceMeta?.scope || '', sourcePeriod: sourceMeta?.start && sourceMeta?.end ? sourceMeta.start + ' - ' + sourceMeta.end : '', createdAt: NOW(), source: file.name }; });
        if (records.some(x => !/^\d{4}-(0[1-9]|1[0-2])$/.test(x.period)))
            throw Error('Competência inválida em uma linha do balancete.');
        const repeated = new Set();
        for (const x of records) {
            const k = x.period + '|' + x.code;
            if (repeated.has(k))
                throw Error(`Duplicidade de conta/competência no arquivo: ${k}`);
            repeated.add(k);
        }
        const stamp = uuid();
        let saved = false;
        try {
            await storeFile(current.id, file, stamp);
            saved = true;
        }
        catch (err) {
            notify('Não foi possível preservar o original; exporte uma cópia de segurança.', 'warn');
        }
        if (file.name.toLowerCase().endsWith('.xlsx') && sourceMeta) {
            try {
                await hubArchive(file, 'balancete', current, certify);
            }
            catch (err) {
                notify('Cópia do balancete no servidor não salva: ' + err.message, 'warn');
            }
        }
        const periods = records.map(x => x.period).sort();
        replaceCompanyRecords('balances', current.id, [...s.balances.filter(x => !records.some(r => r.period === x.period)), ...records]);
        addRecords('imports', [{ id: stamp, companyId: current.id, kind: 'BALANCETE', filename: file.name, sourceScope: sourceMeta?.scope || '', sourcePeriod: sourceMeta?.start && sourceMeta?.end ? sourceMeta.start + ' - ' + sourceMeta.end : '', periodStart: periods[0], periodEnd: periods[periods.length - 1], records: records.length, createdAt: NOW(), originalSaved: saved, source: 'IMPORTAÇÃO LOCAL' }], `Balancete de ${records.length} conta(s) importado`);
        setRows(null);
        setFile(null);
        setCertify(false);
        notify(`${records.length} conta(s) carregada(s). A base anterior da empresa foi substituída.`);
    }
    catch (err) {
        notify(err.message, 'warn');
    }
    finally {
        setBusy(false);
    } };
    const filtered = s.issues.filter(x => (auditFilter === 'TODOS' || x.severity === auditFilter) && (`${x.code} ${x.description} ${x.type}`.toLowerCase().includes(term.toLowerCase())));
    const critical = s.issues.filter(x => x.severity === 'CRITICAL').length;
    const exportAudit = () => download(`auditoria_${current.id}.csv`, [['Conta', 'Descrição', 'Grupo', 'Tipo', 'Severidade', 'Competência', 'Saldo (centavos)', 'Explicação'].join(';'), ...filtered.map(x => [x.code, x.description, x.group, x.type, x.severity, x.period, String(x.amount), x.detail].map(csvEsc).join(';'))].join('\n'));
    const sample = () => { const sample = [['codigo', 'descricao', 'grupo', 'analitica', 'redutora', 'competencia', 'saldo_atual', 'saldo_anterior', 'movimento'], ['1.1.1.01', 'Caixa', 'ATIVO', 'SIM', 'NAO', '2026-08', '1200,00D', '1100,00D', '400,00'], ['2.1.3.01', 'Fornecedores', 'PASSIVO', 'SIM', 'NAO', '2026-08', '5500,00C', '4000,00C', '1500,00']]; download('modelo_balancete_dmf.csv', sample.map(r => r.map(csvEsc).join(';')).join('\n')); };
    return React.createElement("div", { className: "stagger" },
        React.createElement(SectionHead, { eyebrow: "BALANCETE \u00B7 AUDITORIA DETERMIN\u00CDSTICA", title: "Diagn\u00F3stico cont\u00E1bil 360\u00B0", description: "Verifica\u00E7\u00E3o de contas anal\u00EDticas com natureza presumida, oscila\u00E7\u00E3o de saldos e movimenta\u00E7\u00E3o inexistente. Alertas s\u00E3o ind\u00EDcios para revis\u00E3o; n\u00E3o geram lan\u00E7amentos.", action: React.createElement("button", { className: "btn-outline", onClick: exportAudit, disabled: !filtered.length },
                React.createElement(I, { name: "download", size: 16 }),
                " Exportar alertas") }),
        s.balances.some(x => String(x.sourceScope || "").includes("CONSOLIDADO")) && React.createElement("div", { className: "rounded-xl bg-amber-50 border border-amber-200 p-4 text-amber-900 text-xs mb-5" },
            React.createElement("b", null, "Escopo consolidado:"),
            " se os lançamentos são centralizados na matriz, este é o escopo contábil esperado. Os saldos representam o conjunto de estabelecimentos abrangidos e não devem ser repartidos por filial. Confirme separadamente o escopo fiscal antes de comparar."),
        React.createElement("div", { className: "grid-cards grid grid-cols-2 xl:grid-cols-4 gap-4 mb-6" },
            React.createElement(Kpi, { icon: "database", label: "Contas importadas", value: num(s.balances.length), hint: `${s.balances.filter(x => x.analytical).length} analíticas` }),
            React.createElement(Kpi, { icon: "alert", label: "Contas invertidas", value: num(critical), hint: "Natureza presumida divergente", tone: "rose" }),
            React.createElement(Kpi, { icon: "trend", label: "Varia\u00E7\u00F5es e observa\u00E7\u00F5es", value: num(s.issues.length - critical), hint: "Acima de 30% ou sem movimento" }),
            React.createElement(Kpi, { icon: "calendar", label: "Compet\u00EAncias lidas", value: [...new Set(s.balances.map(x => x.period))].sort().join(', ') || '—', hint: "Origem: balancete importado" })),
        React.createElement("div", { className: "surface p-6 mb-5" },
            React.createElement("div", { className: "flex justify-between items-start flex-mobile gap-4" },
                React.createElement("div", null,
                    React.createElement("h3", { className: "font-semibold text-sm" }, "Importar balancete anal\u00EDtico"),
                    React.createElement("p", { className: "text-xs text-slate-500 mt-2 max-w-[730px]" }, "PDF nativo homologado, Excel do Balancete Dom\u00EDnio, CSV ou JSON. O leitor detecta colunas e diferencia sint\u00E9ticas de anal\u00EDticas. Sufixo D/C suportado. N\u00E3o deduzimos contas nem grupos automaticamente.")),
                React.createElement("button", { className: "btn-outline shrink-0", onClick: sample },
                    React.createElement(I, { name: "download", size: 15 }),
                    " Baixar modelo")),
            sourceMeta && React.createElement("div", { className: "mt-4 rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-xs text-amber-900" },
                "Origem: ",
                sourceMeta.scope || "estrutura tabular",
                " \u00B7 Per\u00EDodo ",
                sourceMeta.start || "?",
                " a ",
                sourceMeta.end || "?",
                ". N\u00E3o s\u00E3o duas compet\u00EAncias mensais. ",
                sourceMeta.warnings?.join(" ")),
            React.createElement("form", { onSubmit: doImport, className: "mt-5" },
                React.createElement("div", { className: "grid lg:grid-cols-[1.3fr_.7fr] gap-4 items-start" },
                    React.createElement("div", { className: "file-zone" },
                        React.createElement("label", { className: "cursor-pointer font-semibold text-indigo-600 text-xs flex items-center gap-2" },
                            React.createElement(I, { name: "upload", size: 17 }),
                            " Escolher Balancete PDF / XLSX / CSV / JSON",
                            React.createElement("input", { type: "file", accept: ".csv,.xls,.xlsx,.json,.pdf", className: "hidden", onChange: e => read(e.target.files?.[0]) })),
                        React.createElement("div", { className: "text-xs text-slate-500 mt-3" }, file ? file.name : 'Nenhum arquivo selecionado'),
                        React.createElement("div", { className: "text-[11px] mt-2 text-slate-400" }, rows ? `${num(rows.length)} registros prontos para validação` : 'O leitor reconhece o XLSX do sistema contábil. PDF de Balancete exige layout homologado.'),
                        loadError && React.createElement("div", { className: "mt-3 text-xs text-rose-700" }, loadError)),
                    React.createElement("div", null,
                        React.createElement(Label, null, "Compet\u00EAncia padr\u00E3o"),
                        React.createElement("input", { className: "field tabular-nums", value: period, placeholder: "AAAA-MM", onChange: e => setPeriod(e.target.value) }),
                        React.createElement("div", { className: "text-[11px] text-slate-500 mt-3" },
                            "Substitui o balancete anterior ",
                            React.createElement("strong", null, "somente da empresa ativa"),
                            " ap\u00F3s a confirma\u00E7\u00E3o."))),
                rows && React.createElement("div", { className: "mt-4 border border-slate-100 rounded-xl overflow-auto max-h-[135px]" },
                    React.createElement("table", { className: "data-table" },
                        React.createElement("thead", null,
                            React.createElement("tr", null, Object.keys(rows[0] || {}).slice(0, 8).map(k => React.createElement("th", { key: k }, k)))),
                        React.createElement("tbody", null, rows.slice(0, 2).map((r, i) => React.createElement("tr", { key: i }, Object.values(r).slice(0, 8).map((v, j) => React.createElement("td", { key: j, className: "whitespace-nowrap" }, String(v).slice(0, 70)))))))),
                React.createElement("div", { className: "flex flex-mobile sm:items-center justify-between gap-4 mt-5" },
                    React.createElement("label", { className: "flex gap-2 items-start text-[11px] text-slate-600 leading-relaxed" },
                        React.createElement("input", { type: "checkbox", className: "accent-indigo-600 mt-0.5", checked: certify, onChange: e => setCertify(e.target.checked) }),
                        " ",
                        React.createElement("span", null, "Confirmei grupo, classifica\u00E7\u00E3o anal\u00EDtica, natureza D/C, compet\u00EAncia e que os saldos correspondem \u00E0 empresa selecionada.")),
                    React.createElement("button", { type: "submit", className: "btn-primary shrink-0", disabled: !rows || !certify || isBusy },
                        React.createElement(I, { name: "shield", size: 16 }),
                        " ",
                        isBusy ? 'Validando…' : 'Analisar balancete')))),
        React.createElement("div", { className: "surface overflow-hidden mb-5" },
            React.createElement("div", { className: "p-5 flex flex-mobile sm:items-center justify-between gap-4 border-b border-slate-100" },
                React.createElement("div", null,
                    React.createElement("h3", { className: "font-semibold text-sm" }, "Mapa de riscos e inconsist\u00EAncias"),
                    React.createElement("p", { className: "text-xs text-slate-500 mt-1" }, "Limite de varia\u00E7\u00E3o: 30% \u00B7 contas redutoras expl\u00EDcitas n\u00E3o recebem alerta autom\u00E1tico de natureza.")),
                React.createElement("div", { className: "flex gap-2" },
                    React.createElement("input", { value: term, onChange: e => setTerm(e.target.value), className: "field !w-[165px]", placeholder: "Conta ou descri\u00E7\u00E3o\u2026" }),
                    React.createElement("select", { value: auditFilter, onChange: e => setAuditFilter(e.target.value), className: "field !w-[138px]" },
                        React.createElement("option", { value: "TODOS" }, "Todos"),
                        React.createElement("option", { value: "CRITICAL" }, "Cr\u00EDticos"),
                        React.createElement("option", { value: "WARNING" }, "Aten\u00E7\u00E3o")))),
            filtered.length ? React.createElement("div", { className: "overflow-x-auto" },
                React.createElement("table", { className: "data-table" },
                    React.createElement("thead", null,
                        React.createElement("tr", null,
                            React.createElement("th", null, "Conta"),
                            React.createElement("th", null, "Descri\u00E7\u00E3o"),
                            React.createElement("th", null, "Ocorr\u00EAncia"),
                            React.createElement("th", null, "Compet\u00EAncia"),
                            React.createElement("th", { className: "num" }, "Saldo atual"),
                            React.createElement("th", null, "Risco"))),
                    React.createElement("tbody", null, filtered.map(a => React.createElement("tr", { key: a.id, title: a.detail },
                        React.createElement("td", { className: "font-semibold tabular-nums" }, a.code),
                        React.createElement("td", { className: "max-w-[240px]" },
                            React.createElement("div", { className: "font-medium" }, a.description),
                            React.createElement("div", { className: "text-[10px] text-slate-500 mt-1 truncate max-w-[260px]", title: a.detail }, a.detail)),
                        React.createElement("td", null, a.type),
                        React.createElement("td", { className: "tabular-nums" }, a.period),
                        React.createElement("td", { className: "num font-semibold whitespace-nowrap" }, fmtBalance(a.amount)),
                        React.createElement("td", null,
                            React.createElement(Badge, { type: a.severity === 'CRITICAL' ? 'bad' : 'warn' }, a.severity === 'CRITICAL' ? 'CRÍTICO' : 'REVISAR'))))))) : React.createElement("div", { className: "p-10 text-center text-xs text-slate-500" }, s.balances.length ? 'Nenhuma ocorrência com os filtros atuais.' : 'Importe um balancete para gerar alertas e auditoria.')),
        React.createElement("div", { className: "rounded-xl border border-amber-200 bg-amber-50 p-4 text-[12px] text-amber-900 flex gap-3" },
            React.createElement(I, { name: "info", className: "shrink-0" }),
            "Contas redutoras, compensa\u00E7\u00F5es, ajustes de avalia\u00E7\u00E3o e a natureza econ\u00F4mica das contas precisam de revis\u00E3o humana. Varia\u00E7\u00E3o acima de 30% n\u00E3o implica automaticamente erro ou fraude. O relat\u00F3rio n\u00E3o substitui raz\u00E3o, plano de contas ou fechamento."));
}
function Reconcile({ notify }) {
    const { current } = useCompanies(), { addRecords } = useAccounting(), s = useScoped();
    const [kind, setKind] = useState('BANCO'), [file, setFile] = useState(null), [rows, setRows] = useState(null), [ack, setAck] = useState(false), [err, setErr] = useState(''), [term, setTerm] = useState(''), [status, setStatus] = useState('TODOS'), [busy, setBusy] = useState(false);
    if (!current)
        return React.createElement(Empty, { title: "Selecione uma empresa para conciliar", description: "Os lan\u00E7amentos banc\u00E1rios e do raz\u00E3o ficam separados por companyId.", icon: "building" });
    const selectFile = async (f) => { if (!f)
        return; setFile(f); setRows(null); setErr(''); setAck(false); try {
        const raw = await fileToRows(f);
        if (!raw.length)
            throw Error('Sem registros');
        setRows(raw);
    }
    catch (e) {
        setErr(e.message);
    } };
    const process = async (e) => { e.preventDefault(); if (!file || !rows || !ack)
        return notify('Informe arquivo e confirme as regras.', 'warn'); setBusy(true); try {
        const records = rows.map((r, i) => { const reference = findField(r, ['documento', 'referencia', 'ref', 'chave', 'chave_acesso', 'numero_documento']); const val = findField(r, ['valor', 'valor_movimento', 'valor_lancamento']); if (!reference || !String(reference).trim())
            throw Error(`Linha ${i + 2}: documento/referência vazio.`); if (val == null || val === '')
            throw Error(`Linha ${i + 2}: valor vazio.`); const date = toDate(findField(r, ['data', 'data_movimento', 'data_lancamento']) || ''); const amount = parseBRL(val); if (kind === 'BANCO')
            return { id: uuid(), companyId: current.id, reference: String(reference).trim(), amount, date, description: String(findField(r, ['descricao', 'historico']) || ''), source: file.name, createdAt: NOW() }; return { id: uuid(), companyId: current.id, reference: String(reference).trim(), amount, account: String(findField(r, ['conta', 'conta_contabil']) || ''), date, description: String(findField(r, ['descricao', 'historico']) || ''), source: file.name, createdAt: NOW() }; });
        const k = new Set(records.map(x => x.reference));
        if (k.size !== records.length)
            throw Error('O arquivo contém referências repetidas. Este reconciliador exige uma linha única por documento; agrupe parcelas após análise manual.');
        const fileId = uuid();
        let saved = false;
        try {
            await storeFile(current.id, file, fileId);
            saved = true;
        }
        catch (e) {
            notify('Não foi possível salvar o arquivo original neste navegador.', 'warn');
        }
        addRecords(kind === 'BANCO' ? 'banks' : 'ledgers', records, `${records.length} registros importados de ${kind}`);
        const dates = records.map(x => x.date?.slice(0, 7)).filter(x => /^\d{4}-\d{2}$/.test(x)).sort();
        addRecords('imports', [{ id: fileId, companyId: current.id, kind, filename: file.name, periodStart: dates[0] || '', periodEnd: dates[dates.length - 1] || '', records: records.length, createdAt: NOW(), originalSaved: saved }], `Arquivo de ${kind} cadastrado`);
        setFile(null);
        setRows(null);
        setAck(false);
        notify(`${records.length} registros de ${kind} vinculados à empresa.`);
    }
    catch (e) {
        notify(e.message, 'warn');
    }
    finally {
        setBusy(false);
    } };
    const filtered = s.rec.filter(r => (status === 'TODOS' || r.status === status) && `${r.reference} ${r.number} ${r.issuer} ${r.recipient}`.toLowerCase().includes(term.toLowerCase()));
    const n = (label) => s.rec.filter(x => x.status === label).length;
    const exportRec = () => download(`conciliacao_tripla_${current.id}.csv`, [['Referencia', 'Tipo', 'Direção', 'Valor Nota', 'Valor Banco', 'Valor Razão', 'Status'].join(';'), ...filtered.map(x => [x.reference, x.type, x.direction, (x.amount / 100).toFixed(2).replace('.', ','), x.bankAmount == null ? '' : (x.bankAmount / 100).toFixed(2).replace('.', ','), x.ledgerAmount == null ? '' : (x.ledgerAmount / 100).toFixed(2).replace('.', ','), x.status].map(csvEsc).join(';'))].join('\n'));
    const sample = () => { const arr = [['documento', 'data', 'valor', 'descricao'], ['DOC-101', '2026-08-08', '-128500,00', 'Pagamento exemplo'], ['DOC-102', '2026-08-15', '209900,00', 'Recebimento exemplo']]; download('modelo_' + kind.toLowerCase() + '.csv', arr.map(row => row.map(csvEsc).join(';')).join('\n')); };
    return React.createElement("div", { className: "stagger" },
        React.createElement(SectionHead, { eyebrow: "DOM\u00CDNIO \u00B7 CONCILIA\u00C7\u00C3O DE TR\u00CAS FONTES", title: "Notas \u00D7 Banco \u00D7 Raz\u00E3o", description: "Modelo preparat\u00F3rio de concilia\u00E7\u00E3o por refer\u00EAncia expl\u00EDcita e valores exatos. N\u00E3o lan\u00E7a no Dom\u00EDnio, n\u00E3o l\u00EA OFX neste HTML e n\u00E3o considera baixas parciais como equival\u00EAncia exata.", action: React.createElement("button", { className: "btn-outline", onClick: exportRec, disabled: !filtered.length },
                React.createElement(I, { name: "download", size: 15 }),
                " Exportar concilia\u00E7\u00E3o") }),
        React.createElement("div", { className: "grid-cards grid grid-cols-2 xl:grid-cols-4 gap-4 mb-6" },
            React.createElement(Kpi, { icon: "check", label: "Tr\u00EAs fontes coincidentes", value: num(n('CONCILIADO')), hint: "Refer\u00EAncia + valor exato", tone: "emerald" }),
            React.createElement(Kpi, { icon: "clock", label: "Pendente banco", value: num(n('PENDENTE_BANCO')), hint: "Sem refer\u00EAncia localizada" }),
            React.createElement(Kpi, { icon: "alert", label: "Diverg\u00EAncia de valor", value: num(n('DIVERGENTE')), hint: "Banco ou raz\u00E3o \u2260 nota", tone: "rose" }),
            React.createElement(Kpi, { icon: "file", label: "Pendente raz\u00E3o", value: num(n('PENDENTE_RAZAO')), hint: "Sem lan\u00E7amento cont\u00E1bil" })),
        React.createElement("div", { className: "grid lg:grid-cols-[.95fr_1.05fr] gap-5 mb-6" },
            React.createElement("div", { className: "surface p-6" },
                React.createElement("div", { className: "font-semibold text-sm" }, "Importar arquivo de concilia\u00E7\u00E3o"),
                React.createElement("p", { className: "text-xs text-slate-500 mt-2 mb-5" }, "Informe explicitamente documento, data e valor. Movimenta\u00E7\u00F5es banc\u00E1rias precisam de sinal negativo para pagamentos, positivo para entradas."),
                React.createElement("form", { onSubmit: process },
                    React.createElement("div", { className: "flex gap-2 mb-4" }, [['BANCO', 'Extrato bancário'], ['RAZAO', 'Razão contábil']].map(([v, l]) => React.createElement("button", { key: v, type: "button", className: 'text-xs rounded-lg px-3 py-2 font-semibold border ' + (kind === v ? 'bg-indigo-50 border-indigo-300 text-indigo-700' : 'border-slate-200 bg-white text-slate-500'), onClick: () => { setKind(v); setFile(null); setRows(null); setAck(false); } }, l))),
                    React.createElement("div", { className: "file-zone" },
                        React.createElement("label", { className: "text-indigo-600 font-semibold text-xs flex gap-2 cursor-pointer items-center" },
                            React.createElement(I, { name: "upload", size: 16 }),
                            " Selecionar CSV / XLSX / JSON",
                            React.createElement("input", { type: "file", accept: ".csv,.xls,.xlsx,.json", className: "hidden", onChange: e => selectFile(e.target.files?.[0]) })),
                        React.createElement("p", { className: "text-[11px] text-slate-500 mt-3" },
                            file ? file.name : 'Nenhum arquivo',
                            rows ? ` · ${rows.length} linha(s) lida(s)` : ''),
                        err && React.createElement("p", { className: "text-rose-600 text-xs mt-2" }, err)),
                    React.createElement("div", { className: "flex justify-between mt-4 gap-3" },
                        React.createElement("button", { type: "button", className: "text-xs text-indigo-600 font-semibold", onClick: sample },
                            "Baixar modelo ",
                            kind),
                        React.createElement("button", { className: "btn-primary", type: "submit", disabled: !rows || !ack || busy }, busy ? 'Processando…' : 'Importar registros')),
                    React.createElement("label", { className: "flex gap-2 text-[11px] text-slate-600 mt-4 items-start" },
                        React.createElement("input", { type: "checkbox", className: "accent-indigo-600 mt-0.5", checked: ack, onChange: e => setAck(e.target.checked) }),
                        " Confirmo que os valores, documentos e sinais representam apenas a empresa selecionada."))),
            React.createElement("div", { className: "surface p-6" },
                React.createElement("div", { className: "font-semibold text-sm mb-4" }, "Estrutura da triangula\u00E7\u00E3o"),
                React.createElement("div", { className: "space-y-3" }, [{ icon: 'receipt', title: '1. Documento fiscal', sub: `${s.notes.length} nota(s) cadastrada(s)`, ok: s.notes.length > 0 }, { icon: 'bank', title: '2. Movimentações bancárias', sub: `${s.banks.length} evento(s) bancário(s)`, ok: s.banks.length > 0 }, { icon: 'file', title: '3. Razão contábil', sub: `${s.ledgers.length} linha(s) de razão`, ok: s.ledgers.length > 0 }].map(x => React.createElement("div", { key: x.title, className: "flex gap-3 items-center p-3 border border-slate-100 rounded-xl" },
                    React.createElement("span", { className: "bg-slate-100 text-slate-500 p-2 rounded-lg" },
                        React.createElement(I, { name: x.icon, size: 17 })),
                    React.createElement("div", { className: "flex-1" },
                        React.createElement("div", { className: "text-xs font-semibold" }, x.title),
                        React.createElement("div", { className: "text-[11px] text-slate-500 mt-1" }, x.sub)),
                    React.createElement(Badge, { type: x.ok ? 'ok' : 'warn' }, x.ok ? 'Importado' : 'Pendente')))),
                React.createElement("p", { className: "text-[11px] text-slate-500 mt-4 leading-relaxed" }, "A correspond\u00EAncia exata n\u00E3o substitui concilia\u00E7\u00E3o de baixas parciais, abatimentos, tarifas, duplicatas agrupadas ou concilia\u00E7\u00E3o completa de saldos."))),
        React.createElement("div", { className: "surface overflow-hidden" },
            React.createElement("div", { className: "flex flex-mobile sm:items-center justify-between gap-4 p-5 border-b border-slate-100" },
                React.createElement("div", null,
                    React.createElement("h3", { className: "text-sm font-semibold" }, "Rastreio por documento"),
                    React.createElement("p", { className: "text-xs text-slate-500 mt-1" }, "Todos os valores s\u00E3o monet\u00E1rios e exibidos alinhados \u00E0 direita.")),
                React.createElement("div", { className: "flex gap-2" },
                    React.createElement("input", { className: "field !w-[170px]", value: term, onChange: e => setTerm(e.target.value), placeholder: "Pesquisar chave\u2026" }),
                    React.createElement("select", { className: "field !w-[160px]", value: status, onChange: e => setStatus(e.target.value) },
                        React.createElement("option", { value: "TODOS" }, "Todos"),
                        React.createElement("option", { value: "CONCILIADO" }, "100% conciliado*"),
                        React.createElement("option", { value: "PENDENTE_BANCO" }, "Pendente banco"),
                        React.createElement("option", { value: "PENDENTE_RAZAO" }, "Pendente raz\u00E3o"),
                        React.createElement("option", { value: "DIVERGENTE" }, "Diverg\u00EAncia")))),
            filtered.length ? React.createElement("div", { className: "overflow-x-auto" },
                React.createElement("table", { className: "data-table" },
                    React.createElement("thead", null,
                        React.createElement("tr", null,
                            React.createElement("th", null, "Refer\u00EAncia / Nota"),
                            React.createElement("th", null, "Fluxo"),
                            React.createElement("th", { className: "num" }, "Nota"),
                            React.createElement("th", { className: "num" }, "Banco"),
                            React.createElement("th", { className: "num" }, "Raz\u00E3o"),
                            React.createElement("th", null, "Situa\u00E7\u00E3o"))),
                    React.createElement("tbody", null, filtered.map(r => React.createElement("tr", { key: r.id },
                        React.createElement("td", null,
                            React.createElement("div", { className: "font-semibold" }, r.reference),
                            React.createElement("div", { className: "text-[11px] text-slate-500 mt-1" },
                                r.type,
                                " \u00B7 ",
                                r.number)),
                        React.createElement("td", null,
                            React.createElement(Badge, { type: r.direction === 'EMITIDA' ? 'info' : 'muted' }, r.direction)),
                        React.createElement("td", { className: "num font-semibold" }, money(r.amount)),
                        React.createElement("td", { className: "num" }, r.bankAmount == null ? '—' : money(r.bankAmount)),
                        React.createElement("td", { className: "num" }, r.ledgerAmount == null ? '—' : money(r.ledgerAmount)),
                        React.createElement("td", null,
                            React.createElement(Badge, { type: r.status === 'CONCILIADO' ? 'ok' : r.status === 'DIVERGENTE' ? 'bad' : 'warn' }, r.status === 'CONCILIADO' ? '3 FONTES' : r.status === 'DIVERGENTE' ? 'DIVERGENTE' : r.status === 'PENDENTE_BANCO' ? 'PENDENTE BANCO' : r.status === 'PENDENTE_RAZAO' ? 'PENDENTE RAZÃO' : 'PENDENTE'))))))) : React.createElement("div", { className: "p-9 text-center text-xs text-slate-500" }, "Nenhuma nota atende ao filtro atual."),
            React.createElement("div", { className: "px-5 py-3 text-[11px] text-slate-500 bg-slate-50 border-t border-slate-100" }, "* 100% refere-se somente \u00E0s tr\u00EAs correspond\u00EAncias exatas de refer\u00EAncia e valor, n\u00E3o \u00E0 quita\u00E7\u00E3o integral nem \u00E0 conformidade fiscal.")));
}
/* NOVO CENTRO FINANCEIRO — relatório financeiro é a origem primária; banco e comprovantes são evidências. */
function FinancialCenter({ notify }) {
    const { current } = useCompanies();
    const { db, addRecords, patch } = useAccounting();
    const [kind, setKind] = useState('finance'), [file, setFile] = useState(null), [rows, setRows] = useState(null), [meta, setMeta] = useState(null);
    const [error, setError] = useState(''), [busy, setBusy] = useState(false), [ack, setAck] = useState(false), [direction, setDirection] = useState('PAGAR');
    const [docRef, setDocRef] = useState(''), [docType, setDocType] = useState('COMPROVANTE'), [search, setSearch] = useState('');
    const id = current?.id;
    const finance = (db.finance || []).filter(x => x.companyId === id), banks = (db.banks || []).filter(x => x.companyId === id), supports = (db.supports || []).filter(x => x.companyId === id);
    const pick = async (f) => {
        setFile(f || null);
        setRows(null);
        setMeta(null);
        setAck(false);
        setError('');
        if (!f)
            return;
        try {
            const parsed = await hubParse(f, kind);
            setRows(parsed.rows || []);
            setMeta(parsed.metadata || {});
            if (kind !== 'support' && !(parsed.rows || []).length)
                throw Error('Nenhum registro reconhecido');
            const detected = (parsed.metadata?.company_detected || '').toUpperCase();
            if (detected.includes('GRAOS DA TERRA') && !String(current?.razao || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toUpperCase().includes('GRAOS'))
                throw Error('O extrato é da Grãos da Terra; você selecionou outra empresa. Importação bloqueada.');
        }
        catch (e) {
            setRows(null);
            setError(e.message);
        }
    };
    const importRows = async (e) => {
        e.preventDefault();
        if (!id || !file || !rows || !ack)
            return;
        setBusy(true);
        try {
            let imported = [], target;
            if (kind === 'finance') {
                target = 'finance';
                imported = rows.map((r, i) => {
                    const ref = findField(r, ['documento', 'referencia', 'ref', 'numero', 'título', 'titulo']);
                    const date = toDate(findField(r, ['data', 'data_baixa', 'vencimento']));
                    const amount = findField(r, ['valor', 'valor_pago', 'valor_titulo']);
                    if (!ref || !date || amount == null || amount === '')
                        throw Error(`Financeiro linha ${i + 2}: informe documento, data e valor.`);
                    const parsed = Math.abs(parseBRL(amount));
                    return { id: uuid(), companyId: id, reference: String(ref).trim(), date, amount: direction === 'PAGAR' ? -parsed : parsed,
                        description: String(findField(r, ['descricao', 'historico', 'fornecedor', 'cliente']) || ''), source: file.name, createdAt: NOW(), status: 'AGUARDANDO_CONCILIACAO' };
                });
            }
            else if (kind === 'bank') {
                target = 'banks';
                imported = rows.map((r, i) => {
                    const val = findField(r, ['valor', 'valor_lancamento', 'valor_movimento']);
                    const date = toDate(findField(r, ['data', 'data_movimento']));
                    if (val == null || !date)
                        throw Error(`Extrato linha ${i + 2}: data ou valor não identificado.`);
                    return { id: uuid(), companyId: id, reference: String(findField(r, ['referencia', 'documento', 'ref']) || `LINHA-${i + 1}`), date, amount: parseBRL(val),
                        description: String(findField(r, ['descricao', 'historico']) || ''), estorno: /^(SIM|1)$/i.test(String(findField(r, ['estorno']) || '')),
                        bank: String(findField(r, ['banco']) || meta?.bank || ''), account: String(findField(r, ['conta_bancaria']) || ''), source: file.name, createdAt: NOW() };
                });
            }
            else {
                if (!docRef.trim())
                    throw Error('Informe o número do documento/título a que esse suporte pertence.');
                target = 'supports';
                imported = [{ id: uuid(), companyId: id, reference: docRef.trim(), kind: docType, filename: file.name,
                        createdAt: NOW(), source: file.name, status: 'SUPORTE_NAO_VALIDADO', summary: meta?.status || 'Documento importado para verificação humana' }];
            }
            // Persistência de original no navegador (IndexedDB); também no servidor local, quando possível.
            const batchId = uuid();
            let browserSaved = false, serverSaved = false;
            try {
                await storeFile(id, file, batchId);
                browserSaved = true;
            }
            catch (e) {
                notify('Arquivo original não pôde ser gravado no navegador; confira backup.', 'warn');
            }
            try {
                const archived = await hubArchive(file, kind, current, true);
                serverSaved = !!archived.saved;
            }
            catch (e) {
                notify('Arquivo não foi arquivado no servidor local: ' + e.message, 'warn');
            }
            addRecords(target, imported, `${imported.length} registro(s) de ${kind} importado(s)`);
            const dates = imported.map(x => x.date?.slice(0, 7)).filter(Boolean).sort();
            addRecords('imports', [{ id: batchId, companyId: id, kind: kind.toUpperCase(), filename: file.name,
                    periodStart: dates[0] || '', periodEnd: dates[dates.length - 1] || '', records: imported.length,
                    createdAt: NOW(), originalSaved: browserSaved, serverSaved }], `Fonte ${kind} registrada`);
            setFile(null);
            setRows(null);
            setMeta(null);
            setAck(false);
            setDocRef('');
            notify(`${imported.length} registro(s) vinculados à empresa.`);
        }
        catch (e) {
            notify(e.message, 'warn');
        }
        finally {
            setBusy(false);
        }
    };
    const candidates = useMemo(() => finance.map(f => {
        const diffDays = (a, b) => Math.abs((new Date(a).getTime() - new Date(b).getTime()) / 86400000);
        const byValue = banks.filter(b => !b.estorno && b.amount === f.amount && diffDays(f.date, b.date) <= 3);
        const proof = supports.filter(d => d.reference === f.reference);
        let status = 'PENDENTE BANCO';
        if (byValue.length === 1)
            status = proof.length ? 'CANDIDATO · REVISAR' : 'SEM SUPORTE';
        if (byValue.length > 1)
            status = 'MÚLTIPLOS CANDIDATOS';
        if (f.confirmedBankId && f.confirmedSupportId)
            status = 'VALIDADO MANUALMENTE';
        return { ...f, match: byValue.length === 1 ? byValue[0] : null, proof, status, matchCount: byValue.length };
    }), [finance, banks, supports]);
    const confirm = (f) => {
        if (!f.match || f.proof.length !== 1)
            return notify('Vínculo exige exatamente um banco e um documento de suporte.', 'warn');
        patch(s => ({ ...s, finance: s.finance.map(x => x.id === f.id ? { ...x, confirmedBankId: f.match.id, confirmedSupportId: f.proof[0].id, confirmedAt: NOW() } : x),
            activity: [{ id: uuid(), companyId: id, event: 'FINANCE_MATCH', text: `Vínculo manual de ${f.reference} registrado`, at: NOW() }, ...s.activity].slice(0, 400) }));
        notify('Correspondência registrada como validação manual, não como lançamento contábil.');
    };
    if (!current)
        return React.createElement(Empty, { title: "Cadastre uma empresa primeiro", description: "Relat\u00F3rios financeiros, extratos e comprovantes s\u00E3o separados por empresa.", icon: "bank" });
    return React.createElement("div", { className: "stagger" },
        React.createElement(SectionHead, { eyebrow: "FINANCEIRO \u00B7 CONCILIA\u00C7\u00C3O DOCUMENTAL", title: "Financeiro \u00D7 Banco \u00D7 Comprovantes", description: "Comece pelo relat\u00F3rio financeiro. Vincule extrato banc\u00E1rio e documentos de suporte (nota fiscal, comprovante, folha ou guia). Correspond\u00EAncia exata de valor n\u00E3o prova, isoladamente, o pagamento." }),
        React.createElement("div", { className: "grid grid-cols-2 lg:grid-cols-4 gap-4 mb-6" },
            React.createElement(Kpi, { icon: "file", label: "T\u00EDtulos financeiros", value: num(finance.length), hint: "Base da concilia\u00E7\u00E3o" }),
            React.createElement(Kpi, { icon: "bank", label: "Lan\u00E7amentos banc\u00E1rios", value: num(banks.length), hint: "Estornos preservados" }),
            React.createElement(Kpi, { icon: "receipt", label: "Documentos de suporte", value: num(supports.length), hint: "Nota, comprovante, folha e guia" }),
            React.createElement(Kpi, { icon: "shield", label: "Validados manualmente", value: num(candidates.filter(x => x.status === 'VALIDADO MANUALMENTE').length), hint: "Com v\u00EDnculo documentado", tone: "emerald" })),
        React.createElement("div", { className: "surface p-6 mb-5" },
            React.createElement("div", { className: "flex flex-wrap gap-2 items-center justify-between" },
                React.createElement("div", null,
                    React.createElement("h3", { className: "font-semibold text-sm" }, "Importa\u00E7\u00E3o por fonte"),
                    React.createElement("p", { className: "text-xs text-slate-500 mt-1" }, "Arquivos guardados por empresa. PDF nativo somente com layout reconhecido ou como documento de suporte.")),
                React.createElement(Badge, { type: "info" },
                    "Controle por ",
                    current.razao)),
            React.createElement("div", { className: "flex flex-wrap gap-2 mt-5 mb-4" }, [['finance', '1. Relatório financeiro'], ['bank', '2. Extrato bancário'], ['support', '3. Suporte documental']].map(x => React.createElement("button", { key: x[0], onClick: () => { setKind(x[0]); setFile(null); setRows(null); setMeta(null); setAck(false); setError(''); }, className: 'btn-outline ' + (kind === x[0] ? '!bg-indigo-50 !border-indigo-300 !text-indigo-700' : '') }, x[1]))),
            React.createElement("form", { onSubmit: importRows, className: "grid md:grid-cols-[1.1fr_.9fr] gap-5 items-start" },
                React.createElement("div", { className: "file-zone" },
                    React.createElement("label", { className: "text-indigo-600 font-semibold text-xs cursor-pointer flex gap-2 items-center" },
                        React.createElement(I, { name: "upload", size: 18 }),
                        " Selecionar arquivo PDF / CSV / XLSX",
                        React.createElement("input", { type: "file", accept: ".pdf,.csv,.xlsx", className: "hidden", onChange: e => pick(e.target.files?.[0]) })),
                    React.createElement("p", { className: "text-xs text-slate-500 mt-3" }, file?.name || 'Nenhum arquivo selecionado'),
                    rows && React.createElement("div", { className: "mt-3 text-xs text-emerald-700" },
                        "Leitura conclu\u00EDda: ",
                        num(rows.length),
                        " registro(s)",
                        meta?.bank ? ' · ' + meta.bank : '',
                        "."),
                    error && React.createElement("div", { className: "text-xs text-rose-700 mt-3" }, error),
                    meta?.warnings?.map((s, i) => React.createElement("p", { className: "text-[11px] text-amber-700 mt-2", key: i }, s))),
                React.createElement("div", { className: "space-y-3" },
                    kind === 'finance' && React.createElement(React.Fragment, null,
                        React.createElement(Label, null, "Natureza dos t\u00EDtulos"),
                        React.createElement("select", { className: "field", value: direction, onChange: e => setDirection(e.target.value) },
                            React.createElement("option", { value: "PAGAR" }, "Contas a pagar / Sa\u00EDdas"),
                            React.createElement("option", { value: "RECEBER" }, "Contas a receber / Entradas"))),
                    kind === 'support' && React.createElement(React.Fragment, null,
                        React.createElement(Label, null, "Documento ou t\u00EDtulo a vincular (obrigat\u00F3rio)"),
                        React.createElement("input", { className: "field", value: docRef, onChange: e => setDocRef(e.target.value), placeholder: "N\u00FAmero do t\u00EDtulo no financeiro" }),
                        React.createElement(Label, null, "Tipo de suporte"),
                        React.createElement("select", { className: "field", value: docType, onChange: e => setDocType(e.target.value) }, ['COMPROVANTE', 'NOTA FISCAL', 'FOLHA', 'GUIA', 'OUTRO'].map(x => React.createElement("option", { key: x }, x)))),
                    React.createElement("label", { className: "flex items-start gap-2 text-xs text-slate-600" },
                        React.createElement("input", { type: "checkbox", checked: ack, onChange: e => setAck(e.target.checked) }),
                        React.createElement("span", null, "Confirmei empresa, conta, abrang\u00EAncia e natureza dos valores. N\u00E3o haver\u00E1 baixa nem lan\u00E7amento autom\u00E1tico.")),
                    React.createElement("button", { type: "submit", className: "btn-primary w-full", disabled: !file || !rows || !ack || busy }, busy ? 'Arquivando…' : 'Vincular arquivo à empresa'))),
            React.createElement("div", { className: "mt-4 text-[11px] text-slate-500" }, "Relat\u00F3rio financeiro PDF: suporte condicionado \u00E0 homologa\u00E7\u00E3o do layout. BB e Santander PDF dos modelos testados s\u00E3o reconhecidos. Em PDF digitalizado, a leitura ser\u00E1 bloqueada at\u00E9 valida\u00E7\u00E3o por OCR.")),
        React.createElement("div", { className: "surface overflow-hidden" },
            React.createElement("div", { className: "p-5 border-b border-slate-100 flex flex-wrap justify-between gap-3" },
                React.createElement("div", null,
                    React.createElement("h3", { className: "font-semibold text-sm" }, "Concilia\u00E7\u00E3o e pend\u00EAncias"),
                    React.createElement("p", { className: "text-xs text-slate-500 mt-1" }, "Candidatos por valor e janela de 3 dias; v\u00EDnculo exige confirma\u00E7\u00E3o humana.")),
                React.createElement("input", { className: "field !w-[220px]", value: search, onChange: e => setSearch(e.target.value), placeholder: "Buscar t\u00EDtulo..." })),
            React.createElement("div", { className: "overflow-auto" },
                React.createElement("table", { className: "data-table" },
                    React.createElement("thead", null,
                        React.createElement("tr", null,
                            React.createElement("th", null, "Refer\u00EAncia financeira"),
                            React.createElement("th", null, "Data"),
                            React.createElement("th", { className: "num" }, "Valor"),
                            React.createElement("th", null, "Banco"),
                            React.createElement("th", null, "Suporte"),
                            React.createElement("th", null, "Situa\u00E7\u00E3o"),
                            React.createElement("th", null, "A\u00E7\u00E3o"))),
                    React.createElement("tbody", null,
                        candidates.filter(x => (x.reference + ' ' + x.description).toLowerCase().includes(search.toLowerCase())).slice(0, 120).map(x => React.createElement("tr", { key: x.id },
                            React.createElement("td", { className: "font-semibold" },
                                x.reference,
                                React.createElement("div", { className: "text-[11px] text-slate-400" }, x.description)),
                            React.createElement("td", { className: "tabular-nums" }, x.date),
                            React.createElement("td", { className: "num" }, money(x.amount)),
                            React.createElement("td", null, x.match ? x.match.bank || x.match.source : x.matchCount > 1 ? x.matchCount + ' candidatos' : '—'),
                            React.createElement("td", null, x.proof.length ? x.proof.map(p => p.kind).join(', ') : '—'),
                            React.createElement("td", null,
                                React.createElement(Badge, { type: x.status === 'VALIDADO MANUALMENTE' ? 'ok' : x.status === 'PENDENTE BANCO' ? 'bad' : 'warn' }, x.status)),
                            React.createElement("td", null, x.match && x.proof.length === 1 && x.status !== 'VALIDADO MANUALMENTE' ? React.createElement("button", { className: "btn-outline !py-2 !px-3", onClick: () => confirm(x) }, "Confirmar v\u00EDnculo") : '—'))),
                        !finance.length && React.createElement("tr", null,
                            React.createElement("td", { colSpan: "7", className: "text-center text-slate-500 !py-12" }, "Importe primeiro um relat\u00F3rio financeiro para iniciar a concilia\u00E7\u00E3o.")))))));
}
function FiscalDomino() {
    const { current } = useCompanies();
    if (!current)
        return React.createElement(Empty, { title: "Selecione a empresa para analisar", description: "Os relat\u00F3rios fiscais e cont\u00E1beis exigem CNPJ e compet\u00EAncia definidos.", icon: "receipt" });
    const allowed = String(current.cnpj || '').replace(/\D/g, '') === '96701123000129';
    return React.createElement("div", { className: "stagger" },
        React.createElement(SectionHead, { eyebrow: "DOM\u00CDNIO \u00B7 FISCAL \u00D7 CONT\u00C1BIL", title: "Receitas e devolu\u00E7\u00F5es", description: "M\u00F3dulo restaurado: Resumo por Acumulador PDF \u00D7 Comparativo de Movimento PDF. Compara o total do per\u00EDodo pelas regras homologadas para a empresa 743." }),
        !allowed ? React.createElement("div", { className: "surface p-8" },
            React.createElement(Badge, { type: "warn" }, "Regras espec\u00EDficas da empresa 743"),
            React.createElement("p", { className: "mt-4 text-sm text-slate-600" }, "O perfil de contas (408, 411, 417, 2334) \u00E9 espec\u00EDfico da Gr\u00E3os da Terra. Cadastre/selecione a empresa 743 para utiliz\u00E1-lo; outras empresas exigem mapeamento de contas e acumuladores aprovado.")) : React.createElement(React.Fragment, null,
            React.createElement("div", { className: "bg-amber-50 border border-amber-200 rounded-xl p-4 text-xs text-amber-900 mb-4" }, "Antes de conferir, confirme se o fiscal da matriz e o cont\u00E1bil marcado como CONSOLIDADO possuem efetivamente a mesma abrang\u00EAncia. O relat\u00F3rio fiscal por per\u00EDodo n\u00E3o permite diferen\u00E7as mensais."),
            React.createElement("div", { className: "surface overflow-hidden" },
                React.createElement("iframe", { src: "/fiscal", title: "Confer\u00EAncia fiscal versus cont\u00E1bil Dom\u00EDnio", style: { width: '100%', height: '1050px', border: '0', background: '#f7f8f7' } }))));
}
function FilesArchive() {
    const { current } = useCompanies();
    const [items, setItems] = useState([]), [error, setError] = useState(''), [busy, setBusy] = useState(false);
    useEffect(() => {
        if (!current)
            return;
        let alive = true;
        setItems([]);
        setBusy(true);
        hubToken().then(() => fetch('/api/v2/library/' + encodeURIComponent(current.id), { credentials: 'same-origin', cache: 'no-store' }))
            .then(r => r.json()).then(d => { if (alive) {
            setItems(d.documents || []);
            setError('');
        } }).catch(e => { if (alive)
            setError(e.message); }).finally(() => { if (alive)
            setBusy(false); });
        return () => { alive = false; };
    }, [current?.id]);
    if (!current)
        return React.createElement(Empty, { title: "Cadastre uma empresa primeiro", description: "Os arquivos s\u00E3o segregados por empresa.", icon: "file" });
    return React.createElement("div", null,
        React.createElement(SectionHead, { eyebrow: "ARQUIVO LOCAL \u00B7 POR EMPRESA", title: "Biblioteca de originais", description: "Arquivos arquivados pelo Python permanecem no perfil do usu\u00E1rio Windows e s\u00E3o separados por empresa. N\u00E3o h\u00E1 sincroniza\u00E7\u00E3o em nuvem." }),
        React.createElement("div", { className: "surface overflow-hidden" },
            React.createElement("div", { className: "p-5 border-b border-slate-100 flex justify-between items-center" },
                React.createElement("div", null,
                    React.createElement("h3", { className: "font-semibold text-sm" }, "Documentos arquivados"),
                    React.createElement("p", { className: "text-xs text-slate-500 mt-1" },
                        current.razao,
                        " \u00B7 ",
                        current.cnpj)),
                React.createElement(Badge, { type: "info" },
                    items.length,
                    " original(is)")),
            error && React.createElement("p", { className: "text-xs text-rose-700 p-4" }, error),
            React.createElement("div", { className: "overflow-x-auto" },
                React.createElement("table", { className: "data-table" },
                    React.createElement("thead", null,
                        React.createElement("tr", null,
                            React.createElement("th", null, "Arquivo"),
                            React.createElement("th", null, "Tipo"),
                            React.createElement("th", null, "Per\u00EDodo"),
                            React.createElement("th", null, "Importado em"),
                            React.createElement("th", null, "SHA-256"),
                            React.createElement("th", null, "A\u00E7\u00E3o"))),
                    React.createElement("tbody", null,
                        items.map(f => React.createElement("tr", { key: f.id },
                            React.createElement("td", { className: "font-semibold" }, f.filename),
                            React.createElement("td", null, f.kind),
                            React.createElement("td", { className: "tabular-nums" },
                                f.metadata?.start || '—',
                                " a ",
                                f.metadata?.end || '—'),
                            React.createElement("td", { className: "tabular-nums" }, dateFmt(f.createdAt)),
                            React.createElement("td", { title: f.hash, className: "font-mono text-[11px]" },
                                f.hash.slice(0, 14),
                                "\u2026"),
                            React.createElement("td", null,
                                React.createElement("a", { className: "btn-outline !text-xs !py-2", href: '/api/v2/download/' + encodeURIComponent(f.id) + '?company_id=' + encodeURIComponent(current.id) }, "Recuperar original")))),
                        !items.length && !busy && React.createElement("tr", null,
                            React.createElement("td", { colSpan: "6", className: "text-center !py-10 text-slate-500" }, "Nenhum original arquivado no servidor desta empresa. Importa\u00E7\u00F5es anteriores no HTML podem estar somente no navegador.")),
                        busy && React.createElement("tr", null,
                            React.createElement("td", { colSpan: "6", className: "text-center !py-10 text-slate-500" }, "Consultando biblioteca local\u2026")))))),
        React.createElement("div", { className: "mt-4 text-xs text-amber-800 rounded-xl border border-amber-200 bg-amber-50 p-4" }, "Os arquivos locais n\u00E3o substituem backup corporativo, controle de acessos ou criptografia em repouso. Fa\u00E7a c\u00F3pias de seguran\u00E7a do diret\u00F3rio DMF_Contabil_Hub no perfil do usu\u00E1rio e do backup JSON da interface."));
}
function App() {
    const { current, companies, activeCompanyId, selectCompany, storageError, removeCompany, clearDemo, loadDemo } = useCompanies();
    const { db, patch } = useAccounting();
    const scoped = useScoped();
    const [page, setPage] = useState('dashboard'), [modal, setModal] = useState(null), [toast, setToast] = useState(null), [search, setSearch] = useState(''), [detail, setDetail] = useState(null);
    const [restoreInput, setRestoreInput] = useState(null);
    const toastTimer = useRef(null);
    const notify = (message, tone = 'success') => { setToast({ message, tone, id: uuid() }); if (toastTimer.current)
        clearTimeout(toastTimer.current); toastTimer.current = setTimeout(() => setToast(null), 5200); };
    const go = p => { setPage(p); setSearch(''); window.scrollTo?.({ top: 0, behavior: 'smooth' }); };
    const downloadOriginal = async (record) => { try {
        const v = await loadFile(record.id);
        if (!v?.blob)
            return notify('Original indisponível. O histórico é preservado, mas o arquivo pode não ter sido salvo neste navegador.', 'warn');
        const url = URL.createObjectURL(v.blob), a = document.createElement('a');
        a.href = url;
        a.download = v.name || record.filename;
        a.click();
        setTimeout(() => URL.revokeObjectURL(url), 1200);
    }
    catch (e) {
        notify('Não foi possível recuperar o original: ' + e.message, 'warn');
    } };
    const viewXml = async (note) => { if (!note.sourceFileId) {
        setDetail({ title: note.accessKey, body: 'Arquivo XML original não está disponível. O registro contém somente dados estruturados fictícios ou importados.' });
        return;
    } try {
        const f = await loadFile(note.sourceFileId);
        setDetail({ title: 'XML · ' + note.accessKey, body: f?.blob ? (await f.blob.text()).slice(0, 120000) : 'XML não encontrado no armazenamento local.' });
    }
    catch (e) {
        setDetail({ title: note.accessKey, body: 'Falha ao carregar XML: ' + e.message });
    } };
    const exportBackup = () => { const clean = normalizeState(db); download('dmf_hub_backup_' + new Date().toISOString().slice(0, 10) + '.json', JSON.stringify({ ...clean, exportedAt: NOW(), notice: 'Backup de registros e metadados. Não contém os arquivos originais do IndexedDB.' }, null, 2), 'application/json;charset=utf-8'); notify('Backup JSON exportado. Originais do IndexedDB não estão incluídos.'); };
    const importBackup = async (f) => { if (!f)
        return; try {
        const obj = JSON.parse(await f.text());
        if (obj.version !== 1 || !Array.isArray(obj.companies) || !Array.isArray(obj.notes) || !Array.isArray(obj.balances))
            throw Error('Backup inválido ou de versão incompatível.');
        const ids = new Set(obj.companies.map(x => x.id));
        for (const t of ['notes', 'balances', 'banks', 'ledgers', 'imports', 'activity', 'connections', 'finance', 'supports']) {
            if (!Array.isArray(obj[t]) || obj[t].some(x => !ids.has(x.companyId)))
                throw Error('Backup contém registros órfãos ou inválidos.');
        }
        if (!window.confirm('Restaurar este backup substituirá TODOS os registros atuais neste navegador. Deseja continuar?'))
            return;
        const next = normalizeState(obj);
        setModal(null);
        patch(() => next);
        notify('Backup restaurado. Arquivos originais precisam ser reimportados caso não existam neste navegador.');
    }
    catch (e) {
        notify('Falha na restauração: ' + e.message, 'warn');
    } };
    const deleteCompany = company => { if (!window.confirm(`Excluir ${company.razao} e TODOS os registros contábeis associados, somente neste navegador? Esta operação não tem desfazer.`))
        return; removeCompany(company.id); removeCompanyFiles(company.id).catch(() => notify('Registros apagados; arquivos do navegador podem precisar de limpeza manual.', 'warn')); notify('Empresa e registros removidos.'); };
    const nav = [{ id: 'dashboard', label: 'Visão geral', icon: 'grid' }, { id: 'companies', label: 'Empresas', icon: 'building' }, { id: 'sieg', label: 'SIEG Fiscal', icon: 'receipt' }, { id: 'audit', label: 'Auditoria contábil', icon: 'shield' }, { id: 'fiscal', label: 'Fiscal × Contábil', icon: 'receipt' }, { id: 'files', label: 'Biblioteca', icon: 'file' }, { id: 'reconcile', label: 'Conciliação Financeira', icon: 'exchange' }];
    const titles = { dashboard: 'Visão geral', companies: 'Empresas', sieg: 'SIEG Fiscal', audit: 'Auditoria contábil', fiscal: 'Fiscal × Contábil', files: 'Biblioteca', reconcile: 'Conciliação Financeira' };
    const hits = search.trim() ? ([...scoped.notes.map(n => ({ name: n.accessKey + ' · ' + n.type, sub: n.issuer, tab: 'sieg' })), ...scoped.issues.map(n => ({ name: n.code + ' · ' + n.type, sub: n.description, tab: 'audit' })), ...scoped.imports.map(n => ({ name: n.filename, sub: n.kind, tab: 'companies' }))].filter(x => (x.name + ' ' + x.sub).toLowerCase().includes(search.toLowerCase())).slice(0, 6)) : [];
    return React.createElement("div", { className: "min-h-screen flex bg-[#f7f8f7]", style: { fontFamily: 'Inter,ui-sans-serif,system-ui,sans-serif' } },
        React.createElement("aside", { className: "desktop-sidebar sticky top-0 h-screen w-[258px] min-w-[258px] bg-[#101915] flex flex-col text-white z-20 border-r border-slate-800" },
            React.createElement("div", { className: "flex items-center gap-3 px-[22px] h-[91px] border-b border-white/[.08]" },
                React.createElement("span", { className: "h-10 w-10 shrink-0 bg-indigo-600 rounded-xl flex items-center justify-center shadow-lg shadow-indigo-900/40" },
                    React.createElement(I, { name: "grid", size: 22 })),
                React.createElement("span", { className: "sidebar-brand-text min-w-0" },
                    React.createElement("div", { className: "font-extrabold tracking-tight text-[17px] leading-tight" },
                        "DMF",
                        React.createElement("span", { className: "text-indigo-400" }, " Hub")),
                    React.createElement("div", { className: "text-[9px] uppercase tracking-[.12em] text-slate-400 mt-1" }, "Intelig\u00EAncia Cont\u00E1bil"))),
            React.createElement("div", { className: "sidebar-meta px-5 py-6" },
                React.createElement("div", { className: "text-[10px] uppercase font-bold tracking-[.13em] text-slate-500 mb-3" }, "Workspace ativo"),
                React.createElement("div", { className: "rounded-xl border border-white/10 bg-white/[.045] p-3" },
                    React.createElement("div", { className: "text-[12px] font-semibold truncate", title: current?.razao }, current?.razao || 'Nenhuma empresa selecionada'),
                    React.createElement("div", { className: "text-[10px] text-slate-400 mt-2 tabular-nums" }, current?.cnpj || 'Cadastrar empresa'),
                    current?.demo && React.createElement("span", { className: "inline-block mt-3 text-[9px] text-indigo-200 bg-indigo-500/25 rounded-full px-2 py-1 font-semibold" }, "AMBIENTE FICT\u00CDCIO"))),
            React.createElement("div", { className: "px-3 pt-3" },
                React.createElement("div", { className: "sidebar-label text-[10px] uppercase tracking-[.14em] font-bold text-slate-500 mb-3 px-3" }, "Plataforma"),
                React.createElement("nav", { "aria-label": "Navega\u00E7\u00E3o principal", className: "space-y-1" }, nav.map(item => React.createElement("button", { key: item.id, title: item.label, className: 'sidebar-btn route-btn w-full flex items-center gap-3 px-3 py-[12px] rounded-[10px] text-[12px] font-semibold text-left ' + (page === item.id ? 'bg-indigo-600 text-white shadow-md shadow-indigo-950/25' : 'text-slate-400 hover:text-white hover:bg-white/[.055]'), onClick: () => go(item.id) },
                    React.createElement(I, { name: item.icon, size: 18, className: "nav-icon shrink-0" }),
                    React.createElement("span", { className: "sidebar-label truncate" }, item.label),
                    page === item.id && React.createElement("span", { className: "sidebar-label ml-auto h-1.5 w-1.5 rounded-full bg-white" }))))),
            React.createElement("div", { className: "sidebar-meta px-4 mt-7" },
                React.createElement("div", { className: "rounded-xl bg-gradient-to-br from-indigo-800/40 to-indigo-950 border border-indigo-500/20 p-4" },
                    React.createElement("span", { className: "text-indigo-300" },
                        React.createElement(I, { name: "spark", size: 20 })),
                    React.createElement("div", { className: "font-semibold text-[12px] mt-3" }, "Pr\u00F3xima concilia\u00E7\u00E3o"),
                    React.createElement("p", { className: "text-[11px] text-slate-400 leading-relaxed mt-2" }, "Trabalhe com a empresa ativa sem perder arquivos ou sair desta tela."),
                    React.createElement("button", { className: "text-indigo-200 font-semibold text-[11px] mt-4 flex gap-2 items-center", onClick: () => go('reconcile') },
                        "Come\u00E7ar agora ",
                        React.createElement(I, { name: "arrow", size: 14 })))),
            React.createElement("div", { className: "mt-auto sidebar-footer px-5 py-5 border-t border-white/[.08]" },
                React.createElement("button", { className: "text-[11px] text-slate-400 flex items-center gap-2 hover:text-white", onClick: () => setModal('settings') },
                    React.createElement(I, { name: "settings", size: 15 }),
                    " Seguran\u00E7a & backup"),
                React.createElement("div", { className: "text-[10px] text-slate-600 mt-3" }, "DMF Hub \u00B7 SPA v1.0 \u00B7 execu\u00E7\u00E3o local"))),
        React.createElement("div", { className: "min-w-0 flex-1 flex flex-col" },
            React.createElement("header", { className: "top-header sticky top-0 z-10 bg-white/95 backdrop-blur-md border-b border-slate-200/70 h-[91px] px-8 flex items-center justify-between gap-4" },
                React.createElement("div", { className: "min-w-0" },
                    React.createElement("div", { className: "text-[11px] text-slate-400 flex gap-2 items-center" },
                        React.createElement("span", { className: "font-semibold text-slate-500 hidden sm:inline" }, "DMF Hub"),
                        React.createElement(I, { name: "chevron", size: 12, className: "hidden sm:inline -rotate-90" }),
                        React.createElement("span", { className: "font-semibold text-slate-700 truncate" }, titles[page])),
                    React.createElement("div", { className: "text-[10px] text-slate-400 mt-2 meta-small hidden sm:block" }, current?.demo ? 'Demonstração fictícia' : 'Ambiente local · sessão desta empresa')),
                React.createElement("div", { className: "top-actions flex items-center justify-end gap-3 min-w-0" },
                    React.createElement("div", { className: "header-search relative hidden xl:block" },
                        React.createElement(I, { name: "search", size: 16, className: "absolute top-[13px] left-3 text-slate-400" }),
                        React.createElement("input", { className: "field !pl-9 !w-[250px]", placeholder: "Buscar conta ou documento\u2026", value: search, onChange: e => setSearch(e.target.value) }),
                        search.trim() && React.createElement("div", { className: "absolute top-12 right-0 w-[340px] bg-white rounded-xl shadow-xl border border-slate-200 z-40 overflow-hidden" }, hits.length ? hits.map((h, i) => React.createElement("button", { key: i, className: "block w-full text-left px-4 py-3 border-b border-slate-100 hover:bg-slate-50", onClick: () => go(h.tab) },
                            React.createElement("div", { className: "text-xs font-semibold truncate" }, h.name),
                            React.createElement("div", { className: "text-[11px] text-slate-500 truncate mt-1" }, h.sub))) : React.createElement("div", { className: "text-xs text-slate-500 p-4" }, "Nenhum resultado na empresa ativa"))),
                    React.createElement("div", { className: "h-8 w-px bg-slate-200 hidden lg:block" }),
                    React.createElement("div", { className: "header-company relative flex items-center gap-2 min-w-[200px] max-w-[300px] p-2 pl-3 border border-slate-200 rounded-xl bg-white" },
                        React.createElement("span", { className: "bg-indigo-50 text-indigo-600 p-2 rounded-lg shrink-0" },
                            React.createElement(I, { name: "building", size: 17 })),
                        React.createElement("div", { className: "min-w-0 flex-1" },
                            React.createElement("div", { className: "text-[11px] font-bold truncate", title: current?.razao }, current?.razao || 'Selecionar empresa'),
                            React.createElement("div", { className: "text-[10px] text-slate-500 truncate mt-1" }, current ? `${current.cnpj} · ${current.taxRegime}` : 'Nenhuma empresa'),
                            React.createElement("div", { className: "text-[9px] text-slate-400 truncate mt-1" },
                                "Sync: ",
                                dateFmt(scoped.sync))),
                        React.createElement("select", { title: "Trocar empresa sem recarregar", "aria-label": "Empresa ativa", value: activeCompanyId || '', onChange: e => selectCompany(e.target.value), className: "absolute inset-0 opacity-0 cursor-pointer w-full" },
                            React.createElement("option", { value: "", disabled: true }, "Selecionar empresa"),
                            companies.map(x => React.createElement("option", { key: x.id, value: x.id },
                                x.razao,
                                " \u00B7 ",
                                x.cnpj,
                                " \u00B7 ",
                                x.taxRegime,
                                " \u00B7 \u00DAlt. ",
                                dateFmt(db.imports.filter(i => i.companyId === x.id).sort((a, b) => String(b.createdAt).localeCompare(String(a.createdAt)))[0]?.createdAt)))),
                        React.createElement(I, { name: "chevron", size: 14, className: "text-slate-400 shrink-0 pointer-events-none" })),
                    React.createElement("button", { onClick: () => setModal('settings'), title: "Configura\u00E7\u00F5es e backup", className: "shrink-0 border border-slate-200 w-10 h-10 rounded-xl hidden sm:flex items-center justify-center text-slate-500 hover:bg-slate-50" },
                        React.createElement(I, { name: "settings", size: 18 })),
                    React.createElement("span", { className: "bg-[#131833] shrink-0 text-white rounded-full w-10 h-10 flex items-center justify-center font-semibold text-[11px]" }, "DM"))),
            React.createElement("main", { className: "main-padding w-full max-w-[1640px] mx-auto px-8 py-8 pb-28 md:pb-10 min-w-0 flex-1" },
                storageError && React.createElement("div", { className: "rounded-xl p-4 mb-5 text-xs flex gap-3 bg-rose-50 border border-rose-200 text-rose-700" },
                    React.createElement(I, { name: "alert", size: 17 }),
                    storageError,
                    React.createElement("button", { className: "ml-auto font-bold", onClick: exportBackup }, "Exportar backup")),
                current?.demo && React.createElement("div", { className: "mb-5 flex items-center gap-3 border border-indigo-200 bg-indigo-50/70 text-indigo-700 rounded-xl py-2.5 px-4 text-[11px]" },
                    React.createElement(I, { name: "info", size: 16 }),
                    React.createElement("span", { className: "flex-1" },
                        React.createElement("strong", null, "Dados fict\u00EDcios."),
                        " Este ambiente serve exclusivamente para testar o produto. A empresa real \u00E9 cadastrada separadamente."),
                    React.createElement("button", { className: "font-bold underline", onClick: () => setModal('create') }, "Cadastrar empresa real")),
                page === 'dashboard' ? React.createElement(Dashboard, { go: go, onDownload: downloadOriginal }) : page === 'companies' ? React.createElement(Companies, { openCreate: () => setModal('create'), onDelete: deleteCompany, onDownload: downloadOriginal }) : page === 'sieg' ? React.createElement(SIEG, { key: activeCompanyId || 'none', notify: notify, onViewXml: viewXml, go: go }) : page === 'audit' ? React.createElement(Audit, { key: activeCompanyId || 'none', notify: notify }) : page === 'fiscal' ? React.createElement(FiscalDomino, { key: activeCompanyId || 'none' }) : page === 'files' ? React.createElement(FilesArchive, { key: activeCompanyId || 'none' }) : page === 'reconcile' ? React.createElement(FinancialCenter, { key: activeCompanyId || 'none', notify: notify }) : null,
                React.createElement("footer", { className: "mt-9 pt-5 border-t border-slate-200 flex flex-mobile sm:items-center justify-between text-[11px] text-slate-400 gap-2" },
                    React.createElement("span", null, "DMF Cont\u00E1bil Hub \u2014 Prot\u00F3tipo local. Resultados exigem confer\u00EAncia profissional."),
                    React.createElement("span", null,
                        "Empresa: ",
                        current?.cnpj || 'Não selecionada',
                        " \u00B7 \u00DAltima importa\u00E7\u00E3o: ",
                        dateFmt(scoped.sync))))),
        React.createElement("div", { className: "mobile-bottom hidden fixed bottom-0 left-0 right-0 h-[65px] bg-[#101915] border-t border-slate-800 z-30 justify-around items-center px-2" }, nav.map(n => React.createElement("button", { onClick: () => go(n.id), key: n.id, className: 'flex flex-col items-center gap-1 text-[9px] font-medium ' + (page === n.id ? 'text-indigo-300' : 'text-slate-400') },
            React.createElement(I, { name: n.icon, size: 20 }),
            n.id === 'dashboard' ? 'Início' : n.id === 'companies' ? 'Empresas' : n.id === 'sieg' ? 'SIEG' : n.id === 'audit' ? 'Auditoria' : n.id === 'fiscal' ? 'Fiscal' : n.id === 'files' ? 'Arquivos' : 'Financeiro'))),
        modal === 'create' && React.createElement(CompanyModal, { notify: notify, onClose: () => setModal(null) }),
        modal === 'settings' && React.createElement("div", { className: "modal-mask", role: "dialog", "aria-modal": "true", "aria-label": "Configura\u00E7\u00F5es e backup" },
            React.createElement("div", { className: "modal-card" },
                React.createElement("div", { className: "p-6 border-b border-slate-100 flex justify-between items-center" },
                    React.createElement("div", null,
                        React.createElement("div", { className: "text-indigo-600 font-bold text-[11px] tracking-wider" }, "CONFIGURA\u00C7\u00D5ES"),
                        React.createElement("h2", { className: "font-semibold text-lg mt-1" }, "Persist\u00EAncia e seguran\u00E7a")),
                    React.createElement("button", { className: "btn-outline !p-2", onClick: () => setModal(null) },
                        React.createElement(I, { name: "close", size: 18 }))),
                React.createElement("div", { className: "p-6 space-y-5" },
                    React.createElement("div", { className: "p-4 bg-slate-50 rounded-xl text-xs leading-relaxed text-slate-600" },
                        React.createElement("div", { className: "font-semibold text-slate-900 mb-2" }, "Como seus dados ficam guardados"),
                        "Cadastros e registros estruturados s\u00E3o armazenados no ",
                        React.createElement("strong", null, "localStorage"),
                        " deste navegador. Arquivos originais s\u00E3o armazenados no ",
                        React.createElement("strong", null, "IndexedDB"),
                        ", quando permitido. Ambos podem desaparecer quando os dados do navegador forem apagados. N\u00E3o h\u00E1 sincroniza\u00E7\u00E3o em nuvem."),
                    React.createElement("div", { className: "p-4 bg-amber-50 rounded-xl text-xs text-amber-800 leading-relaxed" },
                        React.createElement("b", null, "N\u00E3o usar em produ\u00E7\u00E3o."),
                        " Faltam autentica\u00E7\u00E3o, segrega\u00E7\u00E3o servidor/tenant, criptografia em repouso, auditoria imut\u00E1vel, controles LGPD e um servi\u00E7o seguro para segredos SIEG."),
                    React.createElement("div", { className: "grid grid-cols-1 sm:grid-cols-2 gap-3" },
                        React.createElement("button", { className: "btn-outline", onClick: exportBackup },
                            React.createElement(I, { name: "download", size: 17 }),
                            " Exportar backup JSON"),
                        React.createElement("label", { className: "btn-outline cursor-pointer" },
                            React.createElement(I, { name: "upload", size: 17 }),
                            " Restaurar backup",
                            React.createElement("input", { type: "file", accept: ".json", className: "hidden", onChange: e => importBackup(e.target.files?.[0]) }))),
                    React.createElement("div", { className: "border-t border-slate-100 pt-4" },
                        React.createElement("div", { className: "font-semibold text-sm mb-3" }, "Ambiente de demonstra\u00E7\u00E3o"),
                        React.createElement("div", { className: "flex gap-2 flex-wrap" },
                            React.createElement("button", { className: "btn-outline", onClick: () => { loadDemo(); setModal(null); notify('Ambiente fictício recriado e selecionado.'); } }, "Recarregar exemplo"),
                            companies.some(c => c.demo) && React.createElement("button", { className: "btn-outline text-rose-700", onClick: () => { if (window.confirm('Apagar a empresa de demonstração e seus registros?')) {
                                    clearDemo();
                                    removeCompanyFiles('company_demo').catch(() => { });
                                    setModal(null);
                                } } }, "Apagar dados fict\u00EDcios"))),
                    React.createElement("p", { className: "text-[11px] text-slate-400" }, "Nenhuma credencial SIEG \u00E9 inclu\u00EDda nos backups ou gravada pelo sistema.")))),
        detail && React.createElement("div", { className: "modal-mask", role: "dialog", "aria-modal": "true", "aria-label": "Detalhes do documento" },
            React.createElement("div", { className: "modal-card !w-[min(100%,850px)]" },
                React.createElement("div", { className: "px-6 py-4 border-b border-slate-100 flex items-center justify-between gap-4" },
                    React.createElement("div", { className: "text-sm font-semibold truncate" }, detail.title),
                    React.createElement("button", { className: "btn-outline !p-2", onClick: () => setDetail(null) },
                        React.createElement(I, { name: "close", size: 18 }))),
                React.createElement("pre", { className: "p-6 bg-slate-50 text-[11px] leading-relaxed text-slate-700 overflow-auto max-h-[65vh] whitespace-pre-wrap break-all" }, detail.body))),
        toast && React.createElement("div", { className: 'fixed bottom-20 md:bottom-7 right-5 z-[80] max-w-[470px] min-w-[270px] shadow-xl rounded-xl p-4 border flex items-center gap-3 ' + (toast.tone === 'warn' ? 'bg-amber-50 border-amber-200 text-amber-900' : 'bg-slate-900 border-slate-700 text-white'), role: "status" },
            React.createElement(I, { name: toast.tone === 'warn' ? 'alert' : 'check', size: 18, className: "shrink-0" }),
            React.createElement("span", { className: "text-[12px] font-medium leading-relaxed flex-1" }, toast.message),
            React.createElement("button", { onClick: () => setToast(null) },
                React.createElement(I, { name: "close", size: 16 }))));
}
function Boot() { return React.createElement(RootProviders, null,
    React.createElement(App, null)); }
try {
    if (!window.React || !window.ReactDOM || typeof window.ReactDOM.createRoot !== 'function' || window.React.version !== '18.3.1')
        throw Error('React 18.3.1, ReactDOM ou Babel não carregaram corretamente do CDN.');
    ReactDOM.createRoot(document.getElementById('root')).render(React.createElement(Boot, null));
}
catch (err) {
    document.getElementById('root').innerHTML = '<div style="margin:12vh auto;max-width:580px;padding:28px;background:white;border:1px solid #fecaca;border-radius:16px;font:14px system-ui;color:#991b1b"><b>Não foi possível iniciar o DMF Hub</b><p>' + String(err.message).replace(/[<>&]/g, '') + '</p><p>Verifique o acesso às CDNs e tente novamente. Nenhum registro foi apagado.</p></div>';
}
