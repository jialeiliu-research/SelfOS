"""Cached Overall cards must upgrade to native links without changing scores."""
from pathlib import Path

import pytest
from tests.browser_paths import chromium_path

from selfos.web.rendering.navigation import life_presentation
from selfos.web.rendering.refresh import refresh_dashboard


LEGACY = '<aside class="knowledge-overall" aria-labelledby="overall-title"><div class="overall"><span id="overall-title">Overall</span><strong>7.5</strong></div></aside>'
PAGE = '<html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"></head><body><section class="knowledge-overview">'+LEGACY+'</section><div class="grid"><div class="card" data-key="health">Synthetic health</div></div></body></html>'


def test_cached_aside_becomes_a_link_and_preserves_score():
    page = PAGE
    for _ in range(3):
        page = refresh_dashboard(page)
        assert '<a class="knowledge-overall" aria-labelledby="overall-title" href="/life">' in page
        assert '<strong>7.5</strong></div></a>' in page
        assert '<aside class="knowledge-overall"' not in page


@pytest.mark.parametrize('wrapper', ['<template>{}</template>', '<div inert>{}</div>', '<textarea>{}</textarea>'])
def test_inert_legacy_card_is_not_upgraded(wrapper):
    markup = wrapper.format(LEGACY)
    assert markup == life_presentation(markup)


@pytest.mark.parametrize('href', ['', " href='#dimension-cards'"])
def test_cached_link_with_missing_or_single_quoted_href_is_navigable(href):
    page = '<a class="knowledge-overall"'+href+'>Overall</a>'
    assert life_presentation(page) == '<a class="knowledge-overall" href="/life">Overall</a>'


@pytest.mark.parametrize('locale,width', [('en', 390), ('zh-CN', 1280)])
@pytest.mark.parametrize('activation', ['click', 'Enter'])
def test_cached_overall_actually_opens_life_and_returns(locale, width, activation):
    playwright = pytest.importorskip('playwright.sync_api')
    chrome = chromium_path()
    if not chrome.exists():
        pytest.skip('Chromium unavailable')
    home = refresh_dashboard(PAGE)
    detail = life_presentation(home, detail=True)
    with playwright.sync_playwright() as p:
        browser = p.chromium.launch(executable_path=str(chrome), headless=True)
        tab = browser.new_page(viewport=dict(width=width, height=844))
        tab.route('http://selfos.test/**', lambda route: route.fulfill(status=200, content_type='text/html', body=detail if route.request.url.endswith('/life') else home))
        tab.goto('http://selfos.test/')
        tab.evaluate('(locale)=>selfosI18n.setLocale(locale)', locale)
        card = tab.locator('.knowledge-overall')
        assert not tab.locator('[data-selfos-life-panel]').is_visible()
        if activation == 'click':
            card.locator('strong').click()
        else:
            card.focus()
            tab.keyboard.press('Enter')
        tab.wait_for_url('**/life', timeout=3000)
        assert tab.locator('[data-selfos-life-panel]').is_visible()
        tab.locator('.selfos-page-back').click()
        tab.wait_for_url('http://selfos.test/', timeout=3000)
        assert not tab.locator('[data-selfos-life-panel]').is_visible()
        assert card.locator('strong').inner_text() == '7.5'
        browser.close()
