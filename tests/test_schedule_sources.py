"""Scheduled previews select only bounded eligible work and retain failed parts."""
import json

import pytest

from tests.test_knowledge_service import source, summarize, refine
from selfos.sources.selection import save_sources, source_entries
from selfos.storage.schedule import save_schedule


def setup(tmp_path):
    root, path = source(tmp_path)
    vault = tmp_path/'vault'
    selected = save_sources(vault, dict(roots=[str(root)], exclusions=[]))
    config = dict(version=1, enabled=True, entries=source_entries(selected), interval_minutes=60, max_requests=2)
    save_schedule(vault, config, dict(version=1, next_run=3600, last_result=None))
    return vault, root, path, config


def test_completed_parts_are_reused_and_discovery_reaches_third_file(tmp_path):
    from selfos.app.schedule_sources import ScheduleSources, execute_preview
    vault, root, path, config = setup(tmp_path)
    original = path.read_text(encoding='utf-8')
    for index in range(2):
        (root/(str(index)+'.jsonl')).write_text(original.replace('original', 'extra-'+str(index)).replace('reliable import', 'reliable import '+str(index)), encoding='utf-8')
    with ScheduleSources(vault) as sources:
        seen=set()
        for _ in range(8):
            work=sources.prepare(config)
            assert len(work.get('sessions',[]))<=2 and len(work.get('source_files',[]))<=2
            if work['status']=='ready':
                seen.update(s['session_id'] for s in work['sessions'])
                result=execute_preview(vault,work['id'],summarize=summarize,refine=refine)
                assert result['status']=='completed',result
    assert seen=={'original','extra-0','extra-1'}


def test_stopped_parts_remain_pending_after_sources_object_restarts(tmp_path):
    from selfos.app.schedule_sources import ScheduleSources, execute_preview
    vault, root, path, config = setup(tmp_path)
    with ScheduleSources(vault) as sources:
        work=sources.prepare(config)
        assert work['status']=='ready'
        result=execute_preview(vault,work['id'],cancel=lambda:True,summarize=summarize,refine=refine)
        assert not result['installed']
    with ScheduleSources(vault) as sources:
        retry=sources.prepare(config)
    assert retry['sessions']==work['sessions']


def test_changed_source_between_preview_and_start_cannot_call_model(tmp_path):
    from selfos.app.schedule_sources import ScheduleSources, execute_preview
    vault, root, path, config = setup(tmp_path)
    with ScheduleSources(vault) as sources:work=sources.prepare(config)
    path.write_text(path.read_text(encoding='utf-8')+'\n{}',encoding='utf-8')
    with pytest.raises(ValueError,match='changed'):
        execute_preview(vault,work['id'],summarize=lambda _:pytest.fail('stale model call'))
    assert not (vault/'.knowledge_pipeline.json').exists()


def test_privacy_change_after_preview_never_calls_model(tmp_path):
    from selfos.app.schedule_sources import ScheduleSources, execute_preview
    vault, root, path, config = setup(tmp_path)
    with ScheduleSources(vault) as sources:work=sources.prepare(config)
    save_sources(vault,dict(roots=[str(root)],exclusions=[str(path)]))
    with pytest.raises(ValueError,match='changed'):
        execute_preview(vault,work['id'],summarize=lambda _:pytest.fail('excluded model call'))


def test_default_disabled_prepare_has_no_source_reads(tmp_path,monkeypatch):
    from selfos.app.schedule_sources import ScheduleSources
    from selfos.knowledge.schedule_policy import default_config
    monkeypatch.setattr('selfos.app.schedule_sources.load_sources',lambda _:pytest.fail('source discovery'))
    with ScheduleSources(tmp_path) as sources:
        assert sources.prepare(default_config())['status']=='disabled'


def test_unsafe_schedule_preview_identifier_is_rejected(tmp_path):
    from selfos.app.schedule_sources import execute_preview
    with pytest.raises(ValueError):execute_preview(tmp_path,'../foreign',summarize=lambda _:pytest.fail('model'))


def test_unchanged_manual_import_is_not_summarized_again_by_schedule(tmp_path):
    from selfos.app.schedule_sources import ScheduleSources
    from selfos.app.knowledge import run_knowledge
    vault, root, path, config=setup(tmp_path)
    assert run_knowledge(vault,roots=[root],summarize=summarize,refine=refine)['installed']
    with ScheduleSources(vault) as sources:
        work=sources.prepare(config)
    assert work['status']!='ready' and not work['sessions']


