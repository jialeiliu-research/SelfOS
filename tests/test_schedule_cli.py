"""Scheduled CLI selection cannot fall back to general conversation discovery."""
import sys

import pytest

from tests.test_schedule_sources import setup


def test_scheduled_dry_run_reports_only_the_sealed_preview(tmp_path,monkeypatch,capsys):
    from selfos.app.schedule_sources import ScheduleSources
    from selfos.app import knowledge_cli
    vault,root,path,config=setup(tmp_path)
    with ScheduleSources(vault) as sources:work=sources.prepare(config)
    monkeypatch.setattr(knowledge_cli,'local_roots',lambda:pytest.fail('default discovery'))
    monkeypatch.setattr(knowledge_cli,'extract_conversations',lambda *a,**k:pytest.fail('general scan'))
    monkeypatch.setattr(sys,'argv',['knowledge','--root',str(vault.parent),'--vault',str(vault),'--schedule-preview',work['id'],'--dry-run'])
    knowledge_cli.main()
    output=capsys.readouterr().out
    assert 'scheduled' in output.lower() and 'scanning local' not in output.lower()
    assert not (vault/'.knowledge_pipeline.json').exists()


def test_invalid_schedule_preview_fails_without_fallback(tmp_path,monkeypatch):
    from selfos.app import knowledge_cli
    monkeypatch.setattr(knowledge_cli,'local_roots',lambda:pytest.fail('default discovery'))
    monkeypatch.setattr(sys,'argv',['knowledge','--root',str(tmp_path),'--schedule-preview','../invalid','--dry-run'])
    with pytest.raises(SystemExit) as exit:
        knowledge_cli.main()
    assert exit.value.code==1
