"""Synthetic native Settings journeys; no scheduler thread or provider calls."""
import json
import threading
from http.server import ThreadingHTTPServer

import pytest

from chromium_fixture import run_chromium


@pytest.mark.parametrize('locale,width',[('en',390),('zh-CN',1280)])
def test_schedule_settings_save_back_drafts_remount_disable_and_scoped_stop(tmp_path,monkeypatch,locale,width):
    from selfos.web import server as runtime
    from selfos.app import jobs
    from selfos.app.schedule_runner import Scheduler
    from selfos.web.rendering.dashboard import generate_dashboard
    from selfos.sources.selection import save_sources
    app=tmp_path/'app';vault=app/'vault';vault.mkdir(parents=True)
    sources=tmp_path/'synthetic-sources';sources.mkdir()
    save_sources(vault,dict(roots=[str(sources)],exclusions=[]))
    dashboard=generate_dashboard(vault,scores={'health':7,'work':8})
    monkeypatch.setattr(runtime,'ROOT',app);monkeypatch.setattr(runtime,'VAULT',vault);monkeypatch.setattr(runtime,'DASHBOARD',dashboard)
    monkeypatch.setattr(runtime,'KNOWLEDGE_RUN',{'stop_file':None});monkeypatch.setattr(runtime,'KNOWLEDGE_RUN_LOCK',threading.Lock())
    scheduler=Scheduler(runtime,clock=lambda:1000);monkeypatch.setattr(runtime,'SCHEDULER',scheduler,raising=False)
    monkeypatch.setattr(scheduler.sources,'prepare',lambda *a,**k:pytest.fail('settings prepared source bodies'))
    monkeypatch.setattr('selfos.providers.client.request_opener',lambda *a,**k:pytest.fail('provider called'))
    class Handler(runtime.Handler):
        def do_POST(self):
            if self.path=='/__test_start_job__':
                jobs.reserve_job(runtime.KNOWLEDGE_RUN,runtime.KNOWLEDGE_RUN_LOCK,origin='schedule')
                return self._send_json(200,{'ok':True})
            return super().do_POST()
    server=ThreadingHTTPServer(('127.0.0.1',0),Handler);threading.Thread(target=server.serve_forever,daemon=True).start()
    expression=r'''(async()=>{
 const el=id=>document.getElementById(id),assert=(v,m)=>{if(!v)throw Error(m)},wait=async fn=>{for(let n=0;n<200;n++){if(fn())return;await new Promise(r=>setTimeout(r,20));}throw Error('timeout');};
 selfosI18n.setLocale(LOCALE);await selfosUI.module('settings').open();document.querySelector('[data-selfos-action="settings.schedule"]').click();
 await wait(()=>el('schedule-settings').open&&el('schedule-sources').querySelector('input')&&!el('schedule-limit').disabled);
 assert(el('schedule-title').textContent===selfosI18n.t('schedule.title'),'localized title');assert(!el('schedule-enabled').checked,'default off');assert(el('schedule-settings').querySelector('.selfos-dialog-back'),'parent Back');
 el('schedule-enabled').checked=true;el('schedule-sources').querySelector('input').checked=true;el('schedule-frequency').value='15';el('schedule-limit').value='2';el('schedule-settings').querySelector('form').requestSubmit();
 await wait(()=>el('schedule-feedback').textContent===selfosI18n.t('schedule.saved'));let saved=await(await fetch('/__knowledge_schedule__')).json();assert(saved.config.enabled&&saved.state.next_run===1900&&!saved.job.running,'save waits first interval');
 el('schedule-limit').value='3';document.querySelector('[data-selfos-action="schedule.sources"]').click();await wait(()=>el('import-center-dialog').open&&el('import-center-dialog').querySelector('.selfos-dialog-back'));el('import-center-dialog').querySelector('.selfos-dialog-back').click();await wait(()=>el('schedule-settings').open);assert(el('schedule-limit').value==='3','nested Back preserves draft');
 selfosUI.teardown();selfosUI.init(document);assert(el('schedule-limit').value==='3'&&el('schedule-settings').open,'remount preserves form');assert(document.documentElement.scrollWidth<=innerWidth,'no horizontal overflow');
 el('schedule-enabled').checked=false;el('schedule-settings').querySelector('form').requestSubmit();await wait(()=>el('schedule-feedback').textContent===selfosI18n.t('schedule.saved'));saved=await(await fetch('/__knowledge_schedule__')).json();assert(!saved.config.enabled&&saved.state.next_run===null,'disable future work');
 el('schedule-settings').querySelector('.selfos-dismiss').click();await wait(()=>!el('schedule-settings').open);assert(!el('app-settings').open,'X dismisses');
 await fetch('/__test_start_job__',{method:'POST'});selfosUI.module('schedule').open();await wait(()=>!el('schedule-stop').disabled);
 let queuedCloseWhileOpen=false;el('schedule-settings').addEventListener('close',()=>{if(el('schedule-settings').open)queuedCloseWhileOpen=true;},{once:true});
 el('schedule-settings').querySelector('.selfos-dismiss').click();selfosUI.module('schedule').open();await wait(()=>queuedCloseWhileOpen);await wait(()=>!el('schedule-stop').disabled);
 el('schedule-stop').click();await wait(()=>el('schedule-feedback').textContent===selfosI18n.t('schedule.stopping'));const job=await(await fetch('/__knowledge_run__')).json();assert(job.phase==='stopping','stop targets backend job without needing a frontend stream');
 el('schedule-settings').querySelector('.selfos-dismiss').click();await wait(()=>!el('schedule-settings').open);
 const nativeFetch=window.fetch;let release,held=false;const gate=new Promise(resolve=>release=resolve);window.fetch=async(...args)=>{const response=await nativeFetch(...args);if(String(args[0])==='/__knowledge_schedule__'&&!held){held=true;await gate;}return response;};
 selfosUI.module('schedule').open();await wait(()=>held&&el('schedule-limit').disabled);el('schedule-limit').value='4';selfosUI.teardown();selfosUI.init(document);release();await wait(()=>!el('schedule-limit').disabled);assert(el('schedule-limit').value==='4','request remount preserves draft and unlocks form');
 return 'schedule journey verified';
 })()'''.replace('LOCALE',json.dumps(locale))
    try:assert 'schedule journey verified' in run_chromium(tmp_path,'http://127.0.0.1:'+str(server.server_port),expression,width)
    finally:
        marker=runtime.KNOWLEDGE_RUN.get('stop_file')
        if marker is not None:marker.unlink(missing_ok=True)
        scheduler.stop();server.shutdown();server.server_close()
