"""Equivalent public search responses, using synthetic canonical state only."""
import json
import pytest
from selfos.app.library import list_knowledge


def workload(root,count=40):
    from benchmarks.read_index_workload import make_workload
    return make_workload(root,count)


def test_workload_is_deterministic_and_covers_all_categories(tmp_path):
    left=workload(tmp_path/'left');right=workload(tmp_path/'right')
    assert (left/'.knowledge_pipeline.json').read_bytes()==(right/'.knowledge_pipeline.json').read_bytes()
    state=json.loads((left/'.knowledge_pipeline.json').read_text(encoding='utf-8'))
    for category in ('cards','lessons','personal_facts','preferences','records_history','sources'):
        assert state[category],category
    response=list_knowledge(left,limit=200)
    assert response['total']>=40
    assert all(row['source_count']>0 for row in response['items'])


@pytest.mark.parametrize('backend',['FileBackend','MemoryBackend','SQLiteBackend'])
@pytest.mark.parametrize('params',[
    {},{'query':'增肌'},{'query':'strasse'},{'query':'engineer'},
    {'query':'check point'},{'query':'missing phrase'},{'query':'checkpoint','limit':3,'offset':2},
    {'query':'project','category':'projects'},{'category':'personal_facts'},
    {'category':'preferences'},{'category':'history'},
    {'source':'codex'},{'date_from':'2026-11-01','date_to':'2026-11-20'},
])
def test_backend_complete_response_matches_public_library(tmp_path,backend,params):
    from benchmarks import read_index_backends as backends
    vault=workload(tmp_path/'vault')
    factory=getattr(backends,backend)
    instance=factory(vault,tmp_path/'index.sqlite') if backend=='SQLiteBackend' else factory(vault)
    try:
        expected=list_knowledge(vault,**params)
        assert instance.query(**params)==expected
        assert instance.query(**params)==expected
    finally:instance.close()


def test_sqlite_project_filter_and_original_links_are_preserved(tmp_path):
    from benchmarks.read_index_backends import SQLiteBackend
    vault=workload(tmp_path/'vault')
    project=list_knowledge(vault)['filters']['projects'][0]['id']
    instance=SQLiteBackend(vault,tmp_path/'index.sqlite')
    try:
        assert instance.query(project=project)==list_knowledge(vault,project=project)
        rows=instance.query(limit=200)['items']
        assert all(row['source_count']>0 for row in rows)
    finally:instance.close()


def test_sqlite_candidates_cannot_create_cross_field_phrase_matches(tmp_path):
    from benchmarks.read_index_backends import SQLiteBackend
    vault=workload(tmp_path/'vault')
    instance=SQLiteBackend(vault,tmp_path/'index.sqlite')
    try:
        for query in ('project checkpoint','pointresearch','checkpoint增肌'):
            assert instance.query(query=query)==list_knowledge(vault,query=query)
    finally:instance.close()


@pytest.mark.parametrize('operation',['edit','delete'])
def test_existing_manual_corrections_are_applied_before_indexing(tmp_path,operation):
    from benchmarks.read_index_backends import SQLiteBackend
    from selfos.knowledge.corrections import create_action,record_version
    vault=workload(tmp_path/'vault')
    path=vault/'.knowledge_pipeline.json';original=path.read_bytes();state=json.loads(original)
    record=state['preferences'][0]
    request=dict(action=operation,ids=[record_version('preferences',record)])
    if operation=='edit':request['patch']=dict(value='detailed',text='Synthetic manually corrected preference')
    ledger=create_action(state,{},request)
    correction_path=vault/'.knowledge_corrections.json'
    correction_path.write_text(json.dumps(ledger),encoding='utf-8');corrections=correction_path.read_bytes()
    instance=SQLiteBackend(vault,tmp_path/'index.sqlite')
    try:
        assert instance.query(category='preferences')==list_knowledge(vault,category='preferences')
        assert path.read_bytes()==original
        assert correction_path.read_bytes()==corrections
    finally:instance.close()


def test_changed_canonical_and_source_metadata_invalidate_existing_index(tmp_path):
    from benchmarks.read_index_backends import SQLiteBackend
    vault=workload(tmp_path/'vault');instance=SQLiteBackend(vault,tmp_path/'index.sqlite')
    try:
        before=instance.query();path=vault/'.knowledge_pipeline.json'
        state=json.loads(path.read_text(encoding='utf-8'))
        state['cards']['project-0']['title']='Updated synthetic milestone'
        state['sources']['synthetic-0']['source']='claude'
        path.write_text(json.dumps(state),encoding='utf-8')
        assert instance.query()==list_knowledge(vault)
        assert instance.query()!=before
        assert instance.last_update['changed_rows']>0
    finally:instance.close()


