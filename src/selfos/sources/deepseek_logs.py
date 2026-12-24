'''Bounded, read-only decoding of the pinned released DeepSeek v4 profile.'''
import io
import json
import math
from pathlib import Path
import zstandard as zstd
from selfos.sources.documents import SourceUnavailable

from selfos.sources.deepseek_profile import PROFILE
DEFAULT_LIMITS=dict(physical_bytes=8*1024*1024,decoded_bytes=8*1024*1024,
    window_bytes=8*1024*1024,frames=256,rows=20000,message_bytes=256*1024)
KNOWN_EVENTS=frozenset('''agent-preset/selected agent/inbox/spliced approval/asked approval/decided
approval/policy assistant/attempt assistant/message command/done command/run compaction/end
compaction/prune compaction/start compaction/summary deliverables/presented developer/message
feedback/message-delete feedback/message-put feedback/record goal/change hook/invoked hook/result
image/offload job/registered job/settled llm/retry llm/retry-started model/selection permission/preset
plan/mode request/context request/header sandbox/mode schedule/change session-log-deepseek/delivery-accepted
session/end-seed session/title session/title-llm-request step/end step/start subagent/catalog
subagent/descriptor subagent/model-selection-policy system/message team/member team/message/delivered
team/message/queued team/mode team/task todo/write tool-workflow/agent-end tool-workflow/agent-start
tool-workflow/run-end tool-workflow/run-start tool/call tool/ptc-dispatch tool/ptc-dispatch-start
tool/result turn/end turn/start user/message web/deepseek-search-llm-request working-directory/change
workspace/changes'''.split())
SURFACE=frozenset(('system/message','developer/message','user/message','assistant/message','tool/result'))

def fail(message,code='invalid_log'):
    raise SourceUnavailable(code,message)

def integer(value,maximum=9007199254740991):
    return type(value) is int and 0<=value<=maximum

def _limits(patch=None):
    if patch is not None and (not isinstance(patch,dict) or set(patch)-set(DEFAULT_LIMITS)):
        fail('Invalid DeepSeek read limits','invalid_source_request')
    result={**DEFAULT_LIMITS,**(patch or {})}
    if any(type(v) is not int or not 0<v<=DEFAULT_LIMITS[k] for k,v in result.items()):
        fail('Invalid DeepSeek read allowance','invalid_source_request')
    return result

def _cancel(cancel):
    if cancel():fail('DeepSeek read cancelled','cancelled')

def _pairs(pairs):
    result={}
    for key,value in pairs:
        if key in result:fail('Duplicate JSON fields in DeepSeek log')
        result[key]=value
    return result

def _json(raw):
    def finite_float(value):
        number=float(value)
        if not math.isfinite(number):fail('Nonfinite JSON value')
        return number
    try:return json.loads(raw,object_pairs_hook=_pairs,parse_float=finite_float,parse_constant=lambda _:fail('Nonfinite JSON value'))
    except (UnicodeError,json.JSONDecodeError,RecursionError):fail('Malformed committed DeepSeek JSON row')

def _header(value):
    required={'type','version','id','createdAt','isSeeded','delegationDepth'}
    optional={'cwd','parentSession','origin','agentPreset'}
    if not isinstance(value,dict) or not required<=set(value) or set(value)-required-optional:
        fail('Invalid DeepSeek session header')
    if type(value['version']) is not int or value['version']!=4:
        fail('Only released DeepSeek session format v4 is supported','unsupported_format')
    if (value['type']!='session' or not isinstance(value['id'],str) or not 0<len(value['id'])<=256
            or not integer(value['createdAt'],253402300799999) or type(value['isSeeded']) is not bool
            or not integer(value['delegationDepth'])):fail('Invalid DeepSeek session metadata')
    if 'origin' in value and value['origin']!='subagent':fail('Invalid DeepSeek session origin')
    for key in ('cwd','parentSession','agentPreset'):
        if key in value and (not isinstance(value[key],str) or len(value[key])>4096):fail('Invalid session field')
    return value

