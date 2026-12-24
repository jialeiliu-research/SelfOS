"""Fresh evidence resolution through permitted, semantically matching copies."""
import copy
from pathlib import Path

from selfos.sources.documents import SourceUnavailable
from selfos.sources.selection import validate_selection, allowed_database, project_allowed
from selfos.sources.opencode_database import resolve_database
from selfos.sources.opencode_records import opencode_metadata
from selfos.sources.opencode_records import METADATA_FIELDS
from selfos.storage.opencode_exports import resolve_export


def verify_source(vault, source, selection):
    if source.get('source') == 'deepseek':
        return _verify_deepseek(source, selection)
    if source.get('source') != 'opencode':
        return copy.deepcopy(source)
    metadata = opencode_metadata(source)
    selection = validate_selection({key: value for key, value in selection.items() if key != '_vault'})
    copies, matched = [], None
    for locator in metadata['source_locators']:
        path = Path(locator['path']).resolve()
        if any(path.is_relative_to(Path(rule)) for rule in selection['exclusions'] + selection.get('privacy_exclusions', [])):
            continue
        if not project_allowed(source.get('cwd'), selection):
            continue
        try:
            if locator['kind'] == 'database':
                if not allowed_database(path, selection):
                    continue
                resolved = resolve_database(locator, selection)
            else:
                originals = (Path(vault).resolve() / '.knowledge_uploads/originals').resolve()
                if not path.is_relative_to(originals):
                    continue
                resolved = resolve_export(vault, locator)
            semantic = ('id', 'timestamp', 'role', 'source', 'project_id', 'session_id', 'provenance',
                        'cwd', 'native_project_id', 'native_session_id', 'native_message_id')
            if any(resolved.get(key) != source.get(key) for key in semantic):
                continue
            if 'text' in source and (not isinstance(source['text'], str) or not source['text']
                                      or source['text'] not in resolved['text']):
                continue
            matched = matched or resolved
            copies.append(copy.deepcopy(locator))
        except (ValueError, OSError):
            continue
    if matched is None:
        raise SourceUnavailable('source_changed', 'No permitted unchanged OpenCode source copy is available')
    return {**matched, 'source_locator': copies[0], 'source_locators': copies, 'path': copies[0]['path']}


def verified_inputs(vault, sources, selection, *, cancel=lambda:False, max_text_bytes=None):
    if max_text_bytes is not None and (type(max_text_bytes) is not int or max_text_bytes<1):
        raise ValueError('Invalid source verification byte allowance')
    result = []
    total=0
    resolver = None
    for source in sources:
        if cancel():raise SourceUnavailable('cancelled','Source verification cancelled')
        if source.get('source') not in ('opencode', 'deepseek'):
            result.append(copy.deepcopy(source))
            continue
        if source.get('source') == 'deepseek':
            if resolver is None:
                from selfos.sources.deepseek_directory import DirectoryResolver
                resolver = DirectoryResolver({k:v for k,v in selection.items() if k != '_vault'},cancel=cancel)
            verified = _verify_deepseek(source, selection, resolver=resolver)
        else:
            verified = verify_source(vault, source, selection)
        fields = METADATA_FIELDS
        if source.get('source') == 'deepseek':
            from selfos.sources.deepseek_metadata import METADATA_FIELDS as fields
        item={**source, **({'text':verified['text']} if 'text' not in source else {}),
              **{key:copy.deepcopy(verified[key]) for key in fields if key in verified}}
        total+=len(item.get('text','').encode('utf-8'))
        if max_text_bytes is not None and total>max_text_bytes:
            raise SourceUnavailable('bounded_read','Source verification exceeds replay byte allowance')
        result.append(item)
    if cancel():raise SourceUnavailable('cancelled','Source verification cancelled')
    if resolver is not None:
        resolver.check()
    return result


def _verify_deepseek(source, selection, *, resolver=None):
    from selfos.sources.deepseek_metadata import deepseek_metadata, SEMANTIC_FIELDS
    from selfos.sources.deepseek_directory import resolve_directory
    metadata = deepseek_metadata(source)
    selection = validate_selection({k:v for k,v in selection.items() if k != '_vault'})
    if not project_allowed(metadata.get('cwd'),selection):
        raise SourceUnavailable('source_denied','DeepSeek project is excluded')
    matched, copies = None, []
    for locator in metadata['source_locators']:
        try:
            resolved = resolver.resolve(locator) if resolver is not None else resolve_directory(locator, selection)
            if any(resolved.get(k) != metadata[k] for k in SEMANTIC_FIELDS):
                continue
            if 'text' in source and (not isinstance(source['text'], str)
                    or not source['text'] or source['text'] not in resolved['text']):
                continue
            matched = matched or resolved
            copies.append(copy.deepcopy(locator))
        except (ValueError, OSError) as error:
            if isinstance(error,SourceUnavailable) and error.code=='cancelled':raise
            continue
    if matched is None:
        raise SourceUnavailable('source_changed', 'No permitted unchanged DeepSeek source copy is available')
    return {**matched, 'source_locator':copies[0], 'source_locators':copies, 'path':copies[0]['path']}