@pytest.mark.parametrize('operation',['edit','delete','merge'])
def test_late_manual_correction_invalidates_index_without_mutating_sources(tmp_path,operation):
    from benchmarks.read_index_backends import SQLiteBackend
    from selfos.knowledge.corrections import create_action,record_version
    vault=workload(tmp_path/'vault');path=vault/'.knowledge_pipeline.json'
    if operation=='merge':
        state=json.loads(path.read_text(encoding='utf-8'))
        state['preferences'][1]['key']=state['preferences'][0]['key']
        path.write_text(json.dumps(state),encoding='utf-8')
    instance=SQLiteBackend(vault,tmp_path/'index.sqlite')
    try:
        path=vault/'.knowledge_pipeline.json';original=path.read_bytes();state=json.loads(original)
        chosen=state['preferences'][:2] if operation=='merge' else state['preferences'][:1]
        request=dict(action=operation,ids=[record_version('preferences',record) for record in chosen])
        if operation!='delete':request['patch']=dict(value='balanced',text='Synthetic corrected choice')
        (vault/'.knowledge_corrections.json').write_text(json.dumps(create_action(state,{},request)),encoding='utf-8')
        assert instance.query()==list_knowledge(vault)
        assert path.read_bytes()==original
    finally:instance.close()


def test_cancelled_rebuild_preserves_previous_committed_index(tmp_path):
    from benchmarks.read_index_backends import SQLiteBackend
    vault=workload(tmp_path/'vault');path=tmp_path/'index.sqlite'
    instance=SQLiteBackend(vault,path);expected=instance.query();calls=0
    def cancel():
        nonlocal calls
        calls+=1;return calls>8
    try:
        with pytest.raises(ValueError,match='cancel'):instance.rebuild(cancel=cancel)
        assert instance.query()==expected
    finally:instance.close()


@pytest.mark.parametrize('damage',['corrupt','schema'])
def test_index_damage_recovers_from_unchanged_canonical_files(tmp_path,damage):
    import sqlite3
    from benchmarks.read_index_backends import SQLiteBackend
    vault=workload(tmp_path/'vault');path=tmp_path/'index.sqlite'
    original=(vault/'.knowledge_pipeline.json').read_bytes()
    instance=SQLiteBackend(vault,path);expected=instance.query();instance.close()
    if damage=='corrupt':path.write_bytes(b'corrupt disposable index')
    else:
        connection=sqlite3.connect(path)
        try:
            connection.execute('PRAGMA user_version=999');connection.commit()
        finally:connection.close()
    recovered=SQLiteBackend(vault,path)
    try:
        assert recovered.query()==expected
        assert (vault/'.knowledge_pipeline.json').read_bytes()==original
    finally:recovered.close()


def test_cancelled_query_does_not_return_cached_results(tmp_path):
    from benchmarks.read_index_backends import SQLiteBackend
    vault=workload(tmp_path/'vault');instance=SQLiteBackend(vault,tmp_path/'index.sqlite')
    try:
        with pytest.raises(ValueError,match='cancel'):instance.query(cancel=lambda:True)
    finally:instance.close()


def test_index_path_cannot_overwrite_canonical_vault(tmp_path):
    from benchmarks.read_index_backends import SQLiteBackend
    vault=workload(tmp_path/'vault');path=vault/'.knowledge_pipeline.json';original=path.read_bytes()
    with pytest.raises(ValueError):SQLiteBackend(vault,path)
    assert path.read_bytes()==original


def test_selection_version_change_invalidates_without_rewriting_unchanged_rows(tmp_path):
    from benchmarks.read_index_backends import SQLiteBackend
    vault=workload(tmp_path/'vault');instance=SQLiteBackend(vault,tmp_path/'index.sqlite')
    try:
        expected=instance.query();version=instance.last_update['version']
        (vault/'.knowledge_sources.json').write_text(json.dumps(dict(version=1,roots=[],exclusions=[])),encoding='utf-8')
        assert instance.query()==expected
        assert instance.last_update['version']!=version
        assert instance.last_update['changed_rows']==0
    finally:instance.close()


