if (!window.React || !window.ReactDOM || window.React.version !== "18.3.1" || typeof window.ReactDOM.createRoot !== "function") { window.__dmfStartupError?.("React incompatível"); throw Error("React 18.3.1 exigido"); }
const { useMemo, useState, useEffect, useRef } = React;
// Ícones vetoriais de traço fino, de acordo com a linguagem visual Lucide.
const PATHS = {
    grid: React.createElement(React.Fragment, null,
        React.createElement("rect", { x: "3", y: "3", width: "7", height: "7", rx: "1.3" }),
        React.createElement("rect", { x: "14", y: "3", width: "7", height: "7", rx: "1.3" }),
        React.createElement("rect", { x: "3", y: "14", width: "7", height: "7", rx: "1.3" }),
        React.createElement("rect", { x: "14", y: "14", width: "7", height: "7", rx: "1.3" })),
    layers: React.createElement(React.Fragment, null,
        React.createElement("rect", { x: "3", y: "3", width: "7", height: "7", rx: "1" }),
        React.createElement("rect", { x: "14", y: "3", width: "7", height: "7", rx: "1" }),
        React.createElement("rect", { x: "3", y: "14", width: "7", height: "7", rx: "1" }),
        React.createElement("rect", { x: "14", y: "14", width: "7", height: "7", rx: "1" })),
    activity: React.createElement(React.Fragment, null,
        React.createElement("path", { d: "M22 12h-4l-3 9L9 3l-3 9H2" })),
    files: React.createElement(React.Fragment, null,
        React.createElement("path", { d: "M6 3h8l5 5v13H6a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2Z" }),
        React.createElement("path", { d: "M14 3v6h6M8 13h8M8 17h8" })),
    shield: React.createElement(React.Fragment, null,
        React.createElement("path", { d: "M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10" }),
        React.createElement("path", { d: "m9 12 2 2 4-4" })),
    settings: React.createElement(React.Fragment, null,
        React.createElement("path", { d: "M12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6Z" }),
        React.createElement("path", { d: "M19.4 15a1.7 1.7 0 0 0 .34 1.88l.06.06-1.8 1.8-.07-.06a1.7 1.7 0 0 0-1.88-.34 1.7 1.7 0 0 0-1.05 1.56V21h-2.55v-.1a1.7 1.7 0 0 0-1.05-1.56 1.7 1.7 0 0 0-1.88.34l-.07.06-1.8-1.8.06-.06A1.7 1.7 0 0 0 8 15a1.7 1.7 0 0 0-1.56-1.05H6V11.4h.44A1.7 1.7 0 0 0 8 10.34a1.7 1.7 0 0 0-.34-1.88L7.6 8.4l1.8-1.8.07.06a1.7 1.7 0 0 0 1.88.34 1.7 1.7 0 0 0 1.05-1.56V5h2.55v.44A1.7 1.7 0 0 0 16 7a1.7 1.7 0 0 0 1.88-.34l.07-.06 1.8 1.8-.06.06a1.7 1.7 0 0 0-.34 1.88A1.7 1.7 0 0 0 20.9 11.4H21v2.55h-.1A1.7 1.7 0 0 0 19.4 15Z", transform: "translate(-.6 -.6)" })),
    search: React.createElement(React.Fragment, null,
        React.createElement("circle", { cx: "11", cy: "11", r: "7" }),
        React.createElement("path", { d: "m20 20-4-4" })),
    chevronDown: React.createElement("path", { d: "m6 9 6 6 6-6" }), chevronRight: React.createElement("path", { d: "m9 18 6-6-6-6" }), arrowRight: React.createElement(React.Fragment, null,
        React.createElement("path", { d: "M4 12h16m-6-6 6 6-6 6" })), arrowUpRight: React.createElement(React.Fragment, null,
        React.createElement("path", { d: "M7 17 17 7M8 7h9v9" })),
    check: React.createElement("path", { d: "m5 12 4 4L19 6" }), checkCircle: React.createElement(React.Fragment, null,
        React.createElement("circle", { cx: "12", cy: "12", r: "9" }),
        React.createElement("path", { d: "m8 12 2.5 2.5L16 9" })),
    alert: React.createElement(React.Fragment, null,
        React.createElement("path", { d: "M10.3 3.9 2 18.2a2 2 0 0 0 1.7 3h16.6a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0Z" }),
        React.createElement("path", { d: "M12 9v4m0 4h.01" })),
    info: React.createElement(React.Fragment, null,
        React.createElement("circle", { cx: "12", cy: "12", r: "9" }),
        React.createElement("path", { d: "M12 11v6m0-10h.01" })),
    download: React.createElement(React.Fragment, null,
        React.createElement("path", { d: "M12 3v12m-5-5 5 5 5-5M4 17v3h16v-3" })),
    upload: React.createElement(React.Fragment, null,
        React.createElement("path", { d: "M12 16V4m-5 5 5-5 5 5M4 16v4h16v-4" })),
    plus: React.createElement("path", { d: "M12 5v14M5 12h14" }), x: React.createElement("path", { d: "M18 6 6 18M6 6l12 12" }),
    filter: React.createElement(React.Fragment, null,
        React.createElement("path", { d: "M3 5h18M6 12h12m-9 7h6" })),
    refresh: React.createElement(React.Fragment, null,
        React.createElement("path", { d: "M20 11a8 8 0 0 0-14.4-4.8L3 9m0-5v5h5M4 13a8 8 0 0 0 14.4 4.8L21 15m0 5v-5h-5" })),
    book: React.createElement(React.Fragment, null,
        React.createElement("path", { d: "M4 3h15a2 2 0 0 1 2 2v16H6a3 3 0 0 1-3-3V4a1 1 0 0 1 1-1Z" }),
        React.createElement("path", { d: "M3 18a3 3 0 0 1 3-3h15M8 7h8m-8 4h6" })),
    clock: React.createElement(React.Fragment, null,
        React.createElement("circle", { cx: "12", cy: "12", r: "9" }),
        React.createElement("path", { d: "M12 7v5l3 2" })),
    folder: React.createElement("path", { d: "M3 7a2 2 0 0 1 2-2h5l2 2h7a2 2 0 0 1 2 2v10H3Z" }),
    spark: React.createElement(React.Fragment, null,
        React.createElement("path", { d: "m12 3 1.6 5.4L19 10l-5.4 1.6L12 17l-1.6-5.4L5 10l5.4-1.6ZM19 17l.5 1.5L21 19l-1.5.5L19 21l-.5-1.5L17 19l1.5-.5Z" })),
    dots: React.createElement(React.Fragment, null,
        React.createElement("circle", { cx: "5", cy: "12", r: "1" }),
        React.createElement("circle", { cx: "12", cy: "12", r: "1" }),
        React.createElement("circle", { cx: "19", cy: "12", r: "1" })),
    menu: React.createElement("path", { d: "M4 7h16M4 12h16M4 17h16" }),
    lock: React.createElement(React.Fragment, null,
        React.createElement("rect", { x: "5", y: "10", width: "14", height: "11", rx: "2" }),
        React.createElement("path", { d: "M8 10V7a4 4 0 0 1 8 0v3m-4 5v2" })),
    database: React.createElement(React.Fragment, null,
        React.createElement("ellipse", { cx: "12", cy: "5", rx: "8", ry: "3" }),
        React.createElement("path", { d: "M4 5v14c0 1.7 3.6 3 8 3s8-1.3 8-3V5M4 12c0 1.7 3.6 3 8 3s8-1.3 8-3" })),
    compare: React.createElement(React.Fragment, null,
        React.createElement("path", { d: "M4 7h15m-4-4 4 4-4 4M20 17H5m4-4-4 4 4 4" })),
    calendar: React.createElement(React.Fragment, null,
        React.createElement("rect", { x: "3", y: "5", width: "18", height: "16", rx: "2" }),
        React.createElement("path", { d: "M7 3v4m10-4v4M3 10h18" })),
    fileText: React.createElement(React.Fragment, null,
        React.createElement("path", { d: "M6 3h8l5 5v13H6a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2Z" }),
        React.createElement("path", { d: "M14 3v6h6M8 13h8M8 17h6" })),
    users: React.createElement(React.Fragment, null,
        React.createElement("circle", { cx: "9", cy: "8", r: "3" }),
        React.createElement("path", { d: "M3 20v-2a6 6 0 0 1 12 0v2H3m13-13a3 3 0 0 1 0 6m2 7h3v-2a6 6 0 0 0-3-5" })),
    external: React.createElement(React.Fragment, null,
        React.createElement("path", { d: "M13 4h7v7M20 4l-9 9" }),
        React.createElement("path", { d: "M20 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V5a1 1 0 0 1 1-1h5" })),
    trend: React.createElement(React.Fragment, null,
        React.createElement("path", { d: "m3 17 6-6 4 4 8-8M15 7h6v6" })),
    logout: React.createElement(React.Fragment, null,
        React.createElement("path", { d: "M10 17l5-5-5-5m5 5H3M12 3h7a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2h-7" }))
};
function Icon({ name, size = 18, className = '', strokeWidth = 1.8 }) { return React.createElement("svg", { "aria-hidden": "true", className: className, width: size, height: size, viewBox: "0 0 24 24", fill: "none", stroke: "currentColor", strokeWidth: strokeWidth, strokeLinecap: "round", strokeLinejoin: "round" }, PATHS[name] || PATHS.info); }
const DEMO_FISCAL = `empresa;estabelecimento;competencia;codigo;valor;documento\nDEMO001;MATRIZ;2026-01;5000;1.250,00;F-001\nDEMO001;MATRIZ;2026-01;1402;100,00;F-002\nDEMO001;MATRIZ;2026-02;5000;2.000,00;F-003\nDEMO001;MATRIZ;2026-02;1402;50,00;F-004`;
const DEMO_CONTABIL = `empresa;estabelecimento;competencia;codigo;valor;documento\nDEMO001;MATRIZ;2026-01;408;1250,00;F-001\nDEMO001;MATRIZ;2026-01;417;100,00;F-002\nDEMO001;MATRIZ;2026-02;408;2000,00;F-003\nDEMO001;MATRIZ;2026-02;417;45,00;F-004`;
const REQUIRED = ['empresa', 'estabelecimento', 'competencia', 'codigo', 'valor', 'documento'];
const FIELD_LABELS = { empresa: 'Empresa', estabelecimento: 'Estabelecimento', competencia: 'Competência', codigo: 'Conta / acumulador', valor: 'Valor', documento: 'Documento' };
const START_MAPPINGS = [
    { id: 'vendas', name: 'Vendas', fiscal: '5000', contabil: '408', fsign: '1', csign: '1' },
    { id: 'devolucoes', name: 'Devoluções', fiscal: '1402', contabil: '417', fsign: '1', csign: '1' }
];
const START_SCOPE = { name: 'Empresa Demonstração', empresa: 'DEMO001', estabelecimento: 'MATRIZ', start: '2026-01', end: '2026-02' };
const EMPTY_SCOPE = { name: '', empresa: '', estabelecimento: '', start: '', end: '' };
const EMPTY_MAPPINGS = [{ id: 'regra_inicial', name: '', fiscal: '', contabil: '', fsign: '1', csign: '1' }];
const DEMO_SOURCES = { fiscal: { name: 'fiscal_exemplo.csv', rowCount: 4, headers: REQUIRED, fieldMap: Object.fromEntries(REQUIRED.map(x => [x, x])), sheet: 'CSV', sheets: ['CSV'], headerLine: 1, demo: true }, contabil: { name: 'contabil_exemplo.csv', rowCount: 4, headers: REQUIRED, fieldMap: Object.fromEntries(REQUIRED.map(x => [x, x])), sheet: 'CSV', sheets: ['CSV'], headerLine: 1, demo: true } };
const normalize = s => String(s ?? '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').trim().toLowerCase();
const power = n => 10n ** BigInt(n);
const zero = () => ({ n: 0n, s: 0 });
function add(a, b) { const s = Math.max(a.s, b.s); return { n: a.n * power(s - a.s) + b.n * power(s - b.s), s }; }
function nonzero(a) { return a.n !== 0n; }
function abs(a) { return { n: a.n < 0n ? -a.n : a.n, s: a.s }; }
function decimalFromAPI(value) { const s = String(value ?? '0'); if (!/^-?\d+(?:\.\d+)?$/.test(s))
    throw Error('Valor decimal inválido recebido do motor.'); const neg = s.startsWith('-'); const d = s.replace('-', '').split('.'); return { n: BigInt(d[0] + (d[1] || '')) * (neg ? -1n : 1n), s: (d[1] || '').length }; }
function fmtMoney(a) { if (!a)
    return '—'; let n = a.n < 0n ? -a.n : a.n; let s = a.s; let digits = n.toString().padStart(s + 1, '0'); let whole = s ? digits.slice(0, -s) : digits; let frac = s ? digits.slice(-s) : ''; frac = frac.replace(/0+$/, ''); if (frac.length < 2)
    frac = frac.padEnd(2, '0'); whole = whole.replace(/\B(?=(\d{3})+(?!\d))/g, '.'); return `${a.n < 0n ? '−' : ''}R$ ${whole},${frac}`; }
