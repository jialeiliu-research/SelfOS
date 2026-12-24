import shutil
import subprocess
import pytest
from selfos.web.rendering.resources import frontend_text

@pytest.mark.parametrize('case',['invalidate','explain'])
def test_privacy_export_invalidates_prepared_bytes_and_explains_hidden_history(tmp_path,case):
    script=r'''
const assert=require('assert/strict'),nodes=new Map();let failed=false;
function node(id){if(!nodes.has(id))nodes.set(id,{value:id==='privacy-audit'?'none':'',checked:false,open:false,hidden:true,handlers:{},showModal(){this.open=true},close(){this.open=false},addEventListener(type,fn){this.handlers[type]=fn},removeEventListener(type){delete this.handlers[type]}});return nodes.get(id);}
global.window=global;global.document={getElementById:node,querySelector:node,addEventListener(){},removeEventListener(){}};
global.selfosI18n={t:key=>key,bindText(el,key,values){el.textContent=values().value}};
global.fetch=async(url,options)=>({ok:!failed,json:async()=>failed?{code:'privacy_relationship_history'}:options.method==='POST'?{audit_summary:{operations:0,bytes:0,oldest:null,earlier_history_omitted:false}}:{selection:{exclusions:[],privacy_exclusions:[]},destination:{},withheld_sources:0}});
RUNTIME
selfosUI.register('request',()=>({}));selfosUI.register('locale',()=>({}));
PRIVACY
(async()=>{selfosUI.init(document);const privacy=selfosUI.module('privacy');await privacy.open();await privacy.export();assert.equal(node('privacy-download').hidden,false);
 if(CASE==='invalidate'){node('privacy-rules').value='/newly-private';node('privacy-rules').handlers.input();assert.equal(node('privacy-download').hidden,true,'Old prepared export must be discarded immediately');}
 else{failed=true;await privacy.export();assert.equal(node('privacy-status').textContent,'privacy.relationship_history','Explain excluded notes in historical backups');}
 selfosUI.teardown();})().catch(error=>{console.error(error);process.exitCode=1});
'''.replace('RUNTIME',frontend_text('scripts/ui-runtime.js')).replace('PRIVACY',frontend_text('scripts/privacy.js')).replace('CASE',repr(case))
    path=tmp_path/'check.cjs';path.write_text(script,encoding='utf-8')
    result=subprocess.run([shutil.which('node'),str(path)],capture_output=True,text=True,encoding='utf-8')
    assert result.returncode==0,result.stderr
