"""One actual loopback request, with source/config guards and token accounting."""
import hashlib
import json
import threading
from pathlib import Path
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
import pytest
from tests.test_relationship_service import prepare

@pytest.mark.parametrize('provider',['anthropic','openai'])
@pytest.mark.parametrize('outcome',['valid','source_changed','malformed'])
def test_one_relationship_transport_attempt_with_source_guard(tmp_path,provider,outcome):
    from selfos.app.relationships import suggest_relationships,related_records
    from selfos.providers.settings import save_config
    from selfos.storage.relationships import load_relationships
    from selfos.storage.usage import RequestUsage
    vault=tmp_path/'vault';vault.mkdir();data,ids=prepare(vault)
    paths=[]
    for source in data['sources'].values():
        path=Path(source['path']+'.txt');path.parent.mkdir(parents=True,exist_ok=True);path.write_text('Synthetic retained source evidence.')
        source.update(path=str(path),content_sha256=hashlib.sha256(path.read_bytes()).hexdigest());paths.append(path)
    (vault/'.knowledge_pipeline.json').write_text(json.dumps(data))
    calls=[]
    class Model(BaseHTTPRequestHandler):
        def do_POST(self):
            body=json.loads(self.rfile.read(int(self.headers['Content-Length'])));calls.append(body)
            if outcome=='source_changed':paths[0].write_text('Changed synthetic evidence.')
            payload=dict(links=[dict(from_id='r1',to_id='r2',type='related_to',reason='Recovery boundaries.')])
            if outcome=='malformed':payload=dict(links=[dict(from_id='unknown',to_id='r2',type='related_to',reason='Unknown reference.')])
            result=dict(stop_reason='end_turn',content=[dict(type='tool_use',name='suggest_relationships',input=payload)],usage=dict(input_tokens=30,output_tokens=10))
            if provider=='openai':result=dict(choices=[dict(finish_reason='tool_calls',message=dict(tool_calls=[dict(function=dict(name='suggest_relationships',arguments=json.dumps(payload)))]))],usage=dict(prompt_tokens=30,completion_tokens=10))
            self.send_response(200);self.send_header('Content-Type','application/json');self.end_headers();self.wfile.write(json.dumps(result).encode())
        def log_message(self,*args):pass
    server=ThreadingHTTPServer(('127.0.0.1',0),Model);threading.Thread(target=server.serve_forever,daemon=True).start()
    save_config(tmp_path,dict(provider=provider,model='synthetic-model',api_key='synthetic-key',base_url=f'http://127.0.0.1:{server.server_port}'+('/v1' if provider=='openai' else ''),proxy_mode='direct'))
    try:
        if outcome=='valid':
            result=suggest_relationships(vault,tmp_path,ids[0],'synthetic-live-suggestion')
            assert suggest_relationships(vault,tmp_path,ids[0],'synthetic-live-suggestion')==result
            assert related_records(vault,ids[0])['items'][0]['status']=='proposed'
        else:
            for _ in range(2):
                with pytest.raises(ValueError):suggest_relationships(vault,tmp_path,ids[0],'synthetic-live-suggestion')
            assert load_relationships(vault)['actions']==[]
        assert len(calls)==1 and calls[0]['model']=='synthetic-model'
        assert str(tmp_path) not in json.dumps(calls)
        journals=list((vault/'.knowledge_usage').glob('*.json'));assert len(journals)==1
        usage=RequestUsage(vault,journals[0].stem,1).status();assert usage['used']==1 and usage['total_tokens']==40
    finally:server.shutdown();server.server_close()
