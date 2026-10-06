import { readFileSync } from 'node:fs';
import * as XLSX from 'xlsx';
import { describe, expect, it } from 'vitest';
import { parseReport, parsePeriod } from '../src/core/parser/report.js';
import { reconcile } from '../src/core/reconciliation/reconcile.js';
import { analyzeNature } from '../src/core/accounting/accounts.js';
import { buildDashboard } from '../src/core/analytics/dashboard.js';
import { createLocalStore, reviewKey, compareClosing, previousClosing } from '../src/storage/local.js';
import { buildExportWorkbook } from '../src/export/workbook.js';
import { renderProShell } from '../src/ui/pro-shell.js';
import { topBalanceConfig } from '../src/ui/pro-charts.js';

const report=(name,kind)=>parseReport(readFileSync(new URL(`../fixtures/${name}.csv`,import.meta.url),'utf8'),{kind,filename:`${name}.csv`});
const b=()=>report('balancete','balance'),m=()=>report('comparativo','movement');
const memory=()=>{const map=new Map();return {getItem:k=>map.get(k)??null,setItem:(k,v)=>map.set(k,v),removeItem:k=>map.delete(k)}};
const model=(options={})=>buildDashboard(b(),m(),{company:'Empresa Sintética',...options});

describe('contratos de entrada observados na produção',()=>{
 it('preserva empresa, CNPJ, período e código reduzido além da classificação',()=>{
  const csv='Empresa:;Empresa Sintética\nC.N.P.J.:;00.000.000/0001-00\nPeríodo:;01/01/2026 a 31/01/2026\nCódigo;Classificação;Descrição;Saldo anterior;Débitos;Créditos;Saldo atual\n10;1;ATIVO;100,00 D;10,00;0,00;110,00 D\n11;1.1;Caixa;100,00 D;10,00;0,00;110,00 D';
  const r=parseReport(csv,{kind:'balance',filename:'b.csv'});
  expect(r.meta).toMatchObject({company:'Empresa Sintética',cnpj:'00.000.000/0001-00',period:'01/01/2026 a 31/01/2026'});
  expect(r.period).toBe('2026-01');expect(r.accounts[1].raw.code).toBe('11');
 });
 it('aceita cabeçalho mensal Excel real e rótulo com ano curto',()=>{
  const wb=XLSX.utils.book_new();const ws=XLSX.utils.aoa_to_sheet([['Empresa:','Empresa Sintética'],['Código','Classificação','Descrição',new Date(Date.UTC(2026,0,1)),new Date(Date.UTC(2026,1,1))],['11','1.1','Caixa',100,200]]);
  ws.D2.z=ws.E2.z='mmm/yy';XLSX.utils.book_append_sheet(wb,ws,'Movimento');
  const r=parseReport(XLSX.write(wb,{type:'array',bookType:'xlsx'}),{kind:'movement',filename:'m.xlsx'});
  expect(r.periods).toEqual(['2026-01','2026-02']);expect(parsePeriod('jan/26')).toBe('2026-01');
 });
 it('concilia exatamente o intervalo declarado, sem somar meses de fora',()=>{
  const csv='Período:;01/01/2026 a 28/02/2026\nConta;Descrição;Grupo;Saldo anterior;Débitos;Créditos;Saldo final\n1.1;Caixa;Ativo;100,00 D;300,00;0,00;400,00 D';
  const balance=parseReport(csv,{kind:'balance',filename:'b.csv'});
  const movement=parseReport('Conta;Descrição;Grupo;12/2025;01/2026;02/2026\n1.1;Caixa;Ativo;900,00;100,00;200,00',{kind:'movement',filename:'m.csv'});
  expect(reconcile(balance,movement)[0]).toMatchObject({variation:30000,movement:30000,difference:0,status:'matched'});
  movement.accounts[0].movements['2026-01']=undefined;expect(reconcile(balance,movement)[0].status).toBe('review');
 });
 it('intervalo parcial ou contraditório exige revisão, sem conciliar mês completo',()=>{
  const csv='Período:;15/01/2026 a 31/01/2026\nConta;Descrição;Grupo;Saldo anterior;Saldo final\n1.1;Caixa;Ativo;100,00 D;1.100,00 D';
  expect(reconcile(parseReport(csv,{kind:'balance',filename:'b.csv'}),m()).find(x=>x.code==='1.1').status).toBe('review');
 });
 it.each(['Exaustão acumulada','Provisão para perdas','(-) Deduções de vendas'])('reconhece a redutora explícita %s',name=>{
  expect(analyzeNature({kind:'balance',name,group:'asset',signKnown:true,final:-100}).status).toBe('exception');
 });
});

