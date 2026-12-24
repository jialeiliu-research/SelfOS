"""Atomic, privacy-filtered related records and idempotent writes."""
import json
import pytest
from tests.test_relationship_identity import lesson,state
from selfos.knowledge.identity import record_version


def prepare(vault):
    first=lesson();second=lesson('Use atomic publication.','source-2')
    data=state(first,second)
    for source in data['sources'].values():
        source.update(source='uploaded_file',path=str(vault/'.knowledge_uploads/originals'/source['id']),role='user')
    (vault/'.knowledge_pipeline.json').write_text(json.dumps(data))
    return data,[record_version('lessons',record) for record in (first,second)]


def add_request(view,ids,request_id='synthetic-request-0001'):
    return dict(operation='add',from_id=ids[0],to_id=ids[1],type='related_to',note='Recovery decisions.',revision=view['revision'],request_id=request_id)


def test_atomic_add_and_idempotent_retry_preserve_generated_state(tmp_path):
    from selfos.app.relationships import related_records,change_relationship
    from selfos.storage.relationships import load_relationships
    original,ids=prepare(tmp_path)
    view=related_records(tmp_path,ids[0]);request=add_request(view,ids)
    result=change_relationship(tmp_path,request)
    assert change_relationship(tmp_path,request)==result
    assert len(load_relationships(tmp_path)['actions'])==1
    assert json.loads((tmp_path/'.knowledge_pipeline.json').read_text())==original
    items=related_records(tmp_path,ids[0])['items']
    assert len(items)==1 and items[0]['origin']=='user' and items[0]['target']['id']==ids[1]
    assert result['backup_id'] and result['action_id']


def test_stale_revision_and_conflicting_receipt_never_write(tmp_path):
    from selfos.app.relationships import related_records,change_relationship
    from selfos.storage.relationships import load_relationships
    _,ids=prepare(tmp_path);request=add_request(related_records(tmp_path,ids[0]),ids)
    change_relationship(tmp_path,request)
    before=load_relationships(tmp_path)
    for modified in ({**request,'request_id':'synthetic-request-0002'},{**request,'note':'Changed retry.'}):
        with pytest.raises(ValueError):change_relationship(tmp_path,modified)
    assert load_relationships(tmp_path)==before


def test_reads_do_not_create_relationship_metadata_or_scan_sources(tmp_path,monkeypatch):
    from selfos.app.relationships import related_records
    import selfos.sources.conversations as conversations
    _,ids=prepare(tmp_path)
    def forbidden(*args,**kwargs):raise AssertionError('Raw conversations must not be scanned')
    monkeypatch.setattr(conversations,'extract_conversations',forbidden)
    assert related_records(tmp_path,ids[0])['items']==[]
    assert not (tmp_path/'.knowledge_relationships.json').exists()


@pytest.mark.parametrize('offset,limit',[(True,20),(0,True),(-1,20),(0,101)])
def test_strict_pagination(tmp_path,offset,limit):
    from selfos.app.relationships import related_records
    _,ids=prepare(tmp_path)
    with pytest.raises(ValueError):related_records(tmp_path,ids[0],offset=offset,limit=limit)


def test_privacy_change_invalidates_old_write_and_hides_target(tmp_path):
    from selfos.app.relationships import related_records,change_relationship
    data,ids=prepare(tmp_path);request=add_request(related_records(tmp_path,ids[0]),ids)
    excluded=data['sources']['source-2']['path']
    (tmp_path/'.knowledge_sources.json').write_text(json.dumps(dict(version=1,roots=[],exclusions=[],privacy_exclusions=[excluded])))
    with pytest.raises(ValueError):change_relationship(tmp_path,request)
    current=related_records(tmp_path,ids[0])
    with pytest.raises(ValueError):change_relationship(tmp_path,add_request(current,ids,'synthetic-request-0002'))
    assert not (tmp_path/'.knowledge_relationships.json').exists()


def test_interrupted_publication_rolls_back_relationship_and_head(tmp_path,monkeypatch):
    from selfos.app.relationships import related_records,change_relationship
    from selfos.storage.relationships import load_relationships
    from selfos.storage.change_receipts import read_head
    from selfos.storage import files
    original,ids=prepare(tmp_path);request=add_request(related_records(tmp_path,ids[0]),ids)
    writer=files._atomic_write;failed=False
    def interrupted(path,content):
        nonlocal failed
        if path.name=='.knowledge_relationships.json' and not failed:
            failed=True;raise OSError('synthetic interruption')
        return writer(path,content)
    monkeypatch.setattr(files,'_atomic_write',interrupted)
    with pytest.raises(OSError):change_relationship(tmp_path,request)
    assert load_relationships(tmp_path)['actions']==[] and read_head(tmp_path) is None
    assert json.loads((tmp_path/'.knowledge_pipeline.json').read_text())==original
    assert change_relationship(tmp_path,request)['ok']


