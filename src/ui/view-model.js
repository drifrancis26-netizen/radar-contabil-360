import { analyzeNature } from '../core/accounting/accounts.js';
import { inferMovementConvention, reconcile } from '../core/reconciliation/reconcile.js';
import { largestBalances, monthlyResult } from '../core/analytics/analysis.js';

export function createViewModel(balance, movement) {
  const period = balance?.period ?? movement?.periods.at(-1) ?? null;
  const multiplier = inferMovementConvention(balance, movement, period);
  const reconciliation = new Map(reconcile(balance, movement, { period }).map(a => [a.code, a]));
  const balances = new Map((balance?.accounts ?? []).map(a => [a.code, a]));
  const movements = new Map((movement?.accounts ?? []).map(a => [a.code, a]));
  const rows = [...new Set([...balances.keys(), ...movements.keys()])].map(code => {
    const b = balances.get(code), m = movements.get(code);
    return { code, name: b?.name ?? m.name, balance: b, movement: m,
      nature: b ? analyzeNature(b) : null, reconciliation: reconciliation.get(code) };
  });
  const pending = rows.filter(row => !row.balance || ['review', 'inverted'].includes(row.nature?.status)
    || ['divergent', 'review', 'missing-balance', 'missing-movement'].includes(row.reconciliation?.status)).length;
  return { balance, movement, period, rows, pending, result: monthlyResult(movement, period, { multiplier }),
    chartItems: largestBalances(balance), warnings: [...(balance?.warnings ?? []), ...(movement?.warnings ?? [])],
    matched: rows.filter(a => a.reconciliation?.status === 'matched').length };
}
