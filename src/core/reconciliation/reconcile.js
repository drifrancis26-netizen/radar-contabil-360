// Um mês do Comparativo precisa corresponder à competência do Balancete.
// Inferência exige igualdade exata em centavos, não aproximação pela maioria.
function movementFor(balance, account, period) {
  const range=balance.periodRange;
  if(range&&!range.wholeMonths)return null;
  const periods=range?.periods??[period];
  if(period!==balance.period||periods.some(p=>!Number.isSafeInteger(account.movements?.[p])))return null;
  const marks=periods.map(p=>!!account.markedPeriods?.[p]);
  if(marks.some(Boolean)&&!marks.every(Boolean))return null;
  const sum=periods.reduce((s,p)=>s+BigInt(account.movements[p]),0n);
  if(sum>BigInt(Number.MAX_SAFE_INTEGER)||sum< -BigInt(Number.MAX_SAFE_INTEGER))return null;
  return {value:Number(sum),marked:marks.every(Boolean)};
}
export function inferMovementConvention(balance, movement, period) {
  if (balance?.kind !== 'balance' || movement?.kind !== 'movement' || !period || period !== balance.period) return null;
  const evidence = new Set();
  for (const { balance: b, movement: m } of pairAccounts(balance.accounts, movement.accounts)) {
    if (!b) continue;
    if (b.synthetic || !b.signKnown || !b.openingKnown || !m) continue;
    const extracted=movementFor(balance,m,period);if(!extracted||extracted.marked)continue;
    const delta = b.final - b.opening;
    const value = extracted.value;
    if (!Number.isSafeInteger(delta) || !delta || !Number.isSafeInteger(value) || !value) continue;
    if (delta === value) evidence.add(1);
    else if (delta === -value) evidence.add(-1);
  }
  return evidence.size === 1 ? [...evidence][0] : null;
}

export function reconcile(balance, movement, { period = balance?.period } = {}) {
  if (balance?.kind !== 'balance' || movement?.kind !== 'movement') return [];
  const multiplier = inferMovementConvention(balance, movement, period);
  return pairAccounts(balance.accounts, movement.accounts).map(({ id, code, balance: b, movement: m }) => {
    const base = { id, code, sourceCode: b?.raw?.code ?? m?.raw?.code ?? code, name: b?.name ?? m.name, variation: null, movement: null, difference: null };
    if (!b) return { ...base, status: 'missing-balance' };
    if (!m) return { ...base, status: 'missing-movement' };
    const extracted=movementFor(balance,m,period);
    const rawMovement = extracted?.value;
    const marked = extracted?.marked;
    if (!period || period !== balance.period || !b.signKnown || !b.openingKnown || !Number.isSafeInteger(rawMovement)
      || (!marked && multiplier === null && rawMovement !== 0)) return { ...base, status: 'review' };
    const variation = b.final - b.opening;
    const normalized = rawMovement * (marked ? 1 : multiplier ?? 1);
    const difference = variation - normalized;
    if (!Number.isSafeInteger(variation) || !Number.isSafeInteger(difference)) return { ...base, status: 'review' };
    return { ...base, variation, movement: normalized, difference, status: difference === 0 ? 'matched' : 'divergent' };
  });
}
import { pairAccounts } from '../accounting/accounts.js';
