import copy
import hashlib
import json
import pytest
from selfos.knowledge.identity import record_version


def expected(fields):
    # Public compatibility contract: SHA-256 of these explicitly specified fields.
    return hashlib.sha256(json.dumps(fields,sort_keys=True,ensure_ascii=False).encode()).hexdigest()


def test_identity_does_not_traverse_unrelated_evidence_metadata():
    class Evidence(dict):
        def __deepcopy__(self,memo):
            raise AssertionError('Identity traversed unrelated evidence metadata')
    record=dict(key='tone',value='brief',text='Use brief replies.',domain='personal',
        source_ids=['m1'],scope={'type':'global','id':''},evidence_history=Evidence(history=['unused']))
    assert record_version('preferences',record)==expected([
        'preferences',None,'tone','brief','Use brief replies.',['m1'],'personal','global','global'])
    assert record['scope']=={'type':'global','id':''}
    assert 'scope_type' not in record


@pytest.mark.parametrize('category,extra,scope_fields',[
    ('personal_facts',{'scope':'RUNNING'},['activity','running']),
    ('preferences',{},['unknown','unknown']),
    ('history',{'original_category':'preferences','scope':{'type':'project','id':'Demo'}},['project','Demo']),
    ('lessons',{'scope':{'invalid':'ignored'}},[]),
    ('projects',{'intent':'Build a brief','scope':{'invalid':'ignored'}},[]),
])
def test_identity_scope_and_category_compatibility_without_input_changes(category,extra,scope_fields):
    record=dict(project_id='Demo',key='tone',value='brief',text='Use brief replies.',
        domain='personal',source_ids=['m2','m1'],supporting_observations=[{'source_id':'m1'}],**extra)
    before=copy.deepcopy(record)
    assert record_version(category,record)==expected([category,'Demo','tone','brief',
        'Build a brief' if category=='projects' else 'Use brief replies.',['m2','m1'],'personal',*scope_fields])
    assert record==before


def test_invalid_identity_scope_remains_rejected_without_input_changes():
    record={'key':'tone','scope':{'type':'global','id':'unexpected'}}
    before=copy.deepcopy(record)
    with pytest.raises(ValueError,match='empty id'):
        record_version('preferences',record)
    assert record==before
