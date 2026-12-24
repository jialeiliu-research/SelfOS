(() => { window.selfosUI.register('harness',()=>{
  let mounted=false,epoch=0,draft=null;
  const cleanups=[],rowCleanups=[],requests=new Set();
  function on(node,type,callback){node.addEventListener(type,callback);cleanups.push(()=>node.removeEventListener(type,callback));}
  function onRow(node,type,callback){node.addEventListener(type,callback);rowCleanups.push(()=>node.removeEventListener(type,callback));}
  const state={selection:null,available:[],checked:new Set(),extra:new Map(),preview:null,entry:null,busy:false,generation:0,status:'ready',estimateController:null};
  const isNative=entry=>['opencode_database','deepseek_directory'].includes(entry.kind);
  const entryKey=entry=>JSON.stringify({kind:entry.kind,path:entry.path});
  const el=id=>document.getElementById('native-'+id),t=(key,params={})=>window.selfosI18n.t('native.'+key,params);
  const node=(tag,value)=>{const item=document.createElement(tag);item.textContent=value;return item;};
  // Notify the existing source-input boundary; the editor owns its dirty state.
  const changed=()=>document.getElementById('onboarding-roots').dispatchEvent(new Event('input',{bubbles:true}));
  function renderSources(){
    if(!mounted||!el('entries'))return;rowCleanups.splice(0).forEach(cleanup=>cleanup());el('entries').replaceChildren();
    const paths=new Map(state.available.filter(item=>isNative(item)&&typeof item.path==='string').map(item=>[entryKey(item),{entry:{kind:item.kind,path:item.path},available:item.available}]));
    for(const entry of state.selection?.entries||[])if(isNative(entry)&&!paths.has(entryKey(entry)))paths.set(entryKey(entry),{entry,available:false});
    for(const [key,entry] of state.extra)paths.set(key,{entry,available:true});
    for(const [key,{entry,available}] of paths){
      const path=entry.path;
      const row=document.createElement('div');row.className='native-row';const label=document.createElement('label'),input=document.createElement('input');
      input.type='checkbox';input.checked=state.checked.has(key);input.dataset.nativePath=path;input.dataset.nativeKind=entry.kind;
      onRow(input,'change',()=>{if(input.checked)state.checked.add(key);else state.checked.delete(key);changed();});
      label.append(input,node('span',t(entry.kind)+' · '+path));row.append(label,node('small',t(available?'available':'missing')));
      const button=node('button',t('preview'));button.type='button';button.dataset.nativePreview=path;
      button.disabled=state.busy||!state.selection?.entries?.some(item=>entryKey(item)===key);
      onRow(button,'click',()=>{if(state.preview&&state.entry&&entryKey(state.entry)===key){if(!el('dialog').open)el('dialog').showModal();refreshEstimate();}
        else prepare(entry);});row.append(button);el('entries').append(row);
    }
    el('source-status').textContent=t('save_help');
  }
  function renderPreview(){
    if(!mounted)return;
    el('status').textContent=t(state.status,{parts:state.preview?.sessions.length||0});
    const diagnostics=[...new Set((state.preview?.diagnostics||[]).map(item=>typeof item==='string'?item:item.code))];
    el('diagnostics').replaceChildren();el('diagnostics').hidden=!diagnostics.length;
    for(const code of diagnostics)el('diagnostics').append(node('p',t(window.selfosI18n.has('native.'+code)?code:'unavailable')));
    window.selfosEstimate?.render(el('estimate'),state.preview?.workload);
    el('start').disabled=state.busy||!state.preview?.sessions.length||window.selfosEstimate?.blocked(state.preview?.workload);
    el('more').disabled=state.busy||!state.entry;
    el('reset').disabled=state.busy||!state.entry;
    el('excerpts').replaceChildren();
    for(const session of state.preview?.sessions||[]){const article=document.createElement('article');article.append(node('strong',session.project_id));
      for(const message of session.messages)article.append(node('pre',message.role+' · '+message.timestamp+'\n'+message.text));el('excerpts').append(article);}
  }
  async function refreshEstimate(){
    if(!state.preview||!window.selfosEstimate)return renderPreview();
    state.estimateController?.abort();const controller=new AbortController();state.estimateController=controller;
    const generation=++state.generation,preview=state.preview;preview.workload={status:'checking'};renderPreview();
    try{const result=await window.selfosEstimate.request('native',preview.id,controller.signal);
      if(generation===state.generation&&state.preview===preview&&el('dialog').open)preview.workload=result;
    }catch(error){if(generation===state.generation&&state.preview===preview&&el('dialog').open)preview.workload={status:'unavailable'};}
    finally{if(generation===state.generation){state.estimateController=null;renderPreview();}}
  }
  async function prepare(entry,restart=false){
    if(!mounted||state.busy)return;state.estimateController?.abort();state.entry=entry;state.preview=null;state.busy=true;state.status='scanning';const generation=++state.generation;
    if(!el('dialog').open)el('dialog').showModal();renderPreview();renderSources();
    const controller=new AbortController();requests.add(controller);
    try{const response=await fetch('/__knowledge_native_preview__',{signal:controller.signal,method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({entry,restart})});
      const data=await response.json();if(generation!==state.generation)return;
      if(!response.ok)throw new Error(response.status===401?'login_required':response.status===409?'import_active':'unavailable');
      state.preview=data;state.status=data.sessions.length?'prepared':window.selfosI18n.has('native.'+data.status)?data.status:'unavailable';
    }catch(error){if(generation===state.generation)state.status=error.message;}
    finally{requests.delete(controller);if(generation===state.generation){state.busy=false;renderPreview();renderSources();}}
  }
  function update(selection,availability,dirty){
    if(state.selection&&JSON.stringify(state.selection)!==JSON.stringify(selection)){state.estimateController?.abort();state.estimateController=null;++state.generation;state.preview=null;state.busy=false;if(el('dialog')?.open)renderPreview();}
    state.selection=selection;state.available=availability;
    if(!dirty){state.checked=new Set((selection.entries||[]).filter(isNative).map(entryKey));state.extra.clear();
      if(mounted)document.getElementById('onboarding-project-exclusions').value=(selection.project_exclusions||[]).join('\n');}
    renderSources();
  }
  function init(){
    mounted=true;++epoch;
    document.getElementById('onboarding-save-sources').before(el('controls'));el('controls').hidden=false;
    on(el('add'),'click',()=>{const path=el('path').value.trim();if(!path)return;const entry={kind:el('kind').value,path},key=entryKey(entry);if(!isNative(entry))return;state.extra.set(key,entry);state.checked.add(key);el('path').value='';changed();renderSources();});
    on(document.getElementById('onboarding-project-exclusions'),'input',changed);
    on(el('close'),'click',()=>el('dialog').close());
    on(el('dialog'),'close',()=>{state.estimateController?.abort();++state.generation;state.busy=false;});
    on(el('more'),'click',()=>prepare(state.entry));
    on(el('reset'),'click',()=>prepare(state.entry,true));
    on(el('start'),'click',()=>{if(state.busy||!state.preview?.sessions.length||window.selfosEstimate?.blocked(state.preview?.workload))return;const url='/__knowledge_stream__?native_preview='+state.preview.id;
      el('dialog').close();document.getElementById('onboarding-dialog').close();confirmHarvest(false,true,false,url);});
    on(document,'selfos-language',()=>{renderSources();renderPreview();});
    if(draft){el('path').value=draft.path;el('kind').value=draft.kind;document.getElementById('onboarding-project-exclusions').value=draft.exclusions;if(draft.open&&!el('dialog').open)el('dialog').showModal();draft=null;}renderSources();renderPreview();
  }
  function teardown(){
    draft={path:el('path').value,kind:el('kind').value,exclusions:document.getElementById('onboarding-project-exclusions').value,open:!!el('dialog').open};
    mounted=false;++epoch;++state.generation;rowCleanups.splice(0).forEach(cleanup=>cleanup());cleanups.splice(0).forEach(cleanup=>cleanup());
    requests.forEach(controller=>controller.abort());requests.clear();state.estimateController?.abort();state.estimateController=null;
    state.busy=false;state.preview=null;state.status='ready';
  }
  const entries=()=>[...state.checked].map(key=>JSON.parse(key));
  return {init,teardown,update,entries};
  },{roots:['#native-controls','#native-dialog']});
  window.selfosHarness={update:(...args)=>window.selfosUI.module('harness').update(...args),entries:()=>window.selfosUI.module('harness').entries()};
})();