describe('dashboard ligado aos módulos da Fase 1',()=>{
 it('normaliza D/C e não segue maioria de grupo para natureza',()=>{
  expect(model().accounts.find(a=>a.code==='1.2').nature.status).toBe('inverted');
  const balance=b();for(const a of balance.accounts.filter(a=>a.group==='asset'&&a.final!==0))a.final=-Math.abs(a.final);
  expect(buildDashboard(balance,m()).accounts.find(a=>a.code==='1.1').nature.status).toBe('inverted');
 });
 it('reconciliação está associada por código, inclusive no painel de conta',()=>{
  expect(model().accounts.find(a=>a.code==='1.1').reconciliation).toMatchObject({difference:0,status:'matched'});
 });
 it('resultado explícito positivo é priorizado e não soma pais e filhos',()=>{
  expect(model().monthly.find(x=>x.period==='2026-01').result).toMatchObject({value:190000,recomposed:190000,status:'matched'});
 });
 it('Comparativo isolado não inventa patrimônio, natureza, liquidez ou qualidade',()=>{
  const d=buildDashboard(null,m());expect(d.finance.ratio).toBeNull();expect(d.kpis.every(x=>x.value===null)).toBe(true);
  expect(d.scores.quality).toBeNull();expect(d.scores.overall).toBeNull();expect(d.topBalances).toEqual([]);
  expect(d.accounts.every(a=>a.nature===null)).toBe(true);
 });
 it('não pressupõe circulante a partir de 1.1/2.1 com nomes incompatíveis',()=>{
  expect(model().finance.ratio).toBeNull();
  const balance=b();balance.accounts.find(a=>a.code==='1').name='ATIVO CIRCULANTE';balance.accounts.find(a=>a.code==='2').name='PASSIVO CIRCULANTE';
  expect(buildDashboard(balance,m()).finance.ratio).toBe(2.75);
 });
 it('composição patrimonial exclui receitas/custos e usa redutoras assinadas',()=>{
  const d=model();expect(d.composition.every(x=>['asset','liability','equity'].includes(x.group))).toBe(true);
  expect(d.composition.find(x=>x.group==='asset').value).toBe(1050000);
 });
 it('exceção validada participa de natureza e pendências sem esconder divergências',()=>{
  const d=model({reviews:{[reviewKey('Empresa Sintética','1.2')]:{status:'Justificado',note:'Teste',exception:true}}});
  expect(d.accounts.find(a=>a.code==='1.2').nature.status).toBe('exception');
  expect(d.pending.some(p=>p.type==='Possível conta virada'&&p.account.code==='1.2')).toBe(false);
 });
 it('alerta diferença de resultado, sem trocar valor explicitamente informado',()=>{
  const movement=m();movement.results['2026-01'].cents=200000;const d=buildDashboard(b(),movement);
  expect(d.monthly.at(-1).result.value).toBe(200000);expect(d.pending.some(p=>p.type==='Resultado divergente')).toBe(true);
 });
});

