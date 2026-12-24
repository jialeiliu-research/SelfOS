'''Bounded native pages and original resolution for explicitly selected roots.'''
import copy
import uuid
import re
from pathlib import Path
from selfos.paths import canonical_path
from selfos.knowledge.identity import digest
from selfos.sources.selection import validate_selection,allowed_native,allowed_source,project_allowed
from selfos.sources.documents import SourceUnavailable
from selfos.sources.deepseek_generations import discover_generations,generation_version
from selfos.sources.deepseek_logs import read_log,read_header,PROFILE
from selfos.sources.deepseek_records import normalize_log
from selfos.sources.deepseek_catalog import advance_catalog,check_catalog

_LIMITS=dict(messages=2000,sessions=2,page_size=100)

def _limits(value):
    if value is not None and (not isinstance(value,dict) or set(value)-set(_LIMITS)):
        raise SourceUnavailable('invalid_source_request','Invalid DeepSeek page limits')
    result={**_LIMITS,**(value or {})}
    if any(type(v) is not int or not 1<=v<=_LIMITS[k] for k,v in result.items()):
        raise SourceUnavailable('invalid_source_request','Invalid DeepSeek page allowance')
    return result

def _catalog(root,selection,cancel):
    result=discover_generations(root,exclusions=selection['exclusions']+selection.get('privacy_exclusions',[]),cancel=cancel)
    for session in result:
        session['seals']=[_stat(path) for path in session['paths']]
    return result

def _stat(path):
    stat=Path(path).stat()
    return [stat.st_size,stat.st_mtime_ns,stat.st_ctime_ns]

def _records(root,session,selection,cancel=lambda:False):
    if session['version']!=4:raise SourceUnavailable('unsupported_format','DeepSeek newest generation is not supported v4')
    candidates=[]
    for path in session['paths']:
        if not allowed_source(path,selection):continue
        header=read_header(path,cancel=cancel)
        if not project_allowed(header.get('cwd'),selection):
            raise SourceUnavailable('source_denied','DeepSeek project is excluded')
        decoded=read_log(path,cancel=cancel)
        if not project_allowed(decoded['header'].get('cwd'),selection):
            raise SourceUnavailable('source_denied','DeepSeek project is excluded')
        candidates.append((path,decoded))
    if not candidates:raise SourceUnavailable('source_denied','DeepSeek original is excluded')
    if any(value['header']!=candidates[0][1]['header'] or value['events']!=candidates[0][1]['events'] for _,value in candidates[1:]):
        raise SourceUnavailable('source_changed','DeepSeek generation encodings conflict')
    path,decoded=candidates[0];result=normalize_log(decoded['header'],decoded['events'])
    for message in result:
        locator=dict(kind='session_log',version=1,profile=PROFILE,root=str(root),path=path,
            session_path=session['session_path'],session_id=message['native_session_id'],message_id=message['native_message_id'],
            source_id=message['id'],event_sha256=message['event_sha256'],event_seq=message['event_seq'],text_sha256=message['text_sha256'])
        message.update(path=path,source_locator=locator,source_locators=[copy.deepcopy(locator)])
    return result,decoded['diagnostics']

def _seal(state):
    return {**state,'seal':digest(state)}

