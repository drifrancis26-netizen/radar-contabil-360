/* v1.0.3: workspaces by company, without altering proven accounting engines. */
(function(){'use strict';
const nav={
 reconcile:[['overview','Visão geral','layout-dashboard'],['banks','Contas bancárias','landmark'],['bank','Extratos bancários','arrow-left-right'],['finance','Relatórios financeiros','file-spreadsheet'],['payroll','Líquidos da folha','users'],['support','Comprovantes e SIEG','files'],['dominio','Entradas e saídas (sistema contábil)','file-spreadsheet'],['match','Confronto e pendências','git-compare-arrows']],
 audit:[['balance','Balancete e alertas','file-chart-column'],['movement','Movimentação mensal','chart-no-axes-combined'],['imports','Importar e comparar','folder-input']],
 fiscal:[['fiscal','Conferência Fiscal × Contábil','list-check']]
};
let pane='banks',auditPane='balance',financeChecked=null,companyAtInspection='';
const root=document.querySelector('.shell'),side=document.getElementById('moduleNav');
function icon(name){const shapes={overview:'▦',banks:'▤',bank:'⇄',finance:'▥',payroll:'♧',support:'▣',dominio:'▥',match:'≋',balance:'▤',movement:'↗',imports:'⇧',fiscal:'≋'};return shapes[name]||'•'}
/* v1.4: voltar leva ao painel da empresa (as ferramentas), não à visão geral antiga */function goHome(){let c='';try{c=new URLSearchParams(location.search).get('c')||localStorage.getItem('dmf_company_selected')||''}catch(e){}if(c)location.href='/empresa?c='+encodeURIComponent(c);else tab('overview')}
function renderNav(module){side.innerHTML=`<div class="v103-caption">${module==='reconcile'?'CONCILIAÇÃO FINANCEIRA':module==='audit'?'RADAR 360°':'CONFERÊNCIA FISCAL'}</div><button class="v103-go-home" type="button" data-home>← Voltar às ferramentas</button>`+nav[module].map(([key,text])=>`<button type="button" class="v103-nav ${(module==='audit'?auditPane:module==='fiscal'?'fiscal':pane)===key?'active':''}" data-modnav="${key}"><span aria-hidden="true">${icon(key)}</span>${text}</button>`).join('');side.querySelector('[data-home]').onclick=goHome;side.querySelectorAll('[data-modnav]').forEach(btn=>btn.onclick=()=>module==='reconcile'?reconPane(btn.dataset.modnav):module==='audit'?(auditPane=btn.dataset.modnav,setAuditPane(auditPane),renderNav('audit')):null)}
function reconPane(type){
 pane=type;const show=type==='overview'?'Home':type==='banks'?'Banks':type==='match'?'Match':type==='support'?'Import':'Import';
 for(const key of ['Home','Banks','Import','Sieg','Match'])document.getElementById('reconPanel'+key)?.classList.toggle('hidden',key!==show);
 if(['bank','finance','payroll','support'].includes(type)){const kind=type;const selector=document.getElementById('fileKind');if(selector&&selector.value!==kind){selector.value=kind;selector.dispatchEvent(new Event('change',{bubbles:true}));}const name={'bank':'Extratos bancários','finance':'Relatórios financeiros','payroll':'Relatório de Líquidos','support':'Documento de suporte'}[type];const title=document.getElementById('uploadForm')?.closest('.box')?.querySelector('h2');if(title)title.textContent='Importar '+name;document.getElementById('financeInspectBtn').classList.toggle('hidden',kind!=='finance');}
 if(type==='overview')loadReadiness();if(type==='match'){loadReadiness();}
 renderNav('reconcile');window.DMFImportFlow?.onPane(type);
}
const originalTab=tab;
tab=function(t){originalTab(t);const shown=document.querySelector('section.active')?.id;
 const isModule=['reconcile','audit','fiscal'].includes(shown);root.classList.toggle('v103-home',!isModule);root.classList.toggle('v103-module',isModule);document.getElementById('headerHome').classList.toggle('hidden',shown==='overview');const note=document.getElementById('planCompanyNote');if(note){note.textContent=company?'Plano vinculado à empresa ativa. Trocar de empresa não apaga o plano nem os documentos anteriores.':'Selecione ou cadastre uma empresa antes de importar o plano.';}
 if(shown==='reconcile'){renderNav('reconcile');reconPane(pane||'overview')}
 if(shown==='audit'){renderNav('audit')}
 if(shown==='fiscal'){renderNav('fiscal')}
 if(shown==='overview'){showOverviewCoverage();}
};
document.getElementById('headerHome').onclick=goHome;
// Navegação fixa entre etapas: preservar empresa ativa e cadastros no SQLite.
const openCompany=()=>tab('company');
const startNewCompany=()=>{
 const form=document.getElementById('companyForm');form?.reset();
 const status=document.getElementById('cnpjStatus');if(status)status.textContent='Nova empresa: a empresa ativa permanece selecionada até salvar este cadastro.';
 document.getElementById('name').value='';document.getElementById('cnpj').value='';
 tab('company');
};
document.getElementById('quickNewCompany').addEventListener('click',startNewCompany);
document.getElementById('planToCompany').addEventListener('click',openCompany);
document.getElementById('planToHome').addEventListener('click',goHome);
document.getElementById('companyToHome').addEventListener('click',goHome);
document.getElementById('companyToPlan').addEventListener('click',()=>tab('plan'));

const oldRefresh=refresh;
refresh=async function(){const result=await oldRefresh();if(result) {const banks=result.banks||[];document.getElementById('bankListSummary').innerHTML=`<h2>Contas bancárias desta empresa (${banks.length})</h2>`+(banks.length?`<div class="result-table"><table><thead><tr><th>Banco</th><th>COMPE</th><th>Agência</th><th>Conta</th><th>Cód. contábil</th></tr></thead><tbody>${banks.map(b=>`<tr><td>${safe(b.name)}</td><td>${safe(b.compe||'Não informado')}</td><td>${safe(b.branch||'Não informado')}</td><td>${safe(b.account_number||'Vínculo pendente')}</td><td>${safe(b.dominio_code||'—')}</td></tr>`).join('')}</tbody></table></div>`:'<div class="empty-state">Nenhuma conta cadastrada. Cadastre uma conta vinculada a uma conta analítica do Plano de Contas.</div>');}window.DMFImportFlow?.refresh();return result;};
async function loadReadiness(){if(!company||!planReady)return;const current=company,box=document.getElementById('reconReadiness');try{const r=await api('/api/v7/company/'+encodeURIComponent(current)+'/readiness');if(current!==company)return;const counts=[['Extratos',r.sources.bank],['Financeiro',r.sources.finance],['Folha',r.sources.payroll],['Documentos',r.sources.support]];
const types={'bank':'Extrato bancário','finance':'Relatório financeiro','payroll':'Folha de pagamento','support':'Suporte documental'};
box.innerHTML=`<div class="v103-readiness-status"><b>${safe(r.readiness)}</b><span>Conciliação integral ainda não comprovada</span></div><div class="v103-stats">${counts.map(([s,n])=>`<div><small>${s}</small><strong>${n}</strong><span>arquivo(s)</span></div>`).join('')}</div><div class="v103-two-col"><div><h3>Competências e arquivos</h3>${Object.entries(r.coverage).flatMap(([k,docs])=>docs.map(d=>`<div class="v103-doc"><strong>${safe(types[k]||k)}</strong><span>${safe(d.file)} · ${safe(d.start||d.periods?.join(', ')||'Período não declarado')}${d.end?' a '+safe(d.end):''} · ${safe(d.count??'—')} registros</span></div>`)).join('')||'<p class="v103-muted">Nenhum arquivo importado nesta empresa.</p>'}</div><div><h3>O que falta para uma conciliação confiável?</h3><ul class="v103-missing">${r.missing.map(x=>`<li>${safe(x)}</li>`).join('')}</ul></div></div><p class="v103-disclaimer">${safe(r.method)} Nenhuma correspondência é automaticamente baixa ou lançamento contábil.</p>`;
}catch(e){box.textContent=e.message;}}
async function showOverviewCoverage(){const card=document.getElementById('v103OverviewCoverage');if(!card||!company||!planReady)return;try{const r=await api('/api/v7/company/'+encodeURIComponent(company)+'/readiness');card.innerHTML=`<h2>Fontes da empresa</h2><p>${safe(r.sources.bank)} extrato(s) · ${safe(r.sources.finance)} relatório(s) financeiro(s) · ${safe(r.sources.payroll)} folha(s) · ${safe(r.sources.support)} comprovante(s).</p><p><b>${safe(r.readiness)}</b> · Não é possível garantir conciliação de 100% sem validar todas as fontes e liquidações.</p>`;}catch(e){card.textContent=e.message;}}
async function loadSiegAndDocs(){const dest=document.getElementById('reconDocuments');if(!company)return;try{const data=await api('/api/v5/company/'+encodeURIComponent(company)+'/documents');dest.innerHTML=(data.documents||[]).filter(d=>['bank','finance','payroll','support'].includes(d.kind)).map(d=>`<div class="v103-doc"><strong>${safe(d.kind)} · ${safe(d.filename)}</strong><span>Importado em ${safe((d.created_at||'').slice(0,16))} · <a href="${safe(d.url)}">Obter original</a></span></div>`).join('')||'<p class="v103-muted">Nenhum documento financeiro ou de suporte arquivado nesta empresa.</p>'; }catch(e){dest.textContent=e.message;}}
const fi=document.getElementById('financeInspectBtn'),res=document.getElementById('financeInspectResults');fi.onclick=async()=>{let f;try{f=formFile('uploadFile');if(document.getElementById('fileKind').value!=='finance')throw Error('Selecione relatório financeiro.');res.innerHTML='<p>Validando estrutura e linhas…</p>';const data=new FormData();data.append('file',f);const r=await api('/api/v7/company/'+encodeURIComponent(company)+'/finance/inspect',{method:'POST',body:data});if(!r.valid){financeChecked=null;res.innerHTML=`<div class="v103-validation"><strong>Importação bloqueada com segurança</strong><p>${safe(r.reason)}</p><p>${safe(r.instructions)}</p>${r.sample?.length?'<details><summary>Prévia bruta das primeiras linhas</summary><pre>'+safe(JSON.stringify(r.sample,null,2))+'</pre></details>':''}</div>`;return;}
window.DMFImportFlow?.preview('finance');companyAtInspection=company;financeChecked={name:f.name,size:f.size,lastModified:f.lastModified,company};res.innerHTML=`<div class="v103-validation ok"><strong>Prévia conferível · ${safe(r.rows_count)} registros</strong><p>${safe(r.instructions)}</p>${r.metadata?.source==='GERENTE_MAX'?`<div class="v103-source-totals"><strong>Gerente MAX · extrato financeiro (não bancário)</strong><span>Créditos lidos: R$ ${safe(r.metadata.total_creditos)} · Débitos lidos: R$ ${safe(r.metadata.total_debitos)} · Saldo impresso: R$ ${safe(r.metadata.saldo_atual_impresso)}</span><span>${safe(r.metadata.start)} a ${safe(r.metadata.end)} · ${safe(r.metadata.account_printed)} · ${safe(r.metadata.count)} lançamentos</span></div>`:''}${r.warnings?.map(x=>'<p>'+safe(x)+'</p>').join('')||''}<div class="result-table"><table><thead><tr><th>Data</th><th>Localizador / título</th><th>Descrição</th><th class="num">Valor</th></tr></thead><tbody>${r.sample.map(x=>`<tr><td>${safe(x.data)}</td><td>${safe(x.documento||x.localizador_origem||'Sem documento')}</td><td>${safe(x.descricao)}</td><td class="num">${safe(x.valor)}</td></tr>`).join('')}</tbody></table></div></div>`;
}catch(e){financeChecked=null;res.textContent=e.message;}};
document.getElementById('uploadFile').addEventListener('change',()=>{financeChecked=null;res.innerHTML='';});
const form=document.getElementById('uploadForm');form.addEventListener('submit',ev=>{if(document.getElementById('fileKind').value!=='finance')return;const f=document.getElementById('uploadFile').files[0];if(!f||!financeChecked||companyAtInspection!==company||financeChecked.name!==f.name||financeChecked.size!==f.size||financeChecked.lastModified!==f.lastModified){ev.preventDefault();ev.stopImmediatePropagation();toast('Antes de salvar o relatório financeiro, leia e confira a prévia acima.');fi.focus();}},true);
form.addEventListener('submit',()=>{if(document.getElementById('fileKind').value==='finance')setTimeout(()=>{loadReadiness()},1300)},false);
const ov=document.getElementById('overview');const summary=document.createElement('div');summary.className='box v103-home-summary';summary.id='v103OverviewCoverage';summary.textContent='Fontes da empresa serão apresentadas após o cadastro e plano.';ov.querySelector('#toolSelect')?.insertAdjacentElement('beforebegin',summary);
window.addEventListener('hashchange',()=>{const hash=location.hash.slice(1);if(['overview','company','plan','reconcile','audit','fiscal'].includes(hash))tab(hash);});
// Source previews stay in their own import step; only the user opens Confronto.
const oldBankPreview = previewBank;
previewBank = function(...args){const result=oldBankPreview(...args);window.DMFImportFlow?.preview('bank');return result;};
// Deterministic, source-based managerial memo. AI provider connection intentionally disabled.
const radarBox=document.getElementById('auditContent');
if(radarBox){const memo=document.createElement('div');memo.className='v103-memo-toolbar';memo.innerHTML='<button type="button" class="secondary" id="v103DownloadMemo">Exportar resumo gerencial (TXT)</button><span>Resumo explicativo das regras e indicadores efetivamente validados — não é parecer contábil e não utiliza IA externa.</span>';radarBox.insertAdjacentElement('afterbegin',memo);
document.getElementById('v103DownloadMemo').onclick=()=>{if(typeof radar==='undefined'||!radar){toast('Importe um balancete antes de gerar o resumo.');return;}
const indicators=radar.ratios||{},alerts=radar.alerts||[];const headline=['DMF HUB — LEITURA GERENCIAL DETERMINÍSTICA',`Empresa: ${company}`,
`Arquivo: ${radar.filename||'não informado'}`,`Abrangência: ${radar.metadata?.start||'não informada'} até ${radar.metadata?.end||'não informada'}`,
`Contas extraídas: ${radar.metadata?.count??'n/d'}`,`Contas fora do plano: ${radar.metadata?.unmapped_count??'n/d'}`,
`Total de apontamentos: ${alerts.length}`,`Indicadores: ${indicators.status||'Não calculados'}`];
if(indicators.status==='CALCULADO')headline.push(`Liquidez corrente: ${indicators.liquidez_corrente}`,`Liquidez seca: ${indicators.liquidez_seca}`,`Capital de giro: ${indicators.capital_de_giro}`);
else headline.push('Justificativa dos índices: '+(indicators.reason||'base ainda não íntegra'));
headline.push('','PONTOS PARA REVISÃO',...alerts.slice(0,200).map(a=>`${a.code} · ${a.rule}: ${a.details}`),'','Observações: valores vindos das fontes. Alertas não comprovam erros. Conferir Razão, notas, documentos, abrangência, contas redutoras e competências. Nenhum ajuste realizado.');
const blob=new Blob([headline.join('\n')],{type:'text/plain;charset=utf-8'});const url=URL.createObjectURL(blob),a=document.createElement('a');a.href=url;a.download='DMF_resumo_gerencial_'+company+'.txt';a.click();setTimeout(()=>URL.revokeObjectURL(url),500);};}
const rootCurrent=document.querySelector('section.active')?.id||'overview';root.classList.toggle('v103-home',!['reconcile','audit','fiscal'].includes(rootCurrent));
if(rootCurrent==='reconcile')reconPane('overview');else if(rootCurrent==='audit')renderNav('audit');
// V1.0.4: audited and company-scoped Gerente MAX x bank pairing, always review-only.
const host=document.getElementById('reconPanelMatch')?.querySelector('.box');if(!host)return;
const widget=document.createElement('div');widget.id='v104Crosscheck';widget.className='v104-crosscheck';
widget.innerHTML='<div class="v104-top"><div><div class="v104-kicker">CONFRONTO FINANCEIRO × EXTRATO</div><h2>Correspondências e diferenças por conta</h2><p>Selecione as duas fontes da mesma conta e período. Valor e data iguais geram candidatos, não comprovam pagamento.</p></div><button type="button" class="primary" id="v104CrosscheckRun">Executar confronto</button></div><div class="v104-selectors"><label>Extrato bancário<select id="v104BankSource"><option value="">Selecione</option></select></label><label>Relatório financeiro<select id="v104FinanceSource"><option value="">Selecione</option></select></label></div><div id="v104CrosscheckResult"><p class="v103-muted">Importe as duas fontes, selecione os arquivos e execute o confronto.</p></div>';
host.insertAdjacentElement('beforebegin',widget);
let loaded=null;
function money(v){return 'R$ '+Number(String(v).replace(/\./g,'').replace(',','.')).toLocaleString('pt-BR',{minimumFractionDigits:2,maximumFractionDigits:2})}
function tablerows(items,headers,fields){return '<div class="v104-scroller"><table class="v104-table"><thead><tr>'+headers.map(x=>'<th>'+safe(x)+'</th>').join('')+'</tr></thead><tbody>'+items.map(x=>'<tr>'+fields.map(f=>'<td>'+safe(typeof f==='function'?f(x):x[f]??'')+'</td>').join('')+'</tr>').join('')+'</tbody></table></div>'}
async function loadSources(){if(!company||!planReady)return;const r=await api('/api/v8/company/'+encodeURIComponent(company)+'/crosscheck');const b=document.getElementById('v104BankSource'),f=document.getElementById('v104FinanceSource'),pb=b.value,pf=f.value;
b.innerHTML='<option value="">Selecione o extrato</option>'+r.sources.banks.map(v=>'<option value="'+safe(v.id)+'">'+safe(v.filename)+' · '+safe(v.metadata.start||'')+' a '+safe(v.metadata.end||'')+'</option>').join('');
f.innerHTML='<option value="">Selecione o financeiro</option>'+r.sources.financial.map(v=>'<option value="'+safe(v.id)+'">'+safe(v.filename)+' · '+safe(v.metadata.start||'')+' a '+safe(v.metadata.end||'')+'</option>').join('');
b.value=Array.from(b.options).some(o=>o.value===pb)?pb:(r.sources.banks.length===1?r.sources.banks[0].id:'');f.value=Array.from(f.options).some(o=>o.value===pf)?pf:(r.sources.financial.length===1?r.sources.financial[0].id:'')}
async function run(){const cid=company,el=document.getElementById('v104CrosscheckResult');el.innerHTML='<p class="v103-muted">Confrontando fontes por empresa, conta, data, centavos e sinal...</p>';
const bankId=document.getElementById('v104BankSource').value,finId=document.getElementById('v104FinanceSource').value;
if(!bankId||!finId){el.textContent='Selecione os dois arquivos antes de confrontar.';return;}
try{const p='/api/v8/company/'+encodeURIComponent(cid)+'/crosscheck?bank_upload_id='+encodeURIComponent(bankId)+'&finance_source_id='+encodeURIComponent(finId);const r=await api(p);if(cid!==company)return;loaded=r;
if(!r.ready){el.textContent=r.reason;return;}
let html='<div class="v104-stats">'+[
 ['Movimentos bancários',r.bank_count],['Movimentos financeiros',r.finance_count],['Candidatos únicos (data/valor)',r.unique_same_date_amount],['Bancários sem candidato',r.unmatched_bank_count],['Bancários ambíguos',r.ambiguous_bank_count],['Financeiros sem candidato',r.unmatched_finance_count]
].map(([a,b])=>'<div><span>'+safe(a)+'</span><strong>'+safe(b)+'</strong></div>').join('')+'</div>';
if(r.bank_balance_end!==null)html+='<div class="v104-balance">Saldo final do banco <b>'+money(r.bank_balance_end)+'</b> · Saldo no financeiro <b>'+money(r.finance_balance_end)+'</b> · Diferença <b>'+money(r.balance_difference)+'</b> <small>(não ajustada)</small></div>';
html+='<div class="v104-tabs"><button class="secondary" type="button" data-v104="matches">Candidatos únicos</button><button class="secondary" type="button" data-v104="pending">Sem correspondência no banco</button><button class="secondary" type="button" data-v104="finance">Sem correspondência no financeiro</button><button class="secondary" type="button" data-v104="ambig">Ambíguos</button><button class="secondary" type="button" data-v104="groups">Agrupamentos sugeridos</button><button class="secondary" type="button" data-v104="notes">Cuidados</button></div><div id="v104Details"></div>';
el.innerHTML=html;el.querySelectorAll('[data-v104]').forEach(b=>b.onclick=()=>draw(b.dataset.v104));draw('matches');
}catch(e){el.textContent=e.message}}
function draw(type){const r=loaded,el=document.getElementById('v104Details');if(!r)return;
document.querySelectorAll('[data-v104]').forEach(b=>b.classList.toggle('v104-current',b.dataset.v104===type));
if(type==='matches')el.innerHTML='<h3>Correspondências sugeridas — nunca confirmadas automaticamente</h3>'+tablerows(r.matched.slice(0,150),['Data','Valor','Extrato','Financeiro','Origem'],['date','amount','bank_description','financial_description','financial_origin'])+'<p class="input-note">Somente data/valor/sinal iguais. Confira favorecido, número do documento e comprovante antes de aprovar.</p>';
if(type==='pending')el.innerHTML='<h3>Movimentos bancários sem candidato na mesma data</h3>'+tablerows(r.unmatched_bank,['Data','Valor','Descrição'],['date','amount','description']);
if(type==='finance')el.innerHTML='<h3>Registros financeiros sem movimento bancário equivalente</h3>'+tablerows(r.unmatched_finance,['Data','Valor','Descrição','Localizador'],['date','amount','description','origin']);
if(type==='ambig')el.innerHTML='<h3>Mesma data/valor em várias linhas: revisão obrigatória</h3>'+tablerows(r.ambiguous,['Data','Valor','Linhas banco','Linhas financeiro'],['date','amount',x=>x.bank_rows.join(', '),x=>x.finance_rows.join(', ')]);
if(type==='groups')el.innerHTML='<h3>Agrupamentos N:1 — candidatos para revisão, não confirmados</h3>'+tablerows(r.grouped_suggestions||[],['Data','Valor','Linha banco','Títulos financeiros','Observação'],['date','amount','bank_row',x=>x.finance_rows.join(', '),'note']);
if(type==='notes')el.innerHTML='<ul class="v104-warnings">'+r.warnings.map(w=>'<li>'+safe(w)+'</li>').join('')+'</ul>';
}
document.getElementById('v104CrosscheckRun').onclick=run;
// Lazy loading sources each time Confronto is entered; no auto-conciliation.
const oldReconPane=reconPane;
reconPane=function(type){const result=oldReconPane(type);if(type==='match')loadSources().catch(e=>{document.getElementById('v104CrosscheckResult').textContent=e.message;});return result;}
})();
// Reserved for non-accounting UI additions; no new business rules are placed here.
// Group candidates are rendered in the user-triggered confrontation detail only.
