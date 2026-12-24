import pytest

def rules():
    import selfos.knowledge.relationship_suggestions as relationship_suggestion_rules
    return relationship_suggestion_rules

def rows(count):
    return {str(i): dict(id=str(i), category='lessons', title='Recovery '+str(i),
                        summary='Bounded atomic publication. '*1000, project_contexts=[]) for i in range(count)}

def test_candidates_are_bounded_and_do_not_expose_paths():
    original = rows(40)
    selected, mapping = rules().select_candidates(original, '25')
    assert len(selected) == 20 and mapping[selected[0]['id']] == '25'
    assert sum(len(row['title'])+len(row['summary']) for row in selected) <= 12000
    assert set(selected[0]) == {'id','category','title','summary','historical','conflict','user_corrected'}
    assert len(original['25']['summary']) > 12000

def test_empty_candidate_pool_has_no_suggestions():
    selected, mapping = rules().select_candidates(rows(1), '0')
    assert selected == [] and mapping == {}

def test_validation_maps_only_admitted_aliases():
    selected, mapping = rules().select_candidates(rows(2), '0')
    result = rules().validate_proposals([dict(from_id='r1',to_id='r2',type='related_to',reason='Recovery choices.')],mapping,'0')
    assert result == [dict(operation='add',from_id='0',to_id='1',type='related_to',note='Recovery choices.')]

@pytest.mark.parametrize('field,value', [('from_id','r2'),('to_id','r1'),('to_id','invented'),('type','shared_source'),('reason','')])
def test_invalid_reference_or_evidence_claim_is_rejected(field,value):
    item = dict(from_id='r1',to_id='r2',type='related_to',reason='Recovery choices.')
    item[field] = value
    with pytest.raises(ValueError): rules().validate_proposals([item], {'r1':'0','r2':'1'}, '0')

def test_duplicate_and_oversized_outputs_are_rejected():
    item = dict(from_id='r1',to_id='r2',type='related_to',reason='Recovery choices.')
    for payload in ([item,item], [item]*6, {**item,'verified':True}, [{**item,'reason':'x'*401}]):
        with pytest.raises(ValueError): rules().validate_proposals(payload, {'r1':'0','r2':'1'}, '0')
