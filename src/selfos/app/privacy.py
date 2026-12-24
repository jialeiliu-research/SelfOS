"""Conservative source-based model input policy; local records remain intact."""
import copy
import hashlib
import json
from pathlib import Path
from contextlib import contextmanager
from contextvars import ContextVar
from selfos.sources.selection import load_sources

_REQUEST_POLICY = ContextVar('selfos_privacy_request', default=None)
_INPUT_GUARD = ContextVar('selfos_input_guard', default=None)


@contextmanager
def input_guard_scope(guard):
    token = _INPUT_GUARD.set(guard)
    try:
        guard()
        yield
    finally:
        _INPUT_GUARD.reset(token)


@contextmanager
def request_scope(vault, expected_hash, sources):
    token = _REQUEST_POLICY.set((vault,expected_hash,list(sources)))
    try:
        check_request_scope()
        yield
    finally:
        _REQUEST_POLICY.reset(token)


def check_request_scope():
    guard = _INPUT_GUARD.get()
    if guard is not None: guard()
    policy = _REQUEST_POLICY.get()
    if policy is not None: guard_request(*policy)


def selection_hash(vault):
    return hashlib.sha256(json.dumps(load_sources(vault), sort_keys=True).encode()).hexdigest()


def permitted_source(source, selection, vault):
    if source.get('source') in ('opencode','deepseek') and isinstance(source.get('source_locators'), list):
        return any(isinstance(locator, dict) and permitted_source(
            {**source, 'path': locator.get('path', ''), 'source_locator': locator, 'source_locators': None},
            selection, vault) for locator in source['source_locators'])
    def resolved(value):
        path = Path(value)
        return (path if path.is_absolute() else Path(vault)/path).resolve()
    path = source.get('path')
    if not path: return False
    path = resolved(path)
    directory = ''
    for field in ('path', 'cwd', 'project_id', 'project'):
        value = source.get(field)
        if field != 'path' and (not isinstance(value, str) or not Path(value).is_absolute()):
            continue
        if field != 'path' and not directory:
            directory = value
        if value and any(resolved(value).is_relative_to(Path(rule)) for rule in selection['exclusions'] + selection.get('privacy_exclusions', [])):
            return False
    from selfos.sources.selection import allowed_source, allowed_database, project_allowed
    locator = source.get('source_locator', {})
    if source.get('source') == 'deepseek':
        from selfos.sources.selection import allowed_native
        if (not isinstance(locator,dict) or locator.get('kind')!='session_log'
                or not isinstance(locator.get('root'),str) or not Path(locator['root']).is_absolute()
                or not path.is_relative_to(Path(locator['root']).resolve())
                or not allowed_native(dict(kind='deepseek_directory',path=locator['root']),selection)):
            return False
    if source.get('source') == 'opencode' and (not isinstance(locator, dict) or locator.get('kind') != 'document'):
        if not allowed_database(path, selection):
            return False
    if (directory or source.get('source') in ('opencode','deepseek')) and not project_allowed(directory, selection):
        return False
    uploads = (Path(vault)/'.knowledge_uploads/originals').resolve()
    return path.is_relative_to(uploads) or allowed_source(path, selection)


def model_state(state, selection, vault):
    # Keep this key aligned with fields read by permitted_source. The cache is
    # local to this snapshot: later queries and request guards recheck policy.
    policy_fields=('source','path','cwd','project_id','project','source_locator','source_locators')
    decisions={}
    def admitted(source):
        policy={field:source.get(field) for field in policy_fields}
        # permitted_source ignores non-absolute project/cwd labels. They must
        # not split otherwise identical file policy decisions within this call.
        for field in ('cwd','project_id','project'):
            value=policy[field]
            if not isinstance(value,str) or not Path(value).is_absolute():policy[field]=None
        key=json.dumps(policy,sort_keys=True)
        if key not in decisions:decisions[key]=permitted_source(source,selection,vault)
        return decisions[key]
    permitted = {identity for identity, source in state.get('sources', {}).items()
                 if admitted(source)}
    def supported(record):
        ids = record.get('source_ids', [])
        return bool(ids) and set(ids).issubset(permitted)
    result = copy.deepcopy(state)
    result['sources'] = {k:v for k,v in result.get('sources', {}).items() if k in permitted}
    result['cards'] = {k:v for k,v in result.get('cards', {}).items() if supported(v)}
    for field in ('lessons','lesson_history','personal_facts','preferences','history','records_history',
                  'project_observations','project_observation_history'):
        if field in result: result[field] = [r for r in result[field] if supported(r)]
    result['summaries'] = {k:v for k,v in result.get('summaries', {}).items()
        if all(supported(r) for r in ([v['project']] if v.get('project') else []) +
               [r for field in ('lessons','personal_facts','preferences','history') for r in v.get(field,[])])}
    return result


def guard_request(vault, expected_hash, sources):
    if selection_hash(vault) != expected_hash:
        raise ValueError('Privacy rules changed; restart the import')
    selection = load_sources(vault)
    from selfos.sources.adapters import verified_inputs
    sources = verified_inputs(vault, sources, selection)
    if any(not permitted_source(source, selection, vault) for source in sources):
        raise ValueError('Request contains an excluded or unavailable source')


def privacy_status(vault, root):
    from selfos.providers.settings import public_config
    state_path = Path(vault)/'.knowledge_pipeline.json'
    state = json.loads(state_path.read_text(encoding='utf-8')) if state_path.exists() else {}
    selection = load_sources(vault)
    withheld = sum(not permitted_source(s, selection, vault) for s in state.get('sources',{}).values())
    config = public_config(root)
    return {'selection':selection,'withheld_sources':withheld,
            'destination':{k:config.get(k,'') for k in ('provider','base_url','model')}}
