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
  const waitFor=async expression=>{
    const end=Date.now()+20000;
    while(Date.now()<end){
      try{if(await evaluate(expression))return;}catch(error){if(!String(error).includes('Execution context'))throw error;}
      await new Promise(resolve=>setTimeout(resolve,10));
    }
    throw Error('Readiness timeout: '+expression+' active='+JSON.stringify([...activeFetches.values()]));
  };
  const clock=()=>evaluate('performance.timeOrigin+performance.now()');
  const homeReady='document.getElementById("kb-list")?.getAttribute("aria-busy")!=="true" && document.getElementById("knowledge-connection-dot")?.classList.contains("ready") && document.querySelectorAll("#kb-list [data-record-id]").length===20 && !selfosUI.module("knowledge").busy() && !selfosUI.module("overview").busy() && !selfosUI.module("publication").busy() && !document.getElementById("kb-more").disabled';
  async function navigate(action,path){
    activeFetches.clear();fetches.length=0;fetchErrors=0;httpErrors.length=0;runtimeErrors.length=0;
    const previousOrigin=await evaluate('performance.timeOrigin'),started=await clock();
    await action();
    const routeReady='location.pathname==='+JSON.stringify(path)+' && document.readyState==="complete" && document.body.dataset.selfosPage'+(path==='/life'?'==="life"':'!=="life"');
    await waitFor(routeReady+(path==='/'?' && document.querySelectorAll("#kb-list [data-record-id]").length===20':' && !!document.querySelector(".life-grid, #dimension-cards")'));
    const displayed=await evaluate('new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(()=>resolve({stamp:performance.timeOrigin+performance.now(),origin:performance.timeOrigin,paint:performance.getEntriesByType("paint").map(p=>({name:p.name,ms:p.startTime}))}))))');
    if(path==='/')await waitFor(homeReady);
    const knowledgeReady=await clock();
    const end=Date.now()+20000;
    while(activeFetches.size){if(Date.now()>end)throw Error('Network idle timeout: '+JSON.stringify([...activeFetches.values()]));await new Promise(resolve=>setTimeout(resolve,10));}
    // Check the mounted owners have applied the final response, not only finished its HTTP body.
    if(path==='/')await waitFor(homeReady+' && !selfosUI.module("knowledge").busy() && !document.getElementById("kb-more").disabled');
    const finished=await clock();
    if(httpErrors.length||runtimeErrors.length||fetchErrors)throw Error('Navigation errors: '+JSON.stringify({httpErrors,runtimeErrors,fetchErrors}));
    const snapshot=await evaluate(path==='/'?'({records:[...document.querySelectorAll("#kb-list [data-record-id]")].map(n=>n.dataset.recordId),counts:["cards","lessons","personal_facts","preferences","history"].map(k=>document.getElementById("knowledge-count-"+k).textContent),status:document.getElementById("kb-status").textContent})':'Array.from(document.querySelectorAll("[data-score]")).map(n=>({key:n.dataset.key,score:n.dataset.score}))');
    return {restore_two_frame_ms:displayed.stamp-started,knowledge_ready_ms:knowledgeReady-started,fresh_ready_ms:finished-started,same_document:displayed.origin===previousOrigin,document_paint:displayed.origin===previousOrigin?null:displayed.paint,fetch_count:fetches.length,summary_count:fetches.filter(url=>new URL(url).pathname==='/__knowledge_summary__').length,fetch_urls:[...fetches],snapshot};
  }
  const result={mode:config.mode};
  result.home=await navigate(()=>command('Page.navigate',{url:config.origin+'/'}),'/');
  result.life=await navigate(()=>evaluate('document.querySelector("a.knowledge-overall").click()'),'/life');
  result.back=await navigate(()=>evaluate('document.querySelector(".selfos-page-back").click()'),'/');
  if(result.life.same_document||result.back.same_document)throw Error('Request comparison unexpectedly used soft navigation');
  if(JSON.stringify(result.home.snapshot)!==JSON.stringify(result.back.snapshot))throw Error('Return data parity failed');
  for(const route of ['home','life','back'])if(result[route].summary_count!==(config.mode==='optimized'?1:2))throw Error('Unexpected summary transport count: '+route+' '+result[route].summary_count);
  fs.writeFileSync(config.output,JSON.stringify(result,null,2));
  await call('Target.disposeBrowserContext',{browserContextId});ws.close();process.exit(0);
})().catch(error=>{console.error(error);process.exit(1);});

