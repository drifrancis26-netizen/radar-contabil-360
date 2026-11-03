/* DMF Hub v1.0.2 — interactive Radar, transparent evidence, accessible search selects.
   Read-only presentation; calculations and source files remain server-side. */
(function(){
'use strict';
let closingHistory=null, selectedAccount=null, currentPoint=null;
const cash=v=>typeof brl==='function'?brl(v):String(v??'—');
const clean=v=>typeof safe==='function'?safe(v):String(v??'');
const number=v=>v==null||v===''?null:Number(String(v).replace(',','.'));
function el(tag,cls,text){const n=document.createElement(tag);if(cls)n.className=cls;if(text!=null)n.textContent=text;return n;}
function rulesLabel(rule){return ({NATUREZA_INVERTIDA:'Saldo com natureza diferente da esperada',PREJUIZO_ACUMULADO:'Saldo devedor em lucros ou prejuízos acumulados',SEM_MOVIMENTO:'Saldo sem movimentação no período',COMPOSICAO_SINTETICA:'Possível diferença na composição da sintética',CONTA_FORA_PLANO:'Conta não identificada no plano aprovado',CONCENTRACAO_GRUPO:'Concentração relevante no grupo',VARIACAO_MOM:'Oscilação de saldo entre fechamentos',SALDO_NOVO:'Novo saldo em conta'})[rule]||rule.replaceAll('_',' ')}
function rulesAction(rule){return ({NATUREZA_INVERTIDA:'Abra o Razão e valide a origem do saldo, a natureza esperada e eventuais contas redutoras.',PREJUIZO_ACUMULADO:'Confirme se há prejuízo acumulado e se o resultado dos períodos anteriores foi levado ao Patrimônio Líquido.',SEM_MOVIMENTO:'Verifique a composição do saldo e se era esperada movimentação nesta competência.',COMPOSICAO_SINTETICA:'Confira os filhos e a cobertura integral do balancete antes de concluir que existe diferença.',CONTA_FORA_PLANO:'Atualize ou confronte a versão do plano e a classificação da conta; não complete o valor automaticamente.',CONCENTRACAO_GRUPO:'Analise a materialidade e as operações concentradas; concentração isolada não comprova irregularidade.',VARIACAO_MOM:'Compare o Razão e os documentos das duas competências; confira lançamentos não recorrentes.',SALDO_NOVO:'Verifique a origem contábil do novo saldo e os lançamentos da competência.'})[rule]||'Valide o relatório de origem e a composição dos valores no Razão antes de qualquer ajuste.'}
function noData(text){return `<div class="elite-empty"><span aria-hidden="true">⌁</span><div>${clean(text)}</div></div>`}
function lineGraph(periods,values,{type='Saldo',height=190}={}){
 const valid=values.map((v,i)=>({v:number(v),p:periods[i],i})).filter(x=>x.v!==null&&Number.isFinite(x.v));
 if(!valid.length)return noData('Não há fechamentos válidos para construir este gráfico.');
 const W=780,H=height,L=68,R=28,T=22,B=36,innerH=H-T-B,innerW=W-L-R;
 const rawMn=Math.min(...valid.map(x=>x.v),0),rawMx=Math.max(...valid.map(x=>x.v),0);
 // Folga de ~8% no topo e na base para que marcador/halo do ponto não encostem na borda.
 const pad=(rawMx-rawMn)*0.08||1;
 const mn=rawMn-(rawMn<0?pad:0),mx=rawMx+pad,range=mx-mn||1;
 const xp=i=>L+(periods.length===1?innerW/2:i*innerW/(periods.length-1));
 const yp=v=>T+(mx-v)*innerH/range;
 // Identificador único por gráfico: há vários na mesma tela e os gradientes não podem colidir.
 const uid='rg'+Math.random().toString(36).slice(2,9);
 // Pontos da curva, já em coordenadas de tela.
 const pts=valid.map(v=>({x:xp(v.i),y:yp(v.v)}));
 // Caminho suavizado (Catmull-Rom convertido em curvas de Bézier). Com 1 ponto, só o ponto.
 function smooth(p){
  if(p.length<2)return p.length?`M ${p[0].x.toFixed(1)} ${p[0].y.toFixed(1)}`:'';
  let d=`M ${p[0].x.toFixed(1)} ${p[0].y.toFixed(1)}`;
  for(let i=0;i<p.length-1;i++){
   const p0=p[i-1]||p[i],p1=p[i],p2=p[i+1],p3=p[i+2]||p2;
   const c1x=p1.x+(p2.x-p0.x)/6,c1y=p1.y+(p2.y-p0.y)/6;
   const c2x=p2.x-(p3.x-p1.x)/6,c2y=p2.y-(p3.y-p1.y)/6;
   d+=` C ${c1x.toFixed(1)} ${c1y.toFixed(1)}, ${c2x.toFixed(1)} ${c2y.toFixed(1)}, ${p2.x.toFixed(1)} ${p2.y.toFixed(1)}`;
  }
  return d;
 }
 const lineD=smooth(pts);
 // Área: fecha a curva até a base (y do zero, limitado ao gráfico).
 const baseY=Math.max(T,Math.min(T+innerH,yp(0)));
 const areaD=pts.length>1?`${lineD} L ${pts[pts.length-1].x.toFixed(1)} ${baseY.toFixed(1)} L ${pts[0].x.toFixed(1)} ${baseY.toFixed(1)} Z`:'';
 const rows=[0,.5,1].map(v=>{const val=mx-(range*v);const y=T+innerH*v;return `<g><line x1="${L}" y1="${y}" x2="${W-R}" y2="${y}" stroke="#e6eae8"/><text x="${L-6}" y="${y+3}" text-anchor="end" fill="#9aa49f" font-size="10">${clean(new Intl.NumberFormat('pt-BR',{notation:'compact',maximumFractionDigits:1}).format(val))}</text></g>`}).join('');
 // Pontos navegáveis: alvo transparente amplo + marcador; o último ganha destaque.
 const last=valid.length-1;
 const points=valid.map((v,j)=>{const hl=j===last;return `<g class="elite-point${hl?' elite-point-last':''}" data-index="${v.i}" tabindex="0" role="button" aria-label="${clean(v.p)} ${clean(cash(v.v))}"><circle cx="${xp(v.i)}" cy="${yp(v.v)}" r="12" fill="transparent"/>${hl?`<circle cx="${xp(v.i)}" cy="${yp(v.v)}" r="11" fill="#1731b3" fill-opacity="0.14"/>`:''}<circle cx="${xp(v.i)}" cy="${yp(v.v)}" r="${hl?5.5:4}" fill="${hl?'#1731b3':'#fff'}" stroke="${hl?'#fff':'#3850c8'}" stroke-width="2.5"/><title>${clean(v.p)}: ${clean(cash(v.v))}</title></g>`}).join('');
 const defs=`<defs><linearGradient id="${uid}a" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="#3850c8" stop-opacity="0.22"/><stop offset="100%" stop-color="#3850c8" stop-opacity="0"/></linearGradient><linearGradient id="${uid}s" x1="0" y1="0" x2="1" y2="0"><stop offset="0%" stop-color="#1731b3"/><stop offset="100%" stop-color="#3850c8"/></linearGradient></defs>`;
 const area=areaD?`<path d="${areaD}" fill="url(#${uid}a)"/>`:'';
 return `<div class="elite-line-wrap"><svg role="img" aria-label="Evolução de ${clean(type)} com ${valid.length} competência(s)" viewBox="0 0 ${W} ${H}" preserveAspectRatio="xMidYMid meet">${defs}${rows}<line x1="${L}" y1="${yp(0)}" x2="${W-R}" y2="${yp(0)}" stroke="#d3dad6" stroke-width="1"/>${area}<path d="${lineD}" fill="none" stroke="url(#${uid}s)" stroke-width="3.2" stroke-linejoin="round" stroke-linecap="round"/>${points}${periods.map((p,i)=>`<text x="${xp(i)}" y="${H-10}" text-anchor="middle" fill="${i===last?'#162da1':'#69756f'}" font-size="10"${i===last?' font-weight="600"':''}>${clean(p)}</text>`).join('')}</svg><div class="elite-chart-legend"><i></i> ${clean(type)} · clique nos pontos para ver valores</div><div class="elite-chart-point" aria-live="polite"></div></div>`;
}
function bindChart(node,months,values){node.querySelectorAll('.elite-point').forEach(p=>{const act=()=>{const i=Number(p.dataset.index);const box=node.querySelector('.elite-chart-point');if(box)box.textContent=`${months[i]} · ${cash(values[i])}`;node.querySelectorAll('.elite-point').forEach(x=>x.classList.toggle('chosen',x===p));};p.addEventListener('click',act);p.addEventListener('keydown',e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();act()}})});}
function addRadarUI(){
 const tabs=document.querySelector('#auditContent .audit-tabs');if(!tabs)return;
 const intro=el('div','elite-radar-intro');intro.innerHTML=`<div><span class="elite-eyebrow">VISÃO ANALÍTICA · FONTE DOCUMENTAL</span><h2>Diagnóstico com evidências e evolução de contas</h2><p>Clique em qualquer conta do balancete para analisar seus indicadores e apontamentos. Saldos mensais são mostrados apenas quando existem fechamentos completos importados.</p></div><button type="button" class="elite-outline" id="eliteScrollLedger">Explorar contas analíticas ↗</button>`;
 tabs.insertAdjacentElement('beforebegin',intro);
 document.getElementById('eliteScrollLedger').onclick=()=>{setAuditPane('balance');document.getElementById('radarLedger').scrollIntoView({behavior:'smooth',block:'start'});document.getElementById('ledgerType').value='SIM';document.getElementById('ledgerType').dispatchEvent(new Event('input',{bubbles:true}));document.getElementById('ledgerType').dispatchEvent(new Event('change',{bubbles:true}));};
 const metrics=document.getElementById('financialMetrics');if(metrics){metrics.insertAdjacentHTML('afterend',`<div class="elite-panels" id="elitePanels"><div class="elite-panel"><div class="elite-panel-head"><div><span class="elite-eyebrow">INDICADORES</span><h3>Índices patrimoniais</h3></div><span class="elite-chip">Base auditável</span></div><div id="eliteRatios">${noData('Importe um balancete completo para calcular os indicadores.')}</div></div><div class="elite-panel"><div class="elite-panel-head"><div><span class="elite-eyebrow">LEITURA GERENCIAL</span><h3>Resumo da saúde financeira</h3></div></div><div id="eliteNarrative">${noData('Aguardando balancete completo.')}</div></div></div><div class="elite-panel elite-trend" id="eliteTrend"><div class="elite-panel-head"><div><span class="elite-eyebrow">EVOLUÇÃO E MATERIALIDADE</span><h3>Principais contas para acompanhar</h3><p>Veja os maiores saldos analíticos e abra cada conta para uma análise específica.</p></div></div><div id="eliteTrendContent">${noData('Importe dados contábeis para mostrar as contas relevantes.')}</div></div>`);}
 const ledger=document.getElementById('radarLedger');if(ledger){ledger.insertAdjacentHTML('afterend',`<div class="elite-panel elite-account" id="eliteAccountPanel" tabindex="-1"><div class="elite-panel-head"><div><span class="elite-eyebrow">DETALHE DE CONTA</span><h3 id="eliteAccountTitle">Selecione uma conta do balancete</h3><p id="eliteAccountSubtitle">Código reduzido, movimentos, saldos e evidências</p></div><button id="eliteAccountClose" class="elite-outline" type="button">Fechar detalhe</button></div><div id="eliteAccountBody">${noData('Clique no código ou na descrição de uma conta.')}</div></div>`);document.getElementById('eliteAccountClose').onclick=()=>{selectedAccount=null;document.getElementById('eliteAccountBody').innerHTML=noData('Selecione outra conta no balancete para consultar o detalhamento.');}};
 // audit alerts currently plain static rows: turn them into navigable ledger entries.
 document.getElementById('alertsRows')?.addEventListener('click',e=>{const b=e.target.closest('[data-alert-code]');if(b){setAuditPane('balance');openAccount(b.dataset.alertCode)}});
}
function populateRatioDashboard(r){
 const box=document.getElementById('eliteRatios'),summary=document.getElementById('eliteNarrative'),items=r.dashboard?.metrics||[],m=Object.fromEntries(items.map(x=>[x.label,x.value]));
 if(r.ratios?.status==='CALCULADO'){
 const indices=[['Liquidez corrente',r.ratios.liquidez_corrente,'Ativo circulante ÷ passivo circulante'],['Liquidez seca',r.ratios.liquidez_seca,'(Ativo circulante − estoques) ÷ passivo circulante'],['Capital de giro',cash(r.ratios.capital_de_giro),'Ativo circulante − passivo circulante']];
 box.innerHTML='<div class="elite-indices">'+indices.map(([name,v,help])=>`<div class="elite-index" tabindex="0" title="${clean(help)}"><span>${clean(name)}</span><strong class="tabular-nums">${clean(v)}</strong><small>${clean(help)}</small></div>`).join('')+'</div>';
 }else{box.innerHTML=noData('Indicadores não calculados: '+(r.ratios?.reason||'falta base integral validada')+'; não significa índice igual a zero.');}
 const complete=r.metadata?.complete!==false&&r.ratios?.status==='CALCULADO';const alerts=(r.alerts||[]),review=alerts.filter(x=>x.severity==='REVISAR'||x.severity==='CRÍTICO').length;const info=alerts.length-review;
 const txt=[];txt.push(complete?'O balancete permite calcular indicadores patrimoniais para o escopo registrado.':'O balancete disponível não sustenta um diagnóstico patrimonial integral.');
 if(m['Ativo circulante']!=null&&m['Passivo circulante']!=null&&complete)txt.push(`Ativo circulante de ${cash(m['Ativo circulante'])} e passivo circulante de ${cash(m['Passivo circulante'])}.`);
 if(m['Resultado contábil (classes 3 e 4)']!=null&&complete)txt.push(`Resultado das classes 3 e 4 no período: ${cash(m['Resultado contábil (classes 3 e 4)'])}. Não equivale necessariamente ao lucro líquido homologado.`);
 txt.push(`${review} apontamento(s) para revisão e ${info} observação(ões) informativas nas regras executadas.`);
 txt.push('Uma conta com alerta não representa erro confirmado; valide o Razão, a origem do documento e as contas redutoras antes de concluir.');
 summary.innerHTML=`<div class="elite-summary"><div class="elite-summary-dot ${complete?'yes':'pending'}"></div><div>${txt.map(t=>`<p>${clean(t)}</p>`).join('')}</div></div>`;
}
let trendCodes=new Set();
function multiTrendChart(){
 if(!movement?.periods?.length)return noData('Importe o Comparativo de Movimento para acompanhar a evolução mensal das principais contas.');
 const accounts=(movement.accounts||[]).filter(a=>Object.values(a.values||{}).some(v=>v!==null&&v!==undefined))
  .sort((a,b)=>Math.max(...Object.values(b.values||{}).map(v=>Math.abs(number(v)||0)),0)-Math.max(...Object.values(a.values||{}).map(v=>Math.abs(number(v)||0)),0)).slice(0,5);
 if(!accounts.length)return noData('Este comparativo não contém contas analíticas com valores mensais reconhecidos.');
 if(!trendCodes.size)trendCodes=new Set(accounts.slice(0,3).map(a=>a.code));
 const codes=[...trendCodes].filter(c=>accounts.some(a=>a.code===c));const active=accounts.filter(a=>codes.includes(a.code));
 const pts=active.flatMap(a=>movement.periods.map((p,i)=>number(a.values?.[p])).filter(v=>v!==null&&Number.isFinite(v)));
 const mn=Math.min(0,...pts),mx=Math.max(0,...pts),dif=mx-mn||1,W=800,H=255,L=76,R=24,T=20,B=40,ih=H-T-B,iw=W-L-R;
 const xp=i=>L+(movement.periods.length===1?iw/2:i*iw/(movement.periods.length-1)),yp=v=>T+(mx-v)*ih/dif;
 const color=['#0c174f','#0a2197','#e879a0','#f59e0b','#586dd9'];
 const grid=[0,.5,1].map(t=>{const y=T+t*ih;const val=mx-dif*t;return `<g><line x1="${L}" y1="${y}" x2="${W-R}" y2="${y}" stroke="#e6eae8" stroke-dasharray="3 4"/><text x="${L-8}" y="${y+4}" fill="#9aa49f" text-anchor="end" font-size="11">${clean(new Intl.NumberFormat('pt-BR',{notation:'compact',maximumFractionDigits:1}).format(val))}</text></g>`}).join('');
 const lines=active.map(a=>{const co=color[accounts.indexOf(a)%color.length];let path='',previous=false;let circles='';movement.periods.forEach((p,i)=>{const v=number(a.values?.[p]);if(v===null||!Number.isFinite(v)){previous=false;return}path+=`${previous?'L':'M'}${xp(i)},${yp(v)} `;previous=true;circles+=`<circle cx="${xp(i)}" cy="${yp(v)}" r="3.5" fill="${co}"><title>${clean(a.code)} · ${clean(p)} · ${clean(cash(a.values[p]))}</title></circle>`;});return `<path d="${path.trim()}" stroke="${co}" stroke-width="2.5" fill="none" stroke-linecap="round" stroke-linejoin="round"/>${circles}`}).join('');
 return `<div class="elite-trend-combo"><div class="elite-trend-legends">${accounts.map((a,i)=>`<button type="button" data-trend-account="${clean(a.code)}" class="elite-trend-chip ${trendCodes.has(a.code)?'is-on':''}"><i style="background:${color[i]}"></i>${clean(a.code)} · ${clean(a.description)}</button>`).join('')}</div><div class="elite-line-wrap"><svg role="img" aria-label="Evolução de movimentos contábeis mensais das contas selecionadas" viewBox="0 0 ${W} ${H}">${grid}${lines}${movement.periods.map((m,i)=>`<text x="${xp(i)}" y="${H-12}" text-anchor="middle" fill="#69756f" font-size="11">${clean(m)}</text>`).join('')}</svg></div><p class="elite-disclaimer">Séries de movimento do Comparativo · sem saldo mensal inferido · meses sem dados não são interpolados. Clique na legenda para comparar contas.</p></div>`;
}
function renderHighlights(){const box=document.getElementById('eliteTrendContent');if(!box)return;const row=radar?.rows||[],top=row.filter(r=>r.analitica==='SIM').sort((a,b)=>Math.abs(number(b.saldo_atual)||0)-Math.abs(number(a.saldo_atual)||0)).slice(0,5);
 if(!top.length){box.innerHTML=noData('Importe e valide um balancete para identificar as principais contas analíticas.');return;}
 const mx=Math.max(1,...top.map(r=>Math.abs(number(r.saldo_atual)||0)));
 box.innerHTML=`<div class="elite-movement-overview"><h4>Movimentação mensal · principais contas</h4>${multiTrendChart()}</div><div class="elite-highlight-grid">${top.map((r,i)=>`<button type="button" class="elite-highlight" data-highlight="${clean(r.codigo)}"><span class="elite-highlight-head"><span><strong>${clean(r.codigo)}</strong> · ${clean(r.descricao)}</span><span class="elite-up">↗</span></span><span class="elite-highlight-value tabular-nums">${clean(cash(r.saldo_atual))}</span><span class="elite-progress-track"><span style="width:${Math.max(1,Math.abs(number(r.saldo_atual)||0)/mx*100).toFixed(2)}%"></span></span><small>Participação relativa nos 5 maiores módulos de saldo · clique para abrir</small></button>`).join('')}</div><p class="elite-disclaimer">Comparação de saldos em módulo entre contas analíticas; não é classificação de risco nem soma patrimonial.</p>`;
 box.querySelectorAll('[data-highlight]').forEach(b=>b.onclick=()=>{setAuditPane('balance');openAccount(b.dataset.highlight)});box.querySelectorAll('[data-trend-account]').forEach(b=>b.onclick=()=>{const c=b.dataset.trendAccount;if(trendCodes.has(c)&&trendCodes.size>1)trendCodes.delete(c);else trendCodes.add(c);renderHighlights()});
}
function showAlertDetails(a){return `<div class="elite-alert-detail"><div class="elite-alert-title"><span class="elite-status ${a.severity==='REVISAR'?'warn':'neutral'}">${clean(a.severity)}</span><strong>${clean(rulesLabel(a.rule))}</strong></div><p><b>Evidência:</b> ${clean(a.details)}</p><p><b>Próxima conferência:</b> ${clean(rulesAction(a.rule))}</p><p class="elite-small">Regra ${clean(a.rule)} · não realiza ajuste contábil automático.</p></div>`;}
function loadClosingHistory(){const cid=company;if(!cid)return Promise.resolve();return api('/api/v6/company/'+encodeURIComponent(cid)+'/audit/monthly-balances').then(r=>{if(company!==cid)return;closingHistory=r;if(selectedAccount)renderAccount(selectedAccount);}).catch(()=>{closingHistory=null})}
function openAccount(code){selectedAccount=String(code);document.getElementById('eliteAccountPanel')?.scrollIntoView({behavior:'smooth',block:'center'});renderAccount(selectedAccount)}
function renderAccount(code){const panel=document.getElementById('eliteAccountBody'),title=document.getElementById('eliteAccountTitle'),sub=document.getElementById('eliteAccountSubtitle');if(!panel||!radar)return;
 const r=(radar.rows||[]).find(x=>String(x.codigo)===String(code));if(!r){panel.innerHTML=noData('Esta conta não está no balancete ativo.');return;}
 title.textContent=`${r.codigo} · ${r.descricao}`;sub.textContent=`Classificação ${r.classificacao} · ${r.analitica==='SIM'?'Analítica':'Sintética'} · ${r.natureza_esperada||'Natureza não mapeada'}`;
 const alerts=(radar.alerts||[]).filter(a=>String(a.code)===String(code));
 const history=(closingHistory?.accounts||[]).find(a=>a.code===String(code));const periods=closingHistory?.periods||[];const values=periods.map(m=>Object.hasOwn(history?.balances||{},m)?history.balances[m]:null);
 const mov=(movement?.accounts||[]).find(x=>x.code===String(code));const mp=movement?.periods||[];const mv=mp.map(m=>Object.hasOwn(mov?.values||{},m)?mov.values[m]:null);
 const cards=[['Saldo anterior do período',r.saldo_anterior_relatorio],['Débitos do período',r.debito],['Créditos do período',r.credito],['Saldo final do período',r.saldo_atual]];
 const note=periods.length>1?'Saldos finais de balancetes mensais completos; meses ausentes permanecem sem valor.':periods.length===1?'Há somente um fechamento mensal válido. Importe outro balancete mensal para obter a evolução.':'Não há série de saldos mensais validada. Não é correto transformar movimentos do Comparativo em saldos sem abertura mensal comprovada.';
 panel.innerHTML=`<div class="elite-account-stats">${cards.map(([key,val])=>`<div><span>${clean(key)}</span><strong class="tabular-nums">${clean(cash(val))}</strong></div>`).join('')}</div><div class="elite-account-graphs"><div class="elite-chart-box"><h4>Evolução do saldo mensal</h4><p>${clean(note)}</p>${periods.length?lineGraph(periods,values,{type:'Saldo final de fechamento'}):noData('Importe balancetes mensais completos para habilitar a evolução real do saldo.')}</div><div class="elite-chart-box"><h4>Movimentação por competência</h4><p>Valores do Comparativo de Movimento, não saldos de fechamento.</p>${mov&&mp.length?lineGraph(mp,mv,{type:'Movimento mensal'}):noData('Importe um Comparativo de Movimento com esta conta analítica para ver a evolução.')}</div></div><div class="elite-account-alerts"><h4>Apontamentos (${alerts.length})</h4>${alerts.length?alerts.map(showAlertDetails).join(''):noData('Nenhum apontamento para esta conta nas regras atuais; isso não constitui parecer contábil.')}</div><p class="elite-evidence">Fonte: ${clean(radar.filename)} · página ${clean(r.page??'não disponível')} · ${clean(radar.metadata?.start)} até ${clean(radar.metadata?.end)}. Equação: ${clean(cash(r.saldo_anterior_relatorio))} + ${clean(cash(r.debito))} − ${clean(cash(r.credito))} = ${clean(cash(r.saldo_atual))}.</p>`;
 panel.querySelectorAll('.elite-line-wrap').forEach((n,i)=>{const isSaldo=i===0&&periods.length;bindChart(n,isSaldo?periods:mp,isSaldo?values:mv)});
}
// Wrap preexisting presentation rather than changing tested server/calculation functions.
const baseRenderRadar=window.renderRadar;
window.renderRadar=function(r){baseRenderRadar(r);document.getElementById('ratioValues').textContent='Índices patrimoniais e resumo executivo detalhados no painel acima.';
 const metricBox=document.getElementById('financialMetrics');if(metricBox){metricBox.innerHTML=(r.dashboard?.metrics||[]).map(m=>`<button type="button" class="elite-metric-btn" data-metric-class="${clean(m.classificacao)}"><small>${clean(m.label)}</small><strong class="${m.value===null?'unavailable':''}">${cash(m.value)}</strong><small>Classificação ${clean(m.classificacao)} · abrir grupo ↗</small></button>`).join('');metricBox.querySelectorAll('[data-metric-class]').forEach(btn=>btn.onclick=()=>{const cls=btn.dataset.metricClass;const row=(radar?.rows||[]).find(x=>x.classificacao===cls);if(row)openAccount(row.codigo);else toast('Conta sintética desta classificação não consta no balancete validado.');});}
 populateRatioDashboard(r);renderHighlights();document.getElementById('alertsRows').innerHTML=(r.alerts||[]).map(a=>`<tr><td><button class="elite-link" data-alert-code="${clean(a.code)}">${clean(a.code)} ↗</button></td><td><span class="elite-status ${a.severity==='REVISAR'?'warn':'neutral'}">${clean(rulesLabel(a.rule))}</span></td><td><span>${clean(a.details)}</span><br><small class="elite-help">${clean(rulesAction(a.rule))}</small></td></tr>`).join('')||`<tr><td colspan="3">${noData('Nenhum apontamento nas linhas analisadas; verifique também as linhas rejeitadas.')}</td></tr>`;loadClosingHistory();};
const baseDisplayMovement=window.displayMovement;
window.displayMovement=function(r){baseDisplayMovement(r);renderHighlights();if(selectedAccount)renderAccount(selectedAccount);};
const baseClearCompanyViews=window.clearCompanyViews;
window.clearCompanyViews=function(){selectedAccount=null;closingHistory=null;trendCodes=new Set();const p=document.getElementById('eliteAccountBody');if(p)p.innerHTML=noData('Clique em uma conta do balancete.');if(document.getElementById('eliteRatios'))document.getElementById('eliteRatios').innerHTML=noData('Aguardando balancete da empresa ativa.');if(document.getElementById('eliteNarrative'))document.getElementById('eliteNarrative').innerHTML=noData('Aguardando documentos.');if(document.getElementById('eliteTrendContent'))document.getElementById('eliteTrendContent').innerHTML=noData('Importe um balancete.');return baseClearCompanyViews();};
// The original ledger click expands a one-line detail. New version routes to full evidence panel.
const rows=document.getElementById('radarRows');rows?.addEventListener('click',e=>{const btn=e.target.closest('[data-account]');if(btn){e.stopImmediatePropagation();openAccount(btn.dataset.account)}},true);
addRadarUI();

})();
