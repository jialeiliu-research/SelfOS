import base64
import copy
import json
import pytest
from tests.test_relationship_service import prepare,add_request


def origin(vault):
    from selfos.app.relationships import related_records,change_relationship
    vault.mkdir();data,ids=prepare(vault)
    folder=vault/'synthetic-conversations';folder.mkdir()
    for identity,source in data['sources'].items():
        path=folder/(identity+'.jsonl');path.write_text('{}')
        source.update(source='claude',path=str(path))
    (vault/'.knowledge_pipeline.json').write_text(json.dumps(data))
    (vault/'.knowledge_sources.json').write_text(json.dumps(dict(version=1,roots=[str(folder)],exclusions=[])))
    change_relationship(vault,add_request(related_records(vault,ids[0]),ids))
    return data,ids


@pytest.mark.parametrize('audit',['none','all'])
def test_portable_relationships_keep_feedback_and_source_anchors(tmp_path,audit):
    from selfos.app.migration import export_package,import_package
    from selfos.app.relationships import related_records
    from selfos.storage.relationships import load_relationships
    vault=tmp_path/'origin';_,ids=origin(vault)
    package=export_package(vault,tmp_path/'config',audit=audit)
    assert '.knowledge_relationships.json' in package['files']
    raw=base64.b64decode(package['files']['.knowledge_relationships.json'])
    anchors=json.loads(raw)['actions'][0]['edge']
    assert str(vault) not in json.dumps(anchors)
    destination=tmp_path/'destination'
    import_package(destination,tmp_path/'destination-config',package)
    assert load_relationships(destination)['actions']==load_relationships(vault)['actions']
    assert related_records(destination,ids[0])['items'][0]['target']['id']==ids[1]


def test_export_prunes_excluded_connection_and_its_receipt(tmp_path):
    from selfos.app.migration import export_package
    vault=tmp_path/'origin';data,_=origin(vault)
    selection=json.loads((vault/'.knowledge_sources.json').read_text())
    selection['privacy_exclusions']=[data['sources']['source-2']['path']]
    (vault/'.knowledge_sources.json').write_text(json.dumps(selection))
    package=export_package(vault,tmp_path/'config')
    raw=json.loads(base64.b64decode(package['files']['.knowledge_relationships.json']))
    assert raw['actions']==[] and raw['receipts']=={}


@pytest.mark.parametrize('invalid',[{'version':True,'actions':[],'receipts':{}},{'version':1,'actions':[],'receipts':{},'unexpected':True}])
def test_malformed_relationship_package_is_rejected_before_any_write(tmp_path,invalid):
    from selfos.app.migration import export_package,import_package
    vault=tmp_path/'origin';origin(vault)
    package=export_package(vault,tmp_path/'config')
    package['files']['.knowledge_relationships.json']=base64.b64encode(json.dumps(invalid).encode()).decode()
    destination=tmp_path/'destination'
    with pytest.raises(ValueError):import_package(destination,tmp_path/'destination-config',package)
    assert not destination.exists() or not list(destination.iterdir())


def test_audit_export_preserves_valid_noncanonical_json_bytes(tmp_path):
    from selfos.app.migration import export_package,import_package
    from selfos.app.change_publication import publish_changes
    from selfos.storage.files import _locked
    vault=tmp_path/'origin';origin(vault)
    package=export_package(vault,tmp_path/'config')
    pretty=json.dumps(json.loads(base64.b64decode(package['files']['.knowledge_relationships.json'])),indent=2).encode()
    package['files']['.knowledge_relationships.json']=base64.b64encode(pretty).decode()
    intermediate=tmp_path/'intermediate'
    import_package(intermediate,tmp_path/'intermediate-config',package)
    with _locked(intermediate):
        publish_changes(intermediate,{'.knowledge_pipeline.json':(intermediate/'.knowledge_pipeline.json').read_bytes()},'20261116T010001-abcdefabcdef',1,kind='import')
    audited=export_package(intermediate,tmp_path/'intermediate-config',audit='all')
    assert base64.b64decode(audited['files']['.knowledge_relationships.json'])==pretty
    import_package(tmp_path/'destination',tmp_path/'destination-config',audited)


