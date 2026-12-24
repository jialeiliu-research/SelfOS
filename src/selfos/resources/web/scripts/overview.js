(function(window){'use strict';window.selfosUI.register('overview',()=>{
let generation=0,fetching=false,queued=false,unsubscribe=null;const requests=new Set();
async function updateKnowledgeOverview() {
 if(document.body?.dataset.selfosPage==='life')return;
 if(fetching){queued=true;return;}fetching=true;const current=generation,controller=new AbortController();requests.add(controller);
 const i=window.selfosI18n,status=document.getElementById('knowledge-overview-status');
 try {
  const response=await fetch('/__knowledge_summary__',{cache:'no-store',signal:controller.signal});if(!response.ok)throw Error('knowledge_unavailable');
  const data=await response.json();if(current!==generation)return;
  for(const key of ['cards','lessons','personal_facts','preferences','history'])i.bindText('knowledge-count-'+key,'ui.common.value',{value:data.counts[key]||0});
  document.getElementById('knowledge-connection-dot').classList.add('ready');
  i.bindText(status,data.saved_checkpoints?'ui.overview.saved':'ui.overview.local',{count:data.saved_checkpoints||0});
 }catch(error){if(current!==generation)return;document.getElementById('knowledge-connection-dot').classList.remove('ready');i.bindText(status,'ui.overview.offline');}finally{controller.abort();requests.delete(controller);if(current===generation){fetching=false;if(queued){queued=false;updateKnowledgeOverview();}}}
}
function action(event){const button=event.target.closest?.('[data-selfos-action]');if(!button||!document.contains(button)||!button.closest('.knowledge-overview'))return;const actions={'overview.browse':()=>window.selfosUI.module('knowledge').browse('projects'),'overview.build':()=>window.selfosUI.module('import-center').open(),'overview.import':()=>window.selfosUI.module('import-center').open(),'overview.ask':()=>{const chat=window.selfosUI.module('chat');chat.setMode('knowledge');chat.open();document.getElementById('chat-input')?.focus();},'overview.settings':()=>window.selfosUI.module('import-settings').open()};if(!Object.hasOwn(actions,button.dataset.selfosAction))return;event.preventDefault();actions[button.dataset.selfosAction]();}
function init(){++generation;document.addEventListener('click',action);document.addEventListener('selfos-counts-invalidated',updateKnowledgeOverview);unsubscribe=window.selfosUI.module('jobs').subscribe(state=>{if(state.kind==='knowledge'&&state.event==='finished')updateKnowledgeOverview();});updateKnowledgeOverview();}
function teardown(){++generation;document.removeEventListener('click',action);document.removeEventListener('selfos-counts-invalidated',updateKnowledgeOverview);for(const controller of requests)controller.abort();requests.clear();fetching=false;queued=false;unsubscribe?.();unsubscribe=null;}
return {refresh:updateKnowledgeOverview,init,teardown,busy:()=>requests.size>0};
},{dependencies:['jobs','knowledge','import-settings','request','locale'],roots:['.knowledge-overview']});
if(!window.updateKnowledgeOverview)window.updateKnowledgeOverview=(...args)=>window.selfosUI.module('overview').refresh(...args);
})(window);
