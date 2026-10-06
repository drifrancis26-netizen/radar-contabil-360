import '../../docs/reference/production-2026-10-06/style.css';
import { Chart, registerables } from 'chart.js';
import * as XLSX from 'xlsx';
import { ReportError } from '../core/parser/report.js';
import { loadReportFile } from './upload.js';
import { buildDashboard } from '../core/analytics/dashboard.js';
import { createLocalStore, reviewKey, getReview } from '../storage/local.js';
import { buildExportWorkbook } from '../export/workbook.js';
import { renderProShell } from './pro-shell.js';
import { topBalanceConfig, monthlyChartConfig } from './pro-charts.js';
import { money, escapeHtml, periodLabel } from './shell.js';

Chart.register(...registerables);

const esc = value => escapeHtml(value);
const fmt = value => value === null || value === undefined ? '—' : money(value);
const pct = value => value === null || value === undefined ? '—' : `${Number(value).toLocaleString('pt-BR',{maximumFractionDigits:1})}%`;
const compact = value => value === null || value === undefined ? '—' : money(value);
const statusLabel = status => ({matched:'FECHA',divergent:'REVISAR',review:'REVISAR','missing-balance':'SEM BALANCETE','missing-movement':'SEM COMPARATIVO'}[status] || '—');
const natureLabel = status => ({ok:'OK',inverted:'POSSÍVEL CONTA VIRADA',exception:'EXCEÇÃO VALIDADA',review:'REVISAR'}[status] || '—');

function setVisible(root, active) {
  for (const id of ['dashboard','contas','pendencias','conciliacao','mudancas','relatorio','salvos']) root.querySelector(`#${id}`).classList.toggle('hidden', id !== active);
  root.querySelectorAll('.tab').forEach(button => button.classList.toggle('on', button.dataset.tab === active));
}

