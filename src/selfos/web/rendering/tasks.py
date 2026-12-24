"""Refresh one task dialog and lifecycle owner without changing user data."""
import re
from selfos.web.rendering.resources import frontend_text


def integrate_tasks(page):
    page = re.sub(r'<!-- selfos-tasks-start -->.*?<!-- selfos-tasks-end -->', '', page, flags=re.S)
    page = re.sub(r'<button\b[^>]*\bid="tasks-open"[^>]*>.*?</button>', '', page, flags=re.S)
    button = '<button id="tasks-open" type="button" class="harvest-btn" data-selfos-action="tasks.open" data-i18n="tasks.title">Tasks</button>'
    if '<div class="header-btns">' in page:
        page = page.replace('<div class="header-btns">', '<div class="header-btns">' + button, 1)
    else:
        page = page.replace('<body>', '<body>' + button, 1)
    component = '<!-- selfos-tasks-start --><style id="selfos-tasks-style">' + frontend_text('styles/tasks.css') + '</style>'
    component += frontend_text('templates/tasks.html')
    component += '<script data-selfos-module="tasks" data-selfos-generation="1">' + frontend_text('scripts/tasks.js') + '</script><!-- selfos-tasks-end -->'
    return page.replace('</body>', component + '</body>', 1)
