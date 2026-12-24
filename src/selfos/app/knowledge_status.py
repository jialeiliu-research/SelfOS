"""Read-only knowledge state and checkpoint queries shared by import and setup."""
import json
import threading
from collections import OrderedDict
from pathlib import Path
from datetime import datetime, timezone
from selfos.knowledge.settings import VERSION, policy_hash
from selfos.storage.settings import load_settings

def _state(vault):
    path = Path(vault) / '.knowledge_pipeline.json'
    return json.loads(path.read_text(encoding='utf-8')) if path.exists() else {}


_SUMMARY_COUNTS = OrderedDict()
_SUMMARY_LOCK = threading.RLock()


def _count_state(vault):
    from selfos.storage.pipeline import safe_path
    from selfos.storage.files import _read_json
    from selfos.storage.corrections import load_corrections
    from selfos.knowledge.corrections import apply_corrections
    state = _read_json(safe_path(vault, '.knowledge_pipeline.json'), {})
    ledger = load_corrections(vault)
    if any(action.get('active', True) for action in ledger['actions']):
        return apply_corrections(state, ledger)
    return state


def get_summary(vault):
    """Counts only; detailed publication, usage and import payloads are opt-in."""
    from selfos.app.library import knowledge_counts
    from selfos.storage.pipeline import safe_path
    vault = Path(vault).resolve()
    settings = load_settings(vault)
    def signature(name):
        path = safe_path(vault, name)
        try:
            stat = path.stat()
            return stat.st_mtime_ns, stat.st_ctime_ns, stat.st_size, stat.st_ino
        except FileNotFoundError:
            return None
    key = (str(vault), signature('.knowledge_pipeline.json'), signature('.knowledge_corrections.json'),
           datetime.now(timezone.utc).strftime('%Y%m%d%H%M'))
    with _SUMMARY_LOCK:
        if key not in _SUMMARY_COUNTS:
            _SUMMARY_COUNTS[key] = knowledge_counts(_count_state(vault))
            for old in list(_SUMMARY_COUNTS):
                if old != key and old[0] == str(vault):
                    del _SUMMARY_COUNTS[old]
            while len(_SUMMARY_COUNTS) > 4:
                _SUMMARY_COUNTS.popitem(last=False)
        _SUMMARY_COUNTS.move_to_end(key)
        counts = dict(_SUMMARY_COUNTS[key])
    return {'counts': counts, 'saved_checkpoints': saved_summary_count(vault, settings)}


def get_status(vault):
    settings = load_settings(vault)
    state = _state(vault)
    from selfos.app.library import knowledge_counts
    from selfos.app.import_status import publication_status
    from selfos.storage.corrections import load_corrections
    from selfos.knowledge.corrections import apply_corrections
    from selfos.app.workload import usage_status
    return {'settings': settings, 'counts': knowledge_counts(apply_corrections(state,load_corrections(vault))),
        'publication': publication_status(vault, state, settings),
        'usage': usage_status(vault, Path(vault).resolve().parent),
        'saved_checkpoints':saved_summary_count(vault, settings),
        'last_operation': state.get('last_operation'),
        'needs_rebuild': bool(state) and (state.get('schema_version') != VERSION or
            state.get('policy_hash') != policy_hash(settings))}


_COUNT_FILES = OrderedDict()
_COUNT_LOCK = threading.RLock()


def saved_summary_count(vault, settings):
    """Retain only session identities, never summary payloads, for status reads."""
    vault = Path(vault).resolve()
    identities = set()
    policy = policy_hash(settings)
    for path in (vault / '.knowledge_rebuild').glob('*/.knowledge_pipeline.json'):
        if not path.resolve().is_relative_to(vault):
            continue
        try:
            stat = path.stat()
            key = (str(path), stat.st_mtime_ns, stat.st_ctime_ns, stat.st_size, stat.st_ino, policy)
            with _COUNT_LOCK:
                if key not in _COUNT_FILES:
                    state = json.loads(path.read_text(encoding='utf-8'))
                    entries = frozenset()
                    if (isinstance(state, dict) and state.get('policy')
                            and policy_hash(state['policy']) == policy
                            and isinstance(state.get('cache'), dict)
                            and isinstance(state.get('summaries'), dict)):
                        valid = set()
                        for session, fingerprint in state['cache'].items():
                            if isinstance(state['summaries'].get(session), dict):
                                try:
                                    valid.add((session, fingerprint))
                                except TypeError:
                                    # Match legacy import loading: retain valid entries
                                    # accumulated before a malformed fingerprint.
                                    break
                        entries = frozenset(valid)
                    _COUNT_FILES[key] = entries
                    for old in list(_COUNT_FILES):
                        if old != key and old[0] == str(path):
                            del _COUNT_FILES[old]
                    while len(_COUNT_FILES) > 128:
                        _COUNT_FILES.popitem(last=False)
                _COUNT_FILES.move_to_end(key)
                identities.update(_COUNT_FILES[key])
        except (OSError, ValueError, TypeError, AttributeError):
            continue
    return len(identities)


def _saved_summaries(vault,settings,cancel):
    """Reuse exact unchanged sessions even when other conversations have grown."""
    cached={}
    for path in (vault/'.knowledge_rebuild').glob('*/.knowledge_pipeline.json'):
        if cancel():break
        if not path.resolve().is_relative_to(vault):continue
        try:
            state=json.loads(path.read_text(encoding='utf-8'))
            if not isinstance(state,dict):continue
            if not state.get('policy') or policy_hash(state['policy'])!=policy_hash(settings):continue
            if not isinstance(state.get('cache',{}),dict) or not isinstance(state.get('summaries',{}),dict):continue
            for key,fingerprint in state.get('cache',{}).items():
                summary=state.get('summaries',{}).get(key)
                if isinstance(summary,dict):cached[(key,fingerprint)]=summary
        except (OSError,ValueError,TypeError,AttributeError):
            continue
    return cached


