import json

from selfos.app import knowledge_status, library
from tests.test_auth_http import http


def test_summary_returns_only_counts_without_detail_loading(tmp_path, monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError('summary must not load details')
    monkeypatch.setattr('selfos.app.import_status.publication_status', forbidden)
    monkeypatch.setattr('selfos.app.workload.usage_status', forbidden)
    monkeypatch.setattr(library, '_records', forbidden)
    result = knowledge_status.get_summary(tmp_path)
    assert set(result) == {'counts', 'saved_checkpoints'}
    assert result['counts'] == dict(cards=0, lessons=0, personal_facts=0, preferences=0, history=0)


def test_summary_reuses_counts_and_invalidates_on_state_change(tmp_path, monkeypatch):
    path = tmp_path / '.knowledge_pipeline.json'
    path.write_text(json.dumps(dict(lessons=[dict(text='Useful lesson')])))
    assert knowledge_status.get_summary(tmp_path)['counts']['lessons'] == 1
    original = knowledge_status._count_state
    reads = []
    def state(vault):
        reads.append(True)
        return original(vault)
    monkeypatch.setattr(knowledge_status, '_count_state', state)
    assert knowledge_status.get_summary(tmp_path)['counts']['lessons'] == 1
    assert reads == []
    path.write_text(json.dumps(dict(lessons=[])))
    assert knowledge_status.get_summary(tmp_path)['counts']['lessons'] == 0
    assert reads == [True]


def test_summary_endpoint_requires_authentication(http):
    request, auth = http
    assert request('/__knowledge_summary__')[0] == 401
    auth.setup('Synthetic summary password')
    token = auth.login('Synthetic summary password')
    code, data, _ = request('/__knowledge_summary__', cookie='selfos_session=' + token)
    assert code == 200
    assert set(data) == {'counts', 'saved_checkpoints'}


def test_summary_counts_refresh_after_manual_deletion(tmp_path):
    from tests.test_knowledge_corrections import state, record, action
    data = state(record())
    (tmp_path / '.knowledge_pipeline.json').write_text(json.dumps(data))
    assert knowledge_status.get_summary(tmp_path)['counts']['preferences'] == 1
    ledger = action(data, {}, 'delete')
    (tmp_path / '.knowledge_corrections.json').write_text(json.dumps(ledger))
    assert knowledge_status.get_summary(tmp_path)['counts']['preferences'] == 0


def test_uncorrected_counts_do_not_clone_all_knowledge(tmp_path, monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError('uncorrected count must not copy all knowledge')
    monkeypatch.setattr('selfos.knowledge.corrections.apply_corrections', forbidden)
    assert knowledge_status.get_summary(tmp_path)['counts']['cards'] == 0


def test_malformed_state_summary_reports_unavailable(http):
    request, auth = http
    auth.setup('Synthetic summary password')
    token = auth.login('Synthetic summary password')
    auth.vault.mkdir(parents=True)
    (auth.vault / '.knowledge_pipeline.json').write_text('[]')
    code, data, _ = request('/__knowledge_summary__', cookie='selfos_session=' + token)
    assert code == 503
    assert data == {'code': 'summary_unavailable'}
