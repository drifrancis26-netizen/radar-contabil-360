/* DMF v1.0.6 — deterministic, persisted import wizard. Presentation only.
   Neither the stepper nor saved-file list approves payments or writes accounting. */
(function(){'use strict';
const steps=[
 {key:'banks',title:'Contas bancárias',short:'Contas',description:'Cadastre a conta bancária e vincule o código analítico do Plano de Contas.'},
 {key:'bank',title:'Extratos bancários',short:'Extratos',description:'Importe o extrato, confira titularidade, período e conta. Prévia não é importação.'},
 {key:'finance',title:'Relatórios financeiros',short:'Financeiro',description:'Importe o relatório com movimentos de entrada e saída; confira a data de pagamento, valores e documentos.'},
 {key:'payroll',title:'Líquidos da folha',short:'Folha',description:'Fonte auxiliar por competência. O valor líquido não prova a data efetiva do pagamento.'},
 {key:'support',title:'Comprovantes e notas',short:'Documentos',description:'Preserve os comprovantes para revisão; o SIEG permanece desconectado até autorização.'},
 {key:'dominio',title:'Entradas e saídas do sistema contábil',short:'Notas fiscais',description:'Importe Acompanhamento de Entradas e, após homologação do layout, Saídas. São notas fiscais, não movimentações bancárias.'},
 {key:'match',title:'Confronto e pendências',short:'Confronto',description:'Selecione extrato e financeiro da mesma conta e período e execute a comparação preliminar.'}
];
const kinds={bank:'Extrato bancário',finance:'Relatório financeiro',payroll:'Líquidos da folha',support:'Documento comprobatório'};
const root=document.getElementById('reconcileContent');if(!root)return;
const bar=document.createElement('div');bar.className='v106-wizard';bar.innerHTML='<div class="v106-head"><div><span class="v106-kicker">CONCILIAÇÃO · PASSO A PASSO</span><h2 id="v106StageTitle">Comece pelas contas bancárias</h2><p id="v106StageDescription">Arquivos só aparecem como salvos depois da confirmação e persistência no servidor.</p></div><span class="v106-step-badge" id="v106StepNumber">Etapa 1 de 6</span></div><nav class="v106-steps" id="v106Steps" aria-label="Etapas da conciliação"></nav><div class="v106-flow-status" id="v106FlowStatus" role="status">Consultando importações da empresa…</div>';
root.insertAdjacentElement('afterbegin',bar);
const foot=document.createElement('div');foot.className='v106-footer';foot.innerHTML='<button type="button" class="secondary" id="v106Previous">← Etapa anterior</button><span id="v106FootHint">Avance quando a etapa estiver conferida.</span><button type="button" class="primary" id="v106Next">Próxima etapa →</button>';root.appendChild(foot);
const importPanel=document.getElementById('reconPanelImport');const uploadForm=document.getElementById('uploadForm');
const existingBox=uploadForm.closest('.box');const wrapper=document.createElement('div');wrapper.className='v106-import-heading';wrapper.innerHTML='<span class="v106-stage-tag">IMPORTAÇÃO CONTROLADA</span><h3 id="v106ImportTitle">Selecione a etapa</h3><p>Primeiro escolha o arquivo; depois confira o tipo identificado, a conta e a prévia. O registro só é salvo após confirmação.</p>';
existingBox.insertBefore(wrapper,uploadForm);
const kindSelect=document.getElementById('fileKind');kindSelect.closest('label').classList.add('v106-hide-kind');
const linkConfirm=document.createElement('label');linkConfirm.className='v106-bank-confirm hidden';linkConfirm.id='v106BankConfirmWrap';
linkConfirm.innerHTML='<input type="checkbox" id="v106ConfirmBankLink"/> <span>Conferi banco, agência e conta no documento financeiro e autorizo o vínculo desta prévia com a conta selecionada.</span>';
uploadForm.querySelector('#bankSelector').closest('label').insertAdjacentElement('afterend',linkConfirm);
const activity=document.createElement('div');activity.id='importActivity';activity.className='v106-import-activity';activity.setAttribute('aria-live','polite');uploadForm.insertAdjacentElement('afterend',activity);
const files=document.createElement('div');files.className='v106-source-library';files.innerHTML='<div class="v106-library-head"><div><h3>Arquivos salvos nesta etapa <span id="v106SavedCount"></span></h3><p>Lista consultada no SQLite da empresa ativa. Pré-visualizar não adiciona arquivo.</p></div><button type="button" class="secondary" id="v106Reload">Atualizar lista</button></div><div id="v106SavedFiles" aria-live="polite">Carregando arquivos...</div>';
existingBox.insertAdjacentElement('afterend',files);
const nfbox=document.createElement('div');nfbox.className='v106-nf-box hidden';nfbox.id='v106NfInspector';
nfbox.innerHTML='<details><summary><b>Conferir XML fiscal (prévia opcional, sem SIEG online)</b></summary><p>Leitura de NF-e/NFS-e da empresa ativa. Arquivo NÃO é salvo e a nota NÃO comprova pagamento.</p><form id="v106XmlForm"><label>XML de NF-e ou NFS-e<input type="file" accept=".xml" id="v106XmlFile" required/></label><label>Confrontar opcionalmente com financeiro já salvo<select id="v106XmlFinance"><option value="">Somente ler XML</option></select></label><button class="secondary" type="submit">Pré-visualizar XML (sem salvar)</button></form><div id="v106NfResult" role="status"></div><p class="v106-security-note">Integração SIEG online desativada. Nenhuma credencial, requisição externa, nota salva ou baixa automática.</p></details>';
files.insertAdjacentElement('afterend',nfbox);
nfbox.querySelector('#v106XmlForm').addEventListener('submit',async e=>{e.preventDefault();const file=by('v106XmlFile').files?.[0],cid=company;const output=by('v106NfResult');if(!file)return;output.textContent='Validando XML por empresa...';try{const fd=new FormData();fd.append('file',file);const financial=by('v106XmlFinance').value;if(financial)fd.append('finance_source_id',financial);const r=await api('/api/v9/company/'+encodeURIComponent(cid)+'/nf/inspect',{method:'POST',body:fd});if(cid!==company)return;output.innerHTML='<div class="v106-empty"><b>PRÉVIA NÃO SALVA — '+esc(r.note.modelo)+' nº '+esc(r.note.numero)+'</b><span>Emissão: '+esc(r.note.data_emissao)+' · Valor: '+esc(r.note.valor)+' · '+esc(r.note.sentido)+'</span><span>'+esc(r.proposals.length)+' sugestão(ões) preliminar(es) de vínculo. '+esc(r.warning)+'</span></div>';}catch(error){output.textContent=error.message;}});
const bankSummary=document.getElementById('bankListSummary');
const message=document.createElement('p');message.className='v106-security-note';message.textContent='Os arquivos originais permanecem vinculados à empresa. “Salvo” não significa título baixado nem movimento conciliado.';files.appendChild(message);
let active='banks',storedCompany='',library=null,ready=false,expectedKind='bank',companyRevision=0;
const by=id=>document.getElementById(id);
const esc=v=>safe(v);
function navigate(key){const btn=document.querySelector('[data-modnav="'+key+'"]');if(btn)btn.click();}
function stepCount(k){if(!library)return null;return k==='banks'?library.account_count:(k==='match'||k==='dominio')?null:(library.counts?.[k]||0);}
function drawBar(){by('v106Steps').innerHTML=steps.map((s,i)=>{
  const n=stepCount(s.key),done=n!==null&&n>0,act=s.key===active;
  return '<button type="button" data-v106="'+s.key+'" class="v106-step'+(act?' current':'')+(done?' done':'')+'" '+(act?'aria-current="step"':'')+'><span class="v106-number">'+(done?'✓':i+1)+'</span><span class="v106-step-name">'+esc(s.short)+'</span>'+(n!==null?'<small>'+esc(n)+' salvo(s)</small>':'')+'</button>';
 }).join('');by('v106Steps').querySelectorAll('button').forEach(b=>b.onclick=()=>navigate(b.dataset.v106));
}
function renderStatus(){const count=library?.counts||{},bankCount=library?.account_count||0;
 const sufficient=bankCount>0&&count.bank>0&&count.finance>0;
 by('v106FlowStatus').innerHTML='<div class="v106-status-dots">'+[
 ['Contas',bankCount],['Extratos',count.bank||0],['Financeiro',count.finance||0],['Folha',count.payroll||0],['Documentos',count.support||0]
 ].map(([k,n])=>'<span class="v106-pill'+(n?' has-file':'')+'">'+esc(k)+' <b>'+esc(n)+'</b></span>').join('')+'</div><p>'+(sufficient?'Extrato e financeiro arquivados: você pode comparar fontes. O resultado continuará preliminar.':'Para o confronto, são necessários pelo menos uma conta, um extrato e um relatório financeiro salvos. Folha e comprovantes dependem do escopo.')+'</p>';
}
function showLibrary(){if(!library||!company||company!==storedCompany)return;
 nfbox.classList.toggle('hidden',active!=='support');const nfselect=by('v106XmlFinance'),previous=nfselect.value;nfselect.innerHTML='<option value="">Somente ler XML</option>'+(library.sources?.finance||[]).map(x=>'<option value="'+esc(x.id)+'">'+esc(x.filename)+'</option>').join('');nfselect.value=Array.from(nfselect.options).some(o=>o.value===previous)?previous:'';
 const target=by('v106SavedFiles');
 if(active==='banks'||active==='match'||active==='dominio') {files.classList.add('hidden');nfbox.classList.add('hidden');return;}
 files.classList.remove('hidden');const list=library.sources?.[active]||[];
 by('v106SavedCount').textContent='('+list.length+')';
 if(!list.length){target.innerHTML='<div class="v106-empty"><b>Nenhum arquivo salvo ainda.</b><span>Escolha o documento acima. Após a validação e confirmação, ele aparecerá aqui.</span></div>';return;}
 target.innerHTML='<div class="v106-table-scroller"><table class="v106-file-table"><thead><tr><th>Arquivo original</th><th>Período / conta</th><th>Registros</th><th>Situação</th><th>Comprovação</th></tr></thead><tbody>'+list.map(d=>{
   const span=[d.start,d.end].filter(Boolean).join(' a ')||(d.periods||[]).join(', ')||'Período não identificado';
   const status=d.status==='SALVO_COM_AVISOS'?'Salvo · revisar avisos':'Salvo no sistema';
   const link=d.original_url?'<a href="'+esc(d.original_url)+'" target="_blank" rel="noopener">Abrir original</a>':'—';
   return '<tr><td><strong>'+esc(d.filename)+'</strong><small>'+esc((d.created_at||'').replace('T',' ').slice(0,16))+'</small></td><td>'+esc(span)+(d.bank_name?'<small>'+esc(d.bank_name)+'</small>':'')+'</td><td>'+esc(d.count??'—')+'</td><td><span class="v106-saved'+(d.status==='SALVO_COM_AVISOS'?' warning':'')+'">'+esc(status)+'</span></td><td>'+link+'</td></tr>';
 }).join('')+'</tbody></table></div>';
}
async function refresh(){const cid=company,rev=++companyRevision;
 if(!cid||!planReady){library=null;storedCompany='';drawBar();return;}
 try{const result=await api('/api/v9/company/'+encodeURIComponent(cid)+'/imports');if(cid!==company||rev!==companyRevision)return;library=result;storedCompany=cid;drawBar();renderStatus();showLibrary();}
 catch(e){by('v106FlowStatus').textContent='Não foi possível carregar o histórico de importações: '+e.message;}
}
function resetPending(){by('v106PreviewState').textContent='';by('uploadFile').value='';by('uploadFile').dataset.detected='';by('detectedFile').textContent='Selecione um documento da etapa atual.';by('detectedFile').className='input-note';by('financeInspectResults').innerHTML='';activity.innerHTML='';}
function onPane(key){if(!steps.some(x=>x.key===key)){bar.classList.add('hidden');foot.classList.add('hidden');return;}
 bar.classList.remove('hidden');foot.classList.remove('hidden');const previous=active;active=key;
 existingBox.classList.toggle('hidden',key==='dominio');
 if(['bank','finance','payroll','support'].includes(key)){
   kindSelect.value=key;kindSelect.dispatchEvent(new Event('change',{bubbles:true}));
   if(previous!==key){resetPending();by('v106ConfirmBankLink').checked=false;}
   by('v106BankConfirmWrap').classList.toggle('hidden',key!=='finance');
   by('v106ImportTitle').textContent=kinds[key];
   by('financeInspectBtn').classList.toggle('hidden',key!=='finance');
   const btn=uploadForm.querySelector('button.primary[type="submit"],button.primary');if(btn)btn.textContent=key==='bank'?'1. Ler prévia do extrato':'2. Confirmar e salvar arquivo';
 }
 if(key==='banks'||key==='dominio')files.classList.add('hidden');
 const i=steps.findIndex(x=>x.key===key);by('v106StepNumber').textContent='Etapa '+(i+1)+' de '+steps.length;
 by('v106StageTitle').textContent=steps[i].title;by('v106StageDescription').textContent=steps[i].description;
 by('v106Previous').disabled=i===0;by('v106Next').textContent=i===steps.length-2?'Ir ao confronto →':i===steps.length-1?'Voltar às contas':'Próxima etapa →';
 by('v106FootHint').textContent=key==='match'?'Os resultados são apenas candidatos para revisão.':'Você pode voltar a qualquer etapa sem perder arquivos salvos.';
 drawBar();showLibrary();refresh();
 if(key==='match'){
   const counts=library?.counts||{};
   if(!(counts.bank>0&&counts.finance>0))by('v104CrosscheckResult').innerHTML='<div class="v106-empty"><b>Confronto ainda não disponível.</b><span>Salve pelo menos um extrato e um relatório financeiro. Não confunda prévia com importação.</span></div>';
 }
}
by('v106Previous').onclick=()=>{const i=steps.findIndex(x=>x.key===active);if(i>0)navigate(steps[i-1].key)};
by('v106Next').onclick=()=>{const i=steps.findIndex(x=>x.key===active);navigate(steps[(i+1)%steps.length].key)};
by('v106Reload').onclick=refresh;
// Keep explicit stage/type matching. No silent jump to 'Confronto'.
uploadForm.addEventListener('submit',function(e){const declared=by('uploadFile').dataset.detected,chosen=kindSelect.value;
 if(declared&&declared!==chosen){e.preventDefault();e.stopImmediatePropagation();toast('Este arquivo é '+(kinds[declared]||declared)+'. Abra essa etapa antes de importar.');return;}
 if(chosen==='finance'&&by('bankSelector').value&&!by('v106ConfirmBankLink').checked){e.preventDefault();e.stopImmediatePropagation();toast('Confirme o vínculo bancário antes de salvar este relatório financeiro.');}
},true);
const activityNote=document.createElement('div');activityNote.className='v106-preview-state';activityNote.id='v106PreviewState';activity.insertAdjacentElement('beforebegin',activityNote);
function preview(kind){if(kind==='bank'){by('v106PreviewState').textContent='PRÉVIA NÃO SALVA — confira a conta e use “Confirmar importação” abaixo.';}
 else if(kind==='finance'){by('v106PreviewState').textContent='PRÉVIA NÃO SALVA — revise os registros e confirme o salvamento.';}}
function saved(){by('v106PreviewState').textContent='SALVAMENTO SOLICITADO — confirmando no SQLite…';setTimeout(()=>{refresh();by('v106PreviewState').textContent='Confira o documento em “Arquivos salvos” abaixo.';},250);}
window.DMFImportFlow={onPane,refresh,preview,saved,getActive:()=>active};
setTimeout(()=>{if(document.querySelector('section.active')?.id==='reconcile'){navigate('banks');}else{bar.classList.add('hidden');foot.classList.add('hidden');}},0);
})();
