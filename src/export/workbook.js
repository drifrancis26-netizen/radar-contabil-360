import * as XLSX from 'xlsx';

const amount=value=>Number.isSafeInteger(value)?value/100:null;
export function buildExportWorkbook(model) {
  const wb=XLSX.utils.book_new();
  const append=(name,rows)=>XLSX.utils.book_append_sheet(wb,XLSX.utils.json_to_sheet(rows),name);
  XLSX.utils.book_append_sheet(wb,XLSX.utils.aoa_to_sheet([['Empresa',model.company],['Período',model.period||''],['Índice analítico',model.scores.overall],['Resumo',model.executive]]),'Resumo');
  append('Pendencias',model.pending.map(p=>({Tipo:p.type,Classificacao:p.account?.code||'',Conta:p.account?.name||p.period,Detalhe:p.detail,Revisao:p.account?.review.status||''})));
  if(model.balance)append('Balancete',model.accounts.filter(a=>a.balance).map(a=>({Codigo:a.sourceCode,Classificacao:a.code,Descricao:a.name,SaldoAnterior:a.balance.openingKnown?amount(a.balance.opening):null,Debitos:amount(a.balance.debit),Creditos:amount(a.balance.credit),SaldoFinal:a.balance.signKnown?amount(a.balance.final):null,SaldoOriginal:String(a.balance.raw.final),Status:a.nature.status,Revisao:a.review.status})));
  if(model.reconciliation.length)append('Conciliacao',model.reconciliation.map(r=>({Codigo:r.sourceCode,Classificacao:r.code,Conta:r.name,VariacaoSaldo:amount(r.variation),Movimento:amount(r.movement),Diferenca:amount(r.difference),Status:r.status})));
  if(model.movement)append('Comparativo',model.accounts.filter(a=>a.movement).map(a=>({Codigo:a.sourceCode,Classificacao:a.code,Conta:a.name,...Object.fromEntries(model.movement.periods.map(p=>[p,amount(a.movement.movements[p])]))})));
  if(model.monthly.length)append('Resultados',model.monthly.map(m=>{
    const exercise=model.movement.exerciseResults?.[m.period];
    return {Periodo:m.period,Resultado:amount(m.result.value),Informado:amount(m.result.explicit),Recomposto:amount(m.result.recomposed),Diferenca:amount(m.result.difference),Status:m.result.status,AcumuladoExercicio:exercise?amount(exercise.cents*(exercise.marked?-1:1)):null};
  }));
  append('Revisoes',model.accounts.map(a=>({Codigo:a.sourceCode,Classificacao:a.code,Conta:a.name,Status:a.review.status,Observacao:a.review.note,Excecao:a.review.exception?'Sim':'Não'})));
  if(model.changes)append('Variacoes',model.changes.changed.map(c=>({Conta:c.name,Anterior:amount(c.old),Atual:amount(c.current),Diferenca:amount(c.difference),Percentual:c.percent})));
  return wb;
}
