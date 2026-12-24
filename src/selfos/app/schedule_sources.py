"""Bounded fair scheduled previews; canonical receipts alone acknowledge work."""
import copy
import json
import hashlib
import uuid
from pathlib import Path

from selfos.app.budget import model_identity, read_budget
from selfos.app.harness_previews import _cached, _receipt, _session, prepare_native, resolve_native
from selfos.app.onboarding import _file_identity
from selfos.app.privacy import permitted_source
from selfos.knowledge.identity import digest
from selfos.knowledge.schedule_policy import validate_config
from selfos.knowledge.settings import limits, policy_hash
from selfos.sources.compaction import prepare_sessions, part_fingerprint
from selfos.sources.conversations import extract_conversations
from selfos.sources.schedule_discovery import DirectoryCursor
from selfos.sources.selection import allowed_source, load_sources, source_entries, validate_selection
from selfos.storage.schedule import load_schedule, read_auxiliary, write_auxiliary
from selfos.storage.settings import load_settings

PREVIEW_BYTES = 2*1024*1024


def _canonical(vault):
    path = Path(vault).resolve()/'.knowledge_pipeline.json'
    if not path.resolve().is_relative_to(Path(vault).resolve()): raise ValueError('Knowledge state escapes vault')
    if not path.exists(): return {}
    with path.open('rb') as stream: raw = stream.read(64*1024*1024+1)
    if len(raw)>64*1024*1024: raise ValueError('Knowledge state exceeds scheduled read allowance')
    value = json.loads(raw)
    if not isinstance(value,dict): raise ValueError('Invalid knowledge state')
    return value


def _selection(selection, entries):
    def contains(path):
        return any(Path(path).is_relative_to(Path(entry['path'])) for entry in entries)
    return validate_selection({**selection, 'version':2, 'entries':entries,
        'roots':[entry['path'] for entry in entries if entry['kind']=='directory'],
        'exclusions':[path for path in selection['exclusions'] if contains(path)],
        'privacy_exclusions':[path for path in selection.get('privacy_exclusions',[]) if contains(path)]})


def _identity(path, selection):
    path = Path(path)
    if not path.is_absolute() or not allowed_source(path, selection): raise ValueError('Scheduled source changed or excluded')
    if any(parent.is_symlink() or (hasattr(parent,'is_junction') and parent.is_junction()) for parent in (path,*path.parents)):
        raise ValueError('Scheduled source changed to a link')
    return _file_identity(path)


def _parts(vault, paths, settings, selection, aliases, cancel):
    messages=extract_conversations([Path(path) for path in paths], cancel=cancel, max_file_bytes=8*1024*1024)
    messages=[message for message in messages if permitted_source(message,selection,vault)]
    return prepare_sessions(messages,max_chars=limits(settings)['session_chars'],aliases=aliases,cancel=cancel)


def _completed(state, part, policy, aliases, selection, vault):
    receipt=_receipt(part,policy,aliases)
    full={**receipt,'fingerprint':hashlib.sha256((part['fingerprint']+policy).encode()).hexdigest()}
    if _cached(state,receipt) or _cached(state,full): return True
    # Copied local conversations keep content-derived IDs. Only restore the
    # already permitted canonical path; all semantic fields must still hash identically.
    messages=[]
    for message in part['messages']:
        known=state.get('sources',{}).get(message['id'])
        if not isinstance(known,dict) or not permitted_source(known,selection,vault): return False
        messages.append({**message,'path':known['path']})
    normalized={**part,'messages':messages,'fingerprint':part_fingerprint(messages)}
    receipt=_receipt(normalized,policy,aliases)
    full={**receipt,'fingerprint':hashlib.sha256((normalized['fingerprint']+policy).encode()).hexdigest()}
    return _cached(state,receipt) or _cached(state,full)