function monthLabel(p) { if (String(p).includes(' a ')) {
    const [a, b] = p.split(' a ');
    return monthLabel(a) + ' até ' + monthLabel(b);
} const [y, m] = p.split('-'); return ['jan', 'fev', 'mar', 'abr', 'mai', 'jun', 'jul', 'ago', 'set', 'out', 'nov', 'dez'][Number(m) - 1] + ' / ' + y; }
function formatBackend(raw) {
    const rows = raw.rows.map(r => ({ ...r, fiscal: decimalFromAPI(r.fiscal), accounting: decimalFromAPI(r.accounting), difference: decimalFromAPI(r.difference) }));
    const totalFiscal = rows.reduce((a, r) => add(a, r.fiscal), zero());
    const totalAccounting = rows.reduce((a, r) => add(a, r.accounting), zero());
    const totalGap = rows.reduce((a, r) => add(a, abs(r.difference)), zero());
    const periods = [...new Set(rows.map(r => r.period))].sort();
    return { ...raw, rows, totalFiscal, totalAccounting, totalGap, periods,
        conciliados: rows.filter(r => r.status === 'conciliado').length,
        divergentes: rows.filter(r => r.status === 'divergente').length,
        ausentes: rows.filter(r => r.status === 'ausente' || r.status === 'sem_evidencia').length,
        duplicates: raw.warnings.filter(w => w.tipo === 'POSSÍVEL_REPETIÇÃO').map(w => w.detalhe),
        documentCount: raw.documentCount || 0 };
}
async function apiCall(url, opts = {}) {
    const response = await fetch(url, { credentials: 'same-origin', cache: 'no-store', ...opts });
    const obj = await response.json().catch(() => ({}));
    if (!response.ok) {
        const message = typeof obj.detail === 'string' ? obj.detail : JSON.stringify(obj.detail || obj);
        throw Error(message || 'Falha na comunicação com o motor Python.');
    }
    return obj;
}
const dateBR = d => new Intl.DateTimeFormat('pt-BR', { dateStyle: 'medium', timeStyle: 'short' }).format(new Date(d));
function saveFile(name, mime, text) { const a = document.createElement('a'); const url = URL.createObjectURL(new Blob([text], { type: mime })); a.href = url; a.download = name; document.body.appendChild(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(url), 2000); }
const panel = 'bg-white border border-slate-200/80 rounded-2xl shadow-soft';
const inputClass = 'w-full rounded-xl border border-slate-200 bg-white px-3.5 py-2.5 text-sm text-slate-900 placeholder:text-slate-400 focus:outline-none focus:ring-2 focus:ring-indigo-100 focus:border-indigo-400 transition-colors';
const ghost = 'inline-flex items-center justify-center gap-2 rounded-xl border border-slate-200 bg-white px-4 py-2.5 text-sm font-semibold text-slate-700 hover:bg-slate-50 hover:border-slate-300 transition-all focus-ring';
const primary = 'inline-flex items-center justify-center gap-2 rounded-xl bg-indigo-600 px-4 py-2.5 text-sm font-semibold text-white shadow-sm hover:bg-indigo-700 hover:-translate-y-0.5 active:translate-y-0 transition-all focus-ring disabled:opacity-50 disabled:transform-none';
function Pill({ kind = 'neutral', children, dot = true }) { const types = { success: 'bg-emerald-50 text-emerald-700 ring-emerald-100', danger: 'bg-rose-50 text-rose-700 ring-rose-100', warning: 'bg-amber-50 text-amber-700 ring-amber-100', neutral: 'bg-slate-100 text-slate-600 ring-slate-200', indigo: 'bg-indigo-50 text-indigo-700 ring-indigo-100' }; const dots = { success: 'bg-emerald-500', danger: 'bg-rose-500', warning: 'bg-amber-500', neutral: 'bg-slate-400', indigo: 'bg-indigo-500' }; return React.createElement("span", { className: `inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-[11px] font-semibold whitespace-nowrap ring-1 ring-inset ${types[kind]}` },
    dot && React.createElement("span", { className: `h-1.5 w-1.5 rounded-full ${dots[kind]}` }),
    " ",
    children); }
function Status({ status }) { if (status === 'conciliado')
    return React.createElement(Pill, { kind: "success" }, "Conciliado"); if (status === 'divergente')
    return React.createElement(Pill, { kind: "danger" }, "Diverg\u00EAncia"); if (status === 'sem_evidencia')
    return React.createElement(Pill, { kind: "neutral" }, "Sem evid\u00EAncia"); return React.createElement(Pill, { kind: "warning" }, "Falta fonte"); }
function Kpi({ icon, label, value, helper, tone = 'indigo', delta }) { const tones = { indigo: 'bg-indigo-50 text-indigo-600', emerald: 'bg-emerald-50 text-emerald-600', rose: 'bg-rose-50 text-rose-600', slate: 'bg-slate-100 text-slate-600' }; return React.createElement("div", { className: `${panel} p-5 xl:p-6 min-w-0` },
    React.createElement("div", { className: "flex items-start justify-between gap-2" },
        React.createElement("span", { className: "text-[12px] font-semibold text-slate-500" }, label),
        React.createElement("span", { className: `inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-xl ${tones[tone]}` },
            React.createElement(Icon, { name: icon, size: 18 }))),
    React.createElement("div", { className: "mt-3 flex items-baseline gap-2" },
        React.createElement("p", { className: "text-[clamp(1.3rem,2vw,1.75rem)] font-bold tracking-tight text-slate-900 tabular-nums break-words" }, value),
        delta && React.createElement("span", { className: "text-xs font-semibold text-emerald-600" }, delta)),
    React.createElement("p", { className: "mt-1 text-xs text-slate-500 leading-5" }, helper)); }
function Field({ label, children, helper }) { return React.createElement("label", { className: "block" },
    React.createElement("span", { className: "mb-1.5 block text-xs font-semibold text-slate-600" }, label),
    children,
    helper && React.createElement("span", { className: "mt-1 block text-[11px] text-slate-400" }, helper)); }
function EmptyState({ title, description, icon = 'folder', button }) { return React.createElement("div", { className: "px-6 py-16 flex flex-col items-center text-center" },
    React.createElement("span", { className: "w-14 h-14 rounded-2xl bg-slate-100 flex items-center justify-center text-slate-500" },
        React.createElement(Icon, { name: icon, size: 24 })),
    React.createElement("h3", { className: "mt-4 text-base font-semibold text-slate-900" }, title),
    React.createElement("p", { className: "mt-1 text-sm text-slate-500 max-w-sm leading-6" }, description),
    button && React.createElement("div", { className: "mt-5" }, button)); }
function SectionHeading({ eyebrow, title, description, right }) { return React.createElement("div", { className: "flex items-start justify-between gap-4 flex-wrap" },
    React.createElement("div", null,
        React.createElement("p", { className: "uppercase tracking-[.12em] text-[10px] font-bold text-indigo-600" }, eyebrow),
        React.createElement("h2", { className: "text-[21px] font-bold tracking-tight text-slate-900 mt-1" }, title),
        description && React.createElement("p", { className: "mt-1 text-sm leading-6 text-slate-500" }, description)),
    right); }
function SideNav({ route, setRoute, sideOpen, setSideOpen, mode, scope, onNew }) {
    const nav = [['dashboard', 'grid', 'Visão geral'], ['conciliação', 'compare', 'Conferência'], ['arquivos', 'files', 'Arquivos'], ['evidências', 'shield', 'Evidências'], ['parâmetros', 'settings', 'Parâmetros']];
    return React.createElement(React.Fragment, null,
        React.createElement("div", { className: `fixed inset-0 bg-slate-900/40 z-30 lg:hidden ${sideOpen ? 'block' : 'hidden'}`, onClick: () => setSideOpen(false) }),
        React.createElement("aside", { className: `dmf-sidebar bg-white border-r border-slate-200/80 flex flex-col transition-transform duration-200 ${sideOpen ? 'is-open' : ''}` },
            React.createElement("div", { className: "h-[80px] px-6 flex items-center gap-3" },
                React.createElement("div", { className: "w-10 h-10 rounded-xl bg-indigo-600 text-white flex items-center justify-center shadow-sm" },
                    React.createElement(Icon, { name: "layers", size: 22, strokeWidth: 1.8 })),
                React.createElement("div", { className: "leading-tight" },
                    React.createElement("p", { className: "text-[16px] font-extrabold tracking-tight text-slate-900" },
                        "DMF ",
                        React.createElement("span", { className: "text-indigo-600" }, "Hub")),
                    React.createElement("p", { className: "text-[10px] font-medium tracking-wider uppercase text-slate-400 mt-1" }, "Intelig\u00EAncia cont\u00E1bil")),
                React.createElement("button", { "aria-label": "Fechar menu", onClick: () => setSideOpen(false), className: "lg:hidden ml-auto text-slate-500" },
                    React.createElement(Icon, { name: "x" }))),
            React.createElement("div", { className: "px-4 pt-6 pb-2" },
                React.createElement("p", { className: "px-3 text-[10px] uppercase tracking-[.13em] font-bold text-slate-400" }, "Workspace"),
                React.createElement("div", { className: "mt-3 mx-1 rounded-xl border border-slate-200 bg-slate-50/70 p-3 flex items-center gap-2.5" },
                    React.createElement("span", { className: "h-8 w-8 shrink-0 rounded-lg bg-white border border-slate-200 text-indigo-700 flex items-center justify-center text-[11px] font-bold" }, scope.empresa ? scope.empresa.slice(0, 2).toUpperCase() : "—"),
                    React.createElement("div", { className: "min-w-0" },
                        React.createElement("p", { className: "truncate text-xs font-semibold text-slate-800", title: scope.name || "Empresa não definida" }, scope.name || "Nenhuma empresa selecionada"),
                        React.createElement("p", { className: "text-[11px] text-slate-500 truncate" }, mode === 'demo' ? 'Exemplo fictício' : scope.empresa ? `${scope.empresa} · ${scope.estabelecimento || "Estabelecimento pendente"}` : 'Aguardando configuração')))),
            React.createElement("nav", { className: "px-3 py-5 space-y-1 flex-1", "aria-label": "Menu principal" },
                React.createElement("p", { className: "px-4 mb-3 text-[10px] uppercase tracking-[.13em] font-bold text-slate-400" }, "Plataforma"),
                nav.map(([id, icon, label]) => React.createElement("button", { key: id, onClick: () => { setRoute(id); setSideOpen(false); }, className: `w-full flex items-center gap-3 px-3.5 py-3 rounded-xl text-[13px] font-semibold text-left transition-all focus-ring ${route === id ? 'bg-indigo-50 text-indigo-700' : 'text-slate-500 hover:bg-slate-50 hover:text-slate-800'}` },
                    React.createElement(Icon, { name: icon, size: 18, strokeWidth: route === id ? 2.2 : 1.7 }),
                    React.createElement("span", { className: "flex-1" }, label),
                    route === id && React.createElement("span", { className: "w-1.5 h-1.5 bg-indigo-600 rounded-full" })))),
            React.createElement("div", { className: "px-4 pb-4" },
                React.createElement("div", { className: "p-4 rounded-xl bg-slate-950 text-white relative overflow-hidden" },
                    React.createElement("div", { className: "absolute -right-5 -top-5 w-24 h-24 border border-white/10 rounded-full" }),
                    React.createElement("div", { className: "w-8 h-8 rounded-lg bg-white/10 flex items-center justify-center text-indigo-200" },
                        React.createElement(Icon, { name: "spark", size: 17 })),
                    React.createElement("h3", { className: "font-semibold text-[13px] mt-3" }, "Nova confer\u00EAncia"),
                    React.createElement("p", { className: "text-[11px] text-slate-300 leading-5 mt-1" }, "Inicie uma an\u00E1lise com arquivos locais, sem conectar outros sistemas."),
                    React.createElement("button", { onClick: onNew, className: "mt-3 text-[11px] font-semibold text-white flex items-center gap-1.5 hover:text-indigo-200" },
                        "Come\u00E7ar agora ",
                        React.createElement(Icon, { name: "arrowRight", size: 14 }))),
                React.createElement("div", { className: "mt-4 flex justify-between px-2 text-[10px] text-slate-400" },
                    React.createElement("span", null, "Vers\u00E3o integrada 0.4.4"),
                    React.createElement("span", null, "Ambiente local")))));
}
function MainHeader({ route, query, setQuery, setRoute, setSideOpen, mode, hasResult, setHelp }) { const labels = { 'dashboard': 'Visão geral', 'conciliação': 'Conferência fiscal × contábil', 'arquivos': 'Arquivos', 'evidências': 'Evidências', 'parâmetros': 'Parâmetros' }; return React.createElement("header", { className: "h-[76px] px-5 sm:px-8 bg-white/95 border-b border-slate-200/70 flex items-center gap-4 sticky top-0 z-20 backdrop-blur" },
    React.createElement("button", { "aria-label": "Abrir menu", className: "lg:hidden text-slate-600 p-2", onClick: () => setSideOpen(true) },
        React.createElement(Icon, { name: "menu", size: 21 })),
    React.createElement("div", { className: "hidden sm:flex items-center gap-2 min-w-0 text-[12px]" },
        React.createElement("span", { className: "text-slate-400 font-medium" }, "DMF Hub"),
        React.createElement(Icon, { name: "chevronRight", className: "text-slate-300", size: 13 }),
        React.createElement("span", { className: "font-semibold text-slate-800 whitespace-nowrap" }, labels[route])),
    React.createElement("div", { className: "flex-1" }),
    React.createElement("label", { className: "relative hidden md:block w-[260px] xl:w-[310px]" },
        React.createElement(Icon, { name: "search", size: 16, className: "absolute left-3 top-1/2 -translate-y-1/2 text-slate-400" }),
        React.createElement("input", { "aria-label": "Buscar categorias ou documentos", value: query, onChange: e => { setQuery(e.target.value); if (route !== 'dashboard' && route !== 'conciliação')
                setRoute('dashboard'); }, placeholder: "Buscar categoria ou documento...", className: "w-full border border-slate-200 rounded-xl py-2.5 pl-10 pr-4 text-xs text-slate-700 focus:outline-none focus:ring-2 focus:ring-indigo-100 focus:border-indigo-300" })),
    React.createElement("div", { className: "hidden sm:block h-7 w-px bg-slate-200 mx-1" }),
    React.createElement(Pill, { kind: mode === 'demo' ? 'warning' : hasResult ? 'success' : 'neutral' }, mode === 'demo' ? 'Dados fictícios' : hasResult ? 'Conferência executada' : 'Aguardando arquivos'),
    React.createElement("button", { onClick: () => setHelp(true), title: "Informa\u00E7\u00F5es de seguran\u00E7a", "aria-label": "Ajuda e seguran\u00E7a", className: "hidden sm:inline-flex w-9 h-9 rounded-xl border border-slate-200 text-slate-500 items-center justify-center hover:bg-slate-50" },
        React.createElement(Icon, { name: "info", size: 18 })),
    React.createElement("div", { className: "w-9 h-9 rounded-full bg-slate-900 text-white text-[11px] font-semibold flex items-center justify-center", title: "Usu\u00E1rio local (sem autentica\u00E7\u00E3o)" }, "UL")); }
