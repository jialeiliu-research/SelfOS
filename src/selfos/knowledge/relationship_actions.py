"""Strict immutable relationship actions and provenance-preserving review."""
import copy
from datetime import datetime,timezone,timedelta
import re
import uuid

from selfos.knowledge.identity import digest
from selfos.knowledge.relationship_identity import endpoint,is_hash,validate_endpoint,resolve_from_index

from selfos.knowledge.relationship_edges import TYPES,ORIGINS,SYMMETRIC,edge_key,make_edge,validate_edge
OPERATIONS=('add','remove','accept','reject','undo')

def _identity(value):return isinstance(value,str) and re.fullmatch('[a-f0-9]{32}',value) is not None


def validate_ledger(value):
    if (not isinstance(value,dict) or set(value)!={'version','actions','receipts'} or type(value['version']) is not int or value['version']!=1
            or not isinstance(value['actions'],list) or len(value['actions'])>5000 or not isinstance(value['receipts'],dict) or len(value['receipts'])>5000):
        raise ValueError('Invalid relationship ledger')
    known=set();edges=set()
    for action in value['actions']:
        keys={'id','at','operation','origin','edge','target','dependencies'}
        if (not isinstance(action,dict) or set(action)!=keys or not _identity(action['id']) or action['id'] in known
                or action['operation'] not in OPERATIONS or action['origin'] not in ORIGINS
                or not isinstance(action['dependencies'],list) or len(action['dependencies'])>32
                or any(not _identity(dependency) for dependency in action['dependencies'])
                or len(set(action['dependencies']))!=len(action['dependencies']) or any(dependency not in known for dependency in action['dependencies'])):
            raise ValueError('Invalid relationship action')
        try:
            instant=datetime.fromisoformat(action['at'].replace('Z','+00:00'))
            if instant.utcoffset()!=timedelta(0):raise ValueError()
        except (ValueError,TypeError,AttributeError):raise ValueError('Invalid relationship action time') from None
        operation=action['operation']
        if operation=='add' or operation=='reject' and action['edge'] is not None:
            validate_edge(action['edge'])
            if action['target'] is not None or action['origin']!=('user' if operation=='reject' else action['edge']['origin']):
                raise ValueError('Invalid relationship creation')
            edges.add(action['edge']['id'])
        else:
            if action['edge'] is not None or action['origin']!='user':raise ValueError('Invalid relationship review')
            if operation=='undo':
                if not _identity(action['target']) or action['target'] not in known or any(previous['id']==action['target'] and previous['operation']=='undo' for previous in value['actions'][:len(known)]):
                    raise ValueError('Invalid relationship undo target')
            elif not is_hash(action['target']) or action['target'] not in edges:raise ValueError('Invalid relationship review target')
        known.add(action['id'])
    for request,receipt in value['receipts'].items():
        if (not isinstance(request,str) or not re.fullmatch('[A-Za-z0-9_-]{16,80}',request) or not isinstance(receipt,dict)
                or set(receipt)!={'fingerprint','action_id','backup_id'} or not is_hash(receipt['fingerprint']) or receipt['action_id'] not in known
                or not isinstance(receipt['backup_id'],str) or not re.fullmatch('[0-9]{8}T[0-9]{6}-[a-f0-9]{12}',receipt['backup_id'])):
            raise ValueError('Invalid relationship receipt')
    _validate_history(value['actions'])
    return value


def replay_actions(ledger):
    validate_ledger(ledger)
    return _replay(ledger['actions'])


def _advance(action,links,*,clone):
    if action['edge'] is not None:
        edge=copy.deepcopy(action['edge']) if clone else action['edge'];identity=edge['id']
        links[identity]=dict(edge=edge,status='rejected' if action['operation']=='reject' else 'proposed' if edge['origin']=='model' else 'active',action_id=action['id'])
    elif action['target'] in links:
        links[action['target']].update(status={'accept':'accepted','reject':'rejected','remove':'removed'}[action['operation']],action_id=action['id'])


def _replay(actions,*,clone=True):
    undone={action['target'] for action in actions if action['operation']=='undo'}
    links={}
    for action in actions:
        if action['id'] in undone or action['operation']=='undo':continue
        _advance(action,links,clone=clone)
    return list(links.values())


