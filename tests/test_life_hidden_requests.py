import json
import shutil
import subprocess

import pytest

from selfos.web.rendering.resources import frontend_text


@pytest.mark.parametrize('script', ['overview.js', 'import-publication.js', 'knowledge-quality.js'])
def test_life_hidden_summaries_and_quality_defer_reads(tmp_path, script):
    program = r'''
const assert=(v,m)=>{if(!v)throw Error(m);};
class Element extends EventTarget {
 constructor(){super();this.open=true;this.children=[];this.dataset={};this.classList={add(){},remove(){}};}
 append(...n){this.children.push(...n);}
 replaceChildren(...n){this.children=n;}
 querySelector(){return details;}
}
global.window=global;global.document=new EventTarget();const nodes={},el=id=>nodes[id]??=new Element(),details=new Element();
document.body={dataset:{selfosPage:'life'}};document.getElementById=el;document.createElement=()=>new Element();
document.querySelector=selector=>selector.includes('details')?details:null;
global.selfosI18n={t:k=>k,number:String,bindText(){}};
let api,job;global.selfosUI={register(n,f){api=f();},module(){return {subscribe(fn){job=fn;return ()=>{job=null;};}};}};
const calls=[];global.fetch=(url,options)=>{calls.push({url,options});return new Promise(()=>{});};
eval(SOURCE);api.init();assert(calls.length===0,'hidden life feature fetched');
 job({kind:'knowledge',event:'finished'});assert(calls.length===0,'hidden life invalidation fetched');
 api.teardown();document.body.dataset.selfosPage='home';api.init();
 assert(calls.length===1,'visible home feature did not resume');api.teardown();
 assert(calls[0].options.signal.aborted,'navigation left pending request');console.log('life hidden passed');
'''
    path = tmp_path / 'life-hidden.cjs'
    path.write_text(program.replace('SOURCE', json.dumps(frontend_text('scripts/' + script))), encoding='utf-8')
    result = subprocess.run([shutil.which('node'), str(path)], capture_output=True, text=True, timeout=15)
    assert result.returncode == 0, result.stderr
    assert 'life hidden passed' in result.stdout
