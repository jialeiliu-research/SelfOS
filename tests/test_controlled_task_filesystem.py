"""Synthetic directory replacement attacks against task state writes."""
import os
import subprocess

import pytest


def redirect_directory(link, target):
    if os.name == 'nt':
        result = subprocess.run(['cmd', '/c', 'mklink', '/J', str(link), str(target)],
                                capture_output=True, check=False)
        if result.returncode:
            pytest.skip('Directory junction creation unavailable')
    else:
        link.symlink_to(target, target_is_directory=True)


def test_state_write_cannot_follow_directory_replacement_after_validation(tmp_path, monkeypatch):
    if os.name != 'nt':
        pytest.skip('Windows pathname pin regression; POSIX uses directory-relative I/O')
    from selfos.tasks import store
    from selfos.tasks.preparation import create_task
    vault = tmp_path / 'vault'
    task = create_task(vault, dict(request_id='e' * 32, objective='Synthetic filesystem boundary'))
    folder = vault / '.knowledge_tasks' / task['id']
    outside = tmp_path / 'outside'; outside.mkdir()
    sentinel = outside / 'task.json'; sentinel.write_bytes(b'Outside sentinel')
    original = store._atomic_write
    attempted = []

    def race(target, content):
        attempted.append(True)
        try:
            folder.rename(folder.with_name('retained-original'))
        except PermissionError:
            # A Windows handle denying delete pins the directory before writing.
            return original(target, content)
        redirect_directory(folder, outside)
        return original(target, content)

    monkeypatch.setattr(store, '_atomic_write', race)
    try:
        store.save(vault, task)
    except ValueError as error:
        assert str(error) == 'task_path_escape'
    assert attempted
    assert sentinel.read_bytes() == b'Outside sentinel'


def test_artifact_io_is_anchored_and_undo_preserves_recovery_copy(tmp_path):
    import hashlib
    from selfos.tasks import store
    from selfos.tasks.preparation import create_task
    task = create_task(tmp_path, dict(request_id='e' * 32, objective='Synthetic artifact boundary'))
    content = b'Synthetic unchanged artifact'
    store.publish_artifact(tmp_path, task['id'], content)
    assert store.read_bytes(tmp_path, task['id'], 'brief.md', 128000) == content
    store.remove_unchanged(tmp_path, task['id'], hashlib.sha256(content).hexdigest())
    assert not store.exists(tmp_path, task['id'], 'brief.md')


def test_artifact_publication_never_overwrites_existing_file(tmp_path):
    from selfos.tasks import store
    from selfos.tasks.preparation import create_task
    task = create_task(tmp_path, dict(request_id='e' * 32, objective='Synthetic artifact boundary'))
    store.publish_artifact(tmp_path, task['id'], b'First artifact')
    with pytest.raises(FileExistsError):
        store.publish_artifact(tmp_path, task['id'], b'Replacement artifact')
    assert store.read_bytes(tmp_path, task['id'], 'brief.md', 128000) == b'First artifact'


@pytest.mark.skipif(os.name == 'nt', reason='POSIX directory-relative I/O regression')
def test_posix_write_after_directory_swap_cannot_touch_outside_sentinel(tmp_path, monkeypatch):
    from selfos.tasks import store, filesystem
    from selfos.tasks.preparation import create_task
    vault = tmp_path / 'vault'
    task = create_task(vault, dict(request_id='e' * 32, objective='Synthetic path boundary'))
    folder = vault / '.knowledge_tasks' / task['id']
    outside = tmp_path / 'outside'; outside.mkdir()
    sentinel = outside / 'task.json'; sentinel.write_bytes(b'Outside sentinel')
    original = filesystem.Directory.atomic
    def race(directory, name, data):
        folder.rename(folder.with_name('retained-original'))
        redirect_directory(folder, outside)
        return original(directory, name, data)
    monkeypatch.setattr(filesystem.Directory, 'atomic', race)
    with pytest.raises(ValueError, match='task_path_escape'):
        store.save(vault, task)
    assert sentinel.read_bytes() == b'Outside sentinel'
