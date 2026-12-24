import json
import pytest
from tests.test_relationship_service import prepare,add_request


def published(vault):
    from selfos.app.relationships import related_records,change_relationship
    _,ids=prepare(vault)
    return change_relationship(vault,add_request(related_records(vault,ids[0]),ids))


def test_same_transaction_restores_relationship_metadata_and_head(tmp_path):
    from selfos.storage.change_restore import restore_changes
    from selfos.storage.files import _locked
    from selfos.storage.relationships import load_relationships
    from selfos.storage.change_receipts import read_head
    result=published(tmp_path)
    with _locked(tmp_path):restored=restore_changes(tmp_path,result['backup_id'])
    assert restored['restored']==result['backup_id']
    assert load_relationships(tmp_path)['actions']==[]
    assert read_head(tmp_path)['hashes']['relationships'] is None
    assert not (tmp_path/'.knowledge_pending.json').exists()


def test_restore_rejects_relationship_bytes_changed_after_publication(tmp_path):
    from selfos.storage.change_restore import restore_changes
    from selfos.storage.files import _locked
    result=published(tmp_path)
    path=tmp_path/'.knowledge_relationships.json';ledger=json.loads(path.read_text())
    ledger['actions'][0]['edge']['note']='External change.'
    path.write_text(json.dumps(ledger));before=path.read_bytes()
    with _locked(tmp_path),pytest.raises(ValueError):restore_changes(tmp_path,result['backup_id'])
    assert path.read_bytes()==before


@pytest.mark.parametrize('locale,label',[('en','Knowledge connections'),('zh-CN','知识关联')])
def test_relationship_audit_kind_is_localized(locale,label):
    from selfos.web.i18n import translate
    assert translate('changes.relationship',locale)==label
