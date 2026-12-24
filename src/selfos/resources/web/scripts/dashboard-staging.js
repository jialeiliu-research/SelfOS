(function(window){'use strict';window.selfosUI.register('staging',()=>{
let _stagingFiles=[],generation=0,applying=false,inflight=null,queued=false,unsubscribe=null,dirty=true,selection=null;
const requests=new Set();let draft=null;
const isOpen=()=>Boolean(document.getElementById('staging-modal').classList.contains?.('open'));
function rememberSelection(){const rows=[...document.querySelectorAll('.staging-file-item')];if(rows.length)selection=new Map(rows.map(row=>[row.dataset.filename,row.classList.contains('selected')]));}
function message(key){const list=document.getElementById('staging-file-list');list.replaceChildren();const status=document.createElement('p');window.selfosI18n.bindText(status,'ui.staging.'+key);list.appendChild(status);}
function invalidate(){dirty=true;if(inflight)queued=true;else if(isOpen())checkStaging();}
async function request(url,options={}){const controller=new AbortController();requests.add(controller);try{const response=await fetch(url,{...options,signal:controller.signal});const data=await response.json();return {ok:response.ok,json:async()=>data};}finally{requests.delete(controller);}}
function checkStaging(){
 if(inflight){queued=true;return inflight;}const owner=generation;dirty=true;
 if(isOpen()){rememberSelection();message('loading');document.getElementById('staging-apply-btn').disabled=true;}
 inflight=request('/__staging__',{cache:'no-store'}).then(response=>{if(!response.ok)throw Error('staging');return response.json();}).then(data=>{
  if(owner!==generation)return;_stagingFiles=data.files||[];const button=document.getElementById('staging-btn');
  button.style.display=_stagingFiles.length?'':'none';window.selfosI18n.bindText(button,'ui.staging.pending',{count:_stagingFiles.length});
  dirty=queued;if(isOpen()){renderFiles();document.getElementById('staging-apply-btn').disabled=applying||dirty;}
 }).catch(()=>{if(owner===generation&&isOpen())message('load_failed');}).finally(()=>{if(owner===generation){inflight=null;if(queued){queued=false;dirty=true;if(isOpen())checkStaging();}}});return inflight;
}
function renderFiles(){
 const owner=generation;const list=document.getElementById('staging-file-list');list.replaceChildren();
 _stagingFiles.forEach((file,index)=>{
  const item=document.createElement('div');item.className='staging-file-item selected';item.dataset.filename=file.name;
  if(selection?.get(file.name)===false)item.classList.remove('selected');
  const name=document.createElement('div');name.className='staging-file-name';name.textContent=file.name;
  const target=document.createElement('div');target.className='staging-file-target';
  window.selfosI18n.bindText(target,'ui.staging.target',()=>({target:file.target||window.selfosI18n.t('ui.staging.unknown_target')}));
  item.append(name,target);item.addEventListener('click',()=>{if(owner===generation)item.classList.toggle('selected');});list.appendChild(item);
 });
 if(!_stagingFiles.length)message('empty');
}
function openStagingModal(){if(isOpen())return;document.getElementById('staging-modal').classList.add('open');if(dirty){if(!inflight)checkStaging();else{message('loading');document.getElementById('staging-apply-btn').disabled=true;}}else renderFiles();}
function closeStagingModal(){rememberSelection();document.getElementById('staging-modal').classList.remove('open');dirty=true;}
function applySelectedStaging(){
 if(applying||dirty||inflight||window.selfosReadOnlyDemo)return;const owner=generation;applying=true;
 const items=document.querySelectorAll('.staging-file-item.selected');
 const filenames=Array.from(items).map(element=>element.dataset.filename);
 if(!filenames.length){applying=false;closeStagingModal();return;}
 const button=document.getElementById('staging-apply-btn');button.disabled=true;
 window.selfosI18n.bindText(button,'ui.staging.applying');
 request('/__staging__/apply',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({files:filenames})})
 .then(async response=>{const data=await response.json();if(!response.ok||data.ok===false||(Array.isArray(data.errors)&&data.errors.length))throw Error('staging_failed');if(owner!==generation)return;closeStagingModal();checkStaging();window.selfosI18n.bindText(button,'ui.staging.apply');})
 .catch(()=>{if(owner===generation)window.selfosI18n.bindText(button,'ui.staging.failed');})
 .finally(()=>{if(owner===generation){applying=false;button.disabled=false;}});
}

function backdrop(event){if(event.target===event.currentTarget)closeStagingModal();}
function action(event){const node=event.target.closest?.('[data-selfos-action]');if(!node||!document.contains(node)||!node.closest('#staging-modal,#staging-btn'))return;const actions={'staging.open':openStagingModal,'staging.close':closeStagingModal,'staging.apply':applySelectedStaging};if(!Object.hasOwn(actions,node.dataset.selfosAction))return;event.preventDefault();actions[node.dataset.selfosAction]();}
function init(){++generation;dirty=true;document.addEventListener('click',action);document.getElementById('staging-modal').addEventListener('click',backdrop);unsubscribe=window.selfosUI.module('jobs').subscribe(state=>{if(state.event==='finished')invalidate();});if(draft){_stagingFiles=draft.files;selection=new Map(_stagingFiles.map(file=>[file.name,draft.selected.includes(file.name)]));if(draft.open){document.getElementById('staging-modal').classList.remove('open');openStagingModal();}draft=null;}}
function teardown(){rememberSelection();draft={files:_stagingFiles,open:isOpen(),selected:_stagingFiles.filter(file=>selection?.get(file.name)!==false).map(file=>file.name)};++generation;for(const controller of requests)controller.abort();requests.clear();inflight=null;queued=false;applying=false;document.getElementById('staging-apply-btn').disabled=false;unsubscribe?.();unsubscribe=null;document.removeEventListener('click',action);document.getElementById('staging-modal').removeEventListener('click',backdrop);}
return {refresh:checkStaging,open:openStagingModal,close:closeStagingModal,apply:applySelectedStaging,init,teardown,busy:()=>requests.size>0};
},{dependencies:['jobs','request','locale'],roots:['#staging-modal','#staging-btn']});
for(const [name,method]of Object.entries({checkStaging:'refresh',openStagingModal:'open',closeStagingModal:'close',applySelectedStaging:'apply'}))if(!window[name])window[name]=(...args)=>window.selfosUI.module('staging')[method](...args);
})(window);
