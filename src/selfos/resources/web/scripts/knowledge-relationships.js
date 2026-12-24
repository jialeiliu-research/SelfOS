(function(window){'use strict';window.selfosUI.register('relationships',()=>{
 const requests=new Set(),cleanups=[],states=new Map();let host=null,state=null,navigate=null,generation=0;
 const tr=(key)=>window.selfosI18n.t('relationships.'+key);
 const node=(tag,text)=>{const el=document.createElement(tag);if(text!==undefined)el.textContent=text;return el;};
 const button=(key,action,data={})=>{const el=node('button',tr(key));el.type='button';el.dataset.selfosAction='relationships.'+action;Object.assign(el.dataset,data);const read=['open','pick','more','candidates-more','retry'].includes(action);el.disabled=!!state.pending||!!state.loading||(!read&&!!window.selfosReadOnlyDemo);return el;};
 async function request(path,body,attempt=0){const owner=generation,controller=new AbortController();requests.add(controller);try{const response=await fetch(path,{cache:'no-store',signal:controller.signal,...(body?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}:{})});const result=await response.json();if(!response.ok){if(result.code==='relationships_busy'&&attempt<3){await new Promise(resolve=>setTimeout(resolve,40*2**attempt));if(owner!==generation)throw Error('Aborted');return request(path,body,attempt+1);}throw Object.assign(Error(result.code||'unavailable'),{code:result.code});}return result;}finally{requests.delete(controller);}}
 function render(){
  if(!host||!document.contains(host)||!state)return;host.replaceChildren(node('h3',tr('title')),node('p',tr('intro')));
  const status=node('p',state.error?tr('error'):state.pending?tr('saving'):state.view?'':tr('loading'));status.setAttribute('role','status');host.append(status);
  if(state.error){const retry=button('retry','retry');retry.disabled=!!state.pending&&!!window.selfosReadOnlyDemo;host.append(retry);}
  if(!state.view)return;
  for(const item of state.view.items){
   const row=node('article');row.className='kr-item';row.append(node('p',tr(item.origin)+' · '+tr(item.status)));
   if(item.availability==='current'){
    const open=button('open','open',{recordId:item.target.id});open.textContent=item.target.title;open.disabled=false;row.append(open);
    row.append(node('p',tr(item.type)));if(item.note)row.append(node('p',item.note));
    else if(item.reason_key)row.append(node('p',window.selfosI18n.t(item.reason_key)));
   }else row.append(node('p',tr(item.availability)));
   const controls=node('div');controls.className='kr-actions';
   if(item.status==='proposed'){controls.append(button('accept','accept',{target:item.id}),button('reject','reject',{target:item.id}));}
   else if(item.origin==='structural'&&item.status==='active'){controls.append(button('reject','reject',{edge:JSON.stringify(item.edge)}));}
   if(!['removed','rejected'].includes(item.status)&&item.origin!=='structural')controls.append(button('remove','remove',{target:item.id}));
   if(item.action_id)controls.append(button('undo','undo',{target:item.action_id}));row.append(controls);host.append(row);
  }
  if(!state.view.items.length)host.append(node('p',tr('empty')));
  if(state.view.has_more)host.append(button('more','more'));
  const controls=node('div');controls.className='kr-actions';controls.append(button('pick','pick'),button('suggest','suggest'));host.append(controls);
  if(state.candidates){
   const form=node('div');form.className='kr-form';const select=node('select');select.dataset.relationshipTarget='';select.setAttribute('aria-label',tr('target'));
   for(const item of state.candidates.items){const option=node('option',item.title);option.value=item.id;select.append(option);}select.value=state.chosen||state.candidates.items[0]?.id||'';state.chosen=select.value;
   const query=node('input');query.value=state.query;query.dataset.relationshipQuery='';query.setAttribute('aria-label',tr('search'));query.placeholder=tr('search');form.append(query,button('search','pick'),select);
   if(state.candidates.has_more)form.append(button('candidates_more','candidates-more'));
   const type=node('select');type.dataset.relationshipType='';type.setAttribute('aria-label',tr('type'));for(const kind of ['related_to','derived_from','applies_to']){const option=node('option',tr(kind));option.value=kind;type.append(option);}type.value=state.type;
   const note=node('textarea');note.dataset.relationshipNote='';note.value=state.note;note.maxLength=400;note.setAttribute('aria-label',tr('note'));note.placeholder=tr('note');form.append(type,note,button('add','add'));host.append(form);
  }
 }
 async function load(more=false){const owner=generation,current=state;current.loading=true;render();try{const view=await request('/__knowledge_relationships__?'+new URLSearchParams({record:current.id,offset:more?current.view.items.length:0}));if(owner!==generation)return;if(more&&current.view.revision===view.revision)view.items=[...current.view.items,...view.items];current.view=view;current.error=false;}catch(error){if(owner===generation)current.error=true;}finally{if(owner===generation){current.loading=false;render();}}}
 async function pick(more=false){const owner=generation,current=state,query=current.query,previous=current.candidates;const append=more&&previous&&current.candidateQuery===query;current.loading=true;render();try{let result=await request('/__knowledge_relationships__?'+new URLSearchParams({record:current.id,mode:'candidates',query,offset:append?previous.items.length:0}));if(owner!==generation)return;if(append&&previous.revision!==result.revision){result=await request('/__knowledge_relationships__?'+new URLSearchParams({record:current.id,mode:'candidates',query,offset:0}));if(owner!==generation)return;}else if(append)result.items=[...previous.items,...result.items];current.candidates=result;current.candidateQuery=query;current.error=false;}catch(error){if(owner===generation)current.error=true;}finally{if(owner===generation){current.loading=false;render();}}}
 async function mutate(payload){
  if(window.selfosReadOnlyDemo)return;const owner=generation,current=state;current.pending=payload;current.error=false;render();
  try{await request('/__knowledge_relationships__',payload);if(owner!==generation)return;current.pending=null;current.candidates=null;await load();}
  catch(error){if(owner===generation){current.error=true;if(error.code)current.pending=null;render();}}
 }
 function action(event){
  const target=event.target.closest?.('[data-selfos-action]');if(!host||!target||!host.contains(target)||event.type!=='click')return;
  const name=target.dataset.selfosAction;if(!name.startsWith('relationships.'))return;event.preventDefault();const operation=name.slice(14);
  if(operation==='open'){navigate(target.dataset.recordId);return;}if(operation==='pick'){pick();return;}if(operation==='candidates-more'){pick(true);return;}if(operation==='more'){load(true);return;}
  if(operation==='retry'){if(state.pending)mutate(state.pending);else load();return;}if(state.pending||!state.view)return;
  let payload={operation,revision:state.view.revision,request_id:crypto.randomUUID().replaceAll('-','')};
  if(operation==='suggest')payload.record=state.id;
  else if(operation==='add'){if(!state.chosen)return;Object.assign(payload,{from_id:state.id,to_id:state.chosen,type:state.type,note:state.note});if(state.candidates)payload.revision=state.candidates.revision;}
  else if(operation==='reject'&&target.dataset.edge)payload.edge=JSON.parse(target.dataset.edge);
  else if(['accept','reject','remove','undo'].includes(operation))payload.target=target.dataset.target;else return;
  mutate(payload);
 }
 function edit(event){if(!host||!host.contains(event.target)||!state)return;const el=event.target;if(el.hasAttribute('data-relationship-target'))state.chosen=el.value;if(el.hasAttribute('data-relationship-note'))state.note=el.value;if(el.hasAttribute('data-relationship-type'))state.type=el.value;if(el.hasAttribute('data-relationship-query'))state.query=el.value;}
 function mount(parent,item,open){const owner=++generation;host=node('section');host.id='kb-relationships';parent.append(host);navigate=open;state=states.get(item.id)||{id:item.id,view:null,candidates:null,query:'',note:'',type:'related_to',chosen:'',pending:null,error:false};states.set(item.id,state);while(states.size>20)states.delete(states.keys().next().value);render();const pending=state.pending;load().then(()=>{if(owner===generation&&pending&&state.pending===pending)mutate(pending);});}
 // The detail owner can mount us during its init; retain that request's owner.
 function init(){for(const [type,callback]of [['click',action],['input',edit],['change',edit],['selfos-language',render]]){document.addEventListener(type,callback);cleanups.push(()=>document.removeEventListener(type,callback));}}
 function teardown(){++generation;for(const controller of requests)controller.abort();requests.clear();cleanups.splice(0).reverse().forEach(fn=>fn());host=null;}
 return {mount,init,teardown,busy:()=>requests.size>0};
},{dependencies:['request','locale'],roots:['#kb-detail']});
window.mountKnowledgeRelationships=(...args)=>window.selfosUI.module('relationships').mount(...args);
})(window);
