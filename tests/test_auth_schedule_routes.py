"""Schedule settings use the real auth gate and never scan source bodies."""
import threading

import pytest

from tests.test_auth_http import http


def install(http,monkeypatch):
    from selfos.web import server as runtime
    from selfos.app.schedule_runner import Scheduler
    from selfos.sources.selection import save_sources
    root=runtime.ROOT/'sessions';root.mkdir(parents=True)
    save_sources(runtime.VAULT,dict(roots=[str(root)],exclusions=[]))
    monkeypatch.setattr(runtime,'KNOWLEDGE_RUN',{'stop_file':None})
    monkeypatch.setattr(runtime,'KNOWLEDGE_RUN_LOCK',threading.Lock())
    scheduler=Scheduler(runtime,clock=lambda:1000)
    monkeypatch.setattr(runtime,'SCHEDULER',scheduler,raising=False)
    monkeypatch.setattr(scheduler.sources,'prepare',lambda *a,**k:pytest.fail('settings scanned sources'))
    request,auth=http
    auth.setup('a sufficiently long synthetic password')
    cookie='selfos_session='+auth.login('a sufficiently long synthetic password')
    return request,cookie,root


def test_schedule_endpoints_require_login(http):
    request,auth=http
    assert request('/__knowledge_schedule__')[0]==401
    assert request('/__knowledge_schedule__',{})[0]==401


def test_read_and_save_schedule_do_not_start_work(http,monkeypatch):
    request,cookie,root=install(http,monkeypatch)
    status,data,_=request('/__knowledge_schedule__',cookie=cookie)
    assert status==200 and data['config']['enabled'] is False
    config=dict(version=1,enabled=True,entries=[dict(kind='directory',path=str(root))],interval_minutes=15,max_requests=2)
    status,data,_=request('/__knowledge_schedule__',config,cookie)
    assert status==200 and data['state']['next_run']==1900
    assert data['job']['running'] is False
    status,data,_=request('/__knowledge_schedule__',{**config,'enabled':False},cookie)
    assert status==200 and data['state']['next_run'] is None


@pytest.mark.parametrize('patch',[dict(max_requests=True),dict(interval_minutes=1),dict(unexpected=True),dict(entries=[dict(kind='directory',path='C:/not-selected')])])
def test_invalid_schedule_payload_cannot_grant_model_work(http,monkeypatch,patch):
    request,cookie,root=install(http,monkeypatch)
    config=dict(version=1,enabled=True,entries=[dict(kind='directory',path=str(root))],interval_minutes=60,max_requests=6)
    assert request('/__knowledge_schedule__',{**config,**patch},cookie)[0]==400
    assert request('/__knowledge_schedule__',cookie=cookie)[1]['config']['enabled'] is False


def test_stale_scheduled_stop_cannot_interrupt_a_new_manual_job(http,monkeypatch):
    from selfos.web import server as runtime
    from selfos.app.jobs import reserve_job
    request,cookie,root=install(http,monkeypatch)
    owner=reserve_job(runtime.KNOWLEDGE_RUN,runtime.KNOWLEDGE_RUN_LOCK,origin='manual')
    try:
        assert request('/__knowledge_stop__',{'job_id':'0'*32},cookie)[0]==409
        assert not owner['stop_file'].exists()
        assert request('/__knowledge_stop__',{'job_id':owner['job_id']},cookie)[0]==200
        assert owner['stop_file'].exists()
    finally:owner['stop_file'].unlink(missing_ok=True)
