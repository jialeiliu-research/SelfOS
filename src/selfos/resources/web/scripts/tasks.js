(function(window){
 'use strict';
 window.selfosUI.register('tasks',()=>{
  let doc=null,epoch=0,selection=0,selecting=false,busy=false,opened=false,task=null,nonce='',returnFocus=null;
  let draft={objective:'',constraints:'',project:''};const pending=new Set(),cleanup=[];
  const el=id=>doc?.getElementById('tasks-'+id),tr=key=>window.selfosI18n.t('tasks.'+key);
  const node=(tag,text)=>{const n=doc.createElement(tag);if(text!==undefined)n.textContent=text;return n;};
  const label=(tag,key)=>{const n=node(tag);window.selfosI18n.bindText(n,'tasks.'+key);return n;};
  const on=(target,event,handler)=>{target?.addEventListener(event,handler);cleanup.push(()=>target?.removeEventListener(event,handler));};
  function status(key){if(el('status'))window.selfosI18n.bindText(el('status'),'tasks.'+(window.selfosI18n.has('tasks.'+key)?key:'unavailable'));}
  function capture(){if(el('objective'))draft={objective:el('objective').value,constraints:el('constraints').value,project:el('project').value};}
  function abort(){++epoch;++selection;selecting=false;for(const controller of pending)controller.abort();pending.clear();busy=false;}
  function controls(){
   if(!el('form'))return;
   for(const control of el('form').querySelectorAll('textarea,select,button'))control.disabled=busy||selecting||window.selfosReadOnlyDemo===true;
   const valid=task&&!task.error;
   for(const [id,visible] of [['save',valid&&task.state==='awaiting_permission'],['stop',task&&(['created','preparing','executing'].includes(task.state)||busy)],['retry',task&&['stopped','failed','interrupted'].includes(task.state)],['download',valid&&task.state==='completed'],['undo',task&&task.state==='completed']]){
    const button=el(id);button.hidden=!visible;button.disabled=selecting||(busy&&id!=='stop')||(window.selfosReadOnlyDemo===true&&id!=='download');
   }
  }
  async function request(url,options={},blob=false){
   const owner=epoch,controller=new AbortController();pending.add(controller);
   try{
    const response=await window.selfosUI.module('request').request(url,{...options,signal:controller.signal});
    if(owner!==epoch)throw new DOMException('Aborted','AbortError');
    if(!response.ok){const data=await response.json();const error=Error('Task request failed');error.code=String(data.code||'task_unavailable').replace(/^task_/,'');throw error;}
    const result=blob?await response.blob():await response.json();
    if(owner!==epoch)throw new DOMException('Aborted','AbortError');return result;
   }finally{pending.delete(controller);}
  }
  const post=body=>request('/__tasks__',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
  function render(){
   const holder=el('result');if(!holder)return;holder.replaceChildren();controls();
   if(!task)return;
   status(task.error||task.state);
   if(task.stop_after_effect)holder.append(label('p','stop_after_effect'));
   if(task.evidence?.length){holder.append(label('h3','evidence'));
    for(const evidence of task.evidence){const article=node('article');article.append(node('h4',evidence.record.title),node('pre',evidence.text));
     for(const flag of ['historical','conflict','user_corrected'])if(evidence.record[flag])article.append(label('small',flag));
     if(!evidence.record.verified)article.append(label('small','unverified'));
     article.append(label('small','evidence_boundary'));
     for(const source of evidence.sources||[])article.append(node('small',source.file+' · '+source.id));
     const detail=label('button','view_record');detail.type='button';detail.dataset.taskRecord=evidence.record.id;detail.dataset.taskRevision=evidence.revision;article.append(detail);holder.append(article);
    }
   }
   if(task.action_plan?.length){holder.append(label('h3','project_actions'),label('p','proposed_plan'));const list=node('ul');for(const action of task.action_plan){const item=node('li',action.text);item.append(node('small',(action.source_ids||[]).join(', ')));list.append(item);}holder.append(list);}
   if(task.plan?.length){holder.append(label('h3','plan'),label('p','proposed_plan'));const list=node('ol');for(const step of task.plan){const item=node('li');item.append(label('span',step.tool),node('span',' · '),label('span',step.state));list.append(item);}holder.append(list);}
   if(task.events?.length){holder.append(label('h3','events'));for(const event of task.events){const row=node('p');row.append(node('small',event.at),label('span',event.tool),node('span',' · '),label('span',event.state));holder.append(row);}}
  }
  async function refresh(){
   const owner=epoch,chosen=selection,selectedId=task?.id;
   try{
    const [list,context]=await Promise.all([request('/__tasks__'),request('/__knowledge_qa_context__')]);
    if(owner!==epoch||chosen!==selection)return;
    const select=el('project');capture();select.replaceChildren();const all=label('option','all_projects');all.value='';select.append(all);
    for(const project of context.projects||[]){const option=node('option',project.title);option.value=project.id;select.append(option);}select.value=draft.project;
    const holder=el('list');holder.replaceChildren();if(!list.tasks?.length)holder.append(label('p','empty'));
    for(const row of list.tasks||[]){const button=node('button',row.objective);button.type='button';button.dataset.taskId=row.id;holder.append(button);}
    if(selectedId){const result=await request('/__tasks__?'+new URLSearchParams({id:selectedId}));if(owner!==epoch||chosen!==selection||task?.id!==selectedId)return;task=result;render();}
   }catch(error){if(owner===epoch&&error.name!=='AbortError')status(error.code||'unavailable');}
  }
  function open(){opened=true;returnFocus=doc.activeElement;if(!el('dialog').open)el('dialog').showModal();render();refresh();}
  function close(){capture();opened=false;abort();if(el('dialog')?.open)el('dialog').close();controls();returnFocus?.focus();}
  async function prepare(){
   if(busy||selecting||window.selfosReadOnlyDemo===true)return;capture();if(!draft.objective.trim())return;++selection;
   const owner=epoch;busy=true;controls();status('preparing');
   if(!nonce)nonce=window.crypto.randomUUID().replaceAll('-','');
   try{
    task=await post({action:'create',request_id:nonce,...draft,locale:window.selfosI18n.locale});
    if(owner!==epoch)return;controls();
    task=await post({action:'prepare',id:task.id});if(owner!==epoch)return;nonce='';render();
   }catch(error){if(owner===epoch&&error.name!=='AbortError')status(error.code||'unavailable');}
   finally{if(owner===epoch){busy=false;controls();}}
  }
  async function action(name){
   if(!task||selecting||(busy&&name!=='stop')||(window.selfosReadOnlyDemo===true&&name!=='download'))return;++selection;
   const owner=epoch,id=task.id,isStop=name==='stop';if(!isStop){busy=true;controls();}
   try{
    if(name==='download'){
     const content=await request('/__tasks__?'+new URLSearchParams({id,artifact:'1'}),{},true);if(owner!==epoch)return;
     const url=URL.createObjectURL(content),link=node('a');link.href=url;link.download='selfos-brief-'+id+'.md';doc.body.append(link);link.click();link.remove();URL.revokeObjectURL(url);
    }else{
     const body={action:name,id};if(name==='execute')body.grant=['save_brief'];
     const result=await post(body);if(owner!==epoch||task.id!==id)return;task=result;render();
    }
   }catch(error){if(owner===epoch&&error.name!=='AbortError')status(error.code||'unavailable');}
   finally{if(owner===epoch&&!isStop){busy=false;controls();}}
  }
  async function viewRecord(button){
   const owner=epoch;
   try{await request('/__knowledge_qa_citation__?'+new URLSearchParams({record:button.dataset.taskRecord,revision:button.dataset.taskRevision}));if(owner!==epoch)return;close();await window.selfosUI.module('knowledge').openDetail(button.dataset.taskRecord,button.dataset.taskRevision);}
   catch(error){if(owner===epoch&&error.name!=='AbortError')status(error.code||'unavailable');}
  }
  return {open,close,prepare,action,refresh,busy:()=>busy||selecting,
   init(document){doc=document;if(!el('dialog'))return;el('objective').value=draft.objective;el('constraints').value=draft.constraints;
    on(el('form'),'submit',event=>{event.preventDefault();prepare();});
    on(el('form'),'input',()=>{capture();nonce='';});
    on(el('project'),'change',()=>{capture();nonce='';});
    on(el('dialog'),'cancel',event=>{event.preventDefault();close();});
    on(doc,'click',event=>{const button=event.target.closest?.('button');if(!button)return;
     const command=button.dataset.selfosAction;if(command==='tasks.open')open();else if(command==='tasks.close')close();else if(command?.startsWith('tasks.'))action(command.slice(6));
     else if(button.dataset.taskId&&!busy){const owner=epoch,chosen=++selection;selecting=true;task=null;render();request('/__tasks__?'+new URLSearchParams({id:button.dataset.taskId})).then(result=>{if(owner===epoch&&chosen===selection){task=result;render();}}).catch(error=>{if(owner===epoch&&chosen===selection)status(error.code||'unavailable');}).finally(()=>{if(owner===epoch&&chosen===selection){selecting=false;controls();}});}
     else if(button.dataset.taskRecord)viewRecord(button);
    });render();if(opened){if(el('dialog').open)el('dialog').close();el('dialog').showModal();refresh();}
   },
   teardown(){capture();abort();cleanup.splice(0).reverse().forEach(fn=>fn());doc=null;}
  };
 },{dependencies:['locale','request'],roots:['#tasks-dialog','#tasks-open']});
})(window);
