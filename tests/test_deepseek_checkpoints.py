import shutil
import pytest
from tests.test_deepseek_directory import fixture,scan
from selfos.sources.selection import save_sources
from selfos.sources.compaction import prepare_sessions,part_fingerprint

def setup(tmp_path):
    root,path,selection=fixture(tmp_path)
    vault=tmp_path/'vault';vault.mkdir();save_sources(vault,selection)
    return vault,root,path,selection['entries'][0],selection

def test_shared_paged_checkpoint_matches_full_compaction(tmp_path):
    from selfos.storage.harness_scans import advance_scan,acknowledge_scan
    vault,root,_,entry,selection=setup(tmp_path)
    expected=prepare_sessions(scan(root,selection)['messages'],max_chars=60);actual=[]
    for _ in range(8):
        result=advance_scan(vault,entry,limits={'messages':1},max_chars=60)
        actual.extend(result['sealed_sessions'])
        if result['sealed_ids']:acknowledge_scan(vault,entry,result['sealed_ids'],max_chars=60)
        if result['status']=='complete':break
    assert result['status']=='complete' and actual==expected
    assert not advance_scan(vault,entry,max_chars=60)['sealed_sessions']

def test_pending_parts_are_returned_before_new_io(tmp_path,monkeypatch):
    from selfos.storage import harness_scans as scans
    vault,_,_,entry,_=setup(tmp_path)
    first=scans.advance_scan(vault,entry,max_chars=60)
    assert first['sealed_ids']
    monkeypatch.setattr(scans,'scan_native',lambda *a,**k:pytest.fail('Pending parts must not trigger another source scan'))
    assert scans.advance_scan(vault,entry,max_chars=60)==first

def test_published_parts_refuse_changed_originals(tmp_path):
    from selfos.storage.harness_scans import advance_scan,native_parts
    vault,_,path,entry,_=setup(tmp_path)
    first=advance_scan(vault,entry,max_chars=60)
    path.write_bytes(path.read_bytes()+b'bad committed row'+bytes([10]))
    with pytest.raises(ValueError):native_parts(vault,entry,first['sealed_ids'],max_chars=60)

def test_exact_root_copies_do_not_change_part_fingerprint(tmp_path):
    vault,root,_,_,selection=setup(tmp_path)
    first=scan(root,selection)['messages'];copy=tmp_path/'copy';shutil.copytree(root,copy)
    second_selection={**selection,'entries':[dict(kind='deepseek_directory',path=str(copy))]}
    second=scan(copy,second_selection)['messages']
    assert [m['id'] for m in first]==[m['id'] for m in second]
    assert part_fingerprint(first)==part_fingerprint(second)
