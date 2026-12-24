"""Manual and scheduled jobs share one atomic owner, including startup failures."""
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, Lock

import pytest


def test_manual_and_schedule_race_admits_exactly_one_job():
    from selfos.app.jobs import reserve_job
    state, lock, barrier = {'stop_file': None}, Lock(), Barrier(2)
    def start(origin):
        barrier.wait()
        return reserve_job(state, lock, origin=origin)
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(start, ('manual', 'schedule')))
    assert sum(result is not None for result in results) == 1
    assert state['origin'] in ('manual', 'schedule')
    assert state['phase'] == 'starting'
    assert state['stop_file'] is not None


def test_foreign_job_cannot_attach_or_finalize_reserved_owner():
    from selfos.app.jobs import reserve_job, attach_job, finish_job
    state, lock = {'stop_file': None}, Lock()
    owner = reserve_job(state, lock, origin='schedule')
    assert not attach_job(state, lock, 'foreign', object())
    assert not finish_job(state, lock, 'foreign', dict(ok=False, cancelled=True))
    assert state['job_id'] == owner['job_id'] and state['stop_file'] == owner['stop_file']


def test_startup_failure_releases_ownership_and_allows_next_job():
    from selfos.app.jobs import reserve_job, finish_job
    state, lock = {'stop_file': None}, Lock()
    owner = reserve_job(state, lock, origin='schedule')
    assert finish_job(state, lock, owner['job_id'], dict(ok=False, cancelled=False))
    assert state['stop_file'] is None and state['phase'] == 'failed'
    assert reserve_job(state, lock, origin='manual') is not None


def test_live_process_cannot_be_finalized_while_another_run_starts():
    from selfos.app.jobs import reserve_job, attach_job, finish_job
    class Process:
        def poll(self): return None
    state, lock = {'stop_file': None}, Lock()
    owner = reserve_job(state, lock, origin='manual')
    assert attach_job(state, lock, owner['job_id'], Process())
    assert not finish_job(state, lock, owner['job_id'], dict(ok=False, cancelled=True))
    assert reserve_job(state, lock, origin='schedule') is None


@pytest.mark.parametrize('origin', ['', 'other', None])
def test_invalid_job_origin_is_rejected(origin):
    from selfos.app.jobs import reserve_job
    with pytest.raises(ValueError): reserve_job({'stop_file': None}, Lock(), origin=origin)
