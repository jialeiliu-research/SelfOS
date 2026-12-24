"""Deterministic canonical fixtures; no personal inputs or model calls."""
import json
import sys
from pathlib import Path

def synthetic_source_path(platform_name=None):
    platform_name = sys.platform if platform_name is None else platform_name
    if platform_name == 'win32':
        return 'C:/synthetic/conversations/session.jsonl'
    return '/synthetic/conversations/session.jsonl'


def make_workload(root,count):
    if type(count) is not int or not 1<=count<=1000000:
        raise ValueError('Use 1..1000000 synthetic records')
    vault=Path(root);vault.mkdir(parents=True,exist_ok=True)
    source_path=synthetic_source_path()
    state=dict(cards={},lessons=[],personal_facts=[],preferences=[],records_history=[],sources={})
    for index in range(count):
        source='synthetic-'+str(index);project='project-'+str(index//4)
        stamp='2026-11-'+str(index%28+1).zfill(2)+'T08:00:00Z'
        text='Engineering research checkpoint '+str(index)+' 增肌计划 Straße'
        state['sources'][source]=dict(path=source_path,
            timestamp=stamp,source='codex',role='user',provenance='user_statement',
            project_id=project,session_id='session-'+str(index//8))
        record=dict(key='choice-'+str(index),value='concise',text=text,
            kind='user_fact',domain='work',source_ids=[source],evidence=text,
            updated_at=stamp,observed_at=stamp,scope_type='global',scope='global')
        category=index%4
        if category==0:
            state['cards'][project]=dict(project_id=project,title='Project '+str(index//4),
                intent=text,status='active',decisions=['check'],next_steps=['point'],
                blockers=[],source_ids=[source],updated_at=stamp)
        else:state[('','lessons','personal_facts','preferences')[category]].append(record)
        if index%8==0:
            state['records_history'].append({**record,'text':'Previous choice '+str(index),
                'original_category':'preferences'})
    (vault/'.knowledge_pipeline.json').write_text(json.dumps(state,ensure_ascii=False,sort_keys=True),encoding='utf-8')
    return vault
