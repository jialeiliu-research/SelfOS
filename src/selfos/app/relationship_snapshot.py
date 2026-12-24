import json
from selfos.knowledge.identity import digest
from selfos.knowledge.relationships import record_index
from selfos.knowledge.relationship_identity import RecordIndex,effective_category
from selfos.storage.relationships import load_relationships
from selfos.storage.transactions import safe_path

def _hidden_versions(state,corrected,corrections,permitted_sources):
    from selfos.knowledge.corrections import _entries
    from selfos.knowledge.identity import record_version
    hidden=set();allowed=set();queue=[];seen=set()
    for value in (state,corrected):queue.extend((category,record,0) for category,record in _entries(value))
    for action in corrections.get('actions',[]):
        queue.extend((action.get('category'),record,0) for record in action.get('originals',[]))
    while queue:
        category,record,depth=queue.pop()
        if not isinstance(record,dict) or category is None or (category,id(record)) in seen:continue
        seen.add((category,id(record)))
        sources=record.get('source_ids',[])
        target=allowed if sources and set(sources)<=permitted_sources else hidden
        for kind in {category,effective_category(category,record)}:target.add((kind,record_version(kind,record)))
        originals=record.get('original_records',[])
        if depth<8 and isinstance(originals,list):queue.extend((category,child,depth+1) for child in originals[:256])
    return hidden-allowed

def relationship_snapshot(vault):
    from selfos.app.library import _records
    from selfos.app.privacy import model_state,selection_hash
    from selfos.sources.selection import load_sources
    from selfos.storage.corrections import load_corrections
    from selfos.knowledge.corrections import apply_corrections
    from selfos.storage.change_receipts import read_head,canonical_hashes,sha
    state_path=safe_path(vault,'.knowledge_pipeline.json')
    if state_path.exists() and state_path.stat().st_size>32*1024*1024:raise ValueError('Knowledge state exceeds its byte limit')
    state=json.loads(state_path.read_text(encoding='utf-8')) if state_path.exists() else {}
    corrections=load_corrections(vault);ledger=load_relationships(vault);policy=selection_hash(vault)
    head=read_head(vault)
    if head:
        from selfos.storage.change_receipts import MEMBERS
        actual={key:sha(safe_path(vault,name).read_bytes()) if safe_path(vault,name).exists() else None for key,name in MEMBERS.items()}
        if canonical_hashes(head['hashes'])!=actual:raise ValueError('Current canonical state does not match change head')
    corrected=apply_corrections(state,corrections)
    permitted=model_state(corrected,load_sources(vault),vault)
    rows={row['id']:row for row,_,_,_ in _records(permitted)}
    full=record_index(state,corrections);visible=record_index(permitted,dict(version=1,actions=[]))
    records=RecordIndex({identity:value for identity,value in visible.items() if identity in rows},aliases=visible.aliases,sources=visible.sources,deleted=full.deleted,
        resolution_index=full,hidden_versions=_hidden_versions(state,corrected,corrections,set(permitted.get('sources',{}))))
    if selection_hash(vault)!=policy:raise ValueError('Privacy rules changed')
    return dict(records=records,rows=rows,ledger=ledger,revision=digest([state,corrections,ledger,policy,sorted(rows)]))


