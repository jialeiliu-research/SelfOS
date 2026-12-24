import shutil
import subprocess
import pytest
from selfos.web.rendering.resources import frontend_text

@pytest.mark.parametrize('owner,resource', [('uploads','uploads.js'),('harness','opencode.js')])
def test_source_owner_remount_aborts_requests_and_rejects_late_results(tmp_path, owner, resource):
    script = r'''
const assert=require('assert/strict'),nodes=new Map(),requests=[],transfers=[],created=[];
global.XMLHttpRequest=class {constructor(){this.upload={};transfers.push(this);}open(){}setRequestHeader(){}send(){}abort(){this.aborted=true;this.onabort?.();}};
class Element {
 constructor(){this.value='';this.open=false;this.hidden=false;this.dataset={};this.children=[];this.listeners=new Map();this.files=[];}
 addEventListener(type,fn){if(!this.listeners.has(type))this.listeners.set(type,new Set());this.listeners.get(type).add(fn);}
 removeEventListener(type,fn){this.listeners.get(type)?.delete(fn);}
 emit(type,event={}){for(const fn of this.listeners.get(type)||[])fn(event);}
 append(...items){this.children.push(...items);}replaceChildren(...items){this.children=items;}before(){}setAttribute(){}focus(){}
 showModal(){this.open=true;}close(){this.open=false;this.emit('close');}
}
function node(id){if(!nodes.has(id))nodes.set(id,new Element());return nodes.get(id);}
global.window=global;global.document=new Element();Object.assign(document,{readyState:'complete',getElementById:node,querySelector:node,createElement:()=>{const item=new Element();created.push(item);return item;}});
global.selfosI18n={t:key=>key,bindText(){},has:()=>true};global.fetch=(url,options)=>new Promise(resolve=>requests.push({url,options,resolve}));
RUNTIME
OWNER_SCRIPT
(async()=>{
 selfosUI.init(document);assert(selfosUI.module('OWNER'));selfosUI.init(document);
 const oldDocumentListeners=[...document.listeners.values()].reduce((n,list)=>n+list.size,0);assert(oldDocumentListeners>0);
 if('OWNER'==='uploads')selfosUploads.open();
 else {selfosHarness.update({entries:[{kind:'opencode_database',path:'/draft'}]},[],false);node('native-entries').children[0].children[2].emit('click');}
 assert.equal(requests.length,1);
 if('OWNER'==='uploads'){
   node('uploads-files').emit('change',{target:{files:[{name:'one.txt',size:2},{name:'two.txt',size:2}]}});
   transfers[0].status=201;transfers[0].responseText=JSON.stringify({document:{id:'kept',original_filename:'one.txt'}});transfers[0].onload();
   for(let n=0;n<10;n++)await Promise.resolve();assert.equal(transfers.length,2);
 }else {node('native-path').value='/unsaved';node('native-kind').value='opencode_database';node('onboarding-project-exclusions').value='draft-project';}
 const listenerCount=()=>created.reduce((total,item)=>total+[...item.listeners.values()].reduce((n,list)=>n+list.size,0),0);
 const initialDynamicListeners=listenerCount();
 for(let n=0;n<50;n++){document.emit('selfos-language');assert.equal(listenerCount(),initialDynamicListeners,'Repeated rendering retains detached listeners');}
 const oldNodes=[...nodes.values(),...created];
 selfosUI.teardown();assert(requests[0].options.signal.aborted,'Read was not aborted');
 assert.equal([...document.listeners.values()].reduce((n,list)=>n+list.size,0),0);
 assert(oldNodes.every(item=>[...item.listeners.values()].every(list=>list.size===0)),'Detached controls retain listeners');
 if('OWNER'==='uploads')assert(transfers[1].aborted,'Upload was not aborted');
 nodes.clear();selfosUI.init(document);
 requests[0].resolve({ok:true,json:async()=>('OWNER'==='uploads'?{items:[{id:'late',original_filename:'late'}],total:1}:{sessions:[],id:'late'})});
 for(let n=0;n<30;n++)await Promise.resolve();assert.equal(requests.length,1,'Stale open chained another request');
 if('OWNER'==='harness'){assert.deepEqual(selfosHarness.entries(),[{kind:'opencode_database',path:'/draft'}]);assert.equal(node('native-path').value,'/unsaved');assert.equal(node('onboarding-project-exclusions').value,'draft-project');assert.equal(node('native-status').textContent,'native.ready');}
 else {assert.equal(transfers.length,2,'Upload mutation replayed');assert.equal(node('uploads-list').children[0].children[0].children[0].checked,true,'Uploaded selection lost');assert.equal(node('uploads-preview').disabled,false,'Cancelled upload left controls frozen');}
 assert.equal([...document.listeners.values()].reduce((n,list)=>n+list.size,0),oldDocumentListeners);
 selfosUI.teardown();
})().catch(error=>{console.error(error);process.exitCode=1;});
'''.replace('RUNTIME',frontend_text('scripts/ui-runtime.js')).replace('OWNER_SCRIPT',frontend_text('scripts/'+resource)).replace('OWNER',owner)
    path=tmp_path/'owner.js';path.write_text(script,encoding='utf-8')
    result=subprocess.run([shutil.which('node'),str(path)],capture_output=True,text=True,encoding='utf-8')
    assert result.returncode==0,result.stderr
