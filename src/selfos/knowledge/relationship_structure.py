"""Public relationship rules and bounded structural context discovery."""
from selfos.knowledge.relationship_identity import endpoint,record_index
from selfos.knowledge.relationship_edges import make_edge
from selfos.knowledge.identity import resolve_project_alias


def structural_links(state,corrections,*,identity=None,limit=1000):
    if type(limit) is not int or not 1<=limit<=1000:raise ValueError('Invalid structural relationship limit')
    records=record_index(state,corrections)
    return structural_links_from_index(records,identity=identity,limit=limit)


def structural_links_from_index(records,*,identity=None,limit=1000):
    if identity is not None and identity not in records:return []
    by_source={};projects={};by_project={}
    for current,(category,record) in records.items():
        if category=='projects':projects[resolve_project_alias(record['project_id'],records.aliases)]=current
        for source in set(record.get('source_ids',[])):by_source.setdefault(source,set()).add(current)
        contexts={record.get('project_id')}
        contexts.update(records.sources.get(source,{}).get('project_id') for source in record.get('source_ids',[]))
        for project in contexts:
            if isinstance(project,str):by_project.setdefault(resolve_project_alias(project,records.aliases),set()).add(current)
    result={}
    selected=records if identity is None else [identity]
    for current in selected:
        category,record=records[current];neighbors=set()
        for source in record.get('source_ids',[]):neighbors.update(by_source.get(source,()))
        for target in sorted(neighbors-{current}):
            other_category,other=records[target]
            proof=sorted(set(record.get('source_ids',[]))&set(other.get('source_ids',[])))[:256]
            link=make_edge('shared_source',endpoint(category,record),endpoint(other_category,other),origin='structural',source_ids=proof)
            result.setdefault(link['id'],link)
            if len(result)>=limit:return list(result.values())
    for project,project_id in projects.items():
        targets=by_project.get(project,set())-{project_id}
        if identity is not None and identity!=project_id:
            targets=targets&{identity}
        for target in sorted(targets):
            project_record=records[project_id][1];target_category,target_record=records[target]
            proof=sorted(set(project_record.get('source_ids',[]))&set(target_record.get('source_ids',[])))[:256]
            link=make_edge('project_association',endpoint('projects',project_record),endpoint(target_category,target_record),origin='structural',source_ids=proof)
            result.setdefault(link['id'],link)
            if len(result)>=limit:return list(result.values())
    return list(result.values())
