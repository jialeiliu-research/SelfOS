import hashlib
import json

import pytest

from tests.test_knowledge_qa_service import qa_vault
from tests.test_controlled_task_preparation import request


@pytest.fixture
def prepared(qa_vault):
    from selfos.tasks.preparation import create_task, prepare_task
    vault, root = qa_vault
    task = prepare_task(vault, create_task(vault, request())['id'])
    return vault, root, task['id']


def test_explicit_save_is_inspectable_idempotent_and_undoable(prepared, monkeypatch):
    from selfos.tasks.execution import execute_task, read_artifact, undo_task
    from selfos.tasks.preparation import get_task
    from selfos.tasks import execution
    vault, _, task_id = prepared
    canonical = (vault / '.knowledge_pipeline.json').read_bytes()
    publisher = execution.publish_artifact; writes = []
    def publish(*args):
        writes.append(args)
        return publisher(*args)
    monkeypatch.setattr(execution, 'publish_artifact', publish)
    result = execute_task(vault, task_id, ['save_brief'])
    assert result['state'] == 'completed'
    assert result['usage']['steps'] == 2
    assert result['action_plan'][0]['state'] == 'proposed'
    content = read_artifact(vault, task_id)
    assert b'Synthetic importer' in content and b'm1' in content
    assert execute_task(vault, task_id, ['save_brief'])['state'] == 'completed'
    assert len(writes) == 1
    assert any(event['tool'] == 'save_brief' and event['state'] == 'completed' for event in result['events'])
    assert undo_task(vault, task_id)['state'] == 'undone'
    assert get_task(vault, task_id)['state'] == 'undone'
    assert not (vault / '.knowledge_tasks' / task_id / 'brief.md').exists()
    assert (vault / '.knowledge_pipeline.json').read_bytes() == canonical


@pytest.mark.parametrize('grant', [[], ['shell'], ['save_brief', 'shell'], True, 'save_brief'])
def test_task_cannot_execute_without_exact_local_permission(prepared, grant):
    from selfos.tasks.execution import execute_task
    vault, _, task_id = prepared
    with pytest.raises(ValueError, match='permission'):
        execute_task(vault, task_id, grant)
    assert not (vault / '.knowledge_tasks' / task_id / 'brief.md').exists()


def test_removing_seal_from_stored_preparation_cannot_expose_evidence(prepared):
    from selfos.tasks.preparation import get_task
    vault, _, task_id = prepared
    target = vault / '.knowledge_tasks' / task_id / 'task.json'
    task = json.loads(target.read_text())
    task.pop('seal')
    target.write_text(json.dumps(task))
    with pytest.raises(ValueError, match='task_corrupt'):
        get_task(vault, task_id)


def test_undo_preserves_artifact_replaced_during_undo_intent(prepared, monkeypatch):
    from selfos.tasks.execution import execute_task, undo_task
    from selfos.tasks import store
    vault, _, task_id = prepared
    execute_task(vault, task_id, ['save_brief'])
    target = vault / '.knowledge_tasks' / task_id / 'brief.md'
    original = store.save
    def save(vault, task):
        original(vault, task)
        if task['state'] == 'undoing':
            target.write_bytes(b'Edited while undo was being journaled')
    monkeypatch.setattr(store, 'save', save)
    with pytest.raises(ValueError, match='task_artifact_changed'):
        undo_task(vault, task_id)
    assert target.read_bytes() == b'Edited while undo was being journaled'


def test_busy_canonical_storage_fails_without_artifact_and_can_retry(prepared):
    from selfos.storage.files import _locked
    from selfos.tasks.execution import execute_task, retry_task
    vault, _, task_id = prepared
    with _locked(vault):
        result = execute_task(vault, task_id, ['save_brief'])
    assert result['state'] == 'failed' and result['error'] == 'write_failed'
    assert not (vault / '.knowledge_tasks' / task_id / 'brief.md').exists()
    assert retry_task(vault, task_id)['state'] == 'awaiting_permission'


def test_stop_requires_explicit_retry_and_never_silently_resumes(prepared):
    from selfos.tasks.execution import stop_task, execute_task, retry_task
    vault, _, task_id = prepared
    assert stop_task(vault, task_id)['state'] == 'stopped'
    with pytest.raises(ValueError, match='state|stopped'):
        execute_task(vault, task_id, ['save_brief'])
    assert not (vault / '.knowledge_tasks' / task_id / 'brief.md').exists()
    assert retry_task(vault, task_id)['state'] == 'awaiting_permission'
    assert execute_task(vault, task_id, ['save_brief'])['state'] == 'completed'


