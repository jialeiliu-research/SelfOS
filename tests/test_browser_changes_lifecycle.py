import json
import shutil
import subprocess

from selfos.web.rendering.resources import frontend_text


def test_changes_remount_preserves_filters_history_and_cancels_pending_bodies(tmp_path):
    script = r'''
const assert=require('node:assert/strict'),vm=require('node:vm'),nodes=new Map(),requests=[];let writes=0;
class Element {
 constructor(){this.children=[];this.dataset={};this.value='all';this.checked=false;this.hidden=false;this.open=false;this.listeners=new Map();}
 append(...children){writes++;this.children.push(...children);}replaceChildren(...children){writes++;this.children=children;}
 get childNodes(){return this.children;}get childElementCount(){return this.children.length;}
 setAttribute(){writes++;}addEventListener(type,fn){if(!this.listeners.has(type))this.listeners.set(type,new Set());this.listeners.get(type).add(fn);}
 removeEventListener(type,fn){this.listeners.get(type)?.delete(fn);}
 emit(type){for(const fn of [...(this.listeners.get(type)||[])])fn({target:this,type});}
 showModal(){this.open=true;}close(){this.open=false;setImmediate(()=>this.emit('close'));}
}
const node=id=>{if(!nodes.has(id))nodes.set(id,new Element());return nodes.get(id);};
global.window=global;global.document={getElementById:node,querySelector:selector=>node(selector.slice(1)),createElement:()=>new Element(),createTextNode:()=>new Element()};
global.selfosI18n={t:key=>key,has:()=>false,date:String,number:String,bindText(){writes++;}};
global.fetch=(url,options)=>new Promise(resolve=>requests.push({url,options,resolve}));
RUNTIME
selfosUI.register('request',()=>({}));selfosUI.register('locale',()=>({}));
OWNERS
const settle=()=>new Promise(resolve=>setImmediate(resolve));
(async()=>{
 assert.equal(node('knowledge-changes-entry').listeners.size,0,'Changes bound before initialization');
 selfosUI.init(document);selfosUI.init(document);vm.runInThisContext(OWNERS_JSON);selfosUI.init(document);
 assert.equal(requests.length,0);node('knowledge-changes-entry').emit('click');assert.equal(requests.length,1,'Duplicate entry listeners');
 requests[0].resolve({ok:true,json:async()=>({status:'verified',cursor:'proof',items:[{id:'receipt',kind:'added',state:'verified',recorded_at:'2026-11-18',counts:{added:1}}],has_more:true})});await settle();
 const card=node('changes-operations').children[0];card.emit('click');assert.equal(requests.length,2);
 let finishBody;requests[1].resolve({ok:true,json:()=>new Promise(resolve=>finishBody=resolve)});await settle();
 node('changes-category').value='projects';node('changes-action').value='updated';node('changes-conflicts').checked=true;
 selfosUI.teardown();assert(requests[1].options.signal.aborted,'Body parsing lost request ownership');writes=0;
 finishBody({status:'verified',cursor:'late',items:[],state:'verified'});await settle();assert.equal(writes,0,'Stale detail changed UI');
 nodes.clear();selfosUI.init(document);assert.equal(node('changes-category').value,'projects');assert.equal(node('changes-action').value,'updated');assert.equal(node('changes-conflicts').checked,true);
 assert.equal(node('changes-operations').children[0],card,'Remount lost displayed history');assert.equal(node('knowledge-changes').open,true);
 assert.equal(requests.length,3,'Interrupted read was not resumed');
 const before=requests.length;node('changes-more').emit('click');assert.equal(requests.length,before+1);assert.equal(new URL(requests.at(-1).url,'http://localhost').searchParams.get('cursor'),'proof');
 selfosUI.teardown();selfosUI.init(document);await settle();assert.equal(requests.at(-1).options.signal.aborted,false,'Queued restoration close canceled remounted reads');
 selfosUI.teardown();const count=requests.length;await window.openKnowledgeChanges('stale');assert.equal(requests.length,count,'Global opened unmounted owner');
 nodes.clear();selfosUI.init(document);node('knowledge-changes').close();await settle();
 assert(requests.at(-1).options.signal.aborted,'Close did not cancel resumed read');
 const opening=window.openKnowledgeChanges('future');const delayed=requests.at(-1);selfosUI.teardown();writes=0;const canceledCount=requests.length;
 delayed.resolve({ok:true,json:async()=>({status:'verified',cursor:'future',items:[],has_more:false})});await opening;assert.equal(writes,0,'Stale global continuation wrote after teardown');
 assert.equal(requests.length,canceledCount,'Stale global continuation fetched detail');
})().catch(error=>{console.error(error);process.exitCode=1;});
'''.replace('RUNTIME', frontend_text('scripts/ui-runtime.js'))
    owners = frontend_text('scripts/changes.js')
    script = script.replace('OWNERS_JSON', json.dumps(owners)).replace('OWNERS', owners)
    path = tmp_path / 'changes.cjs'
    path.write_text(script, encoding='utf-8')
    result = subprocess.run([shutil.which('node'), str(path)], capture_output=True, text=True, encoding='utf-8', timeout=15)
    assert result.returncode == 0, result.stderr
