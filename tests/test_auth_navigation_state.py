"""Navigation state uses the real auth gate, not the legacy HTTP bypass."""
from pathlib import Path
import pytest

from tests.test_auth_http import http
import selfos.web.server as server


def prepare(request, auth, monkeypatch):
    monkeypatch.setattr(server, 'DASHBOARD', server.ROOT / 'dashboard.html')
    auth.reset('synthetic navigation password')
    token = auth.login('synthetic navigation password')
    return token, 'selfos_session=' + token


def test_navigation_identity_requires_auth_and_is_not_a_credential(http, monkeypatch):
    request, auth = http
    assert request('/__navigation_state__')[0] == 401
    token, cookie = prepare(request, auth, monkeypatch)
    code, data, _ = request('/__navigation_state__', cookie=cookie)
    assert code == 200
    assert set(data) == {'session_scope', 'data_revision'}
    assert len(data['session_scope']) == len(data['data_revision']) == 64
    assert token not in str(data)
    assert request('/__navigation_state__', cookie=cookie)[1] == data
    second = auth.login('synthetic navigation password')
    assert request('/__navigation_state__', cookie='selfos_session=' + second)[1]['session_scope'] != data['session_scope']
    assert request('/__navigation_state__', cookie='selfos_session=' + data['session_scope'])[0] == 401
    auth.logout(token)
    assert request('/__navigation_state__', cookie=cookie)[0] == 401


def test_navigation_revision_uses_metadata_without_parsing_knowledge(http, monkeypatch):
    request, auth = http
    _, cookie = prepare(request, auth, monkeypatch)
    server.VAULT.mkdir(parents=True, exist_ok=True)
    path = server.VAULT / '.knowledge_pipeline.json'
    path.write_text('not JSON; metadata only', encoding='utf-8')
    original = Path.read_text
    def read_text(file, *args, **kwargs):
        if file.resolve().is_relative_to(server.VAULT.resolve()):
            raise AssertionError('Navigation parsed knowledge')
        return original(file, *args, **kwargs)
    monkeypatch.setattr(Path, 'read_text', read_text)
    code, first, _ = request('/__navigation_state__', cookie=cookie)
    assert code == 200
    for name in ('.knowledge_pipeline.json', '.knowledge_corrections.json', '.knowledge_settings.json', '.knowledge_sources.json'):
        target = server.VAULT / name
        target.write_text('new generated metadata ' + name, encoding='utf-8')
        code, current, _ = request('/__navigation_state__', cookie=cookie)
        assert code == 200 and current['data_revision'] != first['data_revision']
        assert current['session_scope'] == first['session_scope']
        first = current
    server.DASHBOARD.write_text('<html><head></head><body>Generated</body></html>', encoding='utf-8')
    assert request('/__navigation_state__', cookie=cookie)[1]['data_revision'] != first['data_revision']


def test_navigation_state_rejects_cross_site_and_invalid_metadata(http, monkeypatch):
    request, auth = http
    _, cookie = prepare(request, auth, monkeypatch)
    assert request('/__navigation_state__', cookie=cookie, headers={'Sec-Fetch-Site': 'cross-site'})[0] == 403
    server.VAULT.mkdir(parents=True, exist_ok=True)
    (server.VAULT / '.knowledge_pipeline.json').mkdir()
    code, data, _ = request('/__navigation_state__', cookie=cookie)
    assert code == 503 and data == {'code': 'navigation_unavailable'}
    server.DASHBOARD.write_text('<html><head></head><body>Repairable fixture</body></html>', encoding='utf-8')
    code, page, _ = request('/', cookie=cookie)
    assert code == 200 and '<meta name="selfos-navigation-session"' not in page


def test_document_marker_is_session_specific_and_not_persisted(http, monkeypatch):
    request, auth = http
    token, cookie = prepare(request, auth, monkeypatch)
    original = '<html><head></head><body>Generated navigation fixture</body></html>'
    server.DASHBOARD.write_text(original, encoding='utf-8')
    first = request('/__navigation_state__', cookie=cookie)[1]
    code, page, _ = request('/', cookie=cookie)
    assert code == 200 and token not in page
    assert 'name="selfos-navigation-session" content="' + first['session_scope'] + '"' in page
    assert 'name="selfos-navigation-revision" content="' + first['data_revision'] + '"' in page
    second = auth.login('synthetic navigation password')
    changed = request('/__navigation_state__', cookie='selfos_session=' + second)[1]
    page = request('/', cookie='selfos_session=' + second)[1]
    assert changed['session_scope'] in page and first['session_scope'] not in page
    assert server.DASHBOARD.read_text(encoding='utf-8') == original
    from selfos.web.rendering.dashboard_response import dashboard_response
    assert 'selfos-navigation-session' not in dashboard_response(original.encode()).decode()


def test_navigation_metadata_cannot_follow_an_external_symlink(tmp_path):
    from selfos.app.navigation_state import navigation_state
    vault = tmp_path / 'vault'
    vault.mkdir()
    outside = tmp_path / 'outside.json'
    outside.write_text('Synthetic external data', encoding='utf-8')
    try:
        (vault / '.knowledge_pipeline.json').symlink_to(outside)
    except (OSError, NotImplementedError):
        pytest.skip('This filesystem does not permit synthetic symlinks')
    with pytest.raises(ValueError, match='escapes'):
        navigation_state(tmp_path, vault, tmp_path / 'dashboard.html', 'synthetic token')
