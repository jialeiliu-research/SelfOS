import json
import shutil
import subprocess

from selfos.web.rendering.resources import frontend_text


def test_quality_disclosure_requests_and_invalidation(tmp_path):
    program = r'''
const assert=(value,message)=>{if(!value)throw Error(message);};
class Element extends EventTarget {
 constructor(){super();this.open=false;this.children=[];}
 append(...items){this.children.push(...items);}
 replaceChildren(...items){this.children=items;}
 querySelector(){return details;}
}
const details=new Element(),elements={};
global.window=global;global.document=new EventTarget();
document.getElementById=id=>elements[id]??=(new Element());
document.createElement=()=>new Element();document.contains=()=>true;
let api,job;const calls=[];
global.selfosI18n={t:key=>key,number:String,bindText(){}};
global.selfosUI={register(name,factory){api=factory();},module(){return {subscribe(fn){job=fn;return ()=>{job=null;};}};}};
global.fetch=(url,options)=>new Promise((resolve,reject)=>{
 calls.push({url,options,resolve,reject});
 options.signal.addEventListener('abort',()=>reject(new DOMException('aborted','AbortError')));
});
const settle=()=>new Promise(resolve=>setImmediate(resolve));
const success=index=>calls[index].resolve({ok:true,json:async()=>({counts:{},categories:{},stages:{},examples:[],jobs:[]})});
const toggle=open=>{details.open=open;details.dispatchEvent(new Event('toggle'));};
eval(SOURCE);
(async()=>{
 api.init();assert(calls.length===0,'closed initialization fetched quality');
 toggle(true);assert(calls.length===1,'first opening did not fetch');
 assert(document.getElementById('quality-status').children.length===1,'missing loading state');
 success(0);await settle();toggle(false);toggle(true);
 assert(calls.length===1,'valid reopening fetched again');
 toggle(false);document.dispatchEvent(new Event('selfos-counts-invalidated'));
 assert(calls.length===1,'closed job invalidation fetched');
 toggle(true);assert(calls.length===2,'dirty reopening did not fetch');
 calls[1].reject(Error('network'));await settle();toggle(false);toggle(true);
 assert(calls.length===3,'failed opening did not retry');
 success(2);await settle();job({kind:'knowledge',event:'finished'});
 assert(calls.length===4,'open job completion did not refresh');
 api.teardown();assert(calls[3].options.signal.aborted,'teardown left pending request');await settle();
 toggle(false);api.init();assert(calls.length===4,'closed remount fetched');
 toggle(true);assert(calls.length===5,'remount reused obsolete data');
 toggle(false);job({kind:'knowledge',event:'finished'});success(4);await settle();
 assert(calls.length===5,'closed pending invalidation triggered another read');
 toggle(true);assert(calls.length===6,'stale pending response cleared dirty state');
 success(5);await settle();api.teardown();console.log('quality lazy passed');
})().catch(error=>{console.error(error);process.exitCode=1;});
'''
    program = program.replace('SOURCE', json.dumps(frontend_text('scripts/knowledge-quality.js')))
    path = tmp_path / 'quality-lazy.cjs'
    path.write_text(program, encoding='utf-8')
    result = subprocess.run([shutil.which('node'), str(path)], capture_output=True, text=True, timeout=15)
    assert result.returncode == 0, result.stderr
    assert 'quality lazy passed' in result.stdout
