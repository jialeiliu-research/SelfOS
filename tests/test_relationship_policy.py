"""Strict relationship actions retain review provenance and dependency-safe undo."""
import copy
import pytest

from tests.test_relationship_identity import lesson,state


def empty():return dict(version=1,actions=[],receipts={})


def inputs():
    from selfos.knowledge.relationships import record_index
    return record_index(state(lesson(),lesson('Use atomic publication.','source-2')),{'version':1,'actions':[]})


def added(*,origin='user'):
    from selfos.knowledge.relationships import apply_action
    records=inputs();ids=list(records)
    ledger=apply_action(empty(),dict(operation='add',from_id=ids[0],to_id=ids[1],type='related_to',note='These decisions both concern recovery.'),records,origin=origin)
    return ledger,records,ledger['actions'][0]['edge']['id']


@pytest.mark.parametrize('value',[{},dict(version=True,actions=[],receipts={}),dict(version=1,actions=None,receipts={}),dict(version=1,actions=[],receipts=[],extra=1)])
def test_invalid_ledger_never_becomes_empty_default(value):
    from selfos.knowledge.relationships import validate_ledger
    with pytest.raises(ValueError):validate_ledger(value)


def test_user_creation_is_pure_and_not_structural_evidence():
    from selfos.knowledge.relationships import apply_action,replay_actions
    records=inputs();ids=list(records);original=empty();before=copy.deepcopy(original)
    ledger=apply_action(original,dict(operation='add',from_id=ids[0],to_id=ids[1],type='related_to',note='My link.'),records)
    links=replay_actions(ledger)
    assert original==before and len(links)==1
    assert links[0]['edge']['origin']=='user' and links[0]['status']=='active'


def test_model_suggestion_requires_review_and_acceptance_preserves_its_origin():
    from selfos.knowledge.relationships import apply_action,replay_actions
    ledger,records,identity=added(origin='model')
    assert replay_actions(ledger)[0]['status']=='proposed'
    accepted=apply_action(ledger,dict(operation='accept',target=identity),records)
    result=replay_actions(accepted)[0]
    assert result['status']=='accepted' and result['edge']['origin']=='model'
    assert 'verified' not in result


@pytest.mark.parametrize('operation',['remove','reject'])
def test_removed_or_rejected_suggestion_cannot_be_added_again_by_model(operation):
    from selfos.knowledge.relationships import apply_action,replay_actions
    ledger,records,identity=added(origin='model')
    ledger=apply_action(ledger,dict(operation=operation,target=identity),records)
    assert replay_actions(ledger)[0]['status'] in ('removed','rejected')
    ids=list(records)
    with pytest.raises(ValueError):
        apply_action(ledger,dict(operation='add',from_id=ids[0],to_id=ids[1],type='related_to',note='Repeated suggestion.'),records,origin='model')


def test_undo_creation_requires_dependent_review_to_be_undone_first():
    from selfos.knowledge.relationships import apply_action,replay_actions
    ledger,records,identity=added(origin='model');creation=ledger['actions'][0]['id']
    accepted=apply_action(ledger,dict(operation='accept',target=identity),records)
    with pytest.raises(ValueError,match='dependent'):
        apply_action(accepted,dict(operation='undo',target=creation),records)
    restored=apply_action(accepted,dict(operation='undo',target=accepted['actions'][-1]['id']),records)
    assert replay_actions(restored)[0]['status']=='proposed'
    removed=apply_action(restored,dict(operation='undo',target=creation),records)
    assert replay_actions(removed)==[]


def test_self_links_unknown_ids_and_overlong_notes_are_rejected():
    from selfos.knowledge.relationships import apply_action
    records=inputs();ids=list(records)
    for target,note in ((ids[0],'Note.'),('f'*64,'Note.'),(ids[1],'x'*401)):
        with pytest.raises(ValueError):apply_action(empty(),dict(operation='add',from_id=ids[0],to_id=target,type='related_to',note=note),records)


