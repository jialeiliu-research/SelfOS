(() => { window.selfosUI.register('uploads',()=>{
  let mounted=false,epoch=0,draft=null;
  const cleanups=[],rowCleanups=[],requests=new Set();
  function on(node,type,callback){node.addEventListener(type,callback);cleanups.push(()=>node.removeEventListener(type,callback));}
  function onRow(node,type,callback){node.addEventListener(type,callback);rowCleanups.push(()=>node.removeEventListener(type,callback));}
  const state={documents:new Map(),selected:new Set(),queue:[],busy:false,organizing:false,cancelled:false,xhr:null,
    preview:null,previewController:null,previewGeneration:0,listGeneration:0,sourceGeneration:0,offset:0,total:0,model:null,status:null,source:null,returnFocus:null,estimateController:null};
  const el=id=>document.getElementById('uploads-'+id);
  const t=(key,params={})=>window.selfosI18n.t('upload.'+key,params);
  const bind=(id,key,params={})=>window.selfosI18n.bindText(el(id),'upload.'+key,params);
  const textNode=(tag,text)=>{const node=document.createElement(tag);node.textContent=text;return node;};
  const status=(key,params={})=>{if(!mounted)return;state.status={key,params};bind('status',key,params);};
  function select(identity){
    if(state.selected.has(identity))return true;
    if(state.selected.size>=10){status('selection_limit');return false;}
    state.selected.add(identity);return true;
  }
  async function request(url,body,controller=new AbortController()){
    const owner=epoch;requests.add(controller);
    try{const response=await fetch(url,{signal:controller.signal,...(body===undefined?{cache:'no-store'}:{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)})});
      const data=await response.json();if(controller.signal.aborted||!mounted||owner!==epoch)throw Object.assign(new Error('aborted'),{name:'AbortError'});
      if(!response.ok){const error=new Error(data.code||'unavailable');error.code=response.status===401?'login_required':response.status===409?'import_active':'unavailable';throw error;}return data;
    }finally{requests.delete(controller);}
  }
  function cancelPreview(){++state.previewGeneration;if(state.previewController){state.previewController.abort();state.previewController=null;state.busy=false;}}
  function invalidate(){state.estimateController?.abort();state.preview=null;cancelPreview();el('preview-summary').textContent='';render();}
  function render(){
    if(!mounted||!el('dialog'))return;
    rowCleanups.splice(0).forEach(cleanup=>cleanup());
    el('queue').replaceChildren();
    for(const item of state.queue){const row=document.createElement('div');row.className='uploads-queue-row';row.dataset.uploadStatus=item.status;
      const content=document.createElement('div');content.append(textNode('strong',item.name),textNode('small',t(item.status)));
      if(item.status==='uploading'){const progress=document.createElement('progress');progress.max=item.size;progress.value=item.loaded;progress.setAttribute('aria-label',t('uploading'));content.append(progress);}row.append(content);el('queue').append(row);}
    el('list').replaceChildren();
    for(const doc of state.documents.values()){const row=document.createElement('div');row.className='uploads-row';const label=document.createElement('label'),checkbox=document.createElement('input');checkbox.type='checkbox';checkbox.checked=state.selected.has(doc.id);checkbox.disabled=doc.status==='original_or_index_unavailable'||doc.status==='excluded';
      onRow(checkbox,'change',()=>{if(checkbox.checked)select(doc.id);else state.selected.delete(doc.id);invalidate();});
      const names=document.createElement('span');names.append(textNode('strong',doc.original_filename),textNode('small',t('document_status',{status:t(doc.status||'uploaded'),count:doc.processed_parts||0})));label.append(checkbox,names);
      const view=textNode('button',t('view'));view.type='button';view.dataset.uploadView=doc.id;onRow(view,'click',()=>viewSource(doc.id));row.append(label,view);el('list').append(row);}
    if(!state.documents.size)el('list').append(textNode('p',t('empty')));
    bind('selection','selected',{count:state.selected.size});
    el('choose').disabled=state.busy;el('files').disabled=state.busy;el('cancel').hidden=!state.xhr&&!state.queue.some(item=>item.status==='queued');
    window.selfosEstimate?.render(el('estimate'),state.preview?.workload);
    el('preview').disabled=state.busy||state.organizing||!state.selected.size;el('organize').disabled=state.busy||state.organizing||!state.preview?.sessions.length||window.selfosEstimate?.blocked(state.preview?.workload);
    el('more').hidden=state.offset>=state.total;el('more').disabled=state.busy;
    if(state.status)bind('status',state.status.key,state.status.params);
    if(state.model)bind('model','model',{provider:state.model.provider,model:state.model.model||t('default_model')});
    if(state.preview)bind('preview-summary',state.preview.sessions.length?'preview_summary':'cached_summary',{
      parts:state.preview.sessions.length,cached:state.preview.cached_parts,limit:state.preview.budget_limit,
      coverage:t(state.preview.partial_coverage?'partial':'complete')});
    const source=state.source;
    el('source-text').textContent=source?.text||'';
    el('source-name').textContent=source?state.documents.get(source.id)?.original_filename||'':'';
    el('source-text').setAttribute('aria-busy',String(!!source?.loading));
    el('source-more').hidden=!source||source.next===null||source.loading||!!source.error;
    el('source-retry').hidden=!source?.error;
    if(source?.loading)el('source-status').textContent=t('source_loading');
    else if(source?.error)el('source-status').textContent=t(source.error==='login_required'?'login_required':'source_unavailable');
    else el('source-status').textContent='';
  }
  async function loadDocuments(more=false){
    if(!mounted)return;
    const generation=++state.listGeneration;
    try{const page=await request('/__knowledge_uploads__?'+new URLSearchParams({offset:more?state.offset:0,limit:50}));
      if(generation!==state.listGeneration)return;if(!more)state.documents.clear();for(const doc of page.items)state.documents.set(doc.id,doc);state.offset=(more?state.offset:0)+page.items.length;state.total=page.total;render();
    }catch(error){if(generation===state.listGeneration)status(error.code||'unavailable');}
  }
  async function open(){
    if(!mounted)return;const owner=epoch;state.returnFocus=document.activeElement;if(!el('dialog').open)el('dialog').showModal();const estimate=refreshEstimate();render();
    await loadDocuments();if(!mounted||owner!==epoch)return;try{state.model=await request('/__model_settings__');render();}catch(error){if(mounted&&owner===epoch)status(error.code||'unavailable');}
    await estimate;
  }
  async function refreshEstimate(){
    if(!state.preview||!window.selfosEstimate)return;
    state.estimateController?.abort();const controller=new AbortController();state.estimateController=controller;
    const generation=++state.previewGeneration,preview=state.preview;preview.workload={status:'checking'};render();
    try{const result=await window.selfosEstimate.request('upload',preview.id,controller.signal);
      if(generation===state.previewGeneration&&state.preview===preview&&el('dialog').open)preview.workload=result;
    }catch(error){if(generation===state.previewGeneration&&state.preview===preview&&el('dialog').open)preview.workload={status:'unavailable'};}
    finally{if(generation===state.previewGeneration){state.estimateController=null;render();}}
  }
  function transfer(item){
    return new Promise((resolve,reject)=>{const xhr=new XMLHttpRequest();state.xhr=xhr;
      xhr.open('POST','/__knowledge_upload__');xhr.timeout=35000;xhr.setRequestHeader('Content-Type','application/octet-stream');xhr.setRequestHeader('X-SelfOS-Filename',encodeURIComponent(item.name));
      const owner=epoch;xhr.upload.onprogress=event=>{if(!mounted||owner!==epoch)return;item.loaded=event.loaded;render();};
      xhr.onload=()=>{let data;try{data=JSON.parse(xhr.responseText);}catch(error){reject(new Error('unavailable'));return;}
        if(xhr.status===200||xhr.status===201)resolve(data);else reject(new Error(xhr.status===401?'login_required':xhr.status===408?'interrupted':'rejected'));};
      xhr.onerror=()=>reject(new Error('unavailable'));xhr.ontimeout=()=>reject(new Error('interrupted'));xhr.onabort=()=>reject(new Error('interrupted'));xhr.send(item.file);
    });
  }
  async function enqueue(files){
    if(!mounted||state.busy)return;const owner=epoch;const chosen=Array.from(files);if(chosen.length>10){status('too_many');return;}if(!chosen.length)return;
    ++state.listGeneration;invalidate();state.cancelled=false;state.busy=true;let selectionLimited=false;state.queue=chosen.map(file=>({file,name:file.name,size:file.size,loaded:0,status:'queued'}));render();
    for(const item of state.queue){
      if(!mounted||owner!==epoch)return;
      if(state.cancelled){item.status='interrupted';item.file=null;continue;}
      if(!/\.(txt|md|json)$/i.test(item.name)||item.size===0||item.size>20*1024*1024){item.status='rejected';item.file=null;render();continue;}
      item.status='uploading';render();
      try{const result=await transfer(item);if(!mounted||owner!==epoch)return;item.status=result.duplicate?'duplicate':'uploaded';
        const previous=state.documents.get(result.document.id);state.documents.set(result.document.id,{status:'uploaded',processed_parts:0,...previous,...result.document});if(!select(result.document.id))selectionLimited=true;
      }catch(error){if(!mounted||owner!==epoch)return;item.status=error.message;if(error.message==='login_required'){state.cancelled=true;status('login_required');}}
      finally{if(mounted&&owner===epoch){state.xhr=null;item.file=null;render();}}
    }
    if(!mounted||owner!==epoch)return;state.busy=false;el('files').value='';render();if(!state.cancelled)status(selectionLimited?'selection_limit':'local_saved');await loadDocuments();
  }
  function cancel(){state.cancelled=true;state.xhr?.abort();status('interrupted');}
  async function prepare(){
    if(state.busy||state.organizing||!state.selected.size)return;state.estimateController?.abort();const generation=++state.previewGeneration;const controller=new AbortController();state.previewController=controller;state.busy=true;render();status('preparing');
    try{const preview=await request('/__knowledge_upload_preview__',{ids:Array.from(state.selected)},controller);if(generation===state.previewGeneration){state.preview=preview;status('prepared');}}
    catch(error){if(generation===state.previewGeneration)status(error.code||'unavailable');}
    finally{if(generation===state.previewGeneration){state.previewController=null;state.busy=false;render();}}
  }
  function organize(){
    if(state.busy||state.organizing||!state.preview?.sessions.length||window.selfosEstimate?.blocked(state.preview?.workload))return;const id=state.preview.id;
    el('dialog').close();confirmHarvest(false,true,false,'/__knowledge_stream__?upload_preview='+encodeURIComponent(id));
  }
  async function viewSource(id,more=false){
    const generation=++state.sourceGeneration;const current=more?state.source:null;
    state.source={id,text:current?.text||'',next:current?.next??null,loading:true,error:null};
    el('source').hidden=false;render();
    try{const data=await request('/__knowledge_upload_source__?'+new URLSearchParams({id,offset:current?.next||0,limit:24000}));
      if(generation!==state.sourceGeneration)return;state.source={id,text:(current?.text||'')+data.text,next:data.next_offset??null,loading:false,error:null};render();
    }catch(error){if(generation===state.sourceGeneration){state.source.loading=false;state.source.error=error.code||'unavailable';render();}}
  }
  function init(){
    mounted=true;++epoch;
    on(el('open'),'click',open);on(el('close'),'click',()=>el('dialog').close());
    on(el('dialog'),'close',()=>{state.estimateController?.abort();cancelPreview();++state.sourceGeneration;state.source=null;el('source').hidden=true;render();state.returnFocus?.focus();});
    on(el('choose'),'click',()=>el('files').click());on(el('files'),'change',event=>enqueue(event.target.files));
    on(el('cancel'),'click',cancel);on(el('preview'),'click',prepare);on(el('organize'),'click',organize);
    on(el('more'),'click',()=>loadDocuments(true));on(el('source-close'),'click',()=>{++state.sourceGeneration;el('source').hidden=true;state.source=null;render();});on(el('source-more'),'click',()=>viewSource(state.source.id,true));
    on(el('source-retry'),'click',()=>{if(state.source)viewSource(state.source.id,!!state.source.text);});
    const drop=el('drop');on(drop,'keydown',event=>{if(event.key==='Enter'||event.key===' '){event.preventDefault();if(!state.busy)el('files').click();}});
    for(const name of ['dragenter','dragover'])on(drop,name,event=>{event.preventDefault();drop.dataset.dragging='true';});
    on(drop,'dragleave',()=>drop.dataset.dragging='false');on(drop,'drop',event=>{event.preventDefault();drop.dataset.dragging='false';enqueue(event.dataTransfer.files);});
    on(document,'selfos-language',render);on(document,'selfos-import-started',()=>{state.organizing=true;render();});
    on(document,'selfos-import-finished',()=>{state.organizing=false;invalidate();loadDocuments();});if(draft?.open&&!el('dialog').open)el('dialog').showModal();draft=null;render();
  }
  function teardown(){
    draft={open:!!el('dialog')?.open};mounted=false;++epoch;++state.listGeneration;++state.previewGeneration;++state.sourceGeneration;
    rowCleanups.splice(0).forEach(cleanup=>cleanup());cleanups.splice(0).forEach(cleanup=>cleanup());requests.forEach(controller=>controller.abort());requests.clear();
    state.estimateController?.abort();state.estimateController=null;state.cancelled=true;state.xhr?.abort();state.xhr=null;
    state.queue.forEach(item=>{item.file=null;if(['queued','uploading'].includes(item.status))item.status='interrupted';});
    state.busy=false;state.organizing=false;state.previewController=null;state.preview=null;state.source=null;state.returnFocus=null;
  }
  return {init,teardown,open,refresh:loadDocuments};
  },{roots:['#uploads-dialog','#uploads-open']});
  window.selfosUploads={open:(...args)=>window.selfosUI.module('uploads').open(...args),refresh:(...args)=>window.selfosUI.module('uploads').refresh(...args)};
})();
