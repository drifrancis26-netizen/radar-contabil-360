import { analyzeNature, normalizeText, pairAccounts } from '../accounting/accounts.js';
import { monthlyResult, largestBalances } from './analysis.js';
import { reconcile, inferMovementConvention } from '../reconciliation/reconcile.js';
import { getReview, previousClosing, compareClosing } from '../../storage/local.js';

const sum=values=>{const exact=values.reduce((s,v)=>s+BigInt(v),0n);return exact<=BigInt(Number.MAX_SAFE_INTEGER)&&exact>=-BigInt(Number.MAX_SAFE_INTEGER)?Number(exact):null};
const groupName={asset:'Ativo',liability:'Passivo',equity:'Patrimônio líquido'};
const knownValue=(accounts,name)=>{
  const matches=accounts.filter(a=>normalizeText(a.name)===name);
  return matches.length===1&&matches[0].signKnown?matches[0].final:null;
};

export function buildDashboard(balance,movement,{company=balance?.meta?.company||movement?.meta?.company||'Empresa',period=balance?.period||movement?.periods?.at(-1)||null,reviews={},closings=[],legacyReviews={},warnings=[]}={}) {
  const rec=reconcile(balance,movement,{period});const recById=new Map(rec.map(a=>[a.id,a]));
  const pairs=pairAccounts(balance?.accounts??[],movement?.accounts??[]);
  const reviewAccounts=pairs.map(a=>({code:a.id})),codeCounts=new Map();
  for(const pair of pairs)codeCounts.set(pair.code,(codeCounts.get(pair.code)||0)+1);
  const accounts=pairs.map(({id,code,balance:b,movement:m})=>{
    const base=b||m;
    const review=getReview({reviews,legacyReviews},company,id,reviewAccounts)
      || (codeCounts.get(code)===1 ? getReview({reviews,legacyReviews},company,code,pairs) : null)
      ||{status:'Pendente',note:'',exception:false};
    return {id,code,sourceCode:String(base.raw?.code??code),name:base.name,group:base.group,synthetic:base.synthetic,depth:code.split('.').length,balance:b,movement:m,review,
      nature:b?analyzeNature({...b,validatedException:review.exception}):null,reconciliation:recById.get(id)||null};
  });
  const pending=[];
  for(const a of accounts){
    if(a.nature?.status==='inverted')pending.push({type:'Possível conta virada',account:a,detail:a.nature.message});
    if(a.nature?.status==='review')pending.push({type:'Revisar natureza',account:a,detail:a.nature.message});
    if(a.reconciliation&&a.reconciliation.status!=='matched')pending.push({type:a.reconciliation.status==='divergent'?'Divergência':'Revisar conciliação',account:a,detail:a.reconciliation.status==='divergent'?`Diferença em centavos: ${a.reconciliation.difference}`:'Conferir competência, sinal e presença nas duas fontes.'});
    if(a.review.status==='Corrigir')pending.push({type:'Corrigir',account:a,detail:a.review.note||'Marcada para correção.'});
  }
  const multiplier=inferMovementConvention(balance,movement,balance?.period);
  const monthly=(movement?.periods??[]).map(p=>{
    const result=monthlyResult(movement,p,{multiplier});
    const leaf=(movement?.accounts??[]).filter(a=>!a.synthetic);
    const groupTotal=groups=>{const relevant=leaf.filter(a=>groups.includes(a.group));if(!relevant.length||relevant.some(a=>!Number.isSafeInteger(a.movements[p])||(!a.markedPeriods?.[p]&&multiplier===null&&a.movements[p]!==0)))return null;return sum(relevant.map(a=>a.movements[p]*(a.markedPeriods?.[p]?1:multiplier??1)))};
    if(result.status==='divergent')pending.push({type:'Resultado divergente',account:null,period:p,detail:`Resultado informado difere da recomposição em ${result.difference} centavos; revisar.`});
    return {period:p,result,revenue:groupTotal(['revenue'])===null?null:-groupTotal(['revenue']),expense:groupTotal(['cost','expense'])};
  });
  const bAccounts=balance?.accounts??[],leaf=bAccounts.filter(a=>!a.synthetic);
  const composition=Object.keys(groupName).flatMap(group=>{
    const items=leaf.filter(a=>a.group===group);if(!items.length||items.some(a=>!a.signKnown))return [];
    const value=sum(items.map(a=>a.final));return value!==null?[{group,label:groupName[group],value}]:[];
  });
  const ca=knownValue(bAccounts,'ativo circulante'),cl=knownValue(bAccounts,'passivo circulante');
  const finance={ratio:ca!==null&&ca>=0&&cl!==null&&cl<0?ca/-cl:null,workingCapital:ca!==null&&cl!==null&&Number.isSafeInteger(ca+cl)?ca+cl:null};
  const rootAsset=knownValue(bAccounts,'ativo'),rootLiability=knownValue(bAccounts,'passivo');
  const kpis=[{label:'Ativo',value:rootAsset,source:'Balancete'},{label:'Passivo',value:rootLiability===null?null:-rootLiability,source:'Balancete'},
    {label:'Clientes',value:knownValue(bAccounts,'clientes'),source:'Saldo final'},{label:'Estoque',value:knownValue(bAccounts,'estoque'),source:'Saldo final'},
    {label:'Fornecedores',value:knownValue(bAccounts,'fornecedores')===null?null:-knownValue(bAccounts,'fornecedores'),source:'Saldo final'},
    {label:'Liquidez corrente',value:finance.ratio,source:'Ativo circ. / Passivo circ.',ratio:true}];
  const analytical=accounts.filter(a=>a.balance&&!a.synthetic),unknown=analytical.filter(a=>a.nature.status==='review').length,turned=analytical.filter(a=>a.nature.status==='inverted').length;
  const assessed=rec.filter(a=>['matched','divergent'].includes(a.status));
  const quality=balance&&analytical.length&&unknown===0?Math.max(0,Math.round(100-turned/analytical.length*250)):null;
  const consistency=balance&&movement&&assessed.length?Math.round(100*assessed.filter(a=>a.status==='matched').length/Math.max(1,rec.length)):null;
  const history=balance&&movement&&analytical.length?Math.round(100*analytical.filter(a=>a.movement).length/analytical.length):null;
  const overall=[quality,consistency,history].every(x=>x!==null)?Math.round(quality*.45+consistency*.4+history*.15):null;
  const scores={quality,consistency,history,overall};
  const changes=compareClosing(balance,previousClosing(closings,company,period));
  const executive=!balance&&!movement?'Carregue os arquivos para iniciar a análise.':!balance?'Somente histórico carregado. Saldos, natureza e indicadores patrimoniais exigem o Balancete.':
    `${overall===null?'Índice analítico aguarda dados suficientes.':`Índice analítico de ${overall}/100, como indicador de revisão.`} ${turned} possível(is) conta(s) virada(s). ${pending.filter(p=>p.type==='Divergência').length} divergência(s) identificada(s).${changes?` ${changes.changed.length} conta(s) alterada(s) desde ${changes.previous.periodLabel||changes.previous.period}.`:''}`;
  return {balance,movement,company,period,accounts,pending,reconciliation:rec,monthly,composition,finance,kpis,scores,changes,executive,topBalances:largestBalances(balance,10),warnings:[...warnings,...(balance?.warnings??[]),...(movement?.warnings??[])]};
}
