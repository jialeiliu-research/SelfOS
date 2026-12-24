(function(window){'use strict';
window.selfosUI.register('schedule',()=>{
 let document=null,generation=0,timer=null,observer=null,lastData=null;
 const requests=new Set(),cleanups=[];
 const el=id=>document.getElementById(id),dialog=()=>el('schedule-settings');
 function on(node,type,fn){node.addEventListener(type,fn);cleanups.push(()=>node.removeEventListener(type,fn));}
 function feedback(key){window.selfosI18n.bindText(el('schedule-feedback'),'schedule.'+key);}
 async function request(body,path='/__knowledge_schedule__'){const controller=new AbortController();requests.add(controller);try{
  const response=await window.selfosUI.module('request').request(path,{method:body===undefined?'GET':'POST',headers:{'Content-Type':'application/json'},body:body===undefined?undefined:JSON.stringify(body),signal:controller.signal});
  if(!response.ok)throw Error('schedule');return await response.json();
 }finally{requests.delete(controller);}}
 function controls(disabled){for(const node of dialog().querySelectorAll('input,select,button'))if(!node.classList.contains('selfos-dismiss')&&node.dataset.selfosNavigation!=='back')node.disabled=disabled;}
 function date(value){return new Intl.DateTimeFormat(document.documentElement.lang||'en',{dateStyle:'medium',timeStyle:'short'}).format(new Date(value*1000));}
 function renderStatus(data){lastData=data;const next=el('schedule-next'),last=el('schedule-last');
  if(data.state.next_run===null)window.selfosI18n.bindText(next,'schedule.none');else{next.removeAttribute('data-i18n');next.textContent=date(data.state.next_run);}
  if(!data.state.last_result)window.selfosI18n.bindText(last,'schedule.never');else{last.removeAttribute('data-i18n');last.textContent=window.selfosI18n.t('schedule.last_result',{status:window.selfosI18n.t('schedule.outcome.'+data.state.last_result.status),time:date(data.state.last_result.finished_at)});}
  el('schedule-stop').disabled=!data.job.running||data.job.phase==='stopping';
 }
 function fill(data){el('schedule-enabled').checked=data.config.enabled;el('schedule-frequency').value=String(data.config.interval_minutes);el('schedule-limit').value=String(data.config.max_requests);
  const sources=el('schedule-sources');sources.replaceChildren();
  for(const entry of data.available){const label=document.createElement('label'),input=document.createElement('input'),span=document.createElement('span'),kind=document.createElement('span'),path=document.createElement('small');
   label.className='schedule-source';input.type='checkbox';input.value=JSON.stringify(entry);input.checked=data.config.entries.some(item=>item.kind===entry.kind&&item.path===entry.path);
   window.selfosI18n.bindText(kind,'schedule.'+entry.kind);path.textContent=entry.path;span.append(kind,path);label.append(input,span);sources.append(label);
  }
  if(!data.available.length){const note=document.createElement('p');window.selfosI18n.bindText(note,'schedule.no_sources');sources.append(note);}renderStatus(data);
 }
 async function load(){const current=generation;controls(true);feedback('loading');try{const data=await request();if(current!==generation||!dialog().open)return;fill(data);el('schedule-feedback').textContent='';el('schedule-feedback').removeAttribute('data-i18n');}
  catch(error){if(current===generation&&dialog().open)feedback('error');}finally{if(current===generation){controls(false);if(lastData)renderStatus(lastData);}}
 }
 async function refresh(){if(!dialog().open||document.hidden||requests.size)return;const current=generation;try{const data=await request();if(current===generation&&dialog().open)renderStatus(data);}catch(error){if(current===generation&&dialog().open)feedback('error');}}
 function open(){if(dialog().open)return;++generation;dialog().showModal();load();}
 function close(){dialog().close();}
 async function stop(){if(!lastData?.job.running||window.selfosReadOnlyDemo)return;const current=generation;el('schedule-stop').disabled=true;try{
  await request({job_id:lastData.job.job_id},'/__knowledge_stop__');if(current!==generation||!dialog().open)return;feedback('stopping');await refresh();
 }catch(error){if(current===generation&&dialog().open){feedback('error');renderStatus(lastData);}}}
 async function save(){if(window.selfosReadOnlyDemo)return;const current=generation;controls(true);feedback('loading');try{
  const value={version:1,enabled:el('schedule-enabled').checked,entries:Array.from(el('schedule-sources').querySelectorAll('input:checked'),input=>JSON.parse(input.value)),interval_minutes:Number(el('schedule-frequency').value),max_requests:Number(el('schedule-limit').value)};
  const data=await request(value);if(current!==generation||!dialog().open)return;fill(data);feedback('saved');
 }catch(error){if(current===generation&&dialog().open)feedback('error');}finally{if(current===generation){controls(false);if(lastData)renderStatus(lastData);}}}
 function action(event){const node=event.target.closest?.('[data-selfos-action]');if(!node||!document.contains(node)||!node.closest('#schedule-settings'))return;
  const actions={'schedule.close':['click',close],'schedule.save':['submit',save],'schedule.sources':['click',()=>{close();window.selfosUI.module('import-center').open();}],'schedule.stop':['click',stop]};
  const entry=actions[node.dataset.selfosAction];if(!entry||entry[0]!==event.type)return;event.preventDefault();entry[1]();
 }
 function polling(){clearInterval(timer);timer=null;if(dialog().open)timer=setInterval(refresh,5000);}
 return {open,close,init(doc){document=doc;++generation;on(document,'click',action);on(document,'submit',action);on(document,'selfos-language',()=>{if(lastData)renderStatus(lastData);});
  on(dialog(),'close',()=>{if(dialog().open)return;++generation;for(const controller of requests)controller.abort();clearInterval(timer);timer=null;});
  observer=new MutationObserver(polling);observer.observe(dialog(),{attributes:true,attributeFilter:['open']});polling();
  if(dialog().open){controls(false);if(el('schedule-sources').childElementCount)refresh();else load();}
 },teardown(){++generation;observer?.disconnect();clearInterval(timer);timer=null;for(const controller of requests)controller.abort();requests.clear();cleanups.splice(0).reverse().forEach(cleanup=>cleanup());document=null;}};
},{dependencies:['request','locale'],roots:['#schedule-settings']});
})(window);