function ReconcileTable({ rows = [], query = '', statusFilter = 'todos', setStatusFilter, periodFilter = 'todos', setPeriodFilter, periods = [], onExport, onGo, compact = false, aggregate = false }) {
    const normalized = normalize(query);
    const filtered = rows.filter(r => (statusFilter === 'todos' || r.status === statusFilter) && (periodFilter === 'todos' || r.period === periodFilter) && (!normalized || normalize([r.category, r.period, r.documents, r.fiscalCode, r.accountCode].join(' ')).includes(normalized)));
    return React.createElement("div", { className: `${panel} overflow-hidden` },
        React.createElement("div", { className: "px-6 py-5 border-b border-slate-100 flex flex-wrap items-center gap-3 justify-between" },
            React.createElement("div", null,
                React.createElement("h3", { className: "font-semibold text-slate-900 text-[15px]" }, "Detalhamento da confer\u00EAncia"),
                React.createElement("p", { className: "text-xs text-slate-500 mt-1" }, aggregate ? 'Totais de todo o período fiscal × soma dos meses contábeis' : 'Valores comparados por competência e regra explícita')),
            React.createElement("div", { className: "flex gap-2 flex-wrap" },
                React.createElement("label", { className: "sr-only", htmlFor: compact ? 'sfilterA' : 'sfilterB' }, "Filtrar situa\u00E7\u00E3o"),
                React.createElement("select", { id: compact ? 'sfilterA' : 'sfilterB', value: statusFilter, onChange: e => setStatusFilter(e.target.value), className: "border border-slate-200 text-slate-600 text-xs rounded-lg px-3 py-2 bg-white" },
                    React.createElement("option", { value: "todos" }, "Todas as situa\u00E7\u00F5es"),
                    React.createElement("option", { value: "conciliado" }, "Conciliados"),
                    React.createElement("option", { value: "divergente" }, "Diverg\u00EAncias"),
                    React.createElement("option", { value: "ausente" }, "Falta fonte"),
                    React.createElement("option", { value: "sem_evidencia" }, "Sem evid\u00EAncia")),
                React.createElement("label", { className: "sr-only", htmlFor: compact ? 'pfilterA' : 'pfilterB' }, "Filtrar compet\u00EAncia"),
                React.createElement("select", { id: compact ? 'pfilterA' : 'pfilterB', value: periodFilter, onChange: e => setPeriodFilter(e.target.value), className: "border border-slate-200 text-slate-600 text-xs rounded-lg px-3 py-2 bg-white" },
                    React.createElement("option", { value: "todos" }, aggregate ? 'Todo o período' : 'Todas competências'),
                    periods.map(p => React.createElement("option", { key: p, value: p }, monthLabel(p)))),
                React.createElement("button", { onClick: onExport, disabled: !rows.length, title: "Exportar CSV", className: "border border-slate-200 text-slate-600 px-2.5 rounded-lg hover:bg-slate-50 disabled:opacity-50", "aria-label": "Exportar CSV" },
                    React.createElement(Icon, { name: "download", size: 16 })))),
        rows.length ? React.createElement("div", { className: "overflow-x-auto pretty-scroll" },
            React.createElement("table", { className: "w-full min-w-[810px] text-left border-collapse" },
                React.createElement("thead", null,
                    React.createElement("tr", { className: "bg-slate-50/65 text-[10px] tracking-[.07em] uppercase text-slate-400 font-bold" },
                        React.createElement("th", { className: "px-6 py-3.5 font-semibold" }, aggregate ? 'Período / Categoria' : 'Competência / Categoria'),
                        React.createElement("th", { className: "py-3.5 px-4 font-semibold" }, "Mapeamento"),
                        React.createElement("th", { className: "py-3.5 px-4 font-semibold text-right" }, "Fiscal"),
                        React.createElement("th", { className: "py-3.5 px-4 font-semibold text-right" }, "Cont\u00E1bil"),
                        React.createElement("th", { className: "py-3.5 px-4 font-semibold text-right" }, "Diferen\u00E7a"),
                        React.createElement("th", { className: "py-3.5 pl-4 pr-6 font-semibold text-right" }, "Situa\u00E7\u00E3o"))),
                React.createElement("tbody", null, filtered.map((r, i) => React.createElement("tr", { key: r.id, className: "border-t border-slate-100 hover:bg-slate-50/70 transition-colors" },
                    React.createElement("td", { className: "py-4 px-6" },
                        React.createElement("p", { className: "text-[12px] font-semibold text-slate-900" }, r.category),
                        React.createElement("p", { className: "text-[11px] text-slate-400 mt-1 tabular-nums" },
                            monthLabel(r.period),
                            " \u00B7 ",
                            r.documents || 'sem documento')),
                    React.createElement("td", { className: "py-4 px-4 text-[11px] tabular-nums text-slate-500" },
                        r.fiscalCode,
                        " ",
                        React.createElement("span", { className: "text-slate-300 mx-1" }, "\u2192"),
                        " ",
                        r.accountCode),
                    React.createElement("td", { className: "py-4 px-4 text-right text-xs font-medium text-slate-700 whitespace-nowrap tabular-nums" }, fmtMoney(r.fiscal)),
                    React.createElement("td", { className: "py-4 px-4 text-right text-xs font-medium text-slate-700 whitespace-nowrap tabular-nums" }, fmtMoney(r.accounting)),
                    React.createElement("td", { className: `py-4 px-4 text-right text-xs font-semibold whitespace-nowrap tabular-nums ${nonzero(r.difference) ? 'text-rose-600' : 'text-slate-500'}` }, fmtMoney(r.difference)),
                    React.createElement("td", { className: "py-4 pl-4 pr-6 text-right" },
                        React.createElement(Status, { status: r.status })))))),
            !filtered.length && React.createElement("p", { className: "text-center text-sm text-slate-500 py-12" }, "Nenhuma linha corresponde aos filtros selecionados.")) : React.createElement(EmptyState, { title: "Nenhum resultado ainda", description: "Execute uma confer\u00EAncia com arquivos CSV ou XLSX para visualizar as correspond\u00EAncias e diferen\u00E7as.", icon: "compare" }),
        React.createElement("div", { className: "px-6 py-3.5 border-t border-slate-100 flex justify-between items-center" },
            React.createElement("span", { className: "text-[11px] text-slate-400 tabular-nums" },
                filtered.length,
                " de ",
                rows.length,
                " linhas apresentadas"),
            onGo && React.createElement("button", { onClick: onGo, className: "text-[11px] font-semibold text-indigo-600 hover:text-indigo-800 inline-flex items-center gap-1" },
                "Ver confer\u00EAncia completa ",
                React.createElement(Icon, { name: "arrowRight", size: 13 }))));
}
function ComparisonChart({ result }) {
    const data = result ? result.periods.map(p => ({ p, amount: result.rows.filter(r => r.period === p).reduce((a, r) => add(a, abs(r.difference)), zero()) })) : [];
    const max = data.reduce((a, x) => { const v = Number(x.amount.n) / 10 ** x.amount.s; return Math.max(a, v); }, 0) || 1;
    return React.createElement("div", { className: `${panel} p-6 h-full` },
        React.createElement("div", { className: "flex items-start justify-between" },
            React.createElement("div", null,
                React.createElement("h3", { className: "font-semibold text-[15px] text-slate-900" }, result?.mode === 'dominio_pdf_total' ? 'Diferenças no período total' : 'Diferenças por competência'),
                React.createElement("p", { className: "text-xs text-slate-500 mt-1" }, "Soma absoluta das diverg\u00EAncias encontradas")),
            React.createElement("span", { className: "w-9 h-9 rounded-xl bg-indigo-50 text-indigo-600 flex items-center justify-center" },
                React.createElement(Icon, { name: "activity", size: 18 }))),
        React.createElement("div", { className: "mt-8 space-y-6" }, data.length ? data.map(x => { const width = (Number(x.amount.n) / 10 ** x.amount.s) / max * 100; return React.createElement("div", { key: x.p },
            React.createElement("div", { className: "flex justify-between items-center gap-4 text-xs" },
                React.createElement("span", { className: "font-medium text-slate-600 capitalize" }, monthLabel(x.p)),
                React.createElement("span", { className: `tabular-nums font-semibold ${nonzero(x.amount) ? 'text-rose-600' : 'text-emerald-600'}` }, fmtMoney(x.amount))),
            React.createElement("div", { className: "mt-3 w-full h-2.5 bg-slate-100 rounded-full overflow-hidden" },
                React.createElement("div", { className: `h-full rounded-full transition-all duration-500 ${nonzero(x.amount) ? 'bg-indigo-500' : 'bg-emerald-400'}`, style: { width: `${nonzero(x.amount) ? Math.max(width, 1.7) : 0}%` } }))); }) : React.createElement("div", { className: "text-sm text-slate-500 pt-6" }, "Importe os dois arquivos para gerar o gr\u00E1fico.")),
        React.createElement("div", { className: "mt-8 pt-4 border-t border-slate-100 flex gap-2 items-start text-[11px] text-slate-400 leading-5" },
            React.createElement(Icon, { name: "info", size: 15, className: "shrink-0 mt-0.5" }),
            React.createElement("span", null, "Este gr\u00E1fico exibe apenas diferen\u00E7as; n\u00E3o representa receita ou resultado financeiro.")));
}
function SourceCard({ kind, data, onFile, onRemove, onMap, onOptions, downloadDemo, error }) {
    const fiscal = kind === 'fiscal';
    const ref = useRef(null);
    return React.createElement("div", { className: `${panel} p-5 sm:p-6` },
        React.createElement("div", { className: "flex gap-3 items-center mb-5" },
            React.createElement("span", { className: `w-10 h-10 rounded-xl flex items-center justify-center ${fiscal ? 'bg-indigo-50 text-indigo-600' : 'bg-sky-50 text-sky-700'}` },
                React.createElement(Icon, { name: fiscal ? 'files' : 'book', size: 19 })),
            React.createElement("div", { className: "flex-1" },
                React.createElement("h3", { className: "font-semibold text-[14px] text-slate-900" },
                    "Fonte ",
                    fiscal ? 'fiscal' : 'contábil'),
                React.createElement("p", { className: "text-[11px] text-slate-500 mt-1" }, "CSV ou XLSX \u00B7 at\u00E9 15 MB")),
            data && React.createElement(Pill, { kind: data.demo ? 'warning' : 'success' }, data.demo ? 'Exemplo' : 'Carregado')),
        React.createElement("div", { className: "drop-target relative border border-dashed border-slate-300 rounded-xl bg-slate-50/40 min-h-[156px] flex items-center justify-center text-center p-4 transition-colors" },
            React.createElement("input", { ref: ref, type: "file", accept: ".csv,.xlsx,text/csv,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "aria-label": `Selecionar arquivo ${kind}`, onChange: e => { if (e.target.files[0])
                    onFile(kind, e.target.files[0]); e.target.value = ''; }, className: "absolute inset-0 h-full w-full cursor-pointer opacity-0" }),
            React.createElement("div", { className: "pointer-events-none" },
                React.createElement("span", { className: "w-9 h-9 mx-auto rounded-lg bg-white border border-slate-200 text-slate-500 flex items-center justify-center" },
                    React.createElement(Icon, { name: "upload", size: 17 })),
                React.createElement("p", { className: "mt-3 text-[12px] font-semibold text-slate-800" }, "Clique ou arraste CSV / XLSX"),
                React.createElement("p", { className: "mt-1 text-[11px] text-slate-400" }, "Arquivos enviados somente ao Python local"))),
        (error || data?.warning) && React.createElement("p", { role: "alert", className: "text-xs text-amber-700 mt-3" }, error || data.warning),
        data ? React.createElement("div", { className: "mt-4" },
            React.createElement("div", { className: "rounded-xl bg-slate-50 border border-slate-100 p-3 flex items-center gap-3" },
                React.createElement(Icon, { name: "fileText", size: 19, className: "text-slate-500 shrink-0" }),
                React.createElement("div", { className: "min-w-0 flex-1" },
                    React.createElement("p", { className: "text-[12px] truncate font-semibold text-slate-800" }, data.name),
                    React.createElement("p", { className: "text-[11px] mt-0.5 text-slate-500 tabular-nums" },
                        data.rowCount,
                        " registros \u00B7 ",
                        data.headers.length,
                        " colunas \u00B7 SHA-256 ",
                        data.sha256?.slice(0, 12),
                        "\u2026")),
                !data.demo && React.createElement("button", { className: "text-slate-400 hover:text-rose-600", title: "Remover arquivo", onClick: () => onRemove(kind), "aria-label": `Remover arquivo ${kind}` },
                    React.createElement(Icon, { name: "x", size: 16 }))),
            !data.demo && React.createElement("div", { className: "grid grid-cols-2 gap-2 mt-3" },
                React.createElement(Field, { label: "Aba do arquivo" },
                    React.createElement("select", { className: `${inputClass} !text-xs`, value: data.sheet, onChange: e => onOptions(kind, 'sheet', e.target.value) }, data.sheets.map(sh => React.createElement("option", { key: sh, value: sh }, sh)))),
                React.createElement(Field, { label: "Linha do cabe\u00E7alho" },
                    React.createElement("input", { className: inputClass, min: "1", max: "100", type: "number", defaultValue: data.headerLine, key: data.name + data.sheet + data.headerLine, onBlur: e => { if (Number(e.target.value) !== Number(data.headerLine))
                            onOptions(kind, 'headerLine', e.target.value); } }))),
            React.createElement("details", { className: "group mt-3" },
                React.createElement("summary", { className: "text-[11px] cursor-pointer text-indigo-600 font-semibold list-none flex gap-1.5 items-center" },
                    "Mapear colunas ",
                    React.createElement(Icon, { name: "chevronDown", size: 13, className: "group-open:rotate-180 transition-transform" })),
                React.createElement("div", { className: "mt-3 grid sm:grid-cols-2 gap-2.5" }, REQUIRED.map(f => React.createElement(Field, { key: f, label: FIELD_LABELS[f] },
                    React.createElement("select", { disabled: Boolean(data.demo), "aria-label": `${kind} - ${FIELD_LABELS[f]}`, className: `${inputClass} !py-2 !text-xs`, value: data.fieldMap[f] || '', onChange: e => onMap(kind, f, e.target.value) },
                        React.createElement("option", { value: "" }, "Selecionar coluna"),
                        data.headers.map(h => React.createElement("option", { key: h, value: h }, h))))))),
            data.preview?.length > 0 && React.createElement("details", { className: "mt-4" },
                React.createElement("summary", { className: "text-[11px] font-semibold text-slate-600 cursor-pointer" }, "Pr\u00E9via da origem \u00B7 at\u00E9 5 linhas"),
                React.createElement("div", { className: "overflow-x-auto mt-2" },
                    React.createElement("table", { className: "w-full text-[10px] tabular-nums" },
                        React.createElement("thead", null,
                            React.createElement("tr", null, data.headers.slice(0, 6).map(h => React.createElement("th", { key: h, className: "text-left py-2 px-2 border-b border-slate-100 text-slate-500" }, h)))),
                        React.createElement("tbody", null, data.preview.slice(0, 5).map(row => React.createElement("tr", { key: row.line }, data.headers.slice(0, 6).map(h => React.createElement("td", { key: h, className: "border-b border-slate-100 py-2 px-2 whitespace-nowrap" }, String(row.data[h] ?? '').slice(0, 65)))))))))) : React.createElement("button", { onClick: downloadDemo, className: "mt-3 text-xs font-semibold text-indigo-600 hover:text-indigo-800 inline-flex items-center gap-1.5" },
            React.createElement(Icon, { name: "download", size: 14 }),
            " Baixar exemplo ",
            fiscal ? 'fiscal' : 'contábil'));
}
function DominioGuide() {
    return React.createElement("section", { className: "rounded-2xl border border-indigo-100 bg-indigo-50/50 p-5 sm:p-6 mt-5", "aria-label": "Como emitir relat\u00F3rios no Dom\u00EDnio" },
        React.createElement("div", { className: "flex items-center gap-3" },
            React.createElement("span", { className: "w-9 h-9 rounded-xl bg-white border border-indigo-100 text-indigo-600 flex justify-center items-center" },
                React.createElement(Icon, { name: "book", size: 18 })),
            React.createElement("div", null,
                React.createElement("h3", { className: "font-semibold text-slate-900 text-sm" }, "Quais relat\u00F3rios emitir no Dom\u00EDnio?"),
                React.createElement("p", { className: "text-xs text-slate-500 mt-1" }, "Orienta\u00E7\u00E3o permanente para o m\u00F3dulo Fiscal \u00D7 Cont\u00E1bil"))),
        React.createElement("div", { className: "grid md:grid-cols-2 gap-3 mt-4" },
            React.createElement("div", { className: "rounded-xl bg-white border border-slate-200/70 p-4" },
                React.createElement("span", { className: "text-[10px] text-indigo-600 font-bold uppercase tracking-wider" }, "01 \u00B7 Escrita Fiscal"),
                React.createElement("h4", { className: "text-sm font-semibold mt-2" }, "Resumo por Acumulador"),
                React.createElement("p", { className: "text-xs text-slate-600 leading-5 mt-2" }, "Relat\u00F3rios \u2192 Acompanhamentos \u2192 Resumo por Acumulador. Exporte em PDF nativo com c\u00F3digo, valor cont\u00E1bil e per\u00EDodo correto, de prefer\u00EAncia com a mesma abrang\u00EAncia de estabelecimento do cont\u00E1bil."),
                React.createElement("p", { className: "text-xs text-amber-800 mt-2 font-medium" }, "O arquivo com v\u00E1rios meses traz o total do per\u00EDodo, n\u00E3o valores mensais.")),
            React.createElement("div", { className: "rounded-xl bg-white border border-slate-200/70 p-4" },
                React.createElement("span", { className: "text-[10px] text-indigo-600 font-bold uppercase tracking-wider" }, "02 \u00B7 Contabilidade"),
                React.createElement("h4", { className: "text-sm font-semibold mt-2" }, "Comparativo de Movimento"),
                React.createElement("p", { className: "text-xs text-slate-600 leading-5 mt-2" }, "Relat\u00F3rios \u2192 Acompanhamentos \u2192 Comparativo de Movimento. Emita em PDF nativo, incluindo c\u00F3digo da conta, descri\u00E7\u00E3o, movimentos por m\u00EAs e sufixos D/C."),
                React.createElement("p", { className: "text-xs text-amber-800 mt-2 font-medium" }, "N\u00E3o use a coluna \u201CSaldo acumulado\u201D como movimento do m\u00EAs; revise a marca \u201CCONSOLIDADO\u201D."))),
        React.createElement("p", { className: "mt-3 text-[11px] text-slate-500 leading-5" }, "Os menus podem variar conforme a vers\u00E3o do Dom\u00EDnio. Para conferir m\u00EAs a m\u00EAs, emita o Resumo por Acumulador separado para cada compet\u00EAncia; a vers\u00E3o atual de PDF compara somente o total do per\u00EDodo. A leitura exige PDF com texto, n\u00E3o documento escaneado."));
}
function DominioPdfPanel({ csrf, onResult }) {
    const [fiscal, setFiscal] = useState(null), [contabil, setContabil] = useState(null);
    const [files, setFiles] = useState({ fiscal: null, contabil: null });
    const [busy, setBusy] = useState(false), [error, setError] = useState('');
    const [acceptScope, setAcceptScope] = useState(false), [acceptRules, setAcceptRules] = useState(false);
    const ready = fiscal && contabil && fiscal.cnpj === contabil.cnpj && fiscal.cnpj === '96.701.123/0001-29' && fiscal.start >= contabil.start && fiscal.end <= contabil.end;
    async function load(kind, file) {
        if (!file)
            return;
        setError('');
        setAcceptScope(false);
        setAcceptRules(false);
        if (!/\.pdf$/i.test(file.name) || file.size > 15 * 1024 * 1024) {
            setError('Selecione PDF nativo, até 15 MB.');
            return;
        }
        setBusy(true);
        try {
            const fd = new FormData();
            fd.append('file', file);
            fd.append('kind', kind);
            const info = await apiCall('/api/dominio/inspect', { method: 'POST', headers: { 'X-DMF-CSRF': csrf }, body: fd });
            if (kind === 'fiscal')
                setFiscal(info);
            else
                setContabil(info);
            setFiles(prev => ({ ...prev, [kind]: file }));
        }
        catch (e) {
            setError(e.message);
            if (kind === 'fiscal')
                setFiscal(null);
            else
                setContabil(null);
            setFiles(prev => ({ ...prev, [kind]: null }));
        }
        finally {
            setBusy(false);
        }
    }
    async function run() {
        setError('');
        setBusy(true);
        try {
            if (!ready || !acceptScope || !acceptRules)
                throw Error('Confirme os documentos, os códigos e a equivalência do estabelecimento antes de comparar.');
            const form = new FormData();
            form.append('fiscal', files.fiscal);
            form.append('contabil', files.contabil);
            form.append('params', JSON.stringify({ confirmed_rules: true, confirmed_scope: true, start: fiscal.start, end: fiscal.end }));
            const data = await apiCall('/api/dominio/reconcile', { method: 'POST', headers: { 'X-DMF-CSRF': csrf }, body: form });
            onResult(data);
        }
        catch (e) {
            setError(e.message);
        }
        finally {
            setBusy(false);
        }
    }
    const sourceCard = (kind, info) => React.createElement("div", { key: kind, className: "rounded-xl border border-slate-200 bg-white p-5" },
        React.createElement("div", { className: "flex items-center justify-between gap-3" },
            React.createElement("h4", { className: "font-semibold text-sm text-slate-900" }, kind === 'fiscal' ? 'Fonte fiscal · Resumo por Acumulador' : 'Fonte contábil · Comparativo de Movimento'),
            info && React.createElement(Pill, { kind: "success" }, "PDF reconhecido")),
        React.createElement("label", { className: "mt-4 flex border border-dashed border-slate-300 bg-slate-50/70 rounded-xl px-4 py-6 cursor-pointer justify-center items-center text-indigo-700 font-semibold text-xs hover:bg-indigo-50" },
            " ",
            React.createElement(Icon, { name: "upload", size: 16, className: "mr-2" }),
            " ",
            info ? 'Substituir PDF' : 'Selecionar PDF do sistema contábil',
            React.createElement("input", { type: "file", accept: ".pdf,application/pdf", className: "sr-only", onChange: e => { load(kind, e.target.files[0]); e.target.value = ''; }, disabled: busy })),
        info && React.createElement("div", { className: "mt-3 text-[12px] text-slate-600 space-y-1 leading-5" },
            React.createElement("p", { className: "font-semibold text-slate-800 break-all" }, info.name),
            React.createElement("p", null,
                "CNPJ: ",
                React.createElement("span", { className: "tabular-nums" }, info.cnpj)),
            React.createElement("p", null,
                "Per\u00EDodo: ",
                React.createElement("span", { className: "tabular-nums" },
                    info.start,
                    " at\u00E9 ",
                    info.end)),
            React.createElement("p", null,
                info.row_count,
                " registros lidos \u00B7 ",
                info.pages,
                " p\u00E1gina(s) \u00B7 SHA-256 ",
                info.sha256.slice(0, 12),
                "\u2026"),
            React.createElement("p", null,
                "Escopo no documento: ",
                React.createElement("strong", null, info.scope)),
            kind === 'fiscal' ? React.createElement("p", null,
                "Totais do pr\u00F3prio PDF: entradas ",
                fmtMoney(decimalFromAPI(info.total_by_section.ENTRADAS)),
                "; sa\u00EDdas ",
                fmtMoney(decimalFromAPI(info.total_by_section.SAÍDAS)),
                ".") : React.createElement("p", null, "Movimentos por compet\u00EAncia extra\u00EDdos; a coluna \u201CSaldo acumulado\u201D foi ignorada.")));
    return React.createElement("div", { className: "space-y-5" },
        React.createElement(RiskNotice, { kind: "indigo" },
            React.createElement("strong", null, "Leitor direto de PDF nativo do Dom\u00EDnio."),
            " Verifica o layout digital, CNPJ, per\u00EDodo e totais fiscais. A compara\u00E7\u00E3o ser\u00E1 exclusivamente do ",
            React.createElement("strong", null, "total do per\u00EDodo"),
            ". Documentos escaneados e outros layouts s\u00E3o bloqueados."),
        React.createElement("div", { className: "grid lg:grid-cols-2 gap-4" },
            sourceCard('fiscal', fiscal),
            sourceCard('contabil', contabil)),
        (fiscal || contabil) && React.createElement("div", { className: "rounded-xl bg-white border border-slate-200 p-4" },
            React.createElement("h4", { className: "text-xs font-semibold text-slate-900" }, "Diagn\u00F3stico de compatibilidade"),
            React.createElement("div", { className: "mt-2 text-xs leading-6 text-slate-600" },
                React.createElement("p", null, fiscal && contabil ? (fiscal.cnpj === contabil.cnpj ? '✓ Mesmo CNPJ nas duas fontes.' : '⚠ CNPJs diferentes. Comparação bloqueada.') : 'Aguardando a segunda origem.'),
                fiscal && contabil && React.createElement("p", null, fiscal.start >= contabil.start && fiscal.end <= contabil.end ? '✓ Comparativo contém todo o período fiscal.' : '⚠ Período do contábil não cobre o fiscal.'),
                fiscal && React.createElement("p", null,
                    "\u26A0 Fiscal \u00E9 total de ",
                    fiscal.start,
                    " a ",
                    fiscal.end,
                    "; n\u00E3o permite resultado m\u00EAs a m\u00EAs."),
                contabil?.scope === 'CONSOLIDADO' && React.createElement("p", null, "\u26A0 Cont\u00E1bil est\u00E1 marcado \u201CCONSOLIDADO\u201D; igualdade de CNPJ n\u00E3o comprova que o fiscal cobre exatamente a mesma unidade."),
                fiscal && fiscal.cnpj !== '96.701.123/0001-29' && React.createElement("p", null, "\u26A0 Este perfil de contas \u00E9 espec\u00EDfico da empresa 743; outros clientes exigem mapeamento pr\u00F3prio."))),
        ready && React.createElement("div", { className: "rounded-xl border border-amber-200 bg-amber-50/60 p-5 space-y-4" },
            React.createElement("div", null,
                React.createElement("h4", { className: "text-sm font-semibold text-slate-900" }, "Revis\u00E3o obrigat\u00F3ria antes da compara\u00E7\u00E3o"),
                React.createElement("p", { className: "text-xs text-slate-600 mt-1 leading-5" }, "Perfil de refer\u00EAncia conhecido para Gr\u00E3os da Terra (empresa 743). N\u00E3o h\u00E1 infer\u00EAncia autom\u00E1tica de contas.")),
            React.createElement("div", { className: "overflow-x-auto" },
                React.createElement("table", { className: "w-full text-xs min-w-[480px]" },
                    React.createElement("thead", null,
                        React.createElement("tr", { className: "text-slate-500" },
                            React.createElement("th", { className: "py-2 text-left" }, "Grupo"),
                            React.createElement("th", { className: "text-left" }, "Fiscal"),
                            React.createElement("th", { className: "text-left" }, "Cont\u00E1bil"),
                            React.createElement("th", { className: "text-left" }, "Natureza"))),
                    React.createElement("tbody", null, [['Vendas', '5000/5001/5002/6000/6001/6002', '408', 'C'], ['Serviços', '5651', '411', 'C'], ['Devoluções', '1402 (entradas)', '417', 'D'], ['Imobilizado segregado', '6902', '2334', 'C']].map(r => React.createElement("tr", { key: r[0], className: "border-t border-slate-200/70" }, r.map((c, i) => React.createElement("td", { key: i, className: "py-2.5 pr-2 tabular-nums" }, c))))))),
            React.createElement("label", { className: "flex items-start gap-3 text-xs text-slate-700 leading-5 cursor-pointer" },
                React.createElement("input", { type: "checkbox", checked: acceptRules, onChange: e => setAcceptRules(e.target.checked), className: "accent-indigo-600 mt-1" }),
                "Revisei e aprovo estes c\u00F3digos e a interpreta\u00E7\u00E3o de movimentos D/C para esta empresa."),
            React.createElement("label", { className: "flex items-start gap-3 text-xs text-slate-700 leading-5 cursor-pointer" },
                React.createElement("input", { type: "checkbox", checked: acceptScope, onChange: e => setAcceptScope(e.target.checked), className: "accent-indigo-600 mt-1" }),
                "Confirmo, por documenta\u00E7\u00E3o externa, que a abrang\u00EAncia fiscal corresponde exatamente ao alcance \u201CCONSOLIDADO\u201D do comparativo cont\u00E1bil; assumo a valida\u00E7\u00E3o de matriz/filiais.")),
        error && React.createElement(RiskNotice, { kind: "danger" }, error),
        React.createElement("div", { className: "flex items-center justify-end gap-3" },
            React.createElement("button", { disabled: !ready || !acceptRules || !acceptScope || busy || !csrf, onClick: run, className: primary },
                React.createElement(Icon, { name: "checkCircle", size: 16 }),
                " ",
                busy ? 'Lendo documentos…' : 'Conferir total do período')));
}
function RiskNotice({ children, kind = 'neutral' }) { const styles = { neutral: 'border-slate-200 bg-slate-50 text-slate-600', warning: 'border-amber-200 bg-amber-50/80 text-amber-900', indigo: 'border-indigo-100 bg-indigo-50/70 text-indigo-900', danger: 'border-rose-200 bg-rose-50 text-rose-800', success: 'border-emerald-100 bg-emerald-50 text-emerald-800' }; return React.createElement("div", { className: `rounded-xl border px-4 py-3.5 text-xs leading-6 flex gap-3 items-start ${styles[kind]}` },
    React.createElement(Icon, { name: kind === 'warning' || kind === 'danger' ? 'alert' : kind === 'success' ? 'checkCircle' : 'info', size: 17, className: "shrink-0 mt-0.5" }),
    React.createElement("div", null, children)); }
