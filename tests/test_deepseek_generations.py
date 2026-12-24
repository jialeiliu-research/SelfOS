import pytest
from tests.test_deepseek_logs import payload,user

def directory(tmp_path):
    root=tmp_path/'logs';session=root/'--project--'/'session-one';session.mkdir(parents=True)
    return root,session

def discover(root,**kwargs):
    from selfos.sources.deepseek_generations import discover_generations
    return discover_generations(root,**kwargs)

def test_selects_highest_numeric_generation_only(tmp_path):
    root,session=directory(tmp_path)
    for version in (2,4,10): (session/('session.v'+str(version)+'.jsonl')).write_bytes(payload([user()]))
    result=discover(root)
    assert len(result)==1 and result[0]['version']==10
    assert result[0]['paths']==[str((session/'session.v10.jsonl').resolve())]

def test_raw_and_compressed_copies_share_generation(tmp_path):
    root,session=directory(tmp_path)
    for name in ('session.v4.jsonl','session.v4.jsonl.zstd'): (session/name).write_bytes(b'placeholder')
    result=discover(root)
    assert len(result)==1 and len(result[0]['paths'])==2

@pytest.mark.parametrize('name',['session.v04.jsonl','session.v0.jsonl','session.V4.jsonl','session.v4.jsonl.tmp','random.jsonl'])
def test_noncanonical_generation_names_are_not_imported(tmp_path,name):
    root,session=directory(tmp_path);(session/name).write_bytes(b'ignored')
    assert discover(root)==[]

def test_legacy_v0_is_classified_not_silently_rewritten(tmp_path):
    root,session=directory(tmp_path);(session/'session.jsonl').write_bytes(b'legacy')
    assert discover(root)[0]['version']==0

def test_corrupt_latest_remains_selected(tmp_path):
    root,session=directory(tmp_path)
    (session/'session.v4.jsonl').write_bytes(payload([user()]))
    (session/'session.v5.jsonl').write_bytes(b'corrupt newest')
    result=discover(root)
    assert result[0]['version']==5

def test_directory_exclusions_apply_before_session_listing(tmp_path):
    root,session=directory(tmp_path);(session/'session.v4.jsonl').write_bytes(payload([user()]))
    assert discover(root,exclusions=[str(session)])==[]

def test_cancel_does_not_return_partial_catalog(tmp_path):
    root,session=directory(tmp_path);(session/'session.v4.jsonl').write_bytes(payload([user()]))
    with pytest.raises(ValueError,match='cancel'):discover(root,cancel=lambda:True)

def test_bounded_listing_refuses_instead_of_omitting_sessions(tmp_path):
    root,session=directory(tmp_path);(session/'session.v4.jsonl').write_bytes(payload([user()]))
    with pytest.raises(ValueError):discover(root,max_entries=1)

def test_root_must_be_explicit_absolute_existing_directory(tmp_path):
    with pytest.raises(ValueError):discover('relative')
    with pytest.raises(ValueError):discover(tmp_path/'absent')

@pytest.mark.parametrize('limit',[True,0,20001])
def test_invalid_discovery_allowance_refused(tmp_path,limit):
    root,_=directory(tmp_path)
    with pytest.raises(ValueError):discover(root,max_entries=limit)
