export function balanceChartConfig(items) {
  return {
    type: 'bar',
    data: { labels: items.map(a => a.label), datasets: [{
      label: 'Saldo final do Balancete (R$)', data: items.map(a => a.value / 100),
      backgroundColor: items.map(a => a.value < 0 ? '#a25838' : '#174f48'), borderRadius: 5,
    }] },
    options: { responsive: true, maintainAspectRatio: false,
      plugins: { legend: { display: false } },
      scales: { x: { type: 'category', ticks: { autoSkip: false } },
        y: { ticks: { callback: value => new Intl.NumberFormat('pt-BR', {style:'currency',currency:'BRL',maximumFractionDigits:0}).format(value) } } },
    },
  };
}
