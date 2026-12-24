"""Pure metadata validation; original byte verification belongs to adapters."""
import copy
import re
from datetime import datetime
from pathlib import PurePosixPath,PureWindowsPath
from selfos.knowledge.identity import digest
from selfos.sources.deepseek_profile import PROFILE
from selfos.sources.opencode_records import _directory

SEMANTIC_FIELDS = ('id', 'timestamp', 'role', 'source', 'project_id', 'session_id',
    'provenance', 'cwd', 'native_session_id', 'native_message_id', 'event_seq',
    'event_sha256', 'text_sha256')
METADATA_FIELDS = (*SEMANTIC_FIELDS, 'path', 'source_locator', 'source_locators')
LOCATOR_FIELDS = {'kind','version','profile','root','path','session_path',
    'session_id','message_id','source_id','event_sha256','event_seq','text_sha256'}


def _portable_path(value):
    if not isinstance(value,str) or not value or len(value)>4096 or any(ord(c)<32 for c in value):
        raise ValueError('Invalid DeepSeek absolute path')
    path=PureWindowsPath(value) if PureWindowsPath(value).is_absolute() else PurePosixPath(value)
    if not path.is_absolute() or '..' in path.parts:
        raise ValueError('Invalid DeepSeek absolute path')
    return value


def deepseek_metadata(message, existing=None, *, path_validator=_portable_path):
    if not isinstance(message, dict) or message.get('source') != 'deepseek':
        raise ValueError('Invalid DeepSeek source metadata')
    for key in ('id','event_sha256','text_sha256'):
        if not isinstance(message.get(key), str) or not re.fullmatch('[a-f0-9]{64}', message[key]):
            raise ValueError('Invalid DeepSeek identity hash')
    for key in ('native_session_id','native_message_id'):
        value = message.get(key)
        if not isinstance(value,str) or not value or len(value)>200 or any(ord(c)<32 for c in value):
            raise ValueError('Invalid DeepSeek native identity')
    if (message.get('role') not in ('user','assistant') or
            message.get('provenance') not in (('user_statement','quoted_dialogue') if message['role']=='user' else ('assistant_suggestion',))
            or type(message.get('event_seq')) is not int or not 0<=message['event_seq']<20000
            or not isinstance(message.get('project_id'),str) or not message['project_id']
            or not isinstance(message.get('cwd'),str)):
        raise ValueError('Invalid DeepSeek semantic metadata')
    if message['cwd']:
        _directory(message['cwd'])
    try:
        instant=datetime.fromisoformat(message['timestamp'].replace('Z','+00:00'))
        if instant.tzinfo is None or instant.utcoffset().total_seconds()!=0:
            raise ValueError()
    except (KeyError,AttributeError,TypeError,ValueError):
        raise ValueError('Invalid DeepSeek timestamp') from None
    expected=digest(['selfos-deepseek-message-v1',message['native_session_id'],message['native_message_id'],
        message['project_id'],message['timestamp'],message['role'],message['provenance'],message['text_sha256']])
    if message['id']!=expected or message.get('session_id')!='deepseek:'+message['native_session_id']:
        raise ValueError('DeepSeek metadata does not match logical identity')
    locators=message.get('source_locators')
    if not isinstance(locators,list) or not 1<=len(locators)<=8:
        raise ValueError('Invalid DeepSeek copy locators')
    for locator in locators:
        if (not isinstance(locator,dict) or set(locator)!=LOCATOR_FIELDS
                or locator.get('kind')!='session_log' or type(locator.get('version')) is not int
                or locator['version']!=1 or locator.get('profile')!=PROFILE):
            raise ValueError('Invalid DeepSeek locator profile')
        for key,field in (('source_id','id'),('session_id','native_session_id'),
                ('message_id','native_message_id'),('event_sha256','event_sha256'),
                ('event_seq','event_seq'),('text_sha256','text_sha256')):
            if locator[key]!=message[field] or (key=='event_seq' and type(locator[key]) is not int):
                raise ValueError('DeepSeek locator conflicts with source')
        paths={key:path_validator(locator[key]) for key in ('root','path','session_path')}
        # Foreign paths in migration are descriptive until explicitly mapped.
        path_type=PureWindowsPath if PureWindowsPath(paths['root']).is_absolute() else PurePosixPath
        if (not path_type(paths['session_path']).is_relative_to(path_type(paths['root']))
                or path_type(paths['path']).parent!=path_type(paths['session_path'])):
            raise ValueError('DeepSeek locator escapes root')
    if message.get('source_locator') not in locators or message.get('path')!=message['source_locator']['path']:
        raise ValueError('DeepSeek primary locator is not registered')
    result={key:copy.deepcopy(message[key]) for key in METADATA_FIELDS}
    if existing:
        previous=deepseek_metadata(existing,path_validator=path_validator)
        if any(previous[key]!=result[key] for key in SEMANTIC_FIELDS):
            raise ValueError('DeepSeek source identity changed')
        for locator in previous['source_locators']:
            if locator not in result['source_locators'] and len(result['source_locators'])<8:
                result['source_locators'].append(copy.deepcopy(locator))
    return result
