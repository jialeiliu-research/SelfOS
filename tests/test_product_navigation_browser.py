"""Everyday navigation remains bounded and advanced tools remain discoverable."""
import json
import threading
from collections import Counter
from http.server import ThreadingHTTPServer as BaseThreadingHTTPServer

import pytest
from chromium_fixture import run_chromium


class ThreadingHTTPServer(BaseThreadingHTTPServer):
    request_queue_size = 64


@pytest.mark.parametrize('locale,width', [('en', 390), ('zh-CN', 1280)])
@pytest.mark.parametrize('returning', [False, True])
def test_product_primary_navigation_settings_and_drafts(tmp_path, monkeypatch, locale, width, returning):
    from selfos.web import server as runtime
    from selfos.web.rendering.dashboard import generate_dashboard
    from selfos.sources.selection import save_sources
    app = tmp_path / 'app';vault = app / 'vault';vault.mkdir(parents=True)
    if returning:
        from tests.browser.integration_fixture import create_profile
        create_profile(app)
    canonical = vault / '.knowledge_pipeline.json'
    before = canonical.read_bytes() if canonical.exists() else None
    sources = tmp_path / 'synthetic conversations';sources.mkdir()
    save_sources(vault, dict(roots=[str(sources)], exclusions=[]))
    dashboard = generate_dashboard(vault)
    monkeypatch.setattr(runtime, 'ROOT', app);monkeypatch.setattr(runtime, 'VAULT', vault);monkeypatch.setattr(runtime, 'DASHBOARD', dashboard)
    monkeypatch.setattr('selfos.providers.client.request_opener', lambda *a, **k: pytest.fail('Navigation called a provider'))
    counts = Counter()
    class Handler(runtime.Handler):
        def do_GET(self):
            counts['GET ' + self.path.split('?')[0]] += 1
            return super().do_GET()
        def do_POST(self):
            counts['POST ' + self.path.split('?')[0]] += 1
            return super().do_POST()
    server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    expression = r'''(async()=>{
      const get=id=>document.getElementById(id),assert=(v,m)=>{if(!v)throw Error(m)},wait=async f=>{for(let i=0;i<150;i++){if(f())return;await new Promise(r=>setTimeout(r,20))}throw Error('timeout')};
      selfosI18n.setLocale(LOCALE);const visible=n=>!!n&&getComputedStyle(n).display!=='none'&&n.getBoundingClientRect().width>0;
      const imports=[...document.querySelectorAll('[data-product-intent="import"]')].filter(visible),asks=[...document.querySelectorAll('[data-product-intent="ask"]')].filter(visible);
      assert(imports.length===1&&asks.length===1,'one import/ask primary purpose');
      assert(get('knowledge-library').contains(get('knowledge-quality')),'retention report is contextual to knowledge');
      for(const id of ['knowledge-btn','harvest-btn','staging-btn','knowledge-settings-entry','uploads-open','import-center-open'])assert(!visible(get(id)),'legacy duplicate '+id);
      get('chat-input').value='Preserved question draft';asks[0].click();assert(get('chat-input').value==='Preserved question draft'&&get('chat-mode').value==='knowledge','ask focuses without sending');assert(document.activeElement===get('chat-input'),'composer focused');
      imports[0].click();await wait(()=>get('import-center-dialog').open&&get('import-center-sources').textContent.includes('synthetic conversations'));
      assert(get('import-center-setup').contains(get('onboarding-welcome')),'first use setup is contextual');
      if(!RETURNING){await wait(()=>!get('onboarding-welcome').hidden);get('onboarding-welcome').querySelector('button').click();await wait(()=>get('onboarding-dialog').open);assert(!get('import-center-dialog').open,'welcome transfers single modal ownership');selfosUI.module('onboarding').close();assert(!document.querySelector('dialog[open]'),'setup close leaves knowledge accessible');}
      selfosUI.module('import-center').close();
      await selfosUI.module('settings').open();document.querySelector('[data-selfos-action="settings.import_preferences"]').click();await wait(()=>get('knowledge-settings').open);assert(!get('app-settings').open,'single settings handoff');selfosUI.module('import-settings').close();
      await selfosUI.module('settings').open();document.querySelector('[data-selfos-action="settings.life"]').click();assert(get('harvest-modal').classList.contains('open')&&!get('app-settings').open,'life tools accessible');selfosUI.module('jobs').close();
      await selfosUI.module('settings').open();document.querySelector('[data-selfos-action="settings.staging"]').click();assert(get('staging-modal').classList.contains('open')&&!get('app-settings').open,'staged tools accessible');selfosUI.module('staging').close();
      await selfosUI.module('settings').open();document.querySelector('[data-selfos-action="settings.sources"]').click();await wait(()=>get('import-center-dialog').open);assert(!get('app-settings').open,'sources contextual handoff');selfosUI.module('import-center').close();
      const filters=get('kb-filter-disclosure');assert(filters&&!filters.open,'filters initially progressive');filters.querySelector('summary').click();assert(filters.open,'native keyboard-capable disclosure');
      get('kb-date-from').value='2026-01-01';filters.querySelector('summary').click();assert(get('kb-date-from').value==='2026-01-01','closing keeps filter');filters.open=true;
      assert(get('life-heading')&&document.querySelector('.grid'),'life section named');
      selfosUI.teardown(document);get('chat-panel').replaceWith(get('chat-panel').cloneNode(true));get('knowledge-library').replaceWith(get('knowledge-library').cloneNode(true));selfosUI.init(document);assert(get('chat-input').value==='Preserved question draft','remount retained draft');assert(get('kb-filter-disclosure').open&&get('kb-date-from').value==='2026-01-01','remount retained disclosure and filter');
      selfosUI.module('chat').toggle();get('kb-filter-disclosure').open=false;assert(document.querySelector('.knowledge-overall').getAttribute('href')==='/life','Overall dedicated page');assert(getComputedStyle(document.querySelector('[data-selfos-life-panel]')).display==='none','details hidden on home');const detail=await(await fetch('/life')).text();const parsed=new DOMParser().parseFromString(detail,'text/html');assert(parsed.body.dataset.selfosPage==='life'&&parsed.querySelector('.selfos-page-back').getAttribute('href')==='/'&&parsed.querySelector('[data-selfos-life-panel]'),'dedicated details with Back');return 'product navigation verified';
    })()'''.replace('LOCALE', json.dumps(locale)).replace('RETURNING', json.dumps(returning))
    try:
        assert 'product navigation verified' in run_chromium(tmp_path, f'http://127.0.0.1:{server.server_port}', expression, width=width)
        assert counts['GET /__knowledge_stream__'] == 0 and counts['GET /__harvest_stream__'] == 0
        assert counts['POST /__knowledge_qa__'] == 0 and counts['POST /__model_test__'] == 0
        assert (canonical.read_bytes() if canonical.exists() else None) == before
    finally:
        server.shutdown();server.server_close()
