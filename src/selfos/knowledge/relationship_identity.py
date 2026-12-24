"""Exact and explicit source-lineage identity for relationship endpoints."""
import copy
import re

from selfos.knowledge.identity import digest, record_version, resolve_project_alias
from selfos.knowledge.corrections import apply_corrections, _entries, _signatures

CATEGORIES=('projects','lessons','personal_facts','preferences','history')


def is_hash(value):
    return isinstance(value,str) and re.fullmatch('[a-f0-9]{64}',value) is not None


def effective_category(category,record):
    return record.get('original_category',category) if category=='history' and record.get('original_category') in CATEGORIES else category


def _project(record):
    value=record.get('scope') if record.get('scope_type')=='project' else record.get('project_id')
    return value if isinstance(value,str) and value else None


def endpoint(category,record):
    if category not in CATEGORIES or not isinstance(record,dict):raise ValueError('Invalid relationship record')
    record=copy.deepcopy(record)
    if category in ('personal_facts','preferences') or record.get('original_category') in ('personal_facts','preferences'):
        from selfos.knowledge.scopes import normalize_scope
        normalize_scope(record)
    sources=record.get('source_ids',[])
    if not isinstance(sources,list) or any(not isinstance(value,str) for value in sources):raise ValueError('Invalid relationship sources')
    project=_project(record)
    content=[category,record.get('key'),record.get('value'),record.get('text'),record.get('intent'),record.get('domain'),
             record.get('scope_type'),None if project else record.get('scope')]
    return dict(category=category,version=record_version(category,record),source_tokens=sorted(_signatures(record))[:256],
                project_token=None if project is None else digest(project),content_token=digest(content))


def validate_endpoint(value):
    keys={'category','version','source_tokens','project_token','content_token'}
    if (not isinstance(value,dict) or set(value)!=keys or value['category'] not in CATEGORIES
            or not is_hash(value['version']) or not is_hash(value['content_token'])
            or value['project_token'] is not None and not is_hash(value['project_token'])
            or not isinstance(value['source_tokens'],list) or len(value['source_tokens'])>256
            or any(not is_hash(token) for token in value['source_tokens'])
            or len(set(value['source_tokens']))!=len(value['source_tokens'])):
        raise ValueError('Invalid relationship endpoint')
    return value


def _versions(category,record):
    found=set();queue=[(record,0)];seen=set()
    while queue:
        current,depth=queue.pop()
        if not isinstance(current,dict) or id(current) in seen:continue
        seen.add(id(current));found.add(record_version(category,current))
        originals=current.get('original_records',[])
        if isinstance(originals,list) and depth<8:queue.extend((value,depth+1) for value in originals[:256])
    return found


class RecordIndex(dict):
    """Current records plus the alias/deletion context needed for safe rebinding."""
    def __init__(self,*args,aliases=None,sources=None,deleted=None,resolution_index=None,hidden_versions=None,**kwargs):
        super().__init__(*args,**kwargs)
        self.aliases=aliases or {};self.sources=sources or {};self.deleted=deleted or set()
        self.resolution_index=resolution_index;self.hidden_versions=hidden_versions or set()


def record_index(state,corrections):
    corrected=apply_corrections(state,corrections)
    index=RecordIndex(aliases=corrected.get('project_aliases',{}),sources=corrected.get('sources',{}))
    for category,record in _entries(corrected):
        index.setdefault(record_version(category,record),(category,record))
    for action in corrections.get('actions',[]):
        if action.get('active',True) and action.get('action')=='delete':
            category=action['category']
            for record in action['originals']:
                index.deleted.update((category,version) for version in _versions(category,record))
                if category=='projects' and _project(record):index.deleted.add(('project_token',digest(_project(record))))
    return index


def _project_matches(token,record,index):
    project=_project(record)
    if project is None:return token is None
    current=resolve_project_alias(project,index.aliases)
    return token in (digest(project),digest(current)) or any(digest(alias)==token and resolve_project_alias(alias,index.aliases)==current for alias in index.aliases)


def resolve_from_index(anchor,index):
    validate_endpoint(anchor)
    if index.resolution_index is not None:
        if (anchor['category'],anchor['version']) in index.hidden_versions:
            return dict(status='hidden')
        resolved=resolve_from_index(anchor,index.resolution_index)
        if resolved['status']=='current' and resolved['id'] not in index:
            return dict(status='hidden')
        if resolved['status']=='ambiguous':
            visible=RecordIndex(index,aliases=index.resolution_index.aliases,sources=index.sources)
            if resolve_from_index(anchor,visible)['status']=='unavailable':return dict(status='hidden')
        return resolved
    if (anchor['category'],anchor['version']) in index.deleted or ('project_token',anchor['project_token']) in index.deleted:
        return dict(status='deleted')
    direct=index.get(anchor['version'])
    if direct is not None and anchor['category'] in (direct[0],effective_category(*direct)):
        return dict(status='current',id=anchor['version'],category=direct[0])
    matches=[]
    for identity,(category,record) in index.items():
        effective=effective_category(category,record)
        if anchor['category'] not in (category,effective):continue
        exact=anchor['version'] in _versions(anchor['category'],record)
        project=anchor['project_token'] is not None and _project_matches(anchor['project_token'],record,index)
        current=endpoint(anchor['category'],record)
        growth=(bool(anchor['source_tokens']) and set(anchor['source_tokens'])<=set(current['source_tokens'])
                and current['content_token']==anchor['content_token']
                and (project if anchor['project_token'] is not None else current['project_token'] is None))
        if exact or growth or (anchor['category']=='projects' and project):matches.append((identity,category))
    if not matches:return dict(status='unavailable')
    if len(matches)>1:return dict(status='ambiguous')
    return dict(status='current',id=matches[0][0],category=matches[0][1])


def resolve_endpoint(anchor,state,corrections):
    return resolve_from_index(anchor,record_index(state,corrections))
