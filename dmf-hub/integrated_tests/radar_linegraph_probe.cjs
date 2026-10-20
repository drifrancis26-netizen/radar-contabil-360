// Sonda para o teste test_radar_linegraph_visual.py: extrai a função lineGraph
// de radar_elite.js, executa-a com stubs e imprime um JSON com as verificações.
// Uso: node radar_linegraph_probe.cjs <caminho/para/radar_elite.js>
const fs = require('fs');
const src = fs.readFileSync(process.argv[2], 'utf8');

function extract(name) {
  const start = src.indexOf('function ' + name + '(');
  if (start < 0) return null;
  let i = src.indexOf('(', start), pd = 0;
  for (; i < src.length; i++) { const c = src[i]; if (c === '(') pd++; else if (c === ')') { pd--; if (!pd) { i++; break; } } }
  i = src.indexOf('{', i);
  let depth = 0, inStr = null, tpl = 0;
  for (; i < src.length; i++) {
    const c = src[i], p = src[i - 1];
    if (inStr) { if (c === inStr && p !== '\\') inStr = null; continue; }
    if (tpl) { if (c === '`' && p !== '\\') tpl--; continue; }
    if (c === '"' || c === "'") { inStr = c; continue; }
    if (c === '`') { tpl++; continue; }
    if (c === '{') depth++; else if (c === '}') { depth--; if (!depth) return src.slice(start, i + 1); }
  }
  return null;
}

const clean = v => String(v == null ? '' : v).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const number = v => { const n = typeof v === 'number' ? v : parseFloat(String(v).replace(/\./g, '').replace(',', '.')); return Number.isFinite(n) ? n : null; };
const cash = v => 'R$ ' + Number(v).toLocaleString('pt-BR', { minimumFractionDigits: 2 });
function noData(text) { return '<div class="elite-empty">' + clean(text) + '</div>'; }

const body = extract('lineGraph');
if (!body) { console.error('lineGraph não encontrada'); process.exit(2); }
const lineGraph = eval('(' + body.replace(/^function lineGraph/, 'function') + ')');

const vazio = lineGraph([], []);
const varios = lineGraph(['2026-01', '2026-02', '2026-03', '2026-04'], ['1000,00', '2500,00', '1800,00', '4200,00']);
const a = lineGraph(['x'], ['1,00']), b = lineGraph(['x'], ['1,00']);
const ys = [...varios.matchAll(/cy="([\d.]+)" r="(?:5\.5|4)"/g)].map(m => parseFloat(m[1]));

process.stdout.write(JSON.stringify({
  vazio_sem_svg: !vazio.includes('<svg'),
  role: varios.includes('role="img"'),
  aria: varios.includes('aria-label='),
  pts_nav: (varios.match(/tabindex="0"/g) || []).length,
  titles: (varios.match(/<title>/g) || []).length,
  gradiente: varios.includes('linearGradient'),
  uids_distintos: (a.match(/id="(rg\w+)a"/)[1] !== b.match(/id="(rg\w+)a"/)[1]),
  menor_y: Math.min(...ys),
}));
