import json
from pathlib import Path

import pytest

from selfos.app import library
from selfos.storage import files


@pytest.mark.parametrize('filename', ['.knowledge_pipeline.json', '.knowledge_corrections.json'])
@pytest.mark.parametrize('winerror', [5, 32, 33])
def test_search_recovers_from_transient_windows_sharing(tmp_path, monkeypatch, filename, winerror):
    (tmp_path / '.knowledge_pipeline.json').write_text('{}', encoding='utf-8')
    (tmp_path / '.knowledge_corrections.json').write_text(
        json.dumps({'version': 1, 'actions': []}), encoding='utf-8')
    read = Path.read_text
    attempts = []
    def interrupted(path, *args, **kwargs):
        if path.name == filename:
            attempts.append(path)
            if len(attempts) < 3:
                error = PermissionError('Synthetic Windows sharing violation')
                error.winerror = winerror
                raise error
        return read(path, *args, **kwargs)
    monkeypatch.setattr(Path, 'read_text', interrupted)
    monkeypatch.setattr(files.time, 'sleep', lambda _: None)
    assert library.list_knowledge(tmp_path)['total'] == 0
    assert len(attempts) == 3


@pytest.mark.parametrize('winerror,expected_attempts', [(None, 1), (32, 5)])
def test_search_does_not_hide_permanent_read_errors(tmp_path, monkeypatch, winerror, expected_attempts):
    (tmp_path / '.knowledge_pipeline.json').write_text('{}', encoding='utf-8')
    read = Path.read_text
    attempts = []
    error = PermissionError('Synthetic permanent denial')
    if winerror is not None:
        error.winerror = winerror
    def denied(path, *args, **kwargs):
        if path.name == '.knowledge_pipeline.json':
            attempts.append(path)
            raise error
        return read(path, *args, **kwargs)
    monkeypatch.setattr(Path, 'read_text', denied)
    monkeypatch.setattr(files.time, 'sleep', lambda _: None)
    with pytest.raises(PermissionError) as caught:
        library.list_knowledge(tmp_path)
    assert caught.value is error
    assert len(attempts) == expected_attempts


def test_search_does_not_treat_corrupt_corrections_as_empty(tmp_path):
    (tmp_path / '.knowledge_pipeline.json').write_text('{}', encoding='utf-8')
    (tmp_path / '.knowledge_corrections.json').write_text('{broken', encoding='utf-8')
    with pytest.raises(json.JSONDecodeError):
        library.list_knowledge(tmp_path)
