"""Explicit suggestions over sealed, permitted retained knowledge."""
import json
import re
import uuid
from pathlib import Path
from datetime import datetime,timezone

from selfos.app.relationship_snapshot import relationship_snapshot as _snapshot
from selfos.knowledge.identity import digest
from selfos.knowledge.relationships import apply_action
from selfos.storage.files import _locked,_atomic_write
from selfos.storage.usage import _path,_read,RequestUsage,request_usage_scope
from selfos.storage.relationships import encode_relationships,NAME
from selfos.storage.transactions import recover
from selfos.sources.selection import policy_lock
from selfos.knowledge.relationship_suggestions import select_candidates,validate_proposals
from selfos.knowledge.relationship_identity import is_hash


def validate_journal(value,identity):
    base={'version','record_id','revision','model','phase'}
    if (not isinstance(value,dict) or set(value)-base-{'source_seal','actions','result'} or not base.issubset(value)
            or type(value['version']) is not int or value['version']!=1 or value['record_id']!=identity
            or not is_hash(value['revision']) or value['model'] is not None and not is_hash(value['model'])
            or value['phase'] not in ('pending','failed','ready','done')
            or value.get('source_seal') is not None and not is_hash(value['source_seal'])):
        raise ValueError('Invalid suggestion request journal')
    if value['phase']=='ready' and 'actions' not in value:raise ValueError('Suggestion journal has no prepared actions')
    if 'actions' in value:
        actions=value['actions'];seen=set()
        if not isinstance(actions,list) or len(actions)>5:raise ValueError('Invalid prepared suggestion count')
        for action in actions:
            if (not isinstance(action,dict) or set(action)!={'operation','from_id','to_id','type','note'}
                    or action['operation']!='add' or action['from_id']!=identity or not is_hash(action['to_id'])
                    or action['to_id']==identity or not isinstance(action['type'],str)
                    or action['type'] not in ('related_to','derived_from','applies_to')
                    or not isinstance(action['note'],str) or not action['note'].strip() or len(action['note'])>400):
                raise ValueError('Invalid prepared suggestion')
            key=(action['to_id'],action['type'])
            if key in seen:raise ValueError('Duplicate prepared suggestion')
            seen.add(key)
    if value['phase']=='done':
        result=value.get('result')
        if (not isinstance(result,dict) or set(result)!={'ok','action_id','backup_id'} or result['ok'] is not True
                or result['action_id'] is not None and (not isinstance(result['action_id'],str) or not re.fullmatch('[a-f0-9]{32}',result['action_id']))
                or result['backup_id'] is not None and (not isinstance(result['backup_id'],str) or not re.fullmatch('[0-9]{8}T[0-9]{6}-[a-f0-9]{12}',result['backup_id']))
                or (result['action_id'] is None)!=(result['backup_id'] is None)):
            raise ValueError('Invalid suggestion result journal')
    elif 'result' in value:raise ValueError('Unfinished suggestion has a result')
    return value


def source_signature(vault,sources):
    result=[]
    for source in sources:
        path=Path(source['path']);path=(path if path.is_absolute() else vault/path).resolve();stat=path.stat()
        result.append((str(path),stat.st_dev,stat.st_ino,stat.st_size,stat.st_mtime_ns,stat.st_ctime_ns))
    return digest(sorted(result))


def verify_documents(vault,sources):
    from selfos.sources.documents import document_text
    documents={source['path']:source for source in sources if source.get('source')=='uploaded_file'}
    size=0
    for source in documents.values():
        path=Path(source['path']);path=path if path.is_absolute() else vault/path
        size+=path.stat().st_size
        if size>32*1024*1024:raise ValueError('Suggestion original verification exceeds 32 MiB')
    for source in documents.values():document_text(vault,source)