def _cursor(cursor,root,selection):
    keys={'version','profile','root','selection_hash','catalog','directories','discovery','seen','file_after','message_after','active_session','seal'}
    if not isinstance(cursor,dict) or set(cursor)!=keys or cursor['version']!=2 or type(cursor['version']) is not int:
        raise SourceUnavailable('invalid_source_request','Invalid DeepSeek cursor')
    state={k:v for k,v in cursor.items() if k!='seal'}
    if (cursor['seal']!=digest(state) or state['profile']!=PROFILE or state['root']!=str(root)
            or state['selection_hash']!=digest(selection) or not isinstance(state['catalog'],list)
            or type(state['file_after']) is not int or not 0<=state['file_after']<=len(state['catalog'])
            or type(state['message_after']) is not int or not 0<=state['message_after']<=20000):
        raise SourceUnavailable('invalid_source_request','DeepSeek cursor does not match selected input')
    if (not isinstance(state['directories'],list) or len(state['directories'])>20001
            or len(state['catalog'])>20000 or not isinstance(state['seen'],list)
            or len(state['seen'])>50000 or any(not isinstance(value,str) or not re.fullmatch('[a-f0-9]{64}',value) for value in state['seen'])
            or len(set(state['seen']))!=len(state['seen'])
            or state['discovery'] is not None and (not isinstance(state['discovery'],str) or len(state['discovery'])!=32)):
        raise SourceUnavailable('invalid_source_request','Invalid DeepSeek discovery checkpoint')
    for directory in state['directories']:
        if (not isinstance(directory,list) or len(directory)!=2 or not isinstance(directory[0],str)
                or not Path(directory[0]).is_absolute() or not canonical_path(directory[0]).is_relative_to(root)
                or not isinstance(directory[1],list) or len(directory[1])!=3
                or any(type(value) is not int or value<0 for value in directory[1])):
            raise SourceUnavailable('invalid_source_request','Invalid DeepSeek directory seal')
    for session in state['catalog']:
        if (not isinstance(session,dict) or set(session)-{'session_path','version','paths','seals','copy_key'}
                or not {'session_path','version','paths','seals'}<=set(session)
                or not isinstance(session['session_path'],str) or not Path(session['session_path']).is_absolute()
                or not canonical_path(session['session_path']).is_relative_to(root)
                or type(session['version']) is not int or session['version']<0
                or not isinstance(session['paths'],list) or not 1<=len(session['paths'])<=2
                or not isinstance(session['seals'],list) or len(session['seals'])!=len(session['paths'])):
            raise SourceUnavailable('invalid_source_request','Invalid DeepSeek retained catalog')
        for path,seal in zip(session['paths'],session['seals']):
            if (not isinstance(path,str) or not Path(path).is_absolute()
                    or canonical_path(path).parent!=canonical_path(session['session_path'])
                    or generation_version(Path(path).name)!=session['version']
                    or not isinstance(seal,list) or len(seal)!=3 or any(type(v) is not int or v<0 for v in seal)):
                raise SourceUnavailable('invalid_source_request','Invalid DeepSeek retained generation')
    return copy.deepcopy(state)

def scan_directory(path,selection,*,cursor=None,cancel=lambda:False,limits=None):
    messages=[];diagnostics=[];state=None;page_start=None
    def result(status):
        snapshot=_seal(state) if state is not None else None
        return dict(status=status,messages=messages,cursor=snapshot if status in ('partial','stopped') else None,
            snapshot=snapshot,diagnostics=diagnostics)
    try:
        allowance=_limits(limits);selection=validate_selection(selection);root=canonical_path(path)
        if not allowed_native(dict(kind='deepseek_directory',path=str(root)),selection):
            raise SourceUnavailable('source_denied','DeepSeek root is not explicitly selected')
        if cancel():raise SourceUnavailable('cancelled','DeepSeek scan cancelled')
        if cursor is None:
            state=dict(version=2,profile=PROFILE,root=str(root),selection_hash=digest(selection),
                catalog=[],directories=[],discovery=uuid.uuid4().hex,seen=[],file_after=0,message_after=0,active_session=None)
        else:
            state=_cursor(cursor,root,selection)
        if cursor is None or state['discovery'] is not None:
            token,catalog,directories=advance_catalog(root,selection,state['discovery'],cancel)
            state['discovery']=token
            if token is not None:return result('partial')
            state.update(catalog=catalog,directories=directories)
        catalog=state['catalog']
        check_catalog(catalog,state['directories'],cancel)
        page_start=copy.deepcopy(state);reads=0
        def checked_result(status):
            check_catalog(catalog,state['directories'],cancel)
            return result(status)
        while state['file_after']<len(catalog):
            if cancel():raise SourceUnavailable('cancelled','DeepSeek scan cancelled')
            if reads>=allowance['sessions'] or len(messages)>=allowance['messages']:return checked_result('partial')
            session=catalog[state['file_after']];reads+=1
            try:
                records,warnings=_records(root,session,selection,cancel)
                diagnostics.extend(warnings[:max(0,100-len(diagnostics))])
            except SourceUnavailable as error:
                if error.code=='cancelled':raise
                if len(diagnostics)<100:diagnostics.append(dict(code=error.code,path=session['session_path']))
                state.update(file_after=state['file_after']+1,message_after=0,active_session=None)
                continue
            start=state['message_after']
            if start>len(records):raise SourceUnavailable('invalid_source_request','DeepSeek cursor exceeds retained messages')
            seen=set(state['seen']);position=start
            while position<len(records) and len(messages)<allowance['messages']:
                message=records[position];position+=1
                if message['id'] in seen:continue
                if len(seen)>=50000:raise SourceUnavailable('bounded_read','DeepSeek retained identities exceed allowance')
                # Candidate copies are descriptive until fresh verification confirms the event.
                for candidate in catalog:
                    if not session.get('copy_key') or candidate.get('copy_key')!=session['copy_key']:continue
                    for candidate_path in candidate['paths']:
                        locator={**message['source_locator'],'path':candidate_path,'session_path':candidate['session_path']}
                        if locator not in message['source_locators'] and len(message['source_locators'])<8:
                            message['source_locators'].append(locator)
                messages.append(message);seen.add(message['id']);state['seen'].append(message['id'])
            state['message_after']=position
            if state['message_after']<len(records):
                state['active_session']=[0,records[position]['session_id']]
                return checked_result('partial')
            state.update(file_after=state['file_after']+1,message_after=0,active_session=None)
        return checked_result('complete')
    except (ValueError,OSError) as error:
        code=error.code if isinstance(error,SourceUnavailable) else 'source_missing' if isinstance(error,OSError) else 'invalid_source_request'
        if code=='cancelled' and page_start is not None:state=page_start
        messages.clear();diagnostics.append(dict(code=code))
        return result('stopped' if code=='cancelled' else code)

