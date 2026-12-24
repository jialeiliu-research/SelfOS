"""Synthetic contract draft; no live provider or source-directory scan."""
import json
import pytest
from tests.test_relationship_service import prepare
from tests.test_relationship_identity import lesson, state
from selfos.knowledge.identity import record_version

def service():
    from selfos.app.relationship_suggestions import suggest_relationships
    return suggest_relationships

def proposal(candidates):
    return [dict(from_id=candidates[0]['id'], to_id=candidates[1]['id'],
                 type='related_to', reason='Both discuss recovery boundaries.')]

def test_explicit_suggestions_remain_unverified_and_idempotent(tmp_path):
    from selfos.app.relationships import related_records
    _, ids = prepare(tmp_path)
    calls = []
    def proposer(candidates):
        calls.append(candidates)
        return proposal(candidates)
    result = service()(tmp_path, tmp_path, ids[0], 'synthetic-suggestion-0001', proposer=proposer)
    assert service()(tmp_path, tmp_path, ids[0], 'synthetic-suggestion-0001', proposer=proposer) == result
    assert len(calls) == 1
    links = related_records(tmp_path, ids[0])['items']
    assert len(links) == 1 and links[0]['origin'] == 'model' and links[0]['status'] == 'proposed'

@pytest.mark.parametrize('invalid', ['self', 'unknown', 'structural', 'extra', 'too_many'])
def test_invalid_proposals_publish_nothing(tmp_path, invalid):
    from selfos.storage.relationships import load_relationships
    _, ids = prepare(tmp_path)
    def proposer(candidates):
        value = proposal(candidates)
        if invalid == 'self': value[0]['to_id'] = value[0]['from_id']
        if invalid == 'unknown': value[0]['to_id'] = 'invented-reference'
        if invalid == 'structural': value[0]['type'] = 'shared_source'
        if invalid == 'extra': value[0]['verified'] = True
        if invalid == 'too_many': value *= 6
        return value
    with pytest.raises(ValueError):
        service()(tmp_path, tmp_path, ids[0], 'synthetic-suggestion-0002', proposer=proposer)
    assert load_relationships(tmp_path)['actions'] == []

def test_cancel_during_generation_publishes_nothing(tmp_path):
    from selfos.storage.relationships import load_relationships
    _, ids = prepare(tmp_path)
    cancelled = [False]
    def proposer(candidates):
        cancelled[0] = True
        return proposal(candidates)
    with pytest.raises(ValueError):
        service()(tmp_path, tmp_path, ids[0], 'synthetic-suggestion-0003', proposer=proposer, cancel=lambda: cancelled[0])
    assert load_relationships(tmp_path)['actions'] == []

def test_changed_knowledge_during_generation_publishes_nothing(tmp_path):
    from selfos.storage.relationships import load_relationships
    data, ids = prepare(tmp_path)
    def proposer(candidates):
        data['lessons'][0]['text'] = 'Changed recovery decision.'
        (tmp_path / '.knowledge_pipeline.json').write_text(json.dumps(data))
        return proposal(candidates)
    with pytest.raises(ValueError):
        service()(tmp_path, tmp_path, ids[0], 'synthetic-suggestion-0004', proposer=proposer)
    assert load_relationships(tmp_path)['actions'] == []

def test_invalid_generation_retry_never_calls_proposer_again(tmp_path):
    _, ids = prepare(tmp_path)
    calls=[]
    def proposer(candidates):
        calls.append(1)
        return [dict(from_id='invented',to_id='r2',type='related_to',reason='Unknown origin.')]
    for _ in range(2):
        with pytest.raises(ValueError):
            service()(tmp_path,tmp_path,ids[0],'synthetic-suggestion-0005',proposer=proposer)
    assert len(calls)==1

def test_receipt_recovers_publication_before_response_journal(tmp_path,monkeypatch):
    import selfos.app.relationship_suggestions as module
    from selfos.storage.relationships import load_relationships
    _,ids=prepare(tmp_path);calls=[];original=module._atomic_write
    def interrupt(path,content):
        if '.knowledge_relationship_requests' in str(path) and json.loads(content).get('phase')=='done':
            raise OSError('Synthetic interrupted response persistence')
        return original(path,content)
    def proposer(candidates):calls.append(1);return proposal(candidates)
    monkeypatch.setattr(module,'_atomic_write',interrupt)
    with pytest.raises(OSError):service()(tmp_path,tmp_path,ids[0],'synthetic-suggestion-0006',proposer=proposer)
    assert len(load_relationships(tmp_path)['actions'])==1
    monkeypatch.setattr(module,'_atomic_write',original)
    result=service()(tmp_path,tmp_path,ids[0],'synthetic-suggestion-0006',proposer=proposer)
    assert result['ok'] and len(calls)==1 and len(load_relationships(tmp_path)['actions'])==1

def test_privacy_change_during_generation_never_publishes(tmp_path):
    from selfos.storage.relationships import load_relationships
    data,ids=prepare(tmp_path)
    def proposer(candidates):
        (tmp_path/'.knowledge_sources.json').write_text(json.dumps(dict(version=1,roots=[],exclusions=[],privacy_exclusions=[data['sources']['source-2']['path']])))
        return proposal(candidates)
    with pytest.raises(ValueError):service()(tmp_path,tmp_path,ids[0],'synthetic-suggestion-0007',proposer=proposer)
    assert load_relationships(tmp_path)['actions']==[]

@pytest.mark.parametrize('value',[{},[],False])
def test_corrupt_empty_journal_is_not_overwritten(tmp_path,value):
    from selfos.knowledge.identity import digest
    _,ids=prepare(tmp_path);request_id='synthetic-suggestion-0008';calls=[]
    path=tmp_path/'.knowledge_relationship_requests'/(digest(['relationship-suggestions',request_id])[:32]+'.json')
    path.parent.mkdir();path.write_text(json.dumps(value));before=path.read_bytes()
    with pytest.raises(ValueError):service()(tmp_path,tmp_path,ids[0],request_id,proposer=lambda rows:calls.append(1) or [])
    assert path.read_bytes()==before and not calls

@pytest.mark.parametrize('corruption',['boolean_version','extra_field','too_many_actions'])
def test_resumable_journal_schema_is_strict(tmp_path,corruption):
    from selfos.knowledge.identity import digest
    from selfos.app.relationships import related_records
    _,ids=prepare(tmp_path);request_id='synthetic-suggestion-0009'
    value=dict(version=1,record_id=ids[0],revision=related_records(tmp_path,ids[0])['revision'],model=None,phase='ready',actions=[])
    if corruption=='boolean_version':value['version']=True
    if corruption=='extra_field':value['verified']=True
    if corruption=='too_many_actions':value['actions']=[dict(operation='add',from_id=ids[0],to_id=ids[1],type='related_to',note='Repeated.')]*6
    path=tmp_path/'.knowledge_relationship_requests'/(digest(['relationship-suggestions',request_id])[:32]+'.json')
    path.parent.mkdir();path.write_text(json.dumps(value));before=path.read_bytes()
    with pytest.raises(ValueError):service()(tmp_path,tmp_path,ids[0],request_id,proposer=lambda rows:[])
    assert path.read_bytes()==before
