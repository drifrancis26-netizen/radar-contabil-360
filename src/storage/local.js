import { normalizeText, accountId, pairAccounts } from '../core/accounting/accounts.js';
import { parsePeriod } from '../core/parser/report.js';

const clone=value=>JSON.parse(JSON.stringify(value));
export const reviewKey=(company,code)=>JSON.stringify([normalizeText(company||'Empresa'),String(code)]);
const legacyKey=value=>normalizeText(value).replace(/[^a-z0-9]/g,'');
const statuses=['Pendente','Em análise','Justificado','Corrigir','Concluído'];

export function createLocalStore(storage) {
  let state={version:2,reviews:{},closings:[],legacyReviews:{},warnings:[]};
  let readable=true;
  try {
    const saved=storage.getItem('r360_state_v2');
    if(saved){const value=JSON.parse(saved);if(value.version!==2||!Array.isArray(value.closings)||!value.reviews||typeof value.reviews!=='object')throw Error('schema');state={...state,...value,warnings:[]}}
    else {
      const reviews=JSON.parse(storage.getItem('r360_reviews_visual')||'{}');
      const closings=JSON.parse(storage.getItem('r360_closings_visual')||'[]');
      if(typeof reviews!=='object'||!Array.isArray(closings))throw Error('schema');
      state.legacyReviews=reviews||{};
      state.closings=closings.map((c,i)=>({...c,id:`legacy-${c.at}-${i}`,period:parsePeriod(c.period)||c.period,periodLabel:c.period,legacy:true}));
    }
  } catch {readable=false;state.warnings.push('Não foi possível ler o histórico local. Os dados existentes foram preservados.');}
  const commit=next=>{
    if(!readable)throw Error('Não foi possível salvar: o histórico local precisa ser recuperado antes de gravar.');
    try {storage.setItem('r360_state_v2',JSON.stringify(next));}catch{throw Error('Não foi possível salvar neste navegador. Verifique o espaço e a permissão de armazenamento.');}
    state=next;
  };
  return {
    read:()=>clone(state),
    saveReview(company,code,review){
      if(!statuses.includes(review.status)||typeof review.note!=='string')throw Error('Revisão inválida.');
      const next=clone(state);next.reviews[reviewKey(company,code)]={status:review.status,note:review.note,exception:review.exception===true,at:Date.now()};commit(next);
    },
    saveClosing({company,period,balance,movement,periodLabel=period}){
      if(balance?.kind!=='balance')throw Error('Carregue o Balancete antes de salvar.');
      if(!period)throw Error('Informe a competência antes de salvar o fechamento.');
      const next=clone(state);const at=Date.now();
      const ownReviews=Object.fromEntries(Object.entries(next.reviews).filter(([k])=>{try{return JSON.parse(k)[0]===normalizeText(company)}catch{return false}}));
      const closing={id:`${at}-${Math.random().toString(36).slice(2,8)}`,company,period,periodLabel,at,
        rows:balance.accounts.filter(a=>!a.synthetic).map(a=>({id:accountId(a),sourceId:a.sourceId,code:a.code,final:a.final,name:a.name,signKnown:a.signKnown})),
        snapshot:clone({balance,movement,company,period,periodLabel,reviews:ownReviews})};
      next.closings=[closing,...next.closings.filter(c=>normalizeText(c.company)!==normalizeText(company)||c.period!==period)];commit(next);return clone(closing);
    },
    restoreClosing(id){
      const closing=state.closings.find(c=>c.id===id);if(!closing?.snapshot)throw Error('Este registro antigo contém apenas saldos de comparação e não pode ser reaberto.');
      const next=clone(state);next.reviews={...next.reviews,...closing.snapshot.reviews};commit(next);return clone(closing.snapshot);
    },
    clearClosings(){const next=clone(state);next.closings=[];commit(next);},
  };
}

export function getReview(state,company,code,accounts=[]) {
  const exact=state.reviews?.[reviewKey(company,code)];if(exact)return exact;
  const key=legacyKey(`${company||'empresa'}|${code}`);
  if(!state.legacyReviews?.[key])return null;
  const matches=accounts.filter(a=>legacyKey(`${company||'empresa'}|${a.code}`)===key);
  return matches.length===1?state.legacyReviews?.[key]??null:null;
}

export function previousClosing(closings,company,period) {
  const current=parsePeriod(period);
  return closings.filter(c=>normalizeText(c.company)===normalizeText(company)
    &&c.period!==period&&(current?!!parsePeriod(c.period)&&parsePeriod(c.period)<current:true))
    .sort((a,b)=>(parsePeriod(b.period)||'').localeCompare(parsePeriod(a.period)||'')||b.at-a.at)[0]??null;
}

export function compareClosing(balance,previous) {
  if(!balance||!previous)return null;
  const current=balance.accounts.filter(a=>!a.synthetic),prior=[];
  for(const row of previous.rows||[]) {
    if(previous.legacy){const matches=current.filter(a=>legacyKey(a.code)===row.k);if(matches.length===1)prior.push({id:accountId(matches[0]),sourceId:matches[0].sourceId,code:matches[0].code,name:row.d,final:Math.round(row.f*100),signKnown:true})}
    else prior.push(row);
  }
  const changed=[],added=[],removed=[],unverified=[];
  for(const {balance:a,movement:old} of pairAccounts(current,prior)){
    if(!a){removed.push(old);continue}if(!old){added.push(a);continue}
    if(!a.signKnown||old.signKnown===false){unverified.push(a);continue}
    const difference=a.final-old.final;if(!Number.isSafeInteger(difference)){unverified.push(a);continue}
    if(difference!==0)changed.push({id:accountId(a),code:a.code,name:a.name,old:old.final,current:a.final,difference,percent:old.final?difference/Math.abs(old.final):null});
  }
  changed.sort((a,b)=>Math.abs(b.difference)-Math.abs(a.difference));return {previous,changed,added,removed,unverified};
}
