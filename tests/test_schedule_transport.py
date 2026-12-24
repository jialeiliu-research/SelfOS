"""Scheduled retries use the durable transport allowance, with loopback only."""
import threading
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer

from tests.test_schedule_sources import setup
from selfos.storage.schedule import save_schedule


def test_retry_cannot_send_beyond_the_scheduled_request_cap(tmp_path):
    from selfos.app.schedule_sources import ScheduleSources,execute_preview
    from selfos.providers.settings import save_config
    from selfos.providers.knowledge import api_summarizer,api_refiner
    vault,root,path,config=setup(tmp_path)
    requests=[]
    class Model(BaseHTTPRequestHandler):
        def do_POST(self):
            self.rfile.read(int(self.headers['Content-Length']));requests.append(self.path)
            self.send_response(503);self.end_headers()
        def log_message(self,*args):pass
    server=ThreadingHTTPServer(('127.0.0.1',0),Model)
    thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
    try:
        save_config(tmp_path,dict(provider='openai',model='synthetic-test-model',api_key='synthetic-test-key',
            base_url='http://127.0.0.1:'+str(server.server_port)+'/v1',proxy_mode='direct'))
        config={**config,'max_requests':1}
        save_schedule(vault,config,dict(version=1,next_run=3600,last_result=None))
        with ScheduleSources(vault) as sources:
            work=sources.prepare(config)
            result=execute_preview(vault,work['id'],summarize=api_summarizer(tmp_path),refine=api_refiner(tmp_path))
            assert result['status']=='stopped' and result['budget_exhausted']
            assert not result['installed']
            assert sources.prepare(config)['sessions']==work['sessions']
        assert requests==['/v1/chat/completions']
    finally:
        server.shutdown();server.server_close();thread.join(timeout=5)
