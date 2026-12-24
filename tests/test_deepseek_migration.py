import json
from pathlib import PurePosixPath
import pytest
from tests.test_deepseek_directory import fixture, scan
from selfos.sources.documents import source_metadata
from selfos.sources.selection import save_sources
from selfos.app.migration import export_package, import_package, _validate_foreign_selection


def test_native_metadata_survives_portable_roundtrip(tmp_path):
    root,_,selection=fixture(tmp_path,1)
    message=scan(root,selection)['messages'][0]
    vault=tmp_path/'source/vault';vault.mkdir(parents=True)
    save_sources(vault,selection)
    metadata=source_metadata(message)
    (vault/'.knowledge_pipeline.json').write_text(json.dumps(dict(sources={message['id']:metadata})),encoding='utf-8')
    package=export_package(vault,vault.parent)
    destination=tmp_path/'dest/vault'
    result=import_package(destination,destination.parent,package)
    saved=json.loads((destination/'.knowledge_pipeline.json').read_text(encoding='utf-8'))
    assert saved['sources'][message['id']]==metadata
    assert result['sources'][0]['status']=='resolved'


def test_foreign_native_root_and_descendant_exclusion_are_syntax_only():
    selection=dict(version=2,roots=[],entries=[dict(kind='deepseek_directory',path='/home/synthetic/logs')],
        exclusions=['/home/synthetic/logs/project'],privacy_exclusions=[],project_exclusions=[])
    _validate_foreign_selection(selection,PurePosixPath)
    selection['exclusions']=['/outside']
    with pytest.raises(ValueError):
        _validate_foreign_selection(selection,PurePosixPath)


def test_foreign_copy_metadata_can_be_rebound_to_new_explicit_local_copy(tmp_path):
    import base64,copy,os
    root,_,selection=fixture(tmp_path,1)
    message=scan(root,selection)['messages'][0]
    source=source_metadata(message)
    foreign='posix' if os.name=='nt' else 'nt'
    foreign_root='/synthetic/logs' if foreign=='posix' else 'C:/synthetic/logs'
    for locator in [source['source_locator'],*source['source_locators']]:
        locator.update(root=foreign_root,session_path=foreign_root+'/project/session',
            path=foreign_root+'/project/session/session.v4.jsonl')
    source['path']=source['source_locator']['path']
    package=dict(format='selfos-portable',version=1,origin_platform=foreign,origin_vault='',
        files={'.knowledge_pipeline.json':base64.b64encode(json.dumps({'sources':{source['id']:source}}).encode()).decode()})
    vault=tmp_path/'destination'
    result=import_package(vault,tmp_path/'configuration',package)
    assert result['sources'][0]['status']=='unresolved'
    saved=json.loads((vault/'.knowledge_pipeline.json').read_text(encoding='utf-8'))['sources'][source['id']]
    merged=source_metadata(message,saved)
    from selfos.sources.adapters import verify_source
    verified=verify_source(vault,merged,selection)
    assert verified['id']==source['id']
    assert len(verified['source_locators'])==1
