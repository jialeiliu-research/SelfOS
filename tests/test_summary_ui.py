import json
import shutil
import subprocess

from selfos.web.rendering.resources import frontend_text


def test_publication_loads_counts_until_details_open(tmp_path):
    program = r'''
const modules={};const nodes=new Map();
class Element {constructor(){this.children=[];this.handlers={};this.open=false;}
addEventListener(k,f){this.handlers[k]=f;}removeEventListener(){}
append(...items){this.children.push(...items);}replaceChildren(...items){this.children=items;}setAttribute(){} }
const details=new Element();global.window=global;
global.document={getElementById(id){if(!nodes.has(id))nodes.set(id,new Element());return nodes.get(id);},
createElement:()=>new Element(),querySelector:s=>s==='#import-publication details'?details:null};
global.selfosI18n={number:String,t:k=>k,has:()=>true,bindText(el,k,value){el.textContent=typeof value==='function'?value().value:'';}};
modules.jobs={subscribe:()=>()=>{}};
global.selfosUI={register(name,f){modules[name]=f();},module:name=>modules[name]};
const requests=[];global.fetch=async url=>{requests.push(url);return {ok:true,json:async()=>({counts:{cards:10},saved_checkpoints:385,publication:{operations:[]}})};};
eval(SCRIPT);
(async()=>{modules.publication.init();await modules.publication.refresh();
if(JSON.stringify(requests)!==JSON.stringify(['/__knowledge_summary__']))throw Error('initialization requested details');
if(document.getElementById('import-operations').children.length)throw Error('summary fabricated an empty detail result');
details.open=true;details.handlers.toggle();await modules.publication.refresh();
if(requests.at(-1)!=='/__knowledge_settings__')throw Error('opening did not request details');
modules.publication.teardown();console.log('summary UI passed');
})().catch(e=>{console.error(e);process.exitCode=1;});
'''
    program = program.replace('SCRIPT', json.dumps(frontend_text('scripts/import-publication.js')))
    path = tmp_path / 'summary-ui.cjs'
    path.write_text(program, encoding='utf-8')
    result = subprocess.run([shutil.which('node'), str(path)], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
