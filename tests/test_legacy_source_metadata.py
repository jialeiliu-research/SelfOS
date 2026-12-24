"""Old provenance registries must not break current read-only settings."""
import json
import os
import pytest
from selfos.sources.selection import load_sources

def test_large_legacy_provenance_is_recognized_without_rewriting_or_scanning(tmp_path,monkeypatch):
    root=tmp_path/'synthetic';root.mkdir()
    registry={str(i):dict(path=str(root/('x'*200+str(i)+'.jsonl')),source='codex') for i in range(300)}
    original=json.dumps(registry).encode();assert len(original)>65536
    path=tmp_path/'.knowledge_sources.json';path.write_bytes(original)
    def unexpected_enumeration(*args,**kwargs):pytest.fail('Loading settings must not enumerate conversations')
    with monkeypatch.context() as guard:
        guard.setattr(os,'scandir',unexpected_enumeration)
        result=load_sources(tmp_path,defaults=[root])
    assert result==dict(version=1,roots=[str(root)],exclusions=[])
    assert path.read_bytes()==original and list(root.iterdir())==[]

def test_large_current_configuration_still_obeys_small_settings_limit(tmp_path):
    path=tmp_path/'.knowledge_sources.json'
    path.write_bytes(b' '*65536+b'{"version":1,"roots":[],"exclusions":[]}')
    with pytest.raises(ValueError):load_sources(tmp_path,defaults=[])

def test_legacy_provenance_read_is_bounded(tmp_path):
    (tmp_path/'.knowledge_sources.json').write_bytes(b'x'*(4*1024*1024+1))
    with pytest.raises(ValueError):load_sources(tmp_path,defaults=[])

def test_invalid_source_metadata_reports_knowledge_error_instead_of_bad_question(tmp_path):
    from selfos.app.knowledge_qa import question_context,KnowledgeQAError
    (tmp_path/'.knowledge_sources.json').write_bytes(b'invalid json')
    with pytest.raises(KnowledgeQAError) as error:question_context(tmp_path)
    assert error.value.code=='knowledge_unavailable'