describe('revisão e fechamento locais',()=>{
 it('chaves não colidem por pontuação nem cruzam empresas',()=>{
  expect(reviewKey('Empresa','1.1')).not.toBe(reviewKey('Empresa','11'));expect(reviewKey('Empresa A','1.1')).not.toBe(reviewKey('Empresa B','1.1'));
 });
 it('persiste status, observação e exceção; estado novo sobrevive recarga',()=>{
  const mem=memory(),s=createLocalStore(mem);s.saveReview('Empresa','1.1',{status:'Corrigir',note:'Observação',exception:true});
  expect(createLocalStore(mem).read().reviews[reviewKey('Empresa','1.1')]).toMatchObject({status:'Corrigir',note:'Observação',exception:true});
 });
 it('não muda o estado quando localStorage rejeita gravação',()=>{
  const s=createLocalStore({getItem:()=>null,setItem:()=>{throw Error('quota')},removeItem:()=>{}});
  expect(()=>s.saveReview('Empresa','1.1',{status:'Concluído',note:'',exception:false})).toThrow('Não foi possível salvar');expect(s.read().reviews).toEqual({});
 });
 it('falha de leitura é informada; não apaga histórico corrompido',()=>{
  const mem=memory();mem.setItem('r360_state_v2','{corrompido');const s=createLocalStore(mem);expect(s.read().warnings.length).toBeGreaterThan(0);expect(mem.getItem('r360_state_v2')).toBe('{corrompido');
 });
 it('guarda múltiplas competências, não compara o fechamento consigo mesmo',()=>{
  const s=createLocalStore(memory());s.saveClosing({company:'Empresa',period:'2026-01',balance:b(),movement:m()});s.saveClosing({company:'Empresa',period:'2026-02',balance:b(),movement:m()});
  expect(s.read().closings).toHaveLength(2);expect(previousClosing(s.read().closings,'Empresa','2026-02').period).toBe('2026-01');
  expect(previousClosing(s.read().closings,'Outra','2026-02')).toBeNull();
 });
 it('substitui mesma empresa/competência e permite reabrir snapshot completo',()=>{
  const s=createLocalStore(memory());const first=s.saveClosing({company:'Empresa',period:'2026-01',balance:b(),movement:m()});s.saveClosing({company:'Empresa',period:'2026-01',balance:b(),movement:m()});
  expect(s.read().closings).toHaveLength(1);expect(first.snapshot.balance.accounts).toHaveLength(11);expect(first.snapshot.movement.results['2026-01'].cents).toBe(190000);
 });
 it('comparação distingue contas novas/removidas e preserva um centavo',()=>{
  const balance=b();const previous={period:'2025-12',rows:[{code:'1.1',final:1099999,name:'Caixa'},{code:'9',final:100,name:'Removida'}]};
  const c=compareClosing(balance,previous);expect(c.changed.find(a=>a.code==='1.1').difference).toBe(1);expect(c.removed.map(a=>a.code)).toContain('9');expect(c.added.length).toBeGreaterThan(0);
 });
 it('aceita registros legados sem apagar chaves antigas',()=>{
  const mem=memory();mem.setItem('r360_closings_visual',JSON.stringify([{company:'Empresa',period:'01/2026',at:1,rows:[{k:'11',f:100,d:'Caixa'}]}]));
  const s=createLocalStore(mem);expect(s.read().closings[0]).toMatchObject({company:'Empresa',period:'2026-01',legacy:true});expect(mem.getItem('r360_closings_visual')).not.toBeNull();
 });
});

describe('paridade visual, gráfico e exportação',()=>{
 it('preserva sete menus e todos os controles principais do HTML publicado',()=>{
  const html=renderProShell();const original=readFileSync(new URL('../docs/reference/production-2026-10-06/index.html',import.meta.url),'utf8');
  for(const id of ['dashboard','contas','pendencias','conciliacao','mudancas','relatorio','salvos','drawer','balFile','compFile','saveClosing','exportXlsx','saveReview','presentationBtn','printBtn']){expect(original).toContain(`id="${id}"`);expect(html).toContain(`id="${id}"`)}
  expect(html).not.toContain('<script');
 });
 it('Maiores saldos tem nomes completos no eixo categórico e clique em options',()=>{
  const d=model();const onClick=()=>{};const config=topBalanceConfig(d.topBalances,onClick);
  expect(config.data.labels).toContain('Caixa');expect(config.options.indexAxis).toBe('y');expect(config.options.scales.y.type).toBe('category');expect(config.options.onClick).toBe(onClick);
 });
 it('Excel mantém abas existentes e acrescenta histórico, resultado e revisão verificados',()=>{
  const wb=buildExportWorkbook(model());const reopened=XLSX.read(XLSX.write(wb,{type:'array',bookType:'xlsx'}),{type:'array'});
  expect(reopened.SheetNames).toEqual(expect.arrayContaining(['Resumo','Pendencias','Balancete','Conciliacao','Comparativo','Resultados','Revisoes']));
  const result=XLSX.utils.sheet_to_json(reopened.Sheets.Resultados).find(x=>x.Periodo==='2026-01');expect(result.Resultado).toBe(1900);expect(result.Recomposto).toBe(1900);
  const bank=XLSX.utils.sheet_to_json(reopened.Sheets.Balancete).find(x=>x.Classificacao==='1.2');expect(bank.SaldoFinal).toBe(-200);expect(bank.SaldoOriginal).toBe('200,00 C');
 });
});
