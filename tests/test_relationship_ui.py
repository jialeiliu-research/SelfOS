from selfos.web.rendering.dashboard import generate_dashboard
from selfos.web.i18n import catalogs

def test_connection_assets_and_labels_are_shipped_with_the_detail_view(tmp_path):
    page=generate_dashboard(tmp_path/'vault').read_text(encoding='utf-8')
    assert page.count('data-selfos-module="relationships"')==1
    assert 'data-selfos-relationships' in page
    locales=catalogs()['locales']
    for locale in ('en','zh-CN'):
        for key in ('title','model','accepted','rejected','unavailable','back','suggest','error'):
            assert locales[locale]['messages'].get('relationships.'+key)
        assert locales[locale]['messages'].get('privacy.relationship_history')
