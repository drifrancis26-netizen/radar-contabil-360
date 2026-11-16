/* Dados exclusivamente sintéticos. Executar com node --test. */
const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs'), path = require('node:path');
const source = fs.readFileSync(path.resolve(__dirname, '../../assets/controladoria_evolucao.js'), 'utf8');
const browserModule = { exports: {} };
new Function('module', 'exports', source)(browserModule, browserModule.exports);
const E = browserModule.exports;
function fixture() {
  return { de:'2026-08', ate:'2026-10', base:{
    contas:{'510':{a:1,c:'4.1.1',n:'Serviços médicos'},'408':{a:1,c:'3.1.1',n:'Receitas'},
      '550':{a:1,c:'1.1.1',n:'Banco'},'400':{a:0,c:'4.1',n:'Grupo sintético'}},
    balancetes:{'2026-08':{nome:'Exemplo agosto',inicio:'2026-08-01',fim:'2026-08-31'},
      '2026-10':{nome:'Exemplo outubro',inicio:'2026-10-01',fim:'2026-10-31'}}, razao:{arquivos:[]}},
    mov:{'2026-08':{'510':[0,10000,0,10000],'408':[0,0,20000,-20000],'550':[0,50000,0,50000]},
      '2026-10':{'510':[10000,15000,0,25000],'408':[-20000,0,30000,-50000],'550':[50000,0,2000,48000]}}};
}
const byCode=(m,c)=>m.rows.find(r=>r.code===c);
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const ui=c=>E.create({context:()=>c,esc,money:v=>(v/100).toFixed(2),curto:v=>(v/100).toFixed(2),
  nomeMes:s=>s,baixar:()=>{},detail:()=>{}});
test('calendário atravessa ano e inclui lacunas',()=>{
  assert.deepEqual(E.months('2026-12','2027-02'),['2026-12','2027-01','2027-02']);
  assert.deepEqual(E.months('2026-13','2026-14'),[]);
});
test('mês ausente não vira zero nem comparação com mês mais antigo',()=>{
  const m=E.model(fixture(),{});
  assert.deepEqual(byCode(m,'510').values,[10000,null,15000]);
  assert.equal(m.previous,'2026-09'); assert.equal(byCode(m,'510').change.state,'missing');
});
test('receita normaliza movimento sem alterar saldo credor',()=>{
  const c=fixture();
  assert.equal(byCode(E.model(c,{}),'408').current,30000);
  assert.equal(byCode(E.model(c,{metric:'saldo'}),'408').current,-50000);
});
test('sintéticas não duplicam os valores das analíticas',()=>{
  const m=E.model(fixture(),{group:''});
  assert.equal(m.rows.length,3); assert.equal(m.rows.some(r=>r.code==='400'),false);
});
test('zero impresso preservado e base zero sem percentual infinito',()=>{
  const c=fixture();c.mov['2026-09']={'510':[10000,0,0,10000]};
  const r=byCode(E.model(c,{}),'510');
  assert.equal(r.values[1],0);assert.equal(r.change.delta,15000);
  assert.equal(r.change.pct,null);assert.equal(r.change.state,'zero');
  assert.deepEqual(E.change(0,0),{delta:0,pct:0,state:'same'});
});
test('troca de sinal tem indicação própria',()=>{
  assert.deepEqual(E.change(-1000,1000),{delta:-2000,pct:null,state:'reversal'});
});
test('percentual assinado usa módulo da base anterior',()=>{
  assert.deepEqual(E.change(8000,10000),{delta:-2000,pct:-20,state:'change'});
  assert.deepEqual(E.change(-8000,-10000),{delta:2000,pct:20,state:'change'});
});
test('Razão não fabrica saldo final',()=>{
  const c=fixture();delete c.base.balancetes['2026-10'];
  assert.equal(byCode(E.model(c,{metric:'saldo'}),'510').current,null);
  assert.equal(byCode(E.model(c,{}),'510').current,15000);
});
test('saldo final é fotografia mensal, não soma de movimentos',()=>{
  const r=byCode(E.model(fixture(),{metric:'saldo'}),'510');
  assert.equal(r.current,25000);assert.deepEqual(r.values,[10000,null,25000]);
});
test('filtro CC sem cobertura no mês não fabrica zero para resultado',()=>{
  const c=fixture();c.cc={modo:'so',centros:['70']};c.base.cc={meses:['2026-08']};
  c.mov['2026-10']['510']=[null,0,0,null];
  assert.equal(byCode(E.model(c,{}),'510').current,null);
});
test('patrimonial permanece consolidado no filtro de CC',()=>{
  const c=fixture();c.cc={modo:'so',centros:['70']};c.base.cc={meses:['2026-08']};
  assert.equal(byCode(E.model(c,{metric:'saldo',group:'1'}),'550').current,48000);
});
test('busca aceita acentos e respeita intervalo',()=>{
  const c=fixture();c.de='2026-10';
  const m=E.model(c,{query:'servicos medicos'});
  assert.equal(m.rows.length,1);assert.deepEqual(m.months,['2026-10']);
});
test('modelo não altera fatos ou filtros recebidos',()=>{
  const c=fixture(),before=JSON.stringify(c);E.model(c,{metric:'saldo'});assert.equal(JSON.stringify(c),before);
});
test('centavos fora do inteiro seguro são rejeitados',()=>{
  const c=fixture();c.mov['2026-10']['510']=[0,Number.MAX_SAFE_INTEGER,-1,0];
  assert.throws(()=>E.model(c,{}),/precisão/);
});
test('SVG mantém descontinuidade nos meses ausentes e zero no eixo',()=>{
  const s=E.chart([100,null,-100],['2026-08','2026-09','2026-10'],String,String,'2026-10',esc);
  const d=s.match(/<path class="ce-line" d="([^"]*)"/)[1];
  assert.equal((d.match(/M /g)||[]).length,2);assert.equal(d.includes(' L '),false);
  assert.ok(s.includes('ce-zero'));assert.ok(!/NaN|Infinity/.test(s));
});
test('nomes de conta são escapados no HTML',()=>{
  const c=fixture();c.base.contas['510'].n='<script>alert(1)</script>';
  const html=ui(c).render();
  assert.equal(html.includes('<script>alert'),false);assert.ok(html.includes('&lt;script&gt;'));
});
test('CSV mantém centavos, lacunas e proteção contra fórmula no nome',()=>{
  const c=fixture();c.base.contas['510'].n='=HYPERLINK("x")';
  const rows=E.csvRows(E.model(c,{}),String);
  const r=rows.find(r=>r[0]==='510');
  assert.equal(r[2],"'=HYPERLINK(\"x\")");assert.deepEqual(r.slice(3,6),['100,00','','150,00']);
});
test('recorte vazio exibe estado útil e conserva controles',()=>{
  const app=ui(fixture());app.state.query='inexistente';const html=app.render();
  assert.ok(html.includes('Nenhuma conta com valores'));assert.ok(html.includes('data-ev-query'));
  assert.equal(/NaN|undefined|Infinity/.test(html),false);
});
