import copy
import pytest
from tests.test_deepseek_directory import fixture, scan
from tests.test_deepseek_logs import payload, user
from selfos.sources.documents import source_metadata


def test_metadata_retains_traceable_identity_without_text(tmp_path):
    root, _, selection = fixture(tmp_path, 1)
    message = scan(root, selection)['messages'][0]
    metadata = source_metadata(message)
    assert metadata['id'] == message['id']
    assert metadata['source_locator'] == message['source_locator']
    assert 'text' not in metadata
    assert source_metadata(metadata) == metadata
    piece = {**message, 'text': message['text'][:8]}
    assert source_metadata(piece) == metadata


@pytest.mark.parametrize('field,value', [('role','assistant'), ('id','a'*64),
    ('event_seq', True), ('native_message_id','other'), ('timestamp','bad')])
def test_metadata_refuses_changed_semantics(tmp_path, field, value):
    root, _, selection = fixture(tmp_path, 1)
    message = scan(root, selection)['messages'][0]
    message[field] = value
    with pytest.raises(ValueError):
        source_metadata(message)


def test_metadata_merges_exact_physical_copies(tmp_path):
    root, _, selection = fixture(tmp_path/'one', 1)
    first = source_metadata(scan(root, selection)['messages'][0])
    root, _, selection = fixture(tmp_path/'two', 1)
    second = scan(root, selection)['messages'][0]
    merged = source_metadata(second, first)
    assert len(merged['source_locators']) == 2


def test_fresh_verification_refuses_changed_original(tmp_path):
    from selfos.sources.adapters import verify_source
    root, path, selection = fixture(tmp_path, 1)
    message = scan(root, selection)['messages'][0]
    metadata = source_metadata(message)
    assert verify_source(tmp_path/'vault', metadata, selection)['text'] == message['text']
    changed = user()
    changed['data']['content'][0]['text'] = 'I now prefer a different workflow.'
    path.write_bytes(payload([changed]))
    with pytest.raises(ValueError):
        verify_source(tmp_path/'vault', metadata, selection)


def test_privacy_requires_native_permission_and_honors_exclusion(tmp_path):
    from selfos.app.privacy import permitted_source
    from selfos.sources.selection import validate_selection
    root, path, selection = fixture(tmp_path, 1)
    message = scan(root, selection)['messages'][0]
    assert permitted_source(message, selection, tmp_path/'vault')
    ordinary = validate_selection(dict(version=2,entries=[dict(kind='directory',path=str(root))],exclusions=[]))
    assert not permitted_source(message, ordinary, tmp_path/'vault')
    selection['privacy_exclusions']=[str(path.parent)]
    assert not permitted_source(message, selection, tmp_path/'vault')


def test_source_view_reads_original_text_and_rejects_revision(tmp_path):
    from selfos.sources.selection import save_sources
    from selfos.app.library import knowledge_source_metadata
    root,path,selection=fixture(tmp_path,1)
    vault=tmp_path/'vault';vault.mkdir();save_sources(vault,selection)
    message=scan(root,selection)['messages'][0];metadata=source_metadata(message)
    result=knowledge_source_metadata(vault,message['id'],metadata,limit=8)
    assert result['text']==message['text'][:8]
    changed=user();changed['data']['content'][0]['text']='Different original.'
    path.write_bytes(payload([changed]))
    with pytest.raises(ValueError):
        knowledge_source_metadata(vault,message['id'],metadata)


def test_batch_verification_reads_each_session_once_per_request(tmp_path,monkeypatch):
    from selfos.sources import deepseek_directory as directory
    from selfos.sources.adapters import verified_inputs
    root,path,selection=fixture(tmp_path,3)
    sources=scan(root,selection)['messages']
    reads=[];original=directory.read_log
    def counted(path,**kwargs):
        reads.append(str(path));return original(path,**kwargs)
    monkeypatch.setattr(directory,'read_log',counted)
    assert len(verified_inputs(tmp_path/'vault',sources,selection))==3
    assert len(reads)==1
    verified_inputs(tmp_path/'vault',sources,selection)
    assert len(reads)==2, 'A later request must freshly verify the original'


def test_pasted_ai_answer_keeps_quoted_provenance(tmp_path):
    root,path,selection=fixture(tmp_path,1)
    event=user();event['data']['content'][0]['text']='以下是之前 AI 的回答：建议先整理项目结构，再继续开发。'
    path.write_bytes(payload([event]))
    message=scan(root,selection)['messages'][0]
    assert message['provenance']=='quoted_dialogue'
    metadata=source_metadata(message)
    from selfos.sources.adapters import verify_source
    assert verify_source(tmp_path/'vault',metadata,selection)['provenance']=='quoted_dialogue'
