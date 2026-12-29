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
        server_port=7070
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


def test_invalid_port_does_not_create_vault(tmp_path, monkeypatch, capsys):
    import pytest
    from selfos.web import server
    root=tmp_path/'not-created'
    monkeypatch.setattr(sys,'argv',['serve','--root',str(root),'--port','65536'])
    with pytest.raises(SystemExit) as error:
        server.main()
    assert error.value.code==2
    assert not root.exists()
    assert '--port must be between' in capsys.readouterr().err


def test_dynamic_port_and_no_browser(tmp_path,monkeypatch,capsys):
    from selfos.web import server
    (tmp_path/'dashboard.html').write_text('<html></html>',encoding='utf-8')
    events=[]
    class HTTP:
        server_port=49123
        def __init__(self,*args):pass
        def serve_forever(self):raise KeyboardInterrupt()
        def server_close(self):events.append('close')
    class Scheduler:
        def __init__(self,*args):pass
        def start(self):events.append('start')
        def stop(self):events.append('stop')
    monkeypatch.setattr(server,'HTTPServer',HTTP)
    monkeypatch.setattr('selfos.app.schedule_runner.Scheduler',Scheduler)
    monkeypatch.setattr('selfos.security.auth.AuthManager',lambda *args:object())
    monkeypatch.setattr('webbrowser.open',lambda *args:events.append('browser'))
    monkeypatch.setattr(sys,'argv',['serve','--root',str(tmp_path),'--port','0','--no-browser'])
    server.main()
    assert 'http://localhost:49123' in capsys.readouterr().out
    assert events==['start','stop','close']


def test_unavailable_port_reports_actionable_error(tmp_path,monkeypatch,capsys):
    import pytest
    from selfos.web import server
    (tmp_path/'dashboard.html').write_text('<html></html>',encoding='utf-8')
    class HTTP:
        def __init__(self,*args):raise OSError('address already in use')
    monkeypatch.setattr(server,'HTTPServer',HTTP)
    monkeypatch.setattr(sys,'argv',['serve','--root',str(tmp_path),'--port','7070','--no-browser'])
    with pytest.raises(SystemExit) as error:
        server.main()
    assert error.value.code==1
    message=capsys.readouterr().err
    assert 'choose a different --port' in message
    assert 'Traceback' not in message
