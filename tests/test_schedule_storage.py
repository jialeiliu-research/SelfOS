"""Schedule metadata cannot admit work by default or escape the vault."""
import json,os
import pytest

def test_missing_schedule_is_disabled_without_writing_or_scanning(tmp_path):
    from selfos.storage.schedule import load_schedule
    result=load_schedule(tmp_path)
    assert result['config']['enabled'] is False
    assert result['state']['next_run'] is None
    assert list(tmp_path.iterdir())==[]

def test_atomic_round_trip_keeps_config_and_state_together(tmp_path):
    from selfos.storage.schedule import load_schedule,save_schedule
    source=tmp_path/'source';source.mkdir()
    cfg=dict(version=1,enabled=True,entries=[dict(kind='directory',path=str(source))],interval_minutes=60,max_requests=2)
    state=dict(version=1,next_run=3600,last_result=None)
    save_schedule(tmp_path,cfg,state)
    assert load_schedule(tmp_path)==dict(config=cfg,state=state)
    assert not list((tmp_path/'.knowledge_schedule').glob('tmp*'))

@pytest.mark.parametrize('payload',[b'x'*16385,b'not json',b'{"config": {"enabled": true}, "state": {}}'],ids=['oversize','invalid-json','incomplete-config'])
def test_corrupt_or_oversize_metadata_is_not_loaded_as_enabled(tmp_path,payload):
    from selfos.storage.schedule import load_schedule
    folder=tmp_path/'.knowledge_schedule';folder.mkdir();(folder/'settings.json').write_bytes(payload)
    with pytest.raises(ValueError):load_schedule(tmp_path)

def test_metadata_directory_link_cannot_write_outside_vault(tmp_path):
    from selfos.storage.schedule import load_schedule
    vault=tmp_path/'vault';vault.mkdir();outside=tmp_path/'outside';outside.mkdir()
    try:os.symlink(outside,vault/'.knowledge_schedule',target_is_directory=True)
    except OSError:pytest.skip('Directory symlinks unavailable')
    with pytest.raises(ValueError):load_schedule(vault)
    assert list(outside.iterdir())==[]
