import json
import pytest
from tests.test_deepseek_directory import fixture,scan
from tests.test_deepseek_logs import payload,user
from tests.test_opencode_pipeline import summary
from tests.test_knowledge_service import refine
from selfos.sources.selection import save_sources


def setup(tmp_path):
    root,path,selection=fixture(tmp_path,1)
    vault=tmp_path/'vault';vault.mkdir();save_sources(vault,selection)
    return root,path,selection,vault


def test_one_click_organizes_only_explicit_native_selection(tmp_path,monkeypatch):
    from selfos.app import knowledge
    root,path,selection,vault=setup(tmp_path)
    monkeypatch.setattr(knowledge,'extract_conversations',lambda *a,**kw:[])
    result=knowledge.run_knowledge(vault,summarize=summary,refine=refine)
    assert result['installed'],result
    state=json.loads((vault/'.knowledge_pipeline.json').read_text(encoding='utf-8'))
    assert state['sources']
    assert all(s['source']=='deepseek' and s['source_locators'] for s in state['sources'].values())


def test_selected_preview_and_undo_preserve_exact_native_parts(tmp_path,monkeypatch):
    from selfos.app.harness_imports import prepare_native,organize_native
    from selfos.app.knowledge import restore_last
    from selfos.app import knowledge
    root,path,selection,vault=setup(tmp_path)
    monkeypatch.setattr(knowledge,'extract_conversations',lambda *a,**kw:pytest.fail('No unselected scan'))
    preview=prepare_native(vault,selection['entries'][0])
    assert preview['sessions']
    result=organize_native(vault,preview['id'],summarize=summary,refine=refine)
    assert result['installed'],result
    assert not prepare_native(vault,selection['entries'][0])['sessions']
    restore_last(vault,result['operation_id'])
    again=prepare_native(vault,selection['entries'][0])
    assert again['sessions']==preview['sessions']


def test_changed_original_during_synthesis_cannot_publish(tmp_path):
    from selfos.app.knowledge import run_knowledge
    root,path,selection,vault=setup(tmp_path)
    def changing(session):
        result=summary(session)
        changed=user();changed['data']['content'][0]['text']='A different durable preference.'
        path.write_bytes(payload([changed]))
        return result
    result=run_knowledge(vault,selected_messages=scan(root,selection)['messages'],summarize=changing,refine=refine)
    assert not result['installed'] and result['status']=='failed',result
    assert not (vault/'.knowledge_pipeline.json').exists()


def test_schedule_can_process_selected_native_root_with_default_disabled(tmp_path):
    from selfos.app.schedule_sources import ScheduleSources,execute_preview
    from selfos.knowledge.schedule_policy import default_config
    root,path,selection,vault=setup(tmp_path)
    config={**default_config(),'enabled':True,'entries':selection['entries'],'max_requests':2}
    from selfos.storage.schedule import save_schedule
    save_schedule(vault,config,dict(version=1,next_run=3600,last_result=None))
    with ScheduleSources(vault) as sources:
        assert sources.prepare(default_config())['status']=='disabled'
        work=sources.prepare(config)
        assert work['status']=='ready',work
        result=execute_preview(vault,work['id'],summarize=summary,refine=refine)
        assert result['installed'],result
        assert sources.prepare(config)['status']=='empty'


def test_mixed_native_adapters_share_existing_organizer(tmp_path,monkeypatch):
    from tests.test_opencode_database import create_database
    from selfos.app import knowledge
    root,path,selection,vault=setup(tmp_path)
    (tmp_path/'opencode').mkdir()
    db,db_selection,_=create_database(tmp_path/'opencode',count=1)
    selection['entries'].extend(db_selection['entries'])
    save_sources(vault,selection)
    monkeypatch.setattr(knowledge,'extract_conversations',lambda *a,**kw:[])
    result=knowledge.run_knowledge(vault,summarize=summary,refine=refine)
    assert result['installed'],result
    state=json.loads((vault/'.knowledge_pipeline.json').read_text(encoding='utf-8'))
    assert {s['source'] for s in state['sources'].values()}=={'deepseek','opencode'}


def test_new_unsupported_generation_during_model_call_cannot_publish(tmp_path):
    from selfos.app.knowledge import run_knowledge
    root,path,selection,vault=setup(tmp_path)
    def changing(session):
        result=summary(session)
        path.with_name('session.v5.jsonl').write_bytes(b'unsupported latest generation')
        return result
    result=run_knowledge(vault,selected_messages=scan(root,selection)['messages'],summarize=changing,refine=refine)
    assert not result['installed'] and result['status']=='failed',result
    assert not (vault/'.knowledge_pipeline.json').exists()
