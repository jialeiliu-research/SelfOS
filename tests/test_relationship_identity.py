"""Links follow explicit record lineage, never arbitrary text similarity."""
import copy

from selfos.knowledge.identity import record_version


def lesson(text='Keep recoverable checkpoints.',source='source-1'):
    return dict(text=text,source_ids=[source],evidence=text,kind='decision',domain='work',observed_at='2026-11-16T00:00:00Z')


def state(*records):
    return dict(cards={},lessons=list(records),sources={source:dict(id=source,project_id='project-alpha') for record in records for source in record['source_ids']})


def test_exact_anchor_resolves_current_record_without_mutating_inputs():
    from selfos.knowledge.relationships import endpoint,resolve_endpoint
    record=lesson();data=state(record);before=copy.deepcopy(data)
    anchor=endpoint('lessons',record)
    resolved=resolve_endpoint(anchor,data,{'version':1,'actions':[]})
    assert resolved['status']=='current' and resolved['id']==record_version('lessons',record)
    assert data==before and all('source-1' not in str(value) for value in anchor.values())


def test_similar_text_with_different_evidence_is_not_a_replacement():
    from selfos.knowledge.relationships import endpoint,resolve_endpoint
    anchor=endpoint('lessons',lesson())
    assert resolve_endpoint(anchor,state(lesson(source='different-source')),{'version':1,'actions':[]})['status']=='unavailable'


def test_edited_record_resolves_through_original_correction_version():
    from selfos.knowledge.relationships import endpoint,resolve_endpoint
    from selfos.knowledge.corrections import create_action,apply_corrections
    record=lesson();data=state(record)
    ledger=create_action(data,{'version':1,'actions':[]},dict(action='edit',category='lessons',ids=[record_version('lessons',record)],patch={'text':'Use atomic recoverable checkpoints.'}))
    resolved=resolve_endpoint(endpoint('lessons',record),data,ledger)
    corrected=apply_corrections(data,ledger)['lessons'][0]
    assert resolved['status']=='current' and resolved['id']==record_version('lessons',corrected)


def test_two_merged_record_anchors_resolve_to_the_same_survivor():
    from selfos.knowledge.relationships import endpoint,resolve_endpoint
    from selfos.knowledge.corrections import create_action
    first=lesson();second=lesson('Keep backups before publication.','source-2');data=state(first,second)
    ledger=create_action(data,{'version':1,'actions':[]},dict(action='merge',category='lessons',ids=[record_version('lessons',first),record_version('lessons',second)],patch={'text':'Use checkpoints and backups.'}))
    results=[resolve_endpoint(endpoint('lessons',record),data,ledger) for record in (first,second)]
    assert all(result['status']=='current' for result in results) and results[0]['id']==results[1]['id']


def test_active_deletion_is_explicit_and_never_rebinds_to_similar_records():
    from selfos.knowledge.relationships import endpoint,resolve_endpoint
    from selfos.knowledge.corrections import create_action
    record=lesson();data=state(record,lesson(source='different-source'))
    ledger=create_action(data,{'version':1,'actions':[]},dict(action='delete',category='lessons',ids=[record_version('lessons',record)]))
    result=resolve_endpoint(endpoint('lessons',record),data,ledger)
    assert result=={'status':'deleted'}


def test_two_conflicting_explicit_descendants_are_ambiguous():
    from selfos.knowledge.relationships import endpoint,resolve_endpoint
    original=lesson();first=lesson('First correction.');second=lesson('Other correction.')
    first['original_records']=[copy.deepcopy(original)];second['original_records']=[copy.deepcopy(original)]
    assert resolve_endpoint(endpoint('lessons',original),state(first,second),{'version':1,'actions':[]})=={'status':'ambiguous'}


def test_project_alias_and_changed_state_preserve_project_identity():
    from selfos.knowledge.relationships import endpoint,resolve_endpoint
    old=dict(project_id='old-project',intent='Improve imports.',source_ids=['source-1'],status='active')
    new={**old,'project_id':'new-project','intent':'Improve recovery.','source_ids':['source-1','source-2']}
    data=dict(cards={'new-project':new},project_aliases={'old-project':'new-project'})
    result=resolve_endpoint(endpoint('projects',old),data,{'version':1,'actions':[]})
    assert result['status']=='current' and result['id']==record_version('projects',new)


