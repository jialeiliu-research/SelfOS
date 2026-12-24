"""Conservative portable action pruning with retained dependency closure."""
import copy
import base64
import json
from selfos.knowledge.relationships import record_index,validate_ledger
from selfos.knowledge.relationship_identity import resolve_from_index
from selfos.knowledge.corrections import apply_corrections,_entries
from selfos.knowledge.identity import record_version
from selfos.app.privacy import model_state
from selfos.sources.selection import load_sources


class RelationshipHistoryPrivacyError(ValueError):
    code='privacy_relationship_history'
    def __init__(self):
        super().__init__('Privacy exclusions omit connections; export without audit history or backups')


def validate_backup_privacy(vault,state,corrections,raw):
    from selfos.storage.relationships import NAME,MAX_BYTES
    manifest=json.loads(raw)
    entry=manifest.get(NAME) if isinstance(manifest,dict) else None
    if entry is None:return
    if not isinstance(entry,dict):raise ValueError('Invalid relationship backup manifest')
    before=entry.get('before')
    if before is None:return
    if not isinstance(before,str) or len(before)>((MAX_BYTES+2)//3)*4:raise ValueError('Relationship backup exceeds its byte limit')
    history=validate_ledger(json.loads(base64.b64decode(before,validate=True)))
    if portable_relationships(vault,state,corrections,history)!=history:raise RelationshipHistoryPrivacyError()


def portable_relationships(vault,state,corrections,ledger):
    validate_ledger(ledger)
    permitted=model_state(apply_corrections(state,corrections),load_sources(vault),vault)
    visible=record_index(permitted,dict(version=1,actions=[]))
    sources=set(permitted.get('sources',{}));allowed=set()
    def remember(category,record):
        queue=[(record,0)];seen=set()
        while queue:
            current,depth=queue.pop()
            if not isinstance(current,dict) or id(current) in seen:continue
            seen.add(id(current));ids=current.get('source_ids',[])
            if ids and set(ids)<=sources:allowed.add((category,record_version(category,current)))
            if depth<8:queue.extend((value,depth+1) for value in current.get('original_records',[])[:256])
    for category,record in _entries(state):remember(category,record)
    for action in corrections.get('actions',[]):
        for record in action['originals']:remember(action['category'],record)
    def admitted(anchor):
        return (anchor['category'],anchor['version']) in allowed or resolve_from_index(anchor,visible)['status']=='current'
    result=dict(version=1,actions=[],receipts={});known=set();edges=set()
    for action in ledger['actions']:
        if any(dependency not in known for dependency in action['dependencies']):continue
        edge=action['edge']
        if edge is not None:
            if not all(admitted(edge[key]) for key in ('from','to')):continue
            edges.add(edge['id'])
        elif action['target'] not in (known if action['operation']=='undo' else edges):continue
        result['actions'].append(copy.deepcopy(action));known.add(action['id'])
    result['receipts']={key:copy.deepcopy(receipt) for key,receipt in ledger['receipts'].items() if receipt['action_id'] in known}
    return validate_ledger(result)
