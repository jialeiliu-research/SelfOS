"""Real React controls against a temporary authenticated synthetic backend."""
import json
import re
import time
from playwright.sync_api import expect


def verify_tools(page, root, profile, url, out,model):
    # Keep graph acceptance bounded; timeline still has 45 independent entries.
    seed_path=profile['vault']/'.knowledge_pipeline.json'
    seed=json.loads(seed_path.read_text());seed['lessons']=seed['lessons'][:5]+seed['lessons'][-1:]
    seed_path.write_text(json.dumps(seed))
    def dialog(title):
        value=page.get_by_role('dialog',name=title,exact=True)
        expect(value).to_be_visible()
        return value
    def close(value):value.locator(':scope > header button').click()
    def tools():
        page.get_by_role('button',name='Tools ↗',exact=True).click()
        return dialog('Tools')
    def open_tool(menu,title):menu.get_by_role('button').filter(has=page.get_by_role('heading',name=title,exact=True)).click()
    def read_connections(path):
        for _ in range(10):
            response=page.request.get(url+path)
            value=response.json()
            if response.ok:return value
            if value.get('code')!='relationships_busy':raise AssertionError(value)
            time.sleep(.05)
        raise AssertionError('Relationship read remained busy')
    # Limit all source operations to invented fixture files from the start.
    response=page.request.post(url+'/__onboarding__',data={'action':'save_sources','sources':{'roots':[str(profile['source_root']),str(profile['ui_sources'])],'exclusions':[]}})
    assert response.ok,response.text()
    project=page.request.get(url+'/__knowledge__?category=projects').json()['items'][0]
    detail=dialog('Knowledge record')
    detail.get_by_role('button',name='Project timeline').click()
    timeline=dialog('Project timeline')
    expect(timeline.locator('.timeline-list .tool-card').first).to_be_visible()
    timeline.get_by_role('button',name='Read more',exact=True).click()
    expect(timeline.locator('.timeline-list .tool-card').first).to_be_visible()
    close(timeline)
    detail.get_by_role('button',name='Correct knowledge').click()
    correction=dialog('Knowledge corrections')
    correction.get_by_label('Corrected text').fill('Synthetic corrected project intent')
    correction.get_by_role('button',name='Save correction',exact=True).click()
    confirm=dialog('Confirm correction');confirm.get_by_role('button',name='Confirm',exact=True).click()
    expect(correction.get_by_text('Saved',exact=True)).to_be_visible()
    assert page.request.get(url+'/__knowledge__?category=projects').json()['items'][0]['summary']=='Synthetic corrected project intent'
    correction.get_by_role('button',name='Undo correction').last.click()
    dialog('Confirm correction').get_by_role('button',name='Confirm',exact=True).click()
    expect(correction.get_by_role('button',name='Undo correction')).to_have_count(0)
    assert page.request.get(url+'/__knowledge__?category=projects').json()['items'][0]['summary']==project['summary']
    close(correction)
    detail.get_by_role('button',name='Related knowledge',exact=True).click()
    relations=dialog('Related knowledge')
    relations.get_by_role('button',name='Choose a record',exact=True).click()
    select=relations.get_by_role('combobox',name=re.compile('Related record'))
    expect(select.locator('option')).not_to_have_count(1)
    target=select.locator('option').nth(1).get_attribute('value')
    select.select_option(target)
    relations.get_by_role('button',name='Add connection',exact=True).click()
    dialog('Add connection').get_by_role('button',name='Confirm',exact=True).click()
    expect(relations.get_by_text('Connection change saved',exact=True)).to_be_visible()
    connections=[]
    for offset in range(0,300,100):
        result=read_connections('/__knowledge_relationships__?record='+project['id']+'&limit=100&offset='+str(offset))
        connections.extend(result['items'])
        if not result['has_more']:break
    user=next(x for x in connections if x['origin']=='user')
    assert user['target']['id']==target
    for step in range(15):
        if relations.get_by_role('button',name='Remove connection').count():break
        with page.expect_response(lambda response: response.status==200 and '/__knowledge_relationships__?' in response.url and 'mode=candidates' not in response.url and 'offset='+str((step+1)*20) in response.url):
            relations.locator(':scope > .actions').get_by_role('button',name='Read more',exact=True).click()
        expect(relations.locator('.tool-list')).to_be_visible()
    relations.get_by_role('button',name='Remove connection').first.click()
    dialog('Remove connection').get_by_role('button',name='Confirm',exact=True).click()
    expect(relations.get_by_text('Connection change saved',exact=True)).to_be_visible()
    close(relations);close(detail)
    # Stable history pagination and evidence use actual publication receipts.
    menu=tools();open_tool(menu,'Knowledge changes')
    history=dialog('Knowledge changes')
    expect(history.locator('button.record').first).to_be_visible()
    history.locator('button.record').filter(has_text='User correction').first.click()
    event=dialog('Operation details');expect(event.locator('.compare-grid').first).to_be_visible()
    close(event);close(history)
    open_tool(menu,'Scheduled processing')
    schedule=dialog('Conversation schedule')
    expect(schedule.get_by_label('Enable scheduled organization')).not_to_be_checked()
    schedule.get_by_role('button',name='Save schedule',exact=True).click()
    dialog('Save schedule').get_by_role('button',name='Confirm',exact=True).click()
    expect(schedule.get_by_text('Schedule saved',exact=True)).to_be_visible()
    assert page.request.get(url+'/__knowledge_schedule__').json()['config']['enabled'] is False
    close(schedule)
    open_tool(menu,'Privacy and migration')
    privacy=dialog('Privacy and migration')
    privacy.get_by_role('button',name='Prepare export').click()
    expect(privacy.get_by_role('button',name='Download package')).to_be_visible()
    with page.expect_download() as result:privacy.get_by_role('button',name='Download package').click()
    download=out/'synthetic-portable.json';result.value.save_as(download)
    package=json.loads(download.read_text())
    assert 'synthetic long password' not in download.read_text()
    assert 'synthetic-fixture-key' not in download.read_text()
    assert isinstance(package,dict)
    close(privacy)
    open_tool(menu,'Import settings and recovery')
    prefs=dialog('Import settings and recovery')
    prefs.get_by_label('Domains, separated by commas').fill('work, research')
    prefs.get_by_role('button',name='Save settings',exact=True).click()
    expect(prefs.get_by_text('Settings saved',exact=True)).to_be_visible()
    assert page.request.get(url+'/__knowledge_settings__').json()['settings']['domains']==['work','research']
    prefs.get_by_label('Maximum model requests per operation').fill('20')
    prefs.get_by_role('button',name='Save request allowance').click()
    expect(prefs.get_by_text('Allowance saved',exact=True)).to_be_visible()
    close(prefs)
    open_tool(menu,'Retention diagnostics')
    quality=dialog('Why knowledge was retained');expect(quality.get_by_role('heading',name='Current retained records')).to_be_visible();close(quality)
    # Applying proposals is a real file write in the synthetic vault only.
    folder=profile['vault']/'91_Staging';folder.mkdir(exist_ok=True)
    (folder/'synthetic.md').write_text('---\ntarget: vault/synthetic.md\n---\nSynthetic reviewed update\n')
    open_tool(menu,'Pending updates')
    staging=dialog('Pending updates');staging.get_by_role('checkbox').check()
    staging.get_by_role('button',name='Apply selected updates').click()
    dialog('Apply updates').get_by_role('button',name='Confirm',exact=True).click()
    expect(staging.get_by_text('No pending updates.',exact=True)).to_be_visible()
    assert (profile['vault']/'synthetic.md').read_text()=='Synthetic reviewed update\n'
    close(staging)
    (profile['vault']/'SCORES.md').write_text('- 2026-01-01 | career: 7 | health: null | work: 6\n')
    open_tool(menu,'Life overview')
    life=dialog('Life overview');expect(life.locator('table tbody tr')).to_have_count(1);assert page.request.get(url+'/__life_overview__').json()['dimensions'][0]['score']==7;close(life)
    open_tool(menu,'Documents')
    docs=dialog('Documents')
    docs.get_by_label('Upload documents').set_input_files({'name':'synthetic-note.txt','mimeType':'text/plain','buffer':b'Synthetic reusable note.'})
    expect(docs.get_by_text('synthetic-note.txt',exact=True)).to_be_visible()
    docs.get_by_role('button',name='Read original',exact=True).click()
    original=dialog('Original source');expect(original.locator('.source-text')).to_contain_text('Synthetic reusable note.');close(original);close(docs)
    open_tool(menu,'Native sources')
    native=dialog('Native sources')
    from tests.test_opencode_database import create_database
    database,_,_=create_database(root,count=3)
    original_database=database.read_bytes()
    native.get_by_label('Absolute source path',exact=True).fill(str(database))
    native.get_by_role('button',name='Add source',exact=True).click()
    expect(native.get_by_role('button',name='Save source selection')).to_be_enabled()
    native.get_by_role('button',name='Save source selection').click()
    expect(native.get_by_text('Source selection saved',exact=True)).to_be_visible()
    saved=page.request.get(url+'/__privacy__').json()['selection']
    assert saved['version']==2 and saved['roots']==[str(profile['source_root']),str(profile['ui_sources'])]
    before=len(model.requests)
    native.locator('.tool-card').filter(has_text=str(database)).get_by_role('button',name='Preview sample',exact=True).click()
    expect(native.get_by_role('heading',name='Sample preview',exact=True)).to_be_visible()
    assert len(model.requests)==before
    assert database.read_bytes()==original_database
    from tests.test_deepseek_directory import fixture as deepseek_fixture
    logs,log_path,_=deepseek_fixture(root,count=2)
    original_log=log_path.read_bytes()
    native.get_by_role('combobox',name=re.compile('Source type')).select_option('deepseek_directory')
    native.get_by_label('Absolute source path',exact=True).fill(str(logs))
    native.get_by_role('button',name='Add source',exact=True).click()
    native.get_by_role('button',name='Save source selection').click()
    expect(native.get_by_text('Source selection saved',exact=True)).to_be_visible()
    native.locator('.tool-card').filter(has_text=str(logs)).get_by_role('button',name='Preview sample',exact=True).click()
    expect(native.get_by_role('heading',name='Sample preview',exact=True)).to_be_visible()
    assert len(model.requests)==before and log_path.read_bytes()==original_log
    close(native)
    menu.evaluate('(node)=>node.scrollTop=0');menu.screenshot(path=str(out/'tools-desktop.png'))
    assert not page.locator('a[href="/legacy"]').count()
    close(menu)
    menu=tools();open_tool(menu,'Privacy and migration');privacy=dialog('Privacy and migration')
    privacy.get_by_role('textbox').fill(str(root/'excluded-project'))
    privacy.get_by_role('button',name='Save exclusions').click()
    dialog('Confirm change').get_by_role('button',name='Confirm',exact=True).click()
    expect(privacy.get_by_text('Exclusions saved. Existing local knowledge remains available.',exact=True)).to_be_visible()
    close(privacy);close(menu)
    page.get_by_role('button',name='Import sources',exact=True).click()
    imported=dialog('Import sources')
    with page.expect_response(lambda response:'/__onboarding__' in response.url and response.request.method=='POST' and response.status==200):
        imported.get_by_role('button',name='Save source selection').click()
    saved=page.request.get(url+'/__privacy__').json()['selection']
    assert {x['kind'] for x in saved['entries']}=={'directory','opencode_database','deepseek_directory'}
    assert saved['privacy_exclusions']==[str(root/'excluded-project')]
    close(imported)
    (out/'advanced-result.json').write_text(json.dumps({'ok':True,'tested':['timeline','correction+undo','relationship add+remove','history','disabled schedule save','privacy export','preferences+budget','quality','staging apply','life scores','document upload+original','typed source save','OpenCode preview without model calls']},indent=2))