def suggest_relationships(vault,config_root,identity,request_id,proposer=None,cancel=lambda:False,expected_revision=None):
    if not isinstance(request_id,str) or not re.fullmatch('[A-Za-z0-9_-]{16,80}',request_id):
        raise ValueError('Invalid suggestion request identity')
    vault=Path(vault).resolve()
    meter_id=digest(['relationship-suggestions',request_id])[:32]
    journal=_path(vault,'.knowledge_relationship_requests/'+meter_id+'.json')
    def write(value): _atomic_write(journal,json.dumps(value,ensure_ascii=False).encode('utf-8'))
    def model_seal():
        if proposer is not None:return None
        from selfos.providers.settings import load_config
        return digest(load_config(config_root))
    model=model_seal()
    with _locked(vault),policy_lock(vault):
        recover(vault);snapshot=_snapshot(vault)
        if identity not in snapshot['records']:raise ValueError('Relationship record unavailable')
        saved=_read(journal,None,128*1024)
        if saved is not None or journal.exists():validate_journal(saved,identity)
        receipt=snapshot['ledger']['receipts'].get(request_id)
        if receipt:
            if receipt['fingerprint']!=digest(['suggest',identity,model]):
                raise ValueError('Repeated suggestion identity has different content')
            result=dict(ok=True,action_id=receipt['action_id'],backup_id=receipt['backup_id'])
            saved=dict(version=1,record_id=identity,revision=snapshot['revision'],model=model,phase='done',result=result)
            write(saved)
            return result
        if saved is not None or journal.exists():
            if saved.get('phase')=='done':
                if saved.get('result')!=dict(ok=True,action_id=None,backup_id=None):
                    raise ValueError('Suggestion publication was restored or its receipt is unavailable')
                return saved['result']
            if saved.get('phase')!='ready':raise ValueError('Suggestion request already attempted; use a new explicit request')
            if saved.get('revision')!=snapshot['revision'] or saved.get('model')!=model:
                raise ValueError('Suggestion snapshot changed')
        else:
            if expected_revision is not None and expected_revision!=snapshot['revision']:
                raise ValueError('Suggestion revision changed')
            candidates,mapping=select_candidates(snapshot['rows'],identity)
            saved=dict(version=1,record_id=identity,revision=snapshot['revision'],model=model,phase='pending')
            write(saved)
    candidates,mapping=select_candidates(snapshot['rows'],identity)
    originals=[];original_seal=None
    if proposer is None and candidates:
        source_ids=set()
        for original_id in mapping.values():
            ids=snapshot['records'][original_id][1].get('source_ids',[])
            if len(ids)>256:raise ValueError('Suggestion record exceeds its source anchor limit')
            source_ids.update(ids)
        originals=[snapshot['records'].sources[source] for source in sorted(source_ids)]
        original_seal=source_signature(vault,originals);verify_documents(vault,originals)
        if saved.get('source_seal') not in (None,original_seal):raise ValueError('Suggestion sources changed')
        saved['source_seal']=original_seal
        if saved['phase']=='pending':write(saved)
    def guard():
        if cancel():raise ValueError('Suggestion cancelled')
        if _snapshot(vault)['revision']!=saved['revision'] or model_seal()!=model:
            raise ValueError('Suggestion snapshot changed')
        if originals:
            from selfos.app.privacy import guard_request,selection_hash
            if source_signature(vault,originals)!=original_seal:raise ValueError('Suggestion sources changed')
            guard_request(vault,selection_hash(vault),originals)
    if saved['phase']!='ready':
        usage=RequestUsage(vault,meter_id,1)
        try:
            guard()
            if not candidates:actions=[]
            else:
                if proposer is None:
                    from selfos.providers.relationships import proposer_for
                    from selfos.app.privacy import request_scope,selection_hash,input_guard_scope
                    with request_usage_scope(usage),input_guard_scope(guard),request_scope(vault,selection_hash(vault),originals):
                        payload=proposer_for(config_root)(candidates)
                else:
                    ticket=usage.claim()
                    try:payload=proposer(candidates)
                    except Exception:
                        usage.fail(ticket);raise
                    usage.observe(ticket,{},'anthropic')
                guard();actions=validate_proposals(payload,mapping,identity)
            saved.update(phase='ready',actions=actions);write(saved)
        except Exception:
            saved.update(phase='failed');write(saved);raise
    with _locked(vault),policy_lock(vault):
        recover(vault);guard();current=_snapshot(vault);ledger=current['ledger']
        for action in saved['actions']:ledger=apply_action(ledger,action,current['records'],origin='model')
        if saved['actions']:
            from selfos.app.change_publication import publish_changes
            backup=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S')+'-'+uuid.uuid4().hex[:12]
            action_id=ledger['actions'][-1]['id']
            ledger['receipts'][request_id]=dict(fingerprint=digest(['suggest',identity,model]),action_id=action_id,backup_id=backup)
            publish_changes(vault,{NAME:encode_relationships(ledger)},backup,1,kind='relationship',action_id=action_id)
            result=dict(ok=True,action_id=action_id,backup_id=backup)
        else:result=dict(ok=True,action_id=None,backup_id=None)
        saved.update(phase='done',result=result);write(saved)
        return result
