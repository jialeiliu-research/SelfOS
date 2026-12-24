"""Fair bounded metadata discovery must reach files after the first sample."""
import pytest

def selection(root):return dict(version=1,roots=[str(root)],exclusions=[])

def test_metadata_cursor_eventually_reaches_all_files_without_repeating_first_sample(tmp_path):
    from selfos.sources.schedule_discovery import DirectoryCursor
    files=[]
    for name in ('newest','second','older'):
        path=tmp_path/(name+'.jsonl');path.write_bytes(b'not even conversation JSON');files.append(str(path))
    with DirectoryCursor(selection(tmp_path)) as cursor:
        results=[]
        for _ in range(10):
            batch=cursor.next_batch(entry_limit=1,file_limit=1)
            assert batch['scanned']<=1
            results+=batch['files']
            if batch['complete']:break
        assert batch['complete']
        assert set(results)==set(files) and len(results)==3

def test_saved_cursor_resumes_nested_directory_without_losing_later_files(tmp_path):
    from selfos.sources.schedule_discovery import DirectoryCursor
    paths=[]
    for folder in ('one','two'):
        root=tmp_path/folder;root.mkdir()
        for index in range(3):
            path=root/(str(index)+'.jsonl');path.write_text('synthetic',encoding='utf-8');paths.append(str(path))
    with DirectoryCursor(selection(tmp_path)) as cursor:
        first=cursor.next_batch(entry_limit=2,file_limit=1);state=cursor.state()
    found=first['files'][:]
    with DirectoryCursor(selection(tmp_path),state) as cursor:
        for _ in range(30):
            batch=cursor.next_batch(entry_limit=2,file_limit=1);found+=batch['files']
            assert batch['scanned']<=2
            if batch['complete']:break
    assert batch['complete']
    assert set(found)==set(paths) and len(found)==len(paths)

def test_privacy_exclusions_are_applied_before_directory_descent(tmp_path):
    from selfos.sources.schedule_discovery import DirectoryCursor
    private=tmp_path/'private';private.mkdir();(private/'secret.jsonl').write_bytes(b'secret')
    public=tmp_path/'public.jsonl';public.write_bytes(b'synthetic')
    selected=selection(tmp_path);selected['exclusions']=[str(private)]
    with DirectoryCursor(selected) as cursor:
        batch=cursor.next_batch()
    assert batch['files']==[str(public)] and batch['complete']

@pytest.mark.parametrize('value',[0,True,2001])
def test_discovery_rejects_invalid_or_unbounded_entry_limits(tmp_path,value):
    from selfos.sources.schedule_discovery import DirectoryCursor
    with DirectoryCursor(selection(tmp_path)) as cursor:
        with pytest.raises(ValueError):cursor.next_batch(entry_limit=value)


def test_large_saved_offset_replays_in_bounded_steps_then_reaches_later_files(tmp_path):
    from selfos.sources.schedule_discovery import DirectoryCursor
    for index in range(2100):
        (tmp_path/(str(index)+'.jsonl')).write_bytes(b'{}')
    with DirectoryCursor(selection(tmp_path)) as cursor:
        first=[]
        for _ in range(2001):first.extend(cursor.next_batch(entry_limit=1,file_limit=1)['files'])
        state=cursor.state()
    with DirectoryCursor(selection(tmp_path),state) as cursor:
        replay=cursor.next_batch(entry_limit=2000)
        assert replay['scanned']==2000 and replay['files']==[] and not replay['complete']
        remaining=[]
        for _ in range(100):
            batch=cursor.next_batch(entry_limit=2000);remaining.extend(batch['files'])
            if batch['complete']:break
    assert batch['complete'] and len(remaining)==99
    assert len(set(first+remaining))==2100


def test_bounded_conversation_read_rejects_a_file_exceeding_its_allowance(tmp_path):
    from selfos.sources.conversations import extract_conversations
    path=tmp_path/'session.jsonl';path.write_bytes(b'{}\n'*100)
    with pytest.raises(ValueError,match='limit'):
        extract_conversations([path],max_file_bytes=10)


def test_bounded_conversation_reader_cannot_expand_a_directory_into_a_scan(tmp_path):
    from selfos.sources.conversations import extract_conversations
    with pytest.raises(ValueError,match='file'):
        extract_conversations([tmp_path],max_file_bytes=1024)
