// Native Chromium/CDP against the authenticated synthetic loopback server.
const fs = require('node:fs');
const crypto = require('node:crypto');
(async () => {
  const config = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
  const info = await (await fetch(config.endpoint + '/json/version')).json();
  const ws = new WebSocket(info.webSocketDebuggerUrl);
  await new Promise((resolve, reject) => { ws.onopen = resolve; ws.onerror = reject; });
  let seq = 0, loaded, documentRequest;
  const pending = new Map();
  const activeFetches=new Map(),fetches=[];let fetchErrors=0;
  const httpErrors=[],runtimeErrors=[];
  ws.onmessage = event => {
    const message = JSON.parse(event.data);
    if(message.method==='Runtime.exceptionThrown')runtimeErrors.push(message.params.exceptionDetails);
    if(message.method==='Network.requestWillBeSent'&&['Fetch','XHR'].includes(message.params.type)){
      activeFetches.set(message.params.requestId,message.params.request.url);fetches.push(message.params.request.url);
    }
    if(message.method==='Network.loadingFinished')activeFetches.delete(message.params.requestId);
    if(message.method==='Network.loadingFailed'&&activeFetches.delete(message.params.requestId))fetchErrors++;
    if(message.method==='Network.responseReceived'&&['Fetch','XHR'].includes(message.params.type)&&message.params.response.status>=400)httpErrors.push({url:message.params.response.url,status:message.params.response.status});
    if (message.method === 'Page.loadEventFired' && loaded) loaded();
    if (message.method === 'Network.responseReceived' && message.params.type === 'Document')
      documentRequest = message.params.requestId;
    if (message.id && pending.has(message.id)) {
      const [resolve, reject] = pending.get(message.id); pending.delete(message.id);
      message.error ? reject(Error(JSON.stringify(message.error))) : resolve(message.result);
    }
  };
  const call = (method, params = {}, sessionId) => new Promise((resolve, reject) => {
    const id = ++seq; pending.set(id, [resolve, reject]);
    ws.send(JSON.stringify({id, method, params, sessionId}));
  });
  if (config.close) {
    const disconnected = new Promise(resolve => ws.addEventListener('close', resolve, {once: true}));
    await Promise.race([call('Browser.close'), disconnected, new Promise(resolve => setTimeout(resolve, 2000))]);
    ws.close(); process.exit(0);
  }
  const {browserContextId} = await call('Target.createBrowserContext');
  const {targetId} = await call('Target.createTarget', {url: 'about:blank', browserContextId});
  const {sessionId} = await call('Target.attachToTarget', {targetId, flatten: true});
  const command = (method, params) => call(method, params, sessionId);
  await command('Page.enable'); await command('Network.enable'); await command('Runtime.enable');
  await command('Network.setCacheDisabled', {cacheDisabled: true});
  await command('Emulation.setDeviceMetricsOverride', {width: 1280, height: 900, deviceScaleFactor: 1, mobile: false});
  await command('Network.setCookie', {name: 'selfos_session', value: config.token, url: config.origin, httpOnly: true, sameSite: 'Strict'});
  const evaluate = async expression => {
    const result = await command('Runtime.evaluate', {expression, awaitPromise: true, returnByValue: true});
    if (result.exceptionDetails) throw Error(JSON.stringify(result.exceptionDetails));
    return result.result.value;
  };

  const waitFor=async expression=>{const end=Date.now()+15000;while(Date.now()<end){if(await evaluate(expression))return;await new Promise(resolve=>setTimeout(resolve,25));}throw Error('Timed out: '+expression+' '+JSON.stringify(await evaluate('({path:location.pathname,status:document.getElementById("kb-status")?.textContent,cards:document.querySelectorAll("#kb-list [data-record-id]").length,moreDisabled:document.getElementById("kb-more")?.disabled,moreHidden:document.getElementById("kb-more")?.hidden})')));};
  await command('Page.navigate',{url:config.origin+'/'});
  await waitFor('!!window.selfosPageNavigation && document.readyState==="complete" && !selfosUI.module("knowledge").busy() && !document.getElementById("kb-more").disabled && document.querySelectorAll("#kb-list [data-record-id]").length===20');
  await evaluate('document.getElementById("kb-more").click()');
  await waitFor('!selfosUI.module("knowledge").busy() && document.querySelectorAll("#kb-list [data-record-id]").length===40');
  const initial=await evaluate('({timeOrigin:performance.timeOrigin,records:[...document.querySelectorAll("#kb-list [data-record-id]")].map(n=>n.dataset.recordId)})');
  await evaluate('window.navigationSentinel=123; window.scrollTo(0,240);');
  const scroll=await evaluate('scrollY');
  await evaluate('document.querySelector("a.knowledge-overall").click()');
  await waitFor('location.pathname==="/life" && document.body.dataset.selfosPage==="life"');
  if(!await evaluate('window.navigationSentinel===123'))throw Error('Overall used full reload');
  await evaluate('document.querySelector(".selfos-page-back").click()');
  await waitFor('location.pathname==="/" && document.body.dataset.selfosPage!=="life"');
  await waitFor('!selfosUI.module("knowledge").busy()');
  const restored=await evaluate('({timeOrigin:performance.timeOrigin,scroll:scrollY,records:[...document.querySelectorAll("#kb-list [data-record-id]")].map(n=>n.dataset.recordId)})');
  if(initial.timeOrigin!==restored.timeOrigin||JSON.stringify(initial.records)!==JSON.stringify(restored.records)||Math.abs(restored.scroll-scroll)>2)throw Error('Restore parity failed: '+JSON.stringify({initial,restored,scroll}));
  for(const [button,dialog,close]of [['uploads-open','uploads-dialog','uploads-close'],['knowledge-changes-entry','knowledge-changes','changes-close']]){
    await evaluate('document.getElementById('+JSON.stringify(button)+').click()');
    await waitFor('document.getElementById('+JSON.stringify(dialog)+').open');
    await evaluate('document.getElementById('+JSON.stringify(close)+').click()');
    await waitFor('!document.getElementById('+JSON.stringify(dialog)+').open');
  }
  await evaluate('Array.from(document.querySelectorAll("button")).find(b=>b.dataset.selfosAction==="settings.open").click()');
  await waitFor('document.getElementById("app-settings").open');
  await evaluate('document.getElementById("app-settings").close()');
  // Dialog close handlers restore focus asynchronously. Finish those events
  // before focusing Overall for keyboard activation.
  await evaluate('new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(()=>resolve(true))))');
  await evaluate('document.querySelector("a.knowledge-overall").focus()');
  await waitFor('document.activeElement===document.querySelector("a.knowledge-overall") && !document.querySelector("dialog[open]")');
  await command('Input.dispatchKeyEvent',{type:'keyDown',key:'Enter',code:'Enter',windowsVirtualKeyCode:13});
  await command('Input.dispatchKeyEvent',{type:'keyUp',key:'Enter',code:'Enter',windowsVirtualKeyCode:13});
  await waitFor('location.pathname==="/life" && document.body.dataset.selfosPage==="life"');
  const navigationHistory=await command('Page.getNavigationHistory');
  await command('Page.navigateToHistoryEntry',{entryId:navigationHistory.entries[navigationHistory.currentIndex-1].id});
  await waitFor('location.pathname==="/" && document.body.dataset.selfosPage!=="life"');
  if(!await evaluate('window.navigationSentinel===123'))throw Error('History used full reload');
  if(runtimeErrors.length)throw Error('Unhandled browser exception: '+JSON.stringify(runtimeErrors));
  const result={initial,restored,fetches,httpErrors,runtimeErrors,keyboard_link:true,browser_history:true};
  fs.writeFileSync(config.output,JSON.stringify(result,null,2));
  await call('Target.disposeBrowserContext',{browserContextId});ws.close();process.exit(0);
})().catch(error=>{console.error(error);process.exit(1);});
