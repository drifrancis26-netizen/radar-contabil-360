export function monthlyResult(report, period, { multiplier = null } = {}) {
  if (!report || report.kind !== 'movement') return { value: null, explicit: null, recomposed: null, difference: null, status: 'review' };
  const reported = report.results?.[period];
  // Na linha de resultado, saldo C é lucro e saldo D é prejuízo.
  // Sem marcador, preservar o sinal econômico informado, sem aplicar
  // automaticamente a convenção dos movimentos das contas.
  const explicit = reported ? reported.cents * (reported.marked ? -1 : 1) : null;
  const leaves = report.accounts.filter(a => !a.synthetic);
  const resultAccounts = leaves.filter(a => ['revenue', 'cost', 'expense'].includes(a.group));
  const available = resultAccounts.length > 0 && leaves.every(a => a.group)
    && resultAccounts.every(a => Number.isSafeInteger(a.movements[period])
      && (a.markedPeriods?.[period] || multiplier === 1 || multiplier === -1 || a.movements[period] === 0));
  // Canonical: débitos positivos, créditos negativos. Lucro é o inverso
  // da soma assinada das contas de resultado, incluindo estornos e deduções.
  const exact = available ? -resultAccounts.reduce((sum, a) => sum
    + BigInt(a.movements[period]) * BigInt(a.markedPeriods?.[period] ? 1 : multiplier ?? 1), 0n) : null;
  const recomposed = exact !== null && exact <= BigInt(Number.MAX_SAFE_INTEGER) && exact >= -BigInt(Number.MAX_SAFE_INTEGER) ? Number(exact) : null;
  const candidateDifference = explicit !== null && recomposed !== null ? explicit - recomposed : null;
  const difference = Number.isSafeInteger(candidateDifference) ? candidateDifference : null;
  const status = candidateDifference !== null && difference === null ? 'review' : difference !== null ? (difference === 0 ? 'matched' : 'divergent')
    : recomposed !== null ? 'recomposed' : 'review';
  return { explicit, recomposed, difference, value: explicit ?? recomposed, status };
}

export function largestBalances(report, limit = 8) {
  if (report?.kind !== 'balance') return [];
  return report.accounts.filter(a => !a.synthetic && a.signKnown)
    .sort((a, b) => Math.abs(b.final) - Math.abs(a.final))
    .slice(0, limit).map(a => ({ label: a.name, value: a.final, code: a.code, id: a.id ?? a.code }));
}