def _references(value,seq):
    if not isinstance(value,list):fail('Invalid source event references')
    result=[]
    for item in value:
        if isinstance(item,list):
            if len(item)!=2 or any(not integer(v,seq-1) for v in item) or item[0]>item[1]:fail('Invalid source event range')
            if item[1]-item[0]+1>seq-len(result):fail('Source event range exceeds bounded sequence')
            result.extend(range(item[0],item[1]+1))
        elif integer(item,seq-1):result.append(item)
        else:fail('Invalid source event reference')
        if len(result)>seq:fail('Too many source event references')
    if result!=sorted(set(result)):fail('Noncanonical source event references')
    return result

def _message(message,role,cap):
    if (not isinstance(message,dict) or message.get('role')!=role or not isinstance(message.get('id'),str)
            or not 0<len(message['id'])<=256 or not isinstance(message.get('source'),dict)
            or not isinstance(message['source'].get('kind'),str) or not message['source']['kind']
            or message['source']['kind']=='plugin'):fail('Invalid producer-owned DeepSeek message')
    content=message.get('content')
    if not isinstance(content,list) or len(content)>256:fail('Invalid or oversized message blocks','bounded_read')
    size=0
    for block in content:
        if not isinstance(block,dict) or not isinstance(block.get('type'),str):fail('Invalid content block')
        if block['type']=='text':
            if not isinstance(block.get('text'),str):fail('Invalid text block')
            size+=len(block['text'].encode('utf-8'))+1
            if size>cap:fail('DeepSeek message exceeds byte allowance','bounded_read')

def _event(value,seq,cap):
    required={'type','seq','time','data'};optional={'ignorable','sourceEventSeqs','surfaceOp'}
    if (not isinstance(value,dict) or not required<=set(value) or set(value)-required-optional
            or not isinstance(value['type'],str) or not integer(value['seq']) or value['seq']!=seq
            or not integer(value['time'],253402300799999)
            or 'ignorable' in value and value['ignorable'] is not True):fail('Invalid DeepSeek event envelope or sequence')
    kind=value['type']
    if kind=='request/header' and isinstance(value['data'],dict):
        request_header=value['data'].get('header')
        if isinstance(request_header,dict) and 'system' in request_header:
            fail('Retired DeepSeek request system field','unsupported_format')
    if kind not in KNOWN_EVENTS:
        if value.get('ignorable') is not True:fail('Unknown required DeepSeek event: '+kind,'unsupported_event')
        if 'surfaceOp' in value or 'sourceEventSeqs' in value:fail('Unknown event has message effects','unsupported_event')
        return value
    if kind in SURFACE:
        surface=value.get('surfaceOp')
        if not isinstance(surface,dict):fail('Message event lacks a surface operation')
        if surface.get('op')=='append':
            if set(surface)!={'op'}:fail('Invalid append operation')
        elif surface.get('op')=='replace':
            if (set(surface)!={'op','startSeq','endSeq'} or not integer(surface['startSeq'],seq-1)
                    or not integer(surface['endSeq'],seq-1) or surface['startSeq']>surface['endSeq']):fail('Invalid replacement operation')
        else:fail('Unknown surface operation','unsupported_event')
        if 'sourceEventSeqs' in value:value={**value,'sourceEventSeqs':_references(value['sourceEventSeqs'],seq)}
        data=value['data']
        message=data if kind=='user/message' else data.get('message') if isinstance(data,dict) else None
        _message(message,{'tool/result':'tool'}.get(kind,kind.split('/')[0]),cap)
        if kind=='assistant/message' and message['source']['kind']!='model':fail('Assistant source is not model')
    elif 'surfaceOp' in value or 'sourceEventSeqs' in value:fail('Log-only event has surface fields')
    return value

