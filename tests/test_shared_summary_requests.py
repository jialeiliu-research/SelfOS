import json
import shutil
import subprocess

from selfos.web.rendering.resources import frontend_text


def test_cancelled_auth_response_does_not_redirect_a_newer_consumer(tmp_path):
    program = r'''
const assert=require('node:assert/strict');global.window=global;global.document=new EventTarget();
let api,release,redirects=0;global.selfosUI={register(_,factory){api=factory();}};
global.location={replace(){redirects++;}};global.fetch=()=>new Promise(resolve=>release=resolve);
eval(SOURCE);api.init();
(async()=>{const controller=new AbortController();const request=fetch('/__navigation_state__',{cache:'no-store',signal:controller.signal});
 release(new Response('{}',{status:401}));controller.abort();await request;assert.equal(redirects,0);api.teardown();
})().catch(error=>{console.error(error);process.exitCode=1;});
'''
    path=tmp_path/'cancelled-auth.cjs'
    path.write_text(program.replace('SOURCE',json.dumps(frontend_text('scripts/ui-request.js'))),encoding='utf-8')
    result=subprocess.run([shutil.which('node'),str(path)],capture_output=True,text=True,timeout=15)
    assert result.returncode==0,result.stderr


def test_shared_counts_preserve_consumer_cancellation_and_freshness(tmp_path):
    program = r'''
const assert=(value,message)=>{if(!value)throw Error(message);};
global.window=global;global.document=new EventTarget();global.location={replace(){}};
let api;global.selfosUI={register(name,factory){api=factory();}};
const calls=[];global.fetch=(url,options={})=>new Promise((resolve,reject)=>{calls.push({url,options,resolve,reject});});
eval(SOURCE);api.init();
const options=signal=>({cache:'no-store',signal});const path='/__knowledge_summary__';
(async()=>{
 const a=new AbortController(),b=new AbortController();
 const first=fetch(path,options(a.signal)).then(()=>{throw Error('canceled consumer resolved');},e=>assert(e.name==='AbortError','wrong cancel error'));
 const second=fetch(path,options(b.signal));
 assert(calls.length===1,'duplicate count request');a.abort();await first;
 assert(!calls[0].options.signal.aborted,'one consumer canceled another');
 calls[0].resolve(new Response(JSON.stringify({counts:{cards:10}})));
 assert((await (await second).json()).counts.cards===10,'remaining consumer lost body');
 const x=fetch(path,options()),y=fetch(path,options());
 assert(calls.length===2,'settled result was retained');
 const sourceResponse=new Response('{"count":385}');Object.defineProperty(sourceResponse,'url',{value:'http://fixture/__knowledge_summary__'});
 calls[1].resolve(sourceResponse);
 const [rx,ry]=await Promise.all([x,y]);assert(rx!==ry,'consumers shared a response body');
 const cloned=rx.clone();assert(cloned.url===rx.url&&cloned.url===sourceResponse.url,'cloned response lost metadata');
 assert((await cloned.json()).count===385,'cloned body lost payload');
 assert((await rx.json()).count===385&&(await ry.json()).count===385,'independent bodies');
 const c=new AbortController(),d=new AbortController();
 const p=fetch(path,options(c.signal)).catch(e=>e.name),q=fetch(path,options(d.signal)).catch(e=>e.name);
 c.abort();d.abort();assert(calls[2].options.signal.aborted,'unowned fetch not canceled');
 assert(await p==='AbortError'&&await q==='AbortError','all cancellation');
 const fresh=fetch(path,options());assert(calls.length===4,'canceled request reused');
 calls[3].reject(Error('network'));await fresh.catch(()=>{});
 const retry=fetch(path,options());assert(calls.length===5,'failed request reused');
 calls[4].resolve(new Response('{}'));await retry;
 const stale=fetch(path,options()).catch(e=>e.name);
 const mutation=fetch('/__knowledge_corrections__',{method:'POST',body:'{}'});
 assert(await stale==='AbortError','mutation allowed obsolete count');
 calls[6].resolve(new Response('{}'));await mutation;
 const pre=new AbortController();pre.abort();const before=calls.length;
 assert(await fetch(path,options(pre.signal)).catch(e=>e.name)==='AbortError','pre-aborted consumer');
 assert(calls.length===before,'pre-aborted consumer started transport');
 const custom1=fetch(path,{cache:'no-store',headers:{'X-Test':'one'}});
 const custom2=fetch(path,{cache:'no-store',headers:{'X-Test':'one'}});
 assert(calls.length===before+2,'custom request options were coalesced');
 calls[before].resolve(new Response('{}'));calls[before+1].resolve(new Response('{}'));
 await Promise.all([custom1,custom2]);
 const streamingStart=calls.length,sa=new AbortController(),sb=new AbortController();
 const streamA=fetch(path,options(sa.signal)),streamB=fetch(path,options(sb.signal));let writer;
 calls[streamingStart].resolve(new Response(new ReadableStream({start(controller){writer=controller;}})));
 const [bodyA,bodyB]=await Promise.all([streamA,streamB]);
 const canceledBody=bodyA.json().catch(e=>e.name),survivingBody=bodyB.json();sa.abort();
 const canceledName=await Promise.race([canceledBody,new Promise(resolve=>setTimeout(()=>resolve('timeout'),200))]);
 assert(!calls[streamingStart].options.signal.aborted,'body cancellation affected another owner');
 writer.enqueue(new TextEncoder().encode('{"count":385}'));writer.close();
 assert(canceledName==='AbortError','post-header cancellation did not cancel body');
 assert((await survivingBody).count===385,'remaining body owner failed');
 const lateStart=calls.length,late=fetch(path,options());
 calls[lateStart].resolve(new Response(new ReadableStream({start(){}})));
 const oldBody=(await late).json().catch(e=>e.name);
 const write=fetch('/__knowledge_settings__',{method:'POST',body:'{}'});
 assert(await oldBody==='AbortError','mutation allowed an obsolete streaming body');
 assert(calls[lateStart].options.signal.aborted,'unowned streaming transport survived');
 calls[lateStart+1].resolve(new Response('{}'));await write;
 const pending=fetch(path,options()).catch(e=>e.name);api.teardown();
 assert(await pending==='AbortError','teardown allowed obsolete result');
 assert(calls.at(-1).options.signal.aborted,'teardown retained transport');
 console.log('shared counts passed');
})().catch(e=>{console.error(e);process.exitCode=1;});
'''
    program = program.replace('SOURCE', json.dumps(frontend_text('scripts/ui-request.js')))
    path = tmp_path / 'shared-summary.cjs'
    path.write_text(program, encoding='utf-8')
    result = subprocess.run([shutil.which('node'), str(path)], capture_output=True, text=True, timeout=15)
    assert result.returncode == 0, result.stderr
    assert 'shared counts passed' in result.stdout, 'unfinished request assertions'
