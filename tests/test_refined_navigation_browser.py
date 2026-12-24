"""Synthetic browser coverage for dialog hierarchy and dedicated life navigation."""
import json
import threading
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
import pytest
from chromium_fixture import run_chromium
from selfos.web.rendering.product_layout import simplify_dashboard
from selfos.web.rendering.navigation import life_presentation
from selfos.web.rendering.resources import frontend_text
from selfos.web.i18n import runtime


@pytest.mark.parametrize('locale,width',[('en',390),('zh-CN',1280)])
def test_dialog_back_and_life_page(tmp_path,locale,width):
    script="""selfosUI.register('locale',()=>selfosI18n);function child(){document.getElementById('parent').close();document.getElementById('model-settings').showModal();}document.addEventListener('click',e=>{if(e.target.id==='open-child')child();if(e.target.dataset.selfosAction==='settings.model-close')document.getElementById('model-settings').close();});document.addEventListener('DOMContentLoaded',()=>selfosUI.init(document));"""
    page='<html><head><meta charset="utf-8">'+runtime()+'<style>'+frontend_text('styles/tokens.css')+'</style><script>'+frontend_text('scripts/ui-runtime.js')+'</script><script>'+script+'</script></head><body><a class="knowledge-overall" href="#dimension-cards">Overall</a><dialog id="parent"><h2>Settings</h2><button id="open-child">Model</button><input id="parent-draft" value="keep"></dialog><dialog id="model-settings"><h2>Model</h2><form><button type="button" data-selfos-action="settings.model-close" data-i18n="ui.model.close">Close</button><input id="child-draft" value="draft"><button type="submit">Save</button></form></dialog><div class="grid"><div class="card" data-key="health">Synthetic health</div></div></body></html>'
    page=page.replace('<meta charset="utf-8">','<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">')
    page=page.replace('</body>','<div class="modal-backdrop" id="harvest-modal"><div class="modal">Life tools</div></div></body>')
    home=simplify_dashboard(page);detail=life_presentation(home,detail=True)
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            body=(detail if self.path=='/life' else home).encode()
            self.send_response(200);self.send_header('Content-Type','text/html; charset=utf-8');self.end_headers();self.wfile.write(body)
        def log_message(self,*args):pass
    server=ThreadingHTTPServer(('127.0.0.1',0),Handler);threading.Thread(target=server.serve_forever,daemon=True).start()
    expression=r'''(async()=>{
 const assert=(ok,m)=>{if(!ok)throw Error(m)},wait=async fn=>{for(let n=0;n<100;n++){if(fn())return;await new Promise(r=>setTimeout(r,10));}throw Error('timeout');};
 selfosI18n.setLocale(LOCALE);const parent=document.getElementById('parent'),child=document.getElementById('model-settings');
 assert(getComputedStyle(document.querySelector('[data-selfos-life-panel]')).display==='none','life hidden at home');
 parent.showModal();document.getElementById('open-child').click();await wait(()=>child.querySelector('.selfos-dialog-back'));
 assert(child.open&&!parent.open,'single open child');assert(child.querySelector('.selfos-dismiss').parentElement===child,'X outside form');
 const x=child.querySelector('.selfos-dismiss'),rect=x.getBoundingClientRect(),dialog=child.getBoundingClientRect();assert(rect.right<=dialog.right&&rect.left>dialog.left+dialog.width/2,'X top right');assert(x.getAttribute('aria-label')===selfosI18n.t('ui.model.close'),'localized X');
 child.querySelector('.selfos-dialog-back').click();await wait(()=>parent.open&&!child.open);assert(document.getElementById('parent-draft').value==='keep','parent draft');assert(document.getElementById('child-draft').value==='draft','child draft');assert(document.activeElement.id==='open-child','parent focus restored');
 document.getElementById('open-child').click();await wait(()=>child.open);child.querySelector('.selfos-dismiss').click();await wait(()=>!child.open);assert(!parent.open,'X dismisses all');
 child.showModal();await new Promise(r=>setTimeout(r,20));assert(!child.querySelector('.selfos-dialog-back'),'direct open forgets stale parent');child.close();
 const legacy=document.getElementById('harvest-modal');legacy.classList.add('open');document.dispatchEvent(new KeyboardEvent('keydown',{key:'Escape',bubbles:true}));assert(!legacy.classList.contains('open'),'legacy Escape dismisses');
 selfosUI.teardown();selfosUI.init(document);assert(document.querySelectorAll('.selfos-dialog-back').length===0,'clean remount');
 const link=document.querySelector('.knowledge-overall');assert(link.getAttribute('href')==='/life','dedicated URL');const response=await fetch('/life');const text=await response.text();assert(text.includes('data-selfos-page="life"')&&text.includes('selfos-page-back'),'life page has Back');
 return 'refined navigation verified';
 })()'''.replace('LOCALE',json.dumps(locale))
    try:
        home_dir=tmp_path/'home';home_dir.mkdir()
        assert 'refined navigation verified' in run_chromium(home_dir,f'http://127.0.0.1:{server.server_port}',expression,width)
        life_dir=tmp_path/'life';life_dir.mkdir()
        check=r'''(()=>{selfosI18n.setLocale(LOCALE);const panel=document.querySelector('[data-selfos-life-panel]'),assert=(ok,m)=>{if(!ok)throw Error(m)};assert(document.body.dataset.selfosPage==='life','direct route');assert(getComputedStyle(panel).display==='grid'&&panel.getBoundingClientRect().width>0,'visible details');assert(document.querySelector('.selfos-page-back').getAttribute('href')==='/','Back URL');assert(document.querySelector('.selfos-life-title').textContent===selfosI18n.t('product.life'),'localized title');assert(document.documentElement.scrollWidth<=innerWidth,'no horizontal overflow');return 'life page verified';})()'''.replace('LOCALE',json.dumps(locale))
        assert 'life page verified' in run_chromium(life_dir,f'http://127.0.0.1:{server.server_port}/life',check,width)
    finally:server.shutdown();server.server_close()