function App() {
    const [route, setRoute] = useState('dashboard'), [sideOpen, setSideOpen] = useState(false), [step, setStep] = useState(0);
    const [pdfMode, setPdfMode] = useState('table');
    const [mode, setMode] = useState('uploaded'), [scope, setScope] = useState(EMPTY_SCOPE), [mappings, setMappings] = useState(EMPTY_MAPPINGS), [sources, setSources] = useState({ fiscal: null, contabil: null }), [result, setResult] = useState(null);
    const [confirmed, setConfirmed] = useState(false), [search, setSearch] = useState(''), [statusFilter, setStatusFilter] = useState('todos'), [periodFilter, setPeriodFilter] = useState('todos');
    const [toast, setToast] = useState(''), [error, setError] = useState(''), [uploadError, setUploadError] = useState({}), [help, setHelp] = useState(false), [csrf, setCsrf] = useState(''), [busy, setBusy] = useState(false), [bootError, setBootError] = useState('');
    const demoPristine = JSON.stringify(scope) === JSON.stringify(START_SCOPE) && JSON.stringify(mappings) === JSON.stringify(START_MAPPINGS);
    const viewResult = result;
    useEffect(() => { let active = true; apiCall('/api/bootstrap').then(data => { if (active)
        setCsrf(data.csrf); }).catch(e => { if (active) {
        setBootError(e.message);
        setError(e.message);
    } }); return () => { active = false; }; }, []);
    useEffect(() => { const root = document.getElementById('root'); if (root)
        root.dataset.dmfMounted = '1'; }, []);
    useEffect(() => { if (!toast)
        return; const t = setTimeout(() => setToast(''), 4500); return () => clearTimeout(t); }, [toast]);
    useEffect(() => { setStatusFilter('todos'); setPeriodFilter('todos'); }, [mode, result]);
    function patchScope(key, value) { if (mode === 'demo') {
        setMode('uploaded');
        setSources({ fiscal: null, contabil: null });
    } setScope(s => ({ ...s, [key]: value })); setConfirmed(false); setResult(null); setError(''); }
    function patchMapping(id, key, val) { if (mode === 'demo') {
        setMode('uploaded');
        setSources({ fiscal: null, contabil: null });
    } setMappings(ms => ms.map(m => m.id === id ? { ...m, [key]: val } : m)); setConfirmed(false); setResult(null); setError(''); }
    function addMapping() { setMappings(ms => [...ms, { id: 'regra_' + Date.now(), name: '', fiscal: '', contabil: '', fsign: '1', csign: '1' }]); setConfirmed(false); setResult(null); }
    function removeMapping(id) { setMappings(ms => ms.filter(m => m.id !== id)); setConfirmed(false); setResult(null); }
    function startNew() { setPdfMode('table'); setMode('uploaded'); setScope({ ...EMPTY_SCOPE }); setMappings(EMPTY_MAPPINGS.map(r => ({ ...r }))); setSources({ fiscal: null, contabil: null }); setConfirmed(false); setResult(null); setStep(0); setRoute('conciliação'); setSideOpen(false); setError(''); setUploadError({}); setSearch(''); setToast('Nova conferência vazia. Defina a empresa, as regras e importe os dois arquivos.'); }
    function restoreDemo() { setMode('demo'); setSources({ fiscal: null, contabil: null }); setScope(START_SCOPE); setMappings(START_MAPPINGS); setConfirmed(false); setResult(null); setError(''); setStep(0); setRoute('dashboard'); apiCall('/api/demo').then(d => setResult(formatBackend(d))).catch(e => setError(e.message)); setToast('Exemplo fictício restaurado.'); }
    async function inspectFile(kind, file, opts = {}) {
        if (!csrf)
            throw Error('Aguarde a inicialização da sessão local.');
        const fd = new FormData();
        fd.append('file', file);
        fd.append('sheet', opts.sheet || '');
        fd.append('header_line', String(opts.headerLine || 1));
        const d = await apiCall('/api/inspect', { method: 'POST', headers: { 'X-DMF-CSRF': csrf }, body: fd });
        const fieldMap = Object.fromEntries(REQUIRED.map(f => [f, d.headers.find(h => normalize(h) === f) || '']));
        return { name: d.name, headers: d.headers, rowCount: d.row_count, sha256: d.sha256, file, fieldMap, sheet: d.sheet, sheets: d.sheets, headerLine: d.header_line, delimiter: d.delimiter, preview: d.preview, warning: d.warning || '', demo: false };
    }
    async function loadFile(kind, file) {
        try {
            if (!/\.(csv|xlsx)$/i.test(file.name))
                throw Error('Use arquivo CSV ou XLSX sem macros.');
            if (file.size > 15 * 1024 * 1024)
                throw Error('Arquivo acima do limite de 15 MB.');
            setBusy(true);
            const info = await inspectFile(kind, file);
            setSources(s => ({ ...s, [kind]: info }));
            setMode('uploaded');
            setResult(null);
            setConfirmed(false);
            setError('');
            setUploadError(u => ({ ...u, [kind]: '' }));
            setToast(`${file.name} inspecionado pelo motor Python local.`);
        }
        catch (e) {
            setUploadError(u => ({ ...u, [kind]: e.message }));
            setToast('Não foi possível importar o arquivo. Confira o formato e o cabeçalho.');
        }
        finally {
            setBusy(false);
        }
    }
    async function changeSourceOptions(kind, key, value) {
        const current = sources[kind];
        if (!current || !current.file)
            return;
        const next = { sheet: current.sheet, headerLine: current.headerLine, [key]: value };
        if (key === 'headerLine' && !String(value).trim()) {
            setUploadError(u => ({ ...u, [kind]: 'Informe a linha do cabeçalho.' }));
            return;
        }
        try {
            setBusy(true);
            const refreshed = await inspectFile(kind, current.file, next);
            setSources(s => ({ ...s, [kind]: refreshed }));
            setConfirmed(false);
            setResult(null);
            setUploadError(u => ({ ...u, [kind]: '' }));
        }
        catch (e) {
            setUploadError(u => ({ ...u, [kind]: e.message }));
        }
        finally {
            setBusy(false);
        }
    }
    function mapFile(kind, field, val) { setSources(s => ({ ...s, [kind]: { ...s[kind], fieldMap: { ...s[kind].fieldMap, [field]: val } } })); setConfirmed(false); setResult(null); }
    function removeFile(kind) { setSources(s => ({ ...s, [kind]: null })); setResult(null); setConfirmed(false); }
    function useDemoForEdit() { setMode('demo'); setScope({ ...START_SCOPE }); setMappings(START_MAPPINGS.map(r => ({ ...r }))); setSources({ fiscal: null, contabil: null }); setConfirmed(false); setResult(null); setError(''); setToast('Demonstração fictícia selecionada. Confirme o escopo antes de executar.'); }
    async function process() {
        setError('');
        try {
            if (!csrf)
                throw Error('Sessão local indisponível. Recarregue a página.');
            if (!confirmed)
                throw Error('Confirme o escopo, os sinais e a finalidade somente comparativa.');
            const data = mode === 'demo' ? DEMO_SOURCES : sources;
            if (!data.fiscal || !data.contabil)
                throw Error('Informe as duas fontes antes de executar.');
            const rules = mappings.map(m => ({ grupo: m.name, codigos_fiscais: m.fiscal, contas_contabeis: m.contabil, sinal_fiscal: Number(m.fsign), sinal_contabil: Number(m.csign), operacional: true }));
            const getFile = (kind) => mode === 'demo' ? new File([kind === 'fiscal' ? DEMO_FISCAL : DEMO_CONTABIL], kind + '_exemplo.csv', { type: 'text/csv' }) : data[kind].file;
            const fd = new FormData();
            fd.append('fiscal', getFile('fiscal'));
            fd.append('contabil', getFile('contabil'));
            fd.append('params', JSON.stringify({ confirmed: true, scope: { empresa: scope.empresa, estabelecimento: scope.estabelecimento, inicio: scope.start, fim: scope.end }, rules,
                columns: { fiscal: data.fiscal.fieldMap, contabil: data.contabil.fieldMap },
                source_options: { fiscal: { sheet: data.fiscal.sheet, header_line: data.fiscal.headerLine || 1, delimiter: data.fiscal.delimiter || 'auto' }, contabil: { sheet: data.contabil.sheet, header_line: data.contabil.headerLine || 1, delimiter: data.contabil.delimiter || 'auto' } },
                locale: { fiscal: 'BR', contabil: 'BR' } }));
            setBusy(true);
            const raw = await apiCall('/api/reconcile', { method: 'POST', headers: { 'X-DMF-CSRF': csrf }, body: fd });
            setResult(formatBackend(raw));
            setStep(3);
            setRoute('conciliação');
            setToast('Conferência concluída pelo motor Python. Evidências com SHA-256 disponíveis.');
        }
        catch (e) {
            setError(e.message);
            setStep(2);
        }
        finally {
            setBusy(false);
        }
    }
    const nextStep = (s) => { setStep(s); setRoute('conciliação'); setError(''); };
    async function exportActive() {
        if (!viewResult) {
            setToast('Execute uma conferência antes de exportar.');
            return;
        }
        try {
            const response = await fetch('/api/export/' + encodeURIComponent(viewResult.report_id), { credentials: 'same-origin', cache: 'no-store' });
            if (!response.ok)
                throw Error('Relatório indisponível/expirado. Execute novamente.');
            const blob = await response.blob();
            const url = URL.createObjectURL(blob);
            const a = document.createElement('a');
            a.href = url;
            a.download = 'dmf_conferencia_evidencias.zip';
            a.click();
            setTimeout(() => URL.revokeObjectURL(url), 3000);
        }
        catch (e) {
            setToast(e.message);
        }
    }
    const btnExport = exportActive;
    const ready = (mode === 'demo' || Boolean(sources.fiscal && sources.contabil)) && !busy && Boolean(csrf);
    const sourceShown = mode === 'demo' ? DEMO_SOURCES : sources;
    const validCount = viewResult ? viewResult.conciliados : 0;
    const diffCount = viewResult ? viewResult.divergentes + viewResult.ausentes : 0;
    return React.createElement("div", { className: "dmf-shell font-sans min-h-screen text-slate-900" },
        React.createElement(SideNav, { route: route, setRoute: setRoute, sideOpen: sideOpen, setSideOpen: setSideOpen, mode: mode, scope: scope, onNew: startNew }),
        React.createElement("div", { className: "dmf-content min-w-0 min-h-screen flex flex-col" },
            React.createElement(MainHeader, { route: route, query: search, setQuery: setSearch, setRoute: setRoute, setSideOpen: setSideOpen, mode: mode, hasResult: Boolean(viewResult), setHelp: setHelp }),
            React.createElement("main", { className: "dmf-main w-full min-w-0 max-w-[1560px] mx-auto px-5 sm:px-8 xl:px-10 pt-8 pb-12 flex-1 entry", key: route },
                bootError && React.createElement("div", { role: 'alert', className: 'rounded-xl border border-rose-200 bg-rose-50 text-rose-800 px-4 py-3 text-sm mb-5' },
                    "API Python indispon\u00EDvel: ",
                    bootError,
                    ". Abra pelo inicializador do Hub, n\u00E3o diretamente pelo arquivo HTML."),
                route === 'dashboard' && React.createElement(React.Fragment, null,
                    React.createElement("div", { className: "flex flex-wrap gap-4 items-end justify-between mb-7" },
                        React.createElement("div", null,
                            React.createElement("div", { className: "flex items-center gap-2 text-xs text-slate-500 mb-2" },
                                React.createElement("span", { className: "font-semibold text-slate-700" }, "Workspace"),
                                React.createElement(Icon, { name: "chevronRight", size: 13 }),
                                React.createElement("span", null, "Vis\u00E3o geral")),
                            React.createElement("h1", { className: "text-[27px] sm:text-[32px] leading-tight font-bold tracking-tight text-slate-950" }, "Seu fechamento, sob controle."),
                            React.createElement("p", { className: "text-sm text-slate-500 mt-2" }, "Clareza sobre o que confere, o que diverge e o que precisa de aten\u00E7\u00E3o.")),
                        React.createElement("button", { onClick: startNew, className: primary },
                            React.createElement(Icon, { name: "plus", size: 17 }),
                            " Nova confer\u00EAncia")),
                    !viewResult ? React.createElement("div", { className: "space-y-6" },
                        React.createElement("div", { className: "bg-white border border-slate-200/80 rounded-2xl p-7 sm:p-10 flex flex-col xl:flex-row gap-7 items-start xl:items-center justify-between shadow-soft" },
                            React.createElement("div", { className: "flex items-start gap-5 min-w-0" },
                                React.createElement("div", { className: "shrink-0 w-14 h-14 rounded-2xl bg-indigo-50 text-indigo-600 flex justify-center items-center" },
                                    React.createElement(Icon, { name: "folder", size: 25 })),
                                React.createElement("div", null,
                                    React.createElement(Pill, { kind: "neutral" }, "Aguardando arquivos"),
                                    React.createElement("h2", { className: "mt-3 text-[21px] sm:text-[25px] font-semibold tracking-tight text-slate-900" }, "Nenhuma confer\u00EAncia executada"),
                                    React.createElement("p", { className: "text-[13px] leading-6 text-slate-500 mt-2 max-w-xl" }, "O painel come\u00E7a vazio. Informe a empresa, defina os c\u00F3digos fiscais e cont\u00E1beis, importe as duas fontes e confirme a execu\u00E7\u00E3o. Somente ent\u00E3o os valores ser\u00E3o exibidos."))),
                            React.createElement("div", { className: "flex flex-col sm:flex-row xl:flex-col gap-2.5 w-full sm:w-auto shrink-0" },
                                React.createElement("button", { className: primary, onClick: startNew },
                                    React.createElement(Icon, { name: "plus", size: 17 }),
                                    " Iniciar confer\u00EAncia"),
                                React.createElement("button", { className: ghost, onClick: restoreDemo },
                                    React.createElement(Icon, { name: "spark", size: 16 }),
                                    " Visualizar exemplo fict\u00EDcio"))),
                        React.createElement("div", { className: "grid md:grid-cols-3 gap-4" }, [['01', 'Configure o escopo', 'Identifique empresa, estabelecimento e competência.'], ['02', 'Envie as duas fontes', 'Importe CSV ou XLSX fiscal e contábil e mapeie as colunas.'], ['03', 'Confira e gere evidências', 'Revise regras e sinais; execute a comparação e exporte o relatório.']].map(([number, title, desc]) => React.createElement("div", { className: `${panel} p-6 min-w-0`, key: number },
                            React.createElement("span", { className: "text-xs font-bold tabular-nums text-indigo-600" }, number),
                            React.createElement("h3", { className: "font-semibold text-slate-900 mt-3 text-sm" }, title),
                            React.createElement("p", { className: "text-xs mt-2 text-slate-500 leading-6" }, desc)))),
                        React.createElement(RiskNotice, { kind: "indigo" }, "Nenhum valor cont\u00E1bil est\u00E1 carregado nesta sess\u00E3o. O bot\u00E3o de demonstra\u00E7\u00E3o usa somente dados fict\u00EDcios e exige sele\u00E7\u00E3o expl\u00EDcita. Arquivos reais n\u00E3o s\u00E3o salvos em um banco de dados.")) : React.createElement(React.Fragment, null,
                        React.createElement("div", { className: "rounded-2xl bg-[#172554] onboarding-pattern text-white px-6 sm:px-8 py-6 sm:py-7 flex flex-col md:flex-row md:items-center gap-6 justify-between relative overflow-hidden mb-7" },
                            React.createElement("div", { className: "relative z-10 max-w-xl" },
                                React.createElement("div", { className: "inline-flex items-center gap-2 text-[10px] rounded-full border border-white/20 bg-white/10 px-3 py-1.5 text-indigo-100 font-bold tracking-[.08em] uppercase" },
                                    React.createElement(Icon, { name: "shield", size: 14 }),
                                    " Confer\u00EAncia audit\u00E1vel"),
                                React.createElement("h2", { className: "mt-3 text-[21px] sm:text-[25px] font-semibold tracking-tight leading-snug" }, "Precis\u00E3o cont\u00E1bil, sem abrir m\u00E3o da simplicidade."),
                                React.createElement("p", { className: "mt-2 text-[12px] sm:text-[13px] leading-6 text-indigo-100 max-w-lg" }, "Cruze suas fontes fiscais e cont\u00E1beis, identifique exce\u00E7\u00F5es e documente cada resultado \u2014 sem lan\u00E7amentos autom\u00E1ticos.")),
                            React.createElement("button", { onClick: () => nextStep(0), className: "relative z-10 shrink-0 bg-white text-indigo-800 rounded-xl px-4 py-3 text-[12px] font-bold hover:bg-indigo-50 transition-all flex gap-2 items-center self-start md:self-auto" },
                                "Abrir confer\u00EAncia ",
                                React.createElement(Icon, { name: "arrowUpRight", size: 16 }))),
                        React.createElement("div", { className: "flex items-center gap-2.5 mb-4" },
                            React.createElement("h2", { className: "text-sm font-semibold text-slate-900" }, "Resumo da an\u00E1lise"),
                            React.createElement(Pill, { kind: mode === 'demo' ? 'warning' : 'neutral' }, mode === 'demo' ? 'Exemplo fictício' : (viewResult ? 'Processamento local' : 'Aguardando arquivos')),
                            React.createElement("span", { className: "text-[11px] text-slate-400 ml-auto hidden sm:block" }, viewResult ? viewResult.mode === 'dominio_pdf_total' ? monthLabel(viewResult.periods[0]) : `${monthLabel(viewResult.periods[0])} — ${monthLabel(viewResult.periods.at(-1))}` : 'Sem resultado ativo')),
                        viewResult.mode === 'dominio_pdf_total' && React.createElement(RiskNotice, { kind: "warning" },
                            "An\u00E1lise de PDF: compara\u00E7\u00E3o somente do per\u00EDodo ",
                            viewResult.period_label,
                            "; a fonte cont\u00E1bil tem abrang\u00EAncia consolidada confirmada pelo respons\u00E1vel."),
                        React.createElement("div", { className: "grid sm:grid-cols-2 2xl:grid-cols-4 xl:grid-cols-4 gap-4 mb-6" },
                            React.createElement(Kpi, { icon: "checkCircle", tone: "emerald", label: "Itens conciliados", value: viewResult ? `${validCount} / ${viewResult.rows.length}` : '—', helper: "Regras sem diferen\u00E7a entre as fontes" }),
                            React.createElement(Kpi, { icon: "alert", tone: "rose", label: "Exce\u00E7\u00F5es encontradas", value: viewResult ? String(diffCount) : '—', helper: "Diverg\u00EAncias ou fontes ausentes" }),
                            React.createElement(Kpi, { icon: "compare", label: "Diferen\u00E7a absoluta", value: viewResult ? fmtMoney(viewResult.totalGap) : '—', helper: "Soma dos desvios, sem compensar sinais" }),
                            React.createElement(Kpi, { icon: "fileText", tone: "slate", label: "Documentos identificados", value: viewResult ? String(viewResult.documentCount) : '—', helper: "Refer\u00EAncias de compara\u00E7\u00E3o documental" })),
                        React.createElement("div", { className: "grid xl:grid-cols-[minmax(0,1.42fr)_minmax(310px,.8fr)] gap-5 mb-6" },
                            React.createElement(ComparisonChart, { result: viewResult }),
                            React.createElement("div", { className: `${panel} p-6 flex flex-col` },
                                React.createElement("div", { className: "flex justify-between gap-4 items-start" },
                                    React.createElement("div", null,
                                        React.createElement("h3", { className: "font-semibold text-[15px]" }, "Painel de integridade"),
                                        React.createElement("p", { className: "text-xs mt-1 text-slate-500" }, "Controles do motor local")),
                                    React.createElement(Icon, { name: "shield", className: "text-indigo-600", size: 21 })),
                                React.createElement("div", { className: "mt-6 space-y-5" }, [['checkCircle', 'Fontes segregadas', 'Empresa, estabelecimento e competência validados'], ['checkCircle', 'Sinais declarados', 'Nenhuma classificação inferida pela interface'], ['checkCircle', 'Sem lançamentos', 'O protótipo não grava no sistema contábil ou MV']].map(([i, title, desc]) => React.createElement("div", { className: "flex gap-3", key: title },
                                    React.createElement("div", { className: "w-7 h-7 rounded-full bg-emerald-50 text-emerald-600 flex items-center justify-center shrink-0" },
                                        React.createElement(Icon, { name: i, size: 15 })),
                                    React.createElement("div", null,
                                        React.createElement("p", { className: "text-[12px] text-slate-800 font-semibold" }, title),
                                        React.createElement("p", { className: "text-[11px] text-slate-500 mt-1 leading-5" }, desc))))),
                                React.createElement("div", { className: "mt-auto pt-6" },
                                    React.createElement("button", { className: "w-full border border-slate-200 rounded-xl px-3 py-2.5 text-xs font-semibold text-slate-700 hover:bg-slate-50 flex justify-center items-center gap-2", onClick: () => setRoute('parâmetros') },
                                        "Revisar regras de compara\u00E7\u00E3o ",
                                        React.createElement(Icon, { name: "arrowRight", size: 14 }))))),
                        React.createElement(ReconcileTable, { rows: viewResult?.rows || [], periods: viewResult?.periods || [], query: search, statusFilter: statusFilter, setStatusFilter: setStatusFilter, periodFilter: periodFilter, setPeriodFilter: setPeriodFilter, onExport: exportActive, onGo: () => nextStep(3), compact: true, aggregate: viewResult?.mode === 'dominio_pdf_total' }))),
                route === 'conciliação' && React.createElement(React.Fragment, null,
                    React.createElement("div", { className: "flex items-end justify-between gap-4 flex-wrap mb-7" },
                        React.createElement(SectionHeading, { eyebrow: "Motor de confer\u00EAncia", title: "Confer\u00EAncia fiscal \u00D7 cont\u00E1bil", description: "Um fluxo preciso e audit\u00E1vel, do escopo \u00E0s evid\u00EAncias." }),
                        React.createElement(Pill, { kind: mode === 'demo' ? 'warning' : 'indigo' }, mode === 'demo' ? 'Demonstração fictícia' : 'Dados locais')),
                    React.createElement("div", { className: `${panel} p-4 sm:p-5 mb-6` },
                        React.createElement("div", { className: "grid grid-cols-2 sm:grid-cols-4 gap-2 sm:gap-3" }, [['Escopo', 'settings'], ['Importação', 'upload'], ['Validação', 'shield'], ['Resultado', 'checkCircle']].map(([title, ico], idx) => React.createElement("button", { key: title, onClick: () => nextStep(idx), className: `flex items-center gap-2.5 text-left px-3 py-3 rounded-xl border transition-all ${step === idx ? 'border-indigo-200 bg-indigo-50/70' : 'border-transparent hover:bg-slate-50'}` },
                            React.createElement("span", { className: `h-8 w-8 rounded-lg flex shrink-0 items-center justify-center text-xs font-bold tabular-nums ${step === idx ? 'bg-indigo-600 text-white' : idx < step ? 'bg-emerald-50 text-emerald-700' : 'bg-slate-100 text-slate-500'}` }, idx < step ? React.createElement(Icon, { name: "check", size: 16 }) : idx + 1),
                            React.createElement("span", { className: `text-[11px] sm:text-xs font-semibold ${step === idx ? 'text-indigo-800' : 'text-slate-600'}` }, title))))),
                    step === 0 && React.createElement("div", { className: "space-y-5" },
                        React.createElement("div", { className: `${panel} p-6 sm:p-8` },
                            React.createElement(SectionHeading, { eyebrow: "Etapa 01", title: "Defina o escopo da compara\u00E7\u00E3o", description: "Cada arquivo deve pertencer \u00E0 mesma empresa e ao mesmo estabelecimento." }),
                            React.createElement("div", { className: "mt-7 grid md:grid-cols-2 gap-5" },
                                React.createElement(Field, { label: "Raz\u00E3o social / identifica\u00E7\u00E3o" },
                                    React.createElement("input", { className: inputClass, value: scope.name, onChange: e => patchScope('name', e.target.value), placeholder: "Nome de identifica\u00E7\u00E3o" })),
                                React.createElement(Field, { label: "C\u00F3digo da empresa" },
                                    React.createElement("input", { className: `${inputClass} tabular-nums`, value: scope.empresa, onChange: e => patchScope('empresa', e.target.value), placeholder: "C\u00F3digo exato do relat\u00F3rio" })),
                                React.createElement(Field, { label: "Estabelecimento" },
                                    React.createElement("input", { className: inputClass, value: scope.estabelecimento, onChange: e => patchScope('estabelecimento', e.target.value), placeholder: "Ex.: MATRIZ" })),
                                React.createElement("div", { className: "grid grid-cols-2 gap-3" },
                                    React.createElement(Field, { label: "Compet\u00EAncia inicial" },
                                        React.createElement("input", { className: `${inputClass} tabular-nums`, type: "month", value: scope.start, onChange: e => patchScope('start', e.target.value) })),
                                    React.createElement(Field, { label: "Compet\u00EAncia final" },
                                        React.createElement("input", { className: `${inputClass} tabular-nums`, type: "month", value: scope.end, onChange: e => patchScope('end', e.target.value) }))))),
                        React.createElement(RiskNotice, { kind: "indigo" },
                            React.createElement("strong", null, "Escopo isolado."),
                            " Cada confer\u00EAncia pertence a uma empresa e estabelecimento. N\u00E3o misturamos matriz e filiais, ainda que possuam o mesmo plano de contas."),
                        React.createElement("div", { className: "flex justify-end" },
                            React.createElement("button", { className: primary, onClick: () => nextStep(1) },
                                "Continuar para importa\u00E7\u00E3o ",
                                React.createElement(Icon, { name: "arrowRight", size: 16 })))),
                    step === 1 && React.createElement("div", { className: "space-y-5" },
                        React.createElement(SectionHeading, { eyebrow: "Etapa 02", title: "Importe suas fontes", description: "Escolha relat\u00F3rios CSV/XLSX ou PDFs nativos do Dom\u00EDnio; a aplica\u00E7\u00E3o n\u00E3o mistura modos de an\u00E1lise." }),
                        React.createElement("div", { className: "flex flex-wrap gap-2 border-b border-slate-200 pb-3" },
                            React.createElement("button", { onClick: () => setPdfMode('table'), className: `${pdfMode === 'table' ? 'bg-indigo-600 text-white' : 'bg-slate-100 text-slate-700'} text-xs font-semibold px-4 py-2.5 rounded-xl transition-colors` }, "CSV / XLSX"),
                            React.createElement("button", { onClick: () => setPdfMode('pdf'), className: `${pdfMode === 'pdf' ? 'bg-indigo-600 text-white' : 'bg-slate-100 text-slate-700'} text-xs font-semibold px-4 py-2.5 rounded-xl transition-colors` }, "PDF nativo do Dom\u00EDnio")),
                        pdfMode === 'pdf' ? React.createElement(DominioPdfPanel, { csrf: csrf, onResult: raw => { setMode('uploaded'); setResult(formatBackend(raw)); setScope({ name: 'Grãos da Terra Ltda', empresa: '743', estabelecimento: 'CONSOLIDADO · escopo atestado', start: raw.manifest.periodo_fiscal.inicio, end: raw.manifest.periodo_fiscal.fim }); setStep(3); setRoute('conciliação'); setToast('Conferência total do período realizada; escopo consolidado confirmado pelo operador.'); } }) : React.createElement(React.Fragment, null,
                            React.createElement("div", { className: "grid lg:grid-cols-2 gap-5" },
                                React.createElement(SourceCard, { kind: "fiscal", data: sourceShown.fiscal, onFile: loadFile, onMap: mapFile, onOptions: changeSourceOptions, onRemove: removeFile, error: uploadError.fiscal, downloadDemo: () => saveFile('fiscal_exemplo.csv', 'text/csv;charset=utf-8', DEMO_FISCAL) }),
                                React.createElement(SourceCard, { kind: "contabil", data: sourceShown.contabil, onFile: loadFile, onMap: mapFile, onOptions: changeSourceOptions, onRemove: removeFile, error: uploadError.contabil, downloadDemo: () => saveFile('contabil_exemplo.csv', 'text/csv;charset=utf-8', DEMO_CONTABIL) })),
                            React.createElement("div", { className: "flex justify-between gap-3" },
                                React.createElement("button", { className: ghost, onClick: () => nextStep(0) }, "Voltar"),
                                React.createElement("button", { className: primary, onClick: () => nextStep(2) },
                                    "Conferir mapeamentos ",
                                    React.createElement(Icon, { name: "arrowRight", size: 16 })))),
                        React.createElement(DominioGuide, null)),
                    step === 2 && React.createElement("div", { className: "grid xl:grid-cols-[minmax(0,1fr)_350px] gap-5" },
                        React.createElement("div", { className: `${panel} p-6 sm:p-8` },
                            React.createElement(SectionHeading, { eyebrow: "Etapa 03", title: "Verifica\u00E7\u00E3o antes da execu\u00E7\u00E3o", description: "Valide correspond\u00EAncias, conven\u00E7\u00F5es de sinal e as fontes para esta compet\u00EAncia." }),
                            React.createElement("div", { className: "mt-7" },
                                React.createElement("div", { className: "flex justify-between items-center mb-3" },
                                    React.createElement("h3", { className: "text-[13px] font-semibold text-slate-800" }, "Regras expl\u00EDcitas"),
                                    React.createElement("button", { className: "text-xs font-semibold text-indigo-600 hover:text-indigo-800", onClick: () => setRoute('parâmetros') },
                                        "Editar regras ",
                                        React.createElement(Icon, { name: "arrowUpRight", size: 12, className: "inline" }))),
                                React.createElement("div", { className: "overflow-auto border border-slate-200 rounded-xl" },
                                    React.createElement("table", { className: "w-full text-xs min-w-[580px]" },
                                        React.createElement("thead", { className: "bg-slate-50 text-slate-500" },
                                            React.createElement("tr", null,
                                                React.createElement("th", { className: "text-left px-4 py-3" }, "Categoria"),
                                                React.createElement("th", { className: "text-left px-4 py-3" }, "Fiscal"),
                                                React.createElement("th", { className: "text-left px-4 py-3" }, "Cont\u00E1bil"),
                                                React.createElement("th", { className: "text-center px-4 py-3" }, "Sinal fiscal"),
                                                React.createElement("th", { className: "text-center px-4 py-3" }, "Sinal cont\u00E1bil"))),
                                        React.createElement("tbody", null, mappings.map(m => React.createElement("tr", { className: "border-t border-slate-100", key: m.id },
                                            React.createElement("td", { className: "px-4 py-3 font-semibold text-slate-800" }, m.name || 'Regra sem nome'),
                                            React.createElement("td", { className: "px-4 py-3 tabular-nums" }, m.fiscal || '—'),
                                            React.createElement("td", { className: "px-4 py-3 tabular-nums" }, m.contabil || '—'),
                                            React.createElement("td", { className: "px-4 py-3 text-center tabular-nums" }, m.fsign === '1' ? '+' : '−'),
                                            React.createElement("td", { className: "px-4 py-3 text-center tabular-nums" }, m.csign === '1' ? '+' : '−'))))))),
                            React.createElement("label", { className: "mt-6 flex items-start gap-3 p-4 border border-indigo-100 bg-indigo-50/60 rounded-xl cursor-pointer" },
                                React.createElement("input", { "aria-label": "Confirmar escopo e regras", type: "checkbox", className: "mt-1 h-4 w-4 accent-indigo-600", checked: confirmed, onChange: e => setConfirmed(e.target.checked) }),
                                React.createElement("span", { className: "text-[12px] text-slate-700 leading-6" },
                                    "Revisei o escopo, os c\u00F3digos e os sinais das duas fontes. Autorizo ",
                                    React.createElement("strong", null, "somente a compara\u00E7\u00E3o"),
                                    ", sem gerar ou gravar lan\u00E7amentos cont\u00E1beis.")),
                            error && React.createElement(RiskNotice, { kind: "danger" }, error),
                            React.createElement("div", { className: "flex flex-wrap gap-3 justify-between mt-6" },
                                React.createElement("button", { className: ghost, onClick: () => nextStep(1) }, "Voltar \u00E0s fontes"),
                                React.createElement("button", { className: primary, onClick: process, disabled: !confirmed || !ready },
                                    React.createElement(Icon, { name: "checkCircle", size: 17 }),
                                    " ",
                                    busy ? 'Processando…' : 'Executar conferência'))),
                        React.createElement("div", { className: "space-y-4" },
                            React.createElement("div", { className: `${panel} p-5` },
                                React.createElement("h3", { className: "font-semibold text-[13px] mb-5" }, "Checklist de prontid\u00E3o"),
                                [['Escopo declarado', Boolean(scope.empresa && scope.estabelecimento && scope.start && scope.end)], ['Fonte fiscal disponível', Boolean(sourceShown.fiscal)], ['Fonte contábil disponível', Boolean(sourceShown.contabil)], ['Regras cadastradas', mappings.length > 0 && mappings.every(m => m.name.trim() && m.fiscal.trim() && m.contabil.trim())], ['Revisão autorizada', confirmed]].map(([label, ok]) => React.createElement("div", { key: label, className: "flex justify-between items-center py-3 border-t border-slate-100 first:border-0" },
                                    React.createElement("span", { className: "text-[12px] text-slate-600" }, label),
                                    React.createElement("span", { className: `w-5 h-5 rounded-full flex items-center justify-center ${ok ? 'text-emerald-600 bg-emerald-50' : 'text-amber-600 bg-amber-50'}` },
                                        React.createElement(Icon, { name: ok ? 'check' : 'clock', size: 12 }))))),
                            mode === 'demo' ? React.createElement(RiskNotice, { kind: "warning" }, "Demonstra\u00E7\u00E3o fict\u00EDcia ativa. Estes registros n\u00E3o pertencem a clientes reais.") : React.createElement(RiskNotice, { kind: "indigo" }, "A compara\u00E7\u00E3o exige duas fontes reais, mapeamentos expl\u00EDcitos e confirma\u00E7\u00E3o do respons\u00E1vel."))),
                    step === 3 && React.createElement("div", { className: "space-y-5" }, viewResult ? React.createElement(React.Fragment, null,
                        React.createElement("div", { className: "flex gap-3 items-start justify-between flex-wrap" },
                            React.createElement(SectionHeading, { eyebrow: "Etapa 04", title: "Resultado da confer\u00EAncia", description: "Revise as exce\u00E7\u00F5es e exporte o resumo com a origem de cada diferen\u00E7a." }),
                            React.createElement("div", { className: "flex gap-2" },
                                React.createElement("button", { className: ghost, onClick: exportActive },
                                    React.createElement(Icon, { name: "download", size: 16 }),
                                    " Pacote ZIP"),
                                React.createElement("button", { className: primary, onClick: btnExport },
                                    React.createElement(Icon, { name: "shield", size: 16 }),
                                    " Evid\u00EAncias ZIP"))),
                        React.createElement("div", { className: "grid sm:grid-cols-3 gap-4" },
                            React.createElement(Kpi, { icon: "checkCircle", tone: "emerald", label: "Conciliados", value: String(viewResult.conciliados), helper: "Itens exatamente correspondentes" }),
                            React.createElement(Kpi, { icon: "alert", tone: "rose", label: "Exce\u00E7\u00F5es", value: String(viewResult.divergentes + viewResult.ausentes), helper: "Precisam de revis\u00E3o cont\u00E1bil" }),
                            React.createElement(Kpi, { icon: "compare", label: "Diferen\u00E7a absoluta", value: fmtMoney(viewResult.totalGap), helper: "Soma dos desvios encontrados" })),
                        viewResult.mode === 'dominio_pdf_total' && React.createElement(RiskNotice, { kind: "warning" },
                            React.createElement("strong", null, "Resultado por per\u00EDodo total:"),
                            " ",
                            viewResult.period_label,
                            ". O fiscal n\u00E3o possui abertura mensal. A equival\u00EAncia entre escopos foi declarada pelo operador, n\u00E3o comprovada automaticamente pelo sistema. N\u00E3o confunda este resultado com concilia\u00E7\u00E3o mensal ou documental."),
                        viewResult.duplicates.length > 0 && React.createElement(RiskNotice, { kind: "warning" },
                            "Poss\u00EDveis duplicidades: ",
                            viewResult.duplicates.join(' ')),
                        viewResult.ignored_count > 0 && React.createElement(RiskNotice, { kind: "warning" },
                            viewResult.ignored_count,
                            " linha(s) n\u00E3o utilizadas nas regras. Verifique ",
                            viewResult.mode === 'dominio_pdf_total' ? '05_fora_regras_fiscal.csv' : '04_fora_escopo.csv',
                            " no ZIP antes de concluir a confer\u00EAncia."),
                        viewResult.warnings.some(w => w.tipo !== 'POSSÍVEL_REPETIÇÃO' && w.tipo !== 'FORA_ESCOPO') && React.createElement(RiskNotice, { kind: "warning" },
                            "H\u00E1 alertas adicionais no relat\u00F3rio. ",
                            viewResult.mode === 'dominio_pdf_total' ? 'Consulte 03_manifesto_pdf_dominio.json no ZIP.' : 'Revise o arquivo 05_alertas.csv no pacote ZIP.'),
                        React.createElement(ReconcileTable, { rows: viewResult.rows, periods: viewResult.periods, query: search, statusFilter: statusFilter, setStatusFilter: setStatusFilter, periodFilter: periodFilter, setPeriodFilter: setPeriodFilter, onExport: exportActive, aggregate: viewResult.mode === 'dominio_pdf_total' }),
                        React.createElement(RiskNotice, null,
                            "Diferen\u00E7as s\u00E3o apresentadas em termos de ",
                            React.createElement("strong", null, "fiscal menos cont\u00E1bil"),
                            ", conforme os sinais mapeados. Uma diverg\u00EAncia n\u00E3o implica lan\u00E7amento autom\u00E1tico ou corre\u00E7\u00E3o sugerida.")) : React.createElement("div", { className: panel },
                        React.createElement(EmptyState, { icon: "compare", title: "Resultado ainda n\u00E3o gerado", description: "Volte \u00E0 etapa de valida\u00E7\u00E3o para confirmar os mapeamentos e executar a confer\u00EAncia.", button: React.createElement("button", { className: primary, onClick: () => nextStep(2) },
                                "Ir para valida\u00E7\u00E3o ",
                                React.createElement(Icon, { name: "arrowRight", size: 15 })) })))),
                route === 'arquivos' && React.createElement("div", { className: "space-y-6" },
                    React.createElement(SectionHeading, { eyebrow: "Centro documental", title: "Arquivos e fontes", description: "Controle as duas entradas e revise o mapeamento das colunas antes de processar.", right: React.createElement("button", { className: ghost, onClick: () => { setRoute('conciliação'); setStep(1); } },
                            "Abrir etapa de importa\u00E7\u00E3o ",
                            React.createElement(Icon, { name: "arrowUpRight", size: 15 })) }),
                    React.createElement("div", { className: "grid lg:grid-cols-2 gap-5" },
                        React.createElement(SourceCard, { kind: "fiscal", data: sourceShown.fiscal, onFile: loadFile, onMap: mapFile, onOptions: changeSourceOptions, onRemove: removeFile, error: uploadError.fiscal, downloadDemo: () => saveFile('fiscal_exemplo.csv', 'text/csv;charset=utf-8', DEMO_FISCAL) }),
                        React.createElement(SourceCard, { kind: "contabil", data: sourceShown.contabil, onFile: loadFile, onMap: mapFile, onOptions: changeSourceOptions, onRemove: removeFile, error: uploadError.contabil, downloadDemo: () => saveFile('contabil_exemplo.csv', 'text/csv;charset=utf-8', DEMO_CONTABIL) })),
                    React.createElement(DominioGuide, null),
                    React.createElement("button", { className: ghost, onClick: () => { setPdfMode('pdf'); setRoute('conciliação'); setStep(1); } },
                        React.createElement(Icon, { name: "files", size: 15 }),
                        " Importar PDFs nativos do Dom\u00EDnio ",
                        React.createElement(Icon, { name: "arrowRight", size: 15 })),
                    React.createElement(RiskNotice, { kind: "indigo" },
                        React.createElement("strong", null, "Privacidade:"),
                        " os arquivos s\u00E3o enviados somente ao Python local e n\u00E3o ficam arquivados. Uploads maiores podem usar arquivos tempor\u00E1rios apagados ao final do processamento. React e Tailwind s\u00E3o servidos localmente. Esta edi\u00E7\u00E3o n\u00E3o possui login multiusu\u00E1rio e n\u00E3o deve ser exposta na rede."),
                    React.createElement("div", { className: "flex justify-end" },
                        React.createElement("button", { className: primary, onClick: () => nextStep(2) },
                            "Revisar e executar ",
                            React.createElement(Icon, { name: "arrowRight", size: 16 })))),
                route === 'evidências' && React.createElement("div", { className: "space-y-6" },
                    React.createElement(SectionHeading, { eyebrow: "Rastreabilidade", title: "Evid\u00EAncias da confer\u00EAncia", description: "Exporte resultados documentados, sem alterar a escritura\u00E7\u00E3o original." }),
                    viewResult ? React.createElement(React.Fragment, null,
                        React.createElement("div", { className: "grid sm:grid-cols-2 gap-5" },
                            React.createElement("div", { className: `${panel} p-6` },
                                React.createElement("span", { className: "w-11 h-11 bg-indigo-50 text-indigo-600 rounded-xl flex items-center justify-center" },
                                    React.createElement(Icon, { name: "files", size: 20 })),
                                React.createElement("h3", { className: "mt-4 font-semibold text-slate-900" }, "Pacote de resultados"),
                                React.createElement("p", { className: "mt-2 text-sm leading-6 text-slate-500" }, "Diferen\u00E7as por compet\u00EAncia, categoria e contas, com status e documentos relacionados. CSV protegido contra f\u00F3rmulas, com outros arquivos de evid\u00EAncia no ZIP."),
                                React.createElement("button", { className: `${ghost} mt-5 w-full`, onClick: exportActive },
                                    React.createElement(Icon, { name: "download", size: 16 }),
                                    " Baixar pacote ZIP")),
                            React.createElement("div", { className: `${panel} p-6` },
                                React.createElement("span", { className: "w-11 h-11 bg-emerald-50 text-emerald-700 rounded-xl flex items-center justify-center" },
                                    React.createElement(Icon, { name: "shield", size: 20 })),
                                React.createElement("h3", { className: "mt-4 font-semibold text-slate-900" }, "Evid\u00EAncias completas"),
                                React.createElement("p", { className: "mt-2 text-sm leading-6 text-slate-500" }, "Escopo, regras e sinais aplicados, fontes, hor\u00E1rios, registros e diferen\u00E7as identificadas, com hashes dos arquivos e trilha detalhada no ZIP."),
                                React.createElement("button", { className: `${ghost} mt-5 w-full`, onClick: btnExport },
                                    React.createElement(Icon, { name: "download", size: 16 }),
                                    " Baixar pacote ZIP"))),
                        React.createElement("div", { className: `${panel} p-6` },
                            React.createElement("h3", { className: "text-sm font-semibold text-slate-900" }, "Resumo da execu\u00E7\u00E3o"),
                            React.createElement("div", { className: "grid sm:grid-cols-2 gap-4 mt-5 text-sm" }, [['Empresa', scope.name], ['Estabelecimento', scope.estabelecimento], ['Fonte fiscal', viewResult.sourceNames.fiscal], ['Fonte contábil', viewResult.sourceNames.contabil], ['Registros lidos', String(viewResult.records)], ['Última apuração', dateBR(viewResult.when)]].map(([k, v]) => React.createElement("div", { className: "flex justify-between gap-2 border-b border-slate-100 py-2", key: k },
                                React.createElement("span", { className: "text-slate-500 text-xs" }, k),
                                React.createElement("span", { className: "font-semibold text-slate-800 text-xs text-right break-all" }, v))))),
                        React.createElement(RiskNotice, { kind: "warning" }, "O pacote ZIP \u00E9 gerado pelo motor Python com hashes SHA-256 das fontes, trilha por linha e manifesto. N\u00E3o constitui escritura\u00E7\u00E3o ou auditoria independente.")) : React.createElement("div", { className: panel },
                        React.createElement(EmptyState, { icon: "shield", title: "Sem evid\u00EAncias para exportar", description: "Execute primeiro a confer\u00EAncia com os arquivos de origem.", button: React.createElement("button", { className: primary, onClick: () => nextStep(1) },
                                "Importar arquivos ",
                                React.createElement(Icon, { name: "arrowRight", size: 15 })) }))),
                route === 'parâmetros' && React.createElement("div", { className: "space-y-6" },
                    React.createElement(SectionHeading, { eyebrow: "Configura\u00E7\u00E3o de regras", title: "Par\u00E2metros e correspond\u00EAncias", description: "Defina os c\u00F3digos, sinais e escopo de maneira expl\u00EDcita. Nenhuma conta \u00E9 presumida.", right: React.createElement("button", { onClick: restoreDemo, className: ghost },
                            React.createElement(Icon, { name: "spark", size: 15 }),
                            " Visualizar exemplo fict\u00EDcio") }),
                    React.createElement("div", { className: `${panel} p-6 sm:p-8` },
                        React.createElement("h3", { className: "font-semibold text-slate-900 text-sm" }, "Escopo da empresa"),
                        React.createElement("div", { className: "mt-5 grid md:grid-cols-2 gap-4" },
                            React.createElement(Field, { label: "Empresa" },
                                React.createElement("input", { className: inputClass, value: scope.name, onChange: e => patchScope('name', e.target.value) })),
                            React.createElement(Field, { label: "C\u00F3digo" },
                                React.createElement("input", { className: inputClass, value: scope.empresa, onChange: e => patchScope('empresa', e.target.value) })),
                            React.createElement(Field, { label: "Estabelecimento" },
                                React.createElement("input", { className: inputClass, value: scope.estabelecimento, onChange: e => patchScope('estabelecimento', e.target.value) })),
                            React.createElement("div", { className: "grid grid-cols-2 gap-3" },
                                React.createElement(Field, { label: "De" },
                                    React.createElement("input", { type: "month", className: inputClass, value: scope.start, onChange: e => patchScope('start', e.target.value) })),
                                React.createElement(Field, { label: "At\u00E9" },
                                    React.createElement("input", { type: "month", className: inputClass, value: scope.end, onChange: e => patchScope('end', e.target.value) }))))),
                    React.createElement("div", { className: `${panel} p-6 sm:p-8` },
                        React.createElement("div", { className: "flex flex-wrap items-center gap-4 justify-between" },
                            React.createElement("div", null,
                                React.createElement("h3", { className: "font-semibold text-slate-900 text-sm" }, "Mapeamentos fiscal \u00D7 cont\u00E1bil"),
                                React.createElement("p", { className: "text-xs mt-1.5 text-slate-500" }, "Cada regra utiliza uma correspond\u00EAncia exclusiva de c\u00F3digos e sinais.")),
                            React.createElement("button", { className: ghost, onClick: addMapping },
                                React.createElement(Icon, { name: "plus", size: 15 }),
                                " Adicionar regra")),
                        React.createElement("div", { className: "mt-6 space-y-3" }, mappings.map((m, index) => React.createElement("div", { key: m.id, className: "rounded-xl border border-slate-200 p-4" },
                            React.createElement("div", { className: "flex justify-between items-center mb-4" },
                                React.createElement("span", { className: "text-[11px] uppercase tracking-wide font-bold text-slate-400" },
                                    "Regra ",
                                    String(index + 1).padStart(2, '0')),
                                React.createElement("button", { onClick: () => removeMapping(m.id), className: "text-slate-400 hover:text-rose-600", "aria-label": `Remover regra ${index + 1}` },
                                    React.createElement(Icon, { name: "x", size: 16 }))),
                            React.createElement("div", { className: "grid sm:grid-cols-2 xl:grid-cols-5 gap-3" },
                                React.createElement(Field, { label: "Categoria" },
                                    React.createElement("input", { className: inputClass, value: m.name, onChange: e => patchMapping(m.id, 'name', e.target.value), placeholder: "Ex.: Vendas" })),
                                React.createElement(Field, { label: "Acumulador fiscal" },
                                    React.createElement("input", { className: `${inputClass} tabular-nums`, value: m.fiscal, onChange: e => patchMapping(m.id, 'fiscal', e.target.value), placeholder: "C\u00F3digo fiscal" })),
                                React.createElement(Field, { label: "Conta cont\u00E1bil" },
                                    React.createElement("input", { className: `${inputClass} tabular-nums`, value: m.contabil, onChange: e => patchMapping(m.id, 'contabil', e.target.value), placeholder: "C\u00F3digo cont\u00E1bil" })),
                                React.createElement(Field, { label: "Sinal fiscal" },
                                    React.createElement("select", { className: inputClass, value: m.fsign, onChange: e => patchMapping(m.id, 'fsign', e.target.value) },
                                        React.createElement("option", { value: "1" }, "+1 (normal)"),
                                        React.createElement("option", { value: "-1" }, "\u22121 (inverter)"))),
                                React.createElement(Field, { label: "Sinal cont\u00E1bil" },
                                    React.createElement("select", { className: inputClass, value: m.csign, onChange: e => patchMapping(m.id, 'csign', e.target.value) },
                                        React.createElement("option", { value: "1" }, "+1 (normal)"),
                                        React.createElement("option", { value: "-1" }, "\u22121 (inverter)")))))))),
                    mode === 'demo' ? React.createElement(RiskNotice, { kind: "warning" },
                        "Os c\u00F3digos 5000, 1402, 408 e 417 pertencem ",
                        React.createElement("strong", null, "apenas ao exemplo DEMO001"),
                        ". N\u00E3o aplique essas regras a clientes reais.") : React.createElement(RiskNotice, { kind: "indigo" }, "Nenhuma regra foi aprovada automaticamente. Informe contas, acumuladores e sinais a partir das suas fontes e confirme antes de executar."),
                    React.createElement("div", { className: "flex justify-end" },
                        React.createElement("button", { className: primary, onClick: () => nextStep(2) },
                            "Revisar regras ",
                            React.createElement(Icon, { name: "arrowRight", size: 16 }))))),
            React.createElement("footer", { className: "px-6 sm:px-9 py-5 border-t border-slate-200/70 text-[11px] text-slate-400 flex flex-wrap gap-3 justify-between" },
                React.createElement("span", null, "\u00A9 DMF Cont\u00E1bil Hub \u00B7 React + API Python local"),
                React.createElement("span", { className: "flex items-center gap-1.5" },
                    React.createElement(Icon, { name: "lock", size: 13 }),
                    " Motor Python local \u00B7 arquivos processados em mem\u00F3ria"))),
        toast && React.createElement("div", { role: "status", className: "fixed z-50 bottom-6 right-6 max-w-sm bg-slate-900 text-white shadow-float rounded-xl px-4 py-3 flex items-start gap-3 text-[12px] leading-5" },
            React.createElement(Icon, { name: "checkCircle", size: 17, className: "text-emerald-400 shrink-0 mt-0.5" }),
            React.createElement("span", null, toast),
            React.createElement("button", { "aria-label": "Fechar aviso", className: "text-slate-300 hover:text-white ml-2", onClick: () => setToast('') },
                React.createElement(Icon, { name: "x", size: 15 }))),
        help && React.createElement("div", { className: "fixed inset-0 z-50 flex items-center justify-center bg-slate-950/50 p-4", onClick: () => setHelp(false) },
            React.createElement("div", { onClick: e => e.stopPropagation(), role: "dialog", "aria-modal": "true", "aria-label": "Sobre o prot\u00F3tipo e seguran\u00E7a", className: "bg-white rounded-2xl shadow-float max-w-lg w-full p-7" },
                React.createElement("div", { className: "flex justify-between items-center" },
                    React.createElement("span", { className: "w-11 h-11 rounded-xl bg-indigo-50 text-indigo-600 flex items-center justify-center" },
                        React.createElement(Icon, { name: "shield", size: 22 })),
                    React.createElement("button", { onClick: () => setHelp(false), "aria-label": "Fechar", className: "text-slate-400 hover:text-slate-800" },
                        React.createElement(Icon, { name: "x" }))),
                React.createElement("h2", { className: "mt-5 text-xl font-bold text-slate-900" }, "Sobre este ambiente"),
                React.createElement("p", { className: "mt-2 text-sm leading-6 text-slate-600" }, "Esta interface React est\u00E1 integrada ao motor cont\u00E1bil Python. Os valores monet\u00E1rios s\u00E3o processados no servidor local usando Decimal. A demonstra\u00E7\u00E3o usa apenas dados fict\u00EDcios DEMO001."),
                React.createElement("div", { className: "mt-5 space-y-3 text-xs text-slate-600" },
                    React.createElement("p", null,
                        React.createElement("strong", null, "N\u00E3o \u00E9 um ERP:"),
                        " n\u00E3o grava lan\u00E7amentos nem se integra a sistemas externos."),
                    React.createElement("p", null,
                        React.createElement("strong", null, "Seguran\u00E7a:"),
                        " arquivos s\u00E3o enviados somente \u00E0 API Python local em 127.0.0.1, e React/Tailwind s\u00E3o servidos localmente. N\u00E3o publique na rede sem autentica\u00E7\u00E3o e an\u00E1lise de seguran\u00E7a."),
                    React.createElement("p", null,
                        React.createElement("strong", null, "Formato:"),
                        " CSV e XLSX estruturados continuam suportados. Para PDFs nativos do Dom\u00EDnio, h\u00E1 leitor espec\u00EDfico para Resumo por Acumulador e Comparativo de Movimento, com confer\u00EAncia do total do per\u00EDodo e confirma\u00E7\u00E3o obrigat\u00F3ria de escopo.")),
                React.createElement("button", { className: `${primary} mt-7 w-full`, onClick: () => setHelp(false) }, "Entendi"))));
}
ReactDOM.createRoot(document.getElementById('root')).render(React.createElement(App, null));
