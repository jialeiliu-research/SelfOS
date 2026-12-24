"""Real clicks over synthetic retained knowledge, with no external provider."""
import json
import threading
import time
from http.server import ThreadingHTTPServer as BaseServer
import pytest
from chromium_fixture import run_chromium
from tests.test_relationship_service import prepare

class Server(BaseServer):request_queue_size=64

@pytest.mark.parametrize('locale,width',[('en',390),('zh-CN',1280)])
def test_related_record_click_back_correction_and_remount(tmp_path,monkeypatch,locale,width):
    from selfos.web import server as runtime
    from selfos.web.rendering.dashboard import generate_dashboard
    app=tmp_path/'app';vault=app/'vault';vault.mkdir(parents=True)
    _,ids=prepare(vault);dashboard=generate_dashboard(vault)
    monkeypatch.setattr(runtime,'ROOT',app);monkeypatch.setattr(runtime,'VAULT',vault);monkeypatch.setattr(runtime,'DASHBOARD',dashboard)
    monkeypatch.setattr('selfos.providers.client.request_opener',lambda *a,**k:pytest.fail('Unexpected model call'))
    from selfos.app.relationship_suggestions import suggest_relationships as real_suggest
    proposals=[]
    def suggest(vault,root,identity,request_id,**kwargs):
        def proposer(candidates):
            proposals.append(1)
            time.sleep(.4)
            return [dict(from_id='r1',to_id='r2',type='applies_to' if len(proposals)==1 else 'derived_from',reason='Unverified recovery interpretation.')]
        return real_suggest(vault,root,identity,request_id,proposer=proposer,**kwargs)
    monkeypatch.setattr('selfos.app.relationships.suggest_relationships',suggest)
    class Handler(runtime.Handler):
        def do_GET(self):
            if self.path=='/__synthetic_relationship_calls__':return self._send_json(200,dict(calls=len(proposals)))
            return super().do_GET()
    server=Server(('127.0.0.1',0),Handler)
    threading.Thread(target=server.serve_forever,daemon=True).start()
    expression=r'''(async()=>{
      const get=id=>document.getElementById(id),assert=(v,m)=>{if(!v)throw Error(m)},wait=async f=>{for(let i=0;i<200;i++){if(f())return;await new Promise(r=>setTimeout(r,20))}throw Error('timeout')};
      selfosI18n.setLocale(LOCALE);await selfosUI.module('knowledge').openDetail(IDS[0]);
      await wait(()=>get('kb-relationships')?.querySelector('[data-selfos-action="relationships.pick"]'));
      const host=()=>get('kb-relationships');
      host().querySelector('[data-selfos-action="relationships.pick"]').click();
      await wait(()=>host().querySelector('[data-relationship-target] option[value="'+IDS[1]+'"]'));
      host().querySelector('[data-relationship-target]').value=IDS[1];
      host().querySelector('[data-relationship-note]').value='<img src=x onerror=alert(1)>';
      host().querySelector('[data-relationship-note]').dispatchEvent(new Event('input',{bubbles:true}));
      host().querySelector('[data-selfos-action="relationships.add"]').click();
      await wait(()=>host().querySelector('[data-selfos-action="relationships.open"]'));
      assert(!host().querySelector('img')&&host().textContent.includes('<img src=x onerror=alert(1)>'),'safe reason text');
      host().querySelector('[data-selfos-action="relationships.open"]').click();
      await wait(()=>get('kb-detail-content').querySelector('h2')?.textContent==='Use atomic publication.');
      get('kb-detail-content').querySelector('[data-selfos-action="knowledge.back"]').click();
      await wait(()=>get('kb-detail-content').querySelector('h2')?.textContent==='Keep recoverable checkpoints.');
      await wait(()=>host()?.querySelector('[data-selfos-action="relationships.remove"]')?.disabled===false);
      host().querySelector('[data-selfos-action="relationships.remove"]').click();
      await wait(()=>host().textContent.includes(selfosI18n.t('relationships.removed')));
      host().querySelector('[data-selfos-action="relationships.undo"]').click();
      await wait(()=>host().querySelector('[data-selfos-action="relationships.remove"]')?.disabled===false);
      selfosUI.teardown(document);get('kb-detail').replaceWith(get('kb-detail').cloneNode(true));selfosUI.init(document);
      await wait(()=>get('kb-detail').open&&host()?.querySelector('[data-selfos-action="relationships.open"]'));
      await wait(()=>host()?.querySelector('[data-selfos-action="relationships.suggest"]')?.disabled===false);
      host().querySelector('[data-selfos-action="relationships.suggest"]').click();
      for(let n=0;n<50;n++){if((await(await fetch('/__synthetic_relationship_calls__')).json()).calls===1)break;await new Promise(resolve=>setTimeout(resolve,10));}
      assert((await(await fetch('/__synthetic_relationship_calls__')).json()).calls===1,'generation started before remount');
      selfosUI.teardown(document);get('kb-detail').replaceWith(get('kb-detail').cloneNode(true));selfosUI.init(document);
      await wait(()=>host().querySelector('[data-selfos-action="relationships.accept"]')?.disabled===false);
      assert((await(await fetch('/__synthetic_relationship_calls__')).json()).calls===1,'pending remount repeated generation');
      host().querySelector('[data-selfos-action="relationships.accept"]').click();
      await wait(()=>host().textContent.includes(selfosI18n.t('relationships.accepted')));
      assert(host().textContent.includes(selfosI18n.t('relationships.model')),'accepted model origin remains unverified');
      await wait(()=>host().querySelector('[data-selfos-action="relationships.suggest"]')?.disabled===false);
      host().querySelector('[data-selfos-action="relationships.suggest"]').click();
      await wait(()=>host().querySelector('[data-selfos-action="relationships.reject"]')?.disabled===false);
      host().querySelector('[data-selfos-action="relationships.reject"]').click();
      await wait(()=>host().textContent.includes(selfosI18n.t('relationships.rejected')));
      get('kb-close').click();await wait(()=>!get('kb-detail').open);return 'relationships verified';
    })()'''.replace('LOCALE',json.dumps(locale)).replace('IDS',json.dumps(ids))
    try:
        assert 'relationships verified' in run_chromium(tmp_path,f'http://127.0.0.1:{server.server_port}',expression,width=width)
        assert len(proposals)==2
    finally:server.shutdown();server.server_close()