def _validate_history(actions):
    prefix=[];links={}
    for action in actions:
        operation=action['operation']
        if operation=='undo':
            undone={item['target'] for item in prefix if item['operation']=='undo'}
            if action['target'] in undone or action['dependencies']:
                raise ValueError('Invalid relationship undo history')
            if any(action['target'] in item['dependencies'] and item['id'] not in undone for item in prefix):
                raise ValueError('Undo dependent relationship actions first')
        elif action['edge'] is None:
            previous=links.get(action['target'])
            if (previous is None or previous['status'] in ('removed','rejected')
                    or action['dependencies']!=[previous['action_id']]
                    or operation=='accept' and previous['status']!='proposed'):
                raise ValueError('Invalid relationship review history')
        elif operation=='reject' and action['edge']['origin']!='structural':
            raise ValueError('Only structural evidence can be rejected without an existing action')
        elif action['edge'] is not None:
            previous=links.get(action['edge']['id'])
            if previous is not None:
                if (operation!='add' or action['origin']!='user' or previous['status'] not in ('removed','rejected')
                        or action['dependencies']!=[previous['action_id']]):
                    raise ValueError('Relationship already exists or was rejected')
            elif action['dependencies']:
                prior={link['action_id']:link for link in links.values()}
                if (action['origin']!='user' or operation!='add'
                        or any(dependency not in prior or prior[dependency]['status'] not in ('removed','rejected')
                               or prior[dependency]['edge']['type']!=action['edge']['type'] for dependency in action['dependencies'])):
                    raise ValueError('Invalid relationship readdition dependency')
        prefix.append(action)
        if operation=='undo':
            links={link['edge']['id']:link for link in _replay(prefix,clone=False)}
        else:
            _advance(action,links,clone=False)


def _equivalent(edge,other,records):
    if edge['type']!=other['type']:return False
    records=records.resolution_index if records.resolution_index is not None else records
    first=[resolve_from_index(edge[key],records) for key in ('from','to')]
    second=[resolve_from_index(other[key],records) for key in ('from','to')]
    if any(value['status']!='current' for value in first+second):return edge['id']==other['id']
    left=[value['id'] for value in first];right=[value['id'] for value in second]
    return sorted(left)==sorted(right) if edge['type'] in SYMMETRIC else left==right


def apply_action(ledger,request,records,*,origin='user'):
    validate_ledger(ledger)
    if not isinstance(request,dict) or request.get('operation') not in OPERATIONS or origin not in ('user','model'):
        raise ValueError('Invalid relationship request')
    operation=request['operation'];result=copy.deepcopy(ledger);links=replay_actions(ledger);edge=None;target=None;dependencies=[]
    if operation=='add':
        if set(request)!={'operation','from_id','to_id','type','note'}:raise ValueError('Invalid relationship creation fields')
        first,second=request['from_id'],request['to_id']
        if first==second or first not in records or second not in records:raise ValueError('Invalid relationship records')
        edge=make_edge(request['type'],endpoint(*records[first]),endpoint(*records[second]),origin=origin,note=request['note'])
        for link in links:
            if _equivalent(edge,link['edge'],records):
                if origin=='model' or link['status'] not in ('removed','rejected'):raise ValueError('Relationship already exists or was rejected')
                dependencies.append(link['action_id'])
    elif operation=='reject' and set(request)=={'operation','edge'}:
        if origin!='user':raise ValueError('Only users can reject structural relationships')
        from selfos.knowledge.relationship_structure import structural_links_from_index
        candidate=validate_edge(request['edge'])
        resolved=resolve_from_index(candidate['from'],records)
        if resolved['status']!='current':raise ValueError('Structural relationship unavailable')
        edge=next((link for link in structural_links_from_index(records,identity=resolved['id']) if link==candidate),None)
        if edge is None or any(_equivalent(edge,link['edge'],records) for link in links):
            raise ValueError('Structural relationship unavailable or already rejected')
    else:
        if origin!='user' or set(request)!={'operation','target'}:raise ValueError('Invalid relationship review fields')
        target=request['target']
        if operation=='undo':
            undone={action['target'] for action in ledger['actions'] if action['operation']=='undo'}
            previous=next((action for action in ledger['actions'] if action['id']==target and action['operation']!='undo' and action['id'] not in undone),None)
            if previous is None:raise ValueError('Relationship action unavailable')
            if any(target in action['dependencies'] and action['id'] not in undone for action in ledger['actions']):
                raise ValueError('Undo dependent relationship actions first')
        else:
            previous=next((link for link in links if link['edge']['id']==target),None)
            if previous is None or previous['status'] in ('removed','rejected'):raise ValueError('Relationship unavailable')
            if operation=='accept' and (previous['status']!='proposed' or previous['edge']['origin']!='model'):
                raise ValueError('Only model suggestions require acceptance')
            dependencies.append(previous['action_id'])
    result['actions'].append(dict(id=uuid.uuid4().hex,at=datetime.now(timezone.utc).isoformat().replace('+00:00','Z'),
        operation=operation,origin=origin,edge=edge,target=target,dependencies=dependencies))
    return validate_ledger(result)