def test_source_change_during_generation_prevents_publication(tmp_path):
    from selfos.app.schedule_sources import ScheduleSources,execute_preview
    vault, root, path, config=setup(tmp_path)
    with ScheduleSources(vault) as sources:work=sources.prepare(config)
    def changing_summary(item):
        path.write_text(path.read_text(encoding='utf-8')+'\n{}',encoding='utf-8')
        return summarize(item)
    result=execute_preview(vault,work['id'],summarize=changing_summary,refine=refine)
    assert not result['installed'] and result['status']=='failed'
    assert not (vault/'.knowledge_pipeline.json').exists()


def test_multipart_file_advances_past_the_first_two_saved_parts(tmp_path):
    from selfos.app.schedule_sources import ScheduleSources,execute_preview
    vault,root,path,config=setup(tmp_path)
    rows=[{'type':'session_meta','payload':{'id':'original','cwd':'C:/projects/alpha'}}]
    for index in range(80):
        rows.append({'type':'response_item','timestamp':'2026-11-10T08:'+str(index//60).zfill(2)+':'+str(index%60).zfill(2)+'Z',
            'payload':{'type':'message','role':'user','content':[{'type':'input_text','text':'I prefer Chinese. Project decision '+str(index)+': '+('Keep source-backed knowledge and preserve recoverable project decisions. '*12)}]}})
    path.write_text('\n'.join(json.dumps(row) for row in rows),encoding='utf-8')
    seen=[]
    with ScheduleSources(vault) as sources:
        for _ in range(8):
            work=sources.prepare(config)
            if work['status']=='ready':
                seen.extend(part['part'] for part in work['sessions'])
                assert execute_preview(vault,work['id'],summarize=summarize,refine=refine)['status']=='completed'
    assert len(seen)>2 and seen==list(range(len(seen)))


def test_native_schedule_reuses_the_existing_opencode_receipts(tmp_path):
    from selfos.app.schedule_sources import ScheduleSources,execute_preview
    from tests.test_opencode_database import create_database
    path,selection,_=create_database(tmp_path,count=1)
    vault=tmp_path/'vault'; selected=save_sources(vault,selection)
    config=dict(version=1,enabled=True,entries=source_entries(selected),interval_minutes=60,max_requests=2)
    save_schedule(vault,config,dict(version=1,next_run=3600,last_result=None))
    def no_facts(item):return dict(project=None,lessons=[],personal_facts=[],preferences=[],history=[])
    with ScheduleSources(vault) as sources:
        work=sources.prepare(config)
        assert work['kind']=='native' and len(work['sessions'])<=2
        result=execute_preview(vault,work['id'],summarize=no_facts,refine=refine)
        assert result['status']=='completed',result
        assert sources.prepare(config)['status']!='ready'


def test_pending_file_that_becomes_oversize_does_not_starve_other_sources(tmp_path):
    from selfos.app.schedule_sources import ScheduleSources
    vault,root,path,config=setup(tmp_path)
    with ScheduleSources(vault) as sources:
        first=sources.prepare(config)
        assert first['status']=='ready'
        original=path.read_text(encoding='utf-8')
        path.write_bytes(b'x'*(8*1024*1024+1))
        (root/'later.jsonl').write_text(original.replace('original','later'),encoding='utf-8')
        found=False
        for _ in range(8):
            work=sources.prepare(config)
            if any(part['session_id']=='later' for part in work['sessions']):found=True;break
        assert found


def test_copied_conversation_files_do_not_duplicate_scheduled_model_work(tmp_path):
    from selfos.app.schedule_sources import ScheduleSources,execute_preview
    vault,root,path,config=setup(tmp_path)
    (root/'copy.jsonl').write_bytes(path.read_bytes())
    calls=[]
    def counted(item):calls.append(item['session_id']);return summarize(item)
    with ScheduleSources(vault) as sources:
        for _ in range(5):
            work=sources.prepare(config)
            if work['status']=='ready':
                assert execute_preview(vault,work['id'],summarize=counted,refine=refine)['status']=='completed'
    assert calls==['original']


@pytest.mark.parametrize('field,value', [('version',True),('warnings',None),('warnings',[{'code':12}])])
def test_malformed_preview_metadata_is_rejected_before_model_work(tmp_path,field,value):
    from selfos.app.schedule_sources import ScheduleSources,execute_preview
    from selfos.storage.schedule import write_auxiliary
    vault,root,path,config=setup(tmp_path)
    with ScheduleSources(vault) as sources:work=sources.prepare(config)
    work[field]=value
    write_auxiliary(vault,'previews/'+work['id']+'.json',work,limit=2*1024*1024)
    with pytest.raises(ValueError,match='Invalid scheduled preview'):
        execute_preview(vault,work['id'],summarize=lambda _:pytest.fail('malformed preview reached model'))


def test_duplicate_preview_sessions_are_rejected_before_model_work(tmp_path):
    from selfos.app.schedule_sources import ScheduleSources,execute_preview
    from selfos.storage.schedule import write_auxiliary
    vault,root,path,config=setup(tmp_path)
    with ScheduleSources(vault) as sources:work=sources.prepare(config)
    work['sessions']*=2
    write_auxiliary(vault,'previews/'+work['id']+'.json',work,limit=2*1024*1024)
    with pytest.raises(ValueError,match='Invalid scheduled preview'):
        execute_preview(vault,work['id'],summarize=lambda _:pytest.fail('duplicate preview reached model'))


def test_schedule_selection_change_at_publication_boundary_aborts_install(tmp_path,monkeypatch):
    from selfos.app.schedule_sources import ScheduleSources,execute_preview
    from selfos.app import knowledge
    vault,root,path,config=setup(tmp_path)
    with ScheduleSources(vault) as sources:work=sources.prepare(config)
    original=knowledge.install_rebuilt
    def change_then_install(*args,**kwargs):
        changed={**config,'entries':[],'enabled':False}
        save_schedule(vault,changed,dict(version=1,next_run=None,last_result=None))
        return original(*args,**kwargs)
    monkeypatch.setattr(knowledge,'install_rebuilt',change_then_install)
    result=execute_preview(vault,work['id'],summarize=summarize,refine=refine)
    assert result['status']=='failed' and not result['installed'],result
    assert not (vault/'.knowledge_pipeline.json').exists()


def test_boolean_discovery_version_is_rejected(tmp_path):
    from selfos.app.schedule_sources import ScheduleSources
    from selfos.storage.schedule import read_auxiliary,write_auxiliary
    vault,root,path,config=setup(tmp_path)
    with ScheduleSources(vault) as sources:sources.prepare(config)
    state=read_auxiliary(vault,'discovery.json');state['version']=True
    write_auxiliary(vault,'discovery.json',state)
    with ScheduleSources(vault) as sources:
        with pytest.raises(ValueError,match='Invalid scheduled discovery state'):sources.prepare(config)


def test_unsaved_first_files_do_not_starve_later_healthy_files(tmp_path):
    from selfos.app.schedule_sources import ScheduleSources
    vault,root,path,config=setup(tmp_path)
    original=path.read_text(encoding='utf-8')
    for index in range(3):
        (root/(str(index)+'.jsonl')).write_text(original.replace('original','extra-'+str(index)),encoding='utf-8')
    seen=set()
    with ScheduleSources(vault) as sources:
        for _ in range(6):
            work=sources.prepare(config)
            seen.update(part['session_id'] for part in work['sessions'])
    assert seen=={'original','extra-0','extra-1','extra-2'}


def test_unsaved_multipart_source_rotates_beyond_the_first_two_parts(tmp_path):
    from selfos.app.schedule_sources import ScheduleSources
    vault,root,path,config=setup(tmp_path)
    rows=[{'type':'session_meta','payload':{'id':'original','cwd':'C:/projects/alpha'}}]
    for index in range(80):
        rows.append({'type':'response_item','payload':{'type':'message','role':'user','content':[{'type':'input_text','text':'Project decision '+str(index)+': '+('Keep sourced knowledge and recoverable project decisions. '*20)}]}})
    path.write_text('\n'.join(json.dumps(row) for row in rows),encoding='utf-8')
    seen=set();expected=set()
    for _ in range(12):
        with ScheduleSources(vault) as sources:
            work=sources.prepare(config)
        seen.update(part['part'] for part in work['sessions'])
    from selfos.sources.conversations import extract_conversations
    from selfos.sources.compaction import prepare_sessions
    from selfos.storage.settings import load_settings
    from selfos.knowledge.settings import limits
    expected={part['part'] for part in prepare_sessions(extract_conversations([path]),max_chars=limits(load_settings(vault))['session_chars'])}
    assert len(expected)>2 and seen==expected