def test_raw_backups_cannot_reintroduce_excluded_relationship_notes(tmp_path):
    from selfos.app.migration import export_package
    from selfos.app.relationships import related_records,change_relationship
    vault=tmp_path/'origin';data,ids=origin(vault)
    view=related_records(vault,ids[0]);edge=view['items'][0]['id']
    change_relationship(vault,dict(operation='remove',target=edge,revision=view['revision'],request_id='synthetic-remove-0001'))
    selected=json.loads((vault/'.knowledge_sources.json').read_text())
    selected['privacy_exclusions']=[data['sources']['source-2']['path']]
    (vault/'.knowledge_sources.json').write_text(json.dumps(selected))
    with pytest.raises(ValueError,match='without audit history or backups'):
        export_package(vault,tmp_path/'config',include_backups=True)


def test_restored_away_ledger_still_checks_historical_backup_privacy(tmp_path):
    from selfos.app.migration import export_package
    from selfos.app.relationships import related_records,change_relationship
    from selfos.storage.relationships import load_relationships
    from selfos.storage.files import _locked
    from selfos.storage.change_restore import restore_changes
    vault=tmp_path/'origin';data,ids=origin(vault)
    original=load_relationships(vault)['receipts']['synthetic-request-0001']['backup_id']
    view=related_records(vault,ids[0])
    removal=change_relationship(vault,dict(operation='remove',target=view['items'][0]['id'],revision=view['revision'],request_id='synthetic-remove-0001'))
    with _locked(vault):
        restore_changes(vault,removal['backup_id'])
        restore_changes(vault,original)
    assert not (vault/'.knowledge_relationships.json').exists()
    selected=json.loads((vault/'.knowledge_sources.json').read_text())
    selected['privacy_exclusions']=[data['sources']['source-2']['path']]
    (vault/'.knowledge_sources.json').write_text(json.dumps(selected))
    with pytest.raises(ValueError,match='without audit history or backups'):
        export_package(vault,tmp_path/'config',include_backups=True)


def test_privacy_writer_cannot_change_rules_mid_export(tmp_path,monkeypatch):
    import threading
    import selfos.app.relationship_migration as migration
    import selfos.sources.selection as selection
    from selfos.app.migration import export_package
    vault=tmp_path/'origin';data,_=origin(vault)
    value=json.loads((vault/'.knowledge_sources.json').read_text())
    value['privacy_exclusions']=[data['sources']['source-2']['path']]
    ready=threading.Event();go=threading.Event();writing=threading.Event();finished=threading.Event();errors=[]
    original_write=selection.write_metadata;original_filter=migration.portable_relationships
    def observed_write(*args,**kwargs):
        writing.set();return original_write(*args,**kwargs)
    monkeypatch.setattr(selection,'write_metadata',observed_write)
    def writer():
        ready.set();go.wait(5)
        try:
            try:selection.save_sources(vault,value)
            except ValueError:
                assert finished.wait(5)
                selection.save_sources(vault,value)
        except Exception as error:errors.append(error)
    worker=threading.Thread(target=writer);worker.start();assert ready.wait(5)
    def filtered(*args,**kwargs):
        result=original_filter(*args,**kwargs);go.set()
        assert not writing.wait(1),'Privacy rules changed between connection filtering and package publication'
        return result
    monkeypatch.setattr(migration,'portable_relationships',filtered)
    try:package=export_package(vault,tmp_path/'config')
    finally:go.set();finished.set();worker.join(5)
    assert not worker.is_alive() and not errors and writing.is_set()
    exported=json.loads(base64.b64decode(package['files']['.knowledge_sources.json']))
    assert not exported.get('privacy_exclusions')
