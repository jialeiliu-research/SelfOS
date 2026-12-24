"""Contained atomic task records; canonical knowledge remains independent."""
import json
import errno
import os
import re
from pathlib import Path
from contextlib import contextmanager
from contextvars import ContextVar

from selfos.storage.files import _atomic_write
from selfos.tasks.domain import validate_task
from selfos.tasks.filesystem import Directory

_ACTIVE = ContextVar('controlled_task_directory', default=None)


@contextmanager
def _directory(vault, task_id, *, create=False):
    if not isinstance(task_id, str) or not re.fullmatch('[a-f0-9]{32}', task_id):
        raise ValueError('task_invalid_id')
    key = (str(Path(vault).resolve()), task_id)
    active = _ACTIVE.get()
    if active and active[0] == key:
        active[1].check()
        yield active[1]
        return
    try:
        directory = Directory(vault, task_id, create=create)
    except FileNotFoundError as error:
        raise ValueError('task_not_found') from error
    except OSError as error:
        if error.errno in (errno.ELOOP, errno.ENOTDIR):
            raise ValueError('task_path_escape') from error
        raise
    token = _ACTIVE.set((key, directory))
    try:
        yield directory
    finally:
        _ACTIVE.reset(token)
        directory.close()


def _name(name):
    if name not in ('task.json', 'brief.md', 'stop', '.knowledge.lock'):
        raise ValueError('task_invalid_path')
    return name


def read_bytes(vault, task_id, name, maximum):
    with _directory(vault, task_id) as directory:
        return directory.read(_name(name), maximum)


def exists(vault, task_id, name):
    with _directory(vault, task_id) as directory:
        return directory.exists(_name(name))


def remove(vault, task_id, name):
    with _directory(vault, task_id) as directory:
        directory.remove(_name(name))


def remove_unchanged(vault, task_id, expected):
    with _directory(vault, task_id) as directory:
        directory.remove_unchanged(expected)


def publish_artifact(vault, task_id, content):
    with _directory(vault, task_id) as directory:
        directory.publish(content)


def write_stop(vault, task_id):
    with _directory(vault, task_id) as directory:
        directory.atomic('stop', b'1')


def path(vault, task_id, name='task.json'):
    if not isinstance(task_id, str) or not re.fullmatch('[a-f0-9]{32}', task_id):
        raise ValueError('task_invalid_id')
    if name not in ('task.json', 'brief.md', 'stop', '.knowledge.lock'):
        raise ValueError('task_invalid_path')
    vault = Path(vault).resolve()
    root = vault / '.knowledge_tasks'
    folder = root / task_id
    target = folder / name
    if (root.is_symlink() or folder.is_symlink() or target.is_symlink()
            or not target.resolve().is_relative_to(folder)
            or not folder.resolve().is_relative_to(vault)):
        raise ValueError('task_path_escape')
    return target


def load(vault, task_id):
    try:
        content = read_bytes(vault, task_id, 'task.json', 256 * 1024)
    except FileNotFoundError as error:
        raise ValueError('task_not_found') from error
    return validate_task(json.loads(content), task_id)


def save(vault, task):
    validate_task(task, task['id'])
    encoded = json.dumps(task, ensure_ascii=False, sort_keys=True).encode('utf-8')
    if len(encoded) > 256 * 1024:
        raise ValueError('task_too_large')
    with _directory(vault, task['id']) as directory:
        if os.name == 'nt':
            # The complete directory chain remains pinned through this call.
            _atomic_write(directory.path / 'task.json', encoded)
        else:
            directory.atomic('task.json', encoded)


@contextmanager
def locked(vault, task_id):
    from selfos.storage.files import _pid_alive
    with _directory(vault, task_id, create=True) as directory:
        try:
            directory.exclusive('.knowledge.lock', str(os.getpid()).encode())
        except FileExistsError:
            owner = directory.read('.knowledge.lock', 32).decode().strip()
            if not owner.isdigit() or _pid_alive(int(owner)):
                raise ValueError('task_busy')
            directory.remove('.knowledge.lock')
            try:
                directory.exclusive('.knowledge.lock', str(os.getpid()).encode())
            except FileExistsError as error:
                raise ValueError('task_busy') from error
        try:
            yield
        finally:
            directory.remove('.knowledge.lock')


def list_records(vault):
    root = Path(vault).resolve() / '.knowledge_tasks'
    if root.is_symlink() or not root.resolve().is_relative_to(Path(vault).resolve()):
        raise ValueError('task_path_escape')
    if not root.exists():
        return []
    tasks = [load(vault, folder.name) for folder in root.iterdir()
             if re.fullmatch('[a-f0-9]{32}', folder.name) and (folder / 'task.json').exists()]
    return sorted(tasks, key=lambda task: (task['updated_at'], task['id']), reverse=True)[:100]


def running(vault, task_id):
    from selfos.storage.files import _pid_alive
    try:
        owner = read_bytes(vault, task_id, '.knowledge.lock', 32).decode().strip()
        return owner.isdigit() and _pid_alive(int(owner))
    except (OSError, ValueError):
        return False
