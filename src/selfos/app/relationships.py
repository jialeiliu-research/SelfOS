"""Atomic, source-permitted relationship views and durable user actions."""
import re
import uuid
from datetime import datetime,timezone
from pathlib import Path

from selfos.app.relationship_snapshot import relationship_snapshot as _snapshot
from selfos.knowledge.identity import digest
from selfos.knowledge.relationships import apply_action,replay_actions
from selfos.knowledge.relationship_identity import resolve_from_index,is_hash
from selfos.knowledge.relationship_structure import structural_links_from_index
from selfos.storage.relationships import encode_relationships,NAME
from selfos.storage.files import _locked
from selfos.storage.transactions import recover


def validate_request(request):
    from selfos.knowledge.relationship_edges import TYPES,validate_edge
    common={'operation','revision','request_id'}
    if (not isinstance(request,dict) or not is_hash(request.get('revision')) or not isinstance(request.get('request_id'),str)
            or not re.fullmatch('[A-Za-z0-9_-]{16,80}',request['request_id'])):
        raise ValueError('Invalid relationship request identity')
    operation=request.get('operation')
    if operation=='suggest':
        if set(request)!=common|{'record'} or not is_hash(request['record']):
            raise ValueError('Invalid suggestion request')
    elif operation=='add':
        if (set(request)!=common|{'from_id','to_id','type','note'} or not is_hash(request['from_id']) or not is_hash(request['to_id'])
                or request['type'] not in TYPES or not isinstance(request['note'],str) or len(request['note'])>400):
            raise ValueError('Invalid relationship creation')
    elif operation=='reject' and set(request)==common|{'edge'}:
        if validate_edge(request['edge'])['origin']!='structural':raise ValueError('Invalid structural rejection')
    elif operation in ('remove','accept','reject','undo'):
        if (set(request)!=common|{'target'} or not isinstance(request['target'],str)
                or not re.fullmatch('[a-f0-9]{32}' if operation=='undo' else '[a-f0-9]{64}',request['target'])):
            raise ValueError('Invalid relationship review')
    else:raise ValueError('Invalid relationship operation')
    return request


def _resolved(edge,records):
    return [resolve_from_index(edge[key],records) for key in ('from','to')]


def _links(snapshot,identity):
    records=snapshot['records'];saved=replay_actions(snapshot['ledger']);result=[]
    suppressed=set()
    for link in saved:
        edge=link['edge'];ends=_resolved(edge,records)
        if any(end['status']=='hidden' for end in ends):continue
        if not any(end.get('id')==identity for end in ends):continue
        pair=[end.get('id') for end in ends]
        if all(end['status']=='current' for end in ends):
            from selfos.knowledge.relationship_actions import SYMMETRIC
            suppressed.add((edge['type'],tuple(sorted(pair) if edge['type'] in SYMMETRIC else pair)))
        result.append((edge,link['status'],link['action_id'],ends))
    for edge in structural_links_from_index(records,identity=identity):
        ends=_resolved(edge,records);pair=[end['id'] for end in ends]
        if (edge['type'],tuple(sorted(pair))) not in suppressed:result.append((edge,'active',None,ends))
    return result


def related_records(vault,identity,offset=0,limit=20):
    if not is_hash(identity) or type(offset) is not int or offset<0 or type(limit) is not int or not 1<=limit<=100:
        raise ValueError('Invalid relationship query')
    vault=Path(vault).resolve()
    with _locked(vault):
        recover(vault);snapshot=_snapshot(vault)
        if identity not in snapshot['records']:raise ValueError('Relationship record unavailable')
        items=[]
        for edge,status,action_id,ends in _links(snapshot,identity):
            item=dict(id=edge['id'],type=edge['type'],origin=edge['origin'],status=status,action_id=action_id)
            unavailable=next((end['status'] for end in ends if end['status']!='current'),None)
            if unavailable:
                item.update(availability=unavailable,reason_key='relationships.'+unavailable)
            elif ends[0]['id']==ends[1]['id']:
                item.update(availability='collapsed',reason_key='relationships.collapsed')
            else:
                target=next(end['id'] for end in ends if end['id']!=identity)
                item.update(availability='current',target=snapshot['rows'][target],note=edge['note'],source_ids=edge['source_ids'],
                    reason_key='relationships.'+edge['type'] if edge['origin']=='structural' else None)
                if edge['origin']=='structural':item['edge']=edge
            items.append(item)
        items.sort(key=lambda item:(item['status'] in ('removed','rejected'),item['id']))
        return dict(record_id=identity,revision=snapshot['revision'],items=items[offset:offset+limit],total=len(items),has_more=offset+limit<len(items))


def relationship_candidates(vault,identity,query='',offset=0,limit=20):
    if (not is_hash(identity) or not isinstance(query,str) or len(query)>160
            or type(offset) is not int or offset<0 or type(limit) is not int or not 1<=limit<=100):
        raise ValueError('Invalid relationship candidate query')
    vault=Path(vault).resolve()
    with _locked(vault):
        recover(vault);snapshot=_snapshot(vault)
        if identity not in snapshot['records']:raise ValueError('Relationship record unavailable')
        terms=query.casefold().split()
        rows=[row for key,row in snapshot['rows'].items() if key!=identity
              and all(term in (row['title']+' '+row['summary']).casefold() for term in terms)]
        rows.sort(key=lambda row:(row['title'].casefold(),row['id']))
        items=[{key:row[key] for key in ('id','category','title','summary')} for row in rows[offset:offset+limit]]
        for item in items:item['summary']=item['summary'][:400]
        return dict(record_id=identity,revision=snapshot['revision'],items=items,total=len(rows),has_more=offset+limit<len(rows))


def suggest_relationships(*args,**kwargs):
    from selfos.app.relationship_suggestions import suggest_relationships as suggest
    return suggest(*args,**kwargs)


def change_relationship(vault,request):
    validate_request(request)
    from selfos.sources.selection import policy_lock
    vault=Path(vault).resolve()
    with _locked(vault),policy_lock(vault):
        recover(vault);snapshot=_snapshot(vault);before=snapshot['ledger']
        fingerprint=digest({key:value for key,value in request.items() if key!='request_id'})
        receipt=before['receipts'].get(request['request_id'])
        if receipt:
            if receipt['fingerprint']!=fingerprint:raise ValueError('Repeated request identity has different content')
            return dict(ok=True,action_id=receipt['action_id'],backup_id=receipt['backup_id'])
        if request['revision']!=snapshot['revision']:raise ValueError('Relationship revision changed')
        action={key:value for key,value in request.items() if key not in ('revision','request_id')}
        if action.get('operation')=='accept':
            link=next((link for link in replay_actions(before) if link['edge']['id']==action.get('target')),None)
            ends=_resolved(link['edge'],snapshot['records']) if link else []
            if len(ends)!=2 or any(end['status']!='current' for end in ends) or ends[0]['id']==ends[1]['id']:
                raise ValueError('Suggestion endpoints unavailable')
        ledger=apply_action(before,action,snapshot['records'])
        backup=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S')+'-'+uuid.uuid4().hex[:12]
        action_id=ledger['actions'][-1]['id']
        ledger['receipts'][request['request_id']]=dict(fingerprint=fingerprint,action_id=action_id,backup_id=backup)
        content=encode_relationships(ledger)
        if _snapshot(vault)['revision']!=snapshot['revision']:raise ValueError('Knowledge or privacy changed')
        from selfos.app.change_publication import publish_changes
        publish_changes(vault,{NAME:content},backup,1,kind='relationship',action_id=action_id)
        return dict(ok=True,action_id=action_id,backup_id=backup)
