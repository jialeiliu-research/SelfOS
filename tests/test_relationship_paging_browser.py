import json
import threading
from http.server import ThreadingHTTPServer as BaseServer
import pytest
from chromium_fixture import run_chromium
from tests.test_relationship_identity import lesson,state
from selfos.knowledge.identity import record_version

class Server(BaseServer):request_queue_size=64

@pytest.mark.parametrize('case',['picker','readonly'])
def test_paging_reaches_identical_candidates_and_readonly_connections(tmp_path,monkeypatch,case):
    from selfos.web import server as runtime
    from selfos.web.rendering.dashboard import generate_dashboard
    app=tmp_path/'app';vault=app/'vault';vault.mkdir(parents=True)
    records=[{**lesson('Same retained recovery decision.','unique-'+str(i)),'source_ids':['shared','unique-'+str(i)]} for i in range(26)]
    data=state(*records)
    for source in data['sources'].values():source.update(source='uploaded_file',path=str(vault/'.knowledge_uploads/originals'/source['id']),role='user')
    (vault/'.knowledge_pipeline.json').write_text(json.dumps(data))
    ids=[record_version('lessons',record) for record in records];omitted=sorted(ids[1:])[-1]
    dashboard=generate_dashboard(vault)
    for name,value in [('ROOT',app),('VAULT',vault),('DASHBOARD',dashboard)]:monkeypatch.setattr(runtime,name,value)
    monkeypatch.setattr('selfos.providers.client.request_opener',lambda *a,**k:pytest.fail('Paging called model'))
    server=Server(('127.0.0.1',0),runtime.Handler);threading.Thread(target=server.serve_forever,daemon=True).start()
    expression=r'''(async()=>{
      const host=()=>document.getElementById('kb-relationships'),assert=(v,m)=>{if(!v)throw Error(m)},wait=async f=>{for(let n=0;n<200;n++){if(f())return;await new Promise(r=>setTimeout(r,20))}throw Error('timeout')};
      selfosReadOnlyDemo=CASE==='readonly';await selfosUI.module('knowledge').openDetail(FOCUS);
      await wait(()=>host()?.querySelectorAll('.kr-item').length===20);
      if(CASE==='readonly'){const more=host().querySelector('[data-selfos-action="relationships.more"]');assert(more&&!more.disabled,'read-only paging must remain enabled');more.click();await wait(()=>host().querySelectorAll('.kr-item').length===25);assert(host().querySelector('[data-selfos-action="relationships.suggest"]').disabled,'writes remain disabled');}
      else{await wait(()=>host().querySelector('[data-selfos-action="relationships.pick"]')?.disabled===false);host().querySelector('[data-selfos-action="relationships.pick"]').click();await wait(()=>host().querySelector('[data-relationship-target]')?.options.length===20);
        const select=host().querySelector('[data-relationship-target]'),chosen=select.value;assert(![...select.options].some(o=>o.value===OMITTED),'fixture target should start on next page');
        const more=host().querySelector('[data-selfos-action="relationships.candidates-more"]');assert(more&&!more.disabled,'candidate next page control missing');more.click();await wait(()=>host().querySelector('[data-relationship-target]')?.options.length===25);assert(host().querySelector('[data-relationship-target]').value===chosen,'paging lost selection');assert([...host().querySelector('[data-relationship-target]').options].some(o=>o.value===OMITTED),'last target inaccessible');}
      return 'relationship paging verified';
    })()'''.replace('CASE',json.dumps(case)).replace('FOCUS',json.dumps(ids[0])).replace('OMITTED',json.dumps(omitted))
    try:assert 'relationship paging verified' in run_chromium(tmp_path,f'http://127.0.0.1:{server.server_port}',expression)
    finally:server.shutdown();server.server_close()
