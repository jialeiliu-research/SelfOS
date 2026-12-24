(function(window){'use strict';window.selfosUI.register('changes',()=>{
 const requests=new Set(),cleanups=[],actions=new WeakMap(),pending=new Map();let mounted=false,epoch=0,draft=null,opening=null,ignoreClose=0;
 function on(node,type,handler){if(!node)return;node.addEventListener(type,handler);cleanups.push(()=>node.removeEventListener(type,handler));}
 function click(node,handler){actions.set(node,handler);on(node,'click',handler);}
 function restoreActions(node){const handler=actions.get(node);if(handler)on(node,'click',handler);for(const child of node.childNodes||[])restoreActions(child);}
 const el=id=>document.getElementById(id);
 const tr=(key,values={})=>window.selfosI18n.t('changes.'+key,values);
 const text=(tag,value)=>{const node=document.createElement(tag);window.selfosI18n.bindText(node,'ui.common.value',()=>({value:typeof value==='function'?value():value}));return node;};
 const button=(value,handler)=>{const node=text('button',value);node.type='button';click(node,handler);return node;};
 let generation=0,detailGeneration=0,sourceGeneration=0,listCursor=null,listProof=null,detailCursor=null,event=null,source=null,recordTarget=null,recordCursor=null;
 async function request(path,query){const controller=new AbortController();requests.add(controller);try{const response=await fetch(path+'?'+new URLSearchParams(query),{signal:controller.signal});const data=await response.json();if(!response.ok)throw new Error(data.status||'history_unavailable');return data;}finally{requests.delete(controller);}}
 function status(key,target='changes-status'){el(target).replaceChildren(text('span',()=>tr(key)));}
 function clearSource(){pending.delete('source');sourceGeneration++;source=null;el('changes-source-text').replaceChildren();el('changes-source-text').hidden=true;el('changes-source-more').hidden=true;el('changes-source-status').replaceChildren();}
 async function list(more=false){
   if(!mounted)return;const retry=()=>list(more);pending.set('list',retry);
   const current=++generation;detailGeneration++;pending.delete('detail');pending.delete('record');clearSource();el('changes-more').hidden=true;status('loading');
   if(!more){listCursor=null;listProof=null;event=null;el('changes-operations').replaceChildren();el('changes-before-after').replaceChildren(text('p',()=>tr('select')));el('changes-detail-more').hidden=true;}
   try{const data=await request('/__knowledge_changes__',{category:el('changes-category').value,action:el('changes-action').value,conflict:String(el('changes-conflicts').checked),...(listCursor?{cursor:listCursor}:{})});
     if(current!==generation)return;if(data.status!=='verified'){status(data.status);return;}listCursor=data.cursor;listProof=data.cursor;
     for(const item of data.items){const entry=document.createElement('button');entry.type='button';entry.append(text('span',()=>tr(item.kind)+' · '+tr(item.state)+' · '+window.selfosI18n.date(item.recorded_at,{timeStyle:'short'})));click(entry,()=>detail(item.id,false,entry));entry.className='changes-operation';entry.dataset.event=item.id;entry.setAttribute('aria-pressed','false');
       entry.append(text('p',()=>Object.entries(item.counts).map(([key,value])=>tr(key)+': '+window.selfosI18n.number(value)).join(' · ')));if(item.conflict_count)entry.append(text('p',()=>tr('conflict')+': '+item.conflict_count));el('changes-operations').append(entry);}
     el('changes-more').hidden=!data.has_more;status(data.boundary?'not_included':el('changes-operations').childElementCount?'verified':'empty');
   }catch(error){if(current===generation)status(error.message);}finally{if(pending.get('list')===retry)pending.delete('list');}
 }
 function snapshots(items,label,eventId,proof){const box=document.createElement('div');box.append(text('h4',()=>tr(label)));if(!items.length)box.append(text('p',()=>tr('no_value')));
   for(const snapshot of items){const record=snapshot.record;for(const value of [record.title,record.value,record.text,record.intent].filter(Boolean))box.append(text('p',value));
     if(record.scope)box.append(text('p',()=>tr('scope')+': '+record.scope));if(record.valid_from)box.append(text('p',()=>tr('effective')+': '+record.valid_from));
     if(record.valid_until)box.append(text('p',()=>tr('valid_until')+': '+record.valid_until));
     if(record.status)box.append(text('p',()=>tr('status')+': '+(window.selfosI18n.has('search.status_'+record.status)?window.selfosI18n.t('search.status_'+record.status):record.status)));
     for(const key of ['decisions','blockers','next_steps'])if(record[key]?.length){box.append(text('h4',()=>window.selfosI18n.t('search.'+key)));for(const value of record[key])box.append(text('p',value));}
     for(const id of snapshot.source_ids)box.append(button(()=>tr('source')+' · '+id.slice(0,12),()=>viewSource(eventId,id,proof)));}
   return box;
 }
 async function detail(id,more=false,entry=null){
   if(!mounted)return;const retry=()=>detail(id,more,entry);pending.set('detail',retry);
   const current=++detailGeneration;clearSource();event=id;status('loading');el('changes-detail-more').hidden=true;
   if(!more){detailCursor=listProof;el('changes-before-after').replaceChildren();for(const node of el('changes-operations').children)node.setAttribute('aria-pressed',String(node===entry));}
   try{const data=await request('/__knowledge_change__',{id,...(detailCursor?{cursor:detailCursor}:{})});if(current!==detailGeneration)return;detailCursor=data.cursor||detailCursor;
     if(data.status!=='verified'){status(data.status);el('changes-detail-more').hidden=!data.has_more;return;}
     if(data.reverted_receipts?.length&&!more){el('changes-before-after').append(text('h3',()=>tr('reverted_targets')));for(const target of data.reverted_receipts)el('changes-before-after').append(button(target,()=>{listProof=data.cursor;detail(target);}));}
     for(const change of data.items){const box=document.createElement('article');box.className='changes-change';box.append(text('h3',()=>window.selfosI18n.t('search.'+change.category)+' · '+tr(change.action)));if(change.conflict)box.append(text('p',()=>tr('conflict')));
       box.append(text('p',()=>window.selfosI18n.has('changes.'+change.reason)?tr(change.reason):tr('reason')+': '+change.reason));const values=document.createElement('div');values.className='changes-values';values.append(snapshots(change.before,'before',id,data.cursor),snapshots(change.after,'after',id,data.cursor));box.append(values);
       box.append(button(()=>tr('current'),()=>{el('knowledge-changes').close();window.browseKnowledge(change.category);}));el('changes-before-after').append(box);}
     status(data.state);el('changes-detail-more').hidden=!data.has_more;
   }catch(error){if(current===detailGeneration)status(error.message);}finally{if(pending.get('detail')===retry)pending.delete('detail');}
 }
 async function viewSource(eventId,id,proof,more=false){
   if(!mounted)return;const retry=()=>viewSource(eventId,id,proof,more);
   if(!more)clearSource();pending.set('source',retry);const current=++sourceGeneration;status('loading','changes-source-status');el('changes-source-more').hidden=true;
   const offset=more&&source?source.offset:0;
   try{const data=await request('/__knowledge_change_source__',{id:eventId,source:id,cursor:proof,offset});if(current!==sourceGeneration)return;
     if(data.status!=='verified'){status(data.status,'changes-source-status');source={eventId,id,proof:data.cursor||proof,offset};el('changes-source-more').hidden=data.status!=='verification_pending';return;}
     if(!more)el('changes-source-text').replaceChildren();el('changes-source-text').append(document.createTextNode(data.text));el('changes-source-text').hidden=false;status('verified','changes-source-status');
     source={eventId,id,proof,offset:data.next_offset};el('changes-source-more').hidden=data.next_offset===null;
   }catch(error){if(current===sourceGeneration)status(window.selfosI18n.has('changes.'+error.message)?error.message:'source_missing','changes-source-status');}finally{if(pending.get('source')===retry)pending.delete('source');}
 }
 async function findRecord(more=false){
   if(!mounted)return;const retry=()=>findRecord(more);pending.set('record',retry);
   const current=++detailGeneration;status('loading');if(!more)recordCursor=null;
   try{const data=await request('/__knowledge_record_changes__',{record:recordTarget,...(recordCursor?{cursor:recordCursor}:{})});if(current!==detailGeneration)return;recordCursor=data.cursor;
     if(data.status==='verified'){recordTarget=null;listProof=data.cursor;detail(data.id);}else{status(data.status);el('changes-detail-more').hidden=!data.has_more;}
   }catch(error){if(current===detailGeneration)status(error.message);}finally{if(pending.get('record')===retry)pending.delete('record');}
 }
 async function open(id,category='all',record=null){if(!mounted)return;const life=epoch,intent={id,category,record};opening=intent;el('changes-category').value=category;if(!el('knowledge-changes').open)el('knowledge-changes').showModal();await list();if(!mounted||life!==epoch||opening!==intent)return;opening=null;recordTarget=record;if(record)await findRecord();else if(id)await detail(id);}
 const regions=['changes-status','changes-operations','changes-before-after','changes-source-status','changes-source-text'];
 const controls=['changes-more','changes-detail-more','changes-source-more','changes-source-text'];
 function init(){if(mounted)return;mounted=true;++epoch;
  on(el('knowledge-changes-entry'),'click',()=>{if(!el('knowledge-changes').open)el('knowledge-changes').showModal();list();});
  on(el('changes-close'),'click',()=>el('knowledge-changes').close());
  on(el('knowledge-changes'),'close',()=>{if(ignoreClose){--ignoreClose;return;}++epoch;++generation;++detailGeneration;clearSource();opening=null;pending.clear();for(const controller of requests)controller.abort();});
  for(const id of ['changes-category','changes-action','changes-conflicts'])on(el(id),'change',()=>list());
  on(el('changes-restart'),'click',()=>{recordTarget=null;list();});on(el('changes-more'),'click',()=>list(true));on(el('changes-detail-more'),'click',()=>recordTarget?findRecord(true):detail(event,true));
  on(el('changes-source-more'),'click',()=>{if(source)viewSource(source.eventId,source.id,source.proof,true);});
  const saved=draft;draft=null;if(saved){el('changes-category').value=saved.category;el('changes-action').value=saved.action;el('changes-conflicts').checked=saved.conflicts;for(const [id,nodes]of saved.regions){el(id).replaceChildren(...nodes);for(const node of nodes)restoreActions(node);}for(const [id,hidden]of saved.controls)el(id).hidden=hidden;if(saved.open){if(el('knowledge-changes').open){++ignoreClose;el('knowledge-changes').close();}el('knowledge-changes').showModal();if(saved.opening)open(saved.opening.id,saved.opening.category,saved.opening.record);else for(const retry of saved.pending)retry();}}
 }
 function teardown(){if(!mounted)return;draft={category:el('changes-category').value,action:el('changes-action').value,conflicts:el('changes-conflicts').checked,open:el('knowledge-changes').open,regions:regions.map(id=>[id,[...el(id).childNodes]]),controls:controls.map(id=>[id,el(id).hidden]),pending:[...pending.values()],opening};mounted=false;++epoch;++generation;++detailGeneration;++sourceGeneration;opening=null;pending.clear();for(const controller of requests)controller.abort();requests.clear();cleanups.splice(0).reverse().forEach(cleanup=>cleanup());}
 return {init,teardown,open,busy:()=>requests.size>0};
},{dependencies:['request','locale'],roots:['#knowledge-changes','#knowledge-changes-entry']});
if(!window.openKnowledgeChanges)window.openKnowledgeChanges=(...args)=>window.selfosUI.module('changes').open(...args);
})(window);
