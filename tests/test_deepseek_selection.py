import pytest
from selfos.sources.selection import validate_selection,allowed_source

def selected(path,**patch):
    return dict(version=2,entries=[dict(kind='deepseek_directory',path=str(path))],exclusions=[],project_exclusions=[],**patch)

def test_typed_root_is_explicit_and_not_a_generic_conversation_root(tmp_path):
    selection=validate_selection(selected(tmp_path),require_available=True)
    assert selection['roots']==[]
    assert selection['entries']==[dict(kind='deepseek_directory',path=str(tmp_path.resolve()))]
    assert allowed_source(tmp_path/'project/session/session.v4.jsonl',selection)

def test_directory_and_privacy_exclusions_are_enforced(tmp_path):
    value=selected(tmp_path);value['exclusions']=[str(tmp_path/'private')]
    value['privacy_exclusions']=[str(tmp_path/'sensitive')]
    selection=validate_selection(value)
    assert not allowed_source(tmp_path/'private/session.v4.jsonl',selection)
    assert not allowed_source(tmp_path/'sensitive/session.v4.jsonl',selection)

def test_native_permission_requires_the_typed_source(tmp_path):
    from selfos.sources.selection import allowed_native
    entry=dict(kind='deepseek_directory',path=str(tmp_path))
    assert allowed_native(entry,validate_selection(selected(tmp_path)))
    ordinary=validate_selection(dict(version=1,roots=[str(tmp_path)],exclusions=[]))
    assert not allowed_native(entry,ordinary)

def test_external_root_does_not_receive_permission(tmp_path):
    from selfos.sources.selection import allowed_native
    assert not allowed_native(dict(kind='deepseek_directory',path=str(tmp_path/'other')),validate_selection(selected(tmp_path)))

def test_missing_or_file_root_refused_when_availability_required(tmp_path):
    with pytest.raises(ValueError):validate_selection(selected(tmp_path/'missing'),require_available=True)
    file=tmp_path/'file';file.write_text('not a directory')
    with pytest.raises(ValueError):validate_selection(selected(file),require_available=True)
