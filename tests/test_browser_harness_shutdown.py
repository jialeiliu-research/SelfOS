"""Chrome may close CDP without acknowledging Browser.close."""
import shutil
import subprocess

import pytest
from chromium_fixture import CDP_HARNESS


def test_harness_accepts_browser_disconnect_after_successful_checks(tmp_path):
    node = shutil.which('node')
    if not node:
        pytest.skip('Node is needed for the CDP protocol regression')
    stub = r'''
global.fetch=async()=>({json:async()=>({webSocketDebuggerUrl:'ws://synthetic'})});
global.WebSocket=class {
 constructor(){this.events={};setTimeout(()=>this.onopen(),0);}
 addEventListener(name,fn){this.events[name]=fn;}
 send(raw){const msg=JSON.parse(raw);
  if(msg.method==='Browser.close'){setTimeout(()=>this.events.close?.(),0);return;}
  const result=msg.method==='Target.createTarget'?{targetId:'synthetic'}:
   msg.method==='Target.attachToTarget'?{sessionId:'synthetic'}:
   msg.method==='Runtime.evaluate'?{result:{value:'protocol checked'}}:
   msg.method==='Page.captureScreenshot'?{data:Buffer.from('synthetic capture').toString('base64')}:{};
  setTimeout(()=>{this.onmessage({data:JSON.stringify({id:msg.id,result})});
   if(msg.method==='Page.navigate')this.onmessage({data:JSON.stringify({method:'Page.loadEventFired'})});},0);
 }
 close(){this.events.close?.();}
};
'''
    harness = tmp_path / 'harness.cjs'
    harness.write_text(stub + CDP_HARNESS, encoding='utf-8')
    checks = tmp_path / 'checks.js'
    checks.write_text('Promise.resolve("protocol checked")', encoding='utf-8')
    result = subprocess.run([node, str(harness), 'http://synthetic', 'http://synthetic/',
        str(checks)], capture_output=True, text=True, timeout=4)
    assert result.returncode == 0, result.stdout + result.stderr
    assert result.stdout.strip() == 'protocol checked'
    assert (tmp_path / 'checks.js.png').read_bytes() == b'synthetic capture'
