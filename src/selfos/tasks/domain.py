"""Task input, persistence limits and safe public event vocabulary."""
import re
from datetime import datetime, timezone

from selfos.knowledge.identity import digest
from selfos.sources.text import redact

LIMITS = dict(steps=2, seconds=30, model_calls=0, model_tokens=0)
STATES = {'created', 'preparing', 'awaiting_permission', 'executing', 'completed',
          'stopped', 'failed', 'interrupted', 'undoing', 'undone'}


def now():
    return datetime.now(timezone.utc).isoformat()


def validate_request(body):
    if not isinstance(body, dict) or set(body) - {'request_id', 'objective', 'project', 'constraints', 'locale'}:
        raise ValueError('task_invalid')
    for field, limit, required in [('objective', 2000, True), ('constraints', 2000, False), ('project', 100, False)]:
        value = body.get(field, '')
        if not isinstance(value, str) or len(value) > limit or (required and not value.strip()):
            raise ValueError('task_invalid')
    if not isinstance(body.get('request_id'), str) or not re.fullmatch('[a-f0-9]{32}', body['request_id']):
        raise ValueError('task_invalid')
    if body.get('locale', 'en') not in ('en', 'zh-CN'):
        raise ValueError('task_invalid')
    return dict(objective=redact(body['objective'].strip()), constraints=redact(body.get('constraints', '').strip()),
                project=body.get('project', ''), locale=body.get('locale', 'en'))


def identity(nonce):
    return digest(['controlled_task', nonce])[:32]


def event(task, tool, state, code=''):
    task['updated_at'] = now()
    task['events'].append(dict(at=task['updated_at'], tool=tool, state=state, code=code))
    task['events'] = task['events'][-100:]


def validate_task(task, task_id):
    if (not isinstance(task, dict) or type(task.get('version')) is not int or task.get('version') != 1 or task.get('id') != task_id
            or task.get('state') not in STATES or task.get('limits') != LIMITS
            or not isinstance(task.get('grants'), list) or set(task['grants']) - {'save_brief'}
            or any(not isinstance(task.get(k), list) or len(task[k]) > n
                   for k, n in [('evidence', 8), ('plan', 2), ('action_plan', 8), ('events', 100)])
            or not isinstance(task.get('fingerprint'), str) or not re.fullmatch('[a-f0-9]{64}', task['fingerprint'])):
        raise ValueError('task_corrupt')
    try:
        prepared = (task['state'] in ('awaiting_permission', 'executing', 'completed', 'undoing', 'undone')
            or any(task.get(key) for key in ('evidence', 'plan', 'action_plan', 'grants', 'artifact_sha256')))
        if prepared and (not isinstance(task.get('seal'), str) or not re.fullmatch('[a-f0-9]{64}', task['seal'])):
            raise ValueError('task_corrupt')
        if task.get('seal'):
            if (not task['evidence'] or len(task['plan']) != 2
                    or task['plan'][0] != dict(tool='review_evidence', state='proposed')
                    or task['plan'][1] not in (dict(tool='save_brief', state='proposed'), dict(tool='save_brief', state='completed'))):
                raise ValueError('task_corrupt')
        if task.get('artifact_sha256') and not re.fullmatch('[a-f0-9]{64}', task['artifact_sha256']):
            raise ValueError('task_corrupt')
        inputs = validate_request(dict(request_id='0' * 32, **{key: task.get(key) for key in
            ('objective', 'constraints', 'project', 'locale')}))
        if task['fingerprint'] != digest(inputs):
            raise ValueError('task_corrupt')
        if any(type(task['limits'][key]) is not int for key in LIMITS):
            raise ValueError('task_corrupt')
        usage = task['usage']
        if (type(usage['steps']) is not int or not 0 <= usage['steps'] <= 2
                or usage['model_calls'] != 0 or usage['model_tokens'] != 0):
            raise ValueError('task_corrupt')
    except (ValueError, KeyError, TypeError) as error:
        raise ValueError('task_corrupt') from error
    return task
