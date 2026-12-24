import json
import shutil
import subprocess

from selfos.web.rendering.resources import frontend_text


def test_cancelled_request_auth_response_cannot_redirect_new_navigation(tmp_path):
    program = r'''
const assert=require('node:assert/strict');global.window=global;let api,release,redirects=0;
global.selfosUI={register(_,factory){api=factory();}};global.location={replace(){redirects++;}};
global.fetch=()=>new Promise(resolve=>release=resolve);eval(SOURCE);api.init();
(async()=>{const controller=new AbortController();const result=fetch('/__navigation_state__',{signal:controller.signal});
 release({status:401});controller.abort();await result;assert.equal(redirects,0);api.teardown();
})().catch(error=>{console.error(error);process.exitCode=1;});
'''
    path=tmp_path/'cancelled-auth.cjs'
    path.write_text(program.replace('SOURCE',json.dumps(frontend_text('scripts/ui-request.js'))),encoding='utf-8')
    result=subprocess.run([shutil.which('node'),str(path)],capture_output=True,text=True,timeout=15)
    assert result.returncode==0,result.stderr


def test_account_api_revokes_navigation_cache_on_logout_and_password_change(tmp_path):
    program = r'''
const assert=require('node:assert/strict');global.window=global;let api,revoked=0;
const nodes={},el=id=>nodes[id]??={value:'new password',append(){},querySelector(){return {disabled:false};}};
const document={getElementById:el,querySelectorAll(){return [];},addEventListener(){},removeEventListener(){}};
global.selfosPageNavigation={revoke(){revoked++;}};global.location={replace(){}};
global.selfosUI={register(_,factory){api=factory();},module(){return {translate(){},request:async()=>({})};}};
eval(SOURCE);api.init(document);
(async()=>{await api.logout();assert.equal(revoked,1);
 await api.changePassword({preventDefault(){},target:{querySelector(){return {disabled:false};}}});assert.equal(revoked,2);api.teardown();
})().catch(error=>{console.error(error);process.exitCode=1;});
'''
    path=tmp_path/'account-cache.cjs'
    path.write_text(program.replace('SOURCE',json.dumps(frontend_text('scripts/account.js'))),encoding='utf-8')
    result=subprocess.run([shutil.which('node'),str(path)],capture_output=True,text=True,timeout=15)
    assert result.returncode==0,result.stderr


def test_navigation_resources_injected_once_and_refreshed():
    from selfos.web.rendering.product_layout import simplify_dashboard
    from selfos.web.rendering.refresh import refresh_dashboard
    page = frontend_text('templates/dashboard-page.html')
    for render in (simplify_dashboard, refresh_dashboard, refresh_dashboard):
        page = render(page)
        for owner in ('view-cache', 'page-navigation'):
            assert page.count('data-selfos-module="' + owner + '"') == 1
            assert frontend_text('scripts/' + owner + '.js') in page