def _decode_zstd(raw,bounds,cancel):
    decoder=zstd.ZstdDecompressor(max_window_size=max(1024,bounds['window_bytes']))
    try:
        # Bound output before using eof/unused_data to check individual frame integrity.
        with decoder.stream_reader(io.BytesIO(raw),read_across_frames=True) as reader:
            output=bytearray()
            while True:
                _cancel(cancel)
                chunk=reader.read(min(65536,bounds['decoded_bytes']-len(output)+1))
                if not chunk:break
                output.extend(chunk)
                if len(output)>bounds['decoded_bytes']:fail('DeepSeek decoded bytes exceed allowance','bounded_read')
        remaining=raw;frames=0
        while remaining:
            _cancel(cancel);frames+=1
            if frames>bounds['frames']:fail('DeepSeek frame count exceeds allowance','bounded_read')
            params=zstd.get_frame_parameters(remaining)
            if params.window_size>bounds['window_bytes']:fail('DeepSeek compression window exceeds allowance','bounded_read')
            if params.dict_id or not params.has_checksum:fail('DeepSeek frames require checksums and no dictionary')
            frame=decoder.decompressobj();frame.decompress(remaining)
            if not frame.eof:fail('Incomplete DeepSeek compressed frame')
            remaining=frame.unused_data
        return bytes(output)
    except zstd.ZstdError:fail('Invalid DeepSeek compressed stream')

def read_header(path,*,cancel=lambda:False):
    """Probe bounded metadata only; full admission still requires read_log."""
    path=Path(path);_cancel(cancel)
    if path.name not in ('session.v4.jsonl','session.v4.jsonl.zstd'):
        fail('Only canonical DeepSeek v4 generation files are supported','unsupported_format')
    try:
        with path.open('rb') as stream:
            if path.name.endswith('.zstd'):
                # Stream just enough compressed blocks for the first row.
                class BoundedReader:
                    consumed=0
                    def read(self,size):
                        _cancel(cancel)
                        data=stream.read(min(size,DEFAULT_LIMITS['physical_bytes']-self.consumed+1))
                        self.consumed+=len(data)
                        if self.consumed>DEFAULT_LIMITS['physical_bytes']:
                            fail('DeepSeek header input exceeds allowance','bounded_read')
                        return data
                decoder=zstd.ZstdDecompressor(max_window_size=DEFAULT_LIMITS['window_bytes'])
                with decoder.stream_reader(BoundedReader(),read_size=4096,closefd=False) as reader:
                    row=bytearray()
                    while len(row)<=65536:
                        _cancel(cancel);chunk=reader.read(1)
                        if not chunk or chunk==b'\n':break
                        row.extend(chunk)
            else:
                row=stream.readline(65538)
        _cancel(cancel)
        if len(row)>65536:fail('DeepSeek header exceeds allowance','bounded_read')
        return _header(_json(bytes(row)))
    except zstd.ZstdError:fail('Invalid DeepSeek compressed header')


def read_log(path,*,cancel=lambda:False,limits=None):
    bounds=_limits(limits);path=Path(path);_cancel(cancel)
    if path.name not in ('session.v4.jsonl','session.v4.jsonl.zstd'):
        fail('Only canonical DeepSeek v4 generation files are supported','unsupported_format')
    with path.open('rb') as stream:raw=stream.read(bounds['physical_bytes']+1)
    if len(raw)>bounds['physical_bytes']:fail('DeepSeek physical file exceeds allowance','bounded_read')
    _cancel(cancel)
    if path.name.endswith('.zstd'):raw=_decode_zstd(raw,bounds,cancel)
    if len(raw)>bounds['decoded_bytes']:fail('DeepSeek decoded file exceeds allowance','bounded_read')
    diagnostics=[]
    if raw and not raw.endswith(bytes([10])):
        if path.name.endswith('.zstd'):fail('Compressed frame contains an incomplete JSON row')
        raw=raw[:raw.rfind(bytes([10]))+1];diagnostics.append({'code':'incomplete_tail'})
    rows=raw.splitlines()
    if not rows:fail('Missing DeepSeek header')
    if len(rows)>bounds['rows']+1:fail('DeepSeek event count exceeds allowance','bounded_read')
    head=_header(_json(rows[0]));events=[]
    for seq,row in enumerate(rows[1:]):
        _cancel(cancel);events.append(_event(_json(row),seq,bounds['message_bytes']))
    markers=[event['seq'] for event in events if event['type']=='session/end-seed' and isinstance(event['data'],dict) and event['data'].get('inherited') is True]
    if bool(markers)!=head['isSeeded']:fail('DeepSeek inherited seed boundary is inconsistent')
    return dict(header=head,events=events,diagnostics=diagnostics)
