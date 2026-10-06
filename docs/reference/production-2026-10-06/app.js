(function(){
'use strict';
let bal=null,comp=null,current=null,charts={},collapsed=new Set(),rowsNow=[];
let reviews=load('r360_reviews_visual',{}),closings=load('r360_closings_visual',[]);
const $=id=>document.getElementById(id);
const norm=s=>String(s??'').normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLowerCase().trim();
const key=s=>norm(s).replace(/[^a-z0-9]+/g,'');
const num=v=>{if(typeof v==='number')return Number.isFinite(v)?v:0;if(v==null||v==='')return 0;let s=String(v).trim().replace(/R\$/g,'').replace(/\s/g,'');if(s.includes(',')&&s.includes('.'))s=s.replace(/\./g,'').replace(',','.');else if(s.includes(','))s=s.replace(',','.');s=s.replace(/[^0-9.-]/g,'');const x=Number(s);return Number.isFinite(x)?x:0};
const brl=v=>new Intl.NumberFormat('pt-BR',{style:'currency',currency:'BRL'}).format(v||0);
const pct=v=>Number.isFinite(v)?new Intl.NumberFormat('pt-BR',{style:'percent',maximumFractionDigits:1}).format(v):'—';
const compact=v=>{const a=Math.abs(v||0),sg=v<0?'-':'';if(a>=1e9)return sg+'R$ '+(a/1e9).toLocaleString('pt-BR',{maximumFractionDigits:1})+' bi';if(a>=1e6)return sg+'R$ '+(a/1e6).toLocaleString('pt-BR',{maximumFractionDigits:1})+' mi';if(a>=1e3)return sg+'R$ '+(a/1e3).toLocaleString('pt-BR',{maximumFractionDigits:0})+' mil';return brl(v)};
function load(k,d){try{return JSON.parse(localStorage.getItem(k)||JSON.stringify(d))}catch(e){return d}}
function excelDate(v){if(typeof v!=='number'||v<30000||v>70000)return null;const d=XLSX.SSF.parse_date_code(v);return d?new Date(d.y,d.m-1,d.d):null}
function monthLabel(raw,display){const d=excelDate(raw);return d?d.toLocaleDateString('pt-BR',{month:'short',year:'2-digit'}).replace('.',''):String(display??raw??'').trim()||'Mês'}
function findHeader(matrix){for(let r=0;r<Math.min(matrix.length,90);r++){const a=(matrix[r]||[]).map(norm),desc=a.findIndex(x=>x==='descricao'||x.includes('descricao')),code=a.findIndex(x=>x==='codigo'||x.startsWith('codigo')),cl=a.findIndex(x=>x==='classificacao'||x.includes('classificacao'));if(desc>=0&&(code>=0||cl>=0))return r}return-1}
function findIdx(headers,terms,exclude=[]){const a=headers.map(norm);return a.findIndex(x=>terms.some(t=>x.includes(t))&&!exclude.some(e=>x.includes(e)))}
function readMeta(matrix,hr){const m={};for(let r=0;r<hr;r++){const row=matrix[r]||[];for(let c=0;c<row.length-1;c++){const k=norm(row[c]),v=String(row[c+1]??'').trim();if(!v)continue;if(k==='empresa:'||k==='empresa')m.company=v;if(k.includes('c.n.p.j')||k==='cnpj:'||k==='cnpj')m.cnpj=v;if(k==='periodo:'||k==='periodo')m.period=v}}return m}
function markHierarchy(rows){const classes=rows.map(r=>String(r.classification||'').trim()).filter(Boolean);rows.forEach(r=>{const c=String(r.classification||'').trim();r.depth=c?c.split('.').length:1;r.synthetic=!!c&&classes.some(x=>x!==c&&x.startsWith(c+'.'));r.leaf=!r.synthetic})}
function parseWorkbook(wb,file){
 const sheet=wb.SheetNames[0],ws=wb.Sheets[sheet];
 const raw=XLSX.utils.sheet_to_json(ws,{header:1,defval:'',raw:true});
 const display=XLSX.utils.sheet_to_json(ws,{header:1,defval:'',raw:false,dateNF:'dd/mm/yyyy'});
 const hr=findHeader(display);if(hr<0)throw new Error('Não encontrei a linha com Código/Classificação/Descrição.');
 const H=display[hr]||[],Hr=raw[hr]||[];
 const code=findIdx(H,['codigo']),classification=findIdx(H,['classificacao']),description=findIdx(H,['descricao']);
 const initial=findIdx(H,['saldo anterior','saldo inicial','anterior']);
 const debit=findIdx(H,['debito','debitos']);
 const credit=findIdx(H,['credito','creditos']);
 const final=findIdx(H,['saldo atual','saldo final'],['acumulado']);
 const accum=findIdx(H,['saldo acumulado','acumulado']);
 const excluded=new Set([code,classification,description,initial,debit,credit,final,accum].filter(x=>x>=0));
 const months=[];
 for(let c=Math.max(description+1,0);c<Hr.length;c++){if(excluded.has(c))continue;const rv=Hr[c],dv=H[c];if(rv===''||rv==null)continue;const d=excelDate(rv),s=norm(dv||rv);if(d||/jan|fev|mar|abr|mai|jun|jul|ago|set|out|nov|dez|\d{1,2}\/\d{2,4}/.test(s))months.push({idx:c,label:monthLabel(rv,dv)})}
 const type=months.length>=2?'comparativo':((initial>=0||debit>=0||credit>=0||final>=0)?'balancete':'generico');
 const rows=[];
 for(let r=hr+1;r<raw.length;r++){
  const rr=raw[r]||[],dd=display[r]||[];
  const desc=description>=0?String(dd[description]??rr[description]??'').trim():'';
  const cod=code>=0?String(rr[code]??'').trim():'';
  const cl=classification>=0?String(rr[classification]??'').trim():'';
  if(!desc&&!cod&&!cl)continue;
  if(/resumo do balancete|sistema licenciado/i.test(desc))continue;
  const values=months.map(m=>num(rr[m.idx]));
  const ini=initial>=0?num(rr[initial]):0,deb=debit>=0?num(rr[debit]):0,cred=credit>=0?num(rr[credit]):0;
  const fin=final>=0?num(rr[final]):(initial>=0||debit>=0||credit>=0?ini+deb-cred:(accum>=0?num(rr[accum]):values.reduce((a,b)=>a+b,0)));
  rows.push({row:r+1,code:cod,classification:cl,description:desc,values,initial:ini,debit:deb,credit:cred,final:fin,accumulated:accum>=0?num(rr[accum]):0});
 }
 markHierarchy(rows);
 return{type,rows,months,filename:file.name,sheet,meta:readMeta(display,hr)};
}
function contra(r){return /\(-\)|redutor|redutora|depreciacao acumulada|amortizacao acumulada|exaustao acumulada|perdas estimadas|provisao para perda|deducoes da receita|deducao da receita|capital a integralizar|ajuste de avaliacao/.test(norm(r.description))}
function root(data,prefix){return data?.rows.find(r=>String(r.classification).trim()===prefix)}
function bval(r){return r?num(r.final):0}
function cval(r,i=null){if(!r)return 0;if(i!=null)return num(r.values[i]);return r.accumulated||r.values.reduce((a,b)=>a+b,0)}
function reviewKey(u){return key(($('company').value||bal?.meta.company||comp?.meta.company||'empresa')+'|'+(u.classification||u.code||u.description))}
function isException(u){return !!reviews[reviewKey(u)]?.exception}
function assignNature(){
 if(!bal)return;
 const groups={},signs={};
 bal.rows.filter(r=>r.leaf&&!contra(r)&&Math.abs(r.final)>.01).forEach(r=>{const g=(r.classification||'').split('.')[0];if(g)(groups[g]??=[]).push(r.final)});
 Object.keys(groups).forEach(g=>{const rr=root(bal,g),rv=bval(rr);if(Math.abs(rv)>.01)signs[g]=rv>0?1:-1;else{const p=groups[g].filter(v=>v>0).length,n=groups[g].filter(v=>v<0).length;signs[g]=p>=n?1:-1}});
 bal.rows.forEach(r=>{const g=(r.classification||'').split('.')[0],sg=r.final===0?0:(r.final>0?1:-1);r.group=g;r.nature=({'1':'Devedora','2':'Credora','3':'Credora','4':'Devedora'}[g]||'Conforme grupo');r.status='normal';if(r.leaf&&signs[g]&&sg&&sg!==signs[g]&&!contra(r))r.status='turned'});
}
function unified(){
 const out=[],byClass=new Map(),byCode=new Map(),byDesc=new Map();
 function get(r){let u=(r.classification&&byClass.get(key(r.classification)))||(r.code&&byCode.get(key(r.code)))||byDesc.get(key(r.description));if(!u){u={code:r.code,classification:r.classification,description:r.description,depth:r.depth,synthetic:r.synthetic,bal:null,comp:null};out.push(u);if(r.classification)byClass.set(key(r.classification),u);if(r.code)byCode.set(key(r.code),u);byDesc.set(key(r.description),u)}return u}
 bal?.rows.forEach(r=>get(r).bal=r);comp?.rows.forEach(r=>get(r).comp=r);
 out.forEach(u=>{if(u.bal){u.code=u.bal.code||u.code;u.classification=u.bal.classification||u.classification;u.description=u.bal.description||u.description;u.depth=u.bal.depth;u.synthetic=u.bal.synthetic}});
 return out;
}
function reconcile(){
 const matched=unified().filter(u=>u.bal&&u.comp&&u.bal.leaf);
 if(!matched.length)return{rows:[],ok:0,bad:0,coverage:0,orientation:1};
 let errDirect=0,errInverse=0;
 matched.forEach(u=>{const mov=cval(u.comp),delta=u.bal.final-u.bal.initial;errDirect+=Math.abs(mov-delta);errInverse+=Math.abs(-mov-delta)});
 const orientation=errDirect<=errInverse?1:-1;
 const rows=matched.map(u=>{const mov=cval(u.comp)*orientation,delta=u.bal.final-u.bal.initial,diff=mov-delta,ok=Math.abs(diff)<=.01;return{u,mov,delta,diff,ok}}).sort((a,b)=>Math.abs(b.diff)-Math.abs(a.diff));
 return{rows,ok:rows.filter(x=>x.ok).length,bad:rows.filter(x=>!x.ok).length,coverage:rows.length/Math.max(1,bal.rows.filter(r=>r.leaf).length),orientation};
}
function finance(){
 if(!bal)return{ratio:null,wc:null};
 const ca=Math.abs(bval(root(bal,'1.1'))),cl=Math.abs(bval(root(bal,'2.1')));
 return{ratio:cl?ca/cl:null,wc:ca-cl};
}
function latestClosing(){const company=norm($('company').value||bal?.meta.company||'');return closings.find(x=>norm(x.company)===company)||null}
function changes(){
 if(!bal)return null;const prev=latestClosing();if(!prev)return null;
 const pm=new Map(prev.rows.map(x=>[x.k,x])),cur=new Map(),list=[],added=[],removed=[];
 bal.rows.filter(r=>r.leaf).forEach(r=>cur.set(key(r.classification||r.code||r.description),r));
 cur.forEach((r,k)=>{const p=pm.get(k);if(!p)added.push(r);else if(Math.abs(r.final-p.f)>.01)list.push({r,old:p.f,now:r.final,diff:r.final-p.f,pct:Math.abs(p.f)>.01?(r.final-p.f)/Math.abs(p.f):null})});
 pm.forEach((p,k)=>{if(!cur.has(k))removed.push(p)});
 list.sort((a,b)=>Math.abs(b.diff)-Math.abs(a.diff));
 return{prev,list,added,removed};
}
function pending(){
 const out=[],rec=reconcile();
 if(bal)bal.rows.filter(r=>r.leaf&&r.status==='turned').forEach(r=>{const u=unified().find(x=>x.bal===r);if(u&&!isException(u))out.push({type:'Conta virada',u,detail:'Saldo final com sinal oposto ao padrão do grupo'})});
 rec.rows.filter(x=>!x.ok).forEach(x=>out.push({type:'Divergência',u:x.u,detail:brl(x.diff)}));
 unified().filter(u=>(reviews[reviewKey(u)]?.status||'Pendente')==='Corrigir').forEach(u=>out.push({type:'Corrigir',u,detail:reviews[reviewKey(u)]?.note||'Marcada para correção'}));
 return out;
}
function scores(){
 const leaf=bal?bal.rows.filter(r=>r.leaf).length:0;
 const turned=bal?bal.rows.filter(r=>r.status==='turned').filter(r=>!isException({bal:r,classification:r.classification,code:r.code,description:r.description})).length:0;
 const rec=reconcile();
 const quality=bal?Math.max(0,Math.round(100-turned/Math.max(1,leaf)*250)):40;
 const consistency=bal&&comp?Math.max(0,Math.round(100-rec.bad/Math.max(1,rec.rows.length)*100)):(bal?65:35);
 const history=bal&&comp?Math.round(rec.coverage*100):(comp?55:20);
 return{quality,consistency,history,overall:Math.round(quality*.45+consistency*.4+history*.15)};
}
function executiveText(){
 if(!bal&&!comp)return'Carregue os arquivos para iniciar a análise.';
 const s=scores(),p=pending(),turn=p.filter(x=>x.type==='Conta virada').length,div=p.filter(x=>x.type==='Divergência').length,ch=changes(),f=finance(),parts=['Índice geral de '+s.overall+'/100.'];
 if(turn)parts.push(turn+' conta(s) possivelmente virada(s).');
 if(div)parts.push(div+' divergência(s) entre o Balancete e o Comparativo.');
 if(ch?.list.length)parts.push(ch.list.length+' conta(s) tiveram alteração de saldo desde o último fechamento.');
 if(f.ratio!=null)parts.push('Liquidez corrente de '+f.ratio.toLocaleString('pt-BR',{maximumFractionDigits:2})+'x.');
 if(!turn&&!div&&!ch?.list.length)parts.push('Nenhuma pendência automática relevante foi encontrada.');
 return parts.join(' ');
}
function destroyChart(name){if(charts[name]){charts[name].destroy();delete charts[name]}}
function commonOptions(){
 return{responsive:true,maintainAspectRatio:false,plugins:{legend:{labels:{boxWidth:12,usePointStyle:true}},tooltip:{callbacks:{label:c=>(c.dataset.label||c.label)+': '+brl(typeof c.parsed==='object'?(c.parsed.y??c.parsed.x):c.parsed)}}},scales:{x:{grid:{display:false},ticks:{color:'#718184'}},y:{grid:{color:'#edf1f2'},ticks:{color:'#718184',callback:v=>compact(v).replace('R$ ','')}}}};
}
function renderCharts(){
 ['asset','top','rev','res'].forEach(destroyChart);if(typeof Chart==='undefined')return;
 if(bal){
  const roots=bal.rows.filter(r=>r.classification&&!r.classification.includes('.')).map(r=>({r,v:Math.abs(r.final)})).filter(x=>x.v>0);
  charts.asset=new Chart($('balanceGroupChart'),{type:'doughnut',data:{labels:roots.map(x=>x.r.description||x.r.classification),datasets:[{data:roots.map(x=>x.v),borderWidth:0}]},options:{responsive:true,maintainAspectRatio:false,plugins:{legend:{position:'right',labels:{boxWidth:11,usePointStyle:true}},tooltip:{callbacks:{label:c=>c.label+': '+brl(c.parsed)}}}}});
  const top=bal.rows.filter(r=>r.leaf).map(r=>({r,v:Math.abs(r.final)})).filter(x=>x.v>0).sort((a,b)=>b.v-a.v).slice(0,10);
  charts.top=new Chart($('topBalanceChart'),{type:'bar',data:{labels:top.map(x=>x.r.description.length>28?x.r.description.slice(0,28)+'…':x.r.description),datasets:[{label:'Saldo final',data:top.map(x=>x.v),borderRadius:7}]},options:{responsive:true,maintainAspectRatio:false,indexAxis:'y',plugins:{legend:{display:false},tooltip:{callbacks:{label:c=>'Saldo final: '+brl(c.parsed.x)}}},scales:{y:{grid:{display:false},ticks:{color:'#607376',autoSkip:false,callback:function(value){return this.getLabelForValue(value)}}},x:{grid:{color:'#edf1f2'},ticks:{color:'#718184',callback:v=>compact(v)}}},onClick:(e,els)=>{if(els[0])openAccount(unified().find(u=>u.bal===top[els[0].index].r))}}});
 }
 if(comp){
  const rv=root(comp,'3'),ct=root(comp,'4');
  const monthly=comp.months.map((m,i)=>({label:m.label,revenue:Math.abs(cval(rv,i)),expense:Math.abs(cval(ct,i)),result:cval(rv,i)+cval(ct,i)}));
  charts.rev=new Chart($('revCostChart'),{type:'line',data:{labels:monthly.map(x=>x.label),datasets:[{label:'Receitas',data:monthly.map(x=>x.revenue),borderWidth:3,tension:.28,pointRadius:3},{label:'Custos/despesas',data:monthly.map(x=>x.expense),borderWidth:3,tension:.28,pointRadius:3}]},options:commonOptions()});
  charts.res=new Chart($('resultChart'),{type:'bar',data:{labels:monthly.map(x=>x.label),datasets:[{label:'Resultado do mês',data:monthly.map(x=>x.result),borderRadius:7}]},options:commonOptions()});
 }
}
function statusBadge(u){if(!u.bal)return'<span class="badge warn">SEM BALANCETE</span>';if(u.bal.status==='turned'&&!isException(u))return'<span class="badge bad">CONTA VIRADA</span>';if(isException(u))return'<span class="badge info">EXCEÇÃO VALIDADA</span>';return'<span class="badge ok">OK</span>'}
function reviewBadge(u){return'<span class="badge review">'+(reviews[reviewKey(u)]?.status||'Pendente').toUpperCase()+'</span>'}
function hiddenByCollapse(u){if($('search').value.trim())return false;const p=String(u.classification||'').split('.');for(let i=1;i<p.length;i++)if(collapsed.has(p.slice(0,i).join('.')))return true;return false}
function renderAccounts(){
 const all=unified();if(!all.length){$('accounts').innerHTML='<div class="empty">Carregue o Balancete para iniciar.</div>';return}
 const q=norm($('search').value),tf=$('typeFilter').value,sf=$('statusFilter').value,gf=$('groupFilter').value,recMap=new Map(reconcile().rows.map(x=>[x.u,x]));
 const rows=all.filter(u=>{if(q&&!norm(u.code+' '+u.classification+' '+u.description).includes(q))return false;if(tf==='synthetic'&&!u.synthetic)return false;if(tf==='analytic'&&u.synthetic)return false;const st=!u.bal?'nobal':(u.bal.status==='turned'&&!isException(u)?'turned':'normal');if(sf&&sf!==st)return false;if(gf&&(u.classification||'').split('.')[0]!==gf)return false;return !hiddenByCollapse(u)}).sort((a,b)=>String(a.classification).localeCompare(String(b.classification),undefined,{numeric:true}));
 rowsNow=rows;
 const H=[['Código',u=>u.code],['Classificação',u=>u.classification],['Descrição',u=>{const toggle=u.synthetic?'<button class="tree" data-k="'+u.classification+'">'+(collapsed.has(u.classification)?'▸':'▾')+'</button>':'<span style="display:inline-block;width:22px"></span>';return'<div style="padding-left:'+Math.max(0,(u.depth-1)*13)+'px">'+toggle+u.description+(u.synthetic?' <span class="badge syn">SINTÉTICA</span>':'')+'</div>'}],['Natureza',u=>u.bal?u.bal.nature:'—'],['Status',statusBadge],['Revisão',reviewBadge],['Saldo anterior',u=>u.bal?brl(u.bal.initial):'—'],['Débitos',u=>u.bal?brl(u.bal.debit):'—'],['Créditos',u=>u.bal?brl(u.bal.credit):'—'],['Saldo final',u=>u.bal?brl(u.bal.final):'—'],['Conciliação',u=>{const r=recMap.get(u);return r?(r.ok?'<span class="badge ok">FECHA</span>':'<span class="badge warn">'+brl(r.diff)+'</span>'):'—'}],['Histórico',u=>u.comp?'<span class="badge info">'+comp.months.length+' meses</span>':'—']];
 $('accounts').innerHTML='<div class="tablewrap"><table><thead><tr>'+H.map((h,i)=>'<th class="'+(i>=6&&i<=9?'num':'')+'">'+h[0]+'</th>').join('')+'</tr></thead><tbody>'+rows.map((u,i)=>{const r=recMap.get(u);return'<tr data-i="'+i+'" class="row '+(u.synthetic?'syn ':'')+(u.bal?.status==='turned'&&!isException(u)?'turned ':'')+(r&&!r.ok?'diff ':'')+'">'+H.map((h,j)=>'<td class="'+(j===2?'desc ':'')+(j>=6&&j<=9?'num':'')+'">'+h[1](u)+'</td>').join('')+'</tr>'}).join('')+'</tbody></table></div>';
 document.querySelectorAll('.tree').forEach(b=>b.onclick=e=>{e.stopPropagation();const k=b.dataset.k;collapsed.has(k)?collapsed.delete(k):collapsed.add(k);renderAccounts()});
 document.querySelectorAll('.row').forEach(tr=>tr.onclick=()=>openAccount(rows[Number(tr.dataset.i)]));
}
function recFor(u){return reconcile().rows.find(x=>x.u===u)}
function openAccount(u){
 if(!u)return;current=u;
 $('drawerTitle').textContent=u.description;$('drawerSub').textContent=(u.code?'Código '+u.code+' • ':'')+'Classificação '+u.classification;$('drawerBadge').innerHTML=statusBadge(u);
 const r=recFor(u),rv=reviews[reviewKey(u)]||{};
 $('drawerStats').innerHTML='<div class="mini"><div class="l">Saldo anterior</div><div class="v">'+(u.bal?brl(u.bal.initial):'—')+'</div></div><div class="mini"><div class="l">Débitos</div><div class="v">'+(u.bal?brl(u.bal.debit):'—')+'</div></div><div class="mini"><div class="l">Créditos</div><div class="v">'+(u.bal?brl(u.bal.credit):'—')+'</div></div><div class="mini"><div class="l">Saldo final</div><div class="v">'+(u.bal?brl(u.bal.final):'—')+'</div></div><div class="mini"><div class="l">Natureza</div><div class="v">'+(u.bal?.nature||'—')+'</div></div><div class="mini"><div class="l">Conciliação</div><div class="v">'+(r?(r.ok?'Fecha':brl(r.diff)):'—')+'</div></div>';
 let msg='Conta sem Balancete vinculado.',cls='notice warn';
 if(u.bal){msg='Saldo e natureza analisados pelo Balancete.';cls='notice success';if(u.bal.status==='turned'&&!isException(u)){msg='Conta possivelmente virada. Revise razão, conciliação e eventual reclassificação.';cls='notice danger'}else if(isException(u)){msg='Exceção de natureza validada na revisão.';cls='notice'}else if(r&&!r.ok){msg='A movimentação do Comparativo não fecha com a variação do saldo do Balancete.';cls='notice warn'}}
 $('drawerAnalysis').innerHTML='<div class="'+cls+'"><b>Diagnóstico:</b> '+msg+'</div>';
 destroyChart('account');if(u.comp&&typeof Chart!=='undefined')charts.account=new Chart($('accountChart'),{type:'line',data:{labels:comp.months.map(m=>m.label),datasets:[{label:'Histórico mensal',data:u.comp.values,borderWidth:3,tension:.3,pointRadius:4}]},options:commonOptions()});
 $('reviewStatus').value=rv.status||'Pendente';$('reviewNote').value=rv.note||'';$('natureException').checked=!!rv.exception;
 $('backdrop').classList.add('on');$('drawer').classList.add('on');
}
function closeDrawer(){destroyChart('account');$('backdrop').classList.remove('on');$('drawer').classList.remove('on');current=null}
function saveReview(){if(!current)return;reviews[reviewKey(current)]={status:$('reviewStatus').value,note:$('reviewNote').value.trim(),exception:$('natureException').checked,at:Date.now()};localStorage.setItem('r360_reviews_visual',JSON.stringify(reviews));assignNature();$('reviewSaved').textContent='Salvo';render();openAccount(current);setTimeout(()=>$('reviewSaved').textContent='',1200)}
function renderPending(){
 const p=pending(),turned=p.filter(x=>x.type==='Conta virada').length,div=p.filter(x=>x.type==='Divergência').length,fix=p.filter(x=>x.type==='Corrigir').length;
 $('pendingSummary').innerHTML='<div class="pendinggrid"><div class="pendingcard"><div class="n">'+turned+'</div><div class="l">Contas viradas</div></div><div class="pendingcard"><div class="n">'+div+'</div><div class="l">Divergências</div></div><div class="pendingcard"><div class="n">'+fix+'</div><div class="l">Marcadas para corrigir</div></div></div>';
 $('pendingTable').innerHTML=p.length?'<div class="tablewrap" style="margin-top:14px"><table><thead><tr><th>Tipo</th><th>Classificação</th><th>Conta</th><th>Detalhe</th><th>Revisão</th></tr></thead><tbody>'+p.map(x=>'<tr><td>'+x.type+'</td><td>'+x.u.classification+'</td><td class="desc">'+x.u.description+'</td><td>'+x.detail+'</td><td>'+reviewBadge(x.u)+'</td></tr>').join('')+'</tbody></table></div>':'<div class="empty">Nenhuma pendência encontrada.</div>';
}
function renderReconciliation(){
 const r=reconcile();if(!bal||!comp){$('reconSummary').innerHTML='<div class="notice warn">Carregue os dois arquivos para ativar a conciliação.</div>';$('reconTable').innerHTML='';return}
 $('reconSummary').innerHTML='<div class="summarygrid"><div class="summary"><div class="l">Contas que fecham</div><div class="v">'+r.ok+'</div></div><div class="summary"><div class="l">Divergentes</div><div class="v">'+r.bad+'</div></div><div class="summary"><div class="l">Cobertura</div><div class="v">'+pct(r.coverage)+'</div></div></div>';
 $('reconTable').innerHTML='<div class="tablewrap"><table><thead><tr><th>Conta</th><th class="num">Variação do saldo</th><th class="num">Movimento</th><th class="num">Diferença</th><th>Status</th></tr></thead><tbody>'+r.rows.map(x=>'<tr><td class="desc">'+x.u.description+'</td><td class="num">'+brl(x.delta)+'</td><td class="num">'+brl(x.mov)+'</td><td class="num">'+brl(x.diff)+'</td><td>'+(x.ok?'<span class="badge ok">FECHA</span>':'<span class="badge warn">REVISAR</span>')+'</td></tr>').join('')+'</tbody></table></div>';
}
function renderChanges(){
 const c=changes();if(!bal){$('changes').innerHTML='<div class="empty">Carregue o Balancete.</div>';return}if(!c){$('changes').innerHTML='<div class="notice">Salve este fechamento para comparar automaticamente com a próxima competência.</div>';return}
 $('changes').innerHTML='<div class="notice success"><b>Comparando com '+c.prev.period+'.</b> As alterações estão ordenadas pelas maiores diferenças.</div><div class="summarygrid"><div class="summary"><div class="l">Contas alteradas</div><div class="v">'+c.list.length+'</div></div><div class="summary"><div class="l">Novas</div><div class="v">'+c.added.length+'</div></div><div class="summary"><div class="l">Removidas</div><div class="v">'+c.removed.length+'</div></div></div>'+(c.list.length?'<div class="tablewrap" style="margin-top:12px;max-height:430px"><table><thead><tr><th>Conta</th><th class="num">Anterior</th><th class="num">Atual</th><th class="num">Diferença</th><th class="num">%</th></tr></thead><tbody>'+c.list.slice(0,120).map(x=>'<tr><td class="desc">'+x.r.description+'</td><td class="num">'+brl(x.old)+'</td><td class="num">'+brl(x.now)+'</td><td class="num">'+brl(x.diff)+'</td><td class="num">'+(x.pct==null?'—':pct(x.pct))+'</td></tr>').join('')+'</tbody></table></div>':'');
}
function saveClosing(){if(!bal)return;const company=$('company').value||bal.meta.company||'Empresa',period=$('period').value||bal.meta.period||new Date().toLocaleDateString('pt-BR'),rows=bal.rows.filter(r=>r.leaf).map(r=>({k:key(r.classification||r.code||r.description),f:r.final,d:r.description})),obj={company,period,at:Date.now(),rows};closings=[obj,...closings.filter(x=>norm(x.company)!==norm(company))].slice(0,10);localStorage.setItem('r360_closings_visual',JSON.stringify(closings));$('msg').textContent='Fechamento salvo para a próxima comparação.';$('msg').className='msg ok';render()}
function renderSaved(){$('savedList').innerHTML=closings.length?closings.map(x=>'<div class="hist"><div><b>'+x.company+'</b><div class="sub">'+x.period+' • '+x.rows.length+' contas</div></div><div>'+new Date(x.at).toLocaleDateString('pt-BR')+'</div></div>').join(''):'<div class="empty">Nenhum fechamento salvo neste navegador.</div>'}
function renderReport(){
 const s=scores(),f=finance(),p=pending(),company=$('company').value||bal?.meta.company||comp?.meta.company||'Empresa',period=$('period').value||bal?.meta.period||comp?.meta.period||'';
 $('reportContent').innerHTML='<div class="report"><div class="sub">RADAR CONTÁBIL 360 PRO</div><h1>'+company+'</h1><p>'+period+'</p><h2>Resumo executivo</h2><p>'+executiveText()+'</p><div class="reportgrid"><div class="reportkpi">Qualidade contábil<b>'+s.quality+'/100</b></div><div class="reportkpi">Consistência<b>'+s.consistency+'/100</b></div><div class="reportkpi">Cobertura histórica<b>'+s.history+'/100</b></div><div class="reportkpi">Liquidez corrente<b>'+(f.ratio==null?'—':f.ratio.toLocaleString('pt-BR',{maximumFractionDigits:2})+'x')+'</b></div></div><h2>Pendências</h2>'+(p.length?p.slice(0,12).map(x=>'<p><b>'+x.type+':</b> '+x.u.description+' — '+x.detail+'</p>').join(''):'<p>Nenhuma pendência automática encontrada.</p>')+'<p class="sub">Relatório de apoio gerencial. Validar conclusões materiais com razão e documentação suporte.</p></div>';
}
function exportExcel(){
 if(typeof XLSX==='undefined')return;
 const wb=XLSX.utils.book_new(),p=pending(),r=reconcile(),c=changes(),sum=[['Empresa',$('company').value||bal?.meta.company||''],['Período',$('period').value||bal?.meta.period||''],['Índice geral',scores().overall],['Resumo',executiveText()]];
 XLSX.utils.book_append_sheet(wb,XLSX.utils.aoa_to_sheet(sum),'Resumo');
 XLSX.utils.book_append_sheet(wb,XLSX.utils.json_to_sheet(p.map(x=>({Tipo:x.type,Classificacao:x.u.classification,Conta:x.u.description,Detalhe:x.detail,Revisao:reviews[reviewKey(x.u)]?.status||'Pendente'}))),'Pendencias');
 if(bal)XLSX.utils.book_append_sheet(wb,XLSX.utils.json_to_sheet(bal.rows.map(x=>({Codigo:x.code,Classificacao:x.classification,Descricao:x.description,SaldoAnterior:x.initial,Debitos:x.debit,Creditos:x.credit,SaldoFinal:x.final,Status:x.status}))),'Balancete');
 if(r.rows.length)XLSX.utils.book_append_sheet(wb,XLSX.utils.json_to_sheet(r.rows.map(x=>({Classificacao:x.u.classification,Conta:x.u.description,VariacaoSaldo:x.delta,Movimento:x.mov,Diferenca:x.diff,Status:x.ok?'FECHA':'REVISAR'}))),'Conciliacao');
 if(c)XLSX.utils.book_append_sheet(wb,XLSX.utils.json_to_sheet(c.list.map(x=>({Conta:x.r.description,Anterior:x.old,Atual:x.now,Diferenca:x.diff,Percentual:x.pct}))),'Variacoes');
 XLSX.writeFile(wb,'Radar_Contabil_'+(key($('company').value)||'empresa')+'.xlsx');
}
function populateGroups(){const gs=[...new Set(unified().map(u=>(u.classification||'').split('.')[0]).filter(Boolean))].sort();$('groupFilter').innerHTML='<option value="">Todos os grupos</option>'+gs.map(g=>'<option value="'+g+'">Grupo '+g+'</option>').join('')}
function render(){
 const s=scores(),f=finance(),meta=bal?.meta||comp?.meta||{};
 $('score').textContent=(bal||comp)?s.overall:'—';$('health').textContent=(bal||comp)?(s.overall>=82?'Poucos alertas':s.overall>=65?'Atenção':s.overall>=45?'Risco elevado':'Crítico'):'Aguardando arquivos';
 $('heroTitle').textContent=$('company').value||meta.company||'Análise contábil simples, direta e útil.';
 $('headerSub').textContent=(meta.cnpj?meta.cnpj+' • ':'')+($('period').value||meta.period||'Balancete principal • Comparativo histórico');
 $('modeNotice').innerHTML=bal&&comp?'<div class="notice success"><b>Análise completa ativa.</b> Balancete = saldo e natureza; Comparativo = histórico e conciliação.</div>':bal?'<div class="notice"><b>Balancete carregado.</b> Carregue o Comparativo para completar o histórico.</div>':comp?'<div class="notice warn"><b>Somente Comparativo carregado.</b> Conta virada e natureza aguardam o Balancete.</div>':'';
 const cards=[['Ativo',Math.abs(bval(root(bal,'1'))),'Balancete'],['Passivo',Math.abs(bval(root(bal,'2'))),'Balancete'],['Clientes',Math.abs(bval(bal?.rows.find(r=>norm(r.description)==='clientes'))),'Saldo final'],['Estoque',Math.abs(bval(bal?.rows.find(r=>norm(r.description)==='estoque'))),'Saldo final'],['Fornecedores',Math.abs(bval(bal?.rows.find(r=>norm(r.description)==='fornecedores'))),'Saldo final'],['Liquidez corrente',f.ratio,'Ativo circ. / Passivo circ.']];
 $('kpis').innerHTML=cards.map((x,i)=>'<div class="kpi"><div class="l">'+x[0]+'</div><div class="v">'+(i===5?(x[1]==null?'—':x[1].toLocaleString('pt-BR',{maximumFractionDigits:2})+'x'):compact(x[1]))+'</div><div class="s">'+x[2]+'</div></div>').join('');
 $('scoreGrid').innerHTML=[['Qualidade contábil',s.quality],['Consistência',s.consistency],['Cobertura histórica',s.history]].map(x=>'<div class="scorecard"><div class="n">'+x[1]+'/100</div><div><div class="l">'+x[0]+'</div><div class="bar"><i style="width:'+x[1]+'%"></i></div></div></div>').join('');
 $('executive').innerHTML='<div class="notice success"><b>Resumo automático:</b> '+executiveText()+'</div>';
 renderAccounts();renderPending();renderReconciliation();renderChanges();renderSaved();renderReport();populateGroups();setTimeout(renderCharts,0);
 $('saveClosing').disabled=!bal;$('exportXlsx').disabled=!(bal||comp);
}
async function loadFile(file){if(typeof XLSX==='undefined')throw new Error('Biblioteca de Excel não carregou.');return parseWorkbook(XLSX.read(await file.arrayBuffer(),{type:'array'}),file)}
async function handleFile(kind,file){
 if(!file)return;const main=kind==='bal',st=$(main?'balStatus':'compStatus'),box=$(main?'balBox':'compBox');st.textContent='Lendo arquivo…';st.className='statusline';
 try{const data=await loadFile(file);if(!data.rows.length)throw new Error('Nenhuma conta reconhecida.');if(main){bal=data;assignNature()}else comp=data;st.textContent='Reconhecido: '+data.rows.length+' linhas • '+data.type;st.className='statusline ok';box.classList.add('ready');if(data.meta.company&&!$('company').value)$('company').value=data.meta.company;if(data.meta.period&&!$('period').value)$('period').value=data.meta.period;const mismatch=(main&&data.type!=='balancete')||(!main&&data.type!=='comparativo');$('msg').textContent=mismatch?'Arquivo lido, mas identificado como '+data.type+'. Verifique se selecionou o arquivo correto.':'Arquivo carregado com sucesso.';$('msg').className=mismatch?'msg err':'msg ok';render()}
 catch(e){st.textContent='Erro: '+e.message;st.className='statusline err';box.classList.remove('ready');$('msg').textContent='Erro ao ler arquivo: '+e.message;$('msg').className='msg err'}
}
$('balFile').onchange=e=>handleFile('bal',e.target.files?.[0]);
$('compFile').onchange=e=>handleFile('comp',e.target.files?.[0]);
['search','typeFilter','statusFilter','groupFilter'].forEach(id=>$(id).addEventListener(id==='search'?'input':'change',renderAccounts));
$('company').oninput=render;$('period').oninput=render;$('saveClosing').onclick=saveClosing;$('exportXlsx').onclick=exportExcel;$('saveReview').onclick=saveReview;$('closeDrawer').onclick=closeDrawer;$('backdrop').onclick=closeDrawer;
$('clearFiles').onclick=()=>{bal=null;comp=null;$('balFile').value='';$('compFile').value='';$('balStatus').textContent='Nenhum balancete carregado.';$('compStatus').textContent='Nenhum comparativo carregado.';$('balBox').classList.remove('ready');$('compBox').classList.remove('ready');$('msg').textContent='Arquivos removidos.';$('msg').className='msg';render()};
$('clearSaved').onclick=()=>{closings=[];localStorage.removeItem('r360_closings_visual');render()};
$('printBtn').onclick=()=>window.print();
$('presentationBtn').onclick=()=>{document.body.classList.toggle('presentation');$('presentationBtn').textContent=document.body.classList.contains('presentation')?'Sair do modo cliente':'Modo cliente'};
document.querySelectorAll('.tab').forEach(b=>b.onclick=()=>{document.querySelectorAll('.tab').forEach(x=>x.classList.remove('on'));b.classList.add('on');['dashboard','contas','pendencias','conciliacao','mudancas','relatorio','salvos'].forEach(id=>$(id).classList.add('hidden'));$(b.dataset.tab).classList.remove('hidden');if(b.dataset.tab==='dashboard')setTimeout(renderCharts,0)});
render();
})();