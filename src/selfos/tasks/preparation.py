"""Read-only, scoped preparation with explicit evidence and no tool grants."""
import copy
import time

from selfos.app.knowledge_qa import _snapshot, _citation_revision
from selfos.knowledge.qa_retrieval import retrieve_records
from selfos.knowledge.identity import digest
from selfos.sources.text import redact
from selfos.tasks import store
from selfos.tasks.domain import LIMITS, identity, validate_request, event, now


def create_task(vault, body):
    inputs = validate_request(body)
    task_id = identity(body['request_id'])
    fingerprint = digest(inputs)
    with store.locked(vault, task_id):
        if store.exists(vault, task_id, 'task.json'):
            current = store.load(vault, task_id)
            if current['fingerprint'] != fingerprint:
                raise ValueError('task_request_conflict')
            return visible_task(vault, current)
        task = dict(version=1, id=task_id, fingerprint=fingerprint, **inputs,
                    state='created', grants=[], limits=copy.deepcopy(LIMITS),
                    usage=dict(steps=0, model_calls=0, model_tokens=0, elapsed_ms=0),
                    evidence=[], plan=[], action_plan=[], events=[], error='', created_at=now(), updated_at=now())
        event(task, 'create', 'completed')
        store.save(vault, task)
        return task


def get_task(vault, task_id):
    task = store.load(vault, task_id)
    if task['state'] in ('preparing', 'executing', 'undoing') and not store.running(vault, task_id):
        task['state'] = 'interrupted'
    return visible_task(vault, task)


def list_tasks(vault):
    tasks = store.list_records(vault)
    return [{key: task[key] for key in ('id', 'objective', 'state', 'created_at', 'updated_at')}
            for task in tasks]


def visible_task(vault, task):
    if task.get('seal'):
        try:
            state, rows, policy, current = _snapshot(vault)
        except (ValueError, OSError, TypeError, KeyError):
            current = None
        if current != task['seal']:
            task = copy.deepcopy(task)
            task.update(evidence=[], plan=[], action_plan=[], grants=[], error='knowledge_changed')
        else:
            try:
                validate_evidence(state, rows, policy, task)
            except (ValueError, KeyError, TypeError):
                task = copy.deepcopy(task)
                task.update(evidence=[], plan=[], action_plan=[], grants=[], error='corrupt')
    return task


def validate_evidence(state, rows, policy, task):
    selected = retrieve_records(rows, task['objective'], task['project'])
    if (not selected or project_evidence(state, rows, selected, policy) != task['evidence']
            or project_actions(selected) != task['action_plan']):
        raise ValueError('task_corrupt')


def checkpoint(vault, task, started, cancel):
    if cancel() or store.exists(vault, task['id'], 'stop'):
        raise ValueError('task_stopped')
    if time.monotonic() - started > task['limits']['seconds']:
        raise ValueError('task_deadline')


def project_evidence(state, rows, selected, policy):
    full = {row['id']: (detail, sources) for row, detail, sources, _ in rows}
    result = []
    for picked in selected:
        row = picked['record']
        detail, sources = full[row['id']]
        record = {key: row.get(key) for key in ('id', 'category', 'kind', 'status', 'verified', 'source_scope')}
        record.update(title=redact(row['title'][:240]), summary=redact(row['summary'][:1200]),
                      historical=picked['historical'], conflict=bool(detail.get('conflict')),
                      user_corrected=bool(detail.get('user_corrected')))
        result.append(dict(record=record, text=redact(picked['text']),
            sources=[{key: source[key] if key == 'id' else redact(str(source[key]))
                      for key in ('id', 'file', 'source', 'timestamp', 'role') if key in source}
                     for source in picked['sources']],
            revision=_citation_revision(state, detail, sources, policy), source_count=picked['source_count'],
            source_coverage=picked['source_coverage']))
    return result


def project_actions(selected):
    actions = []
    for picked in selected:
        row = picked['record']
        if picked['historical'] or row['category'] != 'projects' or row.get('status') == 'completed':
            continue
        for step in picked['detail'].get('next_steps', []):
            actions.append(dict(text=redact(str(step)[:500]), record_id=row['id'],
                source_ids=[source['id'] for source in picked['sources']], state='proposed', basis='retained_next_step'))
            if len(actions) == 8:
                return actions
    return actions


def prepare_task(vault, task_id, cancel=lambda: False):
    with store.locked(vault, task_id):
        task = store.load(vault, task_id)
        if task['state'] not in ('created', 'failed', 'interrupted'):
            raise ValueError('task_invalid_state')
        started = time.monotonic()
        task.update(state='preparing', evidence=[], plan=[], action_plan=[], grants=[], error='')
        task.pop('seal', None)
        event(task, 'review_evidence', 'running')
        store.save(vault, task)
        try:
            checkpoint(vault, task, started, cancel)
            state, rows, policy, seal = _snapshot(vault)
            selected = retrieve_records(rows, task['objective'], task['project'])
            checkpoint(vault, task, started, cancel)
            if _snapshot(vault)[3] != seal:
                raise ValueError('task_knowledge_changed')
            if not selected:
                raise ValueError('task_insufficient_evidence')
            task.update(state='awaiting_permission', seal=seal,
                        evidence=project_evidence(state, rows, selected, policy),
                        action_plan=project_actions(selected),
                        plan=[dict(tool='review_evidence', state='proposed'),
                              dict(tool='save_brief', state='proposed')])
            task['usage']['steps'] = 1
            event(task, 'review_evidence', 'completed')
        except (ValueError, OSError, TypeError, KeyError) as error:
            code = str(error) if str(error) in ('task_stopped', 'task_deadline',
                'task_knowledge_changed', 'task_insufficient_evidence') else 'task_knowledge_unavailable'
            task.update(state='stopped' if code == 'task_stopped' else 'failed',
                        error=code.removeprefix('task_'), evidence=[], plan=[], action_plan=[])
            event(task, 'review_evidence', task['state'], task['error'])
        task['usage']['elapsed_ms'] = round((time.monotonic() - started) * 1000, 3)
        store.save(vault, task)
        return task
