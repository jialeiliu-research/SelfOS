"""Measured synthetic updates; no index operation owns canonical files."""
import hashlib
import json
import time
import threading
from concurrent.futures import ThreadPoolExecutor

def publish(path,state):
    from selfos.storage.files import _atomic_write
    _atomic_write(path,json.dumps(state,ensure_ascii=False,sort_keys=True).encode('utf-8'))

def update_scenario(vault,backend):
    from selfos.app.library import list_knowledge
    path=vault/'.knowledge_pipeline.json';state=json.loads(path.read_text(encoding='utf-8'))
    first=next(iter(state['cards'].values()));first['title']='Updated measured milestone'
    encoded=json.dumps(state,ensure_ascii=False,sort_keys=True).encode('utf-8')
    from selfos.storage.files import _atomic_write
    start=time.perf_counter();_atomic_write(path,encoded)
    write_ms=(time.perf_counter()-start)*1000
    before=hashlib.sha256(path.read_bytes()).hexdigest()
    start=time.perf_counter();response=backend.query(query='missing phrase')
    update_ms=(time.perf_counter()-start)*1000
    assert response==list_knowledge(vault,query='missing phrase'),'Update response parity failed'
    unchanged=before==hashlib.sha256(path.read_bytes()).hexdigest()
    assert unchanged,'Index modified canonical state'
    metrics=getattr(backend,'last_update',{})
    return dict(canonical_write_ms=round(write_ms,3),canonical_bytes_written=len(encoded),
        update_query_ms=round(update_ms,3),mode=metrics.get('mode','canonical_view_reload'),
        changed_rows=metrics.get('changed_rows'),wal_bytes_at_commit=metrics.get('wal_bytes',0),
        canonical_unchanged_by_index=unchanged)

def lifecycle_scenarios(vault,backend):
    from selfos.app.library import list_knowledge
    from selfos.knowledge.corrections import create_action,record_version
    from selfos.sources.selection import load_sources
    from selfos.app.privacy import permitted_source
    path=vault/'.knowledge_pipeline.json';state=json.loads(path.read_text(encoding='utf-8'))
    correction=dict(applicable=bool(state['preferences']))
    if state['preferences']:
        selected=state['preferences'][0]
        request=dict(action='edit',ids=[record_version('preferences',selected)],
            patch=dict(value='balanced',text='Manually corrected measured choice'))
        ledger=create_action(state,{},request)
        (vault/'.knowledge_corrections.json').write_text(json.dumps(ledger),encoding='utf-8')
        before=hashlib.sha256(path.read_bytes()).hexdigest();start=time.perf_counter()
        corrected=backend.query(query='Manually corrected measured choice')
        correction_ms=(time.perf_counter()-start)*1000
        assert corrected==list_knowledge(vault,query='Manually corrected measured choice')
        assert corrected['total']==1 and before==hashlib.sha256(path.read_bytes()).hexdigest()
        correction.update(applied=True,update_query_ms=round(correction_ms,3))
    else:correction['reason']='The tiny workload has no preference record'

    # Policy controls source admission/model input, while local records stay visible.
    source=next(iter(state['sources'].values()));source['path']=str(vault/'synthetic/conversations/session.jsonl')
    publish(path,state)
    selection_path=vault/'.knowledge_sources.json'
    selection_path.write_text(json.dumps(dict(version=1,roots=[str(vault)],exclusions=[])),encoding='utf-8')
    assert permitted_source(source,load_sources(vault),vault)
    backend.query(query='missing phrase')
    selection_path.write_text(json.dumps(dict(version=1,roots=[str(vault)],exclusions=[str(vault/'synthetic')])),encoding='utf-8')
    start=time.perf_counter();restricted=backend.query(query='missing phrase');privacy_ms=(time.perf_counter()-start)*1000
    assert restricted==list_knowledge(vault,query='missing phrase')
    assert not permitted_source(source,load_sources(vault),vault)

    factory=type(backend);is_sql=hasattr(backend,'store')
    peer=factory(vault,backend.path) if is_sql else factory(vault)
    old=backend.query(query='missing phrase');barrier=threading.Barrier(2);latencies=[]
    def reads():
        barrier.wait();responses=[]
        for _ in range(3):
            start=time.perf_counter();responses.append(peer.query(query='missing phrase'))
            latencies.append((time.perf_counter()-start)*1000)
        return responses
    def writes():
        barrier.wait();changed=json.loads(path.read_text(encoding='utf-8'))
        next(iter(changed['cards'].values()))['title']='Concurrent measured milestone'
        publish(path,changed);return backend.query(query='missing phrase')
    start=time.perf_counter()
    try:
        with ThreadPoolExecutor(max_workers=2) as pool:
            reading=pool.submit(reads);writing=pool.submit(writes)
            new=writing.result();observed=reading.result()
        assert old!=new and all(response in (old,new) for response in observed),'Mixed concurrent snapshot'
        assert new==list_knowledge(vault,query='missing phrase')
    finally:peer.close()
    concurrency_ms=(time.perf_counter()-start)*1000
    recovery=dict(applicable=is_sql)
    if is_sql:
        canonical=path.read_bytes();expected=backend.query(query='missing phrase')
        start=time.perf_counter()
        cancelled=False
        try:backend.rebuild(cancel=lambda:True)
        except ValueError as error:
            if 'cancel' not in str(error):raise
            cancelled=True
        assert cancelled and backend.query(query='missing phrase')==expected
        cancel_ms=(time.perf_counter()-start)*1000
        backend.path.write_bytes(b'Synthetic corrupt index')
        start=time.perf_counter();restored=backend.query(query='missing phrase')
        recovery_ms=(time.perf_counter()-start)*1000
        assert restored==expected and path.read_bytes()==canonical
        recovery.update(corruption_recovered=True,canonical_unchanged=True,recovery_ms=round(recovery_ms,3),
            cancellation_preserved_index=True,cancel_before_start_ms=round(cancel_ms,3))
    return dict(correction=correction,
        privacy=dict(excluded_source_denied=True,local_query_parity=True,update_query_ms=round(privacy_ms,3)),
        concurrency=dict(consistent=True,reads=len(observed),read_ms=latencies,total_ms=round(concurrency_ms,3)),
        recovery=recovery)
