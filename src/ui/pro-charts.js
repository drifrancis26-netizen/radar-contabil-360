import { money, periodLabel } from './shell.js';
const value=c=>typeof c.parsed==='object'?(c.parsed.y??c.parsed.x):c.parsed;
export function commonChartOptions(){return {responsive:true,maintainAspectRatio:false,animation:false,plugins:{legend:{labels:{boxWidth:12,usePointStyle:true}},tooltip:{callbacks:{label:c=>`${c.dataset.label||c.label}: ${money(Math.round(value(c)*100))}`}}},scales:{x:{grid:{display:false},ticks:{color:'#718184'}},y:{grid:{color:'#edf1f2'},ticks:{color:'#718184',callback:v=>money(Math.round(v*100))}}}}}
export function topBalanceConfig(items,onClick) {
  return {type:'bar',data:{labels:items.map(a=>a.label),datasets:[{label:'Saldo final · Balancete',data:items.map(a=>a.value/100),borderRadius:7}]},
    options:{responsive:true,maintainAspectRatio:false,animation:false,indexAxis:'y',onClick,plugins:{legend:{display:false},tooltip:{callbacks:{label:c=>`Saldo final: ${money(Math.round(c.parsed.x*100))}`}}},
      scales:{y:{type:'category',grid:{display:false},ticks:{color:'#607376',autoSkip:false,callback:function(value){return this.getLabelForValue(value)}}},x:{grid:{color:'#edf1f2'},ticks:{color:'#718184',callback:v=>money(Math.round(v*100))}}}}};
}
export function monthlyChartConfig(monthly,kind) {
  const options=commonChartOptions();
  const datasets=kind==='result'?[{label:'Resultado do mês',data:monthly.map(m=>m.result.value===null?null:m.result.value/100),borderRadius:7}]
    :[{label:'Receitas (líquidas, assinadas)',data:monthly.map(m=>m.revenue===null?null:m.revenue/100),borderWidth:3,tension:.28,pointRadius:3},{label:'Custos/despesas (assinados)',data:monthly.map(m=>m.expense===null?null:m.expense/100),borderWidth:3,tension:.28,pointRadius:3}];
  return {type:kind==='result'?'bar':'line',data:{labels:monthly.map(m=>periodLabel(m.period)),datasets},options};
}
