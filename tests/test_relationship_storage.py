"""Relationship metadata is contained, bounded and never silently discarded."""
import pytest


def test_missing_ledger_is_an_explicit_empty_profile(tmp_path):
    from selfos.storage.relationships import load_relationships
    assert load_relationships(tmp_path)==dict(version=1,actions=[],receipts={})


def test_encoded_actions_round_trip_without_rewriting_the_file(tmp_path):
    from selfos.storage.relationships import encode_relationships,load_relationships
    from tests.test_relationship_policy import added
    ledger,_,_=added();content=encode_relationships(ledger)
    path=tmp_path/'.knowledge_relationships.json';path.write_bytes(content)
    assert load_relationships(tmp_path)==ledger and path.read_bytes()==content


@pytest.mark.parametrize('content',[b'{invalid',b'{"version":true,"actions":[],"receipts":{}}',b'x'*(2*1024*1024+1)],ids=['broken-json','boolean-version','oversize'])
def test_corrupt_or_oversized_ledger_bytes_are_preserved(tmp_path,content):
    from selfos.storage.relationships import load_relationships
    path=tmp_path/'.knowledge_relationships.json';path.write_bytes(content)
    with pytest.raises(ValueError):load_relationships(tmp_path)
    assert path.read_bytes()==content


def test_foreign_symlink_ledger_cannot_be_read(tmp_path):
    from selfos.storage.relationships import load_relationships
    vault=tmp_path/'vault';vault.mkdir();outside=tmp_path/'outside.json';outside.write_text('{"version":1,"actions":[],"receipts":{}}',encoding='utf-8')
    try:(vault/'.knowledge_relationships.json').symlink_to(outside)
    except OSError:pytest.skip('symlinks unavailable')
    with pytest.raises(ValueError):load_relationships(vault)