def resolve_directory(locator,selection):
    resolver=DirectoryResolver(selection)
    result=resolver.resolve(locator)
    resolver.check()
    return result


class DirectoryResolver:
    """One request's bounded original reads; never reused across requests."""
    def __init__(self,selection,*,cancel=lambda:False):
        self.selection=validate_selection(selection)
        self.cancel=cancel
        self.catalogs={}
        self.records={}

    def resolve(self,locator):
        if self.cancel():raise SourceUnavailable('cancelled','DeepSeek verification cancelled')
        return _resolve_directory(locator,self.selection,self)

    def check(self):
        for session_path,catalog in self.catalogs.items():
            if _catalog(session_path,self.selection,self.cancel)!=catalog:
                raise SourceUnavailable('source_changed','DeepSeek input changed during verification')


def _resolve_directory(locator,selection,request):
    keys={'kind','version','profile','root','path','session_path','session_id','message_id','source_id','event_sha256','event_seq','text_sha256'}
    if (not isinstance(locator,dict) or set(locator)!=keys or locator['kind']!='session_log'
            or type(locator['version']) is not int or locator['version']!=1 or locator['profile']!=PROFILE
            or type(locator['event_seq']) is not int or locator['event_seq']<0
            or any(not isinstance(locator[key],str) for key in keys-{'version','event_seq'})):
        raise SourceUnavailable('invalid_source_request','Invalid DeepSeek source locator')
    selection=validate_selection(selection);root=canonical_path(locator['root']);session_path=canonical_path(locator['session_path'])
    if (any(not Path(locator[k]).is_absolute() or len(locator[k])>4096
            or any(ord(c)<32 for c in locator[k]) or '..' in Path(locator[k]).parts
            for k in ('root','path','session_path'))
            or not session_path.is_relative_to(root)
            or canonical_path(locator['path']).parent!=session_path
            or generation_version(Path(locator['path']).name) is None):
        raise SourceUnavailable('source_denied','DeepSeek locator escapes selected root')
    if not allowed_native(dict(kind='deepseek_directory',path=str(root)),selection):
        raise SourceUnavailable('source_denied','DeepSeek root is not selected')
    if session_path not in request.catalogs:
        if len(request.catalogs)>=100:
            raise SourceUnavailable('bounded_read','Too many DeepSeek verification sessions')
        request.catalogs[session_path]=_catalog(session_path,selection,request.cancel)
    candidates=request.catalogs[session_path]
    session=next((s for s in candidates if s['session_path']==str(session_path)),None)
    if session is None:raise SourceUnavailable('source_missing','DeepSeek session is unavailable')
    key=(root,session_path)
    if key not in request.records:
        if len(request.records)>=100:
            raise SourceUnavailable('bounded_read','Too many DeepSeek sessions in one verification request')
        records,_=_records(root,session,selection,request.cancel)
        request.records[key]=records
    records=request.records[key]
    found=next((r for r in records if r['id']==locator['source_id'] and r['native_session_id']==locator['session_id']
        and r['native_message_id']==locator['message_id'] and r['event_sha256']==locator['event_sha256']
        and r['event_seq']==locator['event_seq'] and r['text_sha256']==locator['text_sha256']),None)
    if found is None:raise SourceUnavailable('source_changed','DeepSeek original message changed')
    return copy.deepcopy(found)