def test_interrupted_atomic_repair_keeps_previous_index_and_canonical_bytes(tmp_path,monkeypatch):
    from benchmarks.read_index_backends import SQLiteBackend
    from benchmarks import read_index_store
    vault=workload(tmp_path/'vault');path=tmp_path/'index.sqlite'
    instance=SQLiteBackend(vault,path);expected=instance.query()
    previous=path.read_bytes();canonical=(vault/'.knowledge_pipeline.json').read_bytes()
    def interrupted(*args):raise OSError('Synthetic publication interruption')
    with monkeypatch.context() as patch:
        patch.setattr(read_index_store.os,'replace',interrupted)
        with pytest.raises(OSError,match='interruption'):instance.store.rebuild(repair=True)
    try:
        assert path.read_bytes()==previous
        assert (vault/'.knowledge_pipeline.json').read_bytes()==canonical
        assert instance.query()==expected
        assert not list(tmp_path.glob('selfos-index-*.sqlite'))
    finally:instance.close()


def test_input_change_during_build_does_not_commit_stale_snapshot(tmp_path,monkeypatch):
    from benchmarks.read_index_backends import SQLiteBackend
    from benchmarks import read_index_store
    vault=workload(tmp_path/'vault');instance=SQLiteBackend(vault,tmp_path/'index.sqlite')
    original=read_index_store.library._view;changed=False
    def changing(path):
        nonlocal changed
        result=original(path)
        if not changed:
            changed=True;state=json.loads((vault/'.knowledge_pipeline.json').read_text(encoding='utf-8'))
            state['cards']['project-0']['title']='New snapshot'
            (vault/'.knowledge_pipeline.json').write_text(json.dumps(state),encoding='utf-8')
        return result
    with monkeypatch.context() as patch:
        patch.setattr(read_index_store.library,'_view',changing)
        with pytest.raises(ValueError,match='changed'):instance.rebuild()
    try:assert instance.query()==list_knowledge(vault)
    finally:instance.close()


def test_concurrent_readers_observe_complete_old_or_new_versions(tmp_path):
    import os
    import threading
    from concurrent.futures import ThreadPoolExecutor
    from benchmarks.read_index_backends import SQLiteBackend
    vault=workload(tmp_path/'vault');path=tmp_path/'index.sqlite'
    writer=SQLiteBackend(vault,path);reader=SQLiteBackend(vault,path)
    old=list_knowledge(vault);start=threading.Barrier(2)
    def reads():
        start.wait();return [reader.query() for _ in range(20)]
    def writes():
        start.wait();canonical=vault/'.knowledge_pipeline.json'
        state=json.loads(canonical.read_text(encoding='utf-8'))
        state['cards']['project-0']['title']='Concurrent committed milestone'
        pending=vault/'pending.json';pending.write_text(json.dumps(state),encoding='utf-8')
        os.replace(pending,canonical);writer.rebuild()
        return list_knowledge(vault)
    try:
        with ThreadPoolExecutor(max_workers=2) as pool:
            reading=pool.submit(reads);writing=pool.submit(writes)
            new=writing.result(timeout=15);observed=reading.result(timeout=15)
        assert old!=new
        assert all(response in (old,new) for response in observed)
        assert reader.query()==new
    finally:writer.close();reader.close()


def test_cancellation_after_sql_write_rolls_back_partial_update(tmp_path,monkeypatch):
    import sqlite3
    from benchmarks.read_index_backends import SQLiteBackend
    from benchmarks import read_index_store
    vault=workload(tmp_path/'vault');path=tmp_path/'index.sqlite';instance=SQLiteBackend(vault,path)
    def saved_rows():
        connection=sqlite3.connect(path)
        try:return connection.execute('SELECT id,payload FROM records ORDER BY id').fetchall()
        finally:connection.close()
    previous=saved_rows();canonical=vault/'.knowledge_pipeline.json'
    state=json.loads(canonical.read_text(encoding='utf-8'))
    for card in state['cards'].values():card['title']='Changed transaction title'
    canonical.write_text(json.dumps(state),encoding='utf-8');touched=False
    original=read_index_store.connect
    def traced(target):
        connection=original(target)
        def trace(sql):
            nonlocal touched
            if sql.startswith(('DELETE FROM records','INSERT OR REPLACE INTO records')):touched=True
        connection.set_trace_callback(trace);return connection
    with monkeypatch.context() as patch:
        patch.setattr(read_index_store,'connect',traced)
        with pytest.raises(ValueError,match='cancel'):instance.rebuild(cancel=lambda:touched)
    try:
        assert touched
        assert saved_rows()==previous
        assert instance.query()==list_knowledge(vault)
    finally:instance.close()