def test_external_ledger_edit_is_detected_before_later_publication(tmp_path):
    from selfos.app.relationships import related_records,change_relationship
    from selfos.app.change_publication import publish_changes
    original,ids=prepare(tmp_path)
    change_relationship(tmp_path,add_request(related_records(tmp_path,ids[0]),ids))
    path=tmp_path/'.knowledge_relationships.json';ledger=json.loads(path.read_text())
    ledger['actions'][0]['edge']['note']='Externally changed.'
    path.write_text(json.dumps(ledger))
    with pytest.raises(ValueError):related_records(tmp_path,ids[0])
    with pytest.raises(ValueError):publish_changes(tmp_path,{'.knowledge_pipeline.json':json.dumps(original).encode()},'20261116T010001-abcdefabcdef',1,kind='import')


def test_excluded_endpoint_never_leaks_title_reason_or_sources(tmp_path):
    from selfos.app.relationships import related_records,change_relationship
    data,ids=prepare(tmp_path)
    request=add_request(related_records(tmp_path,ids[0]),ids)
    request['note']='Private connection explanation.'
    change_relationship(tmp_path,request)
    (tmp_path/'.knowledge_sources.json').write_text(json.dumps(dict(version=1,roots=[],exclusions=[],privacy_exclusions=[data['sources']['source-2']['path']])))
    view=related_records(tmp_path,ids[0])
    assert view['items']==[] and view['total']==0 and not view['has_more']
    assert 'Private connection explanation.' not in json.dumps(view)
    from selfos.storage.relationships import load_relationships
    assert len(load_relationships(tmp_path)['actions'])==1


def test_merging_link_endpoints_exposes_collapsed_state(tmp_path):
    from selfos.app.relationships import related_records,change_relationship
    from selfos.app.corrections import correct_knowledge
    from selfos.app.library import list_knowledge
    _,ids=prepare(tmp_path)
    change_relationship(tmp_path,add_request(related_records(tmp_path,ids[0]),ids))
    correct_knowledge(tmp_path,dict(action='merge',category='lessons',ids=ids,patch={'text':'Unified recovery decision.'}))
    merged=list_knowledge(tmp_path,category='lessons')['items'][0]['id']
    item=related_records(tmp_path,merged)['items'][0]
    assert item['availability']=='collapsed' and 'target' not in item


def test_two_concurrent_writes_from_one_revision_have_one_winner(tmp_path):
    from concurrent.futures import ThreadPoolExecutor
    from selfos.app.relationships import related_records,change_relationship
    from selfos.storage.relationships import load_relationships
    _,ids=prepare(tmp_path);view=related_records(tmp_path,ids[0])
    def write(number):
        try:return change_relationship(tmp_path,add_request(view,ids,'synthetic-request-'+str(number).zfill(4)))['ok']
        except (ValueError,RuntimeError):return False
    with ThreadPoolExecutor(max_workers=2) as pool:results=list(pool.map(write,[1,2]))
    assert sorted(results)==[False,True] and len(load_relationships(tmp_path)['actions'])==1


def test_privacy_writer_cannot_overtake_relationship_publication(tmp_path,monkeypatch):
    import threading
    from selfos.app.relationships import related_records,change_relationship
    import selfos.app.change_publication as publication
    import selfos.sources.selection as selection
    data,ids=prepare(tmp_path);request=add_request(related_records(tmp_path,ids[0]),ids)
    ready=threading.Event();go=threading.Event();writing=threading.Event();finished=threading.Event();errors=[]
    original_write=selection.write_metadata;original_publish=publication.publish_changes
    def observed_write(*args,**kwargs):
        writing.set();return original_write(*args,**kwargs)
    monkeypatch.setattr(selection,'write_metadata',observed_write)
    def writer():
        ready.set();go.wait(5)
        try:
            value=dict(version=1,roots=[],exclusions=[],privacy_exclusions=[data['sources']['source-2']['path']])
            try:selection.save_sources(tmp_path,value)
            except ValueError:
                assert finished.wait(5)
                selection.save_sources(tmp_path,value)
        except Exception as error:errors.append(error)
    worker=threading.Thread(target=writer);worker.start();assert ready.wait(5)
    def publish(*args,**kwargs):
        go.set()
        assert not writing.wait(1),'Privacy write overtook the pinned relationship publication'
        return original_publish(*args,**kwargs)
    monkeypatch.setattr(publication,'publish_changes',publish)
    try:assert change_relationship(tmp_path,request)['ok']
    finally:go.set();finished.set();worker.join(5)
    assert not worker.is_alive() and not errors and writing.is_set()
    assert related_records(tmp_path,ids[0])['items']==[]


