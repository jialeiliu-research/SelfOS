'''Original-event normalization, distinct from model-visible surface rewrites.'''
from datetime import datetime,timezone
import hashlib
from selfos.knowledge.identity import digest
from selfos.knowledge.filtering import content_identity
from selfos.sources.text import redact

def normalize_log(header,events):
    markers=[e['seq'] for e in events if e['type']=='session/end-seed' and isinstance(e['data'],dict) and e['data'].get('inherited') is True]
    inherited=max(markers) if markers else -1
    records=[];seen=set();directory=header.get('cwd','')
    # Descriptive producer identity must never depend on the host's Git metadata.
    project='deepseek-project:'+digest(['deepseek-project-v1',directory or header['id']])
    for event in events:
        if event['seq']<=inherited or event['type'] not in ('user/message','assistant/message'):continue
        if event['surfaceOp']['op']!='append' or event.get('sourceEventSeqs'):continue
        message=event['data'] if event['type']=='user/message' else event['data']['message']
        role=message['role']
        if message['source']['kind']!=('user' if role=='user' else 'model'):continue
        text=redact(chr(10).join(block['text'] for block in message['content'] if block['type']=='text')).strip()
        if not text:continue
        provenance=content_identity(dict(role=role,text=text))
        if provenance in ('runtime_output','machine_summary','agent_status','runtime_evidence'):continue
        timestamp=datetime.fromtimestamp(event['time']/1000,timezone.utc).isoformat(timespec='microseconds').replace('+00:00','Z')
        text_sha256=hashlib.sha256(text.encode('utf-8')).hexdigest()
        identity=digest(['selfos-deepseek-message-v1',header['id'],message['id'],project,timestamp,role,provenance,text_sha256])
        if identity in seen:continue
        seen.add(identity)
        records.append(dict(id=identity,source='deepseek',role=role,text=text,timestamp=timestamp,
            project_id=project,project='DeepSeek project',cwd=directory,session_id='deepseek:'+header['id'],
            native_session_id=header['id'],native_message_id=message['id'],event_seq=event['seq'],event_sha256=digest(event),text_sha256=text_sha256,provenance=provenance))
    return records
