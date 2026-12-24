"""The server owns schedule startup and cooperative shutdown."""
import sys


def test_server_starts_and_stops_scheduler_even_when_interrupted(tmp_path,monkeypatch):
    from selfos.web import server
    events=[]
    monkeypatch.setattr(server,'ROOT',tmp_path)
    monkeypatch.setattr(server,'VAULT',tmp_path/'vault')
    monkeypatch.setattr(server,'DASHBOARD',tmp_path/'dashboard.html')
    monkeypatch.setattr(server,'SCHEDULER',None,raising=False)
    (tmp_path/'dashboard.html').write_text('<html></html>',encoding='utf-8')
    class HTTP:
        def __init__(self,*args):pass
        def serve_forever(self):raise KeyboardInterrupt()
        def server_close(self):events.append('close')
    class Scheduler:
        def __init__(self,runtime):assert runtime.ROOT==tmp_path
        def start(self):events.append('start')
        def stop(self):events.append('stop')
    monkeypatch.setattr(server,'HTTPServer',HTTP)
    monkeypatch.setattr('selfos.app.schedule_runner.Scheduler',Scheduler)
    monkeypatch.setattr('selfos.security.auth.AuthManager',lambda *args:object())
    monkeypatch.setattr('webbrowser.open',lambda *args:None)
    monkeypatch.setattr(sys,'argv',['serve','--root',str(tmp_path),'--port','0'])
    server.main()
    assert events==['start','stop','close']
