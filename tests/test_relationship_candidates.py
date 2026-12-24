import json
import pytest
from tests.test_relationship_service import prepare

def test_picker_shows_only_permitted_other_records(tmp_path):
    from selfos.app.relationships import relationship_candidates
    data,ids=prepare(tmp_path)
    view=relationship_candidates(tmp_path,ids[0])
    assert [item['id'] for item in view['items']]==[ids[1]]
    assert len(view['revision'])==64
    (tmp_path/'.knowledge_sources.json').write_text(json.dumps(dict(version=1,roots=[],exclusions=[],privacy_exclusions=[data['sources']['source-2']['path']])))
    assert relationship_candidates(tmp_path,ids[0])['items']==[]

@pytest.mark.parametrize('query,offset,limit',[(True,0,20),('x'*161,0,20),('',True,20),('',0,101)])
def test_picker_query_bounds(tmp_path,query,offset,limit):
    from selfos.app.relationships import relationship_candidates
    _,ids=prepare(tmp_path)
    with pytest.raises(ValueError):relationship_candidates(tmp_path,ids[0],query,offset,limit)
