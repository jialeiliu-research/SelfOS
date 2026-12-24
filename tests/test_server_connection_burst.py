import socket
from http.server import BaseHTTPRequestHandler
import pytest

def test_real_server_accepts_remount_burst_before_dispatch(tmp_path,monkeypatch):
    import selfos.web.server as runtime
    original=runtime.HTTPServer
    for name in ('ROOT','VAULT','DASHBOARD'):
        monkeypatch.setattr(runtime,name,getattr(runtime,name))
    app=tmp_path/'app';app.mkdir();(app/'dashboard.html').write_text('Synthetic existing page')
    monkeypatch.setattr('sys.argv',['selfos','--root',str(app),'--port','0'])
    class Finished(Exception):pass
    class CaptureServer(original):
        def __init__(self,*args,**kwargs):
            super().__init__(*args,**kwargs)
            clients=[]
            try:
                for _ in range(24):
                    clients.append(socket.create_connection(self.server_address,timeout=.25))
            finally:
                for client in clients:client.close()
                self.server_close()
            raise Finished()
    monkeypatch.setattr(runtime,'HTTPServer',CaptureServer)
    with pytest.raises(Finished):
        runtime.main()

def test_navigation_fixture_accepts_remount_burst_before_dispatch():
    from tests.test_product_navigation_browser import ThreadingHTTPServer
    server=ThreadingHTTPServer(('127.0.0.1',0),BaseHTTPRequestHandler)
    clients=[]
    try:
        for _ in range(24):clients.append(socket.create_connection(server.server_address,timeout=.25))
    finally:
        for client in clients:client.close()
        server.server_close()
