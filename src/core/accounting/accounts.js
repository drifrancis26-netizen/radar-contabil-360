export const normalizeText = value => String(value ?? '').normalize('NFD')
  .replace(/[\u0300-\u036f]/g, '').trim().toLowerCase().replace(/\s+/g, ' ');

const groups = {
  ativo: 'asset', passivo: 'liability', 'patrimonio liquido': 'equity',
  receita: 'revenue', receitas: 'revenue', custo: 'cost', custos: 'cost',
  despesa: 'expense', despesas: 'expense', 'custos e despesas': 'expense',
  'contas de resultado - receitas': 'revenue',
  'contas de resultados - receitas': 'revenue',
  'contas de resultado - custos e despesas': 'expense',
  'contas de resultados - custos e despesas': 'expense',
};
export function classifyGroup(value) {
  const text = normalizeText(value);
  if (Object.values(groups).includes(text)) return text;
  return groups[text] ?? null;
}

// Delimitadores importam: 1 não é ancestral de 10, e códigos sem estrutura
// não recebem uma hierarquia inventada por prefixo numérico.
export function buildHierarchy(accounts) {
  const rows = accounts.map(a => ({ ...a, parentCode: null, parentId: null, synthetic: a.synthetic === true }));
  const byCode = new Map();
  for (const row of rows) byCode.set(row.code, [...(byCode.get(row.code) ?? []), row]);
  for (const row of rows) {
    const parts = row.code.split('.');
    while (parts.length > 1) {
      parts.pop();
      const parents = byCode.get(parts.join('.'));
      if (parents) {
        row.parentCode = parts.join('.');
        row.parentId = parents.length === 1 ? accountId(parents[0]) : null;
        for (const parent of parents) parent.synthetic = true;
        break;
      }
    }
  }
  const groupFor = row => {
    const own = row.group ?? classifyGroup(row.name);
    if (own || !row.parentCode) return own;
    const groups = (byCode.get(row.parentCode) ?? []).map(groupFor);
    return groups.length && groups[0] && groups.every(group => group === groups[0]) ? groups[0] : null;
  };
  for (const row of rows) row.group = groupFor(row);
  return rows;
}

export const accountId = account => account.id ?? account.code;

// Match unique classifications as before. Repeated classifications require
// the same reduced ERP code; never choose one of the accounts arbitrarily.
export function pairAccounts(balances = [], movements = []) {
  const group = accounts => {
    const map = new Map();
    for (const account of accounts) map.set(account.code, [...(map.get(account.code) ?? []), account]);
    return map;
  };
  const bMap = group(balances), mMap = group(movements), pairs = [];
  for (const code of new Set([...bMap.keys(), ...mMap.keys()])) {
    const b = bMap.get(code) ?? [], m = mMap.get(code) ?? [];
    if (b.length <= 1 && m.length <= 1) {
      pairs.push({ id: accountId(b[0] ?? m[0]), code, balance: b[0], movement: m[0] });
      continue;
    }
    const remaining = new Set(m);
    for (const balance of b) {
      const matches = m.filter(account => balance.sourceId && account.sourceId === balance.sourceId);
      const movement = matches.length === 1 ? matches[0] : undefined;
      if (movement) remaining.delete(movement);
      pairs.push({ id: accountId(balance), code, balance, movement });
    }
    for (const movement of remaining) pairs.push({ id: accountId(movement), code, movement });
  }
  return pairs;
}

const exceptions = [
  /depreciacao acumulada/, /amortizacao acumulada/, /perdas estimadas/,
  /provis(?:ao|oes) redutor/, /deduc(?:ao|oes) (?:da|de) receita/,
  /capital a integralizar/, /ajustes? de avaliacao/,
  /exaustao acumulada/, /provis(?:ao|oes) para perdas?/, /\(-\)/,
];

export function analyzeNature(account) {
  if (account.kind !== 'balance') {
    return { status: 'not-applicable', message: 'Movimento histórico; natureza exige saldo do Balancete.' };
  }
  if (account.validatedException || exceptions.some(rule => rule.test(normalizeText(account.name)))) {
    return { status: 'exception', message: 'Redutora ou exceção de natureza; revisar conforme o plano de contas.' };
  }
  const expected = { asset: 1, expense: 1, cost: 1, liability: -1, equity: -1, revenue: -1 }[account.group];
  if (!expected || !account.signKnown || !Number.isSafeInteger(account.final)) {
    return { status: 'review', message: 'Revisar classificação ou convenção de sinal do Balancete.' };
  }
  const inverted = account.final !== 0 && Math.sign(account.final) !== expected;
  return inverted
    ? { status: 'inverted', message: 'Possível conta virada no Balancete; revisar natureza e exceções.' }
    : { status: 'ok', message: 'Saldo compatível com a natureza esperada.' };
}
