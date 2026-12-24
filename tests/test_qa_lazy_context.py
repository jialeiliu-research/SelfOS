import json
import shutil
import subprocess

from selfos.web.rendering.resources import frontend_text


def test_chat_context_loads_on_open_retries_and_invalidates(tmp_path):
    program = r'''
const assert=(v,m)=>{if(!v)throw Error(m);};
class Element extends EventTarget {
 constructor(){super();this.value='';this.children=[];}
 appendChild(n){this.children.push(n);}
 replaceChildren(){this.children=[];this.textContent='';}
 get options(){return this.children;}
 setAttribute(key,value){this[key]=value;}
 removeAttribute(key){delete this[key];}
}
global.window=global;global.document=new EventTarget();document.createElement=()=>new Element();
const bindings=new Map();global.selfosI18n={t:k=>k,bindText(n,k,values){const text=()=>k==='ui.common.value'?values().value:k;bindings.set(n,text);n.textContent=text();},translate(){for(const [n,text]of bindings)n.textContent=text();}};
const elements={},el=id=>elements[id]??=new Element(),cleanups=[];
const on=(n,k,fn)=>{n.addEventListener(k,fn);cleanups.push(()=>n.removeEventListener(k,fn));};
let open=false;const calls=[];
global.fetch=(url,options)=>new Promise((resolve,reject)=>{calls.push({url,options,resolve,reject});options.signal.addEventListener('abort',()=>reject(Error('cancelled')));});
const settle=()=>new Promise(r=>setImmediate(r));
const success=i=>calls[i].resolve({ok:true,json:async()=>({projects:[{id:'alpha',title:'Synthetic project'}]})});
eval(SOURCE);const qa=createKnowledgeQA({el,on,requests:new Map(),isOpen:()=>open});
(async()=>{
 open=true;qa.open();assert(calls.length===0,'unmounted chat fetched context');open=false;
 qa.init();assert(calls.length===0,'collapsed chat fetched context');
 open=true;qa.open();assert(calls.length===1,'opening did not load context');qa.open();assert(calls.length===1,'duplicate context request');
 success(0);await settle();assert(el('chat-project').options.length===2,'missing projects');selfosI18n.translate();
 assert(el('chat-context-status').textContent==='','locale refresh revived completed loading status');
 el('chat-project').value='alpha';el('chat-project').dispatchEvent(new Event('change'));
 open=false;open=true;qa.open();assert(calls.length===1,'valid context fetched again');
 open=false;document.dispatchEvent(new Event('selfos-counts-invalidated'));assert(calls.length===1,'closed invalidation fetched');
 open=true;qa.open();assert(calls.length===2,'dirty context not loaded');
 calls[1].reject(Error('network'));await settle();qa.open();assert(calls.length===3,'context failure not retried');
 success(2);await settle();assert(qa.project()==='alpha','project selection lost');
 document.dispatchEvent(new Event('selfos-counts-invalidated'));assert(calls.length===4,'open invalidation not refreshed');
 qa.teardown();cleanups.splice(0).forEach(fn=>fn());assert(calls[3].options.signal.aborted,'teardown did not abort context');await settle();
 open=false;qa.init();assert(calls.length===4,'collapsed remount fetched');
 open=true;qa.open();assert(calls.length===5,'remount reused stale context');
 open=false;document.dispatchEvent(new Event('selfos-import-finished'));success(4);await settle();
 assert(calls.length===5,'closed in-flight invalidation refetched');
 qa.setMode('conversation');open=true;qa.open();assert(calls.length===5,'conversation mode fetched context');
 qa.setMode('knowledge');assert(calls.length===6,'old response cleared dirty context');success(5);await settle();
 qa.teardown();console.log('qa lazy passed');
})().catch(e=>{console.error(e);process.exitCode=1;});
'''
    path = tmp_path / 'qa-lazy.cjs'
    path.write_text(program.replace('SOURCE', json.dumps(frontend_text('scripts/knowledge-qa.js'))), encoding='utf-8')
    result = subprocess.run([shutil.which('node'), str(path)], capture_output=True, text=True, timeout=15)
    assert result.returncode == 0, result.stderr
    assert 'qa lazy passed' in result.stdout
