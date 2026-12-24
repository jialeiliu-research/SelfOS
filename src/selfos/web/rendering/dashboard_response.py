"""Bounded pure HTML response reuse; callers still read source and authenticate."""
from collections import OrderedDict
from threading import RLock

MAX_SOURCE_BYTES = 2 * 1024 * 1024
MAX_RESPONSE_BYTES = 4 * 1024 * 1024
_responses = OrderedDict()
_lock = RLock()


def _render(source, detail):
    from selfos.web.rendering.refresh import refresh_dashboard
    from selfos.web.rendering.navigation import life_presentation
    if detail:
        page = dashboard_response(source, detail=False).decode('utf-8')
        page = life_presentation(page, detail=True)
    else:
        page = refresh_dashboard(source.decode('utf-8'))
    return page.encode('utf-8')


def clear_cache():
    with _lock:
        _responses.clear()


def dashboard_response(source: bytes, *, detail: bool = False) -> bytes:
    if len(source) > MAX_SOURCE_BYTES:
        return _render(source, detail)
    # Serialize cold conversion too: concurrent requests must not all parse
    # the same half-megabyte page while a first response is being constructed.
    with _lock:
        key = (source, detail)
        if key in _responses:
            body = _responses.pop(key)
            _responses[key] = body
            return body
        body = _render(source, detail)
        if len(body) <= MAX_RESPONSE_BYTES:
            _responses[key] = body
            while len(_responses) > 2:
                _responses.popitem(last=False)
        return body
