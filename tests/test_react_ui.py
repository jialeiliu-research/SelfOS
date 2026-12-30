import json
from selfos.web import react_ui


class Handler:
    def __init__(self, path):
        self.path = path
        self.response = None

    def _send(self, code, body, mime, extra_headers=None):
        self.response = (code, body, mime, extra_headers)

    def _send_json(self, code, body):
        self.response = (code, body)


def resources(tmp_path, monkeypatch):
    root = tmp_path / 'react'
    (root / 'assets').mkdir(parents=True)
    (root / 'manifest.json').write_text(json.dumps({'assets': ['assets/index-abc.js']}))
    (root / 'index.html').write_text('<div id="root"></div>')
    (root / 'assets/index-abc.js').write_text('export const publicShell=true;')
    monkeypatch.setattr(react_ui, 'files', lambda _: tmp_path)
    return root


def test_public_shell_and_mime_are_scoped_to_manifest(tmp_path, monkeypatch):
    resources(tmp_path, monkeypatch)
    for path in ('/', '/login', '/react', '/dashboard.html', '/legacy', '/life'):
        h = Handler(path)
        assert react_ui.serve_react(h)
        assert h.response[0] == 200
        assert h.response[1] == b'<div id="root"></div>'
        assert "script-src 'self'" in h.response[3]['Content-Security-Policy']
    h = Handler('/react-assets/assets/index-abc.js')
    assert react_ui.serve_react(h)
    assert h.response[2].startswith('text/javascript')
    assert h.response[3]['X-Content-Type-Options'] == 'nosniff'


def test_traversal_and_unlisted_assets_never_read_files(tmp_path, monkeypatch):
    resources(tmp_path, monkeypatch)
    (tmp_path / 'secret.txt').write_text('private')
    for path in ('/react-assets/../secret.txt', '/react-assets/%2e%2e/secret.txt', '/react-assets/assets/unknown.js'):
        h = Handler(path)
        assert react_ui.serve_react(h)
        assert h.response == (404, {'code': 'asset_not_found'})
    assert not react_ui.serve_react(Handler('/__knowledge__'))
    assert not react_ui.serve_react(Handler('/__staging__'))


def test_missing_or_invalid_build_keeps_python_fallback(tmp_path, monkeypatch):
    root = resources(tmp_path, monkeypatch)
    (root / 'manifest.json').write_text('{broken')
    assert not react_ui.serve_react(Handler('/'))
    (root / 'manifest.json').write_text(json.dumps({'assets': ['../secret.txt']}))
    assert not react_ui.serve_react(Handler('/'))
