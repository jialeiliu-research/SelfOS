import pytest

from tests.test_auth_http import http
from tests.test_knowledge_qa_service import qa_vault
from tests.test_controlled_task_preparation import request as task_request


def install(http, qa_vault, monkeypatch):
    from selfos.web import server
    request, auth = http
    vault, _ = qa_vault
    monkeypatch.setattr(server, 'VAULT', vault)
    auth.setup('A sufficiently long synthetic task password')
    cookie = 'selfos_session=' + auth.login('A sufficiently long synthetic task password')
    return request, cookie, vault


def test_task_routes_require_login(http):
    request, _ = http
    assert request('/__tasks__')[0] == 401
    assert request('/__tasks__?id=' + 'a' * 32 + '&artifact=1')[0] == 401
    assert request('/__tasks__', dict(action='create', **task_request()))[0] == 401


def test_authenticated_task_can_prepare_authorize_download_and_undo(http, qa_vault, monkeypatch):
    request, cookie, vault = install(http, qa_vault, monkeypatch)
    status, result, _ = request('/__tasks__', dict(action='create', **task_request()), cookie)
    assert status == 200 and result['state'] == 'created'
    task_id = result['id']
    assert request('/__tasks__', dict(action='prepare', id=task_id), cookie)[1]['state'] == 'awaiting_permission'
    assert request('/__tasks__', dict(action='execute', id=task_id, grant=[]), cookie)[0] == 409
    status, result, _ = request('/__tasks__', dict(action='execute', id=task_id, grant=['save_brief']), cookie)
    assert status == 200 and result['state'] == 'completed'
    status, artifact, _ = request('/__tasks__?id=' + task_id + '&artifact=1', cookie=cookie)
    assert status == 200 and 'Synthetic importer' in artifact
    assert request('/__tasks__?id=' + task_id, cookie=cookie)[1]['state'] == 'completed'
    assert request('/__tasks__', dict(action='undo', id=task_id), cookie)[1]['state'] == 'undone'
    assert request('/__tasks__?id=' + task_id + '&artifact=1', cookie=cookie)[0] == 409


@pytest.mark.parametrize('query', ['id=../outside', 'id=a&id=b', 'unexpected=1', 'artifact=1',
    'id=' + 'a' * 32 + '&artifact=2'])
def test_task_query_bounds_reject_unknown_duplicate_and_unsafe_fields(http, qa_vault, monkeypatch, query):
    request, cookie, _ = install(http, qa_vault, monkeypatch)
    assert request('/__tasks__?' + query, cookie=cookie)[0] == 400


@pytest.mark.parametrize('body', [dict(action='shell'), dict(action='create', objective='x'),
    dict(action='stop', id='a' * 32, grant=['save_brief']), dict(action='prepare', id='../escape')])
def test_task_post_rejects_unknown_operations_and_fields(http, qa_vault, monkeypatch, body):
    request, cookie, vault = install(http, qa_vault, monkeypatch)
    assert request('/__tasks__', body, cookie)[0] == 400
    assert not (vault / '.knowledge_tasks').exists()


def test_cross_origin_task_requests_never_execute(http, qa_vault, monkeypatch):
    request, cookie, vault = install(http, qa_vault, monkeypatch)
    assert request('/__tasks__', dict(action='create', **task_request()), cookie,
        headers={'Origin': 'https://untrusted.example'})[0] == 403
    assert request('/__tasks__', cookie=cookie, headers={'Sec-Fetch-Site': 'cross-site'})[0] == 403
    assert not (vault / '.knowledge_tasks').exists()


def test_expired_session_after_save_cannot_return_private_result(http, qa_vault, monkeypatch):
    from selfos.tasks import execution
    request, cookie, vault = install(http, qa_vault, monkeypatch)
    task_id = request('/__tasks__', dict(action='create', **task_request()), cookie)[1]['id']
    request('/__tasks__', dict(action='prepare', id=task_id), cookie)
    publish = execution.publish_artifact
    def expire(target, content):
        publish(target, content)
        http[1].sessions.clear()
    monkeypatch.setattr(execution, 'publish_artifact', expire)
    status, result, _ = request('/__tasks__', dict(action='execute', id=task_id, grant=['save_brief']), cookie)
    assert status == 401
    assert 'evidence' not in result
    assert (vault / '.knowledge_tasks' / task_id / 'brief.md').exists()