def test_stale_or_excluded_evidence_cannot_be_saved_or_returned(prepared):
    from selfos.tasks.execution import execute_task, read_artifact
    from selfos.tasks.preparation import get_task
    from selfos.sources.selection import save_sources
    vault, root, task_id = prepared
    execute_task(vault, task_id, ['save_brief'])
    save_sources(vault, dict(roots=[str(root)], exclusions=[str(root)]))
    with pytest.raises(ValueError, match='knowledge_changed'):
        read_artifact(vault, task_id)
    with pytest.raises(ValueError, match='knowledge_changed'):
        execute_task(vault, task_id, ['save_brief'])
    visible = get_task(vault, task_id)
    assert visible['evidence'] == [] and visible['plan'] == []
    assert visible['error'] == 'knowledge_changed'


def test_manual_correction_after_preparation_requires_refresh(prepared):
    from selfos.tasks.execution import execute_task
    from selfos.app.corrections import correct_knowledge
    from selfos.app.library import list_knowledge
    vault, _, task_id = prepared
    selected = list_knowledge(vault, category='preferences')['items'][0]
    correct_knowledge(vault, dict(action='edit', ids=[selected['id']],
        patch=dict(text='Use corrected balanced explanations', value='balanced')))
    with pytest.raises(ValueError, match='knowledge_changed'):
        execute_task(vault, task_id, ['save_brief'])
    assert not (vault / '.knowledge_tasks' / task_id / 'brief.md').exists()


def test_edited_artifact_is_never_overwritten_or_removed(prepared):
    from selfos.tasks.execution import execute_task, undo_task, read_artifact
    vault, _, task_id = prepared
    execute_task(vault, task_id, ['save_brief'])
    path = vault / '.knowledge_tasks' / task_id / 'brief.md'
    path.write_bytes(b'Manually edited artifact')
    for operation in (lambda: execute_task(vault, task_id, ['save_brief']),
                      lambda: undo_task(vault, task_id), lambda: read_artifact(vault, task_id)):
        with pytest.raises(ValueError, match='artifact_changed'):
            operation()
    assert path.read_bytes() == b'Manually edited artifact'


def test_publication_failure_is_retryable_without_duplicate_effect(prepared, monkeypatch):
    from selfos.tasks.execution import execute_task, retry_task
    from selfos.tasks import execution
    vault, _, task_id = prepared
    publish = execution.publish_artifact
    def fail(*args):
        raise OSError('Synthetic path and credential must not appear in logs')
    monkeypatch.setattr(execution, 'publish_artifact', fail)
    result = execute_task(vault, task_id, ['save_brief'])
    assert result['state'] == 'failed' and result['error'] == 'write_failed'
    assert 'credential' not in json.dumps(result['events'])
    monkeypatch.setattr(execution, 'publish_artifact', publish)
    assert retry_task(vault, task_id)['state'] == 'awaiting_permission'
    assert execute_task(vault, task_id, ['save_brief'])['state'] == 'completed'


def test_interrupted_published_artifact_is_acknowledged_without_rewrite(prepared, monkeypatch):
    from selfos.tasks.execution import execute_task, retry_task
    from selfos.tasks.preparation import get_task
    from selfos.tasks import store, execution
    vault, _, task_id = prepared
    result = execute_task(vault, task_id, ['save_brief'])
    result['state'] = 'executing'; store.save(vault, result)
    assert get_task(vault, task_id)['state'] == 'interrupted'
    monkeypatch.setattr(execution, 'publish_artifact', lambda *args: pytest.fail('Recovery rewrote artifact'))
    assert retry_task(vault, task_id)['state'] == 'completed'


def test_cancellation_before_publication_and_racing_after_effect(prepared):
    from selfos.tasks.execution import execute_task, retry_task
    vault, _, task_id = prepared
    assert execute_task(vault, task_id, ['save_brief'], cancel=lambda: True)['state'] == 'stopped'
    assert not (vault / '.knowledge_tasks' / task_id / 'brief.md').exists()
    retry_task(vault, task_id)
    calls = []
    def cancel():
        calls.append(True)
        return len(calls) >= 3
    result = execute_task(vault, task_id, ['save_brief'], cancel=cancel)
    assert result['state'] == 'completed'
    assert result['stop_after_effect'] is True
    assert (vault / '.knowledge_tasks' / task_id / 'brief.md').exists()


