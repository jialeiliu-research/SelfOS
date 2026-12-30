"""Public React shell and manifest-scoped packaged assets."""
import json
import re
from importlib.resources import files
from urllib.parse import urlsplit


def serve_react(handler):
    path = urlsplit(handler.path).path
    if path not in ('/', '/react', '/login', '/dashboard.html', '/legacy', '/life') and not path.startswith('/react-assets/'):
        return False
    root = files('selfos.resources').joinpath('react')
    try:
        assets = json.loads(root.joinpath('manifest.json').read_text(encoding='utf-8'))['assets']
        if not isinstance(assets, list) or not all(isinstance(x, str) and re.fullmatch(r'assets/[A-Za-z0-9_-]+\.(js|css)', x) for x in assets):
            raise ValueError('Invalid asset manifest')
        if path.startswith('/react-assets/'):
            name = path[len('/react-assets/'):]
            if name not in assets:
                handler._send_json(404, {'code': 'asset_not_found'})
                return True
            body = root.joinpath(*name.split('/')).read_bytes()
            mime = 'text/javascript; charset=utf-8' if name.endswith('.js') else 'text/css; charset=utf-8'
        else:
            body = root.joinpath('index.html').read_bytes()
            mime = 'text/html; charset=utf-8'
        handler._send(200, body, mime, extra_headers={
            'X-Content-Type-Options': 'nosniff',
            'Content-Security-Policy': "default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'self' data:; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'",
        })
        return True
    except (OSError, ValueError, KeyError, TypeError):
        if path.startswith('/react-assets/'):
            handler._send_json(404, {'code': 'asset_not_found'})
            return True
        return False
