(function(){
  function compactBR(v){
    const a=Math.abs(Number(v)||0), sg=(Number(v)||0)<0?"-":"";
    if(a>=1e9)return sg+"R$ "+(a/1e9).toLocaleString("pt-BR",{maximumFractionDigits:1})+" bi";
    if(a>=1e6)return sg+"R$ "+(a/1e6).toLocaleString("pt-BR",{maximumFractionDigits:0})+" mi";
    if(a>=1e3)return sg+"R$ "+(a/1e3).toLocaleString("pt-BR",{maximumFractionDigits:0})+" mil";
    return sg+"R$ "+a.toLocaleString("pt-BR",{maximumFractionDigits:0});
  }
  function patchTopBalances(){
    if(typeof Chart==="undefined")return;
    const el=document.getElementById("topBalanceChart");
    if(!el)return;
    const ch=Chart.getChart(el);
    if(!ch || ch.$axisFixed)return;
    ch.$axisFixed=true;
    ch.options.scales=ch.options.scales||{};
    ch.options.scales.y=ch.options.scales.y||{};
    ch.options.scales.y.ticks=ch.options.scales.y.ticks||{};
    ch.options.scales.y.ticks.callback=function(value){return this.getLabelForValue(value)};
    ch.options.scales.y.ticks.autoSkip=false;
    ch.options.scales.x=ch.options.scales.x||{};
    ch.options.scales.x.ticks=ch.options.scales.x.ticks||{};
    ch.options.scales.x.ticks.callback=function(value){return compactBR(value)};
    ch.update();
  }
  setInterval(patchTopBalances,350);
})();