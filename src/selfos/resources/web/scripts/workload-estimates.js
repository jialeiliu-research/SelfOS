(() => {
  if(window.selfosEstimate?.version===1)return;
  const number=value=>value===null||value===undefined?window.selfosI18n.t('workload.estimate_unknown'):new Intl.NumberFormat(window.selfosI18n.locale||document.documentElement.lang||'en').format(value);
  function render(target,data){
    if(!target)return;target.replaceChildren();target.hidden=!data;if(!data)return;
    const line=(key,params={})=>{const p=document.createElement('p');window.selfosI18n.bindText(p,'workload.'+key,params);target.append(p);};
    if(data.status!=='ready'){line('estimate_'+(data.status==='stale'?'stale':data.status==='checking'?'checking':'unavailable'));return;}
    line('estimate_scope');
    line('estimate_counts',{selected:number(data.selected_parts),unique:number(data.unique_parts),published:number(data.published_parts),saved:number(data.saved_extraction_parts),fresh:number(data.new_extraction_parts)});
    const range=data.new_extraction_source_tokens;
    line('estimate_tokens',{low:number(range?.low),high:number(range?.high)});
    line('estimate_extra');line('estimate_allowance',{remaining:number(data.remaining_requests)});line('estimate_freshness');
  }
  const blocked=data=>!!data&&(data.status!=='ready'||data.remaining_requests===null||data.remaining_requests===0||data.diagnostics?.includes('request_allowance_unknown'));
  async function request(kind,id,signal){
    const response=await fetch('/__knowledge_preview_estimate__?'+new URLSearchParams({kind,id}),{cache:'no-store',signal});
    if(!response.ok)throw new Error('estimate_unavailable');return response.json();
  }
  window.selfosEstimate={version:1,render,blocked,request};
})();
