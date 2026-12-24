from datetime import datetime, timezone
import json

from benchmarks import read_index_store as store


def clock(monkeypatch):
    class Clock(datetime):
        value = datetime(2026, 11, 18, 10, 0, tzinfo=timezone.utc)
        @classmethod
        def now(cls, zone):
            return cls.value
    monkeypatch.setattr(store, 'datetime', Clock)
    monkeypatch.setattr(store.library, 'datetime', Clock)
    monkeypatch.setattr('selfos.knowledge.preferences.datetime', Clock)
    return Clock


def future_state(same_value=False):
    from tests.test_preference_revision import make
    from selfos.knowledge.preferences import merge_preferences
    state={'preferences':[],'records_history':[]}
    now=datetime(2026,11,18,10,0,tzinfo=timezone.utc)
    merge_preferences(state,make('detailed' if same_value else 'concise'),as_of=now)
    quote='From 2026-11-19 I change concise explanations to detailed explanations.'
    planned=make('detailed','m2','2026-11-18T09:00:00Z',quote,
        {'previous_value':'concise','effective_at':'2026-11-19','source_id':'m2','evidence':quote})
    merge_preferences(state,planned,as_of=now)
    return state


def test_future_preference_build_crosses_an_unrelated_minute(tmp_path,monkeypatch):
    from benchmarks.read_index_workload import make_workload
    from benchmarks.read_index_backends import fields_for
    vault=make_workload(tmp_path/'vault',40)
    path=vault/'.knowledge_pipeline.json'
    state=json.loads(path.read_text())
    state.update(future_state())
    sample=next(iter(state['sources'].values()))
    for identity in ('m1','m2'):state['sources'][identity]={**sample,'id':identity}
    path.write_text(json.dumps(state))
    timer=clock(monkeypatch)
    def fields(row,details):
        timer.value=datetime(2026,11,18,10,1,tzinfo=timezone.utc)
        return fields_for(row,details)
    index=store.IndexStore(vault,tmp_path/'index.sqlite',fields)
    with index.snapshot(lambda:False) as (_,metadata):
        assert metadata['counts']['preferences']==1


def test_same_value_future_support_does_not_change_every_minute(tmp_path,monkeypatch):
    (tmp_path/'.knowledge_pipeline.json').write_text(json.dumps(future_state(same_value=True)))
    timer=clock(monkeypatch)
    before=store.signature(tmp_path)
    timer.value=datetime(2026,11,18,10,1,tzinfo=timezone.utc)
    assert store.signature(tmp_path)==before
    timer.value=datetime(2026,11,19,0,1,tzinfo=timezone.utc)
    assert store.signature(tmp_path)!=before


def test_stable_index_build_can_cross_a_minute(tmp_path, monkeypatch):
    from benchmarks.read_index_workload import make_workload
    from benchmarks.read_index_backends import fields_for
    vault = make_workload(tmp_path / 'vault', 40)
    timer = clock(monkeypatch)
    def fields(row, details):
        timer.value = datetime(2026, 11, 18, 10, 1, tzinfo=timezone.utc)
        return fields_for(row, details)
    index = store.IndexStore(vault, tmp_path / 'index.sqlite', fields)
    with index.snapshot(lambda: False) as (connection, metadata):
        assert connection.execute('SELECT COUNT(*) FROM records').fetchone()[0] > 0
        assert metadata['counts']['cards'] > 0


def test_scheduled_preferences_keep_clock_invalidation(tmp_path, monkeypatch):
    (tmp_path / '.knowledge_pipeline.json').write_text(json.dumps(future_state()))
    timer = clock(monkeypatch)
    before = store.signature(tmp_path)
    timer.value = datetime(2026, 11, 19, 0, 1, tzinfo=timezone.utc)
    assert store.signature(tmp_path) != before


def test_clock_policy_reloads_after_canonical_change(tmp_path, monkeypatch):
    path = tmp_path / '.knowledge_pipeline.json'
    path.write_text('{}')
    reads = []
    def state(vault,minute):
        reads.append(True)
        return json.loads(path.read_text())
    monkeypatch.setattr(store, 'temporal_state', state)
    timer = clock(monkeypatch)
    before = store.signature(tmp_path)
    timer.value = datetime(2026, 11, 18, 10, 1, tzinfo=timezone.utc)
    assert store.signature(tmp_path) == before
    assert len(reads) == 1
    path.write_text(json.dumps(future_state(same_value=True)))
    changed = store.signature(tmp_path)
    timer.value = datetime(2026, 11, 19, 0, 1, tzinfo=timezone.utc)
    assert store.signature(tmp_path) != changed
    assert len(reads) == 2


def test_temporal_guard_matches_replay_with_related_history(tmp_path,monkeypatch):
    import hashlib
    from tests.test_preference_revision import make
    from selfos.knowledge.preferences import merge_preferences,preference_snapshot
    state=future_state()
    merge_preferences(state,make('brief','m0','2025-01-01T00:00:00Z'),
        as_of=datetime(2026,11,18,10,0,tzinfo=timezone.utc))
    assert state['records_history']
    (tmp_path/'.knowledge_pipeline.json').write_text(json.dumps(state))
    monkeypatch.setattr(store,'temporal_state',lambda vault,minute:state)
    timer=clock(monkeypatch)
    for when in (datetime(2026,11,18,10,0,tzinfo=timezone.utc),
                 datetime(2026,11,19,0,1,tzinfo=timezone.utc)):
        timer.value=when
        expected=preference_snapshot(state,as_of=when)
        payload=json.dumps(expected,sort_keys=True,ensure_ascii=False,separators=(',',':'))
        assert json.loads(store.signature(tmp_path))[-1]==hashlib.sha256(payload.encode()).hexdigest()


def test_temporal_guard_waits_for_next_view_minute(tmp_path,monkeypatch):
    state=future_state()
    for record in state['preferences']:
        if record.get('scheduled'):
            record['valid_from']='2026-11-18T10:00:30Z'
            record['revision']['effective_at']='2026-11-18T10:00:30Z'
            for revision in record.get('revisions',[]):
                revision['effective_at']='2026-11-18T10:00:30Z'
    (tmp_path/'.knowledge_pipeline.json').write_text(json.dumps(state))
    timer=clock(monkeypatch)
    timer.value=datetime(2026,11,18,10,0,40,tzinfo=timezone.utc)
    before=store.signature(tmp_path)
    timer.value=datetime(2026,11,18,10,1,tzinfo=timezone.utc)
    assert store.signature(tmp_path)!=before


def test_correction_revision_reloads_temporal_policy(tmp_path,monkeypatch):
    path=tmp_path/'.knowledge_corrections.json'
    path.write_text('{}')
    reads=[]
    def corrected(vault,minute):
        reads.append(True)
        return future_state() if len(reads)==1 else {'preferences':[],'records_history':[]}
    monkeypatch.setattr(store,'temporal_state',corrected)
    timer=clock(monkeypatch)
    before=store.signature(tmp_path)
    path.write_text('{"actions": []}'.replace(chr(0),''))
    after=store.signature(tmp_path)
    assert after!=before
    timer.value=datetime(2026,11,19,0,1,tzinfo=timezone.utc)
    assert store.signature(tmp_path)==after
    assert len(reads)==2
