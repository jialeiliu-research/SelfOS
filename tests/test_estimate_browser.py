"""Actual browser copy distinguishes bounded estimates from recorded usage."""
import os
import json
from pathlib import Path
import pytest
from tests.browser_paths import chromium_path
from selfos.web.i18n import runtime
from selfos.web.rendering.resources import frontend_text


def estimate_page(template, owner):
    # Mount the real feature owner; onboarding also registers unrelated modules.
    return ('<html><head>' + runtime() + '<script>' + frontend_text('scripts/ui-runtime.js')
            + '</script></head><body>' + frontend_text('templates/workload.html')
            + frontend_text(template) + '<script>window.selfosUI.module('
            + json.dumps(owner) + ').init(document);</script></body></html>')


def test_native_reopen_refreshes_metadata_and_stale_blocks_start(tmp_path):
    playwright = pytest.importorskip('playwright.sync_api')
    chrome = chromium_path()
    if not chrome.exists(): pytest.skip('Chromium unavailable')
    html=estimate_page('templates/onboarding.html', 'harness')
    preview=dict(id='a'*32,sessions=[dict(project_id='sample',messages=[])],workload=dict(status='ready',remaining_requests=7))
    calls=[]
    with playwright.sync_playwright() as p:
        browser=p.chromium.launch(executable_path=str(chrome),headless=True)
        page=browser.new_page()
        def route(request):
            calls.append(request.request.url)
            result=preview if '__knowledge_native_preview__' in request.request.url else dict(status='stale')
            request.fulfill(status=200,content_type='application/json',body=json.dumps(result))
        page.route('http://selfos.test/**',route)
        page.goto('http://selfos.test/')
        page.set_content(html)
        page.evaluate('document.getElementById("onboarding-dialog").showModal();document.querySelectorAll("[data-onboarding-step]").forEach(node=>node.hidden=false)')
        page.evaluate('window.selfosHarness.update({entries:[{kind:"opencode_database",path:"fixture.db"}]},[],false)')
        page.locator('[data-native-preview]').click()
        page.wait_for_function('!document.getElementById("native-start").disabled')
        page.locator('#native-close').click()
        page.locator('[data-native-preview]').click()
        page.wait_for_function('document.getElementById("native-estimate")?.textContent.includes(window.selfosI18n.t("workload.estimate_stale"))')
        assert page.locator('#native-start').is_disabled()
        assert sum('__knowledge_native_preview__' in url for url in calls)==1
        assert sum('__knowledge_preview_estimate__' in url for url in calls)==1
        assert not any('__knowledge_stream__' in url for url in calls)
        browser.close()


def test_estimate_copy_locales_unknown_and_stale(tmp_path):
    playwright = pytest.importorskip('playwright.sync_api')
    chrome = chromium_path()
    if not chrome.exists(): pytest.skip('Chromium unavailable')
    html = '<html><head><meta name="viewport" content="width=device-width">' + runtime() + '</head><body><div id="estimate"></div><input id="draft" value="my draft"><script>' + frontend_text('scripts/workload-estimates.js') + '</script></body></html>'
    with playwright.sync_playwright() as p:
        browser = p.chromium.launch(executable_path=str(chrome), headless=True)
        page = browser.new_page(viewport=dict(width=390, height=844))
        page.set_content(html)
        data = dict(status='ready', selected_parts=3, unique_parts=2, published_parts=1,
                    saved_extraction_parts=0, new_extraction_parts=1,
                    new_extraction_source_tokens=dict(low=100, high=300), remaining_requests=7, diagnostics=[])
        for locale in ('en', 'zh-CN'):
            page.evaluate('(locale)=>window.selfosI18n.setLocale(locale)', locale)
            page.evaluate('(data)=>window.selfosEstimate.render(document.getElementById("estimate"),data)', data)
            copy = page.locator('#estimate').inner_text()
            assert '100' in copy and '300' in copy and '7' in copy
            assert page.locator('#draft').input_value() == 'my draft'
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
        data.update(published_parts=None, saved_extraction_parts=None, new_extraction_parts=None,
                    new_extraction_source_tokens=None, remaining_requests=None)
        page.evaluate('(data)=>window.selfosEstimate.render(document.getElementById("estimate"),data)', data)
        assert '未知' in page.locator('#estimate').inner_text()
        assert page.evaluate('(data)=>window.selfosEstimate.blocked(data)', data)
        page.evaluate('window.selfosEstimate.render(document.getElementById("estimate"),{status:"stale"})')
        assert '100' not in page.locator('#estimate').inner_text()
        assert page.evaluate('window.selfosEstimate.blocked({status:"stale"})')
        browser.close()


