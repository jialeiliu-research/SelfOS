import json
import shutil
import subprocess

import pytest

from selfos.web.rendering.resources import frontend_text


@pytest.mark.parametrize('feature,resource', [
    ('overview', 'overview.js'), ('publication', 'import-publication.js')])
def test_failed_count_read_releases_unconsumed_body(tmp_path, feature, resource):
    program = r'''
const assert=require('node:assert/strict');global.window=global;global.location={replace(){}};
const modules={},nodes=new Map();global.selfosUI={register(name,factory){modules[name]=factory();}};
global.document={querySelector:()=>null,getElementById(id){if(!nodes.has(id))nodes.set(id,{classList:{remove(){},add(){}}});return nodes.get(id);}};
global.selfosI18n={bindText(){},t:key=>key,has:()=>true};
const transports=[];global.fetch=async(url,options)=>{transports.push(options.signal);return new Response(new ReadableStream({start(){}}),{status:503});};
eval(REQUEST);eval(FEATURE);modules.request.init();
(async()=>{
 for(let n=0;n<20;n++){await modules[NAME].refresh();assert.equal(transports.length,n+1);
  assert.equal(transports[n].aborted,true,'failed feature read retained an unconsumed shared body');
  assert.equal(modules[NAME].busy(),false);}
 modules.request.teardown();console.log('error cleanup completed');process.exit(0);
})().catch(error=>{console.error(error);process.exit(1);});
'''
    program = program.replace('REQUEST', json.dumps(frontend_text('scripts/ui-request.js')))
    program = program.replace('FEATURE', json.dumps(frontend_text('scripts/' + resource)))
    program = program.replace('NAME', json.dumps(feature))
    script = tmp_path / 'count-error.cjs'
    script.write_text(program, encoding='utf-8')
    result = subprocess.run([shutil.which('node'), str(script)], capture_output=True, text=True, timeout=20)
    assert result.returncode == 0, result.stderr
    assert 'error cleanup completed' in result.stdout