def test_action_and_anchor_unknown_fields_fail_closed():
    from selfos.knowledge.relationships import validate_ledger
    ledger,_,_=added()
    invalid=copy.deepcopy(ledger);invalid['actions'][0]['edge']['from']['path']='C:/private'
    with pytest.raises(ValueError):validate_ledger(invalid)
    invalid=copy.deepcopy(ledger);invalid['actions'][0]['origin']='system'
    with pytest.raises(ValueError):validate_ledger(invalid)


def test_structural_rejection_is_durable_but_forged_evidence_is_rejected():
    from selfos.knowledge.relationships import apply_action,replay_actions,record_index,structural_links
    data=state(lesson(),lesson('Another decision.'))
    corrections={'version':1,'actions':[]}
    records=record_index(data,corrections)
    edge=structural_links(data,corrections)[0]
    ledger=apply_action(empty(),dict(operation='reject',edge=edge),records)
    assert replay_actions(ledger)[0]['status']=='rejected'
    with pytest.raises(ValueError):apply_action(ledger,dict(operation='reject',edge=edge),records)
    forged=copy.deepcopy(edge);forged['source_ids']=['invented']
    with pytest.raises(ValueError):apply_action(empty(),dict(operation='reject',edge=forged),records)


def test_rejection_survives_record_correction():
    from selfos.knowledge.relationships import apply_action,record_index
    from selfos.knowledge.corrections import create_action
    ledger,records,identity=added(origin='model')
    ledger=apply_action(ledger,dict(operation='reject',target=identity),records)
    data=state(*(record for category,record in records.values()))
    first=list(records)[0]
    corrections=create_action(data,{'version':1,'actions':[]},dict(action='edit',category='lessons',ids=[first],patch={'text':'A corrected recovery decision.'}))
    updated=record_index(data,corrections);ids=list(updated)
    with pytest.raises(ValueError):apply_action(ledger,dict(operation='add',from_id=ids[0],to_id=ids[1],type='related_to',note='Repeated.'),updated,origin='model')


def test_ledger_rejects_review_without_required_dependency():
    from selfos.knowledge.relationships import apply_action,validate_ledger
    ledger,records,identity=added(origin='model')
    ledger=apply_action(ledger,dict(operation='accept',target=identity),records)
    ledger['actions'][-1]['dependencies']=[]
    with pytest.raises(ValueError):validate_ledger(ledger)


@pytest.mark.parametrize('field,value',[('dependencies',[{}]),('target',{}),('at',[]),('operation',[])])
def test_malformed_action_fields_fail_as_validation_errors(field,value):
    from selfos.knowledge.relationships import apply_action,validate_ledger
    ledger,records,identity=added(origin='model')
    ledger=apply_action(ledger,dict(operation='accept',target=identity),records)
    ledger['actions'][-1][field]=value
    with pytest.raises(ValueError):validate_ledger(ledger)


def test_forged_history_cannot_replace_a_rejected_suggestion():
    from selfos.knowledge.relationships import apply_action,validate_ledger
    ledger,records,identity=added(origin='model')
    ledger=apply_action(ledger,dict(operation='reject',target=identity),records)
    forged=copy.deepcopy(ledger['actions'][0]);forged['id']='f'*32
    ledger['actions'].append(forged)
    with pytest.raises(ValueError):validate_ledger(ledger)


def test_explicit_user_readdition_retains_undo_dependency():
    from selfos.knowledge.relationships import apply_action,replay_actions
    ledger,records,identity=added()
    ledger=apply_action(ledger,dict(operation='remove',target=identity),records)
    removal=ledger['actions'][-1]['id'];ids=list(records)
    ledger=apply_action(ledger,dict(operation='add',from_id=ids[0],to_id=ids[1],type='related_to',note='Reconsidered.'),records)
    assert replay_actions(ledger)[0]['status']=='active'
    with pytest.raises(ValueError,match='dependent'):apply_action(ledger,dict(operation='undo',target=removal),records)