def test_upload_reopen_keeps_selection_and_refreshes_only_estimate(tmp_path):
    playwright=pytest.importorskip('playwright.sync_api')
    chrome=chromium_path()
    if not chrome.exists():pytest.skip('Chromium unavailable')
    html=estimate_page('templates/uploads.html', 'uploads')
    calls=[]
    preview=dict(id='b'*32,sessions=[{}],cached_parts=0,budget_limit=12,partial_coverage=False,workload=dict(status='ready',remaining_requests=7))
    with playwright.sync_playwright() as p:
        browser=p.chromium.launch(executable_path=str(chrome),headless=True)
        page=browser.new_page()
        def route(request):
            url=request.request.url;calls.append(url)
            if '__knowledge_upload_preview__' in url:result=preview
            elif '__knowledge_preview_estimate__' in url:result=dict(status='stale')
            elif '__knowledge_uploads__' in url:result=dict(items=[dict(id='doc',original_filename='sample.md',status='uploaded')],total=1)
            else:result=dict(provider='anthropic',model='synthetic')
            request.fulfill(status=200,content_type='application/json',body=json.dumps(result))
        page.route('http://selfos.test/**',route);page.goto('http://selfos.test/');page.set_content(html)
        page.locator('#uploads-open').click();page.locator('#uploads-list input').check();page.locator('#uploads-preview').click()
        page.wait_for_function('!document.getElementById("uploads-organize").disabled')
        page.locator('#uploads-close').click();page.locator('#uploads-open').click()
        page.wait_for_function('document.getElementById("uploads-estimate")?.textContent.includes(window.selfosI18n.t("workload.estimate_stale"))')
        assert page.locator('#uploads-list input').is_checked()
        assert page.locator('#uploads-organize').is_disabled()
        assert sum('__knowledge_upload_preview__' in url for url in calls)==1
        assert sum('__knowledge_preview_estimate__' in url for url in calls)==1
        browser.close()


def test_native_selection_invalidation_releases_busy_without_accepting_late_result(tmp_path):
    playwright=pytest.importorskip('playwright.sync_api')
    chrome=chromium_path()
    if not chrome.exists():pytest.skip('Chromium unavailable')
    html=estimate_page('templates/onboarding.html', 'harness')
    pending=[]
    with playwright.sync_playwright() as p:
        browser=p.chromium.launch(executable_path=str(chrome),headless=True);page=browser.new_page()
        def route(request):
            if '__knowledge_native_preview__' in request.request.url:pending.append(request)
            else:request.fulfill(status=200,body='')
        page.route('http://selfos.test/**',route);page.goto('http://selfos.test/');page.set_content(html)
        page.evaluate('document.getElementById("onboarding-dialog").showModal();document.querySelectorAll("[data-onboarding-step]").forEach(node=>node.hidden=false);selfosHarness.update({entries:[{kind:"opencode_database",path:"fixture.db"}]},[],false)')
        page.locator('[data-native-preview]').click();page.wait_for_function('document.getElementById("native-more").disabled')
        page.evaluate('selfosHarness.update({entries:[{kind:"opencode_database",path:"fixture.db"}],project_exclusions:["changed"]},[],false)')
        assert page.locator('#native-more').is_enabled()
        assert page.locator('#native-start').is_disabled()
        page.locator('#native-more').click()
        page.wait_for_timeout(100)
        assert len(pending)==2
        preview=dict(id='a'*32,sessions=[dict(project_id='sample',messages=[])],workload=dict(status='ready',remaining_requests=7))
        pending[0].fulfill(status=200,content_type='application/json',body=json.dumps(preview));page.wait_for_timeout(100)
        assert page.locator('#native-more').is_disabled()
        assert page.locator('#native-start').is_disabled()
        pending[1].fulfill(status=200,content_type='application/json',body=json.dumps(preview))
        page.wait_for_function('!document.getElementById("native-start").disabled')
        browser.close()
