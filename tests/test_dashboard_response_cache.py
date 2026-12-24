import threading
from concurrent.futures import ThreadPoolExecutor
import pytest


@pytest.fixture
def cache(monkeypatch):
    from selfos.web.rendering import dashboard_response as response
    response.clear_cache()
    calls=[]
    def render(source, detail):
        calls.append((source, detail))
        return source + (b'-life' if detail else b'-home')
    monkeypatch.setattr(response, '_render', render)
    yield response, calls
    response.clear_cache()


def test_identical_bytes_and_two_routes_reuse_exact_response(cache):
    response, calls = cache
    for _ in range(3):
        assert response.dashboard_response(b'page', detail=False) == b'page-home'
        assert response.dashboard_response(b'page', detail=True) == b'page-life'
    assert calls == [(b'page', False), (b'page', True)]


def test_equal_length_changed_content_never_reuses_old_page(cache):
    response, calls = cache
    assert response.dashboard_response(b'old', detail=False) == b'old-home'
    assert response.dashboard_response(b'new', detail=False) == b'new-home'
    assert len(calls) == 2


def test_cache_retains_only_two_recent_responses(cache):
    response, calls = cache
    for source in [b'a', b'b', b'c', b'b', b'a']:
        response.dashboard_response(source, detail=False)
    assert [source for source, _ in calls] == [b'a', b'b', b'c', b'a']


def test_oversized_source_or_response_is_not_retained(cache, monkeypatch):
    response, calls = cache
    monkeypatch.setattr(response, 'MAX_SOURCE_BYTES', 3)
    for _ in range(2): response.dashboard_response(b'large', detail=False)
    assert len(calls) == 2
    monkeypatch.setattr(response, 'MAX_RESPONSE_BYTES', 3)
    for _ in range(2): response.dashboard_response(b'a', detail=False)
    assert len(calls) == 4


def test_same_page_concurrent_requests_convert_once(cache, monkeypatch):
    response, calls = cache
    entered, release = threading.Event(), threading.Event()
    barrier = threading.Barrier(8)
    def slow_render(source, detail):
        calls.append((source, detail))
        entered.set()
        assert release.wait(5), 'test did not release the cold renderer'
        return source + b'-life'
    monkeypatch.setattr(response, '_render', slow_render)
    def request():
        barrier.wait(timeout=5)
        return response.dashboard_response(b'page', detail=True)
    with ThreadPoolExecutor(max_workers=8) as pool:
        futures = [pool.submit(request) for _ in range(8)]
        try:
            assert entered.wait(5), 'cold renderer was not entered'
            assert not any(future.done() for future in futures)
        finally:
            release.set()
        results = [future.result(timeout=5) for future in futures]
    assert results == [b'page-life'] * 8
    assert calls == [(b'page', True)]


def test_real_markup_is_identical_to_original_renderer():
    from selfos.web.rendering.dashboard_response import dashboard_response, clear_cache
    from selfos.web.rendering.refresh import refresh_dashboard
    from selfos.web.rendering.navigation import life_presentation
    source=b'<html><body><aside class="knowledge-overall">7.0</aside></body></html>'
    page=refresh_dashboard(source.decode())
    clear_cache()
    assert dashboard_response(source, detail=False) == page.encode()
    assert dashboard_response(source, detail=True) == life_presentation(page, detail=True).encode()
    clear_cache()


def test_first_detail_navigation_reuses_transformed_home(monkeypatch):
    from selfos.web.rendering.dashboard_response import dashboard_response, clear_cache
    from selfos.web.rendering import refresh
    original = refresh.refresh_dashboard
    calls = []
    def upgrade(page):
        calls.append(page)
        return original(page)
    monkeypatch.setattr(refresh, 'refresh_dashboard', upgrade)
    source = b'<html><body><aside class="knowledge-overall">7.0</aside></body></html>'
    clear_cache()
    dashboard_response(source, detail=False)
    dashboard_response(source, detail=True)
    assert len(calls) == 1
    clear_cache()