export function mountProApplication(root, { storage = window.localStorage } = {}) {
  root.innerHTML = renderProShell();
  const store = createLocalStore(storage);
  const saved = store.read();
  const state = { balance: null, movement: null, company: '', period: '', reviews: saved.reviews, closings: saved.closings, legacyReviews: saved.legacyReviews };
  const charts = new Map();
  let current = null;
  const destroyCharts = () => { for (const chart of charts.values()) chart.destroy(); charts.clear(); };
  const model = () => buildDashboard(state.balance, state.movement, { company: state.company, period: state.period || state.balance?.period, reviews: state.reviews, closings: state.closings, legacyReviews: state.legacyReviews });
  const updateText = (selector, html) => { const element = root.querySelector(selector); if (element) element.innerHTML = html; };
  const safeName = account => esc(account?.name || 'Conta sem descrição');

  function renderCharts(data) {
    destroyCharts();
    if (data.composition.length) {
      charts.set('balance', new Chart(root.querySelector('#balanceGroupChart'), { type:'doughnut', data:{ labels:data.composition.map(x=>x.label), datasets:[{ data:data.composition.map(x=>Math.abs(x.value/100)), borderWidth:0 }] }, options:{responsive:true,maintainAspectRatio:false,plugins:{legend:{position:'right',labels:{boxWidth:11,usePointStyle:true}}}} }));
    }
    if (data.topBalances.length) {
      charts.set('top', new Chart(root.querySelector('#topBalanceChart'), topBalanceConfig(data.topBalances, (_event, elements) => { if (elements[0]) openAccount(data.accounts.find(a => a.id === data.topBalances[elements[0].index].id)); })));
    }
    if (data.monthly.length) {
      charts.set('revenue', new Chart(root.querySelector('#revCostChart'), monthlyChartConfig(data.monthly, 'revenue')));
      charts.set('result', new Chart(root.querySelector('#resultChart'), monthlyChartConfig(data.monthly, 'result')));
    }
  }

  function renderDashboard(data) {
    const modeNotice = data.balance && data.movement
      ? '<div class="notice success"><b>Análise completa ativa.</b> Balancete = saldo e natureza; Comparativo = histórico e conciliação.</div>'
      : data.balance ? '<div class="notice"><b>Balancete carregado.</b> Carregue o Comparativo para completar o histórico.</div>'
      : data.movement ? '<div class="notice warn"><b>Somente Comparativo carregado.</b> Conta virada e natureza aguardam o Balancete.</div>' : '';
    updateText('#modeNotice', modeNotice + data.warnings.map(warning => `<div class="notice warn">${esc(warning)}</div>`).join(''));
    updateText('#kpis', data.kpis.map(item => `<div class="kpi"><div class="l">${esc(item.label)}</div><div class="v">${item.ratio ? (item.value === null ? '—' : `${Number(item.value).toLocaleString('pt-BR',{maximumFractionDigits:2})}x`) : compact(item.value)}</div><div class="s">${esc(item.source)}</div></div>`).join(''));
    const scores = [['Qualidade contábil',data.scores.quality],['Consistência',data.scores.consistency],['Cobertura histórica',data.scores.history]];
    updateText('#scoreGrid', scores.map(([label,value]) => `<div class="scorecard"><div class="n">${value === null ? '—' : `${value}/100`}</div><div><div class="l">${esc(label)}</div><div class="bar"><i style="width:${value ?? 0}%"></i></div></div></div>`).join(''));
    root.querySelector('#score').textContent = data.scores.overall === null ? '—' : data.scores.overall;
    root.querySelector('#health').textContent = data.scores.overall === null ? (data.balance || data.movement ? 'Aguardando dados' : 'Aguardando arquivos') : data.scores.overall >= 82 ? 'Poucos alertas' : data.scores.overall >= 65 ? 'Atenção' : 'Revisar indicadores';
    root.querySelector('#heroTitle').textContent = state.company || data.company || 'Análise contábil simples, direta e útil.';
    root.querySelector('#headerSub').textContent = state.period || data.period || 'Balancete principal • Comparativo histórico';
    updateText('#executive', `<div class="notice success"><b>Resumo automático:</b> ${esc(data.executive)}</div>`);
    renderCharts(data);
  }

  function renderAccounts(data) {
    const search = root.querySelector('#search').value.trim().toLocaleLowerCase();
    const type = root.querySelector('#typeFilter').value, status = root.querySelector('#statusFilter').value, group = root.querySelector('#groupFilter').value;
    const rows = data.accounts.filter(account => {
      if (search && !`${account.code} ${account.sourceCode} ${account.name}`.toLocaleLowerCase().includes(search)) return false;
      if (type === 'synthetic' && !account.synthetic) return false;
      if (type === 'analytic' && account.synthetic) return false;
      if (group && account.code.split('.')[0] !== group) return false;
      const accountStatus = !account.balance ? 'nobal' : account.nature?.status === 'inverted' ? 'turned' : 'normal';
      return !status || status === accountStatus;
    });
    const headings = ['Código','Classificação','Descrição','Natureza','Status','Revisão','Saldo anterior','Débitos','Créditos','Saldo final','Conciliação','Histórico'];
    const body = rows.map(account => {
      const expected = {asset:'Devedora',expense:'Devedora',cost:'Devedora',revenue:'Credora',liability:'Credora',equity:'Credora'}[account.balance?.group];
      const nature = !account.balance ? '—' : account.nature?.status === 'exception' ? 'Exceção' : expected || 'Revisar';
      return `<tr data-account-code="${esc(account.code)}" data-account-id="${esc(account.id)}" class="row ${account.synthetic?'syn ':''}${account.nature?.status==='inverted'?'turned ':''}${account.reconciliation?.status==='divergent'?'diff':''}">
        <td>${esc(account.sourceCode || account.code)}</td><td>${esc(account.code)}</td>
        <td class="desc">${'　'.repeat(Math.max(0,account.depth-1))}${safeName(account)}${account.synthetic?' <span class="badge syn">SINTÉTICA</span>':''}</td>
        <td>${nature}</td><td><span class="badge ${account.nature?.status==='inverted'?'bad':account.nature?.status==='exception'?'info':account.nature?.status==='review'?'warn':'ok'}">${natureLabel(account.nature?.status)}</span></td>
        <td><span class="badge review">${esc(account.review.status).toUpperCase()}</span></td>
        <td class="num">${fmt(account.balance?.opening)}</td><td class="num">${fmt(account.balance?.debit)}</td><td class="num">${fmt(account.balance?.credit)}</td><td class="num">${fmt(account.balance?.final)}</td>
        <td>${account.reconciliation ? `<span class="badge ${account.reconciliation.status==='matched'?'ok':'warn'}">${statusLabel(account.reconciliation.status)}${account.reconciliation.status==='divergent' ? ` ${fmt(account.reconciliation.difference)}` : ''}</span>` : '—'}</td>
        <td>${account.movement ? `<span class="badge info">${data.movement.periods.length} meses</span>` : '—'}</td></tr>`;
    }).join('');
    updateText('#accounts', `<div class="tablewrap"><table><thead><tr>${headings.map((label,i)=>`<th class="${i>5&&i<10?'num':''}">${label}</th>`).join('')}</tr></thead><tbody>${body}</tbody></table></div>`);
    root.querySelectorAll('#accounts tr[data-account-id]').forEach(row => row.addEventListener('click', () => openAccount(data.accounts.find(account => account.id === row.dataset.accountId))));
    const groups = [...new Set(data.accounts.map(account => account.code.split('.')[0]).filter(Boolean))].sort();
    root.querySelector('#groupFilter').innerHTML = '<option value="">Todos os grupos</option>' + groups.map(group => `<option value="${esc(group)}">Grupo ${esc(group)}</option>`).join('');
    root.querySelector('#groupFilter').value = group;
  }

  function renderPending(data) {
    const counts = ['Possível conta virada','Divergência','Corrigir'].map(type => [type, data.pending.filter(item => item.type === type).length]);
    updateText('#pendingSummary', `<div class="pendinggrid">${counts.map(([label,value]) => `<div class="pendingcard"><div class="n">${value}</div><div class="l">${label}</div></div>`).join('')}</div>`);
    updateText('#pendingTable', data.pending.length ? `<div class="tablewrap" style="margin-top:14px"><table><thead><tr><th>Tipo</th><th>Classificação</th><th>Conta</th><th>Detalhe</th><th>Revisão</th></tr></thead><tbody>${data.pending.map(item => `<tr><td>${esc(item.type)}</td><td>${esc(item.account?.code || item.period || '')}</td><td class="desc">${safeName(item.account)}</td><td>${esc(item.detail)}</td><td>${esc(item.account?.review.status || 'Pendente')}</td></tr>`).join('')}</tbody></table></div>` : '<div class="empty">Nenhuma pendência encontrada.</div>');
  }

  function renderReconciliation(data) {
    if (!data.balance || !data.movement) { updateText('#reconSummary','<div class="notice warn">Carregue os dois arquivos para ativar a conciliação.</div>'); updateText('#reconTable',''); return; }
    const matched=data.reconciliation.filter(item=>item.status==='matched').length, divergent=data.reconciliation.filter(item=>item.status==='divergent').length, reviewed=data.reconciliation.length;
    updateText('#reconSummary', `<div class="summarygrid"><div class="summary"><div class="l">Contas que fecham</div><div class="v">${matched}</div></div><div class="summary"><div class="l">Divergentes</div><div class="v">${divergent}</div></div><div class="summary"><div class="l">Cobertura</div><div class="v">${reviewed ? pct(reviewed / Math.max(1,data.balance.accounts.filter(a=>!a.synthetic).length) * 100) : '—'}</div></div></div>`);
    updateText('#reconTable', `<div class="tablewrap"><table><thead><tr><th>Conta</th><th class="num">Variação do saldo</th><th class="num">Movimento</th><th class="num">Diferença</th><th>Status</th></tr></thead><tbody>${data.reconciliation.map(item=>`<tr><td class="desc">${esc(item.name)}</td><td class="num">${fmt(item.variation)}</td><td class="num">${fmt(item.movement)}</td><td class="num">${fmt(item.difference)}</td><td><span class="badge ${item.status==='matched'?'ok':'warn'}">${statusLabel(item.status)}</span></td></tr>`).join('')}</tbody></table></div>`);
  }

  function renderChanges(data) {
    if (!data.balance) { updateText('#changes','<div class="empty">Carregue o Balancete.</div>'); return; }
    if (!data.changes) { updateText('#changes','<div class="notice">Salve este fechamento para comparar automaticamente com a próxima competência.</div>'); return; }
    updateText('#changes', `<div class="notice success"><b>Comparando com ${esc(data.changes.previous.periodLabel || data.changes.previous.period)}.</b> As alterações estão ordenadas pelas maiores diferenças.</div><div class="summarygrid"><div class="summary"><div class="l">Contas alteradas</div><div class="v">${data.changes.changed.length}</div></div><div class="summary"><div class="l">Novas</div><div class="v">${data.changes.added.length}</div></div><div class="summary"><div class="l">Removidas</div><div class="v">${data.changes.removed.length}</div></div></div>${data.changes.changed.length ? `<div class="tablewrap" style="margin-top:12px"><table><thead><tr><th>Conta</th><th class="num">Anterior</th><th class="num">Atual</th><th class="num">Diferença</th><th class="num">%</th></tr></thead><tbody>${data.changes.changed.slice(0,120).map(item=>`<tr><td class="desc">${esc(item.name)}</td><td class="num">${fmt(item.old)}</td><td class="num">${fmt(item.current)}</td><td class="num">${fmt(item.difference)}</td><td class="num">${item.percent===null?'—':pct(item.percent*100)}</td></tr>`).join('')}</tbody></table></div>` : ''}`);
  }

  function renderReport(data) {
    updateText('#reportContent', `<div class="report"><div class="sub">RADAR CONTÁBIL 360 PRO</div><h1>${esc(state.company || data.company || 'Empresa')}</h1><p>${esc(state.period || data.period || '')}</p><h2>Resumo executivo</h2><p>${esc(data.executive)}</p><div class="reportgrid">${[['Qualidade contábil',data.scores.quality],['Consistência',data.scores.consistency],['Cobertura histórica',data.scores.history],['Liquidez corrente',data.finance.ratio === null ? null : `${data.finance.ratio.toLocaleString('pt-BR',{maximumFractionDigits:2})}x`]].map(([label,value])=>`<div class="reportkpi">${esc(label)}<b>${value === null ? '—' : typeof value === 'number' ? `${value}/100` : esc(value)}</b></div>`).join('')}</div><h2>Pendências</h2>${data.pending.length ? data.pending.slice(0,12).map(item=>`<p><b>${esc(item.type)}:</b> ${safeName(item.account)} — ${esc(item.detail)}</p>`).join('') : '<p>Nenhuma pendência automática encontrada.</p>'}<p class="sub">Relatório de apoio gerencial. Validar conclusões materiais com razão e documentação suporte.</p></div>`);
  }

  function renderSaved(data) {
    updateText('#savedList', state.closings.length ? state.closings.map(closing => `<div class="hist"><div><b>${esc(closing.company)}</b><div class="sub">${esc(closing.periodLabel || closing.period)} • ${closing.rows.length} contas</div></div><div>${new Date(closing.at).toLocaleDateString('pt-BR')}</div></div>`).join('') : '<div class="empty">Nenhum fechamento salvo neste navegador.</div>');
  }

  function openAccount(account) {
    if (!account) return; current = account; const review = account.review || {};
    root.querySelector('#drawerTitle').textContent = account.name; root.querySelector('#drawerSub').textContent = `Código ${account.sourceCode || account.code} • Classificação ${account.code}`;
    root.querySelector('#drawerBadge').innerHTML = account.nature ? `<span class="badge ${account.nature.status==='inverted'?'bad':account.nature.status==='exception'?'info':'ok'}">${natureLabel(account.nature.status)}</span>` : '<span class="badge warn">SEM BALANCETE</span>';
    root.querySelector('#drawerStats').innerHTML = [['Saldo anterior',fmt(account.balance?.opening)],['Débitos',fmt(account.balance?.debit)],['Créditos',fmt(account.balance?.credit)],['Saldo final',fmt(account.balance?.final)],['Natureza',account.nature?.message || 'Exige Balancete'],['Conciliação',account.reconciliation ? statusLabel(account.reconciliation.status) : '—']].map(([label,value])=>`<div class="mini"><div class="l">${label}</div><div class="v">${esc(value)}</div></div>`).join('');
    root.querySelector('#drawerAnalysis').innerHTML = `<div class="notice ${account.nature?.status==='inverted'?'danger':account.nature?.status==='exception'?'':'success'}"><b>Diagnóstico:</b> ${esc(account.nature?.message || 'Conta sem Balancete vinculado.')}</div>`;
    root.querySelector('#reviewStatus').value = review.status || 'Pendente'; root.querySelector('#reviewNote').value = review.note || ''; root.querySelector('#natureException').checked = !!review.exception;
    root.querySelector('#drawer').classList.add('on'); root.querySelector('#drawer').setAttribute('aria-hidden','false'); root.querySelector('#backdrop').classList.add('on');
  }
  function closeDrawer() { current=null; root.querySelector('#drawer').classList.remove('on'); root.querySelector('#drawer').setAttribute('aria-hidden','true'); root.querySelector('#backdrop').classList.remove('on'); }

  function render() { const data=model(); renderDashboard(data); renderAccounts(data); renderPending(data); renderReconciliation(data); renderChanges(data); renderReport(data); renderSaved(data); root.querySelector('#saveClosing').disabled=!data.balance; root.querySelector('#exportXlsx').disabled=!(data.balance||data.movement); }
  function handleFile(kind,file) {
    if (!file) return; const main=kind==='balance', status=root.querySelector(main?'#balStatus':'#compStatus'), box=root.querySelector(main?'#balBox':'#compBox'); status.textContent='Lendo arquivo…'; status.className='statusline';
    loadReportFile(file,kind).then(report=>{ state[kind]=report; state.company ||= report.meta?.company || ''; state.period ||= report.period || ''; status.textContent=`Reconhecido: ${report.accounts.length} linhas • ${kind==='balance'?'balancete':'comparativo'}`; status.className='statusline ok'; box.classList.add('ready'); root.querySelector('#company').value=state.company; root.querySelector('#period').value=state.period; root.querySelector('#msg').textContent='Arquivo carregado com sucesso.';root.querySelector('#msg').className='msg ok';render(); }).catch(error=>{status.textContent=`Erro: ${error instanceof ReportError?error.message:'Não foi possível processar o relatório.'}`;status.className='statusline err';box.classList.remove('ready');root.querySelector('#msg').textContent=status.textContent;root.querySelector('#msg').className='msg err';});
  }
  root.querySelector('#balFile').addEventListener('change',event=>handleFile('balance',event.target.files?.[0])); root.querySelector('#compFile').addEventListener('change',event=>handleFile('movement',event.target.files?.[0]));
  root.querySelectorAll('.tab').forEach(button=>button.addEventListener('click',()=>{setVisible(root,button.dataset.tab);if(button.dataset.tab==='dashboard')renderCharts(model());}));
  root.querySelector('#search').addEventListener('input',()=>renderAccounts(model())); root.querySelector('#typeFilter').addEventListener('change',()=>renderAccounts(model())); root.querySelector('#statusFilter').addEventListener('change',()=>renderAccounts(model())); root.querySelector('#groupFilter').addEventListener('change',()=>renderAccounts(model()));
  root.querySelector('#company').addEventListener('input',event=>{state.company=event.target.value;render();}); root.querySelector('#period').addEventListener('input',event=>{state.period=event.target.value;render();});
  root.querySelector('#clearFiles').addEventListener('click',()=>{state.balance=null;state.movement=null;root.querySelector('#balFile').value='';root.querySelector('#compFile').value='';root.querySelector('#balStatus').textContent='Nenhum balancete carregado.';root.querySelector('#compStatus').textContent='Nenhum comparativo carregado.';root.querySelector('#msg').textContent='Arquivos removidos.';render();});
  root.querySelector('#saveReview').addEventListener('click',()=>{if(!current)return;try{store.saveReview(state.company,current.id,{status:root.querySelector('#reviewStatus').value,note:root.querySelector('#reviewNote').value.trim(),exception:root.querySelector('#natureException').checked});const saved=store.read();state.reviews=saved.reviews;root.querySelector('#reviewSaved').textContent='Salvo';render();openAccount(model().accounts.find(account=>account.id===current.id));}catch(error){root.querySelector('#reviewSaved').textContent=error.message;}});
  root.querySelector('#closeDrawer').addEventListener('click',closeDrawer); root.querySelector('#backdrop').addEventListener('click',closeDrawer);
  root.querySelector('#saveClosing').addEventListener('click',()=>{try{store.saveClosing({company:state.company||model().company,period:state.period||model().period,balance:state.balance,movement:state.movement});const saved=store.read();state.closings=saved.closings;root.querySelector('#msg').textContent='Fechamento salvo para a próxima comparação.';root.querySelector('#msg').className='msg ok';render();}catch(error){root.querySelector('#msg').textContent=error.message;root.querySelector('#msg').className='msg err';}});
  root.querySelector('#clearSaved').addEventListener('click',()=>{try{store.clearClosings();state.closings=[];render();}catch(error){root.querySelector('#msg').textContent=error.message;}});
  root.querySelector('#exportXlsx').addEventListener('click',()=>{const workbook=buildExportWorkbook(model());XLSX.writeFile(workbook,`Radar_Contabil_${(state.company||'empresa').normalize('NFD').replace(/[^a-zA-Z0-9]/g,'_')}.xlsx`);});
  root.querySelector('#printBtn').addEventListener('click',()=>window.print()); root.querySelector('#presentationBtn').addEventListener('click',()=>{document.body.classList.toggle('presentation');root.querySelector('#presentationBtn').textContent=document.body.classList.contains('presentation')?'Sair do modo cliente':'Modo cliente';});
  render(); return ()=>{destroyCharts();};
}
