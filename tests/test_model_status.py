import shutil
import subprocess


def test_connection_status_rejects_stale_results_and_marks_only_verified_success(tmp_path):
    import pytest
    from selfos.web.rendering.resources import frontend_text
    node = shutil.which('node')
    if not node: pytest.skip('Node is needed for connection state validation')
    script = frontend_text('scripts/ui-runtime.js') + frontend_text('scripts/settings-model.js')
    harness = r'''
const assert=require('node:assert/strict');
const elements=new Map(),buttons=[{disabled:false}];
function element(id){if(!elements.has(id))elements.set(id,{id,value:'',checked:false,open:id==='model-settings',dataset:{},style:{},textContent:'',setAttribute(k,v){this[k]=v;}});return elements.get(id);}
global.window=global;global.document={getElementById:element,querySelector:()=>({reportValidity:()=>true,querySelectorAll:()=>buttons})};
window.selfosI18n={bindText:(id,key)=>element(id).textContent=key,t:key=>key};
const probes=[];
global.fetch=async url=>url==='/__model_test__'?new Promise(resolve=>probes.push(resolve)):{ok:true,json:async()=>({provider:'openai',model:'fixture',proxy_source:'direct',effective_proxy:{},has_api_key:true})};
__SCRIPT__
const tick=()=>new Promise(resolve=>setImmediate(resolve));
(async()=>{
 const status=element('model-status');
 const first=saveModelSettings(true);await tick();
 assert.equal(status.dataset.connectionState,'testing');assert.equal(status['aria-busy'],'true');
 probes.shift()({ok:true,json:async()=>({ok:true})});await first;
 assert.equal(status.dataset.connectionState,'success');assert.equal(status['aria-busy'],'false');
 modelDiscoveryDraftChanged({target:element('model-name')});
 assert.equal(status.dataset.connectionState,'neutral');assert.match(status.textContent,/settings_changed/);
 const pending=saveModelSettings(true);await tick();
 modelDiscoveryDraftChanged({target:element('model-name')});
 probes.shift()({ok:true,json:async()=>({ok:true})});await pending;
 assert.equal(status.dataset.connectionState,'neutral');assert.equal(buttons[0].disabled,false);
 const failed=saveModelSettings(true);await tick();
 probes.shift()({ok:false,json:async()=>({code:'synthetic_failure'})});await failed;
 assert.equal(status.dataset.connectionState,'failure');assert.match(status.textContent,/connection_failed/);
 const malformed=saveModelSettings(true);await tick();
 probes.shift()({ok:true,json:async()=>({ok:'false'})});await malformed;
 assert.equal(status.dataset.connectionState,'failure');
 await saveModelSettings(false);assert.equal(status.dataset.connectionState,'neutral');
 assert.equal(probes.length,0);
})().catch(error=>{console.error(error);process.exitCode=1;});
'''
    source = tmp_path / 'connection-status.js'
    source.write_text(harness.replace('__SCRIPT__',script),encoding='utf8')
    result = subprocess.run([node,str(source)],capture_output=True,text=True,timeout=15)
    assert result.returncode == 0,result.stderr
