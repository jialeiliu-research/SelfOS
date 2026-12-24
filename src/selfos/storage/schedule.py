"""Bounded atomic schedule metadata, separate from canonical knowledge."""
import json
import re
from contextlib import contextmanager
from pathlib import Path
from selfos.storage.files import _atomic_write
from selfos.knowledge.schedule_policy import default_config,validate_config,validate_state

MAX_BYTES=16384


@contextmanager
def schedule_lock(vault):
    from selfos.storage.files import _locked
    guard=_path(vault).parent/'guard'
    try:
        with _locked(guard):yield
    except RuntimeError as error:
        raise ValueError('Schedule configuration is being published; retry later') from error

def _path(vault):
    root=Path(vault).resolve();path=root/'.knowledge_schedule'/'settings.json'
    if not path.resolve().is_relative_to(root):raise ValueError('Schedule metadata escapes vault')
    return path

def _value(config,state):
    return dict(config=validate_config(config,config.get('entries',[])),state=validate_state(state))

def load_schedule(vault):
    path=_path(vault)
    if not path.exists():return dict(config=default_config(),state=dict(version=1,next_run=None,last_result=None))
    with path.open('rb') as stream:raw=stream.read(MAX_BYTES+1)
    if len(raw)>MAX_BYTES:raise ValueError('Schedule metadata is too large')
    try:
        value=json.loads(raw)
        if not isinstance(value,dict) or set(value)!={'config','state'}:raise ValueError('Invalid schedule metadata')
        return _value(value['config'],value['state'])
    except (ValueError,UnicodeError,TypeError,AttributeError) as error:
        raise ValueError('Invalid schedule metadata') from error

def save_schedule(vault,config,state):
    value=_value(config,state);raw=json.dumps(value,ensure_ascii=False,allow_nan=False).encode('utf-8')
    if len(raw)>MAX_BYTES:raise ValueError('Schedule metadata is too large')
    with schedule_lock(vault):_atomic_write(_path(vault),raw)


def auxiliary_path(vault, name):
    if name != 'discovery.json' and not re.fullmatch('previews/[a-f0-9]{32}[.]json', name):
        raise ValueError('Invalid schedule metadata name')
    root = _path(vault).parent
    path = root / name
    if not path.resolve().is_relative_to(root.resolve()):
        raise ValueError('Schedule metadata escapes its directory')
    return path


def read_auxiliary(vault, name, *, limit=65536, default=None):
    path = auxiliary_path(vault, name)
    if not path.exists(): return default
    with path.open('rb') as stream: raw = stream.read(limit + 1)
    if len(raw) > limit: raise ValueError('Schedule metadata exceeds its limit')
    try: return json.loads(raw)
    except (ValueError, UnicodeError) as error: raise ValueError('Invalid schedule metadata') from error


def write_auxiliary(vault, name, value, *, limit=65536):
    raw = json.dumps(value, ensure_ascii=False, allow_nan=False).encode('utf-8')
    if len(raw) > limit: raise ValueError('Schedule metadata exceeds its limit')
    _atomic_write(auxiliary_path(vault, name), raw)
