import re, os, sys, tempfile, subprocess, socket, time, json, shutil
from pathlib import Path
from urllib.request import urlopen
from playwright.sync_api import sync_playwright, expect

repo=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(repo),str(repo/'src')]
from tests.browser.integration_fixture import create_profile, ModelFixture
root=Path(tempfile.mkdtemp(prefix='selfos-react-'))
profile=create_profile(root)
env=dict(os.environ,PYTHONPATH=str(repo/'src'),LOCALAPPDATA=str(root/'private'),PYTHONIOENCODING='utf-8')
with socket.socket() as s:
    s.bind(('127.0.0.1',0)); port=s.getsockname()[1]
url=f'http://127.0.0.1:{port}'
log=(root/'server.log').open('w',encoding='utf8')
p=subprocess.Popen([sys.executable,'-u','-m','selfos','serve','--root',str(root),'--port',str(port),'--no-browser'],env=env,stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT)
out=root/'evidence';out.mkdir(exist_ok=True)
try:
    for _ in range(100):
        try:
            if urlopen(url+'/auth/status',timeout=1).status==200:break
        except Exception: time.sleep(.1)
    else:raise AssertionError((root/'server.log').read_text())
    with ModelFixture() as model, sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=os.environ.get('SELFOS_TEST_CHROME'),headless=True)
        page=browser.new_page(viewport={'width':1440,'height':1000});errors=[]
        page.on('pageerror',lambda e:errors.append(str(e)))
        page.goto(url);expect(page.get_by_role('heading',name='Create your password')).to_be_visible()
        assert page.request.get(url+'/__knowledge__').status==401
        assert page.request.get(url+'/react-assets/../private.txt').status in (401,404)
        page.get_by_label('Password',exact=True).fill('synthetic long password');page.get_by_label('Confirm password').fill('synthetic long password')
        page.get_by_role('button',name='Create your password').click()
        expect(page.get_by_role('heading',name='Your knowledge. A little clearer.')).to_be_visible()
        page.get_by_role('button',name='Projects',exact=True).click()
        expect(page.get_by_role('heading',name='Fixture Search Project',exact=True)).to_be_visible()
        page.get_by_role('heading',name='Fixture Search Project',exact=True).click()
        detail=page.get_by_role('dialog',name='Knowledge record');expect(detail).to_be_visible()
        from tests.browser.react_tools import verify_tools
        verify_tools(page,root,profile,url,out,model)
        page.get_by_role('heading',name='Fixture Search Project',exact=True).click()
        detail=page.get_by_role('dialog',name='Knowledge record')
        detail.get_by_role('button',name='Close / 关闭').click()
        page.get_by_role('searchbox').fill('nonexistent-synthetic');expect(page.get_by_text('No matching records. Try a different search.')).to_be_visible()
        page.get_by_role('searchbox').fill('');expect(page.get_by_role('heading',name='Fixture Search Project',exact=True)).to_be_visible()
        page.screenshot(path=str(out/'english-desktop.png'),full_page=True)
        page.get_by_role('button',name='Model and network',exact=True).click()
        settings=page.get_by_role('dialog',name='Model and network');expect(settings).to_be_visible()
        settings.get_by_role('combobox',name=re.compile('Provider')).select_option('openai')
        settings.get_by_label('Model and network',exact=True).fill('synthetic-model')
        settings.get_by_label('API endpoint',exact=True).fill(model.base_url)
        settings.get_by_label(re.compile('API key')).fill('synthetic-fixture-key')
        settings.get_by_role('combobox',name=re.compile('Proxy mode')).select_option('direct')
        settings.get_by_role('button',name='Save',exact=True).click();expect(settings.get_by_text('✓ Saved')).to_be_visible()
        settings.get_by_role('button',name='Load available models').click()
        available=settings.get_by_role('combobox',name=re.compile('Available models'))
        expect(available).to_be_visible()
        available.select_option('synthetic-edited-model')
        expect(settings.get_by_label('Model and network',exact=True)).to_have_value('synthetic-edited-model')
        model.fail_test=True
        settings.get_by_label('Model and network',exact=True).fill('synthetic-edited-model')
        settings.get_by_role('button',name='Save & test connection').click();expect(settings.get_by_role('alert')).to_be_visible()
        model.fail_test=False
        settings.get_by_role('button',name='Save & test connection').click();expect(settings.get_by_text('✓ Connection passed')).to_be_visible()
        assert page.request.get(url+'/__model_settings__').json()['model']=='synthetic-edited-model'
        settings.get_by_role('button',name='Close / 关闭').click()
        page.get_by_role('button',name='Ask your knowledge',exact=True).click()
        chat=page.get_by_role('dialog',name='Conversation',exact=True)
        chat.get_by_role('button',name='General conversation').click()
        chat.get_by_role('textbox').fill('Synthetic hello');chat.get_by_role('button',name='Send',exact=True).click()
        expect(chat.get_by_text('Fixture model connection passed.')).to_be_visible()
        chat.get_by_role('button',name='Close / 关闭').click()
        # Isolate the extraction scenario from correction and history receipts.
        # This target is created by this harness, never a user vault.
        assert root.name.startswith('selfos-react-') and root.resolve().is_relative_to(Path(tempfile.gettempdir()).resolve())
        assert profile['vault'].resolve()==root.resolve()/'vault'
        shutil.rmtree(profile['vault'])
        profile['vault'].mkdir()
        # Round-trip the reviewed export into this empty synthetic destination.
        model_file=root/'.selfos-model.json';saved_model=model_file.read_bytes();model_file.unlink()
        page.get_by_role('button',name='Tools ↗',exact=True).click()
        menu=page.get_by_role('dialog',name='Tools',exact=True)
        menu.get_by_role('button').filter(has=page.get_by_role('heading',name='Privacy and migration',exact=True)).click()
        privacy=page.get_by_role('dialog',name='Privacy and migration',exact=True)
        privacy.locator('input[type=file]').set_input_files(str(out/'synthetic-portable.json'))
        privacy.get_by_role('button',name='Import package',exact=True).click()
        page.get_by_role('dialog',name='Confirm change',exact=True).get_by_role('button',name='Confirm',exact=True).click()
        expect(privacy.get_by_text('Import completed. Source resolution report:',exact=True)).to_be_visible()
        assert (profile['vault']/'.knowledge_pipeline.json').exists()
        privacy.locator(':scope > header button').click();menu.locator(':scope > header button').click()
        if model_file.exists():model_file.unlink()
        model_file.write_bytes(saved_model)
        shutil.rmtree(profile['vault']);profile['vault'].mkdir()
        (profile['vault']/'PROFILE.md').write_text('- Preferred name: Fixture User')
        page.get_by_role('button',name='Import sources',exact=True).click()
        imp=page.get_by_role('dialog',name='Import sources',exact=True)
        imp.get_by_label('Source folders, one absolute path per line').fill(str(profile['source_root']))
        imp.get_by_role('button',name='Save source selection').click()
        before=len(model.requests)
        imp.get_by_role('button',name='Preview a sample',exact=True).click();expect(imp.get_by_text('Sample ready',exact=True)).to_be_visible()
        assert len(model.requests)==before,'Preview called model'
        imp.get_by_role('button',name='Start processing',exact=True).click()
        confirm=page.get_by_role('dialog',name='Start processing',exact=True)
        confirm.get_by_role('button',name='Start processing',exact=True).click()
        expect(imp.get_by_role('log')).to_contain_text('Processing completed',timeout=60000)
        assert len(model.extraction_sessions)==2,model.extraction_sessions
        assert all(stamp.startswith('2026-01-0') for batch in model.extraction_sessions for stamp in batch)
        imp.get_by_role('button',name='Close / 关闭').click()
        # Restore through React, then recover the same selected fixture sample.
        page.get_by_role('button',name='Tools ↗',exact=True).click()
        menu=page.get_by_role('dialog',name='Tools',exact=True)
        menu.get_by_role('button').filter(has=page.get_by_role('heading',name='Import settings and recovery',exact=True)).click()
        prefs=page.get_by_role('dialog',name='Import settings and recovery',exact=True)
        prefs.get_by_role('button',name='Undo last import',exact=True).click()
        page.get_by_role('dialog',name='Confirm operation',exact=True).get_by_role('button',name='Confirm',exact=True).click()
        expect(prefs.get_by_text('Last import restored; backups retained.',exact=True)).to_be_visible()
        prefs.locator(':scope > header button').click();menu.locator(':scope > header button').click()
        page.get_by_role('button',name='Import sources',exact=True).click()
        imp=page.get_by_role('dialog',name='Import sources',exact=True)
        imp.get_by_role('button',name='Preview a sample',exact=True).click()
        expect(imp.get_by_text('Sample ready',exact=True)).to_be_visible()
        imp.get_by_role('button',name='Start processing',exact=True).click()
        page.get_by_role('dialog',name='Start processing',exact=True).get_by_role('button',name='Start processing',exact=True).click()
        expect(imp.get_by_role('log')).to_contain_text('Processing completed',timeout=60000)
        imp.get_by_role('button',name='Close / 关闭').click()
        from selfos.app.knowledge_qa import _snapshot, _citation_revision
        state,rows,policy,_=_snapshot(profile['vault'])
        row,record,sources,_=rows[0]
        reference={**row,'revision':_citation_revision(state,record,sources,policy)}
        page.route('**/__knowledge_qa__',lambda route:route.fulfill(json={'reply':'Synthetic grounded response.','answer_kind':'grounded','references':[reference],'inferences':[]}))
        page.get_by_role('button',name='Ask your knowledge',exact=True).click()
        chat=page.get_by_role('dialog',name='Conversation',exact=True)
        chat.get_by_role('textbox').fill('Synthetic knowledge question')
        chat.get_by_role('button',name='Send',exact=True).click()
        expect(chat.get_by_text('Synthetic grounded response.')).to_be_visible()
        chat.get_by_role('button',name=re.compile(re.escape(row['title']))).click()
        detail=page.get_by_role('dialog',name='Knowledge record',exact=True)
        expect(detail).to_be_visible()
        detail.locator('.source-link').first.click()
        original=page.get_by_role('dialog',name='Original source',exact=True)
        expect(original.locator('.source-text')).not_to_be_empty()
        original.get_by_role('button',name='Close / 关闭').click()
        detail.get_by_role('button',name='Close / 关闭').click()
        chat.get_by_role('button',name='Close / 关闭').click()
        page.get_by_role('button',name='中文',exact=True).click()
        page.set_viewport_size({'width':390,'height':844})
        expect(page.get_by_role('heading',name='你的知识，清晰一点。')).to_be_visible()
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
        page.screenshot(path=str(out/'chinese-mobile.png'),full_page=True)
        page.get_by_role('button',name='工具 ↗',exact=True).click()
        mobile_tools=page.get_by_role('dialog',name='工具',exact=True)
        expect(mobile_tools).to_be_visible()
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
        mobile_tools.screenshot(path=str(out/'tools-chinese-mobile.png'))
        mobile_tools.locator(':scope > header button').click()
        page.goto(url+'/legacy');expect(page.get_by_role('dialog',name='工具',exact=True)).to_be_visible()
        page.goto(url+'/life');expect(page.get_by_role('dialog',name='生活概览',exact=True)).to_be_visible()
        page.goto(url);page.get_by_role('button',name='退出登录').click()
        expect(page.get_by_role('heading',name='登录',exact=True)).to_be_visible()
        assert page.request.get(url+'/__knowledge__').status==401
        assert not errors,errors
        assert all(path.read_bytes()==data for path,data in profile['original_bytes'].items())
        (out/'result.json').write_text(json.dumps({'ok':True,'page_errors':errors,'model_requests':len(model.requests),'preview_model_calls':0,'original_sources_preserved':True,'url':url},indent=2))
        browser.close()
    print('React smoke passed: '+str(out))
finally:
    p.terminate()
    try:p.wait(timeout=10)
    except subprocess.TimeoutExpired:p.kill();p.wait()
    log.close()
