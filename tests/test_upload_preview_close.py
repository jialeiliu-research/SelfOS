import json
import shutil
import subprocess
from selfos.web.rendering.resources import frontend_text


def test_closing_preview_releases_its_busy_owner_without_unlocking_new_work(tmp_path):
    script=r'''
const assert=require('node:assert/strict'),nodes=new Map(),pending=[],transfers=[];
class Element {
 constructor(){this.value='';this.open=false;this.dataset={};this.children=[];this.listeners=new Map();}
 get disabled(){return !!this._disabled;}set disabled(value){this._disabled=!!value;}
 addEventListener(type,fn){if(!this.listeners.has(type))this.listeners.set(type,new Set());this.listeners.get(type).add(fn);}
 removeEventListener(type,fn){this.listeners.get(type)?.delete(fn);}
 emit(type,event={}){for(const fn of this.listeners.get(type)||[])fn(event);}
 append(...items){this.children.push(...items);}replaceChildren(...items){this.children=items;}
 setAttribute(){}focus(){}showModal(){this.open=true;}close(){this.open=false;this.emit('close');}
}
function node(id){if(!nodes.has(id))nodes.set(id,new Element());return nodes.get(id);}
global.window=global;global.document=new Element();Object.assign(document,{readyState:'complete',getElementById:node,querySelector:node,createElement:()=>new Element()});
global.selfosI18n={t:key=>key,bindText(){},has:()=>true};
global.XMLHttpRequest=class {constructor(){this.upload={};transfers.push(this);}open(){}setRequestHeader(){}send(){}abort(){this.onabort?.();}};
global.fetch=(url,options)=>url==='/__knowledge_upload_preview__'?new Promise(resolve=>pending.push({resolve,options})):
 Promise.resolve({ok:true,json:async()=>url.startsWith('/__knowledge_uploads__')?{items:[{id:'one',original_filename:'one.txt'}],total:1}:{provider:'synthetic'}});
eval(RUNTIME);eval(SOURCE);
const settle=async()=>{for(let n=0;n<30;n++)await Promise.resolve();};
(async()=>{
 selfosUI.init(document);await selfosUploads.open();
 let checkbox=node('uploads-list').children[0].children[0].children[0];checkbox.checked=true;checkbox.emit('change');
 node('uploads-preview').emit('click');assert.equal(pending.length,1);assert(node('uploads-choose').disabled);
 node('uploads-dialog').close();await selfosUploads.open();
 assert.equal(node('uploads-choose').disabled,false,'Closed preview retained busy');
 assert.equal(node('uploads-preview').disabled,false,'Reopened preview is frozen');
 assert(pending[0].options.signal.aborted,'Closed preview request remained active');
 node('uploads-preview').emit('click');assert.equal(pending.length,2);
 pending[0].resolve({ok:true,json:async()=>({id:'old',sessions:[{}]})});await settle();
 assert(node('uploads-choose').disabled,'Old finally released new owner');
 pending[1].resolve({ok:true,json:async()=>({id:'new',sessions:[{}]})});await settle();
 assert.equal(node('uploads-choose').disabled,false);assert.equal(node('uploads-organize').disabled,false);
 node('uploads-files').emit('change',{target:{files:[{name:'queued.txt',size:2}]}});
 assert.equal(transfers.length,1);node('uploads-dialog').close();await selfosUploads.open();
 assert(node('uploads-choose').disabled,'Closing preview released active upload ownership');
 selfosUI.teardown();
})().catch(error=>{console.error(error);process.exitCode=1;});
'''.replace('RUNTIME',json.dumps(frontend_text('scripts/ui-runtime.js'))).replace('SOURCE',json.dumps(frontend_text('scripts/uploads.js')))
    path=tmp_path/'upload-preview-close.cjs'
    path.write_text(script,encoding='utf-8')
    result=subprocess.run([shutil.which('node'),str(path)],capture_output=True,text=True,timeout=15)
    assert result.returncode==0,result.stderr
