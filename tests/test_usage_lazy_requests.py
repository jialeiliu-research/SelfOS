import json
import shutil
import subprocess

from selfos.web.rendering.resources import frontend_text


def test_idle_usage_defers_reads_and_running_job_recovers(tmp_path):
    program = r'''
const assert=(value,message)=>{if(!value)throw Error(message);};
global.window=global;const elements={};global.document={getElementById:id=>elements[id]??=new EventTarget()};
let api,subscriber,running=false,timer;const calls=[];
global.selfosI18n={number:String,bindText(){}};
global.selfosUI={register(name,factory){api=factory();},module(){return {snapshot:()=>({kind:'knowledge',running}),subscribe(fn){subscriber=fn;return ()=>{subscriber=null;};}};}};
global.setInterval=callback=>{timer=callback;return 1;};global.clearInterval=()=>{timer=null;};
global.fetch=async(url,options)=>{calls.push(url);return {ok:true,json:async()=>({budget:{max_requests:100},runs:[]})};};
const settle=()=>new Promise(resolve=>setImmediate(resolve));
eval(SOURCE);
(async()=>{
 api.init();await settle();assert(calls.length===0,'idle closed settings fetched usage');
 api.render({budget:{max_requests:100},runs:[]},true);assert(calls.length===0,'settings payload caused extra usage read');
 subscriber({kind:'knowledge',running:true,event:'started'});await settle();
 assert(calls.length===1&&timer,'running job did not start usage');
 timer();await settle();assert(calls.length===2,'running usage did not poll');
 subscriber({kind:'knowledge',running:false,event:'finished'});await settle();
 assert(calls.length===3&&!timer,'final usage or timer cleanup missing');
 api.teardown();running=true;api.init();await settle();
 assert(calls.length===4&&timer,'running remount did not recover usage');
 api.teardown();assert(!timer,'teardown kept polling');console.log('usage lazy passed');
})().catch(error=>{console.error(error);process.exitCode=1;});
'''
    path = tmp_path / 'usage-lazy.cjs'
    path.write_text(program.replace('SOURCE', json.dumps(frontend_text('scripts/workload.js'))), encoding='utf-8')
    result = subprocess.run([shutil.which('node'), str(path)], capture_output=True, text=True, timeout=15)
    assert result.returncode == 0, result.stderr
    assert 'usage lazy passed' in result.stdout
