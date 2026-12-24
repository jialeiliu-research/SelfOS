import json
import pytest
from tests.test_deepseek_logs import header,payload,user
from selfos.sources.selection import validate_selection

def fixture(tmp_path,count=3):
    root=tmp_path/'logs';session=root/'project'/'session';session.mkdir(parents=True)
    path=session/'session.v4.jsonl';path.write_bytes(payload([user(i) for i in range(count)]))
    selection=validate_selection(dict(version=2,entries=[dict(kind='deepseek_directory',path=str(root))],exclusions=[]))
    return root,path,selection


@pytest.mark.parametrize('level',[1,2])
def test_explicit_project_or_session_roots_can_narrow_large_import(tmp_path,level):
    root,path,_=fixture(tmp_path,1)
    narrowed=path.parent if level==2 else path.parent.parent
    selection=validate_selection(dict(version=2,entries=[dict(kind='deepseek_directory',path=str(narrowed))],exclusions=[]))
    result=scan(narrowed,selection)
    assert result['status']=='complete' and len(result['messages'])==1
    from selfos.sources.deepseek_directory import resolve_directory
    assert resolve_directory(result['messages'][0]['source_locator'],selection)['id']==result['messages'][0]['id']


@pytest.mark.parametrize('field,value',[('path','relative/session.v4.jsonl'),
    ('path','C:/unrelated/session.v4.jsonl'),('session_path','relative'),
    ('path',None)])
def test_resolver_refuses_unbound_or_relative_locator_paths(tmp_path,field,value):
    from selfos.sources.deepseek_directory import resolve_directory
    root,_,selection=fixture(tmp_path,1)
    locator=dict(scan(root,selection)['messages'][0]['source_locator'])
    locator[field]=value
    with pytest.raises(ValueError):
        resolve_directory(locator,selection)

def scan(root,selection,**kwargs):
    from selfos.sources.deepseek_directory import scan_directory
    return scan_directory(root,selection,**kwargs)

def test_pages_resume_without_repeating_original_messages(tmp_path):
    root,_,selection=fixture(tmp_path)
    first=scan(root,selection,limits={'messages':1})
    assert first['status']=='partial' and len(first['messages'])==1
    second=scan(root,selection,cursor=first['cursor'],limits={'messages':1})
    third=scan(root,selection,cursor=second['cursor'],limits={'messages':1})
    assert third['status']=='complete'
    assert len({p['messages'][0]['id'] for p in (first,second,third)})==3

def test_locator_resolves_exact_original_from_current_generation(tmp_path):
    from selfos.sources.deepseek_directory import resolve_directory
    root,path,selection=fixture(tmp_path,1)
    message=scan(root,selection)['messages'][0]
    assert resolve_directory(message['source_locator'],selection)==message
    path.write_bytes(payload([user(),user(1)]))
    assert resolve_directory(message['source_locator'],selection)['id']==message['id']

def test_revised_original_is_not_traceable_as_old_source(tmp_path):
    from selfos.sources.deepseek_directory import resolve_directory
    root,path,selection=fixture(tmp_path,1);message=scan(root,selection)['messages'][0]
    changed=user();changed['data']['content'][0]['text']='A different preference.'
    path.write_bytes(payload([changed]))
    with pytest.raises(ValueError):resolve_directory(message['source_locator'],selection)

def test_changed_file_invalidates_cursor_without_exposing_input(tmp_path):
    root,path,selection=fixture(tmp_path)
    first=scan(root,selection,limits={'messages':1});path.write_bytes(payload([user(),user(1),user(2),user(3)]))
    result=scan(root,selection,cursor=first['cursor'])
    assert result['status']=='source_changed' and result['messages']==[]

def test_newest_unsupported_generation_never_falls_back(tmp_path):
    root,path,selection=fixture(tmp_path,1);path.with_name('session.v5.jsonl').write_bytes(b'unsupported')
    result=scan(root,selection)
    assert result['messages']==[] and any(d['code']=='unsupported_format' for d in result['diagnostics'])

def test_exclusion_blocks_scan_and_existing_locator(tmp_path):
    from selfos.sources.deepseek_directory import resolve_directory
    root,path,selection=fixture(tmp_path,1);message=scan(root,selection)['messages'][0]
    selection['privacy_exclusions']=[str(path.parent)]
    assert scan(root,selection)['messages']==[]
    with pytest.raises(ValueError):resolve_directory(message['source_locator'],selection)

def test_cancelled_scan_has_no_new_input(tmp_path):
    root,_,selection=fixture(tmp_path)
    result=scan(root,selection,cancel=lambda:True)
    assert result['status']=='stopped' and result['messages']==[]

def test_invalid_cursor_edits_are_rejected(tmp_path):
    root,_,selection=fixture(tmp_path)
    first=scan(root,selection,limits={'messages':1})
    for cursor in ({**first['cursor'],'message_after':True},{**first['cursor'],'root':str(tmp_path)},{**first['cursor'],'extra':1}):
        result=scan(root,selection,cursor=cursor)
        assert result['messages']==[] and result['status']=='invalid_source_request'

def test_plain_directory_permission_is_not_native_permission(tmp_path):
    root,_,_=fixture(tmp_path)
    selection=validate_selection(dict(version=1,roots=[str(root)],exclusions=[]))
    assert scan(root,selection)['status']=='source_denied'

def test_cancelled_unsaved_page_is_replayed_on_resume(tmp_path,monkeypatch):
    import selfos.sources.deepseek_directory as module
    from selfos.sources.documents import SourceUnavailable
    root,_,selection=fixture(tmp_path,1)
    other=root/'project'/'session-two';other.mkdir()
    (other/'session.v4.jsonl').write_bytes(payload([user()],{**header(),'id':'session-two'}))
    original=module._records;calls=0
    def interrupt(*args,**kwargs):
        nonlocal calls
        calls+=1
        if calls==2:raise SourceUnavailable('cancelled','Synthetic cancelled read')
        return original(*args,**kwargs)
    monkeypatch.setattr(module,'_records',interrupt)
    stopped=scan(root,selection)
    assert stopped['status']=='stopped' and stopped['messages']==[]
    monkeypatch.setattr(module,'_records',original)
    resumed=scan(root,selection,cursor=stopped['cursor'])
    assert resumed['status']=='complete' and len(resumed['messages'])==2

def test_source_change_during_partial_read_returns_no_input(tmp_path,monkeypatch):
    import selfos.sources.deepseek_directory as module
    root,path,selection=fixture(tmp_path)
    original=module._records
    def changed(*args,**kwargs):
        result=original(*args,**kwargs)
        path.write_bytes(payload([user(),user(1),user(2),user(3)]))
        return result
    monkeypatch.setattr(module,'_records',changed)
    result=scan(root,selection,limits={'messages':1})
    assert result['status']=='source_changed' and result['messages']==[]
