"""Opaque, metadata-only versions for protected in-memory page restoration."""
import hashlib
import json
import stat
from pathlib import Path


_VAULT_FILES = ('.knowledge_pipeline.json', '.knowledge_corrections.json',
                '.knowledge_settings.json', '.knowledge_sources.json',
                '.knowledge_relationships.json', '.knowledge_change_head.json')


def _stamp(path, boundary):
    path = Path(path)
    if not path.resolve().is_relative_to(boundary):
        raise ValueError('Navigation metadata escapes its directory')
    try:
        value = path.stat()
    except FileNotFoundError:
        return None
    if not stat.S_ISREG(value.st_mode):
        raise ValueError('Navigation metadata is not a file')
    return (value.st_dev, value.st_ino, value.st_size, value.st_mtime_ns, value.st_ctime_ns)


def navigation_state(root, vault, dashboard, token):
    """Use only known metadata paths; token digest cannot authenticate requests."""
    root, vault = Path(root).resolve(), Path(vault).resolve()
    dashboard = Path(dashboard)
    stamps = [(name, _stamp(vault / name, vault)) for name in _VAULT_FILES]
    stamps.append(('model', _stamp(root / '.selfos-model.json', root)))
    # The dashboard is the server's explicitly configured file, not client input.
    stamps.append(('dashboard', _stamp(dashboard, dashboard.parent.resolve())))
    revision = json.dumps((str(vault), stamps), separators=(',', ':')).encode('utf-8')
    return {
        'session_scope': hashlib.sha256(b'SelfOS navigation v1:' + token.encode('utf-8')).hexdigest(),
        'data_revision': hashlib.sha256(revision).hexdigest(),
    }
