"""Known cached controls are demoted without erasing custom UI or life data."""
from html.parser import HTMLParser

import pytest


class Controls(HTMLParser):
    def __init__(self, page):
        super().__init__();self.items={};self.feed(page)
    def handle_starttag(self, tag, attrs):
        attrs=dict(attrs)
        if attrs.get('id'):
            self.items.setdefault(attrs['id'], []).append(attrs)


@pytest.mark.parametrize('identity', ['knowledge-btn', 'harvest-btn', 'staging-btn', 'knowledge-settings-entry',
    'uploads-open', 'import-center-open', 'lang-toggle'])
def test_cached_duplicate_control_is_context_only_and_keeps_owner_anchor(identity):
    from selfos.web.rendering.product_layout import simplify_dashboard
    page = '<html><head></head><body><button id="' + identity + '" class="harvest-btn" data-selfos-action="fixture.action">Old action</button></body></html>'
    result = simplify_dashboard(page)
    attrs = Controls(result).items[identity]
    assert len(attrs) == 1 and 'data-selfos-context-only' in attrs[0]
    assert attrs[0]['data-selfos-action'] == 'fixture.action'
    assert 'Old action' in result


def test_layout_preserves_unknown_controls_scripts_scores_and_repeated_upgrade():
    from selfos.web.rendering.product_layout import simplify_dashboard
    life = '<aside class="knowledge-overall" data-score="6.3">Overall 6.3</aside><div class="grid"><div class="card" data-key="health" data-score="7">Synthetic health</div></div>'
    custom = '<button id="custom-control" data-selfos-action="custom.keep">Custom action</button><script data-selfos-module="custom-owner">window.syntheticCustom=true;</script>'
    page = '<html><head><style id="custom-style">.fixture{color:red}</style></head><body><button id="knowledge-btn">Build</button>' + custom + life + '</body></html>'
    for _ in range(3):
        page = simplify_dashboard(page)
        assert custom in page
        assert '<a class="knowledge-overall" data-score="6.3" href="/life">Overall 6.3</a>' in page
        assert life.split('<div class="grid">')[1] in page
        assert 'data-selfos-life-panel' in page
        assert page.count('id="custom-style"') == 1
        assert len(Controls(page).items['knowledge-btn']) == 1
        assert len(Controls(page).items['selfos-product-ui']) == 1
    assert 'data-selfos-context-only' not in Controls(page).items['custom-control'][0]


def test_only_known_raw_vault_footer_is_upgraded():
    from selfos.web.rendering.product_layout import simplify_dashboard
    legacy = '<footer>SelfOS · Source: vault/ · <a href="vault/90_Inbox/">View digest</a></footer>'
    custom = '<footer id="custom-footer">Keep this user footer</footer>'
    result = simplify_dashboard('<html><head></head><body>' + legacy + custom + '</body></html>')
    assert 'href="vault/90_Inbox/"' not in result
    assert 'data-i18n="product.footer"' not in result
    assert custom in result


def test_footer_upgrade_does_not_overlap_inner_reserved_controls():
    from selfos.web.rendering.product_layout import simplify_dashboard
    page = '<html><head></head><body><footer>SelfOS <button id="knowledge-btn">Old action</button><a href="vault/90_Inbox/">Digest</a></footer><main>Keep body</main></body></html>'
    result = simplify_dashboard(page)
    assert '<main>Keep body</main>' in result
    assert result.count('<footer') == result.count('</footer>') == 1
    assert 'Old action' in result
    assert len(Controls(result).items['knowledge-btn']) == 1


@pytest.mark.parametrize('custom', ['<button id="custom-control" data-selfos-action="custom.keep">Custom</button>', 'Extra user footer content', '<script>window.customFooter=true;</script>'])
def test_customized_legacy_footer_preserves_unknown_content(custom):
    from selfos.web.rendering.product_layout import simplify_dashboard
    page = '<html><head></head><body><footer>SelfOS · Source: vault/ · ' + custom + '<a href="vault/90_Inbox/">View digest</a></footer></body></html>'
    assert custom in simplify_dashboard(page)