def test_shared_sources_explain_context_without_claiming_causation():
    from selfos.knowledge.relationships import endpoint,structural_links
    first=lesson();second=lesson('Another decision from this conversation.')
    links=structural_links(state(first,second),{'version':1,'actions':[]})
    expected={endpoint('lessons',record)['version'] for record in (first,second)}
    selected=[link for link in links if {link['from']['version'],link['to']['version']}==expected]
    assert len(selected)==1 and selected[0]['type']=='shared_source' and selected[0]['origin']=='structural'
    assert selected[0]['source_ids']==['source-1']
    assert all(link['type'] not in ('derived_from','applies_to') for link in links)


def test_unrelated_records_do_not_link_merely_because_domain_matches():
    from selfos.knowledge.relationships import structural_links
    assert structural_links(state(lesson(),lesson('Different decision.','source-2')),{'version':1,'actions':[]})==[]


def test_unchanged_record_with_retained_source_growth_rebinds():
    from selfos.knowledge.relationships import endpoint,resolve_endpoint
    original=lesson();updated=copy.deepcopy(original)
    updated['source_ids'].append('source-2')
    resolved=resolve_endpoint(endpoint('lessons',original),state(updated),{'version':1,'actions':[]})
    assert resolved['status']=='current' and resolved['id']==record_version('lessons',updated)


def test_scope_alias_rebinds_unchanged_project_preference_only():
    from selfos.knowledge.relationships import endpoint,resolve_endpoint
    original=dict(key='response_style',value='concise',text='Prefer concise explanations.',scope_type='project',scope='old',source_ids=['source-1'])
    updated={**original,'scope':'new','source_ids':['source-1','source-2']}
    data=dict(preferences=[updated],project_aliases={'old':'new'})
    assert resolve_endpoint(endpoint('preferences',original),data,{'version':1,'actions':[]})['status']=='current'
    data['project_aliases']={}
    assert resolve_endpoint(endpoint('preferences',original),data,{'version':1,'actions':[]})['status']=='unavailable'


def test_project_context_links_only_project_and_supported_record():
    from selfos.knowledge.relationships import structural_links
    record=lesson();data=state(record)
    project=dict(project_id='project-alpha',intent='Improve imports.',source_ids=['source-2'],status='active')
    data['cards']={'project-alpha':project}
    data['sources']['source-2']=dict(id='source-2',project_id='project-alpha')
    links=structural_links(data,{'version':1,'actions':[]},identity=record_version('lessons',record))
    assert len(links)==1 and links[0]['type']=='project_association'
    assert links[0]['source_ids']==[] and links[0]['origin']=='structural'


def test_history_anchor_resolves_its_exact_historical_record():
    from selfos.knowledge.relationships import endpoint,record_index,resolve_endpoint
    historical={**lesson(),'original_category':'lessons','temporal':'historical'}
    data={'history':[historical]}
    index=record_index(data,{'version':1,'actions':[]})
    identity,(category,record)=next(iter(index.items()))
    assert category=='history'
    assert resolve_endpoint(endpoint(category,record),data,{'version':1,'actions':[]})==dict(status='current',id=identity,category='history')


def test_exact_live_record_is_not_ambiguous_with_a_history_copy():
    from selfos.knowledge.relationships import endpoint,resolve_endpoint
    original=lesson();data=state(original)
    data['history']=[{**original,'original_category':'lessons','temporal':'historical'}]
    assert resolve_endpoint(endpoint('lessons',original),data,{'version':1,'actions':[]})==dict(status='current',id=record_version('lessons',original),category='lessons')


def test_canonical_project_anchor_matches_record_still_using_an_alias():
    from selfos.knowledge.relationships import endpoint,resolve_endpoint
    original=dict(key='response_style',value='concise',text='Prefer concise explanations.',scope_type='project',scope='new',source_ids=['source-1'])
    retained={**original,'scope':'old','source_ids':['source-1','source-2']}
    data=dict(preferences=[retained],project_aliases={'old':'new'})
    result=resolve_endpoint(endpoint('preferences',original),data,{'version':1,'actions':[]})
    assert result['status']=='current' and result['id']==record_version('preferences',retained)
