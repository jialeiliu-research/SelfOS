from tests.test_auth_http import http


def test_life_page_is_protected_and_uses_current_dashboard(http,tmp_path,monkeypatch):
    from selfos.web import server as runtime
    request,auth=http
    assert 'login' in request('/life')[1].lower()
    dashboard=tmp_path/'dashboard.html'
    dashboard.write_text('<html><head></head><body><div class="grid"><div class="card" data-key="health">Synthetic health</div></div></body></html>',encoding='utf-8')
    monkeypatch.setattr(runtime,'DASHBOARD',dashboard)
    auth.setup('a sufficiently long synthetic password')
    cookie='selfos_session='+auth.login('a sufficiently long synthetic password')
    status,page,_=request('/life',cookie=cookie)
    assert status==200 and 'data-selfos-page="life"' in page
    assert 'selfos-page-back' in page and 'Synthetic health' in page
    assert '<body data-selfos-page="life">' not in request('/',cookie=cookie)[1]


def test_cached_life_response_respects_same_size_edits_and_expired_login(http, tmp_path, monkeypatch):
    import os
    from selfos.web import server as runtime
    from selfos.web.rendering.dashboard_response import clear_cache
    request, auth = http
    dashboard = tmp_path / 'dashboard.html'
    original = '<html><body><div class="grid"><div class="card" data-key="health">Old synthetic health</div></div></body></html>'
    dashboard.write_text(original, encoding='utf-8')
    stamp = dashboard.stat()
    monkeypatch.setattr(runtime, 'DASHBOARD', dashboard)
    auth.setup('a sufficiently long synthetic password')
    cookie = 'selfos_session=' + auth.login('a sufficiently long synthetic password')
    clear_cache()
    assert 'Old synthetic health' in request('/life', cookie=cookie)[1]
    assert 'Old synthetic health' in request('/life', cookie=cookie)[1]
    dashboard.write_text(original.replace('Old synthetic', 'New synthetic'), encoding='utf-8')
    os.utime(dashboard, ns=(stamp.st_atime_ns, stamp.st_mtime_ns))
    page = request('/life', cookie=cookie)[1]
    assert 'New synthetic health' in page and 'Old synthetic health' not in page
    auth.sessions.clear()
    denied = request('/life', cookie=cookie)[1]
    assert 'New synthetic health' not in denied and 'login' in denied.lower()
    clear_cache()
