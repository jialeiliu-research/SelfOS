"""Whole-feature review regressions, exclusively synthetic original logs."""
import copy
import json
import shutil
from pathlib import Path
import pytest
import zstandard as zstd
from tests.test_deepseek_directory import fixture,scan
from tests.test_deepseek_logs import payload,user,header
from selfos.sources.selection import save_sources
from selfos.sources.documents import source_metadata


def test_normal_compressed_frame_over_64k_is_readable(tmp_path):
    from selfos.sources.deepseek_logs import read_log
    event=user();event['data']['content'][0]['text']='I prefer clear code reviews. '*4000
    raw=payload([event]);assert len(raw)>65536
    path=tmp_path/'session.v4.jsonl.zstd'
    path.write_bytes(zstd.ZstdCompressor(write_checksum=True).compress(raw))
    assert read_log(path)['events'][0]['data']['content'][0]['text']==event['data']['content'][0]['text']


def test_duplicate_session_copies_merge_locators_and_resume_without_repeats(tmp_path):
    root,path,selection=fixture(tmp_path,3)
    shutil.copytree(path.parent,path.parent.with_name('copied-session'))
    cursor=None;messages=[]
    for _ in range(15):
        page=scan(root,selection,cursor=cursor,limits={'messages':1})
        messages.extend(page['messages']);cursor=page['cursor']
        if page['status']=='complete':break
        assert page['status']=='partial',page
    assert page['status']=='complete'
    assert len(messages)==len({m['id'] for m in messages})==3
    assert all(len(m['source_locators'])==2 for m in messages)
    vault=tmp_path/'vault';save_sources(vault,selection)
    from selfos.app.harness_previews import prepare_native
    preview=prepare_native(vault,selection['entries'][0])
    assert len({m['id'] for s in preview['sessions'] for m in s['messages']})==3


def test_discovery_cache_loss_restarts_metadata_without_losing_messages(tmp_path):
    from selfos.sources import deepseek_catalog as catalog
    root,path,selection=fixture(tmp_path,3)
    for index in range(2100):(path.parent.parent/('ignored-'+str(index))).touch()
    first=scan(root,selection)
    assert first['status']=='partial' and not first['messages']
    token=first['cursor']['discovery'];assert token
    with catalog._lock:
        catalog._builders.pop(token).close()
    second=scan(root,selection,cursor=first['cursor'])
    assert second['status']=='partial' and not second['messages']
    third=scan(root,selection,cursor=second['cursor'])
    assert third['status']=='complete' and len(third['messages'])==3


def test_completed_catalog_pages_do_not_reenumerate_directory(tmp_path,monkeypatch):
    from selfos.sources import deepseek_catalog as catalog
    root,path,selection=fixture(tmp_path,3)
    first=scan(root,selection,limits={'messages':1})
    def forbidden(*args,**kwargs):raise AssertionError('completed catalog enumerated again')
    monkeypatch.setattr(catalog.os,'scandir',forbidden)
    second=scan(root,selection,cursor=first['cursor'],limits={'messages':1})
    assert second['status']=='partial' and len(second['messages'])==1


def test_new_generation_after_catalog_snapshot_invalidates_resume(tmp_path):
    root,path,selection=fixture(tmp_path,3)
    first=scan(root,selection,limits={'messages':1})
    path.with_name('session.v5.jsonl').write_bytes(b'unsupported')
    result=scan(root,selection,cursor=first['cursor'])
    assert result['status']=='source_changed' and not result['messages']


def test_source_identity_is_independent_of_local_git_metadata(tmp_path):
    from selfos.sources.deepseek_records import normalize_log
    from selfos.sources.compaction import canonical_project
    cwd=tmp_path/'workspace'/'nested';cwd.mkdir(parents=True)
    head=header();head['cwd']=str(cwd)
    before=normalize_log(head,[user()])[0]
    (cwd.parent/'.git').mkdir()
    if hasattr(canonical_project,'cache_clear'):canonical_project.cache_clear()
    after=normalize_log(head,[user()])[0]
    assert before['id']==after['id'] and before['project_id']==after['project_id']


def test_native_identity_never_reads_git_or_commondir(tmp_path,monkeypatch):
    from selfos.sources.deepseek_records import normalize_log
    cwd=tmp_path/'workspace';cwd.mkdir()
    external=tmp_path/'external-git';external.mkdir()
    (external/'commondir').write_text('../private-project/.git',encoding='utf-8')
    (cwd/'.git').write_text('gitdir: '+str(external),encoding='utf-8')
    head=header();head['cwd']=str(cwd)
    original=Path.read_text
    def guarded(path,*a,**kw):
        assert path.name not in ('.git','commondir'), 'Identity must not inspect external Git files'
        return original(path,*a,**kw)
    monkeypatch.setattr(Path,'read_text',guarded)
    normalize_log(head,[user()])