def test_page_navigation_click_restore_races_and_auth(tmp_path):
    program = r'''
const assert=require('node:assert/strict');global.window=global;
const session='a'.repeat(64),revision='b'.repeat(64),listeners={};
let channel;global.BroadcastChannel=class {constructor(){channel=this;this.sent=[];}postMessage(value){this.sent.push(value);}close(){}};
global.addEventListener=(name,fn)=>listeners[name]=fn;
global.location={origin:'http://localhost:7079',pathname:'/',search:'',assign(path){this.assigned=path;},replace(path){this.assigned=path;},reload(){this.reloaded=true;}};
global.history={state:null,replaceState(state,_,path){this.state=state;if(path)location.pathname=path;},pushState(state,_,path){this.state=state;location.pathname=path;},scrollRestoration:'auto'};
global.scrollY=45;global.scrollTo=(_,y)=>global.scrollY=y;global.requestAnimationFrame=fn=>fn();
class Body {constructor(page){this.dataset={selfosPage:page};this.style={};this.password={value:'secret',removeAttribute(){}};}cloneNode(){return new Body(this.dataset.selfosPage);}querySelectorAll(selector){return selector==='script'?[]:[this.password];}get outerHTML(){return this.dataset.selfosPage;}replaceWith(body){document.body=body;}}
let mountedScripts=[];const docListeners={};global.document={readyState:'loading',body:new Body('home'),title:'Home',documentElement:{style:{}},querySelectorAll(selector){return selector==='script'?mountedScripts:[];},querySelector(selector){if(selector.startsWith('dialog'))return null;return {content:selector.includes('session')?session:revision};},addEventListener(name,fn){(docListeners[name]??=[]).push(fn);},contains(){return true;}};
global.DOMParser=class {parseFromString(){return {body:new Body('life'),title:'Life',querySelectorAll(selector){return selector==='script'?mountedScripts:[];},querySelector:document.querySelector};}};
let mounts=0,teardowns=0;global.selfosUI={init(){mounts++;},teardown(){teardowns++;},module(){return {init(){},teardown(){}};}};
const calls=[];global.fetch=(url,options)=>new Promise((resolve,reject)=>{calls.push({url,options,resolve});options.signal.addEventListener('abort',()=>reject(Error('aborted')));});
const settle=()=>new Promise(resolve=>setImmediate(resolve));
const state=i=>calls[i].resolve({ok:true,json:async()=>({session_scope:session,data_revision:revision})});
const click=(path,extra={})=>{let prevented=false;const link={href:location.origin+path,target:'',hasAttribute(){return false;}};for(const fn of docListeners.click)fn({button:0,target:{closest:selector=>selector==='a[href]'?link:null},preventDefault(){prevented=true;},...extra});return prevented;};
eval(CACHE);eval(SOURCE);
mountedScripts=[{getAttribute(name){return name==='data-selfos-module'?'tasks':name==='data-selfos-generation'?'1':null;},textContent:'late task script'}];
document.readyState='complete';docListeners.DOMContentLoaded[0]();
(async()=>{
 assert.equal(click('/life',{ctrlKey:true}),false);assert.equal(calls.length,0);
 assert.equal(click('/life'),true);assert.equal(calls[0].url,'/__navigation_state__');state(0);await settle();
 assert.equal(calls[1].url,'/life');calls[1].resolve({ok:true,url:location.origin+'/life',text:async()=>'<html></html>'});await settle();
 assert.equal(location.pathname,'/life');assert.equal(document.body.dataset.selfosPage,'life');assert.equal(teardowns,1);
 assert.equal(click('/'),true);state(2);await settle();assert.equal(calls.length,3);assert.equal(document.body.dataset.selfosPage,'home');assert.equal(scrollY,45);
 click('/life');calls[3].resolve({ok:false,status:401});click('/life');assert.equal(calls[3].options.signal.aborted,true);state(4);await settle();assert.equal(document.body.dataset.selfosPage,'life');assert.equal(location.assigned,undefined,'cancelled authentication response redirected newer navigation');
 location.pathname='/';listeners.popstate({state:{selfosNavigation:1,path:'/',scroll:21}});state(5);await settle();assert.equal(scrollY,21);
 click('/life');calls[6].resolve({ok:false,status:401});await settle();assert.equal(location.assigned,'/login');
 assert.equal(mounts,4);
 selfosPageNavigation.revoke();assert.deepEqual(channel.sent,[{type:'revoke'}]);
 location.assigned=undefined;channel.onmessage({data:{type:'revoke'}});assert.equal(location.assigned,'/login');assert.equal(document.documentElement.style.visibility,'hidden');
 global.selfosPageNavigation=null;location.pathname='/';docListeners.click=[];
 for(const name of Object.keys(listeners))delete listeners[name];
 document.querySelectorAll=()=>[{getAttribute(){return null;},textContent:'custom script'}];
 eval(SOURCE);assert.equal(click('/life'),false,'custom script must retain native navigation');
 assert.equal(typeof listeners.pagehide,'function','native fallback omitted protected-page lifecycle guards');
 document.documentElement.style.visibility='';listeners.pagehide();
 assert.equal(document.documentElement.style.visibility,'hidden','native fallback must hide protected bfcache pages');
 location.assigned=undefined;const nativeRestore=listeners.pageshow({persisted:true});
 calls.at(-1).resolve({ok:false,status:401});await nativeRestore;
 assert.equal(location.assigned,'/login','native fallback must recheck authentication before revealing');
 console.log('page navigation passed');
})().catch(error=>{console.error(error);process.exitCode=1;});
'''
    path = tmp_path / 'page-navigation.cjs'
    path.write_text(program.replace('CACHE', json.dumps(frontend_text('scripts/view-cache.js'))).replace('SOURCE', json.dumps(frontend_text('scripts/page-navigation.js'))), encoding='utf-8')
    result = subprocess.run([shutil.which('node'), str(path)], capture_output=True, text=True, timeout=15)
    assert result.returncode == 0, result.stderr