def test_task_storage_rejects_symlink_escape(prepared, tmp_path):
    from selfos.tasks.execution import execute_task
    vault, _, task_id = prepared
    target = tmp_path / 'outside.md'; target.write_bytes(b'Outside content')
    try:
        (vault / '.knowledge_tasks' / task_id / 'brief.md').symlink_to(target)
    except OSError:
        pytest.skip('Symlink creation is unavailable')
    with pytest.raises(ValueError, match='path_escape'):
        execute_task(vault, task_id, ['save_brief'])
    assert target.read_bytes() == b'Outside content'


def test_tampered_prepared_evidence_is_not_saved_as_sourced_knowledge(prepared):
    from selfos.tasks.execution import execute_task
    from selfos.tasks import store
    vault, _, task_id = prepared
    task = store.load(vault, task_id)
    task['evidence'][0]['text'] = 'Unsupported invented knowledge'
    store.save(vault, task)
    with pytest.raises(ValueError, match='corrupt'):
        execute_task(vault, task_id, ['save_brief'])
    assert not (vault / '.knowledge_tasks' / task_id / 'brief.md').exists()


def test_tampered_artifact_hash_cannot_bypass_provenance_check(prepared):
    from selfos.tasks.execution import execute_task, read_artifact
    from selfos.tasks import store
    vault, _, task_id = prepared
    task = execute_task(vault, task_id, ['save_brief'])
    content = b'Forged brief with a forged receipt'
    (vault / '.knowledge_tasks' / task_id / 'brief.md').write_bytes(content)
    task['artifact_sha256'] = hashlib.sha256(content).hexdigest()
    store.save(vault, task)
    with pytest.raises(ValueError, match='corrupt'):
        read_artifact(vault, task_id)


def test_task_deadline_is_checked_before_effect(prepared, monkeypatch):
    from selfos.tasks.execution import execute_task
    from selfos.tasks import execution
    vault, _, task_id = prepared
    times = iter([0, 31, 32])
    monkeypatch.setattr(execution.time, 'monotonic', lambda: next(times))
    task = execute_task(vault, task_id, ['save_brief'])
    assert task['state'] == 'failed' and task['error'] == 'deadline'
    assert not (vault / '.knowledge_tasks' / task_id / 'brief.md').exists()


def test_concurrent_stop_and_execute_report_actual_effect(prepared, monkeypatch):
    import threading
    from concurrent.futures import ThreadPoolExecutor
    from selfos.tasks.execution import execute_task, stop_task
    from selfos.tasks import execution
    vault, _, task_id = prepared
    entered = threading.Event(); release = threading.Event()
    publish = execution.publish_artifact
    def delayed(target, content):
        entered.set()
        assert release.wait(5)
        publish(target, content)
    monkeypatch.setattr(execution, 'publish_artifact', delayed)
    with ThreadPoolExecutor(max_workers=1) as pool:
        running = pool.submit(execute_task, vault, task_id, ['save_brief'])
        try:
            assert entered.wait(5)
            with pytest.raises(ValueError, match='busy'):
                execute_task(vault, task_id, ['save_brief'])
            assert stop_task(vault, task_id)['stop_requested']
        finally:
            release.set()
        result = running.result()
    assert result['state'] == 'completed' and result['stop_after_effect']


def test_interrupted_undo_can_acknowledge_removed_artifact(prepared, monkeypatch):
    from selfos.tasks.execution import execute_task, undo_task, retry_task
    from selfos.tasks import store
    vault, _, task_id = prepared
    execute_task(vault, task_id, ['save_brief'])
    save = store.save
    def interrupt(vault, task):
        if task['state'] == 'undone':
            raise OSError('Synthetic interruption after deleting owned artifact')
        return save(vault, task)
    monkeypatch.setattr(store, 'save', interrupt)
    with pytest.raises(OSError):
        undo_task(vault, task_id)
    monkeypatch.setattr(store, 'save', save)
    assert retry_task(vault, task_id)['state'] == 'undone'
