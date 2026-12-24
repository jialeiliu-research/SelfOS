import threading
from http.server import ThreadingHTTPServer
from chromium_fixture import run_chromium


def test_real_onboarding_x_and_back_do_not_reinitialize_parent(tmp_path,monkeypatch):
    from selfos.web import server as runtime
    from selfos.web.rendering.dashboard import generate_dashboard
    from selfos.sources.selection import save_sources
    app=tmp_path/'app';vault=app/'vault';vault.mkdir(parents=True)
    sources=tmp_path/'synthetic-sources';sources.mkdir()
    save_sources(vault,dict(roots=[str(sources)],exclusions=[]))
    dashboard=generate_dashboard(vault,scores={'health':7,'work':8})
    monkeypatch.setattr(runtime,'ROOT',app);monkeypatch.setattr(runtime,'VAULT',vault);monkeypatch.setattr(runtime,'DASHBOARD',dashboard)
    monkeypatch.setattr('selfos.providers.client.request_opener',lambda *args,**kwargs: (_ for _ in ()).throw(AssertionError('Provider called')))
    server=ThreadingHTTPServer(('127.0.0.1',0),runtime.Handler);threading.Thread(target=server.serve_forever,daemon=True).start()
    expression=r'''(async()=>{
 const el=id=>document.getElementById(id),assert=(v,m)=>{if(!v)throw Error(m)},wait=async fn=>{for(let n=0;n<150;n++){if(fn())return;await new Promise(r=>setTimeout(r,20));}throw Error('timeout');};
 await selfosUI.module('settings').open();document.querySelector('[data-selfos-action="settings.setup"]').click();await wait(()=>el('onboarding-dialog').open);
 const root=el('onboarding-roots');root.value='preserved source draft';root.dispatchEvent(new Event('input',{bubbles:true}));document.querySelector('[data-selfos-action="onboarding.model"]').click();await wait(()=>el('model-settings').open&&el('model-settings').querySelector('.selfos-dialog-back'));
 el('model-settings').querySelector('.selfos-dismiss').click();await new Promise(r=>setTimeout(r,150));assert(!el('onboarding-dialog').open&&!el('model-settings').open,'X dismisses without old callback');
 await selfosUI.module('onboarding').open();root.value='preserved source draft';root.dispatchEvent(new Event('input',{bubbles:true}));document.querySelector('[data-selfos-action="onboarding.model"]').click();await wait(()=>el('model-settings').open&&el('model-settings').querySelector('.selfos-dialog-back'));el('model-settings').querySelector('.selfos-dialog-back').click();await wait(()=>el('onboarding-dialog').open);await new Promise(r=>setTimeout(r,150));assert(root.value==='preserved source draft','Back preserves draft without reloading');
 document.querySelector('[data-selfos-action="onboarding.model"]').click();await wait(()=>el('model-settings').open);el('model-settings').dispatchEvent(new Event('cancel',{bubbles:false}));el('model-settings').close();await new Promise(r=>setTimeout(r,150));assert(!el('onboarding-dialog').open,'Escape dismisses without old callback');return 'real onboarding navigation verified';
 })()'''
    try:assert 'real onboarding navigation verified' in run_chromium(tmp_path,f'http://127.0.0.1:{server.server_port}',expression,width=1280)
    finally:server.shutdown();server.server_close()
