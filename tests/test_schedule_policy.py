"""Admission must stay off until valid explicit configuration is due."""
import pytest

def config():
    return dict(version=1,enabled=True,entries=[dict(kind='directory',path='C:/synthetic/source')],interval_minutes=15,max_requests=6)

@pytest.mark.parametrize('now,busy,action,next_run',[(999,False,'not_due',1000),(1000,False,'ready',1900),(10000,False,'ready',10900),(1000,True,'busy',1060)])
def test_deadline_admission_coalesces_overdue_work_without_catchup(now,busy,action,next_run):
    from selfos.knowledge.schedule_policy import decision
    assert decision(config(),dict(version=1,next_run=1000,last_result=None),now,busy)==dict(action=action,next_run=next_run)

def test_disabled_schedule_never_admits_even_when_overdue():
    from selfos.knowledge.schedule_policy import decision
    value=config();value['enabled']=False
    assert decision(value,dict(version=1,next_run=1,last_result=None),10000,False)==dict(action='disabled',next_run=None)

@pytest.mark.parametrize('field,value',[('max_requests',True),('max_requests',0),('max_requests',13),('interval_minutes',True),('interval_minutes',1),('enabled',1),('entries',[]),('version',True)])
def test_configuration_rejects_unbounded_or_implicit_work(field,value):
    from selfos.knowledge.schedule_policy import validate_config
    item=config();allowed=item['entries'];item[field]=value
    with pytest.raises(ValueError):validate_config(item,allowed)

def test_schedule_can_only_narrow_existing_selected_sources():
    from selfos.knowledge.schedule_policy import validate_config
    value=config()
    assert validate_config(value,value['entries'])==value
    with pytest.raises(ValueError):validate_config(value,[])

@pytest.mark.parametrize('deadline',[None,True,-1,float('nan'),float('inf'),'tomorrow',10**1000],ids=['absent','boolean','negative','nan','infinity','text','overflow'])
def test_corrupt_deadline_fails_closed(deadline):
    from selfos.knowledge.schedule_policy import decision
    assert decision(config(),dict(version=1,next_run=deadline,last_result=None),1000,False)==dict(action='invalid',next_run=None)