class ScheduleSources:
    """Keep live directory iterators between ticks, including bounded offset replay."""
    def __init__(self, vault):
        self.vault=Path(vault).resolve(); self.cursor=None; self.signature=None; self.pending=[]; self.turn=0;self.attempts={}

    def __enter__(self): return self
    def __exit__(self,*args): self.close()
    def close(self):
        if self.cursor is not None: self.cursor.close()
        self.cursor=None

    def _save(self):
        write_auxiliary(self.vault,'discovery.json',dict(version=1,signature=self.signature,
            cursor=self.cursor.state(),pending=self.pending,turn=self.turn,attempts=self.attempts))

    def prepare(self, config, *, cancel=lambda:False):
        # Disabled means no discovery, source body reads, previews or model calls.
        if not config.get('enabled'):
            validate_config(config,config.get('entries',[]))
            return dict(status='disabled',sessions=[])
        selection=load_sources(self.vault)
        config=validate_config(config,source_entries(selection))
        settings=load_settings(self.vault); policy=policy_hash(settings)
        narrowed=_selection(selection,config['entries'])
        signature=digest([narrowed,policy])
        if self.cursor is None or self.signature!=signature:
            self.close(); saved=read_auxiliary(self.vault,'discovery.json')
            if saved is not None and (not isinstance(saved,dict) or set(saved)-{'version','signature','cursor','pending','turn','attempts'} or not {'version','signature','cursor','pending','turn'}<=set(saved) or type(saved['version']) is not int or saved['version']!=1):
                raise ValueError('Invalid scheduled discovery state')
            active=saved if saved is not None and saved['signature']==signature else None
            self.pending=[] if active is None else active['pending']
            self.turn=0 if active is None else active['turn']
            self.attempts={} if active is None else active.get('attempts',{})
            if (not isinstance(self.attempts,dict) or len(self.attempts)>64
                    or any(not isinstance(key,str) or len(key)!=64 or any(char not in '0123456789abcdef' for char in key)
                           or type(value) is not int or not 0<=value<=1000000000 for key,value in self.attempts.items())):
                raise ValueError('Invalid scheduled part attempts')
            if (not isinstance(self.pending,list) or len(self.pending)>2 or any(not isinstance(path,str) or not Path(path).is_absolute() or not allowed_source(path,narrowed) for path in self.pending)
                    or type(self.turn) is not int or not 0<=self.turn<=1000000000):
                raise ValueError('Invalid scheduled pending sources')
            self.cursor=DirectoryCursor(narrowed,None if active is None else active['cursor']); self.signature=signature
        if cancel(): return dict(status='stopped',sessions=[])
        warnings=[]
        native=[entry for entry in config['entries'] if entry['kind'] in ('opencode_database','deepseek_directory')]
        choices=([None] if narrowed['roots'] else [])+native
        choice=choices[self.turn % len(choices)]
        self.turn=(self.turn+1) % 1000000000
        if choice is not None:
            preview=prepare_native(self.vault,choice,cancel=cancel)
            self._save()
            if not preview['sessions']: return dict(status='indexing' if preview['pending'] else 'empty',sessions=[])
            work=dict(kind='native',native_id=preview['id'],sessions=preview['sessions'],source_files=[])
        else:
            # Alternate pending retries with discovery. Failed work is retained,
            # but cannot monopolize the bounded source slots on every admission.
            if not self.pending or (self.turn//len(choices))%2:
                if not self.cursor.frames:
                    self.cursor.close(); self.cursor=DirectoryCursor(narrowed)
                batch=self.cursor.next_batch(); self.pending=batch['files']
                warnings=[{'code':warning['code']} for warning in batch['warnings']]
            canonical=_canonical(self.vault); aliases=canonical.get('project_aliases',{})
            chosen=[]; identities=[]; remaining=[]; seen=set()
            for path in self.pending:
                if cancel(): break
                try:
                    if not Path(path).is_file() or Path(path).stat().st_size>8*1024*1024:
                        warnings.append(dict(code='unavailable_or_oversize')); continue
                except OSError:
                    warnings.append(dict(code='unavailable_or_oversize')); continue
                identity=_identity(path,narrowed)
                parts=_parts(self.vault,[path],settings,selection,aliases,cancel)
                if identity!=_identity(path,narrowed): raise ValueError('Scheduled source changed while reading')
                eligible=[part for part in parts if not _completed(canonical,part,policy,aliases,selection,self.vault)]
                if eligible:
                    attempt_key=digest([path,[part['fingerprint'] for part in eligible]])
                    offset=self.attempts.get(attempt_key,0)%len(eligible)
                    eligible=eligible[offset:]+eligible[:offset]
                    remaining.append(path); identities.append(identity)
                    added=0
                    for part in eligible:
                        token=digest([part['project_id'],part['session_id'],part['part'],
                            [{key:value for key,value in message.items() if key!='path'} for message in part['messages']]])
                        if token not in seen and len(chosen)<2:
                            chosen.append(_session(part));seen.add(token);added+=1
                    if added:
                        self.attempts.pop(attempt_key,None)
                        self.attempts[attempt_key]=(offset+added)%len(eligible)
                        while len(self.attempts)>64:self.attempts.pop(next(iter(self.attempts)))
            if not cancel(): self.pending=remaining
            self._save()
            if cancel(): return dict(status='stopped',sessions=[])
            if not chosen: return dict(status='indexing' if self.cursor.frames else 'empty',sessions=[],warnings=warnings[:10])
            work=dict(kind='local',native_id=None,sessions=chosen,source_files=identities)
        work.update(version=1,id=uuid.uuid4().hex,status='ready',entries=copy.deepcopy(config['entries']),
            selection_hash=digest(selection),policy_hash=policy,model_identity=model_identity(self.vault.parent),
            max_requests=min(config['max_requests'],read_budget(self.vault,self.vault.parent)['max_requests']),warnings=warnings[:10])
        guard_preview(self.vault,work)
        write_auxiliary(self.vault,'previews/'+work['id']+'.json',work,limit=PREVIEW_BYTES)
        return work


def guard_preview(vault, work):
    selection=load_sources(vault); settings=load_settings(vault)
    current=load_schedule(vault)['config']
    # Disabling stops future starts; an active job still uses the separate Stop action.
    if (digest(selection)!=work['selection_hash'] or policy_hash(settings)!=work['policy_hash']
            or model_identity(Path(vault).resolve().parent)!=work['model_identity']
            or current['entries']!=work['entries']
            or min(current['max_requests'],read_budget(vault,Path(vault).resolve().parent)['max_requests'])!=work['max_requests']):
        raise ValueError('Scheduled settings changed; prepare new work')
    narrowed=_selection(selection,work['entries'])
    for identity in work['source_files']:
        if _identity(identity['path'],narrowed)!=identity: raise ValueError('Scheduled source changed')
    if work['kind']=='native': resolve_native(vault,work['native_id'])


def resolve_preview(vault, identity):
    work=read_auxiliary(vault,'previews/'+identity+'.json',limit=PREVIEW_BYTES)
    keys={'version','id','status','kind','native_id','sessions','source_files','entries','selection_hash','policy_hash','model_identity','max_requests','warnings'}
    if (not isinstance(work,dict) or set(work)!=keys or type(work['version']) is not int or work['version']!=1 or work['id']!=identity or work['status']!='ready'
            or work['kind'] not in ('local','native') or not isinstance(work['sessions'],list) or not 1<=len(work['sessions'])<=2
            or not isinstance(work['source_files'],list) or len(work['source_files'])>2
            or type(work['max_requests']) is not int or not 1<=work['max_requests']<=12
            or not isinstance(work['warnings'],list) or len(work['warnings'])>10
            or any(not isinstance(warning,dict) or set(warning)!={'code'} or not isinstance(warning['code'],str) or not 1<=len(warning['code'])<=128 for warning in work['warnings'])
            or any(not isinstance(part,dict) for part in work['sessions'])
            or len({digest(part) for part in work['sessions']})!=len(work['sessions'])
            or any(not isinstance(value,dict) or not isinstance(value.get('path'),str) for value in work['source_files'])):
        raise ValueError('Invalid scheduled preview')
    guard_preview(vault,work)
    if work['kind']=='native':
        if work['source_files'] or resolve_native(vault,work['native_id'])['sessions']!=work['sessions']:
            raise ValueError('Scheduled native material changed')
    else:
        if work['native_id'] is not None or not work['source_files']: raise ValueError('Invalid scheduled local sources')
        selection=load_sources(vault); canonical=_canonical(vault)
        expected=[_session(part) for value in work['source_files']
            for part in _parts(vault,[value['path']],load_settings(vault),selection,canonical.get('project_aliases',{}),lambda:False)]
        if any(part not in expected for part in work['sessions']): raise ValueError('Scheduled preview material changed')
    return work


def execute_preview(vault, identity, **kwargs):
    work=resolve_preview(vault,identity)
    from selfos.app.knowledge import run_knowledge
    options=dict(request_cap=work['max_requests'],input_guard=lambda:guard_preview(vault,work),**kwargs)
    if work['kind']=='native':
        from selfos.app.harness_imports import organize_native
        return organize_native(vault,work['native_id'],**options)
    return run_knowledge(vault,roots=[],selected_sessions=work['sessions'],request_id=identity,**options)
