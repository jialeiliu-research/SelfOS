"""Native fragment navigation reaches life cards after repeated cached upgrades."""
from pathlib import Path
import pytest
from tests.browser_paths import chromium_path
from selfos.web.i18n import catalogs,runtime
from selfos.web.rendering.product_layout import simplify_dashboard
from selfos.web.rendering.resources import frontend_text
from tests.test_cached_life_heading import CARD,CUSTOM_BEFORE,CUSTOM_AFTER
from selfos.web.rendering.refresh import refresh_dashboard
from selfos.web.rendering.navigation import life_presentation


def test_public_legacy_refresh_keyboard_navigation_ignores_textarea_and_custom_grid(tmp_path):
    playwright=pytest.importorskip('playwright.sync_api')
    chrome=chromium_path()
    if not chrome.exists():pytest.skip('Chromium unavailable')
    note='<div class="grid" id="dimension-cards">Example only</div>'
    hero='<div class="hero"><div class="overall"><span id="overall-title">Overall</span></div>  </div>'
    page='<html><head><meta charset="utf-8"><style>.custom-section{height:1400px}.life-grid{height:600px}</style></head><body>'+hero+'<textarea id="note">'+note+'</textarea><div class="grid"><section class="custom-section">Custom projects</section></div><div class="grid life-grid" id="my-life-grid">'+CARD+'</div></body></html>'
    for _ in range(3):page=refresh_dashboard(page)
    with playwright.sync_playwright() as p:
        browser=p.chromium.launch(executable_path=str(chrome),headless=True)
        tab=browser.new_page(viewport=dict(width=390,height=844))
        tab.route('http://selfos.test/**',lambda route:route.fulfill(status=200,content_type='text/html',body=life_presentation(page,detail=True) if route.request.url.endswith('/life') else page))
        tab.goto('http://selfos.test/')
        assert tab.locator('#note').input_value()==note
        assert tab.locator('#dimension-cards').count()==1
        tab.locator('a.knowledge-overall').focus();tab.keyboard.press('Enter')
        tab.wait_for_url('**/life')
        assert tab.locator('.selfos-page-back').get_attribute('href')=='/'
        assert tab.locator('#my-life-grid').is_visible()
        browser.close()


@pytest.mark.parametrize('locale,width',[('en',1280),('en',390),('zh-CN',1280),('zh-CN',390)])
@pytest.mark.parametrize('identity',['dimension-cards','my-life-grid'])
def test_overall_fragment_reaches_the_life_grid_not_custom_content(tmp_path,locale,width,identity):
    playwright=pytest.importorskip('playwright.sync_api')
    chrome=chromium_path()
    if not chrome.exists():pytest.skip('Chromium unavailable')
    css='body{margin:16px}.grid{margin:16px 0}#custom-before{min-height:1400px}#custom-after{min-height:900px}.life-grid{min-height:300px}a{display:inline-block;padding:12px}'
    page='<html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'+runtime()+'<style>'+frontend_text('styles/tokens.css')+css+'</style></head><body><a id="overall" class="knowledge-overall" href="#dimension-cards">Overall</a>'+CUSTOM_BEFORE+'<div class="grid life-grid" id="'+identity+'" tabindex="-1">'+CARD+'</div>'+CUSTOM_AFTER+'</body></html>'
    for _ in range(3):page=simplify_dashboard(page)
    with playwright.sync_playwright() as p:
        browser=p.chromium.launch(executable_path=str(chrome),headless=True)
        tab=browser.new_page(viewport=dict(width=width,height=844))
        tab.route('http://selfos.test/**',lambda route:route.fulfill(status=200,content_type='text/html',body=life_presentation(page,detail=True) if route.request.url.endswith('/life') else page))
        tab.goto('http://selfos.test/')
        tab.evaluate('(locale)=>selfosI18n.setLocale(locale)',locale)
        assert tab.locator('#life-heading').count()==1
        assert tab.locator('#dimension-cards').count()==1
        assert tab.locator('#life-heading').inner_text()==catalogs()['locales'][locale]['messages']['product.life']
        tab.locator('#overall').focus();tab.keyboard.press('Enter')
        tab.wait_for_url('**/life')
        assert tab.locator('.life-grid').is_visible()
        assert not tab.locator('#custom-before').is_visible()
        assert tab.locator('.selfos-page-back').get_attribute('href')=='/'
        assert tab.evaluate('document.documentElement.scrollWidth<=innerWidth')
        # URL changes precede the new document's final layout/compositor frame.
        tab.wait_for_load_state('load')
        tab.evaluate('document.fonts.ready.then(()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve))))')
        tab.screenshot(path=str(tmp_path/f'{locale}-{width}-{identity}.png'), animations='disabled')
        browser.close()