@pytest.mark.parametrize('compressed',[False,True])
def test_project_exclusion_precedes_full_log_read(tmp_path,monkeypatch,compressed):
    from selfos.sources import deepseek_directory as directory
    root,path,selection=fixture(tmp_path,1)
    cwd=tmp_path/'excluded-project';cwd.mkdir()
    head=header();head['cwd']=str(cwd);raw=payload([user()],head)
    if compressed:
        path.unlink();path=path.with_suffix('.jsonl.zstd')
        path.write_bytes(zstd.ZstdCompressor(write_checksum=True).compress(raw))
    else:path.write_bytes(raw)
    selection['project_exclusions']=[str(cwd)]
    def unexpected(*a,**kw):pytest.fail('Excluded project must not invoke full body decoder')
    monkeypatch.setattr(directory,'read_log',unexpected)
    page=scan(root,selection)
    assert not page['messages']
    assert any(d['code']=='source_denied' for d in page['diagnostics'])


def test_clock_rollback_preserves_native_event_order_in_preview(tmp_path):
    from selfos.app.harness_previews import prepare_native
    root,path,selection=fixture(tmp_path,2)
    events=[user(),user(1)];events[1]['time']=events[0]['time']-1
    path.write_bytes(payload(events))
    vault=tmp_path/'vault';save_sources(vault,selection)
    preview=prepare_native(vault,selection['entries'][0])
    messages=[m for s in preview['sessions'] for m in s['messages']]
    assert [m['event_seq'] for m in messages]==[0,1]
    assert messages[1]['timestamp']<messages[0]['timestamp']


def test_retained_replay_batches_source_verification_and_honors_cancel(tmp_path,monkeypatch):
    from selfos.app.harness_previews import replay_native
    from selfos.sources import deepseek_directory as directory
    root,path,selection=fixture(tmp_path,3)
    messages=scan(root,selection)['messages']
    state={'sources':{m['id']:source_metadata(m) for m in messages}}
    reads=[];original=directory.read_log
    def counted(*a,**kw):reads.append(a[0]);return original(*a,**kw)
    monkeypatch.setattr(directory,'read_log',counted)
    assert len(replay_native(tmp_path/'vault',state,selection,[]))==3
    assert len(reads)==1
    reads.clear()
    with pytest.raises(ValueError,match='cancel'):
        replay_native(tmp_path/'vault',state,selection,[],cancel=lambda:True)
    assert not reads


def test_import_preparation_verifies_native_messages_as_batches(tmp_path,monkeypatch):
    from selfos.app.knowledge import run_knowledge
    from selfos.sources import adapters
    from tests.test_opencode_pipeline import summary
    from tests.test_knowledge_service import refine
    root,path,selection=fixture(tmp_path,3)
    vault=tmp_path/'vault';save_sources(vault,selection)
    messages=scan(root,selection)['messages'];calls=[];original=adapters.verified_inputs
    def counted(vault,sources,selection,**kw):
        sources=list(sources);calls.append(len(sources));return original(vault,sources,selection,**kw)
    monkeypatch.setattr(adapters,'verified_inputs',counted)
    result=run_knowledge(vault,selected_messages=messages,summarize=summary,refine=refine)
    assert result['installed'],result
    assert calls[:2]==[3,3],calls


def test_exponent_overflow_is_not_accepted_as_json_number(tmp_path):
    from selfos.sources.deepseek_logs import read_log
    event=user();event['data']['weight']=1.25
    path=tmp_path/'session.v4.jsonl';path.write_bytes(payload([event]).replace(b'1.25',b'1e999'))
    with pytest.raises(ValueError):read_log(path)


def test_large_directory_continues_bounded_discovery_without_manual_roots(tmp_path):
    root,path,selection=fixture(tmp_path,3)
    for index in range(2100):(path.parent.parent/('ignored-'+str(index))).touch()
    cursor=None;messages=[]
    for _ in range(15):
        page=scan(root,selection,cursor=cursor)
        assert page['status'] in ('partial','complete'),page
        messages.extend(page['messages']);cursor=page['cursor']
        if page['status']=='complete':break
    assert page['status']=='complete'
    assert len(messages)==len({m['id'] for m in messages})==3
