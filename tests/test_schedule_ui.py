"""Schedule controls belong in Settings and use the common localized dialog shell."""
from html.parser import HTMLParser

from selfos.web.rendering.dashboard import generate_dashboard
from selfos.web.i18n import catalogs


class Elements(HTMLParser):
    def __init__(self,page):super().__init__();self.items=[];self.feed(page)
    def handle_starttag(self,tag,attrs):self.items.append((tag,dict(attrs)))


def test_schedule_is_a_settings_child_with_independent_dismissal(tmp_path):
    page=generate_dashboard(tmp_path/'vault').read_text(encoding='utf-8')
    items=Elements(page).items
    assert any(attrs.get('data-selfos-action')=='settings.schedule' for tag,attrs in items)
    assert sum(tag=='dialog' and attrs.get('id')=='schedule-settings' for tag,attrs in items)==1
    assert any(attrs.get('data-selfos-action')=='schedule.close' and 'selfos-dismiss' in attrs.get('class','').split() for tag,attrs in items)
    assert any(attrs.get('id')=='schedule-limit' and attrs.get('max')=='12' for tag,attrs in items)


def test_schedule_catalog_is_complete_in_both_languages():
    locales=catalogs()['locales']
    for locale in ('en','zh-CN'):
        messages=locales[locale]['messages']
        for key in ('title','intro','enabled','sources','allowance','next','last','saved','error','outcome.stopped'):
            assert messages.get('schedule.'+key)
