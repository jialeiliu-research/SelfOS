"""Fake-clock scheduling coalesces missed runs and shares the existing job owner."""
import io
from threading import Lock
from types import SimpleNamespace

from selfos.app import jobs
from tests.test_schedule_sources import setup
from selfos.storage.schedule import load_schedule


def runtime(vault):
    calls=[]
    class Process:
        returncode=0
        def __init__(self):self.stdout=io.StringIO('Knowledge: 2 compact session parts, 1 pending; workers 1\nSaved session 1/1\n')
        def poll(self):return self.returncode
        def wait(self):return self.returncode
    subprocess=SimpleNamespace(PIPE=-1,STDOUT=-2,Popen=lambda command,**kwargs:(calls.append(command) or Process()))
    value=SimpleNamespace(ROOT=vault.parent,VAULT=vault,KNOWLEDGE_RUN={'stop_file':None},KNOWLEDGE_RUN_LOCK=Lock(),subprocess=subprocess)
    value._knowledge_run_line=lambda line:jobs.knowledge_run_line(line,value.KNOWLEDGE_RUN,value.KNOWLEDGE_RUN_LOCK)
    value._process_lines=lambda proc,on_line:jobs.process_lines(proc,on_line,heartbeat=.01)
    return value,calls


def test_default_disabled_tick_never_prepares_or_starts_work(tmp_path,monkeypatch):
    from selfos.app.schedule_runner import Scheduler
    value,calls=runtime(tmp_path/'vault')
    scheduler=Scheduler(value,clock=lambda:3600)
    monkeypatch.setattr(scheduler.sources,'prepare',lambda *args,**kwargs:(_ for _ in ()).throw(AssertionError('disabled discovery')))
    assert scheduler.tick()['status']=='disabled'
    assert calls==[]


def test_overdue_tick_starts_one_bounded_job_and_next_deadline_is_in_the_future(tmp_path):
    from selfos.app.schedule_runner import Scheduler
    vault,root,path,config=setup(tmp_path)
    value,calls=runtime(vault)
    with Scheduler(value,clock=lambda:20000) as scheduler:
        result=scheduler.tick()
        assert result['status']=='completed'
        assert scheduler.tick()['status']=='not_due'
    assert len(calls)==1 and '--schedule-preview' in calls[0]
    assert calls[0][-2:]==['--workers','1']
    saved=load_schedule(vault)
    assert saved['state']['next_run']==23600
    assert saved['state']['last_result']['completed']==1
    assert value.KNOWLEDGE_RUN['stop_file'] is None


def test_manual_start_defers_due_schedule_without_discovery(tmp_path,monkeypatch):
    from selfos.app.schedule_runner import Scheduler
    vault,root,path,config=setup(tmp_path)
    value,calls=runtime(vault)
    owner=jobs.reserve_job(value.KNOWLEDGE_RUN,value.KNOWLEDGE_RUN_LOCK,origin='manual')
    with Scheduler(value,clock=lambda:3600) as scheduler:
        monkeypatch.setattr(scheduler.sources,'prepare',lambda *args,**kwargs:(_ for _ in ()).throw(AssertionError('busy discovery')))
        assert scheduler.tick()['status']=='deferred'
    assert calls==[] and load_schedule(vault)['state']['next_run']==3660
    assert value.KNOWLEDGE_RUN['job_id']==owner['job_id']


def test_enabling_waits_one_interval_and_disabling_prevents_future_start(tmp_path):
    from selfos.app.schedule_runner import Scheduler
    vault,root,path,config=setup(tmp_path)
    value,calls=runtime(vault)
    with Scheduler(value,clock=lambda:100) as scheduler:
        scheduler.configure(config)
        assert load_schedule(vault)['state']['next_run']==3700
        assert scheduler.tick()['status']=='not_due'
        scheduler.configure({**config,'enabled':False})
        assert scheduler.tick(now=10000)['status']=='disabled'
    assert calls==[]


def test_source_preparation_failure_releases_job_and_persists_failure(tmp_path,monkeypatch):
    from selfos.app.schedule_runner import Scheduler
    vault,root,path,config=setup(tmp_path)
    value,calls=runtime(vault)
    with Scheduler(value,clock=lambda:3600) as scheduler:
        def fail(*args,**kwargs):raise ValueError('stale source')
        monkeypatch.setattr(scheduler.sources,'prepare',fail)
        assert scheduler.tick()['status']=='failed'
    assert value.KNOWLEDGE_RUN['stop_file'] is None and calls==[]
    assert load_schedule(vault)['state']['last_result']['status']=='failed'


def test_deadline_write_failure_does_not_leak_a_reserved_job(tmp_path,monkeypatch):
    from selfos.app.schedule_runner import Scheduler
    vault,root,path,config=setup(tmp_path)
    value,calls=runtime(vault)
    def fail(*args,**kwargs):raise OSError('metadata unavailable')
    monkeypatch.setattr('selfos.app.schedule_runner.save_schedule',fail)
    with Scheduler(value,clock=lambda:3600) as scheduler:
        assert scheduler.tick()['status']=='invalid'
    assert value.KNOWLEDGE_RUN['stop_file'] is None and calls==[]


def test_completed_count_belongs_to_schedule_even_if_manual_job_starts_immediately(tmp_path,monkeypatch):
    from selfos.app.schedule_runner import Scheduler
    vault,root,path,config=setup(tmp_path)
    value,calls=runtime(vault)
    original=jobs.finish_job
    def finish_then_start(state,lock,identity,outcome):
        result=original(state,lock,identity,outcome)
        jobs.reserve_job(state,lock,origin='manual')
        with lock:state['saved']={1,2,3}
        return result
    monkeypatch.setattr(jobs,'finish_job',finish_then_start)
    with Scheduler(value,clock=lambda:3600) as scheduler:
        assert scheduler.tick()['completed']==1
    assert value.KNOWLEDGE_RUN['origin']=='manual'


def test_indexing_steps_continue_soon_without_waiting_the_model_interval(tmp_path,monkeypatch):
    from selfos.app.schedule_runner import Scheduler
    vault,root,path,config=setup(tmp_path)
    value,calls=runtime(vault)
    with Scheduler(value,clock=lambda:3600) as scheduler:
        monkeypatch.setattr(scheduler.sources,'prepare',lambda *a,**k:dict(status='indexing',sessions=[]))
        assert scheduler.tick()['status']=='indexing'
    assert calls==[]
    assert load_schedule(vault)['state']['next_run']==3601


def test_reconfiguring_during_indexing_preserves_the_new_first_interval(tmp_path,monkeypatch):
    from selfos.app.schedule_runner import Scheduler
    vault,root,path,config=setup(tmp_path)
    value,calls=runtime(vault)
    with Scheduler(value,clock=lambda:3600) as scheduler:
        def prepare(*args,**kwargs):
            scheduler.configure({**config,'interval_minutes':15})
            return dict(status='indexing',sessions=[])
        monkeypatch.setattr(scheduler.sources,'prepare',prepare)
        assert scheduler.tick()['status']=='indexing'
    assert calls==[] and load_schedule(vault)['state']['next_run']==4500
