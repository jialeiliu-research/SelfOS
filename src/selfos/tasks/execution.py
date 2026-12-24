"""One fixed local tool, explicit permission and recoverable artifact receipts."""
import hashlib
import time
from pathlib import Path

from selfos.app.knowledge_qa import _snapshot
from selfos.sources.selection import policy_lock
from selfos.storage.files import _locked
from selfos.tasks import store
from selfos.tasks.domain import event
from selfos.tasks.preparation import checkpoint, prepare_task, visible_task, validate_evidence


def knowledge_guard(vault, task):
    try:
        state, rows, policy, current = _snapshot(vault)
    except (ValueError, OSError, TypeError, KeyError) as error:
        raise ValueError('task_knowledge_changed') from error
    if not task.get('seal') or current != task['seal']:
        raise ValueError('task_knowledge_changed')
    validate_evidence(state, rows, policy, task)
    if task.get('artifact_sha256') and hashlib.sha256(brief(task)).hexdigest() != task['artifact_sha256']:
        raise ValueError('task_corrupt')


def artifact_bytes(vault, task):
    try:
        content = store.read_bytes(vault, task['id'], 'brief.md', 128 * 1024)
    except (FileNotFoundError, ValueError) as error:
        if isinstance(error, ValueError) and str(error) == 'task_path_escape':
            raise
        raise ValueError('task_artifact_changed') from error
    if hashlib.sha256(content).hexdigest() != task.get('artifact_sha256'):
        raise ValueError('task_artifact_changed')
    return content


def brief(task):
    from selfos.web.i18n import translate
    tr = lambda key: translate('tasks.' + key, task['locale'])
    lines = ['# ' + tr('brief_title'), '', '## ' + tr('objective'), task['objective'], '',
             '## ' + tr('constraints'), task['constraints'], '',
             tr('evidence_boundary'), '', '## ' + tr('evidence')]
    for item in task['evidence']:
        row = item['record']
        lines += ['', '### ' + row['title'], tr('evidence_notice'), item['text'],
                  tr('references') + ': ' + ', '.join(source['id'] for source in item['sources']),
                  tr('revision') + ': ' + item['revision']]
    lines += ['', '## ' + tr('project_actions'), tr('proposed_plan')]
    for action in task['action_plan']:
        lines += ['- ' + action['text'], '  ' + tr('references') + ': ' + ', '.join(action['source_ids'])]
    lines += ['', '## ' + tr('plan'), tr('proposed_plan'),
              '1. ' + tr('review_evidence'), '2. ' + tr('save_brief'), '', tr('undo_boundary')]
    encoded = '\n'.join(lines).encode('utf-8')
    if len(encoded) > 128 * 1024:
        raise ValueError('task_too_large')
    return encoded


def publish_artifact(target, content):
    # The pathname is only a task identifier; actual I/O uses pinned storage.
    store.publish_artifact(target.parent.parent.parent, target.parent.name, content)


def complete(task, *, stopped=False):
    task.update(state='completed', error='', stop_after_effect=stopped)
    task['usage']['steps'] = 2
    task['plan'][1]['state'] = 'completed'
    event(task, 'save_brief', 'completed', 'stop_after_effect' if stopped else '')


