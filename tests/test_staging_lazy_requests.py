import json
import shutil
import subprocess

from selfos.web.rendering.resources import frontend_text


def test_staging_open_load_retry_selection_and_closed_invalidation(tmp_path):
    program = r'''
const assert=(v,m)=>{if(!v)throw Error(m);};
class Element extends EventTarget {
 constructor(){super();this.children=[];this.dataset={};this.style={};this.disabled=false;this.classes=new Set();this.classList={add:k=>this.classes.add(k),remove:k=>this.classes.delete(k),contains:k=>this.classes.has(k),toggle:k=>this.classes.has(k)?this.classes.delete(k):this.classes.add(k)};}
 set className(v){this.classes=new Set(v.split(' '));}
 append(...nodes){this.children.push(...nodes);}
 appendChild(n){this.children.push(n);}
 replaceChildren(...nodes){this.children=nodes;}
}
global.window=global;const elements={},el=id=>elements[id]??=new Element();global.document=new EventTarget();
document.getElementById=el;document.createElement=()=>new Element();
document.querySelectorAll=selector=>el('staging-file-list').children.filter(n=>n.classes.has('staging-file-item')&&(!selector.endsWith('.selected')||n.classes.has('selected')));
global.selfosI18n={t:k=>k,bindText(n,k){n.textContent=k;}};
let api,job;global.selfosUI={register(n,f){api=f();},module(){return {subscribe(fn){job=fn;return ()=>{job=null;};}};}};
const calls=[];global.fetch=(url,options)=>new Promise((resolve,reject)=>{calls.push({url,options,resolve,reject});options.signal.addEventListener('abort',()=>reject(Error('cancelled')));});
const settle=()=>new Promise(r=>setImmediate(r));
const success=i=>calls[i].resolve({ok:true,json:async()=>({files:[{name:'first',target:'safe'},{name:'second'}]})});
eval(SOURCE);
(async()=>{
 api.init();assert(calls.length===0,'closed staging fetched');api.open();assert(calls.length===1,'opening did not fetch');
 assert(el('staging-modal').classList.contains('open')&&el('staging-apply-btn').disabled,'missing loading protection');
 api.open();assert(calls.length===1,'duplicate opening fetched');success(0);await settle();
 assert(el('staging-file-list').children.length===2&&!el('staging-apply-btn').disabled,'loaded files unavailable');
 el('staging-file-list').children[1].classList.remove('selected');job({event:'finished'});assert(calls.length===2,'open job did not refresh');success(1);await settle();
 assert(!el('staging-file-list').children[1].classList.contains('selected'),'refresh lost deselection');
 api.close();job({event:'finished'});assert(calls.length===2,'closed invalidation fetched');api.open();assert(calls.length===3,'dirty opening did not fetch');
 calls[2].reject(Error('network'));await settle();assert(el('staging-apply-btn').disabled,'failed loading permits stale apply');
 api.close();api.open();assert(calls.length===4,'failed read did not retry');success(3);await settle();
 job({event:'finished'});assert(calls.length===5,'open refresh missing');api.teardown();assert(calls[4].options.signal.aborted,'teardown did not abort');await settle();
 api.init();assert(calls.length===6,'open remount did not revalidate');success(5);await settle();
 assert(!el('staging-file-list').children[1].classList.contains('selected'),'loading remount lost deselection');
 api.close();job({event:'finished'});assert(calls.length===6,'closed remount fetched');api.teardown();
 console.log('staging lazy passed');
})().catch(e=>{console.error(e);process.exitCode=1;});
'''
    path = tmp_path / 'staging-lazy.cjs'
    path.write_text(program.replace('SOURCE', json.dumps(frontend_text('scripts/dashboard-staging.js'))), encoding='utf-8')
    result = subprocess.run([shutil.which('node'), str(path)], capture_output=True, text=True, timeout=15)
    assert result.returncode == 0, result.stderr
    assert 'staging lazy passed' in result.stdout
