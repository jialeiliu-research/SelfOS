import json

from selfos.web.rendering.dashboard import generate_dashboard
from selfos.web.rendering.refresh import refresh_dashboard
from selfos.web.rendering.resources import frontend_text
from selfos.web.i18n import catalogs


def test_tasks_dialog_refresh_has_one_owner_and_accessible_close(tmp_path):
    page = generate_dashboard(tmp_path / 'vault').read_text(encoding='utf-8')
    for _ in range(3):
        page = refresh_dashboard(page)
        assert page.count('id="tasks-dialog"') == 1
        assert page.count('data-selfos-module="tasks"') == 1
        assert page.count('id="tasks-open"') == 1
    assert 'data-selfos-action="tasks.close"' in page
    assert 'data-i18n-aria-label="tasks.close"' in page
    assert 'maxlength="2000"' in page
    assert 'id="tasks-save"' in page


def test_task_locale_keys_and_frontend_module_are_packaged():
    data = catalogs()
    for key in ('tasks.title', 'tasks.permission', 'tasks.knowledge_changed', 'tasks.undo_boundary'):
        assert key in data['locales']['en']['messages']
        assert key in data['locales']['zh-CN']['messages']
    script = frontend_text('scripts/tasks.js')
    assert "register('tasks'" in script
    assert 'AbortController' in script
    assert 'textContent' in script