@pytest.mark.parametrize('hide_all',[False,True])
def test_privacy_permission_cannot_resolve_ambiguous_lineage(tmp_path,hide_all):
    import copy
    from selfos.app.relationships import related_records,change_relationship
    from selfos.app.change_publication import publish_changes
    data,ids=prepare(tmp_path);original=copy.deepcopy(data['lessons'][1])
    change_relationship(tmp_path,add_request(related_records(tmp_path,ids[0]),ids))
    first={**copy.deepcopy(original),'text':'First descendant.','evidence':'First descendant.','source_ids':['source-4'],'original_records':[original]}
    second={**copy.deepcopy(original),'text':'Second descendant.','evidence':'Second descendant.','source_ids':['source-3'],'original_records':[original]}
    data['lessons']=[data['lessons'][0],first,second]
    data['sources']['source-3']={**data['sources']['source-2'],'id':'source-3','path':str(tmp_path/'.knowledge_uploads/originals/source-3')}
    data['sources']['source-4']={**data['sources']['source-2'],'id':'source-4','path':str(tmp_path/'.knowledge_uploads/originals/source-4')}
    publish_changes(tmp_path,{'.knowledge_pipeline.json':json.dumps(data).encode()},'20261116T030001-abcdefabcdef',1,kind='import')
    assert related_records(tmp_path,ids[0])['items'][0]['availability']=='ambiguous'
    exclusions=[data['sources']['source-3']['path']]
    if hide_all:exclusions.append(data['sources']['source-4']['path'])
    (tmp_path/'.knowledge_sources.json').write_text(json.dumps(dict(version=1,roots=[],exclusions=[],privacy_exclusions=exclusions)))
    if hide_all:
        view=related_records(tmp_path,ids[0])
        assert view['items']==[] and view['total']==0
        return
    item=related_records(tmp_path,ids[0])['items'][0]
    assert item['availability']=='ambiguous' and 'target' not in item


def test_excluded_deleted_endpoint_is_not_a_relationship_hint(tmp_path):
    from selfos.app.relationships import related_records,change_relationship
    from selfos.app.corrections import correct_knowledge
    data,ids=prepare(tmp_path)
    change_relationship(tmp_path,add_request(related_records(tmp_path,ids[0]),ids))
    correct_knowledge(tmp_path,dict(action='delete',category='lessons',ids=[ids[1]]))
    assert related_records(tmp_path,ids[0])['items'][0]['availability']=='deleted'
    (tmp_path/'.knowledge_sources.json').write_text(json.dumps(dict(version=1,roots=[],exclusions=[],privacy_exclusions=[data['sources']['source-2']['path']])))
    view=related_records(tmp_path,ids[0]);assert view['items']==[] and view['total']==0


def test_due_preference_snapshot_uses_the_same_ids_as_the_library(tmp_path):
    from selfos.app.library import list_knowledge
    from selfos.app.relationships import related_records,change_relationship
    from tests.test_knowledge_corrections import record
    data,ids=prepare(tmp_path)
    preference=record('concise','source-1')
    preference.update(source_ids=['source-2','source-1'],has_future_support=True,
        supporting_observations=[dict(source_id='source-1',evidence='I prefer concise explanations.',observed_at='2026-01-01T10:00:00Z'),
                                 dict(source_id='source-2',evidence='Keep concise explanations.',observed_at='2026-01-02T10:00:00Z')])
    data['preferences']=[preference]
    (tmp_path/'.knowledge_pipeline.json').write_text(json.dumps(data))
    current=list_knowledge(tmp_path,category='preferences')['items'][0]['id']
    assert current!=record_version('preferences',preference)
    view=related_records(tmp_path,current)
    change_relationship(tmp_path,add_request(view,[current,ids[0]]))
    assert any(item.get('target',{}).get('id')==ids[0] for item in related_records(tmp_path,current)['items'])