def execute_task(vault, task_id, grant, cancel=lambda: False):
    if grant != ['save_brief']:
        raise ValueError('task_permission_required')
    with store.locked(vault, task_id):
        task = store.load(vault, task_id)
        target = store.path(vault, task_id, 'brief.md')
        if task['state'] == 'completed':
            knowledge_guard(vault, task); artifact_bytes(vault, task)
            return task
        if task['state'] != 'awaiting_permission':
            raise ValueError('task_invalid_state')
        if task['usage']['steps'] >= task['limits']['steps']:
            raise ValueError('task_step_limit')
        knowledge_guard(vault, task)
        started = time.monotonic()
        task.update(state='executing', operation='save_brief', grants=['save_brief'], error='')
        event(task, 'save_brief', 'running')
        store.save(vault, task)
        try:
            checkpoint(vault, task, started, cancel)
            content = brief(task)
            task['artifact_sha256'] = hashlib.sha256(content).hexdigest()
            # Persist intent before publishing the artifact. Retry can acknowledge it.
            store.save(vault, task)
            with _locked(Path(vault).resolve()), policy_lock(vault):
                knowledge_guard(vault, task)
                checkpoint(vault, task, started, cancel)
                if store.exists(vault, task_id, 'brief.md'):
                    artifact_bytes(vault, task)
                else:
                    publish_artifact(target, content)
            complete(task, stopped=cancel() or store.exists(vault, task_id, 'stop'))
        except (ValueError, OSError, RuntimeError) as error:
            # Publication can succeed before an interruption; report the effect.
            if store.exists(vault, task_id, 'brief.md') and task.get('artifact_sha256'):
                artifact_bytes(vault, task)
                complete(task, stopped=cancel() or store.exists(vault, task_id, 'stop'))
            else:
                code = str(error) if str(error) in ('task_stopped', 'task_deadline',
                    'task_knowledge_changed', 'task_too_large') else 'task_write_failed'
                task.update(state='stopped' if code == 'task_stopped' else 'failed',
                            error=code.removeprefix('task_'))
                event(task, 'save_brief', task['state'], task['error'])
        task['usage']['elapsed_ms'] += round((time.monotonic() - started) * 1000, 3)
        store.save(vault, task)
        return visible_task(vault, task)


def read_artifact(vault, task_id):
    with store.locked(vault, task_id):
        task = store.load(vault, task_id)
        if task['state'] != 'completed':
            raise ValueError('task_invalid_state')
        knowledge_guard(vault, task)
        content = artifact_bytes(vault, task)
        knowledge_guard(vault, task)
        return content


def stop_task(vault, task_id):
    task = store.load(vault, task_id)
    if task['state'] in ('completed', 'undone', 'failed', 'stopped'):
        return visible_task(vault, task)
    store.write_stop(vault, task_id)
    if store.running(vault, task_id):
        task['stop_requested'] = True
        return visible_task(vault, task)
    with store.locked(vault, task_id):
        task = store.load(vault, task_id)
        if task['state'] not in ('completed', 'undone'):
            task.update(state='stopped', error='stopped')
            event(task, 'stop', 'completed'); store.save(vault, task)
        return visible_task(vault, task)


def retry_task(vault, task_id):
    redo_undo = False
    with store.locked(vault, task_id):
        task = store.load(vault, task_id)
        if task['state'] not in ('stopped', 'failed', 'interrupted', 'executing', 'preparing', 'undoing'):
            raise ValueError('task_invalid_state')
        if task.get('operation') == 'undo':
            if not store.exists(vault, task_id, 'brief.md'):
                task.update(state='undone', error='')
                event(task, 'undo', 'completed', 'recovered'); store.save(vault, task)
                return visible_task(vault, task)
            artifact_bytes(vault, task)
            task.update(state='completed', error=''); store.save(vault, task)
            redo_undo = True
        elif store.exists(vault, task_id, 'brief.md'):
            knowledge_guard(vault, task); artifact_bytes(vault, task)
            complete(task); store.save(vault, task)
            return task
        if not redo_undo:
            store.remove(vault, task_id, 'stop')
            task.update(state='created', evidence=[], plan=[], action_plan=[], grants=[], error='')
            task.pop('seal', None)
            task.pop('artifact_sha256', None)
            task['usage']['steps'] = 0
            event(task, 'retry', 'completed'); store.save(vault, task)
    if redo_undo:
        return undo_task(vault, task_id)
    return prepare_task(vault, task_id)


def undo_task(vault, task_id):
    with store.locked(vault, task_id):
        task = store.load(vault, task_id)
        if task['state'] == 'undone':
            return visible_task(vault, task)
        if task['state'] != 'completed':
            raise ValueError('task_invalid_state')
        artifact_bytes(vault, task)
        task.update(state='undoing', operation='undo')
        event(task, 'undo', 'running'); store.save(vault, task)
        store.remove_unchanged(vault, task_id, task['artifact_sha256'])
        task.update(state='undone', error='')
        event(task, 'undo', 'completed'); store.save(vault, task)
        return visible_task(vault, task)
