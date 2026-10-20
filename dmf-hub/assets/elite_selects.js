/* Searchable, accessible selects for all DMF application screens. */
(function(){'use strict';
function el(tag,cls,text){const n=document.createElement(tag);if(cls)n.className=cls;if(text!=null)n.textContent=text;return n;}
// Select upgrade: keep native DOM select as the source of truth for existing event handlers.
let active=null;
function enhanceSelect(s){if(!s||s.dataset.dmfEnhanced)return;s.dataset.dmfEnhanced='true';
 const wrap=el('div','elite-select');s.parentNode.insertBefore(wrap,s);wrap.appendChild(s);s.classList.add('elite-native-select');s.tabIndex=-1;
 const btn=el('button','elite-select-trigger');btn.type='button';btn.setAttribute('role','combobox');btn.setAttribute('aria-haspopup','listbox');btn.setAttribute('aria-expanded','false');const v=el('span','elite-select-value');const arrow=el('span','elite-chevron','⌄');btn.append(v,arrow);wrap.appendChild(btn);
 function sync(){const option=s.options[s.selectedIndex];v.textContent=option?.textContent?.trim()||'Selecione uma opção';v.classList.toggle('muted',!s.value);btn.disabled=s.disabled;btn.title=v.textContent;}
 function close(){if(!active||active.select!==s)return;active.layer.remove();active=null;btn.setAttribute('aria-expanded','false');btn.focus({preventScroll:true});}
 function open(){if(active){active.close();if(active.select===s)return;}const layer=el('div','elite-select-menu');layer.setAttribute('role','listbox');const search=el('input','elite-select-search');search.type='search';search.placeholder='Pesquisar opções…';search.setAttribute('aria-label','Pesquisar opções');layer.appendChild(search);const results=el('div','elite-select-options');layer.appendChild(results);document.body.appendChild(layer);
 let selected=0;const opts=()=>[...s.options].filter(o=>!o.disabled && (o.textContent||'').toLowerCase().includes(search.value.toLowerCase()));
 const draw=()=>{const items=opts();selected=Math.min(Math.max(selected,0),Math.max(0,items.length-1));results.replaceChildren();items.slice(0,250).forEach((o,i)=>{const item=el('button','elite-select-option'+(o.value===s.value?' selected':'')+(i===selected?' highlighted':''),o.textContent.trim());item.type='button';item.setAttribute('role','option');item.setAttribute('aria-selected',o.value===s.value?'true':'false');item.onclick=()=>{s.value=o.value;s.dispatchEvent(new Event('change',{bubbles:true}));s.dispatchEvent(new Event('input',{bubbles:true}));sync();active?.close();};results.appendChild(item)});if(!items.length)results.appendChild(el('div','elite-select-no-result','Nenhuma opção encontrada'));if(items.length>250)results.appendChild(el('div','elite-select-no-result','Refine a pesquisa para ver mais resultados.'))};
 const position=()=>{const b=btn.getBoundingClientRect(),below=window.innerHeight-b.bottom;layer.style.left=Math.max(8,Math.min(b.left,innerWidth-Math.max(280,b.width)-8))+'px';layer.style.width=Math.max(280,Math.min(b.width,innerWidth-16))+'px';layer.style.maxHeight=Math.max(110,Math.min(350,window.innerHeight-35))+'px';const height=Math.min(350,window.innerHeight-35);if(below<Math.min(height,190)&&b.top>below){layer.style.top='auto';layer.style.bottom=Math.max(8,innerHeight-b.top+5)+'px'}else{layer.style.bottom='auto';layer.style.top=Math.max(8,b.bottom+5)+'px'}};
 const off=e=>{if(!layer.contains(e.target)&&!btn.contains(e.target))close()};
 const key=e=>{const l=opts();if(e.key==='Escape'){e.preventDefault();close();return}if(e.key==='ArrowDown'){e.preventDefault();selected=Math.min(l.length-1,selected+1);draw();results.children[selected]?.scrollIntoView({block:'nearest'});}if(e.key==='ArrowUp'){e.preventDefault();selected=Math.max(0,selected-1);draw();results.children[selected]?.scrollIntoView({block:'nearest'});}if(e.key==='Enter'){e.preventDefault();results.children[selected]?.click()}};
 search.oninput=()=>{selected=0;draw()};search.onkeydown=key;
 active={select:s,layer,close,btn};position();draw();btn.setAttribute('aria-expanded','true');search.focus();
 // Separate capture listener for subsequent outside clicks, removed on close through active clean-up.
 active.close=()=>{document.removeEventListener('pointerdown',off,true);layer.remove();active=null;btn.setAttribute('aria-expanded','false');btn.focus({preventScroll:true});};document.addEventListener('pointerdown',off,true);
 }
 btn.onclick=open;btn.onkeydown=e=>{if(['Enter',' ','ArrowDown','ArrowUp'].includes(e.key)){e.preventDefault();open()}};s.addEventListener('change',sync);const mo=new MutationObserver(sync);mo.observe(s,{childList:true,subtree:true,attributes:true,attributeFilter:['disabled','selected']});sync();
}
function upgradeSelects(root=document){root.querySelectorAll?.('select:not([data-dmf-enhanced])').forEach(enhanceSelect)}
upgradeSelects();
let queued=false;new MutationObserver(list=>{if(list.some(r=>[...r.addedNodes].some(n=>n.nodeType===1&&(n.matches?.('select')||n.querySelector?.('select'))))){if(!queued){queued=true;requestAnimationFrame(()=>{queued=false;upgradeSelects()})}}}).observe(document.body,{childList:true,subtree:true});
document.addEventListener('keydown',e=>{if(e.key==='Escape'&&active)active.close()});
window.addEventListener('scroll',()=>{if(active)active.close()},{capture:true,passive:true});
})();
