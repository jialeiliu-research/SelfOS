"""Authenticated bounded task operations; no arbitrary tool or file dispatch."""
import json
import re
from urllib.parse import parse_qs


class TaskRoutes:
    def _task_error(self, error):
        code = str(error)
        known = {'task_invalid', 'task_invalid_id', 'task_permission_required', 'task_invalid_state',
            'task_knowledge_changed', 'task_artifact_changed', 'task_busy', 'task_not_found',
            'task_path_escape', 'task_corrupt', 'task_too_large', 'task_step_limit', 'task_request_conflict'}
        code = code if code in known else 'task_unavailable'
        status = 400 if code in ('task_invalid', 'task_invalid_id', 'task_path_escape') else 404 if code == 'task_not_found' else 503 if code == 'task_unavailable' else 409
        return self._send_json(status, {'code': code})

    def _tasks_get(self, parsed):
        from selfos.tasks.preparation import get_task, list_tasks
        from selfos.tasks.execution import read_artifact
        try:
            if len(parsed.query) > 1024:
                raise ValueError('task_invalid')
            fields = parse_qs(parsed.query, keep_blank_values=True, strict_parsing=True)
            if not fields:
                result = dict(tasks=list_tasks(self.runtime.VAULT))
            else:
                if (set(fields) - {'id', 'artifact'} or 'id' not in fields
                        or any(len(value) != 1 for value in fields.values())
                        or not re.fullmatch('[a-f0-9]{32}', fields['id'][0])
                        or ('artifact' in fields and fields['artifact'] != ['1'])):
                    raise ValueError('task_invalid')
                task_id = fields['id'][0]
                if 'artifact' in fields:
                    content = read_artifact(self.runtime.VAULT, task_id)
                    if not self._session_alive():
                        return self._send_json(401, {'code': 'task_unavailable'})
                    return self._send(200, content, 'text/markdown; charset=utf-8',
                        {'Content-Disposition': 'attachment; filename="selfos-brief-' + task_id + '.md"',
                         'X-Content-Type-Options': 'nosniff'})
                result = get_task(self.runtime.VAULT, task_id)
            if not self._session_alive():
                return self._send_json(401, {'code': 'task_unavailable'})
            return self._send_json(200, result)
        except (ValueError, OSError, TypeError, KeyError) as error:
            return self._task_error(error)

    def _tasks_post(self):
        from selfos.tasks.preparation import create_task, prepare_task
        from selfos.tasks.execution import execute_task, stop_task, retry_task, undo_task
        try:
            lengths = self.headers.get_all('Content-Length', [])
            if len(lengths) != 1 or self.headers.get_all('Transfer-Encoding') or not 0 < int(lengths[0]) <= 65536:
                raise ValueError('task_invalid')
            body = json.loads(self._read_body())
            if not isinstance(body, dict):
                raise ValueError('task_invalid')
            action = body.get('action')
            if action == 'create':
                result = create_task(self.runtime.VAULT, {key: value for key, value in body.items() if key != 'action'})
            else:
                allowed = {'action', 'id', 'grant'} if action == 'execute' else {'action', 'id'}
                if (action not in ('prepare', 'execute', 'stop', 'retry', 'undo') or set(body) - allowed
                        or not isinstance(body.get('id'), str) or not re.fullmatch('[a-f0-9]{32}', body['id'])):
                    raise ValueError('task_invalid')
                if action == 'prepare':
                    result = prepare_task(self.runtime.VAULT, body['id'], cancel=self._qa_cancelled)
                elif action == 'execute':
                    result = execute_task(self.runtime.VAULT, body['id'], body.get('grant'), cancel=self._qa_cancelled)
                else:
                    result = {'stop': stop_task, 'retry': retry_task, 'undo': undo_task}[action](self.runtime.VAULT, body['id'])
            if not self._session_alive():
                return self._send_json(401, {'code': 'task_unavailable'})
            return self._send_json(200, result)
        except (ValueError, OSError, TypeError, KeyError) as error:
            return self._task_error(error)
