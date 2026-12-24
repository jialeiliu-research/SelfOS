"""Actual controls on a loopback-only page with synthetic task responses."""
import copy
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

import pytest
from chromium_fixture import run_chromium


@pytest.mark.parametrize('locale', ['en', 'zh-CN'])
def test_task_permission_safe_content_download_and_cloned_remount(tmp_path, locale):
    from selfos.web.i18n import runtime
    from selfos.web.rendering.resources import frontend_text
    page = '<html><head>' + runtime() + '</head><body><button id="tasks-open" data-selfos-action="tasks.open">Tasks</button>'
    page += frontend_text('templates/tasks.html')
    page += '<script>' + frontend_text('scripts/ui-runtime.js') + '</script>'
    page += "<script>selfosUI.register('locale',()=>selfosI18n);selfosUI.register('request',()=>({request:(...args)=>window.fetch(...args)}));window.navigation=[];selfosUI.register('knowledge',()=>({openDetail:async(...args)=>navigation.push(args)}));</script>"
    page += '<script>' + frontend_text('scripts/tasks.js') + '</script><script>selfosUI.init(document);</script></body></html>'
    posts = []
    evidence = dict(record=dict(id='known',title='Synthetic project',verified=False,historical=False,conflict=True,user_corrected=True),
        text='<img src=x onerror=window.hacked=true>',sources=[dict(id='m1',file='synthetic.jsonl')],revision='a'*64)
    task = dict(id='a'*32,objective='SQLite project brief',state='created',error='',
        evidence=[],plan=[],events=[],usage=dict(steps=0),limits=dict(steps=2,seconds=30,model_calls=0,model_tokens=0))
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args):pass
        def respond(self,value):
            body=json.dumps(value).encode();self.send_response(200);self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(body)));self.end_headers();self.wfile.write(body)
        def do_GET(self):
            parsed=urlsplit(self.path);fields=parse_qs(parsed.query)
            if parsed.path=='/':
                body=page.encode();self.send_response(200);self.send_header('Content-Type','text/html');self.send_header('Content-Length',str(len(body)));self.end_headers();self.wfile.write(body)
            elif parsed.path=='/__knowledge_qa_context__':self.respond(dict(projects=[dict(id='alpha',title='Synthetic project')]))
            elif parsed.path=='/__knowledge_qa_citation__':self.respond({})
            elif parsed.path=='/__tasks__':
                if fields.get('artifact')==['1']:
                    body=b'Synthetic saved brief';self.send_response(200);self.send_header('Content-Length',str(len(body)));self.end_headers();self.wfile.write(body)
                else:self.respond(copy.deepcopy(task) if 'id' in fields else dict(tasks=[]))
            else:self.send_error(404)
        def do_POST(self):
            body=json.loads(self.rfile.read(int(self.headers['Content-Length'])));posts.append(body)
            if body['action']=='create':task.update(objective=body['objective'],state='created',evidence=[],plan=[])
            elif body['action']=='prepare':task.update(state='awaiting_permission',evidence=[evidence],plan=[dict(tool='review_evidence',state='proposed'),dict(tool='save_brief',state='proposed')])
            elif body['action']=='execute':task.update(state='completed')
            elif body['action']=='undo':task.update(state='undone')
            self.respond(copy.deepcopy(task))
    server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
    threading.Thread(target=server.serve_forever,daemon=True).start()
    checks=r'''(async()=>{
     const get=id=>document.getElementById('tasks-'+id),assert=(value,message)=>{if(!value)throw Error(message);};
     const wait=async predicate=>{const deadline=Date.now()+6000;while(!predicate()){if(Date.now()>deadline)throw Error('Task UI timeout: '+get('status').textContent);await new Promise(resolve=>setTimeout(resolve,20));}};
     selfosI18n.setLocale(LOCALE);const tasks=selfosUI.module('tasks');get('open').click();await wait(()=>get('project').options.length===2);
     assert(get('save').hidden,'Save requires prepared evidence');get('objective').value='SQLite project brief';get('constraints').value='Keep the original knowledge';get('project').value='alpha';
     get('form').requestSubmit();await wait(()=>!tasks.busy());assert(!get('save').hidden,'Prepared task needs explicit permission');
     assert(!window.hacked&&!get('result').querySelector('img'),'Source HTML is text');
     const originalFetch=window.fetch;let downloadClicks=0;const anchorClick=HTMLAnchorElement.prototype.click;
     HTMLAnchorElement.prototype.click=function(){if(this.download)downloadClicks++;else anchorClick.call(this);};
     get('save').click();await wait(()=>!tasks.busy());assert(!get('download').hidden,'Completed task enables download');get('download').click();await wait(()=>!tasks.busy());assert(downloadClicks===1,'One explicit download');HTMLAnchorElement.prototype.click=anchorClick;
     get('constraints').value='Unsaved constraint draft';get('constraints').dispatchEvent(new Event('input',{bubbles:true}));
     let release,pending;window.fetch=(url,options)=>String(url).includes('/__tasks__?')?new Promise((resolve,reject)=>{release=resolve;pending=options.signal;options.signal.addEventListener('abort',()=>reject(new DOMException('Aborted','AbortError')),{once:true});}):originalFetch(url,options);
     const reading=tasks.refresh();await wait(()=>pending);selfosUI.teardown();assert(pending.aborted,'Pending task reads abort');
     get('dialog').replaceWith(get('dialog').cloneNode(true));window.fetch=originalFetch;selfosUI.init(document);release({ok:true,json:async()=>({...TASK,state:'failed',error:'stale result'})});await reading;
     await wait(()=>!tasks.busy());assert(get('constraints').value==='Unsaved constraint draft','Draft survives cloned remount');assert(!get('result').textContent.includes('stale result'),'Late body ignored');
     assert(get('dialog').open,'Opened task view preserved');
     await tasks.refresh();const replies=new Map();window.fetch=(url,options)=>String(url).includes('/__tasks__?')?new Promise(resolve=>replies.set(new URL(String(url),location.href).searchParams.get('id'),resolve)):originalFetch(url,options);
     for(const id of ['older','newer']){const button=document.createElement('button');button.dataset.taskId=id;button.textContent=id;get('list').append(button);button.click();}
     await wait(()=>replies.size===2);
     const selected=id=>({...TASK,id,state:'completed',error:'',evidence:[{...EVIDENCE,record:{...EVIDENCE.record,title:id}}]});
     replies.get('newer')({ok:true,json:async()=>selected('newer')});await wait(()=>get('result').textContent.includes('newer'));
     replies.get('older')({ok:true,json:async()=>selected('older')});await new Promise(resolve=>setTimeout(resolve,50));
     assert(get('result').textContent.includes('newer')&&!get('result').textContent.includes('older'),'Older selection response cannot overwrite newer task');window.fetch=originalFetch;
     get('undo').click();await wait(()=>!tasks.busy());assert(get('download').hidden,'Undo hides download');get('dialog').querySelector('[data-selfos-action="tasks.close"]').click();assert(!get('dialog').open,'Top-right close works');
     selfosUI.teardown();return 'controlled task browser passed';
    })()'''.replace('LOCALE',json.dumps(locale)).replace('TASK',json.dumps(task)).replace('EVIDENCE',json.dumps(evidence))
    try:
        assert 'controlled task browser passed' in run_chromium(tmp_path,f'http://127.0.0.1:{server.server_port}',checks,width=390)
        assert [body['action'] for body in posts]==['create','prepare','execute','undo']
        assert posts[0]['locale']==locale and posts[0]['project']=='alpha'
        assert posts[2]['grant']==['save_brief']
    finally:server.shutdown();server.server_close()
