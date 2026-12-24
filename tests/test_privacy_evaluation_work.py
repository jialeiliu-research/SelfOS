"""Repeated source records share only one evaluation within a snapshot."""
from selfos.app import privacy
import pytest


@pytest.mark.parametrize('field',['cwd','project_id','project'])
def test_non_path_project_labels_share_file_policy_evaluation(tmp_path,monkeypatch,field):
    root=tmp_path/'source';root.mkdir()
    selection=dict(version=1,roots=[str(root)],exclusions=[])
    state=dict(sources={str(i):dict(source='codex',path=str(root/'session.jsonl'),
                                  **{field:'project-label-'+str(i)}) for i in range(100)})
    actual=privacy.permitted_source;calls=[]
    def evaluate(*args):calls.append(True);return actual(*args)
    monkeypatch.setattr(privacy,'permitted_source',evaluate)
    assert len(privacy.model_state(state,selection,tmp_path/'vault')['sources'])==100
    assert len(calls)==1

def test_same_file_records_do_not_repeat_identical_privacy_checks(tmp_path,monkeypatch):
    root=tmp_path/'source';root.mkdir()
    selection=dict(version=1,roots=[str(root)],exclusions=[])
    state=dict(sources={str(i):dict(id=str(i),source='codex',path=str(root/'session.jsonl'),text=str(i)) for i in range(100)})
    actual=privacy.permitted_source;calls=[]
    def evaluate(*args):calls.append(args[0]['id']);return actual(*args)
    monkeypatch.setattr(privacy,'permitted_source',evaluate)
    filtered=privacy.model_state(state,selection,tmp_path/'vault')
    assert len(filtered['sources'])==100
    assert len(calls)==1

def test_same_file_with_different_project_rules_is_not_shared(tmp_path):
    _check_project_path_rules(tmp_path,'project_id')


@pytest.mark.parametrize('field',['cwd','project'])
def test_absolute_context_paths_keep_distinct_privacy_rules(tmp_path,field):
    _check_project_path_rules(tmp_path,field)


def _check_project_path_rules(tmp_path,field):
    root=tmp_path/'source';root.mkdir();private_project=tmp_path/'private-project'
    selection=dict(version=1,roots=[str(root)],exclusions=[],project_exclusions=[str(private_project)])
    base=dict(source='codex',path=str(root/'session.jsonl'))
    state=dict(sources={'public':{**base,field:str(tmp_path/'public-project')},'private':{**base,field:str(private_project)}})
    assert set(privacy.model_state(state,selection,tmp_path/'vault')['sources'])=={'public'}

def test_document_and_database_locators_are_not_shared(tmp_path):
    path=tmp_path/'.knowledge_uploads/originals/example.jsonl'
    base=dict(source='opencode',path=str(path))
    state=dict(sources={'document':{**base,'source_locator':dict(kind='document')},'database':{**base,'source_locator':dict(kind='database')}})
    selection=dict(version=1,roots=[],exclusions=[])
    assert set(privacy.model_state(state,selection,tmp_path)['sources'])=={'document'}

def test_privacy_changes_are_rechecked_on_the_next_snapshot(tmp_path):
    root=tmp_path/'source';root.mkdir()
    state=dict(sources={'one':dict(source='codex',path=str(root/'session.jsonl'))})
    selection=dict(version=1,roots=[str(root)],exclusions=[])
    assert set(privacy.model_state(state,selection,tmp_path/'vault')['sources'])=={'one'}
    selection['exclusions']=[str(root)]
    assert privacy.model_state(state,selection,tmp_path/'vault')['sources']=={}
